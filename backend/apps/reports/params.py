"""
Query-parameter parsing shared by every report.

Only the filters a report declares are read; anything else in the query
string is ignored. Every id filter (party, item, account, category) is
resolved inside the requesting company, so an id from another company is
rejected exactly like one that doesn't exist — the error never reveals
which. The company itself always comes from the authenticated user.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from django.apps import apps as django_apps
from django.http import QueryDict
from django.utils.dateparse import parse_date
from rest_framework.exceptions import ValidationError

from .definitions import ReportDefinition

DATE_FILTERS = ("from_date", "to_date", "as_of_date")
MAX_SEARCH_LENGTH = 100

_ENTITY_LABEL_FIELDS = {"BankAccount": "account_name"}


@dataclass
class ReportParams:
    from_date: date | None = None
    to_date: date | None = None
    as_of_date: date | None = None
    party: Any = None
    item: Any = None
    bank_account: Any = None
    category: Any = None
    status: str = ""
    transaction_type: str = ""
    payment_mode: str = ""
    account_type: str = ""
    stock_status: str = ""
    aging_bucket: str = ""
    gst_rate: Decimal | None = None
    search: str = ""
    ordering: str = ""
    # (param name, label, display value) for each applied entity/choice/search
    # filter — the PDF's filter line, and the page's labels for URL-restored ids.
    applied: list[tuple[str, str, str]] = field(default_factory=list)


def _entity_label(obj: Any) -> str:
    return str(getattr(obj, _ENTITY_LABEL_FIELDS.get(type(obj).__name__, "name"), obj))


def parse_report_params(
    query_params: QueryDict, *, definition: ReportDefinition, company
) -> ReportParams:
    params = ReportParams()
    errors: dict[str, list[str]] = {}

    for spec in definition.filters:
        raw = (query_params.get(spec.name) or "").strip()
        if not raw:
            if spec.required:
                errors[spec.name] = ["This field is required."]
            continue

        if spec.name in DATE_FILTERS:
            parsed = parse_date(raw) if len(raw) == 10 else None
            if parsed is None:
                errors[spec.name] = ["Enter a valid date (YYYY-MM-DD)."]
                continue
            setattr(params, spec.name, parsed)
        elif spec.model:
            model = django_apps.get_model(spec.model)
            obj = model.objects.filter(company=company, pk=raw).first() if raw.isdigit() else None
            if obj is None:
                errors[spec.name] = [f"Select a valid {spec.label.lower()}."]
                continue
            setattr(params, spec.name, obj)
            params.applied.append((spec.name, spec.label, _entity_label(obj)))
        elif spec.choices:
            value = raw.upper()
            labels = dict(spec.choices)
            if value not in labels:
                errors[spec.name] = ["Select a valid choice."]
                continue
            setattr(params, spec.name, value)
            params.applied.append((spec.name, spec.label, labels[value]))
        elif spec.name == "gst_rate":
            try:
                rate = Decimal(raw)
            except InvalidOperation:
                rate = None
            if rate is None or not rate.is_finite() or rate < 0 or rate > 100:
                errors[spec.name] = ["Enter a GST rate between 0 and 100."]
                continue
            params.gst_rate = rate
            params.applied.append((spec.name, spec.label, f"{rate.normalize():f}%"))
        elif spec.name == "search":
            params.search = raw[:MAX_SEARCH_LENGTH]
            params.applied.append((spec.name, spec.label, f'"{params.search}"'))

    if params.from_date and params.to_date and params.from_date > params.to_date:
        errors["to_date"] = ["To date cannot be before from date."]

    ordering = (query_params.get("ordering") or "").strip()
    valid_orderings = {value for value, _label in definition.orderings}
    params.ordering = (
        ordering if ordering in valid_orderings else (definition.default_ordering or "")
    )

    if errors:
        raise ValidationError(errors)
    return params


def period_label(params: ReportParams) -> str:
    if params.as_of_date and not (params.from_date or params.to_date):
        return f"As of {params.as_of_date:%d/%m/%Y}"
    if params.from_date and params.to_date:
        return f"{params.from_date:%d/%m/%Y} to {params.to_date:%d/%m/%Y}"
    if params.from_date:
        return f"From {params.from_date:%d/%m/%Y}"
    if params.to_date:
        return f"Up to {params.to_date:%d/%m/%Y}"
    return "All dates"
