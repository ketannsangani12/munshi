from django.apps import AppConfig


class SettingsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.settings"
    label = "settings"
    verbose_name = "Settings"

    def ready(self) -> None:
        from . import signals  # noqa: F401  (registers the post_save receiver)
