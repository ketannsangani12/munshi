"""Backfill default item categories/units for companies that predate the Items module."""

from django.core.management.base import BaseCommand

from apps.companies.models import Company
from apps.items.services import ensure_default_categories_and_units


class Command(BaseCommand):
    help = (
        "Create the default item categories and units for every existing company that "
        "doesn't have them yet. Safe to run multiple times (idempotent)."
    )

    def handle(self, *args, **options) -> None:
        companies = list(Company.objects.all())
        for company in companies:
            ensure_default_categories_and_units(company)
        self.stdout.write(
            self.style.SUCCESS(
                f"Ensured default categories and units for {len(companies)} company(ies)."
            )
        )
