"""
Bank Ledger statement tests — the Bank Ledger spec's worked examples
(§52-§55, §86) plus its rules on allocations, drafts, cancellation, legacy
NULL-account records, pagination, search and company isolation.
"""

from datetime import date
from decimal import Decimal

from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from apps.banking import services as banking_services
from apps.banking.models import BankAccount
from apps.companies.models import Company
from apps.expenses import services as expense_services
from apps.expenses.models import Expense
from apps.parties.models import Party
from apps.payments import services as payment_services
from apps.payments.models import PaymentIn, PaymentOut
from apps.users.models import User

from .test_banking_integration import IntegrationTestCase

D = Decimal


def rows_of(ledger, entry_type=None):
    rows = ledger["entries"]
    return [r for r in rows if entry_type is None or r["entry_type"] == entry_type]


class LedgerTestCase(IntegrationTestCase):
    def ledger(self, account, **kwargs):
        return banking_services.get_account_ledger(account, **kwargs)

    def april_account(self):
        """Opening ₹100,000 on 01 Apr; PI 05 Apr ₹50k, PO 10 Apr ₹20k, Expense 15 Apr ₹10k."""
        hdfc = self._account("HDFC", "100000", opening_date=date(2026, 4, 1))
        self._payment_in(hdfc, "50000", on=date(2026, 4, 5))
        self._payment_out(hdfc, "20000", on=date(2026, 4, 10))
        self._expense(hdfc, "10000", on=date(2026, 4, 15))
        return hdfc


class StatementTests(LedgerTestCase):
    def test_spec_67_running_balances(self) -> None:
        hdfc = self.april_account()
        balances = [(r["entry_type"], r["balance"]) for r in rows_of(self.ledger(hdfc))]
        self.assertEqual(
            balances,
            [
                ("OPENING_BALANCE", D("100000.00")),
                ("PAYMENT_IN", D("150000.00")),
                ("PAYMENT_OUT", D("130000.00")),
                ("EXPENSE", D("120000.00")),
            ],
        )

    def test_spec_52_full_month_period(self) -> None:
        hdfc = self.april_account()
        summary = self.ledger(hdfc, from_date=date(2026, 4, 1), to_date=date(2026, 4, 30))["summary"]
        self.assertEqual(summary["opening_balance"], D("100000.00"))
        self.assertEqual(summary["total_money_in"], D("50000.00"))
        self.assertEqual(summary["total_money_out"], D("30000.00"))
        self.assertEqual(summary["closing_balance"], D("120000.00"))

    def test_spec_53_period_opening_includes_earlier_transactions(self) -> None:
        hdfc = self.april_account()
        ledger = self.ledger(hdfc, from_date=date(2026, 4, 12), to_date=date(2026, 4, 30))
        self.assertEqual(ledger["summary"]["opening_balance"], D("130000.00"))
        self.assertEqual(ledger["summary"]["total_money_in"], D("0.00"))
        self.assertEqual(ledger["summary"]["total_money_out"], D("10000.00"))
        self.assertEqual(ledger["summary"]["closing_balance"], D("120000.00"))
        self.assertEqual(
            [(r["entry_type"], r["balance"]) for r in rows_of(ledger)],
            [("OPENING_BALANCE", D("130000.00")), ("EXPENSE", D("120000.00"))],
        )
        self.assertEqual(
            banking_services.get_period_opening_balance(hdfc, date(2026, 4, 12)), D("130000.00")
        )

    def test_spec_86_final_example(self) -> None:
        hdfc = self._account("HDFC", "200000")
        self._payment_in(hdfc, "50000")
        self._payment_out(hdfc, "30000")
        self._expense(hdfc, "20000")
        ledger = self.ledger(hdfc)
        self.assertEqual(
            [r["balance"] for r in rows_of(ledger)],
            [D("200000.00"), D("250000.00"), D("220000.00"), D("200000.00")],
        )
        summary = ledger["summary"]
        self.assertEqual(summary["total_money_in"], D("50000.00"))
        self.assertEqual(summary["total_money_out"], D("50000.00"))
        self.assertEqual(summary["closing_balance"], D("200000.00"))

    def test_closing_balance_matches_bank_account_balance(self) -> None:
        """Spec §57-§59: ledger closing = balance as of to_date = current balance."""
        hdfc = self.april_account()
        for to_date in (date(2026, 4, 7), date(2026, 4, 12), date(2026, 4, 30)):
            closing = self.ledger(hdfc, to_date=to_date)["summary"]["closing_balance"]
            self.assertEqual(closing, banking_services.get_closing_balance(hdfc, to_date))
        self.assertEqual(
            self.ledger(hdfc)["summary"]["closing_balance"], banking_services.get_account_balance(hdfc)
        )

    def test_spec_54_same_day_transactions_deterministic(self) -> None:
        hdfc = self._account("HDFC", "100000")
        same_day = date(2026, 4, 10)
        self._payment_in(hdfc, "50000", on=same_day)
        self._payment_out(hdfc, "20000", on=same_day)
        self._expense(hdfc, "5000", on=same_day)

        first = rows_of(self.ledger(hdfc))
        second = rows_of(self.ledger(hdfc))
        self.assertEqual([r["id"] for r in first], [r["id"] for r in second])
        self.assertEqual(len({r["id"] for r in first}), 4)
        self.assertEqual(first[-1]["balance"], D("125000.00"))

    def test_spec_55_accounts_never_leak(self) -> None:
        hdfc = self._account("HDFC", "100000")
        icici = self._account("ICICI", "50000")
        cash = self._account("Cash in Hand", "20000", cash=True)
        self._payment_in(hdfc, "30000")
        self._payment_in(icici, "10000")
        self._expense(cash, "5000")
        self._payment_out(hdfc, "20000")

        expected = {hdfc: ("110000.00", 2), icici: ("60000.00", 1), cash: ("15000.00", 1)}
        for account, (closing, real_rows) in expected.items():
            ledger = self.ledger(account)
            self.assertEqual(ledger["summary"]["closing_balance"], D(closing))
            self.assertEqual(ledger["summary"]["entry_count"], real_rows)


class SourceMappingTests(LedgerTestCase):
    def test_payment_in_with_two_allocations_is_one_row(self) -> None:
        hdfc = self._account("HDFC", "0")
        self._payment_in(
            hdfc,
            "50000",
            allocations=[(self._invoice("30000"), "30000"), (self._invoice("20000"), "20000")],
        )
        payment_rows = rows_of(self.ledger(hdfc), "PAYMENT_IN")
        self.assertEqual(len(payment_rows), 1)
        self.assertEqual(payment_rows[0]["money_in"], D("50000.00"))

    def test_payment_out_with_two_allocations_is_one_row(self) -> None:
        hdfc = self._account("HDFC", "100000")
        self._payment_out(
            hdfc, "50000", allocations=[(self._bill("30000"), "30000"), (self._bill("20000"), "20000")]
        )
        payment_rows = rows_of(self.ledger(hdfc), "PAYMENT_OUT")
        self.assertEqual(len(payment_rows), 1)
        self.assertEqual(payment_rows[0]["money_out"], D("50000.00"))

    def test_partially_allocated_payments_show_full_amount(self) -> None:
        hdfc = self._account("HDFC", "100000")
        self._payment_in(hdfc, "50000", allocations=[(self._invoice("30000"), "30000")])
        self._payment_out(hdfc, "50000", allocations=[(self._bill("30000"), "30000")])
        ledger = self.ledger(hdfc)
        self.assertEqual(rows_of(ledger, "PAYMENT_IN")[0]["money_in"], D("50000.00"))
        self.assertEqual(rows_of(ledger, "PAYMENT_OUT")[0]["money_out"], D("50000.00"))

    def test_payment_rows_carry_party_and_mode(self) -> None:
        hdfc = self._account("HDFC", "0")
        self._payment_in(hdfc, "1000")
        row = rows_of(self.ledger(hdfc), "PAYMENT_IN")[0]
        self.assertEqual(row["party_name"], "ABC Traders")
        self.assertEqual(row["payment_mode"], "BANK")

    def test_gst_expense_row_uses_total_and_category(self) -> None:
        hdfc = self._account("HDFC", "100000")
        self._expense(hdfc, "10000", gst_rate="18")
        row = rows_of(self.ledger(hdfc), "EXPENSE")[0]
        self.assertEqual(row["money_out"], D("11800.00"))
        self.assertEqual(row["description"], "Rent")


class EffectiveStatusTests(LedgerTestCase):
    def test_draft_excluded_until_finalized(self) -> None:
        hdfc = self._account("HDFC", "100000")
        draft = payment_services.create_payment_in(
            company=self.company,
            created_by=self.user,
            party=self.customer,
            payment_date=date(2026, 4, 5),
            amount=D("50000"),
            payment_mode=PaymentIn.PaymentMode.BANK,
            bank_account=hdfc,
            reference_number="",
            notes="",
            allocations=[],
        )
        self.assertEqual(rows_of(self.ledger(hdfc), "PAYMENT_IN"), [])
        payment_services.receive_payment_in(draft)
        self.assertEqual(self.ledger(hdfc)["summary"]["closing_balance"], D("150000.00"))

    def test_cancelled_transactions_excluded(self) -> None:
        hdfc = self._account("HDFC", "100000")
        payment_services.cancel_payment_in(self._payment_in(hdfc, "50000"))
        payment_services.cancel_payment_out(self._payment_out(hdfc, "20000"))
        expense_services.cancel_expense(self._expense(hdfc, "10000"))
        ledger = self.ledger(hdfc)
        self.assertEqual([r["entry_type"] for r in rows_of(ledger)], ["OPENING_BALANCE"])
        self.assertEqual(ledger["summary"]["closing_balance"], D("100000.00"))

    def test_legacy_null_account_records_appear_in_no_ledger(self) -> None:
        hdfc = self._account("HDFC", "100000")
        payment_in = payment_services.create_payment_in(
            company=self.company,
            created_by=self.user,
            party=self.customer,
            payment_date=date(2026, 4, 5),
            amount=D("15000"),
            payment_mode=PaymentIn.PaymentMode.CASH,
            bank_account=None,
            reference_number="",
            notes="",
            allocations=[],
        )
        PaymentIn.objects.filter(pk=payment_in.pk).update(status=PaymentIn.Status.RECEIVED)
        payment_out = payment_services.create_payment_out(
            company=self.company,
            created_by=self.user,
            party=self.supplier,
            payment_date=date(2026, 4, 5),
            amount=D("5000"),
            payment_mode=PaymentOut.PaymentMode.CASH,
            bank_account=None,
            reference_number="",
            notes="",
            allocations=[],
        )
        PaymentOut.objects.filter(pk=payment_out.pk).update(status=PaymentOut.Status.PAID)
        expense = Expense.objects.create(
            company=self.company,
            expense_number=expense_services.generate_expense_number(self.company),
            expense_date=date(2026, 4, 5),
            category=self.category,
            payment_mode=Expense.PaymentMode.CASH,
            bank_account=None,
            amount=D("1000"),
            created_by=self.user,
        )
        expense_services.apply_calculated_totals(expense)
        Expense.objects.filter(pk=expense.pk).update(status=Expense.Status.RECORDED)

        ledger = self.ledger(hdfc)
        self.assertEqual([r["entry_type"] for r in rows_of(ledger)], ["OPENING_BALANCE"])
        self.assertEqual(ledger["summary"]["closing_balance"], D("100000.00"))


class FilterTests(LedgerTestCase):
    def test_type_filter_keeps_true_balances_and_full_summary(self) -> None:
        hdfc = self.april_account()
        ledger = self.ledger(hdfc, transaction_type="EXPENSE")
        self.assertEqual([r["entry_type"] for r in rows_of(ledger)], ["OPENING_BALANCE", "EXPENSE"])
        self.assertEqual(rows_of(ledger, "EXPENSE")[0]["balance"], D("120000.00"))
        self.assertEqual(ledger["summary"]["total_money_in"], D("50000.00"))

    def test_search_matches_number_party_and_description(self) -> None:
        hdfc = self.april_account()
        payment = PaymentIn.objects.get(bank_account=hdfc)
        for needle, expected_type in (
            (payment.payment_number, "PAYMENT_IN"),
            ("abc traders", "PAYMENT_IN"),
            ("xyz", "PAYMENT_OUT"),
            ("rent", "EXPENSE"),
        ):
            types = {r["entry_type"] for r in rows_of(self.ledger(hdfc, search=needle))}
            self.assertEqual(types, {"OPENING_BALANCE", expected_type}, needle)


class LedgerApiTests(LedgerTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.client = APIClient()
        self.client.force_authenticate(self.user)
        self.url = reverse("banking:ledger")

    def test_envelope_contains_summary_account_and_rows(self) -> None:
        hdfc = self.april_account()
        response = self.client.get(self.url, {"account": hdfc.id})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 4)
        self.assertEqual(response.data["summary"]["closing_balance"], "120000.00")
        self.assertEqual(response.data["account"]["account_name"], "HDFC")
        self.assertEqual(response.data["account"]["masked_account_number"], "XXXX XXXX 9012")
        self.assertNotIn("account_number", response.data["account"])
        row = response.data["results"][1]
        self.assertEqual(row["transaction_type"], "PAYMENT_IN")
        self.assertEqual(row["transaction_type_label"], "Payment In")
        self.assertEqual(row["party_name"], "ABC Traders")

    def test_page_three_keeps_true_running_balance_and_full_summary(self) -> None:
        hdfc = self._account("HDFC", "100000")
        for day in range(1, 7):
            self._payment_in(hdfc, "1000", on=date(2026, 4, day))
        response = self.client.get(self.url, {"account": hdfc.id, "page": 3, "page_size": 2})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        # Rows 5-6 of 7 (opening + 6 payments): balances 104,000 and 105,000.
        self.assertEqual([r["balance"] for r in response.data["results"]], ["104000.00", "105000.00"])
        self.assertEqual(response.data["summary"]["total_money_in"], "6000.00")
        self.assertEqual(response.data["summary"]["closing_balance"], "106000.00")

    def test_invalid_params_rejected(self) -> None:
        hdfc = self._account("HDFC", "0")
        for params, field in (
            ({}, "account"),
            ({"account": hdfc.id, "from_date": "nope"}, "from_date"),
            ({"account": hdfc.id, "from_date": "2026-04-30", "to_date": "2026-04-01"}, "to_date"),
            ({"account": hdfc.id, "transaction_type": "TRANSFER"}, "transaction_type"),
        ):
            response = self.client.get(self.url, params)
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, params)
            self.assertIn(field, response.data["error"]["details"])

    def test_unauthenticated_rejected(self) -> None:
        self.client.force_authenticate(None)
        response = self.client.get(self.url, {"account": 1})
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_pdf_download(self) -> None:
        hdfc = self.april_account()
        response = self.client.get(reverse("banking:ledger-pdf"), {"account": hdfc.id})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertTrue(response.content.startswith(b"%PDF"))


class LedgerCompanyIsolationTests(LedgerTestCase):
    def setUp(self) -> None:
        super().setUp()
        other_company = Company.objects.create(name="Other Co")
        self.other_user = User.objects.create_user(
            email="other@example.com", password="Str0ng-Passw0rd!", company=other_company
        )
        self.other_account = BankAccount.objects.create(
            company=other_company, account_name="HDFC", account_type=BankAccount.AccountType.CASH
        )
        other_party = Party.objects.create(
            company=other_company, name="Secret Customer", party_type=Party.PartyType.CUSTOMER
        )
        payment = payment_services.create_payment_in(
            company=other_company,
            created_by=self.other_user,
            party=other_party,
            payment_date=date(2026, 4, 5),
            amount=D("99999"),
            payment_mode=PaymentIn.PaymentMode.CASH,
            bank_account=self.other_account,
            reference_number="",
            notes="",
            allocations=[],
        )
        payment_services.receive_payment_in(payment)
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def test_other_companys_ledger_and_pdf_404(self) -> None:
        for name in ("banking:ledger", "banking:ledger-pdf"):
            response = self.client.get(reverse(name), {"account": self.other_account.id})
            self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND, name)

    def test_search_never_leaks_other_company_rows(self) -> None:
        mine = self.april_account()
        response = self.client.get(reverse("banking:ledger"), {"account": mine.id, "search": "secret"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual([r["transaction_type"] for r in response.data["results"]], ["OPENING_BALANCE"])
