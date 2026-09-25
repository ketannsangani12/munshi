"""
Purchase Bill business logic, kept out of views/serializers — mirrors
``apps.sales.services`` module-for-module (this codebase's established
service-layer convention is plain functions in one ``services.py`` per app,
not service classes; see docs/ARCHITECTURE.md §2.2).

This module is the single source of truth for:

- Bill numbering (``generate_bill_number``) — identical algorithm to
  ``apps.sales.services.generate_invoice_number``.
- All money calculations (``calculate_bill_totals``) — a thin wrapper
  around ``apps.sales.services.calculate_invoice_totals`` (the actual
  tax/discount math is genuinely shared, not duplicated — see that
  function's docstring; it only ever compares ``tax_mode``/``discount_type``
  by string value, so PurchaseBill's own choices classes work unchanged)
  that also derives ``item_discount`` (the aggregate of every line's own
  discount) and whole-rupee ``round_off``/``total_amount``, which Purchase
  Bill's own field list adds beyond what SalesInvoice stores.
- Status transitions (``finalize_bill``, ``cancel_bill``) and the read-time
  OVERDUE overlay (``display_status``) — identical shape to Sales Invoice.
- Duplication (``duplicate_bill``).

Nothing here imports Django REST Framework — calculation/validation
failures raise ``PurchaseBillCalculationError`` (a plain exception carrying
a field-keyed error dict, wrapping ``apps.sales.services.InvoiceCalculationError``
so this module's own public error type isn't named after Sales), which the
serializer's ``validate()``/``create()``/``update()`` catches and re-raises
as ``serializers.ValidationError``.

``recalculate_paid_amount`` is the one place ``paid_amount``/``status`` are
ever written from payment data — called by ``apps.payments.services`` after
paying or cancelling a Payment Out, mirroring
``apps.sales.services.recalculate_paid_amount`` exactly (see
docs/PAYMENT_OUT_MODULE.md).
"""

from __future__ import annotations

import re
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.db import models, transaction
from django.utils import timezone

from apps.companies.models import Company
from apps.sales.services import InvoiceCalculationError, calculate_invoice_totals, round_money
from apps.users.models import User

from .models import PurchaseBill, PurchaseBillItem

WHOLE_RUPEE = Decimal("1")
BILL_NUMBER_SEQUENCE_RE = re.compile(r"(\d+)\s*$")

# Statuses for which the OVERDUE overlay applies. PAID, DRAFT and CANCELLED
# are never overridden by a passed due date — identical rule to Sales Invoice.
OVERDUE_ELIGIBLE_STATUSES = {PurchaseBill.Status.UNPAID, PurchaseBill.Status.PARTIALLY_PAID}


class PurchaseBillCalculationError(Exception):
    """Raised for any invalid bill/line input. ``errors`` is a DRF-style field-keyed dict."""

    def __init__(self, errors: dict[str, list[str]]) -> None:
        self.errors = errors
        super().__init__(str(errors))


# ---------------------------------------------------------------------------
# Bill numbering
# ---------------------------------------------------------------------------


def generate_bill_number(company: Company) -> str:
    """
    Generate the next sequential bill number for ``company``, e.g. "PB-0001".

    Identical algorithm to ``apps.sales.services.generate_invoice_number``:
    locks the company's existing bill rows (``select_for_update``) while
    computing the next sequence, so two concurrent bill creations for the
    same company can never collide. The sequence is derived from the
    highest existing numeric suffix rather than a row count, so deleting a
    draft bill never causes a number to be reused. Never changes once
    assigned — callers must only invoke this at creation time.
    """
    prefix = company.purchase_bill_prefix or "PB-"
    with transaction.atomic():
        existing_numbers = list(
            PurchaseBill.objects.select_for_update()
            .filter(company=company)
            .values_list("bill_number", flat=True)
        )
        max_sequence = 0
        for number in existing_numbers:
            match = BILL_NUMBER_SEQUENCE_RE.search(number)
            if match:
                max_sequence = max(max_sequence, int(match.group(1)))
        return f"{prefix}{max_sequence + 1:04d}"


# ---------------------------------------------------------------------------
# Calculation
# ---------------------------------------------------------------------------


def calculate_bill_totals(
    *,
    tax_mode: str,
    discount_type: str,
    discount_value: Decimal,
    lines: list[dict[str, Any]],
) -> dict[str, Any]:
    """
    Purchase Bill's totals, built on top of the shared
    ``calculate_invoice_totals`` engine (see module docstring for why this
    is reuse, not duplication). Adds two things Sales Invoice's own result
    dict doesn't carry:

    - ``item_discount``: the sum of every line's own ``discount_amount`` —
      purely informational, since ``calculate_invoice_totals`` already
      factors each line's item-level discount into its own
      ``taxable_amount``/``subtotal``.
    - ``round_off``/``total_amount``: ``taxable_amount + tax_amount``
      rounded to the nearest whole rupee (``ROUND_HALF_UP``, the same
      rounding Sales Invoice's PDF already uses for *display* — see
      apps.sales.pdf — except here it's the authoritative, stored total).

    Raises ``PurchaseBillCalculationError`` for any invalid input — wraps
    ``apps.sales.services.InvoiceCalculationError`` so this module's public
    exception type isn't named after Sales. Pure and DB-free.
    """
    try:
        result = calculate_invoice_totals(
            tax_mode=tax_mode,
            discount_type=discount_type,
            discount_value=discount_value,
            lines=lines,
        )
    except InvoiceCalculationError as exc:
        raise PurchaseBillCalculationError(exc.errors) from exc

    item_discount = round_money(
        sum((line["discount_amount"] for line in result["lines"]), Decimal("0"))
    )
    raw_total = result["taxable_amount"] + result["tax_amount"]
    total_amount = raw_total.quantize(WHOLE_RUPEE, rounding=ROUND_HALF_UP)
    round_off = total_amount - raw_total

    return {
        **result,
        "item_discount": item_discount,
        "invoice_discount": result["discount_amount"],
        "round_off": round_off,
        "total_amount": total_amount,
    }


# ---------------------------------------------------------------------------
# Status
# ---------------------------------------------------------------------------


def _status_from_payment(bill: PurchaseBill) -> str:
    """
    DRAFT/CANCELLED pass through unchanged; otherwise PAID/PARTIALLY_PAID/
    UNPAID from ``paid_amount + debited_amount`` — a Debit Note reduces
    the payable exactly like a payment does for status purposes, even
    though it is never a payment (see docs/DEBIT_NOTE_MODULE.md). This is
    the single centralized place either kind of reduction is considered;
    do not duplicate this comparison elsewhere.
    """
    if bill.status in (PurchaseBill.Status.DRAFT, PurchaseBill.Status.CANCELLED):
        return bill.status
    effective_paid = bill.paid_amount + bill.debited_amount
    if effective_paid >= bill.total_amount and bill.total_amount > 0:
        return PurchaseBill.Status.PAID
    if effective_paid > 0:
        return PurchaseBill.Status.PARTIALLY_PAID
    return PurchaseBill.Status.UNPAID


def display_status(bill: PurchaseBill, *, today: date | None = None) -> str:
    """
    The status to show the user: always freshly derived from ``paid_amount``
    (never trusting a possibly-stale stored value), then overlaying OVERDUE
    when the due date has passed. Never overrides DRAFT, PAID or CANCELLED.
    Identical rule to ``apps.sales.services.display_status``.
    """
    base_status = _status_from_payment(bill)
    if base_status in OVERDUE_ELIGIBLE_STATUSES:
        today = today or timezone.localdate()
        if bill.due_date < today and bill.balance_amount > 0:
            return PurchaseBill.Status.OVERDUE
    return base_status


def recompute_status_after_payment(bill: PurchaseBill) -> str:
    """
    What ``bill.status`` (the *stored* field) should be, given its current
    ``paid_amount``. Called by this module's own finalize step and by
    ``recalculate_paid_amount`` below after Payment Out changes
    ``paid_amount``. Never touches DRAFT or CANCELLED.
    """
    return _status_from_payment(bill)


def recalculate_paid_amount(bill: PurchaseBill) -> PurchaseBill:
    """
    The single place ``bill.paid_amount`` is ever written from payment
    data: recomputed from scratch as the sum of this bill's *valid*
    (``PaymentOut.status == PAID``) allocation amounts, then
    ``bill.status`` is re-derived from that fresh amount via
    ``recompute_status_after_payment`` — never a second, independent copy
    of the status logic. Called by ``apps.payments.services`` after paying
    or cancelling a Payment Out (see docs/PAYMENT_OUT_MODULE.md). Mirrors
    ``apps.sales.services.recalculate_paid_amount`` exactly.

    Locks the bill row for the duration so two concurrent payment
    operations against the same bill can't race past each other; the
    caller is expected to already be inside a transaction.
    """
    # Local import: apps.payments depends on apps.purchases (it FKs
    # PurchaseBill), so importing it at module level here — the reverse
    # direction — would be a circular import at Django's app-loading time.
    from apps.payments.models import PaymentOut, PaymentOutAllocation

    bill = PurchaseBill.objects.select_for_update().get(pk=bill.pk)
    total = PaymentOutAllocation.objects.filter(
        purchase_bill=bill, payment__status=PaymentOut.Status.PAID
    ).aggregate(total=models.Sum("amount"))["total"] or Decimal("0.00")
    bill.paid_amount = round_money(total)
    bill.status = recompute_status_after_payment(bill)
    bill.save(update_fields=["paid_amount", "status", "updated_at"])
    return bill


def recalculate_debited_amount(bill: PurchaseBill) -> PurchaseBill:
    """
    The single place ``bill.debited_amount`` is ever written from Debit
    Note data: recomputed from scratch as the sum of this bill's *valid*
    (i.e. not against a cancelled Debit Note) adjustment amounts, then
    ``bill.status`` is re-derived via ``recompute_status_after_payment`` —
    the same centralized status function ``recalculate_paid_amount`` uses,
    never a second copy. Called by ``apps.debit_notes.services`` after
    recording or cancelling a Debit Note (see docs/DEBIT_NOTE_MODULE.md).
    Mirrors ``apps.sales.services.recalculate_credited_amount`` exactly.

    Locks the bill row for the duration so a concurrent payment or debit
    note operation against the same bill can't race past this one; the
    caller is expected to already be inside a transaction.
    """
    # Local import: apps.debit_notes depends on apps.purchases (it FKs
    # PurchaseBill), so importing it at module level here — the reverse
    # direction — would be a circular import at Django's app-loading time.
    from apps.debit_notes.models import DebitNote, DebitNoteAdjustment

    bill = PurchaseBill.objects.select_for_update().get(pk=bill.pk)
    total = DebitNoteAdjustment.objects.filter(purchase_bill=bill).exclude(
        debit_note__status=DebitNote.Status.CANCELLED
    ).aggregate(total=models.Sum("adjusted_amount"))["total"] or Decimal("0.00")
    bill.debited_amount = round_money(total)
    bill.status = recompute_status_after_payment(bill)
    bill.save(update_fields=["debited_amount", "status", "updated_at"])
    return bill


# ---------------------------------------------------------------------------
# Payment terms / due date
# ---------------------------------------------------------------------------


def stamp_payment_term(bill: PurchaseBill, term) -> None:
    """
    Freeze ``term`` onto ``bill``: the live FK plus the name/days snapshot,
    and (re)compute ``due_date`` from it. The one place ``due_date`` is
    ever set — never accepted directly from the client. Identical to
    ``apps.sales.services.stamp_payment_term``; see docs/PAYMENT_TERMS.md
    "Why the snapshot exists".

    ``bill.bill_date`` must already be set before calling this. ``term``
    may be ``None`` (a company with no payment terms configured at all) —
    due_date then falls back to the bill date itself ("due on bill date").
    """
    from apps.settings.services import calculate_due_date

    bill.payment_term = term
    bill.payment_term_name = term.name if term else ""
    bill.payment_term_days = term.days if term else None
    bill.due_date = calculate_due_date(bill.bill_date, term.days) if term else bill.bill_date


# ---------------------------------------------------------------------------
# Lifecycle actions
# ---------------------------------------------------------------------------


def finalize_bill(bill: PurchaseBill) -> PurchaseBill:
    """
    DRAFT -> UNPAID (or immediately OVERDUE-eligible if backdated). Wrapped
    in a transaction since this is the moment the bill becomes a real
    financial record — identical to ``apps.sales.services.finalize_invoice``.

    Also creates one PURCHASE stock movement per inventory-tracked line
    (apps.inventory.services.record_purchase_bill_movements) inside the
    same transaction, so the bill's own status change and its inventory
    effect succeed or fail together (docs/INVENTORY_MODULE.md §Transaction
    safety). Local import: apps.inventory depends on apps.purchases (it
    references PurchaseBillItem rows), so importing it at module level
    here — the reverse direction — would be a circular import at Django's
    app-loading time.
    """
    from apps.inventory.services import InventoryError, record_purchase_bill_movements

    if bill.status != PurchaseBill.Status.DRAFT:
        raise PurchaseBillCalculationError(
            {"non_field_errors": ["Only draft bills can be finalized."]}
        )
    if not bill.items.exists():
        raise PurchaseBillCalculationError({"items": ["At least one item is required."]})

    with transaction.atomic():
        bill.status = PurchaseBill.Status.UNPAID
        bill.status = recompute_status_after_payment(bill)
        bill.save(update_fields=["status", "updated_at"])
        try:
            record_purchase_bill_movements(bill)
        except InventoryError as exc:
            raise PurchaseBillCalculationError(exc.errors) from exc
    return bill


def cancel_bill(bill: PurchaseBill) -> PurchaseBill:
    """
    Any non-cancelled status -> CANCELLED. Never physically deletes a
    finalized record. Blocked once a payment has been allocated — once
    Payment Out exists, cancelling a partially/fully paid bill must first
    reverse or otherwise account for its payment allocations, which this
    module does not implement (identical placeholder guard to
    ``apps.sales.services.cancel_invoice``).

    Also reverses this bill's PURCHASE stock movements
    (apps.inventory.services.reverse_purchase_bill_movements) — if that
    reversal would take a tracked item negative (it was already sold on)
    and negative stock isn't allowed, the whole cancellation is rejected,
    same as every other validation here.
    """
    from apps.inventory.services import InventoryError, reverse_purchase_bill_movements

    if bill.status == PurchaseBill.Status.CANCELLED:
        raise PurchaseBillCalculationError(
            {"non_field_errors": ["This bill is already cancelled."]}
        )
    if bill.paid_amount > 0:
        raise PurchaseBillCalculationError(
            {
                "non_field_errors": [
                    "This bill has payments recorded against it and cannot be cancelled."
                ]
            }
        )
    if bill.debited_amount > 0:
        raise PurchaseBillCalculationError(
            {
                "non_field_errors": [
                    "This bill has debit notes recorded against it and cannot be cancelled."
                ]
            }
        )

    with transaction.atomic():
        bill.status = PurchaseBill.Status.CANCELLED
        bill.save(update_fields=["status", "updated_at"])
        try:
            reverse_purchase_bill_movements(bill)
        except InventoryError as exc:
            raise PurchaseBillCalculationError(exc.errors) from exc
    return bill


def duplicate_bill(bill: PurchaseBill, *, created_by: User) -> PurchaseBill:
    """
    Create a new independent DRAFT copying party/items/discounts/tax
    config/notes — never payment info, status, or the original bill number
    (identical to ``apps.sales.services.duplicate_invoice``). The payment
    term is freshly resolved for today's date/the party (not copied from
    the original snapshot), exactly like any other new bill.
    """
    from apps.settings.services import resolve_payment_term

    with transaction.atomic():
        new_bill = PurchaseBill(
            company=bill.company,
            bill_number=generate_bill_number(bill.company),
            party=bill.party,
            bill_date=timezone.localdate(),
            tax_mode=bill.tax_mode,
            discount_type=bill.discount_type,
            discount_value=bill.discount_value,
            notes=bill.notes,
            terms_and_conditions=bill.terms_and_conditions,
            status=PurchaseBill.Status.DRAFT,
            created_by=created_by,
        )
        stamp_payment_term(new_bill, resolve_payment_term(bill.company, bill.party))
        new_bill.save()

        lines = [
            {
                "item_id": line.item_id,
                "item_name": line.item_name,
                "item_code": line.item_code,
                "hsn_sac": line.hsn_sac,
                "unit_name": line.unit_name,
                "description": line.description,
                "quantity": line.quantity,
                "rate": line.rate,
                "discount_type": line.discount_type,
                "discount_value": line.discount_value,
                "gst_rate": line.gst_rate,
            }
            for line in bill.items.all()
        ]
        apply_calculated_items(new_bill, lines)
    return new_bill


def apply_calculated_items(bill: PurchaseBill, lines: list[dict[str, Any]]) -> PurchaseBill:
    """
    Recalculate everything from ``lines`` (see ``calculate_bill_totals``)
    and persist both the bill's aggregate fields and its
    ``PurchaseBillItem`` rows, replacing whatever line items previously
    existed. Used by create, update, and duplicate — the one place that
    writes calculated financial data, so it's the one place that needs to
    run inside a transaction with the bill row locked against concurrent
    recalculation. Identical shape to ``apps.sales.services.apply_calculated_items``.
    """
    result = calculate_bill_totals(
        tax_mode=bill.tax_mode,
        discount_type=bill.discount_type,
        discount_value=bill.discount_value,
        lines=lines,
    )

    with transaction.atomic():
        bill.subtotal = result["subtotal"]
        bill.item_discount = result["item_discount"]
        bill.invoice_discount = result["invoice_discount"]
        bill.taxable_amount = result["taxable_amount"]
        bill.cgst_amount = result["cgst_amount"]
        bill.sgst_amount = result["sgst_amount"]
        bill.igst_amount = result["igst_amount"]
        bill.tax_amount = result["tax_amount"]
        bill.round_off = result["round_off"]
        bill.total_amount = result["total_amount"]
        bill.save()

        bill.items.all().delete()
        PurchaseBillItem.objects.bulk_create(
            [
                PurchaseBillItem(
                    purchase_bill=bill,
                    item_id=line["item_id"],
                    item_name=line["item_name"],
                    item_code=line.get("item_code", ""),
                    hsn_sac=line.get("hsn_sac", ""),
                    unit_name=line.get("unit_name", ""),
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
                    line_total=line["amount"],
                    sort_order=index,
                )
                for index, line in enumerate(result["lines"])
            ]
        )
    return bill
