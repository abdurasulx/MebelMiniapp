# vidamarket.uz × Furniture AI 3D — loyiha tavsifi (boshqa Claude / dasturchi uchun)

> Bu fayl loyihaning **umumiy rasmini** beradi: nima qurilmoqda, qaysi qism qayerda, qaysi qism sizning vazifangiz.
> API'ning texnik tafsilotlari (maydonlar, javoblar, kod misollari) — **`API_v1.md`** faylida. Ikkalasini birga o'qing.

---

## 1. Muammo va yechim

**vidamarket.uz** — mebel oldi-sotdi platformasi. Saytda iPhone'da **AR** (mebelni xonaga "qo'yib" ko'rish) bor, lekin
mebel ustalarida mahsulotning **3D fayli yo'q** — 3D modellashtirish qimmat va ular buni bilishmaydi. Shu sababli AR
deyarli ishlatilmaydi va startap rivoji to'xtab turibdi.

**Yechim:** usta telefonda mebelni **video** qilib oladi (atrofidan aylanib) va **bitta o'lchamini** (masalan bo'yini) kiritadi →
tizim avtomatik **3D model** yasaydi → mahsulot sahifasida 3D ko'ruvchi va iPhone AR paydo bo'ladi.

---

## 2. Tizim tarkibi (3 qism)

```
┌──────────────────┐   video + o'lcham   ┌──────────────────────┐   POST /api/v1/jobs   ┌─────────────────────┐
│ 1. Mobil ilova   │ ──────────────────▶ │ 2. vidamarket backend │ ────────────────────▶ │ 3. AI 3D server     │
│ (usta uchun)     │ ◀── holat / natija ─ │  (asosiy tizim)       │ ◀── webhook / GET ─── │ (GPU, tayyor ✅)    │
└──────────────────┘                     └──────────────────────┘   GLB + USDZ          └─────────────────────┘
                                                   │ CDN'ga ko'chiradi
                                                   ▼
                                         Mahsulot sahifasi: 3D ko'ruvchi (GLB) + iPhone AR (USDZ)
```

| Qism | Holati | Kim qiladi |
|---|---|---|
| **3. AI 3D server** | ✅ Tayyor va sinovdan o'tgan (hozir lokal Linux kompyuterda, RTX 4070 Ti) | — |
| **2. vidamarket backend integratsiyasi** | ⏳ Qilinishi kerak | **Siz (Mac)** |
| **1. Mobil ilova (usta uchun video olish)** | ⏳ Qilinishi kerak | **Siz (Mac)** |

**Muhim qoida:** mobil ilova AI serverga **to'g'ridan-to'g'ri ulanmaydi**. Ilova → vidamarket backend → AI server.
API kaliti faqat backend'da saqlanadi.

---

## 3. AI 3D server nima qiladi (qora quti sifatida)

Kirish: video (yoki 4–20 ta rasm) + ixtiyoriy bitta haqiqiy o'lcham.
Chiqish (~2–4 daqiqada):

| Fayl | Nima uchun |
|---|---|
| `glb` | Saytdagi 3D ko'ruvchi va Android uchun (~0.3–1 MB, Draco) |
| `usdz` | iPhone / iPad **AR Quick Look** (metrda, to'g'ri o'lchamda) |
| `thumbnail` | 512×512 PNG prevyu |
| `glb_full` | To'liq sifatli arxiv nusxa (~10–30 MB) |
| `dimensions_cm` | Eni / bo'yi / chuqurligi (sm) |

Ichida nima bo'ladi (bilish uchun, integratsiyaga ta'sir qilmaydi): videodan eng yaxshi kadrlar avtomatik tanlanadi
(old / chap / orqa / o'ng tomonlar, odam tushgan kadrlar tashlanadi) → fon olib tashlanadi → Tencent Hunyuan3D bilan
3D shakl va tekstura → PBR materiallar → o'lcham bo'yicha kalibrlash → GLB/USDZ eksport.

**Cheklovlar:**
- Vazifalar **navbat bilan, birin-ketin** bajariladi (bitta GPU). Bir vaqtda ko'p so'rov kelsa — navbat uzayadi.
- Videoda ko'rinmagan tomonni AI **taxmin qiladi** → natijani odam ko'rib tasdiqlashi kerak (moderatsiya).
- O'lcham berilmasa, hajm taxminiy bo'ladi va AR'da noto'g'ri kattalikda ko'rinadi.

---

## 4. vidamarket backend'da nima qilish kerak

1. **Ma'lumotlar modeli** — mahsulotga bog'langan "3D so'rov" yozuvi, taxminan:
   `product_id, ai_job_id, status (queued/processing/done/failed/cancelled), stage, progress, error,
   glb_url, usdz_url, thumbnail_url, width_cm, height_cm, depth_cm, scale_kind, views_missing,
   moderation_status (pending/approved/rejected), created_at`.
2. **Qabul qilish:** ilovadan video + o'lcham keladi → saqlanadi → `POST /api/v1/jobs` (`external_id` = sizning
   so'rov/mahsulot ID'ingiz, `callback_url` = sizning webhook manzilingiz).
3. **Holatni kuzatish:** webhook qabul qiluvchi endpoint + zaxira sifatida polling (`GET /api/v1/jobs/{id}`, masalan har 10 s).
   Webhook ishonchli bo'lishi uchun ham polling qoldirilsin.
4. **Natija:** `done` bo'lganda `glb`, `usdz`, `thumbnail` fayllarini yuklab olib **o'z CDN/storage'ingizga** ko'chiring,
   keyin `DELETE /api/v1/jobs/{id}` bilan AI serverni tozalang.
5. **Moderatsiya:** AR tugmasi mahsulotda faqat usta/moderator 3D'ni ko'rib **"Tasdiqlash"** bosgandan keyin chiqsin.
   Ogohlantirish ko'rsating, agar: `scale = "estimated"`, yoki `views_ai_estimated` ichida `back`/`left`/`right` bo'lsa.
6. **Xatolar:** `failed` bo'lsa `error` matnini ustaga tushunarli qilib ko'rsating va qayta video so'rang.
   Texnik xato (GPU xotirasi va h.k.) bo'lsa — `POST /api/v1/jobs/{id}/retry`.
7. **Navbat himoyasi:** bitta ustadan bir vaqtda juda ko'p so'rov yubormaslik (rate-limit), chunki AI server bitta GPU.
8. **Sayt:** mahsulot sahifasida GLB uchun 3D ko'ruvchi (masalan `<model-viewer>`; `ios-src` = USDZ → iPhone'da AR tugmasi).

---

## 5. Mobil ilova (usta uchun) — talablar

**Maqsad:** usta ortiqcha bilimsiz, AI uchun **yaxshi video** olsin.

Ekranlar:
1. **Mahsulotni tanlash / yaratish** (nomi, kategoriyasi).
2. **Video olish** — yo'l-yo'riq bilan:
   - mebel atrofida **to'liq aylanish** (360°) yoki mebelni aylantirish; giroskop/kompas bilan aylanish progressini
     ko'rsatish (masalan aylana indikatori: "old ✓, chap ✓, orqa …, o'ng …");
   - old, chap, orqa, o'ng tomonlarda **1–2 soniya to'xtash**;
   - kadrda **odam bo'lmasin**, mebel butunlay sig'sin, yorug'lik yetarli, telefon ~mebel balandligining yarmida;
   - davomiyligi ~20–60 soniya (maksimum 10 daqiqa).
3. **O'lcham kiritish** — bitta o'lcham majburiy qilib so'ralsin (eni **yoki** bo'yi **yoki** chuqurligi, sm).
   Bu AR'da to'g'ri kattalik uchun eng muhim narsa.
4. **Yuklash** — katta fayl, shuning uchun qayta urinish/davom ettirish bilan; yuklashdan oldin video siqilishi mumkin (1080p yetarli).
5. **Holat ekrani** — navbatda (nechanchi) → ishlanmoqda (bosqich, %) → tayyor / xato.
6. **Natijani ko'rish va tasdiqlash** — 3D ko'ruvchi (GLB) / iPhone'da AR (USDZ), o'lchamlar; "Tasdiqlash" yoki "Qayta olish".
   `video.views_missing` bo'lsa: "shu tomonni ham filmga oling" deb maslahat bering.

---

## 6. Hozirgi sinov muhiti

- AI server lokal Linux kompyuterda ishlaydi; Mac, iPhone va server bitta **Tailscale** tarmog'ida. Manzil: `https://banda-ms-7d25.tail2c215a.ts.net` (`tailscale serve --bg 8000` orqali) yoki `http://100.90.116.106:8000` (server `--lan` bilan ishga tushirilganda). Batafsil — `IOS_APP_SPEC.md` §1.
- API kaliti alohida beriladi (bu faylda yo'q). `.env`'da saqlang, masalan `AI3D_BASE_URL`, `AI3D_API_KEY`.
- Server sozlamalari, kodi va modeli Linux kompyuterda — **ularni o'zgartirish kerak emas**, faqat API orqali ishlang.
- Sinov uchun brauzerda ham ochsa bo'ladi — o'sha manzilda studiya UI.

## 7. Kelajak rejasi

- Model natijasi yaxshi bo'lsa → AI server bulut GPU'ga (masalan RTX 4090) ko'chiriladi: Docker, HTTPS, domen.
  Faqat `AI3D_BASE_URL` va kalit o'zgaradi — API (`/api/v1/`) o'zgarmaydi, yangi maydonlar faqat qo'shiladi.
- Litsenziya: Tencent Hunyuan3D — EU/UK/Janubiy Koreyada ishlatilmaydi; oylik faol foydalanuvchi > 1 mln bo'lsa, Tencent'dan alohida litsenziya kerak.

## 8. Boshqa Claude uchun ish tartibi

1. Avval `API_v1.md`ni to'liq o'qing.
2. vidamarket backend'ida AI server bilan ishlovchi alohida modul/servis yozing (yaratish, holat, webhook, fayllarni ko'chirish, o'chirish).
3. Kalit va manzil faqat muhit o'zgaruvchilarida; mobil ilovaga hech qachon tushmasin.
4. Avval curl bilan bitta video yuborib to'liq oqimni sinab ko'ring, keyin UI'ga ulang.
