"""Blender script: build a procedural oak nightstand and render studio 'product photos'.

    blender -b --factory-startup --python scripts/make_example.py -- examples/oak_nightstand

Produces front/left/back/right/top/three-quarter/detail JPGs on a white studio
background - an example project that needs no copyrighted photos.
Real size of the modelled object: 50 cm wide x 60 cm high x 40 cm deep.
"""
import math
import os
import sys

import bpy
import mathutils

out = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else "examples/oak_nightstand"
os.makedirs(out, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene


def mat_wood():
    m = bpy.data.materials.new("oak")
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1, 1, 14)
    wave = nt.nodes.new("ShaderNodeTexWave")
    wave.wave_type = "RINGS"
    wave.inputs["Scale"].default_value = 3.0
    wave.inputs["Distortion"].default_value = 6.0
    wave.inputs["Detail"].default_value = 3.0
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 40
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.10, 0.045, 0.015, 1)
    ramp.color_ramp.elements[1].color = (0.36, 0.19, 0.075, 1)
    mix = nt.nodes.new("ShaderNodeMath")
    mix.operation = "MULTIPLY_ADD"
    mix.inputs[1].default_value = 0.85
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], wave.inputs["Vector"])
    nt.links.new(wave.outputs["Fac"], mix.inputs[0])
    nt.links.new(noise.outputs["Fac"], mix.inputs[2])
    nt.links.new(mix.outputs[0], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.5
    return m


def mat_metal():
    m = bpy.data.materials.new("brass")
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (0.75, 0.6, 0.3, 1)
    b.inputs["Metallic"].default_value = 1.0
    b.inputs["Roughness"].default_value = 0.25
    return m


def mat_dark():
    m = bpy.data.materials.new("gap")
    m.use_nodes = True
    m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.05, 0.03, 0.02, 1)
    return m


WOOD, METAL, DARK = mat_wood(), mat_metal(), mat_dark()


def box(name, size, loc, mat, bevel=0.003):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.object
    o.name = name
    o.scale = size
    bpy.ops.object.transform_apply(scale=True)
    if bevel:
        mod = o.modifiers.new("b", "BEVEL")
        mod.width = bevel
        mod.segments = 3
    o.data.materials.append(mat)
    bpy.ops.object.shade_smooth()
    return o


def cyl(name, r, h, loc, mat, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_cylinder_add(radius=r, depth=h, location=loc, rotation=rot, vertices=32)
    o = bpy.context.object
    o.name = name
    o.data.materials.append(mat)
    bpy.ops.object.shade_smooth()
    return o


# dimensions in metres: W 0.50 (X), D 0.40 (Y), H 0.60 (Z)
W, D, H = 0.50, 0.40, 0.60
leg_h = 0.14
body_h = H - leg_h - 0.025
box("top", (W, D, 0.025), (0, 0, H - 0.0125), WOOD, 0.004)
box("body", (W - 0.02, D - 0.02, body_h), (0, 0, leg_h + body_h / 2), WOOD)
# drawers on the front (-Y faces the front camera)
dh = (body_h - 0.03) / 2
for i in range(2):
    z = leg_h + 0.01 + dh / 2 + i * (dh + 0.01)
    box(f"drawer{i}", (W - 0.05, 0.02, dh - 0.008), (0, -(D - 0.02) / 2 - 0.006, z), WOOD, 0.004)
    box(f"gap{i}", (W - 0.04, 0.012, dh), (0, -(D - 0.02) / 2 + 0.002, z), DARK, 0)
    cyl(f"handle{i}", 0.006, 0.12, (0, -(D - 0.02) / 2 - 0.03, z), METAL, rot=(0, math.radians(90), 0))
    for sx in (-0.05, 0.05):
        cyl(f"post{i}{sx}", 0.004, 0.025, (sx, -(D - 0.02) / 2 - 0.02, z), METAL, rot=(math.radians(90), 0, 0))
# tapered legs
for sx in (-1, 1):
    for sy in (-1, 1):
        bpy.ops.mesh.primitive_cone_add(radius1=0.014, radius2=0.022, depth=leg_h, vertices=24,
                                        location=(sx * (W / 2 - 0.04), sy * (D / 2 - 0.04), leg_h / 2))
        leg = bpy.context.object
        leg.data.materials.append(WOOD)
        bpy.ops.object.shade_smooth()
# back panel groove detail
box("backpanel", (W - 0.06, 0.006, body_h - 0.04), (0, (D - 0.02) / 2 + 0.002, leg_h + body_h / 2), WOOD, 0.002)

# ---------------------------------------------------------------- studio
sc.render.engine = "CYCLES"
sc.cycles.samples = 96
try:
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "OPTIX"
    prefs.get_devices()
    for d in prefs.devices:
        d.use = True
    sc.cycles.device = "GPU"
except Exception:
    pass
sc.render.resolution_x = 1200
sc.render.resolution_y = 1200
sc.view_settings.view_transform = "Standard"
world = bpy.data.worlds.new("w")
sc.world = world
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (1, 1, 1, 1)
world.node_tree.nodes["Background"].inputs[1].default_value = 0.45
# floor shadow catcher
bpy.ops.mesh.primitive_plane_add(size=6, location=(0, 0, 0))
floor = bpy.context.object
floor.is_shadow_catcher = True
sc.render.film_transparent = True  # composited onto white afterwards
for e, a, en in ((50, 30, 3.0), (60, -120, 1.5)):
    l = bpy.data.lights.new("l", "AREA")
    l.energy = en * 60
    l.size = 2.5
    lo = bpy.data.objects.new("l", l)
    sc.collection.objects.link(lo)
    r = 3
    lo.location = (r * math.cos(math.radians(e)) * math.sin(math.radians(a)),
                   -r * math.cos(math.radians(e)) * math.cos(math.radians(a)), r * math.sin(math.radians(e)))
    lo.rotation_euler = (mathutils.Vector((0, 0, 0.3)) - lo.location).to_track_quat("-Z", "Y").to_euler()

cam = bpy.data.cameras.new("cam")
cam.lens = 70
co = bpy.data.objects.new("cam", cam)
sc.collection.objects.link(co)
sc.camera = co
target = mathutils.Vector((0, 0, H / 2))

# azimuth 0 = front (camera at -Y). Left view = camera on the object's left side.
# Hunyuan3D-2mv convention: "left" = camera at the furniture's own left side (its front appears on the image left)
shots = {"front": (0, 4), "left": (90, 4), "back": (180, 4), "right": (-90, 4), "top": (0, 88),
         "three_quarter": (-35, 18), "detail_handle": None}
for name, spec in shots.items():
    if spec is None:
        co.location = (0.12, -0.75, 0.38)
        cam.lens = 90
        co.rotation_euler = (mathutils.Vector((0, -0.2, 0.37)) - co.location).to_track_quat("-Z", "Y").to_euler()
    else:
        az, el = spec
        cam.lens = 70
        dist = 2.2
        co.location = target + mathutils.Vector((dist * math.cos(math.radians(el)) * math.sin(math.radians(az)),
                                                 -dist * math.cos(math.radians(el)) * math.cos(math.radians(az)),
                                                 dist * math.sin(math.radians(el))))
        co.rotation_euler = (target - co.location).to_track_quat("-Z", "Y").to_euler()
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGBA"
    sc.render.filepath = os.path.join(out, "_raw", f"{name}.png")
    bpy.ops.render.render(write_still=True)
    print("rendered", name)

# composite RGBA renders onto a light studio grey with Blender's own image API
for name in shots:
    img = bpy.data.images.load(os.path.join(out, "_raw", f"{name}.png"))
    px = list(img.pixels)
    bg = 0.96
    for i in range(0, len(px), 4):
        a = px[i + 3]
        px[i] = px[i] * a + bg * (1 - a)
        px[i + 1] = px[i + 1] * a + bg * (1 - a)
        px[i + 2] = px[i + 2] * a + bg * (1 - a)
        px[i + 3] = 1.0
    img.pixels[:] = px
    img.file_format = "JPEG"
    img.filepath_raw = os.path.join(out, f"{name}.jpg")
    sc.render.image_settings.file_format = "JPEG"
    sc.render.image_settings.quality = 92
    sc.render.image_settings.color_mode = "RGB"
    img.save_render(os.path.join(out, f"{name}.jpg"), scene=sc)
    os.remove(os.path.join(out, "_raw", f"{name}.png"))
os.rmdir(os.path.join(out, "_raw"))

with open(os.path.join(out, "README.txt"), "w") as f:
    f.write("Procedurally modelled oak nightstand rendered as studio product photos.\n"
            "Real dimensions: width 50 cm, height 60 cm, depth 40 cm.\n"
            "Use 'Calibrate' with width = 50 cm to check the dimension pipeline.\n")
