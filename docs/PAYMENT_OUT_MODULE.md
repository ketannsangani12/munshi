# Payment Out Module

Payments made to suppliers, settling the payable created by [Purchase Bills](PURCHASE_BILL_MODULE.md)
— the mirror image of [Payment In](PAYMENT_IN_MODULE.md), which this module follows step-for-step
wherever the concepts are identical. This document covers what Payment Out adds or does
differently; see PAYMENT_IN_MODULE.md for the shared foundation (allocation model, the
draft/receive-or-pay/cancel lifecycle, concurrency locking, PDF infrastructure) that Payment Out
reuses or mirrors.

Both live in the same `apps.payments` app and the same files (`models.py`, `services.py`,
`serializers.py`, `views.py`, `urls.py`, `pdf.py`, `admin.py`) — not a separate app — since the app
was already named generically (`apps.payments`, not `apps.payments_in`) and the API already lived
under `/api/payments/...`, signalling it was always meant to eventually hold both directions.

Deliberately **not** implemented by this module: Expense records (a Payment Out settles a
payable — it is never itself an expense) and editable re-allocation of an already-paid advance
(see §7). Inventory, Credit/Debit Notes, and the Party payable ledger are now built elsewhere
(docs/INVENTORY_MODULE.md, docs/CREDIT_NOTE_MODULE.md/docs/DEBIT_NOTE_MODULE.md,
docs/PARTY_LEDGER_MODULE.md respectively) and each reads from/reacts to a finalized Payment Out
without this module needing to change.

## 1. Purpose and workflow

```
Supplier
   ↓
Purchase Bill        (creates a payable — see PURCHASE_BILL_MODULE.md)
   ↓
Payment Out           (settles some or all of it)
   ↓
Payable decreases
```

A `PaymentOut` is created as a `DRAFT`, with an amount and (optionally) a set of allocations
against the supplier's outstanding Purchase Bills. Nothing affects any bill's `paid_amount` until
the draft is explicitly **paid** (`POST /api/payments/out/{id}/pay/`) — the same two-step
draft-then-commit discipline Payment In uses (§13 of PAYMENT_IN_MODULE.md), so a still-being-typed
payment can never accidentally change a bill's status before the user confirms it was actually
made.

## 2. Models (`backend/apps/payments/models.py`)

### `PaymentOut`

Field-for-field identical to `PaymentIn` (see PAYMENT_IN_MODULE.md §2), except:

| Field | `PaymentIn` | `PaymentOut` |
| --- | --- | --- |
| `status` choices | `DRAFT` / `RECEIVED` / `CANCELLED` | `DRAFT` / `PAID` / `CANCELLED` — "Paid" is the mirror-image verb for money going *out* rather than *in*; still the same 3-state DRAFT → action-done → CANCELLED shape. |
| `party` restriction | `CUSTOMER`/`BOTH` | `SUPPLIER`/`BOTH` (enforced in `PaymentOutCreateUpdateSerializer`, same pattern) |
| `payment_mode` | Own `PaymentMode` choices class | **Reuses `PaymentIn.PaymentMode` directly** (`payment_mode = models.CharField(choices=PaymentIn.PaymentMode.choices, ...)`, plus a `PaymentOut.PaymentMode = PaymentIn.PaymentMode` alias for ergonomic access) — the two directions must never drift into inconsistent payment modes, so this is a real reuse, not a second declaration. |

`allocated_amount`/`unallocated_amount`/`is_editable` properties are copied verbatim (same
semantics: a live sum over the payment's own allocation rows, computed, never stored).

### `PaymentOutAllocation`

Identical shape to `PaymentInAllocation`, pointing at `PurchaseBill` (`purchase_bill` FK, `PROTECT`
— a bill that's ever had a payment allocated against it is real financial history and can never be
silently orphaned) instead of `SalesInvoice`.

## 3. Payment numbering

`apps.payments.services.generate_payment_out_number` — byte-for-byte the same race-safe,
deletion-tolerant algorithm as `generate_payment_number` (Payment In) and
`apps.sales.services.generate_invoice_number`, targeting `PaymentOut` and reading
`Company.payment_out_prefix` (new field, default `"PO-"`, mirrors `payment_in_prefix`/
`purchase_bill_prefix`). Produces `PO-0001`, `PO-0002`, ... — four-digit zero-padded, matching this
codebase's existing numbering convention everywhere else (not the six-digit example in an early
version of this module's spec).

## 4. Purchase Bill `paid_amount` is derived, never edited directly

Exactly PAYMENT_IN_MODULE.md §4's rule, mirrored: `apps.purchases.services.recalculate_paid_amount(bill)`
is the **one** place `PurchaseBill.paid_amount`/`status` are ever written from payment data —
recomputed from scratch as the sum of the bill's *valid* (`PaymentOut.status == PAID`) allocation
amounts, then `status` re-derived via `recompute_status_after_payment`. Called by
`apps.payments.services.pay_payment_out`/`cancel_payment_out` after every allocation-affecting
transition — never a second, independent copy of that arithmetic anywhere else (not in the
serializer, not in the frontend).

## 5. Status and the read-time OVERDUE overlay

Purchase Bill's own `display_status()` (see PURCHASE_BILL_MODULE.md §4) is untouched and already
correct once `paid_amount` is right: `UNPAID` (nothing paid), `PARTIALLY_PAID` (something paid,
balance remains), `PAID` (`balance_amount == 0`), `OVERDUE` (a read-time overlay when
`UNPAID`/`PARTIALLY_PAID` **and** `due_date` has passed **and** `balance_amount > 0` — never
overriding `PAID`, `DRAFT`, or `CANCELLED`). Payment Out doesn't add or duplicate any of this
logic; it only ever changes `paid_amount`, and the existing status derivation does the rest.

## 6. Allocation rules

Identical rule set to PAYMENT_IN_MODULE.md §10, enforced by
`apps.payments.services.validate_out_allocations` (a parallel, independent mirror of
`validate_allocations` — see §9 for why this is a mirror, not a shared/generalized function):

1. Payment amount itself must be `> 0`.
2. Each allocated bill must belong to the **same party** as the payment (a payment to "ABC
   Textile" can never allocate against "XYZ Fabrics"'s bills).
3. Each allocated bill must **not** be `DRAFT` or `CANCELLED`.
4. Each allocation amount must be `> 0` and must not exceed that bill's **current** outstanding
   balance.
5. The same bill can't be allocated twice within one payment.
6. The allocations' total must not exceed the payment amount.
7. Every check re-runs, against the *freshest, row-locked* data, at pay time (`lock=True`) — not
   just at draft-save time — since the world can change between saving a draft and confirming the
   payment was made (see §7).

A payment can also carry **zero** allocations — a pure, valid supplier advance (§8).

## 7. Concurrency

Identical approach to PAYMENT_IN_MODULE.md §11: `validate_out_allocations(..., lock=True)`
re-fetches every allocated `PurchaseBill` with `select_for_update()` at pay time, inside the same
`transaction.atomic()` block that then writes the payment's own status and calls
`recalculate_paid_amount` for every affected bill. Two users racing to pay against the same bill's
last ₹10,000 of outstanding balance can't both succeed — whichever transaction commits first locks
the row; the second re-validates against the now-updated balance and is rejected if it would
overdraw it.

## 8. Supplier advances / unallocated payments

A `PaymentOut` with no allocations (or allocations totalling less than `amount`) is a fully valid,
first-class record — the `unallocated_amount` property (`amount - allocated_amount`, never
negative) is exactly what the UI shows as "will remain as a supplier advance." Nothing forces the
user to pick a bill.

**Re-allocating an existing advance later is *not* implemented** — matching Payment In's own
current behavior exactly: once a payment is `PAID` (Payment In: `RECEIVED`), it is no longer
`is_editable`, and neither `PaymentInCreateUpdateSerializer` nor `PaymentOutCreateUpdateSerializer`
allows editing a non-draft payment's allocations. The data model already supports this being added
later without any schema change (`PaymentOutAllocation` is an ordinary many-to-many join table — a
future "allocate this advance" endpoint would simply add one more row to an existing `PAID`
payment's allocation set, then re-run `recalculate_paid_amount` on the newly-touched bill), but the
actual UI/endpoint for doing so is left for whenever Payment In grows the same capability, so the
two directions never drift into inconsistent editing rules.

## 9. Why Payment Out is a parallel mirror, not a shared implementation

`apps.payments.services.validate_allocations` (Payment In) is written directly against
`SalesInvoice` — its own enum members (`SalesInvoice.Status.DRAFT`), its own field names
(`invoice.party_id`, `invoice.balance_amount`). It is not a pure, model-agnostic function the way
`apps.sales.services.calculate_invoice_totals` is (which Purchase Bills genuinely reuses — see
PURCHASE_BILL_MODULE.md §1), so reusing it as-is for `PurchaseBill` isn't possible without
modifying it — and modifying Payment In's existing, working code is exactly what this module was
told not to do. `validate_out_allocations`, `create_payment_out`, `update_payment_out`,
`pay_payment_out`, `cancel_payment_out` are therefore each an independent, structurally identical
mirror of their Payment In counterpart — the same choice `generate_payment_number` itself already
made relative to `apps.sales.services.generate_invoice_number` (a comment-verified "identical
algorithm," not a cross-import).

What **is** genuinely shared, not duplicated:

- `apps.sales.services.round_money` — the one currency-rounding function, imported by both
  directions.
- `PaymentPartySerializer` — reused as-is for `PaymentOutDetailSerializer.party` (a supplier's
  contact fields are identical in shape to a customer's).
- `PaymentIn.PaymentMode` — see §2.
- Every ReportLab style constant and `_fmt_money` in `apps/payments/pdf.py` — see §11.
- `PaymentValidationError` — the same exception type, for both directions.

## 10. REST API

All endpoints live under `/api/payments/...`, require authentication + `HasCompany`, and are
scoped to the authenticated user's company exactly like Payment In.

```
GET    /api/payments/out/                 List (search, filter, paginate — see below)
POST   /api/payments/out/                 Create (always DRAFT)
GET    /api/payments/out/{id}/            Retrieve
PUT    /api/payments/out/{id}/            Replace (DRAFT only)
PATCH  /api/payments/out/{id}/            Partial update (DRAFT only)
DELETE /api/payments/out/{id}/            Delete (DRAFT only)
POST   /api/payments/out/{id}/pay/        DRAFT -> PAID, allocations take effect
POST   /api/payments/out/{id}/cancel/     PAID -> CANCELLED, bills recalculated
GET    /api/payments/out/{id}/pdf/        Real receipt PDF (application/pdf)
```

No separate `/allocate/` endpoint — allocations are embedded in the create/update payload, exactly
like Payment In (which has no such endpoint either); adding one anyway would have been a redundant
endpoint the existing architecture doesn't use.

**List query params:** `search` (matches `payment_number`, `party__name`, or `reference_number`),
`status`, `payment_mode`, `party` (id), `date_from`/`date_to` (inclusive range on `payment_date`).

**New Purchase Bill endpoint this module required:** `GET /api/purchase-bills/outstanding/?party={id}`
(`PurchaseBillOutstandingView`, `apps.purchases`) — the mirror image of
`apps.sales.views.SalesInvoiceOutstandingView`, added to `apps.purchases` (not to this app) since
it's fundamentally a Purchase Bill query. Unpaginated, finalized + non-cancelled + balance-owed
bills only, ordered oldest-due-first — the data source for both the allocation table's default
display and its "Auto Allocate" button, so neither the frontend nor a future report has to
re-implement that ordering.

## 11. PDF and print

`apps.payments.pdf.render_payment_out_receipt_pdf` lives in the **same file** as
`render_payment_receipt_pdf` (Payment In) and reuses every style constant (`_TITLE_STYLE`,
`_COMPANY_NAME_STYLE`, `_SMALL_STYLE`, `_LABEL_STYLE`, `_SECTION_STYLE`, `_ACCENT_COLOR`,
`_ROW_BORDER`, ...) and `_fmt_money` defined there — genuinely one shared module, not a second
copy. Only the content differs: "PAYMENT OUT RECEIPT" title, "Paid To" instead of "Received From",
"Amount Paid"/"Total Paid" instead of "Amount Received"/"Total Received", and the allocation table
lists Purchase Bills instead of Sales Invoices. Also reuses
`apps.sales.utils.amount_in_words` — same as Payment In.

The frontend print view (`pages/PaymentOutPrintPage.tsx`) mirrors
`pages/PaymentInPrintPage.tsx` exactly: a standalone, chrome-free route outside `AppLayout`,
auto-triggering `window.print()`, showing payment data only (no company letterhead — use Download
PDF for the fully branded document).

## 12. Frontend

| Route | Page | Notes |
| --- | --- | --- |
| `/payments/out` | `pages/PaymentOutPage.tsx` | Table, search + status/mode/supplier/date-range filters, pagination, row actions (View/Edit-if-draft/Print/Download PDF/Cancel-if-paid). |
| `/payments/out/new` | `pages/PaymentOutNewPage.tsx` | `PaymentOutForm` in create mode. |
| `/payments/out/{id}` | `pages/PaymentOutDetailPage.tsx` | Payment Information, Supplier Information, Allocation, Summary, Notes, metadata. Actions vary by status. |
| `/payments/out/{id}/edit` | `pages/PaymentOutEditPage.tsx` | DRAFT only — redirects to the detail page otherwise. |
| `/payments/out/{id}/print` | `pages/PaymentOutPrintPage.tsx` | Standalone, outside `AppLayout`. |

**New components** (`src/features/payments/`), each a parallel mirror of its Payment In
counterpart (kept separate rather than genericized — react-hook-form's `Control<T>`/`FieldErrors<T>`
typing plus the `invoice`-vs-`purchase_bill` field naming would make a shared component a bigger
refactor than the modest duplication it would save, consistent with the same call already made for
Purchase Bills' own components):

- `PaymentOutForm.tsx` (mirrors `PaymentForm.tsx`), `PurchaseBillAllocationTable.tsx` (mirrors
  `InvoiceAllocationTable.tsx`, including the identical "Auto Allocate" behavior — fills rows in
  their existing oldest-due-first order until the payment amount is exhausted), `PaymentOutSummary.tsx`
  (mirrors `PaymentSummary.tsx`, "supplier advance" instead of "customer advance" wording),
  `payment-out-schema.ts` (mirrors `payment-schema.ts`), `PaymentOutStatusBadge.tsx`,
  `PaymentOutFilters.tsx`.

**Genuinely shared, unmodified components**: `PartySelect` (`filterType="SUPPLIER"`),
`PaymentModeBadge` (and the `PaymentMode`/`PAYMENT_MODE_LABELS` type — see §2), `DatePicker`,
`ConfirmDialog`, `Pagination`, `PageHeader`, `EmptyState`/`ErrorState`/`LoadingState`, the
table/dialog/badge UI primitives, `apiClient`/`toApiError`.

## 13. Tests

`apps/payments/tests/test_payment_out_services.py` and `test_payment_out_api.py` mirror
`test_services.py`/`test_payment_api.py` (Payment In) structurally, plus this module's own
additions: the exact multi-bill/multi-payment worked scenario, the advance-payment scenario, and
the cancellation-reverts-the-bill scenario from this module's own spec, each verified end-to-end
through the real API and database (not just asserted against mocked totals); an explicit
`CompanyIsolationTests` class covering GET/UPDATE/DELETE/PAY/CANCEL/PDF against another company's
payment in one place; and `OutstandingPurchaseBillsTests` for the new outstanding-bills endpoint
(§10).
