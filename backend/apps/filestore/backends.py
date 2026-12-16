"""Fayllar turadigan joylar: server diski yoki S3-mos bulut (Cloudflare R2).

Ikkalasi bir xil interfeysga ega, shuning uchun sayt ham, ko'chirish ham
"qayerdaligi"ni bilmasdan ishlaydi.
"""
import mimetypes
import os
import shutil
from functools import lru_cache
from pathlib import Path

CONTENT_TYPES = {".glb": "model/gltf-binary", ".gltf": "model/gltf+json", ".usdz": "model/vnd.usdz+zip"}


def content_type(key: str) -> str:
    suffix = os.path.splitext(key)[1].lower()
    return CONTENT_TYPES.get(suffix) or mimetypes.guess_type(key)[0] or "application/octet-stream"


class Local:
    """Bitta yoki bir nechta papka. `dirs`: [(kalit prefiksi, papka)] — birinchi mos kelgani ishlatiladi."""

    kind = "local"

    def __init__(self, dirs):
        self.dirs = [(prefix, Path(root).resolve()) for prefix, root in dirs]

    def path(self, key: str) -> Path:
        for prefix, root in self.dirs:
            if key.startswith(prefix):
                path = (root / key).resolve()
                if root not in path.parents:
                    raise ValueError("bad storage key")
                return path
        raise ValueError("bad storage key")

    def keys(self):
        for prefix, root in self.dirs:
            if not root.is_dir():
                continue
            for path in root.rglob("*"):
                key = path.relative_to(root).as_posix()
                # har kalit faqat o'z papkasidan olinadi (masalan ai3d/ maxfiy papkadan)
                if path.is_file() and key.startswith(prefix) and self.path(key) == path:
                    yield key, path.stat().st_size

    def size(self, key):
        path = self.path(key)
        return path.stat().st_size if path.is_file() else None

    def upload(self, key, fileobj):
        path = self.path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("wb") as out:
            shutil.copyfileobj(fileobj, out)

    def download(self, key, fileobj):
        with self.path(key).open("rb") as src:
            shutil.copyfileobj(src, fileobj)

    def delete(self, key):
        self.path(key).unlink(missing_ok=True)


@lru_cache(maxsize=8)
def client_for(endpoint: str, access_key: str, secret_key: str):
    import boto3
    from botocore.config import Config

    return boto3.client("s3", endpoint_url=endpoint, aws_access_key_id=access_key,
                        aws_secret_access_key=secret_key, region_name="auto",
                        config=Config(signature_version="s3v4", retries={"max_attempts": 4, "mode": "standard"}))


class S3:
    kind = "s3"

    def __init__(self, endpoint, access_key, secret_key, bucket, public_url=""):
        self.endpoint, self.access_key, self.secret_key = endpoint, access_key, secret_key
        self.bucket, self.public_url = bucket, public_url.rstrip("/")

    @property
    def client(self):
        return client_for(self.endpoint, self.access_key, self.secret_key)

    def same_place(self, other) -> bool:
        return other.kind == "s3" and (self.endpoint, self.bucket) == (other.endpoint, other.bucket)

    def keys(self):
        token = None
        while True:
            extra = {"ContinuationToken": token} if token else {}
            page = self.client.list_objects_v2(Bucket=self.bucket, **extra)
            for item in page.get("Contents", []):
                yield item["Key"], item["Size"]
            token = page.get("NextContinuationToken")
            if not token:
                return

    def size(self, key):
        from botocore.exceptions import ClientError

        try:
            return self.client.head_object(Bucket=self.bucket, Key=key)["ContentLength"]
        except ClientError as e:
            if e.response["Error"]["Code"] in ("404", "NoSuchKey", "NotFound"):
                return None
            raise

    def upload(self, key, fileobj):
        self.client.upload_fileobj(fileobj, self.bucket, key, ExtraArgs={"ContentType": content_type(key)})

    def download(self, key, fileobj):
        self.client.download_fileobj(self.bucket, key, fileobj)

    def delete(self, key):
        self.client.delete_object(Bucket=self.bucket, Key=key)

    def url(self, key, method="get", expires=3600):
        operation = "put_object" if method == "put" else "get_object"
        return self.client.generate_presigned_url(operation, Params={"Bucket": self.bucket, "Key": key},
                                                  ExpiresIn=expires)

    def allow_browsers(self):
        """3D ko'rinish faylni brauzerdan o'qiydi: yo'naltirilgan so'rovda Origin "null" bo'ladi."""
        self.client.put_bucket_cors(Bucket=self.bucket, CORSConfiguration={"CORSRules": [
            {"AllowedOrigins": ["*"], "AllowedMethods": ["GET", "HEAD"], "AllowedHeaders": ["*"],
             "ExposeHeaders": ["Content-Length"], "MaxAgeSeconds": 3600}]})
