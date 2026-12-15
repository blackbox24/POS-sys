# POS-SYS AWS Deployment Strategy

**Reviewed:** 14 December 2026
**Monthly infrastructure ceiling:** GHS 500
**Initial target:** controlled pilot of approximately five customer stores
**Status:** ECR and image publishing are deployed. Render staging configuration is being prepared but is not deployed; the EC2/SSM foundation is also not deployed. Public production access remains blocked.
**Budget:** [BUDGET_ANALYSIS.md](./BUDGET_ANALYSIS.md)

## 1. Decision summary

Use AWS for the application tier and Neon Free for PostgreSQL during the first controlled pilot:

- **Application region candidate:** AWS Europe (London), `eu-west-2`.
- **Database candidate:** Neon AWS Europe (London), `aws-eu-west-2`.
- **Application host:** one Linux EC2 Graviton instance with 2 GiB RAM (test `t4g.small` and ARM64 image compatibility).
- **Services on the host:** Nginx with TLS, Django/Gunicorn, and Redis on a private Docker network. Redis is cache/rate-limit infrastructure, not durable business data.
- **Database:** Neon PostgreSQL Free using TLS. Use Neon's pooled endpoint for web requests and a direct endpoint for migration/administrative connections, subject to Django/driver validation.
- **AWS services:** private S3 for user media and independent database exports, ECR for immutable container images, SES for email, SSM for host administration/deploy commands, Parameter Store for secrets, and minimal CloudWatch logs/alarms.
- **Host state:** no customer database, uploaded media, or collected static files live on EC2. Containers/images can be re-pulled; secrets/config are generated from Parameter Store; logs are rotated locally and should be shipped to CloudWatch.
- **Addressing:** use an auto-assigned, non-static EC2 public IPv4 only when public ingress is configured. It is billed and may change after stop/start. No domain is registered yet, so branded HTTPS access and production email verification remain blocked.
- **Availability posture:** one application host and Neon Free mean this is a low-cost pilot with limited recovery and availability guarantees, not a high-availability production platform.

London is a starting hypothesis, not a measured latency claim. Neon currently lists London as a supported AWS region but does not list an Africa region; a Neon project's region cannot be changed after creation. Keeping the app and Neon in the same AWS region should avoid an unnecessary inter-region database path. Ghana-to-app latency still depends on ISP routing and must be measured from representative customer networks before settling the region.

## 2. Proposed architecture

```text
Ghanaian store users
        |
        | HTTPS
        v
DNS / domain
        |
        v
AWS eu-west-2 (initial candidate)
  EC2 public subnet, one Graviton host, encrypted EBS
  No public ingress until domain/TLS is configured
    Nginx + Let's Encrypt TLS (future public edge)
       |
       +--> Django / Gunicorn (start with one worker)
       |      +--> Redis container (private network; cache/rate limits only)
       |      +--> Neon PostgreSQL London over TLS (public endpoint on Free)
       |      +--> S3 private static/media and backup prefixes using EC2 IAM role
       |      +--> SES API using EC2 IAM role
       |
       +--> SSM for administration and controlled deployment; no public SSH

GitHub Actions
  PR: tests, lint/security checks, Docker build and CloudFormation validation
  protected main: GitHub OIDC -> restricted AWS role -> ECR (commit-SHA image)
                 -> SSM deploy -> migrations and HTTPS smoke checks
```

### Why this architecture fits the pilot

It avoids paying for a load balancer, NAT Gateway, RDS, ElastiCache, and multiple application hosts. Redis runs alongside the app, and Neon removes database patching from the small EC2 host. It keeps the number of moving parts low for a five-store pilot.

The trade-off is intentional: EC2 is a single point of failure; Neon Free has usage and recovery limits; there is no cross-zone app failover; Neon Free database traffic is over a public TLS endpoint, not a private VPC link. Database and app health, recovery, and latency must be tested before using production financial data.

## 3. Region and latency decision process

Neon's current AWS regions include London (`aws-eu-west-2`) and Frankfurt (`aws-eu-central-1`), among others, but not Cape Town. Confirm current availability when creating a project. Neon documents that a project's region is fixed and migration to another region requires a new project and data migration.

Use this sequence before final provisioning:

1. **Confirm user geography and networks.** The current planning assumption is that most pilot users are in Ghana. Record the main mobile and fixed-network providers and cities used by the five stores.
2. **Compare client-to-app paths.** From representative Ghanaian networks, measure HTTPS connection, TLS handshake, time-to-first-byte, and complete page/action duration against temporary test endpoints in London and Cape Town. Use multiple times of day and repeated samples; one ping is not a representative app measurement.
3. **Compare app-to-database paths.** From test EC2 hosts in the shortlisted AWS regions, measure repeated TLS PostgreSQL round trips and representative query timings to a disposable Neon London project. Include the same ORM operations the POS performs, not only a single `SELECT 1`.
4. **Compare end-to-end flows.** Measure login, dashboard load, sale completion, and one report. A POS action may perform multiple sequential database queries, so isolated network RTT is not sufficient.
5. **Choose the lowest-risk acceptable result.** Prefer London if Ghana client latency is acceptable and keeping EC2 and Neon co-located produces substantially better database timings. Consider Cape Town only if measured client gains outweigh the added EC2-to-London Neon latency. Do not select based on geographic distance alone.
6. **Create the long-lived Neon project only after the comparison.** Neon region changes require project creation and migration.

Record median and p95 measurements, ISP, test date/time, AWS region, Neon region, and test image. Terminate temporary hosts and delete disposable projects after tests. Agree a user-facing response-time target before calling the result a pass.

Neon Free does not provide private networking; even with EC2 and Neon in London, connections use Neon's TLS-protected public endpoint. Use certificate validation and a least-privilege database role. Do not expose the database connection string in logs or browser code.

## 4. Cost and service limits

The [budget model](./BUDGET_ANALYSIS.md) estimates roughly **GHS 309-454/month** at GHS 13/USD, including illustrative AWS allowances and a 3% currency/payment buffer. This is not a quote. London instance pricing, taxes, AWS account eligibility, public IPv4, storage, transfer, and FX can change the total. The upper estimate leaves limited headroom; recalculate before deployment.

Current Neon Free documentation (checked 14 December 2026) lists 100 CU-hours/month per project, 1 GB database storage, 5 GB public network transfer, scale-to-zero after five minutes idle, a six-hour history window, and one manual snapshot. Confirm the current limits in Neon's console:

- Track compute hours, database growth, cold starts, and public transfer from day one.
- Measure compressed database dump size and total backup transfer. Daily full dumps can exceed 5 GB/month as the database grows.
- Do not assume Neon Free has scheduled backups, an SLA, private networking, hard budget alerts, or production-grade point-in-time recovery.
- If pilot activity exceeds limits or the agreed recovery target cannot be met, pause onboarding and compare paid Neon against the GHS budget before upgrading.

## 5. Repository findings and launch blockers

These are current repository and AWS deployment observations:

- [docker-compose.yaml](./docker-compose.yaml) is the local stack with its own PostgreSQL and Redis. [docker-compose.prod.yaml](./docker-compose.prod.yaml) intentionally omits PostgreSQL and static/media volumes; it expects an immutable application image, Neon, S3, and runtime configuration.
- Database configuration has been moved out of `base.py`: development parses a local `DATABASE_URL`; production requires a Neon `DATABASE_URL`, TLS, and disables server-side cursors for the pooled runtime connection. Confirm the direct migration URI and least-privilege roles before launch.
- Production S3 storage now uses the EC2 role credential chain and private, signed URLs; `AWS_DEFAULT_ACL` is no longer public. Review authorized media download flows and test the five-minute signed-URL expiry with real workflows.
- Production now defaults to HTTPS redirect and secure cookies. Current Nginx only listens on HTTP and no domain exists; do not publish the production Compose stack until a domain/TLS ingress is implemented and verified.
- The application image now uses one Gunicorn worker and a non-root user; build and load-test the selected ARM64 target before using Graviton in production.
- CI is split into a PR entry point at [.github/workflows/ci.yml](./.github/workflows/ci.yml) and reusable checks at [.github/workflows/verify.yml](./.github/workflows/verify.yml). The OIDC bootstrap and ECR repository stack are deployed, and backend/Nginx ARM64 images have been published. The current runtime work adds [runtime-infrastructure.yaml](./infra/cloudformation/runtime-infrastructure.yaml), a protected manual infrastructure workflow, and an SSM application rollout workflow. These changes still require review and merge; no EC2 runtime resources have been deployed. Updating the bootstrap with an authorized AWS identity is a prerequisite for creating the new runtime roles.
- An unauthenticated `/health/` readiness route checks PostgreSQL and Redis and returns only a generic status. Validate it in staging and keep detailed failures in logs only.

## 6. AWS security baseline

### Domain and non-static addressing

- No domain has been registered. Do not invent a production hostname in CloudFormation, SES, `ALLOWED_HOSTS`, or `CSRF_TRUSTED_ORIGINS`; provide those values only after the domain is selected.
- No Elastic IP is planned. EC2's auto-assigned public IPv4/public DNS can be used for restricted, short-lived infrastructure tests, but it changes after stop/start and is not a suitable stable customer URL.
- Production authentication must not be served over plain HTTP. The current production settings enforce HTTPS redirects and secure cookies, while the production Compose file publishes no host ports. This is intentional until a real TLS edge is ready.
- Once a domain is selected, compare two no-Elastic-IP options: automate Route 53 DNS updates to the EC2 ephemeral address (lower fixed cost, brief downtime/address propagation after host replacement) or use a managed AWS endpoint/load balancer (stable AWS DNS and managed TLS options, higher recurring cost). Price and test before selecting.
- A domain is also required for a branded URL and production SES sender authentication. Do not use the generated EC2 hostname as a substitute for a trusted HTTPS domain.

### Network and host

- Place the single EC2 host in a public subnet to avoid a fixed NAT Gateway cost. Use an auto-assigned ephemeral public IPv4 only when public HTTPS ingress is ready; this is not an Elastic IP/static IP and incurs a public IPv4 charge.
- Current runtime foundation: Security Group inbound is intentionally empty, and Nginx binds to host loopback only. Do not allow public inbound 22, 5432, 6379, or Django's port 9000. Add an HTTPS ingress only after a domain and TLS approach are selected and tested.
- Administer through Systems Manager Session Manager/Run Command with an instance profile; do not open SSH to `0.0.0.0/0`. Confirm required SSM endpoints/routes and least-privilege IAM before depending on it.
- Require IMDSv2, encrypt EBS, patch the host and base image, configure Docker log rotation, and restrict outbound traffic where operationally practical.
- No NAT Gateway or ALB in the initial deployment. This is a cost control, not a claim that the design has multi-AZ availability.

### Identity, secrets, and data

- GitHub Actions assumes a dedicated AWS role using OIDC; scope trust to this repository, protected branch/environment, and required audience. Avoid long-lived AWS keys.
- EC2 uses a separate instance profile with ECR pull, SSM, named Parameter Store read, and prefix-scoped S3 actions. Do not grant broad administrator access.
- The runtime template intentionally has no SES send permission until a verified sender identity is selected; add a sender-scoped permission before enabling production email. The EC2 role can read only `/pos-sys/prod/app-env`; approved migrations run on the protected GitHub runner using the `MIGRATION_DATABASE_URL` Environment secret, not an EC2-readable parameter. Runtime EC2 read actions remain region-scoped; network creation requires POS-SYS tags, and mutations/deletions require the `pos-sys-runtime` CloudFormation stack tag. `RunInstances` is scoped to the instance, Amazon-owned AMI, stack-tagged subnet/security group, network interface, and encrypted 20 GB gp3 volume; validate this policy with an AWS change set before provisioning.
- Store Django `SECRET_KEY`, Neon credentials, and email/domain configuration in Parameter Store `SecureString` or another approved secret store. Generate a root-readable `/run/pos-sys/.env.prod` at deployment time, restrict its permissions, and redact values from logs. Do not persist it in the repository or a world-readable home directory.
- Use a private S3 bucket with Block Public Access, encryption, versioning/retention appropriate to the data, and separate `media/` and `db-backups/` prefixes. Never make finance uploads public.
- Use Neon TLS with certificate verification and separate application and migration roles. Store the pooled runtime URI and direct migration URI separately.
- Apply least privilege to database tenant access at the application layer, and validate backup downloads/restores without exposing customer records.

### Email and static/media files

- Verify the sending domain in SES; configure SPF, DKIM, and DMARC and test delivery/bounce handling before launch. Use the EC2 role rather than SMTP or AWS static credentials where the Django SES backend supports it.
- Production Compose has no host-published web ports until domain/TLS is implemented. No static IP is required, but a stable user-facing HTTPS URL does require a domain or a paid managed endpoint. If using the EC2 ephemeral address with a purchased domain, automate DNS updates and accept propagation/restart behavior; otherwise evaluate the cost of a managed load balancer/endpoint.
- Static and media storage both target private S3 prefixes without ACLs. Verify `collectstatic`, signed URL expiry, tenant authorization, file upload/replacement/deletion, and downloads through the real HTTPS hostname.

## 7. CI and deployment pipeline

Keep infrastructure-as-code in this repository initially under `infra/cloudformation/`. This keeps code, app image, IAM roles, networking, and release changes reviewable together. A separate infrastructure repository would offer stronger ownership/permission boundaries and suit shared infrastructure, but adds repo, access, and release coordination. Split later if a separate platform/security team or compliance boundary requires it.

Current workflow and next stages:

### Free Render staging

- The staging Blueprint in [`render.yaml`](./render.yaml) defines one Docker web service and a private, free Redis-compatible Key Value service in Frankfurt. It omits Nginx because Render provides public routing and TLS.
- The service tracks `main`, while AWS production deployments remain manual. Staging uses [`config.settings.staging`](./config/settings/staging.py), a separate Neon branch, and separate runtime and migration connection strings. Never enter production credentials or real customer data in Render.
- Render's free web service sleeps after 15 minutes of inactivity and shares 750 instance hours per month across the workspace. Free Key Value has 25 MB and no persistence; local media uploads are ephemeral. This setup is for synthetic-data testing, not production.
- The start script runs migrations against the staging branch on each start, collects static files, then starts Gunicorn. Migrations are never pointed at the production branch by this configuration.
- A new Neon branch named `staging` has no TTL in [`neon.ts`](./neon.ts); other newly created non-default branches keep the seven-day expiry. The branch is not created by this repository configuration alone.

1. **Pull requests:** the CI workflow calls the reusable verification workflow for locked dependency installation, Ruff, Django checks, migration drift, tests, ARM64 image builds, and Compose validation.
2. **One-time bootstrap:** the deployed bootstrap creates the GitHub OIDC provider, an ECR publisher, a protected-environment CloudFormation deployer, and a CloudFormation service execution role for ECR. The current runtime change adds a runtime CloudFormation execution role and a production-environment SSM deploy role. A role created by a template cannot authorize that template's own creation. After the change is reviewed and merged, update the bootstrap using an already-authorized AWS identity (prefer an approved administrative/infra role, not root access keys).

   From PowerShell, for the current London candidate:

   ```powershell
   aws cloudformation deploy --template-file infra/cloudformation/github-oidc-bootstrap.yaml --stack-name pos-sys-github-oidc-bootstrap --region eu-west-2 --capabilities CAPABILITY_IAM --parameter-overrides GitHubOwner=blackbox24 GitHubOwnerId=79177876 GitHubRepository=POS-sys GitHubRepositoryId=1324740289 GitHubBranch=main GitHubEnvironment=infrastructure
   ```

   The deploy identity needs permission to create the initial OIDC provider and IAM roles. This repository uses immutable OIDC subjects, so the owner and repository IDs must match the GitHub repository. The stack outputs include the role ARNs; use the new runtime outputs for the runtime workflows after updating the stack.
3. **GitHub setup:** keep the `infrastructure` Environment restricted to `main` and require an approver. For the app rollout, create a `production` Environment, restrict it to `main`, and require an approver. Set the infrastructure and runtime repository variables from the bootstrap outputs; runtime workflows require `AWS_REGION`, `AWS_CLOUDFORMATION_DEPLOY_ROLE_ARN`, `AWS_RUNTIME_CLOUDFORMATION_EXECUTION_ROLE_ARN`, `AWS_RUNTIME_DEPLOY_ROLE_ARN`, and `AWS_RUNTIME_BUCKET_NAME`. The runtime deployment role trusts only the immutable repository subject for `production`.
4. **ECR and images (complete):** the ECR stack is deployed and both ARM64 images have been published with immutable tags. Keep using the protected manual workflows for future repository changes and image publication.
5. **Deploy runtime foundation:** after reviewing the runtime template and IAM policies, manually run **Deploy runtime infrastructure** from `main`. It creates one ARM64 EC2 host, a private S3 bucket, CloudWatch logs, and SSM access. There are no inbound Security Group rules; the app is not publicly reachable. This stack has not yet been deployed.
6. **Prepare production configuration:** create the SecureString parameter `/pos-sys/prod/app-env` with the production values shown in [.env.prod.example](./.env.prod.example), using real database and email settings. If migrations are approved, set `MIGRATION_DATABASE_URL` as a secret in the protected `production` GitHub Environment; do not store it in SSM or the repository.
7. **Deploy the application through SSM:** set the production Environment variables, select the immutable image tag, and manually run **Deploy application to EC2** from `main`. Migrations default to off; when enabled, the workflow runs them from the protected GitHub runner before sending the SSM rollout. The host checks backend and Nginx health and restores the previous image on an application health failure. This pilot retains SSM; it does not add CodeDeploy.
8. **Database change:** before enabling migrations, take and verify an independent Neon export, review backward compatibility, and use the direct migration URL. Do not automatically reverse destructive migrations.
9. **Failure and post-deploy:** stop release promotion if health/smoke tests fail. Verify HTTPS, static and private media, Redis, Neon, SES, error rates, and backup age before any public launch. Notify the responsible operator and retain audit logs.

Do not enable public access or treat this as production-ready until manual deployment, rollback, migration, backup/restore, HTTPS, and cost drills have succeeded.

## 8. Backup and recovery

Neon Free's history window and one manual snapshot are not enough to claim a robust recovery plan for POS/finance records.

1. Run a compressed `pg_dump` from the AWS host to a private, versioned S3 backup prefix. Use unique timestamped object names and server-side encryption; limit the instance role to the required backup actions.
2. Determine how the dump's database egress counts against Neon's 5 GB/month allowance. Measure the actual dump and transfer before deciding daily vs. less frequent exports.
3. Alert when a backup is missing/stale, upload fails, storage/transfer approaches a limit, or the database restore fails.
4. Restore the export monthly to an isolated Neon project or test database, verify migrations and representative records, record the elapsed time, and delete test data safely.
5. Keep a documented retention period that meets business and privacy requirements; do not assume S3 lifecycle rules are enabled by default.
6. Before every schema migration, create and verify a recovery export. For important launch changes, run an explicit restore or schema-compatibility check first.

Pilot objectives **after successful drills**, not provider guarantees:

- RPO target up to 24 hours only if measured exports stay within Neon Free limits and are uploaded successfully.
- RTO target up to 4 hours only after a timed rebuild and restore drill.
- If these targets cannot be met without exhausting Free transfer or compute, the system is not ready for production financial data; price a paid Neon tier or another managed database.

## 9. Ordered implementation and launch gates

1. **Latency proof:** compare Ghana-to-London and Ghana-to-Cape Town client paths; compare app-to-Neon timings; record median/p95 and choose regions before creating the permanent Neon project.
2. **Budget proof:** run the AWS Pricing Calculator for the chosen region/instance, include public IPv4, EBS, S3, ECR, CloudWatch, SES, taxes, and FX. Confirm the expected recurring bill has contingency under GHS 500.
3. **App configuration:** implement Neon TLS/pooling/roles, IAM-based AWS storage/email, private media, correct HTTPS proxy/security settings, and production health/readiness endpoints. Run `python manage.py check --deploy`.
4. **Infrastructure:** the OIDC bootstrap and ECR stack are deployed. After reviewing the current runtime template, update the bootstrap with an authorized identity and deploy the EC2/SSM stack through its protected workflow. Do not commit credentials or secret values.
5. **Container:** pin base images/dependencies; build and test ARM64; configure non-root execution and one Gunicorn worker; verify memory under reports, PDFs, imports, and representative concurrent checkout.
6. **Staging:** manually deploy an isolated environment; verify HTTPS/certificate renewal, login, password reset, a test sale, finance upload/download permissions, email delivery, database connectivity, and Redis behavior.
7. **Recovery:** complete a real Neon export to S3, restore it, and record RPO/RTO evidence. Confirm export transfer stays within Free allowance.
8. **Pipeline:** PR checks and OIDC/ECR publishing are in place. Validate the SSM deployment, health gate, and image rollback in a non-public pilot before using it for production releases.
9. **Pilot go/no-go:** approve limited stores only after latency, security, cost, migration, backup, restore, monitoring, and rollback gates pass. Assign an operator for alerts and incident response.

## 10. Monitoring, review, and scale triggers

Start with bounded CloudWatch logs/retention, EC2 status checks, uptime monitoring, AWS billing notifications, Neon usage review, and backup-age alerts. Scrub personal/financial data and credentials from logs. Do not deploy Prometheus/Grafana or ELK on a 2 GiB host for this pilot.

Review weekly during the first month and monthly thereafter:

- EC2 memory/CPU, disk, restarts, request latency and errors.
- Client-to-app and app-to-Neon p50/p95 latency.
- Neon compute hours, storage, transfer, connections, and cold-start frequency.
- S3/ECR/log growth, SES delivery, backup age, and last restore result.
- Actual USD invoice, taxes, FX, and GHS reserve.

Reassess instance size, Neon plan, or architecture when limits are repeatedly approached, p95 exceeds the agreed target, OOMs occur, backup objectives fail, or measured availability is unacceptable. Customer count alone is not a scaling trigger. Keep the single-host limitation visible until redundancy is funded and designed.

## References

- [AWS Regions](https://docs.aws.amazon.com/global-infrastructure/latest/regions/aws-regions.html)
- [Neon regions](https://neon.com/docs/introduction/regions)
- [Neon plans](https://neon.com/docs/introduction/plans)
- [AWS Pricing Calculator](https://calculator.aws/)
- [AWS EC2 pricing](https://aws.amazon.com/ec2/pricing/on-demand/)
- [AWS VPC pricing](https://aws.amazon.com/vpc/pricing/)
- [AWS S3 pricing](https://aws.amazon.com/s3/pricing/)
- [AWS Systems Manager pricing](https://aws.amazon.com/systems-manager/pricing/)

All service availability, limits, and prices must be checked again before purchase. This document proposes deployment work; it does not provision infrastructure or change application configuration.
