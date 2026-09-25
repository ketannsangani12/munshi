"""
Real, printable Expense PDFs — reuses the exact ReportLab infrastructure
and visual branding already built for Sales Invoices/Purchase Bills
(``apps.sales.pdf``): the same style constants and money formatter,
imported directly rather than redefined, so every document type in this
application looks visually consistent (see docs/EXPENSE_MODULE.md).

Structurally simpler than the Purchase Bill PDF — an Expense has no line
items, just a single amount/GST breakdown.
"""

from io import BytesIO

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from apps.sales.pdf import (
    _BORDER_COLOR,
    _CENTER_STYLE,
    _COMPANY_NAME_STYLE,
    _HEADER_BG,
    _PAGE_WIDTH_MM,
    _PANEL_HEADER_RIGHT_STYLE,
    _PANEL_HEADER_STYLE,
    _SIGNATURE_STYLE,
    _SMALL_CENTER,
    _SMALL_RIGHT_STYLE,
    _SMALL_STYLE,
    _TOTAL_ROW_BG,
    _fmt_money,
    _fmt_rate,
)

from .models import Expense


def render_expense_pdf(expense: Expense) -> bytes:
    """Render ``expense`` to a PDF and return the raw bytes."""
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        topMargin=12 * mm,
        bottomMargin=12 * mm,
        leftMargin=15 * mm,
        rightMargin=15 * mm,
        title=f"Expense {expense.expense_number}",
    )

    company = expense.company
    party = expense.party
    elements = []

    # --- Letterhead: our own company details, centered ---------------------
    elements.append(Paragraph(company.name.upper(), _COMPANY_NAME_STYLE))
    if company.address:
        elements.append(Paragraph(company.address.replace("\n", ", "), _SMALL_CENTER))
    if company.phone:
        elements.append(Paragraph(f"Phone no.: {company.phone}", _SMALL_CENTER))
    gstin_state_bits = []
    if company.gstin:
        gstin_state_bits.append(f"GSTIN: {company.gstin}")
    if company.state:
        gstin_state_bits.append(f"State: {company.state}")
    if gstin_state_bits:
        elements.append(Paragraph(", ".join(gstin_state_bits), _SMALL_CENTER))
    elements.append(Spacer(1, 3 * mm))
    elements.append(HRFlowable(width="100%", thickness=0.75, color=_BORDER_COLOR))
    elements.append(Spacer(1, 3 * mm))
    elements.append(Paragraph("EXPENSE", _PANEL_HEADER_STYLE))
    elements.append(Spacer(1, 2 * mm))

    # --- Category/Party / Expense Details boxed panel -----------------------
    left_lines = [f"<b>{expense.category.name}</b>"]
    if party:
        left_lines.append(f"Paid To: {party.name}")
        if party.gstin:
            left_lines.append(f"GSTIN: {party.gstin}")
    if expense.description:
        left_lines.append(expense.description.replace("\n", "<br/>"))

    detail_lines = [
        f"Expense No. : {expense.expense_number}",
        f"Expense Date : {expense.expense_date:%d-%m-%Y}",
        f"Payment Mode : {expense.get_payment_mode_display()}",
    ]
    if expense.reference_number:
        detail_lines.append(f"Reference No. : {expense.reference_number}")

    expense_table = Table(
        [
            [
                Paragraph("Category / Details", _PANEL_HEADER_STYLE),
                Paragraph("Expense Details", _PANEL_HEADER_RIGHT_STYLE),
            ],
            [
                Paragraph("<br/>".join(left_lines), _SMALL_STYLE),
                Paragraph("<br/>".join(detail_lines), _SMALL_RIGHT_STYLE),
            ],
        ],
        colWidths=[_PAGE_WIDTH_MM / 2 * mm, _PAGE_WIDTH_MM / 2 * mm],
    )
    expense_table.setStyle(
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
    elements.append(expense_table)
    elements.append(Spacer(1, 5 * mm))

    # --- Amount breakdown -----------------------------------------------
    amount_rows = [["Taxable Amount", _fmt_money(expense.taxable_amount)]]
    if expense.gst_applicable:
        if expense.tax_mode == Expense.TaxMode.INTRA_STATE:
            amount_rows.append(
                [f"CGST ({_fmt_rate(expense.gst_rate / 2)}%)", _fmt_money(expense.cgst_amount)]
            )
            amount_rows.append(
                [f"SGST ({_fmt_rate(expense.gst_rate / 2)}%)", _fmt_money(expense.sgst_amount)]
            )
        elif expense.tax_mode == Expense.TaxMode.INTER_STATE:
            amount_rows.append(
                [f"IGST ({_fmt_rate(expense.gst_rate)}%)", _fmt_money(expense.igst_amount)]
            )
    amount_rows.append(["Total", _fmt_money(expense.total_amount)])

    amounts_table = Table(amount_rows, colWidths=[50 * mm, 40 * mm])
    total_row_index = len(amount_rows) - 1
    amounts_table.setStyle(
        TableStyle(
            [
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("ALIGN", (1, 0), (1, -1), "RIGHT"),
                ("LINEABOVE", (0, total_row_index), (-1, total_row_index), 0.75, _BORDER_COLOR),
                ("FONTNAME", (0, total_row_index), (-1, total_row_index), "Helvetica-Bold"),
                ("BACKGROUND", (0, total_row_index), (-1, total_row_index), _TOTAL_ROW_BG),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    wrapper = Table([[None, amounts_table]], colWidths=[(_PAGE_WIDTH_MM - 90) * mm, 90 * mm])
    wrapper.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))
    elements.append(wrapper)
    elements.append(Spacer(1, 5 * mm))

    if expense.notes:
        elements.append(
            Paragraph(f"<b>Notes:</b> {expense.notes.replace(chr(10), '<br/>')}", _SMALL_STYLE)
        )
        elements.append(Spacer(1, 2 * mm))

    # --- Signature -----------------------------------------------------------
    elements.append(Spacer(1, 10 * mm))
    elements.append(Paragraph(f"For : {company.name}", _SIGNATURE_STYLE))
    elements.append(Spacer(1, 14 * mm))
    elements.append(Paragraph("Authorized Signature", _SIGNATURE_STYLE))

    elements.append(Spacer(1, 6 * mm))
    elements.append(Paragraph("This is a computer-generated expense record.", _CENTER_STYLE))

    doc.build(elements)
    return buffer.getvalue()
