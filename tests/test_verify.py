"""Tests for verification by numbers (wave 15): visible, imgstats, diff, measure, and the quality
checks light-inside, size-outlier and clip.

    python3 tests/test_verify.py /path/to/blender       # or a Python with the bpy module

Starts one headless Blender and drives it through client.py, the way an agent does.
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import blender_path, check, finish, start, stop  # noqa: E402
from test_helpers import get, new_scene  # noqa: E402
from test_qc import cli  # noqa: E402

# A wall in front of a box, a ball beside them, on a ground, seen from the front.
SCENE = '''
add("plane", pbr("Ground", "#808080"), "Ground", size=40)
add("cube", pbr("Wall", "#c0c0c0"), "Wall", loc=(-1.5, 0, 1.5), scale=(1.2, 0.1, 1.5))
add("cube", pbr("Box", "#d03030"), "Box", loc=(-1.5, 3, 0.5), scale=(0.5, 0.5, 0.5))
add("sphere", pbr("Ball", "#3070d0"), "Ball", loc=(2, 0, 1))
camera((0, -10, 1.5), (0, 0, 1))
light("SUN", "Sun", 3, rot=(40, 0, 30))
render_setup(160, 90, samples=4, engine="CYCLES")
'''


def gate():
    code, text = cli("check")
    return code, sorted(line.split(":")[0] for line in text.splitlines() if line.strip())


def test_visible():
    new_scene()
    get(SCENE)
    code, text = cli("visible")
    parts = dict(part.rsplit(" ", 1) for part in text.split(";")[0].split(", ")) \
        if code == 0 else {}
    check("visible: each object's share of the picture, in one line",
          code == 0 and {"Ground", "Wall", "Ball"} <= set(parts) and
          all(value.endswith("%") for value in parts.values()), text.strip())
    check("the box behind the wall is named as hidden", "hidden behind others: Box" in text,
          text.strip())
    found = get('scene = bpy.context.scene\nresult = [scene.render.engine, '
                'scene.render.film_transparent, list(bpy.data.objects["Ball"].color)]')
    check("visible puts the engine, the film and the object colors back",
          found == ["CYCLES", False, [1.0, 1.0, 1.0, 1.0]], str(found))
    code, text = cli("stats")
    check("visible costs no picture", code == 0 and " 0 pictures" in text, text.strip())


def test_imgstats_and_diff():
    cli("still", "out/a.png")
    code, text = cli("imgstats", "out/a.png")
    check("imgstats FILE: size, brightness, contrast, white, black, saturation in one line",
          code == 0 and text.startswith("160x90: brightness ") and "contrast" in text and
          "% white" in text and "saturation" in text, text.strip())
    get('bpy.data.objects["Ball"].location.x = -3')
    cli("still", "out/b.png")
    code, text = cli("diff", "out/a.png", "out/b.png", "--out", "out/change.png")
    check("diff A B: how much changed and where, in one line, the picture of the change written",
          code == 0 and "% of the pixels changed" in text and " at x " in text and
          os.path.isfile("out/change.png"), text.strip())
    code, text = cli("diff", "out/a.png", "out/a.png")
    check("the same picture twice: said so", code == 0 and text.startswith("the same picture"),
          text.strip())
    code, text = cli("imgstats", "out/none.png")
    check("a picture that is not there: one line", code == 1 and "No file out/none.png" in text,
          text.strip())


def test_measure():
    get('bpy.data.objects["Ball"].location.x = 2')
    code, text = cli("measure", "Box", "Ball")
    check("measure A B: per axis gap or overlap and the middles' distance",
          code == 0 and text.startswith("Box to Ball: x gap") and "middles" in text, text.strip())
    get('add("cube", pbr("Lid", "#ffffff"), "Lid", loc=(-1.5, 3, 1.3), scale=(0.5, 0.5, 0.1))')
    code, text = cli("measure", "Box", "Lid")
    check("a lid over the box: overlap in x and y, the gap in z, the lid above",
          code == 0 and "x overlap 1" in text and "y overlap 1" in text and
          "z gap 0.2 (Lid above)" in text, text.strip())
    code, text = cli("measure", "Box", "Bal")
    check("a name that is not there: one line with the names that come close",
          code == 1 and "no object Bal, close: Ball" in text, text.strip()[-60:])


def test_checks():
    new_scene()
    get(SCENE)
    check("the clean scene: nothing", gate() == (0, []), str(gate()))
    get('light("POINT", "Bulb", 100, loc=(-1.5, 3, 0.5))')
    check("a point light inside the box: W light-inside", "W light-inside" in gate()[1],
          str(gate()))
    get('bpy.data.objects.remove(bpy.data.objects["Bulb"])\n'
        'add("cube", pbr("Tree", "#30a030"), "Tree", loc=(4, 10, 1), scale=(2000, 2000, 2000))')
    check("an object 4000 m big next to ones of 1 to 3 m: W size-outlier",
          "W size-outlier" in gate()[1], str(gate()))
    # New cameras see 1000 m in Blender 5: a clip end of 80 m cuts a tower from 70 to 110 m.
    get('bpy.data.objects.remove(bpy.data.objects["Tree"])\n'
        'add("cube", pbr("Tower", "#a0a0a0"), "Tower", loc=(0, 90, 1), scale=(2, 20, 2))\n'
        'bpy.data.objects["Camera"].data.clip_end = 80')
    check("an object reaching past the camera's clip end: W clip", "W clip" in gate()[1],
          str(gate()))
    get('bpy.data.objects["Camera"].data.clip_end = 500')
    check("the clip end moved past it: no clip", "W clip" not in gate()[1], str(gate()))


def test_help():
    code, text = cli("help", "check")
    check("help check: visible, imgstats, diff, measure",
          code == 0 and all(w in text for w in ("\n  visible", "\n  imgstats FILE",
                                                 "\n  diff A B", "\n  measure A B")), text[:200])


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
            for test in (test_visible, test_imgstats_and_diff, test_measure, test_checks,
                         test_help):
                test()
        finally:
            os.chdir(HERE)
            stop(process)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
