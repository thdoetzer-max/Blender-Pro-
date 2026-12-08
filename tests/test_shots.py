"""Tests for the helpers of wave 31: light_link, exposure(every=), hdri(sun=), the checks
no-shadow and the stops of dark frames, compose, dolly, orbit, crane and handheld.

    python3 tests/test_shots.py /path/to/blender       # or a Python with the bpy module

Starts one headless AI-first Blender and drives it through client.py, the way an agent does.
Checked by numbers: pixels of small Cycles renders, where the camera is at each frame, where
the subject lands on the picture.
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import blender_path, check, finish, start, stop  # noqa: E402
from test_helpers import error, get, new_scene  # noqa: E402
from test_kit import collect, test_output  # noqa: E402
from test_qc import cli, gate  # noqa: E402

# Small Cycles renders read back: the picture's mean, the color at an object's middle.
RENDER = '''
import numpy as np, os
from bpy_extras.object_utils import world_to_camera_view
def picture(path):
    scene = bpy.context.scene
    scene.render.filepath = os.path.abspath(path)
    bpy.ops.render.render(write_still=True)
    image = bpy.data.images.load(scene.render.filepath, check_existing=False)
    width, height = image.size
    data = np.empty(width * height * 4, dtype=np.float32)
    image.pixels.foreach_get(data)
    bpy.data.images.remove(image)
    return data.reshape(height, width, 4)[:, :, :3]
def mean(path):
    return round(float(picture(path).mean()), 3)
def at(path, ob):
    data = picture(path)
    scene = bpy.context.scene
    p = world_to_camera_view(scene, scene.camera, ob.matrix_world.translation)
    h, w = data.shape[:2]
    return round(float(data[int(p.y * (h - 1)), int(p.x * (w - 1))].mean()), 3)
'''


def failed(code, needle):
    """The step fails with one line on stderr that holds `needle`: (passed, text)."""
    exit_code, text = error(code)
    last = text.strip().split("\n")[-1]
    return exit_code == 1 and needle in last, last


def test_light_link():
    new_scene()
    get(RENDER)
    found = get('add("plane", pbr("Ground", "#808080"), "Ground", size=20)\n'
                'a = add("cube", pbr("A", "#b0b0b0"), "A", loc=(-1.5, 0, 1))\n'
                'b = add("cube", pbr("B", "#b0b0b0"), "B", loc=(1.5, 0, 1))\n'
                'camera((0, -9, 3), (0, 0, 1))\n'
                'world("#000000", 0.0)\n'
                'lamp = light("POINT", "Lamp", 2000, loc=(0, -3, 4))\n'
                'render_setup(engine="CYCLES", width=64, height=36, samples=8)\n'
                'both = [at("l0.png", a), at("l0.png", b)]\n'
                'g = light_link(lamp, [a])\n'
                'only = [at("l1.png", a), at("l1.png", b)]\n'
                'states = [i.light_linking.link_state for i in g.collection_objects]\n'
                'name = g.name\n'
                'light_link("Lamp", "A", mode="exclude", shadows=True)\n'
                'but = [at("l2.png", a), at("l2.png", b)]\n'
                'blocker = lamp.light_linking.blocker_collection.name\n'
                'light_link(lamp, None)\n'
                'again = [at("l3.png", a), at("l3.png", b)]\n'
                'result = [both, only, states, but, blocker, again, name, '
                '"Link Lamp" in bpy.data.collections]')
    ok = isinstance(found, list)
    check("light_link: the lamp lights only A, B goes dark; exclude: B lit, A not by it "
          "(bounced light only); shadows=True: the blocker collection too; None: both lit "
          "again, the collection gone", ok and min(found[0]) > 0.5 and found[1][0] > 0.5 and
          found[1][1] < 0.05 and found[2] == ["INCLUDE"] and found[3][1] > 0.5 and
          found[3][0] < 0.6 * found[0][0] and found[4] == "Link Lamp" and
          found[5] == found[0] and found[6] == "Link Lamp" and found[7] is False, str(found))
    passed, text = failed('light_link("Lamp", ["A"], mode="some")', "only")
    check("a mode that is none: one line", passed, text)


def test_exposure_every():
    new_scene(24)
    get(RENDER)
    found = get('add("plane", pbr("Ground", "#808080"), "Ground", size=20)\n'
                'add("cube", pbr("Box", "#b0b0b0"), "Box", loc=(0, 0, 1))\n'
                'camera((0, -9, 3), (0, 0, 1))\n'
                'world("#000000", 0.0)\n'
                'lamp = light("POINT", "Lamp", 3000, loc=(0, -3, 4))\n'
                'key(lamp, 1, energy=3000)\nkey(lamp, 24, energy=200)\n'
                'render_setup(engine="CYCLES", width=64, height=36, samples=4)\n'
                'scene = bpy.context.scene\n'
                'plain = []\n'
                'for f in (1, 24):\n'
                '    scene.frame_set(f)\n'
                '    plain.append(mean("p.png"))\n'
                'keys = exposure(0.45, every=8)\n'
                'kept = []\n'
                'for f in (1, 12, 24):\n'
                '    scene.frame_set(f)\n'
                '    kept.append(mean("k.png"))\n'
                'once = exposure(0.45)\n'
                'left = [c.data_path for c in fcurves(scene) if "exposure" in c.data_path]\n'
                'result = [plain, [k[0] for k in keys], keys[-1][1] > keys[0][1], kept, '
                'isinstance(once, float), left]')
    ok = isinstance(found, list)
    check("exposure(every=8): keys at 1, 9, 17 and the last frame, more stops as the lamp "
          "fades; the picture stays about as bright (it fell to a fraction before)",
          ok and found[0][1] < 0.5 * found[0][0] and found[1] == [1, 9, 17, 24] and found[2] and
          max(found[3]) - min(found[3]) < 0.06, str(found))
    check("exposure() once again: one value, the keys gone", ok and found[4] and found[5] == [],
          str(found))


def test_hdri_sun(work):
    new_scene()
    get(RENDER)
    found = get('img = bpy.data.images.new("sunmap", 64, 32, float_buffer=True)\n'
                'px = np.full((32, 64, 4), 0.01, np.float32)\n'
                'px[:, :, 3] = 1\n'
                'px[15:17, 47:49, :3] = 500.0\n'
                'img.filepath_raw = os.path.abspath("sun.exr")\n'
                'img.file_format = "OPEN_EXR"\n'
                'img.pixels.foreach_set(px.ravel())\n'
                'img.save()\n'
                'bpy.data.images.remove(img)\n'
                'render_setup(engine="CYCLES", width=16, height=16, samples=4)\n'
                'def bright(direction):\n'
                '    camera((0, 0, 0), direction, lens=10)\n'
                '    return round(float(picture("h.png")[6:10, 5:11].max()), 2)\n'
                'w = hdri("sun.exr", 1.0, sun=90)\n'
                'a = [w["aif_hdri_sun"][0], bright((10, 0, 0)), bright((0, 10, 0))]\n'
                'sun = light("SUN", "Sun", 3, rot=(60, 0, 0))\n'
                'w = hdri("sun.exr", 1.0, sun=sun)\n'
                'b = [w["aif_hdri_sun"][0], bright((0, -10, 0)), bright((10, 0, 0))]\n'
                'w = hdri("sun.exr", 1.0)\n'
                'result = [a, b, "aif_hdri_sun" in w]')
    ok = isinstance(found, list)
    check("hdri(sun=90): the HDRI's sun is seen looking at +X, not at +Y", ok and
          found[0][0] == 90.0 and found[0][1] > 2 * found[0][2], str(found))
    check("sun=a sun light that shines from -Y: the HDRI's sun is there; without sun: no "
          "record", ok and found[1][0] == 180.0 and found[1][1] > 2 * found[1][2] and
          found[2] is False, str(found))


def test_no_shadow():
    new_scene()
    get('add("plane", pbr("Ground", "#808080"), "Ground", size=20)\n'
        'add("cube", pbr("Box", "#b04030"), "Box", loc=(0, 0, 1))\n'
        'camera((0, -9, 3), (0, 0, 1))\n'
        'light("SUN", "Sun", 3, rot=(40, 0, 30))\n'
        'render_setup(engine="CYCLES", width=64, height=36, samples=4)')
    code, findings = gate()
    check("a box on the ground in sunlight: nothing said", "W no-shadow" not in findings,
          str(findings))
    get('bpy.data.objects["Box"].visible_shadow = False')
    code, text = cli("check")
    check("its shadow turned off: no-shadow names it and the fix",
          "W no-shadow" in text and "Box on Ground" in text and "visible_shadow = True" in text,
          text.strip())
    get('bpy.data.objects["Box"].visible_shadow = True\n'
        'bpy.data.objects["Sun"].data.use_shadow = False')
    code, text = cli("check")
    check("no light casts shadows: said, with the light", "W no-shadow" in text and
          "use_shadow off: Sun" in text, text.strip())
    get('sky(40, 30)')
    code, findings = gate()
    check("a sky gives shadows of its own: nothing said", "W no-shadow" not in findings,
          str(findings))


def test_dark_frames(work):
    new_scene(2)
    found = get('import os\n'
                'add("plane", pbr("Ground", "#808080"), "Ground", size=20)\n'
                'add("cube", pbr("Box", "#b04030"), "Box", loc=(0, 0, 1))\n'
                'camera((0, -9, 3), (0, 0, 1))\n'
                'world("#000000", 0.0)\n'
                'light("SUN", "Sun", 0.05, rot=(40, 0, 30))\n'
                'render_setup(engine="CYCLES", width=64, height=36, samples=4)\n'
                'result = aif_render(os.path.abspath("dark"))')
    code, text = cli("check", "dark")
    dark = next((line for line in text.splitlines() if line.startswith("W dark")), "")
    check("dark frames: the stops that exposure() would add are named",
          "stops, exposure() or more light" in dark and "about +" in dark, text.strip() or
          str(found))


def test_moves():
    new_scene(48)
    found = get('add("cube", pbr("Box", "#c04030"), "Box", loc=(0, 0, 1))\n'
                'cam = camera((0, -10, 1), (0, 0, 1))\n'
                'scene = bpy.context.scene\n'
                'orbit(90)\n'
                'crane(3, frames=(10, 40))\n'
                'out = []\n'
                'for f in (1, 10, 24, 40, 48):\n'
                '    scene.frame_set(f)\n'
                '    p = cam.matrix_world.translation\n'
                '    out.append([round(p.x, 2), round(p.y, 2), round(p.z, 2), '
                'round(Vector((p.x, p.y)).length, 2)])\n'
                'result = out')
    check("orbit(90): from -Y to +X on a circle of 10 m, counterclockwise; crane(3) over frames "
          "10 to 40 on top of it: up 3 m by 40 and stays up", found == [
              [0.0, -10.0, 1.0, 10.0], found[1], found[2], [found[3][0], found[3][1], 4.0, 10.0],
              [10.0, 0.0, 4.0, 10.0]] and found[1][2] == 1.0 and 1.0 < found[2][2] < 4.0 and
          all(row[3] == 10.0 for row in found), str(found))
    found = get('new = camera((0, -10, 3), (0, 0, 1), name="Push")\n'
                'dolly(4, cam=new)\n'
                'scene.frame_set(1)\n'
                'a = new.matrix_world.translation.copy()\n'
                'scene.frame_set(24)\n'
                'm = new.matrix_world.translation.copy()\n'
                'scene.frame_set(48)\n'
                'b = new.matrix_world.translation.copy()\n'
                'aim = Vector((0, 0, 1))\n'
                'result = [round((b - a).length, 3), round((a - aim).length - (b - aim).length, 3), '
                'round((m - a).length, 2)]')
    check("dolly(4): 4 m toward what it looks at, half way at the middle frame (eased)",
          isinstance(found, list) and found[0] == 4.0 and found[1] == 4.0 and
          1.8 < found[2] < 2.2, str(found))
    passed, text = failed('dolly(30, cam="Push")', "would go through it")
    check("a dolly past what it looks at: one line", passed, text)
    passed, text = failed('clear(1)\ncamera((0, -9, 3), (0, 0, 0))\norbit(90)', "frames")
    check("a move in a still: one line", passed, text)


def test_handheld():
    new_scene(96)
    found = get('add("cube", pbr("Box", "#c04030"), "Box", loc=(0, 0, 1))\n'
                'cam = camera((0, -10, 3), (0, 0, 1))\n'
                'scene = bpy.context.scene\n'
                'handheld(1)\n'
                'aim = bpy.data.objects["Camera Target"]\n'
                'angles = []\n'
                'for f in range(1, 97):\n'
                '    scene.frame_set(f)\n'
                '    d = (aim.matrix_world.translation - cam.matrix_world.translation)\n'
                '    angles.append(math.degrees(math.atan2(d.x, d.y)))\n'
                'turns = sum(1 for a, b in zip(angles, angles[1:]) if (a - angles[0]) * '
                '(b - angles[0]) < 0)\n'
                'handheld(1)\n'
                'mods = [len(c.modifiers) for c in fcurves(aim, "location")]\n'
                'handheld(0)\n'
                'gone = [len(c.modifiers) for c in fcurves(aim, "location") + fcurves(cam, '
                '"location")]\n'
                'cam.constraints.clear()\n'
                'handheld(2)\n'
                'rot = [len(c.modifiers) for c in fcurves(cam, "rotation_euler")]\n'
                'result = [round(max(angles) - min(angles), 3), turns, mods, gone, rot]')
    ok = isinstance(found, list)
    check("handheld(1): the view sways under a degree or two, back and forth a few times in "
          "4 s; again: one noise a curve; 0: none; a camera without a target sways by its "
          "rotation", ok and 0.1 < found[0] < 2.5 and 2 <= found[1] <= 24 and
          found[2] == [1, 1, 1] and set(found[3]) == {0} and found[4] == [1, 1, 1], str(found))


def test_compose():
    new_scene()
    found = get('add("cube", pbr("Box", "#c04030"), "Box", loc=(0, 0, 1))\n'
                'cam = camera((2, -10, 3), (0, 0, 1))\n'
                'a = compose()\n'
                'b = compose(at="top right")\n'
                'c = compose("center")\n'
                'd = compose("golden", at="left bottom")\n'
                'from bpy_extras.object_utils import world_to_camera_view\n'
                'bpy.context.view_layer.update()\n'
                'p = world_to_camera_view(bpy.context.scene, cam, Vector((0, 0, 1)))\n'
                'roll = round(math.degrees(cam.matrix_world.to_euler().y), 3)\n'
                'result = [a, b, c, d, [round(p.x, 3), round(p.y, 3)], roll]')
    ok = isinstance(found, list)
    check("compose: the middle of the box on a thirds point, top right, the center, the "
          "golden point bottom left; checked by Blender's own projection; no roll", ok and
          found[0] in ([0.333, 0.333], [0.667, 0.333], [0.333, 0.667], [0.667, 0.667]) and
          found[1] == [0.667, 0.667] and found[2] == [0.5, 0.5] and found[3] == [0.382, 0.382]
          and found[4] == [0.382, 0.382] and abs(found[5]) < 0.01, str(found))
    found = get('cam.constraints.clear()\n'
                'a = compose(at="right")\n'
                'cam.data.type = "ORTHO"\n'
                'cam.data.ortho_scale = 8\n'
                'b = compose(at="left top")\n'
                'result = [a[0], b]')
    check("a camera without a target turns itself; an orthographic one too",
          found == [0.667, [0.333, 0.667]], str(found))
    passed, text = failed('compose("diagonal")', "thirds")
    check("a rule that is none: one line", passed, text)


def test_help():
    for topic, names in (("shots", ("dolly", "orbit", "crane", "handheld", "compose",
                                    "exposure")),
                         ("light", ("light_link", "hdri"))):
        code, text = cli("help", topic)
        check("help {:s}: an entry for each helper".format(topic), code == 0 and all(
            "\n  {:s}(".format(name) in text for name in names), text[:200])
    code, text = cli("help")
    check("the core lists the topic shots", code == 0 and "shots" in set(
        text.rpartition("\nTopics: ")[2].split()), text.strip().split("\n")[-1])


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
        try:
            # Python hides deprecations outside of __main__. Shown, they land in the output.
            get("import warnings\nwarnings.simplefilter('always')\n"
                "warnings.warn('aif-probe', DeprecationWarning)")
            for test in (test_light_link, test_exposure_every, test_no_shadow, test_moves,
                         test_handheld, test_compose, test_help):
                test()
            for test in (test_hdri_sun, test_dark_frames):
                test(work)
        finally:
            os.chdir(HERE)
            stop(process)
            reader.join(10)
        test_output(lines)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
