"""
Service-layer tests for Payment In — allocation validation, lifecycle
transitions, and (critically) that receiving/cancelling a payment updates
the affected Sales Invoice's paid_amount/status correctly, via the single
shared ``apps.sales.services.recalculate_paid_amount`` function.

Uses the real Django ORM (not SimpleTestCase) since these functions touch
the database, but bypasses the HTTP layer — see test_payment_api.py for
the end-to-end API tests.
"""

from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone

from apps.companies.models import Company
from apps.items.models import Item, ItemCategory, Unit
from apps.parties.models import Party
from apps.payments import services as payment_services
from apps.payments.models import PaymentIn
from apps.sales import services as sales_services
from apps.sales.models import SalesInvoice
from apps.users.models import User


class PaymentServiceTestCase(TestCase):
    def setUp(self) -> None:
        self.company = Company.objects.create(name="Munshi Test Co")
        self.other_company = Company.objects.create(name="Another Co")

        self.user = User.objects.create_user(
            email="owner@example.com",
            password="Str0ng-Passw0rd!",
            name="Business Owner",
            company=self.company,
        )

        self.customer = Party.objects.create(
            company=self.company, name="ABC Sarees", party_type=Party.PartyType.CUSTOMER
        )
        self.other_customer = Party.objects.create(
            company=self.company, name="XYZ Sarees", party_type=Party.PartyType.CUSTOMER
        )
        self.other_company_customer = Party.objects.create(
            company=self.other_company,
            name="Other Co Customer",
            party_type=Party.PartyType.CUSTOMER,
        )

        self.category = ItemCategory.objects.get(company=self.company, name="Chundadi")
        self.unit = Unit.objects.get(company=self.company, name="Piece")
        self.item = Item.objects.create(
            company=self.company,
            name="Chundadi",
            item_type=Item.ItemType.PRODUCT,
            category=self.category,
            unit=self.unit,
            sale_price=Decimal("50.00"),
        )

        self.today = timezone.localdate()

    # -- fixtures ----------------------------------------------------------

    def _create_finalized_invoice(
        self, *, party: Party, grand_total: Decimal, due_date=None
    ) -> SalesInvoice:
        """A real, finalized invoice with an exact grand_total (NO_TAX, one line)."""
        invoice = SalesInvoice.objects.create(
            company=self.company,
            invoice_number=sales_services.generate_invoice_number(self.company),
            party=party,
            invoice_date=self.today,
            due_date=due_date or self.today,
            tax_mode=SalesInvoice.TaxMode.NO_TAX,
            created_by=self.user,
        )
        sales_services.apply_calculated_items(
            invoice,
            [
                {
                    "item_id": self.item.id,
                    "item_name": self.item.name,
                    "item_code": self.item.item_code,
                    "hsn_sac": self.item.hsn_sac,
                    "unit": self.unit.name,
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

    def _create_and_receive(
        self, *, party: Party, amount: Decimal, allocations: list[dict]
    ) -> PaymentIn:
        payment = payment_services.create_payment_in(
            company=self.company,
            created_by=self.user,
            party=party,
            payment_date=self.today,
            amount=amount,
            payment_mode=PaymentIn.PaymentMode.OTHER,
            reference_number="",
            notes="",
            allocations=allocations,
        )
        return payment_services.receive_payment_in(payment)

    # -- numbering -----------------------------------------------------------

    def test_payment_numbers_are_sequential(self) -> None:
        first = payment_services.generate_payment_number(self.company)
        PaymentIn.objects.create(
            company=self.company,
            payment_number=first,
            party=self.customer,
            payment_date=self.today,
            amount=Decimal("100.00"),
        )
        second = payment_services.generate_payment_number(self.company)
        self.assertEqual(first, "PIN-0001")
        self.assertEqual(second, "PIN-0002")

    def test_payment_numbers_independent_per_company(self) -> None:
        self.assertEqual(payment_services.generate_payment_number(self.company), "PIN-0001")
        self.assertEqual(payment_services.generate_payment_number(self.other_company), "PIN-0001")

    # -- draft creation / advance payments -----------------------------------

    def test_create_draft_payment_with_no_allocations_is_a_pure_advance(self) -> None:
        payment = payment_services.create_payment_in(
            company=self.company,
            created_by=self.user,
            party=self.other_customer,
            payment_date=self.today,
            amount=Decimal("30000.00"),
            payment_mode=PaymentIn.PaymentMode.OTHER,
            reference_number="",
            notes="",
            allocations=[],
        )
        self.assertEqual(payment.status, PaymentIn.Status.DRAFT)
        self.assertEqual(payment.allocated_amount, Decimal("0.00"))
        self.assertEqual(payment.unallocated_amount, Decimal("30000.00"))

    def test_draft_allocation_does_not_affect_invoice_until_received(self) -> None:
        invoice = self._create_finalized_invoice(party=self.customer, grand_total=Decimal("50000"))
        payment_services.create_payment_in(
            company=self.company,
            created_by=self.user,
            party=self.customer,
            payment_date=self.today,
            amount=Decimal("20000.00"),
            payment_mode=PaymentIn.PaymentMode.OTHER,
            reference_number="",
            notes="",
            allocations=[{"invoice": invoice, "amount": Decimal("20000.00")}],
        )
        invoice.refresh_from_db()
        self.assertEqual(invoice.paid_amount, Decimal("0.00"))
        self.assertEqual(invoice.status, SalesInvoice.Status.UNPAID)

    # -- receiving -> invoice status transitions -----------------------------

    def test_receive_partial_payment_marks_invoice_partially_paid(self) -> None:
        invoice = self._create_finalized_invoice(party=self.customer, grand_total=Decimal("50000"))
        self._create_and_receive(
            party=self.customer,
            amount=Decimal("20000.00"),
            allocations=[{"invoice": invoice, "amount": Decimal("20000.00")}],
        )
        invoice.refresh_from_db()
        self.assertEqual(invoice.paid_amount, Decimal("20000.00"))
        self.assertEqual(invoice.balance_amount, Decimal("30000.00"))
        self.assertEqual(invoice.status, SalesInvoice.Status.PARTIALLY_PAID)

    def test_receive_full_payment_marks_invoice_paid(self) -> None:
        invoice = self._create_finalized_invoice(party=self.customer, grand_total=Decimal("50000"))
        self._create_and_receive(
            party=self.customer,
            amount=Decimal("50000.00"),
            allocations=[{"invoice": invoice, "amount": Decimal("50000.00")}],
        )
        invoice.refresh_from_db()
        self.assertEqual(invoice.paid_amount, Decimal("50000.00"))
        self.assertEqual(invoice.balance_amount, Decimal("0.00"))
        self.assertEqual(invoice.status, SalesInvoice.Status.PAID)

    def test_receive_second_partial_payment_completes_invoice(self) -> None:
        invoice = self._create_finalized_invoice(party=self.customer, grand_total=Decimal("50000"))
        self._create_and_receive(
            party=self.customer,
            amount=Decimal("20000.00"),
            allocations=[{"invoice": invoice, "amount": Decimal("20000.00")}],
        )
        invoice.refresh_from_db()
        self._create_and_receive(
            party=self.customer,
            amount=Decimal("30000.00"),
            allocations=[{"invoice": invoice, "amount": Decimal("30000.00")}],
        )
        invoice.refresh_from_db()
        self.assertEqual(invoice.paid_amount, Decimal("50000.00"))
        self.assertEqual(invoice.balance_amount, Decimal("0.00"))
        self.assertEqual(invoice.status, SalesInvoice.Status.PAID)

    def test_receive_payment_across_multiple_invoices(self) -> None:
        """docs/PAYMENT_IN_MODULE.md worked example: ₹60,000 split across two invoices."""
        inv_001 = self._create_finalized_invoice(party=self.customer, grand_total=Decimal("50000"))
        inv_002 = self._create_finalized_invoice(party=self.customer, grand_total=Decimal("25000"))

        payment = self._create_and_receive(
            party=self.customer,
            amount=Decimal("60000.00"),
            allocations=[
                {"invoice": inv_001, "amount": Decimal("50000.00")},
                {"invoice": inv_002, "amount": Decimal("10000.00")},
            ],
        )

        self.assertEqual(payment.allocated_amount, Decimal("60000.00"))
        self.assertEqual(payment.unallocated_amount, Decimal("0.00"))

        inv_001.refresh_from_db()
        inv_002.refresh_from_db()
        self.assertEqual(inv_001.paid_amount, Decimal("50000.00"))
        self.assertEqual(inv_001.balance_amount, Decimal("0.00"))
        self.assertEqual(inv_001.status, SalesInvoice.Status.PAID)

        self.assertEqual(inv_002.paid_amount, Decimal("10000.00"))
        self.assertEqual(inv_002.balance_amount, Decimal("15000.00"))
        self.assertEqual(inv_002.status, SalesInvoice.Status.PARTIALLY_PAID)

    def test_unallocated_advance_payment_can_be_received_with_no_invoice(self) -> None:
        """docs/PAYMENT_IN_MODULE.md worked example: a pure customer advance."""
        payment = self._create_and_receive(
            party=self.other_customer, amount=Decimal("30000.00"), allocations=[]
        )
        self.assertEqual(payment.status, PaymentIn.Status.RECEIVED)
        self.assertEqual(payment.allocated_amount, Decimal("0.00"))
        self.assertEqual(payment.unallocated_amount, Decimal("30000.00"))

    def test_partial_allocation_leaves_a_clear_unallocated_remainder(self) -> None:
        invoice = self._create_finalized_invoice(party=self.customer, grand_total=Decimal("50000"))
        payment = self._create_and_receive(
            party=self.customer,
            amount=Decimal("30000.00"),
            allocations=[{"invoice": invoice, "amount": Decimal("20000.00")}],
        )
        self.assertEqual(payment.allocated_amount, Decimal("20000.00"))
        self.assertEqual(payment.unallocated_amount, Decimal("10000.00"))

    # -- cancellation reverses invoice state ----------------------------------

    def test_cancel_payment_reverts_invoice_to_unpaid(self) -> None:
        """docs/PAYMENT_IN_MODULE.md worked example: cancel a ₹20,000 partial payment."""
        invoice = self._create_finalized_invoice(party=self.customer, grand_total=Decimal("50000"))
        payment = self._create_and_receive(
            party=self.customer,
            amount=Decimal("20000.00"),
            allocations=[{"invoice": invoice, "amount": Decimal("20000.00")}],
        )
        invoice.refresh_from_db()
        self.assertEqual(invoice.status, SalesInvoice.Status.PARTIALLY_PAID)

        payment_services.cancel_payment_in(payment)

        invoice.refresh_from_db()
        self.assertEqual(invoice.paid_amount, Decimal("0.00"))
        self.assertEqual(invoice.balance_amount, Decimal("50000.00"))
        self.assertEqual(invoice.status, SalesInvoice.Status.UNPAID)

    def test_cancel_payment_reverts_paid_invoice_to_partially_paid(self) -> None:
        invoice = self._create_finalized_invoice(party=self.customer, grand_total=Decimal("50000"))
        self._create_and_receive(
            party=self.customer,
            amount=Decimal("30000.00"),
            allocations=[{"invoice": invoice, "amount": Decimal("30000.00")}],
        )
        second_payment = self._create_and_receive(
            party=self.customer,
            amount=Decimal("20000.00"),
            allocations=[{"invoice": invoice, "amount": Decimal("20000.00")}],
        )
        invoice.refresh_from_db()
        self.assertEqual(invoice.status, SalesInvoice.Status.PAID)

        payment_services.cancel_payment_in(second_payment)

        invoice.refresh_from_db()
        self.assertEqual(invoice.paid_amount, Decimal("30000.00"))
        self.assertEqual(invoice.status, SalesInvoice.Status.PARTIALLY_PAID)

    def test_cancelled_payment_allocations_are_kept_for_audit_but_dont_count(self) -> None:
        invoice = self._create_finalized_invoice(party=self.customer, grand_total=Decimal("50000"))
        payment = self._create_and_receive(
            party=self.customer,
            amount=Decimal("20000.00"),
            allocations=[{"invoice": invoice, "amount": Decimal("20000.00")}],
        )
        payment_services.cancel_payment_in(payment)
        payment.refresh_from_db()
        # The allocation row itself still exists (audit trail)...
        self.assertEqual(payment.allocations.count(), 1)
        self.assertEqual(payment.allocated_amount, Decimal("20000.00"))
        # ...but no longer counts toward the invoice.
        invoice.refresh_from_db()
        self.assertEqual(invoice.paid_amount, Decimal("0.00"))

    # -- overdue interaction ---------------------------------------------------

    def test_partially_paid_overdue_invoice_still_shows_overdue(self) -> None:
        invoice = self._create_finalized_invoice(
            party=self.customer,
            grand_total=Decimal("50000"),
            due_date=self.today - timedelta(days=5),
        )
        self._create_and_receive(
            party=self.customer,
            amount=Decimal("10000.00"),
            allocations=[{"invoice": invoice, "amount": Decimal("10000.00")}],
        )
        invoice.refresh_from_db()
        self.assertEqual(sales_services.display_status(invoice), SalesInvoice.Status.OVERDUE)

    def test_fully_paid_invoice_never_shows_overdue(self) -> None:
        invoice = self._create_finalized_invoice(
            party=self.customer,
            grand_total=Decimal("50000"),
            due_date=self.today - timedelta(days=5),
        )
        self._create_and_receive(
            party=self.customer,
            amount=Decimal("50000.00"),
            allocations=[{"invoice": invoice, "amount": Decimal("50000.00")}],
        )
        invoice.refresh_from_db()
        self.assertEqual(sales_services.display_status(invoice), SalesInvoice.Status.PAID)

    # -- allocation validation -------------------------------------------------

    def test_allocation_exceeding_invoice_outstanding_is_rejected(self) -> None:
        invoice = self._create_finalized_invoice(party=self.customer, grand_total=Decimal("7000"))
        with self.assertRaises(payment_services.PaymentValidationError) as ctx:
            payment_services.validate_allocations(
                party=self.customer,
                amount=Decimal("8000"),
                allocations=[{"invoice": invoice, "amount": Decimal("8000")}],
            )
        self.assertIn("allocations.0.amount", ctx.exception.errors)

    def test_negative_allocation_is_rejected(self) -> None:
        invoice = self._create_finalized_invoice(party=self.customer, grand_total=Decimal("7000"))
        with self.assertRaises(payment_services.PaymentValidationError):
            payment_services.validate_allocations(
                party=self.customer,
                amount=Decimal("7000"),
                allocations=[{"invoice": invoice, "amount": Decimal("-100")}],
            )

    def test_allocation_total_exceeding_payment_amount_is_rejected(self) -> None:
        inv_001 = self._create_finalized_invoice(party=self.customer, grand_total=Decimal("7000"))
        inv_002 = self._create_finalized_invoice(party=self.customer, grand_total=Decimal("5000"))
        with self.assertRaises(payment_services.PaymentValidationError) as ctx:
            payment_services.validate_allocations(
                party=self.customer,
                amount=Decimal("9000"),
                allocations=[
                    {"invoice": inv_001, "amount": Decimal("7000")},
                    {"invoice": inv_002, "amount": Decimal("3000")},
                ],
            )
        self.assertIn("allocations", ctx.exception.errors)

    def test_valid_multi_invoice_split_within_payment_amount_succeeds(self) -> None:
        inv_001 = self._create_finalized_invoice(party=self.customer, grand_total=Decimal("7000"))
        inv_002 = self._create_finalized_invoice(party=self.customer, grand_total=Decimal("5000"))
        validated = payment_services.validate_allocations(
            party=self.customer,
            amount=Decimal("10000"),
            allocations=[
                {"invoice": inv_001, "amount": Decimal("7000")},
                {"invoice": inv_002, "amount": Decimal("3000")},
            ],
        )
        self.assertEqual(len(validated), 2)

    def test_allocation_against_fully_paid_invoice_is_rejected(self) -> None:
        invoice = self._create_finalized_invoice(party=self.customer, grand_total=Decimal("5000"))
        self._create_and_receive(
            party=self.customer,
            amount=Decimal("5000"),
            allocations=[{"invoice": invoice, "amount": Decimal("5000")}],
        )
        invoice.refresh_from_db()
        with self.assertRaises(payment_services.PaymentValidationError):
            payment_services.validate_allocations(
                party=self.customer,
                amount=Decimal("100"),
                allocations=[{"invoice": invoice, "amount": Decimal("100")}],
            )

    def test_allocation_against_cancelled_invoice_is_rejected(self) -> None:
        invoice = self._create_finalized_invoice(party=self.customer, grand_total=Decimal("5000"))
        sales_services.cancel_invoice(invoice)
        with self.assertRaises(payment_services.PaymentValidationError):
            payment_services.validate_allocations(
                party=self.customer,
                amount=Decimal("1000"),
                allocations=[{"invoice": invoice, "amount": Decimal("1000")}],
            )

    def test_allocation_against_draft_invoice_is_rejected(self) -> None:
        draft_invoice = SalesInvoice.objects.create(
            company=self.company,
            invoice_number=sales_services.generate_invoice_number(self.company),
            party=self.customer,
            invoice_date=self.today,
            due_date=self.today,
            created_by=self.user,
        )
        with self.assertRaises(payment_services.PaymentValidationError):
            payment_services.validate_allocations(
                party=self.customer,
                amount=Decimal("1000"),
                allocations=[{"invoice": draft_invoice, "amount": Decimal("1000")}],
            )

    def test_allocation_against_wrong_party_invoice_is_rejected(self) -> None:
        invoice = self._create_finalized_invoice(party=self.customer, grand_total=Decimal("5000"))
        with self.assertRaises(payment_services.PaymentValidationError):
            payment_services.validate_allocations(
                party=self.other_customer,
                amount=Decimal("1000"),
                allocations=[{"invoice": invoice, "amount": Decimal("1000")}],
            )

    def test_duplicate_invoice_in_one_payment_is_rejected(self) -> None:
        invoice = self._create_finalized_invoice(party=self.customer, grand_total=Decimal("5000"))
        with self.assertRaises(payment_services.PaymentValidationError):
            payment_services.validate_allocations(
                party=self.customer,
                amount=Decimal("2000"),
                allocations=[
                    {"invoice": invoice, "amount": Decimal("1000")},
                    {"invoice": invoice, "amount": Decimal("1000")},
                ],
            )

    def test_zero_or_negative_payment_amount_is_rejected(self) -> None:
        with self.assertRaises(payment_services.PaymentValidationError):
            payment_services.validate_allocations(
                party=self.customer, amount=Decimal("0"), allocations=[]
            )
        with self.assertRaises(payment_services.PaymentValidationError):
            payment_services.validate_allocations(
                party=self.customer, amount=Decimal("-500"), allocations=[]
            )

    # -- lifecycle guards -------------------------------------------------------

    def test_receive_requires_draft_status(self) -> None:
        payment = self._create_and_receive(
            party=self.other_customer, amount=Decimal("1000"), allocations=[]
        )
        with self.assertRaises(payment_services.PaymentValidationError):
            payment_services.receive_payment_in(payment)

    def test_cancel_requires_received_status(self) -> None:
        payment = payment_services.create_payment_in(
            company=self.company,
            created_by=self.user,
            party=self.other_customer,
            payment_date=self.today,
            amount=Decimal("1000"),
            payment_mode=PaymentIn.PaymentMode.OTHER,
            reference_number="",
            notes="",
            allocations=[],
        )
        with self.assertRaises(payment_services.PaymentValidationError):
            payment_services.cancel_payment_in(payment)
