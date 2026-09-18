"""
Company initialization hook: every newly created ``Company`` gets a
default set of item categories and units, so a fresh company never faces
an empty dropdown when adding its first item.

Connected from ``ItemsConfig.ready()``.
"""

from django.db.models.signals import post_save
from django.dispatch import receiver

from apps.companies.models import Company

from .services import ensure_default_categories_and_units


@receiver(post_save, sender=Company)
def seed_default_categories_and_units(sender, instance: Company, created: bool, **kwargs) -> None:
    if created:
        ensure_default_categories_and_units(instance)
