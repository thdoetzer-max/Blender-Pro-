"""Tests for the quality gate (qc.py) and the token-saving commands of client.py.

    python3 test_qc.py /path/to/Blender.app/Contents/MacOS/Blender

Starts one AI-first Blender with a session directory of its own and drives it through
client.py, the way an agent does. Two clean scenes of different style have to pass without a
single finding. Then one defect after the other is planted, and each has to be found under its
own name, with nothing else reported that is not part of the planted defect.
"""
import contextlib
import io
import json
import os
import re
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import client  # noqa: E402
from test_ai_first import check, exited, failures, start  # noqa: E402

NEW_FILE = "bpy.ops.wm.read_homefile(use_factory_startup=True)"

# Style 1: flat toon colors with ink outlines, colors shown as chosen.
SCENE_TOON = '''
clear(8)
add("plane", toon("Ground", "#8fd45a", "#4f9f45"), "Ground", scale=(60, 60, 1), size=1)
add("plane", gradient("Sky", [(0.2, "#ffe2a8"), (0.9, "#5f8fe8")]), "Sky", loc=(0, 40, 10),
    rot=(90, 0, 0), scale=(160, 60, 1), shadow=False, size=1)
add("cube", toon("Red", "#e8463a", "#a3262a"), "Box", loc=(0, 0, 1), ink_width=0.04)
ball = add("sphere", toon("Blue", "#6f8fd6", "#4763ad"), "Ball", loc=(2.5, 0, 1), ink_width=0.04)
key(ball, 1, "location")
key(ball, 8, location=(2.5, 0, 3))
light('SUN', "Key Light", 3.0, rot=(52, 0, -38))
world("#b9a6d9", 0.12)
cam = camera((0, -9, 2), (0.8, 0, 1.2))
render_setup(320, 180, samples=8)
'''

# Style 2: lit materials in a gray studio, with the tone mapping Blender starts with.
SCENE_STUDIO = '''
clear(8)
def lit(name, color, roughness=0.5, metallic=0.0):
    mat, tree = material(name)
    bsdf = tree.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (*col(color), 1)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    tree.links.new(bsdf.outputs[0], tree.nodes.new("ShaderNodeOutputMaterial").inputs[0])
    return mat
add("plane", lit("Floor", "#8a8f98", 0.8), "Floor", scale=(40, 40, 1), size=1)
add("plane", lit("Backdrop", "#6d7480", 0.9), "Backdrop", loc=(0, 6, 5), rot=(90, 0, 0),
    scale=(40, 20, 1), size=1)
add("cylinder", lit("Clay", "#c8683c", 0.6), "Vase", loc=(0, 0, 1), vertices=48, radius=0.7, depth=2)
orb = add("sphere", lit("Brass", "#d9a441", 0.25, 1.0), "Orb", loc=(2, -0.5, 0.8), scale=(0.8, 0.8, 0.8))
key(orb, 1, "location")
key(orb, 8, location=(2, -0.5, 2.0))
light('AREA', "Soft Box", 1500, loc=(-3, -4, 6), rot=(40, 0, -35), size=5)
light('POINT', "Rim", 300, loc=(4, 3, 4))
world("#30343c", 1.0)
cam = camera((0, -8, 2.5), (0.5, 0, 1.0), lens=50)
render_setup(320, 180, samples=8, flat_colors=False)
'''

# Makes changed copies of the clean toon frames. `change(number, pixels)` returns new pixels,
# or None to keep the frame.
PLANT = '''
import shutil
import numpy as np
def frame(directory, number):
    return aif_pixels(os.path.join(WORK, directory, "%04d.png" % number))[:, :, :3]
def planted(target, change=None, drop=()):
    target = os.path.join(WORK, target)
    shutil.rmtree(target, ignore_errors=True)
    os.makedirs(target)
    for number in range(1, 9):
        if number in drop:
            continue
        pixels = change(number, frame("toon", number)) if change else None
        if pixels is None:
            shutil.copy(os.path.join(WORK, "toon", "%04d.png" % number), target)
        else:
            aif_save_image(pixels, os.path.join(target, "%04d.png" % number))
'''

FRAME_DEFECTS = '''
planted("gap", drop=(4,))
planted("short", drop=(8,))
planted("tiny", lambda n, p: p[::2, ::2])
planted("black", lambda n, p: p * 0 if n == 3 else None)
planted("plain", lambda n, p: p * 0 + 0.5 if n in (5, 6) else None)
planted("still", lambda n, p: frame("toon", 1))
planted("dark", lambda n, p: p * 0.12)
planted("white", lambda n, p: np.concatenate([p[:80] * 0 + 1, p[80:]]))
planted("gray", lambda n, p: 0.5 + (p - 0.5) * 0.05)
planted("cut", lambda n, p: frame("studio", n) if n >= 5 else None)
'''

LOST_IMAGE = '''
image = bpy.data.images.new("Lost Picture", 8, 8)
image.source = 'FILE'
image.filepath = {path!r}
mat, tree = material("Lost")
texture = tree.nodes.new("ShaderNodeTexImage")
texture.image = image
emission = tree.nodes.new("ShaderNodeEmission")
tree.links.new(texture.outputs[0], emission.inputs[0])
tree.links.new(emission.outputs[0], tree.nodes.new("ShaderNodeOutputMaterial").inputs[0])
add("cube", mat, "Sign", loc=(-2.5, 0, 1.5), scale=(2, 0.2, 2))
'''


def cli(*argv, stdin=None):
    """Run a client.py command like an agent. Returns (exit code, what it printed)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = client.main(list(argv), stdin=stdin)
    return code, out.getvalue() + err.getvalue()


def run(code, label="Test"):
    exit_code, text = cli("run", "-l", label, "-c", code)
    if exit_code:
        raise RuntimeError(text)
    return text


def gate(*argv):
    """Run the quality gate. Returns (exit code, sorted list of "E code" / "W code")."""
    code, text = cli("check", *argv)
    return code, sorted(line.split(":")[0] for line in text.splitlines())


def expect(name, result, code, findings):
    check(name, result == (code, sorted(findings)), "exit %d, %s" % (result[0], result[1] or "nothing"))


def test_client(directory):
    os.chdir(directory)
    trace = ('Traceback (most recent call last):\n'
             '  File "/x/scripts/startup/bl_ai_first.py", line 282, in _handle\n'
             '    exec(code_compiled, namespace)\n'
             '    ~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^\n'
             '  File "<ai-first>", line 4, in <module>\n'
             '  File "<kit.py>", line 152, in add\n'
             "KeyError: 'torus'\n")
    check("an error trace is cut down to the lines of the agent and the message",
          client.trim_error(trace, shift=1) ==
          "line 3 of your code\nline 152 of kit.py in add\nKeyError: 'torus'")
    text = client.cap("a" * 5000)
    check("long output is cut to its start and end", len(text) < 1700 and "3500 characters" in text)

    code, text = cli("run", "-l", "Make a mistake", "-c", "x = 1\nadd('torus', None)")
    check("a mistake in the code comes back short, with the line of the agent",
          code == 1 and re.fullmatch(
              r"line 2 of your code\nline \d+ of kit\.py in add\nKeyError: 'torus'\n", text),
          text.strip().replace("\n", " | "))
    run("col = 1; key = 2; material = 3; camera = 4; flat = 5; scene = 6; aif_scene = 7")
    code, text = cli("run", "-l", "Use a helper", "-c",
                     "result = toon('Shadow Test', '#ffffff', '#000000').name")
    check("variables of the agent named like helpers do not break the other helpers",
          code == 0 and text == '"Shadow Test"\n', text.strip())
    code, text = cli("scene")
    check("nor the commands of the client", code == 0 and text.startswith("frames "),
          text.split("\n")[0])
    code, text = cli("run", "-l", "Use a lost helper", "-c", "flat('Lost', '#ffffff')")
    check("the helper the agent overwrote is its own variable now",
          code == 1 and "line 1 of your code" in text and "not callable" in text,
          text.strip().replace("\n", " | "))
    run("for name in ('col', 'key', 'material', 'camera', 'flat', 'aif_scene'):\n"
        "    globals()[name] = _aif[name]")
    code, text = cli("run", "-l", "Use the helper again", "-c",
                     "result = flat('Back', '#ffffff').name")
    check("and it can get the helper back", code == 0 and text == '"Back"\n', text.strip())
    code, text = cli("save", "quiet.blend")
    check("what Blender prints by itself is not passed on to the agent",
          code == 0 and text == "" and os.path.getsize("quiet.blend") > 1000, repr(text))
    code, text = cli("run", "-l", "Print a lot", "-c", "print('z' * 9000)\nresult = {'a': [1, 2]}")
    check("long printed text is cut, the result is compact",
          code == 0 and len(text) < 1700 and text.endswith('{"a":[1,2]}\n'), "%d characters" % len(text))


def test_gate(directory):
    work = os.path.join(directory, "work")
    os.makedirs(work)
    os.chdir(work)

    # ---- Two clean scenes of different style: nothing may be reported.
    run(NEW_FILE, "Start the studio scene")
    run(SCENE_STUDIO, "Build the studio scene")
    cli("render", "studio")
    cli("video", "studio", "studio.mp4")
    expect("clean studio scene with frames and video: no finding", gate("studio", "--video", "studio.mp4"), 0, [])

    run(NEW_FILE, "Start the toon scene")
    run(SCENE_TOON, "Build the toon scene")
    code, text = cli("scene")
    check("the scene summary is short and names the objects",
          code == 0 and len(text) < 600 and "Ball mesh" in text and "animated" in text,
          "%d characters" % len(text))
    cli("render", "toon")
    cli("video", "toon", "toon.mp4")
    expect("clean toon scene with frames and video: no finding", gate("toon", "--video", "toon.mp4"), 0, [])
    # The outline is a hull around the object. It once shaded the object it surrounds, and
    # every outlined object came out in its shadow color only.
    text = run("import numpy as np\npixels = aif_pixels({!r})[:, :, :3]\n"
               "def share(color):\n"
               "    return float((np.abs(pixels - np.array(color)).max(axis=2) < 0.04).mean())\n"
               "result = [share(col_srgb) for col_srgb in ((0.435, 0.561, 0.839), "
               "(0.278, 0.388, 0.678))]".format(os.path.join(work, "toon", "0001.png")))
    lit, shadow = json.loads(text)
    check("an object with an ink outline shows its lit color and its shadow color",
          lit > 0.002 and shadow > 0.002, "lit %.3f, shadow %.3f of the picture" % (lit, shadow))
    code, text = cli("look", "look.jpg", "--width", "240")
    check("look writes a small picture and says its size",
          code == 0 and text == "look.jpg 240x135\n" and os.path.getsize("look.jpg") > 1000, text.strip())
    code, text = cli("sheet", "toon", "sheet.jpg", "--count", "4", "--columns", "2", "--width", "160")
    check("sheet puts frames into one small picture",
          code == 0 and text == "sheet.jpg 320x180\n" and os.path.getsize("sheet.jpg") > 1000, text.strip())

    # ---- Defects in the scene.
    run("scene = bpy.context.scene\ncamera_kept = scene.camera\nscene.camera = None")
    expect("no camera", gate(), 1, ["E no-camera"])
    run("scene.camera = camera_kept")

    run("track = camera_kept.constraints[0]\ntrack.mute = True\n"
        "camera_kept.rotation_euler = (math.pi, 0, 0)")
    expect("camera looks into the empty sky", gate(), 1, ["E nothing-in-view"])
    run("track.mute = False")

    run("bpy.ops.mesh.primitive_cube_add(location=(-2.5, 0, 1))\n"
        "bpy.context.active_object.name = 'Bare Box'")
    expect("an object in the picture without material", gate(), 1, ["E no-material"])
    run("bpy.data.objects.remove(bpy.data.objects['Bare Box'])")
    run("bpy.ops.mesh.primitive_cube_add(location=(0, -30, 1))\n"
        "bpy.context.active_object.name = 'Bare Box'")
    expect("the same object behind the camera is no finding", gate(), 0, [])
    run("bpy.data.objects.remove(bpy.data.objects['Bare Box'])")

    run("mat = bpy.data.materials['Red']\nfor x in (-4, -3, -2):\n"
        "    bpy.ops.mesh.primitive_cube_add(size=0.5, location=(x, 0, 0.25))\n"
        "    bpy.context.active_object.data.materials.append(mat)")
    expect("three objects with default names: a hint, not an error", gate(), 0, ["W default-names"])
    run("for ob in [ob for ob in bpy.data.objects if ob.name.startswith('Cube')]:\n"
        "    bpy.data.objects.remove(ob)")

    run("bpy.context.scene.view_settings.view_transform = 'AgX'")
    expect("tone mapping over toon colors: a hint", gate(), 0, ["W tone-mapped"])
    run("bpy.context.scene.view_settings.view_transform = 'Standard'")

    run(LOST_IMAGE.format(path=os.path.join(work, "gone.png")))
    cli("render", "lost", "--end", "2")
    expect("a texture whose file is gone: found in the scene and as pink in the frames",
           gate("lost", "--frames", "2"), 1, ["E missing-image", "W missing-texture"])
    run("bpy.data.objects.remove(bpy.data.objects['Sign'])\n"
        "bpy.data.images.remove(bpy.data.images['Lost Picture'])")
    expect("the scene is clean again after the planted defects", gate("toon", "--video", "toon.mp4"), 0, [])

    # ---- Defects in the frames. Changed copies of the clean frames.
    run("WORK = {!r}\n".format(work) + PLANT + FRAME_DEFECTS, "Plant defects in the frames")
    expect("a frame is missing in the middle", gate("gap"), 1, ["E missing-frames"])
    expect("the last frame is missing", gate("short"), 1, ["E missing-frames"])
    expect("frames in half the size", gate("tiny"), 1, ["E wrong-size"])
    expect("one black frame", gate("black"), 1, ["E black-frame", "W jump"])
    expect("two frames of plain gray", gate("plain"), 1, ["E single-color", "W jump"])
    expect("every frame the same picture: a hint, it may be a held shot",
           gate("still"), 0, ["W no-motion"])
    expect("frames far too dark: a hint", gate("dark"), 0, ["W dark", "W low-contrast"])
    expect("the upper part pure white: a hint", gate("white"), 0, ["W blown-out"])
    expect("hardly any contrast: a hint", gate("gray"), 0, ["W low-contrast"])
    expect("a hard cut to another scene: a hint", gate("cut"), 0, ["W jump"])

    # ---- Defects in the video.
    expect("no video file", gate("toon", "--video", "nothing.mp4"), 1, ["E video-missing"])
    with open("text.mp4", "w") as fh:
        fh.write("this is not a video\n" * 50)
    expect("a file that is no video", gate("toon", "--video", "text.mp4"), 1, ["E video-unreadable"])
    cli("video", "short", "short.mp4")
    expect("the video has fewer frames than there are frame files",
           gate("toon", "--video", "short.mp4"), 1, ["E video-frames"])
    run("aif_encode({!r}, {!r}, fps=12)".format(os.path.join(work, "toon"), os.path.join(work, "slow.mp4")))
    expect("the video runs at half the speed", gate("toon", "--video", "slow.mp4"), 1, ["E video-rate"])
    run("render = bpy.context.scene.render\nrender.resolution_x, render.resolution_y = 160, 90\n"
        "aif_encode({!r}, {!r})\nrender.resolution_x, render.resolution_y = 320, 180".format(
            os.path.join(work, "toon"), os.path.join(work, "small.mp4")))
    expect("the video is smaller than the frames", gate("toon", "--video", "small.mp4"), 1, ["E video-size"])
    expect("the video shows another scene than the frames",
           gate("toon", "--video", "studio.mp4"), 1, ["E video-content"])

    # ---- The count of what the agent wrote and read.
    code, text = cli("stats")
    usage = client.Usage(client.Blender()).read()
    check("stats counts commands, characters and the pixels of the two pictures",
          code == 0 and usage["pictures"] == 2 and usage["pixels"] == 240 * 135 + 320 * 180 and
          usage["commands"] > 40 and usage["written"] > 5000 and usage["requests"] > usage["commands"],
          text.strip())


def main():
    blender = os.path.abspath(sys.argv[1])
    with tempfile.TemporaryDirectory() as directory:
        os.chmod(directory, 0o700)
        os.environ.update(BLENDER_AI_FIRST_DIR=directory, BLENDER_AI_FIRST_PORT="0")
        process, _path, _session = start(blender, directory)
        try:
            test_client(directory)
            test_gate(directory)
        finally:
            os.chdir(HERE)
            try:
                client.Blender(pid=process.pid).request(
                    type="exec", code="bpy.ops.wm.quit_blender()", label="Quit", undo=False)
            except (client.BlenderError, OSError, ValueError, RuntimeError):
                pass
            if not exited(process, 20):
                process.kill()
    print("%d failed" % len(failures) if failures else "all passed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
