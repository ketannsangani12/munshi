"""Dashboard snapshot: agrees with the reports, scoped to the user's company."""

from datetime import timedelta

from django.utils import timezone
from rest_framework.test import APIClient

from apps.companies.models import Company
from apps.parties.models import Party
from apps.users.models import User

from .base import D, ReportTestCase


class DashboardTests(ReportTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.today = timezone.localdate()

    def dashboard(self) -> dict:
        response = self.client.get("/api/reports/dashboard/")
        self.assertEqual(response.status_code, 200, response.content)
        return response.data

    def test_kpis_match_the_reports(self) -> None:
        invoice = self._invoice("10000", on=self.today)
        self._invoice("5000", on=self.today, finalize=False)  # draft: never counted
        bill = self._bill("4000", on=self.today)
        self._payment_in("6000", on=self.today, allocations=[(invoice, "6000")])
        self._payment_out("1000", on=self.today, allocations=[(bill, "1000")])

        kpis = self.dashboard()["kpis"]
        sales = self.report("sales")["summary"]
        self.assertEqual(kpis["sales_fy"], sales["gross_total"])
        self.assertEqual(kpis["sales_this_month"], "10000.00")
        self.assertEqual(kpis["purchases_fy"], self.report("purchases")["summary"]["gross_total"])
        self.assertEqual(kpis["receivable"], self.report("sale-aging")["summary"]["total"])
        self.assertEqual(kpis["payable"], self.report("purchase-aging")["summary"]["total"])
        self.assertEqual(
            kpis["cash_bank_balance"], self.report("bank-cash")["summary"]["total_balance"]
        )
        self.assertEqual(kpis["money_in_fy"], "6000.00")
        self.assertEqual(kpis["money_out_fy"], "1000.00")
        self.assertEqual(kpis["invoice_count_fy"], 1)

    def test_monthly_series_covers_the_financial_year_to_date(self) -> None:
        self._invoice("1000", on=self.today)
        data = self.dashboard()
        months = data["monthly"]
        self.assertEqual(months[0]["month"], data["financial_year"]["start"])
        self.assertEqual(months[-1]["month"], self.today.replace(day=1).isoformat())
        self.assertEqual(sum(D(m["sales"]) for m in months), D(data["kpis"]["sales_fy"]))

    def test_aging_buckets_sum_to_receivable(self) -> None:
        self._invoice(
            "3000", on=self.today - timedelta(days=50), due=self.today - timedelta(days=40)
        )
        self._invoice("2000", on=self.today, due=self.today + timedelta(days=10))
        data = self.dashboard()
        self.assertEqual(
            sum(D(bucket["amount"]) for bucket in data["receivable_aging"]),
            D(data["kpis"]["receivable"]),
        )

    def test_scoped_to_own_company(self) -> None:
        other = Company.objects.create(name="Other Co")
        User.objects.create_user(email="o@example.com", password="Str0ng-Passw0rd!", company=other)
        customer = Party.objects.create(company=other, name="Other Customer", party_type="CUSTOMER")
        self._invoice("99999", on=self.today, party=customer, company=other)
        response = self.client.get("/api/reports/dashboard/")
        self.assertEqual(response.data["kpis"]["sales_fy"], "0.00")
        self.assertNotIn(b"Other Customer", response.content)

    def test_requires_authentication(self) -> None:
        self.assertEqual(APIClient().get("/api/reports/dashboard/").status_code, 401)
