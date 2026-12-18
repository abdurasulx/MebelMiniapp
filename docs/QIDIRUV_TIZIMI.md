# VIDA Market: qidiruv tizimi (rasm bilan va matn bilan)

Hujjat kod bo‘yicha yozilgan (`backend/apps/products/embedding.py`, `views.py`, `models.py`, `apps.py`). «Kodda ko‘rilgan» deb yozilgan joylar tekshirilgan, «taxmin» deb yozilganlar tekshirilmagan.

## 1. Qisqacha

Rasm bilan qidiruv **semantik**: mijozning rasmi sun’iy intellekt modeli (CLIP) orqali 512 ta sondan iborat «barmoq izi»ga (embedding) aylantiriladi. Katalogdagi har mahsulotning asosiy rasmi ham shunday izga aylantirilib, vektor bazasida (Qdrant) saqlanadi. Qidiruv — mijoz izi bilan katalog izlarini taqqoslash, eng yaqinlarini olish.

```
INDEKSLASH (mahsulot saqlanganda)          QIDIRUV (mijoz rasm yuklaganda)
Product.save()                              POST /products/search-by-image/
  └─ Product.image ──► CLIP ──► vektor        └─ rasm ──► CLIP ──► vektor
        └─► Qdrant "product_images"                  └─► Qdrantda eng yaqin 100 ta (cosine)
                                                      └─► filtrlar ──► ro'yxat (<=30 ta)
```

## 2. Qismlar

| Qism | Nima | Qayerda |
|---|---|---|
| Model | OpenCLIP `ViT-B-32-quickgelu`, `openai` og‘irliklari | `embedding.py` |
| Vektor | 512 o‘lcham, normallashtirilgan, o‘xshashlik = cosine | `EMBEDDING_DIM = 512` |
| Vektor bazasi | Qdrant, kolleksiya `product_images` | `QDRANT_URL` (productionda alohida server `127.0.0.1:6333`) |
| Indeks vaqti | `Product.save()` ichida, MySQL’ga yozilgandan keyin | `models.py` |
| Qidiruv API | `POST /api/v1/products/search-by-image/` (ochiq, loginsiz) | `ProductSearchByImageView` |

Qdrant `QDRANT_URL` bo‘lmasa, loyiha papkasidagi `qdrant_data/` fayl rejimida ishlaydi. Bu rejimda bir nechta gunicorn worker fayl qulfi bilan to‘qnashadi, shuning uchun productionda alohida server kerak. Testlarda xotiradagi Qdrant ishlatiladi.

## 3. Indekslash (mahsulot rasmi qanday bazaga tushadi)

1. `Product.save()` har chaqirilganda (har qanday o‘zgarishda ham) `upsert_product_embedding(product)` ishlaydi.
2. Asosiy rasm (`Product.image`) ochiladi, JPEG bo‘lsa kichik o‘lchamda dekodlanadi (4000 px telefon rasmlari sekinlashtirmasin), 512 px gacha kichraytiriladi. CLIP o‘zi 224 px ishlatadi.
3. Vektor Qdrant’ga `id = mahsulot UUID` bilan yoziladi. Payload: `category_id`, `is_published`.
4. Rasm yo‘q yoki mahsulot o‘chirilgan bo‘lsa, Qdrant’dagi nuqta o‘chiriladi.
5. Xato bo‘lsa (Qdrant ishlamayapti va h.k.) so‘rov yiqilmaydi, faqat log’ga yoziladi. Natijada mahsulot saqlanadi, lekin qidiruvda chiqmaydi.

**Muhim:** katalogda mahsulot rasmi 3D modeldan avtomatik olinadi (`use_primary_image` → `Product.image`). Yangi mahsulot formasida alohida rasm yuklash olib tashlangan. Demak qidiruv aslida **3D modelning render skrinini** izlaydi. Render yangilanganda `Product.save()` qayta ishlaydi va nuqta ham yangilanadi.

Eski mahsulotlar uchun qo‘lda: `python manage.py backfill_embeddings`.

## 4. Qidiruv oqimi (`search-by-image`)

Kirish (multipart): `image` (majburiy). Ixtiyoriy: `category` (slug), `lat`, `lng`, `min_similarity`. Mobil ilovalar va web faqat `image` (+ `lat`/`lng`) yuboradi.

1. Rasm CLIP’dan o‘tadi → so‘rov vektori.
2. Qdrant eng yaqin **100 ta** (`CANDIDATE_LIMIT`) nuqtani qaytaradi, `min_similarity` dan past bo‘lganlari tashlanadi. `category` berilsa, faqat shu kategoriya.
3. **Nisbiy chegara:** eng yaxshi natijadan 12 punktdan ko‘p past bo‘lganlar tashlanadi.
4. Bazadan mahsulotlar olinadi: faqat `is_published` va o‘chirilmagan.
5. **Hudud:** `lat/lng` berilsa, firma xizmat radiusi/viloyati ichidagi firmalar (katalog bilan bir xil qoida `Company.serves_point`). Berilmasa, radius bilan cheklangan firmalar chiqmaydi.
6. Eng ko‘pi **30 ta** (`MAX_RESULTS`). Har natijaga `similarity_percent` va `match_level` qo‘shiladi.

Chiqish: oddiy mahsulot ro‘yxati (`ProductSerializer`) + `similarity_percent` (0–100) + `match_level`:
- `close` — eng yaxshisidan 8 punkt ichida
- `similar` — 8 dan 12 punktgacha

### Parametrlar (hozirgi va oldingi)

| Parametr | Oldin | Hozir (`main`) |
|---|---|---|
| Eng past o‘xshashlik | 80% | **75%** |
| Eng yaxshidan nisbiy chegara | 8 punkt | **12 punkt** |
| Nomzodlar (Qdrant’dan) | 60 | **100** |
| Maksimal natija | 20 | **30** |

Kodda sharh bor: CLIP’da turli stullar ham 74–83% oladi, haqiqiy o‘xshashi 88% dan boshlanadi. Shuning uchun chegara juda past qilinmagan.

## 5. Mijoz ilovalari

| Ilova | Fayl | Nima yuboradi |
|---|---|---|
| Web | `frontend/src/pages/Catalog.jsx` | `image`, GPS bo‘lsa `lat/lng`, aks holda `viloyat` |
| Flutter | `screens/home_screen.dart` | `image` (1280 px, sifat 85), GPS bo‘lsa `lat/lng` |
| iOS | `Views/HomeView.swift` | `image`, `lat/lng` |

Web GPS yo‘q bo‘lsa `viloyat` yuboradi: rasm qidiruvi uni endi o‘qiydi va katalogdagi viloyat qoidasini qo‘llaydi. Hech qanday hudud yo‘q bo‘lsa, radiusli firmalar yashiriladi.

## 6. Matn bilan qidiruv (`/products/?search=`)

Rasm qidiruvidan alohida, oddiy bazadagi qidiruv:
- Moslik: mahsulot nomi, firma nomi, rang yorlig‘i (`color_tag`), 3D shakl yorlig‘i (`shape_tag`), variantlarning shakl yorlig‘i. Hammasi `icontains` (so‘z bo‘lagi bo‘yicha).
- Tartib: ko‘p sotilgan → savatdagi ko‘p → yangi.
- Hudud filtri rasm qidiruvidagi bilan bir xil. `ordering=top` bo‘lsa, ko‘p yoqtirilgan birinchi.
- Embedding ishlatilmaydi, «stul» deb yozib «kreslo» topilmaydi (sinonim yo‘q).

## 7. Eslab qolinadigan texnik narsalar

- **Model yuklanishi ~80 soniya.** Gunicorn’da fon oqimida yuklanadi, ya’ni server ishga tushgach taxminan 1,5 daqiqa rasm qidiruvi sekin yoki xatolik berishi mumkin (taxmin: birinchi so‘rovda).
- **CPU’da ishlaydi** (`torch`), GPU shart emas. Bitta so‘rovning tezligi o‘lchanmagan.
- **Embedding faqat rasm yoki model versiyasi o‘zgarganda qayta hisoblanadi.** Faqat narx yoki nashr holati o‘zgarsa, Qdrant’da payload yangilanadi (`image_fp` va `model_version` bo‘yicha).
- Qdrant ma’lumoti yo‘qolsa, `backfill_embeddings` bilan to‘liq tiklanadi (MySQL asosiy manba).
- Eski `image_signature` (rang imzosi) hali ham hisoblanadi, lekin rasm qidiruvida ishlatilmaydi. Faqat `color_tag` (shaxsiylashtirish va matn qidiruvi) uchun foydali.

## 8. Skrinshotdagi holat: nima ko‘rinyapti

Mijoz yog‘och **stul** rasmini yuklagan. Natija: «Shu rasmga o‘xshash 3 ta mahsulot topildi»: **jurnal stoli, devor shkafi, ofis kreslosi**. Katalogda bundan yaqinroq mahsulotlar bor (masalan «Bambuk uslubidagi to‘qilgan stul», oddiy stollar), ular chiqmagan.

Sababni skrinshotdan aniq aytib bo‘lmaydi. Mumkin bo‘lgan sabablar, ehtimoliga qarab:
1. **Indeks to‘liq emas.** Ko‘p mahsulot uchun nuqta Qdrant’da yo‘q (render keyin tushgan, backfill qilinmagan, Qdrant’ga yozishda xato bo‘lgan).
2. **Render rasmi va telefon rasmi turlicha.** Katalogdagi rasm 3D render (toza fon), mijoz esa xonada olingan rasm. CLIP bunday juftlikni pastroq baholaydi.
3. **Eski chegara.** 80% va 8 punktli kichik oraliq faqat uchtani qoldirgan bo‘lishi mumkin. Yangi (75%/12 punkt) sozlama serverga hali tushmagan bo‘lishi mumkin: `main` da bor, lekin backend qayta ishga tushirilganmi, bilmayman.
4. **Kategoriya filtri yo‘q**, stul rasmiga stol va kreslo ham «yaqin» chiqishi CLIP uchun xos (hammasi «mebel»).

### Tekshirish (serverda, 2 daqiqa)

Qdrant’da nechta nuqta bor va nechta nashr etilgan rasmli mahsulot bor:

```bash
python manage.py shell -c "
from apps.products import embedding as e
from apps.products.models import Product
e._ensure_collection()
print('Qdrant nuqtalari:', e.get_qdrant_client().count(e.COLLECTION_NAME).count)
print('Rasmli nashr etilgan:', Product.objects.filter(is_deleted=False, is_published=True).exclude(image='').exclude(image__isnull=True).count())
"
```

Raqamlar teng bo‘lmasa: `python manage.py backfill_embeddings`.

Aynan shu rasm uchun barcha mahsulotlarning ballari (chegarasiz):

```bash
python manage.py shell -c "
from apps.products import embedding as e
from apps.products.models import Product
hits = e.search_similar(open('/tmp/test.jpg','rb'), limit=50)
for pid, s in hits: print(round(s*100,1), Product.objects.get(pk=pid).name_uz)
"
```

Natija stul 65–70%, stol 72% kabi chiqsa, muammo model/rasm turida (2-sabab). Stul umuman ro‘yxatda bo‘lmasa, indeksda (1-sabab).

## 9. Yaxshilash yo‘nalishlari (tavsiya, qilinmagan)

1. **Backfill va monitoring:** kunlik tekshiruv: Qdrant nuqtalari soni = nashr etilgan rasmli mahsulotlar soni.
2. **Bir nechta rasm:** hozir bitta rasm (`Product.image`). 3D modelning 3–4 ta burchakdan renderini indekslash, mahsulot ballini eng yaxshi burchakdan olish.
3. **Variant rangi:** variantlar rasmi indekslanmaydi, faqat asosiysi.
5. **Kategoriyani avtomatik aniqlash:** CLIP orqali «bu stul» deb, natijani shu kategoriya bilan toraytirish (yoki yuqoriga chiqarish).
6. **Rangni qo‘shish:** `color_tag` ni nisbiy ballga kichik qo‘shimcha sifatida berish.
7. **Natijada «Yana o‘xshashlari»:** `match_level` mobil va web’da hali ishlatilmaydi.

## 10. V2 (P0) bo‘yicha qilingan o‘zgarishlar

| Nima | Qayerda |
|---|---|
| Nisbiy chegara va `close` endi faqat **ko‘rsatilishi mumkin** mahsulotlarning eng yaxshisiga nisbatan hisoblanadi (boshqa hududdagi 94% mahalliy 81% va 78% ni yo‘q qilmaydi) | `views.py` |
| Nashr etilmagan mahsulotlar Qdrant ichida filtrlanadi, nomzod o‘rnini egallamaydi | `embedding.search_by_vector` |
| Mos kelganlari eng yaqin nomzodlardan keyin turgan bo‘lsa, nomzodlar paketi bir marta 3 baravar kattalashadi | `views.py` |
| `viloyat` parametri rasm qidiruvida ishlaydi; chala yoki noto‘g‘ri `lat/lng`, noto‘g‘ri `min_similarity` jimgina e’tiborsiz qoldirilmaydi, 400 xato qaytadi | `views.py` |
| **EXIF yo‘nalishi qo‘llanadi** (telefon rasmlari yotgan holda CLIP’ga tushmasin) | `embedding.prepare_image` |
| Rasm hajmi (10 MB) va piksel (50 mln) chegarasi | `ImageSearchSerializer` |
| Rasm o‘zgarmasa vektor qayta hisoblanmaydi, faqat payload yangilanadi | `embedding.upsert_product_embedding` |
| Indeks auditi (UUID bo‘yicha: yetishmayotgan, eskirgan, payload noto‘g‘ri, begona), `--fix` bilan tuzatish | `manage.py audit_embeddings` |
| Tashxis: chegarasiz ballar, har natijaning chiqarilish sababi, nazorat mahsulotlari | `manage.py search_debug_image` |

Model yoki rasm tayyorlash o‘zgarsa, `MODEL_VERSION` ni oshiring: audit eski nuqtalarni «eskirgan» deb ko‘rsatadi va `--fix` qayta hisoblaydi.

### Serverda ishga tushirish tartibi

```bash
python manage.py audit_embeddings            # faqat hisobot
python manage.py audit_embeddings --fix      # yetishmayotgan/eskirganini tiklash
python manage.py search_debug_image /yo'l/stul.jpg --lat 40.78 --lng 72.34 --product <UUID>
```

Hali **qilinmagan** (V2 P1/P2): kategoriyani avtomatik aniqlash, bir nechta rakurs va variantlarni indekslash, kesish/obyektni ajratish, boshqa modellar (DINOv2, SigLIP), matnli qidiruvda sinonim va imlo, 100 rasmlik baholash to‘plami.
