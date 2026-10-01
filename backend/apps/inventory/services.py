"""
Basic Inventory business logic, kept out of views/serializers — this
codebase's established service-layer convention (plain functions in one
``services.py`` per app, not service classes).

This module is the single source of truth for:

- Idempotent movement creation (``_create_movement``) — the one place a
  ``StockMovement`` row is ever written and ``Item.current_stock`` is ever
  incremented. Locks the item row for the duration, so this is also the
  one place negative-stock validation happens (concurrency-safe — see
  docs/INVENTORY_MODULE.md §Concurrency) and the one place a duplicate
  call for the same document line is a safe no-op (idempotency — see
  docs/INVENTORY_MODULE.md §Idempotency).
- Opening stock (``set_opening_stock``) — safe to rewrite in place only
  while no other movement exists for the item; otherwise rejected in
  favor of a Stock Adjustment (spec §8).
- Document integration (``record_purchase_bill_movements``/
  ``record_sales_invoice_movements``/``record_credit_note_movements``/
  ``record_debit_note_movements`` and their ``reverse_*`` counterparts) —
  called by the *existing* modules' own finalize/record/cancel functions
  (a local import in each, since apps.inventory is registered after all
  of them — see docs/INVENTORY_MODULE.md for the full write-up of why
  this is an additive extension of those functions, not a rewrite).
- Stock Adjustments (``record_stock_adjustment``/``cancel_stock_adjustment``)
  — the one manual way stock can change, mirroring every other
  DRAFT -> RECORDED -> CANCELLED document in this app.
- Read helpers (``get_current_stock``, ``get_stock_as_of``,
  ``recompute_current_stock``) — so callers never compute stock totals
  ad hoc; ``recompute_current_stock`` is also what the
  ``reconcile_inventory`` management command uses to fix any drift.

Nothing here imports Django REST Framework — validation failures raise
``InventoryError`` (a plain exception carrying a field-keyed error dict),
which each calling module's own serializer/service catches and re-raises
in its own error type — the same framework-agnostic pattern every other
``*CalculationError`` in this codebase already established.
"""

from __future__ import annotations

import re
from decimal import Decimal

from django.db import models, transaction
from django.utils import timezone

from apps.items.models import Item
from apps.users.models import User

from .models import StockAdjustment, StockAdjustmentItem, StockMovement

ADJUSTMENT_NUMBER_SEQUENCE_RE = re.compile(r"(\d+)\s*$")


class InventoryError(Exception):
    """Raised for any invalid inventory input. ``errors`` is a DRF-style field-keyed dict."""

    def __init__(self, errors: dict[str, list[str]]) -> None:
        self.errors = errors
        super().__init__(str(errors))


# ---------------------------------------------------------------------------
# Read helpers
# ---------------------------------------------------------------------------


def get_current_stock(item: Item) -> Decimal:
    """The cached running total — see Item.current_stock's own docstring."""
    return item.current_stock


def get_stock_as_of(item: Item, as_of_date) -> Decimal:
    """Sum of every movement for ``item`` dated on or before ``as_of_date``."""
    total = StockMovement.objects.filter(item=item, movement_date__lte=as_of_date).aggregate(
        total=models.Sum("quantity_change")
    )["total"]
    return total or Decimal("0.000")


STOCK_STATUSES = ("IN_STOCK", "LOW_STOCK", "OUT_OF_STOCK")


def stock_status(quantity: Decimal, minimum_stock_level: Decimal) -> str:
    """OUT_OF_STOCK at or below zero, LOW_STOCK at or below the item's minimum, else IN_STOCK."""
    if quantity <= 0:
        return "OUT_OF_STOCK"
    if quantity <= minimum_stock_level:
        return "LOW_STOCK"
    return "IN_STOCK"


def stock_status_q(status: str, *, quantity_field: str = "current_stock") -> models.Q:
    """``stock_status`` as a queryset filter on ``quantity_field`` (a field or annotation)."""
    if status == "OUT_OF_STOCK":
        return models.Q(**{f"{quantity_field}__lte": 0})
    if status == "LOW_STOCK":
        return models.Q(**{f"{quantity_field}__gt": 0}) & models.Q(
            **{f"{quantity_field}__lte": models.F("minimum_stock_level")}
        )
    if status == "IN_STOCK":
        return models.Q(**{f"{quantity_field}__gt": models.F("minimum_stock_level")})
    raise ValueError(f"Unknown stock status: {status}")


def recompute_current_stock(item: Item) -> Item:
    """
    Authoritatively rebuild ``item.current_stock`` from the movement
    ledger, discarding whatever the cache currently holds. Used by
    ``reconcile_inventory`` (see that management command) to fix any
    drift; never used on the normal write path (``_create_movement``
    already keeps the cache correct incrementally, which is cheaper than
    a full recompute on every movement).
    """
    with transaction.atomic():
        locked_item = Item.objects.select_for_update().get(pk=item.pk)
        total = StockMovement.objects.filter(item=locked_item).aggregate(
            total=models.Sum("quantity_change")
        )["total"] or Decimal("0.000")
        locked_item.current_stock = total
        locked_item.save(update_fields=["current_stock", "updated_at"])
    return locked_item


# ---------------------------------------------------------------------------
# Core idempotent movement creation
# ---------------------------------------------------------------------------


def _create_movement(
    *,
    company,
    item: Item,
    movement_date,
    movement_type: str,
    quantity_change: Decimal,
    reference_type: str,
    reference_id: int | None,
    reference_line_id: int | None,
    reference_number: str,
    item_name: str,
    item_code: str,
    unit_name: str,
    notes: str = "",
    created_by: User | None = None,
) -> StockMovement | None:
    """
    Idempotently create one ``StockMovement`` and update
    ``item.current_stock`` by ``quantity_change`` in the same locked
    transaction. Returns ``None`` (no-op) if the item doesn't track
    inventory at all.

    Locks the *item* row first (not the absent movement row) so that: (a)
    the "does a movement already exist for this
    (reference_type, reference_line_id, movement_type) triple" check and
    the eventual INSERT are race-free — two concurrent calls for the same
    document line fully serialize through this lock rather than both
    passing the check and racing the unique constraint — and (b) the
    negative-stock check below reads a stock figure no concurrent
    transaction can invalidate before this one commits (spec §18).
    """
    if not item.track_inventory:
        return None

    with transaction.atomic():
        locked_item = Item.objects.select_for_update().get(pk=item.pk)

        existing = StockMovement.objects.filter(
            reference_type=reference_type,
            reference_line_id=reference_line_id,
            movement_type=movement_type,
        ).first()
        if existing is not None:
            return existing

        if (
            quantity_change < 0
            and not locked_item.company.allow_negative_stock
            and locked_item.current_stock + quantity_change < 0
        ):
            raise InventoryError(
                {
                    "non_field_errors": [
                        f"Insufficient stock for {locked_item.name}. "
                        f"Available: {locked_item.current_stock} {unit_name}. "
                        f"Required: {-quantity_change} {unit_name}."
                    ]
                }
            )

        movement = StockMovement.objects.create(
            company=company,
            item=locked_item,
            movement_date=movement_date,
            movement_type=movement_type,
            quantity_change=quantity_change,
            reference_type=reference_type,
            reference_id=reference_id,
            reference_line_id=reference_line_id,
            reference_number=reference_number,
            item_name=item_name,
            item_code=item_code,
            unit_name=unit_name,
            notes=notes,
            created_by=created_by,
        )
        locked_item.current_stock = locked_item.current_stock + quantity_change
        locked_item.save(update_fields=["current_stock", "updated_at"])
    return movement


def _reverse_movements_for_reference(
    *,
    reference_type: str,
    reference_id: int,
    forward_movement_type: str,
    reversal_movement_type: str,
) -> None:
    """
    Shared reversal logic for every document type: find every still-valid
    forward movement for this document, create one reversal each (dated
    today — the actual date the reversal happened, not backdated to the
    original document — so historical "stock as of" calculations for the
    period the stock was genuinely on hand stay correct). Idempotent via
    the same ``_create_movement`` uniqueness check: calling this twice for
    an already-reversed document is a safe no-op.
    """
    movements = StockMovement.objects.filter(
        reference_type=reference_type,
        reference_id=reference_id,
        movement_type=forward_movement_type,
    ).select_related("item", "item__company")
    today = timezone.localdate()
    for movement in movements:
        _create_movement(
            company=movement.company,
            item=movement.item,
            movement_date=today,
            movement_type=reversal_movement_type,
            quantity_change=-movement.quantity_change,
            reference_type=movement.reference_type,
            reference_id=movement.reference_id,
            reference_line_id=movement.reference_line_id,
            reference_number=movement.reference_number,
            item_name=movement.item_name,
            item_code=movement.item_code,
            unit_name=movement.unit_name,
            created_by=None,
        )


# ---------------------------------------------------------------------------
# Opening stock
# ---------------------------------------------------------------------------


def set_opening_stock(
    item: Item, *, quantity: Decimal, as_of_date, created_by: User | None
) -> Item:
    """
    Create or safely rewrite ``item``'s one OPENING_STOCK movement (spec
    §8). Locks the item for the duration.

    - No opening movement yet, ``quantity > 0``: create it.
    - No opening movement yet, ``quantity <= 0``: nothing to do.
    - An opening movement already exists with the same quantity/date: a
      no-op (called again by e.g. re-saving an Item form untouched).
    - An opening movement exists with a *different* quantity/date: safe
      to rewrite in place only if no other (non-opening) movement exists
      for this item yet — otherwise raises ``InventoryError`` telling the
      caller to use a Stock Adjustment instead, so historical stock is
      never silently corrupted.
    """
    quantity = Decimal(quantity)
    as_of_date = as_of_date or timezone.localdate()

    with transaction.atomic():
        locked_item = Item.objects.select_for_update().get(pk=item.pk)
        existing = StockMovement.objects.filter(
            item=locked_item, movement_type=StockMovement.MovementType.OPENING_STOCK
        ).first()

        if existing is None:
            if quantity <= 0:
                return locked_item
            StockMovement.objects.create(
                company=locked_item.company,
                item=locked_item,
                movement_date=as_of_date,
                movement_type=StockMovement.MovementType.OPENING_STOCK,
                quantity_change=quantity,
                reference_type=StockMovement.ReferenceType.OPENING,
                reference_id=locked_item.id,
                reference_line_id=None,
                reference_number="Opening Stock",
                item_name=locked_item.name,
                item_code=locked_item.item_code,
                unit_name=locked_item.unit.name if locked_item.unit_id else "",
                created_by=created_by,
            )
            locked_item.current_stock = locked_item.current_stock + quantity
            locked_item.save(update_fields=["current_stock", "updated_at"])
            return locked_item

        if existing.quantity_change == quantity and existing.movement_date == as_of_date:
            return locked_item

        other_movements_exist = (
            StockMovement.objects.filter(item=locked_item)
            .exclude(movement_type=StockMovement.MovementType.OPENING_STOCK)
            .exists()
        )
        if other_movements_exist:
            raise InventoryError(
                {
                    "opening_stock": [
                        "This item already has other stock movements — opening stock can no "
                        "longer be edited directly. Use a Stock Adjustment instead."
                    ]
                }
            )

        delta = quantity - existing.quantity_change
        existing.quantity_change = quantity
        existing.movement_date = as_of_date
        existing.save(update_fields=["quantity_change", "movement_date", "updated_at"])
        locked_item.current_stock = locked_item.current_stock + delta
        locked_item.save(update_fields=["current_stock", "updated_at"])
    return locked_item


# ---------------------------------------------------------------------------
# Purchase Bill integration
# ---------------------------------------------------------------------------


def record_purchase_bill_movements(bill, *, created_by: User | None = None) -> None:
    created_by = created_by or bill.created_by
    for line in bill.items.select_related("item").all():
        if not line.item.track_inventory:
            continue
        _create_movement(
            company=bill.company,
            item=line.item,
            movement_date=bill.bill_date,
            movement_type=StockMovement.MovementType.PURCHASE,
            quantity_change=line.quantity,
            reference_type=StockMovement.ReferenceType.PURCHASE_BILL,
            reference_id=bill.id,
            reference_line_id=line.id,
            reference_number=bill.bill_number,
            item_name=line.item_name,
            item_code=line.item_code,
            unit_name=line.unit_name,
            created_by=created_by,
        )


def reverse_purchase_bill_movements(bill) -> None:
    _reverse_movements_for_reference(
        reference_type=StockMovement.ReferenceType.PURCHASE_BILL,
        reference_id=bill.id,
        forward_movement_type=StockMovement.MovementType.PURCHASE,
        reversal_movement_type=StockMovement.MovementType.PURCHASE_REVERSAL,
    )


# ---------------------------------------------------------------------------
# Sales Invoice integration
# ---------------------------------------------------------------------------


def record_sales_invoice_movements(invoice, *, created_by: User | None = None) -> None:
    created_by = created_by or invoice.created_by
    for line in invoice.items.select_related("item").all():
        if not line.item.track_inventory:
            continue
        _create_movement(
            company=invoice.company,
            item=line.item,
            movement_date=invoice.invoice_date,
            movement_type=StockMovement.MovementType.SALE,
            quantity_change=-line.quantity,
            reference_type=StockMovement.ReferenceType.SALES_INVOICE,
            reference_id=invoice.id,
            reference_line_id=line.id,
            reference_number=invoice.invoice_number,
            item_name=line.item_name,
            item_code=line.item_code,
            unit_name=line.unit,
            created_by=created_by,
        )


def reverse_sales_invoice_movements(invoice) -> None:
    _reverse_movements_for_reference(
        reference_type=StockMovement.ReferenceType.SALES_INVOICE,
        reference_id=invoice.id,
        forward_movement_type=StockMovement.MovementType.SALE,
        reversal_movement_type=StockMovement.MovementType.SALE_REVERSAL,
    )


# ---------------------------------------------------------------------------
# Credit Note integration — optional, return_to_stock-gated
# ---------------------------------------------------------------------------


def record_credit_note_movements(credit_note, *, created_by: User | None = None) -> None:
    """
    A Credit Note does not always mean goods were physically returned —
    only when ``return_to_stock`` is set does this create anything (spec
    §13). Purely financial credit notes (price corrections, billing
    corrections, ...) never touch inventory.
    """
    if not credit_note.return_to_stock:
        return
    created_by = created_by or credit_note.created_by
    for line in credit_note.items.select_related("item").all():
        if not line.item.track_inventory:
            continue
        _create_movement(
            company=credit_note.company,
            item=line.item,
            movement_date=credit_note.credit_note_date,
            movement_type=StockMovement.MovementType.CREDIT_NOTE,
            quantity_change=line.quantity,
            reference_type=StockMovement.ReferenceType.CREDIT_NOTE,
            reference_id=credit_note.id,
            reference_line_id=line.id,
            reference_number=credit_note.credit_note_number,
            item_name=line.item_name,
            item_code=line.item_code,
            unit_name=line.unit_name,
            created_by=created_by,
        )


def reverse_credit_note_movements(credit_note) -> None:
    # If return_to_stock was False, no CREDIT_NOTE movements exist for this
    # credit note, so the query below naturally finds nothing — no
    # separate guard needed (spec §14: "Do not create a reversal if that
    # Credit Note never affected inventory").
    _reverse_movements_for_reference(
        reference_type=StockMovement.ReferenceType.CREDIT_NOTE,
        reference_id=credit_note.id,
        forward_movement_type=StockMovement.MovementType.CREDIT_NOTE,
        reversal_movement_type=StockMovement.MovementType.CREDIT_NOTE_REVERSAL,
    )


# ---------------------------------------------------------------------------
# Debit Note integration — optional, return_to_supplier-gated
# ---------------------------------------------------------------------------


def record_debit_note_movements(debit_note, *, created_by: User | None = None) -> None:
    """
    A Debit Note does not always mean goods were physically returned to
    the supplier — only when ``return_to_supplier`` is set does this
    create anything (spec §15).
    """
    if not debit_note.return_to_supplier:
        return
    created_by = created_by or debit_note.created_by
    for line in debit_note.items.select_related("item").all():
        if not line.item.track_inventory:
            continue
        _create_movement(
            company=debit_note.company,
            item=line.item,
            movement_date=debit_note.debit_note_date,
            movement_type=StockMovement.MovementType.DEBIT_NOTE,
            quantity_change=-line.quantity,
            reference_type=StockMovement.ReferenceType.DEBIT_NOTE,
            reference_id=debit_note.id,
            reference_line_id=line.id,
            reference_number=debit_note.debit_note_number,
            item_name=line.item_name,
            item_code=line.item_code,
            unit_name=line.unit_name,
            created_by=created_by,
        )


def reverse_debit_note_movements(debit_note) -> None:
    _reverse_movements_for_reference(
        reference_type=StockMovement.ReferenceType.DEBIT_NOTE,
        reference_id=debit_note.id,
        forward_movement_type=StockMovement.MovementType.DEBIT_NOTE,
        reversal_movement_type=StockMovement.MovementType.DEBIT_NOTE_REVERSAL,
    )


# ---------------------------------------------------------------------------
# Stock Adjustments
# ---------------------------------------------------------------------------


def generate_adjustment_number(company) -> str:
    """Identical algorithm to every other document number generator in this app."""
    prefix = company.stock_adjustment_prefix or "SA-"
    with transaction.atomic():
        existing_numbers = list(
            StockAdjustment.objects.select_for_update()
            .filter(company=company)
            .values_list("adjustment_number", flat=True)
        )
        max_sequence = 0
        for number in existing_numbers:
            match = ADJUSTMENT_NUMBER_SEQUENCE_RE.search(number)
            if match:
                max_sequence = max(max_sequence, int(match.group(1)))
        return f"{prefix}{max_sequence + 1:04d}"


def record_stock_adjustment(
    adjustment: StockAdjustment, *, created_by: User | None = None
) -> StockAdjustment:
    """DRAFT -> RECORDED: create one movement per line, ADJUSTMENT_IN/_OUT per the line's own type."""
    if adjustment.status != StockAdjustment.Status.DRAFT:
        raise InventoryError(
            {"non_field_errors": ["Only draft stock adjustments can be recorded."]}
        )
    if not adjustment.items.exists():
        raise InventoryError({"items": ["At least one item is required."]})

    created_by = created_by or adjustment.created_by
    with transaction.atomic():
        for line in adjustment.items.select_related("item").all():
            is_in = line.adjustment_type == StockAdjustmentItem.AdjustmentType.ADJUSTMENT_IN
            movement_type = (
                StockMovement.MovementType.ADJUSTMENT_IN
                if is_in
                else StockMovement.MovementType.ADJUSTMENT_OUT
            )
            _create_movement(
                company=adjustment.company,
                item=line.item,
                movement_date=adjustment.adjustment_date,
                movement_type=movement_type,
                quantity_change=line.quantity if is_in else -line.quantity,
                reference_type=StockMovement.ReferenceType.STOCK_ADJUSTMENT,
                reference_id=adjustment.id,
                reference_line_id=line.id,
                reference_number=adjustment.adjustment_number,
                item_name=line.item_name,
                item_code=line.item_code,
                unit_name=line.unit_name,
                notes=line.notes,
                created_by=created_by,
            )
        adjustment.status = StockAdjustment.Status.RECORDED
        adjustment.save(update_fields=["status", "updated_at"])
    return adjustment


def cancel_stock_adjustment(adjustment: StockAdjustment) -> StockAdjustment:
    """RECORDED -> CANCELLED: reverse every line's movement. A DRAFT is deleted instead."""
    if adjustment.status == StockAdjustment.Status.CANCELLED:
        raise InventoryError({"non_field_errors": ["This stock adjustment is already cancelled."]})
    if adjustment.status == StockAdjustment.Status.DRAFT:
        raise InventoryError(
            {
                "non_field_errors": [
                    "Draft stock adjustments cannot be cancelled. Delete it instead."
                ]
            }
        )

    with transaction.atomic():
        movements = StockMovement.objects.filter(
            reference_type=StockMovement.ReferenceType.STOCK_ADJUSTMENT,
            reference_id=adjustment.id,
            movement_type__in=[
                StockMovement.MovementType.ADJUSTMENT_IN,
                StockMovement.MovementType.ADJUSTMENT_OUT,
            ],
        ).select_related("item", "item__company")
        today = timezone.localdate()
        for movement in movements:
            _create_movement(
                company=movement.company,
                item=movement.item,
                movement_date=today,
                movement_type=StockMovement.MovementType.ADJUSTMENT_REVERSAL,
                quantity_change=-movement.quantity_change,
                reference_type=movement.reference_type,
                reference_id=movement.reference_id,
                reference_line_id=movement.reference_line_id,
                reference_number=movement.reference_number,
                item_name=movement.item_name,
                item_code=movement.item_code,
                unit_name=movement.unit_name,
                created_by=None,
            )
        adjustment.status = StockAdjustment.Status.CANCELLED
        adjustment.save(update_fields=["status", "updated_at"])
    return adjustment
