"""Tests for `critique`: the composition of the camera's picture judged by rules of thumb.

A framed, lit subject has nothing to fix; each scene below breaks one rule and gets the "-"
line of it, with the fix, and a lower score.

    python3 tests/test_critique.py /path/to/blender       # or a Python with the bpy module
"""
import os
import re
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import blender_path, check, finish, start, stop  # noqa: E402
from test_helpers import get  # noqa: E402
from test_qc import cli  # noqa: E402

NEW = "bpy.ops.wm.read_homefile(use_factory_startup=True)"
BASE = '''clear(24)
render_setup(320, 180, samples=4, engine="CYCLES")
world("#9aa3ad", 0.8)
light("SUN", "Sun", 3, rot=(50, 0, 30))
add("plane", pbr("Floor", "#5a5048"), "Ground", size=60)
'''
BOX = 'box = add("cube", pbr("Red", "#c0392b"), "Box", loc=(0, 0, 1))\n'
FRAMED = BOX + 'camera((5, -7, 3), (0, 0, 1))\nframe(["Box"], margin=0.3)\n'
FLAT = ('clear(24)\nrender_setup(320, 180, samples=4, engine="CYCLES")\nworld("#9aa3ad", 1)\n'
        'add("plane", flat("Floor", "#9aa3ad"), "Ground", size=60)\n')

# name: (scene, the "-" line it has to get, or None for none)
SCENES = {
    "good": (BASE + FRAMED, None),
    "small": (BASE + BOX + 'camera((30, -40, 12), (0, 0, 1))\n',
              "- the subjects fill 0.4"),
    "cramped": (BASE + BOX + 'camera((1.5, -2.2, 1.5), (0, 0, 1))\n',
                "- the subjects fill 98"),
    "tilted": (BASE + FRAMED + 'cam = bpy.context.scene.camera\ncam.constraints.clear()\n'
               'cam.rotation_mode = "XYZ"\n'
               'cam.rotation_euler = (math.radians(72), math.radians(8), math.radians(35))\n',
               "- the horizon leans -8 degrees: aim() the camera again"),
    "dark": (BASE.replace('world("#9aa3ad", 0.8)', 'world("#000000", 0)').replace(
        '"Sun", 3', '"Sun", 0.02') + FRAMED, "- dark: the subjects 0"),
    "aside": (BASE + FRAMED + 'bpy.data.objects["Camera Target"].location.x += 3.6\n',
              "- the subjects sit at x 0.2"),
    "blend": (FLAT + 'add("cube", flat("Gray", "#9aa3ad"), "Box", loc=(0, 0, 1))\n'
              'camera((5, -7, 3), (0, 0, 1))\nframe(["Box"], margin=0.3)\n',
              # 0.63 in Blender 5, 0.64 in 4.x: a pattern (^...).
              r"^- the subjects \(0\.6\d\) hardly stand out from around them \(0\.6\d\)"),
    "room": (BASE + BOX + 'key(box, 1, location=(2.5, 0, 1))\nkey(box, 24, location=(4.5, 0, 1))\n'
             'camera((0, -14, 2), (0, 0, 1), lens=40)\n',
             "- no room ahead: the subjects move right but 1"),
    "headroom": (BASE + 'add("cube", pbr("Red", "#c0392b"), "Box", loc=(0, 0, 1), '
                 'scale=(1, 1, 2.5))\ncamera((6, -8, 1.0), (0, 0, -0.6), lens=45)\n',
                 "- no headroom: the top touches the edge"),
    "balance": ('clear(24)\nrender_setup(320, 180, samples=4, engine="CYCLES")\n'
                'world("#20242a", 1)\nlight("SUN", "Sun", 3, rot=(50, 0, 30))\n' + BOX +
                'camera((0, -9, 1), (0, 0, 1))\n'
                'bpy.data.objects["Camera Target"].location.x += 3.2\n',
                "- the detail sits on the left"),
}


def critique(scene, *more):
    get(NEW)
    get(scene)
    code, text = cli("critique", "--frame", "12", *more)
    return code, text.strip().splitlines()


def test_scenes():
    scores = {}
    for name, (scene, wanted) in SCENES.items():
        code, lines = critique(scene)
        head = re.fullmatch(r"composition (\d+)/10 at frame 12 \(320x180\): (.*)", lines[0]
                            if lines else "")
        scores[name] = int(head.group(1)) if head else None
        fixes = [line for line in lines[1:] if line.startswith("- ")]
        if wanted is None:
            check("a framed, lit subject: 10/10, nothing to fix, the rest as + and ~ lines",
                  code == 0 and head and head.group(2) == "nothing to fix" and not fixes and
                  all(line[:2] in ("+ ", "~ ") for line in lines[1:]), "\n".join(lines))
        else:
            check("{:s}: {:s}".format(name, wanted), code == 0 and head and
                  any(re.match(wanted, line) if wanted.startswith("^") else
                      line.startswith(wanted) for line in fixes) and
                  head.group(2) == "{:d} to fix".format(len(fixes)), "\n".join(lines))
    check("each broken rule costs score: all under 10, the good one 10",
          scores.pop("good") == 10 and all(s is not None and s < 10 for s in scores.values()),
          str(scores))


def test_lines():
    code, lines = critique(BASE + FRAMED)
    check("lines in order: what to fix, notes, what holds", [l[:2] for l in lines[1:]] ==
          sorted([l[:2] for l in lines[1:]], key=lambda s: {"- ": 0, "~ ": 1, "+ ": 2}[s]),
          "\n".join(lines))
    check("a low key picture with lit subjects is a note, not a fault",
          critique(BASE.replace('world("#9aa3ad", 0.8)', 'world("#000000", 0)') + FRAMED)[1][0]
          .endswith("nothing to fix"), "")
    critique(BASE + FRAMED)
    code, text = cli("look", "out/framed.jpg", "--frame", "12", "--width", "240")
    code, from_file = cli("critique", "out/framed.jpg", "--frame", "12")
    check("critique FILE judges that picture, with the scene for where the subjects are",
          code == 0 and from_file.startswith("composition 10/10 at frame 12 (240x135): "),
          text + from_file)
    code, text = cli("critique", "out/nothing.jpg")
    check("a file that is not there: one line", code == 1 and text == "No file out/nothing.jpg\n",
          text)
    get("bpy.context.scene.camera = None")
    code, text = cli("critique")
    check("no camera: one line that says how to make one",
          code == 1 and text.strip().endswith("RuntimeError: no camera: make one with "
                                              "camera(...)"), text)
    now = get("result = bpy.context.scene.frame_current")
    check("the frame is put back afterwards", now == 1, str(now))
    code, text = cli("help", "critique")
    check("help critique says what it judges", code == 0 and "critique [FILE]" in text and
          "headroom" in text, text)


def main():
    blender = blender_path()
    with tempfile.TemporaryDirectory() as directory:
        os.chmod(directory, 0o700)
        os.environ.update(BLENDER_AI_FIRST_DIR=directory, BLENDER_AI_FIRST_PORT="0")
        process, _session = start(blender, directory)
        work = os.path.join(directory, "work")
        os.makedirs(os.path.join(work, "out"))
        os.chdir(work)
        try:
            test_scenes()
            test_lines()
        finally:
            os.chdir(HERE)
            stop(process)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
