"""
The shape every report shares — so the JSON API, the PDF and the CSV are
three renderings of one definition rather than three implementations that
could drift apart.

A ``ReportDefinition`` declares its columns, summary fields, accepted
filters and orderings, and a ``build`` function (in ``apps.reports.services``)
that turns a company plus validated ``ReportParams`` into ``ReportData``:
the rows (a queryset or list, paginated by the caller), a summary over *all*
matching rows, and any extra breakdown sections. Reports are read-only and
derived: ``build`` only ever reads the source modules.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from apps.companies.models import Company

    from .params import ReportParams

# Column/summary value kinds — drive formatting in every renderer.
TEXT = "text"
MONEY = "money"
QUANTITY = "quantity"
DATE = "date"
INTEGER = "integer"
PERCENT = "percent"
STATUS = "status"  # a code with a ``<key>_label`` sibling holding the display text


@dataclass(frozen=True)
class Column:
    key: str
    label: str
    kind: str = TEXT
    # Drill-down: a fixed link type, or the row key holding a per-row type
    # (mixed-source reports), plus the row key holding the target id.
    link_type: str | None = None
    link_type_key: str | None = None
    link_id_key: str | None = None
    # Hidden from the on-screen table but kept in exports (e.g. GSTIN).
    export_only: bool = False

    def describe(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "label": self.label,
            "kind": self.kind,
            "link_type": self.link_type,
            "link_type_key": self.link_type_key,
            "link_id_key": self.link_id_key,
            "export_only": self.export_only,
        }


@dataclass(frozen=True)
class SummaryField:
    key: str
    label: str
    kind: str = MONEY
    # A UI hint only: "positive" / "negative" / "muted".
    tone: str | None = None
    # Secondary figures shown beneath the main value (e.g. Received / Balance).
    details: tuple[SummaryField, ...] = ()

    def describe(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "label": self.label,
            "kind": self.kind,
            "tone": self.tone,
            "details": [detail.describe() for detail in self.details],
        }


@dataclass
class Section:
    """An extra breakdown table shown with the summary (e.g. expenses by category)."""

    key: str
    title: str
    columns: list[Column]
    rows: list[dict[str, Any]]


@dataclass
class ReportData:
    rows: Any  # QuerySet or list
    summary: dict[str, Any]
    # Maps one source row (model instance / values() dict) to a report row dict.
    to_row: Callable[[Any], dict[str, Any]] = lambda row: row
    sections: list[Section] = field(default_factory=list)


@dataclass(frozen=True)
class FilterSpec:
    """
    One accepted query parameter. ``choices`` restricts it to fixed values;
    ``model`` (``"app_label.Model"``) makes it an id that must belong to the
    requesting company. ``label`` names it in the PDF's filter line.
    """

    name: str
    label: str
    choices: tuple[tuple[str, str], ...] = ()
    model: str | None = None
    required: bool = False

    def describe(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "label": self.label,
            "required": self.required,
            "choices": [{"value": value, "label": label} for value, label in self.choices],
        }


@dataclass(frozen=True)
class ReportDefinition:
    slug: str
    title: str
    description: str
    columns: tuple[Column, ...]
    summary_fields: tuple[SummaryField, ...]
    filters: tuple[FilterSpec, ...]
    build: Callable[[Company, ReportParams], ReportData]
    # Public ordering key -> label; the service maps keys to real fields.
    orderings: tuple[tuple[str, str], ...] = ()
    default_ordering: str | None = None
    # Column key -> summary key, for the PDF totals row.
    totals: tuple[tuple[str, str], ...] = ()
    empty_message: str = "No records found for the selected filters."
    # Party filter restriction for the frontend picker.
    party_type: str | None = None

    @property
    def filter_names(self) -> set[str]:
        return {spec.name for spec in self.filters}

    def filter_spec(self, name: str) -> FilterSpec | None:
        return next((spec for spec in self.filters if spec.name == name), None)

    def describe(self) -> dict[str, Any]:
        return {
            "slug": self.slug,
            "title": self.title,
            "description": self.description,
            "columns": [column.describe() for column in self.columns],
            "summary_fields": [summary.describe() for summary in self.summary_fields],
            "filters": [spec.describe() for spec in self.filters],
            "orderings": [{"value": value, "label": label} for value, label in self.orderings],
            "default_ordering": self.default_ordering,
            "empty_message": self.empty_message,
            "party_type": self.party_type,
        }
