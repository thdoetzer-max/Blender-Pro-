"""Tests for the third set of findings of the quality gate (qc.py), and for findings it gave
wrongly.

    python3 tests/test_qc_fixes.py /path/to/blender       # or a Python with the bpy module

Starts one headless AI-first Blender and drives it through client.py, as test_qc.py does. Three
clean scenes give no finding: the toon and studio scenes of test_qc.py, and a landscape with
hills, a gate of parts, a snowman, a table, a house, clouds and copies of a rock. Then each
defect is planted, has to be found under its own code with nothing else, and goes again. Next
to most defects stands a scene that looks alike but is fine. Frames are rendered with
Workbench, small and few, to be quick.
"""
import contextlib
import io
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import blender_path, check, finish, start, stop  # noqa: E402
import client  # noqa: E402

NEW_FILE = "bpy.ops.wm.read_homefile(use_factory_startup=True)"

# The two clean scenes of test_qc.py, copied so that the tests stay independent.
SCENE_TOON = '''
clear(8)
add("plane", toon("Ground", "#8fd45a", "#4f9f45"), "Ground", scale=(60, 60, 1), size=1)
add("plane", gradient("Sky", [(0.2, "#ffe2a8"), (0.9, "#5f8fe8")]), "Sky", loc=(0, 40, 10),
    rot=(90, 0, 0), scale=(160, 60, 1), shadow=False, size=1)
add("cube", toon("Red", "#e8463a", "#a3262a"), "Box", loc=(0, 0, 1), ink_width=0.04)
ball = add("sphere", toon("Blue", "#6f8fd6", "#4763ad"), "Ball", loc=(2.5, 0, 1), ink_width=0.04)
key(ball, 1, "location")
key(ball, 8, location=(2.5, 0, 3))
light('SUN', "Key Light", 3.0, rot=(52, 0, -38))
world("#b9a6d9", 0.12)
cam = camera((0, -9, 2), (0.8, 0, 1.2))
render_setup(320, 180, samples=8)
'''

SCENE_STUDIO = '''
clear(8)
def lit(name, color, roughness=0.5, metallic=0.0):
    mat, tree = material(name)
    bsdf = tree.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (*col(color), 1)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    tree.links.new(bsdf.outputs[0], tree.nodes.new("ShaderNodeOutputMaterial").inputs[0])
    return mat
add("plane", lit("Floor", "#8a8f98", 0.8), "Floor", scale=(40, 40, 1), size=1)
add("plane", lit("Backdrop", "#6d7480", 0.9), "Backdrop", loc=(0, 6, 5), rot=(90, 0, 0),
    scale=(40, 20, 1), size=1)
add("cylinder", lit("Clay", "#c8683c", 0.6), "Vase", loc=(0, 0, 1), vertices=48, radius=0.7, depth=2)
orb = add("sphere", lit("Brass", "#d9a441", 0.25, 1.0), "Orb", loc=(2, -0.5, 0.8), scale=(0.8, 0.8, 0.8))
key(orb, 1, "location")
key(orb, 8, location=(2, -0.5, 2.0))
light('AREA', "Soft Box", 1500, loc=(-3, -4, 6), rot=(40, 0, -35), size=5)
light('POINT', "Rim", 300, loc=(4, 3, 4))
world("#30343c", 1.0)
cam = camera((0, -8, 2.5), (0.5, 0, 1.0), lens=50)
render_setup(320, 180, samples=8, flat_colors=False)
'''

# Things that touch, stand in each other or fly on purpose, big shapes cut by the edge of the
# picture, copies of one rock at other places, and a camera that moves in.
SCENE_LAND = '''
clear(24)
red, roof = toon("Torii Red", "#e8463a", "#a3262a"), toon("Roof", "#3a3550", "#211d33")
snow, wood = toon("Snow", "#ffffff", "#cfd9f5"), toon("Wood", "#a0703c", "#6b4a26")
add("plane", gradient("Sky", [(0.2, "#ffe2a8"), (0.9, "#5f8fe8")]), "Sky", loc=(0, 90, 30),
    rot=(90, 0, 0), scale=(400, 110, 1), size=1, shadow=False)
add("circle", flat("Sun", "#fff6cf"), "Sun Disc", loc=(-11, 80, 13), rot=(90, 0, 0), radius=7,
    fill_type='NGON')
add("plane", toon("Grass", "#8fd45a", "#4f9f45"), "Meadow", loc=(0, 30, 0), scale=(300, 160, 1),
    size=1)
for i, (x, y, sx, sz) in enumerate([(-22, 30, 20, 3.4), (18, 34, 24, 4.2), (-3, 40, 30, 3.0),
                                    (34, 27, 14, 2.6), (-38, 36, 18, 3.8)]):
    add("sphere", toon("Hill", "#5fb86a", "#3b8a5c"), "Hill %d" % (i + 1), loc=(x, y, -0.4),
        scale=(sx, 9, sz))
add("cone", toon("Mountain", "#6f8fd6", "#4763ad"), "Mountain", loc=(4, 62, 8.5), radius1=22,
    radius2=2.6, depth=17, ink_width=0.12)
add("cone", snow, "Snow Cap", loc=(4, 62, 14.4), radius1=8.6, radius2=2.65, depth=5.3)
for side, x in (("L", -1.9), ("R", 1.9)):
    add("cylinder", red, "Torii Post " + side, loc=(x, 3, 2.3), radius=0.24, depth=4.6,
        ink_width=0.035)
for name, mat, size, z in (("Torii Beam", red, (5.0, 0.34, 0.3), 3.55),
                           ("Torii Lintel", red, (6.0, 0.46, 0.36), 4.55),
                           ("Torii Roof", roof, (6.6, 0.6, 0.2), 4.83)):
    add("cube", mat, name, loc=(0, 3, z), scale=size, size=1, ink_width=0.035)
add("cone", wood, "Trunk", loc=(4.6, 5.5, 1.7), radius1=0.42, radius2=0.2, depth=3.4)
for x, y, z, r in ((3.6, 5.2, 3.9, 1.1), (5.5, 5.9, 4.3, 1.3), (4.4, 5.0, 5.2, 1.0)):
    add("ico", toon("Blossom", "#ffbfd6", "#f284b1"), None, loc=(x, y, z), radius=r).name = \\
        "Blossom"
for x, y, z in ((-30, 70, 24), (16, 74, 27), (19, 74, 27.5), (-12, 40, 9)):
    add("sphere", toon("Cloud", "#ffffff", "#f3d3e6"), None, loc=(x, y, z),
        scale=(3.4, 1.5, 1.5)).name = "Cloud"
rock = add("ico", toon("Stone", "#9a9a9a", "#6a6a6a"), "Rock", loc=(-7, 6, 0.2), radius=0.35,
           scale=(1, 0.8, 0.6))
for x, y in ((6, 9), (-2, 14), (9, 18), (-11, 22)):
    copy = rock.copy()
    copy.location = (x, y, 0.2)
    bpy.context.collection.objects.link(copy)
add("sphere", snow, "Snow Base", loc=(-4, 4, 0.9), radius=0.9)
add("sphere", snow, "Snow Body", loc=(-4, 4, 2.1), radius=0.65)
add("sphere", snow, "Snow Head", loc=(-4, 4, 3.0), radius=0.42)
add("cone", red, "Snow Nose", loc=(-4, 3.55, 3.0), rot=(90, 0, 0), radius1=0.08, depth=0.3)
for side, x in (("L", -4.15), ("R", -3.85)):
    add("sphere", roof, "Snow Eye " + side, loc=(x, 3.63, 3.12), radius=0.05)
add("cylinder", roof, "Snow Hat", loc=(-4, 4, 3.5), radius=0.32, depth=0.45)
add("cube", wood, "Table", loc=(3, -1, 0.78), scale=(1.2, 0.7, 0.04), size=1)
for i, (x, y) in enumerate(((2.5, -1.28), (3.5, -1.28), (2.5, -0.72), (3.5, -0.72))):
    add("cylinder", wood, "Table Leg %d" % i, loc=(x, y, 0.38), radius=0.04, depth=0.76)
add("cylinder", red, "Cup", loc=(3.2, -1, 0.86), radius=0.06, depth=0.12)
add("cube", toon("Wall", "#f0e0c0", "#c0a080"), "House", loc=(-9, 8, 1.25), scale=(3, 3, 2.5),
    size=1)
add("cone", roof, "House Roof", loc=(-9, 8, 3.2), vertices=4, radius1=2.6, depth=1.4,
    rot=(0, 0, 45))
add("cube", toon("Glass", "#9fd0ff", "#6090c0"), "Window", loc=(-9.6, 6.475, 1.5),
    scale=(0.7, 0.05, 0.6), size=1)
add("cube", wood, "Door", loc=(-8.4, 6.475, 0.9), scale=(0.6, 0.05, 1.8), size=1)
light('SUN', "Key Light", 3.0, rot=(52, 0, -38))
world("#b9a6d9", 0.12)
cam = camera((0.5, -13, 1.5), (0.8, 40, 7.2), lens=30)
key(cam, 1, "location")
key(cam, 24, location=(0.2, -10.6, 1.75))
render_setup(320, 180, samples=8)
'''

# Running one step twice: Blender names the second cube Crate.001 and the light Point.001.
STEP_TWICE = '''
for _time in range(2):
    bpy.ops.mesh.primitive_cube_add(size=1, location=(-2, -2, 0.5))
    crate = bpy.context.active_object
    crate.name = "Crate"
    crate.data.materials.append(bpy.data.materials["Red"])
    bpy.ops.object.light_add(type='POINT', location=(3, -3, 4))
'''

LOST_IMAGE = '''
image = bpy.data.images.new("Lost Picture", 8, 8)
image.source = 'FILE'
image.filepath = {path!r}
mat, tree = material("Lost")
texture = tree.nodes.new("ShaderNodeTexImage")
texture.image = image
emission = tree.nodes.new("ShaderNodeEmission")
tree.links.new(texture.outputs[0], emission.inputs[0])
tree.links.new(emission.outputs[0], tree.nodes.new("ShaderNodeOutputMaterial").inputs[0])
add("cube", mat, "Sign", loc=(-2, -2, 0.5), size=1)
'''

# A library .blend with a crate whose image lies next to it, by a path relative to the library
# ("//maps/wood.png"). The crate is linked into the scene, the library is not where the agent
# works.
LIBRARY_IMAGE = '''
folder = os.path.join({work!r}, "assets")
os.makedirs(os.path.join(folder, "maps"), exist_ok=True)
picture = bpy.data.images.new("wood.png", 8, 8)
picture.filepath_raw = os.path.join(folder, "maps", "wood.png")
picture.file_format = 'PNG'
picture.save()
picture.filepath = "//maps/wood.png"
mat, tree = material("Crate Wood")
texture = tree.nodes.new("ShaderNodeTexImage")
texture.image = picture
emission = tree.nodes.new("ShaderNodeEmission")
tree.links.new(texture.outputs[0], emission.inputs[0])
tree.links.new(emission.outputs[0], tree.nodes.new("ShaderNodeOutputMaterial").inputs[0])
prop = add("cube", mat, "Wood Crate", loc=(0, -30, 1))
bpy.data.libraries.write(os.path.join(folder, "crate.blend"), {{prop}}, path_remap='NONE')
delete(prop)
bpy.data.materials.remove(mat)
bpy.data.images.remove(picture)
with bpy.data.libraries.load(os.path.join(folder, "crate.blend"), link=True) as (source, target):
    target.objects = ["Wood Crate"]
bpy.context.scene.collection.objects.link(target.objects[0])
result = [image.filepath for image in bpy.data.images if image.library]
'''

# The ball stands still. A second camera from the side, the scene cuts to it at frame 5.
CUTS = '''
render_setup(96, 54, engine='WORKBENCH')
bpy.context.scene.frame_end = 8
ball = bpy.data.objects['Ball']
ball.animation_data_clear()
ball.location = (2.5, 0, 1)
front = bpy.data.objects['Camera']
side = camera((9, -3, 2), (0, 0, 1), name="Side")
cut(1, front)
cut(5, side)
'''


def cli(*argv):
    """Run a client.py command like an agent. Returns (exit code, what it printed)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = client.main(list(argv))
    return code, out.getvalue() + err.getvalue()


def run(code):
    exit_code, text = cli("run", "--quiet", "-c", code)
    if exit_code:
        raise RuntimeError(text)
    return text


def gate(*argv):
    """Run the quality gate. Returns (exit code, sorted "E code" / "W code", the full text)."""
    code, text = cli("check", *argv)
    return code, sorted(line.split(":")[0] for line in text.splitlines()), text


def expect(name, result, code, findings, *words):
    """The gate gave exactly these findings, and its text has these words (names, frames)."""
    exit_code, got, text = result
    check(name, (exit_code, got) == (code, sorted(findings)) and all(w in text for w in words),
          "exit %d, %s" % (exit_code, text.strip().replace("\n", " | ") or "nothing"))


def test_clean():
    """Scenes made with care give nothing. The toon scene stays for the tests after this."""
    for name, scene in (("studio", SCENE_STUDIO), ("landscape", SCENE_LAND), ("toon", SCENE_TOON)):
        run(NEW_FILE)
        run(scene)
        expect("clean %s scene: no finding before rendering" % name, gate(), 0, [])


def test_size():
    run("render = bpy.context.scene.render\nrender.resolution_x = 321")
    expect("an odd width: the H.264 video fails, after all frames are rendered", gate(), 1,
           ["E odd-size"], "321x180")
    run("render.resolution_x, render.resolution_y, render.resolution_percentage = 335, 200, 50")
    expect("odd after the percentage, cut down as Blender does it: 167", gate(), 1,
           ["E odd-size"], "167x100")
    run("render.resolution_x, render.resolution_y = 640, 360")
    expect("even after the percentage is no finding", gate(), 0, [])
    run("render.resolution_x, render.resolution_y, render.resolution_percentage = 320, 180, 100")


def test_duplicates():
    run(STEP_TWICE)
    expect("a step that ran twice: a copy on top of each object and light", gate(), 0,
           ["W duplicate"], "Crate.001 = Crate", "Point.001 = Point")
    run("delete('Crate*')\ndelete('Point*')")
    run("box = bpy.data.objects['Box']\npaint = bpy.data.materials['Red'].copy()\n"
        "box.material_slots[0].material = paint")
    expect("a material made twice with the same nodes", gate(), 0, ["W duplicate"],
           "material Red.001 = Red")
    run("paint.node_tree.nodes['Color Ramp'].color_ramp.elements[1].color = (0.1, 0.2, 0.9, 1)")
    expect("a copy of a material in another color is no finding", gate(), 0, [])
    run("box.material_slots[0].material = bpy.data.materials['Red']\n"
        "bpy.data.materials.remove(paint)")


def test_resting():
    run("crate = add('cube', bpy.data.materials['Red'], 'Crate', loc=(-2, -2, 1), size=1)")
    expect("a crate half a meter above the ground", gate(), 0, ["W floating"],
           "Crate (0.5 over Ground)")
    run("crate.location.z = 0.5")
    expect("the crate on the ground is no finding", gate(), 0, [])
    run("crate.location.z = 0")
    expect("the crate half in the ground", gate(), 0, ["W sunk"], "Crate (0.5 deep in Ground)")
    run("crate.location = (0, 0, 2.5)")
    expect("the crate on the box is no finding", gate(), 0, [])
    run("delete('Crate')\nbuoy = add('sphere', bpy.data.materials['Red'], 'Buoy', loc=(-2, -2, 0))")
    expect("a sphere at z = 0 on a ground at z = 0, half sunk", gate(), 0, ["W sunk"], "Buoy")
    run("buoy.location.z = -0.3")
    expect("its middle under the ground: buried on purpose, as a hill", gate(), 0, [])
    run("buoy.location = (-3, 30, 8)\nbuoy.scale = (3, 1.5, 1.5)")
    expect("a cloud high above the ground flies on purpose", gate(), 0, [])
    run("delete('Buoy')\ntext('Hello', bpy.data.materials['Red'], 'Title', loc=(-1, -2, 1.2))")
    expect("so does a title", gate(), 0, [])
    run("delete('Title')\nfor i, (x, z) in enumerate(((-2, 1.2), (-1, 2.2), (0, 1.7), (1, 2.6))):\n"
        "    add('sphere', bpy.data.materials['Red'], 'Bubble %d' % i, loc=(x, -2.5, z),\n"
        "        scale=(0.4, 0.4, 0.4))")
    expect("most things up in the air: an arrangement, no hint", gate(), 0, [])
    run("delete('Bubble*')")


def test_view():
    run("box = bpy.data.objects['Box']\nbox.location.x = -5")
    expect("the box half out of the picture", gate(), 0, ["W cut-off"], "Box")
    # Motion blur: the ball is fast too (fast-motion), this is about where it goes.
    run("box.location.x = 0\nball = bpy.data.objects['Ball']\n"
        "key(ball, 8, location=(2.5, 0, 9))\nfilm(motion_blur=True)")
    expect("the ball flies out of the picture", gate(), 0, ["W leaves-view"], "Ball (out at 8)")
    run("film(motion_blur=False)\nball.animation_data_clear()\nball.location = (2.5, 0, 1)\n"
        "target = bpy.data.objects['Camera Target']\nkey(target, 1, 'location')\n"
        "key(target, 8, location=(30, 0, 1.2))")
    expect("a camera that turns away from what stands still is no finding", gate(), 0, [])
    run("target.animation_data_clear()\ntarget.location = (0.8, 0, 1.2)\n"
        "ball.location = (2.5, 0, 1)\nkey(ball, 1, 'location')\nkey(ball, 8, location=(2.5, 0, 3))")
    run("add('cube', bpy.data.materials['Red'], 'Room', loc=(0, 0, 15), size=30)")
    expect("the camera in a room that holds the scene is no finding", gate(), 0, [])
    run("delete('Room')")


def test_files(work):
    run(LOST_IMAGE.format(path=os.path.join(work, "gone.png")))
    expect("a texture whose file is gone", gate(), 1, ["E missing-image"], "Lost Picture")
    run("delete('Sign')")
    expect("only a material that no object has uses it: it does not render", gate(), 0, [])
    run("bpy.data.materials.remove(bpy.data.materials['Lost'])\n"
        "bpy.data.images.remove(bpy.data.images['Lost Picture'])")

    paths = run(LIBRARY_IMAGE.format(work=work))
    check("a linked image has a path relative to its library", paths == '["//maps/wood.png"]\n',
          paths.strip())
    expect("an image of a linked library, found next to the library", gate(), 0, [])
    os.remove(os.path.join(work, "assets", "maps", "wood.png"))
    expect("the same image gone from there", gate(), 1, ["E missing-image"], "wood.png")
    run("bpy.data.libraries.remove(bpy.data.libraries['crate.blend'])")
    expect("the toon scene is clean again after the planted defects", gate(), 0, [])


def test_frames(work):
    """Small Workbench frames, rendered fast."""
    run("render_setup(96, 54, engine='WORKBENCH')\nbpy.context.scene.frame_end = 6")
    cli("render", "wb")
    cli("video", "wb", "wb.mp4")
    expect("six frames and their video", gate("wb", "--video", "wb.mp4"), 0, [])
    run("bpy.context.scene.frame_end = 3")
    expect("frames 4-6 of a longer render are left in the folder", gate("wb"), 0,
           ["W extra-frames"], "1-3: 4-6")
    expect("and the video made of them has three frames too many",
           gate("wb", "--video", "wb.mp4"), 1, ["W extra-frames", "E video-frames"])
    os.remove(os.path.join(work, "wb", "0002.png"))
    expect("a gap in the range is still missing frames", gate("wb"), 1,
           ["E missing-frames", "W extra-frames"], "row: 2")
    cli("render", "wb", "--missing")
    run("bpy.context.scene.frame_end = 8")
    expect("six frames of eight: missing frames, none extra", gate("wb"), 1, ["E missing-frames"],
           "6 frames")
    expect("with the count of the agent all frames count", gate("wb", "--frames", "6"), 0, [])

    run("render = bpy.context.scene.render\n"
        "render.resolution_x, render.resolution_y, render.resolution_percentage = 322, 182, 63")
    cli("render", "cut", "--end", "2")
    expect("63 % of 322x182 is 202x114, Blender cuts down: not the wrong size",
           gate("cut", "--frames", "2"), 0, [])


def test_cuts():
    run(CUTS)
    expect("still objects seen by two cameras, one after the other: not without animation",
           gate(), 0, [])
    cli("render", "cuts")
    expect("and the picture jumps where the scene cuts to the other camera, on purpose",
           gate("cuts"), 0, [])


def main():
    blender = blender_path()
    with tempfile.TemporaryDirectory() as directory:
        os.chmod(directory, 0o700)
        os.environ.update(BLENDER_AI_FIRST_DIR=directory, BLENDER_AI_FIRST_PORT="0")
        process, _session = start(blender, directory)
        work = os.path.join(directory, "work")
        os.makedirs(work)
        os.chdir(work)
        try:
            test_clean()
            test_size()
            test_duplicates()
            test_resting()
            test_view()
            test_files(work)
            test_frames(work)
            test_cuts()
        finally:
            os.chdir(HERE)
            stop(process)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
