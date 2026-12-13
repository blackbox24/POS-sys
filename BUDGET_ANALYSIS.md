# POS-SYS Budget and 12-Month Cost Plan

**Reviewed:** 9 December 2026
**Monthly infrastructure ceiling:** GHS 500
**Forecast period:** December 2026 to November 2027
**Status:** Planning model, not an invoice or a customer-growth guarantee

## Executive decision

Start with a **small, measured pilot**, not the previous documents' unverified “50-80 concurrent users” architecture:

- One DigitalOcean Basic Droplet, 1 vCPU / 2 GiB RAM: **USD 12/month**.
- PostgreSQL and Redis on that VPS for the pilot, isolated on a private Docker network.
- Weekly DigitalOcean Droplet backups: **20% of Droplet price, or USD 2.40/month**.
- Cloudflare R2 for media and encrypted off-site database backups. Budget for **250 GB total stored** at the announced post-15-March-2027 rate: approximately **USD 4.44/month** after its 10 GB monthly free allowance. If actual total storage is at or below 10 GB and operation allowances, storage and request charges may be zero.
- Reserve **USD 1/month** toward an assumed USD 12 annual domain renewal. Confirm the registrar's renewal quote before purchase.
- Use a **GHS 13/USD planning exchange rate** and a separate **3% card/payment conversion allowance**. These are budgeting assumptions, not a quoted bank rate.

| Pilot planning line | USD/month |
|---|---:|
| 2 GiB Droplet | 12.00 |
| Weekly Droplet backup | 2.40 |
| R2, 250 GB planning storage after free allowance | 4.44 |
| Domain sinking fund (assumed USD 12/year) | 1.00 |
| **Planning subtotal** | **19.84** |
| 3% currency/payment allowance | 0.60 |
| **Budgeted in USD** | **20.44** |
| **Budgeted in GHS at 13/USD** | **GHS 266/month** |
| **Headroom against GHS 500** | **GHS 234/month** |

This estimate assumes the 250 GB includes both uploaded media and database backups, and that backup volume/request counts stay within the R2 free allowances or modest usage. It excludes tax, payment processor fees, paid support, staff, customer acquisition, email attachments, and exceptional data-transfer or recovery charges. Check actual billing dashboards monthly.

**Important decision trade-off:** A one-VPS pilot is the lowest-cost option, but it is a single point of failure and requires us to patch and operate PostgreSQL. It is suitable only after the deployment blockers and backup/restore gates in [DEPLOYMENT_STRATEGY.md](./DEPLOYMENT_STRATEGY.md) are closed. If the risk is unacceptable, choose the managed-database alternative below and accept the much smaller budget buffer.

## What was wrong with the previous estimate

1. **The two planning documents conflict.** The old budget recommends a 4 GiB VPS with local PostgreSQL; the deployment document prices a 2 GiB VPS plus managed PostgreSQL. The repository's [docker-compose.yaml](./docker-compose.yaml) currently defines a local Postgres service as well as Redis, so the intended production database was not unambiguous.
2. **The USD/GHS rate of 15 was stale for this review.** On 9 December 2026, a published mid-market quote was about GHS 11.90/USD. We use 13/USD for planning to allow for provider/card spreads; actual settlement rates and fees must be checked on the card or bank statement.
3. **“AWS S3, 250 GB = USD 5” is not a reliable all-in estimate.** At the cited S3 Standard storage rate of USD 0.023/GB-month, 250 GB is about USD 5.75 for storage before requests and possible egress. AWS's free data-transfer allowance is account/eligibility dependent and should not be assumed for this business.
4. **Droplet backups are not free.** DigitalOcean currently prices weekly Droplet backups at 20% of Droplet cost and daily backups at 30%. A snapshot alone is not an independent database backup or a tested recovery plan.
5. **Customer-count and concurrency claims were unsupported.** Capacity must be measured with representative load testing and real production telemetry; “50 customers” does not predict traffic.
6. **Revenue/profit figures were presented as if guaranteed.** Hosting-only break-even is not business profitability. It excludes payment costs, taxes, refunds, support, salaries, marketing, and failed/late collections.
7. **Managed PostgreSQL is not automatically highly available or auto-scaling at the entry price.** DigitalOcean's entry Standard PostgreSQL plan is a single-node plan; do not describe it as HA or automatic performance scaling.

## Current price inputs and conversion assumptions

Prices below were checked on 9 December 2026. Cloud provider prices can change; confirm them in the provider calculator immediately before purchase.

| Resource | Current reference price | Planning treatment |
|---|---:|---|
| DigitalOcean Basic Droplet, 1 vCPU / 2 GiB | USD 12/month | Pilot application + local database/cache; load-test first |
| DigitalOcean Basic Droplet, 2 vCPU / 4 GiB | USD 24/month | First compute upgrade |
| Weekly Droplet backups | 20% of Droplet price | USD 2.40/month on USD 12; USD 4.80 on USD 24 |
| DigitalOcean Standard PostgreSQL, entry, 1 GiB | Starts at USD 15/month; current listing approximately USD 15.15 | Separate managed-DB scenario; single node, not HA |
| DigitalOcean Spaces | USD 5/month | Includes 250 GiB storage and 1 TiB outbound transfer |
| AWS S3 Standard, us-east-1 | USD 0.023/GB-month storage | 250 GB is USD 5.75 before requests/egress |
| Cloudflare R2 Standard | 10 GB-month free; then current announced USD 0.0185/GB-month after 15 March 2027 | 250 GB total means about 240 GB billed, or USD 4.44/month, before operations |
| Domain | USD 12/year is an assumption only | USD 1/month sinking fund; verify renewal, tax, and privacy fees |
| Currency planning rate | GHS 13 per USD | Stress-test GHS 15/USD; add separate 3% payment conversion allowance |

Cloudflare has announced an R2 Standard rate change from USD 0.015 to USD 0.0185/GB-month for relevant accounts beginning 15 March 2027. The forecast uses the higher rate from the start to avoid depending on a temporary price. The 10 GB free storage allowance and free egress are subject to the published plan terms and may change. Cloudflare R2 may reduce costs if current media use is low, but adds a second provider and requires production storage tests.

### Currency sensitivity for the pilot

Using the USD 19.84 planning subtotal plus a 3% payment allowance:

| Exchange assumption | Approx. monthly GHS cost | Headroom under GHS 500 |
|---:|---:|---:|
| GHS 11.90/USD published mid-market reference | GHS 243 | GHS 257 |
| **GHS 13/USD planning rate** | **GHS 266** | **GHS 234** |
| GHS 15/USD stress case | GHS 307 | GHS 193 |

The mid-market figure is not the rate our bank/card will necessarily settle. The 3% allowance is an estimate, not a fee quote. Recalculate this table against the actual monthly exchange rate and provider invoice.

## Cost-cutting decisions and trade-offs

| Decision | Expected saving or control | Pros | Cons / risks | Recommendation |
|---|---|---|---|---|
| Keep pilot PostgreSQL on the existing VPS instead of buying entry managed PostgreSQL | Avoids about USD 15.15/month (about GHS 197 at planning rate before fee allowance; about GHS 203 with the 3% allowance) | Largest direct saving; current Compose already has a database service; no separate DB bill | VPS outage takes app and DB offline; patching, tuning, monitoring and restore become our job; shared RAM/CPU; one host can be compromised | **Pilot only**, with encrypted off-site daily dumps, weekly host backup, restore drills, and an upgrade trigger |
| Start at 2 GiB instead of 4 GiB compute | Saves USD 12/month (about GHS 156 at planning rate before fee allowance; about GHS 161 with the 3% allowance) | Lowest compute cost; suitable for a low-volume, measured pilot if memory allows | Tight memory for Django, PostgreSQL, Redis, Nginx, Pandas/WeasyPrint; current Dockerfile starts three Gunicorn workers; OOM and latency risk | Start here only after reducing worker count for pilot and passing load/memory tests; otherwise use 4 GiB |
| Use R2 instead of AWS S3 or Spaces | Up to USD 5/month if combined media+backup storage remains within R2 free allowance; around USD 0.56/month less than Spaces at 250 GB after announced R2 pricing | Zero egress fees; low early-stage cost; compatible with S3 APIs | Adds a provider; plan pricing changes in March 2027; settings, signed/private files, lifecycle and restore need testing | Measure actual bucket size and downloads first. Use R2 only after compatibility/security/restore tests |
| Use Spaces instead of AWS S3 | At 250 GB, about USD 0.75/month storage saving over S3 Standard before request/egress charges; includes 1 TiB outbound transfer | Same provider as VPS, predictable base price, included CDN and transfer allowance | Minimum USD 5/month even if usage is tiny; S3-compatible endpoint changes and private media behavior need tests | Prefer if we want predictable billing and one-provider operations, not as a guaranteed large saving |
| Avoid paid observability at launch | Keeps recurring spend low | Free OS/provider metrics and structured app logs can be sufficient for pilot | Slower diagnosis; free vendor tiers have limits and may collect sensitive data | Start with provider alerts, uptime checks and error logs; add a paid product only when its value is clear |
| Avoid a load balancer / second application server until metrics justify it | Avoids at least tens of USD/month | No idle duplicate compute | One-host outage and deployment downtime remain | Do not buy yet; first improve backups, deployment rollback and measured capacity |

**Storage cost decision:** Do not move files just to save a theoretical USD 0.75. First measure current storage size, monthly requests, outbound GB, and whether any uploaded files contain private data. The old deployment document's instruction to make the whole bucket public is unsafe for payment proofs or other user uploads. Keep user media private; serve public static assets separately or with narrowly scoped access.

## 12-month operating forecast

This table uses the **GHS 266/month planning cost**, including a conservative 250 GB R2 storage allowance, weekly Droplet backups, domain accrual, FX planning rate, and the 3% fee reserve. It assumes infrastructure stays at the pilot tier for all 12 months. A scale upgrade changes the relevant months' cost; see the decision triggers below.

Revenue scenarios are examples, not predictions. They assume each new customer pays the **Starter POS monthly price of GHS 400**, no churn, no discounts, successful collections, and no payment fees/tax. The prices match the current seed data in `apps/core/management/commands/seed_tier.py`. The annual price is GHS 4,000, so annual-billing recognized monthly revenue is GHS 333.33/customer rather than GHS 400; upfront cash receipts should not be mistaken for monthly recurring revenue.

| Month | Slow case active customers | Slow revenue | Base case active customers | Base revenue | Stretch active customers | Stretch revenue | Infra budget | Base hosting contribution |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Dec 2026 | 0 | GHS 0 | 0 | GHS 0 | 0 | GHS 0 | GHS 266 | -GHS 266 |
| Jan 2027 | 0 | GHS 0 | 1 | GHS 400 | 2 | GHS 800 | GHS 266 | GHS 134 |
| Feb 2027 | 0 | GHS 0 | 2 | GHS 800 | 4 | GHS 1,600 | GHS 266 | GHS 534 |
| Mar 2027 | 1 | GHS 400 | 3 | GHS 1,200 | 6 | GHS 2,400 | GHS 266 | GHS 934 |
| Apr 2027 | 1 | GHS 400 | 4 | GHS 1,600 | 8 | GHS 3,200 | GHS 266 | GHS 1,334 |
| May 2027 | 1 | GHS 400 | 5 | GHS 2,000 | 10 | GHS 4,000 | GHS 266 | GHS 1,734 |
| Jun 2027 | 2 | GHS 800 | 6 | GHS 2,400 | 12 | GHS 4,800 | GHS 266 | GHS 2,134 |
| Jul 2027 | 2 | GHS 800 | 7 | GHS 2,800 | 14 | GHS 5,600 | GHS 266 | GHS 2,534 |
| Aug 2027 | 2 | GHS 800 | 8 | GHS 3,200 | 16 | GHS 6,400 | GHS 266 | GHS 2,934 |
| Sep 2027 | 3 | GHS 1,200 | 9 | GHS 3,600 | 18 | GHS 7,200 | GHS 266 | GHS 3,334 |
| Oct 2027 | 3 | GHS 1,200 | 10 | GHS 4,000 | 20 | GHS 8,000 | GHS 266 | GHS 3,734 |
| Nov 2027 | 3 | GHS 1,200 | 11 | GHS 4,400 | 22 | GHS 8,800 | GHS 266 | GHS 4,134 |
| **12-month total** | — | **GHS 7,200** | — | **GHS 26,400** | — | **GHS 52,800** | **GHS 3,192** | **GHS 23,208 base** |

“Hosting contribution” is revenue less only the infrastructure budget. It is **not profit** and excludes payment provider fees, taxes, refunds, salaries, marketing, customer support, legal/accounting, and product development. The slow/base/stretch customer counts are planning scenarios. Replace them every month with actual active paid stores, churn, collection success, and ARPA.

### Hosting-only break-even at current prices

Against the GHS 266 pilot planning cost:

| Tier | Monthly price | Annual price | Monthly equivalent of annual plan | Customers to cover GHS 266/month (monthly billing) |
|---|---:|---:|---:|---:|
| Starter POS | GHS 400 | GHS 4,000 | GHS 333.33 | 1 |
| Professional | GHS 850 | GHS 8,500 | GHS 708.33 | 1 |
| Enterprise | GHS 1,800 | GHS 18,000 | GHS 1,500 | 1 |

At the GHS 466 managed/4 GiB reference case below, two Starter monthly customers are needed to cover infrastructure. One Professional or Enterprise monthly customer covers only infrastructure, not the business's full operating costs.

### Monthly cost forecast by month

Under the recommended pilot assumption, plan for **GHS 266/month in every month** (about GHS 3,192 for 12 months). This is an accrual model, not equal monthly invoices: domain renewal is charged annually; storage and FX vary; R2 storage may be free below 10 GB; and backup usage depends on the VPS. Set aside GHS 266 in a separate infrastructure reserve monthly. Do not spend the unused GHS 234 as if it were guaranteed profit.

## Alternative architectures and annualized costs

All GHS estimates use the GHS 13/USD planning exchange rate and 3% fee allowance. Domain is USD 12/year. Object storage uses the 250 GB planning case.

| Architecture | Estimated USD/month | Estimated GHS/month | Estimated GHS/year | Assessment |
|---|---:|---:|---:|---|
| **2 GiB VPS + local PostgreSQL/Redis + weekly VPS backup + R2 + domain** | **19.84** | **266** | **3,192** | Lowest viable pilot budget; resource and single-host risks; requires off-site DB backups |
| 2 GiB VPS + local PostgreSQL/Redis + weekly VPS backup + Spaces + domain | 20.40 | 274 | 3,288 | Simpler same-provider storage; reliable fixed storage cost; more than the R2 free-tier case |
| 4 GiB VPS + local PostgreSQL/Redis + weekly VPS backup + Spaces + domain | 34.80 | 466 | 5,592 | Safer memory headroom; leaves only about GHS 34/month before unforeseen charges at planning FX |
| 2 GiB VPS + entry managed PostgreSQL + weekly VPS backup + Spaces + domain | 35.55 | 476 | 5,712 | Less DB operations; only about GHS 24/month headroom; entry DB is single-node and 2 GiB app host remains tight |

For managed PostgreSQL, DigitalOcean lists entry plans around USD 15-15.15/month, with additional storage priced separately. High availability requires a standby and materially increases cost. Confirm the chosen region, storage quota, backup/PITR terms, and current invoice calculator.

## Unexpected costs and risks to budget for

1. **FX and card fees:** USD charges can exceed the mid-market conversion. The GHS 15 stress case for the pilot is about GHS 306/month; the 4 GiB/Spaces case is about GHS 538/month and would exceed the ceiling.
2. **Object storage growth and egress:** Backups, receipts, uploaded payment proofs, images, versioning, and retained/deleted objects add storage. S3 egress and request fees can exceed storage cost. R2's free allowance is shared according to current terms and may change.
3. **Recovery work:** A backup that cannot be restored is not a backup. Allocate engineer time monthly for restore tests; this labor is excluded.
4. **Downtime and lost sales:** One VPS is a single point of failure. A hardware issue, disk exhaustion, accidental deletion, failed deployment, or compromised host can take the entire app offline.
5. **Email deliverability:** Transactional email may require a verified sender/domain, DNS records, reputation warm-up, and troubleshooting. SES email charges are low at small volume, but email setup and support have nonzero labor costs.
6. **TLS/domain renewal:** Domain renewals can jump after promotional periods. The current Nginx config does not itself serve TLS on port 443; certificates and automated renewal need real deployment work.
7. **Logs and monitoring:** Excessive logs can fill disks; paid error-monitoring or uptime tiers may be triggered by event volume. Avoid storing customer data or secrets in telemetry.
8. **Database growth:** Product/catalog indexes, transaction records, user uploads, indexes, backups, and replication all consume storage. Database upgrades may not be reversible/downsizeable without migration.
9. **Business costs:** Payment processing, tax, refunds, chargebacks, support, onboarding, accounting, compliance, and salaries are outside the GHS 500 hosting budget.
10. **Product promises:** Current seeded Enterprise copy promises “Dedicated 24/7 Phone & MoMo Support.” Do not sell that service level until staffing and coverage cost are included in unit economics.

## Monthly financial review checklist

At the end of each month, record actual:

- Provider invoice by service in USD, GHS settlement amount, and applied FX/fee.
- Droplet CPU (average and 95th percentile), memory peak/OOM events, disk usage, network transfer, and uptime.
- Database size, connection count, query latency, slow queries, backup age, and last successful restore test.
- R2/Spaces/S3 bytes, request counts, transfer, storage growth, and private/public access configuration.
- Active paid stores by tier, monthly recurring revenue, annual prepayments deferred across service months, churn, failed payments, refunds, and support time.
- Actual infrastructure cost as a percentage of collected subscription revenue.

Only make a scale purchase after reviewing two or more weeks of production metrics, a representative load test, and the current provider estimate. Customer count alone is not a capacity signal.

## Sources checked

- [DigitalOcean Droplet pricing](https://www.digitalocean.com/pricing/droplets)
- [DigitalOcean PostgreSQL pricing](https://docs.digitalocean.com/products/databases/postgresql/details/pricing/)
- [DigitalOcean Droplet backup pricing](https://docs.digitalocean.com/products/backups/details/pricing/)
- [DigitalOcean Spaces pricing](https://docs.digitalocean.com/products/spaces/details/pricing/)
- [AWS S3 pricing](https://aws.amazon.com/s3/pricing/)
- [Cloudflare R2 pricing](https://developers.cloudflare.com/r2/pricing/)
- [USD/GHS published conversion reference](https://www.forbes.com/advisor/money-transfer/currency-converter/usd-ghs/) (9 December 2026; provider settlement may differ)

Prices and policy changes were checked on 9 December 2026. Re-check the links, applicable taxes, region, account eligibility, and billing currency before committing.
