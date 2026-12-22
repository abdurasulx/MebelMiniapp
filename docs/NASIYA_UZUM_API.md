# Uzum Nasiya API: qanday ishlaydi va VIDA Market’ga qanday ulanadi

Tayyorlangan sana: 2026-12-22. Bu hujjat **o‘rganish natijasi**, kod yozilmagan.

## 0. Eng muhim xulosalar

1. **Uzum Nasiya “to‘lov” emas, “shartnoma” (kredit) oqimi.** Mijoz tovarni Uzum’dan bo‘lib to‘lashga oladi, Uzum **butun summani** savdo qiluvchiga to‘laydi, mijoz esa Uzum’ga ustama bilan qaytaradi.
2. **Shartnomani mijoz Uzum’ning o‘z oynasida (WebView) imzolaydi.** Biz imzolay olmaymiz, biz faqat shartnoma yaratamiz, keyin imzolanganini bilib, **o‘zimiz tasdiqlaymiz** (`contracts/confirm`). Faqat shundan keyin Uzum pul to‘laydi.
3. **Uzum bizga hech qachon xabar yubormaydi (webhook yo‘q).** Imzolanganini bilish uchun statusni **o‘zimiz so‘rab turishimiz (polling)** kerak.
4. **Mijoz Uzum’da ro‘yxatdan o‘tgan va tasdiqlangan bo‘lishi kerak, shartnomadan OLDIN.** Sizning tartibingizda (“avval buyurtma, sotuvchi tasdig‘i, keyin mijoz shaxsini bildirsin”) bu bosqich API talabiga zid, 8-bo‘limda moslashtirilgan variant bor.
5. **Savdogar — VIDA.** Siz aytganingizdek VIDA firmadan tovarni sotib oladi, **o‘zining 4% ustamasini** qo‘yib mijozga nasiyaga sotadi. Demak Uzum shartnomasi va Uzum to‘lovi **VIDA nomiga** bo‘ladi, firmalar Uzum bilan to‘g‘ridan-to‘g‘ri ishlamaydi (12-bo‘lim).
6. **Anorbank uchun ochiq API topilmadi.** Uni hozir qurib bo‘lmaydi (9-bo‘lim).
7. Rasmiy hujjat (`developer.uzumbank.uz/en/nasiya`) JavaScript bilan yuklanadi, men uni to‘liq ocha olmadim. Quyidagi texnik ma’lumot Uzum’ning OpenAPI spetsifikatsiyasi (v1.0.2) nusxasidan olingan. **Tarif, sandbox va ba’zi kodlarning ma’nosi hujjatda yo‘q**, ular Uzum menejeridan so‘raladi.

## 1. Manbalar va ishonchlilik

| Manba | Nima | Ishonch |
|---|---|---|
| Uzum Nasiya Partner API OpenAPI 1.0.2 (`artifacts.apis.io/uzum/openapi/uzum-api-mfo-api-openapi.yml`) | 8 ta endpoint, maydonlar, kodlar | Rasmiy spetsifikatsiya nusxasi (uchinchi katalog orqali). Maydon nomlari to‘g‘ri deb olinadi |
| GlowDermatology/backend PR #34 va `docs/integrations/uzum-nasiya.md` | Boshqa jamoaning haqiqiy integratsiyasi (hali sinovda, “fake” rejimda), ish tartibi, ochiq savollar | Ikkinchi darajali: shu spetsifikatsiyaga asoslangan, ba’zi joylari taxmin |
| Rasmiy sahifa `developer.uzumbank.uz/en/nasiya` | Hujjat portali | Brauzer JS’siz ochilmadi |

Quyida **[spets]** — spetsifikatsiyada yozilgan, **[taxmin]** — boshqa jamoa kuzatuvi yoki xulosa.

## 2. Ulanish

- Bazaviy manzil: `https://merchants-api.uzumnasiya.uz` (production; sandbox manzili hujjatda yo‘q).
- Hamma so‘rov **POST**, `Authorization: Bearer <JWT>` [spets].
- Token shartnoma tuzilgach beriladi, o‘zi olinmaydi [taxmin].
- **HTTP 200 ham xato bo‘lishi mumkin**: javob tanasidagi `status` (`success`/`error`) va `response_code` o‘qiladi [taxmin, ehtiyot uchun to‘g‘ri].
- Telefon formati: `998XXXXXXXXX` (12 raqam, plyussiz) [spets].

## 3. Endpointlar (8 ta)

| # | Endpoint | Vazifa |
|---|---|---|
| 1 | `POST /api/v1/buyers/check-status` | Telefon bo‘yicha mijoz holati, limit, mavjud tariflar, ro‘yxatdan o‘tish havolasi |
| 2 | `POST /api/v1/orders/calculate` | Savat bo‘yicha tariflar hisobi (ustamalar bilan) |
| 3 | `POST /api/v1/orders` | Shartnoma yaratish (imzolash havolasini qaytaradi) |
| 4 | `POST /api/v1/contracts/check-status` | Shartnoma holati (imzolanganmi) |
| 5 | `POST /api/v1/contracts/confirm` | Shartnomani tasdiqlash/faollashtirish (shundan keyin Uzum to‘laydi) |
| 6 | `POST /api/v1/contracts/cancel` | Shartnomani **to‘liq** bekor qilish |
| 7 | `POST /v3/buyers/send-code-sms` | Shartnomani faollashtirish uchun mijozga SMS-kod (4 xonali) yuborish |
| 8 | `POST /v3/buyers/check-code-sms` | SMS-kodni tekshirish |

### 3.1. `buyers/check-status`

So‘rov: `{ "phone": 998947871030 }` (butun son, 12 raqam).

Javob `data`:

| Maydon | Ma’no |
|---|---|
| `buyer_id` | Mijozning Uzum’dagi ID’si (keyingi so‘rovlarda `user_id`) |
| `status` | Mijoz holati kodi: 0, 1, 2, 4, 5, 8, 9, 10, 11, 12, 13, 14, 403 |
| `has_limit`, `balance` | Limit bormi va qancha (so‘m, satr) |
| `available_periods[]` | Mavjud muddatlar: `period` (masalan `"6 Default"`), `title_uz`, `title_ru`, `original_markup` (%), `discount_markup` (%), `available_balance` |
| `custom_discount` | Shaxsiy chegirma (%) yoki null |
| `is_in_black_list` | Qora ro‘yxat |
| `has_overdue_contracts` | Muddati o‘tgan shartnoma bor |
| `verified_at` | Tasdiqlangan vaqt yoki null |
| `webview` | **Ro‘yxatdan o‘tmagan mijoz uchun Uzum’ning ro‘yxatdan o‘tish havolasi** (`https://auth.uzumnasiya.uz/?phone=…`) |

Holat kodlari ma’nosi spetsifikatsiyada **yo‘q**. Boshqa jamoa kuzatuvi [taxmin]: `4` — tasdiqlangan, **faqat shu holatdagi mijoz xarid qila oladi**; ro‘yxatdan o‘tish turidagi holatlar (WebView o‘zi hal qiladi); rad etilgan holatlar (bloklangan, qora ro‘yxat, qarzdor, “markazga murojaat”). Aniq jadval Uzum’dan olinadi.

Misoldagi tariflar: `6 Default` ustama 26%, `12 Default` ustama 44% [spets, misol qiymat].

### 3.2. `orders/calculate`

So‘rov: `{ "user_id": <buyer_id>, "products": [ { "product_id": 1, "price": 10000, "amount": 2 } ] }`. `price` — **bitta tovar narxi, Uzum ustamasisiz**.

Javob: tariflar ro‘yxati. Har birida: `tariff` (shartnoma yaratishda `period` sifatida yuboriladi), `period_months`, `total` (ustama bilan jami), `origin` (ustamasiz), `month` (oylik to‘lov), `deposit` (boshlang‘ich badal), `first_payment_date`, `balance`, `is_available`, `status` (0 mavjud; 1/2 mavjud emas), `error_message`, `is_promo`, `is_mini_loan`, `client_photo_upload`, `products[]` (ustamali narxlar).

### 3.3. `orders` (shartnoma yaratish)

So‘rov: `user_id`, `period` (= `tariff`), `products[]` (`name`, `price`, `amount`, **`category`** (butun son), **`unit_id`** (butun son), ixtiyoriy `product_id`, `imei`), ixtiyoriy `callback` (imzodan keyin mijoz qaytadigan URL), ixtiyoriy `ext_order_id` (bizning buyurtma raqamimiz).

Javob `data`:
- `paymart_client`: `contract_id`, `order` (**ichki raqam, bekor qilishda kerak**), `price_month`, `total`, `fio`, `phone`, `available_balance`, `mini_balance`, `created_at`.
- `cart[]` — shartnomaga kirgan tovarlar (ustama bilan).
- `client_act_pdf` — mijoz akti (PDF havolasi).
- **`webview_path` — mijoz shartnomani imzolaydigan Uzum oynasi havolasi.**

Diqqat: spetsifikatsiyada `category` va `unit_id` qiymatlari ro‘yxati **berilmagan**. Mebel uchun to‘g‘ri ID’larni Uzum menejeri beradi.

### 3.4. `contracts/check-status`

So‘rov: `{ "contract_id": 5511 }`. Javob: `contract_status` (0, 1, 2, 3, 4, 5, 9), `is_signed` (imzo bormi), `type`, `created_at`, `updated_at`.

Shartnoma holatlari (spetsifikatsiyada nomlari yo‘q, boshqa jamoa kuzatuvi [taxmin]): `0` tasdiqlanmagan, `1` faol, `2` moderatsiyada (Uzum xodimi hal qiladi), `3`/`4` muddati o‘tgan, `5` bekor qilingan, `9` yopilgan.

### 3.5. `contracts/confirm`

So‘rov: `{ "contract_id": … }`. Muvaffaqiyatda shartnoma **faollashadi** va **imzolangan akt PDF havolasi** qaytadi (`client_act_pdf`).

`response_code`: `0` muvaffaqiyat, `4004` shartnoma topilmadi, `4009` holat noto‘g‘ri, `4010` allaqachon faollashtirilgan, `5003` hamkorga ruxsat yo‘q, `5005` hamkor ma’lumoti noto‘g‘ri, `1000` texnik xato (1000 yoki 5XX bo‘lsa qayta urinish).

### 3.6. `contracts/cancel`

So‘rov: `{ "contract_id": <order ichki raqami> }` (diqqat: bu yerda `contracts/…` nomi bo‘lsa ham `orders` javobidagi **`paymart_client.order`** beriladi, hujjatda shunday yozilgan).

Faqat **to‘liq** bekor qilish bor (qisman yo‘q). `response_code`: `0`, `4004`, `4009` (noto‘g‘ri holat), `4005`, `1000` (qayta urinish), `6001` (so‘rov limiti).

### 3.7. SMS-kod usuli (7 va 8)

`send-code-sms` (`phone`, `contract_id`) → 4 xonali SMS; `check-code-sms` (+ `code`) shartnomani faollashtiradi. Spetsifikatsiya: “shartnomani faollashtirish uchun”. **Production’da qaysi usul (WebView yoki SMS) ruxsat etilgani noma’lum**, menejerdan so‘raladi. Sxemada kod namunasi 6 xonali (`975498`), matnda 4 xonali deyilgan: ziddiyat.

## 4. Haqiqiy ish tartibi (Uzum tomonidan)

```
1. check-status(telefon)  ──► buyer_id, holat, limit, tariflar, [webview — ro'yxatdan o'tmagan bo'lsa]
2. Mijoz Uzum WebView'da ro'yxatdan o'tadi / shaxsini tasdiqlaydi (soatlar olishi mumkin)
3. calculate(buyer_id, tovarlar) ──► tariflar (oylik to'lov, ustama)
4. orders(buyer_id, tarif, tovarlar, ext_order_id, callback) ──► contract_id, order, webview_path
5. Mijoz webview_path'da shartnomani IMZOLAYDI
6. Biz contracts/check-status ni so'rab turamiz ──► is_signed = true
7. Biz contracts/confirm ──► shartnoma faol, Uzum savdogarga to'laydi
   (bekor qilish: contracts/cancel — faqat to'g'ri holatda)
```

## 5. Pul va narx

- **Mijoz to‘laydi:** tovar narxi + Uzum ustamasi (tarifga qarab, misolda 26% / 44%). Biz Uzum’ga yuboradigan `price` — **ustamasiz** narx.
- **Savdogar oladi:** buyurtmaning to‘liq summasi (ustamasiz) [taxmin]. Komissiya (Uzum ushlab qoladimi), to‘lov muddati: **noma’lum**.
- Shartnoma yaratilganda mijozning limiti band bo‘ladi; imzolanmasa bekor qilib limitni bo‘shatish kerak.
- **Narx birligi** (so‘m yoki tiyin) va kasr ruxsat etilganmi: hujjatda yo‘q (boshqa jamoa so‘mni butun deb oldi).
- **Fiskal chek** kim chiqaradi: noma’lum.

## 6. Cheklovlar va xavflar

1. **Webhook yo‘q**: har bir kutilayotgan shartnoma uchun fon vazifasi har ~60 soniyada holatni so‘raydi.
2. **`orders` yaratishda takrorlanishdan himoya yo‘q** (idempotency kaliti yo‘q) va `ext_order_id` bo‘yicha qidirib bo‘lmaydi. Javob yo‘qolsa, “yetim” shartnoma qolishi mumkin: **qayta yuborib bo‘lmaydi**, qo‘lda bekor qilinadi.
3. **Bekor qilish faqat to‘g‘ri holatda.** Faollashgan shartnomani qaytarish (tovar qaytarilsa) qancha muddat mumkinligi noma’lum.
4. **Moderatsiya (`2`)** holatida Uzum xodimi hal qiladi: kutish cheksiz bo‘lishi mumkin.
5. **Imzo muddati:** shartnoma yaratilgach mijozga imzolash uchun vaqt cheklangan (boshqa jamoa 10–30 daqiqa qo‘ydi). Imzolanmasa, biz bekor qilishimiz kerak.
6. **So‘rov limiti** bor (`6001`).

## 7. Ochiq savollar (Uzum menejeriga)

1. Shartnoma **kim nomiga** (VIDA yoki har firma)? Pulni kim oladi?
2. Sandbox manzili va sinov mijozlari.
3. Tarif ustamalari (3, 6, 12 oy) va komissiya kimga yuklanadi.
4. Mebel uchun `category` va `unit_id` qiymatlari ro‘yxati.
5. Mijoz holat kodlari (0…14, 403) va shartnoma holatlari jadvali.
6. Narx birligi (so‘m/tiyin), eng kam/ko‘p buyurtma summasi, mijoz limiti.
7. Imzolash: WebView yoki SMS-kod (production’da qaysi biri).
8. `orders` takrorlanishiga qarshi himoya va `ext_order_id` bo‘yicha qidiruv bormi.
9. Faollashgan shartnomani bekor qilish muddati (yetkazib berilgandan keyin).
10. To‘lov (settlement) muddati va fiskal chek.
11. Ro‘yxatdan o‘tish WebView’idan qaytgach holat qancha vaqtda yangilanadi va qaytish URL’i.
12. Yetkazish (dostavka) haqini shartnomaga qo‘shish mumkinmi.

## 8. VIDA’ga moslashtirish

### 8.1. Siz aytgan tartib va API talabi

| Sizning tartibingiz | API talabi | Moslashtirish |
|---|---|---|
| Mijoz nasiyani tanlab buyurtma yuboradi | Buyurtma — bizda, Uzum’da emas | Bizning `Order` yaratiladi (`payment=installment`, provayder, muddat). Uzum’ga hali hech narsa yuborilmaydi |
| Sotuvchi tasdiqlasa, shartnoma imzolansin | Shartnoma `orders` bilan yaratiladi, **mijoz imzolaydi** | Firma qabul qilganda biz hisob + shartnoma yaratamiz va mijozga **imzolash havolasi** (push + sahifa) beramiz |
| Keyin mijoz shaxsini Uzum/Anor’ga bildirsin | **Shartnomadan oldin** kerak (`buyer_id`, tasdiqlangan holat) | Shaxsni tasdiqlash buyurtma **yuborilgan zahoti** boshlanadi (check-status), sotuvchi tasdig‘iga qadar o‘tib qo‘yadi. Tasdiqlanmasa, firma qabul qila olmaydi |
| Shundan keyin sotuv boshlanadi | Shartnoma imzolangach **biz tasdiqlaymiz**, Uzum pul to‘laydi | Ishlab chiqarish va ombor chiqimi faqat `contract confirm` muvaffaqiyatli bo‘lgach boshlanadi |

### 8.2. Taklif qilingan holatlar (buyurtma bo‘yicha)

```
sent ─► identity_needed ─► (mijoz Uzum'da tasdiqlandi) identity_ok
sent ─► seller_accepted ─► contract_created ─► awaiting_signature ─► signed ─► confirmed (sotuv boshlandi)
                                   └─► sign_expired / cancelled / refused / moderation
```

Mavjud `Order.Status` ni buzmaymiz: nasiya holati alohida `InstallmentContract` modelida, `Order` esa faqat `confirmed` bo‘lgach `accepted → in_production` ga o‘ta oladi.

### 8.3. Model (taklif)

`InstallmentContract`: `order`, `provider` (`uzum`/`anor`), `months`, `tariff`, `buyer_id`, `external_contract_id`, `external_order_id` (cancel uchun), `status`, `webview_url` (log’ga yozilmaydi), `total_with_markup`, `monthly`, `sign_deadline`, `act_pdf_url`, `last_status_at`, `error`. Mijoz telefoni saqlanmaydi (profilidan olinadi).

### 8.4. Fon ishlari

- Har 60 soniyada: imzo kutayotgan shartnomalar `check-status`; `is_signed` bo‘lsa `confirm`; muddati o‘tgan imzosizlarni `cancel`.
- Firma buyurtmani rad etsa yoki mijoz bekor qilsa: shartnoma bekor (limit bo‘shaydi).
- Takroriy yaratishdan himoya: buyurtma bo‘yicha qulf; javob yo‘qolsa — ogohlantirish va qo‘lda tekshiruv.

### 8.5. Birinchi bosqichda quriladigan narsa (“fake-first”)

Haqiqiy token va sandbox yo‘qligi uchun avval **soxta (fake) provayder** bilan butun oqimni quramiz: modellar, holatlar, polling, mijoz va firma ekranlari, testlar. Tokenni olgach, faqat `live` adapter ulanadi. Boshqa jamoa ham shunday qilgan.

## 9. Anorbank

- Ochiq API hujjati **topilmadi**. Bank sahifalarida: mijoz kartasi bilan muddatli to‘lov (“Anor muddatli to‘lov” kartasi, 12 oygacha, 20 mln so‘mgacha), savdogar muddat va keshbekni o‘zi belgilaydi, “bepul API integratsiya” va hold/qisman bekor qilish bor, deyilgan. Bu **karta-to‘lov (e-POS)** modeliga o‘xshaydi, Uzum’dagi “shartnoma” modeliga emas.
- Endpoint, autentifikatsiya, callback: noma’lum. Ommaviy oferta PDF’i (31.07.2024) ilovasida “to‘lov API” shartlari bor, texnik qismi topilmadi.
- Natija: Anor’ni **qura olmayman**. Anorbank merchant bo‘limidan spetsifikatsiya va sandbox so‘rash kerak. Kod tomonida `provider` abstraksiyasi qoldiriladi, Anor “tez orada” deb o‘chiq turadi.

## 10. Hal qilinishi kerak bo‘lgan qarorlar

1. ~~Uzum shartnomasi kim nomiga?~~ **Hal bo‘ldi: VIDA nomiga** (VIDA firmadan sotib oladi va qayta sotadi, 12-bo‘lim). Qolgan qarorlar 12.5-bo‘limda.
2. Shaxsni tasdiqlash buyurtma yuborilganda boshlansinmi (tavsiya), yoki sotuvchi qabul qilgandan keyinmi?
3. Imzo muddati (taklif: 30 daqiqa) va firma qabul qilishi uchun muddat.
4. Mijoz nasiyadan keyin tovarni qaytarsa, kim va qanday bekor qiladi.

## 11. Codex’ning mahsulot sahifasidagi hisob-kitobi haqida

`InstallmentPreview` oylik to‘lovni `narx / oylar` deb ko‘rsatadi. Haqiqatda Uzum ustamasi (misolda 6 oyga 26%, 12 oyga 44%) qo‘shiladi, ya’ni mijozga ko‘rsatilgan summa **real oylik to‘lovdan sezilarli kam** chiqadi, 3 oyda ham ustama noma’lum. “Taxminiy” va “komissiyasiz” deb yozilgan, ammo tarif aniqlanmaguncha bu yo‘l qo‘yilmasligi mumkin. Haqiqiy oylik to‘lov faqat `orders/calculate` dan keladi.

## 12. VIDA qayta sotuvchi sifatida: 4% ustama modeli

Siz tushuntirgan model: **VIDA tovarni firmadan sotib oladi, o‘zining 4% ustamasini qo‘yib Uzum/Anor nasiyasi orqali mijozga sotadi.**

### 12.1. Narx

Misol: firma narxi 10 000 000 so‘m.

| Qism | Hisob | Summa |
|---|---|---|
| Firmaga to‘lanadigan narx | firma narxi | 10 000 000 |
| VIDA ustamasi | 4% | 400 000 |
| **Uzum’ga yuboriladigan `price`** | firma narxi × 1,04 | **10 400 000** |
| Uzum ustamasi (masalan 12 oyga 44%, misol qiymat) | `price` × 0,44, mijoz to‘laydi | 4 576 000 |
| Mijoz Uzum’ga jami qaytaradi | | 14 976 000 |
| Oyiga (12 oy) | | 1 248 000 |

Uzum’ga yuboriladigan `price` **Uzum ustamasisiz** narx (spetsifikatsiya). Uzum ustamasini mijoz to‘laydi, VIDA yoki firma emas. Shuning uchun **VIDA’ning daromadi aynan 4%**, Uzum ustamasi unga tegmaydi (komissiyani Uzum savdogardan ushlab qolish-qolmasligi noma’lum, menejerdan so‘raladi: 7-bo‘lim, 3 va 10-savollar).

Narxni to‘liq so‘mga yaxlitlash qoidasi kerak (`price` kasrli bo‘lishi mumkin, birligi aniq emas).

### 12.2. Pul oqimi

```
Mijoz ──(oylik to'lov + Uzum ustamasi)──► Uzum
Uzum ──(10 400 000, shartnoma tasdiqlangach)──► VIDA
VIDA ──(10 000 000)──► Firma
VIDA'da qoladi: 400 000 (4%)
Kredit xavfi (mijoz to'lamasa): Uzum zimmasida; VIDA pulni oldindan oladi
```

### 12.3. Buyurtma ikki turga bo‘linadi

| | Oddiy buyurtma (hozirgi) | Nasiya buyurtmasi (yangi) |
|---|---|---|
| Sotuvchi | Firma | **VIDA** |
| Narx | Firma narxi | Firma narxi + 4% |
| Pul | Mijoz → firma | Uzum → VIDA → firma |
| Firma qabuli | Mijozga sotuvni qabul qiladi | **VIDA’ga sotishga** rozi bo‘ladi (ulgurji buyurtma) |
| Ombor chiqimi, ishlab chiqarish | Qabuldan keyin | **Uzum tasdig‘idan keyin** |

Model: `Order.sale_type = direct | vida_resale`, `Order.vida_markup_percent` (muhrlanadi), `Order.firm_price` (firmaga to‘lanadigan), `Order.customer_price` (+4%).

### 12.4. Qo‘shimcha yozuvlar

- **Firmaga to‘lov majburiyati (`FirmPayable`):** summa, holati (kutilmoqda → to‘langan), kim va qachon to‘lagan. Qaytarish/bekor bo‘lsa teskari yozuv.
- **VIDA ustamasi hisoboti:** buyurtma bo‘yicha 4% summasi (statistika/moliya sahifasiga).
- **Bekor qilish zanjiri:** Uzum shartnomasi bekor → firma buyurtmasi bekor → firmaga to‘lov bekor (to‘langan bo‘lsa, qaytarib olish kerak).

### 12.5. Hal qilinishi kerak bo‘lgan qarorlar

1. ~~Firmaga pulni qachon to‘laymiz?~~ **Hal bo‘ldi: tovar mijozga yetkazilgach** (buyurtma `completed` bo‘lganda to‘lov majburiyati ochiladi, admin to‘lovni belgilaydi). Variantlar:
   - Uzum tasdiqlagach darhol (firma tezroq ishlaydi, VIDA tovar yetkazilishidan oldin pul to‘laydi, xavf VIDA’da);
   - tovar yetkazilgach (tavsiya: VIDA va mijoz himoyalangan, firma ishlab chiqarishni Uzum tasdig‘idan keyin boshlaydi, lekin pulni kutadi);
   - bo‘lib: oldindan 50% (ishlab chiqarish uchun), qolgani yetkazilgach.
2. **4% faqat nasiyaga yoki naqd buyurtmaga ham?** (siz “nasiyaga sotamiz” dedingiz: faqat nasiya deb oldim.)
3. **Qaytarish siyosati:** mijoz tovarni qaytarsa, kim va qancha qaytaradi.
4. **Yetkazib berish:** firmaning haydovchisi VIDA nomidan yetkazadi (mavjud oqim), yetkazish haqi narxga qo‘shiladimi.

### 12.6. Huquqiy va soliq jihatlari (buxgalter bilan)

Men bu yerda maslahat bermayman, faqat tekshirish kerak bo‘lgan ro‘yxat:
- **VIDA YaTT** tovarni sotib olib qayta sotadi: ulgurji sotib olish shartnomasi/hisob-faktura firmalar bilan, YaTT’ning tovar savdosiga ruxsati va faoliyat turi (OKED 277 obuna uchun edi, tovar savdosi uchun boshqa kod kerak bo‘lishi mumkin), aylanma chegaralari va soliq tartibi.
- **Fiskal chek:** tovar sotilganda MXIK (mebel) bilan; Click’ga bergan xatdagi “Xizmat” faqat obuna uchun.
- **Uzum shartnomasi:** merchant sifatida VIDA YaTT, mebel savdosi uchun Uzum bilan alohida ruxsat bo‘lishi mumkin.
