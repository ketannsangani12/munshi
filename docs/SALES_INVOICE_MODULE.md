# Sales Invoice Module

Invoicing for the embroidery business's customers — sarees, chundadi, les patti, thread, and
embroidery services. This document covers the Sales Invoice module specifically; see
[ARCHITECTURE.md](ARCHITECTURE.md) for how it fits into the rest of the app (§2.6 tenant scoping,
§2.7 historical-snapshot discipline), [ITEMS_MODULE.md](ITEMS_MODULE.md) for the `Item`/`Party`
fields this module snapshots, and [PAYMENT_TERMS.md](PAYMENT_TERMS.md) for how `due_date` is
actually computed (§6 below only summarizes it).

Deliberately **not** implemented by this module (see §11): double-entry accounting,
e-invoice/e-way bill/GST filing, a payment gateway, recurring invoices, or multiple price lists.
Purchase Bills, Payment In/Out, Expenses, Credit/Debit Notes, Inventory
(docs/INVENTORY_MODULE.md — `finalize_invoice()`/`cancel_invoice()` call into it), a Party
receivable ledger (docs/PARTY_LEDGER_MODULE.md), and a Receivable aging view
(docs/RECEIVABLE_PAYABLE_MODULE.md) are now built. The module is designed so the rest of this list
can be added later without reshaping what already exists — that's the point of the "future
integration" notes throughout.

## 1. Models (`backend/apps/sales/models.py`)

### `SalesInvoice`

Company-scoped like every business model (`company = FK(Company, on_delete=PROTECT)`, never
accepted from the client). Key fields:

| Field | Type | Notes |
| --- | --- | --- |
| `invoice_number` | CharField, `editable=False` | Server-generated, immutable once set — see §2. |
| `party` | FK → Party, `PROTECT` | Must be `CUSTOMER` or `BOTH` — see §6. |
| `invoice_date` | DateField | |
| `due_date` | DateField | **Server-computed only** — `invoice_date + payment_term.days`, set by `apps.sales.services.stamp_payment_term`. Never a client-writable field. See [PAYMENT_TERMS.md](PAYMENT_TERMS.md) §6. |
| `payment_term` | FK → PaymentTerm, nullable, `PROTECT` | Live pointer, used only for "is this term in use" checks — never read directly for display. |
| `payment_term_name`, `payment_term_days` | CharField / PositiveIntegerField, nullable | Historical snapshot, frozen when the term was resolved — see PAYMENT_TERMS.md §6 for why. |
| `tax_mode` | choices | `INTRA_STATE` / `INTER_STATE` / `NO_TAX` — explicit, never inferred — see §5. |
| `discount_type`, `discount_value` | choices / Decimal | Invoice-level discount — see §4. |
| `subtotal`, `discount_amount`, `taxable_amount`, `cgst_amount`, `sgst_amount`, `igst_amount`, `tax_amount`, `grand_total` | Decimal | All server-computed — see §4. Never trust a client-submitted total. |
| `paid_amount` | Decimal, default 0 | Stored so `balance_amount` can be a property; **no Payment In exists yet to write to this field** — see §11. |
| `status` | choices | `DRAFT` / `UNPAID` / `PARTIALLY_PAID` / `PAID` / `CANCELLED`. `OVERDUE` is **never stored** — see §3. |
| `notes`, `terms_and_conditions` | TextField, blank OK | |
| `created_by` | FK → User, `SET_NULL` | |

`balance_amount` is a property (`grand_total - paid_amount`, clamped at 0), not a column.
`is_editable` (`status == DRAFT`) and `is_finalized` (`status not in (DRAFT, CANCELLED)`) are also
properties, used throughout the views/serializers instead of re-deriving the check inline.

### `SalesInvoiceItem`

`invoice` (FK, `CASCADE`) + `item` (FK → Item, `PROTECT`, `related_name="+"` — no reverse
accessor, since a line is never looked up starting from `Item`). The remaining fields are a
**mandatory historical snapshot**, copied from the live `Item` at line-creation time and never
re-read from `Item` afterwards: `item_name`, `item_code`, `hsn_sac`, `unit` (all plain
`CharField`s, not FKs). Editing the master `Item` later — a renamed item, a corrected HSN code, a
different GST rate — must never change a historical invoice line. This is the same discipline
described in ARCHITECTURE.md §2.7 and ITEMS_MODULE.md §7, now actually implemented.

Also: `description` (line-specific, optional), `quantity` (Decimal 12,3, > 0 — three decimal
places so fractional quantities like meters work), `rate` (Decimal 12,2, ≥ 0), `discount_type` /
`discount_value` / `discount_amount` (item-level discount, §4), `gst_rate` (Decimal 5,2, 0–100,
**copied at creation time, not joined live** — so a rate change on `Item` doesn't retroactively
change a finalized invoice's tax), `taxable_amount`, `cgst_amount` / `sgst_amount` / `igst_amount`
/ `tax_amount`, `amount` (the line's own total — see §4 for why this is independent of the
invoice-level discount), `sort_order`.

All monetary and quantity fields are `DecimalField`, never `float`. Every numeric constraint
(quantity > 0, rate ≥ 0, discount ≥ 0, GST 0–100) is enforced at both the serializer/service layer
*and* as a database `CheckConstraint` — belt and suspenders.

## 2. Invoice numbering

Configurable prefix (`Company.invoice_prefix`, default `"INV-"`) + a zero-padded sequence, e.g.
`INV-0001`. `apps.sales.services.generate_invoice_number(company)`:

- Locks the company's existing invoice rows with `select_for_update()` to make numbering
  race-safe under concurrent requests.
- Computes the next sequence from the **maximum existing numeric suffix** (parsed with a regex),
  not a row count — so deleting a draft (§8) never causes a number to be reused, and numbers stay
  monotonically increasing even after deletions.
- The number is assigned once, at creation, and is `editable=False` from then on — including
  after finalization. Nothing can change it later (see §7).

## 3. Status

Stored values: `DRAFT`, `UNPAID`, `PARTIALLY_PAID`, `PAID`, `CANCELLED`. **`OVERDUE` is never
written to the database** — it's a read-time overlay computed by
`apps.sales.services.display_status(invoice)`:

1. First derives the "true" payment status fresh from `paid_amount` vs. `grand_total`
   (`_status_from_payment`) — `DRAFT`/`CANCELLED` pass through unchanged; otherwise `PAID` if
   `paid_amount >= grand_total > 0`, `PARTIALLY_PAID` if `paid_amount > 0`, else `UNPAID`. This is
   deliberately **recomputed every time**, not read from the stored `status` column, so the
   displayed status can never silently drift out of sync with `paid_amount` (relevant once
   Payment In exists and updates `paid_amount` — see §11).
2. Then overlays `OVERDUE` on top, but only if the base status is `UNPAID` or `PARTIALLY_PAID`
   **and** `due_date` has passed **and** there's still a balance. `OVERDUE` never overrides
   `DRAFT`, `CANCELLED`, or `PAID`.

Both the list serializer and the detail serializer expose `status` as a `SerializerMethodField`
calling `display_status()` — the stored column is an implementation detail, not part of the
public API contract.

Because `OVERDUE` isn't a real column, filtering `?status=OVERDUE` needs its own queryset logic
(`SalesInvoiceListCreateView.get_queryset()`): it translates to `status__in=[UNPAID,
PARTIALLY_PAID], due_date__lt=today, paid_amount__lt=F("grand_total")`. Filtering by `?status=
UNPAID` or `?status=PARTIALLY_PAID` **excludes** that same overdue-matching set, so what the
filter returns always matches what the badge on-screen would show — there's no "Unpaid" filter
result that's secretly overdue.

## 4. Calculation (`apps.sales.services.calculate_invoice_totals`)

The **only** function that computes invoice totals — called by create, update, and duplicate, and
it is entirely free of Django/DB access (pure function of its inputs), which is what makes it
possible to unit-test exhaustively without a database (`apps/sales/tests/test_calculations.py`,
22 tests). The frontend has a line-for-line JS mirror
(`frontend/src/features/sales/calculations.ts`) for a live preview, but **the backend always
recalculates from scratch on save and is the sole source of truth** — nothing the client submits
as a total is ever trusted.

Order of operations, matching the worked example below exactly:

```
Line Subtotal  =  quantity × rate                          (per line)
Item Discount  =  % of Line Subtotal, or a capped fixed ₹   (per line, §4.1)
Line Taxable   =  Line Subtotal − Item Discount             (per line — this is what feeds GST)
Subtotal       =  Σ Line Taxable                            (invoice-level)
Invoice Disc.  =  % of Subtotal, or a capped fixed ₹        (invoice-level, §4.1)
Taxable Amount =  Subtotal − Invoice Discount
GST            =  computed per line at that line's own rate (§5), then the invoice-level
                   discount is prorated across lines by taxable-amount share purely to compute
                   the invoice's aggregate CGST/SGST/IGST (§4.2)
Grand Total    =  Taxable Amount + GST
```

**Worked example** (from the module spec, verified by
`test_module_worked_example_two_items_with_invoice_discount`): Item 1 — 100 × ₹50 = ₹5,000; Item 2
— 20 × ₹300 = ₹6,000; Subtotal ₹11,000; Invoice Discount ₹500; Taxable Amount ₹10,500; GST 5% =
₹525; **Grand Total ₹11,025**.

### 4.1 Discount validation (item- and invoice-level, identical rules)

`PERCENTAGE`: 0–100 inclusive (rejected above 100). `FIXED`: rejected if negative, and **capped
implicitly** — a fixed discount can never exceed its own basis amount (a line can't have negative
taxable amount, and the invoice discount can't exceed the subtotal). Shared validation lives in
`_validate_and_compute_discount()` so item and invoice discounts can never drift out of sync.

### 4.2 Why the invoice discount is *prorated*, not just subtracted once

Each line's own `amount` (`taxable_amount + tax_amount`) is deliberately **independent of the
invoice-level discount** — it only reflects that line's own item-level discount and its own GST
rate. That's necessary because line items can carry different GST rates (5% embroidery thread vs.
12% finished saree, say), so there's no single rate to apply an invoice-level discount's tax
effect to after the fact. Instead, the invoice discount is prorated **only for the purpose of
computing the invoice's aggregate CGST/SGST/IGST** — each line's share of the discount is
proportional to its share of the subtotal, then GST is recomputed on that line's post-proration
taxable amount, and the results are summed. `test_discount_prorated_across_differing_gst_rates`
verifies this with a mixed 5%/18% example. The invoice's `taxable_amount` and `grand_total` are
still computed the simple way (`Subtotal − Invoice Discount`, then `+ GST`) — proration only
affects the CGST/SGST/IGST split shown on the invoice, not the grand total itself.

### 4.3 Rounding

Every monetary value is a `Decimal`, quantized to 2 places with `ROUND_HALF_UP`
(`services.round_money`). Never `float`, anywhere in the calculation path.

## 5. Tax mode (GST)

An explicit `tax_mode` field is the **only** source of truth for how GST is split — there is no
implicit "look up the customer's state and figure it out" logic, deliberately, per the "keep the
accounting system simple" directive. `Company.state` exists only as a UI hint for the frontend to
pre-select a sensible default; it is never load-bearing for the actual calculation.

- `INTRA_STATE`: GST splits evenly into `cgst` + `sgst` (half the rate each).
- `INTER_STATE`: the full rate goes to `igst`.
- `NO_TAX`: no tax at all, regardless of any line's `gst_rate` — used for GST-unregistered
  businesses or non-taxable supplies.

There's no e-invoice, e-way bill, or GST filing integration, and HSN/SAC codes are stored as
free text only (same as Items — see ITEMS_MODULE.md).

## 6. Party and Item restrictions

- **Party**: `SalesInvoiceCreateUpdateSerializer` re-scopes the `party` field's queryset to
  `Party.objects.filter(company=company, is_active=True, party_type__in=[CUSTOMER, BOTH])` in
  `__init__` — a `SUPPLIER`-only party, an inactive party, or another company's party id is
  simply not a valid choice (fails validation the same way an unknown id would; no separate IDOR
  check needed). The frontend reuses the existing `PartySelect` with `filterType="CUSTOMER"`.
- **Item**: similarly re-scoped to `Item.objects.filter(company=company, is_active=True)` — all
  three item types (`PRODUCT`/`SERVICE`/`MATERIAL`) are sellable on an invoice. The frontend
  reuses the existing `ItemSelect` with no `filterType` restriction.
- **Payment term**: re-scoped the same way to `PaymentTerm.objects.filter(company=company,
  is_active=True)` (plus the currently-assigned term when editing, even if it's since gone
  inactive — an IDOR-safety nuance, see PAYMENT_TERMS.md §6). If the client doesn't supply one,
  `apps.settings.services.resolve_payment_term(company, party)` picks one automatically — see
  [PAYMENT_TERMS.md](PAYMENT_TERMS.md) §4/§6 for the full resolution and snapshot story.

## 7. Finalization, editing, and immutability

- A new invoice is always created as `DRAFT`.
- **Draft invoices** are freely editable (`PUT`) and deletable (`DELETE`) — enforced both in the
  view (`SalesInvoiceDetailView._require_draft`, checked before delegating to
  `update()`/`destroy()`) and implicitly by the frontend (the Edit route redirects to the
  read-only detail page if the invoice is no longer a draft). This same draft-only gate is what
  keeps payment term/due date changes possible only pre-finalization — there's no separate check
  for it (see [PAYMENT_TERMS.md](PAYMENT_TERMS.md) §6): editing `invoice_date` or `payment_term`
  on a draft recalculates `due_date`; a finalized invoice can't be edited at all, so its due date
  and payment term snapshot are frozen for good.
- **Finalizing** (`POST /api/sales/invoices/{id}/finalize/`) requires `DRAFT` status and at least
  one line item; moves status to `UNPAID` (immediately re-derived via `display_status`, so a
  backdated due date can finalize straight into effectively-overdue). Once finalized: the
  invoice's line items and totals lock (the whole record becomes read-only except for
  `paid_amount`/`status`, which nothing in this module currently writes to — that's Payment In's
  job, §11), and the invoice number is permanent.
- There is **no free-form editing of a finalized invoice**. Correcting a mistake means either
  Duplicate → fix → finalize a new one, or (once built) a Credit/Debit Note — deliberately not
  implemented here.

## 8. Cancellation, deletion, and duplication

- **Cancel** (`POST .../cancel/`) — soft only: sets `status = CANCELLED`, never deletes the row.
  Rejected if already cancelled, or **if `paid_amount > 0`** — this is the module's placeholder
  guard for the "don't cancel an invoice with money already collected against it" rule; once
  Payment In exists, cancellation should instead require unwinding/reversing that payment
  allocation first, not just being blocked outright. Documented here as the future requirement.
- **Delete** (`DELETE /api/sales/invoices/{id}/`) — draft-only (§7), physically removes the row.
  Requires confirmation on the frontend.
- **Duplicate** (`POST .../duplicate/`) — creates a **new, independent** `DRAFT` with a fresh
  invoice number and today's dates. Copies: party, items (rates/discounts/tax config per line),
  invoice-level tax mode/discount, notes, terms. **Never copies**: payment info, status, or the
  original invoice number. The original invoice is completely unaffected.

## 9. PDF and print

- **PDF** (`GET /api/sales/invoices/{id}/pdf/`, `apps/sales/pdf.py`) — a real, printable PDF built
  with ReportLab's Platypus layer (`SimpleDocTemplate` + `Table`/`Paragraph`), not a screenshot of
  the browser. Includes: company name/address/state/GSTIN (from `Company`, each field omitted if
  blank — see §12), invoice number/dates, customer name/address/phone/GSTIN, the line-item table
  (item + code + description, HSN/SAC, qty+unit, rate, discount, GST%, amount), the summary
  (Subtotal → conditional Discount → Taxable Amount → conditional CGST/SGST/IGST → Grand Total),
  amount in words (§10), notes/terms if present, and a "computer-generated invoice" footer. Uses
  `"Rs."` instead of the ₹ glyph — ReportLab's base fonts don't reliably render it, which is a
  well-known limitation of that library, not an oversight.
- **Print** (`/sales/invoices/{id}/print`, `frontend/src/pages/SalesInvoicePrintPage.tsx`) — a
  standalone route rendered **outside** `AppLayout` (see `AppRoutes.tsx`; still behind
  `ProtectedRoute`), so there's no sidebar/header/buttons in the printout. Auto-triggers
  `window.print()` on load, with `@page { size: A4; margin: 12mm }` for print. **Intentionally
  shows invoice data only — no company letterhead** (see §12 for why); use Download PDF for the
  fully branded document.

## 10. Amount in words

`apps.sales.utils.amount_in_words(amount: Decimal) -> str` — a small, self-contained
Indian-digit-grouping (crore/lakh/thousand, not the international billion/million grouping)
number-to-words converter, with its own unit tests. No external dependency was pulled in for
this; the PDF is the only current consumer. The frontend's Print view (§9) does not currently
duplicate this in JS — it shows the same numeric summary table as the detail page instead.

## 11. Explicitly deferred integrations

Documented here so the discipline isn't lost when these are eventually built — **none of this is
implemented today**:

- **Payment In.** `paid_amount` exists on `SalesInvoice` and `display_status()` already reacts
  correctly to it (§3), but nothing currently writes to it — there is no Payment In module, no
  payment-to-invoice allocation, and no partial-payment UI. `services.
  recompute_status_after_payment(invoice)` exists as the intended integration point: once Payment
  In is built, it should update `paid_amount` and call this function to persist the recomputed
  status, rather than reinventing the PAID/PARTIALLY_PAID/UNPAID logic elsewhere.
- **Party receivable ledger.** Now built — see docs/PARTY_LEDGER_MODULE.md (the running
  "how much does this customer owe" view) and docs/RECEIVABLE_PAYABLE_MODULE.md (the outstanding +
  aging view over open invoices specifically). Both read `SalesInvoice` directly, never a second
  stored figure. `apps.parties.services.party_has_transactions()` also now checks every one of
  Purchase Bills/Credit Notes/Debit Notes/Payment Out, not just Sales Invoices/Payment In.
- **Inventory.** Now built — see docs/INVENTORY_MODULE.md. Finalizing an invoice creates a `SALE`
  stock movement for each `track_inventory` line (`apps.sales.services.finalize_invoice()` calls
  `apps.inventory.services.record_sales_invoice_movements()`); cancelling reverses them. A
  `SERVICE` item can never have `track_inventory` on, so it never participates.
- **Credit/Debit Notes.** The only way to "undo" a finalized invoice today is Cancel (§8, soft,
  all-or-nothing) or Duplicate-and-fix-forward (§8). Partial corrections belong in a future
  Credit/Debit Note module, not in this one.
- **Company profile API.** There is no `GET` endpoint exposing `Company` (name/GSTIN/address/
  state/`invoice_prefix`) to the frontend yet — the PDF (§9) reads it directly on the backend,
  but the browser Print view can't, which is why it omits the letterhead. A lightweight
  read-only company-profile endpoint is a natural addition once a real Settings module exists
  (see §12) and would let the Print view show the same letterhead as the PDF.

## 12. Settings readiness

There's deliberately no full Settings module yet, but the invoice/PDF code already reads from
`Company` instead of hard-coding anything, so adding one later is additive:

- `invoice_prefix` (numbering, §2), `gstin`/`address`/`state` (PDF header, §9) already exist on
  `Company` (`backend/apps/companies/models.py`) and are read by `generate_invoice_number()` and
  `render_invoice_pdf()` respectively.
- Not yet modeled, but the PDF/print layout is structured so they're easy to slot in later: a
  company logo, a printed footer message, bank/UPI payment details, and a signature image/block.

## 13. REST API

All endpoints live under `/api/sales/`, require authentication + `HasCompany`, and are scoped to
the authenticated user's company exactly like Parties/Items.

```
GET    /api/sales/invoices/                  List (search, filter, paginate — see below)
POST   /api/sales/invoices/                  Create (always DRAFT)
GET    /api/sales/invoices/{id}/             Retrieve
PUT    /api/sales/invoices/{id}/             Replace (DRAFT only)
DELETE /api/sales/invoices/{id}/             Delete (DRAFT only)
POST   /api/sales/invoices/{id}/finalize/    DRAFT → UNPAID
POST   /api/sales/invoices/{id}/cancel/      → CANCELLED (rejected if paid_amount > 0)
POST   /api/sales/invoices/{id}/duplicate/   → new independent DRAFT
GET    /api/sales/invoices/{id}/pdf/         Real PDF (application/pdf)
```

**List query params:**

| Param | Meaning |
| --- | --- |
| `search` | Matches `invoice_number` or `party__name` (case-insensitive contains). |
| `status` | Any of `DRAFT`/`UNPAID`/`PARTIALLY_PAID`/`PAID`/`OVERDUE`/`CANCELLED` — `OVERDUE` handled specially (§3). |
| `party` | Party id. Non-numeric values are ignored, not a 500. |
| `date_from` / `date_to` | Inclusive range on `invoice_date`. Invalid dates are ignored, not a 500. |
| `ordering` | `invoice_date`, `due_date`, `grand_total`, `created_at` (prefix `-` to reverse). Default `-invoice_date,-id`. |

The list/detail querysets use `select_related("party", "created_by")` and
`prefetch_related("items", "items__item")` so paginated lists and single-invoice fetches never
N+1 regardless of how many line items an invoice has.

## 14. Validation summary

Frontend (Zod, `features/sales/invoice-schema.ts`) mirrors these for immediate feedback; the
backend (`calculate_invoice_totals` + `SalesInvoiceCreateUpdateSerializer`) remains authoritative:

- Party: required, must be an active `CUSTOMER`/`BOTH` party belonging to the current company.
- Invoice date: required. Due date: **not client-writable** — always `invoice_date +
  payment_term.days`, so it's structurally always `>= invoice_date` (payment term `days` can never
  be negative). See [PAYMENT_TERMS.md](PAYMENT_TERMS.md) §6.
- Payment term: optional on the request — if omitted, resolved automatically (PAYMENT_TERMS.md
  §4); if supplied, must be an active term belonging to the current company (or the invoice's own
  already-assigned term, if editing).
- At least one item line required to finalize (a draft may have zero lines, e.g. mid-edit).
- Quantity: > 0. Rate: ≥ 0. GST rate: 0–100.
- Item/invoice discount: `PERCENTAGE` 0–100; `FIXED` ≥ 0 and never exceeding its own basis.
- `items` must be resent in full on every update (`PUT`) — there is no partial line-item patch;
  the serializer requires `"items"` in the payload whenever updating an existing invoice.

## 15. Frontend

| Route | Page | Notes |
| --- | --- | --- |
| `/sales/invoices` | `pages/SalesInvoicesPage.tsx` | Table, search + status/party/date-range filters, pagination, row actions (View/Edit-if-draft/Print/Download PDF/Duplicate/Cancel-if-finalized). |
| `/sales/invoices/new` | `pages/SalesInvoiceNewPage.tsx` | `InvoiceForm` in create mode. "Save Draft" creates a DRAFT; "Save & Finalize" creates then immediately finalizes. |
| `/sales/invoices/{id}` | `pages/SalesInvoiceDetailPage.tsx` | Invoice Information, Items, Summary (+ Paid/Balance), Notes/Terms, metadata. Actions vary by status (§7/§8). |
| `/sales/invoices/{id}/edit` | `pages/SalesInvoiceEditPage.tsx` | `InvoiceForm` in edit mode, DRAFT only — redirects to the detail page otherwise. |
| `/sales/invoices/{id}/print` | `pages/SalesInvoicePrintPage.tsx` | Standalone, outside `AppLayout` (§9). |

**Reusable components added by this module** (`src/features/sales/`):

- `InvoiceForm.tsx` — the create/edit form (Invoice Information, Items, Summary, Additional
  sections). Reuses `PartySelect`/`ItemSelect` from the Parties/Items modules and
  `PaymentTermSelect` from `features/settings/` rather than building new pickers. Due Date is a
  disabled, read-only display, mirrored client-side from the selected payment term purely for UX
  — see [PAYMENT_TERMS.md](PAYMENT_TERMS.md) §11 for the full due-date/payment-term UI story.
- `InvoiceItemsTable.tsx` — dynamic line-item rows (`useFieldArray`). Selecting an item
  auto-populates name/unit/rate/GST from `ItemSelect`'s result and fetches the item's HSN/SAC
  (not present on the list-item shape) via a follow-up `getItem()` call — every populated field
  stays user-editable afterwards.
- `InvoiceSummary.tsx` — the live Subtotal/Discount/Taxable/CGST/SGST/IGST/Grand Total display,
  plus the invoice-level discount inputs.
- `calculations.ts` — the client-side mirror of `calculate_invoice_totals` (§4) used only for
  this live preview; the backend always recalculates and is authoritative on save.
- `InvoiceStatusBadge.tsx`, `InvoiceFilters.tsx`.

`src/services/salesInvoiceService.ts` follows the existing one-module-per-resource convention,
including a blob-based PDF download helper (`downloadInvoicePdf`) — the PDF endpoint requires the
`Authorization` header, so it's fetched via `apiClient` with `responseType: "blob"` and then
saved via a temporary `<a>` + `URL.createObjectURL`, rather than a plain `<a href>`.

**A note on `watch()` + array fields:** `InvoiceForm.tsx` computes its live totals as a plain
`const` on every render rather than memoizing with `useMemo`. React Hook Form's `watch()` returns
the *same* array reference for a field array across renders even when a nested leaf value inside
it changes (it mutates its internal store in place) — a `useMemo` keyed on that reference would
compare equal and silently keep serving a stale calculation. This was caught during manual
browser testing of this module (selecting an item or editing quantity/rate left the Summary
frozen at ₹0.00) and fixed by dropping the memoization; `calculateInvoiceTotals` is cheap enough
that recomputing on every keystroke is not a performance concern for a form with a handful of
line items. If a future module reaches for `useMemo`/`React.memo` around a `watch()`ed field
array value, it should recompute on every render.
