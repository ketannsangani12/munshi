from decimal import Decimal

from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from apps.companies.models import Company
from apps.items.models import Item, ItemCategory, Unit
from apps.users.models import User


class ItemApiTestCase(APITestCase):
    """Shared fixtures: two companies, a user in each, and an item in each."""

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

        # "Chundadi"/"Piece"/"Saree"/"Meter" are among the defaults the
        # company-creation signal already seeded (see apps.items.signals) —
        # fetch them rather than creating duplicates.
        self.category = ItemCategory.objects.get(company=self.company, name="Chundadi")
        self.unit = Unit.objects.get(company=self.company, name="Piece")

        self.other_category = ItemCategory.objects.get(company=self.other_company, name="Saree")
        self.other_unit = Unit.objects.get(company=self.other_company, name="Meter")

        self.item = Item.objects.create(
            company=self.company,
            name="Chundadi",
            item_code="CHU-001",
            item_type=Item.ItemType.PRODUCT,
            category=self.category,
            unit=self.unit,
            sale_price=Decimal("50.00"),
            purchase_price=Decimal("40.00"),
            opening_stock=Decimal("500"),
            opening_stock_rate=Decimal("40.00"),
        )
        self.other_item = Item.objects.create(
            company=self.other_company,
            name="Someone Else's Item",
            item_type=Item.ItemType.PRODUCT,
            category=self.other_category,
            unit=self.other_unit,
        )

        self.client.force_authenticate(user=self.user)

    def list_url(self) -> str:
        return reverse("items:item-list")

    def detail_url(self, pk: int) -> str:
        return reverse("items:item-detail", args=[pk])

    def valid_payload(self, **overrides) -> dict:
        payload = {
            "name": "Saree",
            "item_code": "SAR-001",
            "item_type": Item.ItemType.PRODUCT,
            "category": self.category.id,
            "unit": self.unit.id,
            "hsn_sac": "5007",
            "gst_rate": "5.00",
            "sale_price": "300.00",
            "purchase_price": "250.00",
            "opening_stock": "100",
            "opening_stock_rate": "300.00",
            "is_active": True,
        }
        payload.update(overrides)
        return payload


class ItemAuthenticationTests(ItemApiTestCase):
    def test_list_requires_authentication(self) -> None:
        self.client.force_authenticate(user=None)

        response = self.client.get(self.list_url())

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(response.data["error"]["code"], "not_authenticated")

    def test_create_requires_authentication(self) -> None:
        self.client.force_authenticate(user=None)

        response = self.client.post(self.list_url(), self.valid_payload(), format="json")

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_user_without_company_is_forbidden(self) -> None:
        companyless_user = User.objects.create_user(
            email="no-company@example.com", password="Str0ng-Passw0rd!", name="No Company"
        )
        self.client.force_authenticate(user=companyless_user)

        response = self.client.get(self.list_url())

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)


class ItemCreationTests(ItemApiTestCase):
    def test_create_item_succeeds(self) -> None:
        response = self.client.post(self.list_url(), self.valid_payload(), format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["name"], "Saree")
        self.assertEqual(response.data["category_name"], "Chundadi")
        self.assertEqual(response.data["unit_name"], "Piece")
        self.assertEqual(response.data["item_type_display"], "Product")
        self.assertIn("id", response.data)
        self.assertIn("created_at", response.data)

    def test_created_item_is_scoped_to_current_user_company(self) -> None:
        response = self.client.post(self.list_url(), self.valid_payload(), format="json")

        item = Item.objects.get(id=response.data["id"])
        self.assertEqual(item.company_id, self.company.id)

    def test_company_supplied_by_client_is_ignored(self) -> None:
        payload = self.valid_payload()
        payload["company"] = self.other_company.id

        response = self.client.post(self.list_url(), payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        item = Item.objects.get(id=response.data["id"])
        self.assertEqual(item.company_id, self.company.id)

    def test_cannot_assign_another_companys_category(self) -> None:
        payload = self.valid_payload(category=self.other_category.id)

        response = self.client.post(self.list_url(), payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("category", response.data["error"]["details"])

    def test_cannot_assign_another_companys_unit(self) -> None:
        payload = self.valid_payload(unit=self.other_unit.id)

        response = self.client.post(self.list_url(), payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("unit", response.data["error"]["details"])

    def test_name_is_required(self) -> None:
        response = self.client.post(self.list_url(), self.valid_payload(name=""), format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["error"]["code"], "validation_error")
        self.assertIn("name", response.data["error"]["details"])

    def test_item_type_is_required(self) -> None:
        payload = self.valid_payload()
        del payload["item_type"]

        response = self.client.post(self.list_url(), payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("item_type", response.data["error"]["details"])

    def test_category_is_required(self) -> None:
        payload = self.valid_payload()
        del payload["category"]

        response = self.client.post(self.list_url(), payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("category", response.data["error"]["details"])

    def test_unit_is_required(self) -> None:
        payload = self.valid_payload()
        del payload["unit"]

        response = self.client.post(self.list_url(), payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("unit", response.data["error"]["details"])

    def test_item_code_is_optional(self) -> None:
        payload = self.valid_payload(item_code="")

        response = self.client.post(self.list_url(), payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["item_code"], "")

    def test_gst_rate_is_optional(self) -> None:
        payload = self.valid_payload()
        del payload["gst_rate"]

        response = self.client.post(self.list_url(), payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["gst_rate"], "0.00")

    def test_item_code_unique_within_company(self) -> None:
        response = self.client.post(
            self.list_url(), self.valid_payload(item_code="CHU-001"), format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("item_code", response.data["error"]["details"])

    def test_item_code_can_repeat_across_companies(self) -> None:
        """Two different companies may both use item code CHU-001."""
        self.client.force_authenticate(user=self.other_user)
        payload = self.valid_payload(
            item_code="CHU-001", category=self.other_category.id, unit=self.other_unit.id
        )

        response = self.client.post(self.list_url(), payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_multiple_items_can_have_blank_item_code(self) -> None:
        first = self.client.post(self.list_url(), self.valid_payload(item_code=""), format="json")
        second = self.client.post(
            self.list_url(), self.valid_payload(name="Another", item_code=""), format="json"
        )

        self.assertEqual(first.status_code, status.HTTP_201_CREATED)
        self.assertEqual(second.status_code, status.HTTP_201_CREATED)

    def test_negative_sale_price_is_rejected(self) -> None:
        response = self.client.post(
            self.list_url(), self.valid_payload(sale_price="-1"), format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("sale_price", response.data["error"]["details"])

    def test_negative_purchase_price_is_rejected(self) -> None:
        response = self.client.post(
            self.list_url(), self.valid_payload(purchase_price="-1"), format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("purchase_price", response.data["error"]["details"])

    def test_zero_prices_are_allowed(self) -> None:
        response = self.client.post(
            self.list_url(),
            self.valid_payload(sale_price="0", purchase_price="0"),
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_negative_opening_stock_is_rejected(self) -> None:
        response = self.client.post(
            self.list_url(), self.valid_payload(opening_stock="-5"), format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("opening_stock", response.data["error"]["details"])

    def test_gst_rate_above_100_is_rejected(self) -> None:
        response = self.client.post(
            self.list_url(), self.valid_payload(gst_rate="101"), format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("gst_rate", response.data["error"]["details"])

    def test_gst_rate_negative_is_rejected(self) -> None:
        response = self.client.post(
            self.list_url(), self.valid_payload(gst_rate="-1"), format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("gst_rate", response.data["error"]["details"])

    def test_service_item_with_opening_stock_is_rejected(self) -> None:
        payload = self.valid_payload(item_type=Item.ItemType.SERVICE, opening_stock="10")

        response = self.client.post(self.list_url(), payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("opening_stock", response.data["error"]["details"])

    def test_service_item_with_zero_opening_stock_succeeds(self) -> None:
        payload = self.valid_payload(item_type=Item.ItemType.SERVICE, opening_stock="0")

        response = self.client.post(self.list_url(), payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["item_type"], "SERVICE")

    def test_material_item_type(self) -> None:
        payload = self.valid_payload(name="Thread", item_type=Item.ItemType.MATERIAL)

        response = self.client.post(self.list_url(), payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["item_type"], "MATERIAL")


class ItemRetrievalTests(ItemApiTestCase):
    def test_retrieve_own_item_succeeds(self) -> None:
        response = self.client.get(self.detail_url(self.item.id))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["id"], self.item.id)
        self.assertEqual(response.data["name"], "Chundadi")

    def test_cannot_retrieve_another_companys_item(self) -> None:
        response = self.client.get(self.detail_url(self.other_item.id))

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_list_only_returns_own_company_items(self) -> None:
        response = self.client.get(self.list_url())

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        returned_ids = {row["id"] for row in response.data["results"]}
        self.assertIn(self.item.id, returned_ids)
        self.assertNotIn(self.other_item.id, returned_ids)

    def test_list_response_is_paginated(self) -> None:
        response = self.client.get(self.list_url())

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        for key in ("count", "next", "previous", "results"):
            self.assertIn(key, response.data)

    def test_list_uses_bounded_number_of_queries(self) -> None:
        """select_related on category/unit should avoid N+1 queries."""
        for i in range(10):
            Item.objects.create(
                company=self.company,
                name=f"Bulk Item {i}",
                item_type=Item.ItemType.PRODUCT,
                category=self.category,
                unit=self.unit,
            )

        with self.assertNumQueries(2):
            # 1 count query (pagination) + 1 select query that joins
            # category/unit via select_related — flat regardless of how
            # many items are on the page, proving there's no N+1.
            response = self.client.get(self.list_url())
            self.assertEqual(response.status_code, status.HTTP_200_OK)


class ItemUpdateTests(ItemApiTestCase):
    def test_partial_update_succeeds(self) -> None:
        response = self.client.patch(
            self.detail_url(self.item.id), {"sale_price": "55.00"}, format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["sale_price"], "55.00")

    def test_cannot_update_another_companys_item(self) -> None:
        response = self.client.patch(
            self.detail_url(self.other_item.id), {"name": "Hijacked"}, format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_item_code_uniqueness_excludes_self_on_update(self) -> None:
        """Updating an item with its own existing item_code should not error."""
        response = self.client.patch(
            self.detail_url(self.item.id), {"item_code": "CHU-001"}, format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_deactivate_item(self) -> None:
        response = self.client.patch(
            self.detail_url(self.item.id), {"is_active": False}, format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(response.data["is_active"])

    def test_reactivate_item(self) -> None:
        self.item.is_active = False
        self.item.save(update_fields=["is_active"])

        response = self.client.patch(
            self.detail_url(self.item.id), {"is_active": True}, format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data["is_active"])


class ItemDeletionTests(ItemApiTestCase):
    def test_delete_item_without_transactions_succeeds(self) -> None:
        response = self.client.delete(self.detail_url(self.item.id))

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Item.objects.filter(id=self.item.id).exists())

    def test_cannot_delete_another_companys_item(self) -> None:
        response = self.client.delete(self.detail_url(self.other_item.id))

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertTrue(Item.objects.filter(id=self.other_item.id).exists())


class ItemFilteringTests(ItemApiTestCase):
    def setUp(self) -> None:
        super().setUp()
        # "Saree" is one of the signal-seeded defaults for this company.
        self.saree_category = ItemCategory.objects.get(company=self.company, name="Saree")
        self.saree = Item.objects.create(
            company=self.company,
            name="Saree",
            item_code="SAR-001",
            item_type=Item.ItemType.PRODUCT,
            category=self.saree_category,
            unit=self.unit,
        )
        self.thread = Item.objects.create(
            company=self.company,
            name="Thread",
            item_type=Item.ItemType.MATERIAL,
            category=self.category,
            unit=self.unit,
        )
        self.embroidery_service = Item.objects.create(
            company=self.company,
            name="Embroidery Charges",
            item_type=Item.ItemType.SERVICE,
            category=self.category,
            unit=self.unit,
            is_active=False,
        )

    def test_filter_by_item_type(self) -> None:
        response = self.client.get(self.list_url(), {"item_type": "MATERIAL"})

        names = {row["name"] for row in response.data["results"]}
        self.assertEqual(names, {"Thread"})

    def test_filter_by_category(self) -> None:
        response = self.client.get(self.list_url(), {"category": self.saree_category.id})

        names = {row["name"] for row in response.data["results"]}
        self.assertEqual(names, {"Saree"})

    def test_filter_by_active_status(self) -> None:
        response = self.client.get(self.list_url(), {"is_active": "false"})

        names = {row["name"] for row in response.data["results"]}
        self.assertEqual(names, {"Embroidery Charges"})

    def test_no_filter_returns_active_and_inactive(self) -> None:
        response = self.client.get(self.list_url())

        names = {row["name"] for row in response.data["results"]}
        self.assertIn("Embroidery Charges", names)
        self.assertIn("Chundadi", names)

    def test_search_by_name(self) -> None:
        response = self.client.get(self.list_url(), {"search": "Thread"})

        names = {row["name"] for row in response.data["results"]}
        self.assertEqual(names, {"Thread"})

    def test_search_by_item_code(self) -> None:
        response = self.client.get(self.list_url(), {"search": "SAR-001"})

        names = {row["name"] for row in response.data["results"]}
        self.assertEqual(names, {"Saree"})

    def test_search_with_no_matches_returns_empty_results(self) -> None:
        response = self.client.get(self.list_url(), {"search": "no-such-item"})

        self.assertEqual(response.data["results"], [])
        self.assertEqual(response.data["count"], 0)

    def test_invalid_category_param_is_ignored_not_500(self) -> None:
        response = self.client.get(self.list_url(), {"category": "not-a-number"})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
