from datetime import timedelta
from decimal import Decimal

from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.job_work.assignment_services import create_assignment
from apps.job_work.models import JobWorkAssignment, JobWorkDelivery, JobWorkHistory

from .test_assignment_api import make_fixture


class JobWorkDeliveryApiTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user, cls.entry, cls.machine, cls.karigar = make_fixture("Delivery")
        cls.entry.quantity = Decimal("200.000")
        cls.entry.save(update_fields=["quantity", "updated_at"])

    def setUp(self):
        self.client.force_authenticate(self.user)
        assignment = create_assignment(
            self.entry.pk,
            self.user,
            {
                "machine": self.machine.pk,
                "karigar": self.karigar.pk,
                "assigned_quantity": Decimal("100.000"),
                "assignment_date": timezone.localdate(),
            },
            start_immediately=False,
        )
        now = timezone.now()
        assignment.status = JobWorkAssignment.Status.COMPLETED
        assignment.started_at = now - timedelta(hours=2)
        assignment.completed_at = now - timedelta(hours=1)
        assignment.completed_by = self.user
        assignment.save()
        self.assignment = assignment

    def url(self):
        return reverse("job_work:entry-deliveries", args=[self.entry.pk])

    def payload(self, **changes):
        return {
            "challan_number": "  DC-501  ",
            "delivery_date": timezone.localdate().isoformat(),
            "quantity": "60.000",
            "notes": "",
            **changes,
        }

    def mark_ready(self):
        response = self.client.post(
            reverse("job_work:assignment-ready", args=[self.assignment.pk]), {}, format="json"
        )
        self.assertEqual(response.status_code, 200, response.data)

    def test_mark_ready_and_record_multiple_partial_deliveries(self):
        self.mark_ready()
        duplicate = self.client.post(
            reverse("job_work:assignment-ready", args=[self.assignment.pk]), {}, format="json"
        )
        self.assertEqual(duplicate.status_code, 400)

        for challan, quantity in (("DC-501", "25.000"), ("DC-502", "35.000")):
            response = self.client.post(
                self.url(), self.payload(challan_number=challan, quantity=quantity), format="json"
            )
            self.assertEqual(response.status_code, 201, response.data)
        data = self.client.get(reverse("job_work:entry-detail", args=[self.entry.pk])).data
        self.assertEqual(data["completed_quantity"], "100.000")
        self.assertEqual(data["ready_quantity"], "100.000")
        self.assertEqual(data["available_ready_quantity"], "40.000")
        self.assertEqual(data["delivered_quantity"], "60.000")
        self.assertEqual(data["remaining_to_deliver_quantity"], "140.000")
        self.assertEqual(data["remaining_production_quantity"], "100.000")
        self.assertEqual(data["delivery_status"], "PARTIALLY_DELIVERED")
        self.assertEqual(self.client.get(self.url()).data["count"], 2)
        self.assertEqual(JobWorkDelivery.objects.filter(job_work_entry=self.entry).count(), 2)
        self.assertTrue(JobWorkHistory.objects.filter(action_type="READY_TO_DELIVER").exists())
        self.assertEqual(JobWorkHistory.objects.filter(action_type="DELIVERY_RECORDED").count(), 2)

    def test_rejects_unready_excess_zero_and_missing_challan(self):
        response = self.client.post(self.url(), self.payload(), format="json")
        self.assertEqual(response.status_code, 400)
        self.mark_ready()
        for changes in (
            {"quantity": "100.001"},
            {"quantity": "0.000"},
            {"challan_number": "   "},
            {"delivery_date": "invalid"},
        ):
            response = self.client.post(self.url(), self.payload(**changes), format="json")
            self.assertEqual(response.status_code, 400, response.data)
        self.assertFalse(JobWorkDelivery.objects.filter(job_work_entry=self.entry).exists())

    def test_fully_delivered_status_and_duplicate_challan_are_rejected(self):
        self.entry.quantity = Decimal("100.000")
        self.entry.save(update_fields=["quantity", "updated_at"])
        self.mark_ready()
        response = self.client.post(self.url(), self.payload(quantity="100.000"), format="json")
        self.assertEqual(response.status_code, 201, response.data)
        data = self.client.get(reverse("job_work:entry-detail", args=[self.entry.pk])).data
        self.assertEqual(data["delivery_status"], "DELIVERED")
        self.assertEqual(data["remaining_to_deliver_quantity"], "0.000")
        duplicate = self.client.post(self.url(), self.payload(quantity="1.000"), format="json")
        self.assertEqual(duplicate.status_code, 400)

    def test_ready_delivery_filter_includes_entries_with_ready_quantity(self):
        self.mark_ready()
        response = self.client.get(
            reverse("job_work:entry-list"), {"delivery_status": "READY_TO_DELIVER"}
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual([row["id"] for row in response.data["results"]], [self.entry.pk])

    def test_ready_requires_completed_assignment(self):
        self.assignment.status = JobWorkAssignment.Status.ASSIGNED
        self.assignment.completed_at = None
        self.assignment.started_at = None
        self.assignment.save()
        response = self.client.post(
            reverse("job_work:assignment-ready", args=[self.assignment.pk]), {}, format="json"
        )
        self.assertEqual(response.status_code, 400)
