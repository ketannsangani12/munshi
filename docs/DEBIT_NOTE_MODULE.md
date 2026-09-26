# Debit Notes Module

A purchase-side document that reduces a supplier's outstanding payable
against a specific Purchase Bill — the exact mirror image of Credit Notes
(see docs/CREDIT_NOTE_MODULE.md), against Purchase Bills instead of Sales
Invoices, integrating with Payment Out instead of Payment In. A new,
independent `apps.debit_notes` app.

## 1. What a Debit Note is — and isn't

A Debit Note is **not** a payment. Recording one never creates a Payment
Out, never touches an existing Payment Out record, and never modifies a
Purchase Bill's own stored `total_amount` (its history is preserved
exactly as billed). Instead:

```text
Outstanding Payable = Bill Total − Valid Payment Out − Valid Debit Notes
```

Example (the module's own end-to-end scenario, §32):

```text
Purchase Bill: ₹100,000
Payment Out #1: ₹30,000  ->  Outstanding ₹70,000
Debit Note: ₹20,000       ->  Outstanding ₹50,000
Payment Out #2: ₹50,000   ->  Outstanding ₹0, Bill status PAID
```

## 2. Models (`backend/apps/debit_notes/models.py`)

- **`DebitNote`** — the header. Mirrors
  `apps.credit_notes.models.CreditNote` field-for-field, with the
  customer/invoice concepts swapped for supplier/bill:
  - `debit_note_number` — its own independent sequence, never reuses a
    Purchase Bill number (`services.generate_debit_note_number`).
  - `party` — must be SUPPLIER or BOTH (the inverse of Credit Note's
    CUSTOMER/BOTH restriction).
  - `purchase_bill` — **required**. The one bill this debit note is
    issued against (v1's "one document, one bill" simplification — same
    reasoning as Credit Note's `sales_invoice` field).
  - `reason` — PURCHASE_RETURN/PRICE_ADJUSTMENT/BILLING_CORRECTION/
    DISCOUNT/DAMAGED_GOODS/OTHER, plus an optional free-text `description`.
  - Computed financial fields (`subtotal`/`item_discount`/
    `invoice_discount`/`taxable_amount`/`cgst_amount`/`sgst_amount`/
    `igst_amount`/`tax_amount`/`round_off`/`total_amount`) — always
    backend-computed, never accepted from the client.
  - `adjusted_amount` — always backend-computed; `remaining_amount` is a
    `@property` (never negative) — same discipline as
    `PurchaseBill.balance_amount`/`CreditNote.remaining_amount`.
  - `status` — DRAFT / RECORDED / PARTIALLY_ADJUSTED / FULLY_ADJUSTED /
    CANCELLED (see §5).
- **`DebitNoteItem`** — one line per debited item, with the same
  historical-snapshot discipline as `PurchaseBillItem`/`CreditNoteItem`.
  No separate `cgst_rate`/`sgst_rate`/`igst_rate` fields (always
  derivable from `gst_rate` + `tax_mode`).
- **`DebitNoteAdjustment`** — how much of a Debit Note has been applied
  against a Purchase Bill. A plain join table (mirrors
  `CreditNoteAdjustment`/`PaymentOutAllocation`) — schema-ready for a
  future multi-bill adjustment UI, even though v1 only ever creates one
  row per Debit Note.

## 3. GST calculation — reuse, not a second engine

`apps.debit_notes.services.calculate_debit_note_totals` wraps
`apps.sales.services.calculate_invoice_totals` exactly the way
`apps.purchases.services.calculate_bill_totals`/
`apps.credit_notes.services.calculate_credit_note_totals` already do —
genuine reuse of the one pure calculation engine, not a duplicated GST
implementation. Adds `item_discount` and whole-rupee `round_off`/
`total_amount` on top, identical shape to Purchase Bill/Credit Note.

## 4. Why "one debit note, one bill" in v1

Same reasoning as Credit Note's own §4: the spec permits this
simplification while asking the schema not to preclude a future
multi-bill adjustment UI. `DebitNoteAdjustment` already has the right
shape (unique per `(debit_note, purchase_bill)` pair); only the UI/API
would need to grow a manual allocation step later. `record_debit_note`
creates exactly one adjustment row, equal to the entire `total_amount`,
against the debit note's single `purchase_bill`.

## 5. Status

```text
DRAFT -> RECORDED -> (immediately) FULLY_ADJUSTED -> CANCELLED
```

Recording always applies the *entire* debit note amount in the same
atomic operation, so `PARTIALLY_ADJUSTED` is schema-valid and tested at
the service layer, but not reachable through the current UI/API — it
exists for a future multi-bill adjustment flow (mirrors Credit Note's
own §5 exactly).

A DRAFT debit note is deleted, not cancelled; only RECORDED/
PARTIALLY_ADJUSTED/FULLY_ADJUSTED can be cancelled
(`services.cancel_debit_note`).

## 6. Historical item snapshot

Identical discipline to every other line-item document here: `item_name`/
`item_code`/`hsn_sac`/`unit_name`/`rate`/`gst_rate` are copied onto
`DebitNoteItem` at the moment the line is added — either by hand or via
the frontend's "Load Bill Items" convenience (which reads the referenced
Purchase Bill's *current* line snapshot). Editing the master Item, or
even the original bill line, later never changes an already-created
debit note.

## 7. Eligible amount — the one deliberate difference from Credit Notes

This is the most important distinction from the Credit Note module, and
is spelled out explicitly in the Debit Note spec (§10), so it's called
out here just as explicitly:

```text
Credit Note eligible amount  = Invoice Total − Existing Credit Notes
                                (payments received are IGNORED — a fully
                                paid invoice can still be credited, see
                                docs/CREDIT_NOTE_MODULE.md §9)

Debit Note eligible amount   = Bill Total − Valid Payment Out
                                − Existing Debit Notes
                                (payments made ARE subtracted)
```

`apps.debit_notes.services.validate_debit_amount` implements this exact
formula:

```python
eligible_remaining = purchase_bill.total_amount - purchase_bill.paid_amount - existing_debit_notes_total
```

Worked example (spec §29): Bill ₹50,000, Payment Out ₹40,000 → only
₹10,000 remains eligible; a ₹15,000 debit note is rejected. Verified by
`test_payment_out_reduces_eligible_amount` /
`test_payment_out_reduces_eligible_amount_at_record`.

Checked twice, same as Credit Note: at every draft create/update
(unlocked, early feedback) and at record time
(`select_for_update()`-locked, authoritative and concurrency-safe).
`duplicate_debit_note` deliberately skips this check on the copy itself,
for the same reason Credit Note's duplicate does (see
docs/CREDIT_NOTE_MODULE.md §7) — the copy must always succeed as an
editable DRAFT.

## 8. Purchase Bill integration — extending, not rewriting

`PurchaseBill` gained one new field, `debited_amount` (mirrors
`paid_amount`'s own shape exactly), and `apps.purchases.services` gained
one new function, `recalculate_debited_amount` — the sole place that
field is ever written, called by `apps.debit_notes.services` after
recording or cancelling a debit note (local import, same
circular-import-avoidance pattern `recalculate_paid_amount` already
uses for Payment Out).

Three existing pieces of Purchase Bill logic were **centralized**, never
duplicated elsewhere:

- `_status_from_payment` now compares `paid_amount + debited_amount`
  against `total_amount`, instead of `paid_amount` alone.
- `balance_amount` (the `@property`) now subtracts `debited_amount` too.
- `cancel_bill`'s guard now also blocks cancelling a bill that has
  `debited_amount > 0`, mirroring its existing `paid_amount > 0` guard.

A new read-only endpoint, `GET /api/purchase-bills/debitable/?party={id}`
(`PurchaseBillDebitableView`/`DebitablePurchaseBillSerializer`), feeds the
Debit Note form's Purchase Bill selector and "Bill Information" panel —
deliberately **not** filtered to only-outstanding bills (mirrors
`apps.sales.views.SalesInvoiceCreditableView`'s own reasoning): a
fully-paid bill is still a valid debit note target.

## 9. Concurrency

`record_debit_note` re-validates with `select_for_update()` on the bill
before creating the adjustment — the same lock-then-recheck pattern
`pay_payment_out`/`record_credit_note` already use. Verified by
`test_over_adjustment_rejected_at_record_when_another_debit_note_intervenes`
(two drafts, each individually within the bill's eligible amount alone,
but whose combined total exceeds it once both are recorded).

## 10. Cancellation

RECORDED/PARTIALLY_ADJUSTED/FULLY_ADJUSTED -> CANCELLED. Never physically
deletes the debit note or its adjustment row (kept for audit); instead
the linked bill's `debited_amount`/status are recalculated, which
naturally excludes this debit note's adjustment now that its own status
is CANCELLED.

## 11. REST API

```text
GET/POST   /api/debit-notes/
GET/PUT/PATCH/DELETE /api/debit-notes/{id}/   (PUT/PATCH/DELETE: DRAFT only)
POST       /api/debit-notes/{id}/record/
POST       /api/debit-notes/{id}/cancel/
POST       /api/debit-notes/{id}/duplicate/
GET        /api/debit-notes/{id}/pdf/

GET        /api/purchase-bills/debitable/?party={id}   (new — see §8)
```

`/record/` isn't part of the bare CRUD/list shape — added following the
same precedent as Purchase Bill's `/finalize/`, Payment Out's `/pay/`,
and Credit Note's `/record/`.

## 12. PDF and print

`apps.debit_notes.pdf.render_debit_note_pdf` reuses the exact same
ReportLab style constants as `apps.sales.pdf`, imported directly rather
than redefined. Structurally mirrors the Credit Note PDF almost exactly
— "Supplier"/"Debit Note Details" panel instead of "Customer"/"Credit
Note Details", "Against Bill" instead of "Against Invoice".

## 13. Frontend

- `types/debitNote.ts`, `services/debitNoteService.ts`;
  `types/purchaseBill.ts` and `services/purchaseBillService.ts` extended
  with `debited_amount` and `getDebitablePurchaseBills`.
- `features/debit-notes/debit-note-schema.ts`, `DebitNoteItemsTable.tsx`
  (mirrors `features/credit-notes/CreditNoteItemsTable.tsx`),
  `DebitNoteSummary.tsx`, `DebitNoteStatusBadge.tsx`, `DebitNoteFilters.tsx`.
- `DebitNoteForm.tsx` — Supplier/Bill section, a conditional "Bill
  Information" panel (original total/paid/existing debit notes/
  outstanding) once a bill is selected, a "Load Bill Items" action that
  seeds the items table from the bill's current line snapshot, Items/
  Summary/Details sections, and the Save Draft / Save & Record pair.
- Pages: `DebitNotesPage`, `DebitNoteNewPage`, `DebitNoteEditPage`
  (DRAFT-only, bounces to detail otherwise), `DebitNoteDetailPage`,
  `DebitNotePrintPage`.
- Routes: `/debit-notes`, `/debit-notes/new`, `/debit-notes/:id`,
  `/debit-notes/:id/edit`, `/debit-notes/:id/print`. Sidebar: Purchase →
  Bills, Debit Notes.
- `PurchaseBillDetailPage.tsx` gained one additive summary row ("Debit
  Notes", shown only when `debited_amount > 0`) between Paid Amount and
  Balance Due — mirrors the identical addition made to
  `SalesInvoiceDetailPage.tsx` for Credit Notes.

## 14. Tests

- `apps/debit_notes/tests/test_debit_note_services.py` — pure
  calculation, numbering, eligible-amount rules (within limit, exceeding
  bill total, Payment Out reduces eligible amount, existing debit notes
  reduce eligible amount, drafts/cancelled don't count), lifecycle
  (record creates adjustment + updates bill, cancel reverses it,
  duplicate always succeeds even post-full-consumption), Payment Out
  integration (the exact §32 scenario, cannot cancel a bill with a valid
  debit note).
- `apps/debit_notes/tests/test_debit_note_api.py` — auth/isolation,
  creation validation (customer-only/cross-company party rejected,
  different-supplier/cross-company/draft/cancelled bill rejected,
  over-adjustment rejected at creation and at record time under a
  simulated race, client-supplied totals ignored), draft editing,
  record/cancel, duplicate, the full §32 end-to-end scenario through the
  API, the new debitable-bills endpoint, search/filtering, PDF, full
  company-isolation matrix.

## 15. Limitations

- No item-level cumulative-quantity ceiling — amount-level validation
  only, per the spec's own explicit permission (mirrors Credit Note §16).
- One debit note applies to exactly one bill — the schema supports a
  future multi-bill UI, which isn't built yet.
- No per-action permission granularity beyond company membership, no
  Reports integration — consistent with every other module here and
  explicitly out of scope for this task. The Party Ledger
  (docs/PARTY_LEDGER_MODULE.md) does read from this module: a RECORDED/
  adjusted Debit Note appears there as a debit against the supplier,
  cancelled ones don't.
- Inventory effect: **opt-in**, not automatic — recording a debit note
  only moves stock when `return_to_supplier` is explicitly checked (a
  purely financial debit note, e.g. a price correction, never touches
  stock). See docs/INVENTORY_MODULE.md §6–§7.
