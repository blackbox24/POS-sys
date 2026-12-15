# POS-SYS Project and Delivery Guide

This is the detailed project context and deployment storyboard. The root [`README.md`](../README.md) is intentionally a short local run guide. Existing planning and stakeholder documents are collected in this `docs/` directory.

**Last verified:** 15 December 2026

## Current status

- PR [#13](https://github.com/blackbox24/POS-sys/pull/13) is merged; its CI verification passed.
- The Render staging Blueprint is in the `main` branch but has **not** been applied. No Render service is live.
- The Neon `staging` branch exists and has the Django schema migrations applied. It was empty when branched; it has no store, user, customer, or finance records.
- GitHub OIDC and ECR foundations are deployed, and ARM64 backend and Nginx images have been published.
- The AWS EC2 runtime/SSM stack is **not deployed**. Production has no public HTTPS ingress; do not treat it as live.
- GitHub has `infrastructure` and `production` Environments, both branch-restricted to `main`. There is no GitHub `staging` Environment; Render owns staging deployment configuration.

## Product and application map

POS-SYS is a Django/PostgreSQL retail point-of-sale and management application. Its main domains are:

| Domain | Main responsibilities |
| --- | --- |
| `apps/users` | Stores, email-based users, profiles, and access roles |
| `apps/sales` | Checkout, customers, sale items, receipts/invoices, and exports |
| `apps/inventory` | Products, categories, stock levels, purchasing, and replenishment |
| `apps/billings` | Subscription tiers, payment records, and subscription state |
| `apps/finance` | Departments, budgets, vendors, spend requests, expenses, projects, and assets |
| `apps/core` | Dashboard, shared views, and health endpoint |

The app is Python 3.13/Django 6, with PostgreSQL, Redis, Bootstrap, and JavaScript-based UI components. Local development uses PostgreSQL and Redis containers. Render staging uses a separate Neon branch and Render Key Value. The planned AWS production runtime uses Neon, private S3, SES, and Redis on one EC2 host.

See [the project specification](PROJECT_SPECIFICATION.md) for the existing feature and product context. The stakeholder documents are drafts; verify product, compliance, customer, pricing, and roadmap claims before external publication.

## CI/CD storyboard: from a code change to production

```mermaid
flowchart TD
    Dev[Developer changes a feature branch] --> PR[Pull request targeting main]
    PR --> CI[ci.yml starts CI]
    CI --> Verify[verify.yml: locked install, lint, checks, tests, image and Compose validation]
    Verify -->|Failure| Fix[Fix code and push another commit]
    Fix --> PR
    Verify -->|Success| Review[Review and merge PR]
    Review --> Main[main]

    Main --> Render[Render tracks main]
    Render --> Stage[Staging deploy when the Blueprint is applied and auto-deploy is enabled]
    Stage --> Test[Smoke-test staging with synthetic data]

    Main --> PublishTrigger[Operator manually dispatches Publish images to ECR]
    PublishTrigger --> PublishVerify[Verification job runs]
    PublishVerify --> Build[Build backend and Nginx for ARM64]
    Build --> ECR[Push immutable sha-commit-run-attempt tags to ECR]

    ECR --> ReleaseTrigger[Operator manually dispatches Deploy application to EC2 from main]
    ReleaseTrigger --> ReleaseVerify[Verification job and production Environment gate]
    ReleaseVerify --> OIDC[GitHub OIDC assumes the scoped AWS production role]
    OIDC --> Migration{run_migrations enabled?}
    Migration -->|Yes| Migrate[Run migrations with the protected direct DB URL]
    Migration -->|No| Bundle[Upload deployment bundle to S3]
    Migrate --> Bundle
    Bundle --> SSM[Send rollout to the EC2 instance using SSM]
    SSM --> Health[Check backend, Nginx, and /health/]
    Health -->|Pass| Live[Record the deployed immutable image tag]
    Health -->|Fail| Rollback[Restore the previous application images]
```

### What each stage does

1. **Pull request:** [.github/workflows/ci.yml](../.github/workflows/ci.yml) invokes the reusable [verification workflow](../.github/workflows/verify.yml). It installs locked dependencies, runs Ruff and Django checks, checks migration drift, runs pytest, builds ARM64 images, validates Nginx, and checks Docker Compose configuration.
2. **Merge to `main`:** CI reports the verification result for the PR; GitHub branch rules determine which checks are required to merge. Render is configured to track `main`; once the Blueprint exists, confirm its auto-deploy setting and test the resulting staging release.
3. **Staging validation:** use only the Neon `staging` branch and synthetic data. Render's startup script applies migrations, collects static files, and starts Gunicorn. Staging uses local ephemeral media, so it is not suitable for real customer uploads.
4. **Publish production images:** `publish-ecr.yml` is manual (`workflow_dispatch`), not an automatic consequence of merging. From `main`, an operator runs it; it verifies the revision and pushes backend and Nginx ARM64 images with immutable tags.
5. **Deploy AWS infrastructure:** the CloudFormation workflows are manual and limited to `main`. The runtime workflow uses the GitHub `infrastructure` Environment and OIDC to create the EC2 runtime resources. This step has not been run for the runtime stack.
6. **Deploy the application:** an operator manually runs `deploy-app.yml` on `main`, selects an immutable ECR tag, and optionally enables database migrations. Migrations default to off and require `MIGRATION_DATABASE_URL` in the `production` GitHub Environment.
7. **Health and rollback:** the SSM deployment checks the app and Nginx. If application health fails, it attempts to restore the previous app images. A database migration is not automatically reversed.

**This is controlled continuous delivery, not automatic production deployment.** Render can deploy from `main` when configured to do so; AWS production image publishing and deployment are deliberately manual.

## Infrastructure storyboard

### Environments at a glance

| Environment | Platform and branch | Data/services | Deployment control | Status |
| --- | --- | --- | --- | --- |
| Local development | Docker Compose | Local PostgreSQL and Redis | Developer starts Compose | Ready |
| Staging | Render, tracks `main` | Neon `staging` branch; private Render Key Value; ephemeral app media | Render Blueprint and auto-deploy setting | Config merged; Blueprint not applied |
| Production target | AWS `eu-west-2`, `main` | Neon production database, private S3, SES, EC2-hosted Redis | Manual GitHub Actions workflows; OIDC and SSM | EC2 runtime not deployed |

The GitHub `infrastructure` and `production` Environments each allow deployments from `main`. Current GitHub configuration has branch rules but no required-reviewer rule. AWS role and region values use Actions variables; no long-lived AWS access key is used. Do not put staging DB URLs in GitHub or production URLs in Render.

### Logical architecture

```mermaid
flowchart LR
    Staff[Store staff browser]

    subgraph Staging[Staging — Render, not yet provisioned]
        RenderTLS[Render HTTPS edge]
        RenderApp[Django web service<br/>config.settings.staging]
        RenderRedis[Private Render Key Value]
        NeonStage[(Neon staging branch<br/>schema only; no data yet)]
        Staff --> RenderTLS --> RenderApp
        RenderApp --> RenderRedis
        RenderApp --> NeonStage
    end

    subgraph Production[Production target — AWS, EC2 not deployed]
        Domain[Domain and TLS edge<br/>not configured]
        Nginx[Nginx container]
        Django[Django/Gunicorn<br/>config.settings.prod]
        Redis[Private Redis container]
        NeonProd[(Neon production PostgreSQL)]
        S3[(Private S3<br/>media and backups)]
        SES[Amazon SES]
        EC2[EC2 runtime host<br/>not deployed]
        Staff -. future public HTTPS .-> Domain -.-> Nginx --> Django
        EC2 --> Nginx
        Django --> Redis
        Django --> NeonProd
        Django --> S3
        Django --> SES
    end

    subgraph Delivery[Delivery control plane]
        GitHub[GitHub Actions on main]
        OIDC[GitHub OIDC roles]
        ECR[Amazon ECR]
        CFN[CloudFormation]
        SSM[AWS Systems Manager]
        GitHub --> OIDC
        OIDC --> ECR
        OIDC --> CFN
        OIDC --> SSM
        ECR --> Nginx
        ECR --> Django
        CFN --> EC2
        SSM --> EC2
    end
```

### Infrastructure scenes

| Scene | Story | Guardrail / current state |
| --- | --- | --- |
| 0 — Establish trust | An authorized AWS identity creates/updates the GitHub OIDC bootstrap. GitHub receives scoped role ARNs as variables. | No static AWS keys in GitHub; bootstrap and ECR foundations exist. |
| 1 — Build confidence | A pull request runs CI before merge to `main`. | CI reports results; repository branch rules determine which checks are required to merge. |
| 2 — Prove staging | Render builds the Docker service from `main`; it connects to the Neon `staging` branch and private Redis. | No production URL or real customer data; Blueprint still needs to be applied. |
| 3 — Create runtime | The manual infrastructure workflow assumes the `infrastructure` role and applies CloudFormation. | EC2 runtime stack has not been deployed; security group ingress is intentionally empty. |
| 4 — Publish release | The manual ECR workflow builds and publishes immutable ARM64 backend and Nginx images. | Deployments use the exact image tag, not a mutable `latest` tag. |
| 5 — Promote to production | The manual application workflow assumes the `production` role and delivers a bundle through S3/SSM. | Production uses separate settings, Neon credentials, and S3. Public HTTPS is blocked pending domain/TLS. |
| 6 — Recover safely | Health checks determine whether to keep the new app image or restore the previous image. | App rollback does not undo a database migration; backups and restore drills are required. |

## Apply the Render staging Blueprint

1. In Render, create a Blueprint from `blackbox24/POS-sys`, branch `main`, file `render.yaml`.
2. When prompted, use connection URLs for Neon branch `staging` only:
   - Runtime `DATABASE_URL`: pooled URL from `neon connection-string staging --pooled --ssl require`.
   - `MIGRATION_DATABASE_URL`: direct URL from `neon connection-string staging --ssl require`.
3. Keep the generated `SECRET_KEY`; let the Blueprint connect `REDIS_URL` to the private Key Value service.
4. Sync the Blueprint. The service startup applies migrations, collects static files, and launches Gunicorn.
5. Confirm the Render health check at `/health/`, then create a staging admin and seed synthetic store, user, inventory, and finance records before functional testing.

Do not paste connection strings into chat, commit them, or reuse the production branch. Render's free web service may sleep when idle; free Key Value is small and non-persistent, and media on the app filesystem is ephemeral. Recheck Render's current limits before relying on them.

## Production readiness gates

- Deploy and validate the EC2 runtime stack; keep inbound access closed until a domain/TLS ingress design is approved.
- Complete staging smoke tests, migration review, and a production-safe data/backup plan.
- Configure and verify the production Neon runtime and migration URLs separately.
- Add `MIGRATION_DATABASE_URL` to the protected `production` Environment before enabling the optional migration input.
- Test private S3 access, SES sender verification, health checks, rollback, backup restore, and cost alarms.
- Add required reviewers to GitHub `infrastructure`/`production` Environments if human approval gates are required.
- Do not deploy the EC2 runtime or expose production publicly until explicitly approved.

## Documentation map

- [Deployment strategy, security controls, and rollout steps](DEPLOYMENT_STRATEGY.md)
- [AWS and Neon budget assumptions](BUDGET_ANALYSIS.md)
- [Original product specification and roadmap](PROJECT_SPECIFICATION.md)
- [Stakeholder documentation draft](STAKEHOLDER_DOCUMENTATION.md)
- [Stakeholder response draft](STAKEHOLDER_RESPONSE.md)
- [Short local run guide](../README.md)
