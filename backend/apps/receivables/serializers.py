"""
Receivable/Payable serializers. Every one here is read-only (spec §50 —
this module never accepts writes) and, since rows are either annotated
``QuerySet`` results or plain dicts built by ``apps.receivables.services``,
plain ``serializers.Serializer``s rather than ``ModelSerializer``s
throughout (mirrors ``apps.parties.serializers.PartyLedgerEntrySerializer``
for the same reason).
"""

from rest_framework import serializers

from .services import AGING_BUCKET_LABELS, calculate_days_overdue, get_aging_bucket

# ---------------------------------------------------------------------------
# Receivable
# ---------------------------------------------------------------------------


class ReceivableInvoiceSerializer(serializers.Serializer):
    """One row of ``GET /api/receivables/`` — an open Sales Invoice (spec §15)."""

    id = serializers.IntegerField()
    invoice_number = serializers.CharField()
    invoice_date = serializers.DateField()
    due_date = serializers.DateField()
    party_id = serializers.IntegerField(source="party.id")
    customer_name = serializers.CharField(source="party.name")
    invoice_total = serializers.DecimalField(source="grand_total", max_digits=12, decimal_places=2)
    paid_amount = serializers.DecimalField(max_digits=12, decimal_places=2)
    credited_amount = serializers.DecimalField(max_digits=12, decimal_places=2)
    outstanding = serializers.DecimalField(max_digits=12, decimal_places=2)
    status = serializers.CharField()
    status_display = serializers.CharField(source="get_status_display")
    days_overdue = serializers.SerializerMethodField()
    aging_bucket = serializers.SerializerMethodField()
    aging_bucket_display = serializers.SerializerMethodField()

    def get_days_overdue(self, invoice) -> int:
        return calculate_days_overdue(invoice.due_date, self.context["as_of_date"])

    def get_aging_bucket(self, invoice) -> str:
        return get_aging_bucket(invoice.due_date, self.context["as_of_date"])

    def get_aging_bucket_display(self, invoice) -> str:
        return AGING_BUCKET_LABELS[self.get_aging_bucket(invoice)]


class ReceivableSummarySerializer(serializers.Serializer):
    """``GET /api/receivables/summary/`` — spec §6/§21/§25/§36."""

    as_of_date = serializers.DateField()
    total_receivable = serializers.DecimalField(max_digits=12, decimal_places=2)
    not_due = serializers.DecimalField(max_digits=12, decimal_places=2)
    due_today = serializers.DecimalField(max_digits=12, decimal_places=2)
    overdue = serializers.DecimalField(max_digits=12, decimal_places=2)
    overdue_1_30 = serializers.DecimalField(max_digits=12, decimal_places=2)
    overdue_31_60 = serializers.DecimalField(max_digits=12, decimal_places=2)
    overdue_61_90 = serializers.DecimalField(max_digits=12, decimal_places=2)
    overdue_91_180 = serializers.DecimalField(max_digits=12, decimal_places=2)
    overdue_180_plus = serializers.DecimalField(max_digits=12, decimal_places=2)
    customers_with_outstanding = serializers.IntegerField()


class ReceivableCustomerSerializer(serializers.Serializer):
    """One row of ``GET /api/receivables/customers/`` — spec §13."""

    party_id = serializers.IntegerField()
    customer_name = serializers.CharField()
    total_outstanding = serializers.DecimalField(max_digits=12, decimal_places=2)
    not_due = serializers.DecimalField(max_digits=12, decimal_places=2)
    due_today = serializers.DecimalField(max_digits=12, decimal_places=2)
    overdue = serializers.DecimalField(max_digits=12, decimal_places=2)
    oldest_due_date = serializers.DateField(allow_null=True)
    last_payment_date = serializers.DateField(allow_null=True)
    invoice_count = serializers.IntegerField()


# ---------------------------------------------------------------------------
# Payable
# ---------------------------------------------------------------------------


class PayableBillSerializer(serializers.Serializer):
    """One row of ``GET /api/payables/`` — an open Purchase Bill (spec §16)."""

    id = serializers.IntegerField()
    bill_number = serializers.CharField()
    bill_date = serializers.DateField()
    due_date = serializers.DateField()
    party_id = serializers.IntegerField(source="party.id")
    supplier_name = serializers.CharField(source="party.name")
    bill_total = serializers.DecimalField(source="total_amount", max_digits=12, decimal_places=2)
    paid_amount = serializers.DecimalField(max_digits=12, decimal_places=2)
    debited_amount = serializers.DecimalField(max_digits=12, decimal_places=2)
    outstanding = serializers.DecimalField(max_digits=12, decimal_places=2)
    status = serializers.CharField()
    status_display = serializers.CharField(source="get_status_display")
    days_overdue = serializers.SerializerMethodField()
    aging_bucket = serializers.SerializerMethodField()
    aging_bucket_display = serializers.SerializerMethodField()

    def get_days_overdue(self, bill) -> int:
        return calculate_days_overdue(bill.due_date, self.context["as_of_date"])

    def get_aging_bucket(self, bill) -> str:
        return get_aging_bucket(bill.due_date, self.context["as_of_date"])

    def get_aging_bucket_display(self, bill) -> str:
        return AGING_BUCKET_LABELS[self.get_aging_bucket(bill)]


class PayableSummarySerializer(serializers.Serializer):
    """``GET /api/payables/summary/`` — spec §7/§21/§25/§36."""

    as_of_date = serializers.DateField()
    total_payable = serializers.DecimalField(max_digits=12, decimal_places=2)
    not_due = serializers.DecimalField(max_digits=12, decimal_places=2)
    due_today = serializers.DecimalField(max_digits=12, decimal_places=2)
    overdue = serializers.DecimalField(max_digits=12, decimal_places=2)
    overdue_1_30 = serializers.DecimalField(max_digits=12, decimal_places=2)
    overdue_31_60 = serializers.DecimalField(max_digits=12, decimal_places=2)
    overdue_61_90 = serializers.DecimalField(max_digits=12, decimal_places=2)
    overdue_91_180 = serializers.DecimalField(max_digits=12, decimal_places=2)
    overdue_180_plus = serializers.DecimalField(max_digits=12, decimal_places=2)
    suppliers_with_outstanding = serializers.IntegerField()


class PayableSupplierSerializer(serializers.Serializer):
    """One row of ``GET /api/payables/suppliers/`` — spec §14."""

    party_id = serializers.IntegerField()
    supplier_name = serializers.CharField()
    total_outstanding = serializers.DecimalField(max_digits=12, decimal_places=2)
    not_due = serializers.DecimalField(max_digits=12, decimal_places=2)
    due_today = serializers.DecimalField(max_digits=12, decimal_places=2)
    overdue = serializers.DecimalField(max_digits=12, decimal_places=2)
    oldest_due_date = serializers.DateField(allow_null=True)
    last_payment_date = serializers.DateField(allow_null=True)
    bill_count = serializers.IntegerField()
