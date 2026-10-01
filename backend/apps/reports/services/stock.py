"""
Stock report — quantities only (no valuation, FIFO/LIFO/weighted average or
COGS). Built from the ``StockMovement`` ledger, the inventory module's own
source of truth, by business ``movement_date``:

    opening (movements before from_date)
    + stock in (positive movements in the period)
    − stock out (negative movements in the period)
    = closing (movements up to to_date)

— the same sum ``apps.inventory.services.get_stock_as_of`` computes, and the
same in/out-by-sign split as the Stock Detail page. A cancelled document's
reversal is its own movement, so it appears as stock in/out in the period
it was reversed. Stock status uses ``apps.inventory.services.stock_status``
on the closing quantity.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.db.models import DecimalField, Q, Sum, Value
from django.db.models.functions import Coalesce

from ..definitions import ReportData
from ..params import ReportParams
from .common import order_by_key

QUANTITY_FIELD = DecimalField(max_digits=14, decimal_places=3)
ZERO_QTY = Decimal("0.000")

STOCK_ORDERINGS = (
    ("item", "Item name"),
    ("-closing", "Closing quantity: high to low"),
    ("closing", "Closing quantity: low to high"),
)


def stock_status_choices() -> tuple[tuple[str, str], ...]:
    return (("IN_STOCK", "In Stock"), ("LOW_STOCK", "Low Stock"), ("OUT_OF_STOCK", "Out of Stock"))


def _quantity_sum(condition: Q | None) -> Coalesce:
    return Coalesce(
        Sum("stock_movements__quantity_change", filter=condition),
        Value(ZERO_QTY),
        output_field=QUANTITY_FIELD,
    )


def build_stock_report(company, params: ReportParams) -> ReportData:
    from apps.inventory import services as inventory
    from apps.items.models import Item

    to_date = params.to_date or params.as_of_date
    in_period = Q()
    if params.from_date:
        in_period &= Q(stock_movements__movement_date__gte=params.from_date)
    if to_date:
        in_period &= Q(stock_movements__movement_date__lte=to_date)

    queryset = Item.objects.filter(company=company, track_inventory=True).select_related(
        "unit", "category"
    )
    if params.item:
        queryset = queryset.filter(pk=params.item.pk)
    if params.category:
        queryset = queryset.filter(category=params.category)
    if params.search:
        queryset = queryset.filter(
            Q(name__icontains=params.search) | Q(item_code__icontains=params.search)
        )

    queryset = queryset.annotate(
        report_opening=(
            _quantity_sum(Q(stock_movements__movement_date__lt=params.from_date))
            if params.from_date
            else Value(ZERO_QTY, output_field=QUANTITY_FIELD)
        ),
        report_in=_quantity_sum(in_period & Q(stock_movements__quantity_change__gt=0)),
        report_out=_quantity_sum(in_period & Q(stock_movements__quantity_change__lt=0)),
        report_closing=_quantity_sum(
            Q(stock_movements__movement_date__lte=to_date) if to_date else None
        ),
    )

    counts = {
        status: queryset.filter(
            inventory.stock_status_q(status, quantity_field="report_closing")
        ).count()
        for status in inventory.STOCK_STATUSES
    }
    if params.stock_status:
        queryset = queryset.filter(
            inventory.stock_status_q(params.stock_status, quantity_field="report_closing")
        )

    summary = {
        "item_count": sum(counts.values()),
        "in_stock_count": counts["IN_STOCK"],
        "low_stock_count": counts["LOW_STOCK"],
        "out_of_stock_count": counts["OUT_OF_STOCK"],
    }

    orderings = {
        "item": ("name", "id"),
        "-closing": ("-report_closing", "name", "id"),
        "closing": ("report_closing", "name", "id"),
    }
    queryset = order_by_key(queryset, params.ordering or "item", orderings)
    labels = dict(stock_status_choices())

    def to_row(item) -> dict[str, Any]:
        status = inventory.stock_status(item.report_closing, item.minimum_stock_level)
        return {
            "id": item.id,
            "item_name": item.name,
            "item_code": item.item_code,
            "unit_name": item.unit.name,
            "category_name": item.category.name,
            "opening_quantity": item.report_opening,
            "stock_in": item.report_in,
            "stock_out": abs(item.report_out),
            "closing_quantity": item.report_closing,
            "minimum_stock_level": item.minimum_stock_level,
            "stock_status": status,
            "stock_status_label": labels[status],
        }

    return ReportData(rows=queryset, summary=summary, to_row=to_row)
