import shutil
import tempfile
from pathlib import Path
from unittest.mock import patch

from botocore.exceptions import ClientError
from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.test import override_settings
from rest_framework.test import APITestCase

from apps.ai3d import storage as ai3d_storage

from . import backends, locations, services
from .models import StorageMigration, StorageTarget

ENDPOINT = "https://" + "a" * 32 + ".r2.cloudflarestorage.com"


class FakeS3:
    """Xotiradagi S3: bucket -> {key: bytes}."""

    def __init__(self):
        self.buckets = {"one": {}, "two": {}}
        self.broken = set()

    def _bucket(self, name):
        if name not in self.buckets:
            raise ClientError({"Error": {"Code": "NoSuchBucket"}}, "x")
        return self.buckets[name]

    def upload_fileobj(self, f, bucket, key, ExtraArgs=None):
        if key in self.broken:
            raise OSError("network")
        self._bucket(bucket)[key] = f.read()

    def download_fileobj(self, bucket, key, f):
        f.write(self._bucket(bucket)[key])

    def head_object(self, Bucket, Key):
        if Key not in self._bucket(Bucket):
            raise ClientError({"Error": {"Code": "404"}}, "head")
        return {"ContentLength": len(self.buckets[Bucket][Key])}

    def delete_object(self, Bucket, Key):
        self._bucket(Bucket).pop(Key, None)

    def list_objects_v2(self, Bucket, ContinuationToken=None):
        return {"Contents": [{"Key": k, "Size": len(v)} for k, v in self._bucket(Bucket).items()]}

    def generate_presigned_url(self, op, Params, ExpiresIn):
        return f"https://signed.example/{Params['Bucket']}/{Params['Key']}"

    def put_bucket_cors(self, **kwargs):
        raise ClientError({"Error": {"Code": "AccessDenied"}}, "cors")


class FilestoreTests(APITestCase):
    def setUp(self):
        self.media, self.private = tempfile.mkdtemp(), tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.media, True)
        self.addCleanup(shutil.rmtree, self.private, True)
        override = override_settings(MEDIA_ROOT=self.media, AI3D_LOCAL_DIR=self.private, R2_BUCKET="")
        override.enable()
        self.addCleanup(override.disable)
        self.fake = FakeS3()
        for target, value in ((backends, "client_for"),):
            p = patch.object(target, value, return_value=self.fake)
            p.start()
            self.addCleanup(p.stop)
        p = patch.object(services, "start_process")
        self.start = p.start()
        self.addCleanup(p.stop)
        locations.reset_cache()
        self.addCleanup(locations.reset_cache)
        self.admin = get_user_model().objects.create_user(email="s@test.uz", password="x", role="platform_admin")
        self.client.force_authenticate(self.admin)

    def post(self, bucket="one", **extra):
        return self.client.post("/api/v1/admin/storage/", {
            "endpoint": ENDPOINT, "bucket": bucket, "access_key": "AKIA", "secret_key": "very-secret", **extra})

    def migrate(self, bucket="one"):
        response = self.post(bucket)
        self.assertEqual(response.status_code, 202, response.content)
        job = StorageMigration.objects.first()
        services.run(job, settle_seconds=0)
        job.refresh_from_db()
        locations.reset_cache()
        return job

    def test_server_files_move_to_cloud_then_to_another_bucket(self):
        default_storage.save("products/a.jpg", ContentFile(b"image"))
        default_storage.save("assets/glb/m.glb", ContentFile(b"model"))
        ai3d_storage.put("ai3d/1/input/front.jpg", b"private", "image/jpeg")

        job = self.migrate("one")
        self.assertEqual((job.status, job.failed, job.total), ("done", 0, 3))
        self.assertEqual(set(self.fake.buckets["one"]),
                         {"products/a.jpg", "assets/glb/m.glb", "ai3d/1/input/front.jpg"})
        self.assertTrue((Path(self.media) / "products/a.jpg").is_file())      # manba o'chirilmaydi

        # yangi yozilganlar bulutga tushadi, o'qish ham o'sha yerdan
        name = default_storage.save("products/b.jpg", ContentFile(b"new"))
        self.assertIn(name, self.fake.buckets["one"])
        with default_storage.open(name) as f:
            self.assertEqual(f.read(), b"new")
        self.assertEqual(ai3d_storage.get("ai3d/1/input/front.jpg"), b"private")

        job = self.migrate("two")
        self.assertEqual((job.status, job.total), ("done", 4))
        self.assertEqual(set(self.fake.buckets["two"]), set(self.fake.buckets["one"]))
        self.assertEqual(StorageTarget.objects.get(is_active=True).bucket, "two")

    def test_failed_copy_keeps_the_old_place(self):
        default_storage.save("products/a.jpg", ContentFile(b"image"))
        self.fake.broken = {"products/a.jpg"}
        job = self.migrate("one")
        self.assertEqual((job.status, job.failed), ("failed", 1))
        self.assertFalse(StorageTarget.objects.filter(is_active=True).exists())

    def test_media_url_redirects_and_hides_ai_photos(self):
        default_storage.save("products/a.jpg", ContentFile(b"image"))
        self.assertEqual(self.client.get("/media/products/a.jpg").status_code, 200)
        self.migrate("one")
        response = self.client.get("/media/products/a.jpg")
        self.assertEqual((response.status_code, response["Location"]),
                         (302, "https://signed.example/one/products/a.jpg"))
        self.assertEqual(self.client.get("/media/ai3d/1/input/front.jpg").status_code, 404)
        self.assertEqual(default_storage.url("products/a.jpg"), "/media/products/a.jpg")

    def test_secret_is_encrypted_and_never_returned(self):
        response = self.post()
        self.assertNotIn("very-secret", response.content.decode())
        self.assertIn("CORS", response.json()["warnings"][0])
        target = StorageTarget.objects.get()
        self.assertNotIn("very-secret", target.secret_encrypted)
        self.assertEqual(target.secret(), "very-secret")
        self.assertEqual(self.client.get("/api/v1/admin/storage/").json()["migration"]["status"], "pending")

    def test_only_platform_admin_and_bad_bucket(self):
        self.assertEqual(self.post("nope").status_code, 400)
        self.assertEqual(self.start.call_count, 0)
        self.client.force_authenticate(
            get_user_model().objects.create_user(email="o@test.uz", password="x", role="company_owner"))
        self.assertEqual(self.client.get("/api/v1/admin/storage/").status_code, 403)
        self.assertEqual(self.post().status_code, 403)
