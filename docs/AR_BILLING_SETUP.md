# AR Studio PRO — Apple IAP / Google Play Billing ulash uchun kerakli narsalar

Arxitektura tayyor (`apps/ar_studio/billing.py`, `ARSubscription.provider/external_id`, idempotent `apply_verified_purchase`,
`POST /ar/subscriptions/verify/` va `POST /ar/billing/webhooks/<provider>/` hozir 501 `BILLING_NOT_ENABLED` qaytaradi).
Ulash uchun menda yo'q va FAQAT siz bera oladigan ma'lumotlar:

**Apple:** App Store Connect'da auto-renewable subscription guruhi va mahsulotlar (product ID'lar -> `ARPlan.apple_product_id`),
App Store Server API kaliti (Issuer ID, Key ID, .p8), bundle ID `uz.vida.burchaksoft`, Server Notifications V2 URL
(`/api/v1/ar/billing/webhooks/apple/`). iOS: StoreKit 2 `Product.purchase()` -> `transaction.jsonRepresentation` ni verify endpoint'ga yuborish.

**Google:** Play Console'da obuna mahsulotlari (`ARPlan.google_product_id`), service account JSON (Android Publisher API),
Real-time developer notifications (Pub/Sub push -> `/api/v1/ar/billing/webhooks/google/`). Android: `in_app_purchase` paketi, `purchaseToken` ni verify'ga yuborish.

**Qoidalar (hujjat):** narx superadmin'da, do'kon narxi mahsulot sozlamasidan; muddat tugasa yangi sessiya/tahrir bloklanadi, loyihalar saqlanadi;
refund/revoke webhook'i `apply_verified_purchase` orqali obunani bekor qiladi (testlari bor).
