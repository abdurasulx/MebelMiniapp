import random
import uuid
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models
from django.utils import timezone

from common.models import BaseModel


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create_user(self, email, password, **extra_fields):
        if not email:
            raise ValueError("Email majburiy")
        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("role", User.Role.PLATFORM_ADMIN)
        return self._create_user(email, password, **extra_fields)


class User(AbstractUser):
    """Email-login user with platform roles (docs/04, docs/05)."""

    class Role(models.TextChoices):
        PLATFORM_ADMIN = "platform_admin", "Platform Admin"
        COMPANY_OWNER = "company_owner", "Company Owner"
        EMPLOYEE = "employee", "Employee"
        CUSTOMER = "customer", "Customer"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    username = None
    email = models.EmailField("email", unique=True)
    phone = models.CharField(max_length=20, blank=True)
    # Telefon raqam SMS-kod bilan tasdiqlangan-tasdiqlanmaganini bildiradi.
    # OTP orqali kirganlarda avtomatik `True` (kirishning o'zi tasdiqlash
    # edi); Google/Telegram orqali yangi hisobda `False` — bunday
    # foydalanuvchi buyurtma bera olmaydi, avval `/users/me/phone/verify-
    # otp/` orqali raqamini tasdiqlashi kerak (qarang OrderViewSet.perform_create).
    phone_verified = models.BooleanField(default=True)
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.CUSTOMER)
    # Doimiy, kompaniyalararo qidiruvchi ID (kamida 10 raqam) — firma egasi xodimni
    # ishga shu ID orqali taklif qiladi (roadmap: "Worker ID" — profilda ko'rsatiladi).
    worker_id = models.CharField(max_length=12, unique=True, editable=False, blank=True)
    # Google/Telegram orqali yangi hisob yaratilganda `False` — foydalanuvchi
    # rol (mijoz/firma egasi) va profil ma'lumotlarini to'ldirmaguncha
    # (qarang CompleteRegistrationView) `True` bo'lmaydi. Eski (parolli)
    # hisoblar va OTP orqali kirganlar uchun `True` (ular uchun bu qadam yo'q).
    registration_completed = models.BooleanField(default=True)
    # oxirgi so'rov vaqti (onlaynlik) — apps/users/activity.py yozadi
    last_seen = models.DateTimeField(null=True, blank=True, db_index=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []

    objects = UserManager()

    def save(self, *args, **kwargs):
        if not self.worker_id:
            self.worker_id = self._generate_worker_id()
        super().save(*args, **kwargs)

    @staticmethod
    def _generate_worker_id():
        while True:
            candidate = "".join(random.choices("0123456789", k=10))
            if not User.objects.filter(worker_id=candidate).exists():
                return candidate

    def __str__(self):
        return self.email

    @property
    def display_name(self):
        """Ism-familiya to'ldirilmagan (masalan faqat telefon orqali
        ro'yxatdan o'tgan usta) hollarda bo'sh qatorga tushib qolmasligi
        uchun — UI'da "biriktirilmagan" bilan aralashib ketmasin."""
        full = f"{self.first_name} {self.last_name}".strip()
        return full or self.phone or self.email


class UserActivity(models.Model):
    """Foydalanuvchi faol bo'lgan kunlar (statistika uchun, kuniga bitta yozuv)."""

    user = models.ForeignKey("users.User", on_delete=models.CASCADE, related_name="activity_days")
    date = models.DateField(db_index=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=("user", "date"), name="users_activity_once_a_day")]


class AppleAccount(models.Model):
    """Apple ID'ni `User`ga bog'lash — Apple `sub` (barqaror foydalanuvchi ID)
    asosida. Email Apple'ning "Hide My Email" relay manzili bo'lishi mumkin."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey("users.User", on_delete=models.CASCADE, related_name="apple_accounts")
    apple_sub = models.CharField(max_length=255, unique=True, editable=False)
    email = models.EmailField(blank=True)
    # Hisob o'chirilganda Apple tokenini bekor qilish uchun (kirishda authorization_code
    # almashtirib olinadi). Maxfiy — API'da hech qachon qaytarilmaydi.
    refresh_token = models.TextField(blank=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Apple {self.apple_sub} -> {self.user_id}"


class GoogleAccount(models.Model):
    """Google hisobini bizning `User`ga bog'lash — Google berilgan `sub`
    (barqaror, o'zgarmas foydalanuvchi ID) asosida.

    Email/parol bilan kirish endi faqat platforma admini uchun qolgani
    sabab (qarang GoogleLoginView), shu email bilan mavjud-u hali
    bog'lanmagan hisob topilsa va Google uni `email_verified: true` deb
    tasdiqlasa — avtomatik bog'lanadi (bu, aslida, "Sign in with Google"da
    standart amaliyot: Google email egaligini allaqachon tekshirgan).
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        "users.User", on_delete=models.CASCADE, related_name="google_accounts"
    )
    google_sub = models.CharField(max_length=255, unique=True, editable=False)
    # Faqat ma'lumot/audit uchun — login qarorlari bunga emas, `google_sub`ga tayanadi.
    email = models.EmailField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user.email} <- google:{self.google_sub}"


class TelegramAccount(models.Model):
    """Telegram hisobini bizning `User`ga bog'lash — Telegram'ning
    barqaror foydalanuvchi ID'si (`telegram_id`) asosida, xuddi
    `GoogleAccount` bilan bir xil naqsh."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        "users.User", on_delete=models.CASCADE, related_name="telegram_accounts"
    )
    telegram_id = models.BigIntegerField(unique=True, editable=False)
    telegram_username = models.CharField(max_length=64, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user.email} <- telegram:{self.telegram_id}"


class TelegramLoginSession(models.Model):
    """Veb-saytda "Telegram orqali kirish" tugmasi bosilganda yaratiladi.

    Oqim: (1) frontend shu yozuvni yaratadi va `https://t.me/<bot>?start=
    <session_id>` ochadi; (2) foydalanuvchi Telegram'da botga /start bosadi;
    (3) bot webhook'i (qarang TelegramWebhookView) shu session_id'ni topib,
    `telegram_id`/ism/username'ni to'ldiradi; (4) frontend shu orada
    session holatini so'rab turadi (polling) — to'ldirilgach, backend login
    qilib JWT qaytaradi va sessiyani "ishlatilgan" deb belgilaydi.

    Bir martalik va qisqa muddatli (`EXPIRY_MINUTES`) — token o'g'irlab olib
    boshqa birov hisobga kira olmasligi uchun.

    `link_to_user` bo'sh bo'lmasa — bu login uchun EMAS, balki
    allaqachon autentifikatsiyalangan foydalanuvchi profilidan Telegram
    hisobini BOG'LASH uchun yaratilgan sessiya (qarang
    TelegramLinkSessionCreateView/PollView). Webhook mantig'i ikkalasi
    uchun ham bir xil — faqat poll bosqichida farqlanadi.
    """

    EXPIRY_MINUTES = 10

    CLIENT_CHOICES = (
        ("web", "Veb-sayt"),
        ("android", "Android ilova"),
        ("ios", "iOS ilova"),
    )

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    telegram_id = models.BigIntegerField(null=True, blank=True)
    telegram_first_name = models.CharField(max_length=150, blank=True)
    telegram_username = models.CharField(max_length=64, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    is_consumed = models.BooleanField(default=False)
    link_to_user = models.ForeignKey(
        "users.User", null=True, blank=True, on_delete=models.CASCADE, related_name="+"
    )
    client = models.CharField(max_length=10, choices=CLIENT_CHOICES, default="web")

    def is_expired(self):
        return timezone.now() - self.created_at > timedelta(minutes=self.EXPIRY_MINUTES)


class PhoneOTP(models.Model):
    """SMS-tasdiqlash kodi (docs: telefon orqali kirish).

    SMS provayder hali ulanmagan (production oldidan sotib olinadi) — hozircha
    kod javobda `debug_code` sifatida qaytariladi, front bu qiymatni ekranda
    ko'rsatadi. Provayder ulanganda faqat shu joy (view) o'zgaradi.

    Suiiste'moldan himoya: qayta yuborish uchun eng kam kutish vaqti
    (`RESEND_COOLDOWN_SECONDS`), bir vaqt oynasidagi eng ko'p so'rovlar soni
    (`OTPRequestView`da tekshiriladi) va noto'g'ri kod urinishlari soni
    (`attempts`, `MAX_ATTEMPTS`dan oshsa kod bekor qilinadi).
    """

    RESEND_COOLDOWN_SECONDS = 60
    MAX_ATTEMPTS = 5

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    phone = models.CharField(max_length=20)
    code = models.CharField(max_length=6)
    created_at = models.DateTimeField(auto_now_add=True)
    is_used = models.BooleanField(default=False)
    attempts = models.PositiveSmallIntegerField(default=0)

    def is_valid(self):
        return (
            not self.is_used
            and self.attempts < self.MAX_ATTEMPTS
            and timezone.now() - self.created_at < timedelta(minutes=5)
        )


class AccountDeletionRequest(BaseModel):
    """Foydalanuvchi hisobini o'chirishni so'rashi (qarang docs/privacy —
    web/ilova ichidagi "Hisobni o'chirish"). Darhol o'chirilmaydi — platforma
    admini (`IsPlatformAdmin`) ko'rib chiqib tasdiqlaganidan keyingina
    `AdminAccountDeletionApproveView` orqali amalga oshiriladi (qarang
    apps.users.views), chunki buyurtmalar `Order.customer` uchun
    `on_delete=PROTECT` — moliyaviy yozuvlar buzilmasligi kerak, shuning
    uchun "o'chirish" aslida shaxsiy ma'lumotlarni anonimlashtirish."""

    class Status(models.TextChoices):
        PENDING = "pending", "Kutilmoqda"
        APPROVED = "approved", "Tasdiqlandi"
        REJECTED = "rejected", "Rad etildi"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="deletion_requests"
    )
    reason = models.TextField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-created_at",)

    def __str__(self):
        return f"{self.user} — {self.get_status_display()}"
