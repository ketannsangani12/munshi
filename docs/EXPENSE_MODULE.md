# Expenses Module

Direct business/operating expenses (electricity, rent, salaries,
stationery, repairs, ...) — a new, independent `apps.expenses` app,
following the same architecture already established by Purchase Bills and
Payment Out.

## 1. Purpose and workflow

An Expense is a direct cost the business incurs, recorded on its own — it
is **not** a Purchase Bill and never creates one, and recording it never
auto-creates a Payment Out either. See §9 below for why these three
concepts are kept deliberately separate.

Typical workflow:

1. Create the expense as a **DRAFT** (category, optional party, amount,
   GST toggle, payment mode).
2. **Record** it (`POST /api/expenses/{id}/record/`) — DRAFT -> RECORDED.
   A recorded expense counts toward expense totals (future reports) and
   can no longer be freely edited.
3. If needed, **Cancel** it (`POST /api/expenses/{id}/cancel/`) — RECORDED
   -> CANCELLED. Never physically deleted; excluded from future totals.

A DRAFT that was never recorded can simply be deleted (`DELETE`) instead
of cancelled — cancellation is reserved for undoing a real, recorded
expense.

## 2. Models (`backend/apps/expenses/models.py`)

- **`ExpenseCategory`** — company-scoped, `(company, name)` unique,
  `is_active` flag. Identical shape to `apps.items.models.ItemCategory`.
  Deactivating a category hides it from new-expense selection without
  breaking expenses that already reference it; a category referenced by
  any expense can't be hard-deleted (`services.category_in_use`).
- **`Expense`** — the record itself:
  - `expense_number` — server-generated, company-scoped, never changes
    (`services.generate_expense_number`, identical algorithm to
    `apps.purchases.services.generate_bill_number`).
  - `category` — required, PROTECT, must belong to the company and be
    active at creation time (an already-selected-but-now-inactive
    category remains valid on that expense's own re-save).
  - `party` — **optional** (`null=True`), PROTECT. When set, must be
    SUPPLIER or BOTH (never a pure CUSTOMER) — the same restriction
    Purchase Bill applies to its own party field.
  - `payment_mode` — reuses `apps.payments.models.PaymentIn.PaymentMode`
    directly (`Expense.PaymentMode = PaymentIn.PaymentMode` alias), so
    both payment directions and Expenses always support the exact same
    set of modes without a second declaration.
  - `gst_applicable` (bool) + `tax_mode` + `gst_rate` + `amount` — inputs.
  - `taxable_amount`/`cgst_amount`/`sgst_amount`/`igst_amount`/
    `tax_amount`/`total_amount` — **always backend-computed**, never
    accepted from the client (see §3).
  - `status` — `DRAFT` / `RECORDED` / `CANCELLED`. This is the same
    three-state shape as `PaymentIn`/`PaymentOut`, not Purchase Bill/Sales
    Invoice's richer UNPAID/PARTIALLY_PAID/PAID/OVERDUE shape — an
    Expense has no balance to pay off, so there's nothing for that richer
    shape to represent.

## 3. GST calculation — reuse, not a second engine

`apps.expenses.services.calculate_expense_totals` is a thin wrapper
around `apps.sales.services.calculate_invoice_totals` — the exact same
pure function Purchase Bill already reuses for its own line-item tax
math. It's called with **one synthetic line** representing the whole
expense (`quantity=1`, `rate=amount`), since an Expense has no line
items of its own. This is genuine reuse (the function is pure, takes only
primitives, and only ever compares `tax_mode`/`discount_type` by string
value) — not a duplicated, independent GST engine.

When `gst_applicable` is `False`, the effective `tax_mode`/`gst_rate` used
(and then **persisted** back onto the `Expense` row) are forced to
`NO_TAX`/`0`, regardless of whatever stale values were left over from a
previously-toggled-on GST section — so a saved Expense's own fields
always accurately reflect what was actually used to compute its tax.
Nothing computed is ever trusted from the client; `amount` and, when GST
is applicable, `gst_rate`/`tax_mode` are the only inputs the backend
accepts — every other financial field is recalculated from scratch on
every create/update.

Worked examples (also covered by tests, see §13):

```text
Electricity, ₹8,000, GST: No       -> Tax ₹0,    Total ₹8,000
Repairs, ₹10,000, GST: 18% intra   -> CGST ₹900, SGST ₹900, Total ₹11,800
Same, inter-state                  -> IGST ₹1,800,          Total ₹11,800
```

## 4. Status and lifecycle

`apps.expenses.services`:

- `record_expense` — DRAFT -> RECORDED only.
- `cancel_expense` — RECORDED -> CANCELLED only (a DRAFT is deleted
  instead; an already-cancelled expense can't be cancelled again).
- `duplicate_expense` — a new independent DRAFT, copying category/party/
  description/payment mode/GST config/notes, resetting the expense date
  to today (mirrors `apps.purchases.services.duplicate_bill`'s bill-date
  reset) — never copying the original's number, status, or timestamps.

Recorded/cancelled expenses are never physically deleted — only a DRAFT
can be `DELETE`d (`ExpenseDetailView.destroy`, guarded by
`Expense.is_editable`).

## 5. No Payment Out / Purchase Bill integration — by design

This is the module's central rule, called out explicitly in the original
spec and worth restating here:

- Recording an Expense **never** creates a Purchase Bill. A Purchase Bill
  represents a supplier *payable* that a later Payment Out settles; an
  Expense is a direct cost with no payable of its own.
- Recording an Expense **never** creates a Payment Out. `payment_mode` on
  an Expense is purely descriptive — "how this was paid" — not a link to
  any other financial document.

`apps.expenses` has zero import dependency on `apps.purchases` or on
`apps.payments`' own Payment Out models (it only reuses
`PaymentIn.PaymentMode` for the shared enum, and `apps.items.views.parse_bool`
as a generic string-parsing utility) — there is no code path by which
creating or recording an Expense could touch either of those documents.

## 6. Company isolation

Identical discipline to every other module here: `company` is always
derived server-side from `request.user.company` (see
`apps.common.permissions.HasCompany`), never accepted from the client.
`ExpenseQuerysetMixin`/`ExpenseCategoryQuerysetMixin` filter every
queryset by the requesting user's company, so a mismatched id 404s
instead of leaking whether it exists in another company.

## 7. Default category seeding

Every newly created `Company` gets the standard set of default expense
categories (Electricity, Rent, Salary & Wages, Telephone & Internet,
Stationery, Repairs & Maintenance, Transportation, Bank Charges,
Professional Fees, Advertisement, Travel, Office Expenses, Insurance,
Legal & Compliance, Other) via a `post_save` signal
(`apps.expenses.signals.seed_default_expense_categories`) — identical
pattern to `apps.settings.signals.seed_default_payment_terms`. Idempotent
and safe to re-run; never touches a company that already has categories
(seeded or user-created). A companies-that-predate-this-module backfill
is available via `python manage.py seed_default_expense_categories`.

## 8. REST API

```text
GET/POST   /api/expenses/
GET/PUT/PATCH/DELETE /api/expenses/{id}/     (PUT/PATCH/DELETE: DRAFT only)
POST       /api/expenses/{id}/record/
POST       /api/expenses/{id}/cancel/
POST       /api/expenses/{id}/duplicate/
GET        /api/expenses/{id}/pdf/

GET/POST   /api/expense-categories/
GET/PUT/PATCH/DELETE /api/expense-categories/{id}/
```

Expense categories are mounted at the **top-level**
`/api/expense-categories/` (not nested under `/api/expenses/categories/`
the way Item categories are under `/api/items/categories/`) — this is the
exact path the module's spec calls for, so it lives in its own
`apps.expenses.category_urls` urlconf with its own `app_name`
(`expense_categories`) rather than being folded into `apps.expenses.urls`.

`/record/` and `/cancel/` aren't part of the bare CRUD/list shape — they
were added following the same precedent as Purchase Bill's `/finalize/`
and Payment Out's `/pay/`: the module's own status model requires *some*
explicit DRAFT -> RECORDED transition endpoint, and the spec's own
suggested endpoint list didn't name one.

## 9. PDF and print

`apps.expenses.pdf.render_expense_pdf` reuses the exact same ReportLab
style constants (`_COMPANY_NAME_STYLE`, `_PANEL_HEADER_STYLE`,
`_fmt_money`, etc.) as `apps.sales.pdf`/`apps.purchases.pdf`, imported
directly rather than redefined — every document type in this application
shares one visual style. Structurally simpler than the Purchase Bill PDF
(a Category/Party details panel plus a single amount/GST breakdown table,
no line-item table, since an Expense has none).

## 10. Frontend

- `types/expense.ts`, `services/expenseService.ts`,
  `services/expenseCategoryService.ts`.
- `features/expenses/expense-schema.ts`,
  `expense-category-schema.ts` — Zod schemas + form-value <-> payload
  mapping (mirrors `features/purchases/purchase-bill-schema.ts`).
- `ExpenseCategorySelect.tsx` — plain dropdown (mirrors
  `features/items/CategorySelect.tsx`); `ExpenseCategoryManagerDialog.tsx`
  — list + add/edit dialog opened from the Expenses page (mirrors
  `features/items/CategoryManagerDialog.tsx`).
- `ExpenseTaxSummary.tsx` — a live, read-only tax breakdown, reusing
  `features/sales/calculations.ts`'s `calculateInvoiceTotals` with the
  same one-synthetic-line approach the backend uses — nothing computed
  here is ever sent to the API.
- `ExpenseForm.tsx`, `ExpenseFilters.tsx`, `ExpenseStatusBadge.tsx` —
  mirror the Purchase Bill/Payment Out equivalents, minus a line-items
  table.
- Pages: `ExpensesPage` (list + category management entry point),
  `ExpenseNewPage`, `ExpenseEditPage` (DRAFT-only, bounces to detail
  otherwise), `ExpenseDetailPage`, `ExpensePrintPage` (chrome-free, mirrors
  `PurchaseBillPrintPage.tsx`).
- Routes: `/expenses`, `/expenses/new`, `/expenses/:id`,
  `/expenses/:id/edit`, `/expenses/:id/print`. The sidebar's "Expenses"
  nav entry already pointed at `/expenses` (added as a placeholder route
  in an earlier task) — no navigation change was needed.

## 11. Tests

- `apps/expenses/tests/test_expense_services.py` — pure calculation tests
  (no GST, intra-state, inter-state, varying rates, Decimal precision,
  invalid GST rate), numbering, lifecycle (record/cancel/duplicate),
  category rules (uniqueness per company, same name across companies,
  in-use guard, idempotent default seeding), party optionality.
- `apps/expenses/tests/test_expense_api.py` — auth/isolation, creation
  (including customer-only/cross-company party rejected, cross-company/
  inactive category rejected, client-supplied totals ignored), draft
  editing, record/cancel (including the exact §47 scenarios), duplicate,
  search/filtering, PDF, category CRUD (including "referenced category
  can't be deleted"), full company-isolation matrix (GET/UPDATE/DELETE/
  RECORD/CANCEL/DUPLICATE/PDF all 404 across companies).

## 12. Limitations

- No file attachment support (spec explicitly deferred this — no
  reusable upload/S3 infrastructure exists yet in this application).
- No permission granularity beyond company membership — this codebase has
  no per-action permission system yet (`expense.view`/`expense.create`/
  etc. from the spec's suggested list aren't implemented, consistent with
  every other module here only using `HasCompany`).
- Expense totals/reports (by category, by payment mode, by date range)
  are explicitly out of scope for this task — the data model supports
  them (see §7 of the original spec), but no reporting UI/endpoint exists
  yet.
