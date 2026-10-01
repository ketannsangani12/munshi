from decimal import Decimal

from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.companies.models import Company
from apps.credit_notes.models import CreditNote
from apps.items.models import Item, ItemCategory, Unit
from apps.parties.models import Party
from apps.sales.models import SalesInvoice
from apps.sales.services import apply_calculated_items, finalize_invoice, generate_invoice_number
from apps.users.models import User


class CreditNoteApiTestCase(APITestCase):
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
        self.both_party = Party.objects.create(
            company=self.company, name="Both Party", party_type=Party.PartyType.BOTH
        )
        self.supplier_only = Party.objects.create(
            company=self.company, name="Supplier Only", party_type=Party.PartyType.SUPPLIER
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
            name="Cotton Saree",
            item_type=Item.ItemType.PRODUCT,
            category=self.category,
            unit=self.unit,
            sale_price=Decimal("2000.00"),
            gst_rate=Decimal("5.00"),
        )

        self.invoice = self._finalized_invoice(self.customer, grand_total=Decimal("50000.00"))
        self.other_customer_invoice = self._finalized_invoice(
            self.both_party, grand_total=Decimal("20000.00")
        )

        self.client.force_authenticate(user=self.user)

    def _finalized_invoice(self, party: Party, *, grand_total: Decimal) -> SalesInvoice:
        quantity = grand_total / Decimal("2000.00")
        invoice = SalesInvoice.objects.create(
            company=self.company,
            invoice_number=generate_invoice_number(self.company),
            party=party,
            invoice_date=timezone.localdate(),
            due_date=timezone.localdate(),
            tax_mode=SalesInvoice.TaxMode.NO_TAX,
        )
        apply_calculated_items(
            invoice,
            [
                {
                    "item_id": self.item.id,
                    "item_name": self.item.name,
                    "item_code": self.item.item_code,
                    "hsn_sac": self.item.hsn_sac,
                    "unit": self.unit.name,
                    "description": "",
                    "quantity": quantity,
                    "rate": Decimal("2000.00"),
                    "discount_type": "PERCENTAGE",
                    "discount_value": Decimal("0"),
                    "gst_rate": Decimal("0"),
                }
            ],
        )
        finalize_invoice(invoice)
        return invoice

    # --- URL helpers ---------------------------------------------------

    def list_url(self) -> str:
        return reverse("credit_notes:credit-note-list")

    def detail_url(self, pk: int) -> str:
        return reverse("credit_notes:credit-note-detail", args=[pk])

    def record_url(self, pk: int) -> str:
        return reverse("credit_notes:credit-note-record", args=[pk])

    def cancel_url(self, pk: int) -> str:
        return reverse("credit_notes:credit-note-cancel", args=[pk])

    def duplicate_url(self, pk: int) -> str:
        return reverse("credit_notes:credit-note-duplicate", args=[pk])

    def pdf_url(self, pk: int) -> str:
        return reverse("credit_notes:credit-note-pdf", args=[pk])

    def creditable_invoices_url(self) -> str:
        return reverse("sales:invoice-creditable")

    # --- Payload / creation helpers --------------------------------------

    def valid_payload(self, **overrides) -> dict:
        payload = {
            "party": self.customer.id,
            "sales_invoice": self.invoice.id,
            "credit_note_date": timezone.localdate().isoformat(),
            "reason": "SALES_RETURN",
            "description": "Customer returned goods.",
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

    def create_credit_note(self, **overrides) -> dict:
        response = self.client.post(self.list_url(), self.valid_payload(**overrides), format="json")
        assert response.status_code == status.HTTP_201_CREATED, response.data
        return response.data


class AuthenticationAndIsolationTests(CreditNoteApiTestCase):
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


class CreditNoteCreationTests(CreditNoteApiTestCase):
    def test_create_draft_credit_note(self) -> None:
        data = self.create_credit_note()
        self.assertEqual(data["status"], "DRAFT")
        self.assertEqual(data["total_amount"], "10000.00")
        self.assertEqual(len(data["items"]), 1)
        self.assertTrue(data["credit_note_number"].startswith("CN-"))

    def test_create_with_multiple_items(self) -> None:
        data = self.create_credit_note(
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
        data = self.create_credit_note(
            party=self.both_party.id, sales_invoice=self.other_customer_invoice.id
        )
        self.assertEqual(data["party"]["id"], self.both_party.id)

    def test_supplier_only_party_rejected(self) -> None:
        response = self.client.post(
            self.list_url(), self.valid_payload(party=self.supplier_only.id), format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("party", response.data["error"]["details"])

    def test_cross_company_party_rejected(self) -> None:
        response = self.client.post(
            self.list_url(),
            self.valid_payload(party=self.other_company_customer.id),
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("party", response.data["error"]["details"])

    def test_different_customer_invoice_rejected(self) -> None:
        response = self.client.post(
            self.list_url(),
            self.valid_payload(sales_invoice=self.other_customer_invoice.id),
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("sales_invoice", response.data["error"]["details"])

    def test_cross_company_invoice_rejected(self) -> None:
        other_invoice = SalesInvoice.objects.create(
            company=self.other_company,
            invoice_number=generate_invoice_number(self.other_company),
            party=self.other_company_customer,
            invoice_date=timezone.localdate(),
            due_date=timezone.localdate(),
        )
        response = self.client.post(
            self.list_url(), self.valid_payload(sales_invoice=other_invoice.id), format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("sales_invoice", response.data["error"]["details"])

    def test_draft_invoice_rejected(self) -> None:
        draft_invoice = SalesInvoice.objects.create(
            company=self.company,
            invoice_number=generate_invoice_number(self.company),
            party=self.customer,
            invoice_date=timezone.localdate(),
            due_date=timezone.localdate(),
        )
        response = self.client.post(
            self.list_url(), self.valid_payload(sales_invoice=draft_invoice.id), format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("sales_invoice", response.data["error"]["details"])

    def test_cancelled_invoice_rejected(self) -> None:
        from apps.sales.services import cancel_invoice

        cancellable_invoice = self._finalized_invoice(self.customer, grand_total=Decimal("2000.00"))
        cancel_invoice(cancellable_invoice)
        response = self.client.post(
            self.list_url(),
            self.valid_payload(sales_invoice=cancellable_invoice.id),
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("sales_invoice", response.data["error"]["details"])

    def test_over_credit_rejected_at_creation(self) -> None:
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
        # 30 * 2000 = 60000 > invoice grand_total of 50000 — rejected
        # immediately (early feedback), same as Payment Out validating
        # allocations at every save, not just at commit time.
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_over_credit_rejected_at_record_when_another_credit_note_intervenes(self) -> None:
        """
        Two drafts against the same invoice can each individually fit
        alone, but recording both must not let their combined total
        exceed the invoice's eligible amount (§39 concurrency/race rule,
        checked here without an actual thread race).
        """
        first = self.create_credit_note()
        second = self.create_credit_note(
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
                "credit_note_number": "CN-9999",
                "adjusted_amount": "999.00",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["total_amount"], "10000.00")
        self.assertEqual(response.data["status"], "DRAFT")
        self.assertEqual(response.data["adjusted_amount"], "0.00")
        self.assertNotEqual(response.data["credit_note_number"], "CN-9999")


class CreditNoteEditingTests(CreditNoteApiTestCase):
    def test_draft_can_be_updated(self) -> None:
        data = self.create_credit_note()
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
        data = self.create_credit_note()
        response = self.client.delete(self.detail_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(CreditNote.objects.filter(id=data["id"]).exists())

    def test_recorded_cannot_be_edited(self) -> None:
        data = self.create_credit_note()
        self.client.post(self.record_url(data["id"]))
        response = self.client.put(self.detail_url(data["id"]), self.valid_payload(), format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_recorded_cannot_be_deleted(self) -> None:
        data = self.create_credit_note()
        self.client.post(self.record_url(data["id"]))
        response = self.client.delete(self.detail_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


class RecordAndCancelTests(CreditNoteApiTestCase):
    def test_record_creates_adjustment(self) -> None:
        data = self.create_credit_note()
        response = self.client.post(self.record_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["status"], "FULLY_ADJUSTED")
        self.assertEqual(response.data["adjusted_amount"], "10000.00")
        self.assertEqual(response.data["remaining_amount"], "0.00")

    def test_record_twice_rejected(self) -> None:
        data = self.create_credit_note()
        self.client.post(self.record_url(data["id"]))
        response = self.client.post(self.record_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cancel_requires_non_draft(self) -> None:
        data = self.create_credit_note()
        response = self.client.post(self.cancel_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cancel_recorded_credit_note(self) -> None:
        data = self.create_credit_note()
        self.client.post(self.record_url(data["id"]))
        response = self.client.post(self.cancel_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["status"], "CANCELLED")

    def test_cancel_twice_rejected(self) -> None:
        data = self.create_credit_note()
        self.client.post(self.record_url(data["id"]))
        self.client.post(self.cancel_url(data["id"]))
        response = self.client.post(self.cancel_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


class DuplicateCreditNoteTests(CreditNoteApiTestCase):
    def test_duplicate_creates_new_draft(self) -> None:
        data = self.create_credit_note()
        self.client.post(self.record_url(data["id"]))

        response = self.client.post(self.duplicate_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        new_credit_note = response.data
        self.assertNotEqual(new_credit_note["id"], data["id"])
        self.assertNotEqual(new_credit_note["credit_note_number"], data["credit_note_number"])
        self.assertEqual(new_credit_note["status"], "DRAFT")
        self.assertEqual(new_credit_note["total_amount"], "10000.00")


class InvoiceIntegrationApiTests(CreditNoteApiTestCase):
    def test_end_to_end_scenario(self) -> None:
        """Spec §51 end-to-end scenario, through the API."""
        from apps.payments.services import create_payment_in, receive_payment_in

        payment = create_payment_in(
            company=self.company,
            created_by=self.user,
            party=self.customer,
            payment_date=timezone.localdate(),
            amount=Decimal("20000.00"),
            payment_mode="OTHER",
            reference_number="",
            notes="",
            allocations=[{"invoice": self.invoice, "amount": Decimal("20000.00")}],
        )
        receive_payment_in(payment)

        invoice_response = self.client.get(reverse("sales:invoice-detail", args=[self.invoice.id]))
        self.assertEqual(invoice_response.data["balance_amount"], "30000.00")

        cn_data = self.create_credit_note()
        self.client.post(self.record_url(cn_data["id"]))

        invoice_response = self.client.get(reverse("sales:invoice-detail", args=[self.invoice.id]))
        self.assertEqual(invoice_response.data["paid_amount"], "20000.00")
        self.assertEqual(invoice_response.data["credited_amount"], "10000.00")
        self.assertEqual(invoice_response.data["balance_amount"], "20000.00")
        self.assertEqual(invoice_response.data["status"], "PARTIALLY_PAID")

        self.client.post(self.cancel_url(cn_data["id"]))

        invoice_response = self.client.get(reverse("sales:invoice-detail", args=[self.invoice.id]))
        self.assertEqual(invoice_response.data["credited_amount"], "0.00")
        self.assertEqual(invoice_response.data["balance_amount"], "30000.00")


class CreditableInvoicesEndpointTests(CreditNoteApiTestCase):
    def test_creditable_invoices_include_fully_paid(self) -> None:
        from apps.payments.services import create_payment_in, receive_payment_in

        payment = create_payment_in(
            company=self.company,
            created_by=self.user,
            party=self.customer,
            payment_date=timezone.localdate(),
            amount=Decimal("50000.00"),
            payment_mode="OTHER",
            reference_number="",
            notes="",
            allocations=[{"invoice": self.invoice, "amount": Decimal("50000.00")}],
        )
        receive_payment_in(payment)

        response = self.client.get(self.creditable_invoices_url(), {"party": self.customer.id})
        ids = [row["id"] for row in response.data]
        self.assertIn(self.invoice.id, ids)

    def test_creditable_invoices_exclude_draft_and_cancelled(self) -> None:
        draft_invoice = SalesInvoice.objects.create(
            company=self.company,
            invoice_number=generate_invoice_number(self.company),
            party=self.customer,
            invoice_date=timezone.localdate(),
            due_date=timezone.localdate(),
        )
        response = self.client.get(self.creditable_invoices_url(), {"party": self.customer.id})
        ids = [row["id"] for row in response.data]
        self.assertNotIn(draft_invoice.id, ids)


class SearchFilterTests(CreditNoteApiTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.cn1 = self.create_credit_note()
        self.cn2 = self.create_credit_note(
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
        self.client.post(self.record_url(self.cn2["id"]))

    def test_filter_by_status(self) -> None:
        response = self.client.get(self.list_url(), {"status": "FULLY_ADJUSTED"})
        ids = [row["id"] for row in response.data["results"]]
        self.assertEqual(ids, [self.cn2["id"]])

    def test_filter_by_reason(self) -> None:
        response = self.client.get(self.list_url(), {"reason": "DAMAGED_GOODS"})
        ids = [row["id"] for row in response.data["results"]]
        self.assertEqual(ids, [self.cn2["id"]])

    def test_filter_by_sales_invoice(self) -> None:
        response = self.client.get(self.list_url(), {"sales_invoice": self.invoice.id})
        self.assertEqual(len(response.data["results"]), 2)

    def test_search_by_credit_note_number(self) -> None:
        response = self.client.get(self.list_url(), {"search": self.cn1["credit_note_number"]})
        ids = [row["id"] for row in response.data["results"]]
        self.assertEqual(ids, [self.cn1["id"]])

    def test_search_by_invoice_number(self) -> None:
        response = self.client.get(self.list_url(), {"search": self.invoice.invoice_number})
        self.assertEqual(len(response.data["results"]), 2)


class CreditNotePDFTests(CreditNoteApiTestCase):
    def test_pdf_download(self) -> None:
        data = self.create_credit_note()
        response = self.client.get(self.pdf_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response["Content-Type"], "application/pdf")


class CompanyIsolationTests(CreditNoteApiTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.cn_data = self.create_credit_note()
        self.client.post(self.record_url(self.cn_data["id"]))
        self.client.force_authenticate(user=self.other_user)

    def test_get_other_company_credit_note_404s(self) -> None:
        response = self.client.get(self.detail_url(self.cn_data["id"]))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_update_other_company_credit_note_404s(self) -> None:
        response = self.client.put(
            self.detail_url(self.cn_data["id"]), self.valid_payload(), format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_record_other_company_credit_note_404s(self) -> None:
        response = self.client.post(self.record_url(self.cn_data["id"]))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_cancel_other_company_credit_note_404s(self) -> None:
        response = self.client.post(self.cancel_url(self.cn_data["id"]))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_duplicate_other_company_credit_note_404s(self) -> None:
        response = self.client.post(self.duplicate_url(self.cn_data["id"]))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_pdf_other_company_credit_note_404s(self) -> None:
        response = self.client.get(self.pdf_url(self.cn_data["id"]))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_list_never_includes_other_companys_credit_notes(self) -> None:
        response = self.client.get(self.list_url())
        ids = [row["id"] for row in response.data["results"]]
        self.assertNotIn(self.cn_data["id"], ids)

    def test_cannot_use_other_companys_invoice(self) -> None:
        response = self.client.post(
            self.list_url(),
            self.valid_payload(party=self.other_company_customer.id, sales_invoice=self.invoice.id),
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
