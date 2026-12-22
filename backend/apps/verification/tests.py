import io
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from PIL import Image
from rest_framework.test import APITestCase

from apps.companies.models import Company
from apps.users.models import User

from .models import VerificationApplication as App

TMP = tempfile.mkdtemp()


def png(name="g.png"):
    buf = io.BytesIO()
    Image.new("RGB", (4, 4), "white").save(buf, "PNG")
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/png")


@override_settings(PRIVATE_MEDIA_ROOT=TMP)
class VerificationTests(APITestCase):
    def setUp(self):
        mk = lambda e, role: User.objects.create_user(email=e, password="x", role=role)
        self.owner = mk("o@t.uz", User.Role.COMPANY_OWNER)
        self.other = mk("x@t.uz", User.Role.COMPANY_OWNER)
        self.admin = mk("a@t.uz", User.Role.PLATFORM_ADMIN)
        self.company = Company.objects.create(name="Usta", owner=self.owner)
        self.url = f"/api/v1/companies/{self.company.slug}/verification/applications/"

    def apply(self, **over):
        data = {"kind": "ytt", "legal_name": "Aliyev A.", "identifier": "123456789", "consent": "true", "files": png()}
        data.update(over)
        return self.client.post(self.url, data, format="multipart")

    def test_submit_does_not_verify(self):
        self.client.force_authenticate(self.owner)
        r = self.apply()
        self.assertEqual(r.status_code, 201, r.data)
        self.company.refresh_from_db()
        self.assertFalse(self.company.is_verified)
        self.assertEqual(self.apply().status_code, 400)  # ikkinchi faol ariza yo'q

    def test_foreign_owner_cannot_open(self):
        self.client.force_authenticate(self.owner)
        app_id = self.apply().data["id"]
        doc = self.apply  # noqa
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get(f"/api/v1/companies/{self.company.slug}/verification/").status_code, 404)
        self.assertEqual(self.client.post(self.url, {"kind": "ytt"}, format="multipart").status_code, 404)
        self.assertEqual(self.client.get(f"/api/v1/admin/verifications/{app_id}/").status_code, 403)

    def test_bad_file_rejected(self):
        self.client.force_authenticate(self.owner)
        bad = SimpleUploadedFile("x.pdf", b"not a pdf", content_type="application/pdf")
        self.assertEqual(self.apply(files=bad).status_code, 400)
        exe = SimpleUploadedFile("x.exe", b"MZ", content_type="application/octet-stream")
        self.assertEqual(self.apply(files=exe).status_code, 400)

    def test_approve_and_stale_409(self):
        self.client.force_authenticate(self.owner)
        a = self.apply().data
        self.client.force_authenticate(self.admin)
        url = f"/api/v1/admin/verifications/{a['id']}/decision/"
        r = self.client.post(url, {"decision": "approve", "version": 1}, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        self.company.refresh_from_db()
        self.assertTrue(self.company.is_verified)
        self.assertEqual(self.client.post(url, {"decision": "reject", "reason": "x", "version": 1}, format="json").status_code, 409)

    def test_reject_needs_reason_and_owner_cannot_decide(self):
        self.client.force_authenticate(self.owner)
        a = self.apply().data
        url = f"/api/v1/admin/verifications/{a['id']}/decision/"
        self.assertEqual(self.client.post(url, {"decision": "approve"}, format="json").status_code, 403)
        self.client.force_authenticate(self.admin)
        self.assertEqual(self.client.post(url, {"decision": "reject"}, format="json").status_code, 400)
        r = self.client.post(url, {"decision": "reject", "reason": "STIR mos emas", "version": 1}, format="json")
        self.assertEqual(r.status_code, 200)
        self.company.refresh_from_db()
        self.assertFalse(self.company.is_verified)
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.apply().data["version"], 2)  # qayta ariza = yangi versiya, eskisi saqlanadi
        self.assertEqual(App.objects.filter(company=self.company).count(), 2)

    def test_admin_cannot_approve_own_company(self):
        mine = Company.objects.create(name="Admin firma", owner=self.admin)
        self.client.force_authenticate(self.admin)
        r = self.client.post(f"/api/v1/companies/{mine.slug}/verification/applications/",
                             {"kind": "ytt", "legal_name": "Admin", "identifier": "987654321", "consent": "true", "files": png()}, format="multipart")
        self.assertEqual(r.status_code, 201)
        d = self.client.post(f"/api/v1/admin/verifications/{r.data['id']}/decision/", {"decision": "approve"}, format="json")
        self.assertEqual(d.status_code, 403)

    def test_revoke_and_document_download_access(self):
        self.client.force_authenticate(self.owner)
        a = self.apply().data
        doc_url = a["documents"][0]["download_url"]
        self.assertEqual(self.client.get(doc_url).status_code, 200)
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get(doc_url).status_code, 404)
        self.client.force_authenticate(self.admin)
        self.client.post(f"/api/v1/admin/verifications/{a['id']}/decision/", {"decision": "approve", "version": 1}, format="json")
        r = self.client.post(f"/api/v1/admin/verifications/{a['id']}/revoke/", {"reason": "Soxta"}, format="json")
        self.assertEqual(r.status_code, 200)
        self.company.refresh_from_db()
        self.assertFalse(self.company.is_verified)

    def test_public_company_api_has_no_identifier(self):
        self.client.force_authenticate(self.owner)
        self.apply()
        r = self.client.get(f"/api/v1/companies/{self.company.slug}/")
        self.assertNotIn("123456789", str(r.data))
