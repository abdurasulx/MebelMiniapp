# Furniture AI 3D Studio — Integratsiya API v1

Mebelning videosi yoki rasmlaridan **3D model** (GLB va iPhone AR uchun USDZ) yaratish uchun API.
Ish asinxron: vazifa yaratasiz → `job_id` olasiz → holatni so'raysiz (yoki webhook kutasiz) → fayllarni yuklab olasiz.

```
Sizning server ──POST /api/v1/jobs──▶ AI server ──(navbat, ~2–4 daqiqa)──▶ webhook / GET holat ──▶ GLB + USDZ
```

---

## 1. Ulanish

| | |
|---|---|
| **Base URL (hozir, lokal sinov)** | `http://127.0.0.1:8000` (serverga qo'yilgach `https://<domen>`) |
| **Autentifikatsiya** | Har bir so'rovda header: `X-API-Key: <kalit>` yoki `Authorization: Bearer <kalit>` |
| **Kalit qayerda** | AI serverda `data/api_key.txt` fayli (birinchi ishga tushishda avtomatik yaratiladi) yoki `FAS_API_KEY` muhit o'zgaruvchisi |
| **Format** | So'rov: `multipart/form-data`; javob: JSON (UTF-8) |

Kalitsiz yoki noto'g'ri kalit bilan → `401 {"detail": "invalid or missing API key"}`.

> Kalitni faqat backend'ingizda saqlang. Mobil ilovaga **qo'ymang** — ustalar faylni sizning serveringizga yuboradi, sizning serveringiz AI serverga uzatadi.

---

## 2. Vazifa yaratish — `POST /api/v1/jobs`

Video **yoki** rasmlar (yoki ikkalasi) yuboriladi.

### Maydonlar

| Maydon | Turi | Majburiy | Tavsif |
|---|---|---|---|
| `name` | string | ✅ | Mahsulot nomi (120 belgigacha) |
| `external_id` | string | — | Sizning mahsulot / so'rov ID'ingiz. Javoblarda va webhook'da qaytariladi |
| `video` | fayl | video yoki rasm | Bitta video: `mp4, mov, m4v, webm, mkv, avi`, ≤ 10 daqiqa. Mebel atrofida aylanib yoki mebelni aylantirib olingan |
| `photos` | fayl (bir nechta) | video yoki rasm | 1–20 ta rasm: `jpg, jpeg, png, webp`. Har bir rasm uchun `photos` maydonini takrorlang |
| `views` | JSON string | — | Har bir rasmning tomoni, rasmlar tartibida: `["front","left","back","right"]`. Qiymatlar: `front, back, left, right, top, bottom, detail`. Berilmasa — avtomatik aniqlanadi |
| `angles` | JSON string | — | **Giroskop burchaklari** (gradus), har bir rasm uchun, rasmlar tartibida: `[0, 45, 90, 135, 180, 225, 270, 315]`. `0` = old, `90` = mebelning **o'z chap** tomoni, `180` = orqa, `270` = o'ng. Server har bir asosiy tomonga (±25° ichida) eng yaqin rasmni tanlaydi, qolganlari `detail`. 0° atrofida rasm bo'lmasa → `400`. `views` bilan birga berilsa, `views` ustun |
| `dimension_axis` | string | **tavsiya** | `width` (eni) \| `height` (bo'yi) \| `depth` (chuqurligi) |
| `dimension_value` | number | **tavsiya** | Haqiqiy o'lchangan qiymat, masalan `120` |
| `dimension_unit` | string | — | `mm` \| `cm` (standart) \| `m` |
| `category` | string | — | `sofa, armchair, chair, table, bed, wardrobe, cabinet, kitchen, dresser, shelf, tv_stand, office`. Berilmasa — avtomatik |
| `quality` | string | — | `draft` \| `standard` (standart) \| `high` |
| `texture_size` | int | — | `1024` \| `2048` (standart) \| `4096` |
| `callback_url` | string | — | Vazifa tugaganda (done/failed) shu manzilga holat JSON'i `POST` qilinadi |

**Tomonlar qoidasi** (`views` uchun): `left` — kamera mebelning **o'z chap** tomonida turibdi; mebelning old qismi rasmning **chap** tarafida ko'rinadi. `right` — aksincha.

> ⚠️ **O'lchamni yuboring.** Usiz model hajmi *taxminiy* bo'ladi (`"scale": "estimated"`), AR'da mebel noto'g'ri kattalikda ko'rinadi. Bitta haqiqiy o'lcham (masalan bo'yi) yetarli — qolganlari modeldan hisoblanadi (odatda ±5–10 %).

### Misol — video bilan

```bash
curl -X POST http://127.0.0.1:8000/api/v1/jobs \
  -H "X-API-Key: $KEY" \
  -F name="Ofis kreslosi Lux" \
  -F external_id="vida-12345" \
  -F video=@kreslo.mp4 \
  -F dimension_axis=height -F dimension_value=118 -F dimension_unit=cm \
  -F callback_url="https://vidamarket.uz/api/ai3d/webhook"
```

### Misol — rasmlar bilan (tomonlari ko'rsatilgan)

```bash
curl -X POST http://127.0.0.1:8000/api/v1/jobs \
  -H "X-API-Key: $KEY" \
  -F name="Tumbochka Oak" -F external_id="vida-777" \
  -F photos=@old.jpg -F photos=@chap.jpg -F photos=@orqa.jpg -F photos=@ong.jpg \
  -F views='["front","left","back","right"]' \
  -F dimension_axis=width -F dimension_value=50
```

### Misol — usta ilovasidan, giroskop burchaklari bilan (tavsiya etiladi)

```bash
curl -X POST http://127.0.0.1:8000/api/v1/jobs \
  -H "X-API-Key: $KEY" \
  --form-string name="Ofis kreslosi" --form-string external_id="vida-901" \
  -F photos=@p0.jpg -F photos=@p1.jpg -F photos=@p2.jpg -F photos=@p3.jpg \
  -F photos=@p4.jpg -F photos=@p5.jpg -F photos=@p6.jpg -F photos=@p7.jpg \
  --form-string 'angles=[0,44,91,133,182,226,268,312]' \
  --form-string dimension_axis=height --form-string dimension_value=110
```

Videodan kesilgan 6 ta kadrda sinalgan; telefon rasmlarida hali sinalmagan. Batafsil: `MOBILE_UPDATE.md`.

### Javob — `202 Accepted`

```json
{
  "job_id": "649f088beb6d",
  "external_id": "vida-12345",
  "name": "Ofis kreslosi Lux",
  "status": "queued",
  "stage": null,
  "progress": 0,
  "message": null,
  "error": null,
  "queue_position": 0,
  "created_at": 1794991001.51,
  "started_at": null,
  "finished_at": null,
  "result": null
}
```

`job_id` ni saqlab qo'ying.

### Xatolar

| Kod | Qachon |
|---|---|
| `400` | Fayl yo'q, format noto'g'ri, 20 tadan ko'p rasm, `views` soni rasmlar soniga teng emas, video 10 daqiqadan uzun, o'lcham noto'g'ri |
| `401` | API kaliti yo'q yoki noto'g'ri |
| `422` | Majburiy maydon (`name`) yo'q yoki turi noto'g'ri |

---

## 3. Holatni ko'rish — `GET /api/v1/jobs/{job_id}`

```bash
curl http://127.0.0.1:8000/api/v1/jobs/649f088beb6d -H "X-API-Key: $KEY"
```

### `status` qiymatlari

| status | Ma'nosi |
|---|---|
| `queued` | Navbatda. `queue_position`: oldingizda nechta vazifa bor (0 — keyingisi siz) |
| `processing` | Ishlanmoqda. `stage` va `progress` (0–100) yangilanib turadi |
| `done` | Tayyor. `result` to'ldirilgan |
| `failed` | Xato. Sababi `error` maydonida |
| `cancelled` | Bekor qilingan |

### `stage` (processing paytida)

`video` (videodan kadr tanlash) → `analyze` (rasmlar tahlili) → `shape` (3D shakl) → `texture` (tekstura) → `bake` → `pbr` (materiallar) → `export` (GLB, USDZ, o'lchamlar)

### Tayyor bo'lganda (`status: "done"`)

```json
{
  "job_id": "649f088beb6d",
  "external_id": "vida-12345",
  "status": "done",
  "progress": 100.0,
  "finished_at": 1794991188.66,
  "result": {
    "files": {
      "glb":       { "url": "/api/v1/jobs/649f088beb6d/files/glb",       "size": 540504 },
      "usdz":      { "url": "/api/v1/jobs/649f088beb6d/files/usdz",      "size": 1996571 },
      "glb_full":  { "url": "/api/v1/jobs/649f088beb6d/files/glb_full",  "size": 12712464 },
      "thumbnail": { "url": "/api/v1/jobs/649f088beb6d/files/thumbnail", "size": 140312 }
    },
    "dimensions_cm": { "width": 48.8, "height": 120.0, "depth": 53.7 },
    "scale": "calibrated",
    "category": "office",
    "views_used": ["back", "front", "right"],
    "views_ai_estimated": ["left", "top", "bottom"],
    "polygons_full": 80000,
    "video": {
      "sampled": 81, "with_people": 23, "frames_added": 5,
      "views_found": ["back", "front", "right"], "views_missing": ["left"]
    }
  }
}
```

| Maydon | Tavsif |
|---|---|
| `files.glb` | **Web/Android uchun** GLB: Draco siqilgan, 1K tekstura, ~0.3–1 MB. Saytdagi 3D ko'ruvchi uchun |
| `files.usdz` | **iPhone / iPad AR Quick Look** uchun, ~1–3 MB, metrda, Y-up |
| `files.glb_full` | To'liq sifatli GLB (2K/4K PNG teksturalar, ~10–30 MB) — arxiv / qayta ishlash uchun |
| `files.thumbnail` | PNG prevyu (512×512) |
| `dimensions_cm` | Modelning o'lchami (sm). `scale` = `calibrated` bo'lsa — sizning o'lchamingizdan hisoblangan; `estimated` bo'lsa — **taxmin**, mijozga ko'rsatmang |
| `views_ai_estimated` | Video/rasmlarda ko'rinmagan, AI taxmin qilgan tomonlar. Bu ro'yxatda `back` yoki `left/right` bo'lsa, natijani ko'rib chiqish tavsiya etiladi |
| `video.views_missing` | Videoda topilmagan tomonlar — ustaga "shu tomonni ham filmga oling" deb ko'rsatsa bo'ladi |
| `warnings` | Model qurilgan rasmlardagi muammolar: `[{"view": "back", "issue": "image looks blurry"}]`. Bo'sh bo'lsa — hammasi joyida |

---

## 3a. Rasmni darhol tekshirish — `POST /api/v1/photo-check`

Usta rasmga olgan zahoti (yuborishdan **oldin**) bitta rasmni tekshiradi — "qayta oling" deyish uchun. Hech narsa saqlanmaydi, ~2 s (keyingi rasmga o'tayotganda fonda yuboring).

```bash
curl -X POST http://127.0.0.1:8000/api/v1/photo-check -H "X-API-Key: $KEY" -F photo=@p3.jpg
```

```json
{ "ok": false,
  "issues": [ { "code": "cut_off", "message": "the item runs off the photo edge - step back" } ],
  "quality_score": 47.7, "coverage": 0.49, "edge_fraction": 0.53 }
```

| `code` | Ustaga ko'rsatiladigan matn (taklif) |
|---|---|
| `cut_off` | "Mebel kadrga to'liq sig'madi — orqaga bir qadam yuring" |
| `no_object` | "Mebel topilmadi — kamerani mebelga qarating" |
| `too_far` | "Mebel juda kichik — yaqinroq keling" |
| `blurry` | "Rasm xira — telefonni qimirlatmang" |
| `too_dark` | "Juda qorong'i — chiroqni yoqing" |
| `overexposed` | "Juda yorug' — quyosh/chiroqqa qarshi olmang" |

> Qora / to'q rangli mebel o'zi "qorong'i" deb hisoblanmaydi — faqat butun rasm qorong'i bo'lsa.
> Kesilgan rasm (`cut_off`) eng xavfli: model o'sha qismni (oyoq, asos) yo'qotadi.

---

## 4. Fayllarni yuklab olish — `GET /api/v1/jobs/{job_id}/files/{kind}`

`kind`: `glb` | `usdz` | `glb_full` | `thumbnail`. Xuddi shu API kaliti kerak.

```bash
curl -o vida-12345.usdz http://127.0.0.1:8000/api/v1/jobs/649f088beb6d/files/usdz -H "X-API-Key: $KEY"
curl -o vida-12345.glb  http://127.0.0.1:8000/api/v1/jobs/649f088beb6d/files/glb  -H "X-API-Key: $KEY"
```

> Fayllarni **o'z serveringiz / CDN'ingizga ko'chirib oling** va saytda o'sha manzildan bering. iPhone AR Quick Look ochiq `https://` manzil talab qiladi (API kalitsiz), MIME turi `model/vnd.usdz+zip` bo'lishi kerak:
>
> ```html
> <a rel="ar" href="https://cdn.vidamarket.uz/models/vida-12345.usdz">
>   <img src="https://cdn.vidamarket.uz/models/vida-12345.png" alt="AR'da ko'rish">
> </a>
> ```

---

## 5. Webhook (ixtiyoriy)

`callback_url` berilgan bo'lsa, vazifa `done` yoki `failed` bo'lganda AI server shu manzilga **`GET /api/v1/jobs/{job_id}` javobining aynan o'zini** yuboradi:

```
POST https://vidamarket.uz/api/ai3d/webhook
Content-Type: application/json

{ "job_id": "649f088beb6d", "external_id": "vida-12345", "status": "done", "result": { ... } }
```

- Javobingiz `2xx` bo'lishi kerak. Xato bo'lsa 3 marta qayta urinadi (5 s, 10 s, 15 s oraliqda).
- Webhook'ga ko'r-ko'rona ishonmang: kelgandan keyin `GET /api/v1/jobs/{job_id}` bilan holatni tasdiqlab, fayllarni yuklab oling.
- Webhook ishlatmasangiz — har 10–15 soniyada `GET` qilib turing.

---

## 6. Ro'yxat — `GET /api/v1/jobs`

```bash
curl "http://127.0.0.1:8000/api/v1/jobs?external_id=vida-12345" -H "X-API-Key: $KEY"
curl "http://127.0.0.1:8000/api/v1/jobs?limit=20" -H "X-API-Key: $KEY"
```

API orqali yaratilgan vazifalarni (yangilari birinchi) qaytaradi.

---

## 7. Qayta urinish, bekor qilish, o'chirish

### Qayta urinish — `POST /api/v1/jobs/{job_id}/retry`

Tugagan, xato bergan yoki bekor qilingan vazifani qayta ishga tushiradi va **yangi `job_id`** qaytaradi (`202`).

- `failed` bo'lsa — xato bergan **bosqichdan davom etadi** (oldingi natijalar qayta ishlanmaydi, tezroq).
- `done` yoki `cancelled` bo'lsa — boshidan qayta ishlaydi (videodan olingan eski kadrlar almashtiriladi, ko'paymaydi).
- Ixtiyoriy maydonlar: `quality` (`draft|standard|high`) va `texture_size` (`1024|2048|4096`). Masalan, `high` sifatda xato bergan vazifani `standard` bilan qayta urinish mumkin.
- Yuborilgan fayllar, o'lcham, `external_id` va `callback_url` saqlanadi. O'lcham yangi geometriyaga qayta kalibrlanadi.

```bash
curl -X POST http://127.0.0.1:8000/api/v1/jobs/649f088beb6d/retry -H "X-API-Key: $KEY"
curl -X POST http://127.0.0.1:8000/api/v1/jobs/649f088beb6d/retry -H "X-API-Key: $KEY" -F quality=standard
```

Vazifa hali `queued`/`processing` bo'lsa → `409`.

### Bekor qilish — `POST /api/v1/jobs/{job_id}/cancel`

Navbatdagi vazifa darhol bekor qilinadi; ishlayotgan vazifa keyingi qadamda (odatda bir necha soniyada) to'xtaydi va `status: "cancelled"` bo'ladi.
Allaqachon tugagan vazifa uchun → `409`.

### O'chirish — `DELETE /api/v1/jobs/{job_id}`

Vazifani, yuklangan video/rasmlarni va yaratilgan fayllarni butunlay o'chiradi. Javob: `{"deleted": "<job_id>"}`.
Shu mahsulot uchun vazifa hali ishlayotgan bo'lsa → `409` (avval bekor qiling). O'chirilgandan keyin `GET` → `404`.

> Tavsiya: fayllarni o'z CDN'ingizga ko'chirib olgach, AI serverda joy tejash uchun vazifani o'chiring.

## 8. Kod misollari

### Node.js (18+)

```js
import fs from "node:fs";

const BASE = "http://127.0.0.1:8000";
const KEY = process.env.AI3D_KEY;

export async function createJob({ name, externalId, videoPath, heightCm }) {
  const form = new FormData();
  form.append("name", name);
  form.append("external_id", externalId);
  form.append("video", new Blob([fs.readFileSync(videoPath)]), "video.mp4");
  form.append("dimension_axis", "height");
  form.append("dimension_value", String(heightCm));
  form.append("callback_url", "https://vidamarket.uz/api/ai3d/webhook");
  const r = await fetch(`${BASE}/api/v1/jobs`, { method: "POST", headers: { "X-API-Key": KEY }, body: form });
  if (!r.ok) throw new Error(`${r.status} ${await r.text()}`);
  return r.json();                      // { job_id, status: "queued", ... }
}

export async function getJob(jobId) {
  const r = await fetch(`${BASE}/api/v1/jobs/${jobId}`, { headers: { "X-API-Key": KEY } });
  return r.json();
}

export async function download(jobId, kind, outPath) {
  const r = await fetch(`${BASE}/api/v1/jobs/${jobId}/files/${kind}`, { headers: { "X-API-Key": KEY } });
  fs.writeFileSync(outPath, Buffer.from(await r.arrayBuffer()));
}
```

### Python

```python
import requests, time

BASE, KEY = "http://127.0.0.1:8000", "…"
H = {"X-API-Key": KEY}

with open("kreslo.mp4", "rb") as v:
    job = requests.post(f"{BASE}/api/v1/jobs", headers=H,
                        data={"name": "Ofis kreslosi", "external_id": "vida-12345",
                              "dimension_axis": "height", "dimension_value": 118},
                        files={"video": v}).json()

while True:
    s = requests.get(f"{BASE}/api/v1/jobs/{job['job_id']}", headers=H).json()
    if s["status"] in ("done", "failed"):
        break
    time.sleep(10)

if s["status"] == "done":
    for kind in ("glb", "usdz", "thumbnail"):
        data = requests.get(f"{BASE}{s['result']['files'][kind]['url']}", headers=H).content
        open(f"vida-12345.{ {'glb':'glb','usdz':'usdz','thumbnail':'png'}[kind] }", "wb").write(data)
else:
    print("xato:", s["error"])
```

### PHP

```php
$ch = curl_init("http://127.0.0.1:8000/api/v1/jobs");
curl_setopt_array($ch, [
  CURLOPT_POST => true,
  CURLOPT_RETURNTRANSFER => true,
  CURLOPT_HTTPHEADER => ["X-API-Key: " . getenv("AI3D_KEY")],
  CURLOPT_POSTFIELDS => [
    "name" => "Ofis kreslosi",
    "external_id" => "vida-12345",
    "video" => new CURLFile("/path/kreslo.mp4"),
    "dimension_axis" => "height",
    "dimension_value" => "118",
    "callback_url" => "https://vidamarket.uz/api/ai3d/webhook",
  ],
]);
$job = json_decode(curl_exec($ch), true);   // $job["job_id"]
```

---

## 9. Tavsiya etiladigan oqim (vidamarket.uz)

1. Usta ilovada mebel atrofida aylanib **8 ta rasm** oladi (giroskop har 45° da eslatadi, har rasm `photo-check` dan o'tadi) **va bitta o'lchamni kiritadi**. Muqobil — video.
2. Sizning serveringiz so'rovni saqlaydi va `POST /api/v1/jobs` qiladi; `job_id`'ni mahsulotga bog'laydi.
3. Webhook kelganda (yoki polling bilan) `done` bo'lsa — `glb`, `usdz`, `thumbnail`'ni CDN'ga ko'chiradi.
4. **Moderatsiya:** usta yoki moderator 3D'ni ko'rib "Tasdiqlash" bosgandan keyingina mahsulotda AR tugmasi chiqadi. `views_ai_estimated`'da `back`/`left`/`right` bo'lsa yoki `scale` = `estimated` bo'lsa, ogohlantiring.
5. `failed` bo'lsa — `error` matnini ustaga ko'rsating (ko'pincha: kadrda odam bor, old tomon topilmadi) va qayta olishni so'rang. Texnik xato (masalan, GPU xotirasi) bo'lsa — `POST .../retry` qiling.
6. Fayllar CDN'ga ko'chirilgach — `DELETE /api/v1/jobs/{job_id}` bilan AI serverni tozalang.

## 10. Bilish kerak bo'lgan cheklovlar

- **Vaqt:** bitta vazifa RTX 4070 Ti'da ~2–4 daqiqa (videodan — ~3 daqiqa). Vazifalar **birin-ketin** bajariladi; navbatdagi o'rin `queue_position`'da.
- **Video talablari:** mebel kadrda yolg'iz bo'lsin (odam o'tirgan / turgan kadrlar tashlab yuboriladi), mebelni to'liq aylantiring yoki atrofidan aylanib chiqing, old/chap/orqa/o'ng tomonlarda 1–2 soniya to'xtang.
- AI ko'rmagan tomonlarni taxmin qiladi — natija tekshiruvsiz saytga chiqmasin.
- Lokal versiya: API kaliti bitta (barcha integratsiyalar uchun umumiy). Serverga ko'chirishda HTTPS va kalit almashtirish qo'shiladi.

## 11. Versiyalash

URL'dagi `/v1/` — bu versiya. Mavjud maydonlar o'zgarmaydi; yangi maydonlar faqat **qo'shiladi**, shuning uchun noma'lum maydonlarni e'tiborsiz qoldiring.
