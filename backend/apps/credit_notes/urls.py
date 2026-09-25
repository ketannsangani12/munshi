from django.urls import path

from .views import (
    CreditNoteCancelView,
    CreditNoteDetailView,
    CreditNoteDuplicateView,
    CreditNoteListCreateView,
    CreditNotePDFView,
    CreditNoteRecordView,
)

app_name = "credit_notes"

urlpatterns = [
    path("", CreditNoteListCreateView.as_view(), name="credit-note-list"),
    path("<int:pk>/", CreditNoteDetailView.as_view(), name="credit-note-detail"),
    path("<int:pk>/record/", CreditNoteRecordView.as_view(), name="credit-note-record"),
    path("<int:pk>/cancel/", CreditNoteCancelView.as_view(), name="credit-note-cancel"),
    path("<int:pk>/duplicate/", CreditNoteDuplicateView.as_view(), name="credit-note-duplicate"),
    path("<int:pk>/pdf/", CreditNotePDFView.as_view(), name="credit-note-pdf"),
]
