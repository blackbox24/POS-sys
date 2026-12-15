# Retail POS SaaS — Refined Technical Specification

## 🧠 Project Context Summary for AI
This project is an enterprise-grade, multi-tenant cloud-hosted Retail POS SaaS platform built with Python (Django 6.0) and PostgreSQL. The application is architected to support three tightly integrated core functional domains:

1.  **POS & Inventory Management (`apps/sales`, `apps/inventory`)**: A robust system handling retail checkouts, real-time inventory tracking, automated SKU generation, product catalog management, and stock replenishment flows (purchase orders).
2.  **SaaS Subscription & Billing (`apps/billings`)**: A multi-tenant subscription engine governing resource and feature limits via tiered billing plans (*Basic / Dev / Pro*). It enforces active subscription status across the system and supports multiple payment methods.
3.  **Financial Management (`apps/finance`)**: A financial suite providing an asset registry, expense ledger, capital project budget tracking, and automated Profit & Loss (P&L) integrations. It bridges inventory purchasing with financial budgeting to ensure fiscal control.

An enterprise-grade, multi-tenant cloud-hosted Point-of-Sale (POS) and inventory management platform for small and medium retail stores. Built on Python (Django) and PostgreSQL, each store operates as an isolated **tenant** subscribing to a tiered billing plan (*Basic / Dev / Pro*) that governs resource and feature limits.

---

## 🛠️ Tech Stack

| Layer | Choice | Details |
| --- | --- | --- |
| **Markup & Styling** | HTML5, Bootstrap 5 | Standard responsive UI layout theme |
| **Backend** | Python 3.13, Django 6.0 | Robust MTV architecture with typing and linting checks |
| **Database** | PostgreSQL | Local development/tests use PostgreSQL; proposed pilot database is Neon Free, pending quota, backup, and latency validation |
| **Frontend Interactivity** | Vanilla JS, Chart.js, DataTables | Real-time charts, dynamic pagination & search |
| **Authentication** | Django Auth & `django-allauth` | Email-based login, RBAC, social logins |
| **Background / Extras** | `django-axes`, `django-redis` | Security rate-limiting, session & cache caching |
| **Proposed Hosting** | AWS | Single EC2 application host, S3, ECR, SES, and Systems Manager for a limited pilot |

## ☁️ Proposed Deployment

The initial deployment plan targets a controlled pilot of approximately five stores, with a monthly infrastructure ceiling of **GHS 500**. The proposed design uses one AWS EC2 host for Nginx, Django/Gunicorn, and Redis, with PostgreSQL on Neon Free. This is a cost-conscious pilot design, **not an implemented or high-availability production deployment**.

London is the initial region candidate for both EC2 and Neon because Neon currently has no Africa region and keeping the application and database in one region avoids an unnecessary database network hop. The final region choice depends on measured end-to-end latency from representative Ghanaian customer networks. Neon Free's compute, storage, transfer, and recovery limits must also be validated before production financial data is used.

The one-time IAM/OIDC bootstrap and ECR stack are deployed, and the backend and Nginx ARM64 images have been published. The current deployment work adds an EC2 runtime foundation and a manual SSM rollout path in [infra/cloudformation/](./infra/cloudformation/) and [.github/workflows/](./.github/workflows/); those runtime resources are not yet deployed. An authorized AWS identity must update the bootstrap before its new runtime roles can be used. The runtime host deliberately has no inbound access, so public HTTPS launch remains blocked pending a domain and TLS design. The pilot keeps SSM rather than adding CodeDeploy. Read the planning documents before provisioning:

- [Deployment strategy and security/CI plan](./DEPLOYMENT_STRATEGY.md)
- [AWS and Neon pilot budget](./BUDGET_ANALYSIS.md)

The root [docker-compose.yaml](./docker-compose.yaml) is for local development with PostgreSQL and Redis. [docker-compose.prod.yaml](./docker-compose.prod.yaml) uses an immutable application image, Neon, and S3-backed files; it intentionally publishes no public ports until a domain/TLS ingress decision is complete.

---

## 🏗️ Architectural Overview & Directory Structure

The project maintains clean separation of concerns using decoupled apps mapped under `apps/`:

* 📂 `apps/users` — Multi-tenant Stores, Profiles, custom email-based `CustomUser` models, and RBAC groups.
* 📂 `apps/billings` — Tier configuration, USSD/Paystack/Manual payments tracking, and sub status management.
* 📂 `apps/inventory` — Product catalog, automated SKU tracking, categories, supplier purchase orders.
* 📂 `apps/sales` — Customer tracking, POS checkout, line items tracking, and Excel reporting engines.
* 📂 `apps/core` — Index welcome views, business intelligence metrics, and dashboard reports.
* 📂 `apps/finance` — Asset registry, expense ledger, capital project budget tracking, and automated P&L integrations.
* 📂 `utils/` — Custom subscription validation decorators, low-stock real-time context processors, and billing tier enums.

---

## ✨ Implemented Core Features

### 1. Multi-Tenancy & Access Control (`apps/users`)

* **Store Isolation**: Fully scoped data models where all records are pinned to the tenant's `Store`.
* **Role-Based Access Control (RBAC)**: Fine-grained permissions enforced across `ADMIN`, `MANAGER`, and `CASHIER` roles.
* **Custom Identity Engine**: Overrides standard Django usernames to implement email-based login flows with custom profile sync.
* **Automated Password Generation**: Securely auto-generates 12-character passwords for newly created users, eliminating manual password assignment.
* **Automated Email Notifications**: Dispatches professional HTML/text welcome emails containing auto-generated credentials and login instructions to new users.
* **Form Password Security**: Intelligently hides the password field on user edit screens to prevent accidental modifications or credential leaks.
* **Secure Admin Password Resets**: Empowers authorized administrators to reset any user's password with a single action, which triggers automatic generation and emailing of the new credentials.
* **Rate-Limited Actions**: Protects critical endpoints like password reset from brute-force attempts using standard rate-limiting decorators (`5/m` limit).
* **Administrative Activity Toggle**: Allows authorized administrators to instantly activate or deactivate user accounts, immediately revoking or restoring access.

### 2. Subscription Engine & Billing (`apps/billings`)

* **SaaS Tiers (`TierConfig`)**: JSON-driven feature flags that define plan capabilities (e.g., PDF export, priority support).
* **Active Sub Enforcement**: Custom `@check_subscription` decorator automatically checks and gates views, redirecting expired stores.
* **Flexible Payments (`Payment`)**: Captures and processes online (Paystack), cellular (USSD), and manual proof-of-payment bank runs.

### 3. Inventory Replenishment (`apps/inventory`)

* **Product Catalog**: Categorized items with automatic custom UUID-based SKU generation, barcodes, and reorder alerts.
* **Stock Replenishment Flow**: Tracks purchase orders (`PurchaseItem`) to automatically adjust product stock quantities and update cost prices when restocking.
* **Low Stock Warning System**: Global `low_stock_processor` context processor raises alert counts on dashboard navigation bars for items matching or falling below `reorder_level`.

### 4. Sales Checkout & Customers (`apps/sales`)

* **POS Checkout Engine**: Creates sales with inline-validated items, decreases product stock levels on-the-fly, and records associated cashier/customer records.
* **Data Reporting**: Generates exportable Excel spreadsheets utilizing Pandas to download sales history.

### 5. Interactive Business Dashboard (`apps/core`)

* **Real-Time Profit & Loss (P&L)**: Computes gross sales, transaction counts, average basket sizes, Cost of Goods Sold (COGS), and net gross profit.
* **Interactive Trend Visualizations**: Filter metrics by Today, This Week, This Month, or custom date ranges using integrated dynamic `Chart.js` charts.

### 6. Financial Management & Inventory Integration (`apps/finance`)

* **Capital Project Lifecycle**: Automated budget reservation, approval workflows, and completion tracking.
* **Asset Registry**: Integrated asset tracking linked to capital projects or converted operational expenses.
* **Automated Accounting**: Database-level triggers ensure budget `reserved_amount` and `used_amount` remain consistent across all CRUD operations.
* **Adaptive Purchase Integration**: Bridges Inventory `Purchase` actions to the Finance module. If a store has `advanced_finance` active, they must select a funding `Budget` which automatically triggers an `Expense` creation and verifies budget limits. For standard tiers, the budget input is hidden and skipped, allowing friction-free restocking.
* **Robust Verification**: Fully tested suite ensuring business logic integrity, form validations, and tenant isolation.

### 7. Invoice & Receipt Generation (`apps/sales`)

* **Semantic Document Engine**: Dynamically generates A4 Invoices for partially-paid credit sales and compact Thermal Receipts for fully-paid transactions.
* **Automated PDF & Emailing**: Uses `WeasyPrint` for high-quality PDF generation and provides integrated email delivery directly from the sales detail interface.
* **Professional Branding**: Dynamically populates store details and transaction-specific branding.

---

## 📊 Database Schema Summary

```markdown
                +---------------+
                |     Store     |
                +-------+-------+
                        |
      +-----------------+-----------------+-----------------+
      |                 |                 |                 |
+-----+-----+     +-----+-----+     +-----+-----+     +-----+-----+
|CustomUser |     |Subscription|     |  Product  |     | Customer  |
+-----+-----+     +-----+-----+     +-----+-----+     +-----+-----+
      |                 |                 |                 |
      |           +-----+-----+     +-----+-----+           |
      |           |TierConfig |     | Category  |           |
      |           +-----------+     +-----------+           |
+-----+-----+                                               |
|  Profile  |                       +-----------+           |
+-----------+                       | Purchase  |           |
                                    +-----+-----+           |
                                          |                 |
                                    +-----+-----+           |
                                    |PurchaseItem|          |
                                    +-----------+           |
                                                            |
                                    +-----------+           |
                                    |   Sale    |<----------+
                                    +-----+-----+
                                          |
                                    +-----+-----+
                                    | SaleItem  |
                                    +-----------+
```

---

## 🚀 Upcoming Roadmap

### In-App Notifications
**Status: UI shell implemented; notification backend planned**

The global topbar includes an accessible notification bell and a responsive dropdown design. The planned notification service will:
- Provide the unread notification count and notification list through a Django context processor.
- Support per-notification and bulk mark-as-read actions.
- Define and wire notification event sources after the notification model and event scope are agreed.

### Security, Support, and Finance Workflow Improvements
**Status: Planned; these features are not implemented yet**

The following specifications describe where to build each feature and the minimum behavior required for a safe first release. Paths marked **new** are proposed files or apps. Every new record or query must be scoped to `request.user.store`; only a Django superuser may intentionally work across stores. UI visibility is not an authorization check: every read and write endpoint must enforce the corresponding permission server-side.

#### 1. Monitor and revoke user sessions

**Where:** Add session views and URLs in `apps/users/views.py` and `apps/users/urls.py`; add a session registry model in `apps/users/models.py`; put session tracking middleware in `apps/users/middleware.py` and register it in `config/settings/base.py`.

**Implementation:**
- Record a session on Django's `user_logged_in` signal, including user, store, creation time, last activity, IP address, user-agent/device summary, and revocation time. Never send a Django session key or cookie value to the browser or include it in logs.
- Update `last_activity` at a bounded interval (for example, once every five minutes), rather than writing to the database on every request.
- Add a **Security & Sessions** page under the user's profile. Show the current device, other active sessions, last activity, and a coarse location/device description; do not claim precise geolocation.
- Let a user revoke an individual other session or all other sessions. Revoke with authenticated, CSRF-protected `POST` requests; support administrators may see/revoke sessions only for users in their own store when granted the relevant session permissions. Superusers may filter across stores.
- Mark the current session as current and require a separate confirmation before ending it. On revocation, invalidate the server-side Django session so the next request cannot continue using it.
- Expire registry rows when their Django sessions expire, and provide a periodic cleanup command if the session backend does not clean them up automatically.

**Acceptance checks:** A revoked session is denied on its next request; one store cannot list or revoke another store's sessions; users cannot revoke their own current session by mistake; session identifiers and credentials never appear in HTML, API responses, or activity details.

#### 2. Record and inspect important activity

**Where:** Create an `apps/audit/` app (**new**) with `models.py`, `services.py`, `middleware.py` or explicit event hooks, `views.py`, `urls.py`, and `admin.py`. Add it to `CUSTOM_APPS` in `config/settings/base.py` and include its URLs in `config/urls.py`. Reuse it for security events, action-permission changes, support triage, and finance setup.

**Implementation:**
- Create an append-only `ActivityEvent` with timestamp, actor (nullable for system actions), store (nullable only for truly global events), action code, target model and ID, outcome, request/correlation ID, and a small JSON metadata allowlist.
- Emit events from the service/view that performs the action, not from a blanket signal that cannot reliably identify intent. Record sign-in/sign-out, failed sensitive actions, session revocation, permission grants/revocations, exports, invoice prints/emails, expense edits/deletes, project approvals, and support status changes.
- Store useful context such as object ID and filters used for an export, but never passwords, session IDs, message contents, complete request bodies, or payment secrets. Minimize IP/user-agent retention and define a retention policy.
- Build an activity page with date range, actor, action, target, and outcome filters; paginate server-side; export only with a separate permission. Users see only their own activity unless their store role and permissions allow store-level review. Superusers can review all stores.
- Prevent ordinary users and the application UI from editing or deleting events. Restrict database/admin access and test store scoping.

**Acceptance checks:** A successful and denied sensitive action is attributable and searchable; events cannot be edited through the app; metadata is redacted; tenant users cannot view another store's events.

#### 3. Require explicit permission for sensitive actions

**Where:** Declare action permissions on the relevant model `Meta.permissions` in `apps/sales/models.py`, `apps/finance/models.py`, and other affected models. Enforce them in `apps/sales/views.py` and `apps/finance/views.py`; show/hide matching controls in the relevant templates; assign default grants in `apps/core/management/commands/seed_users.py`.

**Implementation:**
- Keep object access and action access separate. For example, viewing a sale must not automatically allow printing its invoice, exporting all sales, or emailing a customer.
- Retain the existing `sales.export_sale` permission. Add explicit permissions such as `sales.print_sale`, `sales.email_sale`, and `finance.export_expense`; add corresponding permissions for any additional export/print/mail action when that action is introduced.
- Enforce the permission at the endpoint in addition to subscription feature checks and store ownership checks. A hidden button is only a usability improvement, never a security boundary.
- Use read-only `GET` for authorized document previews/downloads; send email and perform other state-changing actions through CSRF-protected `POST`. Validate recipient and record ownership on the server.
- Add an audit event after each action, including the record/report scope, result, and timestamp, without storing document contents or private mail bodies.
- Update seeded group grants deliberately and include a migration/management-command test so existing users do not silently gain more privileges.

**Acceptance checks:** A user lacking the action permission receives HTTP 403 even when calling the URL directly; an authorized user is still limited to their store and active plan; print, export, and mail permissions can be granted/revoked independently.

#### 4. Add a store-scoped permission assignment page (RBAC)

**Where:** Add permission assignment views and routes in `apps/users/views.py` and `apps/users/urls.py`, plus templates such as `templates/users/permissions.html` and `templates/users/user_permissions.html`. Use Django's existing `Group`, `Permission`, and `CustomUser.user_permissions` relations; record every grant/revoke through `apps/audit`.

**Implementation:**
- Add a **Permissions** entry to team-member administration. Provide a searchable, grouped list by app and resource, with separate view/add/change/delete and explicit action permissions. Explain each sensitive permission in plain language.
- A store administrator may assign permissions only to users whose `store_id` matches the administrator's `store_id`. Querysets and submitted user/permission IDs must both be scoped and validated server-side.
- A superuser may select a store and manage users in that store, or use an explicitly labeled global view. A superuser may not accidentally grant `is_superuser`, `is_staff`, or Django administration access through the ordinary store permission form.
- Keep the existing role groups (`admin`, `manager`, `cashier`) as baseline grants. Show effective access (group grants plus direct grants), and make it clear which access comes from a role versus an individual assignment.
- Require a dedicated permission to manage permissions. Protect grant and revoke operations with POST, CSRF, confirmation for high-impact grants, and an audit record containing grantor, recipient, permission, store, and time.
- Prevent users from granting permissions they do not hold, except for the explicit superuser workflow. Do not expose arbitrary Django permissions; use an allowlist of business permissions.

**Acceptance checks:** Store admins cannot enumerate or modify another store's users; superusers can do so intentionally; direct grants take effect and can be revoked; effective permissions are visible; permission changes are audited.

#### 5. Let users report system flaws

**Where:** Add an issue-reporting feature to the proposed `apps/support/` app (**new**) with `IssueReport` models, forms, views, routes, and templates. Link **Report a problem** from the shared authenticated layout in `templates/apps/adminbase.html`.

**Implementation:**
- Capture a concise title, affected area/page, category, impact/severity, description, reproducible steps, expected result, actual result, and whether the problem blocks work. Capture the current URL and browser/app version as optional context.
- Allow an optional screenshot or attachment with strict file type/size checks, private storage, and access control. Warn users not to include passwords, payment details, customer personal data, or session tokens; never attach full request dumps automatically.
- Track status (`new`, `triaged`, `in_progress`, `fixed`, `wont_fix`), assigned system administrator, timestamps, and internal notes. Keep internal notes hidden from the reporting store.
- Users can submit and view reports from their own store; store administrators can review their store's reports; only superusers can triage and assign reports across stores.
- Send a notification to the system administrators on new submissions and to the reporter when the status changes. Record transitions in the audit log.

**Acceptance checks:** Reports are reliably saved and triaged; attachment access is private; report content is tenant-scoped; internal notes and other stores' reports are not exposed.

#### 6. Provide searchable FAQs

**Where:** Add `FAQCategory` and `FAQ` models, authenticated-user read views, and superuser management in `apps/support/`. Put the help link in the shared navigation and make the FAQ list available from the chat modal.

**Implementation:**
- Store question, answer (sanitized rich text or safe Markdown), category, keywords, sort order, publication state, author, and created/updated timestamps. Optionally mark an FAQ as global or plan-specific.
- Build a responsive help page with category navigation, keyword search, readable answers, and links to the relevant in-app page. Include an empty-search state and a clear next step to contact support.
- Let superusers create, preview, publish, reorder, edit, and archive FAQs. Do not allow arbitrary HTML/script content.
- Optionally collect a lightweight “Was this helpful?” response without exposing one user's feedback to another.

**Acceptance checks:** Draft answers are not visible; published FAQs are searchable on mobile; stored content cannot inject scripts; plan-specific answers respect the user's subscription.

#### 7. Add a WhatsApp-style chat with the system administrator

**Where:** Implement `ChatConversation` and `ChatMessage` in `apps/support/models.py`; message/history/send/read endpoints in `apps/support/views.py` and `apps/support/urls.py`; support-administrator queue in Django admin or a dedicated superuser page. Add the launcher and modal to `templates/apps/adminbase.html` and style/behavior in support templates and static assets.

**Implementation:**
- A store user starts or resumes a private conversation with the system support team. Store the conversation's store and creator, status, assigned superuser, created/updated timestamps, and last-read markers. Each message records conversation, sender, body, timestamp, and read time.
- Only the conversation's store users (under the agreed store-member policy) and authorized superusers may read or send messages. Check conversation ownership on every history, send, and read-receipt request; never trust a conversation ID from the browser.
- Add a fixed, keyboard-accessible floating chat button with an unread badge. On open, show previous messages, date separators, sender identity, timestamps/read status, an accessible composer, loading/empty/error states, and a clear close/minimize control.
- On desktop, use a responsive modal panel; on mobile, use a full-height bottom sheet that preserves message scrolling and keeps the composer above the on-screen keyboard. Scroll to the newest message when appropriate without stealing focus.
- Start with authenticated polling for new messages and read receipts (with bounded frequency and paginated history); introduce WebSockets only if traffic/latency later requires them. Use CSRF-protected message sends, input length limits, rate limits, and safe text rendering. Treat attachments as a separate, secured follow-up.
- Give superusers a queue for unassigned/open conversations, store/search filters, assignment, reply, and close/reopen actions. Notify users about replies without exposing message contents in email or logs.

**Acceptance checks:** A user can close and reopen the modal and still see the same history; another store cannot read the conversation; new messages appear without a full page reload; mobile composer and transcript remain usable; rate-limited or failed sends are clearly reported and not shown as sent.

#### 8. Create finance records through one guided multi-step form

**Where:** Add a finance setup wizard in `apps/finance/wizard.py` with URLs in `apps/finance/urls.py`, dedicated forms/formsets in `apps/finance/forms.py`, and templates under `templates/finance/setup_wizard/`. Reuse the current `Department`, `Budget`, `Vendor`, `CapitalProject`, and `Asset` models and existing finance permissions.

**Recommended step order:**
1. **Departments** — create one or more departments or select existing ones. Validate store-scoped unique department codes.
2. **Budgets** — create one or more budgets for the selected departments with fiscal year, operational/capital type, and positive allocation. Enforce the existing department/year/type uniqueness rule.
3. **Vendors** — add suppliers/payees; this step is independent and may be skipped.
4. **Projects** — add projects and select a department and a budget belonging to that same department. New projects start in `pending`; the wizard must not approve or reserve a project automatically.
5. **Assets** — add assets, optionally linking each to one of the projects created/selected in this store; capture purchase date, initial/current value, useful life, and salvage value.
6. **Review and save** — show every proposed record, parent relationship, budget allocation, and validation warning before the final confirmation.

**Implementation details:**
- Use a visible step indicator, Back/Continue controls, preserved values on validation errors, searchable select fields, and a review screen that works at mobile widths. Allow a user to omit any record type not needed for this setup.
- Keep draft data in the authenticated server-side session or a store/user-owned draft model; never trust client-submitted store IDs. Validate all records again on final submission.
- Save the complete batch in `transaction.atomic()` so an invalid relation or database error cannot leave half the setup behind. Validate that every department, budget, project, and asset belongs to the current store and that each selected project/budget relationship is consistent.
- Respect `add_department`, `add_budget`, `add_vendor`, `add_capitalproject`, and `add_asset` (or equivalent dedicated) permissions; if a user lacks permission for a step, do not offer that creation path. Keep subscription feature gates intact.
- On success, show a summary with links to the created records and emit one audit event per created object (with a shared batch/request ID). Avoid bypassing existing model validation, project approval, or budget recalculation behavior.

**Acceptance checks:** All five record types can be created in one submission when authorized; a user may skip optional types; cross-store or mismatched project/budget selections are rejected; any final-step error rolls back the full batch; pending projects do not appear as approved commitments.

#### Suggested delivery order

1. Define the permission matrix and tenant-access rules, then implement the audit event service so security-sensitive changes are traceable from the start.
2. Implement session registry, session listing/revocation, and session-related audit events.
3. Add action-specific print/export/email checks and the store-scoped permission assignment page; update seeded group grants and tests.
4. Create `apps/support/`, then deliver flaw reports and searchable FAQs.
5. Add the support-administrator chat using the same store-scoping, notifications, and audit conventions.
6. Deliver the finance setup wizard last, reusing the finalized permission and audit services.

Each release should include migrations, permission-denial tests, cross-store isolation tests, mobile/responsive UI checks, and documentation updates. Keep the existing finance creation pages available until the wizard has passed those checks and users can still edit each record through the current workflow.

### Multi-Branch & Multi-Location Store Consolidation
**Status: Planned for Future Release**

We are actively developing multi-location support to enable businesses with multiple storefronts to:
- Manage inventory across separate store locations under a single tenant
- Track stock transfers between branches
- Consolidate sales reporting across all locations
- Implement location-specific pricing and promotions

This feature will be available as an Enterprise-tier upgrade once released.

---

## 🚀 Future Roadmap & Development Priorities

### 1. POS Frontend & User Experience

* **Single-Page Register**: Create an interactive, scanner-compatible cashier terminal using Vanilla JS or React for rapid additions and hotkey checkouts.
* **Offline Support**: Sync sales locally via IndexedDB or Service Workers to support checkouts during internet brownouts.

### 2. Deep Logistics & Supply Chain

* **Inventory Logs**: Maintain structured audits for stock adjustments, damage write-offs, and shrinkage.

### 3. Seamless Payment Integration

* **Automated Webhooks**: Implement background listener scripts to capture automated bank alerts or Paystack webhook callbacks for instant plan activations.
* **Trial Flow**: Add zero-card on-boarding trials to simplify business acquisition.

### 4. Data Integrity

* **Soft Delete Functionality**: Implement logical deletion (soft delete) for all Finance and Inventory records to maintain full historical audit trails and prevent accidental data loss.

### 5. Scalability

* **Server-Side Pagination**: Currently utilizing client-side DataTables for rapid, interactive UX in the Finance module. Will migrate to server-side AJAX pagination if datasets exceed 1,000 records per table to ensure optimal browser performance.

### TODO

[x] Password should be automatically generated when user is created
[x] Send email to the newly created users containing password and login
[x] Remove password field in the edit user
[x] Add reset password permission, feature and set it to admin group
[x] Add email for reset password
[x] Add toggel_activity permission, feature and set it to admin group
[x] Add ratelimit to reset password action

---

## 🔧 Getting Started

### 1. Environment Setup

Create a local `.env` file from the example. The example uses development-only database credentials:

```bash
cp .env.example .env
```

### 2. Install Dependencies

Install the locked dependencies with `uv`:

```bash
uv sync --locked --group dev
```

### 3. Start Local Services and Migrate

```bash
docker compose up --build -d
docker compose exec backend python manage.py migrate
```

The local application is available at `http://127.0.0.1:9000`. Local Compose uses its own PostgreSQL and Redis containers; it does not connect to Neon or AWS.

### 4. Running Tests

With the local PostgreSQL and Redis services running, verify the suite and checks:

```bash
uv run ruff check .
uv run python manage.py check
uv run pytest -q
```
