#!/usr/bin/env bash
set -euo pipefail

image_tag="${1:?Image tag is required}"
aws_region="${2:?AWS region is required}"
runtime_bucket="${3:?Runtime bucket is required}"
release_key="${4:?Release bundle key is required}"
bundle_path="${5:?Local deployment bundle path is required}"

if [[ ! "$image_tag" =~ ^sha-[0-9a-f]{40}-[0-9]+-[0-9]+$ ]]; then
  echo "Image tag must be an immutable tag from the ECR publishing workflow." >&2
  exit 2
fi

if [[ ! "$aws_region" =~ ^[a-z]{2}(-gov)?-[a-z]+-[0-9]+$ ]]; then
  echo "AWS region has an unexpected format." >&2
  exit 2
fi

if [[ ! "$runtime_bucket" =~ ^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$ ]]; then
  echo "Runtime bucket name has an unexpected format." >&2
  exit 2
fi

if [[ "$EUID" -ne 0 ]]; then
  echo "Deployment must run as root through Systems Manager." >&2
  exit 1
fi

export AWS_REGION="$aws_region"
export AWS_DEFAULT_REGION="$aws_region"
export NGINX_HOST_PORT=8080
export POS_ENV_FILE=/run/pos-sys/.env.prod
export AWS_STORAGE_BUCKET_NAME="$runtime_bucket"
export AWS_S3_REGION_NAME="$aws_region"
account_id="$(aws sts get-caller-identity --query Account --output text)"
if [[ ! "$account_id" =~ ^[0-9]{12}$ ]]; then
  echo "Could not determine the 12-digit AWS account ID." >&2
  exit 1
fi

ecr_registry="${account_id}.dkr.ecr.${aws_region}.amazonaws.com"
export BACKEND_IMAGE="${ecr_registry}/pos-sys-backend:${image_tag}"
export NGINX_IMAGE="${ecr_registry}/pos-sys-nginx:${image_tag}"

root_dir=/opt/pos-sys
release_dir="${root_dir}/releases/${release_key##*/}"
env_file=/run/pos-sys/.env.prod
current_link="${root_dir}/current"
current_tag_file=/var/lib/pos-sys/current-image-tag
previous_tag=""
previous_release=""

mkdir -p "$root_dir/releases" /run/pos-sys /var/lib/pos-sys
test -s "$bundle_path"
if [[ -f "$current_tag_file" ]]; then
  previous_tag="$(<"$current_tag_file")"
fi
if [[ -L "$current_link" ]]; then
  previous_release="$(readlink -f "$current_link")"
fi

mkdir -p "$release_dir"
tar -xzf "$bundle_path" -C "$release_dir"
test -s "${release_dir}/docker-compose.prod.yaml"
test -s "${release_dir}/deploy-runtime.sh"

aws ssm get-parameter \
  --name /pos-sys/prod/app-env \
  --with-decryption \
  --query Parameter.Value \
  --output text >"$env_file"
chmod 0600 "$env_file"

compose_file="${release_dir}/docker-compose.prod.yaml"
docker compose -f "$compose_file" config --quiet
aws ecr get-login-password --region "$aws_region" |
  docker login --username AWS --password-stdin "$ecr_registry"
docker compose -f "$compose_file" pull
docker compose -f "$compose_file" run --rm --no-deps backend \
  /app/.venv/bin/python manage.py collectstatic --noinput

check_application_health() {
  local compose_file="$1"
  local backend_container
  local health_status=""

  backend_container="$(docker compose -f "$compose_file" ps -q backend)"
  if [[ -z "$backend_container" ]]; then
    echo "Backend container was not created." >&2
    return 1
  fi

  for _ in {1..36}; do
    if ! health_status="$(docker inspect --format '{{.State.Health.Status}}' "$backend_container" 2>/dev/null)"; then
      break
    fi
    if [[ "$health_status" == "healthy" || "$health_status" == "unhealthy" ]]; then
      break
    fi
    sleep 5
  done

  if [[ "$health_status" != "healthy" ]] ||
    ! docker compose -f "$compose_file" exec -T nginx nginx -t >/dev/null 2>&1 ||
    ! curl --fail --silent --show-error http://127.0.0.1:8080/health/ >/dev/null; then
    echo "Application health checks failed." >&2
    return 1
  fi
  return 0
}

rollback() {
  local failed_tag="$1"
  if [[ -n "$previous_tag" && -n "$previous_release" ]]; then
    echo "Deployment of ${failed_tag} failed; restoring the previously healthy image."
    ln -sfn "$previous_release" "$current_link"
    export BACKEND_IMAGE="${ecr_registry}/pos-sys-backend:${previous_tag}"
    export NGINX_IMAGE="${ecr_registry}/pos-sys-nginx:${previous_tag}"
    if docker compose -f "${previous_release}/docker-compose.prod.yaml" pull &&
      docker compose -f "${previous_release}/docker-compose.prod.yaml" up -d --remove-orphans; then
      if check_application_health "${previous_release}/docker-compose.prod.yaml"; then
        echo "Previous application images were restored and passed health checks. Database changes, if any, were not reversed."
      else
        echo "Previous application images started but did not pass health checks; inspect the host and CloudWatch logs." >&2
      fi
    else
      echo "Automatic application rollback failed; inspect the host and CloudWatch logs." >&2
    fi
  else
    echo "Initial deployment of ${failed_tag} failed; stopping partially started containers."
    if ! docker compose -f "$compose_file" down; then
      echo "Could not stop partially started containers; inspect the host and CloudWatch logs." >&2
    fi
  fi
}

ln -sfn "$release_dir" "$current_link"
if ! docker compose -f "$compose_file" up -d --remove-orphans; then
  rollback "$image_tag"
  exit 1
fi

if ! check_application_health "$compose_file"; then
  echo "Deployment health checks failed for image ${image_tag}." >&2
  rollback "$image_tag"
  exit 1
fi

printf '%s\n' "$image_tag" >"${current_tag_file}.tmp"
chmod 0600 "${current_tag_file}.tmp"
mv "${current_tag_file}.tmp" "$current_tag_file"
echo "Deployment completed and health checks passed for image ${image_tag}."
