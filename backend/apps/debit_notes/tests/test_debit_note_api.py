from decimal import Decimal

from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.companies.models import Company
from apps.debit_notes.models import DebitNote
from apps.items.models import Item, ItemCategory, Unit
from apps.parties.models import Party
from apps.purchases.models import PurchaseBill
from apps.purchases.services import apply_calculated_items, finalize_bill, generate_bill_number
from apps.users.models import User


class DebitNoteApiTestCase(APITestCase):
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
            purchase_price=Decimal("2000.00"),
            gst_rate=Decimal("5.00"),
        )

        self.bill = self._finalized_bill(self.supplier, total=Decimal("50000.00"))
        self.other_supplier_bill = self._finalized_bill(self.both_party, total=Decimal("20000.00"))

        self.client.force_authenticate(user=self.user)

    def _finalized_bill(self, party: Party, *, total: Decimal) -> PurchaseBill:
        quantity = total / Decimal("2000.00")
        bill = PurchaseBill.objects.create(
            company=self.company,
            bill_number=generate_bill_number(self.company),
            party=party,
            bill_date=timezone.localdate(),
            due_date=timezone.localdate(),
            tax_mode=PurchaseBill.TaxMode.NO_TAX,
        )
        apply_calculated_items(
            bill,
            [
                {
                    "item_id": self.item.id,
                    "item_name": self.item.name,
                    "item_code": self.item.item_code,
                    "hsn_sac": self.item.hsn_sac,
                    "unit_name": self.unit.name,
                    "description": "",
                    "quantity": quantity,
                    "rate": Decimal("2000.00"),
                    "discount_type": "PERCENTAGE",
                    "discount_value": Decimal("0"),
                    "gst_rate": Decimal("0"),
                }
            ],
        )
        finalize_bill(bill)
        return bill

    # --- URL helpers ---------------------------------------------------

    def list_url(self) -> str:
        return reverse("debit_notes:debit-note-list")

    def detail_url(self, pk: int) -> str:
        return reverse("debit_notes:debit-note-detail", args=[pk])

    def record_url(self, pk: int) -> str:
        return reverse("debit_notes:debit-note-record", args=[pk])

    def cancel_url(self, pk: int) -> str:
        return reverse("debit_notes:debit-note-cancel", args=[pk])

    def duplicate_url(self, pk: int) -> str:
        return reverse("debit_notes:debit-note-duplicate", args=[pk])

    def pdf_url(self, pk: int) -> str:
        return reverse("debit_notes:debit-note-pdf", args=[pk])

    def debitable_bills_url(self) -> str:
        return reverse("purchases:purchase-bill-debitable")

    # --- Payload / creation helpers --------------------------------------

    def valid_payload(self, **overrides) -> dict:
        payload = {
            "party": self.supplier.id,
            "purchase_bill": self.bill.id,
            "debit_note_date": timezone.localdate().isoformat(),
            "reason": "PURCHASE_RETURN",
            "description": "Goods returned to supplier.",
            "tax_mode": "NO_TAX",
            "discount_type": "PERCENTAGE",
            "discount_value": "0",
            "notes": "",
            "terms_and_conditions": "",
            "items": [
                {
                    "item": self.item.id,
                    "description": "",
                    "quantity": "5",
                    "rate": "2000.00",
                    "discount_type": "PERCENTAGE",
                    "discount_value": "0",
                    "gst_rate": "0",
                }
            ],
        }
        payload.update(overrides)
        return payload

    def create_debit_note(self, **overrides) -> dict:
        response = self.client.post(self.list_url(), self.valid_payload(**overrides), format="json")
        assert response.status_code == status.HTTP_201_CREATED, response.data
        return response.data


class AuthenticationAndIsolationTests(DebitNoteApiTestCase):
    def test_list_requires_authentication(self) -> None:
        self.client.force_authenticate(user=None)
        response = self.client.get(self.list_url())
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_user_without_company_is_forbidden(self) -> None:
        companyless = User.objects.create_user(
            email="no-company@example.com", password="Str0ng-Passw0rd!"
        )
        self.client.force_authenticate(user=companyless)
        response = self.client.get(self.list_url())
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)


class DebitNoteCreationTests(DebitNoteApiTestCase):
    def test_create_draft_debit_note(self) -> None:
        data = self.create_debit_note()
        self.assertEqual(data["status"], "DRAFT")
        self.assertEqual(data["total_amount"], "10000.00")
        self.assertEqual(len(data["items"]), 1)
        self.assertTrue(data["debit_note_number"].startswith("DN-"))

    def test_create_with_multiple_items(self) -> None:
        data = self.create_debit_note(
            items=[
                {
                    "item": self.item.id,
                    "description": "",
                    "quantity": "2",
                    "rate": "2000.00",
                    "discount_type": "PERCENTAGE",
                    "discount_value": "0",
                    "gst_rate": "0",
                },
                {
                    "item": self.item.id,
                    "description": "",
                    "quantity": "3",
                    "rate": "1000.00",
                    "discount_type": "PERCENTAGE",
                    "discount_value": "0",
                    "gst_rate": "0",
                },
            ]
        )
        self.assertEqual(data["total_amount"], "7000.00")
        self.assertEqual(len(data["items"]), 2)

    def test_both_type_party_accepted(self) -> None:
        data = self.create_debit_note(
            party=self.both_party.id, purchase_bill=self.other_supplier_bill.id
        )
        self.assertEqual(data["party"]["id"], self.both_party.id)

    def test_customer_only_party_rejected(self) -> None:
        response = self.client.post(
            self.list_url(), self.valid_payload(party=self.customer_only.id), format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("party", response.data["error"]["details"])

    def test_cross_company_party_rejected(self) -> None:
        response = self.client.post(
            self.list_url(),
            self.valid_payload(party=self.other_company_supplier.id),
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("party", response.data["error"]["details"])

    def test_different_supplier_bill_rejected(self) -> None:
        response = self.client.post(
            self.list_url(),
            self.valid_payload(purchase_bill=self.other_supplier_bill.id),
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("purchase_bill", response.data["error"]["details"])

    def test_cross_company_bill_rejected(self) -> None:
        other_bill = PurchaseBill.objects.create(
            company=self.other_company,
            bill_number=generate_bill_number(self.other_company),
            party=self.other_company_supplier,
            bill_date=timezone.localdate(),
            due_date=timezone.localdate(),
        )
        response = self.client.post(
            self.list_url(), self.valid_payload(purchase_bill=other_bill.id), format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("purchase_bill", response.data["error"]["details"])

    def test_draft_bill_rejected(self) -> None:
        draft_bill = PurchaseBill.objects.create(
            company=self.company,
            bill_number=generate_bill_number(self.company),
            party=self.supplier,
            bill_date=timezone.localdate(),
            due_date=timezone.localdate(),
        )
        response = self.client.post(
            self.list_url(), self.valid_payload(purchase_bill=draft_bill.id), format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("purchase_bill", response.data["error"]["details"])

    def test_cancelled_bill_rejected(self) -> None:
        from apps.purchases.services import cancel_bill

        cancellable_bill = self._finalized_bill(self.supplier, total=Decimal("2000.00"))
        cancel_bill(cancellable_bill)
        response = self.client.post(
            self.list_url(), self.valid_payload(purchase_bill=cancellable_bill.id), format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("purchase_bill", response.data["error"]["details"])

    def test_over_adjustment_rejected_at_creation(self) -> None:
        response = self.client.post(
            self.list_url(),
            self.valid_payload(
                items=[
                    {
                        "item": self.item.id,
                        "description": "",
                        "quantity": "30",
                        "rate": "2000.00",
                        "discount_type": "PERCENTAGE",
                        "discount_value": "0",
                        "gst_rate": "0",
                    }
                ]
            ),
            format="json",
        )
        # 30 * 2000 = 60000 > bill total of 50000 — rejected immediately.
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_payment_out_reduces_eligible_amount_at_record(self) -> None:
        """Spec §29 over-adjustment scenario: PB 50000, PO 40000 -> only 10000 eligible."""
        from apps.payments.services import create_payment_out, pay_payment_out

        payment = create_payment_out(
            company=self.company,
            created_by=self.user,
            party=self.supplier,
            payment_date=timezone.localdate(),
            amount=Decimal("40000.00"),
            payment_mode="OTHER",
            reference_number="",
            notes="",
            allocations=[{"purchase_bill": self.bill, "amount": Decimal("40000.00")}],
        )
        pay_payment_out(payment)

        ok_data = self.create_debit_note(
            items=[
                {
                    "item": self.item.id,
                    "description": "",
                    "quantity": "5",
                    "rate": "2000.00",
                    "discount_type": "PERCENTAGE",
                    "discount_value": "0",
                    "gst_rate": "0",
                }
            ]
        )
        record_response = self.client.post(self.record_url(ok_data["id"]))
        self.assertEqual(record_response.status_code, status.HTTP_200_OK)

        # All ₹50,000 of eligible capacity is now consumed (₹40,000 paid +
        # ₹10,000 debit note) — even drafting a further debit note against
        # this bill is rejected immediately, same discipline as Payment
        # Out/Credit Note validating at every save.
        too_much_response = self.client.post(
            self.list_url(),
            self.valid_payload(
                items=[
                    {
                        "item": self.item.id,
                        "description": "",
                        "quantity": "1",
                        "rate": "1.00",
                        "discount_type": "PERCENTAGE",
                        "discount_value": "0",
                        "gst_rate": "0",
                    }
                ]
            ),
            format="json",
        )
        self.assertEqual(too_much_response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_over_adjustment_rejected_at_record_when_another_debit_note_intervenes(self) -> None:
        """
        Two drafts against the same bill can each individually fit alone,
        but recording both must not let their combined total exceed the
        bill's eligible amount (§10/§29 concurrency/race rule, checked
        here without an actual thread race).
        """
        first = self.create_debit_note()
        second = self.create_debit_note(
            items=[
                {
                    "item": self.item.id,
                    "description": "",
                    "quantity": "21",
                    "rate": "2000.00",
                    "discount_type": "PERCENTAGE",
                    "discount_value": "0",
                    "gst_rate": "0",
                }
            ]
        )
        # first: 10000, second: 42000 -> combined 52000 > 50000 eligible.
        self.client.post(self.record_url(first["id"]))
        response = self.client.post(self.record_url(second["id"]))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_client_supplied_totals_are_ignored(self) -> None:
        response = self.client.post(
            self.list_url(),
            {
                **self.valid_payload(),
                "total_amount": "1.00",
                "status": "RECORDED",
                "debit_note_number": "DN-9999",
                "adjusted_amount": "999.00",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["total_amount"], "10000.00")
        self.assertEqual(response.data["status"], "DRAFT")
        self.assertEqual(response.data["adjusted_amount"], "0.00")
        self.assertNotEqual(response.data["debit_note_number"], "DN-9999")


class DebitNoteEditingTests(DebitNoteApiTestCase):
    def test_draft_can_be_updated(self) -> None:
        data = self.create_debit_note()
        response = self.client.put(
            self.detail_url(data["id"]),
            self.valid_payload(
                items=[
                    {
                        "item": self.item.id,
                        "description": "",
                        "quantity": "6",
                        "rate": "2000.00",
                        "discount_type": "PERCENTAGE",
                        "discount_value": "0",
                        "gst_rate": "0",
                    }
                ]
            ),
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["total_amount"], "12000.00")

    def test_draft_can_be_deleted(self) -> None:
        data = self.create_debit_note()
        response = self.client.delete(self.detail_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(DebitNote.objects.filter(id=data["id"]).exists())

    def test_recorded_cannot_be_edited(self) -> None:
        data = self.create_debit_note()
        self.client.post(self.record_url(data["id"]))
        response = self.client.put(self.detail_url(data["id"]), self.valid_payload(), format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_recorded_cannot_be_deleted(self) -> None:
        data = self.create_debit_note()
        self.client.post(self.record_url(data["id"]))
        response = self.client.delete(self.detail_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


class RecordAndCancelTests(DebitNoteApiTestCase):
    def test_record_creates_adjustment(self) -> None:
        data = self.create_debit_note()
        response = self.client.post(self.record_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["status"], "FULLY_ADJUSTED")
        self.assertEqual(response.data["adjusted_amount"], "10000.00")
        self.assertEqual(response.data["remaining_amount"], "0.00")

    def test_record_twice_rejected(self) -> None:
        data = self.create_debit_note()
        self.client.post(self.record_url(data["id"]))
        response = self.client.post(self.record_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cancel_requires_non_draft(self) -> None:
        data = self.create_debit_note()
        response = self.client.post(self.cancel_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cancel_recorded_debit_note(self) -> None:
        data = self.create_debit_note()
        self.client.post(self.record_url(data["id"]))
        response = self.client.post(self.cancel_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["status"], "CANCELLED")

    def test_cancel_twice_rejected(self) -> None:
        data = self.create_debit_note()
        self.client.post(self.record_url(data["id"]))
        self.client.post(self.cancel_url(data["id"]))
        response = self.client.post(self.cancel_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


class DuplicateDebitNoteTests(DebitNoteApiTestCase):
    def test_duplicate_creates_new_draft(self) -> None:
        data = self.create_debit_note()
        self.client.post(self.record_url(data["id"]))

        response = self.client.post(self.duplicate_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        new_debit_note = response.data
        self.assertNotEqual(new_debit_note["id"], data["id"])
        self.assertNotEqual(new_debit_note["debit_note_number"], data["debit_note_number"])
        self.assertEqual(new_debit_note["status"], "DRAFT")
        self.assertEqual(new_debit_note["total_amount"], "10000.00")


class PurchaseBillIntegrationApiTests(DebitNoteApiTestCase):
    def test_end_to_end_scenario(self) -> None:
        """Spec §32 end-to-end scenario, through the API."""
        from apps.payments.services import create_payment_out, pay_payment_out

        payment = create_payment_out(
            company=self.company,
            created_by=self.user,
            party=self.supplier,
            payment_date=timezone.localdate(),
            amount=Decimal("30000.00"),
            payment_mode="OTHER",
            reference_number="",
            notes="",
            allocations=[{"purchase_bill": self.bill, "amount": Decimal("30000.00")}],
        )
        pay_payment_out(payment)

        bill_response = self.client.get(
            reverse("purchases:purchase-bill-detail", args=[self.bill.id])
        )
        self.assertEqual(bill_response.data["balance_amount"], "20000.00")

        dn_data = self.create_debit_note()
        self.client.post(self.record_url(dn_data["id"]))

        bill_response = self.client.get(
            reverse("purchases:purchase-bill-detail", args=[self.bill.id])
        )
        self.assertEqual(bill_response.data["paid_amount"], "30000.00")
        self.assertEqual(bill_response.data["debited_amount"], "10000.00")
        self.assertEqual(bill_response.data["balance_amount"], "10000.00")
        self.assertEqual(bill_response.data["status"], "PARTIALLY_PAID")

        self.client.post(self.cancel_url(dn_data["id"]))

        bill_response = self.client.get(
            reverse("purchases:purchase-bill-detail", args=[self.bill.id])
        )
        self.assertEqual(bill_response.data["debited_amount"], "0.00")
        self.assertEqual(bill_response.data["balance_amount"], "20000.00")


class DebitableBillsEndpointTests(DebitNoteApiTestCase):
    def test_debitable_bills_include_fully_paid(self) -> None:
        from apps.payments.services import create_payment_out, pay_payment_out

        payment = create_payment_out(
            company=self.company,
            created_by=self.user,
            party=self.supplier,
            payment_date=timezone.localdate(),
            amount=Decimal("50000.00"),
            payment_mode="OTHER",
            reference_number="",
            notes="",
            allocations=[{"purchase_bill": self.bill, "amount": Decimal("50000.00")}],
        )
        pay_payment_out(payment)

        response = self.client.get(self.debitable_bills_url(), {"party": self.supplier.id})
        ids = [row["id"] for row in response.data]
        self.assertIn(self.bill.id, ids)

    def test_debitable_bills_exclude_draft_and_cancelled(self) -> None:
        draft_bill = PurchaseBill.objects.create(
            company=self.company,
            bill_number=generate_bill_number(self.company),
            party=self.supplier,
            bill_date=timezone.localdate(),
            due_date=timezone.localdate(),
        )
        response = self.client.get(self.debitable_bills_url(), {"party": self.supplier.id})
        ids = [row["id"] for row in response.data]
        self.assertNotIn(draft_bill.id, ids)


class SearchFilterTests(DebitNoteApiTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.dn1 = self.create_debit_note()
        self.dn2 = self.create_debit_note(
            reason="DAMAGED_GOODS",
            items=[
                {
                    "item": self.item.id,
                    "description": "",
                    "quantity": "2",
                    "rate": "2000.00",
                    "discount_type": "PERCENTAGE",
                    "discount_value": "0",
                    "gst_rate": "0",
                }
            ],
        )
        self.client.post(self.record_url(self.dn2["id"]))

    def test_filter_by_status(self) -> None:
        response = self.client.get(self.list_url(), {"status": "FULLY_ADJUSTED"})
        ids = [row["id"] for row in response.data["results"]]
        self.assertEqual(ids, [self.dn2["id"]])

    def test_filter_by_reason(self) -> None:
        response = self.client.get(self.list_url(), {"reason": "DAMAGED_GOODS"})
        ids = [row["id"] for row in response.data["results"]]
        self.assertEqual(ids, [self.dn2["id"]])

    def test_filter_by_purchase_bill(self) -> None:
        response = self.client.get(self.list_url(), {"purchase_bill": self.bill.id})
        self.assertEqual(len(response.data["results"]), 2)

    def test_search_by_debit_note_number(self) -> None:
        response = self.client.get(self.list_url(), {"search": self.dn1["debit_note_number"]})
        ids = [row["id"] for row in response.data["results"]]
        self.assertEqual(ids, [self.dn1["id"]])

    def test_search_by_bill_number(self) -> None:
        response = self.client.get(self.list_url(), {"search": self.bill.bill_number})
        self.assertEqual(len(response.data["results"]), 2)


class DebitNotePDFTests(DebitNoteApiTestCase):
    def test_pdf_download(self) -> None:
        data = self.create_debit_note()
        response = self.client.get(self.pdf_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response["Content-Type"], "application/pdf")


class CompanyIsolationTests(DebitNoteApiTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.dn_data = self.create_debit_note()
        self.client.post(self.record_url(self.dn_data["id"]))
        self.client.force_authenticate(user=self.other_user)

    def test_get_other_company_debit_note_404s(self) -> None:
        response = self.client.get(self.detail_url(self.dn_data["id"]))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_update_other_company_debit_note_404s(self) -> None:
        response = self.client.put(
            self.detail_url(self.dn_data["id"]), self.valid_payload(), format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_record_other_company_debit_note_404s(self) -> None:
        response = self.client.post(self.record_url(self.dn_data["id"]))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_cancel_other_company_debit_note_404s(self) -> None:
        response = self.client.post(self.cancel_url(self.dn_data["id"]))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_duplicate_other_company_debit_note_404s(self) -> None:
        response = self.client.post(self.duplicate_url(self.dn_data["id"]))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_pdf_other_company_debit_note_404s(self) -> None:
        response = self.client.get(self.pdf_url(self.dn_data["id"]))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_list_never_includes_other_companys_debit_notes(self) -> None:
        response = self.client.get(self.list_url())
        ids = [row["id"] for row in response.data["results"]]
        self.assertNotIn(self.dn_data["id"], ids)

    def test_cannot_use_other_companys_bill(self) -> None:
        response = self.client.post(
            self.list_url(),
            self.valid_payload(party=self.other_company_supplier.id, purchase_bill=self.bill.id),
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
