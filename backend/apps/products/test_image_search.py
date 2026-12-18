"""Rasm bilan qidiruv: CLIP'siz (soxta vektorlar), Qdrant xotirada. Tanlash qoidalari,
hudud, indeks audit/tuzatish va EXIF yo'nalishi sinaladi."""
import io
import math
import shutil
import tempfile
from io import StringIO
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import override_settings
from PIL import Image
from qdrant_client.models import PointStruct
from rest_framework.test import APIClient, APITestCase

from apps.companies.models import Company

from . import embedding
from .models import Category, Product

User = get_user_model()
DIM = embedding.EMBEDDING_DIM


def vec_with_score(score, k):
    """Birlik vektor: so'rov (e0) bilan cosine = score, qolgani k-o'qda (mahsulotlar o'zaro ortogonal)."""
    v = [0.0] * DIM
    v[0] = score
    v[k] = math.sqrt(max(0.0, 1 - score * score))
    return v


QUERY = [1.0] + [0.0] * (DIM - 1)


def png_bytes(size=(40, 40), color=(120, 80, 40)):
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, "PNG")
    return buf.getvalue()


def upload(name="q.png", data=None):
    return SimpleUploadedFile(name, data or png_bytes(), content_type="image/png")


class QdrantMixin:
    def reset_qdrant(self):
        client = embedding.get_qdrant_client()
        try:
            client.delete_collection(embedding.COLLECTION_NAME)
        except Exception:
            pass
        embedding._collection_ready = False
        embedding._ensure_collection()

    def put(self, product, score, k, published=None):
        embedding.get_qdrant_client().upsert(
            collection_name=embedding.COLLECTION_NAME,
            points=[PointStruct(
                id=str(product.id), vector=vec_with_score(score, k),
                payload={
                    "category_id": str(product.category_id) if product.category_id else None,
                    "is_published": product.is_published if published is None else published,
                    "image_fp": embedding._image_fingerprint(product) if product.image else "x",
                    "model_version": embedding.MODEL_VERSION,
                },
            )],
        )


class ImageSearchRulesTests(QdrantMixin, APITestCase):
    def setUp(self):
        self.reset_qdrant()
        self.cat = Category.objects.create(name_uz="Stullar", slug="stullar-s")
        owner = User.objects.create_user(email="o@s.uz", password="x12345678", role=User.Role.COMPANY_OWNER)
        # Andijonda, 10 km radius bilan cheklangan firma
        self.far = Company.objects.create(
            owner=owner, name="Andijon", slug="andijon-f", viloyat="andijon",
            latitude="40.782100", longitude="72.344200", service_radius_km=10, service_mode="radius",
        )
        owner2 = User.objects.create_user(email="o2@s.uz", password="x12345678", role=User.Role.COMPANY_OWNER)
        self.open = Company.objects.create(owner=owner2, name="Hamma joyga", slug="open-f")
        self.client = APIClient()
        self.patch = mock.patch.object(embedding, "compute_embedding", return_value=QUERY)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def product(self, name, company, published=True):
        return Product.objects.create(company=company, category=self.cat, name_uz=name, is_published=published)

    def search(self, **extra):
        return self.client.post("/api/v1/products/search-by-image/", {"image": upload(), **extra}, format="multipart")

    def test_relative_margin_uses_best_eligible_product_not_best_overall(self):
        out_of_area = self.product("Boshqa hudud 94", self.far)
        near1 = self.product("Mahalliy 81", self.open)
        near2 = self.product("Mahalliy 78", self.open)
        self.put(out_of_area, 0.94, 1); self.put(near1, 0.81, 2); self.put(near2, 0.78, 3)
        resp = self.search(lat=41.3111, lng=69.2797)  # Toshkent: Andijon firmasi (10 km) hududidan tashqari
        self.assertEqual(resp.status_code, 200, resp.data)
        self.assertEqual([r["name_uz"] for r in resp.data], ["Mahalliy 81", "Mahalliy 78"])
        self.assertEqual({r["match_level"] for r in resp.data}, {"close"})  # eng yaxshi ko'rsatiladigan = 81

    def test_unpublished_products_are_not_returned_and_do_not_take_slots(self):
        hidden = self.product("Yashirin", self.open, published=False)
        shown = self.product("Ko'rinadi", self.open)
        self.put(hidden, 0.97, 1, published=False); self.put(shown, 0.80, 2)
        resp = self.search()
        self.assertEqual([r["name_uz"] for r in resp.data], ["Ko'rinadi"])
        self.assertEqual(embedding.search_by_vector(QUERY, limit=10), [(str(shown.id), mock.ANY)])

    def test_radius_company_hidden_without_location_shown_inside_radius(self):
        p = self.product("Andijon stuli", self.far)
        self.put(p, 0.9, 1)
        self.assertEqual(self.search().data, [])
        self.assertEqual(len(self.search(lat=40.80, lng=72.35).data), 1)

    def test_viloyat_param_is_honoured_without_gps(self):
        viloyat_co = Company.objects.create(
            owner=User.objects.create_user(email="o3@s.uz", password="x12345678", role=User.Role.COMPANY_OWNER),
            name="Namangan", slug="nam-f", viloyat="namangan",
        )
        p = self.product("Namangan stuli", viloyat_co)
        self.put(p, 0.9, 1)
        self.assertEqual(len(self.search(viloyat="namangan").data), 1)
        self.assertEqual(self.search(viloyat="andijon").data, [])

    def test_bad_parameters_are_rejected_not_silently_ignored(self):
        self.assertEqual(self.search(min_similarity="abc").status_code, 400)
        self.assertEqual(self.search(min_similarity="150").status_code, 400)
        self.assertEqual(self.search(lat="40.5").status_code, 400)  # lng yo'q
        self.assertEqual(self.search(lat="999", lng="10").status_code, 400)

    def test_oversized_or_non_image_upload_rejected(self):
        resp = self.client.post(
            "/api/v1/products/search-by-image/",
            {"image": SimpleUploadedFile("x.txt", b"not an image", content_type="text/plain")}, format="multipart",
        )
        self.assertEqual(resp.status_code, 400)
        big = SimpleUploadedFile("big.png", b"0" * (11 * 1024 * 1024), content_type="image/png")
        self.assertEqual(self.client.post("/api/v1/products/search-by-image/", {"image": big}, format="multipart").status_code, 400)


class PrepareImageTests(APITestCase):
    def test_exif_orientation_is_applied(self):
        img = Image.new("RGB", (40, 20), (200, 100, 50))
        exif = img.getexif()
        exif[0x0112] = 6  # 90 gradus soat strelkasi bo'yicha burilgan saqlangan
        buf = io.BytesIO()
        img.save(buf, "JPEG", exif=exif)
        buf.seek(0)
        out = embedding.prepare_image(buf)
        self.assertEqual(out.size, (20, 40))  # yotgan rasm tik holatga keltirildi

    def test_unreadable_file_returns_none(self):
        self.assertIsNone(embedding.prepare_image(io.BytesIO(b"garbage")))


class IndexingTests(QdrantMixin, APITestCase):
    def setUp(self):
        self.reset_qdrant()
        self.media = tempfile.mkdtemp()
        override = override_settings(MEDIA_ROOT=self.media)
        override.enable()
        self.addCleanup(override.disable)
        self.addCleanup(shutil.rmtree, self.media, True)
        self.cat = Category.objects.create(name_uz="Stullar", slug="stullar-i")
        owner = User.objects.create_user(email="o@i.uz", password="x12345678", role=User.Role.COMPANY_OWNER)
        self.company = Company.objects.create(owner=owner, name="Shop", slug="shop-i")
        self.compute = mock.patch.object(embedding, "compute_embedding", return_value=vec_with_score(0.5, 1))
        self.mock = self.compute.start()
        self.addCleanup(self.compute.stop)

    def make(self, name="Stul", color=(10, 20, 30)):
        return Product.objects.create(
            company=self.company, category=self.cat, name_uz=name, is_published=True,
            image=upload(f"{name}.png", png_bytes(color=color)),
        )

    def test_unchanged_image_is_not_recomputed_but_payload_is_updated(self):
        p = self.make()
        self.assertEqual(self.mock.call_count, 1)
        p.is_published = False
        p.save()
        self.assertEqual(self.mock.call_count, 1)  # faqat nashr holati o'zgardi
        self.assertFalse(embedding.get_point(p.id).payload["is_published"])
        p.name_uz = "Boshqa nom"
        p.save()
        self.assertEqual(self.mock.call_count, 1)

    def test_changed_image_is_recomputed(self):
        p = self.make()
        p.image = upload("yangi.png", png_bytes(color=(250, 10, 10)))
        p.save()
        self.assertEqual(self.mock.call_count, 2)

    def test_audit_reports_and_fixes_missing_stale_and_orphan(self):
        a, b = self.make("A", (10, 20, 30)), self.make("B", (200, 20, 30))
        embedding.delete_product_embedding(a.id)  # yetishmayotgan
        import uuid

        embedding.get_qdrant_client().upsert(
            collection_name=embedding.COLLECTION_NAME,
            points=[PointStruct(id=str(uuid.uuid4()), vector=vec_with_score(0.5, 3), payload={"is_published": True})],
        )  # bazada umuman yo'q nuqta (begona)
        client = embedding.get_qdrant_client()
        client.set_payload(embedding.COLLECTION_NAME, payload={"model_version": "eski"}, points=[str(b.id)])  # eskirgan

        out = StringIO()
        call_command("audit_embeddings", stdout=out)
        text = out.getvalue()
        self.assertIn("Yetishmayotgan (indeksda yo'q): 1", text)
        self.assertIn("Eskirgan (rasm yoki model versiyasi o'zgargan): 1", text)
        self.assertIn("Begona (bazada yo'q yoki o'chirilgan): 1", text)
        self.assertIn("Hech narsa o'zgartirilmadi", text)
        self.assertIsNone(embedding.get_point(a.id))  # dry-run tegmadi

        call_command("audit_embeddings", "--fix", stdout=StringIO())
        out = StringIO()
        call_command("audit_embeddings", stdout=out)
        text = out.getvalue()
        self.assertIn("Yetishmayotgan (indeksda yo'q): 0", text)
        self.assertIn("Eskirgan (rasm yoki model versiyasi o'zgargan): 0", text)
        self.assertIn("Begona (bazada yo'q yoki o'chirilgan): 0", text)
