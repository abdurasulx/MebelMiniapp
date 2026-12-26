"""Furniture Platform — base settings (docs/30, techdocs/03)."""
import sys
from datetime import timedelta
from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env()
environ.Env.read_env(BASE_DIR / ".env")

# `manage.py test` orqali ishga tushirilganda — CLIP/Qdrant kabi disk holatiga
# bog'liq modullar test izolyatsiyasi uchun shu flagga qaraydi (masalan
# in-memory Qdrant ishlatish, disk lock to'qnashuvidan qochish).
TESTING = "test" in sys.argv

SECRET_KEY = env("SECRET_KEY", default="insecure-dev-key-change-me")
DEBUG = env.bool("DEBUG", default=False)

# VIDA AR Studio PRO sinov rejimi: True bo'lsa HAMMA kirgan foydalanuvchi PRO hisoblanadi (obunasiz). FAQAT sinov uchun —
# tugagach .env da AR_PRO_FREE_FOR_ALL=False (yoki o'chiring) va servisni qayta ishga tushiring.
AR_PRO_FREE_FOR_ALL = env.bool("AR_PRO_FREE_FOR_ALL", default=False)
ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])
# Django admin/HTTPS formalar uchun (masalan https://api.vidamarket.uz).
CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS", default=[])

INSTALLED_APPS = [
    # `daphne` ENG BOSHIDA turishi shart — shunda `manage.py runserver`
    # avtomatik Daphne'ning ASGI-serverini ishlatadi (WebSocket'ni ham
    # to'g'ri boshqaradi), aks holda Channels'ning cheklangan dev-server
    # zaxira varianti ishlatilib qolar edi.
    "daphne",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # third-party
    "rest_framework",
    "rest_framework_simplejwt",
    "corsheaders",
    "channels",
    # local apps
    "apps.users",
    "apps.companies",
    "apps.products",
    "apps.orders",
    "apps.deliveries",
    "apps.verification",
    "apps.market_billing",
    "apps.installments",
    "apps.assets",
    "apps.ai3d",
    "apps.filestore",
    "apps.production",
    "apps.likes",
    "apps.workflow",
    "apps.projects",
    "apps.inventory",
    "apps.cart",
    "apps.notifications",
    "apps.ar_collections",
    "apps.attendance",
    "apps.custom_orders",
    "apps.app_versions",
    "apps.ar_studio",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "apps.users.activity.ActivityMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    # Mobil ilova so'rovlari uchun qo'shimcha HMAC imzo qatlami (nwupdate.md) —
    # faqat `X-Device-Id` headeri bor so'rovlarga qo'llanadi, veb frontend'ga
    # tegmaydi (qarang apps/notifications/security.py).
    # Ilova versiyasi majburlash qatlami (apps/app_versions) — imzo
    # qatlamidan OLDIN: bloklangan versiya hech narsaga yetib bormasin.
    "apps.app_versions.middleware.AppVersionMiddleware",
    "apps.notifications.security.DeviceSignatureMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {
    "default": env.db("DATABASE_URL", default="mysql://root@localhost/furniture_platform"),
}

AUTH_USER_MODEL = "users.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ),
    "DEFAULT_PERMISSION_CLASSES": ("rest_framework.permissions.IsAuthenticated",),
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 20,
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=30),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": True,
}

LANGUAGE_CODE = "uz"
TIME_ZONE = "Asia/Tashkent"
USE_I18N = True
USE_TZ = True

# Fayl saqlash rejimi: "local" (dev) yoki "cloud" (Google Drive/S3 — keyin).
# Fayl yuklanganda rejim yozuvga muhrlanadi; rejim mos kelmagan fayllar API'da ko'rinmaydi.
STORAGE_MODE = env("STORAGE_MODE", default="local")

# AI studio eksport qilgan 3D modellardagi ko'rinmas belgini o'qish kaliti
# (AI serverdagi data/wm_key.txt bilan bir xil bo'lishi shart). Qarang apps/assets/vida_mark.py.
AI_WATERMARK_KEY = env("AI_WATERMARK_KEY", default="")

# AI 3D generatsiya (apps/ai3d): RunPod Serverless + Cloudflare R2. Kalitlar faqat env'da.
AI3D_RUNPOD_API_KEY = env("RUNPOD_API_KEY", default="")
AI3D_RUNPOD_ENDPOINT_ID = env("RUNPOD_ENDPOINT_ID", default="")
AI3D_RUNPOD_BASE = env("RUNPOD_BASE_URL", default="https://api.runpod.ai/v2")
R2_ACCOUNT_ID = env("R2_ACCOUNT_ID", default="")
R2_ACCESS_KEY_ID = env("R2_ACCESS_KEY_ID", default="")
R2_SECRET_ACCESS_KEY = env("R2_SECRET_ACCESS_KEY", default="")
R2_BUCKET = env("R2_BUCKET", default="")
AI3D_LOCAL_DIR = env("AI3D_LOCAL_DIR", default=str(BASE_DIR / "private_ai3d"))  # R2 bo'lmasa
AI3D_ALLOW_CUSTOMERS = env.bool("AI3D_ALLOW_CUSTOMERS", default=False)
AI3D_DAILY_LIMIT = env.int("AI3D_DAILY_LIMIT", default=5)  # bitta foydalanuvchi, 24 soatda
AI3D_EXECUTION_TIMEOUT = env.int("AI3D_EXECUTION_TIMEOUT", default=1800)
# Xarajat hisobi (taxminiy). Narx va kursni RunPod/bank bo'yicha yangilab turing.
AI3D_YEARLY_BUDGET_UZS = env.int("AI3D_YEARLY_BUDGET_UZS", default=3_750_000)
AI3D_GPU_USD_PER_HOUR = env.float("AI3D_GPU_USD_PER_HOUR", default=1.89)
AI3D_USD_UZS = env.float("AI3D_USD_UZS", default=12700)
AI3D_EST_SECONDS = env.int("AI3D_EST_SECONDS", default=600)
AI3D_OVERHEAD_SECONDS = env.int("AI3D_OVERHEAD_SECONDS", default=100)  # sovuq start + idle

# RunPod endpoint "Idle timeout" bilan BIR XIL bo'lsin: yoqilgach (yoki model
# tayyor bo'lgach) worker shuncha soniya yoniq turadi.
AI3D_WARM_SECONDS = env.int("AI3D_WARM_SECONDS", default=600)

# Google Login (Sign in with Google) — qarang apps/users/google_auth.py.
# Klassik OAuth 2.0 Authorization Code flow ishlatiladi (GIS JS SDK'siz —
# uning iframe/popup asosidagi bog'lanishi Chrome'da uchinchi tomon cookie
# bloklanganda `gsi/transform`da abadiy osilib qolishi mumkin edi). Shuning
# uchun Client Secret HAM kerak (kod-tokenga almashtirish uchun).
GOOGLE_CLIENT_ID = env("GOOGLE_CLIENT_ID", default="")
GOOGLE_CLIENT_SECRET = env("GOOGLE_CLIENT_SECRET", default="")

# Native ilovalar (iOS/Android) platformaning o'z (native) OAuth Client ID'i
# bilan Google Sign-In qiladi — bu ID token'ning `aud` (audience) qiymati
# HAR DOIM shu native Client ID bo'ladi, `GOOGLE_CLIENT_ID` (Web) EMAS
# (Android'da Flutter `google_sign_in` paketi `serverClientId` bergani uchun
# istisno — u web audience'li token qaytaradi, lekin iOS'dagi `GoogleSignIn`
# SDK bunday emas: `GIDClientID` doim o'zining audience'i bo'lib qoladi).
# Shuning uchun `verify_google_credential` bir nechta audience'ni qabul
# qiladi — qarang apps/users/google_auth.py.
GOOGLE_IOS_CLIENT_ID = env("GOOGLE_IOS_CLIENT_ID", default="")

# Market (asosiy) frontend'ning ochiq manzili — Google callback (qarang
# apps/users/views.py: GoogleLoginCallbackView) shu yerga JWT bilan qaytarib
# yuboradi (`?access=&refresh=` — main.jsx'dagi mavjud portal-o'tkazish
# mexanizmi bilan bir xil naqsh).
FRONTEND_URL = env("FRONTEND_URL", default="http://localhost:5173")

# Backend'ning tashqi dunyoga ochiq manzili — Google'ga `redirect_uri`
# sifatida beriladi (Google Console'dagi "Authorized redirect URIs" bilan
# ANIQ mos kelishi shart).
BACKEND_URL = env("BACKEND_URL", default="http://127.0.0.1:8000")

# Sign in with Apple: identity token `aud` — ilovaning bundle ID'si (native) va
# (ixtiyoriy) veb uchun Services ID.
APPLE_BUNDLE_ID = env("APPLE_BUNDLE_ID", default="uz.vida.burchaksoft")
APPLE_SERVICE_ID = env("APPLE_SERVICE_ID", default="")
# Sign in with Apple server kaliti (token almashtirish va revocation uchun). `.p8` faylni git'ga qo'shmang.
APPLE_TEAM_ID = env("APPLE_TEAM_ID", default="")
APPLE_KEY_ID = env("APPLE_KEY_ID", default="")
APPLE_PRIVATE_KEY_PATH = env("APPLE_PRIVATE_KEY_PATH", default="")

# Eskiz.uz SMS (OTP). Bo'sh bo'lsa SMS yuborilmaydi, kod javobda qaytariladi.
# Eskiz matni moderatsiyadan o'tmaguncha False: kod SMS bilan yuborilmaydi,
# javobda `debug_code` sifatida qaytariladi (ilovada ekranda ko'rsatiladi).
ESKIZ_ENABLED = env.bool("ESKIZ_ENABLED", default=False)
ESKIZ_EMAIL = env("ESKIZ_EMAIL", default="")
ESKIZ_PASSWORD = env("ESKIZ_PASSWORD", default="")
ESKIZ_FROM = env("ESKIZ_FROM", default="4546")
# OTP xavfsizligi/xarajati: `debug_code` faqat DEBUG yoki shu bayroq yoqilganda (prod'da HECH QACHON).
OTP_DEBUG_RETURN = env.bool("OTP_DEBUG_RETURN", default=False)
# SMS xarajatini cheklash: bir IP'dan soatiga va butun tizim bo'yicha kuniga.
SMS_IP_HOURLY_LIMIT = env.int("SMS_IP_HOURLY_LIMIT", default=15)
SMS_DAILY_LIMIT = env.int("SMS_DAILY_LIMIT", default=500)
# Haqiqiy SMS faqat shu prefiksdagi raqamlarga (vergul bilan); bo'sh = cheklov yo'q.
SMS_ALLOWED_PREFIXES = env.list("SMS_ALLOWED_PREFIXES", default=["998"])
# App Store/Play review demo raqami: SMS yuborilmaydi, kod doim APP_REVIEW_OTP.
APP_REVIEW_PHONE = env("APP_REVIEW_PHONE", default="")
APP_REVIEW_OTP = env("APP_REVIEW_OTP", default="")
# UGC: shikoyat bog'lanish manzili va sharh avtomatik yashirilishi uchun shikoyatlar soni.
SUPPORT_EMAIL = env("SUPPORT_EMAIL", default="support@vidamarket.uz")
REVIEW_AUTOHIDE_REPORTS = env.int("REVIEW_AUTOHIDE_REPORTS", default=3)

# Telegram bot login (webhook) — qarang apps/users/telegram_bot.py.
TELEGRAM_BOT_TOKEN = env("TELEGRAM_BOT_TOKEN", default="")
TELEGRAM_BOT_USERNAME = env("TELEGRAM_BOT_USERNAME", default="")
TELEGRAM_WEBHOOK_URL = env("TELEGRAM_WEBHOOK_URL", default="")
TELEGRAM_WEBHOOK_SECRET = env("TELEGRAM_WEBHOOK_SECRET", default="")

# Push (FCM) — Firebase konsoli > Project Settings > Service Accounts >
# "Generate new private key" orqali olingan JSON fayl yo'li. Bo'sh bo'lsa
# (default), push jim o'tkazib yuboriladi — qarang apps/notifications/push.py.
# MUHIM: bu fayl HECH QACHON git'ga commit qilinmasin (.gitignore'da).
# Nisbiy yo'l berilsa (masalan ".env"dagi standart "firebase-credentials.json"),
# ishga tushirilgan joydan (CWD) qat'i nazar doim BASE_DIR'ga nisbatan hal qilinadi.
_firebase_credentials_raw = env(
    "FIREBASE_CREDENTIALS_PATH",
    default="firebase-credentials.json" if (BASE_DIR / "firebase-credentials.json").exists() else "",
)
FIREBASE_CREDENTIALS_PATH = (
    str(BASE_DIR / _firebase_credentials_raw) if _firebase_credentials_raw else ""
)

# Mobil so'rov-imzosi (HMAC-SHA256, nwupdate.md §5) sirri — qarang
# apps/notifications/security.py. MUHIM: bu APK ichiga joylashtiriladigan
# sir emas (u reverse-engineering'dan himoyalanmagan) — asosiy xavfsizlik
# baribir Access/Refresh Token orqali; bu faqat qo'shimcha qatlam. Prodda
# `.env`da o'ziga xos qiymat bilan almashtirilishi kerak.
DEVICE_HMAC_SECRET = env("DEVICE_HMAC_SECRET", default=SECRET_KEY)

# Shu vcode'dan past bo'lgan mobil ilova versiyalari 403/UPDATE_REQUIRED
# bilan rad etiladi (nwupdate.md §11). 0 — hozircha hech qanday versiya
# bloklanmaydi (min talab qo'yilmagan).
MOBILE_MIN_VCODE = env.int("MOBILE_MIN_VCODE", default=0)

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"
# Fayllar diskda yoki R2'da: super admin → Fayl saqlash (apps/filestore)
STORAGES = {
    "default": {"BACKEND": "apps.filestore.storage.ActiveStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}

# Python'ning standart `mimetypes` moduli 3D-model kengaytmalarini (.usdz/
# .glb/.gltf) UMUMAN bilmaydi — `config.urls`dagi media serve view'i
# (`django.views.static.serve`) shu modulga tayanib Content-Type belgilaydi,
# demak bularsiz HAMMASI "application/octet-stream" sifatida yuboriladi.
# iOS Safari'ning AR Quick Look'i (`<model-viewer ios-src>` orqali) aynan
# `model/vnd.usdz+zip` Content-Type'ni talab qiladi — noto'g'ri bo'lsa "AR'da
# ko'rish" tugmasi bosilganda hech narsa ochilmaydi yoki fayl oddiy yuklab
# olinadi (Quick Look ishga tushmaydi). Shuning uchun bu yerda, urls.py
# `serve_static`ni ro'yxatdan o'tkazishdan OLDIN, qo'lda ro'yxatga olamiz.
import mimetypes  # noqa: E402

mimetypes.add_type("model/vnd.usdz+zip", ".usdz")
mimetypes.add_type("model/gltf-binary", ".glb")
mimetypes.add_type("model/gltf+json", ".gltf")

# nginx (deploy/nginx/qrbite.uz.conf) TLS'ni o'zida tugatib, Django'ga
# oddiy HTTP orqali proksi qiladi (backend Mac'da, tashqi domen VPS'da) —
# shu sabab `request.is_secure()` standart holatda HAR DOIM False bo'lardi,
# va `request.build_absolute_uri()` (masalan mahsulot rasm URL'lari,
# qarang common/serializers.py::visible_file_url) `https://` o'rniga
# `http://` qaytarardi. iOS ATS esa oddiy HTTP so'rovlarini standart
# rad etadi — rasm sirtqi ko'rinmasdan, bo'sh joy ko'rsatilib qolardi.
# nginx yuboradigan `X-Forwarded-Proto` headeriga ishonib, shu muammoni tuzatadi.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# WebSocket (Django Channels) — bildirishnoma qo'ng'irog'i sanog'ini real
# vaqtda yangilash uchun (avval 30s'da bir marta so'rab turilardi, qarang
# apps/notifications/consumers.py). `InMemoryChannelLayer` bitta jarayon
# ichida yetarli (hozirgi holat — qarang deploy/nginx/qrbite.uz.conf
# docstringi), lekin KO'P worker-jarayon/server bilan serve qilinganda
# ishlamaydi (har bir worker faqat o'zining lokal ulanishlarini biladi,
# boshqa workerda ulangan foydalanuvchiga bildirishnoma yetib bormaydi).
# Shuning uchun `REDIS_URL` env o'zgaruvchisi orqali sozlanadi — bo'lsa
# Redis-backed channel layer'ga o'tadi (production, ko'p worker), bo'lmasa
# hozirgi xatti-harakat (InMemoryChannelLayer) o'zgarishsiz qoladi. Faqat
# `.env`da `REDIS_URL=redis://<host>:6379/0` qo'shish kifoya — kod
# o'zgarmaydi.
ASGI_APPLICATION = "config.asgi.application"
# Rasmli qidiruv uchun alohida Qdrant server (masalan http://127.0.0.1:6333).
# Bo'sh bo'lsa — lokal "embedded" rejim (qdrant_data/ papkasi, faqat 1 worker).
QDRANT_URL = env("QDRANT_URL", default="")
QDRANT_API_KEY = env("QDRANT_API_KEY", default="")

REDIS_URL = env("REDIS_URL", default="")
if REDIS_URL:
    CHANNEL_LAYERS = {
        "default": {
            "BACKEND": "channels_redis.core.RedisChannelLayer",
            "CONFIG": {"hosts": [REDIS_URL]},
        },
    }
else:
    CHANNEL_LAYERS = {
        "default": {
            "BACKEND": "channels.layers.InMemoryChannelLayer",
        },
    }

# Mobil (X-Device-Id bor) so'rovda X-App-Version/X-App-Platform headerlari
# majburiymi. Eski o'rnatilgan ilovalar yopilib qolmasligi uchun default
# False; barcha mijozlar headerni yuboradigan bo'lgach env orqali yoqing.
APP_VERSION_REQUIRE_HEADERS = env.bool("APP_VERSION_REQUIRE_HEADERS", default=False)

# Veb frontend ham X-App-Version/X-App-Platform yuboradi — brauzer preflight
# (CORS) shu headerlarni aniq ruxsat etilganlar ro'yxatida ko'rishi shart,
# aks holda barcha veb API so'rovlari bloklanadi.
from corsheaders.defaults import default_headers  # noqa: E402

CORS_ALLOW_HEADERS = list(default_headers) + ["x-app-version", "x-app-platform", "x-app-build"]

# Buyurtmaga javob berish qoidasi (reyting/ishonchlilik bali).
# Muddat faqat ish soatlarida o'tadi (BUSINESS_HOURS, Asia/Tashkent).
BUSINESS_HOURS = (8, 22)
ORDER_RESPONSE_HOURS = env.float("ORDER_RESPONSE_HOURS", default=8)
ORDER_RESPONSE_HOURS_TOP = env.float("ORDER_RESPONSE_HOURS_TOP", default=4)
# "Yuqori reytingli" firma: mijoz bahosi shundan past bo'lmagan va sharhlar soni yetarli.
TOP_COMPANY_MIN_RATING = 4.5
TOP_COMPANY_MIN_REVIEWS = 5
LATE_RESPONSE_PENALTY = env.int("LATE_RESPONSE_PENALTY", default=5)
ON_TIME_BONUS = env.int("ON_TIME_BONUS", default=1)

# Yopiq hujjatlar (Verified arizalari): ommaviy URL YO'Q, faqat huquq tekshiriladigan yuklab olish orqali.
PRIVATE_MEDIA_ROOT = env("PRIVATE_MEDIA_ROOT", default=str(BASE_DIR / "private_media"))

# Nasiya (docs/NASIYA_UZUM_API.md). off — o'chiq (standart, productionda xavfsiz),
# fake — sinov provayderi (HECH QACHON productionda), live — haqiqiy Uzum.
INSTALLMENT_MODE = env("INSTALLMENT_MODE", default="off")
INSTALLMENT_VIDA_MARKUP_PERCENT = env("INSTALLMENT_VIDA_MARKUP_PERCENT", default="4")
INSTALLMENT_SIGN_TIMEOUT_MIN = env.int("INSTALLMENT_SIGN_TIMEOUT_MIN", default=30)
INSTALLMENT_ORDER_PREFIX = env("INSTALLMENT_ORDER_PREFIX", default="vida")
INSTALLMENT_RETURN_URL = env("INSTALLMENT_RETURN_URL", default="https://vidamarket.uz/orders")
# Provayder stavkalari. `commission` — provayder SAVDOGARDAN (VIDA) ushlab qoladigan foiz
# (sotuvchi zarar qilmasligi uchun narxga qo'shiladi), `markup` — MIJOZ provayderga to'laydigan
# ustama (haqiqiysi Uzum `calculate` dan keladi; bu yerdagisi ko'rsatma uchun).
# DIQQAT: faqat Uzum 3 oy (komissiya 10%, ustama 0%) menejer so'zidan; qolganlari TASDIQLANMAGAN
# (Uzum 6/12 oy ustamalari — spetsifikatsiya misoli 26/44; Anor — bank matbuot xabari).
# Muhim: komissiya 6/12 oy uchun noma'lum, ehtiyot uchun 10% qo'yilgan. Uzum bilan aniqlang.
INSTALLMENT_RATES = {
    "uzum": {"3": {"commission": 10, "markup": 0}, "6": {"commission": 10, "markup": 26}, "12": {"commission": 10, "markup": 44}},
    "anor": {"3": {"commission": 0, "markup": 12}, "6": {"commission": 0, "markup": 20}, "12": {"commission": 0, "markup": 35}, "24": {"commission": 0, "markup": 60}},
}
_rates_json = env("INSTALLMENT_RATES_JSON", default="")
if _rates_json:
    import json as _json

    INSTALLMENT_RATES = _json.loads(_rates_json)
UZUM_NASIYA_BASE_URL = env("UZUM_NASIYA_BASE_URL", default="https://merchants-api.uzumnasiya.uz")
UZUM_NASIYA_TOKEN = env("UZUM_NASIYA_TOKEN", default="")
UZUM_NASIYA_CATEGORY_ID = env.int("UZUM_NASIYA_CATEGORY_ID", default=0)
UZUM_NASIYA_UNIT_ID = env.int("UZUM_NASIYA_UNIT_ID", default=0)

# Click (Shop API) — Market oylik tarif to'lovi. Kalitlar FAQAT muhit o'zgaruvchilaridan (repoga yozilmaydi).
# Bo'sh bo'lsa onlayn to'lov o'chiq (to'lov havolasi 503, callback xato qaytaradi).
CLICK_SERVICE_ID = env("CLICK_SERVICE_ID", default="")
CLICK_MERCHANT_ID = env("CLICK_MERCHANT_ID", default="")
CLICK_SECRET_KEY = env("CLICK_SECRET_KEY", default="")
CLICK_RETURN_URL = env("CLICK_RETURN_URL", default="")
