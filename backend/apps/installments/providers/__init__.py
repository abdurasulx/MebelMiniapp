from django.conf import settings

from .anor import AnorProvider
from .base import Provider, ProviderError, ProviderRefused, ProviderUnavailable  # noqa: F401
from .fake import FakeProvider
from .uzum import UzumNasiyaProvider

PROVIDER_CODES = ("uzum", "anor")


def mode():
    return getattr(settings, "INSTALLMENT_MODE", "off")


def get_provider(code):
    """Rejimga qarab provayder: off — hech biri, fake — sinov, live — haqiqiy."""
    m = mode()
    if m == "off" or code not in PROVIDER_CODES:
        return None
    if m == "fake":
        return FakeProvider(code)
    if code == "uzum":
        return UzumNasiyaProvider()
    return AnorProvider()
