"""Sales Report, Purchase Report and GST / Tax Summary (spec §9–15, §49–52, §87–88, §98)."""

from datetime import date, timedelta

from django.db.models import Sum
from django.utils import timezone

from apps.purchases import services as purchase_services
from apps.sales import services as sales_services
from apps.sales.models import SalesInvoice

from .base import APRIL, D, ReportTestCase

MAY = date(2026, 5, 1)


class SalesReportTests(ReportTestCase):
    def test_totals_match_stored_invoices_and_exclude_draft_and_cancelled(self) -> None:
        self._invoice("10000")
        self._invoice(
            lines=[self._line("1000", unit_key="unit", gst_rate="18")],
            tax_mode=SalesInvoice.TaxMode.INTRA_STATE,
        )
        self._invoice("99999", finalize=False)
        sales_services.cancel_invoice(self._invoice("55555"))

        data = self.report("sales")
        summary = data["summary"]
        self.assertEqual(data["count"], 2)
        self.assertEqual(summary["document_count"], 2)
        self.assertEqual(summary["taxable_amount"], "11000.00")
        self.assertEqual(summary["cgst_amount"], "90.00")
        self.assertEqual(summary["sgst_amount"], "90.00")
        self.assertEqual(summary["tax_amount"], "180.00")
        self.assertEqual(summary["gross_total"], "11180.00")
        stored = SalesInvoice.objects.exclude(status__in=["DRAFT", "CANCELLED"]).aggregate(
            total=Sum("grand_total")
        )["total"]
        self.assertEqual(D(summary["gross_total"]), stored)

    def test_date_range_uses_invoice_date(self) -> None:
        self._invoice("1000", on=APRIL - timedelta(days=1))
        self._invoice("2000", on=APRIL)
        self._invoice("4000", on=MAY)
        data = self.report("sales", from_date="2026-04-01", to_date="2026-04-30")
        self.assertEqual(data["summary"]["gross_total"], "2000.00")
        self.assertEqual([row["total"] for row in data["results"]], ["2000.00"])

    def test_customer_item_and_search_filters(self) -> None:
        other = self.customer.__class__.objects.create(
            company=self.company, name="Priya Sarees", party_type="CUSTOMER"
        )
        saree = self._item("Silk Saree")
        self._invoice("1000")
        self._invoice(party=other, lines=[self._line("3000", unit_key="unit", item=saree)])

        by_party = self.report("sales", party=other.id)
        self.assertEqual(by_party["summary"]["gross_total"], "3000.00")
        by_item = self.report("sales", item=saree.id)
        self.assertEqual([row["party_name"] for row in by_item["results"]], ["Priya Sarees"])
        by_item_name = self.report("sales", search="silk")
        self.assertEqual(by_item_name["count"], 1)
        by_number = self.report("sales", search="INV-0001")
        self.assertEqual(by_number["results"][0]["number"], "INV-0001")

    def test_status_filter_includes_computed_overdue(self) -> None:
        today = timezone.localdate()
        self._invoice("1000", on=today - timedelta(days=40), due=today - timedelta(days=10))
        self._invoice("2000", on=today, due=today + timedelta(days=30))
        overdue = self.report("sales", status="OVERDUE")
        self.assertEqual([row["total"] for row in overdue["results"]], ["1000.00"])
        self.assertEqual(overdue["results"][0]["status_label"], "Overdue")
        unpaid = self.report("sales", status="UNPAID")
        self.assertEqual([row["total"] for row in unpaid["results"]], ["2000.00"])

    def test_credit_notes_shown_separately_and_never_alter_invoice_totals(self) -> None:
        invoice = self._invoice("10000")
        self._credit_note(invoice, "2500")
        summary = self.report("sales")["summary"]
        self.assertEqual(summary["gross_total"], "10000.00")
        self.assertEqual(summary["note_count"], 1)
        self.assertEqual(summary["note_total"], "2500.00")
        self.assertEqual(summary["net_total"], "7500.00")
        invoice.refresh_from_db()
        self.assertEqual(invoice.grand_total, D("10000.00"))

    def test_summary_covers_every_page(self) -> None:
        for amount in ("1000", "2000", "3000"):
            self._invoice(amount)
        first = self.report("sales", page_size=2)
        second = self.report("sales", page_size=2, page=2)
        self.assertEqual(len(first["results"]), 2)
        self.assertEqual(len(second["results"]), 1)
        self.assertEqual(first["summary"], second["summary"])
        self.assertEqual(second["summary"]["gross_total"], "6000.00")

    def test_rows_carry_drill_down_ids(self) -> None:
        invoice = self._invoice("1000")
        row = self.report("sales")["results"][0]
        self.assertEqual(row["id"], invoice.id)
        self.assertEqual(row["party_id"], self.customer.id)


class PurchaseReportTests(ReportTestCase):
    def test_totals_round_off_and_debit_notes(self) -> None:
        bill = self._bill(
            lines=[self._line("999.50", unit_key="unit_name", gst_rate="5")],
            tax_mode="INTRA_STATE",
        )
        self._bill("777", finalize=False)
        purchase_services.cancel_bill(self._bill("888"))
        self._debit_note(bill, lines=[self._line("100", unit_key="unit_name", gst_rate="5")])

        summary = self.report("purchases")["summary"]
        self.assertEqual(summary["document_count"], 1)
        self.assertEqual(D(summary["gross_total"]), bill.total_amount)
        self.assertEqual(D(summary["round_off"]), bill.round_off)
        self.assertEqual(D(summary["tax_amount"]), bill.tax_amount)
        self.assertEqual(summary["note_total"], "105.00")
        self.assertEqual(D(summary["net_total"]), bill.total_amount - D("105.00"))

    def test_supplier_date_and_search(self) -> None:
        other = self.supplier.__class__.objects.create(
            company=self.company, name="Delta Yarns", party_type="SUPPLIER"
        )
        self._bill("5000", party=other, on=MAY)
        self._bill("1000")
        self.assertEqual(
            self.report("purchases", party=other.id)["summary"]["gross_total"], "5000.00"
        )
        self.assertEqual(self.report("purchases", from_date="2026-05-01")["count"], 1)
        self.assertEqual(
            self.report("purchases", search="delta")["results"][0]["party_name"], "Delta Yarns"
        )


class TaxReportTests(ReportTestCase):
    def _tax_row(self, rows, source, rate):
        return next(
            r for r in rows if r["transaction_type"] == source and D(r["gst_rate"]) == D(rate)
        )

    def test_rate_breakdown_reconciles_to_stored_tax_with_invoice_discount(self) -> None:
        invoice = self._invoice(
            lines=[
                self._line("1000", unit_key="unit", gst_rate="18"),
                self._line("333.33", unit_key="unit", gst_rate="5"),
            ],
            tax_mode=SalesInvoice.TaxMode.INTRA_STATE,
            discount="100",
        )
        data = self.report("tax", transaction_type="SALES_INVOICE")
        rows = data["results"]
        total_tax = sum(D(row["tax_amount"]) for row in rows)
        total_taxable = sum(D(row["taxable_amount"]) for row in rows)
        self.assertEqual(total_tax, invoice.tax_amount)
        self.assertEqual(total_taxable, invoice.taxable_amount)
        self.assertEqual(sum(D(row["cgst_amount"]) for row in rows), invoice.cgst_amount)
        self.assertEqual(D(data["summary"]["sales_invoice_tax"]), invoice.tax_amount)
        self.assertEqual({D(row["gst_rate"]) for row in rows}, {D("5"), D("18")})

    def test_every_source_and_filters(self) -> None:
        self._invoice(
            lines=[self._line("1000", unit_key="unit", gst_rate="18")],
            tax_mode=SalesInvoice.TaxMode.INTRA_STATE,
        )
        bill = self._bill(
            lines=[self._line("2000", unit_key="unit_name", gst_rate="12")],
            tax_mode="INTER_STATE",
        )
        self._debit_note(bill, lines=[self._line("500", unit_key="unit_name", gst_rate="12")])
        self._expense("1000", gst_rate="18")
        self._invoice("5000", finalize=False)

        data = self.report("tax")
        summary = data["summary"]
        self.assertEqual(summary["sales_invoice_tax"], "180.00")
        self.assertEqual(summary["purchase_bill_tax"], "240.00")
        self.assertEqual(summary["debit_note_tax"], "60.00")
        self.assertEqual(summary["expense_tax"], "180.00")
        purchase = self._tax_row(data["results"], "PURCHASE_BILL", "12")
        self.assertEqual(purchase["igst_amount"], "240.00")
        self.assertEqual(purchase["cgst_amount"], "0.00")
        by_source = {row["transaction_type"]: row for row in data["sections"][0]["rows"]}
        self.assertEqual(by_source["EXPENSE"]["taxable_amount"], "1000.00")

        eighteen = self.report("tax", gst_rate="18")
        self.assertEqual(
            {row["transaction_type"] for row in eighteen["results"]}, {"SALES_INVOICE", "EXPENSE"}
        )
        self.assertEqual(eighteen["summary"]["purchase_bill_tax"], "0.00")

    def test_no_tax_documents_report_at_zero_percent(self) -> None:
        self._invoice(lines=[self._line("1000", unit_key="unit", gst_rate="18")])
        row = self.report("tax", transaction_type="SALES_INVOICE")["results"][0]
        self.assertEqual(D(row["gst_rate"]), D("0"))
        self.assertEqual(row["tax_amount"], "0.00")


class AllocateDocumentTaxTests(ReportTestCase):
    def test_matches_calculate_invoice_totals(self) -> None:
        lines = [
            {**self._line("1234.56", unit_key="unit", gst_rate="18")},
            {**self._line("789.01", unit_key="unit", gst_rate="5", quantity="3")},
            {**self._line("10", unit_key="unit", gst_rate="0")},
        ]
        result = sales_services.calculate_invoice_totals(
            tax_mode="INTER_STATE", discount_type="FIXED", discount_value=D("321.09"), lines=lines
        )
        shares = sales_services.allocate_document_tax(
            result["lines"],
            subtotal=result["subtotal"],
            invoice_discount_amount=result["discount_amount"],
            tax_mode="INTER_STATE",
        )
        self.assertEqual(sum(share["igst_amount"] for share in shares), result["igst_amount"])
