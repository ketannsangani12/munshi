# Reports Module — Phase 1

Twelve read-only reports derived from the existing modules. Reports never
store data and never recalculate a document. They read the totals, tax,
balances and stock movements the source modules already produced, and
those modules stay the only source of truth.

Not in this phase, on purpose: Profit & Loss, Bill Wise Profit, Trial
Balance, Balance Sheet, General Ledger/journals, inventory valuation
(FIFO/LIFO/weighted average/COGS), Bank Transfer and Bank Reconciliation.
Each needs an accounting or valuation foundation the app doesn't have yet.

## 1. Architecture

Code lives in `backend/apps/reports/`. There are no models and no migrations.

| File | Role |
|---|---|
| `definitions.py` | `ReportDefinition`, `Column`, `SummaryField`, `FilterSpec`, `ReportData`, `Section` |
| `registry.py` | The twelve definitions (`REPORTS`): columns, summary fields, filters, orderings, PDF totals |
| `params.py` | Parses and validates query parameters, scoped to the user's company |
| `services/common.py` | `effective_queryset` (which documents count), date-range and money helpers |
| `services/documents.py` | Sales Report and Purchase Report |
| `services/transactions.py` | Day Book and All Transactions |
| `services/aging.py` | Sale Aging and Purchase Aging |
| `services/cash.py` | Payment In, Payment Out and Expense reports |
| `services/banking.py` | Bank/Cash report |
| `services/stock.py` | Stock report |
| `services/tax.py` | GST / Tax Summary |
| `formatting.py` | Decimal → fixed-point strings for JSON and CSV (never floats) |
| `exports.py` | PDF (the existing ReportLab styles in `apps.sales.pdf`) and CSV (the standard-library `csv` module) |
| `views.py` / `urls.py` | Thin, generic views over the registry |

Each definition's `build(company, params)` returns `ReportData`: the rows,
a summary over **all** matching rows, and optional breakdown sections. The
rows are a queryset or a list. The JSON API paginates them; PDF and CSV
take every row. All three render from the same definition, so they show
the same figures.

The frontend is just as generic. `ReportPage` reads the catalogue
(`GET /api/reports/`) and renders filters, summary cards, sections and the
table from the definition. One `ReportTable` serves every report and every
section.

## 2. What counts ("effective" documents)

`services/common.effective_queryset` is the single rule for every report.
It matches what the source modules already treat as final:

| Source | Included |
|---|---|
| Sales Invoice, Purchase Bill | anything except DRAFT / CANCELLED |
| Credit Note, Debit Note | anything except DRAFT / CANCELLED |
| Payment In / Payment Out | RECEIVED / PAID only |
| Expense | RECORDED only |

Drafts and cancelled documents never contribute to a total. Business
dates are used throughout (`invoice_date`, `bill_date`, `payment_date`,
`expense_date`, `credit_note_date`, `debit_note_date`, `movement_date`),
never `created_at`.

## 3. The reports

| Report | Built from | Notes |
|---|---|---|
| **Sales** / **Purchase** | Stored invoice/bill totals | Credit/Debit Notes are shown separately (Gross − Notes = Net) and never change a document's total. Notes follow the period, party and item filters only; status and search describe invoices, not notes. Purchase Bill has no supplier-invoice-number field, so that column isn't shown. The status filter's OVERDUE is the same computed overlay the invoice/bill lists use. |
| **Day Book** / **All Transactions** | All seven document types | One normalised row per document, combined with `UNION ALL` and paginated in SQL. Money In/Out cover cash movements only (Payment In; Payment Out and Expenses). Invoices, bills and notes show an amount but move no money. This is a transaction list, not a double-entry journal. Day Book opens on today; All Transactions on everything. |
| **Sale Aging** / **Purchase Aging** | `apps.receivables.services` | Same querysets as the Receivables/Payables pages. The summary comes from `summarize_receivables` / `summarize_payables` over the same filtered queryset, so totals reconcile with those pages. Buckets use each document's stored due date, never the party's current term. Outstanding is current (it uses stored paid/credited amounts), exactly as in the Receivables module. |
| **Payment In** / **Payment Out** | Payment tables | Each payment's `amount` is summed once. The allocated amount comes from a per-row subquery and a separate aggregate on the allocation table, so a ₹50,000 payment split ₹30,000 + ₹20,000 reports ₹50,000. There's no status filter, because only one status (RECEIVED/PAID) is effective. |
| **Expenses** | Expense table | Stored GST. Includes a by-category breakdown; clicking a category filters the report to it. |
| **Bank/Cash** | `apps.banking.services.get_account_summary` | The same function behind the Bank Ledger summary and the account balance, so closing balances equal the Bank Ledger's for the same period. Inactive accounts are included (they can still hold money). Account numbers are masked. `as_of_date` means "closing as of" when no `to_date` is given. |
| **Stock** | `StockMovement` ledger | Quantities only. Opening (before `from_date`) + In (positive movements) − Out (negative movements) = Closing (up to `to_date`). This is the same sum as `inventory.get_stock_as_of` and the same in/out-by-sign split as Stock Detail. A cancelled document's reversal appears as its own movement. Stock status uses `inventory.stock_status`, now shared with the Inventory list and Stock Detail. Quantity totals aren't summed across items, because units differ. |
| **GST / Tax Summary** | Stored document tax | Per-rate figures come from `apps.sales.services.allocate_document_tax`, the step `calculate_invoice_totals` uses to spread the document discount across lines. Per-rate tax therefore sums to the stored tax exactly; the taxable value's paisa rounding residue goes to the document's largest line. NO_TAX documents report at 0%. Sources are shown side by side; no net GST liability is computed, since that needs an input-credit treatment the app doesn't model. |

## 4. API

All endpoints are GET only, authenticated, and require a company (`HasCompany`):

| Path | Returns |
|---|---|
| `/api/reports/` | `{results: [definition...]}` |
| `/api/reports/{slug}/` | `{count, next, previous, results, report, summary, sections, applied_filters}` |
| `/api/reports/{slug}/pdf/` | PDF of every filtered row: company, title, period, applied filters, summary, sections, rows, totals |
| `/api/reports/{slug}/csv/` | CSV of every filtered row |

The slugs are `sales`, `purchases`, `day-book`, `all-transactions`,
`sale-aging`, `purchase-aging`, `payment-in`, `payment-out`, `expenses`,
`bank-cash`, `stock` and `tax`.

Parameters (only those a report declares are read; the rest are ignored):
`from_date`, `to_date`, `as_of_date`, `party`, `item`, `bank_account`,
`category`, `status`, `transaction_type`, `payment_mode`, `account_type`,
`stock_status`, `aging_bucket`, `gst_rate`, `search`, `ordering`, `page`
and `page_size`. Invalid values return 400 in the standard error envelope.

**Company isolation.** The company always comes from `request.user.company`.
Every id parameter is looked up inside that company, so an id from
another company gets the same 400 as one that doesn't exist, and the
error never reveals which.

**Exports** are capped at 20,000 rows; above that the API asks you to
narrow the filters. In CSV, user-entered text that starts with `= + - @`
is prefixed with `'` so spreadsheets never run it as a formula.

## 5. Permissions

The app has no granular permission system yet (only the `role`
placeholder), and every other module gates on `IsAuthenticated` +
`HasCompany`. Reports do the same; no new `reports.view` permission is
added until permissions exist app-wide.

## 6. Performance

- Every report filters company, status and dates in the database and
  aggregates there. Joins are `select_related`. Item and line filters use
  `EXISTS`, so documents are never duplicated.
- A page's query count is constant: `QueryCountTests` asserts it doesn't
  grow with the number of rows.
- Existing indexes already cover the access paths: `(company, date)` and
  `(company, status)` on every document, foreign-key indexes on
  party/item/category, the `(bank_account, status, date)` indexes added for
  the Bank Ledger, and `(company, item)` / `(company, movement_date)` on
  stock movements. No new indexes were needed.
- The GST report loads only the line `taxable_amount`/`gst_rate` values for
  the filtered period, which it needs to split each document by rate
  exactly as the calculator did.

## 7. Shared refactors (behaviour unchanged, covered by existing tests)

- `apps.sales.services.allocate_document_tax`: extracted from
  `calculate_invoice_totals` so the GST report reuses the exact
  discount-share arithmetic.
- `apps.receivables.services.summarize_receivables` / `summarize_payables`:
  the bucket arithmetic, extracted from `get_*_summary` so any filtered
  queryset can be summarised.
- `apps.inventory.services.stock_status` / `stock_status_q`: one stock-status
  rule, previously written out in two serializers and the inventory list
  filter.

## 8. Tests

`backend/apps/reports/tests/` has 49 tests:

- Totals reconcile with stored documents.
- Drafts and cancelled records are excluded.
- Date, party, item, status and search filters.
- Credit/Debit Note handling.
- The summary is the same on every page.
- Every source appears once in Day Book / All Transactions, with no
  duplicates across pages and deterministic same-day ordering.
- Payment allocations are never double-counted (§93/§94).
- Expense categories and GST.
- Aging buckets and reconciliation with Receivables/Payables (§91/§92).
- Bank/Cash totals and reconciliation with the account balance and Bank Ledger (§96).
- Stock closing quantity of 118 and its match with `get_stock_as_of` (§97).
- GST by rate reconciles with stored tax, including a document discount (§98).
- Validation, authentication and read-only access.
- CSV/PDF, including formula neutralisation.
- Company isolation for every report and export.
- Constant query count.
