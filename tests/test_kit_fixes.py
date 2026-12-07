"""Tests for kit.py on Blender 5: output formats, video and sheet frames, sizes, key() paths,
world positions, and helpers given unusual but valid input.

    python3 tests/test_kit_fixes.py /path/to/blender       # or a Python with the bpy module

Starts one headless AI-first Blender and drives it through client.py, the way an agent does.
Every check here failed before the fix it is named after. Renders use Workbench: fast.
"""
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import blender_path, check, finish, start, stop  # noqa: E402
from test_commands import cli  # noqa: E402
from test_kit import collect, test_output  # noqa: E402
from test_qc import NEW_FILE  # noqa: E402

# A ball that moves over a ground in 6 frames, small and fast to render.
SCENE = '''
clear(6)
add("plane", flat("Ground", "#406040"), "Ground", scale=(20, 20, 1))
ball = add("sphere", flat("Red", "#d04030"), "Ball", loc=(0, 0, 1))
key(ball, 1, location=(-2, 0, 1)); key(ball, 6, location=(2, 0, 1))
camera((0, -8, 3), (0, 0, 1))
render_setup(320, 180, engine="WORKBENCH")
'''

# Size, frames and frame rate of a video, read by Blender.
VIDEO = '''
clip = bpy.data.movieclips.load({path!r})
result = [list(clip.size), clip.frame_duration, round(clip.fps, 2)]
bpy.data.movieclips.remove(clip)
'''

# The output format of the scene, which look changes for a while.
FORMAT = '''
image = bpy.context.scene.render.image_settings
result = [getattr(image, "media_type", "IMAGE"), image.file_format,
          bpy.context.scene.render.filepath]
'''

# The scene writes a video: Blender 5 has a media type for it, 4.x the file format only.
TO_VIDEO = '''if hasattr(image, "media_type"):
    image.media_type = "VIDEO"
else:
    image.file_format = "FFMPEG"'''
TO_PNG = '''if hasattr(image, "media_type"):
    image.media_type = "IMAGE"
image.file_format = "PNG"'''

# A Blender whose list of engines names another EEVEE than the one it takes, as the list of a
# headless Blender 5 names one engine only, whatever there is.
FAKE_ENGINES = '''
import types
real = _aif["bpy"]
class Wrap:
    def __init__(self, inner, **names):
        self.inner, self.names = inner, names
    def __getattr__(self, name):
        return self.names[name] if name in self.names else getattr(self.inner, name)
# Another name than that of this Blender: 5 takes BLENDER_EEVEE, 4.x BLENDER_EEVEE_NEXT.
other = "BLENDER_EEVEE_NEXT" if real.app.version >= (5, 0, 0) else "BLENDER_EEVEE"
listed = types.SimpleNamespace(identifier=other, name="EEVEE")
engine = types.SimpleNamespace(enum_items=[listed])
settings = types.SimpleNamespace(bl_rna=types.SimpleNamespace(properties={"engine": engine}))
_aif["bpy"] = Wrap(real, types=Wrap(real.types, RenderSettings=settings))
try:
    result = [render_setup(320, 180, engine="WORKBENCH"), render_setup(320, 180, engine="EEVEE")]
finally:
    _aif["bpy"] = real
'''


def get(code):
    """The result of the code, or "ERROR: ..." with what went wrong."""
    exit_code, text = cli("run", "--quiet", "-c", code)
    if exit_code:
        return "ERROR: " + text.strip().replace("\n", " | ")
    try:
        return json.loads(text) if text.strip() else None
    except ValueError:
        return "ERROR: not a value: " + text[:200]


def short(text):
    return str(text).strip().replace("\n", " | ")


def close(a, b, tolerance=1e-3):
    try:
        return all(abs(x - y) < tolerance for x, y in zip(a, b, strict=True))
    except (TypeError, ValueError):
        return False


def new_scene(code=SCENE):
    get(NEW_FILE)
    result = get(code)
    if isinstance(result, str) and result.startswith("ERROR"):
        print(result)


def video(path):
    return get(VIDEO.format(path=os.path.abspath(path)))


def test_look_formats():
    """B2: look renders a PNG of its own whatever the scene writes, and puts the format back."""
    new_scene()
    for kind, setting in (("JPEG", "image.file_format = 'JPEG'"),
                          ("OPEN_EXR", "image.file_format = 'OPEN_EXR'"), ("VIDEO", TO_VIDEO)):
        before = get("image = bpy.context.scene.render.image_settings\n" + setting + "\n" +
                     FORMAT)
        code, text = cli("look", "format.jpg", "--fast", "--width", "160")
        after = get(FORMAT)
        check("look works when the scene writes {:s} and puts that back".format(kind),
              code == 0 and text == "format.jpg 160x90\n" and after == before,
              "%s; %s -> %s" % (short(text), before, after))
        get("image = bpy.context.scene.render.image_settings\n" + TO_PNG)


def test_video_size():
    """B3: the video has the size of its frames, also at a resolution_percentage."""
    new_scene()
    get("bpy.context.scene.render.resolution_percentage = 50")
    cli("render", "half")
    code, text = cli("video", "half", "half.mp4")
    found = video("half.mp4")
    check("a video of frames rendered at 50 % has the size of the frames",
          code == 0 and isinstance(found, list) and found[0] == [160, 90] and found[1] == 6,
          "%s; %s" % (short(text), found))
    get("bpy.context.scene.render.resolution_percentage = 100")


def test_even_sizes():
    """B4: odd sizes are made even before rendering, and video says so in one line."""
    new_scene()
    size = get('render_setup(161, 91, engine="WORKBENCH")\nrender = bpy.context.scene.render\n'
               'result = [render.resolution_x, render.resolution_y]')
    check("render_setup rounds an odd width and height up to even", size == [162, 92], str(size))
    get("render = bpy.context.scene.render\nrender.resolution_x, render.resolution_y = 161, 91\n"
        "bpy.context.scene.frame_end = 2")
    cli("render", "odd")
    code, text = cli("video", "odd", "odd.mp4")
    check("video of odd frames: one line that names their size and the way out",
          code == 1 and text == "RuntimeError: frames are 161x91, a video needs an even width "
          "and height: render_setup() rounds them\n" and not os.path.exists("odd.mp4"),
          short(text))


def test_stale_frames():
    """B5: video and sheet take the frames of the scene's range only, by their numbers."""
    new_scene()
    get("render_setup(160, 90, engine='WORKBENCH')")
    cli("render", "stale")
    get("bpy.context.scene.frame_end = 3")
    cli("render", "stale")
    shutil.copy(os.path.join("stale", "0001.png"), os.path.join("stale", "look.png"))
    code, text = cli("video", "stale", "stale.mp4")
    found = video("stale.mp4")
    check("video after a shorter render again: the 3 frames of the scene, not the 6 of before "
          "and no other picture", code == 0 and text == "stale.mp4, 3 frames\n" and
          isinstance(found, list) and found[1] == 3, "%s; %s" % (short(text), found))
    code, text = cli("sheet", "stale", "stale.jpg", "--width", "160")
    check("so does sheet: 3 frames in a row", code == 0 and text == "stale.jpg 480x90\n",
          short(text))
    get("bpy.context.scene.frame_end = 6")


def test_no_upsampling():
    """B14: look, sheet and preview are never wider than the render, the size says so."""
    new_scene()
    get("render_setup(160, 90, engine='WORKBENCH')\nbpy.context.scene.frame_end = 3")
    code, text = cli("look", "wide.jpg", "--width", "640", "--fast")
    check("look --width 640 of a render 160 wide gives the 160 pixels there are",
          code == 0 and text == "wide.jpg 160x90\n", short(text))
    cli("render", "three")
    code, text = cli("sheet", "three", "three.jpg", "--width", "320")
    check("sheet --width 320 of frames 160 wide: cells of 160", code == 0 and
          text == "three.jpg 480x90\n", short(text))
    code, text = cli("preview", "preview.jpg", "--width", "240")
    check("preview --width 240 of a render 160 wide: cells of 160", code == 0 and
          text == "preview.jpg 480x90\n", short(text))


def test_world():
    """B8: world() on a world whose nodes have no Background."""
    new_scene()
    state = get('sky = bpy.context.scene.world\nsky.node_tree.nodes.clear()\n'
                'world("#ff0000", 2)\n'
                'out = [n for n in sky.node_tree.nodes if n.type == "OUTPUT_WORLD"][0]\n'
                'shader = out.inputs["Surface"].links[0].from_node\n'
                'result = [shader.type, list(shader.inputs["Color"].default_value)[:3], '
                'shader.inputs["Strength"].default_value]')
    check("world() on an emptied world tree makes a Background at the output",
          isinstance(state, list) and state[0] == "BACKGROUND" and close(state[1], (1, 0, 0)) and
          state[2] == 2, str(state))


def test_frame_camera():
    """B9: frame() without a camera, and the forms of objects it takes."""
    new_scene()
    code, text = cli("run", "-c", "bpy.context.scene.camera = None\nframe()")
    check("frame() without a scene camera: a message that says what to do",
          code == 1 and text.splitlines()[-1] == "RuntimeError: no camera: make one with "
          "camera(...)", short(text))
    state = get('cam = camera((0, -30, 3), (0, 0, 1))\nball = bpy.data.objects["Ball"]\n'
                'before = cam.location.copy()\nframe(ball)\none = cam.location.copy()\n'
                'cam.location = before\nframe(["Ball"])\n'
                'result = [before.y < one.y, (one - cam.location).length < 1e-4]')
    check("frame() takes one object or a list of names too", state == [True, True], str(state))


def test_engines():
    """B10: the engine is chosen by trying it, not from the list of the property."""
    new_scene()
    engines = get(FAKE_ENGINES)
    eevee = get("result = 'BLENDER_EEVEE' if bpy.app.version >= (5, 0, 0) else "
                "'BLENDER_EEVEE_NEXT'")
    check("render_setup sets EEVEE and WORKBENCH whatever the engine list says",
          engines == ["BLENDER_WORKBENCH", eevee], str(engines))


def test_key_paths():
    """B12: key() with nested paths, one index, and degrees for rot."""
    new_scene()
    values = get('lamp = light("POINT", "Lamp", 10)\n'
                 'key(lamp, 1, **{"data.energy": 0}); key(lamp, 11, **{"data.energy": 100})\n'
                 'bpy.context.scene.frame_set(6)\nresult = [lamp.data.energy]\n'
                 'lamp.data.energy = 7\nkey(lamp, 20, "data.energy")\n'
                 'bpy.context.scene.frame_set(20)\nresult.append(lamp.data.energy)')
    check("key() sets and keys a nested path: **{'data.energy': 5}, 'data.energy' as it is",
          close(values, [50, 7]), str(values))
    state = get('box = add("cube", flat("Gray", "#888888"), "Box", loc=(3, 0, 0))\n'
                'key(box, 1, location_z=0); key(box, 11, location_z=10)\n'
                'curves = [(c.data_path, c.array_index) for c in _aif["_fcurves"](box)]\n'
                'bpy.context.scene.frame_set(6)\nbox.location.x = 5\n'
                'result = [curves, list(box.location)]')
    check("key(ob, f, location_z=2) keys only that axis, the others stay free",
          isinstance(state, list) and state[0] == [["location", 2]] and
          close(state[1], (5, 0, 5)), str(state))
    state = get('cone = add("cone", flat("Gray", "#888888"), "Cone")\n'
                'key(cone, 1, ("location", 0), "location[1]", rot_z=0)\n'
                'key(cone, 11, rot_z=90, interp="CONSTANT")\n'
                'curves = sorted((c.data_path, c.array_index) for c in _aif["_fcurves"](cone))\n'
                'bpy.context.scene.frame_set(6)\n'
                'result = [curves, math.degrees(cone.rotation_euler.z)]')
    check("('location', 0), 'location[1]' and rot_z= in degrees key one index each",
          isinstance(state, list) and state[0] == [["location", 0], ["location", 1],
                                                   ["rotation_euler", 2]] and
          abs(state[1] - 45) < 1e-3, str(state))
    state = get('ball = bpy.data.objects["Ball"]\n'
                'key(ball, 1, rot=(0, 0, 0), loc=(0, 0, 1)); key(ball, 11, rot=(0, 0, 180))\n'
                'bpy.context.scene.frame_set(6)\nresult = [math.degrees(ball.rotation_euler.z)]\n'
                'bpy.context.scene.frame_set(1)\nresult.append(list(ball.location))')
    check("key() takes rot= in degrees and loc=, as add() does",
          isinstance(state, list) and abs(state[0] - 90) < 1e-3 and close(state[1], (0, 0, 1)),
          str(state))
    state = get('box = bpy.data.objects["Box"]\nmodifier(box, "BEVEL", width=0.1)\n'
                "key(box, 1, **{\"modifiers['Bevel'].width\": 0.2})\n"
                'cam = bpy.context.scene.camera\nkey(cam, 1, shift_x=0.1)\n'
                'result = [round(box.modifiers["Bevel"].width, 3), round(cam.data.shift_x, 3), '
                '[c.data_path for c in _aif["_fcurves"](cam.data)]]')
    check("a path into a modifier in single quotes, and shift_x stays the name of a property",
          state == [0.2, 0.1, ["shift_x"]], str(state))


def test_world_positions():
    """B15: scene and inspect say where a child is in the world; inspect gives the bottom."""
    new_scene()
    get('base = add("cube", flat("Gray", "#888888"), "Base", loc=(0, 0, 5))\n'
        'kid = add("sphere", flat("Gray", "#888888"), "Kid", loc=(0, 0, 1.5))\n'
        'kid.parent = base\n'
        'tilt = add("cube", flat("Gray", "#888888"), "Tilt", loc=(4, 0, 1), rot=(45, 0, 0))')
    code, text = cli("scene")
    check("scene: a child's place in the world", code == 0 and "Kid mesh at (0, 0, 6.5)\n" in text,
          short(text))
    code, text = cli("inspect", "Kid")
    check("inspect: a child's place in the world and the bottom of what renders",
          code == 0 and text.startswith("Kid: mesh at (0, 0, 6.5) size (2, 2, 2) bottom z 5.5, "
                                        "parent Base\n"), short(text))
    code, text = cli("inspect", "Tilt")
    check("the bottom of a turned object is its lowest corner",
          code == 0 and "bottom z -0.41" in text, short(text))


def test_cancel_hook():
    """11: the place where a cancel check of the server stops a render between frames."""
    new_scene()
    os.makedirs("cancelled")
    state = get('kept = _aif.get("_cancelled")\n_aif["_cancelled"] = lambda: True\n'
                'try:\n'
                '    aif_render({!r})\n'
                '    result = "rendered"\n'
                'except RuntimeError as ex:\n'
                '    result = str(ex)\n'
                'finally:\n'
                '    _aif.pop("_cancelled")\n'
                '    if kept:\n'
                '        _aif["_cancelled"] = kept'.format(os.path.abspath("cancelled")))
    check("a render stops between frames once _cancelled() says so",
          state == "cancelled after 0 of 6 frames" and not os.listdir("cancelled"), str(state))


def test_edit_mode():
    """12: helpers that add objects leave edit mode first."""
    new_scene()
    state = get('box = bpy.data.objects["Ball"]\nbpy.context.view_layer.objects.active = box\n'
                'bpy.ops.object.mode_set(mode="EDIT")\n'
                'add("cube", flat("Gray", "#888888"), "Crate", loc=(3, 0, 0))\n'
                'light("POINT", "Lamp", 100)\ncamera((0, -8, 2), (0, 0, 0), name="Other")\n'
                'result = [sorted(o.name for o in bpy.data.objects), '
                'len(box.data.vertices), bpy.context.mode]')
    check("add(), light(), camera() in edit mode: new objects, the edited one stays as it was",
          state == [["Ball", "Camera", "Camera Target", "Crate", "Ground", "Lamp", "Other",
                     "Other Target"], 482, "OBJECT"], str(state))


def test_unusual_input():
    """12: helpers with input an agent writes often, which bpy refuses or misreads."""
    new_scene()
    state = get('box = add("cube", flat("Gray", "#888888"), "Box", scale=2)\n'
                'result = list(box.scale)')
    check("add(scale=2) scales evenly", state == [2, 2, 2], str(state))
    state = get('render_setup(1920 / 6, 1080 / 6, engine="WORKBENCH")\n'
                'render = bpy.context.scene.render\n'
                'result = [render.resolution_x, render.resolution_y]')
    check("render_setup takes sizes that came out as floats", state == [320, 180], str(state))
    state = get('image = bpy.context.scene.render.image_settings\n' + TO_VIDEO + '\n'
                'render_setup(320, 180, engine="WORKBENCH")\n'
                'result = [getattr(image, "media_type", "IMAGE"), image.file_format]')
    check("render_setup after the scene was set to write a video: PNG frames",
          state == ["IMAGE", "PNG"], str(state))
    state = get('mat = gradient("Fade", [(1, "#ffffff"), (0, (0, 0, 0)), (0, "#ff0000")], '
                'axis="z")\nramp = [n for n in mat.node_tree.nodes if n.type == "VALTORGB"][0]\n'
                'result = [[e.position for e in ramp.color_ramp.elements], '
                'ramp.inputs[0].links[0].from_socket.name]')
    check("gradient() with axis='z' and two stops at one place",
          isinstance(state, list) and state[0] == [0, 0, 1] and state[1] == "Z", str(state))
    state = get('post = add("cylinder", flat("Gray", "#888888"), "Post", loc=(2, 3, 1))\n'
                'cam = camera((0, -8, 3), post)\n'
                'spot = light("SPOT", "Spot", 500, loc=(0, 0, 6), target=post)\n'
                'bpy.context.view_layer.update()\n'
                'shine = (spot.matrix_world.to_3x3() @ Vector((0, 0, -1))).normalized()\n'
                'result = [list(bpy.data.objects["Camera Target"].location), '
                'shine.dot((post.location - spot.location).normalized())]')
    check("camera() and light() aim at an object given as target",
          isinstance(state, list) and close(state[0], (2, 3, 1)) and state[1] > 0.9999,
          str(state))
    state = get('clear(24, fps=29.97)\nrender = bpy.context.scene.render\n'
                'result = [render.fps, round(render.fps / render.fps_base, 3)]\n'
                'render_setup(320, 180, fps=23.976, engine="WORKBENCH")\n'
                'result.append(round(render.fps / render.fps_base, 3))')
    check("clear() and render_setup() take a frame rate like 29.97 or 23.976",
          state == [30, 29.97, 23.976], str(state))
    state = get('box = add("cube", flat("Gray", "#888888"), "Box")\n'
                'modifier(box, "Subdivision Surface", levels=1)\n'
                'modifier(box, "geometry_nodes")\n'
                'result = [m.type for m in box.modifiers]')
    check("modifier() takes the names Blender shows", state == ["SUBSURF", "NODES"], str(state))
    state = get('for name in ("Rock 1", "Rock 2", "Tree"):\n'
                '    add("cube", flat("Gray", "#888888"), name)\n'
                'result = [delete(["Rock*", "Tree", "Rock 1"]), '
                'sorted(o.name for o in bpy.data.objects)]')
    check("delete() takes a list of names and patterns",
          state == [3, ["Box"]], str(state))


def test_video_rate():
    """12: the video runs at the frame rate of the scene, also at 29.97."""
    new_scene()
    get("render = bpy.context.scene.render\nrender.fps, render.fps_base = 30, 1.001\n"
        "bpy.context.scene.frame_end = 3")
    cli("render", "ntsc")
    code, text = cli("video", "ntsc", "ntsc.mp4")
    found = video("ntsc.mp4")
    check("a video of a scene at 29.97 fps runs at 29.97 fps",
          code == 0 and isinstance(found, list) and found[2] == 29.97,
          "%s; %s" % (short(text), found))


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
            for test in (test_look_formats, test_video_size, test_even_sizes, test_stale_frames,
                         test_no_upsampling, test_world, test_frame_camera, test_engines,
                         test_key_paths, test_world_positions, test_cancel_hook, test_edit_mode,
                         test_unusual_input, test_video_rate):
                test()
        finally:
            os.chdir(HERE)
            stop(process)
            reader.join(10)
        test_output(lines)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
