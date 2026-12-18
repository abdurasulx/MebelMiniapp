from django.core.management.base import BaseCommand, CommandError

from apps.products import embedding
from apps.products.models import Category, Product
from apps.products.views import ProductSearchByImageView


class Command(BaseCommand):
    help = (
        "Bitta rasm uchun qidiruv tashxisi (faqat vakolatli xodim, serverda): chegarasiz ballar, "
        "har natijaning nega chiqqani/chiqmagani va nazorat mahsulotlarining holati. "
        "Ochiq API'ga hech narsa chiqarilmaydi."
    )

    def add_arguments(self, parser):
        parser.add_argument("image", help="Rasm fayli yo'li")
        parser.add_argument("--lat", type=float)
        parser.add_argument("--lng", type=float)
        parser.add_argument("--viloyat")
        parser.add_argument("--category", help="Kategoriya slug")
        parser.add_argument("--product", action="append", default=[], help="Nazorat mahsuloti UUID (bir necha marta berish mumkin)")
        parser.add_argument("--top", type=int, default=30)

    def handle(self, *args, **o):
        View = ProductSearchByImageView
        view = View()
        try:
            with open(o["image"], "rb") as f:
                vector = embedding.compute_embedding(f)
        except OSError as e:
            raise CommandError(f"Rasmni ochib bo'lmadi: {e}")
        if vector is None:
            raise CommandError("Rasmdan embedding hisoblab bo'lmadi")

        category_id = None
        if o["category"]:
            category_id = Category.objects.filter(slug=o["category"]).values_list("id", flat=True).first()
        lat, lng, viloyat = o["lat"], o["lng"], o["viloyat"]
        min_pct = View.DEFAULT_MIN_SIMILARITY
        self.stdout.write(
            f"Parametrlar: min={min_pct}% margin={View.RELATIVE_MARGIN} nomzod={View.CANDIDATE_LIMIT} "
            f"natija={View.MAX_RESULTS} model={embedding.MODEL_VERSION} kategoriya={o['category'] or '—'} "
            f"hudud={'lat/lng' if lat is not None else (viloyat or 'yo`q')}"
        )

        # Chegarasiz, nashr filtrisiz — to'g'ri mahsulot qayerda yo'qolishini ko'rish uchun.
        raw = embedding.search_by_vector(vector, category_id=category_id, limit=200, score_threshold=None, published_only=False)
        rank = {pid: (i + 1, score) for i, (pid, score) in enumerate(raw)}
        ids = [pid for pid, _ in raw]
        products = {str(p.id): p for p in Product.objects.filter(id__in=ids).select_related("company", "category")}
        eligible = view._eligible_products(ids, lat, lng, viloyat)
        eligible_scores = [(pid, s) for pid, s in raw if pid in eligible and s * 100 >= min_pct]
        kept = {pid for pid, _ in View.select_hits(eligible_scores)} if eligible_scores else set()

        def reason(pid, score):
            p = products.get(pid)
            if p is None or p.is_deleted:
                return "bazada_yo'q"
            if not p.is_published:
                return "unpublished"
            if pid not in eligible:
                return "out_of_area"
            if score * 100 < min_pct:
                return "below_threshold"
            if pid not in kept:
                return "below_relative_margin"
            return "KO'RSATILADI"

        self.stdout.write(f"\nTop-{o['top']} (chegarasiz):")
        for pid, score in raw[: o["top"]]:
            p = products.get(pid)
            self.stdout.write(
                f"{rank[pid][0]:>3}. {score * 100:5.1f}%  {reason(pid, score):<22} "
                f"{(p.name_uz if p else '—')[:32]:<32} [{p.category.name_uz if p and p.category else '—'}] "
                f"{p.company.name if p else ''}"
            )
        self.stdout.write(f"\nKo'rsatiladi: {len(kept)} ta")

        for pid in o["product"]:
            self.stdout.write(f"\nNazorat: {pid}")
            p = Product.objects.filter(pk=pid).select_related("category", "company").first()
            if p is None:
                self.stdout.write("  bazada yo'q")
                continue
            self.stdout.write(f"  {p.name_uz} | nashr={p.is_published} | o'chirilgan={p.is_deleted} | rasm={'bor' if p.image else 'YO`Q'}")
            point = embedding.get_point(pid, with_vector=True)
            if point is None:
                self.stdout.write("  sabab: missing_vector (Qdrant'da nuqta yo'q) — audit_embeddings --fix")
                continue
            payload = point.payload or {}
            if payload.get("model_version") != embedding.MODEL_VERSION or payload.get("image_fp") != embedding._image_fingerprint(p):
                self.stdout.write("  ogohlantirish: stale_image (vektor eski rasm/modelga tegishli)")
            score = sum(a * b for a, b in zip(vector, point.vector))
            self.stdout.write(f"  to'g'ridan-to'g'ri o'xshashlik: {score * 100:.1f}%")
            if pid in rank:
                self.stdout.write(f"  top-200 ichida o'rni: {rank[pid][0]}; holat: {reason(pid, rank[pid][1])}")
            else:
                self.stdout.write("  sabab: outside_top_k (top-200 ichida ham yo'q)")
