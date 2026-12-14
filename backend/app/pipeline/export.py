"""Assemble the master PBR GLB and convert it to GLTF / OBJ / FBX / STL / web GLB."""
from __future__ import annotations

import json
import logging
import os
import struct
import subprocess
from pathlib import Path

import numpy as np
import trimesh
from PIL import Image

from ..config import BLENDER_SCRIPTS, DATA_DIR, find_blender
from . import vida_mark

log = logging.getLogger("studio.export")


def build_master_glb(mesh_uv: trimesh.Trimesh, tex_dir: Path, out_path: Path, scale: float, extras: dict) -> Path:
    """mesh_uv: low-poly mesh with UVs in model units, Y-up, front = +Z."""
    from .measure import normalize_pose
    m = mesh_uv.copy()
    uv = m.visual.uv.copy()
    m.apply_scale(scale)
    m = normalize_pose(m)
    albedo = Image.open(tex_dir / "albedo.png").convert("RGB")
    # mark the base colour as AI-generated; web GLB / USDZ / OBJ are all derived from this image
    key = watermark_key()
    if key:
        albedo = vida_mark.mark_image(albedo, key)
    else:
        log.warning("no watermark key (VIDA_WM_KEY or data/wm_key.txt): texture is exported unmarked")
    extras["vida"] = {"ai": True, "source": "VIDA AI 3D", "watermark": bool(key)}
    orm = Image.open(tex_dir / "orm.png").convert("RGB")
    normal = Image.open(tex_dir / "normal.png").convert("RGB")
    mat = trimesh.visual.material.PBRMaterial(
        name="furniture",
        baseColorTexture=albedo, baseColorFactor=[255, 255, 255, 255],
        metallicRoughnessTexture=orm, metallicFactor=1.0, roughnessFactor=1.0,
        normalTexture=normal, occlusionTexture=orm, doubleSided=False)
    m.visual = trimesh.visual.TextureVisuals(uv=uv, material=mat)
    m.metadata["name"] = extras.get("name", "furniture")
    scene = trimesh.Scene()
    scene.add_geometry(m, node_name="furniture", geom_name="furniture")
    scene.metadata["extras"] = extras
    out_path.parent.mkdir(parents=True, exist_ok=True)
    data = scene.export(file_type="glb", include_normals=True)
    out_path.write_bytes(data)
    _dedupe_and_tag(out_path, extras)
    return out_path


def _dedupe_and_tag(path: Path, extras: dict):
    """Share one ORM image between occlusion + metallicRoughness and store provenance in asset.extras."""
    import pygltflib
    g = pygltflib.GLTF2().load(str(path))
    for mat in g.materials:
        pbr = mat.pbrMetallicRoughness
        if mat.occlusionTexture is not None and pbr and pbr.metallicRoughnessTexture is not None:
            mat.occlusionTexture.index = pbr.metallicRoughnessTexture.index
    tag_glb(g, extras)
    try:
        g = _prune_unused(g)
    except Exception as e:  # pruning is an optimisation only
        log.warning("prune failed: %s", e)
    g.save(str(path))
    stamp_asset(path, extras)


GENERATOR = "VIDA AI 3D Studio (Hunyuan3D-2mv + Hunyuan3D-Paint)"
COPYRIGHT = "AI-generated with VIDA Market"


def watermark_key() -> str:
    path = DATA_DIR / "wm_key.txt"
    return os.environ.get("VIDA_WM_KEY") or (path.read_text().strip() if path.exists() else "")


def tag_glb(g, extras: dict):
    """Store provenance (AI-estimated regions, scale status) where viewers can read it."""
    g.asset.generator = GENERATOR
    g.asset.copyright = COPYRIGHT
    g.asset.extras = extras
    g.extras = extras
    for sc in g.scenes:
        sc.extras = extras  # three.js: gltf.scene.userData


def tag_file(path: Path, extras: dict):
    import pygltflib
    g = pygltflib.GLTF2().load(str(path))
    tag_glb(g, extras)
    g.save(str(path))
    stamp_asset(path, extras)


def stamp_asset(path: Path, extras: dict):
    """pygltflib overwrites `asset` when it saves, so write it into the JSON chunk afterwards."""
    doc, blob = vida_mark.read_glb(path.read_bytes())
    doc["asset"].update(generator=GENERATOR, copyright=COPYRIGHT, extras=extras)
    text = json.dumps(doc, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    chunks = struct.pack("<I4s", len(text), b"JSON") + text
    if blob:
        chunks += struct.pack("<I4s", len(blob), b"BIN\x00") + blob
    path.write_bytes(struct.pack("<4sII", b"glTF", 2, 12 + len(chunks)) + chunks)


def _prune_unused(g):
    used_tex = set()
    for mat in g.materials:
        pbr = mat.pbrMetallicRoughness
        for t in (pbr.baseColorTexture if pbr else None, pbr.metallicRoughnessTexture if pbr else None,
                  mat.normalTexture, mat.occlusionTexture, mat.emissiveTexture):
            if t is not None:
                used_tex.add(t.index)
    if len(used_tex) == len(g.textures):
        return g
    # rebuild via binary blob round-trip is complex; simply leave unused textures pointing
    # to a shared image so no extra bytes are kept.
    keep_img = {g.textures[i].source for i in used_tex}
    for i, t in enumerate(g.textures):
        if i not in used_tex and t.source not in keep_img:
            t.source = next(iter(keep_img))
    return _compact_buffers(g)


def _compact_buffers(g):
    """Drop images no texture references and re-pack the binary buffer."""
    import pygltflib
    used_imgs = {t.source for t in g.textures}
    blob = g.binary_blob()
    used_views = set()
    for acc in g.accessors:
        if acc.bufferView is not None:
            used_views.add(acc.bufferView)
    for i, img in enumerate(g.images):
        if i in used_imgs and img.bufferView is not None:
            used_views.add(img.bufferView)
    new_blob = bytearray()
    remap = {}
    new_views = []
    for i, bv in enumerate(g.bufferViews):
        if i not in used_views:
            continue
        while len(new_blob) % 4:
            new_blob.append(0)
        off = len(new_blob)
        new_blob += blob[bv.byteOffset or 0:(bv.byteOffset or 0) + bv.byteLength]
        remap[i] = len(new_views)
        new_views.append(pygltflib.BufferView(buffer=0, byteOffset=off, byteLength=bv.byteLength,
                                              byteStride=bv.byteStride, target=bv.target))
    img_remap, new_imgs = {}, []
    for i, img in enumerate(g.images):
        if i in used_imgs:
            if img.bufferView is not None:
                img.bufferView = remap[img.bufferView]
            img_remap[i] = len(new_imgs)
            new_imgs.append(img)
    for acc in g.accessors:
        if acc.bufferView is not None:
            acc.bufferView = remap[acc.bufferView]
    for t in g.textures:
        t.source = img_remap[t.source]
    g.bufferViews = new_views
    g.images = new_imgs
    g.buffers[0].byteLength = len(new_blob)
    g.set_binary_blob(bytes(new_blob))
    return g


def run_blender(script: str, job: dict, job_path: Path, timeout: int = 1800) -> str:
    blender = find_blender()
    if not blender:
        raise RuntimeError("Blender not found - install it (snap install blender --classic) or set FAS_BLENDER")
    job_path.write_text(json.dumps(job))
    cmd = [blender, "-b", "--factory-startup", "--python", str(BLENDER_SCRIPTS / script), "--", str(job_path)]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    out = p.stdout + p.stderr
    if p.returncode != 0 or "Traceback" in out:
        log.error("Blender failed:\n%s", out[-4000:])
        raise RuntimeError("Blender step failed: " + out.strip().splitlines()[-1] if out.strip() else "unknown")
    return out


def export_formats(master: Path, export_dir: Path, formats: list[str], web: dict, extras: dict | None = None) -> dict:
    """Produce requested formats next to the master GLB. Returns {format: path}."""
    results = {"glb": str(master)}
    outputs = []
    if "fbx" in formats:
        outputs.append({"format": "fbx", "path": str(export_dir / "fbx" / "model.fbx")})
    if "obj" in formats:
        outputs.append({"format": "obj", "path": str(export_dir / "obj" / "model.obj")})
    if "gltf" in formats:
        outputs.append({"format": "gltf", "path": str(export_dir / "gltf" / "model.gltf")})
    if "web_glb" in formats:
        outputs.append({"format": "web_glb", "path": str(export_dir / "model_web.glb"), **web})
    if outputs:
        run_blender("convert_export.py", {"src": str(master), "outputs": outputs}, export_dir / "export_job.json")
        for o in outputs:
            if Path(o["path"]).exists():
                results[o["format"]] = o["path"]
        if extras and "web_glb" in results:
            tag_file(Path(results["web_glb"]), extras)
    if "usdz" in formats:
        src = results.get("web_glb") or str(master)
        out = {"format": "usdz", "path": str(export_dir / "model.usdz"), "src": src}
        run_blender("convert_export.py", {"src": src, "outputs": [out]}, export_dir / "export_usdz_job.json")
        if Path(out["path"]).exists():
            results["usdz"] = out["path"]
    if "stl" in formats:
        m = trimesh.load(master, force="mesh")
        # STL has no units; we write millimetres (3D-printing / CAD convention)
        m.apply_scale(1000.0)
        p = export_dir / "model_mm.stl"
        m.export(p)
        results["stl"] = str(p)
    return results


def render_thumbnail(glb: Path, out_png: Path, size: int = 512):
    """Quick CPU-free-of-GPU thumbnail via pyrender-less approach: use Blender Eevee if present."""
    script = f"""
import bpy, math, mathutils
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=r'{glb}')
objs=[o for o in bpy.context.scene.objects if o.type=='MESH']
mn=mathutils.Vector((1e9,)*3); mx=mathutils.Vector((-1e9,)*3)
for o in objs:
    for c in o.bound_box:
        w=o.matrix_world@mathutils.Vector(c); mn=mathutils.Vector(map(min,mn,w)); mx=mathutils.Vector(map(max,mx,w))
ctr=(mn+mx)/2; r=(mx-mn).length/2
sc=bpy.context.scene
sc.render.engine='BLENDER_EEVEE' if 'BLENDER_EEVEE' in [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties['engine'].enum_items] else 'BLENDER_EEVEE_NEXT'
sc.render.resolution_x=sc.render.resolution_y={size}
sc.render.film_transparent=True
w=bpy.data.worlds.new('w'); sc.world=w; w.use_nodes=True
w.node_tree.nodes['Background'].inputs[0].default_value=(1,1,1,1); w.node_tree.nodes['Background'].inputs[1].default_value=0.55
cam=bpy.data.cameras.new('c'); co=bpy.data.objects.new('c',cam); sc.collection.objects.link(co); sc.camera=co
cam.lens=50
d=r*3.2
co.location=ctr+mathutils.Vector((d*math.sin(math.radians(35)), -d*math.cos(math.radians(35)), d*0.45))
co.rotation_euler=(ctr-co.location).to_track_quat('-Z','Y').to_euler()
l=bpy.data.lights.new('k','SUN'); l.energy=1.2; lo=bpy.data.objects.new('k',l); sc.collection.objects.link(lo); lo.rotation_euler=(math.radians(50),0,math.radians(30))
sc.render.filepath=r'{out_png}'
sc.view_settings.view_transform='Standard'
bpy.ops.render.render(write_still=True)
"""
    blender = find_blender()
    if not blender:
        return False
    p = subprocess.run([blender, "-b", "--factory-startup", "--python-expr", script], capture_output=True, text=True, timeout=300)
    return out_png.exists()
