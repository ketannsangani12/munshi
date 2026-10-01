# Banking Module — Phase 1

Tracks where the business's money is held — bank accounts and cash in hand
— and derives each account's balance from the payments and expenses that
moved money through it. A new `apps.banking` app with one model,
`BankAccount`. No bank transfers, reconciliation, statement import, bank
feeds, or ledger/report modules yet — those are later phases.

## 1. One model for bank and cash

`BankAccount.account_type` is `BANK` or `CASH`. "Cash in Hand" is just an
account with `account_type=CASH` and its bank fields (`bank_name`,
`account_number`, `ifsc_code`, `branch_name`) left blank — the same
one-model-with-a-type approach `Party` uses for customers/suppliers. The
serializer requires the bank fields for `BANK` and ignores them for `CASH`;
the form shows/hides them to match.

`account_name` is unique per company (DB constraint), not globally.

## 2. Balance is derived, never stored

There is no `current_balance` column. `apps.banking.services` computes it
on every read:

```text
Current Balance = Opening Balance
                + Payment In   (status RECEIVED)
                - Payment Out  (status PAID)
                - Expense      (status RECORDED, total_amount)
```

only over rows whose `bank_account` is this account, summed with one
database `Sum()` per source type (never by loading rows into Python).
Drafts and cancelled
documents never count, so cancelling a payment or expense reverses its
effect automatically without touching the source record. Sales Invoices,
Purchase Bills, and Credit/Debit Notes are never read: an invoice doesn't
move money, only a payment against it does.

A Payment In/Out allocated across several invoices/bills counts once, for
its full `amount` — the service reads `PaymentIn`/`PaymentOut` directly,
never the allocation rows.

`get_account_balance_as_of(account, date)` applies the same formula to
transactions dated on or before `date`. The opening balance counts only if
`opening_balance_date` is null or on/before `date`. This is the reusable
entry point for future Cash Flow, Bank Ledger, and Reconciliation work.

Opening balances are non-negative (same rule as `Party.opening_balance`).

## 3. Payment mode → account type

One mapping, `ACCOUNT_TYPE_BY_PAYMENT_MODE` in `apps.banking.services`,
built on the existing `PaymentIn.PaymentMode` values (Payment Out and
Expense reuse the same enum — no second payment-mode list):

| Payment mode | Account required | Account type |
|---|---|---|
| CASH | yes | CASH |
| BANK, UPI, CHEQUE | yes | BANK |
| OTHER | no | — |

`OTHER` is deliberately unconstrained: it could be either, so the module
doesn't guess.

## 4. Validation — at save *and* at finalize

`validate_transaction_account` is the single gate: the account must belong
to the user's company, be active, and match the mode's required type, and
it must be present when the mode requires one. It runs:

- when a Payment In/Out/Expense draft is saved (serializer `validate`), and
- again when the draft becomes effective — `receive_payment_in`,
  `pay_payment_out`, `record_expense` — via `validate_finalize_account`,
  against the account's *current* state, inside the existing
  `transaction.atomic()` block.

The second check matters because an account can be deactivated after a
draft was saved, and drafts created before Banking existed have
`bank_account=NULL`. Without it, money could post to an inactive account,
or a new effective transaction could skip the account rule entirely.

## 5. Editing and changing an account

Payment In, Payment Out, and Expense are editable only while `DRAFT` (the
existing rule in each module). So a draft's account can be changed freely,
and it has no balance effect until finalized. An effective transaction's
account can't change in place — the path is cancel and record a new one,
which the spec (§35) allows when the existing architecture doesn't
support safe editing. There is therefore no partial "moved from one
account to another" state to guard against.

Opening balance and opening balance date are editable only while the
account has no effective transactions
(`account_has_effective_transactions`); after that the serializer rejects
changes to them. Other fields stay editable.

## 6. Deactivation and deletion

`is_active=false` hides an account from new-transaction selection and
blocks finalizing drafts that point at it, while historical transactions
keep displaying it and keep counting toward its balance. An account with
any non-draft history can't be deleted (`account_has_transactions`) —
deactivate it instead. Activate/deactivate is a `PATCH` of `is_active`,
the same convention as Party.

## 7. Backward compatibility

Migrations add `bank_account` as a **nullable** foreign key on
`PaymentIn`, `PaymentOut`, and `Expense`. Existing rows keep
`bank_account=NULL` — no account is guessed retroactively, and a NULL row
never affects any account's balance. The UI shows "Account not assigned"
for such rows. Only transactions finalized from now on must follow the
account rule (§4).

## 8. REST API

```text
GET/POST             /api/banking/accounts/
GET/PUT/PATCH/DELETE /api/banking/accounts/{id}/     (DELETE blocked if history exists)
GET                  /api/banking/accounts/{id}/summary/
GET                  /api/banking/accounts/{id}/transactions/
```

`transactions/` is a read-only preview (not the future Bank Ledger):
opening balance row plus effective transactions, oldest first, each with a
running balance. `from_date` rebases the starting balance to the day
before (`get_account_balance_as_of`), so the balance column never depends
on which rows are visible. `transaction_type` and `search` narrow the rows
shown without changing the balances. List responses mask account numbers
(`XXXX XXXX 1234`).

Every query is scoped to `request.user.company`. Permissions follow the
codebase convention: `HasCompany` only — no granular
`bank_account.*` permission system exists to plug into.

## 9. Frontend

- Banking → Accounts: list with bank/cash/total summary cards, create/edit
  form (bank fields shown only for `BANK`), account detail with summary
  and transaction preview linking to the source Payment In/Out/Expense.
- `BankAccountSelect` in the Payment In, Payment Out, and Expense forms,
  filtered to active accounts of the mode's type, with the label marked
  required (`*`) only when the mode needs an account. Selecting an account
  shows its current balance as an informational hint — the backend
  recomputes it and never trusts a client figure.

## 10. Tests

`apps/banking/tests/` covers account CRUD, validation, company isolation,
duplicate names, balance and as-of-date calculations, cancellation,
allocations, the combined worked example, and the finalize-time guard
(deactivated account, legacy NULL draft, `OTHER` mode).
`test_banking_integration.py` reproduces the integration spec's worked
examples: combined account, two accounts, cash + bank, full flow, balance
as of each date, partially-allocated and split payments, GST expense
(`total_amount`), and legacy NULL-account Payment In/Out/Expense still
settling receivables and the Party Ledger without touching any account. Payment and
expense API tests cover the account field on each form.

Tests for other modules that finalize payments but aren't about banking
(ledger, receivables, notes, allocation arithmetic) use payment mode
`OTHER`, which legitimately needs no account.

## 11. Bank Ledger

A read-only, statement-style view of one bank/cash account, **derived** from
the same sources as the balance — no ledger table, no copied rows. Nothing
can be created, edited or deleted from it; every row links to its source
document, which stays the only place to change a money movement.

**Sources** (`_ledger_sources()` in `apps/banking/services.py` — the single
definition shared by the ledger rows *and* `get_account_balance`, so the two
can never disagree):

| Type | Source | Effective status | Amount | Direction |
|---|---|---|---|---|
| `OPENING_BALANCE` | `BankAccount.opening_balance` | — | opening balance | in |
| `PAYMENT_IN` | `PaymentIn` | `RECEIVED` | `amount` | in |
| `PAYMENT_OUT` | `PaymentOut` | `PAID` | `amount` | out |
| `EXPENSE` | `Expense` | `RECORDED` | `total_amount` | out |

Drafts, cancelled documents and legacy rows with no `bank_account` never
appear. A payment split across several invoices/bills is one row for its full
amount (allocations don't move money).

**Ordering and balance.** Rows sort by `(date, created_at, id)` —
deterministic even for same-day entries — and the running balance is
computed over *every* effective row from the opening balance onwards, before
pagination. Page 3 therefore continues exactly where page 2 ended.

**Period.** With `from_date`, the opening row is the balance at the end of
the previous day (`get_period_opening_balance`); `closing_balance` is the
balance at `to_date` (`get_closing_balance`), i.e. today's balance when no
end date is given.

**Display filters vs. summary.** `transaction_type` and `search` (matching
number, description and party name) only hide rows. The summary cards —
Opening, Money In, Money Out, Closing — always cover the whole date range, so
they reconcile to the account balance regardless of what is shown, and each
visible row keeps its true running balance. The opening row is always shown.

**API** (company-scoped; `account` from another company → 404):

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/banking/ledger/?account=&from_date=&to_date=&transaction_type=&search=&page=&page_size=` | Paginated rows + `account` + `summary` |
| GET | `/api/banking/ledger/pdf/?…same filters…` | All filtered rows as a PDF (`apps/banking/pdf.py`) |

`account` is required. Invalid dates, `from_date` after `to_date` and unknown
types return 400 in the standard error envelope. The `account` payload
carries only the masked account number.

**Scale.** Rows are filtered in the database (account, status, date) by the
composite `(bank_account, status, <date>)` indexes on PaymentIn, PaymentOut
and Expense, then merged and paginated in Python — the same approach as the
Party Ledger. Fine for SME volumes; a database-side `UNION` + window function
is the upgrade path if an account ever holds tens of thousands of rows.

**Extending.** Bank transfers (`BANK_TRANSFER_IN/OUT`, not implemented) will
be a new entry in `_ledger_sources()` plus a label and route on the
frontend — balance, ledger, summary and PDF pick it up automatically.

**Frontend.** `/banking/ledger` (Banking → Ledger), preselected via
`?account=` from Account Detail's **View Ledger**. `BankLedgerTable` is
shared with the Account Detail preview (`compact`), alongside
`BankLedgerFilters`, `BankLedgerSummary` and `BankTransactionTypeBadge`.
Printing uses the PDF; there is no CSV/Excel export (no export
infrastructure exists yet).

**Tests.** `apps/banking/tests/test_bank_ledger.py`: the worked statement,
period opening/closing, same-day ordering, multiple accounts, source mapping
(allocations, GST expense), effective status, filters, pagination balances,
API validation, auth, PDF and company isolation.
