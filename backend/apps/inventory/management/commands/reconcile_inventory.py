"""
Safe, idempotent inventory reconciliation — spec §42 (existing-data
backfill) and §43 (rebuild/reconciliation utility) in one command, since
they're really the same operation: "make the ledger and the cache agree
with each other and with each item's own opening_stock".

For every track_inventory item:

1. Backfill: if it has no OPENING_STOCK movement yet and
   ``opening_stock > 0``, create one (via the same
   ``apps.inventory.services.set_opening_stock`` the Item form itself
   uses) — this is exactly what a pre-Inventory item needs the first time
   this command runs, and is a no-op on every run after that.
2. Reconcile: recompute ``current_stock`` from the movement ledger and
   correct it if it's drifted from what the ledger says it should be.

Never deletes or rewrites existing StockMovement rows; never runs
automatically. Safe to run repeatedly.
"""

from django.core.management.base import BaseCommand

from apps.companies.models import Company
from apps.inventory.services import recompute_current_stock, set_opening_stock
from apps.items.models import Item


class Command(BaseCommand):
    help = (
        "Backfill OPENING_STOCK movements for track_inventory items that predate the "
        "Inventory module, and recompute every tracked item's cached current_stock from "
        "its StockMovement ledger. Idempotent and non-destructive — safe to run repeatedly."
    )

    def add_arguments(self, parser) -> None:
        parser.add_argument(
            "--company",
            type=int,
            default=None,
            help="Restrict to a single company id (default: every company).",
        )

    def handle(self, *args, **options) -> None:
        companies = Company.objects.all()
        if options["company"]:
            companies = companies.filter(pk=options["company"])

        backfilled = 0
        corrected = 0
        checked = 0

        for company in companies:
            for item in Item.objects.filter(company=company, track_inventory=True):
                checked += 1
                if (
                    item.opening_stock > 0
                    and not item.stock_movements.filter(movement_type="OPENING_STOCK").exists()
                ):
                    set_opening_stock(
                        item,
                        quantity=item.opening_stock,
                        as_of_date=item.opening_stock_date,
                        created_by=None,
                    )
                    backfilled += 1

                before = item.current_stock
                item = recompute_current_stock(item)
                if item.current_stock != before:
                    corrected += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Checked {checked} tracked item(s): backfilled {backfilled} opening stock "
                f"movement(s), corrected {corrected} drifted current_stock value(s)."
            )
        )
