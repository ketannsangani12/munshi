"""
Reports API — read-only, generic over ``apps.reports.registry.REPORTS``.

- ``GET /api/reports/`` — the catalogue (each report's columns, summary
  fields, filters and orderings) the frontend renders from.
- ``GET /api/reports/{slug}/`` — one page of rows plus ``summary`` and
  ``sections`` over *every* matching row (never just the page).
- ``GET /api/reports/{slug}/pdf/`` and ``/csv/`` — the complete filtered
  dataset.

The company is always the authenticated user's; nothing company-related is
read from the request. Every view is GET-only.
"""

from __future__ import annotations

from django.http import HttpResponse
from django.utils import timezone
from rest_framework import generics, permissions
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.pagination import StandardPageNumberPagination
from apps.common.permissions import HasCompany

from .definitions import ReportData, ReportDefinition
from .exports import MAX_EXPORT_ROWS, render_report_csv, render_report_pdf
from .formatting import format_value, serialize_row, serialize_summary
from .params import ReportParams, parse_report_params
from .registry import REPORTS


class ReportCatalogView(APIView):
    permission_classes = [permissions.IsAuthenticated, HasCompany]

    def get(self, request: Request) -> Response:
        return Response({"results": [definition.describe() for definition in REPORTS.values()]})


class ReportMixin:
    permission_classes = [permissions.IsAuthenticated, HasCompany]

    def run_report(
        self, request: Request, slug: str
    ) -> tuple[ReportDefinition, ReportParams, ReportData]:
        definition = REPORTS.get(slug)
        if definition is None:
            raise NotFound("Report not found.")
        company = request.user.company
        params = parse_report_params(request.query_params, definition=definition, company=company)
        return definition, params, definition.build(company, params)


def _serialize_sections(data: ReportData) -> list[dict]:
    return [
        {
            "key": section.key,
            "title": section.title,
            "columns": [column.describe() for column in section.columns],
            "rows": [serialize_row(row, section.columns) for row in section.rows],
        }
        for section in data.sections
    ]


class ReportDataView(ReportMixin, generics.GenericAPIView):
    pagination_class = StandardPageNumberPagination

    def get(self, request: Request, slug: str) -> Response:
        definition, params, data = self.run_report(request, slug)
        page = self.paginate_queryset(data.rows)
        rows = [serialize_row(data.to_row(row), definition.columns) for row in page]
        response = self.get_paginated_response(rows)
        response.data["report"] = definition.slug
        response.data["summary"] = serialize_summary(data.summary, definition.summary_fields)
        response.data["sections"] = _serialize_sections(data)
        response.data["applied_filters"] = [
            {"name": name, "label": label, "value": value} for name, label, value in params.applied
        ]
        return response


class ReportExportView(ReportMixin, APIView):
    """``format`` is ``pdf`` or ``csv`` (fixed by the URL pattern)."""

    export_format = "pdf"

    def get(self, request: Request, slug: str) -> HttpResponse:
        definition, params, data = self.run_report(request, slug)
        source_rows = list(data.rows[: MAX_EXPORT_ROWS + 1])
        if len(source_rows) > MAX_EXPORT_ROWS:
            raise ValidationError(
                {
                    "detail": [
                        f"This report has more than {MAX_EXPORT_ROWS:,} rows. Narrow the filters to export it."
                    ]
                }
            )
        rows = [data.to_row(row) for row in source_rows]
        file_name = f"{definition.slug}-report-{timezone.localdate():%Y-%m-%d}.{self.export_format}"

        if self.export_format == "csv":
            response = HttpResponse(
                render_report_csv(definition, rows), content_type="text/csv; charset=utf-8"
            )
        else:
            pdf = render_report_pdf(
                definition,
                company=request.user.company,
                params=params,
                rows=rows,
                summary=data.summary,
                sections=data.sections,
            )
            response = HttpResponse(pdf, content_type="application/pdf")
        response["Content-Disposition"] = f'attachment; filename="{file_name}"'
        return response


def _jsonable(value):
    """Money/quantities as fixed-point strings and dates as ISO — never floats."""
    if isinstance(value, dict):
        return {key: _jsonable(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_jsonable(item) for item in value]
    return format_value(value)


class DashboardView(APIView):
    """GET /api/reports/dashboard/ — the current financial year's business snapshot."""

    permission_classes = [permissions.IsAuthenticated, HasCompany]

    def get(self, request: Request) -> Response:
        from .services.dashboard import build_dashboard

        return Response(_jsonable(build_dashboard(request.user.company)))
