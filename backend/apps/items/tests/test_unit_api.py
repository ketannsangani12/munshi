from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from apps.companies.models import Company
from apps.items.models import Item, ItemCategory, Unit
from apps.users.models import User


class UnitApiTestCase(APITestCase):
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
        self.unit = Unit.objects.get(company=self.company, name="Box")
        self.other_unit = Unit.objects.get(company=self.other_company, name="Box")

        self.client.force_authenticate(user=self.user)

    def list_url(self) -> str:
        return reverse("items:unit-list")

    def detail_url(self, pk: int) -> str:
        return reverse("items:unit-detail", args=[pk])


class UnitAuthenticationTests(UnitApiTestCase):
    def test_list_requires_authentication(self) -> None:
        self.client.force_authenticate(user=None)

        response = self.client.get(self.list_url())

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)


class UnitDefaultsTests(UnitApiTestCase):
    def test_new_company_gets_default_units(self) -> None:
        names = set(Unit.objects.filter(company=self.company).values_list("name", flat=True))
        self.assertEqual(names, {"Piece", "Meter", "Kilogram", "Gram", "Dozen", "Box"})

    def test_default_units_are_listed(self) -> None:
        response = self.client.get(self.list_url(), {"page_size": 50})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 6)


class UnitCreationTests(UnitApiTestCase):
    def test_create_unit_succeeds(self) -> None:
        response = self.client.post(
            self.list_url(), {"name": "Roll", "short_name": "roll"}, format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["name"], "Roll")
        unit = Unit.objects.get(id=response.data["id"])
        self.assertEqual(unit.company_id, self.company.id)

    def test_company_supplied_by_client_is_ignored(self) -> None:
        response = self.client.post(
            self.list_url(),
            {"name": "Roll", "short_name": "roll", "company": self.other_company.id},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        unit = Unit.objects.get(id=response.data["id"])
        self.assertEqual(unit.company_id, self.company.id)

    def test_name_is_required(self) -> None:
        response = self.client.post(self.list_url(), {"name": "", "short_name": "x"}, format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("name", response.data["error"]["details"])

    def test_short_name_is_required(self) -> None:
        response = self.client.post(
            self.list_url(), {"name": "Roll", "short_name": ""}, format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("short_name", response.data["error"]["details"])

    def test_duplicate_name_within_company_is_rejected(self) -> None:
        response = self.client.post(
            self.list_url(), {"name": "Box", "short_name": "bx"}, format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_same_name_allowed_across_companies(self) -> None:
        self.client.force_authenticate(user=self.other_user)

        response = self.client.post(
            self.list_url(), {"name": "Roll", "short_name": "roll"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)


class UnitRetrievalTests(UnitApiTestCase):
    def test_cannot_retrieve_another_companys_unit(self) -> None:
        response = self.client.get(self.detail_url(self.other_unit.id))

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_list_only_returns_own_company_units(self) -> None:
        response = self.client.get(self.list_url(), {"page_size": 50})

        returned_ids = {row["id"] for row in response.data["results"]}
        self.assertIn(self.unit.id, returned_ids)
        self.assertNotIn(self.other_unit.id, returned_ids)


class UnitUpdateTests(UnitApiTestCase):
    def test_update_unit_succeeds(self) -> None:
        response = self.client.patch(
            self.detail_url(self.unit.id), {"short_name": "bx."}, format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["short_name"], "bx.")

    def test_cannot_update_another_companys_unit(self) -> None:
        response = self.client.patch(
            self.detail_url(self.other_unit.id), {"name": "Hijacked"}, format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_deactivate_and_reactivate_unit(self) -> None:
        response = self.client.patch(
            self.detail_url(self.unit.id), {"is_active": False}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(response.data["is_active"])

        response = self.client.patch(
            self.detail_url(self.unit.id), {"is_active": True}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data["is_active"])


class UnitDeletionTests(UnitApiTestCase):
    def test_delete_unused_unit_succeeds(self) -> None:
        response = self.client.delete(self.detail_url(self.unit.id))

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Unit.objects.filter(id=self.unit.id).exists())

    def test_cannot_delete_unit_used_by_an_item(self) -> None:
        category = ItemCategory.objects.get(company=self.company, name="Other")
        Item.objects.create(
            company=self.company,
            name="Saree",
            item_type=Item.ItemType.PRODUCT,
            category=category,
            unit=self.unit,
        )

        response = self.client.delete(self.detail_url(self.unit.id))

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertTrue(Unit.objects.filter(id=self.unit.id).exists())

    def test_cannot_delete_another_companys_unit(self) -> None:
        response = self.client.delete(self.detail_url(self.other_unit.id))

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
