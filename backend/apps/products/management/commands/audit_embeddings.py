from django.core.management.base import BaseCommand

from apps.products import embedding
from apps.products.models import Product


class Command(BaseCommand):
    help = (
        "Rasm qidiruvi indeksini (Qdrant) MySQL bilan UUID bo'yicha solishtiradi: yetishmayotgan, "
        "eskirgan, begona (bazada yo'q) va payload'i noto'g'ri nuqtalarni topadi. "
        "Standart rejim hech narsani o'zgartirmaydi; --fix bilan tuzatadi."
    )

    def add_arguments(self, parser):
        parser.add_argument("--fix", action="store_true", help="Topilgan nomuvofiqliklarni tuzatish")
        parser.add_argument("--samples", type=int, default=15, help="Har guruhdan nechta namuna ko'rsatish")

    def handle(self, *args, **opts):
        products = {
            str(p.id): p
            for p in Product.objects.filter(is_deleted=False).exclude(image="").exclude(image__isnull=True)
        }
        indexed = dict(embedding.iter_indexed_points())

        missing = [pid for pid in products if pid not in indexed]
        orphan = [pid for pid in indexed if pid not in products]
        stale, wrong_payload = [], []
        for pid, payload in indexed.items():
            p = products.get(pid)
            if p is None:
                continue
            if payload.get("model_version") != embedding.MODEL_VERSION or payload.get("image_fp") != embedding._image_fingerprint(p):
                stale.append(pid)
            elif (
                payload.get("is_published") != bool(p.is_published)
                or payload.get("category_id") != (str(p.category_id) if p.category_id else None)
            ):
                wrong_payload.append(pid)

        published = [pid for pid, p in products.items() if p.is_published]
        self.stdout.write(f"MySQL: rasmli mahsulot {len(products)} (nashr etilgan {len(published)})")
        self.stdout.write(f"Qdrant: nuqta {len(indexed)}")
        for label, ids in (
            ("Yetishmayotgan (indeksda yo'q)", missing),
            ("Eskirgan (rasm yoki model versiyasi o'zgargan)", stale),
            ("Payload noto'g'ri (nashr/kategoriya)", wrong_payload),
            ("Begona (bazada yo'q yoki o'chirilgan)", orphan),
        ):
            self.stdout.write(f"{label}: {len(ids)}")
            for pid in ids[: opts["samples"]]:
                name = products[pid].name_uz if pid in products else "—"
                self.stdout.write(f"    {pid}  {name}")
        pub_missing = [pid for pid in missing if pid in published]
        self.stdout.write(f"Shundan nashr etilgan va indeksda YO'Q (qidiruvda chiqmaydi): {len(pub_missing)}")

        if not opts["fix"]:
            self.stdout.write("Hech narsa o'zgartirilmadi (tuzatish uchun --fix).")
            return
        done = {"embedded": 0, "payload": 0, "error": 0}
        for pid in missing + stale:
            result = embedding.upsert_product_embedding(products[pid], force=True)
            done[result if result in done else "error"] += 1
        for pid in wrong_payload:
            result = embedding.upsert_product_embedding(products[pid])
            done[result if result in done else "error"] += 1
        for pid in orphan:
            embedding.delete_product_embedding(pid)
        self.stdout.write(self.style.SUCCESS(
            f"Tuzatildi: vektor {done['embedded']}, payload {done['payload']}, o'chirildi {len(orphan)}, xato {done['error']}"
        ))
