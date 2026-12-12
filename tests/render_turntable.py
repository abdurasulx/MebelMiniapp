"""Blender: render a GLB from front/left/back/right/3-4 into one strip (visual QA).

    blender -b --factory-startup --python tests/render_turntable.py -- model.glb out.png
"""
import math, sys
import bpy, mathutils
src, out = sys.argv[sys.argv.index("--") + 1:][:2]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=src)
objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
mn = mathutils.Vector((1e9,) * 3); mx = -mn
for o in objs:
    for c in o.bound_box:
        w = o.matrix_world @ mathutils.Vector(c)
        mn = mathutils.Vector(map(min, mn, w)); mx = mathutils.Vector(map(max, mx, w))
ctr = (mn + mx) / 2; r = (mx - mn).length / 2
sc = bpy.context.scene
eng = [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items]
sc.render.engine = "BLENDER_EEVEE" if "BLENDER_EEVEE" in eng else "BLENDER_EEVEE_NEXT"
sc.render.resolution_x = sc.render.resolution_y = 360
sc.view_settings.view_transform = "Standard"
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (1, 1, 1, 1)
l = bpy.data.lights.new("k", "SUN"); l.energy = 2.5
lo = bpy.data.objects.new("k", l); sc.collection.objects.link(lo); lo.rotation_euler = (math.radians(50), 0, math.radians(25))
cam = bpy.data.cameras.new("c"); co = bpy.data.objects.new("c", cam); sc.collection.objects.link(co); sc.camera = co
cam.lens = 50
files = []
# glTF front (+Z) == Blender -Y
for i, (name, az, el) in enumerate((("front", 0, 8), ("left", -90, 8), ("back", 180, 8), ("right", 90, 8), ("iso", -40, 25))):
    d = r * 3.4
    co.location = ctr + mathutils.Vector((d * math.cos(math.radians(el)) * math.sin(math.radians(az)),
                                          -d * math.cos(math.radians(el)) * math.cos(math.radians(az)),
                                          d * math.sin(math.radians(el))))
    co.rotation_euler = (ctr - co.location).to_track_quat("-Z", "Y").to_euler()
    f = out.replace(".png", f"_{i}.png"); sc.render.filepath = f
    bpy.ops.render.render(write_still=True); files.append(f)
imgs = [bpy.data.images.load(f) for f in files]
W = 360 * len(imgs)
strip = bpy.data.images.new("strip", W, 360)
px = [0.0] * (W * 360 * 4)
for k, im in enumerate(imgs):
    p = list(im.pixels)
    for y in range(360):
        row = p[y * 360 * 4:(y + 1) * 360 * 4]
        s = (y * W + k * 360) * 4
        px[s:s + 360 * 4] = row
strip.pixels[:] = px
strip.filepath_raw = out; strip.file_format = "PNG"; strip.save()
import os
for f in files: os.remove(f)
print("strip", out)
