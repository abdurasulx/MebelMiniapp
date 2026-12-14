import io
import json
import shutil
import struct
import tempfile
import time
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from PIL import Image
from rest_framework.test import APITestCase

from apps.companies.models import Company
from apps.assets.models import Model3D
from apps.notifications.models import Notification
from apps.products.models import Category, Product, Variant

from . import runpod, services, storage
from .models import VIEWS, Generation

User = get_user_model()
TMP = tempfile.mkdtemp(prefix="ai3d-test-")


def photo(side=640, name="p.jpg"):
    buf = io.BytesIO()
    Image.new("RGB", (side, side), (120, 90, 60)).save(buf, "JPEG")
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/jpeg")


def glb():
    doc = json.dumps({"asset": {"version": "2.0", "extras": {"vida": {"ai": True}}},
                      "accessors": [{"min": [0, 0, 0], "max": [0.6, 1.2, 0.6]}],
                      "meshes": [{"primitives": [{"attributes": {"POSITION": 0}}]}]}).encode()
    doc += b" " * (-len(doc) % 4)
    return struct.pack("<4sII", b"glTF", 2, 20 + len(doc)) + struct.pack("<I4s", len(doc), b"JSON") + doc


def form(**extra):
    return {"name": "Kreslo", "width_cm": "68", "height_cm": "120", "depth_cm": "68",
            **{v: photo() for v in VIEWS}, **extra}


@override_settings(AI3D_RUNPOD_API_KEY="k", AI3D_RUNPOD_ENDPOINT_ID="e", AI3D_LOCAL_DIR=TMP, R2_BUCKET="",
                   AI3D_DAILY_LIMIT=3, AI3D_ALLOW_CUSTOMERS=False,
                   AI3D_GPU_USD_PER_HOUR=1.34, AI3D_EST_SECONDS=300, AI3D_OVERHEAD_SECONDS=100)
class Ai3dTests(APITestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TMP, ignore_errors=True)

    def setUp(self):
        self.owner = User.objects.create_user(email="o@test.uz", password="x", role="company_owner")
        company = Company.objects.create(owner=self.owner, name="F", slug="f")
        category = Category.objects.create(name_uz="Stul")
        self.product = Product.objects.create(company=company, category=category, name_uz="Kreslo",
                                              model_source="ai")
        self.variant = Variant.objects.create(product=self.product, name="qora", base_price=100)
        self.client.force_authenticate(self.owner)
        self.jobs = []
        submit = patch.object(runpod, "submit", side_effect=self._submit)
        self.submit = submit.start()
        self.addCleanup(submit.stop)

    def _submit(self, payload, webhook=None):
        self.jobs.append(payload)
        return f"job-{len(self.jobs)}"

    def create(self, **extra):
        data = form(**{"product": str(self.product.id), "variant": str(self.variant.id), **extra})
        return self.client.post("/api/v1/ai3d/", data, format="multipart")

    def finish(self, gen_id, state="COMPLETED", upload=True, **data):
        gen = Generation.objects.get(pk=gen_id)
        if upload:
            storage.put(gen.key("glb"), glb(), "model/gltf-binary")
        with patch.object(runpod, "status", return_value={"status": state, "executionTime": 200_000, **data}):
            return self.client.get(f"/api/v1/ai3d/{gen_id}/").json()

    def test_create_sends_contract_and_stores_photos(self):
        r = self.create()
        self.assertEqual(r.status_code, 201, r.content)
        payload = self.jobs[0]
        self.assertEqual(set(payload["images"]), set(VIEWS))
        self.assertEqual(payload["dimensions"], {"width": 68.0, "height": 120.0, "depth": 68.0})
        self.assertEqual(set(payload["upload"]), {"glb", "lod1", "lod2", "thumbnail"})
        gen = Generation.objects.get(pk=r.json()["id"])
        self.assertTrue(all(storage.exists(gen.key(v)) for v in VIEWS))
        self.assertIsNone(r.json()["glb_url"])

    def test_signed_urls_read_and_write_and_reject_tampering(self):
        self.create()
        payload = self.jobs[0]
        self.client.force_authenticate(None)
        path = payload["images"]["front"].split("/api/", 1)[1]
        self.assertEqual(self.client.get("/api/" + path).status_code, 200)
        self.assertEqual(self.client.put("/api/" + path, b"x", content_type="image/jpeg").status_code, 403)
        put = "/api/" + payload["upload"]["glb"].split("/api/", 1)[1]
        self.assertEqual(self.client.put(put, glb(), content_type="model/gltf-binary").status_code, 200)
        self.assertEqual(self.client.get(put).status_code, 403)
        self.assertEqual(self.client.get("/api/v1/ai3d/blob/forged/").status_code, 403)

    def test_completed_job_has_url_and_cost(self):
        gid = self.create().json()["id"]
        body = self.finish(gid)
        self.assertEqual(body["status"], "completed")
        self.assertIn("/ai3d/blob/", body["glb_url"])
        gen = Generation.objects.get(pk=gid)
        self.assertAlmostEqual(gen.gpu_seconds, 300)
        self.assertAlmostEqual(float(gen.cost_usd), 300 * 1.34 / 3600, places=3)

    def test_completed_without_file_is_retried_then_failed(self):
        gid = self.create().json()["id"]
        self.assertEqual(self.finish(gid, upload=False)["status"], "queued")   # avtomatik retry
        body = self.finish(gid, upload=False)
        self.assertEqual(body["status"], "failed")
        self.assertEqual(body["attempts"], 2)
        self.assertEqual(self.submit.call_count, 2)

    def test_bad_input_is_not_retried(self):
        gid = self.create().json()["id"]
        body = self.finish(gid, "FAILED", upload=False, error="bad_input: front is not a readable image")
        self.assertEqual(body["status"], "failed")
        self.assertEqual(self.submit.call_count, 1)

    def test_lost_job_with_uploaded_file_counts_as_done(self):
        gid = self.create().json()["id"]
        gen = Generation.objects.get(pk=gid)
        storage.put(gen.key("glb"), glb(), "model/gltf-binary")
        with patch.object(runpod, "status", side_effect=runpod.JobGone("x")):
            services.sync(gen)
        gen.refresh_from_db()
        self.assertEqual(gen.status, "completed")

    def test_one_active_job_and_no_double_start(self):
        first = self.create(client_request_id="abc")
        with patch.object(runpod, "status", return_value={"status": "IN_PROGRESS",
                                                          "output": {"stage": "shape", "progress": 30}}):
            again = self.create(client_request_id="abc")
            other = self.create(client_request_id="def")
        self.assertEqual(again.json()["id"], first.json()["id"])
        self.assertEqual(other.status_code, 429)
        self.assertEqual(self.submit.call_count, 1)

    def test_daily_limit(self):
        for _ in range(3):
            self.finish(self.create().json()["id"])
        self.assertEqual(self.create().status_code, 429)

    def test_budget_blocks_new_jobs_and_warns_admins(self):
        admin = User.objects.create_user(email="a@test.uz", password="x", role="platform_admin")
        with override_settings(AI3D_YEARLY_BUDGET_UZS=2000):        # 300 s + 100 s ≈ 1890 so'm
            self.finish(self.create().json()["id"], executionTime=300_000)
            self.assertEqual(Notification.objects.filter(recipient=admin).count(), 1)
            self.assertEqual(self.create().status_code, 503)

    def test_other_users_cannot_see_job(self):
        gid = self.create().json()["id"]
        stranger = User.objects.create_user(email="s@test.uz", password="x", role="company_owner")
        self.client.force_authenticate(stranger)
        self.assertEqual(self.client.get(f"/api/v1/ai3d/{gid}/").status_code, 404)

    def test_customer_cannot_generate(self):
        self.client.force_authenticate(User.objects.create_user(email="c@test.uz", password="x", role="customer"))
        self.assertEqual(self.create().status_code, 403)

    def test_small_or_fake_photo_rejected(self):
        self.assertEqual(self.create(front=photo(200)).status_code, 400)
        fake = SimpleUploadedFile("x.jpg", b"not an image", content_type="image/jpeg")
        self.assertEqual(self.create(back=fake).status_code, 400)
        self.assertEqual(self.submit.call_count, 0)

    def test_runpod_down_marks_failed(self):
        self.submit.side_effect = runpod.RunPodError("RunPod bilan aloqa yo'q")
        body = self.create().json()
        self.assertEqual(body["status"], "failed")

    def test_not_configured(self):
        with override_settings(AI3D_RUNPOD_API_KEY=""):
            self.assertEqual(self.create().status_code, 503)

    def test_r2_presigned_urls(self):
        try:
            import boto3  # noqa: F401
        except ImportError:
            self.skipTest("boto3 o'rnatilmagan")
        with override_settings(R2_ACCOUNT_ID="acc", R2_ACCESS_KEY_ID="id", R2_SECRET_ACCESS_KEY="s", R2_BUCKET="b"):
            url = storage.signed_url("ai3d/1/output/glb.glb", "put")
        self.assertTrue(url.startswith("https://acc.r2.cloudflarestorage.com/b/ai3d/"))
        self.assertIn("X-Amz-Signature", url)

    def test_result_is_attached_to_the_variant_and_replaced_on_regeneration(self):
        self.finish(self.create().json()["id"])
        first = Model3D.objects.get(variant=self.variant)
        self.assertTrue(first.is_ai_generated)
        self.finish(self.create().json()["id"])
        second = Model3D.objects.get(variant=self.variant)
        self.assertEqual(first.pk, second.pk)
        self.assertNotEqual(first.glb_file.name, second.glb_file.name)

    def test_pro_product_cannot_generate(self):
        Product.objects.filter(pk=self.product.pk).update(model_source="pro")
        self.assertEqual(self.create().status_code, 400)
        self.assertEqual(self.submit.call_count, 0)

    def test_variant_of_another_product_rejected(self):
        other = Product.objects.create(company=self.product.company, category=self.product.category,
                                       name_uz="Boshqa", model_source="ai")
        self.assertEqual(self.create(product=str(other.id)).status_code, 400)

    def test_source_is_locked_once_models_exist(self):
        url = f"/api/v1/products/{self.product.id}/"
        self.assertEqual(self.client.patch(url, {"model_source": "pro"}).status_code, 200)
        self.assertEqual(self.client.patch(url, {"model_source": "ai"}).status_code, 200)
        self.finish(self.create().json()["id"])
        self.assertEqual(self.client.patch(url, {"model_source": "pro"}).status_code, 400)

    def test_ai_product_rejects_file_upload_and_pro_product_rejects_ai_file(self):
        def upload():
            return self.client.post("/api/v1/models3d/", {
                "variant": str(self.variant.id),
                "glb_file": SimpleUploadedFile("a.glb", glb(), content_type="model/gltf-binary")},
                format="multipart")

        self.assertEqual(upload().status_code, 400)                     # AI mahsulotga fayl
        Product.objects.filter(pk=self.product.pk).update(model_source="pro")
        self.assertEqual(upload().status_code, 400)                     # Pro mahsulotga AI fayl
        self.assertFalse(Model3D.objects.filter(variant=self.variant).exists())


@override_settings(AI3D_RUNPOD_API_KEY="k", AI3D_RUNPOD_ENDPOINT_ID="e", AI3D_WARM_SECONDS=600)
class AiWorkerTests(APITestCase):
    URL = "/api/v1/ai3d/worker/"

    def setUp(self):
        self.admin = User.objects.create_user(email="a@test.uz", password="x", role="platform_admin")
        self.owner = User.objects.create_user(email="f@test.uz", password="x", role="company_owner")
        Company.objects.create(owner=self.owner, name="W", slug="w")
        self.customer = User.objects.create_user(email="c@test.uz", password="x", role="customer")

    def setUpHealth(self):
        health = patch.object(runpod, "health", return_value={"workers": {"initializing": 1}})
        health.start()
        self.addCleanup(health.stop)

    def test_only_admin_can_start_and_state_follows_runpod(self):
        self.setUpHealth()
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.get(self.URL).json()["state"], "off")
        self.assertEqual(self.client.post(self.URL).status_code, 403)
        self.client.force_authenticate(self.customer)
        self.assertEqual(self.client.get(self.URL).status_code, 403)

        self.client.force_authenticate(self.admin)
        with patch.object(runpod, "warm", return_value="warm-1") as warm, \
                patch.object(runpod, "status", return_value={"status": "IN_QUEUE"}):
            self.assertEqual(self.client.post(self.URL).json()["state"], "starting")
            self.assertEqual(self.client.post(self.URL).json()["state"], "starting")
        self.assertEqual(warm.call_count, 1)    # ikki marta bosish ikkinchi ish ochmaydi

        done = {"status": "COMPLETED", "output": {"ok": True, "ready_at": time.time()}}
        with patch.object(runpod, "status", return_value=done):
            data = self.client.get(self.URL).json()
        self.assertEqual(data["state"], "ready")
        self.assertGreater(data["seconds_left"], 500)

    def test_old_warmup_is_off_and_failure_is_shown(self):
        self.setUpHealth()
        self.client.force_authenticate(self.admin)
        with patch.object(runpod, "warm", return_value="warm-2"), \
                patch.object(runpod, "status", return_value={"status": "IN_QUEUE"}):
            self.client.post(self.URL)
        stale = {"status": "COMPLETED", "output": {"ready_at": time.time() - 3600}}
        with patch.object(runpod, "status", return_value=stale):
            self.assertEqual(self.client.get(self.URL).json()["state"], "off")
        with patch.object(runpod, "warm", return_value="warm-3"), \
                patch.object(runpod, "status", return_value={"status": "IN_QUEUE"}):
            self.client.post(self.URL)
        with patch.object(runpod, "status", return_value={"status": "FAILED", "error": "boom"}):
            data = self.client.get(self.URL).json()
        self.assertEqual((data["state"], data["error"]), ("off", "boom"))

    def test_no_gpu_is_reported_as_searching(self):
        self.client.force_authenticate(self.admin)
        none = {"workers": {"running": 0, "initializing": 0, "ready": 0, "idle": 0, "throttled": 1}}
        with patch.object(runpod, "warm", return_value="warm-4"), \
                patch.object(runpod, "status", return_value={"status": "IN_QUEUE"}), \
                patch.object(runpod, "health", return_value=none) as health:
            self.client.post(self.URL)
            data = self.client.get(self.URL).json()
            self.assertEqual(data["state"], "searching")
            self.assertIn("waiting_seconds", data)
            health.return_value = {"workers": {"initializing": 1}}
            self.assertEqual(self.client.get(self.URL).json()["state"], "starting")
