"""CLIP (OpenCLIP) + Qdrant orqali vizual qidiruv — techdocs'da tavsiya
etilgan V1 bosqichi: rasm -> embedding -> vektor bazasida qidiruv.

Model lokal diskka bir marta yuklab olinadi va process xotirasida keshlanadi
(yuklash ~80s, keyingi chaqiruvlar tez). Qdrant "embedded" rejimda —
alohida server kerak emas, ma'lumotlar `qdrant_data/` papkasida saqlanadi.

Katalog rasmlari mahsulot saqlanganda (`Product.save()`) avtomatik
indekslanadi — qidiruv vaqtida faqat foydalanuvchi yuborgan bitta rasm
embedding qilinadi (ko'p sonli mahsulot rasmini har safar qayta hisoblash
sekin bo'lardi)."""

import logging
from pathlib import Path

from django.conf import settings

logger = logging.getLogger(__name__)

EMBEDDING_DIM = 512
COLLECTION_NAME = "product_images"
_MODEL_NAME = "ViT-B-32-quickgelu"
_PRETRAINED = "openai"
# Rasmni tayyorlash yoki model o'zgarganda shuni oshiring: eski nuqtalar
# audit'da "stale" bo'lib ko'rinadi va qayta hisoblanadi.
MODEL_VERSION = "openclip-vitb32-quickgelu-openai-prep2"
# Dekodlash bombasidan himoya (ochiq endpoint): shundan katta rasm rad etiladi.
MAX_IMAGE_PIXELS = 50_000_000

_model = None
_preprocess = None
_qdrant = None
_collection_ready = False


def _load_model():
    global _model, _preprocess
    if _model is None:
        import open_clip

        model, _, preprocess = open_clip.create_model_and_transforms(
            _MODEL_NAME, pretrained=_PRETRAINED
        )
        model.eval()
        try:
            import os

            import torch

            torch.set_num_threads(max(1, os.cpu_count() or 1))
        except Exception:
            pass
        _model = model
        _preprocess = preprocess
    return _model, _preprocess


def preload_model():
    """Server ishga tushganda (qarang ProductsConfig.ready()) chaqiriladi —
    ~80s'lik yuklashni birinchi haqiqiy foydalanuvchi so'rovidan OLDIN
    bajarib qo'yadi. Xatolik (masalan internet yo'q, model fayli hali
    yuklab olinmagan) serverni yiqitmasligi kerak — shunchaki keyingi
    haqiqiy so'rovda (`compute_embedding` -> `_load_model()`) qayta
    urinilaveradi."""
    try:
        _load_model()
        logger.info("CLIP modeli oldindan yuklandi")
    except Exception:
        logger.exception("CLIP modelini oldindan yuklab bo'lmadi — birinchi so'rovda qayta urinib ko'riladi")


def prepare_image(image_file):
    """Fayl-omonlik obyektidan CLIP'ga tayyor PIL rasm (RGB, <=512px, EXIF
    yo'nalishi qo'llangan). Ochib bo'lmasa `None`."""
    try:
        from PIL import Image, ImageOps

        if hasattr(image_file, "open"):
            image_file.open("rb")
        image_file.seek(0)
        img = Image.open(image_file)
        if img.width * img.height > MAX_IMAGE_PIXELS:
            raise ValueError("Rasm juda katta (piksellar soni)")
        # Telefon rasmlari katta (4000+ px): JPEG'ni dekodlashdayoq kichik
        # o'lchamda ochamiz (draft) va CLIP baribir 224px ishlatadi —
        # shuning uchun 512px'dan kattasini kichraytiramiz.
        img.draft("RGB", (512, 512))
        # EXIF yo'nalishi: telefon rasmlari ko'pincha yon tomonga yotgan holda
        # saqlanadi (yo'nalish EXIF'da). Buni qo'llamasak, CLIP stulni 90 gradus
        # burilgan holda ko'radi va natija yomonlashadi.
        img = ImageOps.exif_transpose(img)
        img = img.convert("RGB")
        img.thumbnail((512, 512))
        return img
    except Exception:
        logger.exception("Rasmni ochib bo'lmadi (CLIP embedding)")
        return None
    finally:
        try:
            image_file.seek(0)
        except Exception:
            pass


def compute_embedding(image_file):
    """Fayl-omonlik obyektidan (Django `ImageField` yoki oddiy fayl)
    normallashtirilgan 512-o'lchamli CLIP embedding hisoblaydi. Rasmni
    o'qib bo'lmasa `None` qaytaradi."""
    img = prepare_image(image_file)
    if img is None:
        return None

    import torch

    model, preprocess = _load_model()
    tensor = preprocess(img).unsqueeze(0)
    with torch.no_grad():
        features = model.encode_image(tensor)
        features = features / features.norm(dim=-1, keepdim=True)
    return features[0].tolist()


def get_qdrant_client():
    global _qdrant
    if _qdrant is None:
        from qdrant_client import QdrantClient

        if getattr(settings, "TESTING", False):
            # Testlar disk-lokal `qdrant_data/` papkasini haqiqiy dev
            # serverga qarshi poyga qilib qo'ymasligi (fayl locki
            # to'qnashuvi) va har test run'da toza holatdan boshlashi uchun.
            _qdrant = QdrantClient(location=":memory:")
        elif getattr(settings, "QDRANT_URL", ""):
            # Alohida Qdrant server (mikroservis): bir nechta gunicorn worker
            # bir vaqtda ishlay oladi, fayl-lock muammosi yo'q.
            _qdrant = QdrantClient(
                url=settings.QDRANT_URL,
                api_key=getattr(settings, "QDRANT_API_KEY", "") or None,
                timeout=10,
            )
        else:
            path = Path(settings.BASE_DIR) / "qdrant_data"
            _qdrant = QdrantClient(path=str(path))
    return _qdrant


def _ensure_collection():
    global _collection_ready
    if _collection_ready:
        return
    from qdrant_client.models import Distance, VectorParams

    client = get_qdrant_client()
    existing = [c.name for c in client.get_collections().collections]
    if COLLECTION_NAME not in existing:
        client.create_collection(
            collection_name=COLLECTION_NAME,
            vectors_config=VectorParams(size=EMBEDDING_DIM, distance=Distance.COSINE),
        )
    _collection_ready = True


def _image_fingerprint(product):
    """Rasm mazmuniga bog'liq barmoq izi: `Product.save()` hisoblagan
    `image_signature` (rasm piksellaridan) + model versiyasi. Shu o'zgarmasa
    vektorni qayta hisoblash kerak emas (masalan faqat narx o'zgarganda)."""
    import hashlib
    import json

    raw = json.dumps(product.image_signature, sort_keys=True, default=str) + "|" + (product.image.name or "")
    return hashlib.sha1(raw.encode()).hexdigest()


def _payload(product, fingerprint):
    return {
        "category_id": str(product.category_id) if product.category_id else None,
        "company_id": str(product.company_id) if product.company_id else None,
        "is_published": bool(product.is_published),
        "image_fp": fingerprint,
        "model_version": MODEL_VERSION,
    }


def get_point(product_id, with_vector=False):
    """Qdrant'dagi nuqtani UUID bo'yicha to'g'ridan-to'g'ri oladi (yo'q bo'lsa None)."""
    _ensure_collection()
    points = get_qdrant_client().retrieve(
        collection_name=COLLECTION_NAME,
        ids=[str(product_id)],
        with_payload=True,
        with_vectors=with_vector,
    )
    return points[0] if points else None


def upsert_product_embedding(product, force=False):
    """Mahsulot rasmini embedding qilib Qdrant'ga saqlaydi (yoki rasm
    yo'q/o'chirilgan bo'lsa, mavjud yozuvni o'chiradi).

    Rasm va model o'zgarmagan bo'lsa (`force=False`) CLIP qayta ISHLAMAYDI,
    faqat payload (kategoriya, nashr holati) yangilanadi — har saqlashda
    og'ir hisob bo'lmasin.

    Bu `Product.save()` ichidan, ma'lumot MySQL'ga allaqachon yozilgandan
    KEYIN chaqiriladi — shuning uchun bu yerdagi xato (masalan embedded
    Qdrant'ning lokal fayl-lock'ini bir nechta gunicorn worker process bir
    vaqtda ushlab bo'lmasligi) butun so'rovni 500'ga olib kelib, mahsulot
    DB'da yaratilgan-u, frontend buni xato deb bilib ro'yxatni qayta
    yuklamay qolishiga sabab bo'lardi (qarang delete_product_embedding —
    xuddi shu sababdan u ham xatoni yutadi)."""
    try:
        if not product.image or product.is_deleted:
            delete_product_embedding(product.id)
            return "deleted"
        fingerprint = _image_fingerprint(product)
        _ensure_collection()
        client = get_qdrant_client()
        if not force:
            existing = get_point(product.id)
            if existing and (existing.payload or {}).get("image_fp") == fingerprint and (
                existing.payload or {}
            ).get("model_version") == MODEL_VERSION:
                client.set_payload(
                    collection_name=COLLECTION_NAME,
                    payload=_payload(product, fingerprint),
                    points=[str(product.id)],
                )
                return "payload"
        embedding = compute_embedding(product.image)
        if embedding is None:
            return "error"
        from qdrant_client.models import PointStruct

        client.upsert(
            collection_name=COLLECTION_NAME,
            points=[PointStruct(id=str(product.id), vector=embedding, payload=_payload(product, fingerprint))],
        )
        return "embedded"
    except Exception:
        logger.exception("Mahsulot embedding'ini Qdrant'ga yozib bo'lmadi")
        return "error"


def delete_product_embedding(product_id):
    try:
        _ensure_collection()
        client = get_qdrant_client()
        client.delete(collection_name=COLLECTION_NAME, points_selector=[str(product_id)])
    except Exception:
        logger.exception("Qdrant'dan o'chirib bo'lmadi")


def iter_indexed_points(batch=256):
    """Kolleksiyadagi barcha nuqtalarni (id, payload) sahifalab beradi."""
    _ensure_collection()
    client = get_qdrant_client()
    offset = None
    while True:
        points, offset = client.scroll(
            collection_name=COLLECTION_NAME, limit=batch, offset=offset, with_payload=True, with_vectors=False
        )
        for point in points:
            yield str(point.id), (point.payload or {})
        if offset is None:
            break


def search_similar(image_file, category_id=None, limit=20, score_threshold=None, published_only=True):
    """Berilgan rasmga eng o'xshash mahsulot ID'lari va o'xshashlik
    ballarini (0..1) qaytaradi, eng o'xshashidan boshlab. `score_threshold`
    berilsa, shundan past ballilar butunlay tashlab yuboriladi — aks holda
    Qdrant har doim eng yaqin `limit` tanani qaytaradi, hatto ular umuman
    aloqador bo'lmasa ham (masalan stul rasmiga karta rasmi).
    `published_only` — nashr etilmagan mahsulotlar nomzod o'rinlarini
    egallamasligi uchun Qdrant ichida filtrlanadi (baribir bazada qayta tekshiriladi)."""
    embedding = compute_embedding(image_file)
    if embedding is None:
        return []
    return search_by_vector(
        embedding, category_id=category_id, limit=limit, score_threshold=score_threshold, published_only=published_only
    )


def search_by_vector(embedding, category_id=None, limit=20, score_threshold=None, published_only=True):
    _ensure_collection()
    client = get_qdrant_client()

    must = []
    if category_id:
        from qdrant_client.models import FieldCondition, MatchValue

        must.append(FieldCondition(key="category_id", match=MatchValue(value=str(category_id))))
    if published_only:
        from qdrant_client.models import FieldCondition, MatchValue

        must.append(FieldCondition(key="is_published", match=MatchValue(value=True)))
    query_filter = None
    if must:
        from qdrant_client.models import Filter

        query_filter = Filter(must=must)

    result = client.query_points(
        collection_name=COLLECTION_NAME,
        query=embedding,
        query_filter=query_filter,
        limit=limit,
        score_threshold=score_threshold,
        with_payload=False,
    )
    return [(hit.id, hit.score) for hit in result.points]
