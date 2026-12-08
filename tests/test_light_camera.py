"""Tests for light and camera (wave 8): lights(), aim(), focus(), turntable(), follow(),
exposure() and frame(frames="all").

    python3 tests/test_light_camera.py /path/to/blender       # or a Python with the bpy module

Starts one headless Blender and drives it through client.py, the way an agent does. Light is
judged by small Cycles renders (the mean brightness of the picture), motion by where things are
at each frame.
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import blender_path, check, finish, start, stop  # noqa: E402
from test_helpers import close, get, new_scene  # noqa: E402
from test_qc import cli  # noqa: E402

# The mean brightness of the picture, rendered small with Cycles.
BRIGHTNESS = '''
import numpy as np
path = os.path.join(os.getcwd(), "bright.png")
scene = bpy.context.scene
scene.render.filepath = path
bpy.ops.render.render(write_still=True)
px = aif_pixels(path)[:, :, :3]
result = round(float((px @ np.array([0.2126, 0.7152, 0.0722], np.float32)).mean()), 3)
'''

# A grey ball of the given size on a ground, a camera that frames it, no light at all.
BALL = '''
size = {size}
add("plane", pbr("Ground", "#808080", 0.8), "Ground", size=size * 20)
add("sphere", pbr("Ball", "#b0b0b0", 0.5), "Ball", loc=(0, 0, size), radius=size)
world("#000000", 0)
camera((0, -size * 6, size * 2.5), bpy.data.objects["Ball"])
frame("Ball", margin=0.25)
render_setup(48, 48, engine="CYCLES", samples=4)
'''


def brightness():
    return get(BRIGHTNESS)


def test_lights():
    found = {}
    for size in (0.1, 10.0):
        new_scene()
        get(BALL.format(size=size))
        dark = brightness()
        made = get('result = [ob.name for ob in lights("studio", "Ball")]')
        found[size] = (dark, made, brightness())
    small, big = found[0.1], found[10.0]
    check("lights('studio'): key, fill and rim, aimed at the subject",
          small[1] == ["Key", "Fill", "Rim"], str(small[1]))
    check("a subject of 10 cm and one of 10 m are lit about as bright: the rig scales with it",
          all(isinstance(f[2], float) and 0.15 < f[2] < 0.75 for f in (small, big)) and
          abs(small[2] - big[2]) < 0.12 and small[0] < 0.02,
          "dark {}, lit 10 cm {}, lit 10 m {}".format(small[0], small[2], big[2]))
    found = get('lights("studio", "Ball")\nresult = sorted(ob.name for ob in bpy.data.objects '
                'if ob.type == "LIGHT")')
    check("lights() again replaces its lights: no Key.001", found == ["Fill", "Key", "Rim"],
          str(found))
    found = get('ball = bpy.data.objects["Ball"]\nkey_ = bpy.data.objects["Key"]\n'
                'd = (ball.matrix_world.translation - key_.matrix_world.translation).normalized()\n'
                'result = round((key_.matrix_world.to_3x3() @ Vector((0, 0, -1))).dot(d), 4)')
    check("the key light looks at the ball", isinstance(found, float) and found > 0.999,
          str(found))
    for style in ("product", "outdoor", "night"):
        new_scene()
        get(BALL.format(size=1.0))
        get('lights({!r}, "Ball")'.format(style))
        lit = brightness()
        check("lights({!r}): the ball is lit, not black, not blown out".format(style),
              isinstance(lit, float) and 0.03 < lit < 0.8, str(lit))
    code, text = cli("run", "--quiet", "-c", 'lights("disco")')
    check("a style that is not there: one line with those there are",
          code == 1 and "no style 'disco', use: studio product outdoor night" in text,
          text.strip()[-100:])


def test_aim_and_focus():
    new_scene()
    found = get('lamp = light("SPOT", "Spot", 500, loc=(3, -2, 4))\n'
                'add("cube", pbr("Box", "#ffffff"), "Box", loc=(-1, 2, 0.5))\n'
                'aim(lamp, bpy.data.objects["Box"])\n'
                'd = (Vector((-1, 2, 0.5)) - lamp.matrix_world.translation).normalized()\n'
                'result = round((lamp.matrix_world.to_3x3() @ Vector((0, 0, -1))).dot(d), 4)')
    check("aim(light, object): its -Z points at the object", found == 1.0, str(found))
    found = get('cam = camera((0, -8, 2), (0, 0, 0))\naim(cam, (4, 0, 0))\n'
                'bpy.context.view_layer.update()\n'
                'd = (Vector((4, 0, 0)) - cam.matrix_world.translation).normalized()\n'
                'result = [round((cam.matrix_world.to_3x3() @ Vector((0, 0, -1))).dot(d), 4), '
                'list(bpy.data.objects["Camera Target"].location)]')
    check("aim() of a camera that tracks a target moves the target there",
          isinstance(found, list) and found[0] == 1.0 and close(found[1], (4, 0, 0)), str(found))
    found = get('cam = focus(target="Box", fstop=1.4)\n'
                'result = [cam.data.dof.use_dof, cam.data.dof.focus_object.name, '
                'cam.data.dof.aperture_fstop]')
    check("focus(target=object): depth of field on, sharp at the object, the f-stop set",
          found == [True, "Box", 1.4], str(found))
    found = get('cam = focus(target=5)\nresult = [cam.data.dof.focus_object, '
                'cam.data.dof.focus_distance]')
    check("focus(target=5): sharp at 5 m", found == [None, 5.0], str(found))
    found = get('result = focus(fstop=None).data.dof.use_dof')
    check("focus(fstop=None) turns it off", found is False, str(found))


def test_turntable():
    new_scene(24)
    found = get('add("monkey", pbr("Head", "#c0a080"), "Head", loc=(1, 2, 1))\n'
                'cam = turntable("Head")\nscene = bpy.context.scene\nc = Vector((1, 2, 1))\n'
                'out = []\n'
                'for f in (1, 7, 13, 24):\n'
                '    scene.frame_set(f)\n'
                '    p = cam.matrix_world.translation\n'
                '    out.append([round((p - c).length, 3), round(math.degrees(math.atan2('
                'p.y - c.y, p.x - c.x)), 1)])\n'
                'scene.frame_set(1)\nresult = out')
    distances = [d for d, _a in found] if isinstance(found, list) else []
    angles = [a for _d, a in found] if isinstance(found, list) else []
    steps = [(angles[i + 1] - angles[i]) % 360 for i in range(len(angles) - 1)]
    check("turntable(): the camera goes around the subject at one distance",
          len(distances) == 4 and max(distances) - min(distances) < 0.01, str(found))
    check("at the same speed, and the last frame is not the first again (a clean loop)",
          len(steps) == 3 and abs(steps[0] - 90) < 1 and abs(steps[1] - 90) < 1 and
          abs(steps[2] - 165) < 1, str(steps))
    code, text = cli("check")
    check("the quality gate finds nothing: the head stays in view all the way round",
          code == 0 and "leaves-view" not in text and "cut-off" not in text, text.strip())


def test_follow():
    new_scene(20)
    found = get('curve("Road", [(0, 0, 0), (4, 0, 0), (4, 4, 0), (8, 4, 0)], smooth=False)\n'
                'car = add("cube", pbr("Car", "#d03030"), "Car", size=0.5)\n'
                'follow(car, "Road")\nscene = bpy.context.scene\nout = []\n'
                'for f in (1, 20):\n'
                '    scene.frame_set(f)\n'
                '    out.append([round(v, 2) for v in car.matrix_world.translation])\n'
                'scene.frame_set(1)\nresult = out')
    check("follow(ob, curve): at the first frame at the start of the curve, at the last at its end",
          isinstance(found, list) and close(found[0], (0, 0, 0), 0.05) and
          close(found[1], (8, 4, 0), 0.05), str(found))
    code, text = cli("run", "--quiet", "-c", 'follow(bpy.data.objects["Car"], "Car")')
    check("follow() along something that is no curve: one line",
          code == 1 and "Car is no curve: make one with curve(...)" in text, text.strip()[-80:])


def test_exposure():
    new_scene()
    get(BALL.format(size=1.0))
    get('light("SUN", "Dim", 0.15, rot=(40, 0, 30))')
    before = brightness()
    stops = get('result = round(exposure(0.45), 2)')
    after = brightness()
    check("exposure(): a dim scene is brought to a mean brightness of about 0.45",
          isinstance(before, float) and before < 0.2 and isinstance(after, float) and
          0.35 < after < 0.55 and isinstance(stops, float) and stops > 0,
          "before {}, after {} with {} stops".format(before, after, stops))
    found = get('scene = bpy.context.scene\nresult = [scene.render.resolution_percentage, '
                'scene.render.filepath.endswith("bright.png")]')
    check("and it puts the render size and output path back", found == [100, True], str(found))
    get('world("#000000", 0)\nfor ob in [o for o in bpy.data.objects if o.type == "LIGHT"]:\n'
        '    bpy.data.objects.remove(ob)')
    code, text = cli("run", "--quiet", "-c", "exposure()")
    check("exposure() of a black picture: one line that says to add light, exposure kept",
          code == 1 and "too little light to expose" in text and
          get("result = round(bpy.context.scene.view_settings.exposure, 2)") == stops,
          text.strip()[-120:])


def test_frame_all():
    new_scene(20)
    found = get('add("sphere", pbr("Ball", "#3070d0"), "Ball", loc=(-6, 0, 1))\n'
                'key(bpy.data.objects["Ball"], 1, location=(-6, 0, 1))\n'
                'key(bpy.data.objects["Ball"], 20, location=(6, 0, 1))\n'
                'camera((0, -6, 2), (0, 0, 1))\nbpy.context.scene.frame_set(10)\n'
                'frame("Ball")\nresult = round(bpy.data.objects["Camera"].location.y, 2)')
    code, text = cli("check")
    check("frame() at one frame: the ball leaves the picture at the ends (the gate says so)",
          "leaves-view" in text or "cut-off" in text, "camera y {}; {}".format(found, text.strip()))
    found = get('frame("Ball", frames="all")\nresult = round(bpy.data.objects["Camera"].location.y, 2)')
    code, text = cli("check")
    check("frame(frames='all'): the ball stays in the picture from the first to the last frame",
          code == 0 and "leaves-view" not in text and "cut-off" not in text,
          "camera y {}; {}".format(found, text.strip()))


def test_help():
    code, text = cli("help", "camera")
    check("help camera: aim, focus, turntable, follow and frame with frames",
          code == 0 and all("\n  {:s}(".format(n) in text for n in (
              "aim", "focus", "turntable", "follow")) and 'frames=None' in text, text[:200])
    code, text = cli("help", "light")
    check("help light: lights()", code == 0 and "\n  lights(" in text, text[:200])
    code, text = cli("help", "shots")
    check("help shots: exposure()", code == 0 and "\n  exposure(" in text, text[:200])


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
            for test in (test_lights, test_aim_and_focus, test_turntable, test_follow,
                         test_exposure, test_frame_all, test_help):
                test()
        finally:
            os.chdir(HERE)
            stop(process)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
