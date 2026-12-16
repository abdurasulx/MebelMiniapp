# Mebelni 3D uchun rasmga olish qo'llanmasi

Firma portali → mahsulot → **Variantlar** → 3D fayl turi **"Rasmdan (AI)"**.
Shu qo'llanmaning qisqa ko'rinishi rasm yuklash joyining o'zida ham bor
(`frontend/src/components/Ai3dFields.jsx`).

## Tizim qanday ishlaydi

1. **Rasmlar.** Siz mebelni 7 tomondan suratga olasiz. Tizim orqa fonni o'zi olib tashlaydi.
2. **Shakl.** AI old, chap, orqa va o'ng rasmlardan 3D shaklni yasaydi.
3. **Rang.** AI butun sirtni bo'yaydi, keyin rasmda ko'ringan joylarga **sizning haqiqiy suratingiz** ko'chiriladi.
4. **O'lcham.** Model siz kiritgan eni, bo'yi va chuqurligiga moslanadi.
5. **Natija.** Model variantga biriktiriladi, xaridorga "AI yaratgan, o'lcham va ko'rinish taxminiy" deb ko'rsatiladi.

Rasmda **ko'ringan** joy haqiqiyga yaqin chiqadi. **Ko'rinmagan** joyni (ost, ichki tomon, to'silgan qism) AI taxmin qiladi.

## Diqqat! Eng ko'p buzadigan xatolar

**Orqa fon bo'm-bo'sh bo'lsin:** kadrda mebeldan boshqa ortiqcha buyum va detal turmasin.

Bular haqiqiy sinovda uchragan (oq karkasli stul):

| Xato | Natija | To'g'risi |
|---|---|---|
| Mebel orqasida stol, boshqa stul, kabel turgan | Stol tayog'i stulga qo'shilib, modelda **tikan** bo'lib chiqdi | Mebelni ochiq joyga suring, orqasi bo'sh bo'lsin |
| Tik turib, tepadan olingan | Shakl buziladi | Cho'kkalab, o'rindiq balandligidan oling |
| "Yon" rasm qiya burchakdan olingan | AI tomonlarni noto'g'ri birlashtiradi | Aniq yondan turing |
| Oq mebel oq devor va oq pol oldida | Chetlari ajralmaydi, rang o'zgaradi | Orqasiga va ostiga boshqa rangli mato tuting |

## Muhit

| Nima | Qanday bo'lsin |
|---|---|
| Yorug'lik | Yumshoq va tekis kunduzgi yorug'lik: bulutli kun yoki deraza yoni. Deraza sizning orqangizda bo'lsin |
| Bo'lmasin | To'g'ri quyosh, chaqmoq (flash), rangli LED, sariq lampa bilan kunduzgi yorug'lik aralashmasi |
| Fon | Bir xil rangli devor va pol. Qora mebelga och fon, oq mebelga to'qroq fon |
| Joy | Mebel atrofida aylanib yurish mumkin bo'lsin. Orqasida va ustida boshqa buyum turmasin |
| Kadr | Faqat bitta mebel. Odam, qo'l, yostiqcha, quti, narx yorlig'i bo'lmasin |
| Mebel | Tozalangan. Rasmlar orasida siljitilmasin va buralmasin |

## Kamera

- **1x** yoki **2x** linza. **0.5x ishlatmang**: shaklni egib yuboradi.
- Portret rejimi, filtr va "chiroylash" o'chiq bo'lsin.
- Mebel to'liq sig'sin, chetlarida ozgina bo'sh joy qolsin. Oyoq yoki g'ildirak kesilmasin.
- Old, chap, orqa, o'ng rasmlarni **bir xil balandlik va masofadan** oling (mebelning o'rtasi balandligida).
- Ekranda mebelga bosib fokus qiling. iPhone'da uzoq bossangiz, yorug'lik qulflanadi (AE/AF Lock).
- Telegramdan yuborilgan siqilgan nusxa emas, **asl rasmni** yuklang. JPG, PNG yoki WEBP, kamida 512 px, 15 MB gacha.

## Qaysi rasmlar (hammasi majburiy)

| Rasm | Qayerdan |
|---|---|
| Old | Ro'parasidan to'g'ri |
| Orqa | Orqasidan to'g'ri |
| Chap | Yonidan. Mebelning oldi rasmning **chap** chetida ko'rinadi |
| O'ng | Yonidan. Mebelning oldi rasmning **o'ng** chetida ko'rinadi |
| Tepa | Tepadan |
| Chap 45° | Chap-old burchakdan, biroz tepadan |
| O'ng 45° | O'ng-old burchakdan, biroz tepadan |

## Rang nega yo'qoladi yoki o'zgaradi

| Sabab | Natija | Yechim |
|---|---|---|
| Sariq yoki ko'k lampa | Butun mebel sarg'ayadi yoki ko'karadi. Tizim buni **tuzatmaydi** | Kunduzgi yorug'likda oling |
| Quyosh, chaqmoq, yaltirash | Oq dog' teksturaga "yopishib" qoladi | Yorug'likni yoying, burchakni ozgina o'zgartiring |
| Qorong'i xona | Qora detallar bir-biriga qo'shilib ketadi | Yorug'roq joy |
| Bir yondan kuchli soya | Bir tomoni to'q chiqadi | Tekis yorug'lik |
| Joy hech bir rasmda ko'rinmagan | Rangi AI taxmini, haqiqiydan farq qilishi mumkin | Har tomondan to'liq oling |
| Fon mebel rangiga o'xshash | Chetlari kesilib ketadi yoki fon yopishadi | Kontrast fon |

Haqiqiy rangni tekshirish: xuddi shu yorug'likda oq qog'ozni suratga oling. Qog'oz sariq yoki ko'k chiqsa,
yorug'likni almashtiring. Old rasmni eng yaxshi sharoitda oling: boshqa rasmlarning yorqinligi unga moslanadi.

## Qiyin materiallar

Xrom, oyna, ko'zgu, yaltiroq charm, to'r (setka) va juda ingichka oyoqlar aniq chiqmasligi mumkin.

## O'lchamlar

Lenta bilan o'lchang: **eni** (old tomondan eng keng joyi), **bo'yi** (poldan eng tepagacha),
**chuqurligi** (oldidan orqasigacha). Noto'g'ri raqam modelni cho'zib yoki ezib yuboradi.

## Yuborishdan oldin

- [ ] Mebel to'liq ko'rinadi, hech qayeri kesilmagan
- [ ] Rasm tiniq, xira emas
- [ ] Yaltiroq oq dog' va qalin soya yo'q
- [ ] Kadrda odam va begona buyum yo'q
- [ ] O'lchamlar santimetrda to'g'ri kiritilgan
