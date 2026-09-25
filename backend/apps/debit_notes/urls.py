from django.urls import path

from .views import (
    DebitNoteCancelView,
    DebitNoteDetailView,
    DebitNoteDuplicateView,
    DebitNoteListCreateView,
    DebitNotePDFView,
    DebitNoteRecordView,
)

app_name = "debit_notes"

urlpatterns = [
    path("", DebitNoteListCreateView.as_view(), name="debit-note-list"),
    path("<int:pk>/", DebitNoteDetailView.as_view(), name="debit-note-detail"),
    path("<int:pk>/record/", DebitNoteRecordView.as_view(), name="debit-note-record"),
    path("<int:pk>/cancel/", DebitNoteCancelView.as_view(), name="debit-note-cancel"),
    path("<int:pk>/duplicate/", DebitNoteDuplicateView.as_view(), name="debit-note-duplicate"),
    path("<int:pk>/pdf/", DebitNotePDFView.as_view(), name="debit-note-pdf"),
]
