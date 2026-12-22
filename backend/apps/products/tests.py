import io
import shutil
import tempfile

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from PIL import Image
from django.test import SimpleTestCase
from rest_framework.test import APIClient, APITestCase

from apps.cart.models import CartItem
from apps.companies.models import Company
from apps.likes.models import Like
from apps.orders.models import Order, OrderItem

from .imaging import compute_signature, dominant_color_tag, similarity_percent
from .models import Category, Product, Variant

User = get_user_model()


def make_test_image(color, size=(40, 40)):
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, format="PNG")
    buf.seek(0)
    return buf


def make_transparent_image(color, alpha=255):
    """RGBA PNG — 3D-render eksportlarida keng tarqalgan shaffof fon."""
    buf = io.BytesIO()
    Image.new("RGBA", (40, 40), (*color, alpha)).save(buf, format="PNG")
    buf.seek(0)
    return buf


def make_split_image(left_color, right_color, size=(60, 60)):
    """Chapi va o'ngi boshqa rangdagi rasm — dHash (shakl/gradient) signalini
    sinash uchun (bir xil o'rtacha rangda ham chegara joyi farq qiladi)."""
    buf = io.BytesIO()
    img = Image.new("RGB", size, left_color)
    for x in range(size[0] // 2, size[0]):
        for y in range(size[1]):
            img.putpixel((x, y), right_color)
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf


class ImagingTests(APITestCase):
    def test_identical_colors_are_100_percent_similar(self):
        sig_a = compute_signature(make_test_image((200, 30, 30)))
        sig_b = compute_signature(make_test_image((200, 30, 30)))
        self.assertEqual(similarity_percent(sig_a, sig_b), 100.0)

    def test_different_colors_are_less_similar(self):
        sig_a = compute_signature(make_test_image((200, 30, 30)))
        sig_b = compute_signature(make_test_image((10, 10, 200)))
        same = similarity_percent(sig_a, sig_a)
        different = similarity_percent(sig_a, sig_b)
        self.assertLess(different, same)

    def test_same_average_color_but_different_layout_is_less_similar(self):
        """Gistogramma yolg'iz o'zi bo'lganda ikkalasi ham "yashil" deb bir
        xil chiqishi mumkin edi — dHash shakl/chegara farqini ushlab, bularni
        ajratishi kerak."""
        split_a = compute_signature(make_split_image((255, 0, 0), (0, 255, 0)))
        split_b = compute_signature(make_split_image((0, 255, 0), (255, 0, 0)))  # teskari
        solid_green = compute_signature(make_test_image((128, 128, 0)))  # o'rtacha rang bir xil

        self.assertLess(similarity_percent(split_a, split_b), 100.0)
        self.assertLess(similarity_percent(split_a, solid_green), 100.0)

    def test_transparent_background_is_composited_onto_white_not_black(self):
        """Regressiya: mebel rasmlari ko'pincha shaffof fonli (3D-render
        eksporti) PNG bo'ladi. `.convert("RGB")` shaffof qismlarni to'g'ridan
        -to'g'ri qora qilib qo'yar edi — natijada bir xil ko'rinadigan (oq
        fonli) ikkita rasm ham (biri shaffof, biri haqiqiy oq) mutlaqo
        boshqa-boshqa signature olardi va qidiruv noto'g'ri natija berardi."""
        opaque_white_sig = compute_signature(make_test_image((255, 255, 255)))
        transparent_sig = compute_signature(make_transparent_image((255, 255, 255), alpha=0))
        self.assertEqual(similarity_percent(opaque_white_sig, transparent_sig), 100.0)
        # Qora bilan chalkashmasligini alohida ham tasdiqlaymiz.
        opaque_black_sig = compute_signature(make_test_image((0, 0, 0)))
        self.assertLess(similarity_percent(opaque_black_sig, transparent_sig), 100.0)

    def test_dominant_color_tag_ignores_white_background(self):
        img = Image.new("RGB", (40, 40), (255, 255, 255))
        for x in range(10, 30):
            for y in range(10, 30):
                img.putpixel((x, y), (150, 100, 55))  # jigarrang mahsulot
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        buf.seek(0)
        self.assertEqual(dominant_color_tag(buf), "jigarrang")

    def test_neutral_gray_shading_is_not_confused_with_a_hue(self):
        """Regressiya: oq/kulrang mahsulotning soyali qismlari (masalan
        (200,200,200) kabi neytral kulranglar) tasodifan "pushti" kabi
        to'yingan rang etaloniga raqamli jihatdan yaqinroq chiqib, oq
        stulni "pushti" deb noto'g'ri teglardi."""
        self.assertEqual(dominant_color_tag(make_test_image((210, 210, 210))), "kulrang")
        self.assertEqual(dominant_color_tag(make_test_image((240, 240, 240))), "oq")
        self.assertEqual(dominant_color_tag(make_test_image((30, 30, 30))), "qora")

    def test_search_by_image_ranks_closest_first(self):
        owner = User.objects.create_user(email="owner@shop.uz", password="pass12345", role=User.Role.COMPANY_OWNER)
        company = Company.objects.create(owner=owner, name="Shop", slug="shop")
        category = Category.objects.create(name_uz="Stullar", slug="stullar")

        red = Product.objects.create(
            company=company, category=category, name_uz="Qizil stul", is_published=True,
            image=SimpleUploadedFile("red.png", make_test_image((220, 20, 20)).read(), content_type="image/png"),
        )
        blue = Product.objects.create(
            company=company, category=category, name_uz="Ko'k stul", is_published=True,
            image=SimpleUploadedFile("blue.png", make_test_image((20, 20, 220)).read(), content_type="image/png"),
        )
        self.assertIsNotNone(Product.objects.get(pk=red.pk).image_signature)
        self.assertIsNotNone(Product.objects.get(pk=blue.pk).image_signature)

        query = SimpleUploadedFile(
            "query.png", make_test_image((230, 15, 15)).read(), content_type="image/png"
        )
        client = APIClient()
        resp = client.post(
            "/api/v1/products/search-by-image/", {"image": query, "min_similarity": 0}, format="multipart"
        )
        self.assertEqual(resp.status_code, 200, resp.data)
        self.assertGreaterEqual(len(resp.data), 1)
        self.assertEqual(resp.data[0]["id"], str(red.id))


class DistanceVisibilityTests(APITestCase):
    """Firma xizmat radiusi (Company.service_radius_km) bo'yicha mahsulot
    ko'rinishi — qarang apps/products/views.py `_companies_within_radius`."""

    def setUp(self):
        owner = User.objects.create_user(email="d@shop.uz", password="pass12345", role=User.Role.COMPANY_OWNER)
        self.category = Category.objects.create(name_uz="Stullar", slug="d-stullar")
        # Toshkent markazi atrofida, 10km radius bilan xizmat qiladi.
        self.near_company = Company.objects.create(
            owner=owner, name="Yaqin firma", slug="yaqin-firma",
            latitude=41.311081, longitude=69.240562, service_radius_km=10,
        )
        # Samarqandda, faqat 5km radius — Toshkentdagi foydalanuvchiga yetmaydi.
        self.far_company = Company.objects.create(
            owner=owner, name="Uzoq firma", slug="uzoq-firma",
            latitude=39.627001, longitude=66.975006, service_radius_km=5,
        )
        # Lokatsiya sozlanmagan — har doim ko'rinishi kerak.
        self.unset_company = Company.objects.create(owner=owner, name="Sozlanmagan firma", slug="sozlanmagan-firma")

        self.near_product = Product.objects.create(
            company=self.near_company, category=self.category, name_uz="Yaqin stul", is_published=True,
        )
        self.far_product = Product.objects.create(
            company=self.far_company, category=self.category, name_uz="Uzoq stul", is_published=True,
        )
        self.unset_product = Product.objects.create(
            company=self.unset_company, category=self.category, name_uz="Sozlanmagan stul", is_published=True,
        )

    def test_only_companies_within_radius_and_unset_are_visible(self):
        # Toshkent shahridagi foydalanuvchi nuqtasi.
        resp = self.client.get("/api/v1/products/?lat=41.3111&lng=69.2797")
        self.assertEqual(resp.status_code, 200, resp.data)
        ids = {p["id"] for p in resp.data["results"]}
        self.assertIn(str(self.near_product.id), ids)
        self.assertIn(str(self.unset_product.id), ids)
        self.assertNotIn(str(self.far_product.id), ids)

    def test_tashkent_firm_hidden_from_andijan_user_within_100km_radius(self):
        owner = User.objects.create_user(email="t@shop.uz", password="pass12345", role=User.Role.COMPANY_OWNER)
        tashkent = Company.objects.create(
            owner=owner, name="Toshkent firma", slug="toshkent-firma",
            latitude=41.311081, longitude=69.240562, service_radius_km=100,
        )
        product = Product.objects.create(
            company=tashkent, category=self.category, name_uz="Toshkent stuli", is_published=True,
        )
        # Andijon (~270 km) — 100 km radiusdan tashqarida; Toshkent atrofi — ichida.
        andijan = self.client.get("/api/v1/products/?lat=40.7821&lng=72.3442")
        self.assertNotIn(str(product.id), {p["id"] for p in andijan.data["results"]})
        near = self.client.get("/api/v1/products/?lat=41.2995&lng=69.2401")
        self.assertIn(str(product.id), {p["id"] for p in near.data["results"]})

    def test_without_lat_lng_radius_limited_firms_are_hidden(self):
        resp = self.client.get("/api/v1/products/")
        self.assertEqual(resp.status_code, 200, resp.data)
        ids = {p["id"] for p in resp.data["results"]}
        # Radiusi sozlangan firmalar joylashuvsiz ko'rinmaydi; sozlanmagani ochiq.
        self.assertNotIn(str(self.near_product.id), ids)
        self.assertNotIn(str(self.far_product.id), ids)
        self.assertIn(str(self.unset_product.id), ids)

    def test_viloyat_mode_company_serves_whole_region(self):
        owner = User.objects.create_user(email="v@shop.uz", password="pass12345", role=User.Role.COMPANY_OWNER)
        company = Company.objects.create(
            owner=owner, name="Andijon firma", slug="andijon-firma", viloyat="andijon",
            latitude=40.7821, longitude=72.3442, service_radius_km=3, service_mode="viloyat",
        )
        product = Product.objects.create(
            company=company, category=self.category, name_uz="Andijon stuli", is_published=True,
        )
        # Radius 3 km, lekin viloyat rejimi: Andijon viloyatidagi (~40 km) foydalanuvchiga ko'rinadi.
        in_region = self.client.get("/api/v1/products/?lat=40.9&lng=72.6")
        self.assertIn(str(product.id), {p["id"] for p in in_region.data["results"]})
        # Toshkentdagi foydalanuvchiga ko'rinmaydi.
        other = self.client.get("/api/v1/products/?lat=41.3111&lng=69.2797")
        self.assertNotIn(str(product.id), {p["id"] for p in other.data["results"]})
        # Joylashuvsiz, viloyat tanlangan: ko'rinadi (radius cheklovi qo'llanmaydi).
        by_region = self.client.get("/api/v1/products/?viloyat=andijon")
        self.assertIn(str(product.id), {p["id"] for p in by_region.data["results"]})
        # Boshqa viloyat tanlansa — ko'rinmaydi.
        wrong = self.client.get("/api/v1/products/?viloyat=buxoro")
        self.assertNotIn(str(product.id), {p["id"] for p in wrong.data["results"]})
        # Radius rejimidagi firma viloyat tanlanganda ham cheklangan (aniq nuqta noma'lum).
        self.assertNotIn(str(self.near_product.id), {p["id"] for p in by_region.data["results"]})

    def test_viloyat_mode_multiple_regions(self):
        owner = User.objects.create_user(email="m@shop.uz", password="pass12345", role=User.Role.COMPANY_OWNER)
        company = Company.objects.create(
            owner=owner, name="Ko'p viloyat", slug="kop-viloyat", viloyat="andijon",
            service_mode="viloyat", service_viloyatlar=["namangan", "fargona"],
        )
        product = Product.objects.create(
            company=company, category=self.category, name_uz="Ko'p stuli", is_published=True,
        )
        for region, expected in (("andijon", True), ("namangan", True), ("fargona", True), ("buxoro", False)):
            resp = self.client.get(f"/api/v1/products/?viloyat={region}")
            ids = {p["id"] for p in resp.data["results"]}
            self.assertEqual(str(product.id) in ids, expected, region)
        # GPS: Namangan shahri (41.0, 71.67) — eng yaqin viloyat markazi namangan.
        gps = self.client.get("/api/v1/products/?lat=41.0&lng=71.67")
        self.assertIn(str(product.id), {p["id"] for p in gps.data["results"]})

    def test_viloyat_mode_not_applied_outside_uzbekistan(self):
        owner = User.objects.create_user(email="o@shop.uz", password="pass12345", role=User.Role.COMPANY_OWNER)
        company = Company.objects.create(
            owner=owner, name="Viloyat firma", slug="viloyat-firma", viloyat="toshkent_shahri",
            service_mode="viloyat",
        )
        product = Product.objects.create(
            company=company, category=self.category, name_uz="Viloyat stuli", is_published=True,
        )
        # Moskva — chet el: viloyat rejimidagi firma ko'rinmaydi, faqat radiusdagilar.
        resp = self.client.get("/api/v1/products/?lat=55.75&lng=37.62")
        ids = {p["id"] for p in resp.data["results"]}
        self.assertNotIn(str(product.id), ids)
        # Toshkentda esa ko'rinadi.
        resp = self.client.get("/api/v1/products/?lat=41.3111&lng=69.2797")
        self.assertIn(str(product.id), {p["id"] for p in resp.data["results"]})

    def test_invalid_coordinates_are_treated_as_missing(self):
        resp = self.client.get("/api/v1/products/?lat=abc&lng=999")
        ids = {p["id"] for p in resp.data["results"]}
        self.assertNotIn(str(self.near_product.id), ids)
        self.assertIn(str(self.unset_product.id), ids)

    def test_company_staff_still_sees_own_radius_limited_products(self):
        self.client.force_authenticate(self.near_company.owner)
        resp = self.client.get("/api/v1/products/")
        ids = {p["id"] for p in resp.data["results"]}
        self.assertIn(str(self.near_product.id), ids)

    def test_product_detail_is_not_location_gated(self):
        resp = self.client.get(f"/api/v1/products/{self.far_product.id}/")
        self.assertEqual(resp.status_code, 200, resp.data)


class CompanyServiceAreaPrivacyTests(APITestCase):
    """Firma joylashuvi/radiusi ommaviy API'da ko'rinmaydi."""

    def setUp(self):
        self.owner = User.objects.create_user(email="o@shop.uz", password="pass12345", role=User.Role.COMPANY_OWNER)
        self.other = User.objects.create_user(email="x@shop.uz", password="pass12345", role=User.Role.CUSTOMER)
        self.company = Company.objects.create(
            owner=self.owner, name="Maxfiy firma", slug="maxfiy-firma",
            latitude=41.311081, longitude=69.240562, service_radius_km=100,
        )

    def _company(self, resp):
        return next(c for c in resp.data["results"] if c["slug"] == "maxfiy-firma")

    def test_anonymous_and_other_users_do_not_see_service_area(self):
        for user in (None, self.other):
            self.client.force_authenticate(user)
            data = self._company(self.client.get("/api/v1/companies/"))
            for field in ("latitude", "longitude", "service_radius_km"):
                self.assertNotIn(field, data)

    def test_owner_sees_service_area(self):
        self.client.force_authenticate(self.owner)
        data = self._company(self.client.get("/api/v1/companies/"))
        self.assertEqual(data["service_radius_km"], 100)
        self.assertIn("latitude", data)


class RankingTests(APITestCase):
    """Qidiruv — sotuv/savat faolligi bo'yicha; Asosiy sahifa — foydalanuvchi
    qiziqishi (like/buyurtma/savat tarixi) bo'yicha tartiblanishi."""

    def setUp(self):
        owner = User.objects.create_user(email="r@shop.uz", password="pass12345", role=User.Role.COMPANY_OWNER)
        self.customer = User.objects.create_user(email="rc@shop.uz", password="pass12345", role=User.Role.CUSTOMER)
        self.company = Company.objects.create(owner=owner, name="Rank Shop", slug="rank-shop")
        self.cat_a = Category.objects.create(name_uz="A toifa", slug="rank-a")
        self.cat_b = Category.objects.create(name_uz="B toifa", slug="rank-b")

        self.popular = Product.objects.create(
            company=self.company, category=self.cat_a, name_uz="Ommabop stul", is_published=True,
        )
        self.unpopular = Product.objects.create(
            company=self.company, category=self.cat_a, name_uz="Kam sotilgan stul", is_published=True,
        )
        variant = Variant.objects.create(product=self.popular, name="Standart", base_price=100000)

        order = Order.objects.create(company=self.company, customer=self.customer, phone="+998900000000", address="Toshkent")
        OrderItem.objects.create(
            order=order, product=self.popular, variant=variant, product_name="Ommabop stul", variant_name="Standart",
            width=1, height=1, depth=1, quantity=5, unit_m3_price=100000, subtotal=500000,
        )

    def test_search_orders_by_sales_count_first(self):
        resp = self.client.get("/api/v1/products/?search=stul")
        self.assertEqual(resp.status_code, 200, resp.data)
        ids = [p["id"] for p in resp.data["results"]]
        self.assertEqual(ids[0], str(self.popular.id))

    def test_home_feed_favors_liked_category(self):
        # Alohida (buyurtma tarixi bo'lmagan) foydalanuvchi — faqat "like"
        # signali sof holda tekshiriladi, setUp'dagi self.customer'ning
        # buyurtma tarixi (cat_a) natijaga aralashmasligi uchun.
        fan = User.objects.create_user(email="fan@shop.uz", password="pass12345", role=User.Role.CUSTOMER)
        favorite_cat_product = Product.objects.create(
            company=self.company, category=self.cat_b, name_uz="B toifadan mahsulot", is_published=True,
        )
        other_cat_product = Product.objects.create(
            company=self.company, category=self.cat_a, name_uz="A toifadan yana biri", is_published=True,
        )
        Like.objects.create(user=fan, product=favorite_cat_product)

        self.client.force_authenticate(fan)
        resp = self.client.get("/api/v1/products/")
        self.assertEqual(resp.status_code, 200, resp.data)
        ids = [p["id"] for p in resp.data["results"]]
        self.assertEqual(ids[0], str(favorite_cat_product.id))
        self.assertIn(str(other_cat_product.id), ids)


class PublishNeedsVariantTests(APITestCase):
    def setUp(self):
        owner = get_user_model().objects.create_user(email="pub@test.uz", password="x", role="company_owner")
        company = Company.objects.create(owner=owner, name="Pub", slug="pub")
        self.category = Category.objects.create(name_uz="Kreslo")
        self.product = Product.objects.create(company=company, category=self.category, name_uz="K")
        self.url = f"/api/v1/products/{self.product.id}/"
        self.client.force_authenticate(owner)

    def test_needs_a_variant_and_unpublishes_with_the_last_one(self):
        self.assertEqual(self.client.patch(self.url, {"is_published": True}).status_code, 400)
        variant = Variant.objects.create(product=self.product, name="v", base_price=1)
        self.assertEqual(self.client.patch(self.url, {"is_published": True}).status_code, 200)
        self.assertEqual(self.client.delete(f"{self.url}variants/{variant.id}/").status_code, 204)
        self.product.refresh_from_db()
        self.assertFalse(self.product.is_published)

    def test_cannot_be_created_already_published(self):
        data = {"name_uz": "Yangi", "category": str(self.category.id), "is_published": True}
        self.assertEqual(self.client.post("/api/v1/products/", data).status_code, 400)


class PrimaryVariantTests(APITestCase):
    def setUp(self):
        self.media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.media, True)
        override = override_settings(MEDIA_ROOT=self.media)
        override.enable()
        self.addCleanup(override.disable)
        owner = get_user_model().objects.create_user(email="pv@test.uz", password="x", role="company_owner")
        company = Company.objects.create(owner=owner, name="PV", slug="pv")
        self.product = Product.objects.create(company=company, name_uz="K",
                                              category=Category.objects.create(name_uz="PVK"))
        self.first = Variant.objects.create(product=self.product, name="oq", base_price=1)
        self.second = Variant.objects.create(product=self.product, name="qora", base_price=2)
        self.client.force_authenticate(owner)
        self.url = f"/api/v1/products/{self.product.id}/"

    def shoot(self, variant, color):
        buf = io.BytesIO()
        Image.new("RGB", (600, 600), color).save(buf, "PNG")
        upload = SimpleUploadedFile("s.png", buf.getvalue(), content_type="image/png")
        response = self.client.post(self.url + "render-image/",
                                    {"image": upload, "shot": "hero", "variant": str(variant.id)}, format="multipart")
        self.assertEqual(response.status_code, 200, response.content)

    def main_colour(self):
        self.product.refresh_from_db()
        with self.product.image.open("rb") as f:
            r, g, b = Image.open(f).convert("RGB").resize((1, 1)).getpixel((0, 0))
        return "red" if r > b else "blue"

    def test_primary_variant_leads_and_gives_the_main_image(self):
        self.shoot(self.first, "red")
        self.shoot(self.second, "blue")
        self.assertEqual(self.main_colour(), "red")
        response = self.client.post(f"{self.url}variants/{self.second.id}/set-primary/")
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual([v["name"] for v in self.client.get(self.url).json()["variants"]], ["qora", "oq"])
        self.assertEqual(self.main_colour(), "blue")

    def test_removing_variants_removes_their_pictures(self):
        self.shoot(self.first, "red")
        self.shoot(self.second, "blue")
        self.client.delete(f"{self.url}variants/{self.first.id}/")
        self.assertEqual(self.main_colour(), "blue")
        self.assertEqual(self.product.renders.filter(is_deleted=False).count(), 1)
        self.client.delete(f"{self.url}variants/{self.second.id}/")
        data = self.client.get(self.url).json()
        self.assertEqual((data["image_url"], data["renders"]), (None, []))
        self.assertEqual(self.product.renders.filter(is_deleted=False).count(), 0)

    def test_sellers_own_picture_is_kept(self):
        buf = io.BytesIO()
        Image.new("RGB", (64, 64), "green").save(buf, "PNG")
        self.product.image.save("own.png", SimpleUploadedFile("own.png", buf.getvalue()))
        self.client.delete(f"{self.url}variants/{self.first.id}/")
        self.client.delete(f"{self.url}variants/{self.second.id}/")
        self.product.refresh_from_db()
        self.assertTrue(self.product.image)

    def test_oldest_variant_is_main_until_owner_chooses(self):
        names = [v["name"] for v in self.client.get(self.url).json()["variants"]]
        self.assertEqual(names, ["oq", "qora"])          # yangi qo'shilgan variant asosiy bo'lib qolmaydi
        self.assertEqual(self.product.primary_variant().name, "oq")


class ImageSearchSelectionTests(SimpleTestCase):
    """Rasm bilan qidiruv: Qdrant/CLIP'siz, tanlash qoidalari (ko'proq variant, lekin begona emas)."""

    def setUp(self):
        from .views import ProductSearchByImageView

        self.view = ProductSearchByImageView

    def test_keeps_results_within_wider_margin(self):
        hits = [("a", 0.92), ("b", 0.88), ("c", 0.82), ("d", 0.79), ("e", 0.70)]
        kept = [pid for pid, _ in self.view.select_hits(hits)]
        self.assertEqual(kept, ["a", "b", "c"])  # 92-12=80 chegarasi: 0.79 va 0.70 tashlanadi
        self.assertNotIn("e", kept)

    def test_more_results_than_the_old_8_point_margin(self):
        hits = [("a", 0.92), ("b", 0.88), ("c", 0.84), ("d", 0.81)]
        kept = [pid for pid, _ in self.view.select_hits(hits)]
        old = [pid for pid, s in hits if s * 100 >= 92 - 8]
        self.assertGreater(len(kept), len(old))

    def test_empty_hits(self):
        self.assertEqual(self.view.select_hits([]), [])

    def test_match_level_marks_close_and_similar(self):
        self.assertEqual(self.view.match_level(0.90, 0.92), "close")
        self.assertEqual(self.view.match_level(0.83, 0.92), "similar")


class DimensionBadgeTests(APITestCase):
    """PRO / AI Generated o'lcham belgisi."""

    def setUp(self):
        from apps.assets.models import Model3D
        from apps.companies.models import Company
        from apps.users.models import User

        self.owner = User.objects.create_user(email="d@t.uz", password="x", role=User.Role.COMPANY_OWNER)
        self.other = User.objects.create_user(email="o@t.uz", password="x", role=User.Role.COMPANY_OWNER)
        self.company = Company.objects.create(name="D", owner=self.owner)
        Company.objects.create(name="Other", owner=self.other)
        self.cat = Category.objects.create(name_uz="Stul")
        self.p = Product.objects.create(company=self.company, category=self.cat, name_uz="Stul", is_published=True)
        self.v = Variant.objects.create(product=self.p, name="A", base_price=1000, width=1, height=1, depth=1)
        self.Model3D = Model3D
        self.url = f"/api/v1/products/{self.p.id}/variants/{self.v.id}/confirm-dimensions/"

    def badge(self):
        return self.client.get(f"/api/v1/products/{self.p.id}/").data["variants"][0]["dimension_badge"]

    def test_no_source_no_badge(self):
        self.assertIsNone(self.badge())

    def test_ai_source_gives_ai_badge_without_percent(self):
        self.p.model_source = "ai"
        self.p.save()
        d = self.client.get(f"/api/v1/products/{self.p.id}/").data
        self.assertEqual(d["dimension_badge"], "ai_generated")
        self.assertIsNone(d["accuracy_percent"])  # sinov tasdiqlanmaguncha foiz yo'q

    def test_confirm_requires_agree_and_owner(self):
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.post(self.url, {}, format="json").status_code, 400)
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.post(self.url, {"agree": True}, format="json").status_code, 403)
        self.client.force_authenticate(None)
        self.assertIn(self.client.post(self.url, {"agree": True}, format="json").status_code, (401, 403))
        self.assertIsNone(self.badge())

    def test_confirm_gives_pro_and_dimension_change_cancels_it(self):
        self.client.force_authenticate(self.owner)
        r = self.client.post(self.url, {"agree": True}, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(self.badge(), "pro")
        self.v.width = 2
        self.v.save()
        self.assertIsNone(self.badge())  # eski tasdiq yangi o'lchamga o'tmaydi

    def test_pro_overrides_ai_and_model_change_cancels(self):
        self.p.model_source = "ai"
        self.p.save()
        self.client.force_authenticate(self.owner)
        self.client.post(self.url, {"agree": True}, format="json")
        self.assertEqual(self.badge(), "pro")
        self.Model3D.objects.create(product=self.p, glb_file="assets/glb/new.glb")  # model almashdi
        self.assertEqual(self.badge(), "ai_generated")

    def test_revoke(self):
        self.client.force_authenticate(self.owner)
        self.client.post(self.url, {"agree": True}, format="json")
        self.assertEqual(self.client.delete(self.url).status_code, 200)
        self.assertIsNone(self.badge())

    def test_product_badge_pro_only_if_all_variants_pro(self):
        v2 = Variant.objects.create(product=self.p, name="B", base_price=1000, width=1, height=1, depth=1)
        self.client.force_authenticate(self.owner)
        self.client.post(self.url, {"agree": True}, format="json")
        self.assertIsNone(self.client.get(f"/api/v1/products/{self.p.id}/").data["dimension_badge"])
        self.client.post(f"/api/v1/products/{self.p.id}/variants/{v2.id}/confirm-dimensions/", {"agree": True}, format="json")
        self.assertEqual(self.client.get(f"/api/v1/products/{self.p.id}/").data["dimension_badge"], "pro")
