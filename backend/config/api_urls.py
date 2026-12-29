"""
API URL registry. Everything mounted here lives under ``/api/``.

Future business modules register their own ``urls.py`` here, for example::

    path("purchases/", include("apps.purchases.urls")),
    path("payments/", include("apps.payments.urls")),
"""

from django.urls import include, path

urlpatterns = [
    path("", include("apps.common.urls")),
    path("auth/", include("apps.users.urls")),
    path("company/", include("apps.companies.urls")),
    path("settings/", include("apps.settings.urls")),
    path("banking/", include("apps.banking.urls")),
    path("parties/", include("apps.parties.urls")),
    path("items/", include("apps.items.urls")),
    path("job-work/", include("apps.job_work.urls")),
    path("sales/", include("apps.sales.urls")),
    path("purchase-bills/", include("apps.purchases.urls")),
    path("payments/", include("apps.payments.urls")),
    path("expenses/", include("apps.expenses.urls")),
    path("expense-categories/", include("apps.expenses.category_urls")),
    path("credit-notes/", include("apps.credit_notes.urls")),
    path("debit-notes/", include("apps.debit_notes.urls")),
    path("inventory/", include("apps.inventory.urls")),
    path("stock-adjustments/", include("apps.inventory.adjustment_urls")),
    path("receivables/", include("apps.receivables.urls")),
    path("payables/", include("apps.receivables.payable_urls")),
    path("reports/", include("apps.reports.urls")),
]
