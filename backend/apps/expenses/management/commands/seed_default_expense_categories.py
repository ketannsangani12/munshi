"""Backfill default expense categories for companies that predate the Expenses module."""

from django.core.management.base import BaseCommand

from apps.companies.models import Company
from apps.expenses.services import ensure_default_expense_categories


class Command(BaseCommand):
    help = (
        "Create the standard default expense categories for every existing company that "
        "doesn't have any expense categories yet. Safe to run multiple times (idempotent) — "
        "never touches a company that already has categories configured."
    )

    def handle(self, *args, **options) -> None:
        companies = list(Company.objects.all())
        for company in companies:
            ensure_default_expense_categories(company)
        self.stdout.write(
            self.style.SUCCESS(
                f"Ensured default expense categories for {len(companies)} company(ies)."
            )
        )
