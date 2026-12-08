"""Tests for the helpers of wave 33: walk_cycle, retime, layer, morph, beats, on_beat,
camera_shake, track --csv and the checks fast-motion, camera-jerk and intersect on every frame.

    python3 tests/test_animate.py /path/to/blender       # or a Python with the bpy module

Starts one headless AI-first Blender and drives it through client.py, the way an agent does.
Checked by numbers: where bone tails are at each frame, keys after retime, the frequencies of a
shake by a Fourier transform, beats found in a click track written with numpy.
"""
import csv
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import blender_path, check, finish, start, stop  # noqa: E402
from test_helpers import get, new_scene  # noqa: E402
from test_kit import collect, test_output  # noqa: E402
from test_qc import cli, gate  # noqa: E402
from test_shots import failed  # noqa: E402

FIGURE = '''
clear(48)
body = add("cube", pbr("Body", "#808080"), "Body", loc=(0, 0, 1.3), scale=(0.3, 0.15, 0.4))
bones = [("hips", (0, 0, 0.9), (0, 0, 1.2)),
         ("thigh.L", (0.15, 0, 0.9), (0.15, 0, 0.5), "hips"),
         ("shin.L", (0.15, 0, 0.5), (0.15, 0, 0.1), "thigh.L"),
         ("thigh.R", (-0.15, 0, 0.9), (-0.15, 0, 0.5), "hips"),
         ("shin.R", (-0.15, 0, 0.5), (-0.15, 0, 0.1), "thigh.R"),
         ("upper_arm.L", (0.35, 0, 1.6), (0.35, 0, 1.2), "hips"),
         ("upper_arm.R", (-0.35, 0, 1.6), (-0.35, 0, 1.2), "hips")]
arm = rig(body, bones, weights="NONE")
'''

# A click track: 9 clicks at 120 beats a minute from 0.25 s, a little noise under them.
CLICKS = '''
import numpy as np, wave
def clicks(path):
    rate = 44100
    sig = 0.02 * np.random.default_rng(0).standard_normal(int(rate * 4.6))
    n = int(0.03 * rate)
    for k in range(9):
        s = int((0.25 + 0.5 * k) * rate)
        sig[s:s + n] += 0.8 * np.exp(-np.arange(n) / (0.005 * rate)) * np.sin(
            2 * np.pi * 1000 * np.arange(n) / rate)
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes((np.clip(sig, -1, 1) * 32767).astype("<i2").tobytes())
'''


def test_walk():
    new_scene()
    found = get(FIGURE + 'speed = walk_cycle(arm, 24, 0.5, 0.15)\n'
                'scene = bpy.context.scene\n'
                'rows, low = {}, []\n'
                'for f in range(1, 50):\n'
                '    scene.frame_set(f)\n'
                '    pb = arm.pose.bones\n'
                '    low.append(round(min(pb["shin.L"].tail.z, pb["shin.R"].tail.z), 3))\n'
                '    if f in (1, 13, 25, 49):\n'
                '        rows[f] = [round(v, 3) for v in (pb["shin.L"].tail.y, '
                'pb["shin.R"].tail.y, pb["upper_arm.L"].tail.y)]\n'
                'count = len(keys(arm))\n'
                'walk_cycle(arm, 24, 0.5, 0.15)\n'
                'result = [speed, rows, count == len(keys(arm)), min(low), max(low)]')
    ok = isinstance(found, list)
    rows = found[1] if ok else {}
    check("walk_cycle: 1 m/s for steps of 0.5 m in 24 frames at 24 fps", ok and found[0] == 1.0,
          str(found)[:200])
    check("the left foot forward (-Y) as the right is back at frame 1, the other way round at 13",
          ok and rows["1"][0] < -0.1 < 0.1 < rows["1"][1] and rows["13"][0] > 0.1 > -0.1 >
          rows["13"][1], str([rows.get("1"), rows.get("13")]))
    check("the lower foot stays within 2 cm of where it stands (z 0.1) the whole cycle",
          ok and 0.08 <= found[3] and found[4] <= 0.12, str(found[3:] if ok else found))
    check("the left arm swings against the left leg; the cycle repeats: 1, 25 and 49 alike; "
          "again: the same keys", ok and rows["1"][2] > 0 > rows["13"][2] and
          rows["1"] == rows["25"] == rows["49"] and found[2] is True, str(found)[:300])
    # A pose it stands in: the walk goes on top of it.
    new_scene()
    found = get(FIGURE + 'pose(arm, "upper_arm.R", rot=(40, 0, 0))\n'
                'bpy.context.view_layer.update()\n'
                'stand = arm.pose.bones["upper_arm.R"].tail.copy()\n'
                'walk_cycle(arm)\n'
                'scene = bpy.context.scene\n'
                'tails = []\n'
                'for f in range(1, 25):\n'
                '    scene.frame_set(f)\n'
                '    tails.append(arm.pose.bones["upper_arm.R"].tail.copy())\n'
                'middle = sum(tails, Vector()) / len(tails)\n'
                'spread = max((a - b).length for a in tails for b in tails)\n'
                'result = [round((middle - stand).length, 3), round(spread, 3)]')
    check("an arm posed before: it swings around that pose, not around rest", isinstance(
        found, list) and found[0] < 0.03 and found[1] > 0.03, str(found))
    passed, text = failed('a = rig(add("cube", pbr("X", "#808080"), "X", loc=(3, 0, 1)), '
                          '[("spine", (3, 0, 0), (3, 0, 1))], name="Stick", weights="NONE")\n'
                          'walk_cycle(a)', "needs a thigh and a shin")
    check("an armature without legs: one line with its bones and the words looked for",
          passed and "spine" in text and "upper_leg" in text, text)


def test_retime():
    new_scene()
    found = get('clear(48)\n'
                'b = add("cube", pbr("Box", "#b04030"), "Box")\n'
                'key(b, 1, location=(0, 0, 0)); key(b, 24, location=(0, 0, 3)); '
                'key(b, 48, location=(2, 0, 0))\n'
                'c1 = camera((0, -9, 2), (0, 0, 1), name="C1")\n'
                'c2 = camera((9, 0, 2), (0, 0, 1), name="C2")\n'
                'cut(1, c1); cut(30, c2)\n'
                'shake(b, 0.1, 8.0)\n'
                'span = retime(2)\n'
                'moved = keys(b, "location")\n'
                'marks = sorted(m.frame for m in bpy.context.scene.timeline_markers)\n'
                'noise = [m.scale for c in fcurves(b, "location") for m in c.modifiers][0]\n'
                'back = retime(frames=(1, 95), to=(1, 48))\n'
                's = add("sphere", pbr("S", "#3050b0"), "S", loc=(0, 3, 0))\n'
                'key(s, 1, location=(0, 3, 0)); key(s, 11, location=(0, 3, 1))\n'
                'one = retime(3, objects=[s])\n'
                'result = [span, moved, marks, noise, back, keys(b, "location"), keys(s), one]')
    ok = isinstance(found, list)
    check("retime(2): keys at 1 24 48 go to 1 47 95, the cut at 30 to 59, the range to 1-95, "
          "the shake twice as slow", ok and found[0] == [1, 95] and found[1] == [1, 47, 95] and
          found[2] == [1, 59] and found[3] == 16.0, str(found))
    check("frames (1, 95) to (1, 48): back as it was; objects: only theirs, the range kept",
          ok and found[4] == [1, 48] and found[5] == [1, 24, 48] and found[6] == [1, 31] and
          found[7] == [1, 48], str(found))
    passed, text = failed('retime()', "give factor=2")
    check("retime() without a factor or frames: one line says how", passed, text)


def test_layer():
    new_scene()
    found = get('clear(48)\n'
                's = add("sphere", pbr("S", "#3050b0"), "S")\n'
                'key(s, 1, location=(0, 0, 0)); key(s, 48, location=(4.7, 0, 0))\n'
                'names = layer(s, "Slide")\n'
                'key(s, 1, location_z=0); key(s, 24, location_z=1); key(s, 48, location_z=0)\n'
                'scene = bpy.context.scene\n'
                'scene.frame_set(24)\n'
                'mid = [round(v, 3) for v in s.matrix_world.translation]\n'
                'scene.frame_set(1)\n'
                'result = [names, mid, len(s.animation_data.nla_tracks)]')
    ok = isinstance(found, list)
    check("layer: the slide on a layer of its own; a bob keyed on z on top: at 24 both, x from "
          "below (2.3) and z 1", ok and found[0] == ["Slide"] and abs(found[1][0] - 2.3) < 0.01
          and found[1][2] == 1.0 and found[2] == 1, str(found))
    passed, text = failed('layer(add("cube", pbr("C", "#808080"), "C", loc=(5, 0, 0)))',
                          "no keys")
    check("an object without keys: one line", passed, text)


def test_morph():
    new_scene()
    found = get('clear(48)\n'
                'm = add("sphere", pbr("M", "#30b050"), "M", loc=(0, 0, 1))\n'
                't = m.copy(); t.data = m.data.copy(); t.name = "Flat"\n'
                'bpy.context.scene.collection.objects.link(t)\n'
                'for v in t.data.vertices: v.co.z *= 0.3\n'
                'top = max(v.co.z for v in m.data.vertices)\n'
                'morph(m, t, 1, 24)\n'
                'def height(frame):\n'
                '    bpy.context.scene.frame_set(frame)\n'
                '    ev = m.evaluated_get(bpy.context.evaluated_depsgraph_get())\n'
                '    return round(max(v.co.z for v in ev.data.vertices) / top, 3)\n'
                'morph(m, t, 1, 24)\n'
                'result = [height(1), height(13), height(25), len(m.data.shape_keys.key_blocks), '
                't.hide_render]')
    ok = isinstance(found, list)
    check("morph: its shape at 1, half way at 13 (0.65 of the height), the target's at 25; "
          "again: no second key; the target hidden", ok and found[:3] == [1.0, 0.65, 0.3] and
          found[3] == 2 and found[4] is True, str(found))
    passed, text = failed('morph("M", add("cube", pbr("C", "#808080"), "C", loc=(5, 0, 0)))',
                          "vertices")
    check("a target with other vertices: the counts said", passed, text)


def test_beats(work):
    new_scene()
    get(CLICKS)
    found = get('clicks("click.wav")\n'
                'clear(110)\n'
                'found = beats("click.wav")\n'
                'c = add("cube", pbr("C", "#808080"), "C")\n'
                'hits = on_beat(c, "click.wav", 1.2, 4)\n'
                'scene = bpy.context.scene\n'
                'scene.frame_set(hits[1]); big = round(c.scale.x, 3)\n'
                'scene.frame_set(hits[1] + 4); small = round(c.scale.x, 3)\n'
                'result = [found, hits, big, small]')
    ok = isinstance(found, list)
    check("beats: 120 bpm, a frame every 12 from 7 (0.25 s at 24 fps)", ok and
          abs(found[0][0] - 120) < 2 and found[0][1] == list(range(7, 104, 12)), str(found))
    check("on_beat: 1.2 times as big on a beat, back 4 frames later", ok and found[1] ==
          found[0][1] and found[2] == 1.2 and found[3] == 1.0, str(found))
    if os.system("ffmpeg -version > /dev/null 2>&1") == 0:
        os.system("ffmpeg -v error -y -i {0}/click.wav {0}/click.mp3".format(work))
        found = get('result = beats("click.mp3")')
        check("an MP3 through ffmpeg: the same beats", isinstance(found, list) and
              found[1] == list(range(7, 104, 12)), str(found))
    passed, text = failed('beats("nothing.wav")', "no sound file")
    check("no file: one line", passed, text)


def test_camera_shake():
    new_scene()
    found = get('import numpy as np\n'
                'clear(480)\n'
                'add("cube", pbr("Box", "#b04030"), "Box", loc=(0, 0, 1))\n'
                'cam = camera((0, -9, 2), (0, 0, 1))\n'
                'cam.constraints.clear(); aim(cam, (0, 0, 1))\n'
                'scene = bpy.context.scene\n'
                'def sway(preset, frame=None):\n'
                '    camera_shake(preset, cam=cam, frame=frame)\n'
                '    v = []\n'
                '    for f in range(1, 481):\n'
                '        scene.frame_set(f); v.append(math.degrees(cam.rotation_euler.x))\n'
                '    still = np.abs(np.array(v) - v[0])\n'
                '    v = np.array(v) - np.mean(v)\n'
                '    power = np.abs(np.fft.rfft(v)) ** 2\n'
                '    hz = np.fft.rfftfreq(len(v), 1 / 24)\n'
                '    band = lambda a, b: float(power[(hz >= a) & (hz < b)].sum())\n'
                '    return [round(float(hz[1:][power[1:].argmax()]), 2), band(0.3, 3), '
                'band(5, 12), round(float(still[:90].max()), 3), '
                'round(float(still[130:].max()), 3), round(float(still.max()), 2)]\n'
                'hand = sway("handheld")\n'
                'car = sway("car")\n'
                'hit = sway("hit", 100)\n'
                'camera_shake(strength=0, cam=cam)\n'
                'still = sum(len(c.modifiers) for c in fcurves(cam))\n'
                'tracked = camera((0, -9, 2), (0, 0, 1), name="T")\n'
                'camera_shake("walk", cam=tracked)\n'
                'mods = [len(c.modifiers) for c in fcurves(bpy.data.objects["T Target"], '
                '"location")]\n'
                'result = [hand, car, hit, still, mods, fcurves(tracked, "rotation_euler") == []]')
    ok = isinstance(found, list)
    check("handheld: the sway turns about once a second (0.6 to 2 Hz), more slow than fast",
          ok and 0.6 <= found[0][0] <= 2.0 and found[0][1] > 5 * found[0][2], str(found))
    check("car: the engine trembles, over 5 Hz four times what a hand does, a good share of "
          "its shake", ok and found[1][2] > 4 * found[0][2] and found[1][2] > 0.2 * found[1][1],
          str(found))
    check("hit at frame 100: nothing before, nothing half a second after, a few degrees",
          ok and found[2][3] < 0.01 and found[2][4] < 0.01 and 1.0 < found[2][5] <= 4.5,
          str(found))
    check("strength 0 takes it away; a camera aimed at a target: the target shakes, in two "
          "layers", ok and found[3] == 0 and found[4] == [2, 2, 2] and found[5] is True,
          str(found))
    passed, text = failed('camera_shake("boat")', "preset is handheld")
    check("an unknown preset: one line with the presets", passed, text)


def test_track_csv(work):
    new_scene()
    get('clear(10)\n'
        'b = add("cube", pbr("Box", "#b04030"), "Box")\n'
        'key(b, 1, location=(0, 0, 0)); key(b, 10, location=(9, 0, 0))\n'
        'add("sphere", pbr("Ball", "#3050b0"), "Ball, round", loc=(0, 3, 1))')
    code, text = cli("track", "*", "--csv", "out/track.csv")
    path = os.path.join(work, "out", "track.csv")
    rows = list(csv.DictReader(open(path))) if os.path.exists(path) else []
    box = [row for row in rows if row["object"] == "Box"]
    check("track --csv: every frame of every object, a header, the count said", code == 0 and
          text.strip().startswith("20 rows to") and len(rows) == 20 and
          {row["object"] for row in rows} == {"Box", "Ball, round"}, text.strip())
    check("the box at x 0 then 9, 24 m/s, the first row without a speed",
          len(box) == 10 and float(box[0]["x"]) == 0 and float(box[-1]["x"]) == 9 and
          box[0]["speed"] == "" and abs(float(box[1]["speed"]) - 24) < 0.01, str(box[:2]))


def test_checks():
    new_scene()
    get('clear(48)\n'
        'add("plane", pbr("Ground", "#808080"), "Ground", size=60)\n'
        'add("cube", pbr("Box", "#b04030"), "Box", loc=(0, 3, 1))\n'
        'car = add("cube", pbr("Car", "#3050b0"), "Car", loc=(-8, 0, 0.5), scale=(1, 0.5, 0.5))\n'
        'key(car, 20, location=(-8, 0, 0.5)); key(car, 28, location=(8, 0, 0.5))\n'
        'light("SUN", "Sun", 3, rot=(40, 0, 30))\n'
        'camera((0, -12, 2), (0, 0, 1))')
    code, text = cli("check")
    check("a car crossing the picture in 8 frames: fast-motion names it and the fix",
          "W fast-motion" in text and "Car (" in text and "film(motion_blur=True)" in text,
          text.strip())
    get('film(motion_blur=True)')
    code, findings = gate()
    check("with motion blur: nothing said", "W fast-motion" not in findings, str(findings))
    get('film(motion_blur=False)\ncar = bpy.data.objects["Car"]\ncar.animation_data_clear()\n'
        'key(car, 20, location=(-3, 0, 0.5), interp="CONSTANT")\n'
        'key(car, 21, location=(3, 0, 0.5), interp="CONSTANT")')
    code, findings = gate()
    check("a jump in one frame (a loop starting again): no fast-motion, blur would smear it",
          "W fast-motion" not in findings, str(findings))
    new_scene()
    get('clear(48)\n'
        'add("plane", pbr("Ground", "#808080"), "Ground", size=60)\n'
        'add("cube", pbr("Box", "#b04030"), "Box", loc=(0, 0, 1))\n'
        'light("SUN", "Sun", 3, rot=(40, 0, 30))\n'
        'cam = camera((0, -12, 2), (0, 0, 1))\n'
        'key(cam, 1, location=(-4, -12, 2)); key(cam, 24, location=(0, -12, 2)); '
        'key(cam, 48, location=(0, -8, 2))')
    code, text = cli("check")
    check("a camera that turns a corner on linear keys: camera-jerk at the corner",
          "W camera-jerk" in text and "Camera moves (24)" in text, text.strip())
    get('ease("Camera", "smooth")')
    code, findings = gate()
    check("eased: nothing said", "W camera-jerk" not in findings, str(findings))
    # A steady circle turns the velocity a little every frame: smooth, not a jerk.
    new_scene()
    get('clear(24)\n'
        'add("plane", pbr("Ground", "#808080"), "Ground", size=60)\n'
        'add("cube", pbr("Box", "#b04030"), "Box", loc=(0, 0, 1))\n'
        'light("SUN", "Sun", 3, rot=(40, 0, 30))\n'
        'turntable(["Box"])\n'
        'film(motion_blur=True)')
    code, findings = gate()
    check("a turntable, once around in 24 frames: no camera-jerk", "W camera-jerk" not in
          findings, str(findings))
    new_scene()
    get('clear(48)\n'
        'add("plane", pbr("Ground", "#808080"), "Ground", size=60)\n'
        'add("cube", pbr("Wall", "#b04030"), "Wall", loc=(0, 0, 1), scale=(2, 0.025, 1))\n'
        'ball = add("sphere", pbr("Ball", "#3050b0"), "Ball", loc=(0, -6, 1), scale=0.2)\n'
        # Through the wall at frames 20 and 21: not one of the 12 frames checked before, nor 24.
        'key(ball, 1, location=(0, -6, 1)); key(ball, 40, location=(0, 6, 1))\n'
        'light("SUN", "Sun", 3, rot=(40, 0, 30))\n'
        'camera((12, 0, 2), (0, 0, 1))\n'
        'film(motion_blur=True)')
    code, text = cli("check")
    check("a ball through a thin wall between the old 12 frames: intersect finds it",
          "W intersect" in text and "Ball and Wall" in text, text.strip())


def test_help():
    code, text = cli("help", "motion")
    check("help motion: walk_cycle, morph, beats, on_beat, camera_shake", code == 0 and all(
        "\n  {:s}(".format(name) in text for name in ("walk_cycle", "morph", "beats", "on_beat",
                                                     "camera_shake")), text[:200])
    code, text = cli("help", "animation")
    check("help animation: retime, layer, track --csv", code == 0 and "\n  retime(" in text and
          "\n  layer(" in text and "--csv FILE" in text, text[:300])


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
            for test in (test_walk, test_retime, test_layer, test_morph, test_camera_shake,
                         test_checks, test_help):
                test()
            for test in (test_beats, test_track_csv):
                test(work)
        finally:
            os.chdir(HERE)
            stop(process)
            reader.join(10)
        test_output(lines)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
