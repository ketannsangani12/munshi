"""
Minimal tenant model.

Munshi serves one embroidery business today, but every record that belongs
to "the business" (starting with Party) is scoped by ``company`` so the data
model is safe to extend to multiple tenants later without a schema rewrite.
A user's company is set on the ``User`` model (see apps.users.models); it is
never read from client-supplied input.

The profile fields below (``gstin``, ``address``, ``state``, ``invoice_prefix``)
exist so the Sales Invoice PDF/print template and invoice numbering have a
real place to read from instead of hard-coding values. This is deliberately
*not* a full "Settings" module — just enough company profile data for
invoicing. See docs/SALES_INVOICE_MODULE.md.
"""

from django.db import models

from apps.common.models import TimeStampedModel


class Company(TimeStampedModel):
    name = models.CharField(max_length=255, unique=True)

    # Used on the invoice PDF/print header. All optional — a business
    # without a GSTIN yet (e.g. below the registration threshold) can still
    # invoice; the field is simply omitted from the printout when blank.
    gstin = models.CharField("GSTIN", max_length=15, blank=True)
    address = models.TextField(blank=True)
    phone = models.CharField(max_length=20, blank=True)
    # Free-text state name. Used only as a *hint* for choosing a sales
    # invoice's tax mode in the UI — the invoice always stores its own
    # explicit tax_mode, so this is never load-bearing for the actual GST
    # calculation (see apps.sales.services.suggest_tax_mode).
    state = models.CharField(max_length=100, blank=True)

    # --- Firm profile (Settings -> Edit Firm). All optional; shown on the
    # printed invoice when present. See apps.companies.serializers.
    email = models.EmailField(blank=True)
    pincode = models.CharField(max_length=10, blank=True)

    class BusinessType(models.TextChoices):
        RETAIL = "RETAIL", "Retail"
        WHOLESALE = "WHOLESALE", "Wholesale"
        DISTRIBUTOR = "DISTRIBUTOR", "Distributor"
        MANUFACTURER = "MANUFACTURER", "Manufacturer"
        SERVICE = "SERVICE", "Service"
        OTHER = "OTHER", "Other"

    business_type = models.CharField(max_length=20, choices=BusinessType.choices, blank=True)
    business_category = models.CharField(max_length=100, blank=True)
    description = models.CharField(max_length=160, blank=True)
    logo = models.ImageField(upload_to="company/logos/", blank=True)
    signature = models.ImageField(upload_to="company/signatures/", blank=True)
    # Custom label/value pairs (e.g. "PAN", "MSME No.") the firm wants on
    # its documents: a list of {"label", "value", "show_on_invoice"}.
    additional_fields = models.JSONField(default=list, blank=True)

    # Configurable invoice number prefix (e.g. "INV-"). See
    # apps.sales.services.generate_invoice_number.
    invoice_prefix = models.CharField(max_length=10, default="INV-")

    # Configurable Payment In number prefix (e.g. "PIN-"). See
    # apps.payments.services.generate_payment_number.
    payment_in_prefix = models.CharField(max_length=10, default="PIN-")

    # Configurable Purchase Bill number prefix (e.g. "PB-"). See
    # apps.purchases.services.generate_bill_number.
    purchase_bill_prefix = models.CharField(max_length=10, default="PB-")

    # Configurable Payment Out number prefix (e.g. "PO-"). See
    # apps.payments.services.generate_payment_out_number.
    payment_out_prefix = models.CharField(max_length=10, default="PO-")

    # Configurable Expense number prefix (e.g. "EXP-"). See
    # apps.expenses.services.generate_expense_number.
    expense_prefix = models.CharField(max_length=10, default="EXP-")

    # Configurable Credit Note number prefix (e.g. "CN-"). See
    # apps.credit_notes.services.generate_credit_note_number.
    credit_note_prefix = models.CharField(max_length=10, default="CN-")

    # Configurable Debit Note number prefix (e.g. "DN-"). See
    # apps.debit_notes.services.generate_debit_note_number.
    debit_note_prefix = models.CharField(max_length=10, default="DN-")

    # Configurable Stock Adjustment number prefix (e.g. "SA-"). See
    # apps.inventory.services.generate_adjustment_number.
    stock_adjustment_prefix = models.CharField(max_length=10, default="SA-")

    # When False (the default), a Sales Invoice/Debit Note/Stock Adjustment
    # that would drive an inventory-tracked item's stock below zero is
    # rejected — see apps.inventory.services.validate_stock_availability.
    allow_negative_stock = models.BooleanField(default=False)

    class Meta:
        db_table = "companies"
        verbose_name = "company"
        verbose_name_plural = "companies"
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name
