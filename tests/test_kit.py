"""Tests for the helpers of kit.py: frame(), `inspect`, `look --fast`, and a clean output.

    python3 tests/test_kit.py /path/to/blender       # or a Python with the bpy module

Starts one headless AI-first Blender and drives it through client.py, the way an agent does.
Everything Blender prints is kept: at the end, no deprecation and no warning may come from
kit.py or qc.py.
"""
import json
import os
import re
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import blender_path, check, finish, start, stop  # noqa: E402
from test_qc import NEW_FILE, SCENE_STUDIO, SCENE_TOON, cli  # noqa: E402

# Objects scattered around a point, a ground and a sky that frame() has to leave out.
SCENE_SCATTER = '''
clear(1)
add("plane", toon("Ground", "#8fd45a", "#4f9f45"), "Ground", scale=(60, 60, 1), size=1)
add("plane", gradient("Sky", [(0.2, "#ffe2a8"), (0.9, "#5f8fe8")]), "Sky", loc=(0, 40, 10),
    rot=(90, 0, 0), scale=(160, 60, 1), shadow=False, size=1)
clay = toon("Clay", "#c8683c", "#8a4026")
random.seed(3)
for i in range(10):
    add(random.choice(["cube", "sphere", "cone"]), clay, "Thing %d" % i,
        loc=(random.uniform(-6, 6), random.uniform(-4, 4), random.uniform(0.5, 3)),
        scale=[random.uniform(0.3, 1.2)] * 3)
light('SUN', "Sun", 3.0, rot=(50, 0, 30))
world("#b9a6d9", 0.5)
cam = camera((25, -40, 18), (0, 0, 1))
render_setup(320, 180, samples=8)
'''

# Where the corners of the boxes of the objects land in the picture of the scene camera:
# [left, right, bottom, top] from 0 to 1, and the distance of the nearest corner.
PROJECT = '''
from bpy_extras.object_utils import world_to_camera_view
scene = bpy.context.scene
depsgraph = bpy.context.evaluated_depsgraph_get()
view = scene.camera.evaluated_get(depsgraph)
points = [world_to_camera_view(scene, view, ob.matrix_world @ Vector(corner))
          for ob in (bpy.data.objects[name].evaluated_get(depsgraph) for name in {names!r})
          for corner in ob.bound_box]
result = [min(p.x for p in points), max(p.x for p in points), min(p.y for p in points),
          max(p.y for p in points), min(p.z for p in points), view.data.clip_start]
'''

# Settings that `look` changes for a while and has to put back.
SETTINGS = '''
scene = bpy.context.scene
shading = scene.display.shading
result = [scene.render.engine, scene.render.resolution_percentage, scene.render.filepath,
          scene.frame_current, scene.display.render_aa, shading.light, shading.color_type,
          shading.show_shadows, shading.show_cavity,
          sorted((m.name, [round(c, 4) for c in m.diffuse_color]) for m in bpy.data.materials),
          sorted((ob.name, m.name, m.show_render) for ob in scene.objects for m in ob.modifiers)]
'''

THINGS = ["Thing %d" % i for i in range(10)]


def run(code):
    exit_code, text = cli("run", "--quiet", "-c", code)
    if exit_code:
        raise RuntimeError(text)
    return text


def value(code):
    return json.loads(run(code))


def collect(process):
    """Read what Blender prints while it runs, so the pipe never fills up."""
    lines = []

    def read():
        for line in process.stdout:
            lines.append(line.rstrip("\n"))
    thread = threading.Thread(target=read, daemon=True)
    thread.start()
    return lines, thread


def test_inspect():
    code, text = cli("inspect", "Ball")
    lines = text.splitlines()
    check("inspect: facts about one object in a few short lines",
          code == 0 and 1 <= len(lines) <= 3 and len(text) < 250 and
          lines[0].startswith("Ball: mesh at (2.5, 0, 1) size (") and
          "materials Blue, Ink" in text and "modifiers Ink (Solidify)" in text and
          "482 verts, 512 faces" in text and "animated location 1-8" in text, text.strip())
    check("inspect leaves out defaults: no rotation, scale or parent",
          code == 0 and not re.search(r" rot | scale |parent", text), lines[0])
    code, text = cli("inspect", "Ground")
    check("inspect shows a scale and the size", code == 0 and
          "scale (60, 60, 1) size (60, 60, 0)" in text and "4 verts, 1 face;" in text,
          text.strip())
    code, text = cli("inspect", "Camera")
    check("inspect a camera: lens, constraint, no rotation that the constraint replaces",
          code == 0 and text.startswith("Camera: scene camera 35 mm at (0, -9, 2)\n") and
          "constraints Track To -> Camera Target" in text and " rot " not in text, text.strip())
    run("sun = bpy.data.objects['Key Light']\nkey(sun.data, 1, 'energy')\n"
        "key(sun.data, 8, energy=5)\nbpy.context.scene.frame_set(1)")
    code, text = cli("inspect", "Key*")
    check("inspect with a pattern: a light with its rotation in degrees and animated data",
          code == 0 and text == "Key Light: sun light, energy 3, at (0, 0, 0) rot (52, 0, -38)\n"
          "  animated data.energy 1-8\n", text.strip().replace("\n", " | "))
    run("box = bpy.data.objects['Box']\nbox.parent = bpy.data.objects['Camera Target']\n"
        "box.hide_render = True")
    code, text = cli("inspect", "Box")
    check("inspect shows a parent and what is hidden",
          code == 0 and ", parent Camera Target" in text and "hidden in render" in text,
          text.strip().replace("\n", " | "))
    run("box.parent = None\nbox.hide_render = False\nbox.location = (0, 0, 1)")
    code, text = cli("inspect", "Bal")
    check("inspect an unknown name: exit 1, one line with the names that come close",
          code == 1 and text == "no object Bal, close: Ball\n", text.strip())
    code, text = cli("inspect", "Zebra*")
    check("and nothing else when no name comes close", code == 1 and text == "no object Zebra*\n",
          text.strip())


def test_look():
    before = value(SETTINGS)
    cli("look", "warm.jpg", "--width", "240")
    start_time = time.monotonic()
    code_slow, text_slow = cli("look", "slow.jpg", "--width", "240")
    slow = time.monotonic() - start_time
    start_time = time.monotonic()
    code_fast, text_fast = cli("look", "fast.jpg", "--width", "240", "--fast")
    fast = time.monotonic() - start_time
    check("look --fast is faster than look",
          code_slow == code_fast == 0 and fast < slow,
          "look %.2f s, look --fast %.2f s" % (slow, fast))
    check("look --fast writes the picture in the size asked for",
          text_fast == "fast.jpg 240x135\n" and os.path.getsize("fast.jpg") > 1000,
          text_fast.strip())
    after = value(SETTINGS)
    check("look --fast puts every setting back", after == before,
          "; ".join("%r -> %r" % (a, b) for a, b in zip(before, after) if a != b))
    code, text = cli("look", "fast5.jpg", "--width", "160", "--fast", "--frame", "5")
    check("also with another frame", code == 0 and text == "fast5.jpg 160x90\n" and
          value(SETTINGS) == before, text.strip())
    # Solid colors of the materials, not the dark color of the outline hulls around them.
    red = value("import numpy as np\npixels = aif_pixels({!r})[:, :, :3]\n"
                "r, g, b = pixels[:, :, 0], pixels[:, :, 1], pixels[:, :, 2]\n"
                "result = float(((r > 0.3) & (g < 0.6 * r) & (b < 0.6 * r)).mean())".format(
                    os.path.abspath("fast.jpg")))
    check("look --fast shows the color of a material, the outline does not cover it",
          red > 0.005, "%.3f of the picture red" % red)
    return slow, fast


def gate_clean(name):
    code, text = cli("check")
    check(name, code == 0 and text == "", text.strip().replace("\n", " | "))


def fits(name, names, margin, tolerance=0.002):
    """Every corner inside the picture, at least margin from the edge, and one corner at it."""
    left, right, bottom, top, nearest, clip_start = value(PROJECT.format(names=names))
    edges = [left, 1 - right, bottom, 1 - top]
    check(name, min(edges) > margin - tolerance and abs(min(edges) - margin) < tolerance and
          nearest > clip_start, "free at the edges: %s" % ", ".join("%.3f" % e for e in edges))


def test_frame():
    run(NEW_FILE)
    run(SCENE_SCATTER)
    # Aim of the camera, before and after.
    aim = ("cam = bpy.context.scene.camera\nt = bpy.data.objects['Camera Target'].location\n"
           "result = [list((t - cam.location).normalized()), (t - cam.location).length]")
    direction, distance = value(aim)
    code, text = cli("run", "--quiet", "-c", "result = frame().name")
    check("frame() returns the camera", code == 0 and text == '"Camera"\n', text.strip())
    fits("frame() from far away: the scattered objects fill the picture, ground and sky left out",
         THINGS, 0.1)
    direction_after, distance_after = value(aim)
    check("the tracking camera moved closer on the line to its target",
          sum(a * b for a, b in zip(direction, direction_after)) > 0.99999 and
          distance_after < distance, "%.1f -> %.1f" % (distance, distance_after))
    gate_clean("the quality gate finds nothing after frame()")

    run("cam.location = (1, -5, 1.5)")
    run("frame(margin=0.2)")
    fits("frame() from too close moves back, with a margin of 0.2", THINGS, 0.2)
    gate_clean("and the gate finds nothing")

    run("thing = bpy.data.objects['Thing 4']\nbpy.data.objects['Camera Target'].location = "
        "thing.location\nframe([thing])")
    fits("frame() of one object, after aiming at it", ["Thing 4"], 0.1)

    # A camera without constraint, its rotation stays as it is.
    run("bpy.ops.object.camera_add(location=(12, -22, 9), rotation=(math.radians(68), 0, "
        "math.radians(28)))\nplain = bpy.context.active_object\nplain.name = 'Plain Camera'\n"
        "bpy.context.scene.camera = plain")
    rotation = value("result = list(plain.rotation_euler)")
    run("frame(margin=0.05)")
    fits("frame() with a camera without constraint", THINGS, 0.05)
    check("its rotation stays", value("result = list(plain.rotation_euler)") == rotation)

    run("plain.data.type = 'ORTHO'\nplain.data.ortho_scale = 80")
    run("frame()")
    scale = value("result = plain.data.ortho_scale")
    fits("frame() of an orthographic camera sets its scale", THINGS, 0.1)
    check("to a scale that fits the objects", 3 < scale < 40, "ortho_scale %.2f" % scale)
    gate_clean("the gate finds nothing for the orthographic camera")

    count = value("result = len(bpy.context.scene.objects)")
    code, text = cli("inspect", "*")
    lines = text.splitlines()
    check("inspect of many objects stops after a few with the count of the rest",
          code == 0 and lines[-1] == "... and %d more" % (count - 8) and len(text) < 1200,
          "%d lines, %d characters" % (len(lines), len(text)))


def test_output(lines):
    found = [line for line in lines if re.search(r"deprecat|warn", line, re.I)]
    check("the output of Blender is read: a planted warning shows up",
          any("aif-probe" in line for line in found))
    ours = [line for line in found if re.search(r"kit\.py|qc\.py", line)]
    others = [line for line in found if line not in ours and "aif-probe" not in line]
    check("no deprecation or warning from kit.py or qc.py in the output of Blender", not ours,
          " | ".join(ours[:3]) or "other warnings: " + (" | ".join(others[:3]) or "none"))


def main():
    blender = blender_path()
    with tempfile.TemporaryDirectory() as directory:
        os.chmod(directory, 0o700)
        os.environ.update(BLENDER_AI_FIRST_DIR=directory, BLENDER_AI_FIRST_PORT="0")
        process, _session = start(blender, directory)
        lines, reader = collect(process)
        work = os.path.join(directory, "work")
        os.makedirs(work)
        os.chdir(work)
        times = None
        try:
            # Python hides deprecations outside of __main__. Shown, they land in the output.
            run("import warnings\nwarnings.simplefilter('always')\n"
                "warnings.warn('aif-probe', DeprecationWarning)")
            for name, scene in (("toon", SCENE_TOON), ("studio", SCENE_STUDIO)):
                run(NEW_FILE)
                run(scene)
                if name == "toon":
                    times = test_look()
                    test_inspect()
                else:
                    cli("look", "studio.jpg", "--width", "160", "--fast")
                cli("render", name, "--end", "2")
                cli("video", name, name + ".mp4")
                cli("sheet", name, name + ".jpg", "--count", "2")
                code, text = cli("check", name, "--video", name + ".mp4", "--frames", "2")
                check("the %s scene passes the gate" % name, code == 0 and text == "",
                      text.strip().replace("\n", " | "))
            test_frame()
        finally:
            os.chdir(HERE)
            stop(process)
            reader.join(10)
        test_output(lines)
    if times:
        print("look %.2f s, look --fast %.2f s (240 pixels wide)" % times)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
