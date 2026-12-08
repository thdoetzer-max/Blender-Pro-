"""Tests for wave 35, a script into a scene: shot(), shot_list(), accept() and the criteria in
check, the commands accept, shots, storyboard, sheet --shots, build --plan and recipe brief.

    python3 tests/test_script.py /path/to/blender       # or a Python with the bpy module

Starts one headless AI-first Blender and drives it through client.py, the way an agent does.
Checked by numbers: markers and frame ranges, the share of the picture a subject fills, where
cameras move, which criteria check says are met, the sizes of the pictures.
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import blender_path, check, finish, start, stop  # noqa: E402
from test_helpers import get, new_scene  # noqa: E402
from test_kit import collect, test_output  # noqa: E402
from test_qc import cli  # noqa: E402
from test_shots import failed  # noqa: E402

SCENE = '''
clear(24)
add("plane", pbr("Ground", "#7a7a7a"), "Ground", size=30)
ball = add("sphere", pbr("Ball", "#2f63b5"), "Ball", loc=(0, 0, 0.5), radius=0.5)
box = add("cube", pbr("Box", "#b5562f"), "Box", loc=(3.5, 2.0, 0.6), size=1.2)
key(ball, 1, location=(-2, 0, 0.5))
key(ball, 96, location=(1, 0, 0.5))
light("SUN", "Sun", 3, rot=(50, 0, 30))
'''

SHARE = '''
def share(name, frame, cam):
    scene = bpy.context.scene
    scene.camera = bpy.data.objects[cam]
    scene.frame_set(frame)
    dg = bpy.context.evaluated_depsgraph_get()
    box = col.__globals__["_qc35_box"](scene, bpy.data.objects[name], dg)
    return 0.0 if box is None else round(max(box[1] - box[0], box[3] - box[2]), 3)
'''

FILE = '''fps: 24
render: {width: 320, height: 180, samples: 4, engine: CYCLES}
materials:
  Floor: "#7a7a7a"
objects:
  - add: plane
    name: Ground
    mat: Floor
    size: 30
  - add: sphere
    name: Ball
    loc: [0, 0, 0.5]
shots:
  - {name: Wide, for: 1 s, subject: Ball, framing: wide}
  - {name: Near, for: 12, subject: Ball, framing: close, from: left}
accept:
  - Ball visible
  - shots 2
  - length 36 frames
'''


def test_shot():
    new_scene()
    found = get(SCENE + SHARE + 'cam = shot("Side", 1, 48, subject="Ball", framing="medium", '
                'side="left")\n'
                'marks = [(m.name, m.frame, m.camera.name) for m in '
                'bpy.context.scene.timeline_markers]\n'
                'result = [cam.name, marks, share("Ball", 24, "Shot Side"), '
                'bpy.context.scene.camera.name, round(cam.matrix_world.translation.x, 1) < -1]')
    check("shot: a camera \"Shot Side\", a marker bound to it at its start, the scene's camera",
          isinstance(found, list) and found[0] == "Shot Side" and found[1] == [
              ["Shot Side", 1, "Shot Side"]] and found[3] == "Shot Side", str(found))
    check("framing medium: the subject fills 0.7 of the picture (0.65 to 0.75); seen from the "
          "left", isinstance(found, list) and 0.65 <= found[2] <= 0.75 and found[4] is True,
          str(found))
    found = get('cam = shot("Side", 1, 48, subject="Ball", framing="close", side="left")\n'
                'result = [len([o for o in bpy.data.objects if o.name.startswith("Shot Side")]), '
                'len(bpy.context.scene.timeline_markers)]')
    check("again: replaced, its marker too", found == [2, 1], str(found))
    for code, needle in (('shot("X", 1, 9, subject="Ball", framing="huge")', "wide full medium"),
                         ('shot("X", 1, 9, subject="Ball", side="under")', "three-quarter"),
                         ('shot("X", 1, 9, subject="Ball", move="zoom")', "push pull orbit"),
                         ('shot("X", 9, 1, subject="Ball")', "before it starts"),
                         ('shot_list([{"name": "A", "for": "2 days"}])', "\\\"2 s\\\"")):
        passed, text = failed(code, needle.replace("\\\"", "\""))
        check("shot with a wrong value: one line with the right ones ({:s})".format(needle),
              passed, text)


def test_shot_list():
    new_scene()
    found = get(SCENE + SHARE +
                'made = shot_list([\n'
                '    {"name": "Wide", "for": "2 s", "subject": ["Ball", "Box"], '
                '"framing": "wide"},\n'
                '    {"name": "Close", "for": 24, "subject": "Ball", "framing": "close", '
                '"from": "three-quarter", "move": "push", "transition": "fade"},\n'
                '    {"name": "Top", "for": "1 s", "subject": "Ball", "from": "above", '
                '"move": "orbit"}])\n'
                'scene = bpy.context.scene\n'
                'marks = sorted((m.frame, m.camera.name) for m in scene.timeline_markers)\n'
                'def place(cam, frame):\n'
                '    scene.frame_set(frame)\n'
                '    return bpy.data.objects[cam].matrix_world.translation.copy()\n'
                'ball = bpy.data.objects["Ball"]\n'
                'def far(cam, frame):\n'
                '    scene.frame_set(frame)\n'
                '    return (bpy.data.objects[cam].matrix_world.translation - '
                'ball.matrix_world.translation).length\n'
                'push = round(far("Shot Close", 49) - far("Shot Close", 72), 2)\n'
                'def turn(cam, frame):\n'
                '    scene.frame_set(frame)\n'
                '    return bpy.data.objects[cam].matrix_world.to_quaternion()\n'
                'orbit = round(math.degrees(turn("Shot Top", 73).rotation_difference('
                'turn("Shot Top", 96)).angle))\n'
                'fade = sorted(int(p.co.x) for c in col.__globals__["_fcurves"](scene) '
                'for p in c.keyframe_points if c.data_path.endswith("exposure"))\n'
                'result = [made, scene.frame_end, marks, push, orbit, fade, '
                'share("Ball", 60, "Shot Close")]')
    ok = isinstance(found, list)
    check("shot_list: 2 s, 24 frames, 1 s one after the other: 1-48, 49-72, 73-96; the range "
          "ends at 96; a marker at each start", ok and found[0] == [
              ["Wide", 1, 48], ["Close", 49, 72], ["Top", 73, 96]] and found[1] == 96 and
          found[2] == [[1, "Shot Wide"], [49, "Shot Close"], [73, "Shot Top"]], str(found))
    check("push: the camera nearer at the end of its shot; orbit: it turns 30° around", ok and
          found[3] > 0.3 and 25 <= found[4] <= 35, str(found))
    check("fade: through black, the exposure keyed 6 frames before, at and after the cut; "
          "close: the ball fills most of the picture", ok and found[5] == [43, 49, 55] and
          found[6] >= 0.8, str(found))
    code, text = cli("shotlist")
    lines = text.strip().split("\n")
    check("shotlist: a line a shot, its frames, seconds, camera, what it shows most, the move",
          code == 0 and len(lines) == 3 and lines[0].startswith("1 Wide  1-48 (2 s)  Shot Wide")
          and "Ball" in lines[1] and lines[1].endswith("push") and
          lines[2].endswith("orbit"), text.strip())
    code, text = cli("storyboard", "board.jpg")
    lines = text.strip().split("\n")
    check("storyboard: the middle of each shot side by side (3 of 240 px), a line a shot",
          code == 0 and lines[0].endswith("board.jpg 720x135") and lines[1:] == [
              "1 Wide  1-48, frame 24 shown", "2 Close  49-72, frame 60 shown",
              "3 Top  73-96, frame 84 shown"], text.strip())
    found = get('import numpy as np\n'
                'os.makedirs("frames", exist_ok=True)\n'
                'img = bpy.data.images.new("f", 32, 18)\n'
                'for f in range(1, 97):\n'
                '    img.pixels[:] = list(np.full(32 * 18 * 4, f / 96.0))\n'
                '    img.filepath_raw = os.path.abspath("frames/%04d.png" % f)\n'
                '    img.file_format = "PNG"\n'
                '    img.save()\n'
                'result = col.__globals__["aif_shot_frames"](os.path.abspath("frames"))')
    check("the first, middle and last frame of each shot", found == [1, 24, 48, 49, 60, 72, 73,
                                                                     84, 96], str(found))
    code, text = cli("sheet", "frames", "sheet.jpg", "--shots", "--width", "32")
    check("sheet --shots: them in rows of three, a shot a row", code == 0 and
          text.strip().endswith("sheet.jpg 96x54"), text.strip())


def test_accept():
    found = get('result = accept("Ball visible", "Ball fills 40%+ in shot 2", "Box hidden in '
                'shot 2", "Ball moves", "Box still", "Ball left of Box at 1", "length 4 s", '
                '"shots 3", "no E", clear=True)')
    check("accept: criteria kept in the scene", isinstance(found, list) and len(found) == 9,
          str(found))
    found = get('result = accept("Ball  visible")')
    check("again: a line once (spaces do not count)", isinstance(found, list) and
          len(found) == 9, str(found))
    passed, text = failed('accept("Ball is round")', "the forms:")
    check("a line that is no criterion: one line with the forms", passed and
          "fills 10%+" in text, text)
    code, text = cli("check")
    check("check: all met, in one line, exit 0", code == 0 and
          "ok accept: 9 of 9 met: Ball visible;" in text and "E accept" not in text,
          text.strip())
    code, text = cli("criteria", "Box visible in shot 2", "Ball fills 90%+ at 1", "Bal moves")
    check("criteria, accept as a command: adds them, lists all", code == 0 and
          text.startswith("12 criteria:\n  Ball visible") and "  Bal moves" in text,
          text.strip())
    code, text = cli("check")
    rows = [line for line in text.splitlines() if line.startswith("E accept")]
    check("check: an unmet criterion is E accept with what it found, exit 1", code == 1 and
          len(rows) == 3 and rows[0].startswith("E accept: Box visible in shot 2: frames 49-72")
          and any("Ball fills 90%+ at 1: " in r and "% in frame 1" in r for r in rows) and
          any("no object Bal, close: Ball" in r for r in rows) and
          "ok accept: 9 of 12 met" in text, text.strip())
    code, text = cli("criteria", "--clear")
    check("criteria --clear: none left, how to add one", code == 0 and text.strip().startswith(
        "0 criteria: criteria"), text.strip())
    code, text = cli("check")
    check("no criteria: check says nothing of them", "accept" not in text, text.strip())


def test_build(work):
    new_scene()
    with open(os.path.join(work, "film.yaml"), "w") as fh:
        fh.write(FILE)
    before = get('result = sorted(o.name for o in bpy.data.objects)')
    code, text = cli("build", "film.yaml", "--plan")
    after = get('result = sorted(o.name for o in bpy.data.objects)')
    check("build --plan: the parts, the shots with their frames, the criteria; nothing built",
          code == 0 and "objects: 2: Ground (add \"plane\"), Ball (add \"sphere\")" in text and
          "shots: 2, 36 frames (1.5 s)" in text and "  1 Wide  1-24 (1 s)  wide from front, "
          "static: Ball" in text and "  2 Near  25-36 (0.5 s)  close from left" in text and
          "accept: 3 criteria" in text and before == after, text.strip())
    code, text = cli("build", "film.yaml")
    found = get('scene = bpy.context.scene\n'
                'result = [scene.frame_end, sorted(m.frame for m in scene.timeline_markers), '
                'list(scene["aif_accept"])]')
    check("build: the shots made, the range follows them, the criteria kept", code == 0 and
          found == [36, [1, 25], ["Ball visible", "shots 2", "length 36 frames"]],
          text.strip() + " " + str(found))
    code, text = cli("check")
    check("check of the built scene: its 3 criteria met", "ok accept: 3 of 3 met" in text and
          "E accept" not in text, text.strip())
    with open(os.path.join(work, "bad.yaml"), "w") as fh:
        fh.write("shots:\n  - {name: A, for: 2 days}\n")
    code, text = cli("build", "bad.yaml", "--plan")
    check("build --plan of a wrong duration: says it", code == 1 and "2 days" in text,
          text.strip())


def test_brief(work):
    code, text = cli("recipe", "brief", "--to", "brief.yaml")
    check("recipe brief: a scene file with shots and criteria", code == 0 and
          text.startswith("# brief: a scene as a shot list") and "\nshots:" in text and
          "\naccept:" in text, text[:200])
    code, text = cli("recipe")
    check("the list of recipes names brief", code == 0 and "\n  brief " in text, text)
    new_scene()
    code, text = cli("build", "brief.yaml")
    check("built as it is", code == 0, text.strip())
    code, text = cli("check")
    check("its criteria met: no E", code == 0 and "ok accept: 6 of 6 met" in text,
          text.strip())


def test_help():
    code, text = cli("help", "script")
    check("help script: shot, shot_list, accept and the commands", code == 0 and all(
        "\n  {:s}".format(name) in text for name in ("shot(", "shot_list(", "accept(",
                                                     "criteria [LINE", "shotlist ", "storyboard ")),
        text[:300])
    code, text = cli("help")
    check("the core names the topic script and the commands", code == 0 and " script" in text
          and "storyboard" in text, text[-400:])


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
            test_shot()
            test_shot_list()
            test_accept()
            test_build(work)
            test_brief(work)
            test_help()
        finally:
            os.chdir(HERE)
            stop(process)
            reader.join(10)
        test_output(lines)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
