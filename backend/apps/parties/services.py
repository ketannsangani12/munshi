"""
Party-related business logic kept out of views/serializers.

``party_has_transactions`` is written as a single function precisely so
that wiring in each new source of transactions happens in one place and
automatically makes deletion safety apply everywhere that calls it.

The Party Ledger (``get_party_ledger_entries``/``get_party_ledger_summary``)
is a **derived, read-only view** built from Sales Invoices, Purchase Bills,
Payment In/Out and Credit/Debit Notes at request time — never a second,
independently-stored accounting system. See docs/PARTY_LEDGER_MODULE.md for
the full write-up, including the debit/credit sign convention and how
pagination stays correct without ever computing a balance from only the
visible page.
"""

from datetime import date, timedelta
from decimal import Decimal
from typing import Literal

from .models import Party

LedgerType = Literal["CUSTOMER", "SUPPLIER"]

ENTRY_TYPE_LABELS = {
    "OPENING_BALANCE": "Opening Balance",
    "SALES_INVOICE": "Sales Invoice",
    "PAYMENT_IN": "Payment In",
    "CREDIT_NOTE": "Credit Note",
    "PURCHASE_BILL": "Purchase Bill",
    "PAYMENT_OUT": "Payment Out",
    "DEBIT_NOTE": "Debit Note",
}

CUSTOMER_ENTRY_TYPES = ("SALES_INVOICE", "PAYMENT_IN", "CREDIT_NOTE")
SUPPLIER_ENTRY_TYPES = ("PURCHASE_BILL", "PAYMENT_OUT", "DEBIT_NOTE")


def party_has_transactions(party: Party) -> bool:
    """
    Whether ``party`` has any transactional history that makes hard deletion
    unsafe. Checks every document/payment type the Party Ledger itself
    reads from — a party referenced by any of these, even in draft for the
    four document types (real work in progress, unlike a discardable draft
    payment), can no longer be hard-deleted, only deactivated.
    """
    # Local imports: every one of these apps depends on apps.parties (via a
    # string FK), and apps.parties loads early in LOCAL_APPS (see
    # config/settings/base.py) — importing them at module level here would
    # risk a circular import during Django's app-loading order.
    from apps.credit_notes.models import CreditNote
    from apps.debit_notes.models import DebitNote
    from apps.payments.models import PaymentIn, PaymentOut
    from apps.purchases.models import PurchaseBill
    from apps.sales.models import SalesInvoice

    if SalesInvoice.objects.filter(party=party).exists():
        return True
    if PurchaseBill.objects.filter(party=party).exists():
        return True
    if CreditNote.objects.filter(party=party).exists():
        return True
    if DebitNote.objects.filter(party=party).exists():
        return True
    if PaymentIn.objects.filter(party=party).exclude(status=PaymentIn.Status.DRAFT).exists():
        return True
    return PaymentOut.objects.filter(party=party).exclude(status=PaymentOut.Status.DRAFT).exists()


# ---------------------------------------------------------------------------
# Party Ledger
# ---------------------------------------------------------------------------


def _opening_balance_signed(party: Party, ledger_type: LedgerType) -> Decimal:
    """
    ``party.opening_balance`` translated into this ledger's signed
    convention: positive means "in the direction this ledger normally
    grows" — Receivable for CUSTOMER, Payable for SUPPLIER (spec §2).
    """
    natural_type = (
        Party.OpeningBalanceType.RECEIVABLE
        if ledger_type == "CUSTOMER"
        else Party.OpeningBalanceType.PAYABLE
    )
    if party.opening_balance_type == natural_type:
        return party.opening_balance
    return -party.opening_balance


def _signed_delta(ledger_type: LedgerType, debit_amount: Decimal, credit_amount: Decimal) -> Decimal:
    """
    The running balance's own change from one entry: +debit for CUSTOMER
    (a Sales Invoice raises what's receivable), and the mirror image
    (+credit) for SUPPLIER (a Purchase Bill raises what's payable) — see
    docs/PARTY_LEDGER_MODULE.md for the worked examples this matches.
    """
    if ledger_type == "CUSTOMER":
        return debit_amount - credit_amount
    return credit_amount - debit_amount


def _apply_date_bounds(queryset, date_field: str, date_gte: date | None, date_lte: date | None):
    if date_gte is not None:
        queryset = queryset.filter(**{f"{date_field}__gte": date_gte})
    if date_lte is not None:
        queryset = queryset.filter(**{f"{date_field}__lte": date_lte})
    return queryset


def _collect_raw_entries(
    party: Party,
    ledger_type: LedgerType,
    *,
    date_gte: date | None,
    date_lte: date | None,
) -> list[dict]:
    """
    One real DB query per source document type — always scoped to
    ``party.company`` and ``party`` first, then the requested date bounds
    — never a client-trusted company/party id, and never loading another
    party's or another company's rows. Only "financially effective"
    statuses are included (spec §13): DRAFT and CANCELLED are excluded for
    every document type; for Payment In/Out only the "money actually moved"
    status counts (RECEIVED / PAID).

    A single Payment In/Out row here is one ledger entry regardless of how
    many invoices/bills it's allocated across (spec §37) — this queries
    ``PaymentIn``/``PaymentOut`` directly, never their ``*Allocation``
    join tables, so allocation-level detail can never leak in as separate
    rows.
    """
    from apps.credit_notes.models import CreditNote
    from apps.debit_notes.models import DebitNote
    from apps.payments.models import PaymentIn, PaymentOut
    from apps.purchases.models import PurchaseBill
    from apps.sales.models import SalesInvoice

    entries: list[dict] = []

    if ledger_type == "CUSTOMER":
        invoices = SalesInvoice.objects.filter(company=party.company, party=party).exclude(
            status__in=[SalesInvoice.Status.DRAFT, SalesInvoice.Status.CANCELLED]
        )
        invoices = _apply_date_bounds(invoices, "invoice_date", date_gte, date_lte)
        for row in invoices.values("id", "invoice_date", "invoice_number", "grand_total", "created_at"):
            entries.append(
                {
                    "entry_type": "SALES_INVOICE",
                    "transaction_date": row["invoice_date"],
                    "transaction_number": row["invoice_number"],
                    "description": f"Sales Invoice #{row['invoice_number']}",
                    "debit_amount": row["grand_total"],
                    "credit_amount": Decimal("0.00"),
                    "reference_type": "SALES_INVOICE",
                    "reference_id": row["id"],
                    "payment_mode": None,
                    "notes": "",
                    "created_at": row["created_at"],
                }
            )

        payments = PaymentIn.objects.filter(
            company=party.company, party=party, status=PaymentIn.Status.RECEIVED
        )
        payments = _apply_date_bounds(payments, "payment_date", date_gte, date_lte)
        for row in payments.values(
            "id", "payment_date", "payment_number", "amount", "payment_mode", "created_at"
        ):
            entries.append(
                {
                    "entry_type": "PAYMENT_IN",
                    "transaction_date": row["payment_date"],
                    "transaction_number": row["payment_number"],
                    "description": "Payment received",
                    "debit_amount": Decimal("0.00"),
                    "credit_amount": row["amount"],
                    "reference_type": "PAYMENT_IN",
                    "reference_id": row["id"],
                    "payment_mode": row["payment_mode"],
                    "notes": "",
                    "created_at": row["created_at"],
                }
            )

        credit_notes = CreditNote.objects.filter(company=party.company, party=party).exclude(
            status__in=[CreditNote.Status.DRAFT, CreditNote.Status.CANCELLED]
        )
        credit_notes = _apply_date_bounds(credit_notes, "credit_note_date", date_gte, date_lte)
        for row in credit_notes.values(
            "id", "credit_note_date", "credit_note_number", "total_amount", "created_at"
        ):
            entries.append(
                {
                    "entry_type": "CREDIT_NOTE",
                    "transaction_date": row["credit_note_date"],
                    "transaction_number": row["credit_note_number"],
                    "description": f"Credit Note #{row['credit_note_number']}",
                    "debit_amount": Decimal("0.00"),
                    "credit_amount": row["total_amount"],
                    "reference_type": "CREDIT_NOTE",
                    "reference_id": row["id"],
                    "payment_mode": None,
                    "notes": "",
                    "created_at": row["created_at"],
                }
            )

    else:  # SUPPLIER
        bills = PurchaseBill.objects.filter(company=party.company, party=party).exclude(
            status__in=[PurchaseBill.Status.DRAFT, PurchaseBill.Status.CANCELLED]
        )
        bills = _apply_date_bounds(bills, "bill_date", date_gte, date_lte)
        for row in bills.values("id", "bill_date", "bill_number", "total_amount", "created_at"):
            entries.append(
                {
                    "entry_type": "PURCHASE_BILL",
                    "transaction_date": row["bill_date"],
                    "transaction_number": row["bill_number"],
                    "description": f"Purchase Bill #{row['bill_number']}",
                    "debit_amount": Decimal("0.00"),
                    "credit_amount": row["total_amount"],
                    "reference_type": "PURCHASE_BILL",
                    "reference_id": row["id"],
                    "payment_mode": None,
                    "notes": "",
                    "created_at": row["created_at"],
                }
            )

        payments = PaymentOut.objects.filter(
            company=party.company, party=party, status=PaymentOut.Status.PAID
        )
        payments = _apply_date_bounds(payments, "payment_date", date_gte, date_lte)
        for row in payments.values(
            "id", "payment_date", "payment_number", "amount", "payment_mode", "created_at"
        ):
            entries.append(
                {
                    "entry_type": "PAYMENT_OUT",
                    "transaction_date": row["payment_date"],
                    "transaction_number": row["payment_number"],
                    "description": "Payment made to supplier",
                    "debit_amount": row["amount"],
                    "credit_amount": Decimal("0.00"),
                    "reference_type": "PAYMENT_OUT",
                    "reference_id": row["id"],
                    "payment_mode": row["payment_mode"],
                    "notes": "",
                    "created_at": row["created_at"],
                }
            )

        debit_notes = DebitNote.objects.filter(company=party.company, party=party).exclude(
            status__in=[DebitNote.Status.DRAFT, DebitNote.Status.CANCELLED]
        )
        debit_notes = _apply_date_bounds(debit_notes, "debit_note_date", date_gte, date_lte)
        for row in debit_notes.values(
            "id", "debit_note_date", "debit_note_number", "total_amount", "created_at"
        ):
            entries.append(
                {
                    "entry_type": "DEBIT_NOTE",
                    "transaction_date": row["debit_note_date"],
                    "transaction_number": row["debit_note_number"],
                    "description": f"Debit Note #{row['debit_note_number']}",
                    "debit_amount": row["total_amount"],
                    "credit_amount": Decimal("0.00"),
                    "reference_type": "DEBIT_NOTE",
                    "reference_id": row["id"],
                    "payment_mode": None,
                    "notes": "",
                    "created_at": row["created_at"],
                }
            )

    return entries


def _make_opening_entry(display_date: date | None, balance: Decimal) -> dict:
    return {
        "id": "opening-balance",
        "entry_type": "OPENING_BALANCE",
        "entry_type_display": ENTRY_TYPE_LABELS["OPENING_BALANCE"],
        "transaction_date": display_date,
        "transaction_number": "",
        "description": "Opening Balance",
        "debit_amount": balance if balance > 0 else Decimal("0.00"),
        "credit_amount": -balance if balance < 0 else Decimal("0.00"),
        "balance": balance,
        "reference_type": "OPENING_BALANCE",
        "reference_id": None,
        "payment_mode": None,
        "notes": "",
    }


def _finalize_entry(raw: dict, balance: Decimal) -> dict:
    return {
        "id": f"{raw['entry_type'].lower()}-{raw['reference_id']}",
        "entry_type": raw["entry_type"],
        "entry_type_display": ENTRY_TYPE_LABELS[raw["entry_type"]],
        "transaction_date": raw["transaction_date"],
        "transaction_number": raw["transaction_number"],
        "description": raw["description"],
        "debit_amount": raw["debit_amount"],
        "credit_amount": raw["credit_amount"],
        "balance": balance,
        "reference_type": raw["reference_type"],
        "reference_id": raw["reference_id"],
        "payment_mode": raw["payment_mode"],
        "notes": raw["notes"],
    }


def get_party_ledger_entries(
    party: Party,
    ledger_type: LedgerType,
    *,
    from_date: date | None = None,
    to_date: date | None = None,
) -> list[dict]:
    """
    The full, chronological, balanced ledger for ``party`` in
    ``ledger_type`` — always starts with one ``OPENING_BALANCE`` entry
    (spec §9/§21), sorted ``(date, created_at, id)`` ascending (spec §16).

    Every entry's ``balance`` is the true running balance at that point in
    ``party``'s entire history, not just within ``[from_date, to_date]`` —
    a ``from_date`` re-bases the opening figure by summing every effective
    entry strictly before it (spec §15) rather than silently ignoring them.
    Callers wanting to narrow which rows are *displayed* (transaction_type,
    free-text search) should filter the returned list afterward — see
    ``filter_ledger_entries`` — since the balance on every remaining row
    must keep reflecting the *true* running total, not a recomputed one
    over just the filtered subset.
    """
    balance = _opening_balance_signed(party, ledger_type)
    if from_date is not None:
        prior_entries = _collect_raw_entries(
            party, ledger_type, date_gte=None, date_lte=from_date - timedelta(days=1)
        )
        balance += sum(
            (_signed_delta(ledger_type, e["debit_amount"], e["credit_amount"]) for e in prior_entries),
            Decimal("0.00"),
        )

    raw_entries = _collect_raw_entries(party, ledger_type, date_gte=from_date, date_lte=to_date)
    raw_entries.sort(key=lambda e: (e["transaction_date"], e["created_at"], e["reference_id"]))

    opening_display_date = from_date or party.opening_balance_date
    if opening_display_date is None and party.created_at is not None:
        opening_display_date = party.created_at.date()

    entries = [_make_opening_entry(opening_display_date, balance)]
    for raw in raw_entries:
        balance += _signed_delta(ledger_type, raw["debit_amount"], raw["credit_amount"])
        entries.append(_finalize_entry(raw, balance))

    return entries


def filter_ledger_entries(
    entries: list[dict], *, transaction_type: str | None = None, search: str = ""
) -> list[dict]:
    """
    Display-only narrowing applied *after* ``get_party_ledger_entries`` has
    already computed every row's true running balance — the Opening
    Balance row is always kept, for context, regardless of either filter.
    """
    result = entries
    if transaction_type:
        result = [e for e in result if e["entry_type"] in ("OPENING_BALANCE", transaction_type)]
    needle = search.strip().lower()
    if needle:
        result = [
            e
            for e in result
            if e["entry_type"] == "OPENING_BALANCE" or needle in e["transaction_number"].lower()
        ]
    return result


def get_party_ledger_summary(
    party: Party,
    ledger_type: LedgerType,
    *,
    from_date: date | None = None,
    to_date: date | None = None,
) -> dict:
    """
    Opening balance, per-type totals, total debit/credit, and closing
    balance for the Party Ledger's summary cards (spec §21/§25) — always
    computed over the *entire* filtered date range, never just one page.
    """
    entries = get_party_ledger_entries(party, ledger_type, from_date=from_date, to_date=to_date)
    opening_entry, *real_entries = entries

    total_debit = sum((e["debit_amount"] for e in real_entries), Decimal("0.00"))
    total_credit = sum((e["credit_amount"] for e in real_entries), Decimal("0.00"))
    closing_balance = entries[-1]["balance"]

    summary = {
        "opening_balance": opening_entry["balance"],
        "total_debit": total_debit,
        "total_credit": total_credit,
        "closing_balance": closing_balance,
        "entry_count": len(real_entries),
    }

    if ledger_type == "CUSTOMER":
        summary["total_sales_invoices"] = sum(
            (e["debit_amount"] for e in real_entries if e["entry_type"] == "SALES_INVOICE"),
            Decimal("0.00"),
        )
        summary["total_payments_in"] = sum(
            (e["credit_amount"] for e in real_entries if e["entry_type"] == "PAYMENT_IN"),
            Decimal("0.00"),
        )
        summary["total_credit_notes"] = sum(
            (e["credit_amount"] for e in real_entries if e["entry_type"] == "CREDIT_NOTE"),
            Decimal("0.00"),
        )
    else:
        summary["total_purchase_bills"] = sum(
            (e["credit_amount"] for e in real_entries if e["entry_type"] == "PURCHASE_BILL"),
            Decimal("0.00"),
        )
        summary["total_payments_out"] = sum(
            (e["debit_amount"] for e in real_entries if e["entry_type"] == "PAYMENT_OUT"),
            Decimal("0.00"),
        )
        summary["total_debit_notes"] = sum(
            (e["debit_amount"] for e in real_entries if e["entry_type"] == "DEBIT_NOTE"),
            Decimal("0.00"),
        )

    return summary
