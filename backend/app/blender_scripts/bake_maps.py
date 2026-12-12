"""Blender (headless) - bake tangent-space normal + ambient occlusion maps.

    blender -b --factory-startup --python bake_maps.py -- job.json

job.json: {"low": "low.glb", "high": "high.ply", "out_dir": "...", "size": 2048,
           "ao_samples": 64, "extrusion": 0.01}

The low mesh (with UVs) is the final game-ready mesh; the high mesh is the raw
Hunyuan3D output. Normal = high-poly detail projected onto the low-poly surface.
"""
import json
import sys

import bpy

args = json.load(open(sys.argv[sys.argv.index("--") + 1]))
size = int(args["size"])


def log(*a):
    print("[bake]", *a, flush=True)


def setup_gpu():
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for backend in ("OPTIX", "CUDA"):
        try:
            prefs.compute_device_type = backend
            prefs.get_devices()
            devs = [d for d in prefs.devices if d.type == backend]
            if devs:
                for d in prefs.devices:
                    d.use = d.type == backend
                scene.cycles.device = "GPU"
                log("using", backend, [d.name for d in devs])
                return
        except Exception as e:  # noqa
            log("backend", backend, "unavailable:", e)
    scene.cycles.device = "CPU"
    log("using CPU")


bpy.ops.wm.read_factory_settings(use_empty=True)
setup_gpu()
scene = bpy.context.scene

bpy.ops.import_scene.gltf(filepath=args["low"])
low = [o for o in bpy.context.selected_objects if o.type == "MESH"][0]
low.name = "low"
bpy.ops.object.select_all(action="DESELECT")

bpy.ops.import_scene.gltf(filepath=args["high"])  # both meshes as GLB -> identical axis conversion
high = [o for o in bpy.context.selected_objects if o.type == "MESH"][0]
high.name = "high"
log("low faces", len(low.data.polygons), "high faces", len(high.data.polygons))

# smooth shading on both so normals interpolate (sharp detail comes from the high mesh)
for o in (low, high):
    for p in o.data.polygons:
        p.use_smooth = True

# bake target image on a fresh material of the low mesh
mat = bpy.data.materials.new("bake")
mat.use_nodes = True
low.data.materials.clear()
low.data.materials.append(mat)
nodes = mat.node_tree.nodes
img_node = nodes.new("ShaderNodeTexImage")
nodes.active = img_node


def bake(kind, filename, samples, colorspace):
    img = bpy.data.images.new(kind, width=size, height=size, alpha=False, float_buffer=False)
    img.colorspace_settings.name = colorspace
    img_node.image = img
    scene.cycles.samples = samples
    bpy.ops.object.select_all(action="DESELECT")
    high.select_set(True)
    low.select_set(True)
    bpy.context.view_layer.objects.active = low
    bs = scene.render.bake
    bs.use_selected_to_active = True
    bs.cage_extrusion = float(args.get("extrusion", 0.01))
    bs.max_ray_distance = float(args.get("extrusion", 0.01)) * 4
    bs.margin = 16
    bs.margin_type = "EXTEND"
    if kind == "NORMAL":
        bs.normal_space = "TANGENT"
        bpy.ops.object.bake(type="NORMAL")
    else:
        bpy.ops.object.bake(type="AO")
    img.filepath_raw = filename
    img.file_format = "PNG"
    img.save()
    log("saved", filename)


out = args["out_dir"].rstrip("/")
bake("NORMAL", f"{out}/baked_normal.png", 1, "Non-Color")
bake("AO", f"{out}/baked_ao.png", int(args.get("ao_samples", 64)), "Non-Color")
log("done")
