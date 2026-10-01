# Architecture

This document explains how the current foundation is put together and, more importantly, how
future business modules (Parties, Items, Sales, Purchases, Payments, Expenses, Inventory,
Reports) should be added without destabilizing what already exists.

## 1. High-level shape

```
┌─────────────────────┐        JSON over HTTPS         ┌──────────────────────┐
│   React SPA          │  ───────────────────────────▶  │   Django + DRF API   │
│  (frontend/)          │  ◀───────────────────────────  │   (backend/)          │
└─────────────────────┘        JWT (access + refresh)    └──────────┬───────────┘
                                                                     │
                                                                     ▼
                                                             ┌───────────────┐
                                                             │  PostgreSQL   │
                                                             └───────────────┘
```

The frontend and backend are independently deployable. They only talk to each other over the
`/api/` HTTP surface — there is no shared code, database access, or session state between them.

## 2. Backend architecture

### 2.1 Settings

`config/settings/` is split into:

- `base.py` — everything shared, driven entirely by environment variables (via `django-environ`).
  Nothing sensitive is hard-coded.
- `development.py` — imports `base`, adds the browsable API and console email backend.
- `production.py` — imports `base`, adds HTTPS/HSTS hardening. Every hardening value is itself
  configurable via an environment variable with a safe default.

`manage.py`, `wsgi.py` and `asgi.py` default to `config.settings.development`; deployments should
set `DJANGO_SETTINGS_MODULE=config.settings.production` explicitly.

### 2.2 App layout

```
apps/
├── common/     Shared, cross-cutting code. No business logic lives here.
│   ├── models.py       TimeStampedModel (abstract base: created_at/updated_at)
│   ├── exceptions.py   Unified API error envelope (DRF EXCEPTION_HANDLER)
│   ├── pagination.py   StandardPageNumberPagination
│   ├── permissions.py  HasCompany (see §2.6)
│   └── views.py/urls.py  Health check (`GET /api/health/`)
├── companies/   The tenant model itself (see §2.6). No API of its own yet.
│   └── models.py        Company (id, name, timestamps)
├── users/       Custom user model + authentication endpoints.
│   ├── models.py        User (email-based login, role field, company FK)
│   ├── managers.py       UserManager (create_user/create_superuser)
│   ├── serializers.py    LoginSerializer, LogoutSerializer, UserSerializer
│   ├── services.py       Token issuing/blacklisting logic, kept out of views
│   ├── views.py          Thin DRF views delegating to services/serializers
│   └── urls.py           /api/auth/{login,refresh,logout,me}/
├── settings/    Company-level configuration not owned by one business domain —
│   │            see docs/PAYMENT_TERMS.md. Loads early (right after apps.users,
│   │            before parties/items/sales) so those apps can import it normally.
│   ├── models.py      PaymentTerm
│   ├── services.py    resolve_payment_term, calculate_due_date, default seeding, set-default
│   └── ...
├── parties/     Customers/suppliers. The first real, company-scoped module —
│   │            see docs/DEVELOPMENT_PLAN.md and its own tests for the shape
│   │            every future module (§2.3) should follow.
│   └── ...
├── items/       Products/services/materials — see docs/ITEMS_MODULE.md.
│   └── ...
├── sales/       Sales invoices — see docs/SALES_INVOICE_MODULE.md.
│   ├── models.py      SalesInvoice, SalesInvoiceItem (historical snapshot — §2.7).
│   │                  SalesInvoice.credited_amount sits alongside paid_amount —
│   │                  see docs/CREDIT_NOTE_MODULE.md §8 for why extending (not
│   │                  duplicating) this app's own status/balance logic was the
│   │                  sanctioned move for Credit Notes.
│   ├── services.py    calculate_invoice_totals, invoice numbering, status/finalize/cancel/duplicate,
│   │                  recalculate_paid_amount (Payment In feeds back into an invoice) and
│   │                  recalculate_credited_amount (Credit Notes do — same centralized
│   │                  status function, never a second copy)
│   ├── pdf.py         Real PDF generation (ReportLab), reads Company for the letterhead
│   └── ...
├── purchases/   Purchase bills — see docs/PURCHASE_BILL_MODULE.md. Mirrors apps.sales
│   │            field-for-field; genuinely reuses apps.sales.services.calculate_invoice_totals
│   │            and apps.sales.pdf's formatting helpers rather than duplicating them.
│   ├── models.py      PurchaseBill, PurchaseBillItem (historical snapshot — §2.7)
│   ├── services.py    calculate_bill_totals (wraps apps.sales' calculation engine), bill
│   │                  numbering, status/finalize/cancel/duplicate
│   ├── pdf.py         Real PDF generation (ReportLab), reuses apps.sales.pdf's style constants
│   └── ...
└── payments/    Payment In (docs/PAYMENT_IN_MODULE.md) *and* Payment Out
    │            (docs/PAYMENT_OUT_MODULE.md) — both directions live in this
    │            one app/file-set (mirrors of each other), not two apps.
    ├── models.py      PaymentIn/PaymentInAllocation (-> SalesInvoice) and
    │                  PaymentOut/PaymentOutAllocation (-> PurchaseBill)
    ├── services.py    payment numbering, allocation validation, create/
    │                  receive-or-pay/cancel — for both directions independently
    ├── pdf.py         Real receipt PDFs (ReportLab) for both directions,
    │                  sharing one set of style constants, styled to match apps.sales.pdf
    └── ...
├── expenses/    Direct business expenses — see docs/EXPENSE_MODULE.md. Deliberately
│   │            distinct from Purchase Bills/Payment Out — never creates either.
│   ├── models.py      ExpenseCategory, Expense (DRAFT/RECORDED/CANCELLED — the
│   │                  same 3-state shape as PaymentIn/PaymentOut, not Purchase
│   │                  Bill/Sales Invoice's richer UNPAID/PARTIALLY_PAID/PAID/OVERDUE)
│   ├── services.py    calculate_expense_totals (wraps apps.sales' calculation
│   │                  engine with one synthetic line), expense numbering,
│   │                  record/cancel/duplicate, default category seeding
│   ├── pdf.py         Real PDF generation (ReportLab), reuses apps.sales.pdf's style constants
│   └── ...
├── credit_notes/ Sales-side credit notes against a Sales Invoice — see
│   │            docs/CREDIT_NOTE_MODULE.md. Never a payment; never touches
│   │            Payment In; reduces apps.sales.models.SalesInvoice.credited_amount.
│   ├── models.py      CreditNote, CreditNoteItem (historical snapshot — §2.7),
│   │                  CreditNoteAdjustment (mirrors PaymentInAllocation's shape)
│   ├── services.py    calculate_credit_note_totals (wraps apps.sales' calculation
│   │                  engine, mirrors apps.purchases' own wrapper), credit note
│   │                  numbering, over-credit validation, record/cancel/duplicate
│   ├── pdf.py         Real PDF generation (ReportLab), reuses apps.sales.pdf's style constants
│   └── ...
└── debit_notes/  Purchase-side debit notes against a Purchase Bill — the exact
    │            mirror image of credit_notes — see docs/DEBIT_NOTE_MODULE.md.
    │            Never a payment; never touches Payment Out; reduces
    │            apps.purchases.models.PurchaseBill.debited_amount. Its eligible-
    │            amount rule deliberately differs from Credit Note's own (it
    │            subtracts Payment Out already made — see that doc's §7).
    ├── models.py      DebitNote, DebitNoteItem (historical snapshot — §2.7),
    │                  DebitNoteAdjustment (mirrors CreditNoteAdjustment's shape)
    ├── services.py    calculate_debit_note_totals (wraps apps.sales' calculation
    │                  engine), debit note numbering, over-adjustment validation,
    │                  record/cancel/duplicate
    ├── pdf.py         Real PDF generation (ReportLab), reuses apps.sales.pdf's style constants
    └── ...
```

**Why a `common` app exists:** every future business app will want timestamped models, the same
error envelope, and the same pagination — putting them in one place now avoids duplicating this
logic per-module later.

**Why `services.py` exists per app:** views should only translate HTTP ↔ Python. Anything with
actual business rules (token issuance, and later: computing an invoice's outstanding balance,
applying a payment against multiple invoices, etc.) belongs in a `services.py` module that a view
calls into. This keeps views testable-by-inspection and keeps business logic reusable from
management commands, Celery tasks, or other services without duplicating it.

### 2.3 Adding a new business module (backend)

1. `python manage.py startapp <module>` inside `apps/`, then adjust its `AppConfig.name` to
   `apps.<module>` (matching the existing apps) and add it to `LOCAL_APPS` in
   `config/settings/base.py`.
2. Models: subclass `apps.common.models.TimeStampedModel` where useful. Add real database
   constraints (`unique_together`, `CheckConstraint`, `db_index=True` on foreign keys/lookup
   fields) as the schema stabilizes — don't defer this to "later" once data exists.
3. Serializers: all validation lives here, not in views.
4. Services: anything beyond straightforward CRUD (e.g. "creating a sales invoice should also
   decrement inventory") goes in `services.py` and is called from the view.
5. Views: use DRF generic views/viewsets. Keep them thin — a few lines calling a serializer and/or
   a service function.
6. URLs: give the app its own `urls.py`, then register it in `config/api_urls.py`, e.g.:
   ```python
   path("parties/", include("apps.parties.urls")),
   ```
7. Migrations: `python manage.py makemigrations <module>` and commit the generated files.
8. Tests: mirror `apps/users/tests/test_auth_api.py` — hit the endpoints through DRF's
   `APITestCase`, don't just unit-test serializers in isolation.

### 2.4 Error handling contract

`apps/common/exceptions.api_exception_handler` is installed as DRF's global
`EXCEPTION_HANDLER`. Every error response — validation, auth, permission, not-found, and any
unhandled server exception — is normalized to:

```json
{ "error": { "code": "...", "message": "...", "details": null | { field: [messages] } } }
```

Unhandled exceptions are logged server-side with `logger.exception(...)` and returned to the
client as a generic 500 with no internal detail. **Never** bypass this by returning a raw
`Response({"detail": ...})` from a business view — let exceptions propagate and let the handler
format them, or raise a DRF `APIException` subclass.

### 2.5 Authentication

JWT via `djangorestframework-simplejwt`, with refresh-token rotation and blacklisting enabled
(`token_blacklist` app). Access tokens are short-lived (default 30 min); refresh tokens are
longer-lived (default 7 days) and single-use — each refresh call both extends the session and
invalidates the previous refresh token.

The `User` model (`apps/users/models.py`) uses email as the login field and carries a `role`
field (`admin` / `staff` / `accountant`) for **future** role-based behavior. There is
deliberately no permission framework yet beyond Django's built-in `is_staff`/`is_superuser` (for
the Django admin) — add object- or role-level permissions when a real module needs them, not
speculatively.

### 2.6 Tenant scoping (`Company`)

Munshi serves one embroidery business today, but every record that belongs to "the business" is
scoped by a `company` foreign key so the data model is safe to extend to multiple tenants later
without a schema rewrite. This is the pattern every business module (`parties`, `items`, and
whatever comes next) follows identically:

- `apps.companies.models.Company` is the minimal tenant model (just `name` + timestamps).
- `apps.users.models.User` has a nullable `company` FK, set once per user (there is no
  self-service company creation/registration flow — companies and their users are provisioned
  directly, e.g. via `createsuperuser` or the admin site).
- Every tenant-scoped model has its own `company = models.ForeignKey("companies.Company",
  on_delete=models.PROTECT, ...)`. `PROTECT` means a company can never be silently deleted out
  from under its data.
- `apps.common.permissions.HasCompany` is a reusable DRF permission — add it alongside
  `IsAuthenticated` on every tenant-scoped view. It gives a clear 403 instead of a confusing
  empty queryset when a user has no company.
- Every view's queryset is filtered by `self.request.user.company` — **never** by a
  company/tenant id read from the request. A mismatched id 404s (object doesn't exist from that
  queryset's perspective) rather than leaking whether it exists under another company.
- Serializers never expose `company` as a writable field. It's injected server-side in
  `perform_create`/`serializer.save(company=...)`.
- New-company initialization: if a module needs default data seeded per company (the Items
  module's default categories/units, and `apps.settings`'s default payment terms, are the two
  examples so far), connect a `post_save` signal on `Company` from that module's
  `AppConfig.ready()` (see `apps.items.signals` / `apps.settings.signals`), and also ship an
  idempotent management command so existing companies that predate the feature can be backfilled.

### 2.7 Historical-snapshot discipline (Sales Invoices now; Purchase Bills later)

**Implemented** for Sales Invoices — see [SALES_INVOICE_MODULE.md](SALES_INVOICE_MODULE.md) §1.
`SalesInvoiceItem` references `Item` by foreign key but also copies a **snapshot** of the values
that matter at the time (item name, item code, HSN/SAC, unit, GST rate, rate) onto the line
itself as plain fields, not FKs. Editing the master `Item` later never retroactively changes a
historical invoice line. The same discipline still applies to Purchase Bills once that module is
built — follow this module's `SalesInvoiceItem` as the concrete pattern, not just the description
below. See [ITEMS_MODULE.md](ITEMS_MODULE.md#future-integration) for the `Item` fields this
snapshots from.

## 3. Frontend architecture

### 3.1 Directory responsibilities

| Folder               | Responsibility                                                                                                                                                                                                                                                                                          |
| -------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `components/ui/`     | Generic, business-agnostic UI primitives (Button, Input, Card, ...). Never import from `features/` or `services/`.                                                                                                                                                                                      |
| `components/layout/` | App shell: Sidebar, Header, AppLayout.                                                                                                                                                                                                                                                                  |
| `components/common/` | Reusable page-level building blocks: `PageHeader`, `EmptyState`, `ErrorState`, `LoadingState`, `PlaceholderPage`. Business modules compose these instead of rebuilding headers/empty states from scratch.                                                                                               |
| `features/<name>/`   | A vertical slice: e.g. `features/auth/` bundles the auth context, login form, and its Zod schema. Future modules should follow the same shape for anything with meaningful client-side state or logic (e.g. `features/invoices/`), while simple pages can just live directly in `pages/` + `services/`. |
| `pages/`             | One file per route. Thin — composes `PageHeader` + data (via a hook/query) + a table/form, or today, `PlaceholderPage`.                                                                                                                                                                                 |
| `routes/`            | `AppRoutes.tsx` (the route tree), `ProtectedRoute`/`PublicRoute` guards.                                                                                                                                                                                                                                |
| `services/`          | All HTTP calls. `apiClient.ts` is the single Axios instance (auth headers, refresh, error normalization); one `<module>Service.ts` per API resource. **Components never call Axios directly.**                                                                                                          |
| `lib/`               | App-wide singletons/config: `cn()` class helper, the TanStack Query client, sidebar navigation config.                                                                                                                                                                                                  |
| `types/`             | Shared TypeScript types mirroring backend serializers (`api.ts`, `auth.ts`, `party.ts`, `item.ts`, `paymentTerm.ts`, ...).                                                                                                                                                                                                |
| `utils/`             | Small stateless helpers: `env.ts` (typed env access), `tokenStorage.ts`.                                                                                                                                                                                                                                |
| `hooks/`             | Reusable React hooks not tied to one feature (e.g. `useIsMobile`).                                                                                                                                                                                                                                      |

### 3.2 API client & data fetching

`src/services/apiClient.ts` is the only place that talks to Axios directly:

- Attaches `Authorization: Bearer <access>` to every request.
- On a 401, transparently refreshes the access token once (de-duplicated via a shared in-flight
  promise so concurrent 401s don't trigger parallel refreshes) and retries the original request.
- If refresh fails, clears stored tokens and calls a handler registered by `AuthProvider` to send
  the user back to `/login`.
- Exposes `toApiError(error)` to turn any thrown error into the backend's `{code, message,
details}` shape for consistent UI error messages.

Feature services (`authService.ts`, `partyService.ts`, `itemService.ts`,
`salesInvoiceService.ts`, `paymentInService.ts`, and future `purchaseBillService.ts`, ...) wrap
`apiClient` calls with typed functions; components call TanStack Query hooks that call those
service functions — never Axios directly, and never `fetch`.

### 3.3 Auth state

`features/auth/AuthProvider.tsx` owns the current user via a TanStack Query (`["auth", "me"]`)
and exposes `login`/`logout`/`user`/`isAuthenticated`/`isLoading` through `useAuth()`
(`features/auth/useAuth.ts`). `ProtectedRoute` and `PublicRoute` (in `src/routes/`) consume this
hook to guard the route tree — no component needs to know about tokens or localStorage directly.

### 3.4 Adding a new business module (frontend)

1. Add types in `src/types/<module>.ts` mirroring the backend serializer.
2. Add `src/services/<module>Service.ts` with typed functions calling `apiClient`.
3. If the module needs shared client state/logic beyond simple CRUD, add
   `src/features/<module>/` (mirroring `features/auth/`); otherwise, use TanStack Query hooks
   directly inside the page.
4. Replace the placeholder body of `src/pages/<Module>Page.tsx` with `PageHeader` + real
   filters/table/forms, using `EmptyState`/`ErrorState`/`LoadingState` from `components/common`
   for the respective states.
5. The route already exists in `src/routes/AppRoutes.tsx` and the sidebar entry already exists in
   `src/lib/navigation.ts` — no routing changes should be needed for the modules listed in the
   original sidebar.

## 4. Cross-cutting conventions

- **CORS**: the backend allows exactly the frontend's origin (`FRONTEND_URL`), plus anything
  listed in `CORS_ALLOWED_ORIGINS`, scoped to `/api/*` only.
- **Time zone**: `Asia/Kolkata` everywhere on the backend (`USE_TZ=True`, so timestamps are
  stored in UTC and converted for display).
- **Pagination**: `StandardPageNumberPagination` (`?page=`, `?page_size=`, max 200) is the
  default for every list endpoint going forward.
- **Naming**: REST resources are plural (`/api/parties/`, `/api/items/`); nested/related actions
  read as sub-resources (`/api/sales/invoices/`, matching the sidebar's Sales → Invoices
  grouping).

## 5. What's deliberately not built yet

Parties (customers/suppliers), Items (products/services/materials, with categories and units),
Payment Terms (reusable due-date rules, shared by Parties, Sales Invoices and Purchase Bills),
Sales Invoices (with GST calculation, PDF/print, and simple status tracking), Purchase Bills
(the mirror image of Sales Invoices — see docs/PURCHASE_BILL_MODULE.md for exactly how it reuses
vs. duplicates that module), Payment In (invoice allocation, advance payments, PDF receipts), and
Payment Out (the mirror image of Payment In, against Purchase Bills — see
docs/PAYMENT_OUT_MODULE.md), Expenses (direct business expenses, deliberately never creating a
Purchase Bill or Payment Out — see docs/EXPENSE_MODULE.md), Credit Notes (sales-side credit
against a Sales Invoice, deliberately never a payment — see docs/CREDIT_NOTE_MODULE.md), and Debit
Notes (the purchase-side mirror image of Credit Notes, against Purchase Bills — see
docs/DEBIT_NOTE_MODULE.md), Inventory (a quantity-only stock ledger integrating with all four
document types above plus a new Stock Adjustment document — see docs/INVENTORY_MODULE.md), and the
Party Ledger (a derived, read-only view over all six document types above — never a second stored
accounting system — see docs/PARTY_LEDGER_MODULE.md), and Receivable/Payable (an outstanding-
balance + aging view over open Sales Invoices/Purchase Bills, also fully derived — see
docs/RECEIVABLE_PAYABLE_MODULE.md), and Banking Phase 1 (bank/cash accounts with balances derived
from Payment In/Out and Expenses — see docs/BANKING_MODULE.md), and Reports Phase 1 (twelve
read-only reports derived from all of the above — see docs/REPORTS_MODULE.md) are built. Still
deliberately absent: Profit & Loss, Trial Balance, Balance Sheet, inventory valuation
(FIFO/LIFO/COGS), double-entry accounting, a General Ledger/Chart of Accounts, and fine-grained
permissions beyond the `role` field placeholder. Building these prematurely would mean guessing at
requirements the schema doesn't need yet — the modules that exist establish the pattern (see
§2.3/§2.6); follow it rather than inventing a new one. See
[DEVELOPMENT_PLAN.md](DEVELOPMENT_PLAN.md) for the intended order,
[ITEMS_MODULE.md](ITEMS_MODULE.md) for Items, [PAYMENT_TERMS.md](PAYMENT_TERMS.md) for Payment
Terms, [SALES_INVOICE_MODULE.md](SALES_INVOICE_MODULE.md) for Sales Invoices,
[PURCHASE_BILL_MODULE.md](PURCHASE_BILL_MODULE.md) for Purchase Bills,
[PAYMENT_IN_MODULE.md](PAYMENT_IN_MODULE.md) for Payment In,
[PAYMENT_OUT_MODULE.md](PAYMENT_OUT_MODULE.md) for Payment Out,
[EXPENSE_MODULE.md](EXPENSE_MODULE.md) for Expenses,
[CREDIT_NOTE_MODULE.md](CREDIT_NOTE_MODULE.md) for Credit Notes,
[DEBIT_NOTE_MODULE.md](DEBIT_NOTE_MODULE.md) for Debit Notes,
[INVENTORY_MODULE.md](INVENTORY_MODULE.md) for Inventory,
[PARTY_LEDGER_MODULE.md](PARTY_LEDGER_MODULE.md) for the Party Ledger,
[RECEIVABLE_PAYABLE_MODULE.md](RECEIVABLE_PAYABLE_MODULE.md) for Receivable/Payable,
[BANKING_MODULE.md](BANKING_MODULE.md) for Banking, and
[REPORTS_MODULE.md](REPORTS_MODULE.md) for Reports specifically.
