import io
import json
import struct

import numpy as np
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from PIL import Image

from .geometry import classify_shape, extract_bbox
from .models import Model3D
from .vida_mark import is_ai_model, mark_image


def make_glb(accessors, meshes=None):
    """Minimal GLB fayl (faqat JSON chunk, BIN kerak emas — biz faqat
    accessor.min/max metama'lumotini o'qiymiz)."""
    gltf = {
        "asset": {"version": "2.0"},
        "accessors": accessors,
        "meshes": meshes
        if meshes is not None
        else [{"primitives": [{"attributes": {"POSITION": 0}}]}],
    }
    json_bytes = json.dumps(gltf).encode("utf-8")
    padding = (4 - len(json_bytes) % 4) % 4
    json_bytes += b" " * padding

    header = struct.pack("<4sII", b"glTF", 2, 12 + 8 + len(json_bytes))
    chunk_header = struct.pack("<I4s", len(json_bytes), b"JSON")
    return io.BytesIO(header + chunk_header + json_bytes)


class GeometryTests(TestCase):
    def test_extract_bbox_from_valid_glb(self):
        glb = make_glb([{"min": [0.0, 0.0, 0.0], "max": [0.5, 1.0, 0.3]}])
        bbox = extract_bbox(glb)
        self.assertEqual(bbox, {"width": 0.5, "height": 1.0, "depth": 0.3})

    def test_extract_bbox_aggregates_multiple_primitives(self):
        glb = make_glb(
            [
                {"min": [-0.2, 0.0, 0.0], "max": [0.2, 0.5, 0.1]},
                {"min": [0.0, 0.4, -0.1], "max": [0.3, 1.2, 0.1]},
            ],
            meshes=[
                {
                    "primitives": [
                        {"attributes": {"POSITION": 0}},
                        {"attributes": {"POSITION": 1}},
                    ]
                }
            ],
        )
        bbox = extract_bbox(glb)
        # X: -0.2..0.3 -> 0.5, Y: 0..1.2 -> 1.2, Z: -0.1..0.1 -> 0.2
        self.assertEqual(bbox, {"width": 0.5, "height": 1.2, "depth": 0.2})

    def test_non_glb_file_returns_none(self):
        self.assertIsNone(extract_bbox(io.BytesIO(b"not a glb file")))

    def test_glb_without_position_accessors_returns_none(self):
        glb = make_glb([], meshes=[])
        self.assertIsNone(extract_bbox(glb))

    def test_classify_shape_tall(self):
        self.assertEqual(classify_shape({"width": 0.5, "height": 1.8, "depth": 0.5}), "baland")

    def test_classify_shape_wide(self):
        self.assertEqual(classify_shape({"width": 2.0, "height": 0.5, "depth": 0.6}), "keng")

    def test_classify_shape_deep(self):
        self.assertEqual(classify_shape({"width": 0.5, "height": 0.5, "depth": 1.5}), "chuqur")

    def test_classify_shape_cube_like(self):
        self.assertEqual(classify_shape({"width": 0.5, "height": 0.55, "depth": 0.5}), "kub_simon")

    def test_classify_shape_handles_missing_bbox(self):
        self.assertEqual(classify_shape(None), "")


class ZipWithoutBlenderTests(TestCase):
    """ZIP ichidagi tayyor GLB Blender'siz serverda ham `ready` bo'lishi kerak."""

    def _model_from_zip(self, files):
        import zipfile
        from io import BytesIO

        from django.core.files.base import ContentFile
        from django.core.management import call_command

        from apps.assets.models import Model3D

        buf = BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            for name, data in files.items():
                zf.writestr(name, data)
        m = Model3D()
        m.glb_file.save("model.zip", ContentFile(buf.getvalue()), save=False)
        m.status = Model3D.Status.PROCESSING
        m.save()
        from unittest import mock

        with mock.patch("shutil.which", return_value=None):
            call_command("process_model3d", str(m.id))
        m.refresh_from_db()
        return m

    def test_zip_with_glb_becomes_ready_without_blender(self):
        glb = make_glb([{"min": [0.0, 0.0, 0.0], "max": [0.5, 1.0, 0.3]}]).getvalue()
        m = self._model_from_zip({"folder/chair.glb": glb, "folder/readme.txt": b"x"})
        self.assertEqual(m.status, "ready")
        self.assertTrue(m.glb_file.name.endswith(".glb"))
        self.assertAlmostEqual(float(m.bbox_height), 1.0, places=2)

    def test_zip_with_only_fbx_fails_with_clear_state_without_blender(self):
        m = self._model_from_zip({"chair.fbx": b"FBX"})
        self.assertEqual(m.status, "failed")


def make_textured_glb(image, fmt="PNG", quality=None, extras=None):
    """Bitta teksturali minimal GLB (AI belgisini tekshirish uchun)."""
    buf = io.BytesIO()
    image.save(buf, fmt, **({"quality": quality} if quality else {}))
    raw = buf.getvalue()
    blob = raw + b"\0" * (-len(raw) % 4)
    asset = {"version": "2.0", **({"extras": extras} if extras else {})}
    doc = json.dumps({"asset": asset, "buffers": [{"byteLength": len(blob)}],
                      "bufferViews": [{"buffer": 0, "byteLength": len(raw)}],
                      "images": [{"bufferView": 0, "mimeType": "image/" + fmt.lower()}]}).encode()
    doc += b" " * (-len(doc) % 4)
    chunks = struct.pack("<I4s", len(doc), b"JSON") + doc + struct.pack("<I4s", len(blob), b"BIN\0") + blob
    return struct.pack("<4sII", b"glTF", 2, 12 + len(chunks)) + chunks


def sample_texture(seed=1):
    rng = np.random.default_rng(seed)
    base = Image.fromarray(rng.integers(40, 200, (64, 64, 3), np.uint8)).resize((2048, 2048), Image.BICUBIC)
    grain = rng.normal(0, 6, (2048, 2048, 1))
    return Image.fromarray(np.clip(np.asarray(base) + grain, 0, 255).astype(np.uint8))


class AiWatermarkTests(TestCase):
    KEY = "test-key"

    def test_unmarked_texture_is_not_ai(self):
        self.assertFalse(is_ai_model(make_textured_glb(sample_texture()), self.KEY))

    def test_mark_survives_reexport_without_metadata(self):
        marked = mark_image(sample_texture(), self.KEY)
        self.assertTrue(is_ai_model(make_textured_glb(marked), self.KEY))
        # siqish + kichraytirish + ag'darish (qayta eksport shunday qiladi)
        small = marked.resize((1024, 1024), Image.LANCZOS).transpose(Image.FLIP_TOP_BOTTOM)
        self.assertTrue(is_ai_model(make_textured_glb(small, "JPEG", 60), self.KEY))

    def test_wrong_key_does_not_match(self):
        marked = mark_image(sample_texture(), self.KEY)
        self.assertFalse(is_ai_model(make_textured_glb(marked), "other-key"))

    def test_metadata_alone_is_enough(self):
        glb = make_textured_glb(sample_texture(), extras={"vida": {"ai": True}})
        self.assertTrue(is_ai_model(glb, ""))

    def test_broken_file_is_not_ai(self):
        self.assertFalse(is_ai_model(b"glTF garbage", self.KEY))
        self.assertFalse(is_ai_model(b"", self.KEY))

    @override_settings(AI_WATERMARK_KEY=KEY)
    def test_model_flags_uploaded_file(self):
        marked = make_textured_glb(mark_image(sample_texture(), self.KEY))
        clean = make_textured_glb(sample_texture())
        model = Model3D(glb_file=SimpleUploadedFile("a.glb", marked))
        model._detect_ai_upload({})
        self.assertTrue(model.is_ai_generated)
        # firma o'z dizaynerining fayliga almashtirsa belgi olinadi
        model.glb_file = SimpleUploadedFile("b.glb", clean)
        model._detect_ai_upload({})
        self.assertFalse(model.is_ai_generated)
