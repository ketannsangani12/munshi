# Payment In Module

Records money received from customers and allocates it against their Sales Invoices. This
document covers the Payment In module specifically; see [ARCHITECTURE.md](ARCHITECTURE.md) for
how it fits into the rest of the app (§2.6 tenant scoping) and
[SALES_INVOICE_MODULE.md](SALES_INVOICE_MODULE.md) for the invoice-side fields this module reads
and writes (`paid_amount`, `status`).

Deliberately **not** implemented by this module: Payment Out, Purchase Bills, Expenses, Credit/
Debit Notes, Inventory, a Cash Book/Bank Book, a full accounting journal, GST filing, a payment
gateway, or recurring payments. The module is designed so all of these can be added later without
reshaping what already exists — see §11/§12 below.

## 1. Purpose and workflow

```
Customer/Party → Sales Invoice → Payment In → Allocate Payment to Invoice(s)
  → Invoice paid_amount recalculated → Invoice status recalculated
```

A payment doesn't have to be allocated to any invoice at all — see §8 (advance/unallocated
payments). One payment can be split across several invoices, and one invoice can receive several
separate payments over time (a genuine many-to-many relationship — see §7).

## 2. Models (`backend/apps/payments/models.py`)

### `PaymentIn`

Company-scoped like every business model (`company = FK(Company, on_delete=PROTECT)`, never
accepted from the client). Key fields:

| Field | Type | Notes |
| --- | --- | --- |
| `payment_number` | CharField, `editable=False` | Server-generated, immutable once set — see §3. |
| `party` | FK → Party, `PROTECT` | Must be `CUSTOMER` or `BOTH` — see §9. |
| `payment_date` | DateField | |
| `amount` | Decimal, > 0 | The total received. How much of it is allocated is *derived*, never stored independently — see `allocated_amount`/`unallocated_amount` below. |
| `payment_mode` | choices | `CASH` / `BANK` / `UPI` / `CHEQUE` / `OTHER` — see §6. |
| `reference_number` | CharField, blank OK | Cheque no. / UTR / transaction id, free text. |
| `notes` | TextField, blank OK | |
| `status` | choices | `DRAFT` / `RECEIVED` / `CANCELLED` — see §5. |
| `created_by` | FK → User, `SET_NULL` | |

`allocated_amount` and `unallocated_amount` are **properties**, not columns — computed from the
payment's own `allocations` (`allocated_amount = Σ allocations.amount`, kept even after
cancellation for audit purposes; `unallocated_amount = amount − allocated_amount`, never
negative). `is_editable` (`status == DRAFT`) mirrors `SalesInvoice.is_editable`.

### `PaymentInAllocation`

The many-to-many join between `PaymentIn` and `SalesInvoice`:

| Field | Type | Notes |
| --- | --- | --- |
| `payment` | FK → PaymentIn, `CASCADE` | Deleting a (draft-only — see §5) payment deletes its allocations with it. |
| `invoice` | FK → SalesInvoice, `PROTECT` | An invoice that ever had a payment allocated against it is real financial history. |
| `amount` | Decimal, > 0 | How much of the payment was applied to this invoice. |

`unique_together = ("payment", "invoice")` — a payment can't allocate to the same invoice twice;
if the user wants to add more to an invoice from the same payment, it's the same row, edited (see
§13's "wholesale replace" pattern). Allocation rows are **never deleted or mutated** by receiving
or cancelling a payment — only the *payment's* `status` changes, and everything else is
recalculated from that (§4).

## 3. Payment numbering

Configurable prefix (`Company.payment_in_prefix`, default `"PIN-"`) + a zero-padded sequence,
e.g. `PIN-0001` — the exact same algorithm as
[`apps.sales.services.generate_invoice_number`](SALES_INVOICE_MODULE.md#2-invoice-numbering):
locks the company's existing payment rows with `select_for_update()` while computing the next
sequence (race-safe under concurrent requests), derived from the highest existing numeric suffix
rather than a row count (so deleting a draft never causes a number to be reused). Assigned once
at creation and never changed afterward.

## 4. Invoice paid_amount is derived, never edited directly

**The user can never manually edit an invoice's `paid_amount`.** The single source of truth is
`apps.sales.services.recalculate_paid_amount(invoice)`:

```python
paid_amount = SUM(PaymentInAllocation.amount WHERE invoice = this invoice AND payment.status == RECEIVED)
status = recompute_status_after_payment(invoice)  # the same function Sales Invoice's own finalize step uses
```

This function lives in `apps.sales`, not `apps.payments` — it's the one place `SalesInvoice.
paid_amount`/`status` are ever written from payment data, so Payment In never has (and must never
grow) its own independent copy of that logic. It's called by `receive_payment_in` and
`cancel_payment_in` (§5) for every invoice the payment touches, inside the same transaction, with
the invoice row locked (`select_for_update()`) for the duration — see §10 for why.

**Cancelled payments' allocations don't count** — the `SUM` above filters to `payment.status ==
RECEIVED`, so cancelling a payment automatically and correctly removes its contribution the next
time `recalculate_paid_amount` runs (which `cancel_payment_in` triggers immediately). The
allocation rows themselves are kept, unmodified, as an audit trail of what was once applied.

## 5. Status

`DRAFT → RECEIVED → CANCELLED`. A draft can be freely edited or deleted (§13/§14). Once
`RECEIVED`, a payment is a real financial transaction and is **never physically deleted** — the
only way to undo it is `cancel_payment_in`, which flips it to `CANCELLED` and recalculates every
invoice it touched (§4). A cancelled payment can't be edited, received, or cancelled again.

Draft allocations do not affect any invoice — nothing is recalculated until
`receive_payment_in` actually runs. This means creating or editing a draft with allocations
chosen is purely provisional; the invoice's `paid_amount` only changes at the moment of receipt.

## 6. Payment modes

`CASH` / `BANK` / `UPI` / `CHEQUE` / `OTHER` (Django `TextChoices`). Deliberately not `Credit
Card` / `Debit Card` / `NEFT` / `RTGS` / `IMPS` yet — add more choices to the enum later if a real
need appears, rather than building a separate lookup table speculatively now.

## 7. Allocation is many-to-many

```
PaymentIn ──┬── PaymentInAllocation ──┬── SalesInvoice (INV-001)
            └── PaymentInAllocation ──┴── SalesInvoice (INV-002)
```

One payment can be split across several invoices (§13's worked example: ₹60,000 → ₹50,000 to
INV-001 + ₹10,000 to INV-002); one invoice can receive contributions from several different
payments over time (each a separate `PaymentInAllocation` row, from separate `PaymentIn` rows).

## 8. Advance / unallocated payments

The user is never forced to pick an invoice. A payment with `allocations = []` (or allocations
totalling less than `amount`) is valid and receivable — the unallocated remainder is a customer
advance, shown clearly on both the create form (§20) and the detail page. It carries no fake
invoice allocation; it's simply `amount` with nothing (or not everything) allocated. A future
Party Ledger (§11) would show this as a credit against the party, available to apply to a future
invoice — not implemented yet, since applying an *existing* payment's leftover advance to a new
invoice isn't built in this step (the workaround today: cancel and re-record, or allocate the
advance while the payment is still a draft, before receiving it).

## 9. Party restriction

Only `CUSTOMER` or `BOTH` parties are valid — `PaymentInCreateUpdateSerializer` re-scopes the
`party` field's queryset to `Party.objects.filter(company=company, is_active=True, party_type__in
=[CUSTOMER, BOTH])` in `__init__`, identical to how Sales Invoice restricts its own `party` field.
A supplier-only or inactive party id is simply not a valid choice — no separate IDOR check
needed. The frontend reuses the existing `PartySelect` with `filterType="CUSTOMER"`.

## 10. Invoice restriction and allocation rules

Enforced by `apps.payments.services.validate_allocations` — the **one** place every allocation
rule lives, called identically by create, update, and receive (§13) so they can never drift
apart:

- The invoice must belong to the same company (enforced structurally: the `invoice` field's
  queryset is scoped to the current company in the serializer's `__init__`).
- The invoice must belong to the **same party** as the payment (checked here, not in the
  serializer, since the party isn't known until the payload itself is parsed).
- The invoice must not be `DRAFT` or `CANCELLED`.
- The allocation amount must be `> 0` and must not exceed that invoice's *current* outstanding
  balance (`invoice.balance_amount`).
- The same invoice can't appear twice in one payment's allocation list.
- The allocations' total must not exceed the payment's own `amount`.

At **create/update** time (draft, nothing committed yet), this runs once for immediate user
feedback, without locking anything. At **receive** time (§13), it runs again with `lock=True`:
each invoice is re-fetched with `select_for_update()` so the check is against the freshest
possible outstanding balance and the row is held locked until the transaction commits — see §33
of the original spec / the concurrency note below.

## 11. Concurrency

Two payments can't over-allocate the same invoice. `receive_payment_in` wraps validation +
allocation replacement + `recalculate_paid_amount` in one `transaction.atomic()` block with the
invoice row **locked for the entire duration** (`select_for_update()`, held from the moment
validation re-checks the outstanding balance until the transaction commits). A second concurrent
`receive_payment_in` call against the same invoice blocks until the first one fully commits, then
sees the fresh `paid_amount` — so it either succeeds against the true remaining balance or is
correctly rejected, never both accepted against a stale balance.

## 12. Editing rules

| Status | Edit | Delete | Receive | Cancel |
| --- | --- | --- | --- | --- |
| `DRAFT` | ✅ | ✅ | ✅ | ❌ |
| `RECEIVED` | ❌ | ❌ | ❌ | ✅ |
| `CANCELLED` | ❌ | ❌ | ❌ | ❌ |

There is no "un-cancel." If a received payment needs correcting, the documented flow is: cancel
the old one (which cleanly reverses its invoice effect via §4), then record a new, correct
payment — preserving a complete, honest financial history rather than mutating it in place.

## 13. The receive flow

```python
services.create_payment_in(...)   # always DRAFT — validates allocations, but nothing
                                    # affects any invoice yet.
services.receive_payment_in(payment)  # DRAFT -> RECEIVED:
                                        #   1. re-validate every allocation with locking (§10/§11)
                                        #   2. persist the (re-validated, rounded) allocations
                                        #   3. flip status to RECEIVED
                                        #   4. recalculate_paid_amount() for every affected invoice
```

All inside one `transaction.atomic()` — if any allocation fails re-validation (e.g. another
payment already consumed the outstanding balance in the meantime), the entire receive is rolled
back: no partial state, no half-updated invoice.

**Worked example** (from the module spec, verified by `test_receive_payment_across_multiple_
invoices`): INV-001 ₹50,000, INV-002 ₹25,000; one ₹60,000 payment allocated ₹50,000 / ₹10,000.
After receiving: INV-001 → Paid ₹50,000, Balance ₹0, status `PAID`; INV-002 → Paid ₹10,000,
Balance ₹15,000, status `PARTIALLY_PAID`.

## 14. Cancellation

**Worked example** (verified by `test_cancel_payment_reverts_invoice_to_unpaid`): INV-003
₹50,000, one ₹20,000 payment received (invoice → Partially Paid, Paid ₹20,000, Balance
₹30,000). Cancelling that payment recalculates the invoice straight back to Paid ₹0, Balance
₹50,000, status `UNPAID` — because `recalculate_paid_amount` sums only `RECEIVED`-status
payments' allocations, and this payment is no longer one of them.

## 15. Invoice status update

Payment In **never re-implements** Sales Invoice's status logic — `recalculate_paid_amount`
(§4) delegates to `apps.sales.services.recompute_status_after_payment`, the exact function
Sales Invoice's own `finalize_invoice` uses. The same rules apply as documented in
[SALES_INVOICE_MODULE.md §3](SALES_INVOICE_MODULE.md#3-status): `Paid == 0` → `UNPAID`; `0 <
Paid < Grand Total` → `PARTIALLY_PAID`; `Paid >= Grand Total` → `PAID`; `OVERDUE` is a read-time
display overlay when a `PARTIALLY_PAID`/`UNPAID` invoice's due date has passed, and `DRAFT`/
`CANCELLED` invoices are never touched by any of this (payments can't even be allocated to them
in the first place — §10).

## 16. Financial validation summary

- `amount > 0` (model `MinValueValidator` + DB `CheckConstraint`, plus the same rule re-checked
  in `validate_allocations`).
- Every allocation `amount > 0` and `<= that invoice's current outstanding` (§10).
- Total allocations `<= payment.amount` (§10).
- Everything is `Decimal`; `apps.payments.services` imports `round_money` from
  `apps.sales.services` rather than redefining it (avoid two independent implementations of the
  same rounding rule).
- The backend never trusts a client-submitted `payment_number`, `status`, `company`, or
  `created_by` — every one of those is either server-derived or simply not a writable field.

## 17. Security

- Every endpoint requires authentication + `HasCompany`.
- Every queryset is scoped to `request.user.company` — a payment, or an invoice referenced in an
  allocation, belonging to another company simply doesn't exist from that queryset's point of
  view (404, not a leaked "exists but forbidden").
- `party`/`allocations.invoice` choices are re-scoped to the current company (and, for `party`,
  to `CUSTOMER`/`BOTH` types) in the serializer's `__init__` — an id belonging to another
  company or the wrong party type is never a valid choice, the same IDOR guard Sales Invoice
  uses for its own `party`/`item` fields.

## 18. REST API

All endpoints live under `/api/payments/in/`, require authentication + `HasCompany`, and are
scoped to the authenticated user's company.

```
GET    /api/payments/in/                  List (search, filter, paginate — see below)
POST   /api/payments/in/                  Create (always DRAFT)
GET    /api/payments/in/{id}/             Retrieve
PUT    /api/payments/in/{id}/             Replace (DRAFT only)
DELETE /api/payments/in/{id}/             Delete (DRAFT only)
POST   /api/payments/in/{id}/receive/     DRAFT -> RECEIVED (allocations take effect)
POST   /api/payments/in/{id}/cancel/      RECEIVED -> CANCELLED (invoices recalculated)
GET    /api/payments/in/{id}/pdf/         Real receipt PDF (application/pdf)
```

Plus, on the Sales side (since it's fundamentally a `SalesInvoice` query):

```
GET /api/sales/invoices/outstanding/?party={id}   Finalized, non-cancelled invoices with a
                                                    balance still owed for one party — unpaginated,
                                                    ordered oldest-due-first, then by invoice date.
```

**List query params:** `search` (payment number / party name / reference number), `status`
(`DRAFT`/`RECEIVED`/`CANCELLED`), `payment_mode`, `party` (id), `date_from`/`date_to` (on
`payment_date`), `ordering` (`payment_date`/`amount`/`created_at`), `page`/`page_size`.

List/detail querysets use `select_related("party", "created_by")` and
`prefetch_related("allocations", "allocations__invoice")` so paginated lists and single-payment
fetches never N+1 regardless of how many invoices a payment touches.

## 19. PDF and print

- **PDF** (`GET /api/payments/in/{id}/pdf/`, `apps/payments/pdf.py`) — a real, printable receipt
  built with ReportLab's Platypus layer, styled to match `apps.sales.pdf` (same page setup,
  accent color, fonts). Includes company name/address/GSTIN (from `Company`, blank fields
  omitted), payment number/date, party name/address/phone/GSTIN, payment mode, reference number,
  amount received, amount in words, the allocation table (if any), and a Total/Allocated/
  Unallocated summary, plus a signature line.
- **Print** (`/payments/in/{id}/print`, `frontend/src/pages/PaymentInPrintPage.tsx`) — a
  standalone route outside `AppLayout` (no sidebar/header/buttons), auto-triggering
  `window.print()`, A4-formatted. Shows payment data only, no company letterhead — same
  documented limitation as `SalesInvoicePrintPage` (no company-profile endpoint exposed to the
  frontend yet); use Download PDF for the fully branded document.

## 20. Amount in words

Reuses `apps.sales.utils.amount_in_words` — no second, independent implementation.

## 21. Frontend

| Route | Page | Notes |
| --- | --- | --- |
| `/payments/in` | `pages/PaymentInPage.tsx` | Table, search + status/mode/party/date-range filters, pagination, row actions (View/Edit-if-draft/Print/Download PDF/Cancel-if-received). |
| `/payments/in/new` | `pages/PaymentInNewPage.tsx` | `PaymentForm` in create mode. "Save Draft" creates a DRAFT; "Save & Receive" creates then immediately receives. |
| `/payments/in/{id}` | `pages/PaymentInDetailPage.tsx` | Payment Information, Party Information, Allocation, Summary, Notes, metadata. Actions vary by status (§12). |
| `/payments/in/{id}/edit` | `pages/PaymentInEditPage.tsx` | `PaymentForm` in edit mode, DRAFT only — redirects to the detail page otherwise. |
| `/payments/in/{id}/print` | `pages/PaymentInPrintPage.tsx` | Standalone, outside `AppLayout` (§19). |

**Reusable components** (`src/features/payments/`):

- `PaymentForm.tsx` — Payment Information, Invoice Allocation, Summary, Notes sections. When the
  selected party changes, allocations are cleared (never carried over to a different customer);
  outstanding invoices are fetched via `GET /api/sales/invoices/outstanding/` and merged into
  the allocation rows, preserving any amount the user already entered for a still-outstanding
  invoice.
- `InvoiceAllocationTable.tsx` — one row per outstanding invoice (rows are never added/removed
  by the user directly, only their `amount` is edited), plus an **Auto Allocate** button that
  fills rows in their existing oldest-due-first order until the payment amount is exhausted —
  the user can still edit any amount afterward. Shows a per-row error message when an
  allocation exceeds that invoice's outstanding balance.
- `PaymentSummary.tsx` — the live Payment Amount / Allocated / Unallocated display, including
  the "will remain as a customer advance" note when there's an unallocated remainder.
- `PaymentStatusBadge.tsx`, `PaymentModeBadge.tsx`, `PaymentFilters.tsx`.

`src/services/paymentInService.ts` follows the one-module-per-resource convention, including a
blob-based PDF download helper identical in shape to `salesInvoiceService.ts`'s.

**Live totals are computed on every render, never memoized** — the same lesson learned (and now
documented) in [SALES_INVOICE_MODULE.md §15](SALES_INVOICE_MODULE.md#15-frontend): React Hook
Form's `watch()` reuses the same array reference for a field array across renders even when a
nested leaf value changes, so a `useMemo` keyed on it would silently serve a stale total.

## 22. Future integration

Not implemented in this module — documented here so the discipline isn't lost when these are
eventually built:

- **Party receivable ledger.** There is still no running "how much does this customer owe"
  ledger — but the accounting flow this module is ready for is: Sales Invoice → Party
  Receivable `+₹50,000`; Payment In → Party Receivable `−₹20,000`; running Outstanding →
  `₹30,000`. This module doesn't create journal entries; a future ledger module would compute
  this the same way it already reads Sales Invoice data — by querying `SalesInvoice` and
  `PaymentIn`/`PaymentInAllocation` directly, not by introducing a parallel ledger table yet.
  `apps.parties.services.party_has_transactions` already checks Payment In (excluding drafts) so
  a party with payment history can't be silently hard-deleted, ahead of that ledger existing.
- **Cash/Bank Book.** `payment_mode` (`CASH`/`BANK`/`UPI`/`CHEQUE`/`OTHER`) is preserved exactly
  as entered specifically so a future Cash Book/Bank Book can group payments by where the money
  actually landed. No such book is implemented; this module just makes sure the data it would
  need is captured correctly today.
- **Applying an existing advance to a new invoice.** See §8 — recording a fresh advance and
  allocating it while still a draft is supported; retroactively applying a *previously received*
  payment's leftover unallocated balance to a brand-new invoice is not (today the workaround is
  cancel-and-re-record).
- **Company profile API.** Same gap noted in the Sales Invoice module — no `GET` endpoint
  exposes `Company` to the frontend yet, which is why the Print view has no letterhead.
