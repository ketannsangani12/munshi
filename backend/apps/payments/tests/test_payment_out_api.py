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
from apps.payments.models import PaymentOut
from apps.purchases import services as purchase_services
from apps.purchases.models import PurchaseBill
from apps.users.models import User


class PaymentOutApiTestCase(APITestCase):
    """Shared fixtures: two companies, a supplier, a customer-only party, and one finalized bill."""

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
        self.inactive_supplier = Party.objects.create(
            company=self.company,
            name="Inactive Supplier",
            party_type=Party.PartyType.SUPPLIER,
            is_active=False,
        )
        self.other_company_party = Party.objects.create(
            company=self.other_company, name="Other Co Party", party_type=Party.PartyType.SUPPLIER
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
        self.bill = self._finalized_bill(self.company, self.supplier, Decimal("50000"))
        self.other_company_bill = self._finalized_bill(
            self.other_company, self.other_company_party, Decimal("10000")
        )

        self.client.force_authenticate(user=self.user)

    def _finalized_bill(self, company: Company, party: Party, total_amount: Decimal):
        bill = PurchaseBill.objects.create(
            company=company,
            bill_number=purchase_services.generate_bill_number(company),
            party=party,
            bill_date=self.today,
            due_date=self.today + timedelta(days=14),
            tax_mode=PurchaseBill.TaxMode.NO_TAX,
        )
        if company == self.company:
            item = self.item
        else:
            item = Item.objects.create(
                company=company,
                name="Other Co Item",
                item_type=Item.ItemType.MATERIAL,
                category=ItemCategory.objects.get(company=company, name="Other"),
                unit=Unit.objects.get(company=company, name="Piece"),
            )
        purchase_services.apply_calculated_items(
            bill,
            [
                {
                    "item_id": item.id,
                    "item_name": item.name,
                    "item_code": item.item_code,
                    "hsn_sac": item.hsn_sac,
                    "unit_name": self.unit.name if company == self.company else "Piece",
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

    def list_url(self) -> str:
        return reverse("payments:payment-out-list")

    def detail_url(self, pk: int) -> str:
        return reverse("payments:payment-out-detail", args=[pk])

    def pay_url(self, pk: int) -> str:
        return reverse("payments:payment-out-pay", args=[pk])

    def cancel_url(self, pk: int) -> str:
        return reverse("payments:payment-out-cancel", args=[pk])

    def pdf_url(self, pk: int) -> str:
        return reverse("payments:payment-out-pdf", args=[pk])

    def valid_payload(self, **overrides) -> dict:
        payload = {
            "party": self.supplier.id,
            "payment_date": self.today.isoformat(),
            "amount": "20000.00",
            "payment_mode": PaymentOut.PaymentMode.CASH,
            "bank_account": self.cash_account.id,
            "reference_number": "",
            "notes": "",
            "allocations": [{"purchase_bill": self.bill.id, "amount": "20000.00"}],
        }
        payload.update(overrides)
        return payload

    def create_payment(self, **overrides) -> dict:
        response = self.client.post(self.list_url(), self.valid_payload(**overrides), format="json")
        assert response.status_code == status.HTTP_201_CREATED, response.data
        return response.data


class AuthenticationAndIsolationTests(PaymentOutApiTestCase):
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

    def test_cannot_allocate_against_another_companys_bill(self) -> None:
        payload = self.valid_payload(
            allocations=[{"purchase_bill": self.other_company_bill.id, "amount": "1000.00"}]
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
        payload["status"] = PaymentOut.Status.PAID
        response = self.client.post(self.list_url(), payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["payment_number"], "PO-0001")
        self.assertEqual(response.data["status"], "DRAFT")


class PaymentCreationTests(PaymentOutApiTestCase):
    def test_create_draft_payment_succeeds(self) -> None:
        data = self.create_payment()
        self.assertEqual(data["status"], "DRAFT")
        self.assertEqual(data["payment_number"], "PO-0001")
        self.assertEqual(data["allocated_amount"], "20000.00")
        self.assertEqual(data["unallocated_amount"], "0.00")

    def test_payment_number_is_sequential(self) -> None:
        first = self.create_payment(allocations=[])
        second = self.create_payment(allocations=[])
        self.assertEqual(first["payment_number"], "PO-0001")
        self.assertEqual(second["payment_number"], "PO-0002")

    def test_supplier_party_is_accepted(self) -> None:
        payload = self.valid_payload(party=self.supplier.id, allocations=[])
        response = self.client.post(self.list_url(), payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_both_party_is_accepted(self) -> None:
        payload = self.valid_payload(party=self.both_party.id, allocations=[])
        response = self.client.post(self.list_url(), payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_customer_only_party_is_rejected(self) -> None:
        payload = self.valid_payload(party=self.customer_only.id, allocations=[])
        response = self.client.post(self.list_url(), payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_inactive_party_is_rejected(self) -> None:
        payload = self.valid_payload(party=self.inactive_supplier.id, allocations=[])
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
            amount="60000", allocations=[{"purchase_bill": self.bill.id, "amount": "60000.00"}]
        )
        response = self.client.post(self.list_url(), payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_allocation_total_exceeding_payment_amount_is_rejected(self) -> None:
        second_bill = self._finalized_bill(self.company, self.supplier, Decimal("30000"))
        payload = self.valid_payload(
            amount="10000",
            allocations=[
                {"purchase_bill": self.bill.id, "amount": "6000.00"},
                {"purchase_bill": second_bill.id, "amount": "5000.00"},
            ],
        )
        response = self.client.post(self.list_url(), payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cancelled_bill_is_rejected(self) -> None:
        purchase_services.cancel_bill(self.bill)
        payload = self.valid_payload(allocations=[{"purchase_bill": self.bill.id, "amount": "100"}])
        response = self.client.post(self.list_url(), payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_draft_bill_is_rejected(self) -> None:
        draft_bill = PurchaseBill.objects.create(
            company=self.company,
            bill_number=purchase_services.generate_bill_number(self.company),
            party=self.supplier,
            bill_date=self.today,
            due_date=self.today,
            tax_mode=PurchaseBill.TaxMode.NO_TAX,
        )
        payload = self.valid_payload(
            allocations=[{"purchase_bill": draft_bill.id, "amount": "100"}]
        )
        response = self.client.post(self.list_url(), payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_different_supplier_bill_is_rejected(self) -> None:
        other_supplier = Party.objects.create(
            company=self.company, name="XYZ Fabrics", party_type=Party.PartyType.SUPPLIER
        )
        other_bill = self._finalized_bill(self.company, other_supplier, Decimal("10000"))
        payload = self.valid_payload(
            party=self.supplier.id,
            allocations=[{"purchase_bill": other_bill.id, "amount": "100"}],
        )
        response = self.client.post(self.list_url(), payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_pure_advance_payment_with_no_allocations_succeeds(self) -> None:
        data = self.create_payment(allocations=[])
        self.assertEqual(data["allocated_amount"], "0.00")
        self.assertEqual(data["unallocated_amount"], "20000.00")


class PaymentEditingTests(PaymentOutApiTestCase):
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

    def test_paid_payment_cannot_be_edited(self) -> None:
        data = self.create_payment(allocations=[])
        self.client.post(self.pay_url(data["id"]))
        payload = self.valid_payload(amount="1.00", allocations=[])
        response = self.client.put(self.detail_url(data["id"]), payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_paid_payment_cannot_be_deleted(self) -> None:
        data = self.create_payment(allocations=[])
        self.client.post(self.pay_url(data["id"]))
        response = self.client.delete(self.detail_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertTrue(PaymentOut.objects.filter(id=data["id"]).exists())


class PaymentPayAndCancelTests(PaymentOutApiTestCase):
    def test_pay_transitions_draft_to_paid_and_updates_bill(self) -> None:
        data = self.create_payment()
        response = self.client.post(self.pay_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["status"], "PAID")

        self.bill.refresh_from_db()
        self.assertEqual(self.bill.paid_amount, Decimal("20000.00"))
        self.assertEqual(
            purchase_services.display_status(self.bill), PurchaseBill.Status.PARTIALLY_PAID
        )

    def test_cannot_pay_an_already_paid_payment(self) -> None:
        data = self.create_payment()
        self.client.post(self.pay_url(data["id"]))
        response = self.client.post(self.pay_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cancel_transitions_paid_to_cancelled_and_reverts_bill(self) -> None:
        data = self.create_payment()
        self.client.post(self.pay_url(data["id"]))

        response = self.client.post(self.cancel_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["status"], "CANCELLED")

        self.bill.refresh_from_db()
        self.assertEqual(self.bill.paid_amount, Decimal("0.00"))
        self.assertEqual(purchase_services.display_status(self.bill), PurchaseBill.Status.UNPAID)

    def test_cannot_cancel_a_draft_payment(self) -> None:
        data = self.create_payment(allocations=[])
        response = self.client.post(self.cancel_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cannot_cancel_an_already_cancelled_payment(self) -> None:
        data = self.create_payment()
        self.client.post(self.pay_url(data["id"]))
        self.client.post(self.cancel_url(data["id"]))
        response = self.client.post(self.cancel_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


class EndToEndScenarioTests(PaymentOutApiTestCase):
    """The exact worked scenarios from the module spec (§47 and §49)."""

    def test_multi_bill_multi_payment_scenario(self) -> None:
        pb1 = self._finalized_bill(self.company, self.supplier, Decimal("50000"))
        pb2 = self._finalized_bill(self.company, self.supplier, Decimal("30000"))
        pb3 = self._finalized_bill(self.company, self.supplier, Decimal("20000"))

        payment1 = self.client.post(
            self.list_url(),
            self.valid_payload(
                amount="40000", allocations=[{"purchase_bill": pb1.id, "amount": "40000.00"}]
            ),
            format="json",
        ).data
        self.client.post(self.pay_url(payment1["id"]))

        pb1.refresh_from_db()
        self.assertEqual(pb1.paid_amount, Decimal("40000.00"))
        self.assertEqual(pb1.balance_amount, Decimal("10000.00"))
        self.assertEqual(purchase_services.display_status(pb1), PurchaseBill.Status.PARTIALLY_PAID)

        payment2 = self.client.post(
            self.list_url(),
            self.valid_payload(
                amount="50000",
                allocations=[
                    {"purchase_bill": pb1.id, "amount": "10000.00"},
                    {"purchase_bill": pb2.id, "amount": "30000.00"},
                    {"purchase_bill": pb3.id, "amount": "10000.00"},
                ],
            ),
            format="json",
        ).data
        pay_response = self.client.post(self.pay_url(payment2["id"]))
        self.assertEqual(pay_response.status_code, status.HTTP_200_OK)
        self.assertEqual(pay_response.data["allocated_amount"], "50000.00")
        self.assertEqual(pay_response.data["unallocated_amount"], "0.00")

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

    def test_advance_scenario(self) -> None:
        data = self.create_payment(amount="25000.00", allocations=[])
        self.client.post(self.pay_url(data["id"]))

        response = self.client.get(self.detail_url(data["id"]))
        self.assertEqual(response.data["amount"], "25000.00")
        self.assertEqual(response.data["allocated_amount"], "0.00")
        self.assertEqual(response.data["unallocated_amount"], "25000.00")

        self.bill.refresh_from_db()
        self.assertEqual(self.bill.paid_amount, Decimal("0.00"))

    def test_cancellation_scenario(self) -> None:
        data = self.create_payment(amount="20000.00")
        self.client.post(self.pay_url(data["id"]))

        self.bill.refresh_from_db()
        self.assertEqual(self.bill.paid_amount, Decimal("20000.00"))
        self.assertEqual(self.bill.balance_amount, Decimal("30000.00"))
        self.assertEqual(
            purchase_services.display_status(self.bill), PurchaseBill.Status.PARTIALLY_PAID
        )

        self.client.post(self.cancel_url(data["id"]))

        self.bill.refresh_from_db()
        self.assertEqual(self.bill.paid_amount, Decimal("0.00"))
        self.assertEqual(self.bill.balance_amount, Decimal("50000.00"))
        self.assertEqual(purchase_services.display_status(self.bill), PurchaseBill.Status.UNPAID)


class PaymentListFilterTests(PaymentOutApiTestCase):
    def test_filter_by_status(self) -> None:
        paid = self.create_payment(allocations=[])
        self.client.post(self.pay_url(paid["id"]))
        self.create_payment(allocations=[])  # stays draft

        response = self.client.get(self.list_url(), {"status": "PAID"})
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["id"], paid["id"])

    def test_filter_by_payment_mode(self) -> None:
        self.create_payment(payment_mode="UPI", bank_account=self.bank_account.id, allocations=[])
        self.create_payment(payment_mode="CASH", allocations=[])

        response = self.client.get(self.list_url(), {"payment_mode": "UPI"})
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["payment_mode"], "UPI")

    def test_filter_by_party(self) -> None:
        self.create_payment(allocations=[])
        response = self.client.get(self.list_url(), {"party": self.supplier.id})
        self.assertEqual(response.data["count"], 1)

        response = self.client.get(self.list_url(), {"party": self.customer_only.id})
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
        response = self.client.get(self.list_url(), {"search": "ABC Textile"})
        self.assertEqual(response.data["count"], 1)

    def test_invalid_status_param_does_not_500(self) -> None:
        response = self.client.get(self.list_url(), {"status": "NOT_A_STATUS"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)


class OutstandingPurchaseBillsTests(PaymentOutApiTestCase):
    """GET /api/purchase-bills/outstanding/ — the Payment Out allocation table's data source."""

    def outstanding_url(self) -> str:
        return reverse("purchases:purchase-bill-outstanding")

    def test_returns_finalized_bill_with_balance(self) -> None:
        response = self.client.get(self.outstanding_url(), {"party": self.supplier.id})
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["id"], self.bill.id)
        self.assertEqual(response.data[0]["balance_amount"], "50000.00")

    def test_excludes_draft_bills(self) -> None:
        PurchaseBill.objects.create(
            company=self.company,
            bill_number=purchase_services.generate_bill_number(self.company),
            party=self.supplier,
            bill_date=self.today,
            due_date=self.today,
            tax_mode=PurchaseBill.TaxMode.NO_TAX,
        )
        response = self.client.get(self.outstanding_url(), {"party": self.supplier.id})
        self.assertEqual(len(response.data), 1)  # only self.bill, the draft is excluded

    def test_excludes_fully_paid_bills(self) -> None:
        data = self.create_payment(
            amount="50000.00", allocations=[{"purchase_bill": self.bill.id, "amount": "50000.00"}]
        )
        self.client.post(self.pay_url(data["id"]))

        response = self.client.get(self.outstanding_url(), {"party": self.supplier.id})
        self.assertEqual(response.data, [])

    def test_excludes_another_companys_party(self) -> None:
        response = self.client.get(self.outstanding_url(), {"party": self.other_company_party.id})
        self.assertEqual(response.data, [])

    def test_missing_party_param_returns_empty(self) -> None:
        response = self.client.get(self.outstanding_url())
        self.assertEqual(response.data, [])


class PaymentPDFTests(PaymentOutApiTestCase):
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


class CompanyIsolationTests(PaymentOutApiTestCase):
    """
    Explicit, cross-cutting coverage of every action against another
    company's payment — GET/CREATE(cross-company bill)/UPDATE/PAY/CANCEL/PDF
    must all 404 or reject, never leaking whether the record exists.
    """

    def setUp(self) -> None:
        super().setUp()
        data = self.create_payment(allocations=[])
        self.payment_id = data["id"]
        self.client.force_authenticate(user=self.other_user)

    def test_get_404s(self) -> None:
        self.assertEqual(
            self.client.get(self.detail_url(self.payment_id)).status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_update_404s(self) -> None:
        response = self.client.put(
            self.detail_url(self.payment_id), self.valid_payload(allocations=[]), format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_delete_404s(self) -> None:
        self.assertEqual(
            self.client.delete(self.detail_url(self.payment_id)).status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_pay_404s(self) -> None:
        self.assertEqual(
            self.client.post(self.pay_url(self.payment_id)).status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_cancel_404s(self) -> None:
        self.assertEqual(
            self.client.post(self.cancel_url(self.payment_id)).status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_pdf_404s(self) -> None:
        self.assertEqual(
            self.client.get(self.pdf_url(self.payment_id)).status_code,
            status.HTTP_404_NOT_FOUND,
        )


class BankAccountIntegrationTests(PaymentOutApiTestCase):
    """Banking Phase 1 — Payment Out's bank_account field (spec §17/§64)."""

    def setUp(self) -> None:
        super().setUp()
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

    def test_inactive_account_cannot_be_selected(self) -> None:
        payload = self.valid_payload(payment_mode="BANK", bank_account=self.inactive_account.id)
        response = self.client.post(self.list_url(), payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_other_companys_account_cannot_be_selected(self) -> None:
        payload = self.valid_payload(payment_mode="BANK", bank_account=self.other_company_account.id)
        response = self.client.post(self.list_url(), payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_paying_decreases_account_balance(self) -> None:
        from apps.banking import services as banking_services

        data = self.create_payment(
            payment_mode="BANK", bank_account=self.bank_account.id, allocations=[]
        )
        self.client.post(self.pay_url(data["id"]))
        self.assertEqual(
            banking_services.get_account_balance(self.bank_account), Decimal("-20000.00")
        )
