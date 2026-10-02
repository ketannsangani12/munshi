"""Reports API: catalogue, validation, auth, exports and company isolation (spec §7, §58–63, §86, §100)."""

import csv
import io

from rest_framework.test import APIClient

from apps.companies.models import Company
from apps.parties.models import Party
from apps.reports.registry import REPORTS
from apps.users.models import User

from .base import ReportTestCase

PHASE_ONE = {
    "sales",
    "purchases",
    "day-book",
    "all-transactions",
    "sale-aging",
    "purchase-aging",
    "payment-in",
    "payment-out",
    "expenses",
    "bank-cash",
    "stock",
    "tax",
}


class CatalogTests(ReportTestCase):
    def test_lists_exactly_the_phase_one_reports(self) -> None:
        response = self.client.get("/api/reports/")
        self.assertEqual(response.status_code, 200)
        slugs = {report["slug"] for report in response.data["results"]}
        self.assertEqual(slugs, PHASE_ONE)
        sales = next(r for r in response.data["results"] if r["slug"] == "sales")
        self.assertIn("party", [f["name"] for f in sales["filters"]])
        self.assertEqual(
            next(c for c in sales["columns"] if c["key"] == "number")["link_type"], "SALES_INVOICE"
        )

    def test_every_report_answers_on_an_empty_company(self) -> None:
        for slug in PHASE_ONE:
            data = self.report(slug)
            self.assertIn("summary", data)
            self.assertIn("results", data)

    def test_unknown_report_is_404(self) -> None:
        self.assertEqual(self.client.get("/api/reports/profit-and-loss/").status_code, 404)

    def test_requires_authentication(self) -> None:
        self.assertEqual(APIClient().get("/api/reports/sales/").status_code, 401)
        self.assertEqual(APIClient().get("/api/reports/").status_code, 401)

    def test_read_only(self) -> None:
        self.assertEqual(self.client.post("/api/reports/sales/", {}).status_code, 405)
        self.assertEqual(self.client.delete("/api/reports/sales/").status_code, 405)


class ValidationTests(ReportTestCase):
    def _error(self, slug: str, **params) -> dict:
        response = self.client.get(f"/api/reports/{slug}/", params)
        self.assertEqual(response.status_code, 400, response.content)
        return response.data["error"]["details"]

    def test_invalid_values_return_clean_field_errors(self) -> None:
        self.assertIn("from_date", self._error("sales", from_date="01-04-2026"))
        self.assertIn("to_date", self._error("sales", from_date="2026-05-01", to_date="2026-04-01"))
        self.assertIn("status", self._error("sales", status="BOGUS"))
        self.assertIn("party", self._error("sales", party="abc"))
        self.assertIn("party", self._error("sales", party="999999"))
        self.assertIn("gst_rate", self._error("tax", gst_rate="150"))
        self.assertIn("transaction_type", self._error("tax", transaction_type="PAYMENT_IN"))

    def test_undeclared_parameters_are_ignored(self) -> None:
        self.assertEqual(self.report("bank-cash", status="BOGUS", party="x")["count"], 1)


class ExportTests(ReportTestCase):
    def test_csv_exports_every_filtered_row(self) -> None:
        for amount in ("1000", "2000", "3000"):
            self._invoice(amount)
        response = self.client.get("/api/reports/sales/csv/", {"page_size": 1})
        self.assertEqual(response.status_code, 200)
        self.assertIn("attachment", response["Content-Disposition"])
        rows = list(csv.reader(io.StringIO(response.content.decode())))
        self.assertEqual(rows[0][:3], ["Date", "Invoice No.", "Customer"])
        self.assertEqual(len(rows), 4)
        self.assertEqual(rows[1][-1], "Overdue")  # April invoice, due date passed

    def test_csv_neutralises_formula_text(self) -> None:
        self.customer.name = "=HYPERLINK(evil)"
        self.customer.save()
        self._invoice("1000")
        content = self.client.get("/api/reports/sales/csv/").content.decode()
        self.assertIn("'=HYPERLINK(evil)", content)

    def test_pdf_respects_filters(self) -> None:
        self._invoice("1000")
        response = self.client.get("/api/reports/sales/pdf/", {"search": "INV"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertTrue(response.content.startswith(b"%PDF"))
        self.assertEqual(
            self.client.get("/api/reports/sales/pdf/", {"status": "X"}).status_code, 400
        )


class CompanyIsolationTests(ReportTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.other = Company.objects.create(name="Other Co")
        self.other_user = User.objects.create_user(
            email="other@example.com", password="Str0ng-Passw0rd!", company=self.other
        )
        self.other_customer = Party.objects.create(
            company=self.other, name="Other Customer", party_type=Party.PartyType.CUSTOMER
        )
        self.other_supplier = Party.objects.create(
            company=self.other, name="Other Supplier", party_type=Party.PartyType.SUPPLIER
        )
        self.other_item = self._item("Other Item", company=self.other, service=True)
        self.other_bank = self._account("Other Bank", "999999", company=self.other)
        lines_sale = [self._line("5000", unit_key="unit", item=self.other_item, gst_rate="18")]
        invoice = self._invoice(
            party=self.other_customer, company=self.other, lines=lines_sale, tax_mode="INTRA_STATE"
        )
        bill = self._bill(
            party=self.other_supplier,
            company=self.other,
            lines=[self._line("7000", unit_key="unit_name", item=self.other_item)],
        )
        self._payment_in(
            "100",
            account=self.other_bank,
            party=self.other_customer,
            allocations=[(invoice, "100")],
        )
        self._payment_out(
            "200", account=self.other_bank, party=self.other_supplier, allocations=[(bill, "200")]
        )
        self._expense("300", account=self.other_bank)

    def test_no_report_shows_another_companys_data(self) -> None:
        for slug in PHASE_ONE:
            response = self.client.get(f"/api/reports/{slug}/")
            self.assertEqual(response.status_code, 200, slug)
            content = response.content
            for marker in (b"Other Customer", b"Other Supplier", b"Other Bank", b"Other Item"):
                self.assertNotIn(marker, content, slug)
        self.assertEqual(self.report("sales")["summary"]["gross_total"], "0.00")
        self.assertEqual(self.report("tax")["summary"]["sales_invoice_tax"], "0.00")
        self.assertEqual(self.report("day-book")["summary"]["transaction_count"], 0)
        self.assertEqual(self.report("bank-cash")["summary"]["total_balance"], "0.00")
        self.assertEqual(self.report("sale-aging")["summary"]["total"], "0.00")

    def test_other_company_ids_are_rejected_without_revealing_them(self) -> None:
        for slug, param, value in (
            ("sales", "party", self.other_customer.id),
            ("sales", "item", self.other_item.id),
            ("payment-in", "bank_account", self.other_bank.id),
        ):
            response = self.client.get(f"/api/reports/{slug}/", {param: value})
            self.assertEqual(response.status_code, 400, (slug, param))
            self.assertNotIn(b"Other", response.content)

    def test_other_company_sees_only_its_own(self) -> None:
        client = APIClient()
        client.force_authenticate(self.other_user)
        self._invoice("1234")  # first company's
        data = client.get("/api/reports/sales/").data
        self.assertEqual(data["summary"]["gross_total"], "5900.00")
        self.assertEqual(
            client.get("/api/reports/payment-in/").data["summary"]["total_amount"], "100.00"
        )
        self.assertEqual(
            client.get("/api/reports/bank-cash/").data["summary"]["total_balance"], "999599.00"
        )

    def test_exports_are_scoped_too(self) -> None:
        for slug in ("sales", "all-transactions", "bank-cash"):
            csv_content = self.client.get(f"/api/reports/{slug}/csv/").content
            self.assertNotIn(b"Other", csv_content, slug)


class RegistryShapeTests(ReportTestCase):
    def test_totals_reference_real_columns_and_summary_fields(self) -> None:
        for definition in REPORTS.values():
            column_keys = {column.key for column in definition.columns}
            summary_keys = {
                field.key
                for summary_field in definition.summary_fields
                for field in (summary_field, *summary_field.details)
            }
            for column_key, summary_key in definition.totals:
                self.assertIn(column_key, column_keys, definition.slug)
                self.assertIn(
                    summary_key,
                    summary_keys | {"opening_balance", "total_money_in", "total_money_out"},
                    definition.slug,
                )


class QueryCountTests(ReportTestCase):
    """§64: a report page's query count is fixed — it never grows with the number of rows."""

    def _queries(self, slug: str) -> int:
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        with CaptureQueriesContext(connection) as captured:
            self.report(slug, page_size=50)
        return len(captured)

    def test_no_n_plus_one(self) -> None:
        def add_rows() -> None:
            invoice = self._invoice("1000")
            self._payment_in("500", allocations=[(invoice, "500")])
            self._expense("100")

        add_rows()
        baseline = {
            slug: self._queries(slug)
            for slug in ("sales", "payment-in", "expenses", "day-book", "sale-aging")
        }
        for _ in range(4):
            add_rows()
        for slug, count in baseline.items():
            self.assertEqual(self._queries(slug), count, slug)


class AppliedFiltersTests(ReportTestCase):
    def test_echoes_display_names_for_restored_filters(self) -> None:
        data = self.report("sales", party=self.customer.id, status="PAID")
        self.assertIn(
            {"name": "party", "label": "Customer", "value": "ABC Traders"}, data["applied_filters"]
        )
        self.assertIn(
            {"name": "status", "label": "Status", "value": "Paid"}, data["applied_filters"]
        )


class DateFormatTests(ReportTestCase):
    """Report dates read dd/mm/yyyy in every export, matching the screen."""

    def test_csv_and_pdf_use_dd_mm_yyyy(self) -> None:
        from datetime import date

        from apps.reports.params import ReportParams, period_label

        self._invoice("1000", on=date(2026, 4, 5), due=date(2026, 5, 20))
        rows = list(
            csv.reader(io.StringIO(self.client.get("/api/reports/sales/csv/").content.decode()))
        )
        header, first = rows[0], rows[1]
        self.assertEqual(first[header.index("Date")], "05/04/2026")
        self.assertEqual(first[header.index("Due Date")], "20/05/2026")
        self.assertEqual(
            period_label(ReportParams(from_date=date(2026, 4, 1), to_date=date(2026, 4, 30))),
            "01/04/2026 to 30/04/2026",
        )
