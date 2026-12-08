"""Visual regression: scenes made by the helpers and recipes, rendered small with fixed
settings, compared with the reference pictures in tests/refs (tests/refs/4 for Blender 4.4 and
4.5, tests/refs/4.2 for 4.2: they render bloom, sky, cloth otherwise). A change of a helper that
changes what a scene looks like fails here, with a picture of the change.

    python3 tests/test_visual.py /path/to/blender [--update]   # or a Python with bpy

--update writes the references anew (after a change that is meant). A picture matches its
reference when its pixels differ by MEAN at most on average and at most SHARE of them by more
than STRONG: room for render noise and the small differences between Blender versions, none
for a material, light, object or effect that changed. Failures leave the picture and its
difference (red where it changed) in tests/refs/failed/.
"""
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import blender_path, check, finish, start, stop  # noqa: E402
from test_helpers import get, new_scene  # noqa: E402
from test_qc import cli  # noqa: E402

REFS = os.path.join(HERE, "refs")
FAILED = os.path.join(REFS, "failed")
# Average difference of a pixel (0 to 1, the largest of r, g, b), and the share of pixels that
# may differ by more than STRONG.
# Blender 5.2 and 5.3 differ by 0.0004 on average; a sphere in a slightly other color, rougher
# metal or a part moved by 20 cm by 0.007 and more.
MEAN = 0.004
STRONG = 0.1
SHARE = 0.005
# (MEAN, SHARE) of a scene that differs more between machines: the cloth is simulated, its folds
# come out a little other on another CPU (0.006 and 1.3 % on a GitHub runner). The bloom of 4.4
# and 4.5 differs by 0.007 all over the picture, no pixel by 0.1; a bloom of 1.0 for 1.2 by 0.009.
# The boxes of drop tumble in a rigid body simulation: they land a little other on Windows (0.0074
# and 2.4 % on a GitHub runner, 0.0004 between Linux machines).
TOLERANCE = {"cloth": (0.012, 0.03), "drop": (0.012, 0.03), "post": (0.008, SHARE), "night": (0.008, SHARE)}
WIDTH = 192

# The same render everywhere: Cycles on the CPU, few samples, denoised, a fixed seed, WIDTH
# wide in the shape the scene has. Set after the scene, which may have set its own.
FIXED = '''
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = 16
scene.cycles.seed = 0
scene.cycles.use_animated_seed = False
scene.cycles.use_denoising = True
render = scene.render
height = 2 * round({width} * render.resolution_y / render.resolution_x / 2)
render.resolution_x, render.resolution_y = {width}, height
render.resolution_percentage = 100
'''.format(width=WIDTH)

# Two balls of one material, the left with an ink outline: in Cycles both show their color
# (an outline hull covered its object once). The mean color of each, from where it is.
INKED = '''clear(1)
light("SUN", "Sun", 3, rot=(45, 0, 40))
world("#f1faee", 1)
add("plane", flat("Paper", "#f1faee"), "Ground", size=20)
add("sphere", toon("Toon", "#e63946", "#7b1e26"), "Inked", loc=(-1.2, 0, 1), ink_width=0.04)
add("sphere", toon("Toon", "#e63946", "#7b1e26"), "Plain", loc=(1.2, 0, 1))
camera((0, -8, 2.5), (0, 0, 1))'''
BALLS = '''
import numpy as np
from bpy_extras.object_utils import world_to_camera_view
scene = bpy.context.scene
px = aif_pixels({path!r})[:, :, :3]
height, width = px.shape[:2]
result = []
for name in ("Inked", "Plain"):
    p = world_to_camera_view(scene, scene.camera, bpy.data.objects[name].location)
    x, y = int(p.x * width), int((1 - p.y) * height)
    result.append([round(float(v), 3) for v in px[y - 3:y + 4, x - 3:x + 4].mean(axis=(0, 1))])
'''

# name: (code of the scene, the frame), or a recipe by its name.
SCENES = {
    "materials": ('''clear(1)
light("SUN", "Sun", 3, rot=(50, 0, 30))
world("#c8d2dc", 0.5)
add("plane", pbr("Floor", "#808080"), "Ground", size=20)
add("sphere", pbr("Metal", "#d0d0d8", metallic=1, roughness=0.2), "A", loc=(-2.2, 0, 1))
add("sphere", flat("Flat", "#2a9d8f"), "B", loc=(0, 0, 1))
add("sphere", pbr("Glow", "#ffb703", emission="#ffb703", strength=4), "C", loc=(2.2, 0, 1))
camera((0, -9, 3), (0, 0, 0.9))''', 1),
    "toon": ('''clear(1)
light("SUN", "Sun", 3, rot=(45, 0, 40))
world("#f1faee", 1)
add("plane", flat("Paper", "#f1faee"), "Ground", size=20)
ball = add("sphere", toon("Toon", "#e63946", "#7b1e26"), "Ball", loc=(0, 0, 1), ink_width=0.04)
add("monkey", toon("Toon2", "#457b9d", "#1d3557"), "Suzanne", loc=(2.4, 0, 1), rot=(0, 0, -30))
camera((1.2, -8, 2.5), (1.2, 0, 1))''', 1),
    "shapes": ('''clear(1)
light("SUN", "Sun", 3, rot=(50, 0, 30))
world("#c8d2dc", 0.6)
add("plane", pbr("Floor", "#9a9a9a"), "Ground", size=20)
lathe("Vase", [(0, 0), (0.4, 0), (0.5, 0.4), (0.25, 0.9), (0.32, 1.2), (0, 1.2)],
      pbr("Glaze", "#2c6e8f", roughness=0.2), loc=(-2, 0, 0))
tube("Pipe", [(0, 0, 0.2), (0, 0, 1.2), (1, 0, 1.6)], 0.12, pbr("Copper", "#b87333", metallic=1))
extrude("Star", [(math.cos(i * math.pi / 5) * (1 if i % 2 == 0 else 0.45),
                  math.sin(i * math.pi / 5) * (1 if i % 2 == 0 else 0.45)) for i in range(10)],
        0.3, pbr("Gold", "#e9c46a"), loc=(2.3, 0, 0))
text("AI", pbr("Ink", "#264653"), "Title", loc=(0, 1.5, 0.6), size=0.9)
camera((0, -8, 3.2), (0, 0, 0.8))''', 1),
    "post": ('''clear(1)
hdri("night", 0.3)
add("plane", pbr("Asphalt", "#2a2a2e", roughness=0.8), "Ground", size=30)
add("sphere", pbr("Glow", "#ffe2a8", emission="#ffe2a8", strength=30), "Lamp", loc=(0, 0, 1.5),
    radius=0.3)
light("POINT", "Bulb", 200, loc=(0, -0.6, 1.5))
camera((0, -6, 1.6), (0, 0, 1.2))
post(bloom=1.2, vignette=0.5)''', 1),
    "lights": ('''clear(1)
add("plane", pbr("Backdrop", "#e8e4de", roughness=0.9), "Ground", size=20)
bust = add("monkey", pbr("Clay", "#c9a27e"), "Bust", loc=(0, 0, 1), rot=(0, 0, 0))
camera((0, -5, 1.5), (0, 0, 1))
lights("studio", bust)''', 1),
    "turntable": "turntable", "drop": "drop", "wave": "wave", "night": "night",
    "product": "product", "title": "title", "cloth": "cloth", "path": "path",
}
FRAMES = {"turntable": 12, "drop": 30, "wave": 24, "night": 1, "product": 1, "title": 24,
          "cloth": 40, "path": 36}


def compare(picture, reference, name, keep=True):
    """(ok, the numbers) of a picture against its reference; a failure leaves both and their
    difference in tests/refs/failed/, unless keep is False."""
    found = get('''
import numpy as np
a = aif_pixels({!r})[:, :, :3]
b = aif_pixels({!r})[:, :, :3]
if a.shape != b.shape:
    result = ["size", list(a.shape[:2]), list(b.shape[:2])]
else:
    change = np.abs(a - b).max(axis=2)
    result = [round(float(change.mean()), 4), round(float((change > {:g}).mean()), 4)]
'''.format(picture, reference, STRONG))
    if not isinstance(found, list) or found[0] == "size":
        ok = False
    else:
        mean, share = TOLERANCE.get(name, (MEAN, SHARE))
        ok = found[0] <= mean and found[1] <= share
    if not ok and keep:
        os.makedirs(FAILED, exist_ok=True)
        shutil.copy(picture, os.path.join(FAILED, name + ".png"))
        get("result = aif_diff({!r}, {!r}, {!r})".format(
            picture, reference, os.path.join(FAILED, name + "-diff.png")))
    return ok, found


def render(name, out):
    scene = SCENES[name]
    if isinstance(scene, str):
        step = os.path.join(out, name + ".py")
        cli("recipe", scene, "--to", step)
        new_scene(1)
        code, text = cli("run", step, "--timeout", "300")
        frame = FRAMES[name]
    else:
        new_scene(1)
        code, text = cli("run", "-c", scene[0])
        frame = scene[1]
    if code != 0:
        return None, text
    get(FIXED)
    picture = os.path.join(out, name + ".png")
    code, text = cli("still", picture, "--frame", str(frame))
    return (picture if code == 0 else None), text


def main():
    update = "--update" in sys.argv
    blender = blender_path()
    with tempfile.TemporaryDirectory() as directory:
        os.chmod(directory, 0o700)
        os.environ.update(BLENDER_AI_FIRST_DIR=directory, BLENDER_AI_FIRST_PORT="0")
        process, _session = start(blender, directory)
        work = os.path.join(directory, "work")
        out = os.path.join(work, "out")
        os.makedirs(out)
        os.chdir(work)
        shutil.rmtree(FAILED, ignore_errors=True)
        # Blender 4.x renders bloom and the sky of a world otherwise, 4.2 also cloth and some
        # light: references of their own, refs/4.2 before refs/4.
        major, minor = get("result = bpy.app.version[:2]")
        refs = REFS if major >= 5 else next(
            (path for path in (os.path.join(REFS, "{}.{}".format(major, minor)),
                               os.path.join(REFS, str(major))) if os.path.isdir(path)),
            os.path.join(REFS, str(major)))
        try:
            new_scene(1)
            cli("run", "-c", INKED)
            get(FIXED)
            cli("still", os.path.join(out, "inked.png"))
            balls = get(BALLS.format(path=os.path.join(out, "inked.png")))
            check("an object with an ink outline shows its color in Cycles, as one without",
                  isinstance(balls, list) and max(abs(a - b) for a, b in zip(*balls)) < 0.05
                  and balls[0][0] > 0.3, str(balls))
            for name in SCENES:
                picture, text = render(name, out)
                if not check("{:s}: renders".format(name), picture is not None, text[-300:]):
                    continue
                reference = os.path.join(refs, name + ".png")
                if update or not os.path.isfile(reference):
                    os.makedirs(refs, exist_ok=True)
                    shutil.copy(picture, reference)
                    check("{:s}: reference written".format(name), True, reference)
                    continue
                ok, found = compare(picture, reference, name)
                if name == "materials" and not update:
                    # The other way round: a small change of the scene has to fail.
                    new_scene(1)
                    cli("run", "-c", SCENES[name][0].replace('"#2a9d8f"', '"#3aad9f"'))
                    get(FIXED)
                    cli("still", os.path.join(out, "changed.png"))
                    caught, numbers = compare(os.path.join(out, "changed.png"), reference,
                                              "control", keep=False)
                    check("a sphere in a slightly other color does not look as the reference",
                          not caught, str(numbers))
                mean, share = TOLERANCE.get(name, (MEAN, SHARE))
                check("{:s}: looks as its reference (mean difference at most {:g}, at most "
                      "{:g}% of pixels by more than {:g})".format(name, mean, 100 * share,
                                                                   STRONG), ok, str(found))
        finally:
            os.chdir(HERE)
            stop(process)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
