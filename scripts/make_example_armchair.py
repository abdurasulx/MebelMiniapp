"""Blender script: procedural fabric armchair photographed 'smartphone style' in a room.

    blender -b --factory-startup --python scripts/make_example_armchair.py -- examples/fabric_armchair_room

Busy background (walls, floor, rug, plant), wide-angle 26 mm lens, camera held at
~1.1 m and slightly tilted - a harder test than the studio example.
Real size: width 78 cm, height 82 cm, depth 80 cm.
"""
import math
import os
import random
import sys

import bpy
import mathutils

out = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else "examples/fabric_armchair_room"
os.makedirs(out, exist_ok=True)
random.seed(3)
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene


def principled(name, color, rough=0.5, metal=0.0, noise_scale=0.0, bump=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if noise_scale:
        n = nt.nodes.new("ShaderNodeTexNoise")
        n.inputs["Scale"].default_value = noise_scale
        n.inputs["Detail"].default_value = 8
        bn = nt.nodes.new("ShaderNodeBump")
        bn.inputs["Strength"].default_value = bump
        nt.links.new(n.outputs["Fac"], bn.inputs["Height"])
        nt.links.new(bn.outputs["Normal"], b.inputs["Normal"])
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.inputs[0].default_value = 0.25
        mix.inputs[6].default_value = (*color, 1)
        mix.inputs[7].default_value = tuple(c * 0.75 for c in color) + (1,)
        nt.links.new(n.outputs["Fac"], mix.inputs[0])
        nt.links.new(mix.outputs[2], b.inputs["Base Color"])
    return m


FABRIC = principled("fabric", (0.13, 0.22, 0.30), 0.9, 0, 220, 0.35)
CUSHION = principled("cushion", (0.15, 0.25, 0.34), 0.9, 0, 220, 0.35)
LEGWOOD = principled("legs", (0.08, 0.04, 0.015), 0.45)
FLOOR = principled("floor", (0.35, 0.22, 0.12), 0.4, 0, 3, 0.1)
WALL = principled("wall", (0.75, 0.72, 0.66), 0.9)
RUG = principled("rug", (0.55, 0.45, 0.35), 1.0, 0, 60, 0.3)
PLANT = principled("plant", (0.05, 0.25, 0.06), 0.7)
POT = principled("pot", (0.6, 0.3, 0.2), 0.6)


def rbox(name, size, loc, mat, bevel=0.03, parent=None):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.object
    o.name = name
    o.scale = size
    bpy.ops.object.transform_apply(scale=True)
    if bevel:
        mod = o.modifiers.new("b", "BEVEL")
        mod.width = bevel
        mod.segments = 5
    o.data.materials.append(mat)
    bpy.ops.object.shade_smooth()
    if parent:
        o.parent = parent
    return o


# ---- armchair (front faces -Y), parented to an empty so we can rotate it for each view
root = bpy.data.objects.new("chair", None)
sc.collection.objects.link(root)
W, D, H = 0.78, 0.80, 0.82
leg = 0.12
rbox("base", (W - 0.02, D - 0.06, 0.22), (0, 0.01, leg + 0.11), FABRIC, 0.04, root)
rbox("seat", (W - 0.30, D - 0.22, 0.12), (0, -0.07, leg + 0.28), CUSHION, 0.05, root)
rbox("back", (W - 0.02, 0.18, H - leg - 0.18), (0, D / 2 - 0.12, leg + 0.18 + (H - leg - 0.18) / 2), FABRIC, 0.06, root)
rbox("backcushion", (W - 0.30, 0.12, 0.38), (0, D / 2 - 0.26, leg + 0.52), CUSHION, 0.05, root)
for sx in (-1, 1):
    rbox(f"arm{sx}", (0.15, D - 0.06, 0.44), (sx * (W / 2 - 0.075), 0.01, leg + 0.22 + 0.03), FABRIC, 0.06, root)
for sx in (-1, 1):
    for sy in (-1, 1):
        bpy.ops.mesh.primitive_cone_add(radius1=0.018, radius2=0.026, depth=leg, vertices=20,
                                        location=(sx * (W / 2 - 0.06), sy * (D / 2 - 0.08), leg / 2))
        o = bpy.context.object
        o.data.materials.append(LEGWOOD)
        o.parent = root
        bpy.ops.object.shade_smooth()

# ---- room
bpy.ops.mesh.primitive_plane_add(size=12, location=(0, 0, 0))
bpy.context.object.data.materials.append(FLOOR)
rbox("rug", (2.2, 1.6, 0.01), (0, 0, 0.005), RUG, 0)
rbox("wall_back", (8, 0.1, 3), (0, 2.2, 1.5), WALL, 0)
rbox("wall_side", (0.1, 8, 3), (-2.6, 0, 1.5), WALL, 0)
bpy.ops.mesh.primitive_cylinder_add(radius=0.16, depth=0.35, location=(1.4, 1.6, 0.175))
bpy.context.object.data.materials.append(POT)
for i in range(7):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.18, location=(1.4 + random.uniform(-.15, .15), 1.6 + random.uniform(-.15, .15), 0.5 + i * 0.09))
    bpy.context.object.data.materials.append(PLANT)
rbox("sideboard", (1.0, 0.4, 0.7), (-1.6, 1.9, 0.35), principled("sb", (0.9, 0.9, 0.88), 0.3), 0.01)

# ---- lighting: window light + warm ceiling lamp
sun = bpy.data.lights.new("sun", "SUN")
sun.energy = 2.5
so = bpy.data.objects.new("sun", sun)
sc.collection.objects.link(so)
so.rotation_euler = (math.radians(55), 0, math.radians(-40))
lamp = bpy.data.lights.new("lamp", "AREA")
lamp.energy = 180
lamp.size = 1.5
lamp.color = (1.0, 0.93, 0.85)
lo = bpy.data.objects.new("lamp", lamp)
sc.collection.objects.link(lo)
lo.location = (0.3, -0.5, 2.8)
world = bpy.data.worlds.new("w")
sc.world = world
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (0.8, 0.85, 0.95, 1)
world.node_tree.nodes["Background"].inputs[1].default_value = 0.4

sc.render.engine = "CYCLES"
sc.cycles.samples = 64
try:
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "OPTIX"
    prefs.get_devices()
    for d in prefs.devices:
        d.use = True
    sc.cycles.device = "GPU"
except Exception:
    pass
sc.render.resolution_x = 1080   # portrait phone photo, 3:4
sc.render.resolution_y = 1440
sc.view_settings.view_transform = "AgX" if "AgX" in [v.identifier for v in bpy.types.ColorManagedViewSettings.bl_rna.properties["view_transform"].enum_items] else "Filmic"

cam = bpy.data.cameras.new("cam")
cam.lens = 26
co = bpy.data.objects.new("cam", cam)
sc.collection.objects.link(co)
sc.camera = co
# camera stays in front of the chair (-Y side); the chair is turned for each view, as when walking around it
co.location = (0.05, -2.3, 1.1)
target = mathutils.Vector((0, 0, 0.42))
# chair rotation about Z: front=0. "left" view = camera at the chair's own left side
# (chair's left is +X since it faces -Y) -> turn the chair by -90 deg.
shots = {"front": 0, "left": -90, "back": 180, "right": 90, "angle_photo": -30}
for name, rot in shots.items():
    root.rotation_euler = (0, 0, math.radians(rot))
    jitter = mathutils.Vector((random.uniform(-.06, .06), random.uniform(-.1, .1), random.uniform(-.05, .05)))
    co.location = mathutils.Vector((0.05, -2.3, 1.1)) + jitter
    q = (target - co.location).to_track_quat("-Z", "Y")
    co.rotation_euler = q.to_euler()
    co.rotation_euler.y += math.radians(random.uniform(-2, 2))  # slight hand-held roll
    sc.render.image_settings.file_format = "JPEG"
    sc.render.image_settings.quality = 88
    sc.render.filepath = os.path.join(out, f"IMG_20261118_{1000 + list(shots).index(name)}.jpg")
    bpy.ops.render.render(write_still=True)
    print("rendered", name)

with open(os.path.join(out, "README.txt"), "w") as f:
    f.write("Procedural fabric armchair photographed smartphone-style in a room (26 mm lens, hand-held).\n"
            "File names carry no view hints on purpose. Order: front, left, back, right, angled.\n"
            "Real dimensions: width 78 cm, height 82 cm, depth 80 cm.\n")
