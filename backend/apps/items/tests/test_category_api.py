from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from apps.companies.models import Company
from apps.items.models import Item, ItemCategory, Unit
from apps.users.models import User


class ItemCategoryApiTestCase(APITestCase):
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
        self.category = ItemCategory.objects.get(company=self.company, name="Other")
        self.other_category = ItemCategory.objects.get(company=self.other_company, name="Other")

        self.client.force_authenticate(user=self.user)

    def list_url(self) -> str:
        return reverse("items:category-list")

    def detail_url(self, pk: int) -> str:
        return reverse("items:category-detail", args=[pk])


class ItemCategoryAuthenticationTests(ItemCategoryApiTestCase):
    def test_list_requires_authentication(self) -> None:
        self.client.force_authenticate(user=None)

        response = self.client.get(self.list_url())

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)


class ItemCategoryDefaultsTests(ItemCategoryApiTestCase):
    def test_new_company_gets_default_categories(self) -> None:
        names = set(
            ItemCategory.objects.filter(company=self.company).values_list("name", flat=True)
        )
        self.assertEqual(
            names,
            {
                "Saree",
                "Chundadi",
                "Les Patti",
                "Raw Material",
                "Thread",
                "Packing",
                "Services",
                "Other",
            },
        )

    def test_default_categories_are_listed(self) -> None:
        response = self.client.get(self.list_url(), {"page_size": 50})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 8)


class ItemCategoryCreationTests(ItemCategoryApiTestCase):
    def test_create_category_succeeds(self) -> None:
        response = self.client.post(
            self.list_url(),
            {"name": "Blouse Pieces", "description": "Ready blouse pieces"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["name"], "Blouse Pieces")
        category = ItemCategory.objects.get(id=response.data["id"])
        self.assertEqual(category.company_id, self.company.id)

    def test_company_supplied_by_client_is_ignored(self) -> None:
        response = self.client.post(
            self.list_url(),
            {"name": "Blouse Pieces", "company": self.other_company.id},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        category = ItemCategory.objects.get(id=response.data["id"])
        self.assertEqual(category.company_id, self.company.id)

    def test_name_is_required(self) -> None:
        response = self.client.post(self.list_url(), {"name": ""}, format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("name", response.data["error"]["details"])

    def test_duplicate_name_within_company_is_rejected(self) -> None:
        response = self.client.post(self.list_url(), {"name": "Other"}, format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_same_name_allowed_across_companies(self) -> None:
        self.client.force_authenticate(user=self.other_user)

        response = self.client.post(self.list_url(), {"name": "Blouse Pieces"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)


class ItemCategoryRetrievalTests(ItemCategoryApiTestCase):
    def test_cannot_retrieve_another_companys_category(self) -> None:
        response = self.client.get(self.detail_url(self.other_category.id))

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_list_only_returns_own_company_categories(self) -> None:
        response = self.client.get(self.list_url(), {"page_size": 50})

        returned_ids = {row["id"] for row in response.data["results"]}
        self.assertIn(self.category.id, returned_ids)
        self.assertNotIn(self.other_category.id, returned_ids)


class ItemCategoryUpdateTests(ItemCategoryApiTestCase):
    def test_update_category_succeeds(self) -> None:
        response = self.client.patch(
            self.detail_url(self.category.id), {"description": "Miscellaneous"}, format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["description"], "Miscellaneous")

    def test_cannot_update_another_companys_category(self) -> None:
        response = self.client.patch(
            self.detail_url(self.other_category.id), {"name": "Hijacked"}, format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_deactivate_and_reactivate_category(self) -> None:
        response = self.client.patch(
            self.detail_url(self.category.id), {"is_active": False}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(response.data["is_active"])

        response = self.client.patch(
            self.detail_url(self.category.id), {"is_active": True}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data["is_active"])


class ItemCategoryDeletionTests(ItemCategoryApiTestCase):
    def test_delete_unused_category_succeeds(self) -> None:
        response = self.client.delete(self.detail_url(self.category.id))

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(ItemCategory.objects.filter(id=self.category.id).exists())

    def test_cannot_delete_category_used_by_an_item(self) -> None:
        unit = Unit.objects.get(company=self.company, name="Piece")
        Item.objects.create(
            company=self.company,
            name="Saree",
            item_type=Item.ItemType.PRODUCT,
            category=self.category,
            unit=unit,
        )

        response = self.client.delete(self.detail_url(self.category.id))

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertTrue(ItemCategory.objects.filter(id=self.category.id).exists())

    def test_cannot_delete_another_companys_category(self) -> None:
        response = self.client.delete(self.detail_url(self.other_category.id))

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
