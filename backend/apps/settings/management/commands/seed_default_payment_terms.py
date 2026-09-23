"""Backfill default payment terms for companies that predate the Payment Terms module."""

from django.core.management.base import BaseCommand

from apps.companies.models import Company
from apps.settings.services import ensure_default_payment_terms


class Command(BaseCommand):
    help = (
        "Create the standard 1/30/60/90-day payment terms (30 Days default) for every "
        "existing company that doesn't have any payment terms yet. Safe to run multiple "
        "times (idempotent) — never touches a company that already has terms configured."
    )

    def handle(self, *args, **options) -> None:
        companies = list(Company.objects.all())
        for company in companies:
            ensure_default_payment_terms(company)
        self.stdout.write(
            self.style.SUCCESS(f"Ensured default payment terms for {len(companies)} company(ies).")
        )
