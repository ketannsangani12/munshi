# Credit Notes Module

A sales-side document that reduces a customer's outstanding receivable
against a specific Sales Invoice — sales returns, price adjustments,
billing corrections, damaged goods, or any other post-invoice customer
credit. A new, independent `apps.credit_notes` app, following the same
architecture already established by Purchase Bills and Payment Out.

## 1. What a Credit Note is — and isn't

A Credit Note is **not** a payment. Recording one never creates a
Payment In, never touches an existing Payment In record, and never
modifies a Sales Invoice's own stored `grand_total` (its history is
preserved exactly as issued). Instead:

```text
Outstanding = Invoice Total − Valid Payments − Valid Credit Notes
```

Example (the module's own end-to-end scenario, §13):

```text
Invoice:  ₹50,000
Payment:  ₹20,000  ->  Outstanding ₹30,000
Credit Note: ₹10,000  ->  Outstanding ₹20,000
Credit Note cancelled  ->  Outstanding reverts to ₹30,000
```

## 2. Models (`backend/apps/credit_notes/models.py`)

- **`CreditNote`** — the header. Mirrors `apps.sales.models.SalesInvoice`
  field-for-field wherever the concepts are identical, and
  `apps.purchases.models.PurchaseBill` for the `item_discount`/
  `round_off`/`total_amount` field shape (this module's own spec asked
  for those by name).
  - `credit_note_number` — its own independent sequence, never reuses a
    Sales Invoice number (`services.generate_credit_note_number`).
  - `party` — must be CUSTOMER or BOTH (the inverse of Purchase Bill's
    SUPPLIER/BOTH restriction).
  - `sales_invoice` — **required**. The one invoice this credit note is
    issued against (see §4 for why v1 is "one credit note, one invoice").
  - `reason` — a required enum (SALES_RETURN/PRICE_ADJUSTMENT/
    BILLING_CORRECTION/DISCOUNT/DAMAGED_GOODS/OTHER) plus an optional
    free-text `description`.
  - `subtotal`/`item_discount`/`invoice_discount`/`taxable_amount`/
    `cgst_amount`/`sgst_amount`/`igst_amount`/`tax_amount`/`round_off`/
    `total_amount` — always backend-computed
    (`services.calculate_credit_note_totals`), never accepted from the
    client.
  - `adjusted_amount` — always backend-computed
    (`services.recalculate_adjusted_amount`); `remaining_amount` is a
    `@property` (`total_amount - adjusted_amount`, never negative) —
    same discipline as `PurchaseBill.balance_amount`.
  - `status` — DRAFT / RECORDED / PARTIALLY_ADJUSTED / FULLY_ADJUSTED /
    CANCELLED (see §5).
- **`CreditNoteItem`** — one line per credited item, with the same
  historical-snapshot discipline as `SalesInvoiceItem`/`PurchaseBillItem`
  (item name/code/HSN-SAC/unit/rate/GST rate frozen at the time the line
  was added or loaded — see §6). No separate `cgst_rate`/`sgst_rate`/
  `igst_rate` fields: always derivable from `gst_rate` + `tax_mode`, same
  as `PurchaseBillItem`.
- **`CreditNoteAdjustment`** — how much of a credit note has been applied
  against a Sales Invoice. A plain join table (mirrors
  `PaymentInAllocation`) so a *future* multi-invoice adjustment UI can be
  added without a schema change — even though v1 only ever creates
  exactly one row per credit note (§4).

## 3. GST calculation — reuse, not a second engine

`apps.credit_notes.services.calculate_credit_note_totals` wraps
`apps.sales.services.calculate_invoice_totals` exactly the way
`apps.purchases.services.calculate_bill_totals` already does — genuine
reuse of the one pure calculation engine (it only ever compares
`tax_mode`/`discount_type` by string value), not a duplicated GST
implementation. Adds `item_discount` and whole-rupee `round_off`/
`total_amount` on top, identical shape to Purchase Bill.

## 4. Why "one credit note, one invoice" in v1

The spec explicitly permits this simplification ("the first
implementation may allow a Credit Note to be created against one Sales
Invoice") while asking the *schema* not to preclude a future
multi-invoice adjustment UI. `CreditNoteAdjustment` already has the right
shape for that (a plain join table, unique per `(credit_note,
sales_invoice)` pair); only the UI/API would need to grow a manual
allocation step later — there is deliberately no `/adjust/` endpoint
today. `record_credit_note` creates exactly one adjustment row, equal to
the entire `total_amount`, against the credit note's single
`sales_invoice`.

## 5. Status

```text
DRAFT -> RECORDED -> (immediately) FULLY_ADJUSTED -> CANCELLED
```

Recording always applies the *entire* credit note amount in the same
atomic operation (see §4), so `PARTIALLY_ADJUSTED` is schema-valid and
tested at the service layer (`_status_from_adjustment`), but is not
reachable through the current UI/API — it exists for a future
multi-invoice adjustment flow, exactly like `apps.payments`' "cannot yet
reallocate an advance" limitation was documented rather than silently
omitted (see docs/PAYMENT_OUT_MODULE.md §8).

A DRAFT credit note is deleted, not cancelled (`CreditNoteDetailView.destroy`,
guarded by `CreditNote.is_editable`); only RECORDED/PARTIALLY_ADJUSTED/
FULLY_ADJUSTED can be cancelled (`services.cancel_credit_note`).

## 6. Historical item snapshot

Identical discipline to every other line-item document here: `item_name`/
`item_code`/`hsn_sac`/`unit_name`/`rate`/`gst_rate` are copied onto
`CreditNoteItem` at the moment the line is added — either by hand or via
the frontend's "Load Invoice Items" convenience (which reads the
referenced Sales Invoice's *current* line snapshot, not the live Item).
Editing the master Item, or even the original invoice line, later never
changes an already-created credit note.

## 7. Over-crediting protection (`validate_credit_amount`)

```text
sum(every OTHER valid credit note's total_amount against this invoice)
  + this credit note's total_amount
  <= invoice.grand_total
```

"Valid" excludes DRAFT (hasn't consumed any capacity yet) and CANCELLED
(reversed). This is checked against the invoice's face value
(`grand_total`), **independent of how much has actually been paid** — a
fully-paid invoice can still be over-credited if the sum of its credit
notes alone would exceed its original total (see §9's worked example
below).

Checked twice:

- **At every draft create/update** (`apply_calculated_items`, unlocked) —
  early feedback, same discipline as Payment Out validating allocations
  at every save.
- **At record time** (`record_credit_note`, `select_for_update()`-locked)
  — the authoritative, concurrency-safe check. Two users racing to
  record credit notes against the same invoice's last remaining credit
  capacity can't both succeed (verified by
  `test_over_credit_rejected_at_record_when_another_credit_note_intervenes`).

`duplicate_credit_note` deliberately **skips** this check on the copy
itself (uses a lower-level `_persist_calculated_items` instead of
`apply_calculated_items`) — otherwise duplicating a credit note that
already consumed its invoice's entire eligible capacity could never even
produce an editable draft, unlike every other document's duplicate
feature here (Sales Invoice/Purchase Bill duplication always succeeds).
The duplicate is re-validated for real when the user records it.

## 8. Sales Invoice integration — extending, not rewriting

`SalesInvoice` gained one new field, `credited_amount` (mirrors
`paid_amount`'s own shape exactly), and `apps.sales.services` gained one
new function, `recalculate_credited_amount` — the sole place that field
is ever written, called by `apps.credit_notes.services` after recording
or cancelling a credit note (local import, same circular-import-avoidance
pattern `recalculate_paid_amount` already uses for Payment In).

Three existing pieces of Sales Invoice logic were **centralized**, per
the spec's own explicit instruction ("do not create conflicting status
calculations in multiple places") — never duplicated elsewhere:

- `_status_from_payment` (the one place `UNPAID`/`PARTIALLY_PAID`/`PAID`
  is derived) now compares `paid_amount + credited_amount` against
  `grand_total`, instead of `paid_amount` alone.
- `balance_amount` (the `@property`) now subtracts `credited_amount` too.
- `cancel_invoice`'s guard now also blocks cancelling an invoice that has
  `credited_amount > 0`, mirroring its existing `paid_amount > 0` guard.

A new read-only endpoint, `GET /api/sales/invoices/creditable/?party={id}`
(`SalesInvoiceCreditableView`/`CreditableInvoiceSerializer`), feeds the
Credit Note form's Sales Invoice selector and "Invoice Information" panel
— deliberately **not** filtered to only-outstanding invoices (unlike
`.../outstanding/`, used by Payment In): a fully-paid invoice is still a
valid credit note target (see §9).

## 9. Customer credit / refund preparation

```text
Invoice: ₹10,000, Payment: ₹10,000 (fully paid), Credit Note: ₹5,000
```

There is no outstanding invoice balance, yet the credit note is still
valid (₹5,000 ≤ the invoice's ₹10,000 face value) — the customer now has
an unrealized credit. This module does **not** auto-issue a refund or
auto-create a Payment Out; `CreditNote.remaining_amount`/
`adjusted_amount` simply preserve the data for a future customer-credit/
refund feature to build on, exactly as instructed.

## 10. Concurrency

`record_credit_note` re-validates with `select_for_update()` on the
invoice before creating the adjustment — the same lock-then-recheck
pattern `receive_payment_in`/`pay_payment_out` already use. Verified by
`test_over_credit_rejected_at_record_when_another_credit_note_intervenes`
(two drafts, each individually within the invoice's capacity alone, but
whose combined total exceeds it once both are recorded).

## 11. Cancellation

RECORDED/PARTIALLY_ADJUSTED/FULLY_ADJUSTED -> CANCELLED. Never physically
deletes the credit note or its adjustment row (kept for audit); instead
the linked invoice's `credited_amount`/status are recalculated, which
naturally excludes this credit note's adjustment now that its own status
is CANCELLED (`recalculate_credited_amount`'s own filter).

## 12. REST API

```text
GET/POST   /api/credit-notes/
GET/PUT/PATCH/DELETE /api/credit-notes/{id}/   (PUT/PATCH/DELETE: DRAFT only)
POST       /api/credit-notes/{id}/record/
POST       /api/credit-notes/{id}/cancel/
POST       /api/credit-notes/{id}/duplicate/
GET        /api/credit-notes/{id}/pdf/

GET        /api/sales/invoices/creditable/?party={id}   (new — see §8)
```

`/record/` isn't part of the bare CRUD/list shape — added following the
same precedent as Purchase Bill's `/finalize/` and Payment Out's `/pay/`:
the module's own status model requires *some* explicit DRAFT ->
RECORDED transition endpoint.

## 13. PDF and print

`apps.credit_notes.pdf.render_credit_note_pdf` reuses the exact same
ReportLab style constants as `apps.sales.pdf`/`apps.purchases.pdf`,
imported directly rather than redefined. Structurally mirrors the
Purchase Bill PDF almost exactly — "Customer"/"Credit Note Details" panel
instead of "Supplier"/"Bill Details", a Reference Invoice/Reason line, and
Adjusted/Remaining Credit instead of Paid/Balance.

## 14. Frontend

- `types/creditNote.ts`, `services/creditNoteService.ts`; `types/sales.ts`
  and `services/salesInvoiceService.ts` extended with `credited_amount`
  and `getCreditableInvoices`.
- `features/credit-notes/credit-note-schema.ts`,
  `CreditNoteItemsTable.tsx` (mirrors
  `features/sales/InvoiceItemsTable.tsx`), `CreditNoteSummary.tsx`,
  `CreditNoteStatusBadge.tsx`, `CreditNoteFilters.tsx`.
- `CreditNoteForm.tsx` — Customer/Invoice section, a conditional "Invoice
  Information" panel (Original Total/Paid/Existing Credit Notes/Available
  Credit/Outstanding — spec §21) once an invoice is selected, a "Load
  Invoice Items" action that seeds the items table from the invoice's
  current line snapshot (spec §22) while leaving every field editable,
  Items/Summary/Details sections, and the Save Draft / Save & Record
  pair.
- Pages: `CreditNotesPage`, `CreditNoteNewPage`, `CreditNoteEditPage`
  (DRAFT-only, bounces to detail otherwise), `CreditNoteDetailPage`,
  `CreditNotePrintPage`.
- Routes: `/credit-notes`, `/credit-notes/new`, `/credit-notes/:id`,
  `/credit-notes/:id/edit`, `/credit-notes/:id/print`. Sidebar: Sales →
  Invoices, Credit Notes.
- `SalesInvoiceDetailPage.tsx` gained one additive summary row ("Credit
  Notes", shown only when `credited_amount > 0`) between Paid Amount and
  Balance Due — the invoice UI now reflects valid credit notes, per spec
  §25, without any other change to that page.

## 15. Tests

- `apps/credit_notes/tests/test_credit_note_services.py` — pure
  calculation (no tax/intra/inter/item discount), numbering, credit-limit
  rules (within limit, exceeding invoice total, existing credit notes
  reduce eligible amount, drafts/cancelled don't count), lifecycle
  (record creates adjustment + updates invoice, cancel reverses it,
  duplicate always succeeds even post-full-consumption), invoice
  integration (payment + credit note combined outstanding, full
  settlement, cannot cancel an invoice with a valid credit note).
- `apps/credit_notes/tests/test_credit_note_api.py` — auth/isolation,
  creation validation (supplier-only/cross-company party rejected,
  different-customer/cross-company/draft/cancelled invoice rejected,
  over-credit rejected at creation and at record time under a
  simulated race, client-supplied totals ignored), draft editing,
  record/cancel, duplicate, the full §51 end-to-end scenario through the
  API, the new creditable-invoices endpoint, search/filtering, PDF, full
  company-isolation matrix.

## 16. Limitations

- No item-level cumulative-quantity ceiling ("credited qty ≤ original qty
  − previously credited qty") — the spec explicitly permits amount-level
  validation only for this first implementation (§23); implemented that
  way.
- One credit note applies to exactly one invoice (§4) — the schema
  supports a future multi-invoice UI, which isn't built yet.
- No automatic refund/Payment Out when a credit note creates an
  unrealized customer credit (§9) — deliberately out of scope; the data
  (`remaining_amount`) is preserved for a future feature.
- No per-action permission granularity beyond company membership, no
  Reports integration — consistent with every other module here and
  explicitly out of scope for this task. The Party Ledger
  (docs/PARTY_LEDGER_MODULE.md) does read from this module: a RECORDED/
  adjusted Credit Note appears there as a credit against the customer,
  cancelled ones don't.
- Inventory effect: **opt-in**, not automatic — recording a credit note
  only moves stock when `return_to_stock` is explicitly checked (a
  purely financial credit note, e.g. a price correction, never touches
  stock). See docs/INVENTORY_MODULE.md §6–§7.
