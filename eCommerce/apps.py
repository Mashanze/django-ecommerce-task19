"""Application configuration for the eCommerce application."""

from django.apps import AppConfig


class EcommerceConfig(AppConfig):
    """Configure the eCommerce Django application."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "eCommerce"
