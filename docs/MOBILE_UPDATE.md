# Mobil ilovani yangi holatga moslash

> **Kimga:** Mac'dagi Claude / dasturchi. Ilova hozir video yuboradi. Endi asosiy usul: **8 ta rasm + giroskop burchagi**.
> API'ning to'liq tavsifi: `API_v1.md`. Bu fayl `IOS_APP_SPEC.md` bilan zid kelsa, **shu fayl to'g'ri**.

## 1. Nima o'zgaradi

| | Oldin | Endi |
|---|---|---|
| Usta nima oladi | Bitta video | Mebel atrofida 8 ta rasm |
| Tomonlar | Server videodan topadi | Ilova har rasmning burchagini yuboradi |
| Xato rasm | Natijadan keyin bilinadi | Olingan zahoti tekshiriladi (`photo-check`) |
| Video | Asosiy | Zaxira usul, o'chirilmaydi |

O'zgarmaydi: API kaliti, holatni so'rash, fayl yuklab olish, retry / cancel / delete, o'lcham kiritish.

## 2. Server manzili

- Asosiy: `https://banda-ms-7d25.tail2c215a.ts.net` (serverda `tailscale serve` yoqilgan bo'lsa).
- Har so'rovda header: `X-API-Key: <kalit>`. Kalit bu faylda yo'q, uni egasidan oling.
- Ulanish testi: `GET /api/v1/jobs?limit=1` → `200`. `401` bo'lsa kalit xato.

## 3. Burchak qoidasi (eng muhim)

```
              ORQA 180
                 |
  O'NG 270 --- mebel --- CHAP 90        (tepadan ko'rinish)
                 |
               OLD 0   <- usta shu yerdan boshlaydi
```

- Chap va o'ng **mebelning o'ziniki**, ustaning emas. Usta mebelning oldida unga qarab tursa,
  mebelning chap tomoni ustaning **o'ng qo'li** tarafida bo'ladi.
- Usta old tomondan **o'ngga yurib** boshlasa burchak o'sadi: 0 → 45 → 90 → 180 → 270.
- Chapga yurib boshlasa: 0 → 315 → 270 → 180 → 90. Bu ham to'g'ri.
- Tekshirish: 90° rasmda mebelning old tomoni rasmning **chap** tarafiga qaragan bo'ladi.
- Mebel joyidan qimirlamaydi. Usta aylanadi. Mebel aylantirilsa giroskop noto'g'ri ko'rsatadi.

### Hisoblash

`CMMotionManager`, `.xArbitraryZVertical`, 30 Hz. Kompas kerak emas (metall yonida adashadi).

```swift
/// Orqa kamera qaragan yo'nalish, gradus. Tepadan qaraganda soat strelkasiga teskari o'sadi.
func cameraHeading(_ motion: CMDeviceMotion) -> Double? {
    let m = motion.attitude.rotationMatrix
    let fx = -m.m31, fy = -m.m32                       // kamera (-Z) ning gorizontal qismi
    guard hypot(fx, fy) > 0.3 else { return nil }      // telefon yerga yoki shiftga qaragan
    return atan2(fy, fx) * 180 / .pi
}

/// 0..<360
func azimuth(_ heading: Double, front: Double) -> Double {
    let d = (heading - front).truncatingRemainder(dividingBy: 360)
    return d < 0 ? d + 360 : d
}

/// Ikki burchak orasidagi eng qisqa farq. 359 va 1 orasi 2 gradus.
func angleDiff(_ a: Double, _ b: Double) -> Double {
    abs((a - b + 540).truncatingRemainder(dividingBy: 360) - 180)
}
```

⚠️ Bu formula **haqiqiy telefonda hali sinalmagan**. Avval §8 dagi 1-sinovni bajaring.
O'qlar to'g'riligini Debug rejimda shunday tekshiring: telefon istalgan holatda tursa ham,
`gravity` taxminan `-(m13, m23, m33)` ga teng bo'lishi kerak.
Agar u `-(m31, m32, m33)` ga teng chiqsa, formulada `m31, m32` o'rniga `m13, m23` ni oling.

## 4. Rasmga olish ekrani

**Boshlash:** "Mebelning old tomoniga turing va rasmga oling". Shu rasm paytidagi `heading` = 0°.
Old rasm qayta olinsa, 0° o'zgaradi. Shuning uchun boshqa rasmlarni ham o'chirib, qaytadan boshlang.

**8 ta nuqta:** 0, 45, 90, 135, 180, 225, 270, 315. Ekranda halqa bo'lib ko'rinadi.

| Nuqta | Holati |
|---|---|
| 0, 90, 180, 270 | Majburiy |
| 45, 135, 225, 315 | Ixtiyoriy. Hozir 3D shakl faqat 4 majburiy rasmdan yasaladi |

**Qachon rasmga olinadi** (uchalasi birga bajarilsa):
1. `angleDiff(azimuth, nuqta) <= 10`
2. `rotationRate` uzunligi `< 0.3 rad/s`
3. Shu holat 0.5 soniya saqlangan

Shunda telefon tebranadi va rasm o'zi olinadi. Qo'lda olish tugmasi ham bo'lsin.
Burchakni rasm **olingan paytdagi** qiymatdan saqlang, nuqtaning yaxlit qiymatidan emas.

**Ekrandagi yozuvlar**

| Holat | Yozuv |
|---|---|
| Nuqtagacha yo'l bor | "Aylanishda davom eting" |
| Nuqtaga yetdi | "To'xtang, qimirlamang" |
| Burchak `nil` | "Telefonni tik tuting" |
| Rasm yaxshi | Nuqta yashil |
| Rasm yomon | Nuqta qizil, sababi va "Qayta olish" |
| Server javob bermadi | Nuqta kulrang: "Tekshirilmadi". Davom etsa bo'ladi |

Ilova fonga o'tsa yoki giroskop to'xtasa, 0° yo'qolishi mumkin. Unda "Old tomondan qayta boshlang" deng.

**Rasm fayli:** JPEG, uzun tomoni 2048 px, sifat 0.9. HEIC qabul qilinmaydi.
Yorug'lik va fokus birinchi rasmdan keyin qotirilsin, shunda rang bir xil chiqadi.

## 5. Rasmni tekshirish: `POST /api/v1/photo-check`

`multipart/form-data`, maydon: `photo`. Javob 2-3 soniyada keladi (tarmoqdan tashqari), shuning uchun fonda yuboring.

```json
{ "ok": false, "issues": [{ "code": "cut_off", "message": "..." }],
  "quality_score": 47.7, "coverage": 0.49, "edge_fraction": 0.53 }
```

| `code` | Yozuv | Davom etsa bo'ladimi |
|---|---|---|
| `cut_off` | "Mebel kadrga sig'madi, orqaga yuring" | Yo'q, qayta olinsin |
| `no_object` | "Mebel topilmadi" | Yo'q, qayta olinsin |
| `too_far` | "Yaqinroq keling" | Ha |
| `blurry` | "Rasm xira" | Ha |
| `too_dark` | "Chiroqni yoqing" | Ha |
| `overexposed` | "Juda yorug'" | Ha |

- `blurry` silliq va to'q rangli mebelda xato chiqishi mumkin. Shuning uchun u taqiqlamaydi, faqat ogohlantiradi.
- `cut_off` ham ba'zan xato chiqadi (fondagi narsa mebelga qo'shilib ketsa). 2 marta qayta olingandan keyin "Baribir ishlatish" tugmasini ko'rsating.
- Bu tekshiruv odamni topmaydi. Kadrda odam bo'lmasligini usta o'zi kuzatadi.
- Notanish `code` kelsa, ilova buzilmasin: `message` ni ko'rsating.

## 6. Yuborish: `POST /api/v1/jobs`

| Maydon | Qiymat |
|---|---|
| `name` | Mahsulot nomi |
| `photos` | Har rasm uchun takrorlanadi, 20 tagacha |
| `angles` | `[0, 46.2, 91.0, 134.8, 181.3, 224.9, 268.7, 314.1]`, **rasmlar bilan bir tartibda** |
| `dimension_axis`, `dimension_value`, `dimension_unit` | Masalan `height`, `108`, `cm` |
| `external_id` | Ilovadagi UUID |
| `category` | Ixtiyoriy |

`views` va `video` yuborilmaydi. Javob: `202`, ichida `job_id`.

Server har tomonga 25° ichidagi eng yaqin rasmni oladi. Xatolar (`400`), matni `detail` ichida:
- 0° atrofida rasm yo'q;
- burchaklar soni rasmlar soniga teng emas;
- rasm formati noto'g'ri.

```swift
for p in photos {       // photos va angles bitta massivdan olinadi, tartib buzilmaydi
    form.addFile("photos", filename: p.file.lastPathComponent, mime: "image/jpeg", url: p.file)
}
let angles = try JSONEncoder().encode(photos.map { ($0.azimuth * 10).rounded() / 10 })
form.addField("angles", String(decoding: angles, as: UTF8.self))
```

## 7. Kodda o'zgaradigan joylar

```swift
struct CapturedPhoto: Codable, Identifiable {
    let id: UUID
    let target: Int            // 0, 45, ... 315
    let file: URL
    let azimuth: Double
    var check: PhotoCheck?     // nil = tekshirilmagan
}
struct PhotoCheck: Codable {
    let ok: Bool
    let issues: [Issue]
    let qualityScore: Double
    struct Issue: Codable { let code: String; let message: String }
}
struct ResultWarning: Codable { let view: String; let issue: String }

// JobResult ichiga:          let warnings: [ResultWarning]?
// ThreeDService ichiga:      func checkPhoto(_ file: URL) async throws -> PhotoCheck
//                            func createJob(photos: [CapturedPhoto], ...) async throws -> Job
```

- `convertFromSnakeCase` yoqilgan bo'lsin.
- Mahalliy bazaga `photos` qo'shiladi. Eski video yozuvlari ochilishi kerak.
- `retry` **yangi `job_id`** qaytaradi. Eskisini almashtirib saqlang.
- `retry` o'sha rasmlarni ishlatadi. Yangi rasm olinsa, yangi vazifa yarating.
- `delete` o'sha mahsulotning hamma vazifa va fayllarini o'chiradi.

**Natija ekranida:**

| Serverdan | Ko'rsatish |
|---|---|
| `warnings` bo'sh emas | "Orqa tomondagi rasm xira chiqqan, qayta olsangiz model yaxshilanadi" |
| `views_ai_estimated` ichida `left`, `right` yoki `back` | "Bu tomonni AI taxmin qildi" |
| `scale` = `estimated` | "O'lcham taxminiy" |

`views_ai_estimated` ichida `top` va `bottom` doim bo'lishi mumkin, ular uchun ogohlantirmang.

## 8. Sinovlar (shu tartibda)

1. [ ] **Burchak:** old tomonda 0. O'ngga yurib 90° aylaning → taxminan 90. Orqada → 180.
       To'liq aylanib qaytganda 0 dan farqi 10° dan kam.
       90 o'rniga 270 chiqsa: `heading - front` ni `front - heading` ga almashtiring.
2. [ ] Telefonni qiya yoki yotiq tutganda ham burchak sakramaydi.
3. [ ] Mebelning yarmi kadrdan tashqarida → `cut_off`.
4. [ ] 8 ta rasm → `done`, `views_used` ichida 4 tomon bor.
5. [ ] Chapga yurib olinganda ham chap va o'ng almashmagan (bir tomoni boshqacha mebel bilan).
6. [ ] AR'dagi o'lcham ruletka bilan solishtirilgan.
7. [ ] Internet uzilsa, rasmlar yo'qolmaydi.
8. [ ] Eski video usuli ham ishlaydi.

## 9. Ma'lum kamchiliklar

- Rasm usuli faqat **videodan kesilgan 6 ta kadrda** sinalgan. iPhone rasmlari bilan sinalmagan.
- O'sha sinovda suyanchiq orqasida ortiqcha bo'lak chiqdi. Bo'yi 99.2 sm bo'ldi, videodan yasalganda 108.7 sm edi. Qaysi biri to'g'riligi o'lchanmagan.
- Qora mebel kulrangroq chiqadi. Bu server tomonida, ilovada tuzatilmaydi.
- Bitta model 2-6 daqiqa oladi, navbat bilan.
