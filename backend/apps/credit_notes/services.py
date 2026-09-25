"""
Credit Note business logic, kept out of views/serializers — mirrors
``apps.purchases.services`` module-for-module (this codebase's established
service-layer convention).

This module is the single source of truth for:

- Credit note numbering (``generate_credit_note_number``) — identical
  algorithm to ``apps.purchases.services.generate_bill_number``, its own
  independent sequence (never reuses a Sales Invoice number).
- All money calculations (``calculate_credit_note_totals``) — a thin
  wrapper around ``apps.sales.services.calculate_invoice_totals`` (the
  actual tax/discount math is genuinely shared, not duplicated), that also
  derives ``item_discount`` and whole-rupee ``round_off``/``total_amount``
  — identical shape to ``apps.purchases.services.calculate_bill_totals``.
- Over-crediting protection (``validate_credit_amount``) — a new Credit
  Note's ``total_amount``, added to every other valid (non-draft,
  non-cancelled) Credit Note already against the same invoice, must never
  exceed that invoice's face value (``grand_total``) — independent of how
  much has actually been paid (see docs/CREDIT_NOTE_MODULE.md §9).
  Re-validated with row-locking at record time for concurrency safety.
- Status transitions (``record_credit_note``, ``cancel_credit_note``) and
  duplication (``duplicate_credit_note``).
- Adjustment bookkeeping (``recalculate_adjusted_amount``) — the one place
  ``CreditNote.adjusted_amount`` is ever written, mirroring
  ``apps.purchases.services.recalculate_paid_amount`` exactly.

Recording a Credit Note also calls
``apps.sales.services.recalculate_credited_amount`` — the one place a
Sales Invoice's own ``credited_amount``/status are ever written from
Credit Note data (never a second, independent copy of that logic; see
docs/CREDIT_NOTE_MODULE.md §"Sales Invoice integration").

Nothing here imports Django REST Framework — calculation/validation
failures raise ``CreditNoteCalculationError`` (a plain exception carrying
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
from apps.sales.models import SalesInvoice
from apps.sales.services import InvoiceCalculationError, calculate_invoice_totals, round_money
from apps.users.models import User

from .models import CreditNote, CreditNoteAdjustment, CreditNoteItem

WHOLE_RUPEE = Decimal("1")
CREDIT_NOTE_NUMBER_SEQUENCE_RE = re.compile(r"(\d+)\s*$")


class CreditNoteCalculationError(Exception):
    """Raised for any invalid credit note/line/adjustment input. ``errors`` is a DRF-style field-keyed dict."""

    def __init__(self, errors: dict[str, list[str]]) -> None:
        self.errors = errors
        super().__init__(str(errors))


# ---------------------------------------------------------------------------
# Credit note numbering
# ---------------------------------------------------------------------------


def generate_credit_note_number(company: Company) -> str:
    """
    Generate the next sequential credit note number for ``company``, e.g.
    "CN-0001". Identical algorithm to
    ``apps.purchases.services.generate_bill_number``: locks the company's
    existing credit note rows while computing the next sequence (so two
    concurrent creations can't collide), derived from the highest existing
    numeric suffix rather than a row count (so deleting a draft never
    causes a number to be reused). Never changes once assigned.
    """
    prefix = company.credit_note_prefix or "CN-"
    with transaction.atomic():
        existing_numbers = list(
            CreditNote.objects.select_for_update()
            .filter(company=company)
            .values_list("credit_note_number", flat=True)
        )
        max_sequence = 0
        for number in existing_numbers:
            match = CREDIT_NOTE_NUMBER_SEQUENCE_RE.search(number)
            if match:
                max_sequence = max(max_sequence, int(match.group(1)))
        return f"{prefix}{max_sequence + 1:04d}"


# ---------------------------------------------------------------------------
# Calculation
# ---------------------------------------------------------------------------


def calculate_credit_note_totals(
    *,
    tax_mode: str,
    discount_type: str,
    discount_value: Decimal,
    lines: list[dict[str, Any]],
) -> dict[str, Any]:
    """
    A credit note's totals, built on top of the shared
    ``calculate_invoice_totals`` engine — identical shape to
    ``apps.purchases.services.calculate_bill_totals`` (see that function's
    docstring for why this is reuse, not duplication): adds
    ``item_discount`` (sum of every line's own discount) and whole-rupee
    ``round_off``/``total_amount``.

    Raises ``CreditNoteCalculationError`` for any invalid input. Pure and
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
        raise CreditNoteCalculationError(exc.errors) from exc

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
# Over-crediting protection
# ---------------------------------------------------------------------------


def validate_credit_amount(
    *,
    sales_invoice: SalesInvoice,
    total_amount: Decimal,
    exclude_credit_note_id: int | None = None,
    lock: bool = False,
) -> None:
    """
    Reject a credit note whose ``total_amount``, added to every other
    valid (recorded, non-cancelled) credit note already against
    ``sales_invoice``, would exceed the invoice's face value
    (``grand_total``) — independent of how much has actually been paid
    (docs/CREDIT_NOTE_MODULE.md §9). Checked on every draft save (for
    early feedback) and re-checked with ``select_for_update()`` at record
    time (``lock=True``) so two concurrent credit notes against the same
    invoice's last remaining credit capacity can't both succeed
    (docs/CREDIT_NOTE_MODULE.md §Concurrency).
    """
    if lock:
        sales_invoice = SalesInvoice.objects.select_for_update().get(pk=sales_invoice.pk)

    existing = CreditNote.objects.filter(sales_invoice=sales_invoice).exclude(
        status__in=[CreditNote.Status.DRAFT, CreditNote.Status.CANCELLED]
    )
    if exclude_credit_note_id is not None:
        existing = existing.exclude(pk=exclude_credit_note_id)
    existing_total = existing.aggregate(total=models.Sum("total_amount"))["total"] or Decimal(
        "0.00"
    )

    eligible_remaining = sales_invoice.grand_total - existing_total
    if total_amount > eligible_remaining:
        raise CreditNoteCalculationError(
            {
                "non_field_errors": [
                    "This credit note would exceed the invoice's remaining eligible credit "
                    f"amount of {eligible_remaining}."
                ]
            }
        )


# ---------------------------------------------------------------------------
# Line items
# ---------------------------------------------------------------------------


def _persist_calculated_items(credit_note: CreditNote, result: dict[str, Any]) -> CreditNote:
    """
    Persist an already-computed ``calculate_credit_note_totals`` result
    onto ``credit_note`` and replace its ``CreditNoteItem`` rows. Pure
    persistence, no validation — shared by ``apply_calculated_items``
    (which validates first) and ``duplicate_credit_note`` (which
    deliberately skips over-credit validation on the copy itself; see that
    function's docstring).
    """
    with transaction.atomic():
        credit_note.subtotal = result["subtotal"]
        credit_note.item_discount = result["item_discount"]
        credit_note.invoice_discount = result["invoice_discount"]
        credit_note.taxable_amount = result["taxable_amount"]
        credit_note.cgst_amount = result["cgst_amount"]
        credit_note.sgst_amount = result["sgst_amount"]
        credit_note.igst_amount = result["igst_amount"]
        credit_note.tax_amount = result["tax_amount"]
        credit_note.round_off = result["round_off"]
        credit_note.total_amount = result["total_amount"]
        credit_note.save()

        credit_note.items.all().delete()
        CreditNoteItem.objects.bulk_create(
            [
                CreditNoteItem(
                    credit_note=credit_note,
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
    return credit_note


def apply_calculated_items(credit_note: CreditNote, lines: list[dict[str, Any]]) -> CreditNote:
    """
    Recalculate everything from ``lines`` (see ``calculate_credit_note_totals``),
    validate over-crediting (unlocked — a best-effort early check;
    ``record_credit_note`` re-checks with locking), then persist. Used by
    create and update. Identical shape to
    ``apps.purchases.services.apply_calculated_items``.
    """
    result = calculate_credit_note_totals(
        tax_mode=credit_note.tax_mode,
        discount_type=credit_note.discount_type,
        discount_value=credit_note.discount_value,
        lines=lines,
    )
    validate_credit_amount(
        sales_invoice=credit_note.sales_invoice,
        total_amount=result["total_amount"],
        exclude_credit_note_id=credit_note.pk,
    )
    return _persist_calculated_items(credit_note, result)


# ---------------------------------------------------------------------------
# Status
# ---------------------------------------------------------------------------


def _status_from_adjustment(credit_note: CreditNote) -> str:
    """DRAFT/CANCELLED pass through unchanged; otherwise FULLY/PARTIALLY_ADJUSTED/RECORDED from adjusted_amount."""
    if credit_note.status in (CreditNote.Status.DRAFT, CreditNote.Status.CANCELLED):
        return credit_note.status
    if credit_note.adjusted_amount >= credit_note.total_amount and credit_note.total_amount > 0:
        return CreditNote.Status.FULLY_ADJUSTED
    if credit_note.adjusted_amount > 0:
        return CreditNote.Status.PARTIALLY_ADJUSTED
    return CreditNote.Status.RECORDED


def recalculate_adjusted_amount(credit_note: CreditNote) -> CreditNote:
    """
    The single place ``credit_note.adjusted_amount`` is ever written: the
    sum of this credit note's own adjustment rows (there is currently only
    ever one — see ``record_credit_note`` — but summing from the related
    rows, rather than hard-coding "adjusted_amount = total_amount", keeps
    this correct if a future multi-invoice adjustment UI adds more).
    """
    credit_note = CreditNote.objects.select_for_update().get(pk=credit_note.pk)
    total = credit_note.adjustments.aggregate(total=models.Sum("adjusted_amount"))[
        "total"
    ] or Decimal("0.00")
    credit_note.adjusted_amount = round_money(total)
    credit_note.status = _status_from_adjustment(credit_note)
    credit_note.save(update_fields=["adjusted_amount", "status", "updated_at"])
    return credit_note


# ---------------------------------------------------------------------------
# Lifecycle actions
# ---------------------------------------------------------------------------


def record_credit_note(credit_note: CreditNote) -> CreditNote:
    """
    DRAFT -> RECORDED, immediately followed by applying the entire credit
    note amount against its linked ``sales_invoice`` (v1's "one credit
    note, one invoice" simplification — see the ``CreditNote.sales_invoice``
    field docstring). Re-validates over-crediting against the invoice's
    *live, locked* remaining credit capacity (state may have shifted since
    the draft was created/edited — e.g. another credit note against the
    same invoice was recorded in the meantime), then recalculates the
    invoice's own ``credited_amount``/status via
    ``apps.sales.services.recalculate_credited_amount`` — never a separate
    copy of that logic. Wrapped in one transaction: if any validation
    fails, no partial credit note/adjustment is left behind.
    """
    from apps.inventory.services import InventoryError, record_credit_note_movements
    from apps.sales.services import recalculate_credited_amount

    if credit_note.status != CreditNote.Status.DRAFT:
        raise CreditNoteCalculationError(
            {"non_field_errors": ["Only draft credit notes can be recorded."]}
        )
    if not credit_note.items.exists():
        raise CreditNoteCalculationError({"items": ["At least one item is required."]})

    with transaction.atomic():
        validate_credit_amount(
            sales_invoice=credit_note.sales_invoice,
            total_amount=credit_note.total_amount,
            exclude_credit_note_id=credit_note.pk,
            lock=True,
        )

        credit_note.status = CreditNote.Status.RECORDED
        credit_note.save(update_fields=["status", "updated_at"])

        CreditNoteAdjustment.objects.create(
            credit_note=credit_note,
            sales_invoice=credit_note.sales_invoice,
            adjusted_amount=credit_note.total_amount,
        )
        recalculate_adjusted_amount(credit_note)
        recalculate_credited_amount(credit_note.sales_invoice)
        try:
            record_credit_note_movements(credit_note)
        except InventoryError as exc:
            raise CreditNoteCalculationError(exc.errors) from exc

        # recalculate_adjusted_amount saves its own freshly-fetched copy
        # (select_for_update().get() to lock the row) — refresh this
        # caller's in-memory object so its status/adjusted_amount reflect
        # that write too, since this is the object the view serializes
        # straight back to the client.
        credit_note.refresh_from_db()
    return credit_note


def cancel_credit_note(credit_note: CreditNote) -> CreditNote:
    """
    Any recorded/adjusted status -> CANCELLED. A DRAFT credit note isn't
    "cancelled" — it's simply deleted (see CreditNoteDetailView.destroy);
    an already-cancelled credit note can't be cancelled again. Never
    physically deletes a recorded record, and never deletes its adjustment
    rows either (kept for audit) — instead, the affected invoice's
    ``credited_amount``/status are recalculated, which naturally excludes
    this credit note's adjustment now that its status is CANCELLED (see
    ``apps.sales.services.recalculate_credited_amount``'s own filter).
    """
    from apps.inventory.services import InventoryError, reverse_credit_note_movements
    from apps.sales.services import recalculate_credited_amount

    if credit_note.status == CreditNote.Status.CANCELLED:
        raise CreditNoteCalculationError(
            {"non_field_errors": ["This credit note is already cancelled."]}
        )
    if credit_note.status == CreditNote.Status.DRAFT:
        raise CreditNoteCalculationError(
            {"non_field_errors": ["Draft credit notes cannot be cancelled. Delete it instead."]}
        )

    with transaction.atomic():
        credit_note.status = CreditNote.Status.CANCELLED
        credit_note.save(update_fields=["status", "updated_at"])
        recalculate_credited_amount(credit_note.sales_invoice)
        try:
            reverse_credit_note_movements(credit_note)
        except InventoryError as exc:
            raise CreditNoteCalculationError(exc.errors) from exc
    return credit_note


def duplicate_credit_note(credit_note: CreditNote, *, created_by: User) -> CreditNote:
    """
    Create a new independent DRAFT copying party/sales_invoice/reason/
    items/discounts/tax config/notes — never adjustments, adjusted_amount,
    status, or the original credit note number. The credit note date
    resets to today, exactly like ``apps.purchases.services.duplicate_bill``
    resets its own bill date.

    Deliberately skips over-credit validation (uses
    ``_persist_calculated_items`` directly, not ``apply_calculated_items``):
    if the original already consumed its invoice's entire eligible credit
    capacity, the duplicate must still be creatable as an editable DRAFT
    (exactly like Sales Invoice/Purchase Bill duplication always succeeds)
    — the user can then change its invoice or amount before recording it,
    at which point ``record_credit_note`` re-validates for real.
    """
    with transaction.atomic():
        new_credit_note = CreditNote(
            company=credit_note.company,
            credit_note_number=generate_credit_note_number(credit_note.company),
            credit_note_date=timezone.localdate(),
            party=credit_note.party,
            sales_invoice=credit_note.sales_invoice,
            reason=credit_note.reason,
            description=credit_note.description,
            tax_mode=credit_note.tax_mode,
            discount_type=credit_note.discount_type,
            discount_value=credit_note.discount_value,
            notes=credit_note.notes,
            terms_and_conditions=credit_note.terms_and_conditions,
            status=CreditNote.Status.DRAFT,
            created_by=created_by,
        )
        new_credit_note.save()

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
            for line in credit_note.items.all()
        ]
        result = calculate_credit_note_totals(
            tax_mode=new_credit_note.tax_mode,
            discount_type=new_credit_note.discount_type,
            discount_value=new_credit_note.discount_value,
            lines=lines,
        )
        _persist_calculated_items(new_credit_note, result)
    return new_credit_note
