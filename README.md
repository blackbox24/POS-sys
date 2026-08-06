# Retail POS SaaS — Refined Technical Specification

## 1. Overview

A multi-tenant, cloud-hosted Point-of-Sale (POS) and inventory management system for small retail stores. Each store/business is a separate **tenant**, subscribing to a billing plan (Basic / Dev / Pro) that gates feature limits (e.g., number of employees, items, or locations).

## 2. Tech Stack

| Layer | Choice |
| --- | --- |
| Markup/Styling | HTML5, Bootstrap 5 (layout/components), Tailwind CSS (utility styling/theming) |
| Backend | PHP (suggest a lightweight framework such as Laravel or Slim rather than raw PHP, for routing, ORM/migrations, and auth scaffolding) |
| Database | MySQL 8+ |
| Frontend interactivity | Vanilla JS or Alpine.js for lightweight reactivity; Chart.js for dashboard visualizations |
| Auth | Session or token-based (Laravel Sanctum/JWT) with RBAC middleware |

> Note: Combining Bootstrap and Tailwind in one project is workable but redundant — both provide grid/utility systems and can conflict in specificity. Recommend picking one (Tailwind gives more control for a custom SaaS look) and using the other only if a component library (e.g., Bootstrap modals/offcanvas) is specifically needed for speed.

## 3. Key Gaps in the Original Schema

- No **tenant/store isolation** — a SaaS product needs every business-scoped table tied to a `store_id`, not just `user_id`, so employees under the same store share inventory/sales data.
- `Sales` had `sale_items.id` as a field of itself, and no `id`, `total`, `cashier_id`, or `payment_method`.
- `Sale_items` had no `id` or `sale_id` to link back to its parent sale.
- No `roles` structure — `role` as a free string doesn't scale for permission checks.
- No barcode/SKU field — needed for handheld scanner support.
- No supplier tracking on `Purchases`.
- No stock-movement/audit trail (useful for shrinkage/adjustment tracking).
- `Billing`/`Subscription` relationship and status fields were incomplete (no plan pricing, no active/expired state).

## 4. Refined Database Schema

```sql
-- Tenants (each store/business subscribing to the SaaS)
stores
- id (PK)
- name
- address
- phone
- created_at, updated_at

-- Roles (fixed set, referenced by users)
roles
- id (PK)
- name              -- admin, manager, cashier
- description

users
- id (PK)
- store_id (FK -> stores.id)
- role_id (FK -> roles.id)
- first_name
- middle_name (nullable)
- last_name
- email (unique)
- telephone
- password_hash
- status              -- active, suspended
- created_at, updated_at

billing
- id (PK)
- store_id (FK -> stores.id)
- package             -- BASIC, DEV, PRO
- price
- created_at, updated_at

subscriptions
- id (PK)
- billing_id (FK -> billing.id)
- status              -- active, expired, cancelled
- date_start
- date_renew
- created_at, updated_at

items
- id (PK)
- store_id (FK -> stores.id)
- created_by (FK -> users.id)
- sku / barcode (unique per store, indexed for scanner lookup)
- name
- category (nullable)
- quantity
- reorder_limit       -- low-stock threshold ("limit" renamed for clarity)
- unit_price           -- selling price
- cost_price
- created_at, updated_at

suppliers
- id (PK)
- store_id (FK -> stores.id)
- name
- contact_info

purchases
- id (PK)
- store_id (FK -> stores.id)
- item_id (FK -> items.id)
- supplier_id (FK -> suppliers.id, nullable)
- user_id (FK -> users.id)     -- who recorded the purchase
- unit_price
- quantity
- total_cost           -- unit_price * quantity
- created_at, updated_at

sales
- id (PK)
- store_id (FK -> stores.id)
- cashier_id (FK -> users.id)
- customer_name (nullable)
- subtotal
- discount
- tax
- total
- payment_method       -- cash, card, mobile money
- status               -- completed, void, refunded
- created_at, updated_at

sale_items
- id (PK)
- sale_id (FK -> sales.id)
- item_id (FK -> items.id)
- quantity
- unit_price_at_sale
- line_total

stock_movements        -- audit trail for adjustments/shrinkage
- id (PK)
- item_id (FK -> items.id)
- user_id (FK -> users.id)
- type                 -- sale, purchase, adjustment, return
- quantity_change       -- signed
- reference_id          -- sale_id or purchase_id
- created_at
```

## 5. Functional Requirements

**Authentication & RBAC**

- Login/logout, password reset via email, session timeout.
- Roles: **Admin** (full access, billing, user management), **Manager** (inventory, reports, no billing), **Cashier** (sales/checkout only).
- Middleware-enforced route/permission guards, not just UI hiding.

**Inventory Management**

- CRUD for items with SKU/barcode, price, cost, quantity, reorder threshold.
- Low-stock alerts when quantity ≤ reorder_limit.
- Barcode scan-to-add (handheld scanners act as keyboard-wedge input — ensure item search/add fields auto-focus and submit on Enter).

**Sales / Checkout**

- Scan or search items into a cart, apply discounts/tax, multiple payment methods.
- Generate a printable/emailable receipt.
- Void/refund flow (admin/manager approval).

**Purchasing**

- Record stock intake from suppliers, auto-increment item quantity, track cost history.

**Dashboard**

- KPI cards: today's sales, revenue, profit margin, low-stock items, top-selling items.
- Charts: sales trend (daily/weekly/monthly line chart), revenue by category (pie/bar).
- Recent transactions table (last N sales, clickable for detail).
- Recent purchases table.
- Date-range filter for all widgets.

**SaaS / Billing**

- Store signup creates a `stores` row + first admin `user` + trial or selected `billing` package.
- Plan limits enforced (e.g., Basic = 1 store, limited users; Pro = multi-user, more items).
- Subscription renewal reminders based on `date_renew`.

**Responsive / Device Support**

- Bootstrap/Tailwind responsive breakpoints for tablet (checkout screen) and desktop (admin dashboard).
- Large touch targets on the sales screen for tablet use.
- Barcode scanner compatibility (HID input, no special driver needed).

## 6. Suggested Build Order

1. Multi-tenant auth + roles (stores, users, roles).
2. Item CRUD + inventory.
3. Sales/checkout flow + sale_items.
4. Purchases + suppliers.
5. Dashboard with KPIs/charts.
6. Billing/subscription + plan-limit enforcement.
