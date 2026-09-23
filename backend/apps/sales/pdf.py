"""
Real, printable invoice PDFs — built with ReportLab's Platypus layer
(``SimpleDocTemplate`` + ``Table``/``Paragraph``), not a browser screenshot.

Layout matches the light, boxed-panel style common to Indian retail billing
software (centered letterhead; boxed "Bill To"/"Invoice Details" panels;
a plain item table; a boxed "Amount in words"/"Amounts" panel; a rate-wise
GST breakup table; a signature block) rather than the previous dark-accent
header style.

Reads company profile fields (name, phone, address, GSTIN, state — see
``apps.companies.models.Company``) so nothing about the issuing business is
hard-coded here; a blank field is simply omitted from the printout.

The printed "Total" is rounded to the nearest whole rupee (with the
difference shown as "Round off"), matching standard Indian invoicing
practice — this is a **display-only** rounding done here in the PDF; it
never changes the authoritative ``SalesInvoice.grand_total``/
``paid_amount``/``balance_amount`` used everywhere else (payment
allocation, status calculation, ...), which all stay at full precision.

ReportLab's base fonts don't reliably render the ₹ glyph, so amounts use
"Rs." — the same convention many Indian invoice PDFs use for this exact
reason. The web UI continues to use ₹ directly (browsers handle it fine).
"""

from decimal import ROUND_HALF_UP, Decimal
from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .models import SalesInvoice
from .services import _compute_line_tax, round_money
from .utils import amount_in_words

_STYLES = getSampleStyleSheet()
_COMPANY_NAME_STYLE = ParagraphStyle(
    "CompanyName",
    parent=_STYLES["Title"],
    fontSize=17,
    leading=20,
    alignment=TA_CENTER,
    spaceAfter=2,
)
_SMALL_CENTER = ParagraphStyle(
    "SmallCenter", parent=_STYLES["Normal"], fontSize=9, leading=12, alignment=TA_CENTER
)
_SMALL_STYLE = ParagraphStyle("Small", parent=_STYLES["Normal"], fontSize=9, leading=13)
_SMALL_RIGHT_STYLE = ParagraphStyle("SmallRight", parent=_SMALL_STYLE, alignment=TA_RIGHT)
_PANEL_HEADER_STYLE = ParagraphStyle(
    "PanelHeader", parent=_STYLES["Normal"], fontSize=9.5, fontName="Helvetica-Bold"
)
_PANEL_HEADER_RIGHT_STYLE = ParagraphStyle(
    "PanelHeaderRight", parent=_PANEL_HEADER_STYLE, alignment=TA_RIGHT
)
_CENTER_STYLE = ParagraphStyle("Center", parent=_SMALL_STYLE, alignment=TA_CENTER)
_SIGNATURE_STYLE = ParagraphStyle(
    "Signature",
    parent=_STYLES["Normal"],
    fontSize=9.5,
    fontName="Helvetica-Bold",
    alignment=TA_RIGHT,
)

_HEADER_BG = colors.HexColor("#ececec")
_BORDER_COLOR = colors.HexColor("#333333")
_TOTAL_ROW_BG = colors.HexColor("#f7f7f7")

_PAGE_WIDTH_MM = 180  # A4 (210mm) minus 15mm margins on each side.


def _fmt_money(value) -> str:
    return f"Rs. {value:,.2f}"


def _fmt_qty(value: Decimal) -> str:
    normalized = value.normalize()
    return f"{normalized:f}" if normalized == normalized.to_integral() else str(value)


def _fmt_rate(value: Decimal) -> str:
    """ "5.00" -> "5", "2.50" -> "2.5" — GST/discount rates print without noisy trailing zeros."""
    normalized = Decimal(value).normalize()
    text = f"{normalized:f}"
    return text if "." in text and not text.endswith(".0") else text.split(".")[0]


def _tax_breakup_rows(invoice: SalesInvoice) -> list[dict]:
    """
    One row per distinct GST rate actually used on this invoice's lines,
    each carrying its share of the invoice-level discount (identical
    proration to ``calculate_invoice_totals``, just grouped by rate
    instead of per line) so the rows sum back to the invoice's own
    ``tax_amount``/``taxable_amount`` — never a second, disagreeing set of
    numbers next to the ones already shown in the Amounts panel.
    """
    if invoice.tax_mode == SalesInvoice.TaxMode.NO_TAX:
        return []

    groups: dict[Decimal, Decimal] = {}
    for line in invoice.items.all():
        groups[line.gst_rate] = groups.get(line.gst_rate, Decimal("0")) + line.taxable_amount

    subtotal = invoice.subtotal or Decimal("0")
    discount = invoice.discount_amount or Decimal("0")

    rows = []
    for rate in sorted(groups):
        group_taxable = groups[rate]
        share = (
            round_money(discount * group_taxable / subtotal) if subtotal > 0 else Decimal("0.00")
        )
        effective_taxable = round_money(group_taxable - share)
        cgst, sgst, igst = _compute_line_tax(
            taxable_amount=effective_taxable, gst_rate=rate, tax_mode=invoice.tax_mode
        )
        rows.append(
            {"rate": rate, "taxable": effective_taxable, "cgst": cgst, "sgst": sgst, "igst": igst}
        )
    return rows


def render_invoice_pdf(invoice: SalesInvoice) -> bytes:
    """Render ``invoice`` to a PDF and return the raw bytes."""
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        topMargin=12 * mm,
        bottomMargin=12 * mm,
        leftMargin=15 * mm,
        rightMargin=15 * mm,
        title=f"Invoice {invoice.invoice_number}",
    )

    company = invoice.company
    party = invoice.party
    elements = []

    # --- Letterhead: company details, centered ---------------------------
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

    # --- Bill To / Invoice Details boxed panel ----------------------------
    bill_lines = [f"<b>{party.name}</b>"]
    if party.billing_address:
        bill_lines.append(party.billing_address.replace("\n", "<br/>"))
    locality = ", ".join(filter(None, [party.billing_city, party.billing_state]))
    if locality:
        bill_lines.append(locality)
    if party.gstin:
        bill_lines.append(f"GSTIN : {party.gstin}")
    if party.billing_state:
        bill_lines.append(f"State: {party.billing_state}")

    detail_lines = [
        f"Invoice No. : {invoice.invoice_number}",
        f"Date : {invoice.invoice_date:%d-%m-%Y}",
    ]
    if party.billing_state:
        detail_lines.append(f"Place of supply: {party.billing_state}")
    detail_lines.append(f"Due Date : {invoice.due_date:%d-%m-%Y}")

    bill_table = Table(
        [
            [
                Paragraph("Bill To", _PANEL_HEADER_STYLE),
                Paragraph("Invoice Details", _PANEL_HEADER_RIGHT_STYLE),
            ],
            [
                Paragraph("<br/>".join(bill_lines), _SMALL_STYLE),
                Paragraph("<br/>".join(detail_lines), _SMALL_RIGHT_STYLE),
            ],
        ],
        colWidths=[_PAGE_WIDTH_MM / 2 * mm, _PAGE_WIDTH_MM / 2 * mm],
    )
    bill_table.setStyle(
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
    elements.append(bill_table)
    elements.append(Spacer(1, 4 * mm))

    # --- Line items ---------------------------------------------------------
    header_row = ["#", "Item name", "Quantity", "Price/ Unit", "Amount"]
    rows = [header_row]
    total_qty = Decimal("0")
    total_amount = Decimal("0")
    for index, line in enumerate(invoice.items.all(), start=1):
        rows.append(
            [
                str(index),
                Paragraph(line.item_name, _SMALL_STYLE),
                _fmt_qty(line.quantity),
                _fmt_money(line.rate),
                _fmt_money(line.taxable_amount),
            ]
        )
        total_qty += line.quantity
        total_amount += line.taxable_amount
    rows.append(["", "Total", _fmt_qty(total_qty), "", _fmt_money(total_amount)])

    items_table = Table(
        rows,
        colWidths=[10 * mm, 78 * mm, 28 * mm, 32 * mm, 32 * mm],
        repeatRows=1,
    )
    last_row = len(rows) - 1
    items_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), _HEADER_BG),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("ALIGN", (2, 0), (-1, -1), "RIGHT"),
                ("ALIGN", (0, 0), (0, -1), "CENTER"),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("BOX", (0, 0), (-1, -1), 0.75, _BORDER_COLOR),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, _BORDER_COLOR),
                ("BACKGROUND", (0, last_row), (-1, last_row), _TOTAL_ROW_BG),
                ("FONTNAME", (0, last_row), (-1, last_row), "Helvetica-Bold"),
                ("SPAN", (0, last_row), (1, last_row)),
                ("ALIGN", (1, last_row), (1, last_row), "LEFT"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    elements.append(items_table)
    elements.append(Spacer(1, 4 * mm))

    # --- Amount in words / Amounts boxed panel -----------------------------
    grand_total = invoice.grand_total
    display_total = grand_total.quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    round_off = display_total - grand_total
    balance_display = display_total - invoice.paid_amount
    if balance_display < 0:
        balance_display = Decimal("0")

    amount_rows = [["Sub Total", _fmt_money(invoice.subtotal)]]
    if invoice.discount_amount:
        discount_label = (
            f"Discount ({_fmt_rate(invoice.discount_value)}%)"
            if invoice.discount_type == SalesInvoice.DiscountType.PERCENTAGE
            else "Discount"
        )
        amount_rows.append([discount_label, f"- {_fmt_money(invoice.discount_amount)}"])
    if invoice.tax_mode != SalesInvoice.TaxMode.NO_TAX:
        blended_rate = (
            round_money(invoice.tax_amount / invoice.taxable_amount * 100)
            if invoice.taxable_amount
            else Decimal("0.00")
        )
        amount_rows.append([f"Tax ({_fmt_rate(blended_rate)}%)", _fmt_money(invoice.tax_amount)])
    amount_rows.append(
        ["Round off", f"{'- ' if round_off < 0 else ''}{_fmt_money(abs(round_off))}"]
    )
    amount_rows.append(["Total", _fmt_money(display_total)])
    amount_rows.append(["Received", _fmt_money(invoice.paid_amount)])
    amount_rows.append(["Balance", _fmt_money(balance_display)])

    amounts_inner_table = Table(amount_rows, colWidths=[38 * mm, 40 * mm])
    total_row_index = len(amount_rows) - 3
    amounts_inner_table.setStyle(
        TableStyle(
            [
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("ALIGN", (1, 0), (1, -1), "RIGHT"),
                ("LINEABOVE", (0, total_row_index), (-1, total_row_index), 0.75, _BORDER_COLOR),
                ("FONTNAME", (0, total_row_index), (-1, total_row_index), "Helvetica-Bold"),
                ("TOPPADDING", (0, 0), (-1, -1), 2),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ]
        )
    )

    words_and_amounts_table = Table(
        [
            [
                Paragraph("Invoice Amount In Words", _PANEL_HEADER_STYLE),
                Paragraph("Amounts", _PANEL_HEADER_STYLE),
            ],
            [Paragraph(amount_in_words(display_total), _SMALL_STYLE), amounts_inner_table],
        ],
        colWidths=[(_PAGE_WIDTH_MM - 90) * mm, 90 * mm],
    )
    words_and_amounts_table.setStyle(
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
    elements.append(words_and_amounts_table)
    elements.append(Spacer(1, 5 * mm))

    # --- Rate-wise GST breakup ----------------------------------------------
    breakup_rows = _tax_breakup_rows(invoice)
    if breakup_rows:
        tax_table_rows = [["Tax type", "Taxable amount", "Rate", "Tax amount"]]
        for row in breakup_rows:
            if invoice.tax_mode == SalesInvoice.TaxMode.INTRA_STATE:
                half_rate = row["rate"] / 2
                tax_table_rows.append(
                    [
                        "SGST",
                        _fmt_money(row["taxable"]),
                        f"{_fmt_rate(half_rate)}%",
                        _fmt_money(row["sgst"]),
                    ]
                )
                tax_table_rows.append(
                    [
                        "CGST",
                        _fmt_money(row["taxable"]),
                        f"{_fmt_rate(half_rate)}%",
                        _fmt_money(row["cgst"]),
                    ]
                )
            else:
                tax_table_rows.append(
                    [
                        "IGST",
                        _fmt_money(row["taxable"]),
                        f"{_fmt_rate(row['rate'])}%",
                        _fmt_money(row["igst"]),
                    ]
                )

        tax_breakup_table = Table(tax_table_rows, colWidths=[25 * mm, 40 * mm, 20 * mm, 35 * mm])
        tax_breakup_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), _HEADER_BG),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 9),
                    ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
                    ("BOX", (0, 0), (-1, -1), 0.75, _BORDER_COLOR),
                    ("INNERGRID", (0, 0), (-1, -1), 0.5, _BORDER_COLOR),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        elements.append(tax_breakup_table)
        elements.append(Spacer(1, 4 * mm))

    if invoice.notes:
        elements.append(
            Paragraph(f"<b>Notes:</b> {invoice.notes.replace(chr(10), '<br/>')}", _SMALL_STYLE)
        )
        elements.append(Spacer(1, 2 * mm))

    if invoice.terms_and_conditions:
        elements.append(
            Paragraph(
                f"<b>Terms &amp; Conditions:</b> {invoice.terms_and_conditions.replace(chr(10), '<br/>')}",
                _SMALL_STYLE,
            )
        )
        elements.append(Spacer(1, 2 * mm))

    # --- Signature -----------------------------------------------------------
    elements.append(Spacer(1, 10 * mm))
    elements.append(Paragraph(f"For : {company.name}", _SIGNATURE_STYLE))
    elements.append(Spacer(1, 14 * mm))
    elements.append(Paragraph("Authorized Signature", _SIGNATURE_STYLE))

    elements.append(Spacer(1, 6 * mm))
    elements.append(Paragraph("This is a computer-generated invoice.", _CENTER_STYLE))

    doc.build(elements)
    return buffer.getvalue()
