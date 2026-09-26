# Party Ledger Module

A **derived, read-only view** over a party's existing financial documents —
Sales Invoices, Payment In, Credit Notes (customer side) and Purchase
Bills, Payment Out, Debit Notes (supplier side) — computed at request time,
never a second, independently-stored accounting system. No new
transaction table exists anywhere in this module; `apps.parties.services`
gained the aggregation logic, and `apps.parties.views`/`urls.py`/
`serializers.py` gained two read-only endpoints. No new Django app.

## 1. What this is — and isn't

Not implemented, by design (matches every other module's non-goals list):

- Double-entry accounting, a General Ledger, a Chart of Accounts, Journal
  Entries, a Trial Balance
- Receivable/Payable Aging reports, a full Reports module, a Dashboard
  redesign
- Any effect from Inventory/stock movements — a Credit Note's
  `return_to_stock`/Debit Note's `return_to_supplier` flag (see
  docs/INVENTORY_MODULE.md §7) has **zero** bearing on the Party Ledger;
  only the document's own financial total matters here

## 2. Debit/credit sign convention

One rule, applied uniformly, with the *meaning* of "grows the balance"
flipped between the two ledger perspectives:

```text
Customer: Sales Invoice is always "+", Payment In / Credit Note are always "-"
Supplier: Purchase Bill  is always "+", Payment Out / Debit Note  are always "-"
```

Internally (`apps.parties.services._signed_delta`), every entry is first
given the *display* debit/credit amounts the spec's own examples show
(e.g. a Sales Invoice is `debit_amount=total, credit_amount=0`; a Purchase
Bill is `debit_amount=0, credit_amount=total`), and the running balance's
own change is `debit − credit` for a **customer** ledger but `credit −
debit` for a **supplier** ledger — the two formulas are algebraically the
same "+doc, −settlement" rule, just expressed through columns whose
labels differ per the spec's own worked examples (§2/§6/§7).

## 3. `apps.parties.services` — the aggregation

- **`_collect_raw_entries(party, ledger_type, date_gte, date_lte)`** — one
  real DB query per source document type (never the `*Allocation` join
  tables — see §5), always scoped to `party.company` and `party` first,
  returning plain dicts via `.values(...)` (no model instances, no joins
  needed since every field used is already a direct column).
- **`get_party_ledger_entries(party, ledger_type, from_date, to_date)`** —
  the full, chronological, *balanced* list: computes the period's opening
  balance by summing every effective entry strictly before `from_date`
  (spec §15) plus the party's own `opening_balance` (signed per §2's
  convention, folded in as the base — see §4 below for the one
  simplification made here), then walks the sorted `(date, created_at,
  reference_id)` list once, accumulating a running `balance` per row.
  Always returns one `OPENING_BALANCE` entry first, even when its
  computed balance is zero.
- **`filter_ledger_entries(entries, transaction_type, search)`** — a
  *display-only* narrowing applied **after** the above, so a row's
  `balance` always reflects the true running total (every transaction up
  to that point), never one recomputed from just the visible subset (spec
  §26 vs. §27's "don't recompute a different balance" concern, satisfied
  by strict ordering: balance first, filter second).
- **`get_party_ledger_summary(party, ledger_type, from_date, to_date)`** —
  opening/closing balance, total debit/credit, and per-type totals (Total
  Sales/Total Purchases, Total Payments, Total Credit/Debit Notes) for the
  summary cards — always over the *entire* filtered range, never one page.

## 4. Opening balance — a deliberate simplification

`Party` already had `opening_balance`/`opening_balance_type`; this module
added one field, `opening_balance_date` (nullable — see §9). The natural
reading of "a from_date before the stored opening-balance date" would
show the opening balance as its **own** dated row inside the visible
window instead of folding it into the base figure. This module
deliberately does **not** implement that split-row case: the stored
opening balance is always folded into the period's base opening figure,
regardless of how `from_date` compares to `opening_balance_date`. This
keeps `get_party_ledger_entries` simple and unambiguous (exactly one
`OPENING_BALANCE` row, always first, never duplicated) and is
arithmetically correct in every case — the *only* thing lost is placing
the balance visually at its own row position, in the rare scenario where
someone picks a `from_date` earlier than their party's own stated
opening-balance date. `opening_balance_date` otherwise still picks a
sensible **display date** for the always-present Opening Balance row when
no `from_date` filter is active (falls back to the party's `created_at`
date if neither is set).

## 5. Payment allocation — one payment, one entry

`_collect_raw_entries` queries `PaymentIn`/`PaymentOut` directly, **never**
`PaymentInAllocation`/`PaymentOutAllocation`. A payment allocated across
five invoices is still exactly one ledger row, for its full `amount` —
allocation is settlement metadata, not a second transaction (spec §37).
An unallocated/advance payment (no invoice at all) is queried identically
and still appears (spec §38) — there's no allocation-based `JOIN` to miss
it through.

## 6. Effective status per document type (spec §13)

| Document | Excluded | Included |
|---|---|---|
| Sales Invoice / Purchase Bill | DRAFT, CANCELLED | UNPAID, PARTIALLY_PAID, PAID (OVERDUE is display-only, never stored) |
| Credit Note / Debit Note | DRAFT, CANCELLED | RECORDED, PARTIALLY_ADJUSTED, FULLY_ADJUSTED |
| Payment In | everything except RECEIVED | RECEIVED |
| Payment Out | everything except PAID | PAID |

Cancelling any of these (spec §46) simply moves it out of this filter —
the ledger reflects *current* effective state, exactly as the spec asks,
with no separate cancellation-reversal row (unlike Inventory's
`StockMovement`, which is an append-only physical-quantity ledger for a
different reason — see docs/INVENTORY_MODULE.md §3 — the Party Ledger is
a live derived view, so simply re-querying "effective" documents is
sufficient and correct).

## 7. `party_has_transactions` — extended, not duplicated

This pre-existing deletion-safety check (`apps.parties.services`) only
checked Sales Invoices and Payment In before this module (from when those
were the only two document types that existed). Extended here to also
check Purchase Bills, Credit Notes, Debit Notes, and Payment Out — the
exact same six document types the ledger itself reads from — so a party
can never be hard-deleted while any of them still reference it.

## 8. REST API

```text
GET /api/parties/{id}/ledger/            -> paginated entries (PartyLedgerListView)
GET /api/parties/{id}/ledger/summary/    -> opening/closing balance + totals (PartyLedgerSummaryView)
```

Both replace the pre-existing `/api/parties/{id}/ledger/` **placeholder**
endpoint (`build_party_ledger`, which only ever returned the static
opening balance and an empty `entries: []` — removed) rather than adding
a competing endpoint elsewhere; `/summary/` is new. Query params, shared
by both:

```text
ledger_type       CUSTOMER | SUPPLIER — required for a BOTH party (spec §8/§22),
                  optional otherwise (defaults to the party's one valid type;
                  an explicit mismatched value is rejected, not silently swapped)
from_date         YYYY-MM-DD
to_date           YYYY-MM-DD
```

`ledger/` additionally accepts `transaction_type` (one real entry type;
`filter_ledger_entries`, §3), `search` (transaction number substring),
`page`/`page_size` (`StandardPageNumberPagination`, same as every other
list endpoint in this codebase).

**Pagination correctness (spec §27):** `get_party_ledger_entries` computes
every row's balance over the *entire* filtered date range in one pass
**before** pagination is applied — `PartyLedgerListView.paginate_queryset`
slices the already-balanced Python list. Page 5 of 20 shows the exact
same balance figures a client would see by fetching every page and
concatenating them; no separate "balance as of this page" computation
exists to drift from that.

**Deliberate scale trade-off:** unlike `StockMovementListView`'s window-
function running balance (one table, real SQL pagination), a Party
Ledger's rows come from up to three different Django models. Rather than
fight `QuerySet.union()`'s restrictions (no further `.annotate()`/
`Window()` after a union) or hand-roll raw SQL, this module fetches the
full filtered, date-bounded row set per source model (typically dozens to
low hundreds of rows for one party over a realistic date range — not
whole-company data, and not unbounded), merges and balances it in Python,
*then* paginates. Every source query is still company- and party-scoped
and date-bounded in the database (spec §32); only the final sort/balance/
paginate step happens in Python. Documented here as a conscious choice,
not an oversight.

## 9. `Party.opening_balance_date`

New nullable `DateField` (migration `parties/0004_party_opening_balance_date`).
Null means "predates any transaction" (the common case — see §4);
otherwise it picks the Opening Balance row's display date. Added to
`WRITABLE_FIELDS` on `PartyCreateUpdateSerializer` and to
`PartyForm.tsx`'s Financial Information card (an optional `DatePicker`
next to Balance Type).

## 10. Permissions

No new permission class — `HasCompany` only, the same convention every
other module in this codebase follows (Inventory, Credit/Debit Notes,
...). The spec's own suggested `party_ledger.view` permission was not
added, since no granular permission system exists anywhere here to plug
it into.

## 11. Frontend

- `types/partyLedger.ts`, `services/partyLedgerService.ts`.
- `features/party-ledger/PartyLedgerFilters.tsx` (party selector, a
  Customer/Supplier toggle shown only for a BOTH party, date range,
  transaction-type filter and search — the latter two shown only once a
  party is selected), `LedgerBalanceBadge.tsx` (Receivable/Payable/
  Advance/Settled — spec §24, never a bare unlabeled number).
- `pages/PartyLedgerPage.tsx` — reads an optional `?party=` query param to
  preselect a party (fetched via `getParty` when not already known from a
  `PartySelect` interaction), derives the *effective* ledger type at
  render time (never via `setState` in an effect — a CUSTOMER-only/
  SUPPLIER-only party's perspective is computed directly from
  `party.party_type`, not corrected after the fact), summary cards,
  paginated table with clickable references (`LEDGER_ENTRY_ROUTES`
  lookup by `reference_type`).
- `features/parties/PartySelect.tsx` gained one optional prop,
  `valueLabel` — shows the party's name immediately when a page
  preselects one by id (e.g. via `?party=`), before the component's own
  search-as-you-type query would otherwise have resolved it.
- `PartyDetailPage.tsx`: the old "Ledger" tab (which only ever showed a
  static empty state against the placeholder endpoint) is replaced by a
  "View Ledger" header action linking to `/party-ledger?party={id}`
  (spec §51). Its "Total Receivable"/"Total Payable" summary cards now
  read the *real* ledger closing balance (via `getPartyLedgerSummary`,
  gated by `closing_balance_label`) instead of just echoing the party's
  static `opening_balance` — the old code was misleading once real
  transactions existed, since it never reflected anything that happened
  after the party was created.
- `party-schema.ts`/`PartyForm.tsx`: `opening_balance_date` field.
- Route `/party-ledger`; sidebar: Masters → Parties, **Party Ledger**,
  Items.

## 12. Tests

- `apps/parties/tests/test_party_ledger_services.py` — every scenario in
  spec §43-§48: basic invoice, invoice+payment, invoice+credit note, the
  combined customer scenario; the supplier mirror of all four; date-range
  re-basing and pagination-independence; cancellation of all six document
  types; one payment allocated across two invoices staying one entry, plus
  an unallocated advance payment; a BOTH party's customer/supplier ledgers
  never mixing; both directions of `opening_balance_type` translated
  correctly into each ledger's sign convention.
- `apps/parties/tests/test_party_ledger_api.py` — `ledger_type` resolution
  and validation (BOTH requires it, a mismatched explicit value is
  rejected, invalid dates are rejected), paginated-envelope shape and
  balance stability across pages, `transaction_type`/`search` filtering
  (including that a filtered-out row's neighbor still shows the correct
  true balance), reference navigation fields, and company isolation
  (can't view another company's party's ledger/summary, can't leak its
  transactions into a same-numbered search, unauthenticated access
  rejected).
- `apps/parties/tests/test_party_api.py`'s pre-existing `PartyLedgerTests`
  updated for the new response shape (was asserting the old placeholder's
  `{party, opening_balance, entries: [], closing_balance}`).

## 13. Assumptions

- The opening-balance-date "split row" case (§4) is folded into the base
  figure rather than shown as its own mid-range row — a deliberate,
  documented simplification, not a gap.
- Pagination is computed over an in-Python-merged row set rather than a
  single SQL query (§8) — appropriate at one-party-at-a-time scale; would
  need revisiting only if a single party's per-period transaction count
  grew into the many thousands.
- `ledger_type` defaults to the party's one valid type when omitted
  (CUSTOMER-only/SUPPLIER-only parties), and is *required* (400 if
  missing) for a BOTH party — never silently defaulted to CUSTOMER for
  BOTH, since that would silently hide supplier-side activity.
- No CSV/Excel export was added — no existing export infrastructure exists
  anywhere in this codebase to integrate with, and the spec explicitly
  says not to add a new library "unless necessary" (§42); PDF/print was
  likewise left out of this pass, since it's marked fully optional (§41)
  and this module's scope was already large — the ledger UI/API stand on
  their own without it.

## 14. Test/build results

- 35 new backend tests (21 service-level + 14 API-level), all passing.
- Existing `apps.parties` suite (48 tests) updated for the new `/ledger/`
  response shape and passing.
- Full backend regression suite: see the module completion report for the
  final run's result.
- Frontend `tsc -b`, `eslint` (0 errors), and production `vite build` all
  clean.
- Live-browser verification (Playwright): seeded a real Opening Balance +
  Sales Invoice + Payment In (allocated) + Credit Note scenario
  (₹5,000 + ₹20,000 − ₹8,000 − ₹2,000 = ₹15,000 Receivable) via the actual
  service layer, then drove the UI end-to-end — Party Detail's "View
  Ledger" action, the ledger page's summary cards and table (all figures
  matched exactly), reference-number navigation links, and the
  transaction-type filter (confirmed a filtered-out row's neighbor still
  shows the true, unfiltered running balance) — zero console errors.
