from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.banking.models import BankAccount
from apps.companies.models import Company
from apps.users.models import User


class BankAccountApiTestCase(APITestCase):
    """Shared fixtures: two companies, one user each."""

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

        self.today = timezone.localdate()
        self.client.force_authenticate(user=self.user)

    def list_url(self) -> str:
        return reverse("banking:account-list")

    def detail_url(self, pk: int) -> str:
        return reverse("banking:account-detail", args=[pk])

    def summary_url(self, pk: int) -> str:
        return reverse("banking:account-summary", args=[pk])

    def transactions_url(self, pk: int) -> str:
        return reverse("banking:account-transactions", args=[pk])

    def bank_payload(self, **overrides) -> dict:
        payload = {
            "account_name": "HDFC Current Account",
            "account_type": "BANK",
            "bank_name": "HDFC Bank",
            "account_number": "123456789012",
            "ifsc_code": "HDFC0000123",
            "branch_name": "MG Road",
            "opening_balance": "100000.00",
            "opening_balance_date": self.today.isoformat(),
            "notes": "",
            "is_active": True,
        }
        payload.update(overrides)
        return payload

    def cash_payload(self, **overrides) -> dict:
        payload = {
            "account_name": "Cash in Hand",
            "account_type": "CASH",
            "bank_name": "",
            "account_number": "",
            "ifsc_code": "",
            "branch_name": "",
            "opening_balance": "5000.00",
            "opening_balance_date": self.today.isoformat(),
            "notes": "",
            "is_active": True,
        }
        payload.update(overrides)
        return payload

    def create_account(self, payload: dict) -> dict:
        response = self.client.post(self.list_url(), payload, format="json")
        assert response.status_code == status.HTTP_201_CREATED, response.data
        return response.data


class AuthenticationAndIsolationTests(BankAccountApiTestCase):
    def test_list_requires_authentication(self) -> None:
        self.client.force_authenticate(user=None)
        response = self.client.get(self.list_url())
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_user_without_company_is_forbidden(self) -> None:
        companyless = User.objects.create_user(
            email="no-company@example.com", password="Str0ng-Passw0rd!", name="No Company"
        )
        self.client.force_authenticate(user=companyless)
        response = self.client.get(self.list_url())
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_cannot_retrieve_another_companys_account(self) -> None:
        account = self.create_account(self.bank_payload())
        self.client.force_authenticate(user=self.other_user)
        response = self.client.get(self.detail_url(account["id"]))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_list_only_returns_own_company_accounts(self) -> None:
        self.create_account(self.bank_payload())
        BankAccount.objects.create(
            company=self.other_company, account_name="Other Co Account", account_type="BANK"
        )
        response = self.client.get(self.list_url())
        names = {row["account_name"] for row in response.data}
        self.assertEqual(names, {"HDFC Current Account"})

    def test_cannot_update_another_companys_account(self) -> None:
        account = BankAccount.objects.create(
            company=self.other_company, account_name="Other Co Account", account_type="BANK"
        )
        response = self.client.patch(self.detail_url(account.id), {"notes": "hijacked"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


class AccountCreationTests(BankAccountApiTestCase):
    def test_create_bank_account(self) -> None:
        data = self.create_account(self.bank_payload())
        self.assertEqual(data["account_type"], "BANK")
        self.assertEqual(data["account_number_masked"], "XXXX XXXX 9012")
        self.assertEqual(data["opening_balance"], "100000.00")
        self.assertEqual(data["current_balance"], "100000.00")
        self.assertNotIn("account_number", data)

    def test_create_cash_account(self) -> None:
        data = self.create_account(self.cash_payload())
        self.assertEqual(data["account_type"], "CASH")
        self.assertEqual(data["account_number_masked"], "")
        self.assertEqual(data["current_balance"], "5000.00")

    def test_bank_account_requires_bank_fields(self) -> None:
        payload = self.bank_payload(bank_name="", account_number="", ifsc_code="")
        response = self.client.post(self.list_url(), payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        details = response.data["error"]["details"]
        self.assertIn("bank_name", details)
        self.assertIn("account_number", details)
        self.assertIn("ifsc_code", details)

    def test_cash_account_does_not_require_bank_fields(self) -> None:
        response = self.client.post(self.list_url(), self.cash_payload(), format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)

    def test_account_name_is_required(self) -> None:
        response = self.client.post(
            self.list_url(), self.bank_payload(account_name=""), format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_duplicate_account_name_in_same_company_rejected(self) -> None:
        self.create_account(self.bank_payload())
        response = self.client.post(self.list_url(), self.bank_payload(), format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("account_name", response.data["error"]["details"])

    def test_same_account_name_allowed_across_companies(self) -> None:
        self.create_account(self.bank_payload())
        BankAccount.objects.create(
            company=self.other_company, account_name="HDFC Current Account", account_type="BANK"
        )
        # No exception — different companies may reuse the same account name.
        self.assertEqual(
            BankAccount.objects.filter(account_name="HDFC Current Account").count(), 2
        )

    def test_negative_opening_balance_is_rejected(self) -> None:
        response = self.client.post(
            self.list_url(), self.bank_payload(opening_balance="-100"), format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_opening_balance_defaults_to_zero(self) -> None:
        payload = self.bank_payload()
        del payload["opening_balance"]
        data = self.create_account(payload)
        self.assertEqual(data["opening_balance"], "0.00")


class AccountUpdateTests(BankAccountApiTestCase):
    def test_update_safe_fields(self) -> None:
        account = self.create_account(self.bank_payload())
        response = self.client.patch(
            self.detail_url(account["id"]),
            {"account_name": "HDFC Current A/C", "branch_name": "New Branch"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data["account_name"], "HDFC Current A/C")
        self.assertEqual(response.data["branch_name"], "New Branch")

    def test_account_type_cannot_be_changed_after_creation(self) -> None:
        account = self.create_account(self.bank_payload())
        response = self.client.patch(
            self.detail_url(account["id"]), {"account_type": "CASH"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("account_type", response.data["error"]["details"])

    def test_account_number_cannot_be_changed_after_creation(self) -> None:
        account = self.create_account(self.bank_payload())
        response = self.client.patch(
            self.detail_url(account["id"]), {"account_number": "999999999999"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("account_number", response.data["error"]["details"])

    def test_opening_balance_editable_when_no_effective_transactions(self) -> None:
        account = self.create_account(self.bank_payload())
        response = self.client.patch(
            self.detail_url(account["id"]), {"opening_balance": "50000.00"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data["opening_balance"], "50000.00")

    def test_deactivate_and_reactivate(self) -> None:
        account = self.create_account(self.bank_payload())
        response = self.client.patch(
            self.detail_url(account["id"]), {"is_active": False}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(response.data["is_active"])

        response = self.client.patch(
            self.detail_url(account["id"]), {"is_active": True}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data["is_active"])


class AccountDeletionTests(BankAccountApiTestCase):
    def test_delete_account_without_transactions_succeeds(self) -> None:
        account = self.create_account(self.bank_payload())
        response = self.client.delete(self.detail_url(account["id"]))
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(BankAccount.objects.filter(id=account["id"]).exists())

    def test_cannot_delete_another_companys_account(self) -> None:
        account = BankAccount.objects.create(
            company=self.other_company, account_name="Other Co Account", account_type="BANK"
        )
        response = self.client.delete(self.detail_url(account.id))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertTrue(BankAccount.objects.filter(id=account.id).exists())


class AccountSummaryAndTransactionsTests(BankAccountApiTestCase):
    def test_summary_for_new_account_matches_opening_balance(self) -> None:
        account = self.create_account(self.bank_payload(opening_balance="100000.00"))
        response = self.client.get(self.summary_url(account["id"]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["opening_balance"], "100000.00")
        self.assertEqual(response.data["total_money_in"], "0.00")
        self.assertEqual(response.data["total_money_out"], "0.00")
        self.assertEqual(response.data["closing_balance"], "100000.00")

    def test_transactions_preview_has_one_opening_row_for_new_account(self) -> None:
        account = self.create_account(self.bank_payload(opening_balance="100000.00"))
        response = self.client.get(self.transactions_url(account["id"]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["entry_type"], "OPENING_BALANCE")
        self.assertEqual(response.data["results"][0]["balance"], "100000.00")

    def test_cannot_view_summary_for_another_companys_account(self) -> None:
        account = BankAccount.objects.create(
            company=self.other_company, account_name="Other Co Account", account_type="BANK"
        )
        response = self.client.get(self.summary_url(account.id))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
