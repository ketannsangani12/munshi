"""
Company initialization hook: every newly created ``Company`` gets the
standard 1/30/60/90-day payment terms (30 Days marked default), so a fresh
company can create its first Party/Sales Invoice without an empty dropdown.

Connected from ``SettingsConfig.ready()``.
"""

from django.db.models.signals import post_save
from django.dispatch import receiver

from apps.companies.models import Company

from .services import ensure_default_payment_terms


@receiver(post_save, sender=Company)
def seed_default_payment_terms(sender, instance: Company, created: bool, **kwargs) -> None:
    if created:
        ensure_default_payment_terms(instance)
