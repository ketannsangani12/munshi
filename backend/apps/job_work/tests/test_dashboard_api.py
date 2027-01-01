from datetime import timedelta
from decimal import Decimal

from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.companies.models import Company
from apps.job_work.models import JobWorkAssignment, JobWorkDelivery, JobWorkEntry, JobWorkHistory
from apps.job_work.tests.test_assignment_api import make_fixture
from apps.users.models import User


class JobWorkDashboardApiTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user, cls.entry, cls.machine, cls.karigar = make_fixture("Dashboard")
        cls.foreign_user, cls.foreign_entry, _, _ = make_fixture("Dashboard Foreign")
        empty_company = Company.objects.create(name="Dashboard Empty")
        cls.empty_user = User.objects.create_user(
            email="dashboard-empty@example.com", name="Dashboard Empty", company=empty_company
        )
        cls.other_karigar = type(cls.karigar).objects.create(
            company=cls.entry.company, name="Mohan"
        )
        cls.other_machine = type(cls.machine).objects.create(
            company=cls.entry.company, machine_number="M-02"
        )
        now = timezone.now()
        common = {
            "company": cls.entry.company,
            "job_work_entry": cls.entry,
            "machine": cls.machine,
            "karigar": cls.karigar,
            "assignment_date": timezone.localdate(),
            "assigned_by": cls.user,
        }
        JobWorkAssignment.objects.create(
            **common,
            assigned_quantity=Decimal("50.000"),
            status="COMPLETED",
            started_at=now - timedelta(hours=2),
            completed_at=now - timedelta(hours=1),
            ready_at=now - timedelta(minutes=30),
            ready_by=cls.user,
        )
        JobWorkAssignment.objects.create(
            **{**common, "machine": cls.other_machine, "karigar": cls.other_karigar},
            assigned_quantity=Decimal("25.000"),
            status="COMPLETED",
            started_at=now - timedelta(hours=2),
            completed_at=now - timedelta(hours=1),
        )
        JobWorkAssignment.objects.create(
            **{
                **common,
                "machine": type(cls.machine).objects.create(
                    company=cls.entry.company, machine_number="M-03"
                ),
            },
            assigned_quantity=Decimal("50.000"),
            status="IN_PROGRESS",
            started_at=now - timedelta(minutes=20),
        )
        JobWorkDelivery.objects.create(
            company=cls.entry.company,
            job_work_entry=cls.entry,
            challan_number="D-1",
            delivery_date=timezone.localdate(),
            quantity=Decimal("20.000"),
            created_by=cls.user,
        )
        JobWorkDelivery.objects.create(
            company=cls.entry.company,
            job_work_entry=cls.entry,
            challan_number="D-2",
            delivery_date=timezone.localdate(),
            quantity=Decimal("10.000"),
            created_by=cls.user,
        )

    def setUp(self):
        self.client.force_authenticate(self.user)
        self.url = reverse("job_work:dashboard")
        self.today = timezone.localdate().isoformat()

    def test_dashboard_aggregates_multiple_assignments_and_deliveries_without_multiplication(self):
        response = self.client.get(self.url, {"start_date": self.today, "end_date": self.today})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["current"]["active_job_works"], 1)
        self.assertEqual(response.data["current"]["pending_assignment"], 1)
        self.assertEqual(response.data["current"]["in_production"], 1)
        self.assertEqual(response.data["current"]["ready_to_deliver"], 1)
        self.assertEqual(response.data["current"]["partially_delivered"], 1)
        quantity = response.data["quantities"][0]
        self.assertEqual(quantity["received"], "200.000")
        self.assertEqual(quantity["assigned"], "125.000")
        self.assertEqual(quantity["pending_assignment"], "75.000")
        self.assertEqual(quantity["completed"], "75.000")
        self.assertEqual(quantity["available_ready"], "20.000")
        self.assertEqual(quantity["delivered"], "30.000")
        self.assertEqual(quantity["remaining_delivery"], "170.000")
        self.assertEqual(response.data["activity"]["delivery_records"], 2)

    def test_current_work_is_not_limited_by_activity_date(self):
        JobWorkEntry.objects.filter(pk=self.entry.pk).update(
            received_date=timezone.localdate() - timedelta(days=60)
        )
        response = self.client.get(self.url, {"start_date": self.today, "end_date": self.today})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["current"]["ready_to_deliver"], 1)
        self.assertEqual(response.data["activity"]["job_works_received"], 0)
        self.assertEqual(len(response.data["ready"]), 1)

    def test_omitted_dates_means_all_period_activity(self):
        JobWorkEntry.objects.filter(pk=self.entry.pk).update(
            received_date=timezone.localdate() - timedelta(days=60)
        )
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.data["filters"]["start_date"])
        self.assertIsNone(response.data["filters"]["end_date"])
        self.assertEqual(response.data["activity"]["job_works_received"], 1)

    def test_party_filter_and_company_scope(self):
        response = self.client.get(self.url, {"party": self.foreign_entry.party_id})
        self.assertEqual(response.status_code, 400)
        response = self.client.get(self.url, {"party": self.entry.party_id})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["current"]["active_job_works"], 1)

    def test_invalid_date_range_is_rejected(self):
        response = self.client.get(self.url, {"start_date": "2026-02-02", "end_date": "2026-02-01"})
        self.assertEqual(response.status_code, 400)

    def test_fully_delivered_metric_uses_status_transition_not_delivery_record_count(self):
        delivered = JobWorkEntry.objects.create(
            company=self.entry.company,
            party=self.entry.party,
            unit=self.entry.unit,
            challan_number="FULL-1",
            design_number="FULL-D",
            quantity=Decimal("20.000"),
            received_date=timezone.localdate(),
        )
        JobWorkDelivery.objects.create(
            company=self.entry.company,
            job_work_entry=delivered,
            challan_number="FULL-D-1",
            delivery_date=timezone.localdate(),
            quantity=Decimal("20.000"),
            created_by=self.user,
        )
        JobWorkHistory.objects.create(
            company=self.entry.company,
            job_work_entry=delivered,
            action_type=JobWorkHistory.Action.STATUS_CHANGED,
            description="Delivery status changed to Delivered.",
            old_values={"delivery_status": "READY_TO_DELIVER"},
            new_values={"delivery_status": "DELIVERED"},
            performed_by=self.user,
        )
        response = self.client.get(self.url, {"start_date": self.today, "end_date": self.today})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["current"]["active_job_works"], 1)
        self.assertEqual(response.data["current"]["fully_delivered_period"], 1)
        self.assertEqual(response.data["activity"]["delivery_records"], 3)

    def test_authentication_is_required(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get(self.url).status_code, 401)

    def test_empty_company_dashboard_loads(self):
        self.client.force_authenticate(self.empty_user)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["current"]["active_job_works"], 0)
        self.assertEqual(response.data["quantities"], [])
