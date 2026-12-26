from rest_framework import permissions
from rest_framework.exceptions import PermissionDenied

from . import services


class ARProRequired(PermissionDenied):
    default_detail = "AR Studio PRO obunasi kerak"
    default_code = "AR_PRO_REQUIRED"


class HasARPro(permissions.BasePermission):
    """Barcha PRO API'lar (va keyin WebSocket / asset URL'lar) shu tekshiruvdan o'tadi — mobil UI'ni
    yashirish yetarli emas. Huquq bo'lmasa 403 + `code: AR_PRO_REQUIRED`."""

    def has_permission(self, request, view):
        user = request.user
        if not (user and user.is_authenticated):
            return False
        if services.has_pro(user):
            return True
        raise ARProRequired()


class IsPlatformAdmin(permissions.BasePermission):
    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.role == "platform_admin")


class ProjectsAccess(permissions.BasePermission):
    """Loyihalar: muddati tugagan foydalanuvchi ham o'z loyihalarini KO'RADI (o'chirilmaydi, qayta obunada tiklanadi);
    yaratish/tahrirlash/o'chirish esa faol PRO talab qiladi."""

    def has_permission(self, request, view):
        user = request.user
        if not (user and user.is_authenticated):
            return False
        if request.method in permissions.SAFE_METHODS or getattr(view, "action", None) == "add_to_cart":
            return True
        if services.has_pro(user):
            return True
        raise ARProRequired()
