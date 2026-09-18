from django.apps import AppConfig


class ItemsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.items"
    label = "items"
    verbose_name = "Items"

    def ready(self) -> None:
        from . import signals  # noqa: F401  (registers the post_save receiver)
