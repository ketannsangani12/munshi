"""Day Book, All Transactions, Payment In/Out and Expense reports (spec §16–22, §30–38, §78, §89–95, §101)."""

from datetime import date

from apps.expenses import services as expense_services
from apps.expenses.models import ExpenseCategory
from apps.payments import services as payment_services

from .base import APRIL, D, ReportTestCase


class TransactionListTests(ReportTestCase):
    def _one_of_each(self):
        invoice_a = self._invoice("30000")
        invoice_b = self._invoice("20000")
        bill = self._bill("40000")
        payment_in = self._payment_in(
            "50000", allocations=[(invoice_a, "30000"), (invoice_b, "20000")]
        )
        self._payment_out("15000", allocations=[(bill, "15000")])
        self._expense("2000")
        self._credit_note(invoice_a, "1000")
        self._debit_note(bill, "3000")
        # Never counted:
        self._invoice("777", finalize=False)
        self._payment_in("888", receive=False)
        self._expense("999", record=False)
        return payment_in

    def test_every_effective_document_appears_exactly_once(self) -> None:
        payment_in = self._one_of_each()
        data = self.report("day-book", page_size=100)
        rows = data["results"]
        keys = [(row["transaction_type"], row["transaction_id"]) for row in rows]
        self.assertEqual(len(keys), len(set(keys)))
        counts = {}
        for row in rows:
            counts[row["transaction_type"]] = counts.get(row["transaction_type"], 0) + 1
        self.assertEqual(
            counts,
            {
                "SALES_INVOICE": 2,
                "PURCHASE_BILL": 1,
                "PAYMENT_IN": 1,
                "PAYMENT_OUT": 1,
                "EXPENSE": 1,
                "CREDIT_NOTE": 1,
                "DEBIT_NOTE": 1,
            },
        )
        # §78: the allocated ₹50,000 payment is one ₹50,000 row.
        payment_row = next(row for row in rows if row["transaction_type"] == "PAYMENT_IN")
        self.assertEqual(payment_row["transaction_id"], payment_in.id)
        self.assertEqual(payment_row["amount"], "50000.00")
        summary = data["summary"]
        self.assertEqual(summary["transaction_count"], 8)
        self.assertEqual(summary["total_money_in"], "50000.00")
        self.assertEqual(summary["total_money_out"], "17000.00")
        by_type = {row["transaction_type"]: row for row in data["sections"][0]["rows"]}
        self.assertEqual(by_type["PAYMENT_IN"]["amount"], "50000.00")
        self.assertEqual(by_type["SALES_INVOICE"]["count"], 2)

    def test_cancelled_payment_leaves_the_list(self) -> None:
        payment = self._payment_in("5000")
        payment_services.cancel_payment_in(payment)
        self.assertEqual(self.report("all-transactions")["count"], 0)

    def test_type_party_date_and_search_filters(self) -> None:
        self._one_of_each()
        self._invoice("4000", on=date(2026, 5, 2))
        self.assertEqual(self.report("all-transactions", transaction_type="EXPENSE")["count"], 1)
        supplier_rows = self.report("all-transactions", party=self.supplier.id, page_size=100)[
            "results"
        ]
        self.assertEqual(
            {row["transaction_type"] for row in supplier_rows},
            {"PURCHASE_BILL", "PAYMENT_OUT", "DEBIT_NOTE"},
        )
        may = self.report("all-transactions", from_date="2026-05-01")
        self.assertEqual([row["amount"] for row in may["results"]], ["4000.00"])
        self.assertEqual(
            self.report("all-transactions", search="Rent")["results"][0]["transaction_type"],
            "EXPENSE",
        )
        self.assertEqual(self.report("all-transactions", search="XYZ")["count"], 3)

    def test_pagination_has_no_duplicates_or_gaps(self) -> None:
        for _ in range(5):
            self._invoice("100")
            self._expense("50")
        seen = []
        for page in (1, 2, 3, 4):
            data = self.report("all-transactions", page_size=3, page=page)
            seen += [(row["transaction_type"], row["transaction_id"]) for row in data["results"]]
            self.assertEqual(data["summary"]["transaction_count"], 10)
        self.assertEqual(len(seen), 10)
        self.assertEqual(len(set(seen)), 10)

    def test_same_date_ordering_is_deterministic(self) -> None:
        for amount in ("300", "100", "200"):
            self._invoice(amount)
            self._expense(amount)
        first = [r["transaction_number"] for r in self.report("day-book")["results"]]
        second = [r["transaction_number"] for r in self.report("day-book")["results"]]
        self.assertEqual(first, second)
        # Oldest first: creation order within the same date.
        self.assertEqual(first[:2], ["INV-0001", "EXP-0001"])


class PaymentReportTests(ReportTestCase):
    def test_split_allocation_is_counted_once(self) -> None:
        invoice_a = self._invoice("30000")
        invoice_b = self._invoice("20000")
        self._payment_in("50000", allocations=[(invoice_a, "30000"), (invoice_b, "20000")])
        self._payment_in("10000")  # advance — unallocated
        cancelled = self._payment_in("7000")
        payment_services.cancel_payment_in(cancelled)
        self._payment_in("9999", receive=False)

        data = self.report("payment-in")
        summary = data["summary"]
        self.assertEqual(summary["payment_count"], 2)
        self.assertEqual(summary["total_amount"], "60000.00")
        self.assertEqual(summary["allocated_amount"], "50000.00")
        self.assertEqual(summary["unallocated_amount"], "10000.00")
        split = next(row for row in data["results"] if row["amount"] == "50000.00")
        self.assertEqual(split["allocated_amount"], "50000.00")
        self.assertEqual(split["unallocated_amount"], "0.00")
        self.assertEqual(split["bank_account_name"], "HDFC Current")

    def test_payment_out_mirror(self) -> None:
        bill_a = self._bill("30000")
        bill_b = self._bill("20000")
        self._payment_out("50000", allocations=[(bill_a, "30000"), (bill_b, "20000")])
        self._payment_out("5000")
        summary = self.report("payment-out")["summary"]
        self.assertEqual(summary["total_amount"], "55000.00")
        self.assertEqual(summary["allocated_amount"], "50000.00")
        self.assertEqual(summary["unallocated_amount"], "5000.00")

    def test_mode_and_account_filters(self) -> None:
        other = self._account("ICICI Current", "0")
        self._payment_in("1000")
        self._payment_in("2000", account=other)
        self.assertEqual(
            self.report("payment-in", bank_account=other.id)["summary"]["total_amount"], "2000.00"
        )
        self.assertEqual(self.report("payment-in", payment_mode="CASH")["count"], 0)
        self.assertEqual(self.report("payment-in", payment_mode="bank")["count"], 2)


class ExpenseReportTests(ReportTestCase):
    def test_totals_gst_and_category_breakdown(self) -> None:
        self._expense("10000", gst_rate="18")
        self._expense("5000", category="Electricity")
        self._expense("2500", category="Electricity")
        expense_services.cancel_expense(self._expense("4444"))
        self._expense("3333", record=False)

        data = self.report("expenses")
        summary = data["summary"]
        self.assertEqual(summary["expense_count"], 3)
        self.assertEqual(summary["total_amount"], "19300.00")
        self.assertEqual(summary["taxable_amount"], "17500.00")
        self.assertEqual(summary["cgst_amount"], "900.00")
        self.assertEqual(summary["tax_amount"], "1800.00")
        categories = {row["category_name"]: row for row in data["sections"][0]["rows"]}
        self.assertEqual(categories["Rent"]["total_amount"], "11800.00")
        self.assertEqual(categories["Electricity"]["count"], 2)
        self.assertEqual(categories["Electricity"]["total_amount"], "7500.00")

    def test_category_account_and_date_filters(self) -> None:
        cash = self._account("Cash in Hand", "0", cash=True)
        electricity = ExpenseCategory.objects.get(company=self.company, name="Electricity")
        self._expense("5000", category="Electricity")
        self._expense("1000", on=APRIL.replace(day=20))
        self.assertEqual(
            self.report("expenses", category=electricity.id)["summary"]["total_amount"], "5000.00"
        )
        self.assertEqual(self.report("expenses", bank_account=cash.id)["count"], 0)
        self.assertEqual(
            self.report("expenses", from_date="2026-04-15")["summary"]["total_amount"], "1000.00"
        )
        self.assertEqual(
            D(self.report("expenses", search="electric")["summary"]["total_amount"]), D("5000")
        )
