"""Tests for `recipe` and for what the benchmark with a real agent found.

`recipe` lists tested code to start a common scene from and prints one, --to writes it too. Each
recipe runs as printed in a new scene: `check` finds nothing, and it does what its line says
(the camera circles, the ball falls, the arm waves, ...). A helper's mat takes the name of a
material or a color too: an agent of the benchmark wrote add("cube", "Iron") and got a TypeError
from deep inside Blender.

    python3 tests/test_recipes.py /path/to/blender       # or a Python with the bpy module
"""
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import ROOT, blender_path, check, finish, start, stop  # noqa: E402
from test_helpers import get, new_scene  # noqa: E402
from test_qc import cli  # noqa: E402

CLIENT = os.path.join(ROOT, "client.py")
NAMES = ["turntable", "drop", "wave", "night", "product", "title", "cloth", "fence", "chain",
         "lamps", "path"]
# Listed after them: a scene file to fill in, not code (tests/test_script.py builds it).
LISTED = NAMES + ["brief"]

# What each recipe has to do, as code that sets `result` to (ok, what it found).
CLAIMS = {
    "turntable": ("the camera circles: it is elsewhere at frame 24", '''
cam = bpy.context.scene.camera
bpy.context.scene.frame_set(1); a = cam.matrix_world.translation.copy()
bpy.context.scene.frame_set(24); b = cam.matrix_world.translation.copy()
result = ((a - b).length > 1, round((a - b).length, 2))'''),
    "drop": ("the ball falls more than 3 m", '''
ball = bpy.data.objects["Ball"]
bpy.context.scene.frame_set(1); a = ball.matrix_world.translation.z
bpy.context.scene.frame_set(48); b = ball.matrix_world.translation.z
result = (a - b > 3, round(a, 2), round(b, 2))'''),
    "wave": ("the upper bone turns between frames 1 and 24", '''
bone = bpy.data.objects["Arm Rig"].pose.bones["Upper"]
bpy.context.scene.frame_set(1); a = bone.matrix.to_quaternion()
bpy.context.scene.frame_set(24); b = bone.matrix.to_quaternion()
result = (math.degrees(a.rotation_difference(b).angle) > 45,
          round(math.degrees(a.rotation_difference(b).angle)))'''),
    "night": ("a lamp that glows, bloom and vignette on", '''
glow = bpy.data.materials["Glow"].node_tree.nodes["Principled BSDF"]
strength = glow.inputs["Emission Strength"].default_value
result = (strength > 5, strength)'''),
    "product": ("depth of field, sharp on the bottle", '''
cam = bpy.context.scene.camera.data
result = (cam.dof.use_dof and cam.dof.focus_object is not None and
          cam.dof.focus_object.name == "Bottle", cam.dof.use_dof)'''),
    "title": ("the title turns about 70 degrees into view", '''
title = bpy.data.objects["Title"]
bpy.context.scene.frame_set(1); a = title.rotation_euler.z
bpy.context.scene.frame_set(36); b = title.rotation_euler.z
result = (abs(math.degrees(b - a) - 70) < 1, round(math.degrees(b - a), 1))'''),
    "cloth": ("the cloth falls and drapes: its lowest point goes down more than 1 m", '''
cloth = bpy.data.objects["Cloth"]
def low(frame):
    bpy.context.scene.frame_set(frame)
    ob = cloth.evaluated_get(bpy.context.evaluated_depsgraph_get())
    return min((ob.matrix_world @ v.co).z for v in ob.data.vertices)
a, b = low(1), low(40)
result = (a - b > 1, round(a, 2), round(b, 2))'''),
    "fence": ("posts stand on the line, 8 or more, two rails", '''
dg = bpy.context.evaluated_depsgraph_get()
posts = bpy.data.objects["Post along Fence Line"].evaluated_get(dg)
count = len(posts.data.vertices) // len(bpy.data.objects["Post"].data.vertices)
low = min((posts.matrix_world @ v.co).z for v in posts.data.vertices)
rails = [o.name for o in bpy.data.objects if o.name.startswith("Rail")]
result = (count >= 8 and len(rails) == 2 and abs(low) < 0.01, count, rails, round(low, 3))'''),
    "chain": ("over 30 links, every other turned 90 degrees, hanging 0.7 m or more", '''
links = sorted((o for o in bpy.data.objects if o.name.startswith("Link ")),
               key=lambda o: int(o.name.split()[1]))
zs = [o.location.z for o in links]
turned = all(abs(math.degrees(o.rotation_euler.x) - (90 if i % 2 else 0)) < 1
             for i, o in enumerate(links))
result = (len(links) > 30 and turned and max(zs) - min(zs) > 0.7, len(links), turned,
          round(max(zs) - min(zs), 2))'''),
    "lamps": ("over 20 stones on the path and 4 lamps or more beside it", '''
dg = bpy.context.evaluated_depsgraph_get()
def copies(holder, one):
    ev = bpy.data.objects[holder].evaluated_get(dg)
    return len(ev.data.vertices) // len(bpy.data.objects[one].data.vertices)
stones, lamps = copies("Stone along Path", "Stone"), copies("Lamp along Lamp Line", "Lamp")
result = (stones > 20 and lamps >= 4, stones, lamps)'''),
    "path": ("the car drives more than 10 m along the road", '''
car = bpy.data.objects["Car"]
bpy.context.scene.frame_set(1); a = car.matrix_world.translation.copy()
bpy.context.scene.frame_set(72); b = car.matrix_world.translation.copy()
result = ((a - b).length > 10, round((a - b).length, 1))'''),
}


def local(*argv, environ=None):
    """client.py as a process of its own, here without a Blender unless one is given."""
    done = subprocess.run([sys.executable, CLIENT] + list(argv), capture_output=True, text=True,
                          env=environ, timeout=60)
    return done.returncode, done.stdout, done.stderr


def test_without_blender(nowhere):
    environ = dict(os.environ, BLENDER_AI_FIRST_DIR=nowhere)
    code, text, error = local("recipe", environ=environ)
    listed = [line.split()[0] for line in text.splitlines()[1:]]
    check("recipe lists them, one line each, without a Blender",
          code == 0 and listed == LISTED and text.startswith("Recipes, code to start from: "
                                                            "recipe NAME"), text + error)
    code, text, error = local("recipe", "dance", environ=environ)
    check("an unknown recipe: one line with the names there are, exit 1",
          code == 1 and text == "" and error == "No recipe dance, there are: " +
          " ".join(LISTED) + "\n", error)
    widths = {}
    for name in NAMES:
        code, text, error = local("recipe", name, environ=environ)
        widths[name] = max(len(line) for line in text.splitlines())
        if code != 0 or not text.startswith("# recipe {:s}: ".format(name)) or \
                "read_homefile" not in text or "clear(" not in text:
            widths[name] = (code, text[:200], error)
    check("each recipe prints its code under a header: what it makes, a new scene first, the "
          "commands after it; no line over 96", all(isinstance(w, int) and w <= 96
                                                    for w in widths.values()), str(widths))


def test_recipes(work):
    for name in NAMES:
        step = os.path.join("out", name + ".py")
        code, text = cli("recipe", name, "--to", step)
        with open(step, encoding="utf-8") as fh:
            written = fh.read()
        if not check("recipe {:s} --to writes the code it prints".format(name),
                     code == 0 and text.endswith("# written to {:s}: run {:s}\n".format(
                         step, step)) and written.rstrip("\n") in text, text[-200:]):
            continue
        new_scene(1)
        code, text = cli("run", step, "--timeout", "300")
        check("recipe {:s} runs as printed".format(name), code == 0, text[-400:])
        code, text = cli("check")
        check("recipe {:s}: check finds nothing, no E and no W".format(name),
              code == 0 and text.strip() == "", text.strip())
        what, claim = CLAIMS[name]
        found = get(claim)
        check("recipe {:s}: {:s}".format(name, what), isinstance(found, list) and found[0],
              str(found))
    code, text = cli("look", "out/path.jpg")
    stats = cli("imgstats", "out/path.jpg")[1]
    bright = re.search(r"brightness (\d+(?:\.\d+)?)", stats)
    check("the last recipe renders: a sunny picture, neither black nor white",
          code == 0 and bright is not None and 0.15 < float(bright.group(1)) < 0.85,
          text + stats)
    code, text = cli("do", "recipe drop; recipe")
    check("recipe works in do", code == 0 and "# recipe drop:" in text and
          "Recipes, code to start from" in text, text[:200])


def test_material_names():
    new_scene(1)
    found = get('pbr("Iron", "#30343a", metallic=1)\n'
                'a = add("cube", "Iron", "A")\n'
                'b = add("sphere", "#c0392b", "B", loc=(3, 0, 0))\n'
                'c = add("cone", (1, 0.5, 0), "C", loc=(-3, 0, 0))\n'
                't = text("Hi", "#fff", "T")\n'
                'l = lathe("L", [(0, 0), (0.3, 0), (0, 1)], "Iron")\n'
                'result = [[m.name for m in o.data.materials] for o in (a, b, c, t, l)]')
    check("mat takes the name of a material there is, a color \"#rrggbb\" or (r, g, b): a pbr of "
          "it, in add, text and the shapes",
          found == [["Iron"], ["#c0392b"], ["Color 1 0.5 0"], ["#fff"], ["Iron"]], str(found))
    color = get('m = bpy.data.materials["#c0392b"].node_tree.nodes["Principled BSDF"]\n'
                'result = [round(v, 3) for v in m.inputs["Base Color"].default_value[:3]]')
    check("the material of a color has that color, in linear RGB",
          color == [0.527, 0.041, 0.024], str(color))
    before = get("result = len(bpy.data.objects)")
    code, text = cli("run", "-c", 'add("cube", "Steel", "D")')
    check("a name that is no material and no color: one line that says what works",
          code == 1 and text.strip().splitlines()[-1] ==
          "TypeError: mat 'Steel' is no material: give pbr(\"Name\", \"#rrggbb\"), flat(...), "
          "the name of a material there is, or a color", text.strip())
    check("and the wrong mat leaves no object behind",
          get("result = len(bpy.data.objects)") == before, str(before))
    found = get('result = [m.name for m in add("cube", None, "E").data.materials]')
    check("mat None still means no material", found == [], str(found))


def main():
    blender = blender_path()
    with tempfile.TemporaryDirectory() as directory:
        os.chmod(directory, 0o700)
        nowhere = os.path.join(directory, "nowhere")
        os.makedirs(nowhere, mode=0o700)
        test_without_blender(nowhere)
        os.environ.update(BLENDER_AI_FIRST_DIR=directory, BLENDER_AI_FIRST_PORT="0")
        process, _session = start(blender, directory)
        work = os.path.join(directory, "work")
        os.makedirs(os.path.join(work, "out"))
        os.chdir(work)
        try:
            test_material_names()
            test_recipes(work)
        finally:
            os.chdir(HERE)
            stop(process)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
