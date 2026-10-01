from datetime import timedelta
from decimal import Decimal

from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.banking.models import BankAccount
from apps.companies.models import Company
from apps.items.models import Item, ItemCategory, Unit
from apps.parties.models import Party
from apps.payments.models import PaymentIn
from apps.sales import services as sales_services
from apps.sales.models import SalesInvoice
from apps.users.models import User


class PaymentInApiTestCase(APITestCase):
    """Shared fixtures: two companies, a customer, a supplier-only party, and one finalized invoice."""

    def setUp(self) -> None:
        self.company = Company.objects.create(name="Munshi Test Co")
        self.other_company = Company.objects.create(name="Another Co")

        self.user = User.objects.create_user(
            email="owner@example.com",
            password="Str0ng-Passw0rd!",
            name="Business Owner",
            company=self.company,
        )
        self.other_user = User.objects.create_user(
            email="other@example.com",
            password="Str0ng-Passw0rd!",
            name="Other Owner",
            company=self.other_company,
        )

        self.customer = Party.objects.create(
            company=self.company, name="ABC Sarees", party_type=Party.PartyType.CUSTOMER
        )
        self.supplier_only = Party.objects.create(
            company=self.company, name="Supplier Only", party_type=Party.PartyType.SUPPLIER
        )
        self.inactive_customer = Party.objects.create(
            company=self.company,
            name="Inactive Customer",
            party_type=Party.PartyType.CUSTOMER,
            is_active=False,
        )
        self.other_company_party = Party.objects.create(
            company=self.other_company, name="Other Co Party", party_type=Party.PartyType.CUSTOMER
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

        self.cash_account = BankAccount.objects.create(
            company=self.company, account_name="Cash in Hand", account_type=BankAccount.AccountType.CASH
        )
        self.bank_account = BankAccount.objects.create(
            company=self.company,
            account_name="HDFC Current Account",
            account_type=BankAccount.AccountType.BANK,
            bank_name="HDFC Bank",
            account_number="123456789012",
            ifsc_code="HDFC0000123",
        )

        self.today = timezone.localdate()
        self.invoice = self._finalized_invoice(self.company, self.customer, Decimal("50000"))
        self.other_company_invoice = self._finalized_invoice(
            self.other_company, self.other_company_party, Decimal("10000")
        )

        self.client.force_authenticate(user=self.user)

    def _finalized_invoice(self, company: Company, party: Party, grand_total: Decimal):
        invoice = SalesInvoice.objects.create(
            company=company,
            invoice_number=sales_services.generate_invoice_number(company),
            party=party,
            invoice_date=self.today,
            due_date=self.today + timedelta(days=14),
            tax_mode=SalesInvoice.TaxMode.NO_TAX,
        )
        item = self.item if company == self.company else None
        if item is None:
            item = Item.objects.create(
                company=company,
                name="Other Co Item",
                item_type=Item.ItemType.PRODUCT,
                category=ItemCategory.objects.get(company=company, name="Other"),
                unit=Unit.objects.get(company=company, name="Piece"),
            )
        sales_services.apply_calculated_items(
            invoice,
            [
                {
                    "item_id": item.id,
                    "item_name": item.name,
                    "item_code": item.item_code,
                    "hsn_sac": item.hsn_sac,
                    "unit": self.unit.name if company == self.company else "Piece",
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

    def list_url(self) -> str:
        return reverse("payments:payment-in-list")

    def detail_url(self, pk: int) -> str:
        return reverse("payments:payment-in-detail", args=[pk])

    def receive_url(self, pk: int) -> str:
        return reverse("payments:payment-in-receive", args=[pk])

    def cancel_url(self, pk: int) -> str:
        return reverse("payments:payment-in-cancel", args=[pk])

    def pdf_url(self, pk: int) -> str:
        return reverse("payments:payment-in-pdf", args=[pk])

    def valid_payload(self, **overrides) -> dict:
        payload = {
            "party": self.customer.id,
            "payment_date": self.today.isoformat(),
            "amount": "20000.00",
            "payment_mode": PaymentIn.PaymentMode.CASH,
            "bank_account": self.cash_account.id,
            "reference_number": "",
            "notes": "",
            "allocations": [{"invoice": self.invoice.id, "amount": "20000.00"}],
        }
        payload.update(overrides)
        return payload

    def create_payment(self, **overrides) -> dict:
        response = self.client.post(self.list_url(), self.valid_payload(**overrides), format="json")
        assert response.status_code == status.HTTP_201_CREATED, response.data
        return response.data


class AuthenticationAndIsolationTests(PaymentInApiTestCase):
    def test_list_requires_authentication(self) -> None:
        self.client.force_authenticate(user=None)
        response = self.client.get(self.list_url())
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_create_requires_authentication(self) -> None:
        self.client.force_authenticate(user=None)
        response = self.client.post(self.list_url(), self.valid_payload(), format="json")
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_user_without_company_is_forbidden(self) -> None:
        companyless = User.objects.create_user(
            email="no-company@example.com", password="Str0ng-Passw0rd!", name="No Company"
        )
        self.client.force_authenticate(user=companyless)
        response = self.client.get(self.list_url())
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_cannot_retrieve_another_companys_payment(self) -> None:
        data = self.create_payment()
        self.client.force_authenticate(user=self.other_user)
        response = self.client.get(self.detail_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_cannot_allocate_against_another_companys_invoice(self) -> None:
        payload = self.valid_payload(
            allocations=[{"invoice": self.other_company_invoice.id, "amount": "1000.00"}]
        )
        response = self.client.post(self.list_url(), payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cannot_select_another_companys_party(self) -> None:
        payload = self.valid_payload(party=self.other_company_party.id, allocations=[])
        response = self.client.post(self.list_url(), payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_server_ignores_client_supplied_payment_number_and_status(self) -> None:
        payload = self.valid_payload(allocations=[])
        payload["payment_number"] = "HACKED-0001"
        payload["status"] = PaymentIn.Status.RECEIVED
        response = self.client.post(self.list_url(), payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["payment_number"], "PIN-0001")
        self.assertEqual(response.data["status"], "DRAFT")


class PaymentCreationTests(PaymentInApiTestCase):
    def test_create_draft_payment_succeeds(self) -> None:
        data = self.create_payment()
        self.assertEqual(data["status"], "DRAFT")
        self.assertEqual(data["payment_number"], "PIN-0001")
        self.assertEqual(data["allocated_amount"], "20000.00")
        self.assertEqual(data["unallocated_amount"], "0.00")

    def test_payment_number_is_sequential(self) -> None:
        first = self.create_payment(allocations=[])
        second = self.create_payment(allocations=[])
        self.assertEqual(first["payment_number"], "PIN-0001")
        self.assertEqual(second["payment_number"], "PIN-0002")

    def test_supplier_only_party_is_rejected(self) -> None:
        payload = self.valid_payload(party=self.supplier_only.id, allocations=[])
        response = self.client.post(self.list_url(), payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_inactive_party_is_rejected(self) -> None:
        payload = self.valid_payload(party=self.inactive_customer.id, allocations=[])
        response = self.client.post(self.list_url(), payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_zero_amount_is_rejected(self) -> None:
        payload = self.valid_payload(amount="0", allocations=[])
        response = self.client.post(self.list_url(), payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_negative_amount_is_rejected(self) -> None:
        payload = self.valid_payload(amount="-500", allocations=[])
        response = self.client.post(self.list_url(), payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_allocation_exceeding_outstanding_is_rejected(self) -> None:
        payload = self.valid_payload(
            amount="60000", allocations=[{"invoice": self.invoice.id, "amount": "60000.00"}]
        )
        response = self.client.post(self.list_url(), payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_pure_advance_payment_with_no_allocations_succeeds(self) -> None:
        data = self.create_payment(allocations=[])
        self.assertEqual(data["allocated_amount"], "0.00")
        self.assertEqual(data["unallocated_amount"], "20000.00")


class PaymentEditingTests(PaymentInApiTestCase):
    def test_draft_payment_can_be_updated(self) -> None:
        data = self.create_payment(allocations=[])
        payload = self.valid_payload(amount="25000.00", allocations=[])
        response = self.client.put(self.detail_url(data["id"]), payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["amount"], "25000.00")

    def test_update_requires_allocations_resent(self) -> None:
        data = self.create_payment(allocations=[])
        payload = self.valid_payload(allocations=[])
        del payload["allocations"]
        response = self.client.put(self.detail_url(data["id"]), payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_draft_payment_can_be_deleted(self) -> None:
        data = self.create_payment(allocations=[])
        response = self.client.delete(self.detail_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)

    def test_received_payment_cannot_be_edited(self) -> None:
        data = self.create_payment(allocations=[])
        self.client.post(self.receive_url(data["id"]))
        payload = self.valid_payload(amount="1.00", allocations=[])
        response = self.client.put(self.detail_url(data["id"]), payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_received_payment_cannot_be_deleted(self) -> None:
        data = self.create_payment(allocations=[])
        self.client.post(self.receive_url(data["id"]))
        response = self.client.delete(self.detail_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertTrue(PaymentIn.objects.filter(id=data["id"]).exists())


class PaymentReceiveAndCancelTests(PaymentInApiTestCase):
    def test_receive_transitions_draft_to_received_and_updates_invoice(self) -> None:
        data = self.create_payment()
        response = self.client.post(self.receive_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["status"], "RECEIVED")

        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.paid_amount, Decimal("20000.00"))
        self.assertEqual(
            sales_services.display_status(self.invoice), SalesInvoice.Status.PARTIALLY_PAID
        )

    def test_cannot_receive_an_already_received_payment(self) -> None:
        data = self.create_payment()
        self.client.post(self.receive_url(data["id"]))
        response = self.client.post(self.receive_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cancel_transitions_received_to_cancelled_and_reverts_invoice(self) -> None:
        data = self.create_payment()
        self.client.post(self.receive_url(data["id"]))

        response = self.client.post(self.cancel_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["status"], "CANCELLED")

        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.paid_amount, Decimal("0.00"))
        self.assertEqual(sales_services.display_status(self.invoice), SalesInvoice.Status.UNPAID)

    def test_cannot_cancel_a_draft_payment(self) -> None:
        data = self.create_payment(allocations=[])
        response = self.client.post(self.cancel_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cannot_cancel_an_already_cancelled_payment(self) -> None:
        data = self.create_payment()
        self.client.post(self.receive_url(data["id"]))
        self.client.post(self.cancel_url(data["id"]))
        response = self.client.post(self.cancel_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cross_company_receive_is_not_found(self) -> None:
        data = self.create_payment()
        self.client.force_authenticate(user=self.other_user)
        response = self.client.post(self.receive_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


class PaymentListFilterTests(PaymentInApiTestCase):
    def test_filter_by_status(self) -> None:
        received = self.create_payment(allocations=[])
        self.client.post(self.receive_url(received["id"]))
        self.create_payment(allocations=[])  # stays draft

        response = self.client.get(self.list_url(), {"status": "RECEIVED"})
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["id"], received["id"])

    def test_filter_by_payment_mode(self) -> None:
        self.create_payment(payment_mode="UPI", bank_account=self.bank_account.id, allocations=[])
        self.create_payment(payment_mode="CASH", allocations=[])

        response = self.client.get(self.list_url(), {"payment_mode": "UPI"})
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["payment_mode"], "UPI")

    def test_filter_by_party(self) -> None:
        self.create_payment(allocations=[])
        response = self.client.get(self.list_url(), {"party": self.customer.id})
        self.assertEqual(response.data["count"], 1)

        response = self.client.get(self.list_url(), {"party": self.supplier_only.id})
        self.assertEqual(response.data["count"], 0)

    def test_filter_by_date_range(self) -> None:
        self.create_payment(payment_date=self.today.isoformat(), allocations=[])
        response = self.client.get(
            self.list_url(),
            {
                "date_from": (self.today - timedelta(days=1)).isoformat(),
                "date_to": (self.today + timedelta(days=1)).isoformat(),
            },
        )
        self.assertEqual(response.data["count"], 1)

        response = self.client.get(
            self.list_url(), {"date_from": (self.today + timedelta(days=5)).isoformat()}
        )
        self.assertEqual(response.data["count"], 0)

    def test_search_by_payment_number(self) -> None:
        data = self.create_payment(allocations=[])
        response = self.client.get(self.list_url(), {"search": data["payment_number"]})
        self.assertEqual(response.data["count"], 1)

    def test_search_by_party_name(self) -> None:
        self.create_payment(allocations=[])
        response = self.client.get(self.list_url(), {"search": "ABC Sarees"})
        self.assertEqual(response.data["count"], 1)

    def test_invalid_status_param_does_not_500(self) -> None:
        response = self.client.get(self.list_url(), {"status": "NOT_A_STATUS"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)


class PaymentPDFTests(PaymentInApiTestCase):
    def test_pdf_returns_a_real_pdf(self) -> None:
        data = self.create_payment()
        response = self.client.get(self.pdf_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertTrue(response.content.startswith(b"%PDF"))

    def test_cross_company_pdf_is_not_found(self) -> None:
        data = self.create_payment()
        self.client.force_authenticate(user=self.other_user)
        response = self.client.get(self.pdf_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


class BankAccountIntegrationTests(PaymentInApiTestCase):
    """Banking Phase 1 — Payment In's bank_account field (spec §12/§13/§14/§63)."""

    def setUp(self) -> None:
        super().setUp()
        from apps.banking.models import BankAccount

        self.inactive_account = BankAccount.objects.create(
            company=self.company,
            account_name="Closed Account",
            account_type=BankAccount.AccountType.BANK,
            is_active=False,
        )
        self.other_company_account = BankAccount.objects.create(
            company=self.other_company, account_name="Other Co Account", account_type="BANK"
        )

    def test_bank_transfer_requires_an_account(self) -> None:
        payload = self.valid_payload(payment_mode="BANK", bank_account=None)
        response = self.client.post(self.list_url(), payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("bank_account", response.data["error"]["details"])

    def test_cash_payment_accepts_cash_account(self) -> None:
        data = self.create_payment(payment_mode="CASH", bank_account=self.cash_account.id)
        self.assertEqual(data["bank_account"]["id"], self.cash_account.id)

    def test_cash_payment_mode_rejects_bank_account(self) -> None:
        payload = self.valid_payload(payment_mode="CASH", bank_account=self.bank_account.id)
        response = self.client.post(self.list_url(), payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("bank_account", response.data["error"]["details"])

    def test_inactive_account_cannot_be_selected(self) -> None:
        payload = self.valid_payload(payment_mode="BANK", bank_account=self.inactive_account.id)
        response = self.client.post(self.list_url(), payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_other_companys_account_cannot_be_selected(self) -> None:
        payload = self.valid_payload(payment_mode="BANK", bank_account=self.other_company_account.id)
        response = self.client.post(self.list_url(), payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_receiving_payment_increases_account_balance(self) -> None:
        from apps.banking import services as banking_services

        data = self.create_payment(
            payment_mode="BANK", bank_account=self.bank_account.id, allocations=[]
        )
        self.client.post(self.receive_url(data["id"]))
        self.assertEqual(
            banking_services.get_account_balance(self.bank_account), Decimal("20000.00")
        )

    def test_existing_payment_without_account_does_not_affect_any_balance(self) -> None:
        """Backward compatibility (spec §53/§55): a NULL bank_account never moves any balance."""
        from apps.banking import services as banking_services
        from apps.payments import services as payment_services
        from apps.payments.models import PaymentIn

        legacy_payment = payment_services.create_payment_in(
            company=self.company,
            created_by=self.user,
            party=self.customer,
            payment_date=self.today,
            amount=Decimal("15000.00"),
            payment_mode=PaymentIn.PaymentMode.CASH,
            bank_account=None,
            reference_number="",
            notes="",
            allocations=[],
        )
        # A true legacy row was RECEIVED before Banking existed, so it never
        # passes through today's receive_payment_in (which now requires an
        # account for CASH) — simulate that pre-migration state directly.
        PaymentIn.objects.filter(pk=legacy_payment.pk).update(status=PaymentIn.Status.RECEIVED)
        legacy_payment.refresh_from_db()
        self.assertIsNone(legacy_payment.bank_account_id)
        self.assertEqual(banking_services.get_account_balance(self.cash_account), Decimal("0.00"))

        response = self.client.get(self.detail_url(legacy_payment.id))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIsNone(response.data["bank_account"])
