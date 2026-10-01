"""
Banking business logic, kept out of views/serializers — this codebase's
established service-layer convention (see apps.parties.services,
apps.payments.services, apps.expenses.services).

This module is the ONE place that:

- Decides whether a payment mode requires a bank/cash account, and which
  ``BankAccount.AccountType`` it requires (``mode_requires_account``/
  ``allowed_account_type_for_mode``) — reused by Payment In, Payment Out,
  and Expense serializers so the rule can never drift between the three.
- Validates a chosen account against its company and payment mode
  (``validate_transaction_account``) — the single gate Payment In/Out/
  Expense serializers call before saving a ``bank_account`` reference.
- Derives an account's balance, at any point in time, from its linked
  source transactions (``get_account_balance``/``get_account_balance_as_of``)
  — never a stored, independently-editable ``current_balance`` column (see
  apps.banking.models.BankAccount's docstring for why).
- Builds the Account Detail transaction preview (``get_account_transactions``/
  ``get_account_summary``) — a derived, read-only view exactly like
  ``apps.parties.services.get_party_ledger_entries``/``get_party_ledger_summary``,
  never a second, independently-stored ledger.

Money movement sources, Phase 1 (spec §11/§23):

    Money In:  Payment In  (apps.payments.models.PaymentIn,  status=RECEIVED)
    Money Out: Payment Out (apps.payments.models.PaymentOut, status=PAID)
               Expense     (apps.expenses.models.Expense,    status=RECORDED)

Sales Invoices, Purchase Bills, and Credit/Debit Notes are deliberately never
read here — an invoice doesn't move money in a bank account; only a payment
against it does (spec §23).

``PaymentIn``/``PaymentOut``/``Expense`` are never imported at module level:
``apps.banking`` loads *before* ``apps.payments``/``apps.expenses`` in
``LOCAL_APPS`` (see config/settings/base.py) specifically so those later
apps can import ``apps.banking.services`` at their own module level (a
forward reference, always safe) — the reverse would be a circular import.
Every function below that needs those models does the same local-import
dance ``apps.parties.services`` already established for the same reason.
The payment-mode string values below are therefore kept as literal
strings (identical to ``apps.payments.models.PaymentIn.PaymentMode``'s own
values) rather than imported from it, so this module has zero import-time
dependency on ``apps.payments`` at all.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Literal

from django.db.models import F, Sum
from django.db.models.functions import Coalesce

from .models import BankAccount

TransactionType = Literal["PAYMENT_IN", "PAYMENT_OUT", "EXPENSE"]

ENTRY_TYPE_LABELS = {
    "OPENING_BALANCE": "Opening Balance",
    "PAYMENT_IN": "Payment In",
    "PAYMENT_OUT": "Payment Out",
    "EXPENSE": "Expense",
}

# Which BankAccount.AccountType a given payment mode may post to, and
# whether an account is required at all for that mode. ``None`` means "no
# account required" — kept for OTHER, which is deliberately ambiguous
# (could be either cash or bank) rather than guessed. CASH is the only
# mode that requires a CASH account; every other concrete mode (BANK, UPI,
# CHEQUE) requires a BANK account. Add new payment modes to
# apps.payments.models.PaymentIn.PaymentMode first, then map them here —
# never invent a second, parallel payment-mode list (spec §52).
ACCOUNT_TYPE_BY_PAYMENT_MODE: dict[str, str | None] = {
    "CASH": BankAccount.AccountType.CASH,
    "BANK": BankAccount.AccountType.BANK,
    "UPI": BankAccount.AccountType.BANK,
    "CHEQUE": BankAccount.AccountType.BANK,
    "OTHER": None,
}


class BankingValidationError(Exception):
    """Raised for any invalid account/transaction input. ``errors`` is a DRF-style field-keyed dict."""

    def __init__(self, errors: dict[str, list[str]]) -> None:
        self.errors = errors
        super().__init__(str(errors))


# ---------------------------------------------------------------------------
# Payment mode <-> account type rules
# ---------------------------------------------------------------------------


def mode_requires_account(payment_mode: str) -> bool:
    """Whether ``payment_mode`` requires a bank/cash account to be selected at all."""
    return ACCOUNT_TYPE_BY_PAYMENT_MODE.get(payment_mode) is not None


def allowed_account_type_for_mode(payment_mode: str) -> str | None:
    """The single ``BankAccount.AccountType`` ``payment_mode`` may post to, or ``None`` if unconstrained."""
    return ACCOUNT_TYPE_BY_PAYMENT_MODE.get(payment_mode)


def validate_transaction_account(
    *,
    account: BankAccount | None,
    company,
    payment_mode: str,
    field: str = "bank_account",
) -> None:
    """
    The one gate Payment In/Payment Out/Expense serializers call before
    saving a ``bank_account`` reference (spec §14/§17/§21/§42).

    - If ``payment_mode`` requires an account (``mode_requires_account``)
      and none was given, that's an error — a new, finalized transaction
      must have somewhere its money is tracked as going.
    - An account belonging to another company is never valid (tenant
      isolation) — reported as a validation error rather than trusted
      silently, even though DRF's queryset-scoped ``PrimaryKeyRelatedField``
      (see apps.payments.serializers) already makes this practically
      unreachable; this is defense in depth, not the primary guard.
    - An inactive account cannot be selected (except when it's already the
      transaction's own current account — callers exclude that case by
      simply not calling this function when the account hasn't changed;
      see apps.payments.serializers.PaymentInCreateUpdateSerializer).
    - The account's type must match what the payment mode allows (a CASH
      payment mode can't post to a BANK account and vice versa).

    Existing rows created before this feature existed may have
    ``bank_account=None`` regardless of payment mode (spec §53/§54/§55) —
    this function is only ever called with the *new* value being saved,
    never retroactively against old data.
    """
    if account is None:
        if mode_requires_account(payment_mode):
            raise BankingValidationError(
                {field: ["Please select a bank/cash account for this payment."]}
            )
        return

    if account.company_id != company.id:
        raise BankingValidationError({field: ["This account does not belong to your company."]})

    if not account.is_active:
        raise BankingValidationError(
            {field: ["This bank/cash account is inactive and cannot be used for new transactions."]}
        )

    required_type = allowed_account_type_for_mode(payment_mode)
    if required_type is not None and account.account_type != required_type:
        label = BankAccount.AccountType(required_type).label
        raise BankingValidationError(
            {field: [f"This payment mode requires a {label} account."]}
        )


def validate_finalize_account(*, bank_account_id: int | None, company, payment_mode: str) -> None:
    """
    Re-run ``validate_transaction_account`` at the moment a draft becomes
    effective (receive/pay/record), against the account's *current* state.
    The draft-save check alone isn't enough: the account may have been
    deactivated since, and drafts saved before Banking existed carry
    ``bank_account=None`` even for modes that now require one (spec §53 —
    new finalized transactions must follow the account rule).
    """
    account = (
        BankAccount.objects.filter(pk=bank_account_id).first()
        if bank_account_id is not None
        else None
    )
    validate_transaction_account(account=account, company=company, payment_mode=payment_mode)


# ---------------------------------------------------------------------------
# Deletion / opening-balance-edit guards
# ---------------------------------------------------------------------------


def account_has_transactions(account: BankAccount) -> bool:
    """
    Whether ``account`` has any non-draft financial history (spec §26/§40/§43)
    — blocks hard deletion the same way ``apps.parties.services.party_has_transactions``
    blocks deleting a Party. A DRAFT payment/expense referencing this account
    doesn't count (it's discardable, not real history yet); CANCELLED does
    (it's still real financial history, only no longer effective).
    """
    from apps.expenses.models import Expense
    from apps.payments.models import PaymentIn, PaymentOut

    if PaymentIn.objects.filter(bank_account=account).exclude(status=PaymentIn.Status.DRAFT).exists():
        return True
    if (
        PaymentOut.objects.filter(bank_account=account)
        .exclude(status=PaymentOut.Status.DRAFT)
        .exists()
    ):
        return True
    return (
        Expense.objects.filter(bank_account=account).exclude(status=Expense.Status.DRAFT).exists()
    )


def account_has_effective_transactions(account: BankAccount) -> bool:
    """
    Whether ``account`` has any transaction that has actually moved money
    (RECEIVED/PAID/RECORDED) — guards opening balance/opening balance date
    edits (spec §48: "allow opening balance editing only when no effective
    transactions exist"). A strict subset of ``account_has_transactions``.
    """
    from apps.expenses.models import Expense
    from apps.payments.models import PaymentIn, PaymentOut

    if PaymentIn.objects.filter(bank_account=account, status=PaymentIn.Status.RECEIVED).exists():
        return True
    if PaymentOut.objects.filter(bank_account=account, status=PaymentOut.Status.PAID).exists():
        return True
    return Expense.objects.filter(bank_account=account, status=Expense.Status.RECORDED).exists()


# ---------------------------------------------------------------------------
# Balance calculation
# ---------------------------------------------------------------------------


def _opening_balance_effective(account: BankAccount, as_of_date: date | None) -> Decimal:
    """
    ``account.opening_balance`` if it's already "in effect" as of
    ``as_of_date`` — i.e. ``as_of_date`` is ``None`` (no cutoff — the plain
    "current balance" case, spec §9/§32) or ``opening_balance_date`` is null
    (always in effect) or on/before ``as_of_date`` (spec §34: a 01/04/2026
    opening balance must NOT be included when asked for the balance as of
    31/03/2026). Otherwise the account simply has no balance yet.
    """
    if as_of_date is None:
        return account.opening_balance
    if account.opening_balance_date is None or account.opening_balance_date <= as_of_date:
        return account.opening_balance
    return Decimal("0.00")


def _sum_effective_transactions(account: BankAccount, *, as_of_date: date | None) -> Decimal:
    """
    Net effect (+in, -out) of every effective transaction linked to
    ``account``, optionally up to ``as_of_date`` — one database ``Sum()``
    per source, driven by the same ``_ledger_sources`` table the ledger
    rows come from, so the balance and the ledger can never disagree about
    which records count.
    """
    zero = Decimal("0.00")
    net = zero
    for source in _ledger_sources():
        queryset = source["queryset"].filter(bank_account=account)
        if as_of_date is not None:
            queryset = queryset.filter(**{f"{source['date_field']}__lte": as_of_date})
        total = queryset.aggregate(total=Coalesce(Sum(source["amount_field"]), zero))["total"]
        net += total if source["direction"] == "in" else -total
    return net


def get_account_balance(account: BankAccount) -> Decimal:
    """
    The account's current balance (spec §9/§32):

        Opening Balance + Effective Payment In - Effective Payment Out - Effective Expense

    over the account's *entire* history — equivalent to
    ``get_account_balance_as_of(account, as_of_date=None)``.
    """
    return get_account_balance_as_of(account, as_of_date=None)


def get_account_balance_as_of(account: BankAccount, as_of_date: date | None) -> Decimal:
    """
    ``account``'s balance using only transactions on or before
    ``as_of_date`` (spec §33), or every transaction regardless of date when
    ``as_of_date`` is ``None`` (the plain "current balance" case). Reusable
    by future Cash Flow/Reports/Bank Ledger/Reconciliation work (spec §33) —
    never re-derive this calculation elsewhere.
    """
    return _opening_balance_effective(account, as_of_date) + _sum_effective_transactions(
        account, as_of_date=as_of_date
    )


# ---------------------------------------------------------------------------
# Account Detail transaction preview (derived, read-only — spec §29/§30/§58/§59)
# ---------------------------------------------------------------------------


def _ledger_sources() -> list[dict[str, Any]]:
    """
    Every money-movement source the ledger reads, declared once. Each entry
    names the model, the status that makes it effective, its date/amount/
    number fields, and which side of the ledger it lands on. A future type
    (e.g. BANK_TRANSFER_IN/OUT) is one more entry here — the sort, running
    balance, summary, filters, API and PDF all work from this list unchanged.
    """
    from apps.expenses.models import Expense
    from apps.payments.models import PaymentIn, PaymentOut

    return [
        {
            "entry_type": "PAYMENT_IN",
            "queryset": PaymentIn.objects.filter(status=PaymentIn.Status.RECEIVED),
            "date_field": "payment_date",
            "number_field": "payment_number",
            "amount_field": "amount",
            "direction": "in",
            "extra_fields": {"row_party": "party__name", "row_mode": "payment_mode"},
            "describe": lambda row: "Payment received",
        },
        {
            "entry_type": "PAYMENT_OUT",
            "queryset": PaymentOut.objects.filter(status=PaymentOut.Status.PAID),
            "date_field": "payment_date",
            "number_field": "payment_number",
            "amount_field": "amount",
            "direction": "out",
            "extra_fields": {"row_party": "party__name", "row_mode": "payment_mode"},
            "describe": lambda row: "Payment made",
        },
        {
            "entry_type": "EXPENSE",
            "queryset": Expense.objects.filter(status=Expense.Status.RECORDED),
            "date_field": "expense_date",
            "number_field": "expense_number",
            # total_amount = taxable + GST, Expense's authoritative paid
            # figure (apps.expenses.services.calculate_expense_totals).
            "amount_field": "total_amount",
            "direction": "out",
            "extra_fields": {
                "row_party": "party__name",
                "row_mode": "payment_mode",
                "row_category": "category__name",
            },
            "describe": lambda row: row["row_category"],
        },
    ]


def _collect_raw_entries(
    account: BankAccount, *, date_gte: date | None, date_lte: date | None
) -> list[dict[str, Any]]:
    """
    One DB query per source type, filtered by account, effective status and
    date in the database; ``values()`` pulls only the columns the ledger
    shows (party/category names via a join, never an N+1). Rows whose
    ``bank_account`` is NULL — records from before Banking existed — can
    never match, so they appear in no account's ledger.
    """
    entries: list[dict[str, Any]] = []
    for source in _ledger_sources():
        date_field = source["date_field"]
        queryset = source["queryset"].filter(bank_account=account)
        if date_gte is not None:
            queryset = queryset.filter(**{f"{date_field}__gte": date_gte})
        if date_lte is not None:
            queryset = queryset.filter(**{f"{date_field}__lte": date_lte})
        rows = queryset.values(
            "id",
            "created_at",
            date=F(date_field),
            number=F(source["number_field"]),
            amount_value=F(source["amount_field"]),
            **{alias: F(path) for alias, path in source["extra_fields"].items()},
        )
        for row in rows:
            amount = row["amount_value"]
            entries.append(
                {
                    "entry_type": source["entry_type"],
                    "transaction_date": row["date"],
                    "transaction_number": row["number"],
                    "description": source["describe"](row),
                    "party_name": row["row_party"] or "",
                    "payment_mode": row["row_mode"] or "",
                    "money_in": amount if source["direction"] == "in" else Decimal("0.00"),
                    "money_out": amount if source["direction"] == "out" else Decimal("0.00"),
                    "reference_type": source["entry_type"],
                    "reference_id": row["id"],
                    "created_at": row["created_at"],
                }
            )
    return entries


def _make_opening_entry(display_date: date | None, balance: Decimal) -> dict[str, Any]:
    return {
        "id": "opening-balance",
        "entry_type": "OPENING_BALANCE",
        "entry_type_display": ENTRY_TYPE_LABELS["OPENING_BALANCE"],
        "transaction_date": display_date,
        "transaction_number": "",
        "description": "Opening Balance",
        "party_name": "",
        "payment_mode": "",
        "money_in": balance if balance > 0 else Decimal("0.00"),
        "money_out": -balance if balance < 0 else Decimal("0.00"),
        "balance": balance,
        "reference_type": "OPENING_BALANCE",
        "reference_id": None,
    }


def _finalize_entry(raw: dict[str, Any], balance: Decimal) -> dict[str, Any]:
    return {
        "id": f"{raw['entry_type'].lower()}-{raw['reference_id']}",
        "entry_type": raw["entry_type"],
        "entry_type_display": ENTRY_TYPE_LABELS[raw["entry_type"]],
        "transaction_date": raw["transaction_date"],
        "transaction_number": raw["transaction_number"],
        "description": raw["description"],
        "party_name": raw["party_name"],
        "payment_mode": raw["payment_mode"],
        "money_in": raw["money_in"],
        "money_out": raw["money_out"],
        "balance": balance,
        "reference_type": raw["reference_type"],
        "reference_id": raw["reference_id"],
    }


def _opening_raw_entry(account: BankAccount) -> dict[str, Any]:
    """
    The opening balance, shaped like a real raw entry so it can be merged
    into the same sort/running-balance pipeline as real transactions when
    its own date falls inside a requested window (see ``get_account_transactions``).
    """
    amount = account.opening_balance
    return {
        "entry_type": "OPENING_BALANCE",
        "transaction_date": account.opening_balance_date,  # None = always in effect (spec §34)
        "transaction_number": "",
        "description": "Opening Balance",
        "party_name": "",
        "payment_mode": "",
        "money_in": amount if amount > 0 else Decimal("0.00"),
        "money_out": -amount if amount < 0 else Decimal("0.00"),
        "reference_type": "OPENING_BALANCE",
        "reference_id": -1,
        "created_at": account.created_at,
    }


def _entry_sort_key(entry: dict[str, Any]) -> tuple:
    # A null transaction_date only ever occurs on the opening entry (spec
    # §34's "always in effect") — sorts first, before every real, dated entry.
    sort_date = entry["transaction_date"] if entry["transaction_date"] is not None else date.min
    return (sort_date, entry["created_at"], entry["reference_id"])


def get_account_transactions(
    account: BankAccount, *, from_date: date | None = None, to_date: date | None = None
) -> list[dict[str, Any]]:
    """
    The account's transaction preview (spec §29/§30/§58/§59) — always starts
    with one OPENING_BALANCE row, sorted ``(date, created_at, id)`` ascending.
    This is a preview, not the full Bank Ledger report (spec §29/§58): every
    entry's ``balance`` is still the true running balance at that point in
    the account's *entire* history, never recomputed from only the visible
    page.

    A ``from_date`` re-bases the starting balance to whatever the account
    held the day before it (spec §59) — computed with
    ``get_account_balance_as_of``/``_sum_effective_transactions`` so it
    never drifts from the balance calculation itself. The opening balance's
    *own* dated row is only ever shown once: folded into that carried-
    forward starting figure when its date is before the window (the common
    case — an opening balance normally predates any real transaction), or
    merged into the sorted list at its real date when the date genuinely
    falls inside ``[from_date, to_date]`` (spec §34's worked example).
    """
    opening_effective_date = account.opening_balance_date
    opening_in_window = (
        from_date is not None
        and opening_effective_date is not None
        and opening_effective_date >= from_date
        and (to_date is None or opening_effective_date <= to_date)
    )

    if from_date is None:
        carried_forward = Decimal("0.00")
    elif opening_in_window:
        carried_forward = _sum_effective_transactions(account, as_of_date=from_date - timedelta(days=1))
    else:
        carried_forward = get_account_balance_as_of(account, from_date - timedelta(days=1))

    raw_entries = _collect_raw_entries(account, date_gte=from_date, date_lte=to_date)
    show_opening_own_row = from_date is None or opening_in_window
    if show_opening_own_row:
        raw_entries.append(_opening_raw_entry(account))
    raw_entries.sort(key=_entry_sort_key)

    entries: list[dict[str, Any]] = []
    balance = carried_forward
    if not show_opening_own_row:
        # Folded into carried_forward above — still shown as an explicit
        # leading row for context, dated at the window's own start.
        display_date = from_date or opening_effective_date or account.created_at.date()
        entries.append(_make_opening_entry(display_date, balance))

    for raw in raw_entries:
        balance += raw["money_in"] - raw["money_out"]
        if raw["entry_type"] == "OPENING_BALANCE":
            display_date = raw["transaction_date"] or account.created_at.date()
            entries.append(_make_opening_entry(display_date, balance))
        else:
            entries.append(_finalize_entry(raw, balance))

    return entries


def filter_account_transactions(
    entries: list[dict[str, Any]], *, transaction_type: str | None = None, search: str = ""
) -> list[dict[str, Any]]:
    """Display-only narrowing applied after balances are computed — mirrors ``apps.parties.services.filter_ledger_entries``."""
    result = entries
    if transaction_type:
        result = [e for e in result if e["entry_type"] in ("OPENING_BALANCE", transaction_type)]
    needle = search.strip().lower()
    if needle:
        result = [
            e
            for e in result
            if e["entry_type"] == "OPENING_BALANCE"
            or needle in e["transaction_number"].lower()
            or needle in e["description"].lower()
            or needle in e["party_name"].lower()
        ]
    return result


def get_account_summary(
    account: BankAccount, *, from_date: date | None = None, to_date: date | None = None
) -> dict[str, Any]:
    """Opening balance, total money in/out, and closing balance for the Account Detail cards (spec §29/§56)."""
    return _summarize(get_account_transactions(account, from_date=from_date, to_date=to_date))


def _summarize(entries: list[dict[str, Any]]) -> dict[str, Any]:
    """
    Found by ``entry_type`` rather than by position — a transaction
    backdated to before the account's own ``opening_balance_date`` can sort
    ahead of the opening row, and must still not be miscounted as "opening".
    Money in/out never include the opening balance itself (spec §56).
    """
    real_entries = [e for e in entries if e["entry_type"] != "OPENING_BALANCE"]
    opening_entries = [e for e in entries if e["entry_type"] == "OPENING_BALANCE"]

    total_money_in = sum((e["money_in"] for e in real_entries), Decimal("0.00"))
    total_money_out = sum((e["money_out"] for e in real_entries), Decimal("0.00"))
    opening_balance = opening_entries[0]["balance"] if opening_entries else Decimal("0.00")
    closing_balance = entries[-1]["balance"] if entries else opening_balance

    return {
        "opening_balance": opening_balance,
        "total_money_in": total_money_in,
        "total_money_out": total_money_out,
        "closing_balance": closing_balance,
        "entry_count": len(real_entries),
    }

LEDGER_TRANSACTION_TYPES = ("OPENING_BALANCE", "PAYMENT_IN", "PAYMENT_OUT", "EXPENSE")


def get_period_opening_balance(account: BankAccount, from_date: date | None) -> Decimal:
    """
    The balance a statement for ``[from_date, ...]`` starts from: everything
    effective strictly before ``from_date`` (spec §21). With no
    ``from_date`` the statement starts from nothing and the opening balance
    appears as its own first row instead.
    """
    if from_date is None:
        return Decimal("0.00")
    return get_account_balance_as_of(account, from_date - timedelta(days=1))


def get_closing_balance(account: BankAccount, as_of_date: date | None) -> Decimal:
    """Same as ``get_account_balance_as_of`` — named for statement callers (spec §57)."""
    return get_account_balance_as_of(account, as_of_date)


def get_account_ledger(
    account: BankAccount,
    *,
    from_date: date | None = None,
    to_date: date | None = None,
    transaction_type: str | None = None,
    search: str = "",
) -> dict[str, Any]:
    """
    The full Bank Ledger statement: every row for the date range with its
    true running balance, narrowed afterwards by ``transaction_type``/
    ``search`` for display only, plus a summary computed over the *whole*
    date range (never just the visible rows or page — spec §37). The
    summary deliberately ignores the display filters: opening + money in −
    money out = closing must always reconcile to the account balance, and a
    "Payment In only" view would otherwise report a closing figure the
    account never held.
    """
    entries = get_account_transactions(account, from_date=from_date, to_date=to_date)
    summary = _summarize(entries)
    rows = filter_account_transactions(entries, transaction_type=transaction_type, search=search)
    return {"summary": summary, "entries": rows}
