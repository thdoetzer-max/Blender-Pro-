"""Tests for the helpers of wave 32: lens_for, focus(fstop="auto"), ease, bounce, pop, fade and
the checks short-shot, cut-jump, tilted, camera-through and title-safe.

    python3 tests/test_motion.py /path/to/blender       # or a Python with the bpy module

Starts one headless AI-first Blender and drives it through client.py, the way an agent does.
Checked by numbers: where vertices land on the picture, the width of a blurred dot in a small
Cycles render, the height of a ball at each frame.
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import blender_path, check, finish, start, stop  # noqa: E402
from test_helpers import get, new_scene  # noqa: E402
from test_kit import collect, test_output  # noqa: E402
from test_qc import cli, gate  # noqa: E402
from test_shots import RENDER, failed  # noqa: E402

# The share of the picture an object's vertices cover: (width, height).
SHARE = '''
from bpy_extras.object_utils import world_to_camera_view
def share(ob):
    bpy.context.view_layer.update()
    scene = bpy.context.scene
    points = [world_to_camera_view(scene, scene.camera, ob.matrix_world @ v.co)
              for v in ob.data.vertices]
    return (round(max(p.x for p in points) - min(p.x for p in points), 3),
            round(max(p.y for p in points) - min(p.y for p in points), 3))
'''


def test_lens_for():
    new_scene()
    get(SHARE)
    found = get('add("plane", pbr("Ground", "#808080"), "Ground", size=30)\n'
                'b = add("cube", pbr("Box", "#b04030"), "Box", loc=(0, 0, 1))\n'
                'cam = camera((0, -9, 1), (0, 0, 1))\n'
                'render_setup(width=320, height=180)\n'
                'rows = [(lens_for("Box", fill), share(b)) for fill in (0.3, 0.6, 1.0)]\n'
                'wide = bpy.context.scene.render\n'
                'wide.resolution_x, wide.resolution_y = 100, 400\n'
                'tall = (lens_for(b, 0.5), share(b))\n'
                'wide.resolution_x, wide.resolution_y = 320, 180\n'
                'cam.data.type = "ORTHO"\n'
                'ortho = (lens_for(b, 0.5), share(b), cam.data.ortho_scale)\n'
                'cam.data.type = "PERSP"\n'
                'subjects = lens_for()\n'
                'result = [rows, tall, ortho, subjects]')
    ok = isinstance(found, list)
    check("lens_for: the box fills 0.3, 0.6 and the whole height of a wide picture at the "
          "lens returned, which grows as the fill", ok and all(
              abs(share[1] - fill) < 0.005 for (lens, share), fill in zip(found[0],
                                                                            (0.3, 0.6, 1.0)))
          and found[0][0][0] < found[0][1][0] < found[0][2][0], str(found))
    check("a tall picture: the width is the tighter side, it fills half of it",
          ok and abs(found[1][1][0] - 0.5) < 0.005 and found[1][1][1] < 0.5, str(found))
    check("orthographic: the scale is set, returned, and the box fills half the height",
          ok and abs(found[2][1][1] - 0.5) < 0.005 and found[2][0] == round(found[2][2], 4),
          str(found))
    check("no target: the subjects (the box, not the ground) fill 0.6",
          ok and abs(found[3] - found[0][1][0]) < 0.05, str(found))
    passed, text = failed('lens_for("Box", 0)', "fill is the share")
    check("fill 0: one line says what fill is", passed, text)
    passed, text = failed('lens_for("Ground")', "behind the camera")
    check("a ground under the camera: it reaches behind it, said", passed, text)


def test_focus_auto():
    new_scene()
    get(RENDER)
    # A dot of light 25 m from the camera, sharp at 5 m: its blur, a disk, measured in pixels.
    found = get('world("#000000", 0.0)\n'
                'sub = add("cube", flat("Sub", "#202020"), "Sub", loc=(0, 0, 1), scale=0.3)\n'
                'dot = add("sphere", flat("Dot", "#ffffff", strength=60), "Dot", '
                'loc=(4, 20, 1), scale=0.05)\n'
                'cam = camera((0, -5, 1), (0, 0, 1), lens=50)\n'
                'render_setup(width=200, height=112, engine="CYCLES", samples=64)\n'
                'bpy.context.scene.view_settings.view_transform = "Standard"\n'
                'def disk(path):\n'
                '    data = picture(path).mean(axis=2)\n'
                '    data[:, :120] = 0\n'
                # The dither of 8 bits lights every pixel a little.
                '    data = np.clip(data - 0.03, 0, None)\n'
                # A disk of radius R spreads its light at a mean square distance of R * R / 2
                # from its middle: the width, without a threshold that the noise moves.
                '    ys, xs = np.indices(data.shape)\n'
                '    w = data / data.sum()\n'
                '    x0, y0 = (w * xs).sum(), (w * ys).sum()\n'
                '    spread = (w * ((xs - x0) ** 2 + (ys - y0) ** 2)).sum()\n'
                '    return round(2 * math.sqrt(2 * spread), 1)\n'
                'rows = []\n'
                'for blur in (0.05, 0.1):\n'
                '    focus(cam, "Sub", "auto", blur=blur)\n'
                '    rows.append((cam.data.dof.aperture_fstop, disk("dof.png")))\n'
                'focus(cam, "Sub", 2.8)\n'
                'plain = cam.data.dof.aperture_fstop\n'
                # Nothing behind the subject: the far distance, a smaller blur needs more stop.
                'bpy.data.objects.remove(dot)\n'
                'focus(cam, "Sub", "auto", blur=0.01)\n'
                'far = cam.data.dof.aperture_fstop\n'
                'result = [rows, plain, far]')
    ok = isinstance(found, list)
    # 0.05 and 0.1 of 200 pixels: 10 and 20 wide.
    check("focus(fstop=\"auto\"): the dot behind blurs to a disk about blur * width wide "
          "(10 and 20 px), the f-stop halves as the blur doubles",
          ok and abs(found[0][0][1] - 10) <= 2 and abs(found[0][1][1] - 20) <= 3 and
          abs(found[0][0][0] / found[0][1][0] - 2) < 0.2, str(found))
    # f / ((s - f) * blur * width): 0.05 / (4.95 * 0.01 * 0.72) = 1.4.
    check("a number is kept; nothing behind: the far distance, f/1.4 for 1 % at 5 m with "
          "50 mm", ok and found[1] == 2.8 and abs(found[2] - 1.4) < 0.05, str(found))
    passed, text = failed('focus(fstop="wide")', "fstop is a number")
    check("a word that is not auto: one line", passed, text)
    passed, text = failed('focus(target=5, fstop="auto", blur=2)', "blur is a share")
    check("blur over 1: one line", passed, text)


def test_ease():
    new_scene()
    found = get('b = add("cube", pbr("Box", "#b04030"), "Box")\n'
                'key(b, 1, location=(0, 0, 0)); key(b, 24, location=(0, 0, 3)); '
                'key(b, 48, location=(0, 0, 0))\n'
                'rows = {}\n'
                'for style in ("linear", "in", "out", "in-out", "smooth", "back", "bounce", '
                '"elastic", "constant"):\n'
                '    ease(b, style)\n'
                '    rows[style] = sorted({(p.interpolation, p.easing) for c in '
                'fcurves(b, "location") for p in c.keyframe_points})\n'
                'bpy.context.scene.frame_set(6)\n'
                'ease(b, "in")\n'
                'bpy.context.scene.frame_set(6)\n'
                'slow = b.location.z\n'
                'ease(b, "out")\n'
                'bpy.context.scene.frame_set(6)\n'
                'fast = b.location.z\n'
                'result = [rows, round(slow, 3), round(fast, 3)]')
    ok = isinstance(found, list)
    check("ease: each style sets Blender's interpolation and easing on every key",
          ok and found[0]["linear"] == [["LINEAR", "AUTO"]] and
          found[0]["in-out"] == [["CUBIC", "EASE_IN_OUT"]] and
          found[0]["back"] == [["BACK", "EASE_OUT"]] and
          found[0]["smooth"] == [["BEZIER", "AUTO"]] and
          found[0]["constant"] == [["CONSTANT", "AUTO"]], str(found))
    check("in starts slow, out starts fast: at frame 6 of a rise over 23 frames, out is far "
          "above in", ok and found[1] < 0.2 < 1.0 < found[2], str(found))
    passed, text = failed('ease("Box", "wobble")', "style is linear")
    check("an unknown style: one line with the styles", passed, text)
    passed, text = failed('ease(add("cube", pbr("C", "#808080"), "C", loc=(3, 0, 0)))',
                          "has no keys")
    check("an object without keys: one line", passed, text)


def test_bounce():
    new_scene()
    found = get('clear(96)\n'
                'add("plane", pbr("Ground", "#808080"), "Ground", size=30)\n'
                'ball = add("sphere", pbr("Ball", "#c03020"), "Ball", loc=(0, 0, 0.5), '
                'scale=0.5)\n'
                'scene = bpy.context.scene\n'
                'def path(ob, last):\n'
                '    rows = []\n'
                '    for f in range(1, last + 1):\n'
                '        scene.frame_set(f)\n'
                '        bpy.context.view_layer.update()\n'
                '        rows.append(min((ob.matrix_world @ v.co).z for v in ob.data.vertices))\n'
                '    scene.frame_set(1)\n'
                '    return rows\n'
                'lands = bounce(ball, 2.0, 3)\n'
                'low = path(ball, 70)\n'
                'scene.frame_set(lands[0])\n'
                'squashed = round(ball.scale.z, 3), round(ball.scale.x, 3)\n'
                'scene.frame_set(80)\n'
                'rest = round(ball.location.z, 4), tuple(round(v, 4) for v in ball.scale)\n'
                'again = bounce(ball, 2.0, 3) == lands and len(keys(ball, "location")) == 9\n'
                'fit = bounce(ball, 1.0, 2, frames=(1, 40), squash=0)\n'
                'scales = {round(v, 4) for c in fcurves(ball, "scale") for p in c.keyframe_points '
                'for v in [p.co.y]}\n'
                'scene.frame_set(60)\n'
                'after = round(ball.location.z, 4)\n'
                'result = [lands, round(min(low), 4), [round(low[f - 1], 4) for f in lands], '
                'round(low[0], 3), squashed, rest, again, fit, sorted(scales), after]')
    ok = isinstance(found, list)
    # 2 m falls in sqrt(4 / 9.81) = 0.64 s, 15 frames; then 1 m up and down 0.9 s, ...
    check("bounce: lands at 16, 38, 53, 64 as with gravity at 24 fps, starts 2 m up",
          ok and found[0] == [16, 38, 53, 64] and found[3] == 2.0, str(found))
    check("its bottom touches the ground where it lands and never goes under it",
          ok and found[1] > -0.001 and all(abs(v) < 0.001 for v in found[2]), str(found))
    check("squashed where it lands, as wide as it is flatter; at rest after as it was",
          ok and found[4][0] < 0.45 and found[4][1] > 0.5 and
          found[5] == [0.5, [0.5, 0.5, 0.5]], str(found))
    check("again: the same keys, not more; frames=(1, 40): fit in, the last landing at 40; "
          "squash 0: no squash keys", ok and found[6] is True and found[7][-1] == 40 and
          found[8] == [0.5] and found[9] == 0.5, str(found))
    passed, text = failed('bounce("Ball", 2.0, frames=(1, 2))', "shorter than a frame")
    check("a fall too short for the frames: one line", passed, text)


def test_pop():
    new_scene()
    found = get('clear(48)\n'
                'a = add("cube", pbr("A", "#b04030"), "A", scale=0.5)\n'
                'scene = bpy.context.scene\n'
                'def sizes(frames):\n'
                '    rows = []\n'
                '    for f in frames:\n'
                '        scene.frame_set(f)\n'
                '        rows.append(round(a.scale.x, 4))\n'
                '    scene.frame_set(1)\n'
                '    return rows\n'
                'pop(a, 1, 8)\n'
                'first = sizes([1, 6, 9, 20])\n'
                'pop(a, 1, 8)\n'
                'again = sizes([1, 6, 9, 20])\n'
                'pop(a, 40, 8, out=True)\n'
                'away = sizes([40, 43, 48])\n'
                'pop(a, 20, 4, overshoot=0)\n'
                'plain = max(sizes(range(20, 25)))\n'
                'result = [first, again, away, plain]')
    ok = isinstance(found, list)
    check("pop: from nothing at frame 1 past its size (0.575 at 6) to its size at 9",
          ok and found[0][0] < 0.001 and found[0][1] == 0.575 and found[0][2:] == [0.5, 0.5],
          str(found))
    check("again: the same, its size kept; out: swells, then gone; overshoot 0: never past",
          ok and found[1] == found[0] and found[2][0] == 0.5 and found[2][1] > 0.5 and
          found[2][2] < 0.001 and found[3] <= 0.5, str(found))


def test_fade():
    new_scene()
    get(RENDER)
    found = get('clear(30)\n'
                'world("#000000", 0.0)\n'
                'add("plane", flat("Back", "#2040c0"), "Back", loc=(0, 2, 1), rot=(90, 0, 0), '
                'size=20)\n'
                'mat = flat("Red", "#ff0000")\n'
                'a = add("cube", mat, "A", loc=(-1.2, 0, 1), scale=0.5)\n'
                'b = add("cube", mat, "B", loc=(1.2, 0, 1), scale=0.5)\n'
                'camera((0, -8, 1), (0, 0, 1))\n'
                'render_setup(width=64, height=36, engine="CYCLES", samples=4)\n'
                'fade(b, 10, 10)\n'
                'fade(b, 10, 10)\n'
                'def rgb(path, ob):\n'
                '    data = picture(path)\n'
                '    p = world_to_camera_view(scene, scene.camera, ob.matrix_world.translation)\n'
                '    h, w = data.shape[:2]\n'
                '    return [round(float(v), 2) for v in data[int(p.y * (h - 1)), '
                'int(p.x * (w - 1))]]\n'
                'mixes = [n.name for n in mat.node_tree.nodes if n.name.startswith("aif_")]\n'
                'scene = bpy.context.scene\n'
                'rows = []\n'
                'for f in (5, 15, 25):\n'
                '    scene.frame_set(f)\n'
                '    rows.append((rgb("fade.png", a), rgb("fade.png", b)))\n'
                'fade(b, 25, 2, out=True)\n'
                'scene.frame_set(30)\n'
                'gone = rgb("fade.png", b)\n'
                'result = [mixes, rows, gone]')
    ok = isinstance(found, list)
    check("fade: one mix put into the shared material, also when run again",
          ok and found[0] == ["aif_fade"], str(found))
    red = [ok and rgb[0] > 0.8 and rgb[2] < 0.1 for rgb in (row[i] for row in found[1]
                                                          for i in (0, 1))] if ok else []
    check("B fades in from frame 10 to 20: the blue back shows through, then both, then red; "
          "A with the same material stays red; faded out: blue again", ok and
          red == [True, False, True, False, True, True] and found[1][0][1][2] > 0.5 and
          found[1][1][1][0] > 0.2 and found[1][1][1][2] > 0.2 and found[2][2] > 0.5,
          str(found))
    passed, text = failed('fade(add("cube", None, "Bare", loc=(0, 0, 5)))', "no material")
    check("an object without a material: one line", passed, text)


def test_checks():
    new_scene()
    get('clear(48)\n'
        'add("plane", pbr("Ground", "#808080"), "Ground", size=30)\n'
        'box = add("cube", pbr("Box", "#b04030"), "Box", loc=(0, 0, 1))\n'
        'key(box, 1, rot_z=0); key(box, 48, rot_z=90)\n'
        'light("SUN", "Sun", 3, rot=(40, 0, 30))\n'
        'c1 = camera((0, -9, 2), (0, 0, 1), name="C1")\n'
        'c2 = camera((0.5, -9, 2), (0, 0, 1), name="C2")\n'
        'c3 = camera((9, 0, 2), (0, 0, 1), name="C3")\n'
        'cut(1, c1); cut(20, c2); cut(24, c3)')
    code, text = cli("check")
    check("a shot of 4 frames: short-shot names it with its frames",
          "W short-shot" in text and "C2 20-23" in text, text.strip())
    check("two cameras 3 degrees apart at the same size: cut-jump at the cut",
          "W cut-jump" in text and "C1 to C2 at 20 (3° apart)" in text, text.strip())
    get('cut(20, bpy.data.objects["C3"]); cut(24, bpy.data.objects["C3"])\n'
        'bpy.context.scene.timeline_markers.remove(next(m for m in '
        'bpy.context.scene.timeline_markers if m.frame == 24))')
    code, findings = gate()
    check("a cut to a camera 90 degrees around, after 19 frames: nothing said",
          not {"W short-shot", "W cut-jump", "W tilted"} & set(findings), str(findings))
    get('import mathutils\nscene = bpy.context.scene\n'
        'for m in list(scene.timeline_markers): scene.timeline_markers.remove(m)\n'
        'cam = bpy.data.objects["C1"]; scene.camera = cam\n'
        'cam.constraints.clear()\n'
        'aim(cam, (0, 0, 1)); bpy.context.view_layer.update()\n'
        'turn = mathutils.Matrix.Rotation(math.radians(3), 4, "Z")\n'
        'cam.matrix_world = cam.matrix_world @ turn')
    code, text = cli("check")
    check("the camera rolled 3 degrees: tilted, with the degrees and the fix",
          "W tilted" in text and "C1 +3.0°" in text and "aim(cam, target)" in text,
          text.strip())
    get('import mathutils\ncam = bpy.data.objects["C1"]\n'
        'turn = mathutils.Matrix.Rotation(math.radians(17), 4, "Z")\n'
        'cam.matrix_world = cam.matrix_world @ turn')
    code, findings = gate()
    check("rolled 20 degrees, a Dutch angle on purpose: nothing said", "W tilted" not in findings,
          str(findings))
    get('aim(bpy.data.objects["C1"], (0, 0, 1))\nhandheld(3, cam="C1")')
    code, findings = gate()
    check("held in the hand: its tilt sways, nothing said", "W tilted" not in findings,
          str(findings))
    # A camera that pushes in through a wall to a ball behind it.
    new_scene()
    get('clear(48)\n'
        'add("plane", pbr("Ground", "#808080"), "Ground", size=30)\n'
        'add("cube", pbr("Wall", "#b04030"), "Wall", loc=(0, 0, 1), scale=(3, 0.2, 1))\n'
        'add("sphere", pbr("Ball", "#3040b0"), "Ball", loc=(0, 6, 1), scale=0.5)\n'
        'light("SUN", "Sun", 3, rot=(40, 0, 30))\n'
        'cam = camera((0, -6, 1), (0, 12, 1))\n'
        'key(cam, 1, location=(0, -6, 1)); key(cam, 48, location=(0, 4, 1))')
    code, text = cli("check")
    check("a camera that moves through a wall: camera-through names it and the frame",
          "W camera-through" in text and "Wall (29)" in text, text.strip())
    get('cam = bpy.data.objects["Camera"]\n'
        'cam.animation_data_clear()\ncam.location = (0, -6, 1)\n'
        'key(cam, 1, location=(0, -6, 1)); key(cam, 48, location=(0, -1, 1))')
    code, findings = gate()
    check("one that stops before it: nothing said", "W camera-through" not in findings,
          str(findings))
    # A title near the left edge of the picture.
    new_scene()
    get('clear(1)\n'
        'add("plane", pbr("Ground", "#808080"), "Ground", size=30)\n'
        'add("cube", pbr("Box", "#b04030"), "Box", loc=(0, 0, 1))\n'
        'light("SUN", "Sun", 3, rot=(40, 0, 30))\n'
        'camera((0, -9, 1.5), (0, 0, 1.5))\n'
        'render_setup(width=320, height=180)\n'
        'bpy.ops.object.text_add(location=(-3.45, -2, 2.4), rotation=(math.radians(90), 0, 0))\n'
        't = bpy.context.object; t.name = "Title"; t.data.body = "HELLO"; t.data.size = 0.6\n'
        't.data.materials.append(flat("Ink", "#ffffff"))')
    code, text = cli("check")
    check("a title 3 % from the left edge: title-safe names it",
          "W title-safe" in text and ": Title;" in text, text.strip())
    get('bpy.data.objects["Title"].location.x = -1.5')
    code, findings = gate()
    check("moved in: nothing said", "W title-safe" not in findings, str(findings))


def test_help():
    code, text = cli("help", "motion")
    check("help motion: an entry for each helper", code == 0 and all(
        "\n  {:s}(".format(name) in text for name in ("ease", "bounce", "pop", "fade")),
        text[:200])
    code, text = cli("help", "camera")
    check("help camera: lens_for and focus with blur", code == 0 and "\n  lens_for(" in text and
          'blur=0.01' in text and '"auto"' in text, text[:300])
    code, text = cli("help")
    check("the core lists the topic motion", code == 0 and "motion" in set(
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
            for test in (test_lens_for, test_focus_auto, test_ease, test_bounce, test_pop,
                         test_fade, test_checks, test_help):
                test()
        finally:
            os.chdir(HERE)
            stop(process)
            reader.join(10)
        test_output(lines)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
