# POS-SYS AWS Pilot Budget

**Reviewed:** 14 December 2026
**Monthly infrastructure ceiling:** GHS 500
**Expected initial scale:** approximately five customer stores
**Status:** planning estimate only; not an AWS quote or deployed architecture
**Related plan:** [DEPLOYMENT_STRATEGY.md](./DEPLOYMENT_STRATEGY.md)

## Executive decision

Plan a small AWS application host in **London (`eu-west-2`)** with Redis on the same host, and use **Neon Free PostgreSQL in London (`aws-eu-west-2`)** for the first five-customer pilot. London is the initial candidate because Neon currently has no Africa region and keeping the app and database in one region avoids an unnecessary cross-region database hop. Validate the choice with latency tests from real Ghanaian customer networks before creating the lasting Neon project: a Neon project's region cannot be changed in place.

The estimate below uses an illustrative 2 GiB AWS Graviton EC2 instance, 20 GB encrypted EBS, a public IPv4 address, small private S3 use for uploads/backups, low-volume SES, ECR/CloudWatch, and an annual domain allowance. The app host runs Nginx, Django/Gunicorn, and Redis. Neon is budgeted at zero **only while the Free-plan allowances are sufficient**.

| Monthly line | Planning allowance (USD) | Notes |
|---|---:|---|
| EC2 Graviton, 2 GiB (always on) | 16-22 | Use `t4g.small` as a sizing candidate; confirm current London Linux price and ARM compatibility in the AWS calculator |
| EC2 ephemeral public IPv4 (no Elastic IP) | 3.65 | Based on USD 0.005/hour for one continuously assigned public IPv4; address may change after stop/start |
| 20 GB encrypted EBS | 1.60-2.50 | Instance root volume; snapshots are additional |
| S3 | 0.25-1.50 | Small private uploads/backups; actual storage, requests, and transfer determine cost |
| ECR and CloudWatch | 0.50-2.50 | Small image retention and low-volume logs/metrics; configure retention |
| SES | 0.10-0.75 | Low email volume; domain verification and deliverability work still required |
| Domain sinking fund | 1.00 | Assumes USD 12/year; verify renewal and taxes |
| Neon Free | 0.00 | Only within its current quotas and Free-plan terms |
| **Planning subtotal** | **23.10-33.90** | Excludes taxes and unusual usage |
| 3% payment/FX allowance | **0.69-1.02** | Estimate, not a quoted bank/card fee |
| **Estimated monthly GHS cost at GHS 13/USD** | **GHS 309-454** | FX conversion applied to subtotal plus allowance |
| **Headroom against GHS 500** | **GHS 46-191** | GHS 46 headroom at the high-cost end |

These are planning ranges, not verified per-resource AWS quotes. Before provisioning, price the selected instance, region, EBS, IPv4, storage, and tax in the [AWS Pricing Calculator](https://calculator.aws/). Do not rely on free-tier eligibility or promotional credits. If the calculator's likely monthly total exceeds **USD 34 before FX/tax**, reduce optional costs or revise the budget before launch.

### Currency sensitivity

Using the estimated USD 23.79-34.92 monthly total after the 3% allowance:

| Planning conversion | Estimated monthly GHS cost | Assessment |
|---:|---:|---|
| GHS 13/USD | GHS 309-454 | Within the ceiling under these assumptions |
| GHS 15/USD | GHS 357-524 | Upper-end case exceeds the ceiling |

Recalculate using the actual card settlement rate, provider tax, and invoice monthly. AWS Budgets and billing alerts notify; they do **not** act as a hard spending cap.

## Neon Free: appropriate for a pilot, with explicit limits

As checked against Neon's published plan documentation on 14 December 2026, Free currently includes:

- 100 compute-unit (CU) hours per project each month, with compute scaling to zero after five minutes idle.
- 1 GB of database storage per project.
- 5 GB of public network transfer per project per month.
- A six-hour history window and one manual snapshot; no scheduled snapshots.

Five stores may fit these limits, but store count alone does not determine usage. Frequent daytime transactions can keep compute active; the first request after idle may experience a cold start. A database export from Neon also consumes public transfer, so measure compressed dump size and monthly export volume against the 5 GB allowance.

Use Neon Free only for the initial controlled pilot if the business accepts the limits and the separate backup/restore procedure below works. Do not promise production-grade point-in-time recovery from the Free history window. Upgrade or reassess before the database reaches 1 GB, sustained activity regularly exhausts compute hours, transfer approaches 5 GB, or the required recovery point is tighter than independently tested exports can meet. Free-plan limits can change; confirm them in the Neon console and official [plan documentation](https://neon.com/docs/introduction/plans).

## Backup, storage, and recovery costs

- Keep S3 buckets private with Block Public Access enabled. Customer receipts, payment proofs, and other financial uploads must not be public.
- Use a separate S3 prefix for database exports, server-side encryption, versioning/retention where affordable, and a least-privilege upload policy. Never store database exports only on the EC2 root disk.
- Run a compressed `pg_dump` from the AWS host to S3 after measuring how the export affects Neon's 5 GB/month transfer allowance. A daily full dump is not automatically suitable: if it would exceed the Free quota, either accept a longer RPO with explicit business approval or budget for a paid database plan.
- State the initial pilot target as **RPO up to 24 hours and RTO up to 4 hours only after a daily export and clean restore drill have passed**. If the Free transfer/compute limits prevent this, the pilot is not ready for production financial data.
- Price S3 and EBS snapshots using actual retained size and lifecycle. The estimate's S3 allowance is for low early usage, not the previous 250 GB assumption.
- Test monthly restoration into an isolated database and record the time, export age, and integrity checks.

Neon's built-in six-hour history and manual snapshot are useful recovery aids, but they are not a substitute for an independently stored, restorable backup. A backup job is not considered successful merely because the command exited zero.

## Cost controls and trade-offs

| Choice | Benefit | Cost or risk | Pilot decision |
|---|---|---|---|
| Neon Free rather than paid PostgreSQL | Avoids an initial database subscription; simple managed Postgres | Strict compute/storage/transfer limits, scale-to-zero cold start, short history, no SLA/private networking | Use for five-customer pilot only after latency and restore tests |
| One EC2 host for Nginx, Django, Redis | Avoids ALB, NAT Gateway, and separate cache costs | Single failure domain; patching and recovery remain our responsibility; 2 GiB RAM is constrained | Start with one Gunicorn worker; load-test reports, PDF generation, and concurrent checkout |
| London application + London Neon | Keeps app/database in the same AWS region; Neon supports London | Ghana-client latency may not be the best available; same-region connection is still over Neon's TLS public endpoint on Free | Benchmark London and Cape Town client paths before final region decision |
| No NAT Gateway or load balancer | Avoids fixed recurring charges; NAT alone can be a material monthly cost | Public app host must be carefully secured; no multi-AZ application failover | One EC2 public IPv4, inbound only 80/443, administration via SSM, outbound restricted as practical |
| Small private S3 use | Durable object storage and independent backup target | Costs depend on storage, requests, retrieval, and transfer; private media access needs app verification | Start with measured use; lifecycle old images/logs/backups |
| SES for outbound mail | Integrated AWS email service and IAM-based access | Sender/domain verification and deliverability setup; volume and data-transfer terms apply | Keep volume low and monitor bounce/complaint rates |

Exclude from the pilot unless a measured need and approved budget justify them: RDS, ElastiCache, NAT Gateway, Application Load Balancer, multi-AZ/second EC2, paid Neon, paid observability, and high-volume CDN delivery. These exclusions reduce cost but also reduce availability and operational guarantees.

## Operational budget review

Record each month:

- AWS invoice by service, account tax, GHS settlement amount, and FX/fees.
- EC2 CPU/RAM, disk, restarts/OOMs, uptime, and EBS snapshot size.
- Neon compute hours, storage, transfer, connection count, latency, and Free-plan warnings.
- S3 bytes, requests, backup age, and restore-test result.
- SES sends, bounces, complaints, and cost.
- Paid active stores, subscription collections, churn, and infrastructure as a percentage of collections.

Set AWS billing notifications at **USD 25 and USD 30**. Treat USD 34/month before taxes and FX as a manual review gate, not a guaranteed cap. Revisit the architecture if the stress-rate conversion, taxes, or actual AWS quote pushes total monthly costs near GHS 500.

## Sources and assumptions

- [Neon pricing and plan limits](https://neon.com/docs/introduction/plans)
- [Neon AWS regions](https://neon.com/docs/introduction/regions)
- [AWS EC2 pricing](https://aws.amazon.com/ec2/pricing/on-demand/)
- [AWS VPC pricing, including public IPv4 and NAT](https://aws.amazon.com/vpc/pricing/)
- [AWS EBS pricing](https://aws.amazon.com/ebs/pricing/)
- [AWS S3 pricing](https://aws.amazon.com/s3/pricing/)
- [AWS Pricing Calculator](https://calculator.aws/)

Neon Free limits were checked against documentation last updated 11 December 2026. Other figures are deliberately labeled planning allowances and require a region-specific AWS estimate. Recheck all rates, taxes, quotas, and product terms before purchase.
