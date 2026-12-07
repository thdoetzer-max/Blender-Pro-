"""Tests for the second set of findings of the quality gate (qc.py).

    python3 tests/test_qc_more.py /path/to/blender       # or a Python with the bpy module

Starts one headless AI-first Blender and drives it through client.py, as test_qc.py does. The
two clean scenes of test_qc.py have to pass without a finding, scene and frames. Then each new
defect is planted, has to be found under its own code with nothing else, and goes again. Next
to most defects stands a scene that looks alike but is fine, and must give no finding.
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

# Changed copies of the clean toon frames, as in test_qc.py. `change(number, pixels)` returns
# new pixels, or None to keep the frame.
PLANT = '''
import shutil
def frame(directory, number):
    return aif_pixels(os.path.join(WORK, directory, "%04d.png" % number))[:, :, :3]
def planted(target, change):
    target = os.path.join(WORK, target)
    shutil.rmtree(target, ignore_errors=True)
    os.makedirs(target)
    for number in range(1, 9):
        pixels = change(number, frame("toon", number))
        if pixels is None:
            shutil.copy(os.path.join(WORK, "toon", "%04d.png" % number), target)
        else:
            aif_save_image(pixels, os.path.join(target, "%04d.png" % number))
'''

FRAME_DEFECTS = '''
planted("twice", lambda n, p: frame("toon", 4) if n == 5 else None)
planted("held", lambda n, p: frame("toon", 4) if n in (5, 6) else None)
planted("still", lambda n, p: frame("toon", 1))
planted("flicker", lambda n, p: p * (1.15 if n % 2 else 0.87))
planted("cut", lambda n, p: frame("studio", n) if n >= 5 else None)
'''

# Blender keeps the end of the range at or after its start whenever Python sets one of them.
# A file from elsewhere can still hold an end before the start, so the test writes it into
# the memory of the scene: start and end are found as two numbers set to stand side by side.
FRAME_RANGE = '''
import ctypes, struct
scene = bpy.context.scene
scene.frame_start, scene.frame_end = 777777, 888888
address = scene.as_pointer()
offset = ctypes.string_at(address, 4096).find(struct.pack("ii", 777777, 888888))
assert offset >= 0, "frame range not found in the scene"
ctypes.c_int.from_address(address + offset).value = 8
ctypes.c_int.from_address(address + offset + 4).value = 1
result = [scene.frame_start, scene.frame_end]
'''

LIBRARY = '''
path = os.path.join({work!r}, "props.blend")
bpy.ops.mesh.primitive_cube_add(location=(0, -30, 1))
prop = bpy.context.active_object
prop.name = "Prop"
prop.data.materials.append(bpy.data.materials["Red"])
bpy.data.libraries.write(path, {{prop}})
bpy.data.objects.remove(prop)
with bpy.data.libraries.load(path, link=True) as (source, target):
    target.objects = ["Prop"]
bpy.context.scene.collection.objects.link(target.objects[0])
os.remove(path)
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


def test_scene(work):
    """Defects found before rendering, planted into the clean toon scene."""
    run("for ob in bpy.data.objects:\n"
        "    if ob.type == 'LIGHT': ob.data.energy = 0\n"
        "world('#b9a6d9', 0)")
    expect("lit materials, no light, a black world", gate(), 0, ["W no-light"],
           "Ball, Box, Ground")
    run("kept = {name: bpy.data.objects[name].material_slots[0].material\n"
        "        for name in ('Ball', 'Box', 'Ground')}\n"
        "for name in kept:\n"
        "    bpy.data.objects[name].material_slots[0].material = flat(name + ' Flat', '#808080')")
    expect("only unlit materials need no light", gate(), 0, [])
    run("for name, mat in kept.items():\n"
        "    bpy.data.objects[name].material_slots[0].material = mat\n"
        "bpy.data.objects['Key Light'].hide_render = True\n"
        "bpy.data.objects['Key Light'].data.energy = 3")
    expect("a light that does not render is no light", gate(), 0, ["W no-light"])
    run("bpy.data.objects['Key Light'].hide_render = False")
    expect("a light and a black world is enough", gate(), 0, [])
    run("bpy.data.objects['Key Light'].hide_render = True\nworld('#b9a6d9', 1)")
    expect("a bright world without a light is enough", gate(), 0, [])
    run("bpy.data.objects['Key Light'].hide_render = False\nworld('#b9a6d9', 0.12)")

    run("add('cube', bpy.data.materials['Red'], 'Crate', loc=(0, -9, 2))")
    expect("the camera inside a box", gate(), 0, ["W camera-inside"], "Crate")
    run("bpy.data.objects['Crate'].location = (0, -9, -1.5)")
    expect("the same box below the camera is no finding", gate(), 0, [])
    run("bpy.data.objects.remove(bpy.data.objects['Crate'])")

    run("add('cube', bpy.data.materials['Red'], 'Speck', loc=(-2.5, 0, 1), scale=(0, 0, 0))")
    expect("an object of scale zero in the picture", gate(), 0, ["W zero-size"], "Speck")
    run("speck = bpy.data.objects['Speck']\nkey(speck, 1, 'scale')\nkey(speck, 8, scale=(1, 1, 1))")
    expect("an object that grows from scale zero is no finding", gate(), 0, [])
    run("bpy.data.objects.remove(speck)\n"
        "add('plane', bpy.data.materials['Red'], 'Rug', loc=(-2.5, 0, 0.01), scale=(1, 1, 0))")
    expect("a plane with scale zero across it still shows, no finding", gate(), 0, [])
    run("bpy.data.objects.remove(bpy.data.objects['Rug'])")

    run("ball = bpy.data.objects['Ball']\nball.animation_data_clear()")
    expect("eight frames and nothing animated", gate(), 0, ["W no-animation"], "8 frames")
    run("bpy.context.scene.frame_end = 1")
    expect("a single frame needs no animation", gate(), 0, [])
    run("bpy.context.scene.frame_end = 8\n"
        "ball.driver_add('location', 2).driver.expression = '1 + frame / 4'")
    expect("a driver animates too", gate(), 0, [])
    run("ball.driver_remove('location', 2)\n"
        "bpy.data.objects['Box'].modifiers.new('Waves', 'WAVE')")
    expect("a modifier that changes with the frame animates too", gate(), 0, [])
    run("box = bpy.data.objects['Box']\nbox.modifiers.remove(box.modifiers['Waves'])\n"
        "key(ball, 1, location=(2.5, 0, 1))\nkey(ball, 8, location=(2.5, 0, 3))")

    check("an end of the frame range before its start can be planted",
          run(FRAME_RANGE) == "[8,1]\n")
    expect("the frame range ends before it starts", gate(), 1, ["E frame-range"])
    run("bpy.context.scene.frame_start = 1\nbpy.context.scene.frame_end = 8")

    run("mat, tree = material('Broken')\n"
        "tree.nodes.new('ShaderNodeBsdfPrincipled')\n"
        "tree.nodes.new('ShaderNodeOutputMaterial')\n"
        "add('cube', mat, 'Crate', loc=(-2.5, 0, 1))")
    expect("a material whose output gets nothing", gate(), 1, ["E material-output"], "Broken")
    run("mat, tree = material('Fog')\n"
        "tree.links.new(tree.nodes.new('ShaderNodeVolumePrincipled').outputs[0],\n"
        "               tree.nodes.new('ShaderNodeOutputMaterial').inputs['Volume'])\n"
        "bpy.data.objects['Crate'].material_slots[0].material = mat")
    expect("a material with only a volume is no finding", gate(), 0, [])
    run("bpy.data.objects.remove(bpy.data.objects['Crate'])")

    run(LIBRARY.format(work=work))
    expect("a linked library whose file is gone", gate(), 1, ["E missing-file"], "props.blend")
    run("bpy.data.libraries.remove(bpy.data.libraries['props.blend'])")
    expect("the toon scene is clean again after the planted defects", gate("toon"), 0, [])


def test_frames(work):
    """Defects found in the rendered frames: changed copies of the clean toon frames."""
    run("WORK = {!r}\n".format(work) + PLANT + FRAME_DEFECTS)
    expect("a frame rendered twice in the middle of the motion", gate("twice"), 0,
           ["W stutter"], ": 5")
    expect("a pose held for three frames is a pause, no finding", gate("held"), 0, [])
    expect("every frame the same picture: no motion, no stutter", gate("still"), 0,
           ["W no-motion"])
    expect("the brightness goes up and down every frame", gate("flicker"), 0, ["W flicker"],
           "2-7")
    expect("a hard cut to another scene is a jump, no flicker", gate("cut"), 0, ["W jump"])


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
            for name, scene in (("studio", SCENE_STUDIO), ("toon", SCENE_TOON)):
                run(NEW_FILE)
                run(scene)
                expect("clean %s scene: no finding before rendering" % name, gate(), 0, [])
                cli("render", name)
                expect("clean %s scene and its frames: no finding" % name, gate(name), 0, [])
            test_scene(work)
            test_frames(work)
        finally:
            os.chdir(HERE)
            stop(process)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
