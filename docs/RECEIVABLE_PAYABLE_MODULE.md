# Receivable / Payable Module

An **outstanding-balance + aging view**, derived entirely at request time
from open Sales Invoices (Receivable) and open Purchase Bills (Payable) —
never a second, independently-stored accounting system. A new,
independent `apps.receivables` app holds no models at all; everything it
returns is computed from `apps.sales`, `apps.purchases`, `apps.payments`,
`apps.credit_notes`, and `apps.debit_notes` data that already exists.

Mirrors `apps.payments` (one app, two mirror-image directions — PaymentIn/
PaymentOut) in shape: one app, `receivables` (customer side) and
`payables` (supplier side), each with its own top-level URL prefix (the
same two-urls-files-in-one-app precedent `apps.inventory` set for
`/api/inventory/...` vs. `/api/stock-adjustments/...`).

## 1. What this is — and isn't

Not implemented, by design (spec's own non-goals list):

- A Reports module, a Dashboard redesign, a General Ledger, Journal
  Entries, double-entry accounting
- Payment reminders, collection workflows, supplier payment scheduling
- Any write capability — every endpoint in this module is `GET`-only
  (spec §50); a financial change always happens through the originating
  Sales Invoice / Purchase Bill / Payment In / Payment Out / Credit Note /
  Debit Note, never through this module

## 2. Outstanding calculation — reused, not reinvented

This module **directly copies** this codebase's own existing "open
document" query idiom rather than inventing a new formula:

```python
# apps.sales.views.SalesInvoiceOutstandingView already does this:
.exclude(status__in=[DRAFT, CANCELLED])
.annotate(effective_paid=ExpressionWrapper(F("paid_amount") + F("credited_amount"), ...))
.filter(effective_paid__lt=F("grand_total"))

# apps.purchases.views.PurchaseBillListCreateView's own OVERDUE filter branch:
status__in=[UNPAID, PARTIALLY_PAID], due_date__lt=today, effective_paid__lt=F("total_amount")
```

`apps.receivables.services.get_receivable_queryset`/`get_payable_queryset`
combine both forms of this same idiom: `status__in=OVERDUE_ELIGIBLE_STATUSES`
(imported directly from `apps.sales.services`/`apps.purchases.services` —
the exact existing constant, never a redefined copy) **and** the
`effective_paid__lt=F(total)` arithmetic guard, then add one more
annotation, `outstanding = total − paid − credited/debited`. Since a
document's status transitions to `PAID` at the exact moment
`effective_paid >= total` (see `_status_from_payment` in both `sales` and
`purchases` `services.py`), `outstanding` is *always* strictly positive
for every row this queryset returns — never clamped, unlike
`SalesInvoice.balance_amount`/`PurchaseBill.balance_amount`, because it
never needs to be.

## 3. Aging — two independent code paths, kept from drifting apart

- **Per-row** (`get_aging_bucket`/`calculate_days_overdue` in
  `apps.receivables.services`): plain Python, `(as_of_date - due_date).days`
  compared against fixed boundaries. Used by both the row-level serializer
  fields (`aging_bucket`, `days_overdue`) *and* — as a SQL `Case/When`
  annotation built from the same boundaries (`_aging_bucket_case`) — the
  list endpoints' `?aging_bucket=` filter.
- **Summary aggregates** (`get_receivable_summary`/`get_payable_summary`):
  one `Sum(..., filter=Q(due_date__...))` per bucket, expressed directly
  against `due_date` (never referencing the `aging_bucket` annotation from
  inside an aggregate's own `filter=` — Django does not reliably support
  that). `overdue` and `total_receivable`/`total_payable` are then **added
  up from the bucket sums in Python**, not computed as a separate parallel
  aggregate — so spec §36's reconciliation identities (`Total = Not Due +
  Due Today + Overdue`; `Overdue = sum of its 5 buckets`) hold by
  construction, not by coincidence. Verified directly:
  `ReconciliationTests` in both test files assert this identity, not just
  spot-check it.

Buckets: `NOT_DUE` (`due_date > as_of_date`), `DUE_TODAY` (`=`),
`OVERDUE_1_30`, `OVERDUE_31_60`, `OVERDUE_61_90`, `OVERDUE_91_180`,
`OVERDUE_180_PLUS` — boundaries inclusive on both ends (day 30 is in
`OVERDUE_1_30`, day 31 is in `OVERDUE_31_60`), verified by
`AgingBucketTests`.

## 4. `as_of_date`

Every endpoint accepts `?as_of_date=YYYY-MM-DD`, defaulting to
`timezone.localdate()` when omitted (spec §9) — never hardcoded `today()`
inside the aging logic itself; `as_of_date` is threaded through every
service function as an explicit parameter.

## 5. Due date — the stored snapshot, never recalculated

`due_date` is read directly off `SalesInvoice`/`PurchaseBill` — the exact
value stamped once at finalize time (`apps.sales.services.stamp_payment_term`/
the purchases equivalent) and never touched again, even if the party's
payment term changes later (spec §8/§25). This module doesn't call
`resolve_payment_term` or touch `payment_term_name`/`payment_term_days` at
all — those snapshot fields already did their job before this module ever
sees the document.

## 6. Payment/Note allocation — one document, one row

`get_receivable_queryset`/`get_payable_queryset` query `SalesInvoice`/
`PurchaseBill` directly — never `PaymentInAllocation`/`PaymentOutAllocation`.
A Payment In allocated across five invoices reduces each invoice's own
`paid_amount` (via `apps.sales.services.recalculate_paid_amount`, already
existing, unmodified) exactly once per invoice; this module's `outstanding`
column just reads that already-correct `paid_amount` — there is no
allocation-row-counting logic in this module at all, so there is nothing
here that *could* double-count (spec §21/§22/§64).

## 7. Party type scoping — automatic, not filtered

Spec §19 asks that Receivables only ever include CUSTOMER/BOTH parties and
Payables only SUPPLIER/BOTH. This module does not add an explicit
`party__party_type__in=[...]` filter for this — it's unconditionally true
by construction, since a `SalesInvoice` can only ever be created for a
CUSTOMER/BOTH party (`apps.sales.serializers` already enforces this) and a
`PurchaseBill` only for a SUPPLIER/BOTH party. Querying `SalesInvoice`/
`PurchaseBill` directly (rather than starting from `Party` and joining
out) makes the restriction automatic rather than a second, independently-
maintained rule that could drift from the first.

## 8. BOTH party — never netted

For a `BOTH` party, `get_receivable_summary(..., party_id=X)` and
`get_payable_summary(..., party_id=X)` are two independent calls against
two independent querysets (`SalesInvoice` vs. `PurchaseBill`) — there is
no code path that could combine them into one net figure (spec §20).
`PartyDetailPage`'s "View Receivables"/"View Payables" actions are shown
independently based on `party_type` for the same reason.

## 9. Company isolation

Every service function takes `company` as its first argument and every
query starts `filter(company=company, ...)` — the same pattern as every
other module in this codebase. `CompanyIsolationTests` in both API test
files verify a company can never see another company's invoices/bills,
even when explicitly requesting another company's party id.

## 10. REST API

```text
GET /api/receivables/              -> paginated, open Sales Invoices (spec §15)
GET /api/receivables/summary/      -> company-wide, or ?customer= scoped (spec §6/§17/§39)
GET /api/receivables/customers/    -> customer-wise outstanding list (spec §13)

GET /api/payables/                 -> paginated, open Purchase Bills (spec §16)
GET /api/payables/summary/         -> company-wide, or ?supplier= scoped (spec §7/§18/§40)
GET /api/payables/suppliers/       -> supplier-wise outstanding list (spec §14)
```

Shared query params on the list endpoints: `customer`/`supplier` (party
id), `aging_bucket`, `due_status` (`ALL`/`NOT_DUE`/`DUE_TODAY`/`OVERDUE`),
`as_of_date`, `from_date`/`to_date` (invoice/bill date range — **not**
`as_of_date`, which only affects aging), `search` (invoice/bill number or
party name), `ordering`, `page`/`page_size`
(`StandardPageNumberPagination`, same as every other list endpoint here).

No separate `GET /receivables/:party_id/` endpoint (spec §33 explicitly
says to avoid one if the main service can be reused) — the customer/
supplier detail pages call `.../summary/?customer=X` and `.../?customer=X`
directly, the same two endpoints the dashboard uses unscoped.

## 11. Permissions

`HasCompany` only — the same convention every other module in this
codebase follows (Inventory, Party Ledger, Credit/Debit Notes, ...). The
spec's own suggested `receivable.view`/`payable.view` permissions were not
added, since no granular permission system exists anywhere here to plug
them into.

## 12. Frontend

- `types/receivablePayable.ts`, `services/receivablePayableService.ts`
  (one file each, covering both directions — mirrors `types/payment.ts`
  covering both PaymentIn/PaymentOut).
- `features/receivables/` — `AgingBucketBadge.tsx`, `AgingBreakdownTable.tsx`
  (shared by both detail pages — the 7-bucket-plus-total shape is
  identical either way), `AgingSummaryCards.tsx` (shared by all four
  pages), `ReceivableFilters.tsx`/`PayableFilters.tsx` (customer-or-
  supplier / as-of-date / due-status / aging-bucket / date-range / search).
- Pages: `ReceivablesPage`/`PayablesPage` (dashboard summary + party-wise
  list, spec §6/§7/§13/§14), `ReceivableCustomerDetailPage`/
  `PayableSupplierDetailPage` (spec §17/§18/§39/§40 — summary, aging
  breakdown, open-document list with drill-down links to the real Sales
  Invoice/Purchase Bill detail pages, never a duplicate detail view — spec
  §43).
- `lib/utils.ts` gained `todayIso()` — the as-of-date filters' default,
  needed identically across all four new pages.
- Routes: `/receivables`, `/receivables/:partyId`, `/payables`,
  `/payables/:partyId`. Sidebar: a new **Accounting** section (Party
  Ledger moved here from Masters, plus Receivables/Payables) — matches the
  spec's own suggested grouping (§41).
- `PartyDetailPage.tsx` gained "View Receivables"/"View Payables" actions,
  shown per `party_type` (never both hidden, never both shown for a
  CUSTOMER-only or SUPPLIER-only party) — spec §42.

## 13. Tests

- `test_receivable_services.py` (28 tests) / `test_payable_services.py`
  (21 tests) — pure aging-bucket boundary tests; the spec's own exact
  worked examples (§52/§53) reproduced verbatim; every scenario in §61:
  one unpaid/partial/full payment/credit-or-debit-note/combined, multiple
  invoices, multiple customers, not-due/due-today/overdue, as-of-date
  reclassification, all cancellation scenarios, BOTH-party separation;
  reconciliation tests for §36 (total = parts), §62 (Receivable total =
  sum of open-document outstanding), and §63 (Party Ledger closing
  balance = Receivable/Payable total — see §14 below for the one
  documented exception).
- `test_receivable_api.py` (15 tests) / `test_payable_api.py` (11 tests)
  — pagination, every filter, invalid-date rejection, and company
  isolation (list/summary/customer-or-supplier-filter never leak another
  company's data, unauthenticated access rejected).

## 14. Assumptions

- **Party Ledger reconciliation (spec §63) holds when every Payment In/Out
  is fully allocated — not in the presence of an unallocated advance.**
  The Party Ledger (docs/PARTY_LEDGER_MODULE.md §5) counts a Payment In's
  *full* amount, including any unallocated/advance portion (per that
  module's own spec §38). This module's Receivable is defined, per *this*
  spec's own §3 ("Sales Invoice Total − Valid Payment In **Allocations**"),
  purely from each invoice's own `paid_amount` — which only ever reflects
  the *allocated* portion. The two will only disagree by the sum of any
  unallocated advance a customer/supplier is currently holding; every
  reconciliation test in this module uses fully-allocated scenarios (as
  every one of the spec's own worked examples does), where the identity
  holds exactly.
- `ordering` on the list endpoints is restricted to a small allow-list
  (`due_date`, `invoice_date`/`bill_date`, `outstanding`, each ±) rather
  than accepting any field name, consistent with this codebase never
  exposing raw `OrderingFilter` field lists on annotated querysets.
- No CSV/Excel export or PDF/print was added — no existing export
  infrastructure exists anywhere in this codebase to integrate with (same
  finding as docs/PARTY_LEDGER_MODULE.md §13), and both are explicitly
  marked optional in the spec.

## 15. Test/build results

- 75 new backend tests (49 service-level + 26 API-level), all passing.
- Full backend regression suite: see the module completion report for the
  final run's result.
- Frontend `tsc -b`, `eslint` (0 errors), and production `vite build` all
  clean.
- Live-browser verification (Playwright): reproduced spec §52's exact
  Receivable scenario (₹1,00,000 invoice − ₹40,000 payment − ₹10,000
  credit note = ₹50,000 outstanding, 5 days overdue, 1-30 Days Overdue)
  and §53's exact Payable scenario (₹80,000 bill − ₹20,000 payment −
  ₹10,000 debit note = ₹50,000 outstanding, 7 days overdue) end-to-end
  through the real UI — summary cards, aging breakdown, and the open-
  document table all matched exactly. Also confirmed the dashboard
  correctly aggregates across the company's full pre-existing data (not
  just the freshly-seeded scenario), and that Party Detail's View
  Receivables/View Payables actions are shown/hidden correctly per party
  type. Zero console errors throughout.
