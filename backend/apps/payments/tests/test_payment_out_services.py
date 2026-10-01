"""
Service-layer tests for Payment Out — allocation validation, lifecycle
transitions, and (critically) that paying/cancelling a payment updates the
affected Purchase Bill's paid_amount/status correctly, via the single
shared ``apps.purchases.services.recalculate_paid_amount`` function.

Uses the real Django ORM (not SimpleTestCase) since these functions touch
the database, but bypasses the HTTP layer — see test_payment_out_api.py
for the end-to-end API tests. Mirrors test_services.py (Payment In)
closely.
"""

from decimal import Decimal

from django.test import TestCase
from django.utils import timezone

from apps.companies.models import Company
from apps.items.models import Item, ItemCategory, Unit
from apps.parties.models import Party
from apps.payments import services as payment_services
from apps.payments.models import PaymentOut
from apps.purchases import services as purchase_services
from apps.purchases.models import PurchaseBill
from apps.users.models import User


class PaymentOutServiceTestCase(TestCase):
    def setUp(self) -> None:
        self.company = Company.objects.create(name="Munshi Test Co")
        self.other_company = Company.objects.create(name="Another Co")

        self.user = User.objects.create_user(
            email="owner@example.com",
            password="Str0ng-Passw0rd!",
            name="Business Owner",
            company=self.company,
        )

        self.supplier = Party.objects.create(
            company=self.company, name="ABC Textile", party_type=Party.PartyType.SUPPLIER
        )
        self.other_supplier = Party.objects.create(
            company=self.company, name="XYZ Fabrics", party_type=Party.PartyType.SUPPLIER
        )
        self.other_company_supplier = Party.objects.create(
            company=self.other_company,
            name="Other Co Supplier",
            party_type=Party.PartyType.SUPPLIER,
        )

        self.category = ItemCategory.objects.get(company=self.company, name="Chundadi")
        self.unit = Unit.objects.get(company=self.company, name="Piece")
        self.item = Item.objects.create(
            company=self.company,
            name="Cotton Fabric",
            item_type=Item.ItemType.MATERIAL,
            category=self.category,
            unit=self.unit,
            purchase_price=Decimal("50.00"),
        )

        self.today = timezone.localdate()

    # -- fixtures ----------------------------------------------------------

    def _create_finalized_bill(
        self, *, party: Party, total_amount: Decimal, due_date=None
    ) -> PurchaseBill:
        """A real, finalized bill with an exact total_amount (NO_TAX, one line)."""
        bill = PurchaseBill.objects.create(
            company=self.company,
            bill_number=purchase_services.generate_bill_number(self.company),
            party=party,
            bill_date=self.today,
            due_date=due_date or self.today,
            tax_mode=PurchaseBill.TaxMode.NO_TAX,
            created_by=self.user,
        )
        purchase_services.apply_calculated_items(
            bill,
            [
                {
                    "item_id": self.item.id,
                    "item_name": self.item.name,
                    "item_code": self.item.item_code,
                    "hsn_sac": self.item.hsn_sac,
                    "unit_name": self.unit.name,
                    "description": "",
                    "quantity": Decimal("1"),
                    "rate": total_amount,
                    "discount_type": "PERCENTAGE",
                    "discount_value": Decimal("0"),
                    "gst_rate": Decimal("0"),
                }
            ],
        )
        purchase_services.finalize_bill(bill)
        bill.refresh_from_db()
        return bill

    def _create_and_pay(
        self, *, party: Party, amount: Decimal, allocations: list[dict]
    ) -> PaymentOut:
        payment = payment_services.create_payment_out(
            company=self.company,
            created_by=self.user,
            party=party,
            payment_date=self.today,
            amount=amount,
            payment_mode=PaymentOut.PaymentMode.OTHER,
            reference_number="",
            notes="",
            allocations=allocations,
        )
        return payment_services.pay_payment_out(payment)

    # -- numbering -----------------------------------------------------------

    def test_payment_numbers_are_sequential(self) -> None:
        first = payment_services.create_payment_out(
            company=self.company,
            created_by=self.user,
            party=self.supplier,
            payment_date=self.today,
            amount=Decimal("100"),
            payment_mode=PaymentOut.PaymentMode.OTHER,
            reference_number="",
            notes="",
            allocations=[],
        )
        second = payment_services.create_payment_out(
            company=self.company,
            created_by=self.user,
            party=self.supplier,
            payment_date=self.today,
            amount=Decimal("100"),
            payment_mode=PaymentOut.PaymentMode.OTHER,
            reference_number="",
            notes="",
            allocations=[],
        )
        self.assertEqual(first.payment_number, "PO-0001")
        self.assertEqual(second.payment_number, "PO-0002")

    def test_payment_numbers_independent_per_company(self) -> None:
        payment_services.create_payment_out(
            company=self.company,
            created_by=self.user,
            party=self.supplier,
            payment_date=self.today,
            amount=Decimal("100"),
            payment_mode=PaymentOut.PaymentMode.OTHER,
            reference_number="",
            notes="",
            allocations=[],
        )
        other = payment_services.create_payment_out(
            company=self.other_company,
            created_by=self.user,
            party=self.other_company_supplier,
            payment_date=self.today,
            amount=Decimal("100"),
            payment_mode=PaymentOut.PaymentMode.OTHER,
            reference_number="",
            notes="",
            allocations=[],
        )
        self.assertEqual(other.payment_number, "PO-0001")

    # -- drafts / advances -----------------------------------------------------

    def test_create_draft_payment_with_no_allocations_is_a_pure_advance(self) -> None:
        payment = payment_services.create_payment_out(
            company=self.company,
            created_by=self.user,
            party=self.supplier,
            payment_date=self.today,
            amount=Decimal("25000"),
            payment_mode=PaymentOut.PaymentMode.OTHER,
            reference_number="",
            notes="",
            allocations=[],
        )
        self.assertEqual(payment.status, PaymentOut.Status.DRAFT)
        self.assertEqual(payment.allocated_amount, Decimal("0.00"))
        self.assertEqual(payment.unallocated_amount, Decimal("25000.00"))

    def test_draft_allocation_does_not_affect_bill_until_paid(self) -> None:
        bill = self._create_finalized_bill(party=self.supplier, total_amount=Decimal("50000"))
        payment_services.create_payment_out(
            company=self.company,
            created_by=self.user,
            party=self.supplier,
            payment_date=self.today,
            amount=Decimal("20000"),
            payment_mode=PaymentOut.PaymentMode.OTHER,
            reference_number="",
            notes="",
            allocations=[{"purchase_bill": bill, "amount": Decimal("20000")}],
        )
        bill.refresh_from_db()
        self.assertEqual(bill.paid_amount, Decimal("0.00"))
        self.assertEqual(purchase_services.display_status(bill), PurchaseBill.Status.UNPAID)

    # -- pay / partial-full flows ----------------------------------------------

    def test_pay_partial_payment_marks_bill_partially_paid(self) -> None:
        bill = self._create_finalized_bill(party=self.supplier, total_amount=Decimal("50000"))
        self._create_and_pay(
            party=self.supplier,
            amount=Decimal("20000"),
            allocations=[{"purchase_bill": bill, "amount": Decimal("20000")}],
        )
        bill.refresh_from_db()
        self.assertEqual(bill.paid_amount, Decimal("20000.00"))
        self.assertEqual(bill.balance_amount, Decimal("30000.00"))
        self.assertEqual(purchase_services.display_status(bill), PurchaseBill.Status.PARTIALLY_PAID)

    def test_pay_full_payment_marks_bill_paid(self) -> None:
        bill = self._create_finalized_bill(party=self.supplier, total_amount=Decimal("50000"))
        self._create_and_pay(
            party=self.supplier,
            amount=Decimal("50000"),
            allocations=[{"purchase_bill": bill, "amount": Decimal("50000")}],
        )
        bill.refresh_from_db()
        self.assertEqual(bill.paid_amount, Decimal("50000.00"))
        self.assertEqual(bill.balance_amount, Decimal("0.00"))
        self.assertEqual(purchase_services.display_status(bill), PurchaseBill.Status.PAID)

    def test_pay_second_partial_payment_completes_bill(self) -> None:
        bill = self._create_finalized_bill(party=self.supplier, total_amount=Decimal("50000"))
        self._create_and_pay(
            party=self.supplier,
            amount=Decimal("40000"),
            allocations=[{"purchase_bill": bill, "amount": Decimal("40000")}],
        )
        self._create_and_pay(
            party=self.supplier,
            amount=Decimal("10000"),
            allocations=[{"purchase_bill": bill, "amount": Decimal("10000")}],
        )
        bill.refresh_from_db()
        self.assertEqual(bill.paid_amount, Decimal("50000.00"))
        self.assertEqual(purchase_services.display_status(bill), PurchaseBill.Status.PAID)

    def test_pay_payment_across_multiple_bills(self) -> None:
        """
        The exact spec §47 scenario: Payment Out #2 (Rs.50,000) allocated
        across PB-001 (Rs.10,000 remaining), PB-002 (Rs.30,000), PB-003
        (Rs.10,000 of Rs.20,000).
        """
        pb1 = self._create_finalized_bill(party=self.supplier, total_amount=Decimal("50000"))
        pb2 = self._create_finalized_bill(party=self.supplier, total_amount=Decimal("30000"))
        pb3 = self._create_finalized_bill(party=self.supplier, total_amount=Decimal("20000"))

        # Payment Out #1: Rs.40,000 -> PB-001.
        self._create_and_pay(
            party=self.supplier,
            amount=Decimal("40000"),
            allocations=[{"purchase_bill": pb1, "amount": Decimal("40000")}],
        )
        pb1.refresh_from_db()
        self.assertEqual(pb1.paid_amount, Decimal("40000.00"))
        self.assertEqual(purchase_services.display_status(pb1), PurchaseBill.Status.PARTIALLY_PAID)

        # Payment Out #2: Rs.50,000 split across all three.
        payment2 = self._create_and_pay(
            party=self.supplier,
            amount=Decimal("50000"),
            allocations=[
                {"purchase_bill": pb1, "amount": Decimal("10000")},
                {"purchase_bill": pb2, "amount": Decimal("30000")},
                {"purchase_bill": pb3, "amount": Decimal("10000")},
            ],
        )

        pb1.refresh_from_db()
        pb2.refresh_from_db()
        pb3.refresh_from_db()
        self.assertEqual(pb1.paid_amount, Decimal("50000.00"))
        self.assertEqual(pb1.balance_amount, Decimal("0.00"))
        self.assertEqual(purchase_services.display_status(pb1), PurchaseBill.Status.PAID)

        self.assertEqual(pb2.paid_amount, Decimal("30000.00"))
        self.assertEqual(purchase_services.display_status(pb2), PurchaseBill.Status.PAID)

        self.assertEqual(pb3.paid_amount, Decimal("10000.00"))
        self.assertEqual(pb3.balance_amount, Decimal("10000.00"))
        self.assertEqual(purchase_services.display_status(pb3), PurchaseBill.Status.PARTIALLY_PAID)

        self.assertEqual(payment2.allocated_amount, Decimal("50000.00"))
        self.assertEqual(payment2.unallocated_amount, Decimal("0.00"))

    def test_unallocated_advance_payment_can_be_paid_with_no_bill(self) -> None:
        payment = self._create_and_pay(party=self.supplier, amount=Decimal("25000"), allocations=[])
        self.assertEqual(payment.status, PaymentOut.Status.PAID)
        self.assertEqual(payment.allocated_amount, Decimal("0.00"))
        self.assertEqual(payment.unallocated_amount, Decimal("25000.00"))

    def test_partial_allocation_leaves_a_clear_unallocated_remainder(self) -> None:
        bill = self._create_finalized_bill(party=self.supplier, total_amount=Decimal("50000"))
        payment = self._create_and_pay(
            party=self.supplier,
            amount=Decimal("30000"),
            allocations=[{"purchase_bill": bill, "amount": Decimal("20000")}],
        )
        self.assertEqual(payment.allocated_amount, Decimal("20000.00"))
        self.assertEqual(payment.unallocated_amount, Decimal("10000.00"))

    # -- cancellation ------------------------------------------------------

    def test_cancel_payment_reverts_bill_to_unpaid(self) -> None:
        bill = self._create_finalized_bill(party=self.supplier, total_amount=Decimal("50000"))
        payment = self._create_and_pay(
            party=self.supplier,
            amount=Decimal("20000"),
            allocations=[{"purchase_bill": bill, "amount": Decimal("20000")}],
        )
        payment_services.cancel_payment_out(payment)

        bill.refresh_from_db()
        self.assertEqual(bill.paid_amount, Decimal("0.00"))
        self.assertEqual(bill.balance_amount, Decimal("50000.00"))
        self.assertEqual(purchase_services.display_status(bill), PurchaseBill.Status.UNPAID)

    def test_cancel_payment_reverts_paid_bill_to_partially_paid(self) -> None:
        bill = self._create_finalized_bill(party=self.supplier, total_amount=Decimal("50000"))
        self._create_and_pay(
            party=self.supplier,
            amount=Decimal("30000"),
            allocations=[{"purchase_bill": bill, "amount": Decimal("30000")}],
        )
        second_payment = self._create_and_pay(
            party=self.supplier,
            amount=Decimal("20000"),
            allocations=[{"purchase_bill": bill, "amount": Decimal("20000")}],
        )
        bill.refresh_from_db()
        self.assertEqual(purchase_services.display_status(bill), PurchaseBill.Status.PAID)

        payment_services.cancel_payment_out(second_payment)
        bill.refresh_from_db()
        self.assertEqual(bill.paid_amount, Decimal("30000.00"))
        self.assertEqual(purchase_services.display_status(bill), PurchaseBill.Status.PARTIALLY_PAID)

    def test_cancelled_payment_allocations_are_kept_for_audit_but_dont_count(self) -> None:
        bill = self._create_finalized_bill(party=self.supplier, total_amount=Decimal("50000"))
        payment = self._create_and_pay(
            party=self.supplier,
            amount=Decimal("20000"),
            allocations=[{"purchase_bill": bill, "amount": Decimal("20000")}],
        )
        payment_services.cancel_payment_out(payment)

        payment.refresh_from_db()
        self.assertEqual(payment.allocations.count(), 1)
        self.assertEqual(payment.allocated_amount, Decimal("20000.00"))
        bill.refresh_from_db()
        self.assertEqual(bill.paid_amount, Decimal("0.00"))

    # -- overdue interplay ---------------------------------------------------

    def test_partially_paid_overdue_bill_still_shows_overdue(self) -> None:
        from datetime import timedelta

        overdue_bill = self._create_finalized_bill(
            party=self.supplier,
            total_amount=Decimal("50000"),
            due_date=self.today - timedelta(days=5),
        )
        self._create_and_pay(
            party=self.supplier,
            amount=Decimal("10000"),
            allocations=[{"purchase_bill": overdue_bill, "amount": Decimal("10000")}],
        )
        overdue_bill.refresh_from_db()
        self.assertEqual(
            purchase_services.display_status(overdue_bill), PurchaseBill.Status.OVERDUE
        )

    def test_fully_paid_bill_never_shows_overdue(self) -> None:
        from datetime import timedelta

        overdue_bill = self._create_finalized_bill(
            party=self.supplier,
            total_amount=Decimal("50000"),
            due_date=self.today - timedelta(days=5),
        )
        self._create_and_pay(
            party=self.supplier,
            amount=Decimal("50000"),
            allocations=[{"purchase_bill": overdue_bill, "amount": Decimal("50000")}],
        )
        overdue_bill.refresh_from_db()
        self.assertEqual(purchase_services.display_status(overdue_bill), PurchaseBill.Status.PAID)

    # -- allocation validation -------------------------------------------------

    def test_allocation_exceeding_bill_outstanding_is_rejected(self) -> None:
        bill = self._create_finalized_bill(party=self.supplier, total_amount=Decimal("10000"))
        with self.assertRaises(payment_services.PaymentValidationError):
            payment_services.create_payment_out(
                company=self.company,
                created_by=self.user,
                party=self.supplier,
                payment_date=self.today,
                amount=Decimal("15000"),
                payment_mode=PaymentOut.PaymentMode.OTHER,
                reference_number="",
                notes="",
                allocations=[{"purchase_bill": bill, "amount": Decimal("15000")}],
            )

    def test_negative_allocation_is_rejected(self) -> None:
        bill = self._create_finalized_bill(party=self.supplier, total_amount=Decimal("10000"))
        with self.assertRaises(payment_services.PaymentValidationError):
            payment_services.validate_out_allocations(
                party=self.supplier,
                amount=Decimal("100"),
                allocations=[{"purchase_bill": bill, "amount": Decimal("-5")}],
            )

    def test_allocation_total_exceeding_payment_amount_is_rejected(self) -> None:
        pb1 = self._create_finalized_bill(party=self.supplier, total_amount=Decimal("10000"))
        pb2 = self._create_finalized_bill(party=self.supplier, total_amount=Decimal("10000"))
        with self.assertRaises(payment_services.PaymentValidationError):
            payment_services.validate_out_allocations(
                party=self.supplier,
                amount=Decimal("10000"),
                allocations=[
                    {"purchase_bill": pb1, "amount": Decimal("6000")},
                    {"purchase_bill": pb2, "amount": Decimal("5000")},
                ],
            )

    def test_valid_multi_bill_split_within_payment_amount_succeeds(self) -> None:
        pb1 = self._create_finalized_bill(party=self.supplier, total_amount=Decimal("25000"))
        pb2 = self._create_finalized_bill(party=self.supplier, total_amount=Decimal("30000"))
        pb3 = self._create_finalized_bill(party=self.supplier, total_amount=Decimal("20000"))
        validated = payment_services.validate_out_allocations(
            party=self.supplier,
            amount=Decimal("75000"),
            allocations=[
                {"purchase_bill": pb1, "amount": Decimal("25000")},
                {"purchase_bill": pb2, "amount": Decimal("30000")},
                {"purchase_bill": pb3, "amount": Decimal("20000")},
            ],
        )
        self.assertEqual(len(validated), 3)

    def test_allocation_against_fully_paid_bill_is_rejected(self) -> None:
        bill = self._create_finalized_bill(party=self.supplier, total_amount=Decimal("10000"))
        self._create_and_pay(
            party=self.supplier,
            amount=Decimal("10000"),
            allocations=[{"purchase_bill": bill, "amount": Decimal("10000")}],
        )
        bill.refresh_from_db()
        with self.assertRaises(payment_services.PaymentValidationError):
            payment_services.validate_out_allocations(
                party=self.supplier,
                amount=Decimal("100"),
                allocations=[{"purchase_bill": bill, "amount": Decimal("100")}],
            )

    def test_allocation_against_cancelled_bill_is_rejected(self) -> None:
        bill = self._create_finalized_bill(party=self.supplier, total_amount=Decimal("10000"))
        purchase_services.cancel_bill(bill)
        with self.assertRaises(payment_services.PaymentValidationError):
            payment_services.validate_out_allocations(
                party=self.supplier,
                amount=Decimal("100"),
                allocations=[{"purchase_bill": bill, "amount": Decimal("100")}],
            )

    def test_allocation_against_draft_bill_is_rejected(self) -> None:
        draft_bill = PurchaseBill.objects.create(
            company=self.company,
            bill_number=purchase_services.generate_bill_number(self.company),
            party=self.supplier,
            bill_date=self.today,
            due_date=self.today,
            tax_mode=PurchaseBill.TaxMode.NO_TAX,
        )
        with self.assertRaises(payment_services.PaymentValidationError):
            payment_services.validate_out_allocations(
                party=self.supplier,
                amount=Decimal("100"),
                allocations=[{"purchase_bill": draft_bill, "amount": Decimal("100")}],
            )

    def test_allocation_against_wrong_party_bill_is_rejected(self) -> None:
        bill = self._create_finalized_bill(party=self.other_supplier, total_amount=Decimal("10000"))
        with self.assertRaises(payment_services.PaymentValidationError):
            payment_services.validate_out_allocations(
                party=self.supplier,
                amount=Decimal("100"),
                allocations=[{"purchase_bill": bill, "amount": Decimal("100")}],
            )

    def test_duplicate_bill_in_one_payment_is_rejected(self) -> None:
        bill = self._create_finalized_bill(party=self.supplier, total_amount=Decimal("10000"))
        with self.assertRaises(payment_services.PaymentValidationError):
            payment_services.validate_out_allocations(
                party=self.supplier,
                amount=Decimal("10000"),
                allocations=[
                    {"purchase_bill": bill, "amount": Decimal("5000")},
                    {"purchase_bill": bill, "amount": Decimal("5000")},
                ],
            )

    def test_zero_or_negative_payment_amount_is_rejected(self) -> None:
        with self.assertRaises(payment_services.PaymentValidationError):
            payment_services.validate_out_allocations(
                party=self.supplier, amount=Decimal("0"), allocations=[]
            )
        with self.assertRaises(payment_services.PaymentValidationError):
            payment_services.validate_out_allocations(
                party=self.supplier, amount=Decimal("-10"), allocations=[]
            )

    def test_pay_requires_draft_status(self) -> None:
        payment = self._create_and_pay(party=self.supplier, amount=Decimal("100"), allocations=[])
        with self.assertRaises(payment_services.PaymentValidationError):
            payment_services.pay_payment_out(payment)

    def test_cancel_requires_paid_status(self) -> None:
        payment = payment_services.create_payment_out(
            company=self.company,
            created_by=self.user,
            party=self.supplier,
            payment_date=self.today,
            amount=Decimal("100"),
            payment_mode=PaymentOut.PaymentMode.OTHER,
            reference_number="",
            notes="",
            allocations=[],
        )
        with self.assertRaises(payment_services.PaymentValidationError):
            payment_services.cancel_payment_out(payment)
