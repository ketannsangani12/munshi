"""
Real, printable payment receipt PDFs (Payment In *and* Payment Out) —
built with ReportLab's Platypus layer (``SimpleDocTemplate`` +
``Table``/``Paragraph``), not a browser screenshot. Mirrors
``apps.sales.pdf`` closely (same page setup, fonts, accent color) so a
company's invoices and payment receipts look like they belong to the same
business. ``render_payment_out_receipt_pdf`` reuses every style constant
and ``_fmt_money`` defined below for ``render_payment_receipt_pdf`` —
same module, genuinely shared, not a second copy.

Reads company profile fields (name, GSTIN, address — see
``apps.companies.models.Company``) so nothing about the issuing business
is hard-coded here; a blank field is simply omitted from the printout.

Reuses ``apps.sales.utils.amount_in_words`` rather than a second,
independent implementation (§28 of docs/PAYMENT_IN_MODULE.md).
"""

from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from apps.sales.utils import amount_in_words

from .models import PaymentIn, PaymentOut

_STYLES = getSampleStyleSheet()
_TITLE_STYLE = ParagraphStyle(
    "ReceiptTitle", parent=_STYLES["Title"], fontSize=18, alignment=TA_RIGHT, spaceAfter=0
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


def render_payment_receipt_pdf(payment: PaymentIn) -> bytes:
    """Render ``payment`` to a receipt PDF and return the raw bytes."""
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        topMargin=15 * mm,
        bottomMargin=15 * mm,
        leftMargin=15 * mm,
        rightMargin=15 * mm,
        title=f"Payment Receipt {payment.payment_number}",
    )

    company = payment.company
    party = payment.party
    elements = []

    # --- Header: company (left) + "PAYMENT RECEIPT" title/number (right) --
    company_lines = [Paragraph(company.name, _COMPANY_NAME_STYLE)]
    if company.address:
        company_lines.append(Paragraph(company.address.replace("\n", "<br/>"), _SMALL_STYLE))
    if company.state:
        company_lines.append(Paragraph(f"State: {company.state}", _SMALL_STYLE))
    if company.gstin:
        company_lines.append(Paragraph(f"GSTIN: {company.gstin}", _SMALL_STYLE))

    receipt_meta = [
        Paragraph("PAYMENT RECEIPT", _TITLE_STYLE),
        Paragraph(f"<b>{payment.payment_number}</b>", _SMALL_RIGHT_STYLE),
        Paragraph(f"Payment Date: {payment.payment_date:%d %b %Y}", _SMALL_RIGHT_STYLE),
    ]

    header_table = Table([[company_lines, receipt_meta]], colWidths=[100 * mm, 80 * mm])
    header_table.setStyle(
        TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("ALIGN", (1, 0), (1, 0), "RIGHT")])
    )
    elements.append(header_table)
    elements.append(Spacer(1, 8 * mm))

    # --- Received from ------------------------------------------------------
    received_from = [
        Paragraph("Received From", _LABEL_STYLE),
        Paragraph(f"<b>{party.name}</b>", _SMALL_STYLE),
    ]
    if party.billing_address:
        received_from.append(Paragraph(party.billing_address.replace("\n", "<br/>"), _SMALL_STYLE))
    if party.phone:
        received_from.append(Paragraph(f"Phone: {party.phone}", _SMALL_STYLE))
    if party.gstin:
        received_from.append(Paragraph(f"GSTIN: {party.gstin}", _SMALL_STYLE))

    payment_meta = [
        Paragraph("Payment Mode", _LABEL_STYLE),
        Paragraph(payment.get_payment_mode_display(), _SMALL_STYLE),
    ]
    if payment.reference_number:
        payment_meta.append(Paragraph("Reference Number", _LABEL_STYLE))
        payment_meta.append(Paragraph(payment.reference_number, _SMALL_STYLE))

    bill_table = Table([[received_from, payment_meta]], colWidths=[110 * mm, 70 * mm])
    bill_table.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))
    elements.append(bill_table)
    elements.append(Spacer(1, 6 * mm))

    # --- Amount received -----------------------------------------------------
    amount_table = Table(
        [["Amount Received", _fmt_money(payment.amount)]], colWidths=[110 * mm, 70 * mm]
    )
    amount_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), _ACCENT_COLOR),
                ("TEXTCOLOR", (0, 0), (-1, -1), colors.white),
                ("FONTNAME", (0, 0), (-1, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 12),
                ("ALIGN", (1, 0), (1, 0), "RIGHT"),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                ("LEFTPADDING", (0, 0), (0, 0), 8),
                ("RIGHTPADDING", (1, 0), (1, 0), 8),
            ]
        )
    )
    elements.append(amount_table)
    elements.append(Spacer(1, 3 * mm))
    elements.append(
        Paragraph(f"<b>Amount in words:</b> {amount_in_words(payment.amount)}", _SMALL_STYLE)
    )
    elements.append(Spacer(1, 6 * mm))

    # --- Allocation -----------------------------------------------------
    allocations = list(payment.allocations.select_related("invoice").all())
    if allocations:
        elements.append(Paragraph("Applied To", _SECTION_STYLE))
        elements.append(Spacer(1, 2 * mm))
        header_row = ["Invoice No", "Invoice Date", "Invoice Total", "Allocated Amount"]
        rows = [header_row]
        for allocation in allocations:
            invoice = allocation.invoice
            rows.append(
                [
                    invoice.invoice_number,
                    f"{invoice.invoice_date:%d %b %Y}",
                    _fmt_money(invoice.grand_total),
                    _fmt_money(allocation.amount),
                ]
            )
        allocation_table = Table(rows, colWidths=[45 * mm, 40 * mm, 45 * mm, 50 * mm])
        allocation_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), _ACCENT_COLOR),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 9),
                    ("ALIGN", (2, 0), (-1, -1), "RIGHT"),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("GRID", (0, 0), (-1, -1), 0.5, _ROW_BORDER),
                    (
                        "ROWBACKGROUNDS",
                        (0, 1),
                        (-1, -1),
                        [colors.white, colors.HexColor("#fafafa")],
                    ),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        elements.append(allocation_table)
        elements.append(Spacer(1, 4 * mm))

    # --- Summary ----------------------------------------------------------
    summary_rows = [
        ["Total Received", _fmt_money(payment.amount)],
        ["Allocated", _fmt_money(payment.allocated_amount)],
        ["Unallocated (Advance)", _fmt_money(payment.unallocated_amount)],
    ]
    summary_table = Table(summary_rows, colWidths=[45 * mm, 35 * mm])
    summary_table.setStyle(
        TableStyle(
            [
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("ALIGN", (1, 0), (1, -1), "RIGHT"),
                ("TOPPADDING", (0, 0), (-1, -1), 2),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ]
        )
    )
    wrapper = Table([[None, summary_table]], colWidths=[100 * mm, 80 * mm])
    wrapper.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))
    elements.append(wrapper)

    if payment.notes:
        elements.append(Paragraph("Notes", _SECTION_STYLE))
        elements.append(Paragraph(payment.notes.replace("\n", "<br/>"), _SMALL_STYLE))

    elements.append(Spacer(1, 16 * mm))
    signature_table = Table(
        [[Paragraph("Authorised Signatory", _SMALL_STYLE)]], colWidths=[60 * mm]
    )
    signature_table.setStyle(
        TableStyle(
            [("LINEABOVE", (0, 0), (0, 0), 0.75, colors.black), ("TOPPADDING", (0, 0), (0, 0), 2)]
        )
    )
    elements.append(Table([[None, signature_table]], colWidths=[120 * mm, 60 * mm]))

    elements.append(Spacer(1, 6 * mm))
    elements.append(Paragraph("This is a computer-generated receipt.", _CENTER_STYLE))

    doc.build(elements)
    return buffer.getvalue()


def render_payment_out_receipt_pdf(payment: PaymentOut) -> bytes:
    """
    Render a Payment Out ``payment`` to a receipt PDF and return the raw
    bytes — the mirror image of ``render_payment_receipt_pdf`` above,
    reusing the same style constants/``_fmt_money`` (same module).
    """
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        topMargin=15 * mm,
        bottomMargin=15 * mm,
        leftMargin=15 * mm,
        rightMargin=15 * mm,
        title=f"Payment Receipt {payment.payment_number}",
    )

    company = payment.company
    party = payment.party
    elements = []

    # --- Header: company (left) + "PAYMENT OUT RECEIPT" title/number (right) --
    company_lines = [Paragraph(company.name, _COMPANY_NAME_STYLE)]
    if company.address:
        company_lines.append(Paragraph(company.address.replace("\n", "<br/>"), _SMALL_STYLE))
    if company.state:
        company_lines.append(Paragraph(f"State: {company.state}", _SMALL_STYLE))
    if company.gstin:
        company_lines.append(Paragraph(f"GSTIN: {company.gstin}", _SMALL_STYLE))

    receipt_meta = [
        Paragraph("PAYMENT OUT RECEIPT", _TITLE_STYLE),
        Paragraph(f"<b>{payment.payment_number}</b>", _SMALL_RIGHT_STYLE),
        Paragraph(f"Payment Date: {payment.payment_date:%d %b %Y}", _SMALL_RIGHT_STYLE),
    ]

    header_table = Table([[company_lines, receipt_meta]], colWidths=[100 * mm, 80 * mm])
    header_table.setStyle(
        TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("ALIGN", (1, 0), (1, 0), "RIGHT")])
    )
    elements.append(header_table)
    elements.append(Spacer(1, 8 * mm))

    # --- Paid to ------------------------------------------------------------
    paid_to = [
        Paragraph("Paid To", _LABEL_STYLE),
        Paragraph(f"<b>{party.name}</b>", _SMALL_STYLE),
    ]
    if party.billing_address:
        paid_to.append(Paragraph(party.billing_address.replace("\n", "<br/>"), _SMALL_STYLE))
    if party.phone:
        paid_to.append(Paragraph(f"Phone: {party.phone}", _SMALL_STYLE))
    if party.gstin:
        paid_to.append(Paragraph(f"GSTIN: {party.gstin}", _SMALL_STYLE))

    payment_meta = [
        Paragraph("Payment Mode", _LABEL_STYLE),
        Paragraph(payment.get_payment_mode_display(), _SMALL_STYLE),
    ]
    if payment.reference_number:
        payment_meta.append(Paragraph("Reference Number", _LABEL_STYLE))
        payment_meta.append(Paragraph(payment.reference_number, _SMALL_STYLE))

    bill_table = Table([[paid_to, payment_meta]], colWidths=[110 * mm, 70 * mm])
    bill_table.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))
    elements.append(bill_table)
    elements.append(Spacer(1, 6 * mm))

    # --- Amount paid ---------------------------------------------------------
    amount_table = Table(
        [["Amount Paid", _fmt_money(payment.amount)]], colWidths=[110 * mm, 70 * mm]
    )
    amount_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), _ACCENT_COLOR),
                ("TEXTCOLOR", (0, 0), (-1, -1), colors.white),
                ("FONTNAME", (0, 0), (-1, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 12),
                ("ALIGN", (1, 0), (1, 0), "RIGHT"),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                ("LEFTPADDING", (0, 0), (0, 0), 8),
                ("RIGHTPADDING", (1, 0), (1, 0), 8),
            ]
        )
    )
    elements.append(amount_table)
    elements.append(Spacer(1, 3 * mm))
    elements.append(
        Paragraph(f"<b>Amount in words:</b> {amount_in_words(payment.amount)}", _SMALL_STYLE)
    )
    elements.append(Spacer(1, 6 * mm))

    # --- Allocation -----------------------------------------------------
    allocations = list(payment.allocations.select_related("purchase_bill").all())
    if allocations:
        elements.append(Paragraph("Applied To", _SECTION_STYLE))
        elements.append(Spacer(1, 2 * mm))
        header_row = ["Bill No", "Bill Date", "Bill Total", "Allocated Amount"]
        rows = [header_row]
        for allocation in allocations:
            bill = allocation.purchase_bill
            rows.append(
                [
                    bill.bill_number,
                    f"{bill.bill_date:%d %b %Y}",
                    _fmt_money(bill.total_amount),
                    _fmt_money(allocation.amount),
                ]
            )
        allocation_table = Table(rows, colWidths=[45 * mm, 40 * mm, 45 * mm, 50 * mm])
        allocation_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), _ACCENT_COLOR),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 9),
                    ("ALIGN", (2, 0), (-1, -1), "RIGHT"),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("GRID", (0, 0), (-1, -1), 0.5, _ROW_BORDER),
                    (
                        "ROWBACKGROUNDS",
                        (0, 1),
                        (-1, -1),
                        [colors.white, colors.HexColor("#fafafa")],
                    ),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        elements.append(allocation_table)
        elements.append(Spacer(1, 4 * mm))

    # --- Summary ----------------------------------------------------------
    summary_rows = [
        ["Total Paid", _fmt_money(payment.amount)],
        ["Allocated", _fmt_money(payment.allocated_amount)],
        ["Unallocated (Advance)", _fmt_money(payment.unallocated_amount)],
    ]
    summary_table = Table(summary_rows, colWidths=[45 * mm, 35 * mm])
    summary_table.setStyle(
        TableStyle(
            [
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("ALIGN", (1, 0), (1, -1), "RIGHT"),
                ("TOPPADDING", (0, 0), (-1, -1), 2),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ]
        )
    )
    wrapper = Table([[None, summary_table]], colWidths=[100 * mm, 80 * mm])
    wrapper.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))
    elements.append(wrapper)

    if payment.notes:
        elements.append(Paragraph("Notes", _SECTION_STYLE))
        elements.append(Paragraph(payment.notes.replace("\n", "<br/>"), _SMALL_STYLE))

    elements.append(Spacer(1, 16 * mm))
    signature_table = Table(
        [[Paragraph("Authorised Signatory", _SMALL_STYLE)]], colWidths=[60 * mm]
    )
    signature_table.setStyle(
        TableStyle(
            [("LINEABOVE", (0, 0), (0, 0), 0.75, colors.black), ("TOPPADDING", (0, 0), (0, 0), 2)]
        )
    )
    elements.append(Table([[None, signature_table]], colWidths=[120 * mm, 60 * mm]))

    elements.append(Spacer(1, 6 * mm))
    elements.append(Paragraph("This is a computer-generated receipt.", _CENTER_STYLE))

    doc.build(elements)
    return buffer.getvalue()
