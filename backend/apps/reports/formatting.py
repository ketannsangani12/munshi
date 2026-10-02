"""
Value formatting for the JSON API and CSV. Money is always a fixed
two-decimal string built from the ``Decimal`` (never a float), matching
how DRF's DecimalField serializes money everywhere else in the API.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from .definitions import MONEY, PERCENT, QUANTITY, Column, SummaryField

TWO_PLACES = Decimal("0.01")
THREE_PLACES = Decimal("0.001")


def format_value(value: Any, kind: str | None = None) -> Any:
    if value is None:
        return None
    if isinstance(value, Decimal):
        if kind == QUANTITY:
            return str(value.quantize(THREE_PLACES))
        if kind == PERCENT:
            return f"{value.normalize():f}"
        return str(value.quantize(TWO_PLACES))
    if kind == MONEY:
        return str(Decimal(value).quantize(TWO_PLACES))
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return value


def serialize_row(
    row: dict[str, Any], columns: list[Column] | tuple[Column, ...]
) -> dict[str, Any]:
    """Format every value in ``row`` — known columns by their kind, the rest generically."""
    kinds = {column.key: column.kind for column in columns}
    return {key: format_value(value, kinds.get(key)) for key, value in row.items()}


def serialize_summary(
    summary: dict[str, Any], fields: list[SummaryField] | tuple[SummaryField, ...]
) -> dict[str, Any]:
    kinds = {
        field.key: field.kind
        for summary_field in fields
        for field in (summary_field, *summary_field.details)
    }
    return {key: format_value(value, kinds.get(key)) for key, value in summary.items()}
