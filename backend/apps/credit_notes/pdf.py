"""
Real, printable Credit Note PDFs — reuses the exact ReportLab
infrastructure and visual branding already built for Sales Invoices
(``apps.sales.pdf``): the same money/quantity/rate formatters and the same
panel/table style constants, imported directly rather than redefined, so
every document type in this application looks visually consistent (see
docs/CREDIT_NOTE_MODULE.md). Structurally mirrors
``apps.purchases.pdf.render_purchase_bill_pdf`` almost exactly, adapted to
Credit Note's own field names ("Customer"/"Credit Note Details" panel
instead of "Supplier"/"Bill Details", Adjusted/Remaining instead of
Paid/Balance, plus a Reference Invoice/Reason line).
"""

from decimal import Decimal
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
    _fmt_qty,
    _fmt_rate,
)
from apps.sales.services import _compute_line_tax, round_money
from apps.sales.utils import amount_in_words

from .models import CreditNote

_REASON_LABELS = dict(CreditNote.Reason.choices)


def _tax_breakup_rows(credit_note: CreditNote) -> list[dict]:
    """
    One row per distinct GST rate actually used on this credit note's
    lines, each carrying its share of the credit-note-level discount —
    identical proration to ``apps.purchases.pdf._tax_breakup_rows``, just
    reading Credit Note's own field names.
    """
    if credit_note.tax_mode == CreditNote.TaxMode.NO_TAX:
        return []

    groups: dict[Decimal, Decimal] = {}
    for line in credit_note.items.all():
        groups[line.gst_rate] = groups.get(line.gst_rate, Decimal("0")) + line.taxable_amount

    subtotal = credit_note.subtotal or Decimal("0")
    discount = credit_note.invoice_discount or Decimal("0")

    rows = []
    for rate in sorted(groups):
        group_taxable = groups[rate]
        share = (
            round_money(discount * group_taxable / subtotal) if subtotal > 0 else Decimal("0.00")
        )
        effective_taxable = round_money(group_taxable - share)
        cgst, sgst, igst = _compute_line_tax(
            taxable_amount=effective_taxable, gst_rate=rate, tax_mode=credit_note.tax_mode
        )
        rows.append(
            {"rate": rate, "taxable": effective_taxable, "cgst": cgst, "sgst": sgst, "igst": igst}
        )
    return rows


def render_credit_note_pdf(credit_note: CreditNote) -> bytes:
    """Render ``credit_note`` to a PDF and return the raw bytes."""
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        topMargin=12 * mm,
        bottomMargin=12 * mm,
        leftMargin=15 * mm,
        rightMargin=15 * mm,
        title=f"Credit Note {credit_note.credit_note_number}",
    )

    company = credit_note.company
    party = credit_note.party
    invoice = credit_note.sales_invoice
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
    elements.append(Paragraph("CREDIT NOTE", _PANEL_HEADER_STYLE))
    elements.append(Spacer(1, 2 * mm))

    # --- Customer / Credit Note Details boxed panel -------------------------
    customer_lines = [f"<b>{party.name}</b>"]
    if party.billing_address:
        customer_lines.append(party.billing_address.replace("\n", "<br/>"))
    if party.gstin:
        customer_lines.append(f"GSTIN : {party.gstin}")

    detail_lines = [
        f"Credit Note No. : {credit_note.credit_note_number}",
        f"Credit Note Date : {credit_note.credit_note_date:%d-%m-%Y}",
        f"Against Invoice : {invoice.invoice_number} ({invoice.invoice_date:%d-%m-%Y})",
        f"Reason : {_REASON_LABELS.get(credit_note.reason, credit_note.reason)}",
    ]

    header_table = Table(
        [
            [
                Paragraph("Customer", _PANEL_HEADER_STYLE),
                Paragraph("Credit Note Details", _PANEL_HEADER_RIGHT_STYLE),
            ],
            [
                Paragraph("<br/>".join(customer_lines), _SMALL_STYLE),
                Paragraph("<br/>".join(detail_lines), _SMALL_RIGHT_STYLE),
            ],
        ],
        colWidths=[_PAGE_WIDTH_MM / 2 * mm, _PAGE_WIDTH_MM / 2 * mm],
    )
    header_table.setStyle(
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
    elements.append(header_table)
    elements.append(Spacer(1, 4 * mm))

    # --- Line items ---------------------------------------------------------
    header_row = ["#", "Item name", "Quantity", "Price/ Unit", "Amount"]
    rows = [header_row]
    total_qty = Decimal("0")
    total_amount = Decimal("0")
    for index, line in enumerate(credit_note.items.all(), start=1):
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
    amount_rows = [["Sub Total", _fmt_money(credit_note.subtotal)]]
    if credit_note.invoice_discount:
        discount_label = (
            f"Discount ({_fmt_rate(credit_note.discount_value)}%)"
            if credit_note.discount_type == CreditNote.DiscountType.PERCENTAGE
            else "Discount"
        )
        amount_rows.append([discount_label, f"- {_fmt_money(credit_note.invoice_discount)}"])
    if credit_note.tax_mode != CreditNote.TaxMode.NO_TAX:
        blended_rate = (
            round_money(credit_note.tax_amount / credit_note.taxable_amount * 100)
            if credit_note.taxable_amount
            else Decimal("0.00")
        )
        amount_rows.append(
            [f"Tax ({_fmt_rate(blended_rate)}%)", _fmt_money(credit_note.tax_amount)]
        )
    if credit_note.round_off:
        amount_rows.append(
            [
                "Round off",
                f"{'- ' if credit_note.round_off < 0 else ''}{_fmt_money(abs(credit_note.round_off))}",
            ]
        )
    amount_rows.append(["Total", _fmt_money(credit_note.total_amount)])
    amount_rows.append(["Adjusted", _fmt_money(credit_note.adjusted_amount)])
    amount_rows.append(["Remaining Credit", _fmt_money(credit_note.remaining_amount)])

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
                Paragraph("Credit Amount In Words", _PANEL_HEADER_STYLE),
                Paragraph("Amounts", _PANEL_HEADER_STYLE),
            ],
            [
                Paragraph(amount_in_words(credit_note.total_amount), _SMALL_STYLE),
                amounts_inner_table,
            ],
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
    breakup_rows = _tax_breakup_rows(credit_note)
    if breakup_rows:
        tax_table_rows = [["Tax type", "Taxable amount", "Rate", "Tax amount"]]
        for row in breakup_rows:
            if credit_note.tax_mode == CreditNote.TaxMode.INTRA_STATE:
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

    if credit_note.description:
        elements.append(
            Paragraph(
                f"<b>Description:</b> {credit_note.description.replace(chr(10), '<br/>')}",
                _SMALL_STYLE,
            )
        )
        elements.append(Spacer(1, 2 * mm))

    if credit_note.notes:
        elements.append(
            Paragraph(f"<b>Notes:</b> {credit_note.notes.replace(chr(10), '<br/>')}", _SMALL_STYLE)
        )
        elements.append(Spacer(1, 2 * mm))

    if credit_note.terms_and_conditions:
        elements.append(
            Paragraph(
                f"<b>Terms &amp; Conditions:</b> "
                f"{credit_note.terms_and_conditions.replace(chr(10), '<br/>')}",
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
    elements.append(Paragraph("This is a computer-generated credit note.", _CENTER_STYLE))

    doc.build(elements)
    return buffer.getvalue()
