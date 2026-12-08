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
| **Database** | PostgreSQL | Multi-tenant relational data models |
| **Frontend Interactivity** | Vanilla JS, Chart.js, DataTables | Real-time charts, dynamic pagination & search |
| **Authentication** | Django Auth & `django-allauth` | Email-based login, RBAC, social logins |
| **Background / Extras** | `django-axes`, `django-redis` | Security rate-limiting, session & cache caching |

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

Create a local `.env` file from the example:

```bash
cp .env.example .env
```

### 2. Install Dependencies

Using your preferred Python dependency manager (e.g. `uv` or `pip`):

```bash
uv pip install -r requirements.txt
# Or
pip install -r requirements.txt
```

### 3. Run Migrations & Seed Users

```bash
python manage.py migrate
python manage.py seed_users
```

### 4. Start the Server

```bash
python manage.py runserver
```

### 5. Running Tests

Verify the complete operational status of the suite using pytest:

```bash
pytest
```
