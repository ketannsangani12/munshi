from django.urls import path

from .views import CompanyProfileView

app_name = "companies"

urlpatterns = [
    path("", CompanyProfileView.as_view(), name="profile"),
]
