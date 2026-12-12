"""Blender (headless) - convert the master GLB into other formats / a web-optimised GLB.

    blender -b --factory-startup --python convert_export.py -- job.json

job.json: {"src": "model.glb", "outputs": [
    {"format": "fbx",  "path": "model.fbx"},
    {"format": "obj",  "path": "model.obj"},
    {"format": "gltf", "path": "gltf/model.gltf"},
    {"format": "web_glb", "path": "model_web.glb", "target_faces": 30000, "texture_size": 1024, "draco": true}
]}
"""
import json
import os
import sys

import bpy

job = json.load(open(sys.argv[sys.argv.index("--") + 1]))


def log(*a):
    print("[export]", *a, flush=True)


def load(src=None):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=src or job["src"])
    return [o for o in bpy.context.scene.objects if o.type == "MESH"]


def select_meshes(meshes):
    bpy.ops.object.select_all(action="DESELECT")
    for o in meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]


for out in job["outputs"]:
    fmt, path = out["format"], out["path"]
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    meshes = load(out.get("src"))
    select_meshes(meshes)
    if fmt == "fbx":
        # embed textures; furniture stores / DCC tools expect metres and Y-up
        bpy.ops.export_scene.fbx(filepath=path, use_selection=True, path_mode="COPY", embed_textures=True,
                                 axis_forward="-Z", axis_up="Y", apply_unit_scale=True, mesh_smooth_type="FACE")
    elif fmt == "obj":
        # glTF images are packed in memory - write them next to the OBJ so the MTL can reference them
        tex_dir = os.path.dirname(path)
        for img in bpy.data.images:
            if img.packed_file:
                ext = ".jpg" if img.file_format == "JPEG" else ".png"
                fp = os.path.join(tex_dir, bpy.path.clean_name(img.name) + ext)
                img.filepath_raw = fp
                img.save()
                img.unpack(method="REMOVE")
                img.filepath = fp
        bpy.ops.wm.obj_export(filepath=path, export_selected_objects=True, export_materials=True,
                              export_pbr_extensions=True, path_mode="RELATIVE", forward_axis="NEGATIVE_Z", up_axis="Y")
    elif fmt == "gltf":
        bpy.ops.export_scene.gltf(filepath=path, export_format="GLTF_SEPARATE", use_selection=True,
                                  export_yup=True, export_image_format="AUTO")
    elif fmt == "usdz":
        # iPhone / iPad AR Quick Look: Y-up, metres, UsdPreviewSurface materials, textures packed in the .usdz
        props = {p.identifier for p in bpy.ops.wm.usd_export.get_rna_type().properties}
        want = {"export_materials": True, "generate_preview_surface": True, "export_textures_mode": "NEW",
                "convert_scene_units": "METERS", "convert_orientation": True, "export_global_up_selection": "Y",
                "export_global_forward_selection": "NEGATIVE_Z", "selected_objects_only": True,
                "usdz_downscale_size": "2048"}
        kw = {k: v for k, v in want.items() if k in props}
        try:
            bpy.ops.wm.usd_export(filepath=path, **kw)
        except TypeError:   # an option value not supported by this Blender version
            kw.pop("usdz_downscale_size", None)
            bpy.ops.wm.usd_export(filepath=path, **kw)
    elif fmt == "web_glb":
        target = int(out.get("target_faces", 30000))
        for o in meshes:
            n = len(o.data.polygons)
            if n > target:
                mod = o.modifiers.new("decimate", "DECIMATE")
                mod.ratio = target / n
                mod.use_collapse_triangulate = True
                bpy.context.view_layer.objects.active = o
                bpy.ops.object.modifier_apply(modifier=mod.name)
            log("faces", n, "->", len(o.data.polygons))
        ts = int(out.get("texture_size", 1024))
        for img in bpy.data.images:
            if img.size[0] > ts:
                img.scale(ts, ts)
        bpy.ops.export_scene.gltf(
            filepath=path, export_format="GLB", use_selection=True, export_yup=True,
            export_image_format="JPEG", export_jpeg_quality=int(out.get("jpeg_quality", 85)),
            export_draco_mesh_compression_enable=bool(out.get("draco", True)),
            export_draco_mesh_compression_level=6, export_draco_position_quantization=14,
            export_draco_normal_quantization=10, export_draco_texcoord_quantization=12)
    log("wrote", fmt, path, os.path.getsize(path) if os.path.exists(path) else "MISSING")
log("done")
