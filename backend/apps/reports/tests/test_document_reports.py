"""Sales Report, Purchase Report and GST / Tax Summary (spec §9–15, §49–52, §87–88, §98)."""

from datetime import date, timedelta

from django.db.models import Sum
from django.utils import timezone

from apps.payments import services as payment_services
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


class SalesReportColumnTests(ReportTestCase):
    def test_columns_are_total_only_with_transaction_and_payment_type(self) -> None:
        catalog = self.client.get("/api/reports/").data["results"]
        sales = next(report for report in catalog if report["slug"] == "sales")
        self.assertEqual(
            [column["key"] for column in sales["columns"]],
            [
                "date",
                "number",
                "party_name",
                "transaction",
                "payment_type",
                "total",
                "balance",
                "due_date",
                "status",
            ],
        )
        self.assertEqual(sales["columns"][5]["label"], "Amount")
        purchases = next(report for report in catalog if report["slug"] == "purchases")
        self.assertEqual(
            [column["key"] for column in purchases["columns"]],
            [column["key"] for column in sales["columns"]],
        )

    def test_payment_type_lists_received_payment_modes(self) -> None:
        cash = self._account("Cash in Hand", "0", cash=True)
        paid = self._invoice("3000")
        unpaid = self._invoice("1000")
        self._payment_in("1000", allocations=[(paid, "1000")])  # BANK
        cash_payment = payment_services.create_payment_in(
            company=self.company,
            created_by=self.user,
            party=self.customer,
            payment_date=APRIL,
            amount=D("500"),
            payment_mode="CASH",
            bank_account=cash,
            reference_number="",
            notes="",
            allocations=[{"invoice": paid, "amount": D("500")}],
        )
        payment_services.receive_payment_in(cash_payment)
        self._payment_in("200", allocations=[(paid, "200")], receive=False)  # draft: ignored

        rows = {row["id"]: row for row in self.report("sales")["results"]}
        self.assertEqual(rows[paid.id]["payment_type"], "Bank, Cash")
        self.assertEqual(rows[paid.id]["transaction"], "Sale")
        self.assertEqual(rows[unpaid.id]["payment_type"], "")
        # 3000 − 1000 (bank) − 500 (cash); the draft 200 doesn't count.
        self.assertEqual(rows[paid.id]["balance"], "1500.00")
        self.assertEqual(rows[unpaid.id]["balance"], "1000.00")
        self.assertEqual(rows[paid.id]["due_date"], paid.due_date.isoformat())

        csv_header = self.client.get("/api/reports/sales/csv/").content.decode().splitlines()[0]
        self.assertEqual(
            csv_header,
            "Date,Invoice No.,Customer,Transaction,Payment Type,Amount,Balance,Due Date,Status",
        )

    def test_summary_shows_only_total_sales_with_received_and_balance(self) -> None:
        catalog = self.client.get("/api/reports/").data["results"]
        sales = next(report for report in catalog if report["slug"] == "sales")
        self.assertEqual([field["key"] for field in sales["summary_fields"]], ["gross_total"])
        self.assertEqual(sales["summary_fields"][0]["label"], "Total Sales Amount")
        self.assertEqual(
            [detail["key"] for detail in sales["summary_fields"][0]["details"]],
            ["received_amount", "notes_applied", "balance_amount"],
        )

        partly = self._invoice("3000")
        self._payment_in("1000", allocations=[(partly, "1000")])
        self._credit_note(partly, "500")
        settled = self._invoice("2000")
        self._payment_in("2000", allocations=[(settled, "2000")])
        summary = self.report("sales")["summary"]
        self.assertEqual(summary["gross_total"], "5000.00")
        self.assertEqual(summary["received_amount"], "3000.00")
        self.assertEqual(summary["notes_applied"], "500.00")
        # 3000 − 1000 received − 500 credited; the settled invoice owes nothing.
        self.assertEqual(summary["balance_amount"], "1500.00")
        self.assertEqual(
            D(summary["gross_total"]),
            D(summary["received_amount"])
            + D(summary["notes_applied"])
            + D(summary["balance_amount"]),
        )


class PurchaseReportColumnTests(ReportTestCase):
    def test_payment_type_lists_paid_payment_modes(self) -> None:
        paid = self._bill("3000")
        unpaid = self._bill("1000")
        self._payment_out("1000", allocations=[(paid, "1000")])  # BANK
        self._payment_out("500", allocations=[(paid, "500")], pay=False)  # draft: ignored
        rows = {row["id"]: row for row in self.report("purchases")["results"]}
        self.assertEqual(rows[paid.id]["payment_type"], "Bank")
        self.assertEqual(rows[paid.id]["transaction"], "Purchase")
        self.assertEqual(rows[unpaid.id]["payment_type"], "")
        csv_header = self.client.get("/api/reports/purchases/csv/").content.decode().splitlines()[0]
        self.assertEqual(
            csv_header,
            "Date,Bill No.,Supplier,Transaction,Payment Type,Amount,Balance,Due Date,Status",
        )
        # 3000 − 1000 paid; the draft 500 doesn't count.
        self.assertEqual(rows[paid.id]["balance"], "2000.00")
        self.assertEqual(rows[paid.id]["due_date"], paid.due_date.isoformat())

    def test_summary_is_one_card_with_paid_and_balance(self) -> None:
        catalog = self.client.get("/api/reports/").data["results"]
        purchases = next(report for report in catalog if report["slug"] == "purchases")
        [card] = purchases["summary_fields"]
        self.assertEqual(card["label"], "Total Purchase Amount")
        self.assertEqual(
            [(detail["key"], detail["label"]) for detail in card["details"]],
            [
                ("received_amount", "Paid"),
                ("notes_applied", "Debit Notes"),
                ("balance_amount", "Balance"),
            ],
        )

        bill = self._bill("8000")
        self._payment_out("2000", allocations=[(bill, "2000")])
        self._debit_note(bill, "1000")
        summary = self.report("purchases")["summary"]
        self.assertEqual(summary["gross_total"], "8000.00")
        self.assertEqual(summary["received_amount"], "2000.00")
        self.assertEqual(summary["notes_applied"], "1000.00")
        self.assertEqual(summary["balance_amount"], "5000.00")
        self.assertEqual(
            D(summary["gross_total"]),
            D(summary["received_amount"])
            + D(summary["notes_applied"])
            + D(summary["balance_amount"]),
        )


class BillPaymentHistoryTests(ReportTestCase):
    """The Purchase Report's View History reads the bill detail API's payment history."""

    def test_detail_lists_paid_and_cancelled_allocations_not_drafts(self) -> None:
        bill = self._bill("5000")
        paid = self._payment_out("3000", allocations=[(bill, "1200")], on=APRIL)
        cancelled = self._payment_out("500", allocations=[(bill, "500")])
        payment_services.cancel_payment_out(cancelled)
        self._payment_out("700", allocations=[(bill, "700")], pay=False)

        history = self.client.get(f"/api/purchase-bills/{bill.id}/").data["payment_history"]
        self.assertEqual(
            sorted((row["payment_id"], row["payment_status"], row["amount"]) for row in history),
            sorted([(paid.id, "PAID", "1200.00"), (cancelled.id, "CANCELLED", "500.00")]),
        )
