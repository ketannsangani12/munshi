"""
Party-related business logic kept out of views/serializers.

``party_has_transactions`` is written as a single function precisely so
that wiring in each new source of transactions happens in one place and
automatically makes deletion safety apply everywhere that calls it —
Purchase Bills and Payments should extend this the same way Sales Invoices
just did, instead of every module adding its own guard.
"""

from decimal import Decimal

from .models import Party


def party_has_transactions(party: Party) -> bool:
    """
    Whether ``party`` has any transactional history that makes hard deletion
    unsafe. Checks Sales Invoices and Payment In today (including a
    party's advance/unallocated payments, which have no invoice at all);
    extend this the same way when Purchase Bills exist.
    """
    # Local imports: apps.sales/apps.payments depend on apps.parties (via a
    # string FK), so importing them at module level here would risk a
    # circular import during Django's app-loading order.
    from apps.payments.models import PaymentIn
    from apps.sales.models import SalesInvoice

    if SalesInvoice.objects.filter(party=party).exists():
        return True
    return PaymentIn.objects.filter(party=party).exclude(status=PaymentIn.Status.DRAFT).exists()


def build_party_ledger(party: Party) -> dict:
    """
    Placeholder ledger structure for ``GET /api/parties/{id}/ledger/``.

    Sales Invoices, Purchase Bills and Payments will each append real
    entries here once they exist. Until then, the ledger consists solely of
    the opening balance recorded when the party was created — no fabricated
    transactions.
    """
    opening_balance: Decimal = party.opening_balance
    return {
        "party": {"id": party.id, "name": party.name},
        "opening_balance": opening_balance,
        "opening_balance_type": party.opening_balance_type,
        "entries": [],
        "closing_balance": opening_balance,
        "closing_balance_type": party.opening_balance_type,
    }
