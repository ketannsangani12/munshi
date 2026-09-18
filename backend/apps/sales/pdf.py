"""
Real, printable invoice PDFs — built with ReportLab's Platypus layer
(``SimpleDocTemplate`` + ``Table``/``Paragraph``), not a browser screenshot.

Reads company profile fields (name, GSTIN, address, state — see
``apps.companies.models.Company``) so nothing about the issuing business is
hard-coded here; a blank field is simply omitted from the printout. See
docs/SALES_INVOICE_MODULE.md, "Future company settings" for what else this
should eventually read from (logo, footer, bank/UPI details, signature).

ReportLab's base fonts don't reliably render the ₹ glyph, so amounts use
"Rs." — the same convention many Indian invoice PDFs use for this exact
reason. The web UI continues to use ₹ directly (browsers handle it fine).
"""

from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .models import SalesInvoice
from .utils import amount_in_words

_STYLES = getSampleStyleSheet()
_TITLE_STYLE = ParagraphStyle(
    "InvoiceTitle", parent=_STYLES["Title"], fontSize=18, alignment=TA_RIGHT, spaceAfter=0
)
_COMPANY_NAME_STYLE = ParagraphStyle(
    "CompanyName", parent=_STYLES["Normal"], fontSize=14, fontName="Helvetica-Bold"
)
_SMALL_STYLE = ParagraphStyle("Small", parent=_STYLES["Normal"], fontSize=9, leading=12)
_SMALL_RIGHT_STYLE = ParagraphStyle("SmallRight", parent=_SMALL_STYLE, alignment=TA_RIGHT)
_LABEL_STYLE = ParagraphStyle("Label", parent=_SMALL_STYLE, textColor=colors.HexColor("#555555"))
_SECTION_STYLE = ParagraphStyle(
    "Section", parent=_STYLES["Normal"], fontSize=10, fontName="Helvetica-Bold", spaceBefore=10
)
_CENTER_STYLE = ParagraphStyle("Center", parent=_SMALL_STYLE, alignment=TA_CENTER)

_ACCENT_COLOR = colors.HexColor("#1e2a4a")
_ROW_BORDER = colors.HexColor("#dddddd")


def _fmt_money(value) -> str:
    return f"Rs. {value:,.2f}"


def _fmt_qty(value) -> str:
    normalized = value.normalize()
    return f"{normalized:f}" if normalized == normalized.to_integral() else str(value)


def render_invoice_pdf(invoice: SalesInvoice) -> bytes:
    """Render ``invoice`` to a PDF and return the raw bytes."""
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        topMargin=15 * mm,
        bottomMargin=15 * mm,
        leftMargin=15 * mm,
        rightMargin=15 * mm,
        title=f"Invoice {invoice.invoice_number}",
    )

    company = invoice.company
    party = invoice.party
    elements = []

    # --- Header: company (left) + "INVOICE" title/number (right) ---------
    company_lines = [Paragraph(company.name, _COMPANY_NAME_STYLE)]
    if company.address:
        company_lines.append(Paragraph(company.address.replace("\n", "<br/>"), _SMALL_STYLE))
    if company.state:
        company_lines.append(Paragraph(f"State: {company.state}", _SMALL_STYLE))
    if company.gstin:
        company_lines.append(Paragraph(f"GSTIN: {company.gstin}", _SMALL_STYLE))

    invoice_meta = [
        Paragraph("INVOICE", _TITLE_STYLE),
        Paragraph(f"<b>{invoice.invoice_number}</b>", _SMALL_RIGHT_STYLE),
        Paragraph(f"Invoice Date: {invoice.invoice_date:%d %b %Y}", _SMALL_RIGHT_STYLE),
        Paragraph(f"Due Date: {invoice.due_date:%d %b %Y}", _SMALL_RIGHT_STYLE),
    ]

    header_table = Table([[company_lines, invoice_meta]], colWidths=[100 * mm, 80 * mm])
    header_table.setStyle(
        TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("ALIGN", (1, 0), (1, 0), "RIGHT")])
    )
    elements.append(header_table)
    elements.append(Spacer(1, 8 * mm))

    # --- Bill to ------------------------------------------------------------
    bill_to = [Paragraph("Bill To", _LABEL_STYLE), Paragraph(f"<b>{party.name}</b>", _SMALL_STYLE)]
    if party.billing_address:
        bill_to.append(Paragraph(party.billing_address.replace("\n", "<br/>"), _SMALL_STYLE))
    if party.phone:
        bill_to.append(Paragraph(f"Phone: {party.phone}", _SMALL_STYLE))
    if party.gstin:
        bill_to.append(Paragraph(f"GSTIN: {party.gstin}", _SMALL_STYLE))

    tax_mode_label = invoice.get_tax_mode_display()
    bill_meta = [
        Paragraph("Tax Mode", _LABEL_STYLE),
        Paragraph(tax_mode_label, _SMALL_STYLE),
    ]
    bill_table = Table([[bill_to, bill_meta]], colWidths=[110 * mm, 70 * mm])
    bill_table.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))
    elements.append(bill_table)
    elements.append(Spacer(1, 6 * mm))

    # --- Line items -----------------------------------------------------
    header_row = ["#", "Item", "HSN/SAC", "Qty", "Rate", "Discount", "GST", "Amount"]
    rows = [header_row]
    for index, line in enumerate(invoice.items.all(), start=1):
        item_cell = line.item_name
        if line.item_code:
            item_cell += f"\n{line.item_code}"
        if line.description:
            item_cell += f"\n{line.description}"
        discount_cell = "-"
        if line.discount_amount:
            discount_cell = _fmt_money(line.discount_amount)
        rows.append(
            [
                str(index),
                Paragraph(item_cell.replace("\n", "<br/>"), _SMALL_STYLE),
                line.hsn_sac or "-",
                f"{_fmt_qty(line.quantity)} {line.unit}".strip(),
                _fmt_money(line.rate),
                discount_cell,
                f"{line.gst_rate:g}%",
                _fmt_money(line.amount),
            ]
        )

    items_table = Table(
        rows,
        colWidths=[8 * mm, 55 * mm, 20 * mm, 22 * mm, 22 * mm, 20 * mm, 14 * mm, 24 * mm],
        repeatRows=1,
    )
    items_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), _ACCENT_COLOR),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("ALIGN", (3, 0), (-1, -1), "RIGHT"),
                ("ALIGN", (0, 0), (0, -1), "CENTER"),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("GRID", (0, 0), (-1, -1), 0.5, _ROW_BORDER),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#fafafa")]),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    elements.append(items_table)
    elements.append(Spacer(1, 6 * mm))

    # --- Summary ----------------------------------------------------------
    summary_rows = [["Subtotal", _fmt_money(invoice.subtotal)]]
    if invoice.discount_amount:
        summary_rows.append(["Discount", f"- {_fmt_money(invoice.discount_amount)}"])
    summary_rows.append(["Taxable Amount", _fmt_money(invoice.taxable_amount)])
    if invoice.cgst_amount:
        summary_rows.append(["CGST", _fmt_money(invoice.cgst_amount)])
    if invoice.sgst_amount:
        summary_rows.append(["SGST", _fmt_money(invoice.sgst_amount)])
    if invoice.igst_amount:
        summary_rows.append(["IGST", _fmt_money(invoice.igst_amount)])
    summary_rows.append(["Grand Total", _fmt_money(invoice.grand_total)])

    summary_table = Table(summary_rows, colWidths=[35 * mm, 35 * mm])
    summary_table.setStyle(
        TableStyle(
            [
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("ALIGN", (1, 0), (1, -1), "RIGHT"),
                ("LINEABOVE", (0, -1), (-1, -1), 0.75, colors.black),
                ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
                ("TOPPADDING", (0, 0), (-1, -1), 2),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ]
        )
    )
    wrapper = Table([[None, summary_table]], colWidths=[110 * mm, 70 * mm])
    wrapper.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))
    elements.append(wrapper)
    elements.append(Spacer(1, 4 * mm))

    elements.append(
        Paragraph(f"<b>Amount in words:</b> {amount_in_words(invoice.grand_total)}", _SMALL_STYLE)
    )

    if invoice.notes:
        elements.append(Paragraph("Notes", _SECTION_STYLE))
        elements.append(Paragraph(invoice.notes.replace("\n", "<br/>"), _SMALL_STYLE))

    if invoice.terms_and_conditions:
        elements.append(Paragraph("Terms &amp; Conditions", _SECTION_STYLE))
        elements.append(
            Paragraph(invoice.terms_and_conditions.replace("\n", "<br/>"), _SMALL_STYLE)
        )

    elements.append(Spacer(1, 10 * mm))
    elements.append(Paragraph("This is a computer-generated invoice.", _CENTER_STYLE))

    doc.build(elements)
    return buffer.getvalue()
