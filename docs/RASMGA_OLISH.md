# Mebelni 3D uchun rasmga olish qo'llanmasi

## Tizim qanday ishlaydi

1. **Rasmlar.** Siz mebelni bir necha tomondan suratga olasiz. Tizim orqa fonni o'zi olib tashlaydi.
2. **Shakl.** AI old, chap, orqa va o'ng rasmlardan 3D shaklni yasaydi.
3. **Rang.** AI butun sirtni bo'yaydi, keyin rasmda ko'ringan joylarga **sizning haqiqiy suratingiz** ko'chiriladi.
4. **O'lcham.** Model siz kiritgan eni, bo'yi va chuqurligiga moslanadi.
5. **Natija.** Telefonda 3D ko'rish va AR (xonaga qo'yib ko'rish).

Muhimi: rasmda **ko'ringan** joy haqiqiyga yaqin chiqadi. **Ko'rinmagan** joyni (ost, ichki tomon, to'silgan qism) AI taxmin qiladi.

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
- Ekranda mebelga bosib fokus qiling. iPhone'da uzoq bossangiz, yorug'lik qulflanadi (AE/AF Lock) va rasmlar bir xil yoritilgan chiqadi.
- Telegramdan yuborilgan siqilgan nusxa emas, **asl rasmni** yuklang.

## Qaysi rasmlar

| Rasm | Qayerdan | Shartmi |
|---|---|---|
| Old | Ro'parasidan to'g'ri | **Majburiy** |
| Chap | Yonidan. Mebelning oldi rasmning **chap** chetida ko'rinadi | Juda tavsiya |
| Orqa | Orqasidan to'g'ri | Juda tavsiya |
| O'ng | Yonidan. Mebelning oldi rasmning **o'ng** chetida ko'rinadi | Juda tavsiya |
| Chap tepa | Chap-old burchakdan, 45° tepadan | Sifat uchun |
| O'ng tepa | O'ng-old burchakdan, 45° tepadan | Sifat uchun |

Bitta rasm bilan ham model chiqadi, lekin orqa va yon tomoni taxminiy bo'ladi.

## Rang nega yo'qoladi yoki o'zgaradi

| Sabab | Natija | Yechim |
|---|---|---|
| Sariq yoki ko'k lampa | Butun mebel sarg'ayadi yoki ko'karadi. Tizim buni **tuzatmaydi** | Kunduzgi yorug'likda oling |
| Quyosh, chaqmoq, yaltirash | Oq dog' teksturaga "yopishib" qoladi | Yorug'likni yoying, burchakni ozgina o'zgartiring |
| Qorong'i xona | Qora detallar bir-biriga qo'shilib ketadi, shovqin chiqadi | Yorug'roq joy |
| Bir yondan kuchli soya | Bir tomoni to'q chiqadi. Tizim rasmlar orasidagi farqni faqat qisman tenglaydi | Tekis yorug'lik |
| Joy hech bir rasmda ko'rinmagan | Rangi AI taxmini, haqiqiydan farq qilishi mumkin | Qo'shimcha "tepa" rasmlar |
| Fon mebel rangiga o'xshash | Chetlari kesilib ketadi yoki fon yopishadi | Kontrast fon |
| 3D ko'rish va AR yorug'ligi | Telefonda suratdagidan biroz boshqacha ko'rinadi | Bu normal holat |

Haqiqiy rangni tekshirish: xuddi shu yorug'likda oq qog'ozni suratga oling. Qog'oz sariq yoki ko'k chiqsa, yorug'likni almashtiring. Old rasmni eng yaxshi sharoitda oling: boshqa rasmlarning yorqinligi unga moslanadi.

## Qiyin materiallar

Xrom, oyna, ko'zgu, yaltiroq charm, to'r (setka) va juda ingichka oyoqlar aniq chiqmasligi mumkin. Bunday mebel uchun yumshoq yorug'lik va oltita rasmning hammasi kerak.

## O'lchamlar

Lenta bilan o'lchang: **eni** (old tomondan eng keng joyi), **bo'yi** (poldan eng tepagacha), **chuqurligi** (oldidan orqasigacha). Noto'g'ri raqam modelni cho'zib yoki ezib yuboradi.

## Yuborishdan oldin

- [ ] Mebel to'liq ko'rinadi, hech qayeri kesilmagan
- [ ] Rasm tiniq, xira emas
- [ ] Yaltiroq oq dog' va qalin soya yo'q
- [ ] Kadrda odam va begona buyum yo'q
- [ ] O'lchamlar santimetrda to'g'ri kiritilgan
