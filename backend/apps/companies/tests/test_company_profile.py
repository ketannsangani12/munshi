import io
import shutil
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from PIL import Image
from rest_framework.test import APITestCase

from apps.companies.models import Company
from apps.users.models import User

MEDIA = tempfile.mkdtemp()


def png(name="logo.png", size=(40, 40)) -> SimpleUploadedFile:
    buffer = io.BytesIO()
    Image.new("RGB", size, "black").save(buffer, format="PNG")
    return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/png")


@override_settings(MEDIA_ROOT=MEDIA)
class CompanyProfileTests(APITestCase):
    url = "/api/company/"

    @classmethod
    def tearDownClass(cls) -> None:
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self) -> None:
        self.company = Company.objects.create(name="Vishwa Fashion")
        self.user = User.objects.create_user(
            email="owner@example.com", password="Str0ng-Passw0rd!", company=self.company
        )
        self.client.force_authenticate(self.user)

    def test_read_and_update_details(self) -> None:
        response = self.client.patch(
            self.url,
            {
                "name": "VISHWA FASHION",
                "gstin": "24eaeps8612g1zl",
                "phone": "9825664726",
                "email": "owner@vishwa.example",
                "address": "53 Jai Bhavani Ind., Surat-Kadodara Road",
                "pincode": "395010",
                "state": "Gujarat",
                "business_type": "SERVICE",
                "business_category": "Embroidery",
                "description": "Embroidery Job Work",
                "additional_fields": [{"label": "MSME No.", "value": "UDYAM-GJ-22-0001"}],
            },
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.company.refresh_from_db()
        self.assertEqual(self.company.gstin, "24EAEPS8612G1ZL")
        self.assertEqual(self.company.business_type, "SERVICE")
        self.assertEqual(
            self.company.additional_fields,
            [{"label": "MSME No.", "value": "UDYAM-GJ-22-0001", "show_on_invoice": True}],
        )
        self.assertEqual(self.client.get(self.url).data["description"], "Embroidery Job Work")

    def test_validation(self) -> None:
        for field, value in (
            ("name", " "),
            ("gstin", "BADGSTIN"),
            ("pincode", "1234"),
            ("phone", "abc"),
            ("email", "not-an-email"),
            ("business_type", "SPACE_AGENCY"),
        ):
            response = self.client.patch(self.url, {field: value}, format="json")
            self.assertEqual(response.status_code, 400, (field, response.data))
            self.assertIn(field, response.data["error"]["details"])

    def test_duplicate_additional_field_names_rejected(self) -> None:
        response = self.client.patch(
            self.url,
            {"additional_fields": [{"label": "PAN", "value": "1"}, {"label": "pan", "value": "2"}]},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_logo_and_signature_upload_replace_and_remove(self) -> None:
        response = self.client.patch(
            self.url, {"logo": png(), "signature": png("sign.png")}, format="multipart"
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(
            response.data["logo_url"].startswith("http://testserver/media/company/logos/")
        )
        first_logo = self.company.__class__.objects.get(pk=self.company.pk).logo
        self.assertTrue(first_logo.storage.exists(first_logo.name))

        self.client.patch(self.url, {"logo": png("new.png")}, format="multipart")
        self.assertFalse(first_logo.storage.exists(first_logo.name))  # old file cleaned up

        response = self.client.patch(self.url, {"remove_logo": "true"}, format="multipart")
        self.assertIsNone(response.data["logo_url"])
        self.assertIsNotNone(response.data["signature_url"])

    def test_rejects_non_images_and_large_files(self) -> None:
        text = SimpleUploadedFile("logo.png", b"not an image", content_type="image/png")
        self.assertEqual(
            self.client.patch(self.url, {"logo": text}, format="multipart").status_code, 400
        )
        big = png("big.png", size=(3000, 3000))
        big_bytes = big.read() + b"\0" * (2 * 1024 * 1024)
        huge = SimpleUploadedFile("big.png", big_bytes, content_type="image/png")
        self.assertEqual(
            self.client.patch(self.url, {"logo": huge}, format="multipart").status_code, 400
        )

    def test_only_own_company_and_auth(self) -> None:
        other = Company.objects.create(name="Other Co")
        self.client.patch(self.url, {"name": "Other Co"}, format="json")
        self.assertEqual(
            self.client.patch(self.url, {"name": "Other Co"}, format="json").status_code, 400
        )
        self.client.patch(self.url, {"phone": "9999999999"}, format="json")
        other.refresh_from_db()
        self.assertEqual(other.phone, "")
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get(self.url).status_code, 401)
        self.assertEqual(self.client.put(self.url, {}, format="json").status_code, 401)
