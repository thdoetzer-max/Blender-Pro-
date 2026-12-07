"""Tests for animation (wave 9): fcurves(), keys(), loop(), shake(), the track command and the
quality checks motion-ends and keys-outside.

    python3 tests/test_animation.py /path/to/blender       # or a Python with the bpy module

Starts one headless Blender and drives it through client.py, the way an agent does. Motion is
checked by where things are at each frame, no picture is rendered.
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import blender_path, check, finish, start, stop  # noqa: E402
from test_helpers import close, get, new_scene  # noqa: E402
from test_qc import cli  # noqa: E402

# A ball that rises from z 0 to 4 over frames 1-24, seen by a camera.
BALL = '''
ball = add("sphere", pbr("Ball", "#3070d0"), "Ball", loc=(0, 0, 1))
key(ball, 1, location=(0, 0, 1))
key(ball, 24, location=(0, 0, 5))
add("plane", pbr("Ground", "#808080"), "Ground", size=40)
camera((0, -14, 4), (0, 0, 3))
light("SUN", "Sun", 3, rot=(40, 0, 30))
'''

# z of the ball at the given frames.
AT = '''
scene = bpy.context.scene
out = []
for f in {frames}:
    scene.frame_set(f)
    out.append(round(bpy.data.objects["Ball"].matrix_world.translation.{axis}, 3))
scene.frame_set(1)
result = out
'''


def at(frames, axis="z"):
    return get(AT.format(frames=list(frames), axis=axis))


def gate():
    code, text = cli("check")
    return code, sorted(line.split(":")[0] for line in text.splitlines() if line.strip())


def test_fcurves():
    new_scene(24)
    get(BALL)
    found = get('result = [(c.data_path, c.array_index) for c in fcurves(bpy.data.objects["Ball"])]')
    check("fcurves(ob): the curves of its keys in Blender 5's channelbags, no AttributeError",
          found == [["location", 0], ["location", 1], ["location", 2]], str(found))
    found = get('ob = bpy.data.objects["Ball"]\nkey(ob, 10, location_z=3)\n'
                'result = [len(fcurves(ob, "location")), len(fcurves(ob, "location[2]")), '
                'len(fcurves(ob, "scale")), keys(ob), keys(ob, "location[0]")]')
    check("fcurves(ob, path) and keys(ob): filtered by path, the frames of the keys",
          found == [3, 1, 0, [1, 10, 24], [1, 24]], str(found))
    found = get('lamp = light("POINT", "Lamp", 100)\nkey(lamp, 5, energy=500)\n'
                'result = [c.data_path for c in fcurves(lamp, "data.energy")] + [keys(lamp)]')
    check("the keys of ob.data too: data.energy", found == ["energy", [5]], str(found))


def test_loop():
    new_scene(96)
    get(BALL)
    plain = at([12, 36])
    get('loop(bpy.data.objects["Ball"])')
    looped = at([12, 36, 60])
    # Keys at 1 and 24: a round is 23 frames, frame 36 is frame 13 again, frame 60 frame 14.
    check("loop(): after its last key the motion starts again (frame 36 is like frame 13)",
          isinstance(plain, list) and close(plain, (1 + 4 * 11 / 23, 5.0), 0.01) and
          isinstance(looped, list) and close(looped, (1 + 4 * 11 / 23, 1 + 4 * 12 / 23,
                                                      1 + 4 * 13 / 23), 0.01),
          "without {}, with {}".format(plain, looped))
    get('loop(bpy.data.objects["Ball"], mode="MIRROR")')
    mirrored = at([24, 30, 47])
    check("mode='MIRROR': there and back, frame 30 is on the way down",
          isinstance(mirrored, list) and abs(mirrored[0] - 5) < 0.01 and mirrored[1] < 5 and
          abs(mirrored[2] - 1) < 0.05, str(mirrored))
    found = get('loop(bpy.data.objects["Ball"], offset=True)\n'
                'result = [m.mode_after for c in fcurves(bpy.data.objects["Ball"]) '
                'for m in c.modifiers]')
    check("again it sets the one Cycles modifier anew, offset: each round goes on",
          found == ["REPEAT_OFFSET"] * 3, str(found))
    code, text = cli("run", "--quiet", "-c", 'loop(bpy.data.objects["Ground"])')
    check("loop() of something without keys: one line that says to key it first",
          code == 1 and "Ground has no keys: key it first" in text, text.strip()[-90:])


def test_shake():
    new_scene(48)
    get('cam = camera((0, -10, 2), (0, 0, 1))\nbpy.data.objects["Camera"].constraints.clear()\n'
        'cam.rotation_euler = (1.4, 0, 0)')
    found = get('cam = bpy.data.objects["Camera"]\nshake(cam, 0.2, scale=6)\n'
                'scene = bpy.context.scene\nout = []\nfor f in range(1, 49, 3):\n'
                '    scene.frame_set(f)\n    out.append(round(cam.location.x, 4))\n'
                'scene.frame_set(1)\nresult = out')
    spread = max(found) - min(found) if isinstance(found, list) else 0
    check("shake(cam): the camera wanders around where it stood, about as far as asked",
          isinstance(found, list) and 0.05 < spread < 1.0 and abs(sum(found) / len(found)) < 0.2,
          "x from {} to {}".format(min(found or [0]), max(found or [0])))
    found = get('cam = bpy.data.objects["Camera"]\nshake(cam, 0.2, scale=6)\n'
                'result = sum(len(c.modifiers) for c in fcurves(cam))')
    check("shake() again sets its noise anew, none stacks up", found == 3, str(found))
    found = get('cam = bpy.data.objects["Camera"]\nshake(cam, 2, path="rotation_euler")\n'
                'n = fcurves(cam, "rotation_euler")[0].modifiers[0]\nresult = round(n.strength, 4)')
    check("on rotation_euler the strength is in degrees", found == round(2 * 2 * 3.14159265 / 180, 4),
          str(found))


def test_track():
    new_scene(24)
    get(BALL)
    code, text = cli("track", "Ball", "--step", "23")
    lines = text.strip().split("\n") + ["", "", ""]
    check("track NAME: x y z, the lowest point and the speed at each frame, in a few lines",
          code == 0 and lines[0] == "Ball: frame x y z bottom speed" and
          len(lines[2].split()) == 6 and
          lines[1].split() == ["1", "0", "0", "1", "0"] and
          lines[2].split()[:5] == ["24", "0", "0", "5", "4"] and
          abs(float(lines[2].split()[5]) - 4 / (23 / 24)) < 0.05, text.strip())
    code, text = cli("track", "Ball")
    check("by default about 12 frames of the range, the last one too",
          code == 0 and 10 <= len(text.strip().split("\n")) <= 15 and
          text.strip().split("\n")[-1].split()[0] == "24", str(len(text.split("\n"))))
    code, text = cli("track", "Bal")
    check("track of a name that is not there: one line with the names that come close",
          code == 1 and text.strip() == "no object Bal, close: Ball", text.strip())
    found = get("result = bpy.context.scene.frame_current")
    check("track puts the frame back", found == 1, str(found))


def test_checks():
    new_scene(96)
    get(BALL)
    check("keys over a quarter of a long film: W motion-ends", gate() == (0, ["W motion-ends"]),
          str(gate()))
    get('loop(bpy.data.objects["Ball"])')
    check("the same keys looped: they go on, nothing to say", gate() == (0, []), str(gate()))
    new_scene(24)
    get(BALL + 'ob = bpy.data.objects["Ball"]\nob.animation_data_clear()\n'
        'key(ob, 40, location=(0, 0, 1))\nkey(ob, 60, location=(0, 0, 5))')
    found = gate()
    check("keys only after the last frame: W keys-outside, the motion is never seen",
          found[1] == ["W keys-outside", "W no-animation"] or found[1] == ["W keys-outside"],
          str(found))
    new_scene(24)
    get(BALL)
    check("keys over the whole film: nothing", gate() == (0, []), str(gate()))


def test_help():
    code, text = cli("help", "animation")
    check("help animation: keys, fcurves, loop, shake, track",
          code == 0 and all(word in text for word in (
              "\n  keys(", "\n  fcurves(", "\n  loop(", "\n  shake(", "\n  track NAME")),
          text[:200])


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
            for test in (test_fcurves, test_loop, test_shake, test_track, test_checks, test_help):
                test()
        finally:
            os.chdir(HERE)
            stop(process)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
