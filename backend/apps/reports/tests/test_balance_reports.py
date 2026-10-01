"""Sale/Purchase Aging, Bank/Cash and Stock reports (spec §23–29, §39–48, §68–73, §91–92, §96–97)."""

from datetime import date, timedelta

from apps.banking import services as banking_services
from apps.inventory import services as inventory_services
from apps.inventory.models import StockAdjustment, StockAdjustmentItem
from apps.receivables import services as receivable_services

from .base import APRIL, D, ReportTestCase

AS_OF = date(2026, 6, 30)


class SaleAgingTests(ReportTestCase):
    def test_outstanding_nets_payments_and_credit_notes(self) -> None:
        invoice = self._invoice("100000", due=date(2026, 5, 1))
        self._payment_in("30000", allocations=[(invoice, "30000")])
        self._credit_note(invoice, "10000")

        data = self.report("sale-aging", as_of_date=AS_OF.isoformat())
        row = data["results"][0]
        self.assertEqual(row["outstanding"], "60000.00")
        self.assertEqual(row["paid_amount"], "30000.00")
        self.assertEqual(row["note_amount"], "10000.00")
        self.assertEqual(row["days_overdue"], 60)
        self.assertEqual(row["aging_bucket"], "OVERDUE_31_60")
        self.assertEqual(data["summary"]["total"], "60000.00")

    def test_every_bucket_and_reconciliation_with_receivables(self) -> None:
        offsets = {  # days the due date sits before AS_OF -> expected bucket
            -5: "NOT_DUE",
            0: "DUE_TODAY",
            10: "OVERDUE_1_30",
            45: "OVERDUE_31_60",
            75: "OVERDUE_61_90",
            120: "OVERDUE_91_180",
            200: "OVERDUE_180_PLUS",
        }
        for days, _bucket in offsets.items():
            due = AS_OF - timedelta(days=days)
            self._invoice("1000", on=min(due, AS_OF) - timedelta(days=1), due=due)
        paid = self._invoice("500", due=AS_OF)
        self._payment_in("500", allocations=[(paid, "500")])  # fully settled: not listed

        data = self.report("sale-aging", as_of_date=AS_OF.isoformat(), page_size=50)
        self.assertEqual(
            sorted(row["aging_bucket"] for row in data["results"]), sorted(offsets.values())
        )
        summary = data["summary"]
        self.assertEqual(summary["total"], "7000.00")
        bucket_keys = (
            "not_due",
            "due_today",
            "overdue_1_30",
            "overdue_31_60",
            "overdue_61_90",
            "overdue_91_180",
            "overdue_180_plus",
        )
        self.assertEqual(sum(D(summary[key]) for key in bucket_keys), D(summary["total"]))
        module = receivable_services.get_receivable_summary(self.company, as_of_date=AS_OF)
        self.assertEqual(D(summary["total"]), module["total_receivable"])

    def test_filters_narrow_rows_and_summary_together(self) -> None:
        other = self.customer.__class__.objects.create(
            company=self.company, name="Priya Sarees", party_type="CUSTOMER"
        )
        self._invoice("1000", due=AS_OF)
        self._invoice("2500", party=other, due=AS_OF - timedelta(days=100))
        data = self.report("sale-aging", as_of_date=AS_OF.isoformat(), party=other.id)
        self.assertEqual(data["count"], 1)
        self.assertEqual(data["summary"]["total"], "2500.00")
        bucket = self.report("sale-aging", as_of_date=AS_OF.isoformat(), aging_bucket="DUE_TODAY")
        self.assertEqual(bucket["summary"]["total"], "1000.00")
        self.assertEqual(self.report("sale-aging", search="priya")["count"], 1)


class PurchaseAgingTests(ReportTestCase):
    def test_outstanding_nets_payments_and_debit_notes(self) -> None:
        bill = self._bill("80000", due=date(2026, 6, 20))
        self._payment_out("20000", allocations=[(bill, "20000")])
        self._debit_note(bill, "10000")
        data = self.report("purchase-aging", as_of_date=AS_OF.isoformat())
        self.assertEqual(data["results"][0]["outstanding"], "50000.00")
        self.assertEqual(data["results"][0]["aging_bucket"], "OVERDUE_1_30")
        module = receivable_services.get_payable_summary(self.company, as_of_date=AS_OF)
        self.assertEqual(D(data["summary"]["total"]), module["total_payable"])


class BankCashReportTests(ReportTestCase):
    def test_bank_and_cash_totals(self) -> None:
        self.bank.delete()
        self._account("HDFC Current", "100000")
        self._account("ICICI Current", "50000")
        self._account("Cash in Hand", "20000", cash=True)
        summary = self.report("bank-cash")["summary"]
        self.assertEqual(summary["bank_balance"], "150000.00")
        self.assertEqual(summary["cash_balance"], "20000.00")
        self.assertEqual(summary["total_balance"], "170000.00")
        self.assertEqual(self.report("bank-cash", account_type="CASH")["count"], 1)

    def test_reconciles_with_account_balance_and_bank_ledger(self) -> None:
        self.bank.opening_balance = D("100000")
        self.bank.save()
        invoice = self._invoice("30000")
        self._payment_in("30000", allocations=[(invoice, "30000")], on=date(2026, 4, 5))
        self._payment_out("12000", on=date(2026, 4, 10))
        self._expense("3000", on=date(2026, 5, 3))

        row = self.report("bank-cash")["results"][0]
        self.assertEqual(D(row["closing_balance"]), banking_services.get_account_balance(self.bank))
        april = self.report("bank-cash", from_date="2026-04-01", to_date="2026-04-30")["results"][0]
        ledger = banking_services.get_account_ledger(
            self.bank, from_date=date(2026, 4, 1), to_date=date(2026, 4, 30)
        )["summary"]
        self.assertEqual(D(april["closing_balance"]), ledger["closing_balance"])
        self.assertEqual(april["money_in"], "30000.00")
        self.assertEqual(april["money_out"], "12000.00")
        self.assertEqual(april["closing_balance"], "118000.00")
        as_of = self.report("bank-cash", as_of_date="2026-04-30")["results"][0]
        self.assertEqual(as_of["closing_balance"], "118000.00")

    def test_account_numbers_are_masked(self) -> None:
        response = self.client.get("/api/reports/bank-cash/")
        self.assertNotIn(b"123456789012", response.content)
        self.assertEqual(response.data["results"][0]["masked_account_number"][-4:], "9012")


class StockReportTests(ReportTestCase):
    def _adjust_in(self, item, quantity, on) -> None:
        adjustment = StockAdjustment.objects.create(
            company=self.company,
            adjustment_number=inventory_services.generate_adjustment_number(self.company),
            adjustment_date=on,
            reason=StockAdjustment.Reason.FOUND,
        )
        StockAdjustmentItem.objects.create(
            adjustment=adjustment,
            item=item,
            item_name=item.name,
            unit_name="Piece",
            adjustment_type=StockAdjustmentItem.AdjustmentType.ADJUSTMENT_IN,
            quantity=D(quantity),
        )
        inventory_services.record_stock_adjustment(adjustment, created_by=self.user)

    def test_spec_97_closing_quantity(self) -> None:
        item = self._item("Cotton Saree", track=True)
        inventory_services.set_opening_stock(
            item, quantity=D("100"), as_of_date=APRIL, created_by=self.user
        )
        bill = self._bill(
            lines=[self._line("10", unit_key="unit_name", item=item, quantity="50")],
            on=date(2026, 4, 2),
        )
        invoice = self._invoice(
            lines=[self._line("20", unit_key="unit", item=item, quantity="30")], on=date(2026, 4, 3)
        )
        self._credit_note(
            invoice,
            lines=[self._line("20", unit_key="unit_name", item=item, quantity="5")],
            on=date(2026, 4, 4),
            return_to_stock=True,
        )
        self._debit_note(
            bill,
            lines=[self._line("10", unit_key="unit_name", item=item, quantity="10")],
            on=date(2026, 4, 5),
            return_to_supplier=True,
        )
        self._adjust_in(item, "3", date(2026, 4, 6))

        row = self.report("stock")["results"][0]
        self.assertEqual(row["opening_quantity"], "0.000")
        self.assertEqual(row["stock_in"], "158.000")  # 100 + 50 + 5 + 3
        self.assertEqual(row["stock_out"], "40.000")  # 30 + 10
        self.assertEqual(row["closing_quantity"], "118.000")
        self.assertEqual(row["stock_status"], "IN_STOCK")
        item.refresh_from_db()
        self.assertEqual(D(row["closing_quantity"]), item.current_stock)

        period = self.report("stock", from_date="2026-04-03", to_date="2026-04-04")["results"][0]
        self.assertEqual(period["opening_quantity"], "150.000")
        self.assertEqual(period["stock_in"], "5.000")
        self.assertEqual(period["stock_out"], "30.000")
        self.assertEqual(period["closing_quantity"], "125.000")
        self.assertEqual(
            D(period["closing_quantity"]),
            inventory_services.get_stock_as_of(item, date(2026, 4, 4)),
        )

    def test_stock_status_filter_and_counts(self) -> None:
        low = self._item("Low Item", track=True)
        inventory_services.set_opening_stock(
            low, quantity=D("5"), as_of_date=APRIL, created_by=self.user
        )
        self._item("Empty Item", track=True)
        healthy = self._item("Healthy Item", track=True)
        inventory_services.set_opening_stock(
            healthy, quantity=D("50"), as_of_date=APRIL, created_by=self.user
        )
        self._item("Untracked Service", service=True)

        data = self.report("stock")
        self.assertEqual(data["count"], 3)
        self.assertEqual(data["summary"]["low_stock_count"], 1)
        self.assertEqual(data["summary"]["out_of_stock_count"], 1)
        self.assertEqual(data["summary"]["in_stock_count"], 1)
        low_rows = self.report("stock", stock_status="LOW_STOCK")["results"]
        self.assertEqual([row["item_name"] for row in low_rows], ["Low Item"])
        self.assertEqual(
            self.report("stock", search="health")["results"][0]["item_name"], "Healthy Item"
        )
