# VIDA Market: buyurtma holatlari va sotuv oqimi

Bu hujjat kod bo‘yicha yozilgan (`backend/apps/orders`, `workflow`, `inventory`, `custom_orders`, `notifications`, `companies/scoring.py`).

## 1. Buyurtma turlari

| Tur | Nima | Qayerdan keladi |
|---|---|---|
| `ready_product` | Katalogdagi tayyor mahsulot | Mijoz ilovadan buyurtma beradi |
| `custom_project` | Individual loyiha | Usta mijoz uyida (AR bilan) buyurtma yaratadi |

Bitta buyurtma faqat **bitta firmaga** tegishli. Ikki firmaning mahsuloti bitta buyurtmaga qo‘shilmaydi.

## 2. Holatlar (Order.Status)

| Kod | Ilovada ko‘rinishi | Ma’nosi |
|---|---|---|
| `new` | Kutilmoqda | Mijoz yubordi, firma hali javob bermagan |
| `accepted` | Qabul qilindi | Firma buyurtmani qabul qildi |
| `designing` | Loyihalashtirilmoqda | Faqat individual loyiha: dizayner 3D loyiha tayyorlaydi |
| `in_production` | Ishlab chiqarilmoqda | Ustalar ishlayapti |
| `ready` | Tayyor | Mahsulot tayyor yoki ombordan sotildi |
| `delivering` | Yetkazilmoqda | Yo‘lda |
| `completed` | Yakunlandi | Mijozga topshirildi |
| `cancelled` | Bekor qilindi | Yakuniy holat |

## 3. Ruxsat etilgan o‘tishlar

```
new ──► accepted ──► designing ──► in_production ──► ready ──► delivering ──► completed
 │         │   │          │                             └───────────────────────►┘
 │         │   └──────────┼──► in_production (tayyor mahsulot, dizaynsiz)
 ▼         ▼              ▼
cancelled cancelled    cancelled
```

Jadval ko‘rinishida:

| Hozirgi holat | Keyingi mumkin bo‘lgan holat |
|---|---|
| new | accepted, cancelled |
| accepted | designing, in_production, cancelled |
| designing | in_production, cancelled |
| in_production | ready |
| ready | delivering, completed |
| delivering | completed |
| completed, cancelled | o‘tish yo‘q |

Muhim: `in_production` dan **bekor qilib bo‘lmaydi**. Buyurtma ishlab chiqarishga o‘tgach, faqat oldinga ketadi.

## 4. Kim qaysi o‘tishni qila oladi

| Kim | Nima qila oladi |
|---|---|
| Mijoz | Faqat **new** holatidagi buyurtmasini bekor qiladi |
| Firma egasi | Jadvaldagi barcha o‘tishlar (qabul, rad, ishlab chiqarish, yetkazish, yakun) |
| Firma xodimi (usta va boshqalar) | Holatni o‘zgartira olmaydi. Faqat o‘z bosqichini bajaradi |
| Platforma admini | Egasi kabi hamma o‘tishlar |

Bu qoida ataylab shunday: oddiy usta begona buyurtmani qabul yoki bekor qila olmasin.

## 5. Tayyor mahsulot oqimi (`ready_product`)

1. **Buyurtma yaratiladi.** Telefoni SMS bilan tasdiqlanmagan mijoz buyurtma bera olmaydi. Narx faqat serverda variantning m³ narxidan hisoblanadi va **muhrlanadi** (keyin narx yoki chegirma o‘zgarsa ham buyurtma narxi o‘zgarmaydi). Telefon profildan, joylashuv GPS’dan avtomatik olinadi. Holat: `new`.
2. **Firma javob beradi.** Qabul (`accepted`) yoki rad (`cancelled`). Javob vaqti `responded_at` ga yoziladi (3-bo‘limga qarang).
3. **Ikki yo‘l bor:**
   - **Omborda tayyor bor:** firma «Sotildi (ombordan)» tugmasini bosadi. Faqat shu paytda ombor kamayadi, buyurtma bevosita `ready` bo‘ladi.
   - **Omborda yo‘q:** firma `in_production` ga o‘tkazadi, ishlab chiqarish boshlanadi.
4. **Ishlab chiqarish** (6-bo‘lim). Barcha bosqich tugagach buyurtma o‘zi `ready` bo‘ladi.
5. **Yetkazish:** `ready` → `delivering` → `completed`. Yetkazish kerak bo‘lmasa `ready` → `completed`.

### Ombor qoidasi
- Buyurtma berilishi ombor qoldig‘iga **tegmaydi**. Buyurtma = talab.
- Ombor faqat firma «sotildi» deb **tasdiqlaganda** kamayadi (FIFO: eng eski dona birinchi).
- Yetarli dona bo‘lmasa tizim xato qaytaradi va buyurtmani ishlab chiqarishga yuborishni so‘raydi.
- Har chiqim buyurtmaga bog‘lanadi (audit uchun).

## 6. Individual loyiha oqimi (`custom_project`)

1. Usta mijoz uyida buyurtma yaratadi (o‘lchamlar, mahsulotlar). Holat `new`, bo‘sh `Design` avtomatik ochiladi, dizayn bosqichi hech qachon o‘tkazib yuborilmaydi.
2. Qurilma joylashuvi soxta (mock GPS) bo‘lsa, buyurtma **baribir yaratiladi** (savdo bloklanmaydi), lekin `location_flagged` belgisi qo‘yiladi va firma egasiga xabar boradi.
3. `new` → `accepted` → `designing`: dizayner 3D loyihani tayyorlaydi.
4. Admin yoki menejer dizayn versiyasini **tasdiqlaydi**. Tasdiqsiz `in_production` ga o‘tib bo‘lmaydi.
5. `in_production` ga o‘tganda ish bosqichlari dizayndan (Bazis hisobotidan) avtomatik yaratiladi.
6. Keyingi qadamlar tayyor mahsulot bilan bir xil: `ready` → `delivering` → `completed`.
7. O‘lchami nostandart (`is_custom_size`) bandlarda narx avtomatik hisoblanmaydi, tannarxni admin qo‘lda kiritadi.

## 7. Ishlab chiqarish bosqichlari (workflow)

Har buyurtma uchun mahsulot shablonidan bosqichlar nusxalanadi (kesish, qirra, yig‘ish, bo‘yash, sifat nazorati, o‘rnatish, yetkazish va h.k.).

Bosqich holatlari: `pending` (navbatda) → `in_progress` (bajarilmoqda) → `completed` (usta «Bajardim» bosdi) → `approved` (egasi tasdiqladi). Yoki `cancelled`.

Buyurtma holati bosqichlar bilan **avtomatik** bog‘langan:

| Voqea | Buyurtmaga ta’siri |
|---|---|
| Birinchi bosqich boshlandi | `new` / `accepted` → `in_production`, mijozga bildirishnoma |
| Barcha (bekor qilinmagan) bosqich tugadi | `in_production` → `ready`, mijozga bildirishnoma |
| Buyurtma bekor qilindi | Tugallanmagan bosqichlar bekor, ishlatilgan material omborga qaytadi |

Bosqich bo‘yicha pul va material:
- Usta «Bajardim» bosganda xom ashyo ombordan ayriladi (material jismonan sarflangan).
- Ish haqi esa egasi **tasdiqlagandan** keyingina hisoblanadi (`approved`).
- Bosqich bekor qilinsa: material qaytadi, hisoblangan ish haqi chiqarib tashlanadi.
- Bosqichga xodim biriktirilmagan bo‘lsa, mos lavozimdagi barcha xodimga «erkin topshiriq» xabari boradi, ular zayavka yuboradi.

## 8. Bildirishnomalar

Buyurtma holati har o‘zgarganda mijozga **push + ilova ichidagi xabar**: «Buyurtmangiz holati: …». Shu orqali mijoz buyurtmani kuzatadi.

## 9. Firma javob tezligi va reyting

(`companies/scoring.py`)

- Yangi buyurtmaga ish vaqtida **8 soat** ichida (yuqori reytingli firmalarga **4 soat**) qabul yoki rad bilan javob berish kerak.
- Kechiksa: ball **−5**. O‘z vaqtida javob: **+1** (100 dan oshmaydi). Ball 0–100.
- Ish vaqti: 8:00–22:00 (Toshkent). Tunda o‘tgan soatlar hisoblanmaydi.
- Mijoz buyurtmani o‘zi bekor qilsa, firma jazolanmaydi.
- Statusi: **kodda yozilgan, lekin hali ishga tushirilmagan** (migratsiyalar va `penalize_late_orders` cron serverga qo‘yilmagan, commit qilinmagan).

## 10. Komissiya

Firma egasi buyurtmani xodimga (`sold_by`) bog‘lashi mumkin. Oylik hisobda shu xodimning komissiyasi hisoblanadi.

## 11. Hozircha yo‘q (yoki alohida)

- **Nasiya savdo** buyurtma holatlarida hali yo‘q, qo‘shilish jarayonida.
- Buyurtma yaratilganda xizmat radiusi / viloyat bo‘yicha tekshiruv **buyurtma serializerida topilmadi**. Cheklov katalog ko‘rsatish darajasida ishlashi mumkin. Slaydda «buyurtma qabul qilinmaydi» deb yozishdan oldin buni tekshirish kerak.
- `delivering` holatiga o‘tishda yetkazish xodimi yoki manzil bo‘yicha alohida tekshiruv yo‘q.
