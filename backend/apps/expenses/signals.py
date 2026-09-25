"""
Company initialization hook: every newly created ``Company`` gets the
standard default expense categories, so a fresh company can record its
first expense without an empty category dropdown. Connected from
``ExpensesConfig.ready()``. Identical pattern to
``apps.settings.signals.seed_default_payment_terms``.
"""

from django.db.models.signals import post_save
from django.dispatch import receiver

from apps.companies.models import Company

from .services import ensure_default_expense_categories


@receiver(post_save, sender=Company)
def seed_default_expense_categories(sender, instance: Company, created: bool, **kwargs) -> None:
    if created:
        ensure_default_expense_categories(instance)
