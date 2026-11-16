# trace: FR-026, FR-030
"""Application configuration for the domain package."""

from django.apps import AppConfig


class CoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "core"
    verbose_name = "MiniCommerce domain"
