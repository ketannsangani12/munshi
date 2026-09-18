"""Assign every pre-existing companyless user to a default company.

This only matters for databases that already had users before the
``company`` field was introduced (0002). New installs create their first
user after this migration and can be assigned a real company from the
start.
"""

from django.db import migrations

DEFAULT_COMPANY_NAME = "Default Company"


def backfill_default_company(apps, schema_editor):
    Company = apps.get_model("companies", "Company")
    User = apps.get_model("users", "User")

    users_without_company = User.objects.filter(company__isnull=True)
    if not users_without_company.exists():
        return

    company, _created = Company.objects.get_or_create(name=DEFAULT_COMPANY_NAME)
    users_without_company.update(company=company)


def noop_reverse(apps, schema_editor):
    """Intentionally irreversible: we don't know which users had no company before."""


class Migration(migrations.Migration):
    dependencies = [
        ("users", "0002_user_company"),
        ("companies", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(backfill_default_company, noop_reverse),
    ]
