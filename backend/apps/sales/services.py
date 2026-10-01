"""
Sales Invoice business logic, kept out of views/serializers.

This module is the single source of truth for:

- Invoice numbering (``generate_invoice_number``)
- All money calculations (``calculate_invoice_totals``) — a pure,
  DB-free function so it's trivially unit-testable and can never be
  bypassed by a client-supplied total (see docs/SALES_INVOICE_MODULE.md).
- Status transitions (``finalize_invoice``, ``cancel_invoice``) and the
  read-time OVERDUE overlay (``display_status``).
- Duplication (``duplicate_invoice``).

Nothing here imports Django REST Framework — calculation/validation
failures raise ``InvoiceCalculationError`` (a plain exception carrying a
field-keyed error dict), which the serializer's ``validate()`` catches and
re-raises as ``serializers.ValidationError``. This keeps the calculation
engine framework-agnostic and independently testable.
"""

from __future__ import annotations

import re
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.db import models, transaction
from django.utils import timezone

from apps.companies.models import Company
from apps.users.models import User

from .models import SalesInvoice, SalesInvoiceItem

TWO_PLACES = Decimal("0.01")
INVOICE_NUMBER_SEQUENCE_RE = re.compile(r"(\d+)\s*$")

# Statuses for which the OVERDUE overlay applies. PAID, DRAFT and CANCELLED
# are never overridden by a passed due date (see class docstring / §5 rules).
OVERDUE_ELIGIBLE_STATUSES = {SalesInvoice.Status.UNPAID, SalesInvoice.Status.PARTIALLY_PAID}


class InvoiceCalculationError(Exception):
    """Raised for any invalid invoice/line input. ``errors`` is a DRF-style field-keyed dict."""

    def __init__(self, errors: dict[str, list[str]]) -> None:
        self.errors = errors
        super().__init__(str(errors))


def round_money(value: Any) -> Decimal:
    """Round to 2 decimal places using half-up rounding — the standard for currency."""
    return Decimal(value).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


# ---------------------------------------------------------------------------
# Invoice numbering
# ---------------------------------------------------------------------------


def generate_invoice_number(company: Company) -> str:
    """
    Generate the next sequential invoice number for ``company``, e.g. "INV-0001".

    Locks the company's existing invoice rows (``select_for_update``) while
    computing the next sequence, so two concurrent invoice creations for the
    same company can never collide. The sequence is derived from the
    highest existing numeric suffix rather than a row count, so deleting a
    draft invoice never causes a number to be reused (see
    docs/SALES_INVOICE_MODULE.md). Never changes once assigned — callers
    must only invoke this at creation time.
    """
    prefix = company.invoice_prefix or "INV-"
    with transaction.atomic():
        existing_numbers = list(
            SalesInvoice.objects.select_for_update()
            .filter(company=company)
            .values_list("invoice_number", flat=True)
        )
        max_sequence = 0
        for number in existing_numbers:
            match = INVOICE_NUMBER_SEQUENCE_RE.search(number)
            if match:
                max_sequence = max(max_sequence, int(match.group(1)))
        return f"{prefix}{max_sequence + 1:04d}"


# ---------------------------------------------------------------------------
# Calculation
# ---------------------------------------------------------------------------


def _validate_and_compute_discount(
    *, discount_type: str, discount_value: Decimal, basis_amount: Decimal, field: str
) -> Decimal:
    """Shared validation for both item-level and invoice-level discounts."""
    if discount_value < 0:
        raise InvoiceCalculationError({field: ["Discount cannot be negative."]})

    if discount_type == SalesInvoice.DiscountType.PERCENTAGE:
        if discount_value > 100:
            raise InvoiceCalculationError({field: ["Percentage discount cannot exceed 100."]})
        return round_money(basis_amount * discount_value / Decimal(100))

    # FIXED
    if discount_value > basis_amount:
        raise InvoiceCalculationError(
            {field: ["Fixed discount cannot exceed the amount it's applied to."]}
        )
    return round_money(discount_value)


def _compute_line_tax(
    *, taxable_amount: Decimal, gst_rate: Decimal, tax_mode: str
) -> tuple[Decimal, Decimal, Decimal]:
    """Returns (cgst, sgst, igst) for one taxable amount at one GST rate."""
    if tax_mode == SalesInvoice.TaxMode.NO_TAX or gst_rate == 0 or taxable_amount <= 0:
        return Decimal("0.00"), Decimal("0.00"), Decimal("0.00")

    if tax_mode == SalesInvoice.TaxMode.INTRA_STATE:
        half = round_money(taxable_amount * gst_rate / Decimal(2) / Decimal(100))
        return half, half, Decimal("0.00")

    if tax_mode == SalesInvoice.TaxMode.INTER_STATE:
        return (
            Decimal("0.00"),
            Decimal("0.00"),
            round_money(taxable_amount * gst_rate / Decimal(100)),
        )

    return Decimal("0.00"), Decimal("0.00"), Decimal("0.00")


def allocate_document_tax(
    lines: list[dict[str, Any]],
    *,
    subtotal: Decimal,
    invoice_discount_amount: Decimal,
    tax_mode: str,
) -> list[dict[str, Any]]:
    """
    Each line's tax after its share of the document-level discount — the
    step ``calculate_invoice_totals`` sums into the header CGST/SGST/IGST.
    ``lines`` need only ``taxable_amount`` and ``gst_rate``. Exposed so the
    GST report can break a stored document down by rate with exactly the
    arithmetic that produced its stored tax, instead of re-deriving it.
    """
    shares = []
    for line in lines:
        if subtotal > 0:
            discount_share = round_money(
                invoice_discount_amount * line["taxable_amount"] / subtotal
            )
        else:
            discount_share = Decimal("0.00")
        effective_taxable = max(line["taxable_amount"] - discount_share, Decimal("0.00"))
        cgst, sgst, igst = _compute_line_tax(
            taxable_amount=effective_taxable, gst_rate=line["gst_rate"], tax_mode=tax_mode
        )
        shares.append(
            {
                "gst_rate": line["gst_rate"],
                "taxable_amount": effective_taxable,
                "cgst_amount": cgst,
                "sgst_amount": sgst,
                "igst_amount": igst,
            }
        )
    return shares


def calculate_invoice_totals(
    *,
    tax_mode: str,
    discount_type: str,
    discount_value: Decimal,
    lines: list[dict[str, Any]],
) -> dict[str, Any]:
    """
    The single source of truth for every invoice/line money calculation.

    ``lines`` is a list of dicts, each with ``quantity``, ``rate``,
    ``discount_type``, ``discount_value``, ``gst_rate`` (plus whatever
    other keys the caller wants echoed back — they pass through
    untouched into the returned line dicts).

    Calculation order (see docs/SALES_INVOICE_MODULE.md for the full
    write-up and worked examples):

        line subtotal (qty * rate)
          -> less item discount -> line taxable amount
        sum of line taxable amounts -> invoice subtotal
          -> less invoice discount -> invoice taxable amount
        GST is computed per line on that line's taxable amount *after*
        proportionally distributing the invoice-level discount across
        lines by taxable-amount share (so a single header discount is
        correctly reflected in the tax due even when lines carry
        different GST rates) -> summed into invoice CGST/SGST/IGST
        invoice taxable amount + invoice tax = grand total

    Each returned line's own ``taxable_amount``/``tax_amount``/``amount``
    are computed independently of the invoice-level discount (so
    ``line.amount == line.taxable_amount + line.tax_amount`` always holds
    for that line in isolation) — the invoice-level discount's effect on
    tax is only reflected in the aggregate ``cgst_amount``/``sgst_amount``/
    ``igst_amount``/``grand_total`` returned for the invoice itself. This
    is the standard, auditable way multi-rate invoices with a header
    discount are handled in practice.

    Raises ``InvoiceCalculationError`` for any invalid input. Pure and
    DB-free — safe to call from tests without a database.
    """
    if not lines:
        raise InvoiceCalculationError({"items": ["At least one item is required."]})

    computed_lines: list[dict[str, Any]] = []
    for index, line in enumerate(lines):
        quantity = Decimal(line["quantity"])
        rate = Decimal(line["rate"])
        gst_rate = Decimal(line["gst_rate"])

        if quantity <= 0:
            raise InvoiceCalculationError(
                {f"items.{index}.quantity": ["Quantity must be greater than zero."]}
            )
        if rate < 0:
            raise InvoiceCalculationError({f"items.{index}.rate": ["Rate cannot be negative."]})
        if gst_rate < 0 or gst_rate > 100:
            raise InvoiceCalculationError(
                {f"items.{index}.gst_rate": ["GST rate must be between 0 and 100."]}
            )

        line_subtotal = round_money(quantity * rate)
        discount_amount = _validate_and_compute_discount(
            discount_type=line["discount_type"],
            discount_value=Decimal(line["discount_value"]),
            basis_amount=line_subtotal,
            field=f"items.{index}.discount_value",
        )
        taxable_amount = line_subtotal - discount_amount
        cgst, sgst, igst = _compute_line_tax(
            taxable_amount=taxable_amount, gst_rate=gst_rate, tax_mode=tax_mode
        )
        tax_amount = cgst + sgst + igst

        computed_lines.append(
            {
                **line,
                "quantity": quantity,
                "rate": rate,
                "gst_rate": gst_rate,
                "line_subtotal": line_subtotal,
                "discount_amount": discount_amount,
                "taxable_amount": taxable_amount,
                "cgst_amount": cgst,
                "sgst_amount": sgst,
                "igst_amount": igst,
                "tax_amount": tax_amount,
                "amount": taxable_amount + tax_amount,
            }
        )

    subtotal = round_money(sum((line["taxable_amount"] for line in computed_lines), Decimal("0")))
    invoice_discount_amount = _validate_and_compute_discount(
        discount_type=discount_type,
        discount_value=Decimal(discount_value),
        basis_amount=subtotal,
        field="discount_value",
    )
    invoice_taxable_amount = subtotal - invoice_discount_amount

    cgst_total = sgst_total = igst_total = Decimal("0.00")
    for share in allocate_document_tax(
        computed_lines,
        subtotal=subtotal,
        invoice_discount_amount=invoice_discount_amount,
        tax_mode=tax_mode,
    ):
        cgst_total += share["cgst_amount"]
        sgst_total += share["sgst_amount"]
        igst_total += share["igst_amount"]

    tax_total = cgst_total + sgst_total + igst_total
    grand_total = invoice_taxable_amount + tax_total

    return {
        "lines": computed_lines,
        "subtotal": subtotal,
        "discount_amount": invoice_discount_amount,
        "taxable_amount": invoice_taxable_amount,
        "cgst_amount": cgst_total,
        "sgst_amount": sgst_total,
        "igst_amount": igst_total,
        "tax_amount": tax_total,
        "grand_total": grand_total,
    }


# ---------------------------------------------------------------------------
# Status
# ---------------------------------------------------------------------------


def _status_from_payment(invoice: SalesInvoice) -> str:
    """
    DRAFT/CANCELLED pass through unchanged; otherwise PAID/PARTIALLY_PAID/
    UNPAID from ``paid_amount + credited_amount`` — a Credit Note reduces
    the receivable exactly like a payment does for status purposes, even
    though it is never a payment (see docs/CREDIT_NOTE_MODULE.md). This is
    the single centralized place either kind of reduction is considered;
    do not duplicate this comparison elsewhere.
    """
    if invoice.status in (SalesInvoice.Status.DRAFT, SalesInvoice.Status.CANCELLED):
        return invoice.status
    effective_paid = invoice.paid_amount + invoice.credited_amount
    if effective_paid >= invoice.grand_total and invoice.grand_total > 0:
        return SalesInvoice.Status.PAID
    if effective_paid > 0:
        return SalesInvoice.Status.PARTIALLY_PAID
    return SalesInvoice.Status.UNPAID


def display_status(invoice: SalesInvoice, *, today: date | None = None) -> str:
    """
    The status to show the user: always freshly derived from ``paid_amount``
    (never trusting a possibly-stale stored value — see §6 "prefer
    calculating these values"), then overlaying OVERDUE when the due date
    has passed. Never overrides DRAFT, PAID or CANCELLED.

    ``invoice.status`` in the database only ever holds DRAFT/UNPAID/
    PARTIALLY_PAID/PAID/CANCELLED; OVERDUE is never written, only displayed
    (see the ``Status`` docstring on the model).
    """
    base_status = _status_from_payment(invoice)
    if base_status in OVERDUE_ELIGIBLE_STATUSES:
        today = today or timezone.localdate()
        if invoice.due_date < today and invoice.balance_amount > 0:
            return SalesInvoice.Status.OVERDUE
    return base_status


def recompute_status_after_payment(invoice: SalesInvoice) -> str:
    """
    What ``invoice.status`` (the *stored* field) should be, given its
    current ``paid_amount``. Called by this module's own finalize step and
    by ``recalculate_paid_amount`` below after Payment In changes
    ``paid_amount``. Never touches DRAFT or CANCELLED.
    """
    return _status_from_payment(invoice)


def recalculate_paid_amount(invoice: SalesInvoice) -> SalesInvoice:
    """
    The single place ``invoice.paid_amount`` is ever written from payment
    data: recomputed from scratch as the sum of this invoice's *valid*
    (``PaymentIn.status == RECEIVED``) allocation amounts, then
    ``invoice.status`` is re-derived from that fresh amount via
    ``recompute_status_after_payment`` — never a second, independent copy
    of the status logic. Called by ``apps.payments.services`` after
    receiving or cancelling a payment (see docs/PAYMENT_IN_MODULE.md).

    Locks the invoice row for the duration so two concurrent payment
    operations against the same invoice can't race past each other; the
    caller is expected to already be inside a transaction.
    """
    # Local import: apps.payments depends on apps.sales (it FKs
    # SalesInvoice), so importing it at module level here — the reverse
    # direction — would be a circular import at Django's app-loading time.
    from apps.payments.models import PaymentIn, PaymentInAllocation

    invoice = SalesInvoice.objects.select_for_update().get(pk=invoice.pk)
    total = PaymentInAllocation.objects.filter(
        invoice=invoice, payment__status=PaymentIn.Status.RECEIVED
    ).aggregate(total=models.Sum("amount"))["total"] or Decimal("0.00")
    invoice.paid_amount = round_money(total)
    invoice.status = recompute_status_after_payment(invoice)
    invoice.save(update_fields=["paid_amount", "status", "updated_at"])
    return invoice


def recalculate_credited_amount(invoice: SalesInvoice) -> SalesInvoice:
    """
    The single place ``invoice.credited_amount`` is ever written from
    Credit Note data: recomputed from scratch as the sum of this invoice's
    *valid* (i.e. not against a cancelled Credit Note) adjustment amounts,
    then ``invoice.status`` is re-derived via ``recompute_status_after_payment``
    — the same centralized status function ``recalculate_paid_amount``
    uses, never a second copy. Called by ``apps.credit_notes.services``
    after recording or cancelling a Credit Note (see
    docs/CREDIT_NOTE_MODULE.md).

    Locks the invoice row for the duration so a concurrent payment or
    credit-note operation against the same invoice can't race past this
    one; the caller is expected to already be inside a transaction.
    """
    # Local import: apps.credit_notes depends on apps.sales (it FKs
    # SalesInvoice), so importing it at module level here — the reverse
    # direction — would be a circular import at Django's app-loading time.
    # Identical pattern to the PaymentIn import just above.
    from apps.credit_notes.models import CreditNote, CreditNoteAdjustment

    invoice = SalesInvoice.objects.select_for_update().get(pk=invoice.pk)
    total = CreditNoteAdjustment.objects.filter(sales_invoice=invoice).exclude(
        credit_note__status=CreditNote.Status.CANCELLED
    ).aggregate(total=models.Sum("adjusted_amount"))["total"] or Decimal("0.00")
    invoice.credited_amount = round_money(total)
    invoice.status = recompute_status_after_payment(invoice)
    invoice.save(update_fields=["credited_amount", "status", "updated_at"])
    return invoice


# ---------------------------------------------------------------------------
# Payment terms / due date
# ---------------------------------------------------------------------------


def stamp_payment_term(invoice: SalesInvoice, term) -> None:
    """
    Freeze ``term`` onto ``invoice``: the live FK plus the name/days
    snapshot, and (re)compute ``due_date`` from it. The one place
    ``due_date`` is ever set — never accepted directly from the client. See
    docs/PAYMENT_TERMS.md "Why the snapshot exists".

    ``invoice.invoice_date`` must already be set before calling this.
    ``term`` may be ``None`` (a company with no payment terms configured at
    all) — due_date then falls back to the invoice date itself ("due on
    invoice date").
    """
    from apps.settings.services import calculate_due_date

    invoice.payment_term = term
    invoice.payment_term_name = term.name if term else ""
    invoice.payment_term_days = term.days if term else None
    invoice.due_date = (
        calculate_due_date(invoice.invoice_date, term.days) if term else invoice.invoice_date
    )


# ---------------------------------------------------------------------------
# Lifecycle actions
# ---------------------------------------------------------------------------


def finalize_invoice(invoice: SalesInvoice) -> SalesInvoice:
    """
    DRAFT -> UNPAID (or immediately OVERDUE-eligible if backdated). Wrapped
    in a transaction since this is the moment the invoice becomes a real
    financial record — see docs/SALES_INVOICE_MODULE.md, "Future Party
    Ledger integration" for what should eventually also happen here.

    Also creates one SALE stock movement per inventory-tracked line
    (apps.inventory.services.record_sales_invoice_movements) inside the
    same transaction — if a tracked item doesn't have enough stock and
    negative stock isn't allowed, finalizing is rejected entirely (see
    docs/INVENTORY_MODULE.md §Negative stock protection). Local import:
    apps.inventory depends on apps.sales (it references SalesInvoiceItem
    rows), so importing it at module level here — the reverse direction —
    would be a circular import at Django's app-loading time.
    """
    from apps.inventory.services import InventoryError, record_sales_invoice_movements

    if invoice.status != SalesInvoice.Status.DRAFT:
        raise InvoiceCalculationError(
            {"non_field_errors": ["Only draft invoices can be finalized."]}
        )
    if not invoice.items.exists():
        raise InvoiceCalculationError({"items": ["At least one item is required."]})

    with transaction.atomic():
        invoice.status = SalesInvoice.Status.UNPAID
        invoice.status = recompute_status_after_payment(invoice)
        invoice.save(update_fields=["status", "updated_at"])
        try:
            record_sales_invoice_movements(invoice)
        except InventoryError as exc:
            raise InvoiceCalculationError(exc.errors) from exc
    return invoice


def cancel_invoice(invoice: SalesInvoice) -> SalesInvoice:
    """
    Any non-cancelled status -> CANCELLED. Never physically deletes a
    finalized record. Blocked once a payment has been allocated — see
    docs/SALES_INVOICE_MODULE.md, "Future Payment In integration": once
    Payment In exists, cancelling a partially/fully paid invoice must first
    reverse or otherwise account for its payment allocations, which this
    module does not implement.

    Also reverses this invoice's SALE stock movements
    (apps.inventory.services.reverse_sales_invoice_movements).
    """
    from apps.inventory.services import InventoryError, reverse_sales_invoice_movements

    if invoice.status == SalesInvoice.Status.CANCELLED:
        raise InvoiceCalculationError({"non_field_errors": ["This invoice is already cancelled."]})
    if invoice.paid_amount > 0:
        raise InvoiceCalculationError(
            {
                "non_field_errors": [
                    "This invoice has payments recorded against it and cannot be cancelled."
                ]
            }
        )
    if invoice.credited_amount > 0:
        raise InvoiceCalculationError(
            {
                "non_field_errors": [
                    "This invoice has credit notes recorded against it and cannot be cancelled."
                ]
            }
        )

    with transaction.atomic():
        invoice.status = SalesInvoice.Status.CANCELLED
        invoice.save(update_fields=["status", "updated_at"])
        try:
            reverse_sales_invoice_movements(invoice)
        except InventoryError as exc:
            raise InvoiceCalculationError(exc.errors) from exc
    return invoice


def duplicate_invoice(invoice: SalesInvoice, *, created_by: User) -> SalesInvoice:
    """
    Create a new independent DRAFT copying party/items/discounts/tax
    config/notes — never payment info, status, or the original invoice
    number (see docs/SALES_INVOICE_MODULE.md, "Duplicate invoice"). The
    payment term is freshly resolved for today's date/the party (not
    copied from the original snapshot), exactly like any other new
    invoice — see stamp_payment_term.
    """
    from apps.settings.services import resolve_payment_term

    with transaction.atomic():
        new_invoice = SalesInvoice(
            company=invoice.company,
            invoice_number=generate_invoice_number(invoice.company),
            party=invoice.party,
            invoice_date=timezone.localdate(),
            tax_mode=invoice.tax_mode,
            discount_type=invoice.discount_type,
            discount_value=invoice.discount_value,
            notes=invoice.notes,
            terms_and_conditions=invoice.terms_and_conditions,
            status=SalesInvoice.Status.DRAFT,
            created_by=created_by,
        )
        stamp_payment_term(new_invoice, resolve_payment_term(invoice.company, invoice.party))
        new_invoice.save()

        lines = [
            {
                "item_id": line.item_id,
                "item_name": line.item_name,
                "item_code": line.item_code,
                "hsn_sac": line.hsn_sac,
                "unit": line.unit,
                "description": line.description,
                "quantity": line.quantity,
                "rate": line.rate,
                "discount_type": line.discount_type,
                "discount_value": line.discount_value,
                "gst_rate": line.gst_rate,
            }
            for line in invoice.items.all()
        ]
        apply_calculated_items(new_invoice, lines)
    return new_invoice


def apply_calculated_items(invoice: SalesInvoice, lines: list[dict[str, Any]]) -> SalesInvoice:
    """
    Recalculate everything from ``lines`` (see ``calculate_invoice_totals``)
    and persist both the invoice's aggregate fields and its
    ``SalesInvoiceItem`` rows, replacing whatever line items previously
    existed. Used by create, update, and duplicate — the one place that
    writes calculated financial data, so it's the one place that needs to
    run inside a transaction with the invoice row locked against
    concurrent recalculation.
    """
    result = calculate_invoice_totals(
        tax_mode=invoice.tax_mode,
        discount_type=invoice.discount_type,
        discount_value=invoice.discount_value,
        lines=lines,
    )

    with transaction.atomic():
        invoice.subtotal = result["subtotal"]
        invoice.discount_amount = result["discount_amount"]
        invoice.taxable_amount = result["taxable_amount"]
        invoice.cgst_amount = result["cgst_amount"]
        invoice.sgst_amount = result["sgst_amount"]
        invoice.igst_amount = result["igst_amount"]
        invoice.tax_amount = result["tax_amount"]
        invoice.grand_total = result["grand_total"]
        invoice.save()

        invoice.items.all().delete()
        SalesInvoiceItem.objects.bulk_create(
            [
                SalesInvoiceItem(
                    invoice=invoice,
                    item_id=line["item_id"],
                    item_name=line["item_name"],
                    item_code=line.get("item_code", ""),
                    hsn_sac=line.get("hsn_sac", ""),
                    unit=line.get("unit", ""),
                    description=line.get("description", ""),
                    quantity=line["quantity"],
                    rate=line["rate"],
                    discount_type=line["discount_type"],
                    discount_value=line["discount_value"],
                    discount_amount=line["discount_amount"],
                    taxable_amount=line["taxable_amount"],
                    gst_rate=line["gst_rate"],
                    cgst_amount=line["cgst_amount"],
                    sgst_amount=line["sgst_amount"],
                    igst_amount=line["igst_amount"],
                    tax_amount=line["tax_amount"],
                    amount=line["amount"],
                    sort_order=index,
                )
                for index, line in enumerate(result["lines"])
            ]
        )
    return invoice
