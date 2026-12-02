"""Demo: an agent builds and renders a short toon-shaded scene in the AI-first Blender.

Start the AI-first Blender (its input stays locked), then:

    python3 ai_first/demo_anime.py /path/to/output [--pid PID] [--frames 72]

Every step below is one request on the command channel. Its label shows up in the 3D viewport,
in the log and in the undo history. Nothing here needs a person at the keyboard.
This is a small demonstration of the channel, not a production pipeline.
"""
import argparse
import os
import shutil
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from client import Blender  # noqa: E402

PRELUDE = r'''
import math
import random
import bpy
from mathutils import Vector


def col(text):
    """sRGB hex color to linear RGB."""
    def lin(c):
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    text = text.lstrip("#")
    return tuple(lin(int(text[i:i + 2], 16) / 255.0) for i in (0, 2, 4))


def material(name):
    mat = bpy.data.materials.new(name)
    if mat.node_tree is None:
        mat.use_nodes = True
    mat.node_tree.nodes.clear()
    return mat, mat.node_tree


def toon(name, base, shadow, split=0.35):
    """Two flat colors: lit and shadow. Diffuse light is turned into a hard step."""
    mat, tree = material(name)
    diffuse = tree.nodes.new("ShaderNodeBsdfDiffuse")
    diffuse.inputs["Color"].default_value = (1, 1, 1, 1)
    to_rgb = tree.nodes.new("ShaderNodeShaderToRGB")
    ramp = tree.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = 'CONSTANT'
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (*col(shadow), 1)
    ramp.color_ramp.elements[1].position = split
    ramp.color_ramp.elements[1].color = (*col(base), 1)
    emission = tree.nodes.new("ShaderNodeEmission")
    out = tree.nodes.new("ShaderNodeOutputMaterial")
    tree.links.new(diffuse.outputs[0], to_rgb.inputs[0])
    tree.links.new(to_rgb.outputs[0], ramp.inputs[0])
    tree.links.new(ramp.outputs[0], emission.inputs[0])
    tree.links.new(emission.outputs[0], out.inputs[0])
    return mat


def flat(name, color, strength=1.0):
    mat, tree = material(name)
    emission = tree.nodes.new("ShaderNodeEmission")
    emission.inputs["Color"].default_value = (*col(color), 1)
    emission.inputs["Strength"].default_value = strength
    out = tree.nodes.new("ShaderNodeOutputMaterial")
    tree.links.new(emission.outputs[0], out.inputs[0])
    return mat


def ink(ob, thickness=0.03):
    """Ink outline: a second, slightly larger hull that is only visible from the inside."""
    mat = bpy.data.materials.get("Ink")
    if mat is None:
        mat = flat("Ink", "#1c1626")
        mat.use_backface_culling = True
    ob.data.materials.append(mat)
    mod = ob.modifiers.new("Ink", 'SOLIDIFY')
    mod.thickness = thickness
    mod.offset = 1.0
    mod.use_flip_normals = True
    mod.use_rim = False
    mod.material_offset = len(ob.data.materials) - 1
    ob.visible_shadow = True


def finish(mat, smooth=True, name=None):
    """Give the object that an operator just added its material and name."""
    ob = bpy.context.active_object
    ob.data.materials.append(mat)
    if smooth:
        ob.data.shade_smooth()
    if name:
        ob.name = name
    return ob


M = {}
'''

STEPS = [
    ("Start a new file and clear it", r'''
bpy.ops.wm.read_homefile(use_factory_startup=True)
'''),
    ("Prepare tools and remove the default objects", PRELUDE + r'''
for ob in list(bpy.data.objects):
    bpy.data.objects.remove(ob)
scene = bpy.context.scene
scene.frame_start = 1
scene.frame_end = FRAMES
scene.render.fps = 24
bpy.context.preferences.edit.keyframe_new_interpolation_type = 'LINEAR'
'''),
    ("Mix the toon colors", r'''
M["grass"] = toon("Grass", "#8fd45a", "#4f9f45")
M["hill"] = toon("Hill", "#5fb86a", "#3b8a5c")
M["path"] = toon("Path", "#eadfca", "#b9a98f")
M["mountain"] = toon("Mountain", "#6f8fd6", "#4763ad")
M["snow"] = toon("Snow", "#ffffff", "#cfd9f5")
M["red"] = toon("Torii Red", "#e8463a", "#a3262a")
M["roof"] = toon("Torii Roof", "#3a3550", "#211d33")
M["bark"] = toon("Bark", "#8a5636", "#55301f")
M["blossom"] = toon("Blossom", "#ffbfd6", "#f284b1")
M["cloud"] = toon("Cloud", "#ffffff", "#f3d3e6", split=0.25)
M["petal"] = flat("Petal", "#ffd9e6")
M["sun"] = flat("Sun", "#fff6cf", 1.2)
'''),
    ("Paint the evening sky", r'''
mat, tree = material("Sky")
coords = tree.nodes.new("ShaderNodeTexCoord")
split = tree.nodes.new("ShaderNodeSeparateXYZ")
ramp = tree.nodes.new("ShaderNodeValToRGB")
ramp.color_ramp.elements[0].position = 0.18
ramp.color_ramp.elements[0].color = (*col("#ffe2a8"), 1)
ramp.color_ramp.elements[1].position = 0.95
ramp.color_ramp.elements[1].color = (*col("#5f8fe8"), 1)
middle = ramp.color_ramp.elements.new(0.42)
middle.color = (*col("#ff9fc0"), 1)
emission = tree.nodes.new("ShaderNodeEmission")
out = tree.nodes.new("ShaderNodeOutputMaterial")
tree.links.new(coords.outputs["Generated"], split.inputs[0])
tree.links.new(split.outputs["Y"], ramp.inputs[0])
tree.links.new(ramp.outputs[0], emission.inputs[0])
tree.links.new(emission.outputs[0], out.inputs[0])
bpy.ops.mesh.primitive_plane_add(size=1, location=(0, 90, 30), rotation=(math.radians(90), 0, 0))
sky = finish(mat, smooth=False, name="Sky")
sky.scale = (400, 110, 1)
sky.visible_shadow = False
bpy.context.scene.world.use_nodes = True
background = next(n for n in bpy.context.scene.world.node_tree.nodes if n.type == 'BACKGROUND')
background.inputs["Color"].default_value = (*col("#b9a6d9"), 1)
background.inputs["Strength"].default_value = 0.12
'''),
    ("Add the sun and the key light", r'''
bpy.ops.mesh.primitive_circle_add(vertices=96, radius=7, fill_type='NGON', location=(-11, 80, 13),
                                  rotation=(math.radians(90), 0, 0))
finish(M["sun"], smooth=False, name="Sun Disc").visible_shadow = False
bpy.ops.object.light_add(type='SUN', rotation=(math.radians(52), 0, math.radians(-38)))
light = bpy.context.active_object
light.name = "Key Light"
light.data.energy = 3.0
light.data.angle = math.radians(1.0)
'''),
    ("Lay out the meadow, the hills and the path", r'''
bpy.ops.mesh.primitive_plane_add(size=1, location=(0, 30, 0))
finish(M["grass"], smooth=False, name="Meadow").scale = (300, 160, 1)
random.seed(4)
for i, (x, y, sx, sz) in enumerate([(-22, 30, 20, 3.4), (18, 34, 24, 4.2), (-3, 40, 30, 3.0),
                                    (34, 27, 14, 2.6), (-38, 36, 18, 3.8)]):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, location=(x, y, -0.4))
    hill = finish(M["hill"], name="Hill %d" % (i + 1))
    hill.scale = (sx, 9, sz)
bpy.ops.mesh.primitive_plane_add(size=1, location=(0, -2, 0.02))
finish(M["path"], smooth=False, name="Path").scale = (1.5, 22, 1)
'''),
    ("Raise the mountain with its snow cap", r'''
import bmesh
bpy.ops.mesh.primitive_cone_add(vertices=64, radius1=22, radius2=2.6, depth=17, location=(4, 62, 8.5))
ink(finish(M["mountain"], name="Mountain"), 0.12)
bpy.ops.mesh.primitive_cone_add(vertices=64, radius1=8.6, radius2=2.65, depth=5.3,
                                end_fill_type='NOTHING', location=(4, 62, 14.42))
snow = finish(M["snow"], name="Snow Cap")
snow.scale = (1.01, 1.01, 1.0)
# A zigzag lower edge, so the snow line looks drawn.
bm = bmesh.new()
bm.from_mesh(snow.data)
low = min(v.co.z for v in bm.verts)
random.seed(7)
for i, v in enumerate(sorted((v for v in bm.verts if v.co.z < low + 0.01),
                             key=lambda v: math.atan2(v.co.y, v.co.x))):
    v.co.z += (1.6 if i % 2 else -0.6) * random.uniform(0.5, 1.0)
bm.to_mesh(snow.data)
bm.free()
'''),
    ("Build the torii gate", r'''
gate = []
for x in (-1.9, 1.9):
    bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=0.24, depth=4.6, location=(x, 3, 2.3))
    gate.append(finish(M["red"], name="Torii Post"))
for name, mat, size, z in (("Torii Beam", M["red"], (5.0, 0.34, 0.3), 3.55),
                           ("Torii Lintel", M["red"], (6.0, 0.46, 0.36), 4.55),
                           ("Torii Roof", M["roof"], (6.6, 0.6, 0.2), 4.83)):
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 3, z))
    part = finish(mat, smooth=False, name=name)
    part.scale = size
    gate.append(part)
for part in gate:
    ink(part, 0.035)
'''),
    ("Plant two cherry trees", r'''
random.seed(11)
def cherry_tree(x, y, size):
    bpy.ops.mesh.primitive_cone_add(vertices=16, radius1=0.42 * size, radius2=0.2 * size,
                                    depth=3.4 * size, location=(x, y, 1.7 * size))
    ink(finish(M["bark"], name="Trunk"), 0.03)
    for i in range(9):
        offset = Vector((random.uniform(-1.6, 1.6), random.uniform(-1.0, 1.0),
                         random.uniform(-0.5, 1.3))) * size
        bpy.ops.mesh.primitive_ico_sphere_add(
            subdivisions=3, radius=random.uniform(0.95, 1.5) * size,
            location=Vector((x, y, 4.1 * size)) + offset)
        ink(finish(M["blossom"], name="Blossom"), 0.035)
cherry_tree(4.6, 5.5, 1.0)
cherry_tree(-6.5, 11, 1.25)
'''),
    ("Let the clouds drift", r'''
random.seed(3)
for i, (x, y, z) in enumerate([(-30, 70, 24), (16, 74, 27), (38, 68, 20), (-6, 76, 31)]):
    for j in range(4):
        bpy.ops.mesh.primitive_uv_sphere_add(
            segments=32, ring_count=16,
            location=(x + j * 3.2 + random.uniform(-0.6, 0.6), y, z + random.uniform(-0.5, 0.7)))
        cloud = finish(M["cloud"], name="Cloud")
        cloud.scale = (random.uniform(2.6, 4.2), 1.5, random.uniform(1.2, 1.9))
        cloud.visible_shadow = False
        cloud.keyframe_insert("location", frame=1)
        cloud.location.x += 2.0 + i * 0.4
        cloud.keyframe_insert("location", frame=FRAMES)
'''),
    ("Scatter the falling petals", r'''
random.seed(21)
mesh = bpy.data.meshes.new("Petal")
mesh.from_pydata([(-0.05, -0.08, 0), (0.05, -0.08, 0), (0.07, 0.03, 0), (0, 0.09, 0), (-0.07, 0.03, 0)],
                 [], [(0, 1, 2, 3, 4)])
mesh.materials.append(M["petal"])
for i in range(140):
    petal = bpy.data.objects.new("Petal", mesh)
    bpy.context.collection.objects.link(petal)
    petal.visible_shadow = False
    start = Vector((random.uniform(-7, 9), random.uniform(-7, 9), random.uniform(0.8, 6.5)))
    spin = Vector((random.uniform(0, 6.3), random.uniform(0, 6.3), random.uniform(0, 6.3)))
    petal.location = start
    petal.rotation_euler = spin
    petal.keyframe_insert("location", frame=1)
    petal.keyframe_insert("rotation_euler", frame=1)
    seconds = FRAMES / 24.0
    petal.location = start + Vector((-0.9, -0.3, -random.uniform(0.5, 0.9))) * seconds
    petal.rotation_euler = spin + Vector((random.uniform(-3, 3), random.uniform(-3, 3),
                                          random.uniform(-3, 3))) * seconds
    petal.keyframe_insert("location", frame=FRAMES)
    petal.keyframe_insert("rotation_euler", frame=FRAMES)
'''),
    ("Set up the camera with a slow move forward", r'''
target = bpy.data.objects.new("Camera Target", None)
bpy.context.collection.objects.link(target)
target.location = (0.8, 40, 7.2)
bpy.ops.object.camera_add(location=(0.5, -13, 1.5))
camera = bpy.context.active_object
camera.data.lens = 30
track = camera.constraints.new('TRACK_TO')
track.target = target
track.track_axis = 'TRACK_NEGATIVE_Z'
track.up_axis = 'UP_Y'
camera.keyframe_insert("location", frame=1)
camera.location = (0.2, -10.6, 1.75)
camera.keyframe_insert("location", frame=FRAMES)
bpy.context.scene.camera = camera
'''),
    ("Choose the render settings", r'''
scene = bpy.context.scene
engines = [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items]
scene.render.engine = 'BLENDER_EEVEE' if 'BLENDER_EEVEE' in engines else 'BLENDER_EEVEE_NEXT'
scene.render.resolution_x = 1280
scene.render.resolution_y = 720
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = 'PNG'
scene.view_settings.view_transform = 'Standard'
scene.view_settings.look = 'None'
scene.eevee.taa_render_samples = 32
result = scene.render.engine
'''),
    ("Show the camera view in the viewport", r'''
area = bpy.context.area
space = area.spaces.active
space.shading.type = 'RENDERED'
space.region_3d.view_perspective = 'CAMERA'
space.overlay.show_floor = False
space.overlay.show_axis_x = False
space.overlay.show_axis_y = False
bpy.ops.object.select_all(action='DESELECT')
bpy.context.scene.frame_set(1)
'''),
]

RENDER_FRAME = r'''
scene = bpy.context.scene
scene.frame_set({frame})
scene.render.filepath = {path!r}
bpy.ops.render.render(write_still=True)
'''

# Only works in a Blender that was built with FFmpeg.
ENCODE = r'''
import os
scene = bpy.data.scenes.new("Edit")
scene.render.resolution_x = 1280
scene.render.resolution_y = 720
scene.render.resolution_percentage = 100
scene.render.fps = 24
scene.frame_start = 1
scene.frame_end = FRAMES
scene.view_settings.view_transform = 'Standard'
editor = scene.sequence_editor_create()
names = sorted(n for n in os.listdir({frames!r}) if n.endswith(".png"))
strip = editor.strips.new_image("Frames", os.path.join({frames!r}, names[0]), 1, 1)
for name in names[1:]:
    strip.elements.append(name)
image = scene.render.image_settings
if hasattr(image, "media_type"):
    image.media_type = 'VIDEO'
image.file_format = 'FFMPEG'
scene.render.ffmpeg.format = 'MPEG4'
scene.render.ffmpeg.codec = 'H264'
scene.render.ffmpeg.constant_rate_factor = 'HIGH'
scene.render.filepath = {video!r}
bpy.ops.render.render(animation=True, scene=scene.name)
result = os.path.exists({video!r})
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("output")
    parser.add_argument("--pid", type=int)
    parser.add_argument("--frames", type=int, default=72)
    parser.add_argument("--pause", type=float, default=0.0,
                        help="seconds between the steps, to watch them")
    args = parser.parse_args()

    output = os.path.abspath(args.output)
    frames = os.path.join(output, "frames")
    os.makedirs(frames, exist_ok=True)
    blender = Blender(pid=args.pid)
    state = blender.ping()["result"]
    print("Blender", state["blender"], "locked:", state["locked"], flush=True)

    for label, code in STEPS:
        code = code.replace("FRAMES", str(args.frames))
        result = blender.run(code, label=label)
        print("done:", label, "" if result is None else result, flush=True)
        time.sleep(args.pause)

    blender.run("bpy.ops.screen.screenshot(filepath=%r)" % os.path.join(output, "window.png"),
                label="Take a screenshot of the window", undo=False)

    for frame in range(1, args.frames + 1):
        path = os.path.join(frames, "%04d.png" % frame)
        blender.run(RENDER_FRAME.format(frame=frame, path=path),
                    label="Render frame %d of %d" % (frame, args.frames), undo=False)
    print("done: rendered", args.frames, "frames", flush=True)

    blender.run("bpy.ops.wm.save_as_mainfile(filepath=%r)" % os.path.join(output, "demo.blend"),
                label="Save the file", undo=False)

    video = os.path.join(output, "demo.mp4")
    has_ffmpeg = blender.run("result = bpy.app.build_options.codec_ffmpeg", undo=False,
                             label="Check for video support")
    if has_ffmpeg:
        code = ENCODE.replace("FRAMES", str(args.frames)).format(frames=frames, video=video)
        blender.run(code, label="Cut the frames into a video", undo=False)
        print("done: video written by Blender", flush=True)
    elif shutil.which("ffmpeg"):
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", "24", "-i",
                        os.path.join(frames, "%04d.png"), "-pix_fmt", "yuv420p", video],
                       check=True)
        print("done: video written by the ffmpeg program (this Blender has no video support)",
              flush=True)

    blender.run("bpy.context.scene.frame_set(1)\nbpy.ops.screen.animation_play()",
                label="Play the animation in the viewport", undo=False)
    text = blender.run("result = bpy.data.texts['AI First Log'].as_string()", undo=False,
                       label="Read the action log")
    with open(os.path.join(output, "actions.txt"), "w", encoding="utf-8") as fh:
        fh.write(text)
    blender.run("bpy.ops.screen.screenshot(filepath=%r)" % os.path.join(output, "window_end.png"),
                label="Take a screenshot of the window", undo=False)
    print("output in", output)


if __name__ == "__main__":
    main()
