# Purchase Bill Module

Bills received from suppliers — the mirror image of [Sales Invoices](SALES_INVOICE_MODULE.md),
which this module follows field-for-field wherever the concepts are identical. This document
covers what Purchase Bills add or do differently; see SALES_INVOICE_MODULE.md for the shared
foundation (calculation engine, GST splitting, historical-snapshot discipline, numbering,
draft/finalize/cancel/duplicate lifecycle) and [PAYMENT_TERMS.md](PAYMENT_TERMS.md) for payment
term resolution/snapshotting, which Purchase Bills reuse identically.

Deliberately **not** implemented by this module directly. Payment Out (§7), Debit Notes,
Inventory, and a Supplier payable ledger/aging report are now implemented elsewhere — see
[PAYMENT_OUT_MODULE.md](PAYMENT_OUT_MODULE.md), [DEBIT_NOTE_MODULE.md](DEBIT_NOTE_MODULE.md),
[INVENTORY_MODULE.md](INVENTORY_MODULE.md) (`finalize_bill()`/`cancel_bill()` call into it — see
that doc's §6 for exactly how), [PARTY_LEDGER_MODULE.md](PARTY_LEDGER_MODULE.md), and
[RECEIVABLE_PAYABLE_MODULE.md](RECEIVABLE_PAYABLE_MODULE.md) (the latter two read this module's
`due_date`/`paid_amount`/`debited_amount` directly, never recomputing them).

## 1. Why this module reuses Sales Invoice instead of duplicating it

`apps.purchases.services` imports `apps.sales.services.calculate_invoice_totals` (the tax/discount
math), `round_money`, and `_compute_line_tax` directly rather than re-implementing them —
that function is already tax/discount-agnostic to "sales vs. purchase" (it only ever compares
`tax_mode`/`discount_type` by string value), so reusing it is genuine reuse, not a coincidence of
similar code. `apps.purchases.pdf` similarly imports the money/quantity/rate formatters and the
panel/table style constants from `apps.sales.pdf`, and `amount_in_words` from `apps.sales.utils`,
so the two document types are visually consistent and this module never became "a completely
different PDF engine."

What's a fresh, self-contained declaration rather than a cross-import: `PurchaseBill`'s own
`TaxMode`/`DiscountType`/`Status` choices classes (copied verbatim from `SalesInvoice`'s, not
imported — this keeps the two modules decoupled; they only ever need to agree on the *string
values*, which `calculate_invoice_totals` compares) and the bill/status/numbering services
themselves (`generate_bill_number`, `finalize_bill`, `cancel_bill`, `duplicate_bill`,
`display_status`) — each is a near-identical, independently-testable mirror of its Sales Invoice
counterpart, the same way `apps.payments.services.generate_payment_number` independently mirrors
`apps.sales.services.generate_invoice_number` rather than sharing one function across apps.

## 2. Where Purchase Bill's shape differs from Sales Invoice's, and why

| Sales Invoice | Purchase Bill | Reason |
| --- | --- | --- |
| `invoice_number`, `invoice_date` | `bill_number`, `bill_date` | Purchase Bill's own spec's explicit naming. |
| `party` restricted to `CUSTOMER`/`BOTH` | `party` restricted to `SUPPLIER`/`BOTH` | A bill's party is who the business *pays*, not who it *bills*. |
| `discount_amount` (invoice-level discount only) | `item_discount` (aggregate of every line's own discount) **and** `invoice_discount` (the bill-level discount) | Purchase Bill's spec explicitly wants both the line-level and bill-level discount visible on the header, not just the latter. `item_discount` is purely informational — every line's own discount is already reflected in its `taxable_amount`; nothing about the calculation itself changes. |
| `grand_total` (full precision, PDF rounds only for *display*, never stores it) | `round_off` + `total_amount` (whole-rupee rounding, stored and authoritative) | Purchase Bill's spec explicitly asks for a stored `round_off` — standard Indian billing practice for supplier bills. `total_amount = round(taxable_amount + tax_amount)` (`ROUND_HALF_UP` to the nearest rupee); `round_off` is the (usually tiny, sometimes negative) difference. `balance_amount`/`paid_amount`/status logic all key off `total_amount`, so this rounding is applied exactly once, consistently, everywhere the bill is shown. |
| `SalesInvoiceItem.unit`/`.amount` | `PurchaseBillItem.unit_name`/`.line_total` | Purchase Bill's own spec's explicit naming. |
| — | No `cgst_rate`/`sgst_rate`/`igst_rate` fields | Deliberately omitted even though an early field list suggested them: always fully derivable from `gst_rate` + the bill's `tax_mode` (half/half for intra-state, all-IGST for inter-state), so storing them too would be redundant, unvalidatable duplication — same reasoning `SalesInvoiceItem` already applies by only storing `gst_rate`. |
| `created_by` only | `created_by` only (no `updated_by`) | No model anywhere in this codebase tracks `updated_by` today; adding it to Purchase Bill alone would be a new, unprecedented pattern for a field nothing currently reads. |

## 3. Payment terms

Identical resolution and snapshot discipline to Sales Invoice — see
[PAYMENT_TERMS.md](PAYMENT_TERMS.md) §4/§6 for the full write-up. Concretely, for Purchase Bills:

```
Party's own active PaymentTerm (if the supplier has one)
        ↓ (falls back if none, or if it's been deactivated)
Company's active default PaymentTerm
        ↓
resolve_payment_term(company, party)  — apps.settings.services, shared with Sales Invoice
        ↓
apps.purchases.services.stamp_payment_term(bill, term)
        ↓
due_date = bill_date + term.days   (0 days = "due on bill date")
```

`payment_term_name`/`payment_term_days`/`due_date` are frozen on the bill the moment they're
resolved (bill creation, or a draft edit that touches party/bill_date/payment_term) and never
recomputed from the live `PaymentTerm`/party afterward — editing the master term's `days`, or
changing the supplier's own term, must never retroactively change an already-created bill's due
date. `apps.purchases.tests.test_purchase_bill_api.PaymentTermIntegrationTests` verifies this
(worked examples for 0/1/30/60-day terms, party-override vs. company-default resolution, and both
snapshot-immutability scenarios) exactly mirroring the equivalent Sales Invoice test suite.

Due date is **never client-writable** — `PurchaseBillCreateUpdateSerializer` doesn't expose it as
a field at all; the frontend's `PurchaseBillForm` mirrors it client-side purely for immediate UX
(via `date-fns`, not `new Date()` — see the inline comment in that file for why), and the backend
always recomputes and is authoritative on save.

## 4. Status and OVERDUE

Identical rules to Sales Invoice (`apps.sales.services.display_status`), reimplemented as
`apps.purchases.services.display_status` against `PurchaseBill`'s own fields:

- Stored values: `DRAFT`, `UNPAID`, `PARTIALLY_PAID`, `PAID`, `CANCELLED`. **`OVERDUE` is never
  written** — it's a read-time overlay, computed fresh from `paid_amount` vs. `total_amount` every
  time, then overlaid with OVERDUE only if the base status is `UNPAID`/`PARTIALLY_PAID` **and**
  `due_date` has passed **and** there's still a `balance_amount > 0`. A `PAID` bill, a `DRAFT`, and
  a `CANCELLED` bill are never OVERDUE regardless of how far past due_date they are.
- `?status=OVERDUE` on the list endpoint translates to the same query-level rule
  (`status__in=[UNPAID, PARTIALLY_PAID], due_date__lt=today, paid_amount__lt=total_amount`) so
  filter results always agree with what the badge on screen would show.

## 5. Party and Item validation

- **Party**: `PurchaseBillCreateUpdateSerializer` re-scopes the `party` field's queryset to
  `Party.objects.filter(company=company, is_active=True, party_type__in=[SUPPLIER, BOTH])` in
  `__init__` — a `CUSTOMER`-only party, an inactive party, or another company's party id is simply
  not a valid choice (fails validation the same way an unknown id would). The frontend reuses the
  existing `PartySelect` with `filterType="SUPPLIER"`.
- **Item**: re-scoped to `Item.objects.filter(company=company, is_active=True)` — all item types
  are purchasable. The frontend reuses the existing `ItemSelect`, and defaults a newly-added
  line's `rate` from the item's **`purchase_price`** (not `sale_price`, which Sales Invoice uses) —
  the one place this module's item-selection UX genuinely differs from Sales Invoice's.

## 6. REST API

All endpoints live under `/api/purchase-bills/` (a flat top-level resource, not nested under
`/api/purchases/...`), require authentication + `HasCompany`, and are scoped to the authenticated
user's company exactly like Sales Invoices.

```
GET    /api/purchase-bills/                  List (search, filter, paginate — see below)
POST   /api/purchase-bills/                  Create (always DRAFT)
GET    /api/purchase-bills/{id}/             Retrieve
PUT    /api/purchase-bills/{id}/             Replace (DRAFT only)
DELETE /api/purchase-bills/{id}/             Delete (DRAFT only)
POST   /api/purchase-bills/{id}/finalize/    DRAFT -> UNPAID
POST   /api/purchase-bills/{id}/cancel/      -> CANCELLED (rejected if paid_amount > 0)
POST   /api/purchase-bills/{id}/duplicate/   -> new independent DRAFT
GET    /api/purchase-bills/{id}/pdf/         Real PDF (application/pdf)
```

**List query params:** `search` (matches `bill_number` or `party__name`), `status` (any of
`DRAFT`/`UNPAID`/`PARTIALLY_PAID`/`PAID`/`OVERDUE`/`CANCELLED`), `party` (id), `date_from`/
`date_to` (inclusive range on `bill_date`), `due_date_from`/`due_date_to` (inclusive range on
`due_date` — Purchase Bill's own addition beyond what Sales Invoice's list filters support, per
its own spec), `ordering` (`bill_date`, `due_date`, `total_amount`, `created_at`). No separate
"payment status" param — `status` already exhaustively covers every payment-related state
(`UNPAID`/`PARTIALLY_PAID`/`PAID`/`OVERDUE`), so a second param would just duplicate it.

## 7. Payment Out integration

`PurchaseBill.paid_amount`/`balance_amount` (a property, `total_amount - paid_amount`, clamped at
0 — identical shape to `SalesInvoice.balance_amount`) are now driven by
`apps.purchases.services.recalculate_paid_amount(bill)` — the one place these fields are ever
written from payment data, called by `apps.payments.services.pay_payment_out`/`cancel_payment_out`
after every allocation-affecting transition (see [PAYMENT_OUT_MODULE.md](PAYMENT_OUT_MODULE.md)
§4). `display_status` was already correct once `paid_amount` was right, so nothing about it
changed. `cancel_bill` still blocks cancelling a bill with `paid_amount > 0` — now a real,
exercised guard rather than a placeholder, since Payment Out can actually make that condition
true.

## 8. Frontend

| Route | Page | Notes |
| --- | --- | --- |
| `/purchases/bills` | `pages/PurchaseBillsPage.tsx` | Table, search + status/supplier/date-range filters, pagination, row actions (View/Edit-if-draft/Print/Download PDF/Duplicate/Cancel-if-finalized). |
| `/purchases/bills/new` | `pages/PurchaseBillNewPage.tsx` | `PurchaseBillForm` in create mode. |
| `/purchases/bills/{id}` | `pages/PurchaseBillDetailPage.tsx` | Supplier & Bill Information, Items, Summary (Subtotal/Item Discount/Bill Discount/Taxable/GST/Round Off/Total/Paid/Balance — Paid/Balance now move as Payment Out payments are made against this bill), Payment History (every paid or cancelled Payment Out allocated to this bill, newest first, from the detail API's `payment_history`; drafts excluded), Notes/Terms, metadata. |
| `/purchases/bills/{id}/edit` | `pages/PurchaseBillEditPage.tsx` | DRAFT only — redirects to the detail page otherwise. |
| `/purchases/bills/{id}/print` | `pages/PurchaseBillPrintPage.tsx` | Standalone, outside `AppLayout`. |

**New reusable components** (`src/features/purchases/`) — kept as their own parallel components
rather than generalizing the Sales Invoice ones into shared, type-parameterized components: react-
hook-form's `Control<T>`/`FieldErrors<T>` typing plus the `sale_price`-vs-`purchase_price` default
would make a shared component a bigger refactor than the (modest) duplication it would save for a
two-module app — consistent with "reuse where it genuinely reduces duplication, don't perform a
large refactor."

- `PurchaseBillForm.tsx`, `PurchaseBillItemsTable.tsx`, `PurchaseBillSummary.tsx` — structural
  mirrors of the equivalent `features/sales/` components.
- `PurchaseBillStatusBadge.tsx`, `PurchaseBillFilters.tsx`.
- `purchase-bill-schema.ts` — its own Zod schema, but genuinely reuses
  `features/sales/calculations.ts`'s `calculateInvoiceTotals` directly (that function is already
  generic; nothing about it is sales-specific) for the live client-side totals preview rather than
  re-implementing it.

**Genuinely shared, unmodified components**: `PartySelect` (with `filterType="SUPPLIER"`),
`ItemSelect`, `PaymentTermSelect`, `DatePicker`, `ConfirmDialog`, `Pagination`, `PageHeader`,
`EmptyState`/`ErrorState`/`LoadingState`, the table/dialog/badge UI primitives, `apiClient`/
`toApiError`.

## 9. Tests

`apps/purchases/tests/test_purchase_bill_api.py` mirrors
`apps/sales/tests/test_invoice_api.py`'s structure exactly (creation, retrieval, draft editing,
finalized-record protection including historical-snapshot immutability, cancellation, duplication,
overdue status, payment term resolution/snapshot worked examples, search/filter, PDF generation),
plus this module's own additions: supplier-type validation (`SUPPLIER`/`BOTH` accepted, `CUSTOMER`
rejected), `item_discount`/`round_off` calculation tests, and an explicit
`CompanyIsolationTests` class covering GET/UPDATE/DELETE/FINALIZE/CANCEL/DUPLICATE/PDF against
another company's bill in one place.
