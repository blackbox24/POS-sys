# Retail POS SaaS — Refined Technical Specification

## 1. Overview

A multi-tenant, cloud-hosted Point-of-Sale (POS) and inventory management system for small retail stores. Each store/business is a separate **tenant**, subscribing to a billing plan (Basic / Dev / Pro) that gates feature limits.

## 2. Tech Stack

| Layer | Choice |
| --- | --- |
| Markup/Styling | HTML5, Bootstrap 5 (with standard UI theme) |
| Backend | Python (Django) |
| Database | PostgreSQL |
| Frontend interactivity | Vanilla JS, Chart.js, DataTables |
| Auth | Django Auth (allauth for email/social) |

## 3. Key Features

- **Multi-tenancy**: Store isolation via `Store` model.
- **Role-Based Access Control**: Admins, Managers, Cashiers.
- **Subscription Management**: Tenant-level billing plans (active/inactive check).
- **Inventory Management**:
    - Product categorization.
    - Automated SKU generation.
    - Purchase-based stock replenishment tracking.
- **Sales & Customer Tracking**: Customer records, transaction recording, export permissions.
- **Dashboard**: Dynamic reporting (KPIs, Charts) with date-range query support.

## 4. Database Schema Summary

- **Users/Auth**: `CustomUser` (scoped to `Store`), `Store`.
- **Billings**: `Payment`, `Subscription`, `TierConfig`.
- **Inventory**: `Product`, `Category`, `Purchase`, `PurchaseItem`.
- **Sales**: `Sale`, `SaleItem`, `Customer`.

## 5. Functional Requirements

- **Inventory**: Purchase-based updates to product stock and costs.
- **Sales**: Record transactions associated with customers and cashiers.
- **Dashboard**: Filterable KPIs (Sales, Transactions, P&L) and trend visualization.
- **Security**: Subscription enforcement middleware/decorator for sensitive actions.

## 6. Build Status

- [x] Multi-tenant auth + roles (Stores, Users).
- [x] Billing/Subscription logic + enforcement.
- [x] Product CRUD + automated SKU/Barcode tracking.
- [x] Purchase management with stock replenishment.
- [x] Dashboard with date-range queries + visualization.
- [x] Customer management + Sale associations.
