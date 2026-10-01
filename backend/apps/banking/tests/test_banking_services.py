from datetime import date
from decimal import Decimal

from django.test import TestCase

from apps.banking import services as banking_services
from apps.banking.models import BankAccount
from apps.companies.models import Company
from apps.expenses import services as expense_services
from apps.expenses.models import Expense, ExpenseCategory
from apps.parties.models import Party
from apps.payments import services as payment_services
from apps.payments.models import PaymentIn, PaymentOut
from apps.users.models import User


class BankingServiceTestCase(TestCase):
    def setUp(self) -> None:
        self.company = Company.objects.create(name="Munshi Test Co")
        self.user = User.objects.create_user(
            email="owner@example.com",
            password="Str0ng-Passw0rd!",
            name="Business Owner",
            company=self.company,
        )
        self.customer = Party.objects.create(
            company=self.company, name="ABC Traders", party_type=Party.PartyType.CUSTOMER
        )
        self.supplier = Party.objects.create(
            company=self.company, name="XYZ Textiles", party_type=Party.PartyType.SUPPLIER
        )
        self.category = ExpenseCategory.objects.get(company=self.company, name="Rent")

        self.account = BankAccount.objects.create(
            company=self.company,
            account_name="HDFC Current Account",
            account_type=BankAccount.AccountType.BANK,
            bank_name="HDFC Bank",
            account_number="123456789012",
            ifsc_code="HDFC0000123",
            opening_balance=Decimal("100000.00"),
            opening_balance_date=date(2026, 4, 1),
        )

    def _payment_in(self, amount: Decimal, payment_date: date) -> PaymentIn:
        payment = payment_services.create_payment_in(
            company=self.company,
            created_by=self.user,
            party=self.customer,
            payment_date=payment_date,
            amount=amount,
            payment_mode=PaymentIn.PaymentMode.BANK,
            bank_account=self.account,
            reference_number="",
            notes="",
            allocations=[],
        )
        return payment_services.receive_payment_in(payment)

    def _payment_out(self, amount: Decimal, payment_date: date) -> PaymentOut:
        payment = payment_services.create_payment_out(
            company=self.company,
            created_by=self.user,
            party=self.supplier,
            payment_date=payment_date,
            amount=amount,
            payment_mode=PaymentOut.PaymentMode.BANK,
            bank_account=self.account,
            reference_number="",
            notes="",
            allocations=[],
        )
        return payment_services.pay_payment_out(payment)

    def _expense(self, amount: Decimal, expense_date: date) -> Expense:
        expense = Expense(
            company=self.company,
            expense_number=expense_services.generate_expense_number(self.company),
            expense_date=expense_date,
            category=self.category,
            payment_mode=Expense.PaymentMode.BANK,
            bank_account=self.account,
            amount=amount,
            created_by=self.user,
        )
        expense.save()
        expense_services.apply_calculated_totals(expense)
        return expense_services.record_expense(expense)


class BalanceCalculationTests(BankingServiceTestCase):
    def test_new_account_balance_equals_opening_balance(self) -> None:
        self.assertEqual(banking_services.get_account_balance(self.account), Decimal("100000.00"))

    def test_payment_in_increases_balance(self) -> None:
        self._payment_in(Decimal("50000.00"), date(2026, 4, 5))
        self.assertEqual(banking_services.get_account_balance(self.account), Decimal("150000.00"))

    def test_payment_out_decreases_balance(self) -> None:
        self._payment_out(Decimal("30000.00"), date(2026, 4, 5))
        self.assertEqual(banking_services.get_account_balance(self.account), Decimal("70000.00"))

    def test_expense_decreases_balance(self) -> None:
        self._expense(Decimal("10000.00"), date(2026, 4, 5))
        self.assertEqual(banking_services.get_account_balance(self.account), Decimal("90000.00"))

    def test_combined_balance(self) -> None:
        """Opening 100,000 + Payment In 50,000 - Payment Out 20,000 - Expense 10,000 = 120,000 (spec §66)."""
        self._payment_in(Decimal("50000.00"), date(2026, 4, 5))
        self._payment_out(Decimal("20000.00"), date(2026, 4, 6))
        self._expense(Decimal("10000.00"), date(2026, 4, 7))
        self.assertEqual(banking_services.get_account_balance(self.account), Decimal("120000.00"))

    def test_draft_payment_does_not_affect_balance(self) -> None:
        payment_services.create_payment_in(
            company=self.company,
            created_by=self.user,
            party=self.customer,
            payment_date=date(2026, 4, 5),
            amount=Decimal("50000.00"),
            payment_mode=PaymentIn.PaymentMode.BANK,
            bank_account=self.account,
            reference_number="",
            notes="",
            allocations=[],
        )
        self.assertEqual(banking_services.get_account_balance(self.account), Decimal("100000.00"))

    def test_cancelled_payment_in_is_excluded(self) -> None:
        payment = self._payment_in(Decimal("50000.00"), date(2026, 4, 5))
        self.assertEqual(banking_services.get_account_balance(self.account), Decimal("150000.00"))
        payment_services.cancel_payment_in(payment)
        self.assertEqual(banking_services.get_account_balance(self.account), Decimal("100000.00"))

    def test_cancelled_payment_out_is_excluded(self) -> None:
        payment = self._payment_out(Decimal("30000.00"), date(2026, 4, 5))
        self.assertEqual(banking_services.get_account_balance(self.account), Decimal("70000.00"))
        payment_services.cancel_payment_out(payment)
        self.assertEqual(banking_services.get_account_balance(self.account), Decimal("100000.00"))

    def test_cancelled_expense_is_excluded(self) -> None:
        expense = self._expense(Decimal("10000.00"), date(2026, 4, 5))
        self.assertEqual(banking_services.get_account_balance(self.account), Decimal("90000.00"))
        expense_services.cancel_expense(expense)
        self.assertEqual(banking_services.get_account_balance(self.account), Decimal("100000.00"))

    def test_payment_in_allocation_split_does_not_double_count(self) -> None:
        """A single ₹50,000 payment must move the account by ₹50,000 once, not per-allocation (spec §15)."""
        invoice_a = self._finalized_invoice(Decimal("30000.00"))
        invoice_b = self._finalized_invoice(Decimal("20000.00"))

        payment = payment_services.create_payment_in(
            company=self.company,
            created_by=self.user,
            party=self.customer,
            payment_date=date(2026, 4, 5),
            amount=Decimal("50000.00"),
            payment_mode=PaymentIn.PaymentMode.BANK,
            bank_account=self.account,
            reference_number="",
            notes="",
            allocations=[
                {"invoice": invoice_a, "amount": Decimal("30000.00")},
                {"invoice": invoice_b, "amount": Decimal("20000.00")},
            ],
        )
        payment_services.receive_payment_in(payment)
        self.assertEqual(banking_services.get_account_balance(self.account), Decimal("150000.00"))

    def _finalized_invoice(self, grand_total: Decimal):
        from apps.items.models import Item, ItemCategory, Unit
        from apps.sales import services as sales_services
        from apps.sales.models import SalesInvoice

        category = ItemCategory.objects.get(company=self.company, name="Other")
        unit = Unit.objects.get(company=self.company, name="Piece")
        item = Item.objects.create(
            company=self.company,
            name="Service",
            item_type=Item.ItemType.SERVICE,
            category=category,
            unit=unit,
            sale_price=grand_total,
        )
        invoice = SalesInvoice.objects.create(
            company=self.company,
            invoice_number=sales_services.generate_invoice_number(self.company),
            party=self.customer,
            invoice_date=date(2026, 4, 1),
            due_date=date(2026, 4, 15),
            tax_mode=SalesInvoice.TaxMode.NO_TAX,
        )
        sales_services.apply_calculated_items(
            invoice,
            [
                {
                    "item_id": item.id,
                    "item_name": item.name,
                    "item_code": item.item_code,
                    "hsn_sac": item.hsn_sac,
                    "unit": unit.name,
                    "description": "",
                    "quantity": Decimal("1"),
                    "rate": grand_total,
                    "discount_type": "PERCENTAGE",
                    "discount_value": Decimal("0"),
                    "gst_rate": Decimal("0"),
                }
            ],
        )
        sales_services.finalize_invoice(invoice)
        invoice.refresh_from_db()
        return invoice


class HistoricalBalanceTests(BankingServiceTestCase):
    """Spec §70's exact worked example."""

    def setUp(self) -> None:
        super().setUp()
        self._payment_in(Decimal("50000.00"), date(2026, 4, 5))
        self._payment_out(Decimal("20000.00"), date(2026, 4, 10))

    def test_balance_before_any_transaction(self) -> None:
        balance = banking_services.get_account_balance_as_of(self.account, date(2026, 4, 4))
        self.assertEqual(balance, Decimal("100000.00"))

    def test_balance_after_payment_in_only(self) -> None:
        balance = banking_services.get_account_balance_as_of(self.account, date(2026, 4, 7))
        self.assertEqual(balance, Decimal("150000.00"))

    def test_balance_after_both_transactions(self) -> None:
        balance = banking_services.get_account_balance_as_of(self.account, date(2026, 4, 12))
        self.assertEqual(balance, Decimal("130000.00"))

    def test_balance_as_of_before_opening_date_excludes_opening_balance(self) -> None:
        balance = banking_services.get_account_balance_as_of(self.account, date(2026, 3, 31))
        self.assertEqual(balance, Decimal("0.00"))

    def test_balance_as_of_on_opening_date_includes_opening_balance(self) -> None:
        balance = banking_services.get_account_balance_as_of(self.account, date(2026, 4, 1))
        self.assertEqual(balance, Decimal("100000.00"))


class PaymentModeAccountRuleTests(TestCase):
    def test_cash_requires_cash_account(self) -> None:
        self.assertTrue(banking_services.mode_requires_account("CASH"))
        self.assertEqual(banking_services.allowed_account_type_for_mode("CASH"), "CASH")

    def test_bank_upi_cheque_require_bank_account(self) -> None:
        for mode in ("BANK", "UPI", "CHEQUE"):
            self.assertTrue(banking_services.mode_requires_account(mode))
            self.assertEqual(banking_services.allowed_account_type_for_mode(mode), "BANK")

    def test_other_does_not_require_an_account(self) -> None:
        self.assertFalse(banking_services.mode_requires_account("OTHER"))
        self.assertIsNone(banking_services.allowed_account_type_for_mode("OTHER"))


class ValidateTransactionAccountTests(TestCase):
    def setUp(self) -> None:
        self.company = Company.objects.create(name="Munshi Test Co")
        self.other_company = Company.objects.create(name="Another Co")
        self.bank_account = BankAccount.objects.create(
            company=self.company, account_name="HDFC", account_type=BankAccount.AccountType.BANK
        )
        self.cash_account = BankAccount.objects.create(
            company=self.company, account_name="Cash", account_type=BankAccount.AccountType.CASH
        )
        self.inactive_account = BankAccount.objects.create(
            company=self.company,
            account_name="Closed Account",
            account_type=BankAccount.AccountType.BANK,
            is_active=False,
        )
        self.other_company_account = BankAccount.objects.create(
            company=self.other_company, account_name="Other Co Account", account_type="BANK"
        )

    def test_missing_account_rejected_when_mode_requires_one(self) -> None:
        with self.assertRaises(banking_services.BankingValidationError):
            banking_services.validate_transaction_account(
                account=None, company=self.company, payment_mode="BANK"
            )

    def test_missing_account_allowed_for_other_mode(self) -> None:
        banking_services.validate_transaction_account(
            account=None, company=self.company, payment_mode="OTHER"
        )  # does not raise

    def test_cross_company_account_rejected(self) -> None:
        with self.assertRaises(banking_services.BankingValidationError):
            banking_services.validate_transaction_account(
                account=self.other_company_account, company=self.company, payment_mode="BANK"
            )

    def test_inactive_account_rejected(self) -> None:
        with self.assertRaises(banking_services.BankingValidationError):
            banking_services.validate_transaction_account(
                account=self.inactive_account, company=self.company, payment_mode="BANK"
            )

    def test_mismatched_account_type_rejected(self) -> None:
        with self.assertRaises(banking_services.BankingValidationError):
            banking_services.validate_transaction_account(
                account=self.cash_account, company=self.company, payment_mode="BANK"
            )

    def test_matching_active_account_accepted(self) -> None:
        banking_services.validate_transaction_account(
            account=self.bank_account, company=self.company, payment_mode="UPI"
        )  # does not raise


class DeletionGuardTests(BankingServiceTestCase):
    def test_no_transactions_can_be_deleted(self) -> None:
        self.assertFalse(banking_services.account_has_transactions(self.account))

    def test_effective_payment_blocks_deletion(self) -> None:
        self._payment_in(Decimal("10000.00"), date(2026, 4, 5))
        self.assertTrue(banking_services.account_has_transactions(self.account))
        self.assertTrue(banking_services.account_has_effective_transactions(self.account))

    def test_draft_payment_does_not_block_deletion_or_lock_opening_balance(self) -> None:
        payment_services.create_payment_in(
            company=self.company,
            created_by=self.user,
            party=self.customer,
            payment_date=date(2026, 4, 5),
            amount=Decimal("10000.00"),
            payment_mode=PaymentIn.PaymentMode.BANK,
            bank_account=self.account,
            reference_number="",
            notes="",
            allocations=[],
        )
        self.assertFalse(banking_services.account_has_transactions(self.account))
        self.assertFalse(banking_services.account_has_effective_transactions(self.account))

    def test_cancelled_payment_still_blocks_deletion(self) -> None:
        payment = self._payment_in(Decimal("10000.00"), date(2026, 4, 5))
        payment_services.cancel_payment_in(payment)
        self.assertTrue(banking_services.account_has_transactions(self.account))
        # No longer *effective* (money no longer counted), but still real history.
        self.assertFalse(banking_services.account_has_effective_transactions(self.account))


class TransactionPreviewTests(BankingServiceTestCase):
    """Spec §58/§59: running balance, chronological order, date-range re-basing."""

    def setUp(self) -> None:
        super().setUp()
        self._payment_in(Decimal("50000.00"), date(2026, 4, 3))
        self._payment_out(Decimal("20000.00"), date(2026, 4, 5))
        self._expense(Decimal("10000.00"), date(2026, 4, 7))

    def test_full_history_running_balance(self) -> None:
        entries = banking_services.get_account_transactions(self.account)
        self.assertEqual(
            [e["entry_type"] for e in entries],
            ["OPENING_BALANCE", "PAYMENT_IN", "PAYMENT_OUT", "EXPENSE"],
        )
        self.assertEqual(
            [e["balance"] for e in entries],
            [Decimal("100000.00"), Decimal("150000.00"), Decimal("130000.00"), Decimal("120000.00")],
        )

    def test_date_range_rebases_opening_balance(self) -> None:
        """Filtering to just the Payment Out day: carried-forward balance already includes the Payment In."""
        entries = banking_services.get_account_transactions(
            self.account, from_date=date(2026, 4, 5), to_date=date(2026, 4, 5)
        )
        self.assertEqual([e["entry_type"] for e in entries], ["OPENING_BALANCE", "PAYMENT_OUT"])
        self.assertEqual(entries[0]["balance"], Decimal("150000.00"))
        self.assertEqual(entries[1]["balance"], Decimal("130000.00"))

    def test_summary_over_full_history(self) -> None:
        summary = banking_services.get_account_summary(self.account)
        self.assertEqual(summary["opening_balance"], Decimal("100000.00"))
        self.assertEqual(summary["total_money_in"], Decimal("50000.00"))
        self.assertEqual(summary["total_money_out"], Decimal("30000.00"))
        self.assertEqual(summary["closing_balance"], Decimal("120000.00"))

    def test_filter_by_transaction_type_keeps_opening_row(self) -> None:
        entries = banking_services.get_account_transactions(self.account)
        filtered = banking_services.filter_account_transactions(entries, transaction_type="EXPENSE")
        self.assertEqual([e["entry_type"] for e in filtered], ["OPENING_BALANCE", "EXPENSE"])


class FinalizeAccountGuardTests(BankingServiceTestCase):
    """
    The account is re-validated when a draft becomes effective, not only
    when the draft is saved — the account may have been deactivated since,
    and legacy drafts carry bank_account=None (spec §26/§53).
    """

    def _draft_payment_in(self, *, account: BankAccount | None, mode: str) -> PaymentIn:
        return payment_services.create_payment_in(
            company=self.company,
            created_by=self.user,
            party=self.customer,
            payment_date=date(2026, 4, 5),
            amount=Decimal("50000.00"),
            payment_mode=mode,
            bank_account=account,
            reference_number="",
            notes="",
            allocations=[],
        )

    def test_receive_rejects_account_deactivated_after_draft(self) -> None:
        payment = self._draft_payment_in(account=self.account, mode=PaymentIn.PaymentMode.BANK)
        self.account.is_active = False
        self.account.save(update_fields=["is_active"])

        with self.assertRaises(payment_services.PaymentValidationError):
            payment_services.receive_payment_in(payment)

        payment.refresh_from_db()
        self.assertEqual(payment.status, PaymentIn.Status.DRAFT)
        self.assertEqual(banking_services.get_account_balance(self.account), Decimal("100000.00"))

    def test_receive_rejects_legacy_draft_without_required_account(self) -> None:
        payment = self._draft_payment_in(account=None, mode=PaymentIn.PaymentMode.CASH)
        with self.assertRaises(payment_services.PaymentValidationError):
            payment_services.receive_payment_in(payment)

    def test_receive_allows_mode_that_needs_no_account(self) -> None:
        payment = self._draft_payment_in(account=None, mode=PaymentIn.PaymentMode.OTHER)
        payment_services.receive_payment_in(payment)
        self.assertEqual(payment.status, PaymentIn.Status.RECEIVED)

    def test_pay_out_rejects_account_deactivated_after_draft(self) -> None:
        payment = payment_services.create_payment_out(
            company=self.company,
            created_by=self.user,
            party=self.supplier,
            payment_date=date(2026, 4, 5),
            amount=Decimal("30000.00"),
            payment_mode=PaymentOut.PaymentMode.BANK,
            bank_account=self.account,
            reference_number="",
            notes="",
            allocations=[],
        )
        self.account.is_active = False
        self.account.save(update_fields=["is_active"])

        with self.assertRaises(payment_services.PaymentValidationError):
            payment_services.pay_payment_out(payment)
        self.assertEqual(banking_services.get_account_balance(self.account), Decimal("100000.00"))

    def test_record_expense_rejects_account_deactivated_after_draft(self) -> None:
        expense = Expense(
            company=self.company,
            expense_number=expense_services.generate_expense_number(self.company),
            expense_date=date(2026, 4, 5),
            category=self.category,
            payment_mode=Expense.PaymentMode.BANK,
            bank_account=self.account,
            amount=Decimal("10000.00"),
            created_by=self.user,
        )
        expense.save()
        expense_services.apply_calculated_totals(expense)
        self.account.is_active = False
        self.account.save(update_fields=["is_active"])

        with self.assertRaises(expense_services.ExpenseCalculationError):
            expense_services.record_expense(expense)
        self.assertEqual(banking_services.get_account_balance(self.account), Decimal("100000.00"))
