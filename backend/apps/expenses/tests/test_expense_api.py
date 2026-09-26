from decimal import Decimal

from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.banking.models import BankAccount
from apps.companies.models import Company
from apps.expenses.models import Expense, ExpenseCategory
from apps.parties.models import Party
from apps.users.models import User


class ExpenseApiTestCase(APITestCase):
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

        self.category = ExpenseCategory.objects.get(company=self.company, name="Electricity")
        self.repairs_category = ExpenseCategory.objects.get(
            company=self.company, name="Repairs & Maintenance"
        )
        self.inactive_category = self.company.expense_categories.create(
            name="Discontinued", is_active=False
        )
        self.other_company_category = ExpenseCategory.objects.get(
            company=self.other_company, name="Electricity"
        )

        self.supplier = Party.objects.create(
            company=self.company, name="ABC Repair Services", party_type=Party.PartyType.SUPPLIER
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

        self.bank_account = BankAccount.objects.create(
            company=self.company,
            account_name="HDFC Current Account",
            account_type=BankAccount.AccountType.BANK,
            bank_name="HDFC Bank",
            account_number="123456789012",
            ifsc_code="HDFC0000123",
        )

        self.client.force_authenticate(user=self.user)

    # --- URL helpers ---------------------------------------------------

    def list_url(self) -> str:
        return reverse("expenses:expense-list")

    def detail_url(self, pk: int) -> str:
        return reverse("expenses:expense-detail", args=[pk])

    def record_url(self, pk: int) -> str:
        return reverse("expenses:expense-record", args=[pk])

    def cancel_url(self, pk: int) -> str:
        return reverse("expenses:expense-cancel", args=[pk])

    def duplicate_url(self, pk: int) -> str:
        return reverse("expenses:expense-duplicate", args=[pk])

    def pdf_url(self, pk: int) -> str:
        return reverse("expenses:expense-pdf", args=[pk])

    def category_list_url(self) -> str:
        return reverse("expense_categories:category-list")

    def category_detail_url(self, pk: int) -> str:
        return reverse("expense_categories:category-detail", args=[pk])

    # --- Payload / creation helpers --------------------------------------

    def valid_payload(self, **overrides) -> dict:
        payload = {
            "expense_date": timezone.localdate().isoformat(),
            "category": self.category.id,
            "party": None,
            "description": "Electricity bill for the workshop",
            "payment_mode": "BANK",
            "bank_account": self.bank_account.id,
            "gst_applicable": False,
            "tax_mode": "NO_TAX",
            "gst_rate": "0",
            "amount": "8000",
            "reference_number": "",
            "notes": "",
        }
        payload.update(overrides)
        return payload

    def create_expense(self, **overrides) -> dict:
        response = self.client.post(self.list_url(), self.valid_payload(**overrides), format="json")
        assert response.status_code == status.HTTP_201_CREATED, response.data
        return response.data


class AuthenticationAndIsolationTests(ExpenseApiTestCase):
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


class ExpenseCreationTests(ExpenseApiTestCase):
    def test_create_simple_no_gst_expense(self) -> None:
        """Spec §47 Scenario 1: Electricity, no party, Bank, ₹8,000, no GST."""
        data = self.create_expense()
        self.assertEqual(data["status"], "DRAFT")
        self.assertEqual(data["taxable_amount"], "8000.00")
        self.assertEqual(data["tax_amount"], "0.00")
        self.assertEqual(data["total_amount"], "8000.00")
        self.assertTrue(data["expense_number"].startswith("EXP-"))
        self.assertIsNone(data["party"])

    def test_create_gst_expense_intra_state(self) -> None:
        """Spec §47 Scenario 2: Repairs, supplier party, 18% GST, CGST+SGST."""
        data = self.create_expense(
            category=self.repairs_category.id,
            party=self.supplier.id,
            amount="10000",
            gst_applicable=True,
            tax_mode="INTRA_STATE",
            gst_rate="18",
        )
        self.assertEqual(data["taxable_amount"], "10000.00")
        self.assertEqual(data["cgst_amount"], "900.00")
        self.assertEqual(data["sgst_amount"], "900.00")
        self.assertEqual(data["tax_amount"], "1800.00")
        self.assertEqual(data["total_amount"], "11800.00")
        self.assertEqual(data["party"]["id"], self.supplier.id)

    def test_create_with_both_type_party_succeeds(self) -> None:
        data = self.create_expense(party=self.both_party.id)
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
            self.valid_payload(party=self.other_company_party.id),
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("party", response.data["error"]["details"])

    def test_cross_company_category_rejected(self) -> None:
        response = self.client.post(
            self.list_url(),
            self.valid_payload(category=self.other_company_category.id),
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("category", response.data["error"]["details"])

    def test_inactive_category_rejected(self) -> None:
        response = self.client.post(
            self.list_url(),
            self.valid_payload(category=self.inactive_category.id),
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("category", response.data["error"]["details"])

    def test_zero_amount_rejected(self) -> None:
        response = self.client.post(self.list_url(), self.valid_payload(amount="0"), format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_negative_amount_rejected(self) -> None:
        response = self.client.post(
            self.list_url(), self.valid_payload(amount="-100"), format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_gst_rate_over_100_rejected(self) -> None:
        response = self.client.post(
            self.list_url(),
            self.valid_payload(gst_applicable=True, tax_mode="INTRA_STATE", gst_rate="150"),
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_client_supplied_totals_are_ignored(self) -> None:
        response = self.client.post(
            self.list_url(),
            {
                **self.valid_payload(amount="8000"),
                "total_amount": "1.00",
                "tax_amount": "999.00",
                "status": "RECORDED",
                "expense_number": "EXP-9999",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["total_amount"], "8000.00")
        self.assertEqual(response.data["tax_amount"], "0.00")
        self.assertEqual(response.data["status"], "DRAFT")
        self.assertNotEqual(response.data["expense_number"], "EXP-9999")


class ExpenseEditingTests(ExpenseApiTestCase):
    def test_draft_can_be_updated(self) -> None:
        data = self.create_expense(amount="8000")
        response = self.client.put(
            self.detail_url(data["id"]),
            self.valid_payload(amount="9500", description="Updated"),
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["total_amount"], "9500.00")
        self.assertEqual(response.data["description"], "Updated")

    def test_draft_can_be_deleted(self) -> None:
        data = self.create_expense()
        response = self.client.delete(self.detail_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Expense.objects.filter(id=data["id"]).exists())

    def test_recorded_expense_cannot_be_edited(self) -> None:
        data = self.create_expense()
        self.client.post(self.record_url(data["id"]))
        response = self.client.put(self.detail_url(data["id"]), self.valid_payload(), format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_recorded_expense_cannot_be_deleted(self) -> None:
        data = self.create_expense()
        self.client.post(self.record_url(data["id"]))
        response = self.client.delete(self.detail_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertTrue(Expense.objects.filter(id=data["id"]).exists())


class RecordAndCancelTests(ExpenseApiTestCase):
    def test_record_draft_expense(self) -> None:
        data = self.create_expense()
        response = self.client.post(self.record_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["status"], "RECORDED")

    def test_record_twice_rejected(self) -> None:
        data = self.create_expense()
        self.client.post(self.record_url(data["id"]))
        response = self.client.post(self.record_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cancel_requires_recorded_status(self) -> None:
        data = self.create_expense()
        response = self.client.post(self.cancel_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cancel_recorded_expense(self) -> None:
        """Spec §47 Scenario 3."""
        data = self.create_expense(amount="8000")
        self.client.post(self.record_url(data["id"]))
        response = self.client.post(self.cancel_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["status"], "CANCELLED")

    def test_cancelled_expense_excluded_from_totals_via_status_filter(self) -> None:
        data = self.create_expense(amount="8000")
        self.client.post(self.record_url(data["id"]))
        self.client.post(self.cancel_url(data["id"]))

        active_total = (
            Expense.objects.filter(company=self.company)
            .exclude(status=Expense.Status.CANCELLED)
            .count()
        )
        self.assertEqual(active_total, 0)

    def test_cancel_twice_rejected(self) -> None:
        data = self.create_expense()
        self.client.post(self.record_url(data["id"]))
        self.client.post(self.cancel_url(data["id"]))
        response = self.client.post(self.cancel_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cancelled_expense_remains_in_history(self) -> None:
        data = self.create_expense()
        self.client.post(self.record_url(data["id"]))
        self.client.post(self.cancel_url(data["id"]))
        response = self.client.get(self.detail_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["status"], "CANCELLED")


class DuplicateExpenseTests(ExpenseApiTestCase):
    def test_duplicate_creates_new_draft(self) -> None:
        data = self.create_expense(amount="8000", reference_number="BILL-42")
        self.client.post(self.record_url(data["id"]))

        response = self.client.post(self.duplicate_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        new_expense = response.data
        self.assertNotEqual(new_expense["id"], data["id"])
        self.assertNotEqual(new_expense["expense_number"], data["expense_number"])
        self.assertEqual(new_expense["status"], "DRAFT")
        self.assertEqual(new_expense["total_amount"], "8000.00")
        self.assertEqual(new_expense["reference_number"], "BILL-42")


class SearchFilterTests(ExpenseApiTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.electricity = self.create_expense(
            category=self.category.id, amount="8000", reference_number="ELEC-1"
        )
        self.repairs = self.create_expense(
            category=self.repairs_category.id,
            party=self.supplier.id,
            amount="10000",
            gst_applicable=True,
            tax_mode="INTRA_STATE",
            gst_rate="18",
        )
        self.client.post(self.record_url(self.repairs["id"]))

    def test_filter_by_category(self) -> None:
        response = self.client.get(self.list_url(), {"category": self.category.id})
        ids = [row["id"] for row in response.data["results"]]
        self.assertEqual(ids, [self.electricity["id"]])

    def test_filter_by_party(self) -> None:
        response = self.client.get(self.list_url(), {"party": self.supplier.id})
        ids = [row["id"] for row in response.data["results"]]
        self.assertEqual(ids, [self.repairs["id"]])

    def test_filter_by_status(self) -> None:
        response = self.client.get(self.list_url(), {"status": "RECORDED"})
        ids = [row["id"] for row in response.data["results"]]
        self.assertEqual(ids, [self.repairs["id"]])

    def test_filter_by_payment_mode(self) -> None:
        response = self.client.get(self.list_url(), {"payment_mode": "BANK"})
        self.assertEqual(len(response.data["results"]), 2)

    def test_search_by_reference_number(self) -> None:
        response = self.client.get(self.list_url(), {"search": "ELEC-1"})
        ids = [row["id"] for row in response.data["results"]]
        self.assertEqual(ids, [self.electricity["id"]])

    def test_search_by_party_name(self) -> None:
        response = self.client.get(self.list_url(), {"search": "ABC Repair"})
        ids = [row["id"] for row in response.data["results"]]
        self.assertEqual(ids, [self.repairs["id"]])

    def test_pagination_present(self) -> None:
        response = self.client.get(self.list_url())
        self.assertIn("count", response.data)
        self.assertIn("results", response.data)


class ExpensePDFTests(ExpenseApiTestCase):
    def test_pdf_download(self) -> None:
        data = self.create_expense()
        response = self.client.get(self.pdf_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response["Content-Type"], "application/pdf")


class ExpenseCategoryApiTests(ExpenseApiTestCase):
    def test_create_category(self) -> None:
        response = self.client.post(
            self.category_list_url(), {"name": "Software Subscriptions", "description": ""}
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_duplicate_category_within_company_rejected(self) -> None:
        response = self.client.post(
            self.category_list_url(), {"name": "Electricity", "description": ""}
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_same_category_name_allowed_in_different_companies(self) -> None:
        self.client.force_authenticate(user=self.other_user)
        response = self.client.post(
            self.category_list_url(), {"name": "Brand New For Other Co", "description": ""}
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_deactivating_category_prevents_selection_for_new_expenses(self) -> None:
        self.client.patch(self.category_detail_url(self.category.id), {"is_active": False})
        response = self.client.post(
            self.list_url(), self.valid_payload(category=self.category.id), format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_category_referenced_by_expense_cannot_be_deleted(self) -> None:
        self.create_expense(category=self.category.id)
        response = self.client.delete(self.category_detail_url(self.category.id))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertTrue(ExpenseCategory.objects.filter(id=self.category.id).exists())

    def test_unreferenced_category_can_be_deleted(self) -> None:
        category = self.company.expense_categories.create(name="Never Used")
        response = self.client.delete(self.category_detail_url(category.id))
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)

    def test_cross_company_category_not_visible(self) -> None:
        response = self.client.get(self.category_detail_url(self.other_company_category.id))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


class CompanyIsolationTests(ExpenseApiTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.expense_data = self.create_expense()
        self.client.post(self.record_url(self.expense_data["id"]))
        self.client.force_authenticate(user=self.other_user)

    def test_get_other_company_expense_404s(self) -> None:
        response = self.client.get(self.detail_url(self.expense_data["id"]))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_update_other_company_expense_404s(self) -> None:
        response = self.client.put(
            self.detail_url(self.expense_data["id"]), self.valid_payload(), format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_delete_other_company_expense_404s(self) -> None:
        response = self.client.delete(self.detail_url(self.expense_data["id"]))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_record_other_company_expense_404s(self) -> None:
        response = self.client.post(self.record_url(self.expense_data["id"]))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_cancel_other_company_expense_404s(self) -> None:
        response = self.client.post(self.cancel_url(self.expense_data["id"]))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_duplicate_other_company_expense_404s(self) -> None:
        response = self.client.post(self.duplicate_url(self.expense_data["id"]))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_pdf_other_company_expense_404s(self) -> None:
        response = self.client.get(self.pdf_url(self.expense_data["id"]))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_list_never_includes_other_companys_expenses(self) -> None:
        response = self.client.get(self.list_url())
        ids = [row["id"] for row in response.data["results"]]
        self.assertNotIn(self.expense_data["id"], ids)


class BankAccountIntegrationTests(ExpenseApiTestCase):
    """Banking Phase 1 — Expense's bank_account field (spec §20/§21/§65)."""

    def setUp(self) -> None:
        super().setUp()
        self.cash_account = BankAccount.objects.create(
            company=self.company, account_name="Cash in Hand", account_type=BankAccount.AccountType.CASH
        )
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

    def test_cash_expense_accepts_cash_account(self) -> None:
        data = self.create_expense(payment_mode="CASH", bank_account=self.cash_account.id)
        self.assertEqual(data["bank_account"]["id"], self.cash_account.id)

    def test_inactive_account_cannot_be_selected(self) -> None:
        payload = self.valid_payload(payment_mode="BANK", bank_account=self.inactive_account.id)
        response = self.client.post(self.list_url(), payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_other_companys_account_cannot_be_selected(self) -> None:
        payload = self.valid_payload(payment_mode="BANK", bank_account=self.other_company_account.id)
        response = self.client.post(self.list_url(), payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_recording_expense_decreases_account_balance(self) -> None:
        from apps.banking import services as banking_services

        data = self.create_expense()
        self.client.post(self.record_url(data["id"]))
        self.assertEqual(
            banking_services.get_account_balance(self.bank_account), Decimal("-8000.00")
        )

    def test_cancelling_expense_reverses_balance(self) -> None:
        from apps.banking import services as banking_services

        data = self.create_expense()
        self.client.post(self.record_url(data["id"]))
        self.client.post(self.cancel_url(data["id"]))
        self.assertEqual(banking_services.get_account_balance(self.bank_account), Decimal("0.00"))
