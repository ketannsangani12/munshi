"""
PDF and CSV renderings of a report — both driven by the report's own
``ReportDefinition`` and the rows/summary its service returned, so they can
never show different figures from the screen.

The PDF reuses the ReportLab layer and style constants every other
printable document uses (``apps.sales.pdf``); the CSV is the standard
library ``csv`` module (no new dependency). Both export the complete
filtered dataset, capped at ``MAX_EXPORT_ROWS``.
"""

from __future__ import annotations

import csv
import io
from datetime import date
from decimal import Decimal
from typing import Any

from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from apps.sales.pdf import (
    _BORDER_COLOR,
    _COMPANY_NAME_STYLE,
    _HEADER_BG,
    _PANEL_HEADER_STYLE,
    _SMALL_CENTER,
    _SMALL_STYLE,
    _TOTAL_ROW_BG,
    _fmt_money,
    _fmt_qty,
    _fmt_rate,
)

from .definitions import (
    DATE,
    INTEGER,
    MONEY,
    PERCENT,
    QUANTITY,
    STATUS,
    Column,
    ReportDefinition,
    SummaryField,
)
from .formatting import format_value
from .params import ReportParams, period_label

MAX_EXPORT_ROWS = 20000
_LANDSCAPE_FROM_COLUMNS = 8

_CELL = ParagraphStyle("ReportCell", parent=_SMALL_STYLE, fontSize=7, leading=9)
_CELL_RIGHT = ParagraphStyle("ReportCellRight", parent=_CELL, alignment=2)
_CELL_BOLD = ParagraphStyle("ReportCellBold", parent=_CELL, fontName="Helvetica-Bold")
_CELL_BOLD_RIGHT = ParagraphStyle("ReportCellBoldRight", parent=_CELL_BOLD, alignment=2)
_NUMERIC_KINDS = {MONEY, QUANTITY, INTEGER, PERCENT}


def _display(value: Any, kind: str, row: dict[str, Any] | None = None, key: str = "") -> str:
    """Human-readable text for one PDF cell."""
    if kind == STATUS and row is not None:
        return str(row.get(f"{key}_label") or value or "")
    if value is None or value == "":
        return "—" if kind != STATUS else ""
    if kind == MONEY:
        return _fmt_money(Decimal(value))
    if kind == QUANTITY:
        return _fmt_qty(Decimal(value))
    if kind == PERCENT:
        return f"{_fmt_rate(Decimal(value))}%"
    if kind == DATE and isinstance(value, date):
        return f"{value:%d/%m/%Y}"
    return str(value)


def _escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _table(
    columns: list[Column] | tuple[Column, ...],
    rows: list[dict[str, Any]],
    *,
    width_mm: float,
    totals: dict[str, Any] | None = None,
) -> Table:
    def cell(text: str, numeric: bool, bold: bool = False) -> Paragraph:
        style = (
            (_CELL_BOLD_RIGHT if numeric else _CELL_BOLD)
            if bold
            else (_CELL_RIGHT if numeric else _CELL)
        )
        return Paragraph(_escape(text), style)

    data = [[cell(column.label, column.kind in _NUMERIC_KINDS, bold=True) for column in columns]]
    for row in rows:
        data.append(
            [
                cell(
                    _display(row.get(column.key), column.kind, row, column.key),
                    column.kind in _NUMERIC_KINDS,
                )
                for column in columns
            ]
        )
    if totals is not None:
        total_row = []
        for index, column in enumerate(columns):
            if column.key in totals:
                total_row.append(cell(_display(totals[column.key], column.kind), True, bold=True))
            else:
                total_row.append(cell("Total" if index == 0 else "", False, bold=True))
        data.append(total_row)

    table = Table(data, colWidths=[width_mm / len(columns) * mm] * len(columns), repeatRows=1)
    style = [
        ("GRID", (0, 0), (-1, -1), 0.4, _BORDER_COLOR),
        ("BACKGROUND", (0, 0), (-1, 0), _HEADER_BG),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ]
    if totals is not None:
        style.append(("BACKGROUND", (0, -1), (-1, -1), _TOTAL_ROW_BG))
    table.setStyle(TableStyle(style))
    return table


def _summary_table(
    fields: tuple[SummaryField, ...], summary: dict[str, Any], *, width_mm: float
) -> Table:
    per_row = 4
    cells = [
        Paragraph(
            f"{_escape(field.label)}<br/><b>{_escape(_display(summary.get(field.key), field.kind))}</b>",
            _CELL,
        )
        # Detail figures (e.g. Received / Balance) print as cells of their own.
        for summary_field in fields
        for field in (summary_field, *summary_field.details)
    ]
    while len(cells) % per_row:
        cells.append(Paragraph("", _CELL))
    data = [cells[index : index + per_row] for index in range(0, len(cells), per_row)]
    table = Table(data, colWidths=[width_mm / per_row * mm] * per_row)
    table.setStyle(
        TableStyle(
            [
                ("BOX", (0, 0), (-1, -1), 0.4, _BORDER_COLOR),
                ("INNERGRID", (0, 0), (-1, -1), 0.25, _BORDER_COLOR),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    return table


def render_report_pdf(
    definition: ReportDefinition,
    *,
    company,
    params: ReportParams,
    rows: list[dict[str, Any]],
    summary: dict[str, Any],
    sections: list,
) -> bytes:
    is_landscape = len(definition.columns) >= _LANDSCAPE_FROM_COLUMNS
    pagesize = landscape(A4) if is_landscape else A4
    width_mm = (297 if is_landscape else 210) - 20
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=pagesize,
        topMargin=10 * mm,
        bottomMargin=10 * mm,
        leftMargin=10 * mm,
        rightMargin=10 * mm,
        title=definition.title,
    )

    elements: list[Any] = [Paragraph(_escape(company.name.upper()), _COMPANY_NAME_STYLE)]
    if company.gstin:
        elements.append(Paragraph(f"GSTIN: {_escape(company.gstin)}", _SMALL_CENTER))
    elements += [
        Spacer(1, 2 * mm),
        HRFlowable(width="100%", thickness=0.75, color=_BORDER_COLOR),
        Spacer(1, 2 * mm),
        Paragraph(_escape(definition.title.upper()), _PANEL_HEADER_STYLE),
        Paragraph(f"Period: {_escape(period_label(params))}", _SMALL_STYLE),
    ]
    if params.as_of_date and (params.from_date or params.to_date):
        elements.append(Paragraph(f"As of: {params.as_of_date:%d/%m/%Y}", _SMALL_STYLE))
    if params.applied:
        applied = "; ".join(f"{label}: {value}" for _name, label, value in params.applied)
        elements.append(Paragraph(f"Filters: {_escape(applied)}", _SMALL_STYLE))
    elements.append(Spacer(1, 3 * mm))

    elements.append(_summary_table(definition.summary_fields, summary, width_mm=width_mm))
    for section in sections:
        if not section.rows:
            continue
        elements += [
            Spacer(1, 3 * mm),
            Paragraph(_escape(section.title), _PANEL_HEADER_STYLE),
            Spacer(1, 1 * mm),
            _table(section.columns, section.rows, width_mm=width_mm),
        ]

    elements.append(Spacer(1, 4 * mm))
    if rows:
        totals = {
            column_key: summary.get(summary_key) for column_key, summary_key in definition.totals
        }
        elements.append(
            _table(
                definition.columns,
                rows,
                width_mm=width_mm,
                totals=totals if definition.totals else None,
            )
        )
    else:
        elements.append(Paragraph(_escape(definition.empty_message), _SMALL_STYLE))

    elements += [
        Spacer(1, 3 * mm),
        Paragraph("Drafts and cancelled transactions are excluded.", _SMALL_STYLE),
    ]
    doc.build(elements)
    return buffer.getvalue()


_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _csv_cell(row: dict[str, Any], column: Column) -> Any:
    if column.kind == STATUS:
        return row.get(f"{column.key}_label", "")
    value = row.get(column.key)
    if value is None:
        return ""
    if column.kind == DATE and isinstance(value, date):
        return f"{value:%d/%m/%Y}"
    if column.kind not in _NUMERIC_KINDS and column.kind != DATE:
        text = str(value)
        # User-entered text (descriptions, names) must never run as a
        # spreadsheet formula when the CSV is opened.
        return f"'{text}" if text.startswith(_FORMULA_PREFIXES) else text
    return format_value(value, column.kind)


def render_report_csv(definition: ReportDefinition, rows: list[dict[str, Any]]) -> str:
    """One header row of column labels, then every row; status columns export their label."""
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([column.label for column in definition.columns])
    for row in rows:
        writer.writerow([_csv_cell(row, column) for column in definition.columns])
    return output.getvalue()
