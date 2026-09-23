from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from apps.companies.models import Company
from apps.parties.models import Party
from apps.settings.models import PaymentTerm
from apps.settings.services import DEFAULT_TERMS
from apps.users.models import User


class PaymentTermApiTestCase(APITestCase):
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

        # Signal-seeded defaults exist for both companies already.
        self.default_term = PaymentTerm.objects.get(company=self.company, is_default=True)
        self.sixty_day_term = PaymentTerm.objects.get(company=self.company, days=60)
        self.other_term = PaymentTerm.objects.get(company=self.other_company, is_default=True)

        self.client.force_authenticate(user=self.user)

    def list_url(self) -> str:
        return reverse("settings:payment-term-list")

    def detail_url(self, pk: int) -> str:
        return reverse("settings:payment-term-detail", args=[pk])

    def set_default_url(self, pk: int) -> str:
        return reverse("settings:payment-term-set-default", args=[pk])


class PaymentTermAuthenticationTests(PaymentTermApiTestCase):
    def test_list_requires_authentication(self) -> None:
        self.client.force_authenticate(user=None)

        response = self.client.get(self.list_url())

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_user_without_company_is_forbidden(self) -> None:
        companyless_user = User.objects.create_user(
            email="no-company@example.com", password="Str0ng-Passw0rd!", name="No Company"
        )
        self.client.force_authenticate(user=companyless_user)

        response = self.client.get(self.list_url())

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)


class PaymentTermDefaultsTests(PaymentTermApiTestCase):
    def test_new_company_gets_default_terms(self) -> None:
        names = set(PaymentTerm.objects.filter(company=self.company).values_list("name", flat=True))
        self.assertEqual(names, {entry[0] for entry in DEFAULT_TERMS})

    def test_list_is_unpaginated_and_returns_all_terms(self) -> None:
        response = self.client.get(self.list_url())

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIsInstance(response.data, list)
        self.assertEqual(len(response.data), len(DEFAULT_TERMS))

    def test_list_only_returns_own_company_terms(self) -> None:
        response = self.client.get(self.list_url())

        returned_ids = {row["id"] for row in response.data}
        self.assertIn(self.default_term.id, returned_ids)
        self.assertNotIn(self.other_term.id, returned_ids)

    def test_display_label_is_human_readable(self) -> None:
        response = self.client.get(self.list_url())

        labels = {row["name"]: row["display_label"] for row in response.data}
        self.assertEqual(labels["Due in 1 Day"], "Due in 1 Day")
        self.assertEqual(labels["Due in 30 Days"], "Due in 30 Days")


class PaymentTermCreationTests(PaymentTermApiTestCase):
    def test_create_term_succeeds(self) -> None:
        response = self.client.post(
            self.list_url(),
            {"name": "Due in 15 Days", "days": 15, "description": "Net 15"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["name"], "Due in 15 Days")
        self.assertEqual(response.data["days"], 15)
        self.assertFalse(response.data["is_default"])
        term = PaymentTerm.objects.get(id=response.data["id"])
        self.assertEqual(term.company_id, self.company.id)

    def test_company_supplied_by_client_is_ignored(self) -> None:
        response = self.client.post(
            self.list_url(),
            {"name": "Due in 15 Days", "days": 15, "company": self.other_company.id},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        term = PaymentTerm.objects.get(id=response.data["id"])
        self.assertEqual(term.company_id, self.company.id)

    def test_new_term_is_never_created_as_default(self) -> None:
        response = self.client.post(
            self.list_url(),
            {"name": "Due in 15 Days", "days": 15, "is_default": True},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertFalse(response.data["is_default"])

    def test_zero_days_is_accepted(self) -> None:
        response = self.client.post(
            self.list_url(), {"name": "Due on Invoice Date", "days": 0}, format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["display_label"], "Due on Invoice Date")

    def test_negative_days_is_rejected(self) -> None:
        response = self.client.post(
            self.list_url(), {"name": "Bad Term", "days": -5}, format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("days", response.data["error"]["details"])

    def test_name_is_required(self) -> None:
        response = self.client.post(self.list_url(), {"name": "", "days": 10}, format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("name", response.data["error"]["details"])

    def test_duplicate_name_within_company_is_rejected(self) -> None:
        response = self.client.post(
            self.list_url(), {"name": "Due in 30 Days", "days": 45}, format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("name", response.data["error"]["details"])

    def test_same_name_allowed_across_companies(self) -> None:
        self.client.force_authenticate(user=self.other_user)

        response = self.client.post(
            self.list_url(), {"name": "Due in 15 Days", "days": 15}, format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)


class PaymentTermUpdateTests(PaymentTermApiTestCase):
    def test_update_term_succeeds(self) -> None:
        response = self.client.patch(
            self.detail_url(self.sixty_day_term.id),
            {"description": "Long-term client"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["description"], "Long-term client")

    def test_cannot_update_another_companys_term(self) -> None:
        response = self.client.patch(
            self.detail_url(self.other_term.id), {"name": "Hijacked"}, format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_deactivate_a_non_default_term_succeeds(self) -> None:
        response = self.client.patch(
            self.detail_url(self.sixty_day_term.id), {"is_active": False}, format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(response.data["is_active"])

    def test_reactivate_a_term_succeeds(self) -> None:
        self.sixty_day_term.is_active = False
        self.sixty_day_term.save(update_fields=["is_active"])

        response = self.client.patch(
            self.detail_url(self.sixty_day_term.id), {"is_active": True}, format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data["is_active"])

    def test_cannot_deactivate_the_default_term(self) -> None:
        response = self.client.patch(
            self.detail_url(self.default_term.id), {"is_active": False}, format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.default_term.refresh_from_db()
        self.assertTrue(self.default_term.is_active)

    def test_is_default_cannot_be_set_directly_via_update(self) -> None:
        response = self.client.patch(
            self.detail_url(self.sixty_day_term.id), {"is_default": True}, format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.sixty_day_term.refresh_from_db()
        self.assertFalse(self.sixty_day_term.is_default)

    def test_editing_days_does_not_retroactively_affect_snapshotted_invoices(self) -> None:
        """Sales invoice snapshots are covered end-to-end in apps.sales.tests; this
        just confirms the API allows editing days at all (the write path itself)."""
        response = self.client.patch(
            self.detail_url(self.sixty_day_term.id), {"days": 75}, format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["days"], 75)


class PaymentTermSetDefaultTests(PaymentTermApiTestCase):
    def test_set_default_succeeds(self) -> None:
        response = self.client.post(self.set_default_url(self.sixty_day_term.id))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data["is_default"])

        self.default_term.refresh_from_db()
        self.assertFalse(self.default_term.is_default)

    def test_only_one_default_remains(self) -> None:
        self.client.post(self.set_default_url(self.sixty_day_term.id))

        self.assertEqual(
            PaymentTerm.objects.filter(company=self.company, is_default=True).count(), 1
        )

    def test_cannot_set_an_inactive_term_as_default(self) -> None:
        self.sixty_day_term.is_active = False
        self.sixty_day_term.save(update_fields=["is_active"])

        response = self.client.post(self.set_default_url(self.sixty_day_term.id))

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cannot_set_default_on_another_companys_term(self) -> None:
        response = self.client.post(self.set_default_url(self.other_term.id))

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


class PaymentTermDeletionTests(PaymentTermApiTestCase):
    def test_delete_unused_non_default_term_succeeds(self) -> None:
        response = self.client.delete(self.detail_url(self.sixty_day_term.id))

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(PaymentTerm.objects.filter(id=self.sixty_day_term.id).exists())

    def test_cannot_delete_the_default_term(self) -> None:
        response = self.client.delete(self.detail_url(self.default_term.id))

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertTrue(PaymentTerm.objects.filter(id=self.default_term.id).exists())

    def test_cannot_delete_a_term_assigned_to_a_party(self) -> None:
        Party.objects.create(
            company=self.company,
            name="Test Party",
            party_type=Party.PartyType.CUSTOMER,
            payment_term=self.sixty_day_term,
        )

        response = self.client.delete(self.detail_url(self.sixty_day_term.id))

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertTrue(PaymentTerm.objects.filter(id=self.sixty_day_term.id).exists())

    def test_cannot_delete_another_companys_term(self) -> None:
        response = self.client.delete(self.detail_url(self.other_term.id))

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
