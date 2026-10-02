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
from apps.sales.models import SalesInvoice, SalesInvoiceItem
from apps.settings.models import PaymentTerm
from apps.users.models import User


class SalesInvoiceApiTestCase(APITestCase):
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
        self.other_company_party = Party.objects.create(
            company=self.other_company, name="Other Co Party", party_type=Party.PartyType.CUSTOMER
        )

        self.category = ItemCategory.objects.get(company=self.company, name="Chundadi")
        self.unit = Unit.objects.get(company=self.company, name="Piece")
        self.item = Item.objects.create(
            company=self.company,
            name="Chundadi",
            item_code="CHU-001",
            item_type=Item.ItemType.PRODUCT,
            category=self.category,
            unit=self.unit,
            sale_price=Decimal("50.00"),
            gst_rate=Decimal("5.00"),
            hsn_sac="5007",
        )
        self.other_company_item = Item.objects.create(
            company=self.other_company,
            name="Other Co Item",
            item_type=Item.ItemType.PRODUCT,
            category=ItemCategory.objects.get(company=self.other_company, name="Other"),
            unit=Unit.objects.get(company=self.other_company, name="Piece"),
        )

        self.cash_account = BankAccount.objects.create(
            company=self.company, account_name="Cash in Hand", account_type=BankAccount.AccountType.CASH
        )

        # Company.save() seeds the standard 1/30/60/90-day terms (30 = default)
        # for every new company — see apps.settings.signals.
        self.default_term = PaymentTerm.objects.get(company=self.company, is_default=True)
        self.one_day_term = PaymentTerm.objects.get(company=self.company, days=1)
        self.sixty_day_term = PaymentTerm.objects.get(company=self.company, days=60)
        self.zero_day_term = PaymentTerm.objects.create(
            company=self.company, name="Due on Invoice Date", days=0
        )
        self.other_company_term = PaymentTerm.objects.get(
            company=self.other_company, is_default=True
        )

        self.client.force_authenticate(user=self.user)

    def list_url(self) -> str:
        return reverse("sales:invoice-list")

    def detail_url(self, pk: int) -> str:
        return reverse("sales:invoice-detail", args=[pk])

    def finalize_url(self, pk: int) -> str:
        return reverse("sales:invoice-finalize", args=[pk])

    def cancel_url(self, pk: int) -> str:
        return reverse("sales:invoice-cancel", args=[pk])

    def duplicate_url(self, pk: int) -> str:
        return reverse("sales:invoice-duplicate", args=[pk])

    def pdf_url(self, pk: int) -> str:
        return reverse("sales:invoice-pdf", args=[pk])

    def valid_payload(self, **overrides) -> dict:
        today = timezone.localdate()
        payload = {
            "party": self.customer.id,
            "invoice_date": today.isoformat(),
            "tax_mode": SalesInvoice.TaxMode.INTRA_STATE,
            "discount_type": SalesInvoice.DiscountType.PERCENTAGE,
            "discount_value": "0",
            "notes": "",
            "terms_and_conditions": "",
            "items": [
                {
                    "item": self.item.id,
                    "description": "",
                    "quantity": "100",
                    "rate": "50.00",
                    "discount_type": "PERCENTAGE",
                    "discount_value": "0",
                    "gst_rate": "5.00",
                }
            ],
        }
        payload.update(overrides)
        return payload

    def create_invoice(self, **overrides) -> dict:
        response = self.client.post(self.list_url(), self.valid_payload(**overrides), format="json")
        assert response.status_code == status.HTTP_201_CREATED, response.data
        return response.data


class AuthenticationTests(SalesInvoiceApiTestCase):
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


class InvoiceCreationTests(SalesInvoiceApiTestCase):
    def test_create_draft_invoice_succeeds(self) -> None:
        data = self.create_invoice()

        self.assertEqual(data["status"], "DRAFT")
        self.assertEqual(data["grand_total"], "5250.00")
        self.assertEqual(len(data["items"]), 1)
        self.assertEqual(data["items"][0]["item_name"], "Chundadi")
        self.assertEqual(data["items"][0]["item_code"], "CHU-001")
        self.assertEqual(data["items"][0]["hsn_sac"], "5007")
        self.assertEqual(data["items"][0]["unit"], "Piece")

    def test_invoice_number_is_generated_and_sequential(self) -> None:
        first = self.create_invoice()
        second = self.create_invoice()

        self.assertEqual(first["invoice_number"], "INV-0001")
        self.assertEqual(second["invoice_number"], "INV-0002")

    def test_invoice_number_unique_within_company_but_independent_across_companies(self) -> None:
        self.create_invoice()  # INV-0001 for self.company

        self.client.force_authenticate(user=self.other_user)
        payload = self.valid_payload(
            party=self.other_company_party.id,
            items=[
                {
                    "item": self.other_company_item.id,
                    "quantity": "1",
                    "rate": "10",
                    "discount_type": "PERCENTAGE",
                    "discount_value": "0",
                    "gst_rate": "0",
                }
            ],
        )
        response = self.client.post(self.list_url(), payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["invoice_number"], "INV-0001")

    def test_company_is_derived_from_user_not_client(self) -> None:
        data = self.create_invoice()
        invoice = SalesInvoice.objects.get(id=data["id"])
        self.assertEqual(invoice.company_id, self.company.id)

    def test_created_by_is_set(self) -> None:
        data = self.create_invoice()
        invoice = SalesInvoice.objects.get(id=data["id"])
        self.assertEqual(invoice.created_by_id, self.user.id)

    def test_cannot_use_supplier_only_party(self) -> None:
        response = self.client.post(
            self.list_url(), self.valid_payload(party=self.supplier_only.id), format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("party", response.data["error"]["details"])

    def test_cannot_use_another_companys_party(self) -> None:
        response = self.client.post(
            self.list_url(), self.valid_payload(party=self.other_company_party.id), format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("party", response.data["error"]["details"])

    def test_cannot_use_another_companys_item(self) -> None:
        payload = self.valid_payload()
        payload["items"][0]["item"] = self.other_company_item.id
        response = self.client.post(self.list_url(), payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_at_least_one_item_required(self) -> None:
        response = self.client.post(self.list_url(), self.valid_payload(items=[]), format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_quantity_must_be_greater_than_zero(self) -> None:
        payload = self.valid_payload()
        payload["items"][0]["quantity"] = "0"
        response = self.client.post(self.list_url(), payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_negative_rate_is_rejected(self) -> None:
        payload = self.valid_payload()
        payload["items"][0]["rate"] = "-5"
        response = self.client.post(self.list_url(), payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_party_is_required(self) -> None:
        payload = self.valid_payload()
        del payload["party"]
        response = self.client.post(self.list_url(), payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_client_supplied_totals_are_ignored(self) -> None:
        """Even if a client tries to send computed fields, the backend recalculates."""
        payload = self.valid_payload()
        payload["grand_total"] = "999999.99"
        payload["status"] = "PAID"
        response = self.client.post(self.list_url(), payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["status"], "DRAFT")
        self.assertNotEqual(response.data["grand_total"], "999999.99")

    def test_no_tax_mode(self) -> None:
        payload = self.valid_payload(tax_mode="NO_TAX")
        payload["items"][0]["gst_rate"] = "18"
        response = self.client.post(self.list_url(), payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["tax_amount"], "0.00")

    def test_inter_state_tax_mode(self) -> None:
        payload = self.valid_payload(tax_mode="INTER_STATE")
        response = self.client.post(self.list_url(), payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["cgst_amount"], "0.00")
        self.assertEqual(response.data["sgst_amount"], "0.00")
        self.assertNotEqual(response.data["igst_amount"], "0.00")


class InvoiceRetrievalTests(SalesInvoiceApiTestCase):
    def test_retrieve_own_invoice(self) -> None:
        data = self.create_invoice()
        response = self.client.get(self.detail_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["invoice_number"], data["invoice_number"])

    def test_detail_carries_own_company_letterhead(self) -> None:
        self.company.gstin = "24ABCDE1234F1Z5"
        self.company.address = "12 Ring Road, Surat"
        self.company.save()
        data = self.create_invoice()
        company = self.client.get(self.detail_url(data["id"])).data["company"]
        self.assertEqual(company["name"], "Munshi Test Co")
        self.assertEqual(company["gstin"], "24ABCDE1234F1Z5")
        self.assertEqual(company["address"], "12 Ring Road, Surat")
        self.assertEqual(
            set(company),
            {
                "name",
                "address",
                "pincode",
                "phone",
                "email",
                "gstin",
                "state",
                "logo_url",
                "signature_url",
                "additional_fields",
            },
        )
        self.assertIsNone(company["logo_url"])

    def test_cannot_retrieve_another_companys_invoice(self) -> None:
        data = self.create_invoice()

        self.client.force_authenticate(user=self.other_user)
        response = self.client.get(self.detail_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_list_only_returns_own_company_invoices(self) -> None:
        self.create_invoice()

        self.client.force_authenticate(user=self.other_user)
        response = self.client.get(self.list_url())
        self.assertEqual(response.data["count"], 0)

    def test_list_is_paginated(self) -> None:
        self.create_invoice()
        response = self.client.get(self.list_url())
        for key in ("count", "next", "previous", "results"):
            self.assertIn(key, response.data)


class DraftEditingTests(SalesInvoiceApiTestCase):
    def test_edit_draft_invoice(self) -> None:
        data = self.create_invoice()
        payload = self.valid_payload()
        payload["items"][0]["quantity"] = "200"

        response = self.client.put(self.detail_url(data["id"]), payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["items"][0]["quantity"], "200.000")

    def test_invoice_number_does_not_change_on_edit(self) -> None:
        data = self.create_invoice()
        response = self.client.put(self.detail_url(data["id"]), self.valid_payload(), format="json")
        self.assertEqual(response.data["invoice_number"], data["invoice_number"])

    def test_cannot_edit_another_companys_invoice(self) -> None:
        data = self.create_invoice()
        self.client.force_authenticate(user=self.other_user)
        response = self.client.put(self.detail_url(data["id"]), self.valid_payload(), format="json")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_delete_draft_invoice(self) -> None:
        data = self.create_invoice()
        response = self.client.delete(self.detail_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(SalesInvoice.objects.filter(id=data["id"]).exists())


class FinalizedInvoiceProtectionTests(SalesInvoiceApiTestCase):
    def setUp(self) -> None:
        super().setUp()
        data = self.create_invoice()
        self.invoice_id = data["id"]
        self.client.post(self.finalize_url(self.invoice_id))

    def test_finalize_transitions_draft_to_unpaid(self) -> None:
        response = self.client.get(self.detail_url(self.invoice_id))
        self.assertEqual(response.data["status"], "UNPAID")

    def test_cannot_edit_finalized_invoice(self) -> None:
        response = self.client.put(
            self.detail_url(self.invoice_id), self.valid_payload(), format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cannot_delete_finalized_invoice(self) -> None:
        response = self.client.delete(self.detail_url(self.invoice_id))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertTrue(SalesInvoice.objects.filter(id=self.invoice_id).exists())

    def test_cannot_finalize_an_already_finalized_invoice(self) -> None:
        response = self.client.post(self.finalize_url(self.invoice_id))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cannot_finalize_invoice_with_no_items(self) -> None:
        data = self.create_invoice()
        SalesInvoiceItem.objects.filter(invoice_id=data["id"]).delete()
        response = self.client.post(self.finalize_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


class CancellationTests(SalesInvoiceApiTestCase):
    def test_cancel_finalized_invoice(self) -> None:
        data = self.create_invoice()
        self.client.post(self.finalize_url(data["id"]))

        response = self.client.post(self.cancel_url(data["id"]))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["status"], "CANCELLED")

    def test_cancelled_invoice_is_not_deleted(self) -> None:
        data = self.create_invoice()
        self.client.post(self.finalize_url(data["id"]))
        self.client.post(self.cancel_url(data["id"]))

        self.assertTrue(SalesInvoice.objects.filter(id=data["id"]).exists())

    def test_cannot_cancel_already_cancelled_invoice(self) -> None:
        data = self.create_invoice()
        self.client.post(self.finalize_url(data["id"]))
        self.client.post(self.cancel_url(data["id"]))

        response = self.client.post(self.cancel_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cannot_cancel_invoice_with_payments(self) -> None:
        data = self.create_invoice()
        self.client.post(self.finalize_url(data["id"]))
        invoice = SalesInvoice.objects.get(id=data["id"])
        invoice.paid_amount = Decimal("100.00")
        invoice.save(update_fields=["paid_amount"])

        response = self.client.post(self.cancel_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_can_cancel_draft_invoice(self) -> None:
        data = self.create_invoice()
        response = self.client.post(self.cancel_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["status"], "CANCELLED")


class DuplicateInvoiceTests(SalesInvoiceApiTestCase):
    def test_duplicate_creates_new_independent_draft(self) -> None:
        data = self.create_invoice()
        self.client.post(self.finalize_url(data["id"]))

        response = self.client.post(self.duplicate_url(data["id"]))

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        new_data = response.data
        self.assertNotEqual(new_data["id"], data["id"])
        self.assertNotEqual(new_data["invoice_number"], data["invoice_number"])
        self.assertEqual(new_data["status"], "DRAFT")
        self.assertEqual(new_data["paid_amount"], "0.00")
        self.assertEqual(new_data["party"]["id"], self.customer.id)
        self.assertEqual(len(new_data["items"]), 1)
        self.assertEqual(new_data["items"][0]["item_name"], "Chundadi")
        self.assertEqual(new_data["grand_total"], data["grand_total"])

    def test_duplicate_does_not_affect_original(self) -> None:
        data = self.create_invoice()
        self.client.post(self.duplicate_url(data["id"]))

        original = SalesInvoice.objects.get(id=data["id"])
        self.assertEqual(original.status, SalesInvoice.Status.DRAFT)


class OverdueStatusTests(SalesInvoiceApiTestCase):
    """
    Uses ``self.zero_day_term`` ("Due on Invoice Date") throughout so
    ``due_date == invoice_date`` exactly — the simplest way to control
    overdue-ness precisely now that due_date is server-computed rather than
    directly settable.
    """

    def test_unpaid_past_due_date_shows_as_overdue(self) -> None:
        yesterday = (timezone.localdate() - timedelta(days=1)).isoformat()
        data = self.create_invoice(invoice_date=yesterday, payment_term=self.zero_day_term.id)
        self.client.post(self.finalize_url(data["id"]))

        response = self.client.get(self.detail_url(data["id"]))
        self.assertEqual(response.data["status"], "OVERDUE")

    def test_unpaid_future_due_date_is_not_overdue(self) -> None:
        tomorrow = (timezone.localdate() + timedelta(days=1)).isoformat()
        data = self.create_invoice(invoice_date=tomorrow, payment_term=self.zero_day_term.id)
        self.client.post(self.finalize_url(data["id"]))

        response = self.client.get(self.detail_url(data["id"]))
        self.assertEqual(response.data["status"], "UNPAID")

    def test_draft_never_shows_as_overdue(self) -> None:
        yesterday = (timezone.localdate() - timedelta(days=1)).isoformat()
        data = self.create_invoice(invoice_date=yesterday, payment_term=self.zero_day_term.id)

        response = self.client.get(self.detail_url(data["id"]))
        self.assertEqual(response.data["status"], "DRAFT")

    def test_cancelled_never_shows_as_overdue(self) -> None:
        yesterday = (timezone.localdate() - timedelta(days=1)).isoformat()
        data = self.create_invoice(invoice_date=yesterday, payment_term=self.zero_day_term.id)
        self.client.post(self.finalize_url(data["id"]))
        self.client.post(self.cancel_url(data["id"]))

        response = self.client.get(self.detail_url(data["id"]))
        self.assertEqual(response.data["status"], "CANCELLED")

    def test_fully_paid_never_shows_as_overdue(self) -> None:
        yesterday = (timezone.localdate() - timedelta(days=1)).isoformat()
        data = self.create_invoice(invoice_date=yesterday, payment_term=self.zero_day_term.id)
        self.client.post(self.finalize_url(data["id"]))
        invoice = SalesInvoice.objects.get(id=data["id"])
        invoice.paid_amount = invoice.grand_total
        invoice.save(update_fields=["paid_amount"])

        response = self.client.get(self.detail_url(data["id"]))
        self.assertEqual(response.data["status"], "PAID")

    def test_filter_by_overdue_status(self) -> None:
        yesterday = (timezone.localdate() - timedelta(days=1)).isoformat()
        overdue_data = self.create_invoice(
            invoice_date=yesterday, payment_term=self.zero_day_term.id
        )
        self.client.post(self.finalize_url(overdue_data["id"]))

        tomorrow = (timezone.localdate() + timedelta(days=1)).isoformat()
        current_data = self.create_invoice(
            invoice_date=tomorrow, payment_term=self.zero_day_term.id
        )
        self.client.post(self.finalize_url(current_data["id"]))

        response = self.client.get(self.list_url(), {"status": "OVERDUE"})
        ids = {row["id"] for row in response.data["results"]}
        self.assertEqual(ids, {overdue_data["id"]})

        response = self.client.get(self.list_url(), {"status": "UNPAID"})
        ids = {row["id"] for row in response.data["results"]}
        self.assertEqual(ids, {current_data["id"]})


class PaymentTermIntegrationTests(SalesInvoiceApiTestCase):
    """
    Worked examples for due-date resolution: due_date is always
    invoice_date + resolved_term.days, resolution follows party override ->
    company default (unless the client explicitly picks a term), and once
    an invoice is created its term/due date are a frozen snapshot that
    later changes to the master PaymentTerm or the party's own term can
    never retroactively alter. See docs/PAYMENT_TERMS.md.
    """

    def test_party_without_own_term_uses_company_default(self) -> None:
        data = self.create_invoice(invoice_date="2026-03-01")

        self.assertEqual(data["due_date"], "2026-03-31")
        self.assertEqual(data["payment_term_days"], 30)
        self.assertEqual(data["payment_term_name"], self.default_term.name)

    def test_party_with_own_term_overrides_company_default(self) -> None:
        self.customer.payment_term = self.sixty_day_term
        self.customer.save(update_fields=["payment_term"])

        data = self.create_invoice(invoice_date="2026-03-01")

        self.assertEqual(data["due_date"], "2026-04-30")
        self.assertEqual(data["payment_term_days"], 60)

    def test_explicit_payment_term_in_payload_overrides_resolution(self) -> None:
        # self.customer has no own term (would resolve to the 30-day
        # default) but the client explicitly picks the 1-day term.
        data = self.create_invoice(invoice_date="2026-03-01", payment_term=self.one_day_term.id)

        self.assertEqual(data["due_date"], "2026-03-02")
        self.assertEqual(data["payment_term_days"], 1)

    def test_zero_day_term_means_due_on_invoice_date(self) -> None:
        data = self.create_invoice(invoice_date="2026-03-01", payment_term=self.zero_day_term.id)

        self.assertEqual(data["due_date"], "2026-03-01")
        self.assertEqual(data["payment_term_name"], "Due on Invoice Date")

    def test_editing_draft_invoice_date_recalculates_due_date(self) -> None:
        data = self.create_invoice(invoice_date="2026-03-01", payment_term=self.sixty_day_term.id)
        self.assertEqual(data["due_date"], "2026-04-30")

        payload = self.valid_payload(invoice_date="2026-04-01", payment_term=self.sixty_day_term.id)
        response = self.client.put(self.detail_url(data["id"]), payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["due_date"], "2026-05-31")

    def test_editing_draft_payment_term_recalculates_due_date(self) -> None:
        data = self.create_invoice(invoice_date="2026-03-01")  # default 30 days
        self.assertEqual(data["due_date"], "2026-03-31")

        payload = self.valid_payload(invoice_date="2026-03-01", payment_term=self.sixty_day_term.id)
        response = self.client.put(self.detail_url(data["id"]), payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["due_date"], "2026-04-30")
        self.assertEqual(response.data["payment_term_days"], 60)

    def test_finalized_invoice_snapshot_survives_master_term_days_changing(self) -> None:
        """
        The whole point of the snapshot: editing the master PaymentTerm's
        ``days`` after an invoice references it must never change that
        invoice's already-computed due date or displayed term.
        """
        data = self.create_invoice(invoice_date="2026-03-01", payment_term=self.sixty_day_term.id)
        self.client.post(self.finalize_url(data["id"]))

        self.sixty_day_term.days = 45
        self.sixty_day_term.name = "Due in 45 Days (renamed)"
        self.sixty_day_term.save(update_fields=["days", "name"])

        response = self.client.get(self.detail_url(data["id"]))
        self.assertEqual(response.data["due_date"], "2026-04-30")
        self.assertEqual(response.data["payment_term_days"], 60)
        self.assertEqual(response.data["payment_term_name"], "Due in 60 Days")

    def test_finalized_invoice_snapshot_survives_party_term_changing(self) -> None:
        self.customer.payment_term = self.sixty_day_term
        self.customer.save(update_fields=["payment_term"])
        data = self.create_invoice(invoice_date="2026-03-01")
        self.assertEqual(data["due_date"], "2026-04-30")
        self.client.post(self.finalize_url(data["id"]))

        self.customer.payment_term = self.one_day_term
        self.customer.save(update_fields=["payment_term"])

        response = self.client.get(self.detail_url(data["id"]))
        self.assertEqual(response.data["due_date"], "2026-04-30")
        self.assertEqual(response.data["payment_term_days"], 60)

    def test_another_companys_payment_term_is_rejected(self) -> None:
        """A term id belonging to a different company must never be assignable (IDOR guard)."""
        response = self.client.post(
            self.list_url(),
            self.valid_payload(payment_term=self.other_company_term.id),
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("payment_term", response.data["error"]["details"])

    def test_inactive_payment_term_cannot_be_used_for_new_invoice(self) -> None:
        self.sixty_day_term.is_active = False
        self.sixty_day_term.save(update_fields=["is_active"])

        response = self.client.post(
            self.list_url(),
            self.valid_payload(payment_term=self.sixty_day_term.id),
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("payment_term", response.data["error"]["details"])


class SearchFilterTests(SalesInvoiceApiTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.second_customer = Party.objects.create(
            company=self.company, name="XYZ Traders", party_type=Party.PartyType.CUSTOMER
        )

    def test_search_by_invoice_number(self) -> None:
        data = self.create_invoice()
        response = self.client.get(self.list_url(), {"search": data["invoice_number"]})
        self.assertEqual(response.data["count"], 1)

    def test_search_by_party_name(self) -> None:
        self.create_invoice()
        response = self.client.get(self.list_url(), {"search": "ABC Sarees"})
        self.assertEqual(response.data["count"], 1)

    def test_filter_by_party(self) -> None:
        self.create_invoice()
        response = self.client.get(self.list_url(), {"party": self.second_customer.id})
        self.assertEqual(response.data["count"], 0)

        response = self.client.get(self.list_url(), {"party": self.customer.id})
        self.assertEqual(response.data["count"], 1)

    def test_filter_by_date_range(self) -> None:
        self.create_invoice(invoice_date="2026-01-01")

        response = self.client.get(
            self.list_url(), {"date_from": "2026-01-01", "date_to": "2026-01-31"}
        )
        self.assertEqual(response.data["count"], 1)

        response = self.client.get(
            self.list_url(), {"date_from": "2026-02-01", "date_to": "2026-02-28"}
        )
        self.assertEqual(response.data["count"], 0)

    def test_filter_by_draft_status(self) -> None:
        self.create_invoice()
        response = self.client.get(self.list_url(), {"status": "DRAFT"})
        self.assertEqual(response.data["count"], 1)

    def test_invalid_party_param_is_ignored_not_500(self) -> None:
        response = self.client.get(self.list_url(), {"party": "not-a-number"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)


class PdfGenerationTests(SalesInvoiceApiTestCase):
    def test_pdf_endpoint_returns_pdf(self) -> None:
        data = self.create_invoice()
        response = self.client.get(self.pdf_url(data["id"]))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertTrue(response.content.startswith(b"%PDF"))

    def test_cannot_download_another_companys_invoice_pdf(self) -> None:
        data = self.create_invoice()
        self.client.force_authenticate(user=self.other_user)
        response = self.client.get(self.pdf_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


class OutstandingInvoicesTests(SalesInvoiceApiTestCase):
    """GET /api/sales/invoices/outstanding/ — the Payment In allocation table's data source."""

    def outstanding_url(self) -> str:
        return reverse("sales:invoice-outstanding")

    def _finalize(self, data: dict) -> dict:
        response = self.client.post(self.finalize_url(data["id"]))
        assert response.status_code == status.HTTP_200_OK, response.data
        return response.data

    def test_requires_authentication(self) -> None:
        self.client.force_authenticate(user=None)
        response = self.client.get(self.outstanding_url(), {"party": self.customer.id})
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_missing_party_param_returns_empty(self) -> None:
        response = self.client.get(self.outstanding_url())
        self.assertEqual(response.data, [])

    def test_returns_finalized_invoice_with_balance(self) -> None:
        finalized = self._finalize(self.create_invoice())
        response = self.client.get(self.outstanding_url(), {"party": self.customer.id})
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["id"], finalized["id"])
        self.assertEqual(response.data[0]["balance_amount"], finalized["grand_total"])

    def test_excludes_draft_invoices(self) -> None:
        self.create_invoice()  # left as DRAFT
        response = self.client.get(self.outstanding_url(), {"party": self.customer.id})
        self.assertEqual(response.data, [])

    def test_excludes_cancelled_invoices(self) -> None:
        finalized = self._finalize(self.create_invoice())
        self.client.post(self.cancel_url(finalized["id"]))
        response = self.client.get(self.outstanding_url(), {"party": self.customer.id})
        self.assertEqual(response.data, [])

    def test_excludes_fully_paid_invoices(self) -> None:
        finalized = self._finalize(self.create_invoice())
        invoice = SalesInvoice.objects.get(pk=finalized["id"])
        invoice.paid_amount = invoice.grand_total
        invoice.save(update_fields=["paid_amount"])

        response = self.client.get(self.outstanding_url(), {"party": self.customer.id})
        self.assertEqual(response.data, [])

    def test_excludes_another_partys_invoices(self) -> None:
        self._finalize(self.create_invoice())
        other_party = Party.objects.create(
            company=self.company, name="Someone Else", party_type=Party.PartyType.CUSTOMER
        )
        response = self.client.get(self.outstanding_url(), {"party": other_party.id})
        self.assertEqual(response.data, [])

    def test_excludes_another_companys_party(self) -> None:
        self._finalize(self.create_invoice())
        response = self.client.get(self.outstanding_url(), {"party": self.other_company_party.id})
        self.assertEqual(response.data, [])

    def test_ordered_by_due_date_then_invoice_date(self) -> None:
        term_19_days = PaymentTerm.objects.create(
            company=self.company, name="Term 19 Days", days=19
        )
        term_5_days = PaymentTerm.objects.create(company=self.company, name="Term 5 Days", days=5)
        later_due = self._finalize(
            self.create_invoice(invoice_date="2026-01-01", payment_term=term_19_days.id)
        )
        earlier_due = self._finalize(
            self.create_invoice(invoice_date="2026-01-05", payment_term=term_5_days.id)
        )

        response = self.client.get(self.outstanding_url(), {"party": self.customer.id})
        returned_ids = [row["id"] for row in response.data]
        self.assertEqual(returned_ids, [earlier_due["id"], later_due["id"]])


class PaymentHistoryTests(SalesInvoiceApiTestCase):
    """
    GET /api/sales/invoices/{id}/ -> "payment_history" — every RECEIVED or
    CANCELLED payment ever allocated to this invoice. Exercises the
    apps.payments integration end to end rather than mocking it.
    """

    def _receive_payment(self, invoice_id: int, amount: str, **overrides) -> dict:
        from apps.payments.models import PaymentIn

        payload = {
            "party": self.customer.id,
            "payment_date": timezone.localdate().isoformat(),
            "amount": amount,
            "payment_mode": PaymentIn.PaymentMode.CASH,
            "bank_account": self.cash_account.id,
            "reference_number": "",
            "notes": "",
            "allocations": [{"invoice": invoice_id, "amount": amount}],
        }
        payload.update(overrides)
        create_response = self.client.post(
            reverse("payments:payment-in-list"), payload, format="json"
        )
        assert create_response.status_code == status.HTTP_201_CREATED, create_response.data
        payment_id = create_response.data["id"]
        receive_response = self.client.post(
            reverse("payments:payment-in-receive", args=[payment_id])
        )
        assert receive_response.status_code == status.HTTP_200_OK, receive_response.data
        return receive_response.data

    def test_empty_history_for_invoice_with_no_payments(self) -> None:
        finalized = self.create_invoice()
        self.client.post(self.finalize_url(finalized["id"]))

        response = self.client.get(self.detail_url(finalized["id"]))
        self.assertEqual(response.data["payment_history"], [])

    def test_received_payment_appears_in_history(self) -> None:
        finalized = self.create_invoice()
        self.client.post(self.finalize_url(finalized["id"]))
        payment = self._receive_payment(finalized["id"], "2000.00")

        response = self.client.get(self.detail_url(finalized["id"]))
        history = response.data["payment_history"]
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["payment_number"], payment["payment_number"])
        self.assertEqual(history[0]["amount"], "2000.00")
        self.assertEqual(history[0]["payment_status"], "RECEIVED")

    def test_multiple_payments_ordered_most_recent_first(self) -> None:
        finalized = self.create_invoice()
        self.client.post(self.finalize_url(finalized["id"]))
        first = self._receive_payment(finalized["id"], "1000.00", payment_date="2026-01-01")
        second = self._receive_payment(finalized["id"], "1500.00", payment_date="2026-06-01")

        response = self.client.get(self.detail_url(finalized["id"]))
        history = response.data["payment_history"]
        self.assertEqual(
            [row["payment_number"] for row in history],
            [
                second["payment_number"],
                first["payment_number"],
            ],
        )

    def test_cancelled_payment_still_appears_but_draft_does_not(self) -> None:
        from apps.payments.models import PaymentIn

        finalized = self.create_invoice()
        self.client.post(self.finalize_url(finalized["id"]))

        received = self._receive_payment(finalized["id"], "1000.00")
        self.client.post(reverse("payments:payment-in-cancel", args=[received["id"]]))

        # A second, still-draft payment allocated to the same invoice would
        # exceed the (now fully-refunded) outstanding, so use a fresh
        # invoice to prove drafts are excluded regardless of amount.
        draft_target = self.create_invoice()
        self.client.post(self.finalize_url(draft_target["id"]))
        draft_payload = {
            "party": self.customer.id,
            "payment_date": timezone.localdate().isoformat(),
            "amount": "500.00",
            "payment_mode": PaymentIn.PaymentMode.CASH,
            "bank_account": self.cash_account.id,
            "reference_number": "",
            "notes": "",
            "allocations": [{"invoice": draft_target["id"], "amount": "500.00"}],
        }
        self.client.post(reverse("payments:payment-in-list"), draft_payload, format="json")

        response = self.client.get(self.detail_url(finalized["id"]))
        history = response.data["payment_history"]
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["payment_status"], "CANCELLED")

        draft_response = self.client.get(self.detail_url(draft_target["id"]))
        self.assertEqual(draft_response.data["payment_history"], [])

    def test_cannot_see_payment_history_for_another_companys_invoice(self) -> None:
        finalized = self.create_invoice()
        self.client.post(self.finalize_url(finalized["id"]))
        self._receive_payment(finalized["id"], "500.00")

        self.client.force_authenticate(user=self.other_user)
        response = self.client.get(self.detail_url(finalized["id"]))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
