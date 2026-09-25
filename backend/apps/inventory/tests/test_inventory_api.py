import threading
from decimal import Decimal

from django.db import connection
from django.test import TransactionTestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.companies.models import Company
from apps.inventory.models import StockMovement
from apps.inventory.services import InventoryError, set_opening_stock
from apps.items.models import Item, ItemCategory, Unit
from apps.parties.models import Party
from apps.sales.models import SalesInvoice
from apps.sales.services import apply_calculated_items, finalize_invoice, generate_invoice_number
from apps.users.models import User


class InventoryApiTestCase(APITestCase):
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
            company=self.other_company,
        )

        self.category = ItemCategory.objects.get(company=self.company, name="Chundadi")
        self.unit = Unit.objects.get(company=self.company, name="Piece")
        self.item = Item.objects.create(
            company=self.company,
            name="Saree A",
            item_type=Item.ItemType.PRODUCT,
            category=self.category,
            unit=self.unit,
            sale_price=Decimal("1000.00"),
            track_inventory=True,
            minimum_stock_level=Decimal("10"),
        )
        self.other_company_item = Item.objects.create(
            company=self.other_company,
            name="Other Co Item",
            item_type=Item.ItemType.PRODUCT,
            category=ItemCategory.objects.get(company=self.other_company, name="Other"),
            unit=Unit.objects.get(company=self.other_company, name="Piece"),
            track_inventory=True,
        )

        self.client.force_authenticate(user=self.user)

    def inventory_list_url(self) -> str:
        return reverse("inventory:inventory-list")

    def stock_detail_url(self, item_id: int) -> str:
        return reverse("inventory:stock-detail", args=[item_id])

    def movements_url(self, item_id: int) -> str:
        return reverse("inventory:stock-movements", args=[item_id])

    def adjustment_list_url(self) -> str:
        return reverse("stock_adjustments:stock-adjustment-list")

    def adjustment_detail_url(self, pk: int) -> str:
        return reverse("stock_adjustments:stock-adjustment-detail", args=[pk])

    def adjustment_record_url(self, pk: int) -> str:
        return reverse("stock_adjustments:stock-adjustment-record", args=[pk])

    def adjustment_cancel_url(self, pk: int) -> str:
        return reverse("stock_adjustments:stock-adjustment-cancel", args=[pk])


class InventoryListApiTests(InventoryApiTestCase):
    def test_list_shows_only_tracked_items(self) -> None:
        Item.objects.create(
            company=self.company,
            name="Design Fee",
            item_type=Item.ItemType.SERVICE,
            category=self.category,
            unit=self.unit,
            track_inventory=False,
        )
        response = self.client.get(self.inventory_list_url())
        names = [row["name"] for row in response.data["results"]]
        self.assertIn("Saree A", names)
        self.assertNotIn("Design Fee", names)

    def test_stock_status_out_of_stock(self) -> None:
        response = self.client.get(self.inventory_list_url())
        row = response.data["results"][0]
        self.assertEqual(row["stock_status"], "OUT_OF_STOCK")

    def test_stock_status_low_stock(self) -> None:
        set_opening_stock(self.item, quantity=Decimal("8"), as_of_date=None, created_by=self.user)
        response = self.client.get(self.inventory_list_url())
        row = response.data["results"][0]
        self.assertEqual(row["stock_status"], "LOW_STOCK")

    def test_stock_status_in_stock(self) -> None:
        set_opening_stock(self.item, quantity=Decimal("50"), as_of_date=None, created_by=self.user)
        response = self.client.get(self.inventory_list_url())
        row = response.data["results"][0]
        self.assertEqual(row["stock_status"], "IN_STOCK")

    def test_filter_by_stock_status(self) -> None:
        set_opening_stock(self.item, quantity=Decimal("50"), as_of_date=None, created_by=self.user)
        response = self.client.get(self.inventory_list_url(), {"stock_status": "OUT_OF_STOCK"})
        self.assertEqual(len(response.data["results"]), 0)

    def test_search_by_name(self) -> None:
        response = self.client.get(self.inventory_list_url(), {"search": "Saree"})
        self.assertEqual(len(response.data["results"]), 1)


class StockDetailApiTests(InventoryApiTestCase):
    def test_stock_detail_summary(self) -> None:
        set_opening_stock(self.item, quantity=Decimal("100"), as_of_date=None, created_by=self.user)
        response = self.client.get(self.stock_detail_url(self.item.id))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["current_stock"], "100.000")
        self.assertEqual(response.data["total_stock_in"], Decimal("100.000"))
        self.assertEqual(response.data["total_stock_out"], Decimal("0.000"))

    def test_stock_detail_other_company_404s(self) -> None:
        response = self.client.get(self.stock_detail_url(self.other_company_item.id))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


class MovementHistoryApiTests(InventoryApiTestCase):
    def test_movement_history_with_running_balance(self) -> None:
        set_opening_stock(self.item, quantity=Decimal("100"), as_of_date=None, created_by=self.user)

        customer = Party.objects.create(
            company=self.company, name="Cust", party_type=Party.PartyType.CUSTOMER
        )
        invoice = SalesInvoice.objects.create(
            company=self.company,
            invoice_number=generate_invoice_number(self.company),
            party=customer,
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
                    "quantity": Decimal("30"),
                    "rate": Decimal("1000.00"),
                    "discount_type": "PERCENTAGE",
                    "discount_value": Decimal("0"),
                    "gst_rate": Decimal("0"),
                }
            ],
        )
        finalize_invoice(invoice)

        response = self.client.get(self.movements_url(self.item.id))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        rows = response.data["results"]
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["movement_type"], "OPENING_STOCK")
        self.assertEqual(rows[0]["balance"], "100.000")
        self.assertEqual(rows[1]["movement_type"], "SALE")
        self.assertEqual(rows[1]["balance"], "70.000")
        self.assertEqual(rows[1]["reference_number"], invoice.invoice_number)

    def test_movement_history_other_company_404s(self) -> None:
        response = self.client.get(self.movements_url(self.other_company_item.id))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


class StockAdjustmentApiTests(InventoryApiTestCase):
    def valid_payload(self, **overrides) -> dict:
        payload = {
            "adjustment_date": timezone.localdate().isoformat(),
            "reason": "PHYSICAL_COUNT",
            "notes": "",
            "items": [
                {
                    "item": self.item.id,
                    "adjustment_type": "ADJUSTMENT_IN",
                    "quantity": "10",
                    "notes": "",
                }
            ],
        }
        payload.update(overrides)
        return payload

    def create_adjustment(self, **overrides) -> dict:
        response = self.client.post(
            self.adjustment_list_url(), self.valid_payload(**overrides), format="json"
        )
        assert response.status_code == status.HTTP_201_CREATED, response.data
        return response.data

    def test_create_draft_adjustment(self) -> None:
        data = self.create_adjustment()
        self.assertEqual(data["status"], "DRAFT")
        self.assertTrue(data["adjustment_number"].startswith("SA-"))

    def test_record_adjustment_creates_movement(self) -> None:
        data = self.create_adjustment()
        response = self.client.post(self.adjustment_record_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["status"], "RECORDED")
        self.item.refresh_from_db()
        self.assertEqual(self.item.current_stock, Decimal("10.000"))

    def test_adjustment_out_exceeding_stock_rejected_at_record(self) -> None:
        data = self.create_adjustment(
            items=[
                {
                    "item": self.item.id,
                    "adjustment_type": "ADJUSTMENT_OUT",
                    "quantity": "5",
                    "notes": "",
                }
            ]
        )
        response = self.client.post(self.adjustment_record_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cancel_recorded_adjustment_reverses_stock(self) -> None:
        data = self.create_adjustment()
        self.client.post(self.adjustment_record_url(data["id"]))
        response = self.client.post(self.adjustment_cancel_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.item.refresh_from_db()
        self.assertEqual(self.item.current_stock, Decimal("0.000"))

    def test_cancel_requires_recorded_status(self) -> None:
        data = self.create_adjustment()
        response = self.client.post(self.adjustment_cancel_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_draft_can_be_deleted(self) -> None:
        data = self.create_adjustment()
        response = self.client.delete(self.adjustment_detail_url(data["id"]))
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)

    def test_recorded_cannot_be_edited(self) -> None:
        data = self.create_adjustment()
        self.client.post(self.adjustment_record_url(data["id"]))
        response = self.client.put(
            self.adjustment_detail_url(data["id"]), self.valid_payload(), format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_only_tracked_items_selectable(self) -> None:
        non_tracked = Item.objects.create(
            company=self.company,
            name="Design Fee",
            item_type=Item.ItemType.SERVICE,
            category=self.category,
            unit=self.unit,
            track_inventory=False,
        )
        response = self.client.post(
            self.adjustment_list_url(),
            self.valid_payload(
                items=[
                    {
                        "item": non_tracked.id,
                        "adjustment_type": "ADJUSTMENT_IN",
                        "quantity": "5",
                        "notes": "",
                    }
                ]
            ),
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


class CompanyIsolationTests(InventoryApiTestCase):
    def setUp(self) -> None:
        super().setUp()
        set_opening_stock(self.item, quantity=Decimal("50"), as_of_date=None, created_by=self.user)
        self.adjustment_data = self.client.post(
            self.adjustment_list_url(),
            {
                "adjustment_date": timezone.localdate().isoformat(),
                "reason": "PHYSICAL_COUNT",
                "notes": "",
                "items": [
                    {
                        "item": self.item.id,
                        "adjustment_type": "ADJUSTMENT_IN",
                        "quantity": "5",
                        "notes": "",
                    }
                ],
            },
            format="json",
        ).data
        self.client.force_authenticate(user=self.other_user)

    def test_inventory_list_excludes_other_company(self) -> None:
        response = self.client.get(self.inventory_list_url())
        names = [row["name"] for row in response.data["results"]]
        self.assertNotIn("Saree A", names)

    def test_stock_detail_cross_company_404s(self) -> None:
        response = self.client.get(self.stock_detail_url(self.item.id))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_movements_cross_company_404s(self) -> None:
        response = self.client.get(self.movements_url(self.item.id))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_adjustment_cross_company_404s(self) -> None:
        response = self.client.get(self.adjustment_detail_url(self.adjustment_data["id"]))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_cannot_adjust_other_companys_item(self) -> None:
        response = self.client.post(
            self.adjustment_list_url(),
            {
                "adjustment_date": timezone.localdate().isoformat(),
                "reason": "PHYSICAL_COUNT",
                "notes": "",
                "items": [
                    {
                        "item": self.item.id,
                        "adjustment_type": "ADJUSTMENT_IN",
                        "quantity": "5",
                        "notes": "",
                    }
                ],
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


class ConcurrencyTests(TransactionTestCase):
    """
    Spec §18/§48: two simultaneous stock-out transactions against the same
    item must not both succeed when negative stock is disabled. Uses real
    threads + a real (Postgres) connection per thread, since SQLite/the
    default single-connection TestCase can't exercise genuine row locking.
    """

    def setUp(self) -> None:
        self.company = Company.objects.create(name="Concurrency Co")
        self.user = User.objects.create_user(
            email="owner@concurrency.test", password="Str0ng-Passw0rd!", company=self.company
        )
        category = ItemCategory.objects.get(company=self.company, name="Chundadi")
        unit = Unit.objects.get(company=self.company, name="Piece")
        self.item = Item.objects.create(
            company=self.company,
            name="Concurrent Item",
            item_type=Item.ItemType.PRODUCT,
            category=category,
            unit=unit,
            track_inventory=True,
        )
        set_opening_stock(self.item, quantity=Decimal("10"), as_of_date=None, created_by=self.user)

    def test_two_concurrent_stock_outs_cannot_both_succeed(self) -> None:
        from apps.inventory.services import _create_movement

        results = []

        def attempt(reference_line_id: int) -> None:
            try:
                _create_movement(
                    company=self.company,
                    item=self.item,
                    movement_date=timezone.localdate(),
                    movement_type=StockMovement.MovementType.ADJUSTMENT_OUT,
                    quantity_change=Decimal("-8"),
                    reference_type=StockMovement.ReferenceType.STOCK_ADJUSTMENT,
                    reference_id=999,
                    reference_line_id=reference_line_id,
                    reference_number="SA-CONCURRENT",
                    item_name=self.item.name,
                    item_code=self.item.item_code,
                    unit_name=unit_name_for(self.item),
                    created_by=self.user,
                )
                results.append("ok")
            except InventoryError:
                results.append("rejected")
            finally:
                connection.close()

        def unit_name_for(item: Item) -> str:
            return item.unit.name if item.unit_id else ""

        thread_a = threading.Thread(target=attempt, args=(1001,))
        thread_b = threading.Thread(target=attempt, args=(1002,))
        thread_a.start()
        thread_b.start()
        thread_a.join()
        thread_b.join()

        self.item.refresh_from_db()
        self.assertEqual(results.count("ok"), 1)
        self.assertEqual(results.count("rejected"), 1)
        self.assertEqual(self.item.current_stock, Decimal("2.000"))
        self.assertGreaterEqual(self.item.current_stock, Decimal("0.000"))
