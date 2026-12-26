# VIDA AR Studio / AR Studio PRO — implementatsiya rejasi va 1-bosqich hisoboti

Manba: `VIDA_AR_Studio_PRO.md` (texnik topshiriq v1.0). Bu hujjat mavjud kod auditi, arxitektura qarorlari,
bosqichlar rejasi va 1-bosqich natijalarini qamrab oladi.

## 1. Mavjud kod auditi (1-bosqich, "mebel AR'ni buzma")

| Qism | Holat | Xulosa |
|---|---|---|
| iOS AR (`ios/.../Sources/AR`, ~1770 qator) | Native RealityKit + ARKit. `ARWorldTrackingConfiguration`, `planeDetection = [.horizontal]`, LiDAR bo'lsa `sceneReconstruction = .mesh`, aks holda `personSegmentationWithDepth`. Bitta (`ARPlacementView`) va ko'p obyektli (`MultiARPlacementView`) joylashtirish; joystik, aylantirish, masshtab. | PRO vositalari **alohida** ekran/ViewController sifatida qo'shiladi; mavjud mebel AR fayllariga tegilmaydi (regressiya xavfi 0). |
| Android AR | **Yo'q.** Flutter ilovasi faqat `model_viewer_plus` (WebView) — AR "tez orada". | ARCore noldan: Android uchun native modul kerak (eng katta xarajat). |
| Flutter | Faqat Android uchun (iOS platformasi sozlanmagan). | iOS native SwiftUI, Android Flutter — interfeys parityasi har ikkala kod bazasida alohida saqlanadi. |
| Backend | Django/DRF, JWT, Channels (WS `/ws/notifications/`), `market_billing` (Click, firma savdosi uchun), `installments`. Apple/Google obuna **yo'q**. | AR Studio uchun **mustaqil** `apps.ar_studio` (VIDA ERP, Verified, sotuvchi rollariga bog'liq emas). |
| NVIDIA AI server | Koddan topilmadi. | WS marshruti va protokol 3-bosqichda; sozlamalar `.env` orqali. |

## 2. Arxitektura qarorlari

- **Huquq (entitlement) — yagona manba backend:** `GET /api/v1/ar/entitlements/`. Mijoz UI faqat shu javobga qarab PRO
  vositalarini chizadi (PRO bo'lmasa `features: []` — hech narsa chizilmaydi). Barcha PRO API'lar `HasARPro`
  permission'i bilan himoyalangan (403, `code: AR_PRO_REQUIRED`); WS va asset URL'lar ham xuddi shu `services.has_pro` dan o'tadi.
- **Obuna modeli:** `ARPlan` (narx, davr, chegirma %, chegirma muddati, funksiyalar, limitlar, Apple/Google product id),
  `ARSubscription` (provider: manual/promo/apple/google, `external_id`, status, muddat, `granted_by`, izoh).
  `(provider, external_id)` yagona — webhook/verify **idempotent**.
- **Muddat qo'shilishi:** faol obuna bor foydalanuvchiga yangi muddat uning ustiga qo'shiladi; foydalanuvchi umumiy
  (zanjir) tugash sanasini ko'radi.
- **Billing-tayyor:** `billing.py` — `BaseProvider.verify/parse_webhook`, `apply_verified_purchase` (idempotent, refund/revoke),
  `POST /ar/subscriptions/verify/` va `POST /ar/billing/webhooks/<provider>/` hozir 501 (`BILLING_NOT_ENABLED`).
  Apple/Google provayderlarini yozish qolgan tizimni o'zgartirmaydi.
- **Surface Rendering Engine (2–3-bosqich):** ikkala platformada bir xil matematik yadro. Kirish: yuza poligoni (m), teshiklar,
  material (mm), qoplash rejimi. Chiqish: grid (qator/ustun, kesilgan bo'laklar), metrik UV, miqdor/smeta. Parity uchun
  **umumiy JSON fixture'lar** (kirish -> kutilgan grid/miqdor) iOS (Swift) va Android (Dart/Kotlin) testlarida bir xil ishlatiladi.
  Material turlari: `tile`, `wallpaper` (MVP) va `laminate`, `parquet`, `paint`, `decorative_panel` (keyin) — bitta `SurfaceMaterial` interfeysi.
- **Android tekislik/occlusion:** ARCore Depth API (qo'llab-quvvatlansa), aks holda NVIDIA AI server (SAM 2 / Depth Anything V2
  nomzod, benchmark 3-bosqichda). Server yiqilsa qo'lda poligon rejimi ishlaydi.

## 3. Bosqichlar

1. **Backend + entitlement + PRO UI yashirish** — *bajarildi* (quyida).
2. iOS ARKit: devor/pol tekisligi, plitka rejimi (grid, chok, qator, clipping), metrik hisob; Android ARCore bazasi.
3. Oboy, naqsh moslashtirish, ko'p yuzali sessiya; AI WS (keyframe, mask, depth), occlusion, benchmark.
4. Loyiha saqlash (`ar_projects/surfaces/layers`), smeta, savatga qo'shish, kalkulyator.
5. Apple IAP / Google Play Billing provayderlari, restore/refund, GPU limitlari va statistika.
6. Laminat, parket, bo'yoq, dekorativ panel.

## 4. 1-bosqich — bajarilgan ishlar

**Backend (`backend/apps/ar_studio`)**
- Modellar: `ARPlan`, `ARSubscription`, `ARMaterial` (+ migratsiya, 2 ta nofaol seed tarif: narx superadmin tomonidan qo'yiladi).
- API: `GET /ar/entitlements/`, `GET /ar/plans/`, `GET /ar/materials/` (**faqat PRO**), `POST /ar/subscriptions/verify/` (501),
  `POST /ar/billing/webhooks/<provider>/` (501).
- Superadmin API: `/admin/ar/plans/` (CRUD: narx, davr, chegirma, funksiyalar, limitlar), `/admin/ar/subscriptions/`
  (ro'yxat/qidiruv, `grant` — bepul vaqtincha yoki tarif bo'yicha, `cancel` — darhol yoki muddat oxirigacha, `stats`).
- `expire_ar_subscriptions` buyrug'i (cron).
- **Testlar: 25 ta** (entitlement, muddat tugashi, qo'shilish, bekor, chegirma, PRO bo'lmaganga 403, rollardan mustaqillik,
  superadmin ruxsatlari, idempotent xarid, refund, 501 stublar).

**Superadmin veb (`/ar-studio`)**: tariflar (narx/davr/chegirma/funksiya/limit/Apple-Google ID), obunalar ro'yxati,
statistika, "PRO berish" (email/telefon/ID, kunlar yoki tarif), bekor qilish.

**iOS va Android**: `ARStudioStore` (entitlement, kirish/chiqish va ilova oldinga qaytganda yangilanadi — qayta o'rnatish shart emas),
Profil -> **AR Studio PRO** sahifasi (nima bepul / PRO, tariflar va chegirmali narx, obuna holati va muddati), `has(feature)`
darvozasi. PRO vositalari hozircha AR interfeysida **umuman yo'q** (2-bosqichda `has()` orqali shartli chiziladi). 9 tilda matnlar.

## 5. 2-bosqich — bajarilgan ishlar (plitka rejimi)

**Surface Rendering Engine (1-qism, universal):** `SurfaceEngine.swift` (iOS) va `surface_engine.dart` (Android) —
bir xil algoritm, bir xil umumiy test fixture'lar (`docs/ar_engine_fixtures.json`, 10 ta hisob-kitob + invariantlar).
Qamrov: plitka 300x600 (mm) ikkala yo'nalishda (0°/90°, qatordan mustaqil), metrik chok (1–10 mm, grid qadami = plitka + chok),
qoplash rejimlari (to'liq yuza, bitta gorizontal/vertikal qator, bir nechta qator, qo'lda poligon), boshlanish nuqtasi/markazlash/siljitish,
eshik-deraza teshiklari (yuzadan ayiriladi), yuza chegarasida poligon bo'yicha kesish (tekstura cho'zilmaydi), chok qatlami,
material kalkulyatori (sof maydon = poligon − teshiklar, zaxira 10%, qadoq bo'yicha yuqoriga yaxlitlash).
Kengaytirish interfeysi: `SurfaceMaterial` / `SurfaceKind` (wallpaper, laminate, parquet, paint, decorative_panel keyin shunga ulanadi).

**iOS (ARKit):** `Sources/AR/Studio` — gorizontal + vertikal tekislik aniqlash (yarim shaffof ko'rsatkich), yuzani bosib tasdiqlash,
yuza koordinata tizimi (gravitatsiyaga mos devor o'qlari), plitka + chok metrik geometriya sifatida dunyo-anchor'da (kamera siljiganda joyida
turadi), 3 ohangli deterministik "tekstura" almashinuvi, mat/yaltiroq, LiDAR occlusion yoki odam segmentatsiyasi, tracking yo'qolishi ogohlantirishi,
sozlamalar varag'i (o'lcham, yo'nalish, chok va rang, qoplash, boshlanish nuqtasi, teshiklar, hisob). Kirish: Profil -> AR Studio PRO,
**faqat `has("tile")`** bo'lsa chiziladi. Mebel AR kodiga tegilmagan.

**Android (Flutter):** `TilePlannerScreen` — bir xil engine bilan aniq o'lchamli rejalashtirish (2D metrik chizma + hisob). Gating iOS bilan bir xil.
Hujjat §10 dagi "qo'lda aniq o'lcham kiritish" rejimi sifatida ham qoladi.

**Testlar:** iOS unit (engine + fixture) 4 ta, Flutter 105 ta (engine fixture + planner widget + gating), backend 305 ta.

### 2-bosqichda QILINMAGANLAR (halol hisobot)
- **ARCore (Android kamera):** yuza aniqlash uchun native modul yozilmagan va tekshirilmagan (emulyator/qurilma yo'q). Rejа: Kotlin platform-view
  (ARCore + Filament), tekislik poligoni + hit-test -> xuddi shu `SurfaceEngine` ga beriladi; ARCore Depth API, bo'lmasa NVIDIA AI server (3-bosqich).
- **iOS AR rejimi qurilmada sinalmagan:** simulyatorda ARKit kamerasi yo'q; kod build bo'ladi va engine testlardan o'tgan, lekin real devor/pol
  bilan ishlashini PRO hisobli qurilmada tekshirish kerak.
- Mahsulot teksturalari (PBR: base color/normal/roughness `ar_materials.texture_urls`) hali ulanmagan — hozir ranglar + ohang almashinuvi.
- Material katalogini backenddan yuklash (`/ar/materials/`) hali UI'ga ulanmagan — hozir tayyor o'lcham presetlari.
- Loyihani saqlash, smeta, savat — 4-bosqich.

## 5b. 3-bosqich — oboy, katalog, AI sessiya (bajarilgan)

- **Oboy engine** (`WallpaperEngine.swift` / `wallpaper_engine.dart`, umumiy fixture `docs/ar_wallpaper_fixtures.json`, 7 holat): rulon eni/uzunligi,
  tutash polosalar (sun'iy chok yo'q), naqsh qadami bo'yicha uzunlik yaxlitlash, `straight` va `offset` (yarim qadam) moslashtirish,
  teshik (eshik/deraza) ayirish, boshlanish siljishi, rulonlarga joylash (first-fit decreasing), polosa rulondan uzun bo'lsa ogohlantirish.
- **Sinov katalogi** (avtomatik, PRO kirishi bilan): 11 plitka (O'zbekiston bozorida keng tarqalgan 100×300 … 600×1200) va 8 oboy
  (rulon 1060/530 × 10050 mm). Nomlar umumiy, brend/SKU/narx TO'QILMAGAN; ko'rinish — protsedurali tekstura (`style`). Migratsiya `0004_seed_catalog`.
  Superadmin API: `/admin/ar/materials/` (CRUD) — keyin VIDA Market mahsulotlari `source="market"` bilan shu yerga qo'shiladi.
- **iOS:** katalog + Plitka/Oboy rejimi, teksturali chizish (UV: plitka katagi / oboy eni × naqsh qadami), oboy hisobi (polosa/rulon).
- **Android:** planner'da katalog + oboy rejimi (aniq o'lchamli 2D).
- **AI sessiya (backend):** `POST /ar/sessions/` (PRO + limitlar) va WebSocket `/ws/ar/sessions/<id>/` (autentifikatsiya, PRO qayta tekshiruv,
  kamera roziligi, kadr tezligi cheklovi, o'lcham cheklovi, `unavailable` -> mijoz qo'lda rejimga o'tadi). Model serveri `ai_backend.NullBackend`
  — NVIDIA GPU serveri manzili/protokoli aniq bo'lgach `AR_AI_BACKEND` orqali ulanadi.
- Testlar: backend `ar_studio` 35 (WS testlari bilan), Swift unit 6, Flutter 108.

**Qilinmaganlar:** real NVIDIA modeli ulanmagan (server yo'q); ARCore kamerasi yo'q; iOS AR teksturali oboy qurilmada sinalmagan;
tekstura UV yo'nalishi/masshtabi qurilmada vizual tekshirilishi kerak; `ar_materials` haqiqiy PBR tekstura URL'lari hali ishlatilmaydi.

## 5c. 4-bosqich (boshlandi) — "Qatorni oldindan ko'rish" (ghost), loyihalar API

- **Ghost oqimi** (`docs/VIDA_Ghost.md` bo'yicha, iOS AR + Android 2D bir xil mantiq): yo'nalish (Vertikal/Gorizontal/To'liq) -> devorda tap =
  birinchi plitka markazi -> ↑↓←→ 10 mm (uzoq bosishda takrorlanadi) -> Qo'yish / Bekor / Ortga (qatlamlar). Tap faqat TASDIQLANGAN yuzada,
  devor poligoni ichida va eshik/deraza tashqarisida, tracking bor bo'lganda qabul qilinadi. Ghost va yakuniy render bir xil geometriya
  (`SurfaceEngine.layout`); manfiy indekslar hisoblanadi; chet kataklar devor bilan kesiladi, UV asl katakka nisbatan.
  Ghost: yarim shaffof kontur + markaz chizig'i + chok belgilari + ajratilgan boshlang'ich katak (mahsulot tasviri yo'q).
- **Foto teksturalar:** ambientCG (CC0) 2 marmar + 6 oboy (512 px Color) ilovaga biriktirilgan; marmar kvadrat tekstura 1:2 bo'lagi UV orqali olinadi.
  Manba: `docs/ar_test_materials_ambientcg.json`. NormalGL/Roughness xaritalar ilovaga hali QO'SHILMAGAN (faqat Color ishlatiladi).
- **Loyihalar:** `/ar/projects/` (PRO, egasigagina, limit `limits.projects`, hajm cheklovi). iOS va Android: saqlash, ro'yxat, o'chirish, ochish, smeta ulashish (qatlam bo'yicha maydon/miqdor; `price_unit` > 0 bo'lsa taxminiy narx). iOS'da ochilganda xona qayta skanerlanadi va qatlamlar yangi yuzada qayta quriladi; Android'da devor/teshik/qatlamlar to'liq tiklanadi. JSON kalitlari ikkala platformada bir xil (snake_case).
- **Sinov rejimi:** `AR_PRO_FREE_FOR_ALL=True` (backend `.env`) hammaga PRO ochadi; sinovdan keyin o'chiring.
- Qilinmagan: devor poligonini foydalanuvchi tuzatishi (kontur tahriri), Android ARCore, qurilmada vizual tekshiruv, oldingi qatlam maskasi (gitara/truba) — AI/occlusion bosqichida.

## 5d. 5-bosqich — savat, admin, obuna tugaganda loyihalar

- **Obuna tugaganda:** loyihalar o'chirilmaydi va ro'yxati ko'rinadi (GET ochiq); yaratish/tahrirlash/o'chirish faol PRO talab qiladi; qayta obunada tiklanadi (test bor).
- **Savat:** `POST /ar/projects/<id>/add-to-cart/` — qatlam materiali VIDA Market mahsulotiga bog'langan bo'lsa (`ARMaterial.product`) savatga
  smeta miqdori bilan qo'shiladi (mavjud qator bo'lsa miqdor oshadi). Sinov materiallari bog'lanmagan — `skipped` qaytadi. iOS va Android'da tugma bor.
- **Admin (web):** "Materiallar" tabi (CRUD, narx, mahsulotga bog'lash), statistikaga loyihalar, 24 soatlik sessiyalar va AI GPU daqiqalari.
- **Billing:** arxitektura tayyor, ulash uchun sizdan kerak bo'lgan narsalar `docs/AR_BILLING_SETUP.md` da. Hozir 501.
- Qilinmagan: redo (faqat undo), mijoz nomi maydoni, ko'p devor (bitta yuza/sessiya), billing.

## 5e. Devorni nuqtalar bilan belgilash (docs/VIDA_AR_Surface_Mapping.md)

**Bajarildi:**
- **Engine (iOS+Dart, umumiy fixture `docs/ar_contour_fixtures.json`):** kontur tekshiruvi (3 tadan kam, takroriy nuqta, nol uzunlikdagi qirra, bir chiziqda, o'zini kesuvchi), botiq (L-shakl) kontur uchun triangulyatsiya va kesish (butun kataklar bo'linmaydi), ustma-ust istisnolar avval birlashtirilib bir marta ayiriladi. 4,50×2,80 m devor − 1,50×1,40 m deraza = 10,50 m² (qabul sinovi, test bor).
- **iOS AR:** ishonchli tekislik topilmaguncha "Nuqta qo'shish" o'chiq; birinchi nuqta devor tekisligi va lokal koordinata tizimini (x o'ngga, y yuqoriga, mm) belgilaydi; keyingi nuqtalar kameradan nurning SHU tekislik bilan kesishmasi (boshqa devorga o'tmaydi; nur tekislikka parallel, kesishma orqada yoki tracking zaif bo'lsa bloklanadi, mavjud nuqtalar saqlanadi); markaziy nishon yoki ekranga tegish; raqamlar, qirra uzunliklari, kichik sxema; kontur yopish (birinchi nuqtaga tegish yoki tugma, avtomatik emas); oxirgi nuqtani qaytarish, nuqtani surish, qirraga nuqta qo'shish; xato qirralar qizil; ruletka bilan to'g'ri to'rtburchak eni/bo'yi (chap-past tayanch); maydonni tasdiqlash AR sessiyani qayta boshlamaydi; chegarani tahrirlash qatlamlarni yangi chegarada qayta quradi.
- **Android:** 2D planner'da shu kontur oqimi (nuqta qo'yish, yopish, tekshiruv, tasdiqlash).

**Qilinmadi (halol):** nuqta qo'yish va tracking haqiqiy qurilmada o'lchanmagan (qurilma modeli, yurilgan masofa, siljish mm — hisobotga kiritilmadi); anchor tiklanmasa "ikki uzoq nuqta" orqali qayta bog'lash; eshik/deraza burchaklarini nuqta bilan belgilash (hozir to'g'ri to'rtburchak istisno + o'lcham); bir nechta devor; lokal saqlash/offline sinxron; "Davom ettirish", "Bo'sh joyni to'ldirish/Almashtirish", erkin zona, bordyur zonalari; oldingi buyum maskasi; "Aniq sozlash" 1 mm qadam.

## 6. Ochiq qarorlar (hujjat §15)
Yakuniy narx va sinov muddati, GPU limitlari, do'kon billing, material asset jarayoni, qo'llab-quvvatlanadigan qurilmalar ro'yxati.
