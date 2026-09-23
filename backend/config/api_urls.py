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
    path("settings/", include("apps.settings.urls")),
    path("parties/", include("apps.parties.urls")),
    path("items/", include("apps.items.urls")),
    path("sales/", include("apps.sales.urls")),
    path("purchase-bills/", include("apps.purchases.urls")),
    path("payments/", include("apps.payments.urls")),
]
