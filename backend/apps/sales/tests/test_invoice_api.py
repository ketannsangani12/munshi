from datetime import timedelta
from decimal import Decimal

from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.companies.models import Company
from apps.items.models import Item, ItemCategory, Unit
from apps.parties.models import Party
from apps.sales.models import SalesInvoice, SalesInvoiceItem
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
            "due_date": (today + timedelta(days=14)).isoformat(),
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

    def test_due_date_before_invoice_date_is_rejected(self) -> None:
        response = self.client.post(
            self.list_url(),
            self.valid_payload(invoice_date="2026-01-15", due_date="2026-01-01"),
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("due_date", response.data["error"]["details"])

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
    def test_unpaid_past_due_date_shows_as_overdue(self) -> None:
        yesterday = (timezone.localdate() - timedelta(days=1)).isoformat()
        data = self.create_invoice(invoice_date=yesterday, due_date=yesterday)
        self.client.post(self.finalize_url(data["id"]))

        response = self.client.get(self.detail_url(data["id"]))
        self.assertEqual(response.data["status"], "OVERDUE")

    def test_unpaid_future_due_date_is_not_overdue(self) -> None:
        tomorrow = (timezone.localdate() + timedelta(days=1)).isoformat()
        data = self.create_invoice(due_date=tomorrow, invoice_date=timezone.localdate().isoformat())
        self.client.post(self.finalize_url(data["id"]))

        response = self.client.get(self.detail_url(data["id"]))
        self.assertEqual(response.data["status"], "UNPAID")

    def test_draft_never_shows_as_overdue(self) -> None:
        yesterday = (timezone.localdate() - timedelta(days=1)).isoformat()
        data = self.create_invoice(invoice_date=yesterday, due_date=yesterday)

        response = self.client.get(self.detail_url(data["id"]))
        self.assertEqual(response.data["status"], "DRAFT")

    def test_cancelled_never_shows_as_overdue(self) -> None:
        yesterday = (timezone.localdate() - timedelta(days=1)).isoformat()
        data = self.create_invoice(invoice_date=yesterday, due_date=yesterday)
        self.client.post(self.finalize_url(data["id"]))
        self.client.post(self.cancel_url(data["id"]))

        response = self.client.get(self.detail_url(data["id"]))
        self.assertEqual(response.data["status"], "CANCELLED")

    def test_fully_paid_never_shows_as_overdue(self) -> None:
        yesterday = (timezone.localdate() - timedelta(days=1)).isoformat()
        data = self.create_invoice(invoice_date=yesterday, due_date=yesterday)
        self.client.post(self.finalize_url(data["id"]))
        invoice = SalesInvoice.objects.get(id=data["id"])
        invoice.paid_amount = invoice.grand_total
        invoice.save(update_fields=["paid_amount"])

        response = self.client.get(self.detail_url(data["id"]))
        self.assertEqual(response.data["status"], "PAID")

    def test_filter_by_overdue_status(self) -> None:
        yesterday = (timezone.localdate() - timedelta(days=1)).isoformat()
        overdue_data = self.create_invoice(invoice_date=yesterday, due_date=yesterday)
        self.client.post(self.finalize_url(overdue_data["id"]))

        tomorrow = (timezone.localdate() + timedelta(days=1)).isoformat()
        current_data = self.create_invoice(
            due_date=tomorrow, invoice_date=timezone.localdate().isoformat()
        )
        self.client.post(self.finalize_url(current_data["id"]))

        response = self.client.get(self.list_url(), {"status": "OVERDUE"})
        ids = {row["id"] for row in response.data["results"]}
        self.assertEqual(ids, {overdue_data["id"]})

        response = self.client.get(self.list_url(), {"status": "UNPAID"})
        ids = {row["id"] for row in response.data["results"]}
        self.assertEqual(ids, {current_data["id"]})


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
        later_due = self._finalize(
            self.create_invoice(invoice_date="2026-01-01", due_date="2026-01-20")
        )
        earlier_due = self._finalize(
            self.create_invoice(invoice_date="2026-01-05", due_date="2026-01-10")
        )

        response = self.client.get(self.outstanding_url(), {"party": self.customer.id})
        returned_ids = [row["id"] for row in response.data]
        self.assertEqual(returned_ids, [earlier_due["id"], later_due["id"]])
