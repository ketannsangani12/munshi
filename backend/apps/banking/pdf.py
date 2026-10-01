"""
Bank Ledger statement PDF — built with the same ReportLab Platypus layer
and style constants as every other printable document here
(apps.sales.pdf), imported directly rather than redefined. Renders exactly
the rows and summary ``apps.banking.services.get_account_ledger`` returns;
nothing is recalculated here.

The account number is only ever shown masked (``XXXX XXXX 1234``), the same
as the Accounts list.
"""

from datetime import date
from io import BytesIO
from typing import Any

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from apps.sales.pdf import (
    _BORDER_COLOR,
    _COMPANY_NAME_STYLE,
    _HEADER_BG,
    _PAGE_WIDTH_MM,
    _PANEL_HEADER_RIGHT_STYLE,
    _PANEL_HEADER_STYLE,
    _SMALL_CENTER,
    _SMALL_RIGHT_STYLE,
    _SMALL_STYLE,
    _TOTAL_ROW_BG,
    _fmt_money,
)

from .models import BankAccount


def _period_label(from_date: date | None, to_date: date | None) -> str:
    if from_date and to_date:
        return f"{from_date:%d-%m-%Y} to {to_date:%d-%m-%Y}"
    if from_date:
        return f"From {from_date:%d-%m-%Y}"
    if to_date:
        return f"Up to {to_date:%d-%m-%Y}"
    return "All transactions"


def render_bank_ledger_pdf(
    account: BankAccount,
    ledger: dict[str, Any],
    *,
    from_date: date | None,
    to_date: date | None,
) -> bytes:
    """Render a ``get_account_ledger`` result to a PDF and return the raw bytes."""
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        topMargin=12 * mm,
        bottomMargin=12 * mm,
        leftMargin=15 * mm,
        rightMargin=15 * mm,
        title=f"Bank Ledger — {account.account_name}",
    )
    company = account.company
    summary = ledger["summary"]
    elements = []

    # --- Letterhead ----------------------------------------------------------
    elements.append(Paragraph(company.name.upper(), _COMPANY_NAME_STYLE))
    if company.address:
        elements.append(Paragraph(company.address.replace("\n", ", "), _SMALL_CENTER))
    if company.gstin:
        elements.append(Paragraph(f"GSTIN: {company.gstin}", _SMALL_CENTER))
    elements.append(Spacer(1, 3 * mm))
    elements.append(HRFlowable(width="100%", thickness=0.75, color=_BORDER_COLOR))
    elements.append(Spacer(1, 3 * mm))
    elements.append(Paragraph("BANK LEDGER", _PANEL_HEADER_STYLE))
    elements.append(Spacer(1, 2 * mm))

    # --- Account / statement details -----------------------------------------
    account_lines = [
        f"<b>{account.account_name}</b>",
        f"Type : {account.get_account_type_display()}",
    ]
    if account.bank_name:
        account_lines.append(f"Bank : {account.bank_name}")
    if account.masked_account_number:
        account_lines.append(f"Account No. : {account.masked_account_number}")

    statement_lines = [
        f"Period : {_period_label(from_date, to_date)}",
        f"Opening Balance : {_fmt_money(summary['opening_balance'])}",
        f"Closing Balance : {_fmt_money(summary['closing_balance'])}",
    ]

    header = Table(
        [
            [
                Paragraph("Account", _PANEL_HEADER_STYLE),
                Paragraph("Statement", _PANEL_HEADER_RIGHT_STYLE),
            ],
            [
                Paragraph("<br/>".join(account_lines), _SMALL_STYLE),
                Paragraph("<br/>".join(statement_lines), _SMALL_RIGHT_STYLE),
            ],
        ],
        colWidths=[_PAGE_WIDTH_MM / 2 * mm, _PAGE_WIDTH_MM / 2 * mm],
    )
    header.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), _HEADER_BG),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("BOX", (0, 0), (-1, -1), 0.75, _BORDER_COLOR),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, _BORDER_COLOR),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    elements.append(header)
    elements.append(Spacer(1, 4 * mm))

    # --- Rows ----------------------------------------------------------------
    rows: list[list[Any]] = [["Date", "Transaction", "Reference", "Party", "In", "Out", "Balance"]]
    for entry in ledger["entries"]:
        entry_date = entry["transaction_date"]
        rows.append(
            [
                f"{entry_date:%d-%m-%Y}" if entry_date else "-",
                Paragraph(entry["entry_type_display"], _SMALL_STYLE),
                entry["transaction_number"] or "-",
                Paragraph(entry["party_name"] or "-", _SMALL_STYLE),
                _fmt_money(entry["money_in"]) if entry["money_in"] else "",
                _fmt_money(entry["money_out"]) if entry["money_out"] else "",
                _fmt_money(entry["balance"]),
            ]
        )
    rows.append(
        [
            "",
            "Total",
            "",
            "",
            _fmt_money(summary["total_money_in"]),
            _fmt_money(summary["total_money_out"]),
            _fmt_money(summary["closing_balance"]),
        ]
    )

    table = Table(
        rows,
        colWidths=[20 * mm, 26 * mm, 24 * mm, 34 * mm, 24 * mm, 24 * mm, 28 * mm],
        repeatRows=1,
    )
    last = len(rows) - 1
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), _HEADER_BG),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("ALIGN", (4, 0), (-1, -1), "RIGHT"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("BOX", (0, 0), (-1, -1), 0.75, _BORDER_COLOR),
                ("LINEBELOW", (0, 0), (-1, 0), 0.5, _BORDER_COLOR),
                ("BACKGROUND", (0, last), (-1, last), _TOTAL_ROW_BG),
                ("FONTNAME", (0, last), (-1, last), "Helvetica-Bold"),
                ("LINEABOVE", (0, last), (-1, last), 0.5, _BORDER_COLOR),
            ]
        )
    )
    elements.append(table)
    elements.append(Spacer(1, 3 * mm))
    elements.append(
        Paragraph(
            "Derived from recorded Payment In, Payment Out and Expenses. "
            "Drafts and cancelled transactions are excluded.",
            _SMALL_STYLE,
        )
    )

    doc.build(elements)
    return buffer.getvalue()
