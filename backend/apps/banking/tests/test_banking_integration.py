"""
Payment In / Payment Out / Expense ↔ Bank Account integration scenarios,
each one a worked example from the Banking Integration spec. Every
document goes through its module's real create/receive/pay/record path.
"""

from datetime import date
from decimal import Decimal

from django.test import TestCase

from apps.banking import services as banking_services
from apps.banking.models import BankAccount
from apps.companies.models import Company
from apps.expenses import services as expense_services
from apps.expenses.models import Expense, ExpenseCategory
from apps.items.models import Item, ItemCategory, Unit
from apps.parties.models import Party
from apps.parties.services import get_party_ledger_entries
from apps.payments import services as payment_services
from apps.payments.models import PaymentIn, PaymentOut
from apps.purchases import services as purchase_services
from apps.purchases.models import PurchaseBill
from apps.receivables.services import get_receivable_summary
from apps.sales import services as sales_services
from apps.sales.models import SalesInvoice
from apps.users.models import User

D = Decimal


class IntegrationTestCase(TestCase):
    def setUp(self) -> None:
        self.company = Company.objects.create(name="Munshi Test Co")
        self.user = User.objects.create_user(
            email="owner@example.com", password="Str0ng-Passw0rd!", company=self.company
        )
        self.customer = Party.objects.create(
            company=self.company, name="ABC Traders", party_type=Party.PartyType.CUSTOMER
        )
        self.supplier = Party.objects.create(
            company=self.company, name="XYZ Textiles", party_type=Party.PartyType.SUPPLIER
        )
        self.category = ExpenseCategory.objects.get(company=self.company, name="Rent")
        self.item = Item.objects.create(
            company=self.company,
            name="Service",
            item_type=Item.ItemType.SERVICE,
            category=ItemCategory.objects.get(company=self.company, name="Other"),
            unit=Unit.objects.get(company=self.company, name="Piece"),
            sale_price=D("1"),
        )

    # --- fixtures --------------------------------------------------------

    def _account(self, name: str, opening: str, *, cash: bool = False, opening_date=None):
        if cash:
            return BankAccount.objects.create(
                company=self.company,
                account_name=name,
                account_type=BankAccount.AccountType.CASH,
                opening_balance=D(opening),
                opening_balance_date=opening_date,
            )
        return BankAccount.objects.create(
            company=self.company,
            account_name=name,
            account_type=BankAccount.AccountType.BANK,
            bank_name=name,
            account_number="123456789012",
            ifsc_code="HDFC0000123",
            opening_balance=D(opening),
            opening_balance_date=opening_date,
        )

    def _line(self, amount: Decimal, *, unit_key: str) -> dict:
        return {
            "item_id": self.item.id,
            "item_name": self.item.name,
            "item_code": self.item.item_code,
            "hsn_sac": self.item.hsn_sac,
            unit_key: "Piece",
            "description": "",
            "quantity": D("1"),
            "rate": amount,
            "discount_type": "PERCENTAGE",
            "discount_value": D("0"),
            "gst_rate": D("0"),
        }

    def _invoice(self, amount: str) -> SalesInvoice:
        invoice = SalesInvoice.objects.create(
            company=self.company,
            invoice_number=sales_services.generate_invoice_number(self.company),
            party=self.customer,
            invoice_date=date(2026, 4, 1),
            due_date=date(2026, 4, 30),
            tax_mode=SalesInvoice.TaxMode.NO_TAX,
        )
        sales_services.apply_calculated_items(invoice, [self._line(D(amount), unit_key="unit")])
        sales_services.finalize_invoice(invoice)
        invoice.refresh_from_db()
        return invoice

    def _bill(self, amount: str) -> PurchaseBill:
        bill = PurchaseBill.objects.create(
            company=self.company,
            bill_number=purchase_services.generate_bill_number(self.company),
            party=self.supplier,
            bill_date=date(2026, 4, 1),
            due_date=date(2026, 4, 30),
            tax_mode=PurchaseBill.TaxMode.NO_TAX,
        )
        purchase_services.apply_calculated_items(bill, [self._line(D(amount), unit_key="unit_name")])
        purchase_services.finalize_bill(bill)
        bill.refresh_from_db()
        return bill

    def _payment_in(self, account, amount: str, *, allocations=(), on=date(2026, 4, 5)):
        mode = PaymentIn.PaymentMode.CASH if account.account_type == "CASH" else PaymentIn.PaymentMode.BANK
        payment = payment_services.create_payment_in(
            company=self.company,
            created_by=self.user,
            party=self.customer,
            payment_date=on,
            amount=D(amount),
            payment_mode=mode,
            bank_account=account,
            reference_number="",
            notes="",
            allocations=[{"invoice": inv, "amount": D(amt)} for inv, amt in allocations],
        )
        return payment_services.receive_payment_in(payment)

    def _payment_out(self, account, amount: str, *, allocations=(), on=date(2026, 4, 10)):
        mode = PaymentOut.PaymentMode.CASH if account.account_type == "CASH" else PaymentOut.PaymentMode.BANK
        payment = payment_services.create_payment_out(
            company=self.company,
            created_by=self.user,
            party=self.supplier,
            payment_date=on,
            amount=D(amount),
            payment_mode=mode,
            bank_account=account,
            reference_number="",
            notes="",
            allocations=[{"purchase_bill": bill, "amount": D(amt)} for bill, amt in allocations],
        )
        return payment_services.pay_payment_out(payment)

    def _expense(self, account, amount: str, *, on=date(2026, 4, 15), gst_rate=None):
        mode = Expense.PaymentMode.CASH if account.account_type == "CASH" else Expense.PaymentMode.BANK
        expense = Expense(
            company=self.company,
            expense_number=expense_services.generate_expense_number(self.company),
            expense_date=on,
            category=self.category,
            payment_mode=mode,
            bank_account=account,
            amount=D(amount),
            created_by=self.user,
        )
        if gst_rate is not None:
            expense.gst_applicable = True
            expense.tax_mode = Expense.TaxMode.INTRA_STATE
            expense.gst_rate = D(gst_rate)
        expense.save()
        expense_services.apply_calculated_totals(expense)
        return expense_services.record_expense(expense)

    def balance(self, account) -> Decimal:
        return banking_services.get_account_balance(account)


class CombinedScenarioTests(IntegrationTestCase):
    def test_spec_31_combined_account(self) -> None:
        hdfc = self._account("HDFC", "100000")
        self._payment_in(hdfc, "50000")
        self._payment_out(hdfc, "20000")
        self._expense(hdfc, "10000")
        self.assertEqual(self.balance(hdfc), D("120000.00"))

    def test_spec_62_two_accounts_never_mix(self) -> None:
        hdfc = self._account("HDFC", "100000")
        icici = self._account("ICICI", "50000")
        self._payment_in(hdfc, "30000")
        self._payment_out(icici, "10000")
        self._expense(hdfc, "5000")
        self.assertEqual(self.balance(hdfc), D("125000.00"))
        self.assertEqual(self.balance(icici), D("40000.00"))
        self.assertEqual(self.balance(hdfc) + self.balance(icici), D("165000.00"))

    def test_spec_33_cash_and_bank(self) -> None:
        cash = self._account("Cash in Hand", "20000", cash=True)
        hdfc = self._account("HDFC", "100000")
        self._payment_in(cash, "5000")
        self._expense(cash, "2000")
        self._payment_in(hdfc, "30000")
        self.assertEqual(self.balance(cash), D("23000.00"))
        self.assertEqual(self.balance(hdfc), D("130000.00"))

    def test_spec_71_full_flow(self) -> None:
        hdfc = self._account("HDFC", "200000")
        self._payment_in(hdfc, "50000")
        self.assertEqual(self.balance(hdfc), D("250000.00"))
        self._payment_out(hdfc, "70000")
        self.assertEqual(self.balance(hdfc), D("180000.00"))
        self._expense(hdfc, "20000")
        self.assertEqual(self.balance(hdfc), D("160000.00"))

    def test_spec_63_balance_as_of_each_date(self) -> None:
        hdfc = self._account("HDFC", "100000", opening_date=date(2026, 4, 1))
        self._payment_in(hdfc, "50000", on=date(2026, 4, 5))
        self._payment_out(hdfc, "20000", on=date(2026, 4, 10))
        self._expense(hdfc, "10000", on=date(2026, 4, 15))
        as_of = lambda d: banking_services.get_account_balance_as_of(hdfc, d)  # noqa: E731
        self.assertEqual(as_of(date(2026, 4, 4)), D("100000.00"))
        self.assertEqual(as_of(date(2026, 4, 7)), D("150000.00"))
        self.assertEqual(as_of(date(2026, 4, 12)), D("130000.00"))
        self.assertEqual(as_of(date(2026, 4, 20)), D("120000.00"))


class AllocationTests(IntegrationTestCase):
    """Allocations settle documents; the payment itself is the one money movement (spec §10/§17/§47)."""

    def test_payment_in_partially_allocated_moves_full_amount(self) -> None:
        hdfc = self._account("HDFC", "0")
        self._payment_in(hdfc, "50000", allocations=[(self._invoice("30000"), "30000")])
        self.assertEqual(self.balance(hdfc), D("50000.00"))

    def test_payment_out_split_across_bills_counts_once(self) -> None:
        hdfc = self._account("HDFC", "100000")
        self._payment_out(
            hdfc, "50000", allocations=[(self._bill("30000"), "30000"), (self._bill("20000"), "20000")]
        )
        self.assertEqual(self.balance(hdfc), D("50000.00"))

    def test_payment_out_partially_allocated_moves_full_amount(self) -> None:
        hdfc = self._account("HDFC", "100000")
        self._payment_out(hdfc, "50000", allocations=[(self._bill("30000"), "30000")])
        self.assertEqual(self.balance(hdfc), D("50000.00"))


class ExpenseAmountTests(IntegrationTestCase):
    def test_gst_expense_moves_total_including_tax(self) -> None:
        """Banking uses Expense.total_amount, never a separately computed figure (spec §23)."""
        hdfc = self._account("HDFC", "100000")
        expense = self._expense(hdfc, "10000", gst_rate="18")
        self.assertEqual(expense.total_amount, D("11800.00"))
        self.assertEqual(self.balance(hdfc), D("88200.00"))

    def test_cancelled_gst_expense_restores_balance(self) -> None:
        hdfc = self._account("HDFC", "100000")
        expense = self._expense(hdfc, "10000", gst_rate="18")
        expense_services.cancel_expense(expense)
        self.assertEqual(self.balance(hdfc), D("100000.00"))


class LegacyNullAccountTests(IntegrationTestCase):
    """
    Records effective before Banking existed carry bank_account=NULL (spec
    §27/§64). They're created here the way that data actually looks —
    already RECEIVED/PAID/RECORDED — never through today's finalize path,
    which now requires an account.
    """

    def test_legacy_payment_in_still_settles_receivable_and_ledger(self) -> None:
        hdfc = self._account("HDFC", "100000")
        invoice = self._invoice("40000")
        payment = payment_services.create_payment_in(
            company=self.company,
            created_by=self.user,
            party=self.customer,
            payment_date=date(2026, 4, 5),
            amount=D("15000"),
            payment_mode=PaymentIn.PaymentMode.CASH,
            bank_account=None,
            reference_number="",
            notes="",
            allocations=[{"invoice": invoice, "amount": D("15000")}],
        )
        PaymentIn.objects.filter(pk=payment.pk).update(status=PaymentIn.Status.RECEIVED)
        sales_services.recalculate_paid_amount(invoice)

        self.assertEqual(self.balance(hdfc), D("100000.00"))
        receivable = get_receivable_summary(self.company, as_of_date=date(2026, 4, 30))
        self.assertEqual(receivable["total_receivable"], D("25000.00"))
        ledger = get_party_ledger_entries(self.customer, "CUSTOMER")
        self.assertEqual(ledger[-1]["balance"], D("25000.00"))

    def test_legacy_payment_out_still_counts_in_party_ledger(self) -> None:
        hdfc = self._account("HDFC", "100000")
        self._bill("30000")
        payment = payment_services.create_payment_out(
            company=self.company,
            created_by=self.user,
            party=self.supplier,
            payment_date=date(2026, 4, 10),
            amount=D("10000"),
            payment_mode=PaymentOut.PaymentMode.CASH,
            bank_account=None,
            reference_number="",
            notes="",
            allocations=[],
        )
        PaymentOut.objects.filter(pk=payment.pk).update(status=PaymentOut.Status.PAID)

        self.assertEqual(self.balance(hdfc), D("100000.00"))
        ledger = get_party_ledger_entries(self.supplier, "SUPPLIER")
        self.assertEqual(ledger[-1]["balance"], D("20000.00"))

    def test_legacy_expense_affects_no_account(self) -> None:
        cash = self._account("Cash in Hand", "5000", cash=True)
        expense = Expense.objects.create(
            company=self.company,
            expense_number=expense_services.generate_expense_number(self.company),
            expense_date=date(2026, 4, 15),
            category=self.category,
            payment_mode=Expense.PaymentMode.CASH,
            bank_account=None,
            amount=D("1000"),
            created_by=self.user,
        )
        expense_services.apply_calculated_totals(expense)
        Expense.objects.filter(pk=expense.pk).update(status=Expense.Status.RECORDED)

        self.assertEqual(self.balance(cash), D("5000.00"))


class LedgerAndReceivableUnchangedTests(IntegrationTestCase):
    """One source Payment produces both effects — never duplicated (spec §48/§49)."""

    def test_payment_in_reduces_receivable_and_raises_bank_by_same_amount(self) -> None:
        hdfc = self._account("HDFC", "0")
        invoice = self._invoice("50000")
        self._payment_in(hdfc, "30000", allocations=[(invoice, "30000")])

        receivable = get_receivable_summary(self.company, as_of_date=date(2026, 4, 30))
        self.assertEqual(receivable["total_receivable"], D("20000.00"))
        self.assertEqual(self.balance(hdfc), D("30000.00"))
