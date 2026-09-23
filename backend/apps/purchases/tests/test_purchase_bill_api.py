from datetime import timedelta
from decimal import Decimal

from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.companies.models import Company
from apps.items.models import Item, ItemCategory, Unit
from apps.parties.models import Party
from apps.purchases.models import PurchaseBill, PurchaseBillItem
from apps.settings.models import PaymentTerm
from apps.users.models import User


class PurchaseBillApiTestCase(APITestCase):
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

        self.supplier = Party.objects.create(
            company=self.company, name="ABC Textile", party_type=Party.PartyType.SUPPLIER
        )
        self.both_party = Party.objects.create(
            company=self.company, name="Both Party", party_type=Party.PartyType.BOTH
        )
        self.customer_only = Party.objects.create(
            company=self.company, name="Customer Only", party_type=Party.PartyType.CUSTOMER
        )
        self.other_company_party = Party.objects.create(
            company=self.other_company, name="Other Co Party", party_type=Party.PartyType.SUPPLIER
        )

        self.category = ItemCategory.objects.get(company=self.company, name="Chundadi")
        self.unit = Unit.objects.get(company=self.company, name="Piece")
        self.item = Item.objects.create(
            company=self.company,
            name="Cotton Fabric",
            item_code="CF-001",
            item_type=Item.ItemType.MATERIAL,
            category=self.category,
            unit=self.unit,
            purchase_price=Decimal("100.00"),
            gst_rate=Decimal("5.00"),
            hsn_sac="5208",
        )
        self.other_company_item = Item.objects.create(
            company=self.other_company,
            name="Other Co Item",
            item_type=Item.ItemType.MATERIAL,
            category=ItemCategory.objects.get(company=self.other_company, name="Other"),
            unit=Unit.objects.get(company=self.other_company, name="Piece"),
        )

        # Company.save() seeds the standard 1/30/60/90-day terms (30 = default)
        # for every new company — see apps.settings.signals.
        self.default_term = PaymentTerm.objects.get(company=self.company, is_default=True)
        self.one_day_term = PaymentTerm.objects.get(company=self.company, days=1)
        self.sixty_day_term = PaymentTerm.objects.get(company=self.company, days=60)
        self.zero_day_term = PaymentTerm.objects.create(
            company=self.company, name="Due on Bill Date", days=0
        )
        self.other_company_term = PaymentTerm.objects.get(
            company=self.other_company, is_default=True
        )

        self.client.force_authenticate(user=self.user)

    def list_url(self) -> str:
        return reverse("purchases:purchase-bill-list")

    def detail_url(self, pk: int) -> str:
        return reverse("purchases:purchase-bill-detail", args=[pk])

    def finalize_url(self, pk: int) -> str:
        return reverse("purchases:purchase-bill-finalize", args=[pk])

    def cancel_url(self, pk: int) -> str:
        return reverse("purchases:purchase-bill-cancel", args=[pk])

    def duplicate_url(self, pk: int) -> str:
        return reverse("purchases:purchase-bill-duplicate", args=[pk])

    def pdf_url(self, pk: int) -> str:
        return reverse("purchases:purchase-bill-pdf", args=[pk])

    def valid_payload(self, **overrides) -> dict:
        today = timezone.localdate()
        payload = {
            "party": self.supplier.id,
            "bill_date": today.isoformat(),
            "tax_mode": PurchaseBill.TaxMode.INTRA_STATE,
            "discount_type": PurchaseBill.DiscountType.PERCENTAGE,
            "discount_value": "0",
            "notes": "",
            "terms_and_conditions": "",
            "items": [
                {
                    "item": self.item.id,
                    "description": "",
                    "quantity": "100",
                    "rate": "500.00",
                    "discount_type": "PERCENTAGE",
                    "discount_value": "0",
                    "gst_rate": "5.00",
                }
            ],
        }
        payload.update(overrides)
        return payload

    def create_bill(self, **overrides) -> dict:
        response = self.client.post(self.list_url(), self.valid_payload(**overrides), format="json")
        assert response.status_code == status.HTTP_201_CREATED, response.data
        return response.data


class AuthenticationTests(PurchaseBillApiTestCase):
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


class BillCreationTests(PurchaseBillApiTestCase):
    def test_create_draft_bill_succeeds(self) -> None:
        data = self.create_bill()

        self.assertEqual(data["status"], "DRAFT")
        self.assertEqual(data["total_amount"], "52500.00")
        self.assertEqual(len(data["items"]), 1)
        self.assertEqual(data["items"][0]["item_name"], "Cotton Fabric")
        self.assertEqual(data["items"][0]["item_code"], "CF-001")
        self.assertEqual(data["items"][0]["hsn_sac"], "5208")
        self.assertEqual(data["items"][0]["unit_name"], "Piece")

    def test_worked_example_matches_spec(self) -> None:
        """
        The exact scenario from the module spec: 100 x Rs.500 @ 5% GST ->
        Subtotal Rs.50,000, GST Rs.2,500, Total Rs.52,500.
        """
        data = self.create_bill()

        self.assertEqual(data["subtotal"], "50000.00")
        self.assertEqual(data["tax_amount"], "2500.00")
        self.assertEqual(data["total_amount"], "52500.00")
        self.assertEqual(data["paid_amount"], "0.00")
        self.assertEqual(data["balance_amount"], "52500.00")
        self.assertEqual(data["status"], "DRAFT")

    def test_create_bill_with_multiple_items(self) -> None:
        payload = self.valid_payload(
            items=[
                {
                    "item": self.item.id,
                    "quantity": "10",
                    "rate": "100.00",
                    "discount_type": "PERCENTAGE",
                    "discount_value": "0",
                    "gst_rate": "5",
                },
                {
                    "item": self.item.id,
                    "quantity": "5",
                    "rate": "200.00",
                    "discount_type": "PERCENTAGE",
                    "discount_value": "0",
                    "gst_rate": "12",
                },
            ]
        )
        response = self.client.post(self.list_url(), payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(len(response.data["items"]), 2)

    def test_bill_number_is_generated_and_sequential(self) -> None:
        first = self.create_bill()
        second = self.create_bill()

        self.assertEqual(first["bill_number"], "PB-0001")
        self.assertEqual(second["bill_number"], "PB-0002")

    def test_bill_number_unique_within_company_but_independent_across_companies(self) -> None:
        self.create_bill()  # PB-0001 for self.company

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
        self.assertEqual(response.data["bill_number"], "PB-0001")

    def test_company_is_derived_from_user_not_client(self) -> None:
        data = self.create_bill()
        bill = PurchaseBill.objects.get(id=data["id"])
        self.assertEqual(bill.company_id, self.company.id)

    def test_created_by_is_set(self) -> None:
        data = self.create_bill()
        bill = PurchaseBill.objects.get(id=data["id"])
        self.assertEqual(bill.created_by_id, self.user.id)

    def test_supplier_party_is_accepted(self) -> None:
        response = self.client.post(
            self.list_url(), self.valid_payload(party=self.supplier.id), format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_both_party_is_accepted(self) -> None:
        response = self.client.post(
            self.list_url(), self.valid_payload(party=self.both_party.id), format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_cannot_use_customer_only_party(self) -> None:
        response = self.client.post(
            self.list_url(), self.valid_payload(party=self.customer_only.id), format="json"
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
        payload["total_amount"] = "999999.99"
        payload["status"] = "PAID"
        response = self.client.post(self.list_url(), payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["status"], "DRAFT")
        self.assertNotEqual(response.data["total_amount"], "999999.99")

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


class CalculationRoundingTests(PurchaseBillApiTestCase):
    """Purchase Bill's own additions over Sales Invoice: item_discount aggregate and round_off."""

    def test_item_discount_is_sum_of_line_discounts(self) -> None:
        payload = self.valid_payload(
            items=[
                {
                    "item": self.item.id,
                    "quantity": "10",
                    "rate": "100.00",
                    "discount_type": "FIXED",
                    "discount_value": "50",
                    "gst_rate": "0",
                },
                {
                    "item": self.item.id,
                    "quantity": "5",
                    "rate": "100.00",
                    "discount_type": "FIXED",
                    "discount_value": "25",
                    "gst_rate": "0",
                },
            ]
        )
        response = self.client.post(self.list_url(), payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["item_discount"], "75.00")

    def test_round_off_applied_to_reach_whole_rupee_total(self) -> None:
        payload = self.valid_payload(
            items=[
                {
                    "item": self.item.id,
                    "quantity": "1",
                    "rate": "100.33",
                    "discount_type": "PERCENTAGE",
                    "discount_value": "0",
                    "gst_rate": "0",
                }
            ]
        )
        response = self.client.post(self.list_url(), payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["taxable_amount"], "100.33")
        self.assertEqual(response.data["round_off"], "-0.33")
        self.assertEqual(response.data["total_amount"], "100.00")

    def test_invoice_discount_field_reflects_bill_level_discount(self) -> None:
        payload = self.valid_payload(discount_type="FIXED", discount_value="1000")
        response = self.client.post(self.list_url(), payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["invoice_discount"], "1000.00")


class BillRetrievalTests(PurchaseBillApiTestCase):
    def test_retrieve_own_bill(self) -> None:
        data = self.create_bill()
        response = self.client.get(self.detail_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["bill_number"], data["bill_number"])

    def test_cannot_retrieve_another_companys_bill(self) -> None:
        data = self.create_bill()

        self.client.force_authenticate(user=self.other_user)
        response = self.client.get(self.detail_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_list_only_returns_own_company_bills(self) -> None:
        self.create_bill()

        self.client.force_authenticate(user=self.other_user)
        response = self.client.get(self.list_url())
        self.assertEqual(response.data["count"], 0)

    def test_list_is_paginated(self) -> None:
        self.create_bill()
        response = self.client.get(self.list_url())
        for key in ("count", "next", "previous", "results"):
            self.assertIn(key, response.data)


class DraftEditingTests(PurchaseBillApiTestCase):
    def test_edit_draft_bill(self) -> None:
        data = self.create_bill()
        payload = self.valid_payload()
        payload["items"][0]["quantity"] = "200"

        response = self.client.put(self.detail_url(data["id"]), payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["items"][0]["quantity"], "200.000")

    def test_bill_number_does_not_change_on_edit(self) -> None:
        data = self.create_bill()
        response = self.client.put(self.detail_url(data["id"]), self.valid_payload(), format="json")
        self.assertEqual(response.data["bill_number"], data["bill_number"])

    def test_can_change_supplier_on_draft(self) -> None:
        data = self.create_bill()
        payload = self.valid_payload(party=self.both_party.id)

        response = self.client.put(self.detail_url(data["id"]), payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["party"]["id"], self.both_party.id)

    def test_cannot_edit_another_companys_bill(self) -> None:
        data = self.create_bill()
        self.client.force_authenticate(user=self.other_user)
        response = self.client.put(self.detail_url(data["id"]), self.valid_payload(), format="json")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_delete_draft_bill(self) -> None:
        data = self.create_bill()
        response = self.client.delete(self.detail_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(PurchaseBill.objects.filter(id=data["id"]).exists())

    def test_cannot_delete_another_companys_draft(self) -> None:
        data = self.create_bill()
        self.client.force_authenticate(user=self.other_user)
        response = self.client.delete(self.detail_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertTrue(PurchaseBill.objects.filter(id=data["id"]).exists())


class FinalizedBillProtectionTests(PurchaseBillApiTestCase):
    def setUp(self) -> None:
        super().setUp()
        data = self.create_bill()
        self.bill_id = data["id"]
        self.client.post(self.finalize_url(self.bill_id))

    def test_finalize_transitions_draft_to_unpaid(self) -> None:
        response = self.client.get(self.detail_url(self.bill_id))
        self.assertEqual(response.data["status"], "UNPAID")

    def test_cannot_edit_finalized_bill(self) -> None:
        response = self.client.put(
            self.detail_url(self.bill_id), self.valid_payload(), format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cannot_delete_finalized_bill(self) -> None:
        response = self.client.delete(self.detail_url(self.bill_id))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertTrue(PurchaseBill.objects.filter(id=self.bill_id).exists())

    def test_cannot_finalize_an_already_finalized_bill(self) -> None:
        response = self.client.post(self.finalize_url(self.bill_id))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cannot_finalize_bill_with_no_items(self) -> None:
        data = self.create_bill()
        PurchaseBillItem.objects.filter(purchase_bill_id=data["id"]).delete()
        response = self.client.post(self.finalize_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_finalized_bill_snapshot_survives_item_changing(self) -> None:
        """Changing the master Item after finalization must never change this bill's snapshot."""
        self.item.purchase_price = Decimal("120.00")
        self.item.gst_rate = Decimal("12.00")
        self.item.name = "Cotton Fabric (Renamed)"
        self.item.save(update_fields=["purchase_price", "gst_rate", "name"])

        response = self.client.get(self.detail_url(self.bill_id))
        line = response.data["items"][0]
        self.assertEqual(line["item_name"], "Cotton Fabric")
        self.assertEqual(line["rate"], "500.00")
        self.assertEqual(line["gst_rate"], "5.00")
        self.assertEqual(line["hsn_sac"], "5208")


class CancellationTests(PurchaseBillApiTestCase):
    def test_cancel_finalized_bill(self) -> None:
        data = self.create_bill()
        self.client.post(self.finalize_url(data["id"]))

        response = self.client.post(self.cancel_url(data["id"]))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["status"], "CANCELLED")

    def test_cancelled_bill_is_not_deleted(self) -> None:
        data = self.create_bill()
        self.client.post(self.finalize_url(data["id"]))
        self.client.post(self.cancel_url(data["id"]))

        self.assertTrue(PurchaseBill.objects.filter(id=data["id"]).exists())

    def test_cannot_cancel_already_cancelled_bill(self) -> None:
        data = self.create_bill()
        self.client.post(self.finalize_url(data["id"]))
        self.client.post(self.cancel_url(data["id"]))

        response = self.client.post(self.cancel_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cannot_cancel_bill_with_payments(self) -> None:
        data = self.create_bill()
        self.client.post(self.finalize_url(data["id"]))
        bill = PurchaseBill.objects.get(id=data["id"])
        bill.paid_amount = Decimal("100.00")
        bill.save(update_fields=["paid_amount"])

        response = self.client.post(self.cancel_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_can_cancel_draft_bill(self) -> None:
        data = self.create_bill()
        response = self.client.post(self.cancel_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["status"], "CANCELLED")

    def test_cancelled_bill_excluded_from_outstanding_balance_via_status(self) -> None:
        """
        No dedicated "outstanding payables" endpoint exists yet (Payment Out
        isn't implemented), but a cancelled bill's status must never read as
        anything that would count toward payable totals once that exists.
        """
        data = self.create_bill()
        self.client.post(self.finalize_url(data["id"]))
        self.client.post(self.cancel_url(data["id"]))

        response = self.client.get(self.detail_url(data["id"]))
        self.assertEqual(response.data["status"], "CANCELLED")
        self.assertNotIn(response.data["status"], ["UNPAID", "PARTIALLY_PAID", "OVERDUE"])


class DuplicateBillTests(PurchaseBillApiTestCase):
    def test_duplicate_creates_new_independent_draft(self) -> None:
        data = self.create_bill()
        self.client.post(self.finalize_url(data["id"]))

        response = self.client.post(self.duplicate_url(data["id"]))

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        new_data = response.data
        self.assertNotEqual(new_data["id"], data["id"])
        self.assertNotEqual(new_data["bill_number"], data["bill_number"])
        self.assertEqual(new_data["status"], "DRAFT")
        self.assertEqual(new_data["paid_amount"], "0.00")
        self.assertEqual(new_data["party"]["id"], self.supplier.id)
        self.assertEqual(len(new_data["items"]), 1)
        self.assertEqual(new_data["items"][0]["item_name"], "Cotton Fabric")
        self.assertEqual(new_data["total_amount"], data["total_amount"])

    def test_duplicate_does_not_affect_original(self) -> None:
        data = self.create_bill()
        self.client.post(self.duplicate_url(data["id"]))

        original = PurchaseBill.objects.get(id=data["id"])
        self.assertEqual(original.status, PurchaseBill.Status.DRAFT)

    def test_cannot_duplicate_another_companys_bill(self) -> None:
        data = self.create_bill()
        self.client.force_authenticate(user=self.other_user)
        response = self.client.post(self.duplicate_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


class OverdueStatusTests(PurchaseBillApiTestCase):
    """
    Uses ``self.zero_day_term`` ("Due on Bill Date") throughout so
    ``due_date == bill_date`` exactly — the simplest way to control
    overdue-ness precisely, mirroring the Sales Invoice test suite.
    """

    def test_unpaid_past_due_date_shows_as_overdue(self) -> None:
        yesterday = (timezone.localdate() - timedelta(days=1)).isoformat()
        data = self.create_bill(bill_date=yesterday, payment_term=self.zero_day_term.id)
        self.client.post(self.finalize_url(data["id"]))

        response = self.client.get(self.detail_url(data["id"]))
        self.assertEqual(response.data["status"], "OVERDUE")

    def test_unpaid_future_due_date_is_not_overdue(self) -> None:
        tomorrow = (timezone.localdate() + timedelta(days=1)).isoformat()
        data = self.create_bill(bill_date=tomorrow, payment_term=self.zero_day_term.id)
        self.client.post(self.finalize_url(data["id"]))

        response = self.client.get(self.detail_url(data["id"]))
        self.assertEqual(response.data["status"], "UNPAID")

    def test_draft_never_shows_as_overdue(self) -> None:
        yesterday = (timezone.localdate() - timedelta(days=1)).isoformat()
        data = self.create_bill(bill_date=yesterday, payment_term=self.zero_day_term.id)

        response = self.client.get(self.detail_url(data["id"]))
        self.assertEqual(response.data["status"], "DRAFT")

    def test_cancelled_never_shows_as_overdue(self) -> None:
        yesterday = (timezone.localdate() - timedelta(days=1)).isoformat()
        data = self.create_bill(bill_date=yesterday, payment_term=self.zero_day_term.id)
        self.client.post(self.finalize_url(data["id"]))
        self.client.post(self.cancel_url(data["id"]))

        response = self.client.get(self.detail_url(data["id"]))
        self.assertEqual(response.data["status"], "CANCELLED")

    def test_fully_paid_never_shows_as_overdue(self) -> None:
        yesterday = (timezone.localdate() - timedelta(days=1)).isoformat()
        data = self.create_bill(bill_date=yesterday, payment_term=self.zero_day_term.id)
        self.client.post(self.finalize_url(data["id"]))
        bill = PurchaseBill.objects.get(id=data["id"])
        bill.paid_amount = bill.total_amount
        bill.save(update_fields=["paid_amount"])

        response = self.client.get(self.detail_url(data["id"]))
        self.assertEqual(response.data["status"], "PAID")

    def test_filter_by_overdue_status(self) -> None:
        yesterday = (timezone.localdate() - timedelta(days=1)).isoformat()
        overdue_data = self.create_bill(bill_date=yesterday, payment_term=self.zero_day_term.id)
        self.client.post(self.finalize_url(overdue_data["id"]))

        tomorrow = (timezone.localdate() + timedelta(days=1)).isoformat()
        current_data = self.create_bill(bill_date=tomorrow, payment_term=self.zero_day_term.id)
        self.client.post(self.finalize_url(current_data["id"]))

        response = self.client.get(self.list_url(), {"status": "OVERDUE"})
        ids = {row["id"] for row in response.data["results"]}
        self.assertEqual(ids, {overdue_data["id"]})

        response = self.client.get(self.list_url(), {"status": "UNPAID"})
        ids = {row["id"] for row in response.data["results"]}
        self.assertEqual(ids, {current_data["id"]})


class PaymentTermIntegrationTests(PurchaseBillApiTestCase):
    """
    Worked examples for due-date resolution: due_date is always
    bill_date + resolved_term.days, resolution follows party override ->
    company default (unless the client explicitly picks a term), and once
    a bill is created its term/due date are a frozen snapshot that later
    changes to the master PaymentTerm or the party's own term can never
    retroactively alter. Mirrors apps.sales.tests.test_invoice_api's
    equivalent suite.
    """

    def test_party_without_own_term_uses_company_default(self) -> None:
        data = self.create_bill(bill_date="2026-03-01")

        self.assertEqual(data["due_date"], "2026-03-31")
        self.assertEqual(data["payment_term_days"], 30)
        self.assertEqual(data["payment_term_name"], self.default_term.name)

    def test_party_with_own_term_overrides_company_default(self) -> None:
        self.supplier.payment_term = self.sixty_day_term
        self.supplier.save(update_fields=["payment_term"])

        data = self.create_bill(bill_date="2026-03-01")

        self.assertEqual(data["due_date"], "2026-04-30")
        self.assertEqual(data["payment_term_days"], 60)

    def test_explicit_payment_term_in_payload_overrides_resolution(self) -> None:
        data = self.create_bill(bill_date="2026-03-01", payment_term=self.one_day_term.id)

        self.assertEqual(data["due_date"], "2026-03-02")
        self.assertEqual(data["payment_term_days"], 1)

    def test_zero_day_term_means_due_on_bill_date(self) -> None:
        data = self.create_bill(bill_date="2026-03-01", payment_term=self.zero_day_term.id)

        self.assertEqual(data["due_date"], "2026-03-01")
        self.assertEqual(data["payment_term_name"], "Due on Bill Date")

    def test_editing_draft_bill_date_recalculates_due_date(self) -> None:
        data = self.create_bill(bill_date="2026-03-01", payment_term=self.sixty_day_term.id)
        self.assertEqual(data["due_date"], "2026-04-30")

        payload = self.valid_payload(bill_date="2026-04-01", payment_term=self.sixty_day_term.id)
        response = self.client.put(self.detail_url(data["id"]), payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["due_date"], "2026-05-31")

    def test_editing_draft_payment_term_recalculates_due_date(self) -> None:
        data = self.create_bill(bill_date="2026-03-01")  # default 30 days
        self.assertEqual(data["due_date"], "2026-03-31")

        payload = self.valid_payload(bill_date="2026-03-01", payment_term=self.sixty_day_term.id)
        response = self.client.put(self.detail_url(data["id"]), payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["due_date"], "2026-04-30")
        self.assertEqual(response.data["payment_term_days"], 60)

    def test_finalized_bill_snapshot_survives_master_term_days_changing(self) -> None:
        data = self.create_bill(bill_date="2026-03-01", payment_term=self.sixty_day_term.id)
        self.client.post(self.finalize_url(data["id"]))

        self.sixty_day_term.days = 45
        self.sixty_day_term.name = "Due in 45 Days (renamed)"
        self.sixty_day_term.save(update_fields=["days", "name"])

        response = self.client.get(self.detail_url(data["id"]))
        self.assertEqual(response.data["due_date"], "2026-04-30")
        self.assertEqual(response.data["payment_term_days"], 60)
        self.assertEqual(response.data["payment_term_name"], "Due in 60 Days")

    def test_finalized_bill_snapshot_survives_party_term_changing(self) -> None:
        self.supplier.payment_term = self.sixty_day_term
        self.supplier.save(update_fields=["payment_term"])
        data = self.create_bill(bill_date="2026-03-01")
        self.assertEqual(data["due_date"], "2026-04-30")
        self.client.post(self.finalize_url(data["id"]))

        self.supplier.payment_term = self.one_day_term
        self.supplier.save(update_fields=["payment_term"])

        response = self.client.get(self.detail_url(data["id"]))
        self.assertEqual(response.data["due_date"], "2026-04-30")
        self.assertEqual(response.data["payment_term_days"], 60)

    def test_another_companys_payment_term_is_rejected(self) -> None:
        response = self.client.post(
            self.list_url(),
            self.valid_payload(payment_term=self.other_company_term.id),
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("payment_term", response.data["error"]["details"])

    def test_inactive_payment_term_cannot_be_used_for_new_bill(self) -> None:
        self.sixty_day_term.is_active = False
        self.sixty_day_term.save(update_fields=["is_active"])

        response = self.client.post(
            self.list_url(),
            self.valid_payload(payment_term=self.sixty_day_term.id),
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("payment_term", response.data["error"]["details"])


class SearchFilterTests(PurchaseBillApiTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.second_supplier = Party.objects.create(
            company=self.company, name="XYZ Traders", party_type=Party.PartyType.SUPPLIER
        )

    def test_search_by_bill_number(self) -> None:
        data = self.create_bill()
        response = self.client.get(self.list_url(), {"search": data["bill_number"]})
        self.assertEqual(response.data["count"], 1)

    def test_search_by_party_name(self) -> None:
        self.create_bill()
        response = self.client.get(self.list_url(), {"search": "ABC Textile"})
        self.assertEqual(response.data["count"], 1)

    def test_filter_by_party(self) -> None:
        self.create_bill()
        response = self.client.get(self.list_url(), {"party": self.second_supplier.id})
        self.assertEqual(response.data["count"], 0)

        response = self.client.get(self.list_url(), {"party": self.supplier.id})
        self.assertEqual(response.data["count"], 1)

    def test_filter_by_date_range(self) -> None:
        self.create_bill(bill_date="2026-01-01")

        response = self.client.get(
            self.list_url(), {"date_from": "2026-01-01", "date_to": "2026-01-31"}
        )
        self.assertEqual(response.data["count"], 1)

        response = self.client.get(
            self.list_url(), {"date_from": "2026-02-01", "date_to": "2026-02-28"}
        )
        self.assertEqual(response.data["count"], 0)

    def test_filter_by_draft_status(self) -> None:
        self.create_bill()
        response = self.client.get(self.list_url(), {"status": "DRAFT"})
        self.assertEqual(response.data["count"], 1)

    def test_invalid_party_param_is_ignored_not_500(self) -> None:
        response = self.client.get(self.list_url(), {"party": "not-a-number"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)


class PdfGenerationTests(PurchaseBillApiTestCase):
    def test_pdf_endpoint_returns_pdf(self) -> None:
        data = self.create_bill()
        response = self.client.get(self.pdf_url(data["id"]))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertTrue(response.content.startswith(b"%PDF"))

    def test_cannot_download_another_companys_bill_pdf(self) -> None:
        data = self.create_bill()
        self.client.force_authenticate(user=self.other_user)
        response = self.client.get(self.pdf_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


class CompanyIsolationTests(PurchaseBillApiTestCase):
    """
    Explicit, cross-cutting coverage of every action against another
    company's bill — GET/UPDATE/DELETE/FINALIZE/CANCEL/DUPLICATE/PDF must
    all 404, never leaking whether the record exists.
    """

    def setUp(self) -> None:
        super().setUp()
        data = self.create_bill()
        self.bill_id = data["id"]
        self.client.force_authenticate(user=self.other_user)

    def test_get_404s(self) -> None:
        self.assertEqual(
            self.client.get(self.detail_url(self.bill_id)).status_code, status.HTTP_404_NOT_FOUND
        )

    def test_update_404s(self) -> None:
        response = self.client.put(
            self.detail_url(self.bill_id), self.valid_payload(), format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_delete_404s(self) -> None:
        self.assertEqual(
            self.client.delete(self.detail_url(self.bill_id)).status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_finalize_404s(self) -> None:
        self.assertEqual(
            self.client.post(self.finalize_url(self.bill_id)).status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_cancel_404s(self) -> None:
        self.assertEqual(
            self.client.post(self.cancel_url(self.bill_id)).status_code, status.HTTP_404_NOT_FOUND
        )

    def test_duplicate_404s(self) -> None:
        self.assertEqual(
            self.client.post(self.duplicate_url(self.bill_id)).status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_pdf_404s(self) -> None:
        self.assertEqual(
            self.client.get(self.pdf_url(self.bill_id)).status_code, status.HTTP_404_NOT_FOUND
        )
