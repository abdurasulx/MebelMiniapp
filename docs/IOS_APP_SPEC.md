> ⚠️ Rasmga olish qismi yangilangan: avval `MOBILE_UPDATE.md` ni o'qing. Zid joyda o'sha fayl to'g'ri.

# iOS ilova — "Vida 3D Capture" (usta uchun) — texnik topshiriq

> **Kimga:** Mac'dagi Claude / dasturchi. Xcode'da shu fayl asosida iPhone ilovasini yozing.
> **Birga o'qing:** `PROJECT_BRIEF.md` (loyihaning umumiy rasmi) va `API_v1.md` (AI server API'sining to'liq tavsifi).

---

## 0. Qisqacha

Usta iPhone'da mebelni **video** qilib oladi (atrofidan aylanib), **bitta o'lchamini** kiritadi → video AI serverga
yuboriladi → ~2–4 daqiqadan keyin **3D model** tayyor bo'ladi → usta uni iPhone'da **AR** bilan xonada ko'radi va tasdiqlaydi.

Hozirgi bosqich — **prototip / sinov**: ilova AI server bilan Tailscale tarmog'i orqali to'g'ridan-to'g'ri ishlaydi.
Keyinchalik (production) ilova vidamarket backend'i orqali ishlaydi — shuning uchun tarmoq qismi almashtiriladigan qilib yozilsin (§6).

---

## 1. Tarmoq (Tailscale)

Mac, iPhone va AI server (Linux, RTX 4070 Ti) bitta **tailnet**da.

| | |
|---|---|
| AI server (MagicDNS) | `banda-ms-7d25.tail2c215a.ts.net` |
| AI server (Tailscale IP) | `100.90.116.106` |
| Port | `8000` (studiya UI + API) |

### Tavsiya etiladi: `tailscale serve` orqali HTTPS

Linux kompyuterda (bir marta):

```bash
tailscale serve --bg 8000
```

Shundan keyin API manzili: **`https://banda-ms-7d25.tail2c215a.ts.net`** — haqiqiy sertifikat bilan, faqat tailnet ichida ko'rinadi.
iOS ATS (App Transport Security) istisnolari **kerak emas**, server esa `127.0.0.1`da qolaveradi.

### Muqobil: oddiy HTTP

Server `./start.sh --lan` bilan ishga tushiriladi → `http://100.90.116.106:8000`.
Bu holda `Info.plist`'da **faqat Debug** uchun ATS istisnosi kerak (`NSAllowsLocalNetworking` yoki shu domen uchun
`NSExceptionAllowsInsecureHTTPLoads`). Release'ga tushmasin.

### Ulanishni tekshirish (Mac terminalida)

```bash
curl -s -o /dev/null -w "%{http_code}\n" https://banda-ms-7d25.tail2c215a.ts.net/api/v1/jobs -H "X-API-Key: $AI3D_KEY"
# 200 → hammasi joyida; 401 → kalit noto'g'ri; 000 → server/tarmoq ishlamayapti
```

---

## 2. Konfiguratsiya va API kaliti

- `AI3D_BASE_URL` va `AI3D_API_KEY` — `Config.xcconfig` (gitignore qilingan) → `Info.plist` → `Bundle.main`.
  Kalitni kodga yoki git'ga **yozmang**. Kalitni foydalanuvchi alohida beradi (AI serverdagi `data/api_key.txt`).
- Ilovada yashirin **"Dasturchi sozlamalari"** ekrani: base URL, kalit (Keychain'da saqlansin), "Ulanishni tekshirish" tugmasi.
- ⚠️ Kalitni ilova ichida saqlash **faqat prototip** uchun. Production'da ilovada AI kaliti bo'lmaydi — ilova vidamarket
  backend'iga o'z foydalanuvchi tokeni bilan murojaat qiladi (§6).

---

## 3. Texnologiyalar

- **Swift 5.9+, SwiftUI**, iOS **17+**, `async/await`, `@Observable`.
- **AVFoundation** — video olish (`AVCaptureSession` + `AVCaptureMovieFileOutput`).
- **CoreMotion** — `CMMotionManager.deviceMotion` (yaw) — aylanish progressi uchun.
- **URLSession** — multipart yuklash (fon rejimida ham), polling.
- **QuickLook / ARKit** — `QLPreviewController` + `ARQuickLookPreviewItem` (USDZ ni AR'da ko'rish).
- **SceneKit** yoki **RealityKit** — USDZ ni oddiy 3D ko'rinishda aylantirib ko'rish.
- **SwiftData** — mahalliy tarix (so'rovlar ro'yxati).
- Tashqi kutubxonalar shart emas.

---

## 4. Ekranlar va oqim

```
Bosh ekran (so'rovlar ro'yxati) ─▶ Yangi mahsulot ─▶ Video olish ─▶ O'lcham ─▶ Yuklash ─▶ Holat ─▶ Natija (3D / AR) ─▶ Tasdiqlash
```

### 4.1 Bosh ekran
- Avvalgi so'rovlar ro'yxati: thumbnail, nomi, holati (navbatda / ishlanmoqda N% / tayyor / xato), sana.
- "＋ Yangi 3D" tugmasi.
- Ochiq so'rovlar uchun ilova ochilganda holat avtomatik yangilansin.

### 4.2 Yangi mahsulot
- **Nomi** (majburiy, ≤120 belgi).
- **Kategoriya** (ixtiyoriy, tanlov): `sofa, armchair, chair, table, bed, wardrobe, cabinet, kitchen, dresser, shelf, tv_stand, office`
  + "Bilmayman" (yuborilmaydi → AI o'zi aniqlaydi). O'zbekcha nomlar bilan ko'rsating (divan, kreslo, stul, stol, karavot, shkaf, …).

### 4.3 Rasmga olish (giroskop nazoratida) — eng muhim ekran
AI natijasining sifati deyarli butunlay rasmlarga bog'liq. Rasm videodan tiniqroq bo'ladi va tomoni aniq ma'lum
(iPhone rasmlarida hali sinalmagan). Shuning uchun asosiy rejim — **rasm**, video — muqobil.

**Olishdan oldin** — qisqa ko'rsatma kartasi (rasm/animatsiya bilan):
1. Mebel to'liq kadrga sig'sin, atrofida bo'sh joy qolsin (oyoqlari ham!).
2. Kadrda **odam, qo'l bo'lmasin**.
3. **Old tomondan boshlang**, keyin mebel atrofida aylanib boring — ilova qayerda rasmga olishni o'zi aytadi.
4. Telefon mebel balandligining taxminan o'rtasida, biroz yuqoridan; masofa bir xil; yorug' joyda.

**Burchakni hisoblash (CoreMotion):**
- `CMMotionManager.startDeviceMotionUpdates(using: .xArbitraryZVertical)`, ~30 Hz.
- Kamera qaragan yo'nalish = qurilma `-Z` o'qi. Uni gorizontal tekislikka proyeksiya qilib, burchak oling
  (telefon portret/landshaft holatidan qat'i nazar to'g'ri ishlaydi):
  ```swift
  let m = motion.attitude.rotationMatrix          // reference -> device
  let fx = -m.m31, fy = -m.m32                    // camera (-Z) direction in the horizontal plane
  let heading = atan2(fy, fx) * 180 / .pi         // gradus, soat strelkasiga qarshi (+)
  ```
- **Birinchi (old) rasm** olinganda `heading0 = heading`. Keyingi har biri uchun
  `azimuth = (heading - heading0 + 360).truncatingRemainder(dividingBy: 360)`.
  Mebelning **chap** tomoniga yurilsa azimuth **o'sadi** (0 → 90 → 180 → 270). Agar usta teskari yo'nalishda
  (o'ng tomondan) aylansa, qiymatlar 360 → 270 → … bo'lib kamayadi — bu ham to'g'ri, serverga shunday yuboriladi.
- Agar sinovda chap/o'ng teskari chiqsa — belgini almashtiring (`heading0 - heading`); qoida: **90° = mebelning o'z chap tomoni**
  (old tomoni rasmning chap tarafida ko'rinadi).

**Olish oqimi — 8 ta nishon (har 45°):** `0, 45, 90, 135, 180, 225, 270, 315`
- Ekranda aylana: 8 ta nuqta; joriy azimuth ko'rsatkich bilan. Majburiy 4 tasi katta: **Old · Chap · Orqa · O'ng**.
- Usta nishonga **±10°** yaqinlashganda: tebranish (haptic) + "Hozir rasmga oling" (yoki telefon 0.5 s qimirlamasa — avtomatik suratga olish).
- Suratga olishda `deviceMotion.rotationRate` kichik bo'lishi kerak (< ~0.3 rad/s), aks holda "Qimirlamang".
- Har bir rasm olinganda **darhol** `POST /api/v1/photo-check` (fon rejimida, ~2 s — usta shu orada keyingi nishonga yuradi) → `ok: false` bo'lsa nuqta qizil + sabab
  (`cut_off` → "Orqaga bir qadam", `blurry` → "Qimirlamang", …) va "Qayta olish". Yashil bo'lsa keyingi nishon.
- Har rasm uchun saqlang: fayl (JPEG, uzun tomoni ~2048 px, sifat 0.9 — **HEIC emas**), `azimuth`, `pitch`.
- "Tayyor" tugmasi faqat **Old, Chap, Orqa, O'ng** yashil bo'lganda faol (qolgan 4 tasi — tavsiya).
- Telefon pitch'i juda katta bo'lsa (tepadan / pastdan): "Telefonni mebel o'rtasi balandligida tuting".

**Serverga:** rasmlar `photos` maydonida, burchaklar xuddi shu tartibda `angles` maydonida (JSON), masalan
`[0, 44, 91, 133, 182, 226, 268, 312]`. `views` yubormang — server burchakdan o'zi aniqlaydi.

**Muqobil — video rejimi:** eski tartib (mebel atrofida 30–60 s aylanish, har tomonda 1–2 s to'xtash) — `video` maydoni bilan.
Giroskop halqasi u yerda ham foydali (qaysi tomon olinmagani ko'rinadi).

### 4.4 O'lcham
- Majburiy (yoki ochiq "o'tkazib yuborish" + kuchli ogohlantirish): **bitta** o'lcham — Bo'yi / Eni / Chuqurligi tanlovi + qiymat + birlik (sm standart, mm, m).
- Kichik sxema-rasm qaysi o'lcham qaysi ekanini ko'rsatsin.
- Tushuntirish: "Bu AR'da mebel to'g'ri kattalikda ko'rinishi uchun kerak. Ruletka bilan o'lchang."
- Tekshiruv: 5 sm … 500 sm oralig'ida.

### 4.5 Yuklash
- 8 ta rasm ~5–10 MB. Video rejimida 50–300 MB — kerak bo'lsa `AVAssetExportSession` bilan 1080p HEVC'ga siqing.
- Multipart tanani **vaqtinchalik faylga** yozing va `URLSession` **background** konfiguratsiyasi bilan `uploadTask(with:fromFile:)` —
  ilova yopilsa ham yuklash davom etsin. Progress bar.
- Xato bo'lsa — "Qayta urinish" (video telefonda saqlanib turadi).

### 4.6 Holat
- `GET /api/v1/jobs/{job_id}` — ekran ochiq bo'lganda har **5 s**, fonda kerak emas (ilova ochilganda yangilanadi).
- Ko'rsatish:
  - `queued` → "Navbatda: oldingizda N ta" (`queue_position`).
  - `processing` → bosqich nomi + `progress` %. Bosqichlar o'zbekcha:
    `video` "Videodan kadrlar tanlanmoqda", `analyze` "Rasmlar tahlil qilinmoqda", `shape` "3D shakl yasalmoqda",
    `texture` "Rang va tekstura", `bake` / `pbr` "Materiallar", `export` "Fayllar tayyorlanmoqda".
  - `failed` → `error` matni + "Qayta video olish" va (texnik xato bo'lsa) "Qayta urinish" (`POST .../retry`).
  - `cancelled` → ro'yxatda kulrang.
- "Bekor qilish" tugmasi → `POST /api/v1/jobs/{id}/cancel`.
- Ixtiyoriy: tayyor bo'lganda mahalliy bildirishnoma (keyinchalik push — backend orqali).

### 4.7 Natija
- `thumbnail`, o'lchamlar: **Eni × Bo'yi × Chuqurligi (sm)** (`result.dimensions_cm`).
- **"AR'da ko'rish"** — `files/usdz` ni yuklab olib (API kaliti header'da) `Documents/`ga saqlang, keyin:
  ```swift
  let item = ARQuickLookPreviewItem(fileAt: localUSDZ)
  item.allowsContentScaling = false   // haqiqiy o'lchamda ko'rsatish — kattalashtirib/kichiklashtirib bo'lmaydi
  ```
  va `QLPreviewController` bilan oching (SwiftUI'da `UIViewControllerRepresentable`).
- **"3D ko'rish"** — o'sha USDZ ni SceneKit/RealityKit'da aylantirib ko'rish.
- Ogohlantirishlar:
  - `result.scale == "estimated"` → "O'lcham kiritilmagan — AR'dagi kattalik taxminiy".
  - `result.video.views_missing` bo'sh emas → "Videoda {chap/orqa/…} tomon topilmadi. Yaxshiroq natija uchun shu tomonni ham oling."
  - `result.views_ai_estimated` ichida `back` bo'lsa → "Orqa tomoni AI tomonidan taxmin qilingan — tekshiring".
- Tugmalar: **"Tasdiqlash"** (prototipda mahalliy belgi; production'da backend'ga yuboriladi) / **"Qayta olish"**.
- Prototipda: "O'chirish" → `DELETE /api/v1/jobs/{id}` (serverdan fayllarni ham o'chiradi).

---

## 5. API qisqacha (to'liq — `API_v1.md`)

Hamma so'rovlarda header: `X-API-Key: <kalit>`.

| Amal | So'rov |
|---|---|
| Rasmni tekshirish | `POST /api/v1/photo-check` — `photo` (bitta fayl) → `{ ok, issues: [{code, message}], quality_score }` |
| Yaratish (rasm) | `POST /api/v1/jobs` — `name`, `photos` (bir necha marta), `angles` (JSON, rasmlar tartibida), `dimension_*`, ixtiyoriy `category`, `external_id` |
| Yaratish (video) | `POST /api/v1/jobs` — `multipart/form-data`: `name`, `video` (fayl, `.mov`/`.mp4`), `dimension_axis` (`width`/`height`/`depth`), `dimension_value`, `dimension_unit` (`cm`), ixtiyoriy `category`, `external_id` (ilovadagi mahalliy UUID), `quality` (`standard`) → `202` + `{ job_id, status: "queued", ... }` |
| Holat | `GET /api/v1/jobs/{job_id}` → `status`, `stage`, `progress`, `queue_position`, `error`, `result` |
| Fayl | `GET /api/v1/jobs/{job_id}/files/{glb\|usdz\|thumbnail\|glb_full}` |
| Qayta urinish | `POST /api/v1/jobs/{job_id}/retry` → yangi `job_id` |
| Bekor qilish | `POST /api/v1/jobs/{job_id}/cancel` |
| O'chirish | `DELETE /api/v1/jobs/{job_id}` |

Xato kodlari: `400` (fayl/format/o'lcham noto'g'ri — `detail` matnini ko'rsating), `401` (kalit), `404` (vazifa yo'q), `409` (bu holatda mumkin emas), `422` (maydon yetishmaydi).

Swift modellari (`Codable`, `snake_case` → `keyDecodingStrategy = .convertFromSnakeCase`):

```swift
struct Job: Codable, Identifiable {
    var id: String { jobId }
    let jobId: String
    let externalId: String?
    let name: String?
    let status: String          // queued | processing | done | failed | cancelled
    let stage: String?
    let progress: Double?
    let message: String?
    let error: String?
    let queuePosition: Int?
    let result: JobResult?
}
struct JobResult: Codable {
    let files: [String: FileRef]          // "glb", "usdz", "glb_full", "thumbnail"
    let dimensionsCm: Dimensions?
    let scale: String?                    // calibrated | estimated
    let category: String?
    let viewsUsed: [String]?
    let viewsAiEstimated: [String]?
    let video: VideoInfo?
    let warnings: [Warning]?          // [{view, issue}] - model qurilgan rasmlardagi muammolar
}
struct Warning: Codable { let view: String; let issue: String }
struct FileRef: Codable { let url: String; let size: Int }   // url — base URL'ga nisbiy yo'l
struct Dimensions: Codable { let width: Double; let height: Double; let depth: Double }
struct VideoInfo: Codable { let viewsFound: [String]?; let viewsMissing: [String]? }
```

Noma'lum maydonlarni e'tiborsiz qoldiring — API faqat yangi maydon **qo'shadi**, mavjudlarini o'zgartirmaydi.

---

## 6. Arxitektura

```
Views (SwiftUI) ─▶ ViewModels (@Observable) ─▶ protocol ThreeDService ─┬─ DirectAI3DService   (hozir: AI serverga to'g'ridan-to'g'ri, kalit bilan)
                                                                        └─ VidamarketService    (keyin: vidamarket backend orqali, foydalanuvchi tokeni)
```

```swift
protocol ThreeDService {
    func checkPhoto(_ jpeg: Data) async throws -> PhotoCheck                    // POST /photo-check
    func createJob(name: String, photos: [CapturedPhoto], dimension: Dimension?, category: String?, localId: UUID,
                   progress: @escaping (Double) -> Void) async throws -> Job   // photos + angles
    func createJob(name: String, video: URL, dimension: Dimension?, category: String?, localId: UUID,
                   progress: @escaping (Double) -> Void) async throws -> Job   // muqobil: video
    func job(_ id: String) async throws -> Job
    func download(_ id: String, kind: String) async throws -> URL   // mahalliy fayl
    func retry(_ id: String) async throws -> Job
    func cancel(_ id: String) async throws
    func delete(_ id: String) async throws
}
```

- `struct CapturedPhoto { let file: URL; let azimuth: Double; let pitch: Double }`,
  `struct PhotoCheck: Codable { let ok: Bool; let issues: [Issue]; let qualityScore: Double }`, `struct Issue: Codable { let code: String; let message: String }`.
- **Burchakni tekshirish (birinchi kunning o'zida):** old tomondan rasm → mebelning chap tomoniga 90° yuring → azimuth ≈ **+90** chiqishi kerak.
  Teskari chiqsa — formulada belgini almashtiring; ~0 chiqsa — `rotationMatrix`ning ustun/qatorini almashtiring (`m13, m23`).
- Mahalliy model (SwiftData): `CaptureRequest { localId, name, category, videoPath, dimension, jobId, status, stage, progress, error, dims, thumbnailPath, usdzPath, approved, createdAt }`.
- Video yuborilmaguncha (va yuborilgandan keyin ham, natija tayyor bo'lguncha) telefonda saqlanadi — qayta yuborish uchun.

---

## 7. Ruxsatlar (`Info.plist`)

- `NSCameraUsageDescription` — "Mebelni 3D model qilish uchun video olish".
- `NSMotionUsageDescription` — "Mebel atrofida aylanishni kuzatish uchun".
- `NSMicrophoneUsageDescription` kerak emas — videoni **ovozsiz** yozing.
- Background mode: fon yuklash uchun alohida mode shart emas (background `URLSession` yetarli).

---

## 8. Bosqichlar (tavsiya etilgan tartib)

1. **Skelet:** loyiha, `Config.xcconfig`, Dasturchi sozlamalari, "Ulanishni tekshirish" → `200`.
2. **API qatlami:** `DirectAI3DService` + modellar. Telefonda tayyor videoni (Photos'dan tanlab) yuborib, holatni kuzatib, USDZ ni AR'da ochish — **to'liq oqim birinchi shu yerda ishlasin**.
3. **Kamera ekrani:** AVFoundation (`AVCapturePhotoOutput`) + ko'rsatma kartasi.
4. **Giroskop aylanasi**: 8 ta nishon, haptic, `photo-check` bilan darhol tekshiruv, qayta olish.
5. **O'lcham ekrani**, tarix ro'yxati, SwiftData.
6. **Natija ekrani:** 3D ko'rish, AR, ogohlantirishlar, tasdiqlash.
7. Sayqal: fon yuklash, xatolarni qayta urinish, o'zbekcha matnlar (keyin rus tili — `Localizable.xcstrings`).

## 9. Sinov ro'yxati

- [ ] Ulanish: Tailscale yoqilgan / o'chirilgan (o'chirilgan bo'lsa tushunarli xabar: "AI serverga ulanib bo'lmadi — Tailscale yoqilganmi?").
- [ ] Noto'g'ri kalit → `401` → tushunarli xabar.
- [ ] 30–60 s video, o'lcham bilan → `done`, AR'da haqiqiy kattalikda (ruletka bilan solishtiring).
- [ ] O'lchamsiz → `scale: estimated` ogohlantirishi.
- [ ] Kadrda odam bor video → natija / `error` matni to'g'ri ko'rsatiladi.
- [ ] Yuklash paytida ilovani yopish → yuklash davom etadi yoki qayta urinish taklif qilinadi.
- [ ] Ikki so'rovni ketma-ket yuborish → ikkinchisida `queue_position` ko'rinadi.
- [ ] Bekor qilish, qayta urinish, o'chirish.

## 10. Cheklovlar va eslatmalar

- AI server bitta GPU — vazifalar **navbat bilan**; har biri ~2–4 daqiqa.
- AI server Linux kompyuterda; u o'chiq bo'lsa yoki Tailscale uzilsa — ilova buni chiroyli ko'rsatishi kerak.
- AI ko'rmagan tomonni taxmin qiladi — natija tasdiqlanmasdan saytga chiqmasin.
- Production'da: kalit ilovadan olib tashlanadi, `VidamarketService` ga o'tiladi, fayllar vidamarket CDN'idan (`https://`) beriladi.
