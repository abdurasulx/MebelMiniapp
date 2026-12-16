"""Django'ning standart fayl ombori: faol joyga (disk yoki R2) yozadi va o'qiydi.

URL o'zgarmaydi (`/media/...`): bulutda bo'lsa `views.media` yo'naltiradi.
"""
import shutil
import tempfile
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import quote

from django.conf import settings
from django.core.files import File
from django.core.files.storage import FileSystemStorage, Storage
from django.utils.deconstruct import deconstructible

from . import locations


@deconstructible
class ActiveStorage(Storage):
    def _disk(self):
        return FileSystemStorage(location=settings.MEDIA_ROOT, base_url=settings.MEDIA_URL)

    def _open(self, name, mode="rb"):
        cloud = locations.active_cloud()
        if not cloud:
            return self._disk()._open(name, mode)
        tmp = tempfile.SpooledTemporaryFile(max_size=8 * 1024 * 1024)
        cloud.download(name, tmp)
        tmp.seek(0)
        return File(tmp, name=name)

    def _save(self, name, content):
        cloud = locations.active_cloud()
        if not cloud:
            return self._disk()._save(name, content)
        name = name.replace("\\", "/")
        with tempfile.SpooledTemporaryFile(max_size=8 * 1024 * 1024) as tmp:
            for chunk in content.chunks():
                tmp.write(chunk)
            tmp.seek(0)
            cloud.upload(name, tmp)
        return name

    def exists(self, name):
        cloud = locations.active_cloud()
        return cloud.size(name) is not None if cloud else self._disk().exists(name)

    def delete(self, name):
        cloud = locations.active_cloud()
        if cloud:
            cloud.delete(name)
        else:
            self._disk().delete(name)

    def size(self, name):
        cloud = locations.active_cloud()
        if not cloud:
            return self._disk().size(name)
        size = cloud.size(name)
        if size is None:
            raise FileNotFoundError(name)
        return size

    def url(self, name):
        return settings.MEDIA_URL + quote(str(name).replace("\\", "/"), safe="/~!*()'")

    def path(self, name):
        if locations.active_cloud():
            raise NotImplementedError("Fayl bulutda: local_copy() ishlating.")
        return self._disk().path(name)


@contextmanager
def local_copy(field_file):
    """Tashqi dasturlar (Blender, arxiv ochish) uchun faylning diskdagi yo'li."""
    cloud = locations.active_cloud()
    if not cloud:
        yield Path(field_file.path)
        return
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / Path(field_file.name).name
        with field_file.storage.open(field_file.name, "rb") as src, path.open("wb") as out:
            shutil.copyfileobj(src, out)
        yield path
