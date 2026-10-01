from decimal import Decimal

from django.test import TestCase
from django.utils import timezone

from apps.companies.models import Company
from apps.expenses.models import Expense, ExpenseCategory
from apps.expenses.services import (
    ExpenseCalculationError,
    calculate_expense_totals,
    cancel_expense,
    category_in_use,
    duplicate_expense,
    ensure_default_expense_categories,
    generate_expense_number,
    record_expense,
)
from apps.parties.models import Party
from apps.users.models import User


class CalculationTests(TestCase):
    """Pure, DB-free tests for calculate_expense_totals — spec §31/§38."""

    def test_no_gst(self) -> None:
        result = calculate_expense_totals(
            gst_applicable=False,
            tax_mode=Expense.TaxMode.NO_TAX,
            gst_rate=Decimal("0"),
            amount=Decimal("2500"),
        )
        self.assertEqual(result["taxable_amount"], Decimal("2500.00"))
        self.assertEqual(result["tax_amount"], Decimal("0.00"))
        self.assertEqual(result["total_amount"], Decimal("2500.00"))
        self.assertEqual(result["effective_tax_mode"], Expense.TaxMode.NO_TAX)
        self.assertEqual(result["effective_gst_rate"], Decimal("0"))

    def test_gst_applicable_false_forces_no_tax_even_if_tax_mode_passed(self) -> None:
        """Never trust a stray tax_mode/gst_rate left over from a toggled-off GST section."""
        result = calculate_expense_totals(
            gst_applicable=False,
            tax_mode=Expense.TaxMode.INTRA_STATE,
            gst_rate=Decimal("18"),
            amount=Decimal("1000"),
        )
        self.assertEqual(result["tax_amount"], Decimal("0.00"))
        self.assertEqual(result["total_amount"], Decimal("1000.00"))
        self.assertEqual(result["effective_tax_mode"], Expense.TaxMode.NO_TAX)
        self.assertEqual(result["effective_gst_rate"], Decimal("0"))

    def test_intra_state_cgst_plus_sgst(self) -> None:
        result = calculate_expense_totals(
            gst_applicable=True,
            tax_mode=Expense.TaxMode.INTRA_STATE,
            gst_rate=Decimal("18"),
            amount=Decimal("10000"),
        )
        self.assertEqual(result["taxable_amount"], Decimal("10000.00"))
        self.assertEqual(result["cgst_amount"], Decimal("900.00"))
        self.assertEqual(result["sgst_amount"], Decimal("900.00"))
        self.assertEqual(result["igst_amount"], Decimal("0.00"))
        self.assertEqual(result["tax_amount"], Decimal("1800.00"))
        self.assertEqual(result["total_amount"], Decimal("11800.00"))

    def test_inter_state_igst(self) -> None:
        result = calculate_expense_totals(
            gst_applicable=True,
            tax_mode=Expense.TaxMode.INTER_STATE,
            gst_rate=Decimal("18"),
            amount=Decimal("10000"),
        )
        self.assertEqual(result["cgst_amount"], Decimal("0.00"))
        self.assertEqual(result["sgst_amount"], Decimal("0.00"))
        self.assertEqual(result["igst_amount"], Decimal("1800.00"))
        self.assertEqual(result["tax_amount"], Decimal("1800.00"))
        self.assertEqual(result["total_amount"], Decimal("11800.00"))

    def test_different_gst_rates(self) -> None:
        for rate, expected_tax in [
            (Decimal("5"), Decimal("500.00")),
            (Decimal("12"), Decimal("1200.00")),
            (Decimal("28"), Decimal("2800.00")),
        ]:
            result = calculate_expense_totals(
                gst_applicable=True,
                tax_mode=Expense.TaxMode.INTRA_STATE,
                gst_rate=rate,
                amount=Decimal("10000"),
            )
            self.assertEqual(result["tax_amount"], expected_tax)

    def test_decimal_precision_is_never_a_float(self) -> None:
        result = calculate_expense_totals(
            gst_applicable=True,
            tax_mode=Expense.TaxMode.INTRA_STATE,
            gst_rate=Decimal("18"),
            amount=Decimal("999.99"),
        )
        for key in ("taxable_amount", "cgst_amount", "sgst_amount", "tax_amount", "total_amount"):
            self.assertIsInstance(result[key], Decimal)

    def test_gst_rate_over_100_rejected(self) -> None:
        with self.assertRaises(ExpenseCalculationError) as ctx:
            calculate_expense_totals(
                gst_applicable=True,
                tax_mode=Expense.TaxMode.INTRA_STATE,
                gst_rate=Decimal("150"),
                amount=Decimal("1000"),
            )
        self.assertIn("gst_rate", ctx.exception.errors)


class ExpenseNumberingTests(TestCase):
    def setUp(self) -> None:
        self.company = Company.objects.create(name="Numbering Co")

    def test_first_number_uses_company_prefix(self) -> None:
        self.assertEqual(generate_expense_number(self.company), "EXP-0001")

    def test_numbers_increment_and_never_reuse_a_gap_left_by_a_deleted_draft(self) -> None:
        category = ExpenseCategory.objects.get(company=self.company, name="Rent")
        first = Expense.objects.create(
            company=self.company,
            expense_number=generate_expense_number(self.company),
            expense_date=timezone.localdate(),
            category=category,
            amount=Decimal("100"),
        )
        Expense.objects.create(
            company=self.company,
            expense_number=generate_expense_number(self.company),
            expense_date=timezone.localdate(),
            category=category,
            amount=Decimal("100"),
        )
        first.delete()
        # Deleting the lower-numbered draft must not cause its number to be
        # reused — the next number is derived from the highest surviving
        # sequence (EXP-0002), not a row count.
        self.assertEqual(generate_expense_number(self.company), "EXP-0003")

    def test_custom_prefix_is_respected(self) -> None:
        self.company.expense_prefix = "EX-"
        self.company.save(update_fields=["expense_prefix"])
        self.assertEqual(generate_expense_number(self.company), "EX-0001")


class LifecycleTests(TestCase):
    def setUp(self) -> None:
        self.company = Company.objects.create(name="Lifecycle Co")
        self.user = User.objects.create_user(
            email="owner@lifecycle.test", password="Str0ng-Passw0rd!", company=self.company
        )
        self.category = ExpenseCategory.objects.get(company=self.company, name="Electricity")
        from apps.banking.models import BankAccount

        self.cash_account = BankAccount.objects.create(
            company=self.company, account_name="Cash in Hand", account_type=BankAccount.AccountType.CASH
        )

    def _create_draft(self, **overrides) -> Expense:
        defaults = dict(
            company=self.company,
            expense_number=generate_expense_number(self.company),
            expense_date=timezone.localdate(),
            category=self.category,
            amount=Decimal("8000"),
            payment_mode=Expense.PaymentMode.CASH,
            bank_account=self.cash_account,
            created_by=self.user,
        )
        defaults.update(overrides)
        expense = Expense(**defaults)
        expense.save()
        from apps.expenses.services import apply_calculated_totals

        apply_calculated_totals(expense)
        return expense

    def test_record_moves_draft_to_recorded(self) -> None:
        expense = self._create_draft()
        record_expense(expense)
        self.assertEqual(expense.status, Expense.Status.RECORDED)

    def test_record_rejects_non_draft(self) -> None:
        expense = self._create_draft()
        record_expense(expense)
        with self.assertRaises(ExpenseCalculationError):
            record_expense(expense)

    def test_cancel_requires_recorded_status(self) -> None:
        expense = self._create_draft()
        with self.assertRaises(ExpenseCalculationError):
            cancel_expense(expense)

    def test_cancel_moves_recorded_to_cancelled(self) -> None:
        expense = self._create_draft()
        record_expense(expense)
        cancel_expense(expense)
        self.assertEqual(expense.status, Expense.Status.CANCELLED)

    def test_cancel_twice_rejected(self) -> None:
        expense = self._create_draft()
        record_expense(expense)
        cancel_expense(expense)
        with self.assertRaises(ExpenseCalculationError):
            cancel_expense(expense)

    def test_duplicate_creates_new_draft_with_new_number(self) -> None:
        expense = self._create_draft(reference_number="REF-1", notes="Original")
        record_expense(expense)

        duplicate = duplicate_expense(expense, created_by=self.user)

        self.assertNotEqual(duplicate.id, expense.id)
        self.assertNotEqual(duplicate.expense_number, expense.expense_number)
        self.assertEqual(duplicate.status, Expense.Status.DRAFT)
        self.assertEqual(duplicate.amount, expense.amount)
        self.assertEqual(duplicate.category_id, expense.category_id)
        self.assertEqual(duplicate.reference_number, expense.reference_number)
        self.assertEqual(duplicate.notes, expense.notes)
        self.assertEqual(duplicate.total_amount, expense.total_amount)


class CategoryTests(TestCase):
    def setUp(self) -> None:
        self.company = Company.objects.create(name="Category Co")

    def test_default_categories_seeded_on_company_creation(self) -> None:
        categories = list(
            ExpenseCategory.objects.filter(company=self.company).values_list("name", flat=True)
        )
        self.assertIn("Electricity", categories)
        self.assertIn("Rent", categories)
        self.assertGreaterEqual(len(categories), 10)

    def test_ensure_default_categories_is_idempotent(self) -> None:
        before = ExpenseCategory.objects.filter(company=self.company).count()
        ensure_default_expense_categories(self.company)
        after = ExpenseCategory.objects.filter(company=self.company).count()
        self.assertEqual(before, after)

    def test_ensure_default_categories_never_touches_a_company_with_custom_categories(self) -> None:
        other = Company.objects.create(name="Custom Categories Co")
        other.expense_categories.all().delete()
        other.expense_categories.create(name="My Only Category")

        ensure_default_expense_categories(other)

        self.assertEqual(other.expense_categories.count(), 1)

    def test_category_in_use_false_when_unreferenced(self) -> None:
        category = self.company.expense_categories.create(name="Unused")
        self.assertFalse(category_in_use(category))

    def test_category_in_use_true_when_referenced_by_expense(self) -> None:
        category = ExpenseCategory.objects.get(company=self.company, name="Rent")
        Expense.objects.create(
            company=self.company,
            expense_number=generate_expense_number(self.company),
            expense_date=timezone.localdate(),
            category=category,
            amount=Decimal("500"),
        )
        self.assertTrue(category_in_use(category))

    def test_same_category_name_allowed_in_different_companies(self) -> None:
        other = Company.objects.create(name="Another Category Co")
        # Both companies get "Electricity" from the default seed — this
        # must not violate the (company, name) unique constraint.
        self.assertTrue(
            ExpenseCategory.objects.filter(company=self.company, name="Electricity").exists()
        )
        self.assertTrue(ExpenseCategory.objects.filter(company=other, name="Electricity").exists())

    def test_duplicate_category_within_company_rejected_at_db_level(self) -> None:
        from django.db import IntegrityError, transaction

        with self.assertRaises(IntegrityError), transaction.atomic():
            ExpenseCategory.objects.create(company=self.company, name="Electricity")


class PartyRestrictionTests(TestCase):
    """
    party_type restriction itself is enforced in the serializer (see
    test_expense_api.py) — this just confirms the model layer allows a
    null party and a SUPPLIER/BOTH party equally, per spec §6.
    """

    def setUp(self) -> None:
        self.company = Company.objects.create(name="Party Co")
        self.category = ExpenseCategory.objects.get(company=self.company, name="Rent")

    def test_expense_without_party_is_valid(self) -> None:
        expense = Expense.objects.create(
            company=self.company,
            expense_number=generate_expense_number(self.company),
            expense_date=timezone.localdate(),
            category=self.category,
            party=None,
            amount=Decimal("100"),
        )
        self.assertIsNone(expense.party)

    def test_expense_with_supplier_party_is_valid(self) -> None:
        supplier = Party.objects.create(
            company=self.company, name="ABC Repairs", party_type=Party.PartyType.SUPPLIER
        )
        expense = Expense.objects.create(
            company=self.company,
            expense_number=generate_expense_number(self.company),
            expense_date=timezone.localdate(),
            category=self.category,
            party=supplier,
            amount=Decimal("100"),
        )
        self.assertEqual(expense.party_id, supplier.id)
