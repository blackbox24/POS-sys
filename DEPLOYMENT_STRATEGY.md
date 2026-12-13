# POS-SYS Deployment Strategy

**Reviewed:** 9 December 2026
**Monthly infrastructure ceiling:** GHS 500
**Recommended stage:** measured, low-cost pilot; not a high-availability production design
**Related forecast:** [BUDGET_ANALYSIS.md](./BUDGET_ANALYSIS.md)

## 1. Decision summary

Use one DigitalOcean 2 GiB Droplet for the first controlled pilot, running Nginx, Django/Gunicorn, PostgreSQL, and Redis as private-network Docker Compose services. Store uploaded media and encrypted off-host PostgreSQL dumps in Cloudflare R2, or use DigitalOcean Spaces if one-provider simplicity is more valuable than the possible early R2 free-tier saving. Enable weekly Droplet backups.

The pilot design is deliberately small to cut recurring cost. It has **one failure domain** and is not approved for a production launch until the security, backup, load-test, TLS, and monitoring gates in this document pass. Begin with one Gunicorn worker in the 2 GiB tier, then measure; the repository currently starts three workers.

If the 2 GiB instance fails the representative load/memory test, choose one of:

1. **Upgrade the single Droplet to 4 GiB** (USD 24/month, plus higher weekly backup charges). This preserves a single failure domain but improves resource headroom.
2. **Use a 2 GiB app Droplet plus entry managed PostgreSQL** (about USD 15.15/month extra). This separates database resources and reduces database operations, but the entry plan is single-node, the app Droplet remains small, and GHS 500 budget headroom becomes very small.

Do not add a load balancer, second web server, managed Redis, Celery, Prometheus stack, ELK, or paid monitoring simply because a customer-count milestone was reached. Add capacity or services only after measured resource pressure, service-level needs, and monthly recurring revenue justify them.

### Architecture decision comparison

| Choice | Pros | Cons | Decision |
|---|---|---|---|
| Single 2 GiB Droplet; app, PostgreSQL, Redis | Lowest compute spend; easy to understand; current Compose already contains DB and Redis services | Shared CPU/RAM/disk; a host failure takes down everything; operator owns database updates and recovery | Pilot only; enforce backups, test recovery, and load-test before launch |
| 4 GiB single Droplet; local DB/cache | More resource headroom; one provider; predictable; simpler networking than managed DB | Still one host/failure domain; higher price; app and database contend for resources | First upgrade if measured RAM/CPU requires it and budget allows |
| 2 GiB Droplet + entry managed PostgreSQL | Database resources isolated; provider handles DB maintenance/backups; simpler database recovery operations | Higher monthly cost; 2 GiB web server remains constrained; entry DB is not HA; public/private networking and TLS must be correct | Choose when reduced DBA risk is worth cost, not by arbitrary customer count |
| Two app Droplets + load balancer | Can reduce web-tier maintenance downtime and increase horizontal capacity | Higher spend, multi-instance deployment complexity, shared session/static/media requirements, still needs resilient DB and Redis | Defer until service uptime and measured web-tier saturation require it |
| AWS S3, DigitalOcean Spaces, or Cloudflare R2 | Durable object storage separates files from host disk | Provider configuration and private-file behavior must be tested; pricing depends on bytes, operations, transfer, and retention | Measure current bucket first; never make all media public to save money |

## 2. What the repository currently tells us

These are observed repository facts, not claims that production is already deployed:

- [docker-compose.yaml](./docker-compose.yaml) currently defines Nginx, backend, Redis, and PostgreSQL. The database and Redis ports are published on host loopback; the backend depends on Redis but does not wait for the database health check. Set production service dependencies and health checks explicitly.
- [Dockerfile](./Dockerfile) starts Gunicorn with **three workers**. Do not assume that is safe on a 2 GiB machine, particularly with Pandas, WeasyPrint, PDF generation, and database/cache processes sharing memory.
- The production module is [config/settings/prod.py](./config/settings/prod.py), not `config.settings.production`. It reads `ALLOWED_HOSTS`, `POSTGRES_NAME`, `POSTGRES_USERNAME`, `POSTGRES_PASSWORD`, `POSTGRES_HOST`, `POSTGRES_PORT`, `REDIS_URL`, and storage/email settings. The old deployment example used several different variable names; copy the actual names from code and `.env.example`, never from an old sample.
- The database settings in [config/settings/base.py](./config/settings/base.py) connect to PostgreSQL using `POSTGRES_NAME` and `POSTGRES_USERNAME`. A containerized backend must resolve the database by its Docker service DNS name (for the existing service, `db`) rather than `localhost` or a Windows-only host alias.
- Production Redis settings in `prod.py` append `/1?protocol=2` to `REDIS_URL`; set a valid full URL such as `redis://redis:6379` and verify the resulting cache and rate-limit connections in the container before accepting traffic.
- [nginx/default.conf](./nginx/default.conf) currently has an HTTP listener on port 80 only. Compose maps port 443, but Nginx has no TLS listener/certificate configuration. The documented `certbot` commands refer to a service that is not present in Compose. The current config is therefore not evidence of working HTTPS.
- Production settings currently set `SECURE_SSL_REDIRECT = False` and configure the proxy header. Do not enable redirect/HSTS until the real TLS termination and trusted proxy behavior are configured and tested; do not serve authenticated traffic over plain HTTP.
- [config/settings/prod.py](./config/settings/prod.py) currently uses S3-compatible storage, but the old deployment examples recommend a public-read bucket policy. User uploads such as payment proofs must not be made public. Keep media private and verify signed/authenticated access; static assets may use a separate public policy.
- The repository has `.github/workflows/test.yml`; it does **not** currently have the `deploy.yml` described in the old strategy. There is no evidence in this repository that CI/CD, Sentry, Prometheus, Netdata, automated database backups, or a health endpoint is implemented.
- `docker-compose.yaml` contains a local Postgres database service today. Removing it for a managed database is a conscious deployment change that must also update dependencies, environment configuration, network access, migrations, backup plan, and runbooks.

## 3. Pilot topology

```text
Internet
  |
  +-- DNS for application domain
  |
  +-- HTTPS edge (configure and verify before public launch)
        |
        +-- Nginx reverse proxy: 80 for ACME redirect/challenge, 443 TLS
              |
              +-- Django/Gunicorn (private Compose network, one worker initially)
                    |-- PostgreSQL (private Compose network, persistent volume)
                    |-- Redis (private Compose network; cache/rate limits only)
                    |-- R2 or Spaces (private media + static object prefixes)
                    +-- Email provider

Encrypted daily pg_dump ---> separate private backup bucket/prefix with retention
Weekly Droplet backup ----> provider backup service (host recovery, not DB-only recovery)
```

PostgreSQL and Redis must not be reachable from the public internet. If host access for administration is needed, use SSH tunneling or a private network and short-lived credentials. Do not publish `5432` or `6379` on a public interface. Docker network isolation is not a substitute for host firewall rules.

### Application memory and worker budget

1. Begin with one Gunicorn worker in the 2 GiB pilot; do not copy the existing three-worker default uncritically.
2. Add container memory limits only after measuring startup and peak workloads. An undersized hard limit can make the app less reliable by causing OOM kills.
3. Measure peak resident memory during login, reports, exports, invoice/PDF generation, and product imports. Exercise two or more simultaneous users performing expensive actions.
4. If memory pressure, OOMs, or p95 latency fail the agreed service target, first optimize/queue heavyweight work where justified, then resize to 4 GiB. Never solve a persistent memory problem by silently swapping or dropping database protections.
5. The app is currently synchronous. Do not add a Celery/worker service before there are actual tasks and a queue/monitoring/retry design.

## 4. Correct the deployment blockers before launch

Complete these in order; record them as deployment tickets and test each one in a staging environment.

### A. Select one database mode and make configuration consistent

- For the pilot, retain the Compose PostgreSQL service and use `POSTGRES_HOST=db`, with database name/user/password variables matching `config/settings/base.py`.
- Add a PostgreSQL health check and make the backend wait for the database to become healthy. `depends_on` alone does not guarantee database readiness.
- Use a persistent named database volume and document how to identify the correct volume during restore. Never run `docker compose down -v` on production.
- Ensure database and Redis ports are not published to external interfaces. Localhost-only port publication is unnecessary if administration uses a tunnel.
- Use a dedicated least-privilege PostgreSQL role for the application; do not run Django migrations or normal requests as a cluster superuser.
- Set `DJANGO_SETTINGS_MODULE=config.settings.prod`, `ALLOWED_HOSTS`, the real `POSTGRES_*` variable names, and a complete `REDIS_URL`. Validate the effective production settings without printing secrets.
- Enable PostgreSQL TLS verification if using managed PostgreSQL. For self-hosted local Compose networking, keep traffic inside the private bridge and encrypt backup objects client-side.

### B. Fix HTTPS and reverse-proxy behavior

- Choose how TLS terminates: Nginx with a maintained certificate-renewal process, or a documented trusted proxy/tunnel. The current Nginx config does not implement port 443.
- Map the certificate and ACME challenge volumes deliberately; add/verify the actual renewal service/timer and a renewal test. Do not issue a certificate using the absent Compose `certbot` service.
- Redirect HTTP to HTTPS only after 443, certificate chain, hostnames, proxy headers, and health checks are verified.
- Configure Django's `SECURE_SSL_REDIRECT`, secure cookies, HSTS, and trusted proxy headers only for the actual topology. Confirm that clients cannot spoof forwarded-proto headers through a directly reachable backend.
- Test login, CSRF, password reset, and file access through the public HTTPS hostname.

### C. Secure media and secrets

- Use separate object prefixes/buckets for `static` and `media`. Keep customer uploads, receipts, and payment proofs private. Do not apply a wildcard public `GetObject` bucket policy or broad `public-read` ACL.
- Give the app only the minimum permissions to read/write its own object prefixes. Use separate credentials for the backup writer where supported.
- Test private download authorization and expiration; verify no media URL bypasses tenant/auth checks. Do not change media providers until upload, replace, delete, static collection, and restore are all tested.
- Keep `.env.prod` outside Git, set restrictive file permissions, restrict server access, rotate credentials, and use unique production secrets. Do not place credentials in Docker image layers or CI logs.
- Never display full environment settings or secrets during diagnostics. Redact database URLs, keys, tokens, emails, and customer data from logs and error reporting.

### D. Make the container and deployment reproducible

- Pin the uv image/version or digest instead of copying `/uv:latest`; build from the committed `uv.lock` with `uv sync --locked`.
- Run `collectstatic` as a deliberate release operation. The production Nginx local static/media volumes currently coexist with S3 storage; decide which one serves each asset and remove unused mounts after staging verifies the chosen design.
- Run the web container as a non-root user where compatible with WeasyPrint and file permissions. Add a writable temporary directory if required by PDF generation.
- Add health checks for web, database, and Redis. Separate readiness (required dependencies available) from liveness (process is responsive).
- Deploy an immutable image/tag. Do not use `docker compose down` as the normal release procedure.
- Back up the DB before schema migrations. Apply backward-compatible migrations first, deploy app code, run smoke checks, and retain the prior image for rollback. Define a manual recovery procedure for migrations that cannot be rolled back.
- Run `python manage.py check --deploy` against the real production environment before initial launch and after security-setting changes.

## 5. Backup and recovery policy

Use two complementary backup layers:

1. **Daily database backup:** Run `pg_dump` from a container/job with database access, compress and encrypt it client-side, then upload it to a private off-site object-storage backup bucket/prefix. Use a unique date/time object name. A backup should not share the only credentials used by the app.
2. **Weekly Droplet backup:** Enable provider backups for whole-host recovery. The current published charge is 20% of Droplet price for weekly backups.

Pilot recovery objectives (targets to validate, not provider guarantees):

- **RPO:** 24 hours maximum data loss, supported by successful daily off-site dumps.
- **RTO:** Restore critical service within 4 hours during a scheduled drill.
- Keep at least 7 daily database backups and 4 weekly recovery points initially; review the data-retention/privacy requirement before keeping longer.
- Alert on failed backup upload, stale backup age greater than 26 hours, and object-storage quota/permissions failure.
- Perform a monthly restore into an isolated environment, verify schema and sample records/counts, then destroy the test environment safely. Record duration and results.
- Test a full Droplet rebuild at least quarterly. A backup job that exits zero but uploads an empty/truncated dump is a failure.
- Do not rely on `docker exec postgres ...` from the old document: the existing Compose service is named `db`, and a managed DB would not be a local container.

If the business cannot accept up to 24 hours of potential transaction loss or a four-hour recovery target, the pilot architecture is insufficient. Choose managed PostgreSQL with an appropriate backup/PITR/HA configuration and price it before launch.

## 6. Deploy process and rollback

### Initial launch checklist

1. Confirm domain ownership and renewal price; configure DNS and TLS.
2. Create the Droplet in the region closest to the primary users after measuring route latency. The previous `nyc1` suggestion was arbitrary; evaluate Amsterdam and New York from Ghana with real probes and select a supported region based on measured latency, cost, and data requirements.
3. Configure SSH-key-only administration, a non-root deploy account, host updates, firewall, and provider-level monitoring/alerts.
4. Build and scan the exact image from the commit to deploy; install locked dependencies.
5. Provision private storage, separate least-privilege app/backup credentials, private database, Redis, and production environment settings.
6. Apply migrations after taking a database backup; collect static assets and verify private media.
7. Start Nginx and web containers; verify `/health/` or the implemented equivalent, HTTPS redirect, certificate chain, database/cache connectivity, email test, login, and a test purchase in staging.
8. Restore an actual encrypted database backup into a clean database before launch.
9. Run a representative load test. Record p50/p95/p99 response time, error rate, CPU, peak RSS, DB connections/latency, storage, and request mix. Define the acceptable target with the business before calling the result a pass.
10. Enable uptime and backup alerts; assign a named person to receive them.

### CI and release pipeline

The repository currently has a test workflow only; implement deployment automation separately after manual staging is repeatable.

Recommended pipeline:

1. On pull request: install from `uv.lock`, run Ruff, mypy, Django checks, and tests; build the production Docker image.
2. Pin GitHub Actions by commit SHA, grant minimal `GITHUB_TOKEN` permissions, and keep production credentials out of untrusted pull-request runs.
3. On an approved release to the protected production branch: build once, tag by immutable commit SHA, publish to a private registry, and deploy that exact image.
4. Use a restricted non-root deployment identity and SSH key/short-lived credential. Do not use `root` or third-party actions referenced by mutable `@master`.
5. Back up the database, run safe migrations, deploy with health checks, and smoke-test through HTTPS. Stop and roll back the application image if health checks fail; document migration rollback limits.
6. Keep the prior image and release metadata. Avoid automatic destructive schema rollback.

The existing example `deploy.yml` is not present in `.github/workflows/` and should not be treated as operational code.

## 7. Twelve-month delivery and cost-control plan

The monthly cost reserve below uses the GHS 266 pilot model in [BUDGET_ANALYSIS.md](./BUDGET_ANALYSIS.md). Actual USD bills fluctuate with FX and usage. Months are planning checkpoints; a date passing does not authorize an upgrade.

| Month | Planned work and evidence | Spend / gate |
|---|---|---|
| Dec 2026 | Resolve database mode, env-name mismatches, private media policy, TLS design, and production settings. Record current object-store size and outbound traffic. | No provider changes until the architecture and quote are approved. Reserve GHS 266. |
| Jan 2027 | Build an isolated staging deployment; fix Compose readiness/health checks and start with one Gunicorn worker. Verify `check --deploy`. | Stay on pilot cost. Do not onboard production data before restore testing. |
| Feb 2027 | Implement encrypted daily off-site DB backups, alerting, one clean restore, and a rollback drill. Confirm R2's March rate on the provider dashboard. | Go/no-go: no public launch without successful restore and HTTPS. |
| Mar 2027 | Run representative concurrent-user and heavy-report/PDF tests; document baseline CPU/RAM/latency. Deploy a limited pilot to invited stores if gates pass. | Use post-15-March R2 price for forward estimates; reserve GHS 266. |
| Apr 2027 | Review first pilot month: error rate, payment failures, support time, real media growth, egress, and restore duration. | No scale-up based on signup count alone. |
| May 2027 | Review slow queries, indexes, connection counts, and Django query volume. Remove duplicate/unused objects and logs only after retention review. | Stay on 2 GiB if headroom and service targets pass. |
| Jun 2027 | Monthly restore drill; review access, credentials, TLS renewal, backup age, and privacy of uploaded proofs. | Consider 4 GiB only if resource thresholds persist and revenue supports it. |
| Jul 2027 | Re-run load test with observed peak traffic plus agreed growth headroom; review object storage and DB size trend. | Update cost forecast from measured usage, not the original 250 GB guess. |
| Aug 2027 | Review actual recurring revenue and hosting cost ratio; check card FX spread and annual domain renewal quote. | Keep reserve at GHS 266 or adjust based on invoices. |
| Sep 2027 | Rehearse Droplet rebuild and app-image rollback; assess whether database operations are exceeding the team's skill/time capacity. | Price managed DB using current size and backup/HA requirements. |
| Oct 2027 | Security review: least-privilege access, patch levels, dependency/image updates, private media, secrets rotation. | Do not add a load balancer without a measured availability/capacity need. |
| Nov 2027 | Annual review of uptime, incidents, restore tests, customer tiers/churn, revenue, spend, and data retention. Set next-year SLO/RPO/RTO and budget. | Decide whether to retain pilot, resize, or migrate to managed DB; publish the decision and new quote. |

### Objective scale and migration triggers

Revisit the 2 GiB plan when any of these persists during representative business peaks for at least 15 minutes on multiple days:

- CPU above 70% or a sustained queue of web requests.
- Memory above 80%, swap pressure, OOM kills, or worker restarts.
- p95 app latency above the agreed service target while errors/DB/network causes have been ruled out.
- Database connections above 80% of the configured safe maximum, repeated slow queries, or storage above 70% of volume.
- Backups or restores cannot meet the documented RPO/RTO.
- Support incidents or planned maintenance show the single-host failure risk is unacceptable.

First diagnose and optimize. Then compare a 4 GiB resize with managed PostgreSQL and/or a separate app host using current invoices. Migrate to managed DB when a named operator cannot maintain/restore PostgreSQL reliably, the recovery requirement demands provider support, or business cash flow can fund the full monthly cost plus buffer. Add a second app instance/load balancer only when the web tier is demonstrably the bottleneck and shared session/cache/storage behavior has been validated.

## 8. Monitoring and operational routines

### Free or low-cost launch baseline

- DigitalOcean CPU, memory, disk, network, backup status, and billing alerts.
- External uptime check for HTTPS and a non-sensitive readiness endpoint.
- Structured JSON application logs to stdout with rotation/retention. Avoid file logs inside ephemeral containers unless volumes and rotation are explicit.
- Alert on 5xx spike, failed login/email path, Redis/database unavailability, low disk, backup age, certificate expiry, and monthly cost threshold.
- Use an error-monitoring free tier only after reviewing retention, data location, PII scrubbing, event limits, and alert routing.
- Do not deploy ELK, full Prometheus/Grafana, or multiple host-monitoring agents on the 2 GiB application server. Their RAM and maintenance cost can exceed their launch value.

### Review rhythm

- Daily automated: availability, backup result/age, disk headroom, error spikes.
- Weekly human review: patch status, incidents, resource peaks, queue/latency and backup report.
- Monthly: restore test, invoice and FX review, object/database size trend, access/secret review, and actual revenue-to-hosting ratio.
- Quarterly: rebuild/rollback exercise, dependency and image review, recovery objectives review.

## 9. Risks and overlooked constraints

| Risk | Why it matters | Mitigation |
|---|---|---|
| One Droplet fails or is compromised | App, DB, Redis, and local volumes may be unavailable together | Encrypted off-site daily DB dump, host backup, least privilege, monthly restore, written rebuild runbook |
| 2 GiB RAM is insufficient | Django + PostgreSQL + Redis + PDF/report libraries share memory; current three-worker setting is especially risky | One worker initially, realistic peak tests, memory/OOM alerts, clear upgrade trigger |
| Public storage leaks sensitive records | The old guide recommends public reads, while uploaded proofs can contain financial/personal data | Private media, signed/authenticated downloads, isolated static assets, access tests |
| HTTP-only origin / false HTTPS claim | Current Nginx only listens on 80; secure cookies and redirects can fail or expose traffic | Implement and test TLS before exposing authenticated users |
| Settings/service mismatch | Old environment names, settings module, DB host, and missing certbot deployment commands can prevent startup or silently connect to wrong services | Verify exact production settings and container DNS in staging; fail fast on missing variables |
| Backup copy shares failure/credentials | Host snapshots may preserve corruption or be deleted with the VPS; app compromise may reach backups | Separate bucket/prefix and credentials, encryption, retention, alerting, restore drills |
| Currency rises beyond the allowance | USD invoices convert to GHS and may consume the buffer | Monthly reserve, FX stress case, avoid commitments beyond approved ceiling |
| Storage/bandwidth grows unexpectedly | Media, PDF downloads, backup copies and request fees grow over time | Measure actual use, budgets/alerts, retention, image size limits, appropriate CDN/object storage |
| Email/SMS/support promise costs | Subscription copy includes service levels and email delivery; engineering time is not free | Define actual support window, measure cost per store, do not promise 24/7 before staffing |
| Deployment or migration breaks data | `docker compose down` causes downtime; migrations may not be reversible | Immutable images, pre-migration backup, backward-compatible migrations, health-gated rollout, rollback plan |
| Unproven capacity estimates | Tenant count does not equal concurrent load; heavy exports can dominate | Load-test real workflows and set measured SLOs; scale by observed bottlenecks |

## 10. Decision log

1. **Pilot as one host with local DB/cache** to reduce recurring cost while the service is small. This is a temporary risk acceptance, not an HA claim.
2. **Use private object storage** for uploads and off-site encrypted DB dumps. R2 is the low-cost candidate; Spaces is the simpler predictable alternative. Measure before migration.
3. **Start with one Gunicorn worker** on 2 GiB pending load tests; increase only with measured memory headroom or resize.
4. **Do not promise a concurrency/customer capacity number** until load testing covers realistic POS sale, dashboard, invoice, export, and simultaneous-user patterns.
5. **Do not add a load balancer or second database node now.** Pay for redundancy only when the business has a defined availability target and revenue to support it.
6. **Keep the service's support promise aligned with actual staffing.** The current seeded Enterprise plan's 24/7 support statement needs business review.

## Provider pricing references

- [DigitalOcean Droplet pricing](https://www.digitalocean.com/pricing/droplets)
- [DigitalOcean PostgreSQL pricing](https://docs.digitalocean.com/products/databases/postgresql/details/pricing/)
- [DigitalOcean backup pricing](https://docs.digitalocean.com/products/backups/details/pricing/)
- [DigitalOcean Spaces pricing](https://docs.digitalocean.com/products/spaces/details/pricing/)
- [Cloudflare R2 pricing](https://developers.cloudflare.com/r2/pricing/)
- [AWS S3 pricing](https://aws.amazon.com/s3/pricing/)

All prices and provider terms require re-verification before purchase. This document proposes deployment work; it does not provision infrastructure or modify application configuration.
