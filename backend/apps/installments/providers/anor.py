from .base import Provider


class AnorProvider(Provider):
    """Anorbank: ochiq API hujjati topilmadi (docs/NASIYA_UZUM_API.md §9).
    Spetsifikatsiya va sandbox olinmaguncha O'CHIQ."""

    code = "anor"
    title = "Anorbank"
    available = False
