"""
Debit Note business logic, kept out of views/serializers — mirrors
``apps.credit_notes.services`` module-for-module (the purchase-side
counterpart of Credit Notes, against Purchase Bills instead of Sales
Invoices).

This module is the single source of truth for:

- Debit note numbering (``generate_debit_note_number``) — identical
  algorithm to ``apps.purchases.services.generate_bill_number``, its own
  independent sequence (never reuses a Purchase Bill number).
- All money calculations (``calculate_debit_note_totals``) — a thin
  wrapper around ``apps.sales.services.calculate_invoice_totals``
  (genuinely shared, not duplicated) — identical shape to
  ``apps.purchases.services.calculate_bill_totals``/
  ``apps.credit_notes.services.calculate_credit_note_totals``.
- Over-adjustment protection (``validate_debit_amount``) — a new Debit
  Note's ``total_amount``, added to every other valid (non-draft,
  non-cancelled) Debit Note already against the same bill, plus that
  bill's already-paid amount, must never exceed the bill's face value
  (``total_amount``) — see docs/DEBIT_NOTE_MODULE.md §10. Re-validated
  with row-locking at record time for concurrency safety.
- Status transitions (``record_debit_note``, ``cancel_debit_note``) and
  duplication (``duplicate_debit_note``).
- Adjustment bookkeeping (``recalculate_adjusted_amount``) — the one
  place ``DebitNote.adjusted_amount`` is ever written, mirroring
  ``apps.credit_notes.services.recalculate_adjusted_amount`` exactly.

Recording a Debit Note also calls
``apps.purchases.services.recalculate_debited_amount`` — the one place a
Purchase Bill's own ``debited_amount``/status are ever written from
Debit Note data (never a second, independent copy of that logic).

Nothing here imports Django REST Framework — calculation/validation
failures raise ``DebitNoteCalculationError`` (a plain exception carrying
a field-keyed error dict), which the serializer's ``validate()``/
``create()``/``update()`` catches and re-raises as
``serializers.ValidationError``.
"""

from __future__ import annotations

import re
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.db import models, transaction
from django.utils import timezone

from apps.companies.models import Company
from apps.purchases.models import PurchaseBill
from apps.sales.services import InvoiceCalculationError, calculate_invoice_totals, round_money
from apps.users.models import User

from .models import DebitNote, DebitNoteAdjustment, DebitNoteItem

WHOLE_RUPEE = Decimal("1")
DEBIT_NOTE_NUMBER_SEQUENCE_RE = re.compile(r"(\d+)\s*$")


class DebitNoteCalculationError(Exception):
    """Raised for any invalid debit note/line/adjustment input. ``errors`` is a DRF-style field-keyed dict."""

    def __init__(self, errors: dict[str, list[str]]) -> None:
        self.errors = errors
        super().__init__(str(errors))


# ---------------------------------------------------------------------------
# Debit note numbering
# ---------------------------------------------------------------------------


def generate_debit_note_number(company: Company) -> str:
    """
    Generate the next sequential debit note number for ``company``, e.g.
    "DN-0001". Identical algorithm to
    ``apps.purchases.services.generate_bill_number``: locks the company's
    existing debit note rows while computing the next sequence (so two
    concurrent creations can't collide), derived from the highest existing
    numeric suffix rather than a row count (so deleting a draft never
    causes a number to be reused). Never changes once assigned.
    """
    prefix = company.debit_note_prefix or "DN-"
    with transaction.atomic():
        existing_numbers = list(
            DebitNote.objects.select_for_update()
            .filter(company=company)
            .values_list("debit_note_number", flat=True)
        )
        max_sequence = 0
        for number in existing_numbers:
            match = DEBIT_NOTE_NUMBER_SEQUENCE_RE.search(number)
            if match:
                max_sequence = max(max_sequence, int(match.group(1)))
        return f"{prefix}{max_sequence + 1:04d}"


# ---------------------------------------------------------------------------
# Calculation
# ---------------------------------------------------------------------------


def calculate_debit_note_totals(
    *,
    tax_mode: str,
    discount_type: str,
    discount_value: Decimal,
    lines: list[dict[str, Any]],
) -> dict[str, Any]:
    """
    A debit note's totals, built on top of the shared
    ``calculate_invoice_totals`` engine — identical shape to
    ``apps.purchases.services.calculate_bill_totals``/
    ``apps.credit_notes.services.calculate_credit_note_totals``: adds
    ``item_discount`` (sum of every line's own discount) and whole-rupee
    ``round_off``/``total_amount``.

    Raises ``DebitNoteCalculationError`` for any invalid input. Pure and
    DB-free.
    """
    try:
        result = calculate_invoice_totals(
            tax_mode=tax_mode,
            discount_type=discount_type,
            discount_value=discount_value,
            lines=lines,
        )
    except InvoiceCalculationError as exc:
        raise DebitNoteCalculationError(exc.errors) from exc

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
# Over-adjustment protection
# ---------------------------------------------------------------------------


def validate_debit_amount(
    *,
    purchase_bill: PurchaseBill,
    total_amount: Decimal,
    exclude_debit_note_id: int | None = None,
    lock: bool = False,
) -> None:
    """
    Reject a debit note whose ``total_amount``, added to
    ``purchase_bill.paid_amount`` and every other valid (recorded,
    non-cancelled) debit note already against it, would exceed the bill's
    face value (``total_amount``) — docs/DEBIT_NOTE_MODULE.md §10:

        Eligible Debit Amount = Bill Total - Valid Payment Out - Valid Debit Notes

    Checked on every draft save (for early feedback) and re-checked with
    ``select_for_update()`` at record time (``lock=True``) so two
    concurrent debit notes against the same bill's last remaining
    eligible amount can't both succeed.
    """
    if lock:
        purchase_bill = PurchaseBill.objects.select_for_update().get(pk=purchase_bill.pk)

    existing = DebitNote.objects.filter(purchase_bill=purchase_bill).exclude(
        status__in=[DebitNote.Status.DRAFT, DebitNote.Status.CANCELLED]
    )
    if exclude_debit_note_id is not None:
        existing = existing.exclude(pk=exclude_debit_note_id)
    existing_total = existing.aggregate(total=models.Sum("total_amount"))["total"] or Decimal(
        "0.00"
    )

    eligible_remaining = purchase_bill.total_amount - purchase_bill.paid_amount - existing_total
    if total_amount > eligible_remaining:
        raise DebitNoteCalculationError(
            {
                "non_field_errors": [
                    "This debit note would exceed the purchase bill's remaining eligible "
                    f"amount of {eligible_remaining}."
                ]
            }
        )


# ---------------------------------------------------------------------------
# Line items
# ---------------------------------------------------------------------------


def _persist_calculated_items(debit_note: DebitNote, result: dict[str, Any]) -> DebitNote:
    """
    Persist an already-computed ``calculate_debit_note_totals`` result
    onto ``debit_note`` and replace its ``DebitNoteItem`` rows. Pure
    persistence, no validation — shared by ``apply_calculated_items``
    (which validates first) and ``duplicate_debit_note`` (which
    deliberately skips over-adjustment validation on the copy itself).
    """
    with transaction.atomic():
        debit_note.subtotal = result["subtotal"]
        debit_note.item_discount = result["item_discount"]
        debit_note.invoice_discount = result["invoice_discount"]
        debit_note.taxable_amount = result["taxable_amount"]
        debit_note.cgst_amount = result["cgst_amount"]
        debit_note.sgst_amount = result["sgst_amount"]
        debit_note.igst_amount = result["igst_amount"]
        debit_note.tax_amount = result["tax_amount"]
        debit_note.round_off = result["round_off"]
        debit_note.total_amount = result["total_amount"]
        debit_note.save()

        debit_note.items.all().delete()
        DebitNoteItem.objects.bulk_create(
            [
                DebitNoteItem(
                    debit_note=debit_note,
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
    return debit_note


def apply_calculated_items(debit_note: DebitNote, lines: list[dict[str, Any]]) -> DebitNote:
    """
    Recalculate everything from ``lines`` (see ``calculate_debit_note_totals``),
    validate over-adjustment (unlocked — a best-effort early check;
    ``record_debit_note`` re-checks with locking), then persist. Used by
    create and update.
    """
    result = calculate_debit_note_totals(
        tax_mode=debit_note.tax_mode,
        discount_type=debit_note.discount_type,
        discount_value=debit_note.discount_value,
        lines=lines,
    )
    validate_debit_amount(
        purchase_bill=debit_note.purchase_bill,
        total_amount=result["total_amount"],
        exclude_debit_note_id=debit_note.pk,
    )
    return _persist_calculated_items(debit_note, result)


# ---------------------------------------------------------------------------
# Status
# ---------------------------------------------------------------------------


def _status_from_adjustment(debit_note: DebitNote) -> str:
    """DRAFT/CANCELLED pass through unchanged; otherwise FULLY/PARTIALLY_ADJUSTED/RECORDED from adjusted_amount."""
    if debit_note.status in (DebitNote.Status.DRAFT, DebitNote.Status.CANCELLED):
        return debit_note.status
    if debit_note.adjusted_amount >= debit_note.total_amount and debit_note.total_amount > 0:
        return DebitNote.Status.FULLY_ADJUSTED
    if debit_note.adjusted_amount > 0:
        return DebitNote.Status.PARTIALLY_ADJUSTED
    return DebitNote.Status.RECORDED


def recalculate_adjusted_amount(debit_note: DebitNote) -> DebitNote:
    """
    The single place ``debit_note.adjusted_amount`` is ever written: the
    sum of this debit note's own adjustment rows (there is currently only
    ever one — see ``record_debit_note``).
    """
    debit_note = DebitNote.objects.select_for_update().get(pk=debit_note.pk)
    total = debit_note.adjustments.aggregate(total=models.Sum("adjusted_amount"))[
        "total"
    ] or Decimal("0.00")
    debit_note.adjusted_amount = round_money(total)
    debit_note.status = _status_from_adjustment(debit_note)
    debit_note.save(update_fields=["adjusted_amount", "status", "updated_at"])
    return debit_note


# ---------------------------------------------------------------------------
# Lifecycle actions
# ---------------------------------------------------------------------------


def record_debit_note(debit_note: DebitNote) -> DebitNote:
    """
    DRAFT -> RECORDED, immediately followed by applying the entire debit
    note amount against its linked ``purchase_bill`` (v1's "one debit
    note, one bill" simplification — see the ``DebitNote.purchase_bill``
    field docstring). Re-validates over-adjustment against the bill's
    *live, locked* remaining eligible amount, then recalculates the
    bill's own ``debited_amount``/status via
    ``apps.purchases.services.recalculate_debited_amount`` — never a
    separate copy of that logic. Wrapped in one transaction: if any
    validation fails, no partial debit note/adjustment is left behind.
    """
    from apps.inventory.services import InventoryError, record_debit_note_movements
    from apps.purchases.services import recalculate_debited_amount

    if debit_note.status != DebitNote.Status.DRAFT:
        raise DebitNoteCalculationError(
            {"non_field_errors": ["Only draft debit notes can be recorded."]}
        )
    if not debit_note.items.exists():
        raise DebitNoteCalculationError({"items": ["At least one item is required."]})

    with transaction.atomic():
        validate_debit_amount(
            purchase_bill=debit_note.purchase_bill,
            total_amount=debit_note.total_amount,
            exclude_debit_note_id=debit_note.pk,
            lock=True,
        )

        debit_note.status = DebitNote.Status.RECORDED
        debit_note.save(update_fields=["status", "updated_at"])

        DebitNoteAdjustment.objects.create(
            debit_note=debit_note,
            purchase_bill=debit_note.purchase_bill,
            adjusted_amount=debit_note.total_amount,
        )
        recalculate_adjusted_amount(debit_note)
        recalculate_debited_amount(debit_note.purchase_bill)
        try:
            record_debit_note_movements(debit_note)
        except InventoryError as exc:
            raise DebitNoteCalculationError(exc.errors) from exc

        # recalculate_adjusted_amount saves its own freshly-fetched copy
        # (select_for_update().get() to lock the row) — refresh this
        # caller's in-memory object so its status/adjusted_amount reflect
        # that write too, since this is the object the view serializes
        # straight back to the client.
        debit_note.refresh_from_db()
    return debit_note


def cancel_debit_note(debit_note: DebitNote) -> DebitNote:
    """
    Any recorded/adjusted status -> CANCELLED. A DRAFT debit note isn't
    "cancelled" — it's simply deleted (see DebitNoteDetailView.destroy);
    an already-cancelled debit note can't be cancelled again. Never
    physically deletes a recorded record, and never deletes its
    adjustment rows either (kept for audit) — instead, the affected
    bill's ``debited_amount``/status are recalculated, which naturally
    excludes this debit note's adjustment now that its status is
    CANCELLED.
    """
    from apps.inventory.services import InventoryError, reverse_debit_note_movements
    from apps.purchases.services import recalculate_debited_amount

    if debit_note.status == DebitNote.Status.CANCELLED:
        raise DebitNoteCalculationError(
            {"non_field_errors": ["This debit note is already cancelled."]}
        )
    if debit_note.status == DebitNote.Status.DRAFT:
        raise DebitNoteCalculationError(
            {"non_field_errors": ["Draft debit notes cannot be cancelled. Delete it instead."]}
        )

    with transaction.atomic():
        debit_note.status = DebitNote.Status.CANCELLED
        debit_note.save(update_fields=["status", "updated_at"])
        recalculate_debited_amount(debit_note.purchase_bill)
        try:
            reverse_debit_note_movements(debit_note)
        except InventoryError as exc:
            raise DebitNoteCalculationError(exc.errors) from exc
    return debit_note


def duplicate_debit_note(debit_note: DebitNote, *, created_by: User) -> DebitNote:
    """
    Create a new independent DRAFT copying party/purchase_bill/reason/
    items/discounts/tax config/notes — never adjustments, adjusted_amount,
    status, or the original debit note number. The debit note date resets
    to today, exactly like ``apps.purchases.services.duplicate_bill``
    resets its own bill date.

    Deliberately skips over-adjustment validation (uses
    ``_persist_calculated_items`` directly, not ``apply_calculated_items``):
    if the original already consumed its bill's entire eligible capacity,
    the duplicate must still be creatable as an editable DRAFT — the user
    can then change its bill or amount before recording it, at which
    point ``record_debit_note`` re-validates for real.
    """
    with transaction.atomic():
        new_debit_note = DebitNote(
            company=debit_note.company,
            debit_note_number=generate_debit_note_number(debit_note.company),
            debit_note_date=timezone.localdate(),
            party=debit_note.party,
            purchase_bill=debit_note.purchase_bill,
            reason=debit_note.reason,
            description=debit_note.description,
            tax_mode=debit_note.tax_mode,
            discount_type=debit_note.discount_type,
            discount_value=debit_note.discount_value,
            notes=debit_note.notes,
            terms_and_conditions=debit_note.terms_and_conditions,
            status=DebitNote.Status.DRAFT,
            created_by=created_by,
        )
        new_debit_note.save()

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
            for line in debit_note.items.all()
        ]
        result = calculate_debit_note_totals(
            tax_mode=new_debit_note.tax_mode,
            discount_type=new_debit_note.discount_type,
            discount_value=new_debit_note.discount_value,
            lines=lines,
        )
        _persist_calculated_items(new_debit_note, result)
    return new_debit_note
