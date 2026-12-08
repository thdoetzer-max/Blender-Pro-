"""Tests for the commands of client.py: what they cost the agent in characters and requests.

    python3 tests/test_commands.py /path/to/blender       # or a Python with the bpy module

Starts one headless AI-first Blender with a session directory of its own and drives it through
client.py, the way an agent does. Mistakes of the agent have to cost one short line and no
request to Blender, a command has to be one request, and every setting a command changes for a
while has to be put back.
"""
import contextlib
import io
import json
import os
import re
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import blender_path, check, finish, start, stop  # noqa: E402
from test_kit import SETTINGS  # noqa: E402
from test_qc import NEW_FILE, SCENE_TOON  # noqa: E402
import client  # noqa: E402

# What `scene` printed for SCENE_TOON before it named the key range of what is animated.
SCENE_BEFORE = 352
# The frame, the output and the file format of the scene, which `render` changes for a while.
RENDER_STATE = '''
scene = bpy.context.scene
image = scene.render.image_settings
result = [scene.frame_current, scene.render.filepath, image.file_format, image.color_mode]
'''


def cli(*argv, stdin=None):
    """Run a client.py command like an agent. Returns (exit code, what it printed).

    A command that argparse refuses ends with SystemExit, its code is the exit code. Any other
    exception is no exit code at all, so a check that expects one fails.
    """
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = client.main(list(argv), stdin=stdin)
        except SystemExit as ex:
            code = ex.code
        except Exception as ex:  # noqa: BLE001, the old client let some through
            code = "raised " + repr(ex)
    return code, out.getvalue() + err.getvalue()


def run(code):
    exit_code, text = cli("run", "--quiet", "-c", code)
    if exit_code:
        raise RuntimeError(text)
    return text


def value(code):
    return json.loads(run(code))


def usage():
    blender = client.Blender()
    try:
        return client.Usage(blender).read()
    finally:
        blender.close()


def counted(*argv):
    """Run a command. Returns (exit code, text, requests it sent to Blender)."""
    before = usage()["requests"]
    code, text = cli(*argv)
    return code, text, usage()["requests"] - before


def pngs(directory):
    return sorted(name for name in os.listdir(directory) if name.endswith(".png"))


def short(text):
    return text.strip().replace("\n", " | ")


def test_syntax():
    # Run once so that the helpers are loaded and later requests are only the commands.
    run("x = 1")
    code, text, sent = counted("run", "-c", "x = 1\ny = (")
    check("a syntax error: one line with its line, then the line of code with a caret",
          code == 1 and text == "line 2 of your code: SyntaxError: '(' was never closed\n"
          "    y = (\n        ^\n", short(text))
    check("and no request to Blender", sent == 0, "%d requests" % sent)
    with open("indent.py", "w", encoding="utf-8") as fh:
        fh.write("a = 1\nif a:\nb = 2\n")
    code, text, sent = counted("run", "indent.py")
    check("in a file too, without a request",
          code == 1 and text.startswith("line 3 of your code: IndentationError: ") and sent == 0,
          "%s, %d requests" % (short(text), sent))
    with open("fails.py", "w", encoding="utf-8") as fh:
        fh.write("a = 1\nif a:\n    b = undefined_name\n")
    code, text = cli("run", "fails.py")
    check("the same line number as an error while the code runs",
          code == 1 and text.startswith("line 3 of your code\nNameError"), short(text))
    code, text = cli("run", "-c", "s = '\\d'\nresult = len(s)")
    # The server tells the agent about warnings in its own code, once, on stderr.
    check("valid code that Python warns about runs, the warning comes once, with its line",
          code == 0 and text.startswith("2\n") and
          # Python 3.11 (Blender 4.x) calls it a DeprecationWarning.
          len(re.findall(r"(?:Syntax|Deprecation)Warning: invalid escape sequence", text)) == 1 and
          "line 1 of your code" in text,
          short(text))
    code, text = cli("run", "-c", "y = (1,\n" + "2,\n" * 60 + "'" + "z" * 150)
    check("a long line of code is left out, the caret would cost more than it says",
          code == 1 and text.count("\n") == 1 and text.startswith("line 62 of your code: "),
          short(text))

    code, text, sent = counted("run", "nothing.py")
    check("run FILE that does not exist: one line, exit 1, no request",
          code == 1 and text == "nothing.py: No such file or directory\n" and sent == 0,
          short(str(text)))


def test_errors():
    code, text = cli("run", "-c", "raise ValueError('x' * 9000)")
    check("a huge error message is cut like long output",
          code == 1 and len(text) < 1700 and "characters left out, --full shows all" in text,
          "%d characters" % len(text))
    code, text = cli("run", "--full", "-c", "raise ValueError('x' * 9000)")
    check("--full shows all of it", code == 1 and len(text) > 9000, "%d characters" % len(text))
    out = client.Output()
    err = io.StringIO()
    out("e" * 5000, err)
    check("errors of the other commands are cut too, without a hint at --full they lack",
          len(err.getvalue()) < 1700 and "characters left out ..." in err.getvalue())

    code, text = cli("lok")
    check("an unknown command: one line with the command it comes close to, exit 2",
          code == 2 and text == "client.py: unknown command lok, did you mean look?; "
          "see python3 client.py help\n", short(str(text)))
    code, text = cli("look")
    check("a missing argument: one line, exit 2",
          code == 2 and text == "client.py look: the following arguments are required: file; "
          "see python3 client.py help\n", short(str(text)))
    code, text, sent = counted("sheet", "frames", "s.jpg", "--columns", "0")
    check("a count below 1 is refused in one line before Blender fails on it",
          code == 2 and text.count("\n") == 1 and "--columns: 0 is less than 1" in text and
          sent == 0, short(str(text)))

    run("cam = bpy.context.scene.camera\nbpy.context.scene.camera = None")
    code, text = cli("look", "x.jpg", "--fast")
    check("a command that fails in Blender says what went wrong in one line, without lines of "
          "code the agent did not write",
          code == 1 and text == "RuntimeError: Error: Cannot render, no camera\n", short(text))
    run("bpy.context.scene.camera = cam")


def test_scene():
    code, text = cli("scene")
    lines = text.splitlines()
    check("scene says the frames and the frame rate once",
          code == 0 and lines[0].startswith("frames 1-8 at 24 fps, now 1; render 320x180 ") and
          text.count("fps") == 1, lines[0] if lines else text)
    check("and which objects are animated, with the frames of their keys, where they are now",
          "Ball mesh at (2.5, 0, 1) animated 1-8\n" in text and
          sum("animated" in line for line in lines) == 1, short(text))
    check("scene is shorter than it was", len(text) <= SCENE_BEFORE * 1.1,
          "%d characters, %d before" % (len(text), SCENE_BEFORE))
    run("light = bpy.data.objects['Key Light']\nkey(light.data, 2, 'energy')\n"
        "key(light.data, 6, energy=5)\nbpy.data.objects['Box'].hide_render = True\n"
        "bpy.context.scene.frame_set(1)")
    code, text = cli("scene")
    check("the keys of the data count, and an object that does not render says so",
          "Key Light light at (0, 0, 0) animated 2-6\n" in text and
          "Box mesh at (0, 0, 1) hidden\n" in text, short(text))
    run("bpy.data.objects['Box'].hide_render = False\nlight.animation_data_clear()\n"
        "light.data.animation_data_clear()\nlight.data.energy = 3")


def test_render(work):
    run("bpy.context.scene.render.engine = 'BLENDER_WORKBENCH'\nbpy.context.scene.frame_set(3)")
    before = value(RENDER_STATE)
    time_start = time.monotonic()
    code, text, sent = counted("render", "frames")
    seconds = time.monotonic() - time_start
    check("render: all frames in one request, the same line as before",
          code == 0 and re.fullmatch(r"8 frames in frames, \d+ s\n", text) and sent == 1 and
          pngs("frames") == ["%04d.png" % n for n in range(1, 9)],
          "%s, %d requests, %.2f s" % (short(str(text)), sent, seconds))
    check("render puts the current frame and the output path back", value(RENDER_STATE) == before,
          "%r -> %r" % (before, value(RENDER_STATE)))

    kept = os.path.getmtime(os.path.join("frames", "0001.png"))
    for name in ("0003.png", "0006.png"):
        os.remove(os.path.join("frames", name))
    code, text = cli("render", "frames", "--missing")
    check("render --missing renders only the frames that have no file",
          code == 0 and text.startswith("2 frames in frames, ") and len(pngs("frames")) == 8 and
          os.path.getmtime(os.path.join("frames", "0001.png")) == kept, short(str(text)))
    code, text = cli("render", "frames", "--missing")
    check("and none when none is missing", code == 0 and text.startswith("0 frames in frames, "),
          short(str(text)))

    code, text = cli("render", "quick", "--every", "3")
    check("render --every 3: every third frame of the range, for a quick look",
          code == 0 and text.startswith("3 frames in quick, ") and
          pngs("quick") == ["0001.png", "0004.png", "0007.png"], short(str(text)))
    code, text = cli("render", "quick", "--missing")
    check("--missing fills in the rest", code == 0 and text.startswith("5 frames in quick, ") and
          len(pngs("quick")) == 8, short(str(text)))

    run("image = bpy.context.scene.render.image_settings\nimage.file_format = 'JPEG'")
    before = value(RENDER_STATE)
    code, text = cli("render", "jpeg", "--end", "2")
    check("render writes PNG files, the format the other commands read, whatever the scene "
          "writes", code == 0 and os.listdir("jpeg") and pngs("jpeg") == ["0001.png", "0002.png"],
          " ".join(os.listdir("jpeg")) if os.path.isdir("jpeg") else short(str(text)))
    check("and puts the format of the scene back", value(RENDER_STATE) == before,
          "%r -> %r" % (before, value(RENDER_STATE)))
    run("image.file_format = 'PNG'\nimage.color_mode = 'RGBA'")
    return seconds


def test_preview():
    run("bpy.context.scene.render.engine = 'BLENDER_EEVEE' if bpy.app.version >= (5, 0, 0) else "
        "'BLENDER_EEVEE_NEXT'")
    before = value(SETTINGS)
    pictures = usage()
    files = set(os.listdir("."))
    time_start = time.monotonic()
    code, text, sent = counted("preview", "preview.jpg")
    seconds = time.monotonic() - time_start
    check("preview: 8 frames of the animation in one picture, its size like sheet, one request",
          code == 0 and text == "preview.jpg 960x270\n" and sent == 1 and
          os.path.getsize("preview.jpg") > 1000, "%s, %.2f s" % (short(str(text)), seconds))
    check("and no other file", set(os.listdir(".")) - files == {"preview.jpg"},
          " ".join(sorted(set(os.listdir(".")) - files)))
    after = usage()
    check("the picture is counted", after["pictures"] == pictures["pictures"] + 1 and
          after["pixels"] == pictures["pixels"] + 960 * 270)
    check("preview puts every setting back", value(SETTINGS) == before,
          "; ".join("%r -> %r" % (a, b) for a, b in zip(before, value(SETTINGS)) if a != b))
    code, text = cli("preview", "three.jpg", "--count", "3", "--width", "160")
    check("no more columns than frames", code == 0 and text == "three.jpg 480x90\n",
          short(str(text)))
    # Frame 1 and frame 8 of the bouncing ball differ: the frames come from the animation.
    differ = value("import numpy as np\np = aif_pixels({!r})[:, :, :3]\n"
                   "result = float(np.abs(p[:, :160] - p[:, 320:]).mean())".format(
                       os.path.abspath("three.jpg"))) if code == 0 else 0.0
    check("the frames in it are frames of the animation", differ > 0.002, "%.4f" % differ)
    return seconds


def test_folders():
    """Every command that writes a file makes its folder."""
    run("bpy.context.scene.render.engine = 'BLENDER_WORKBENCH'")
    for path, argv in (
            ("new1/look.jpg", ("look", "new1/look.jpg", "--fast", "--width", "160")),
            ("new2/sheet.jpg", ("sheet", "frames", "new2/sheet.jpg", "--width", "80")),
            ("new3/preview.jpg", ("preview", "new3/preview.jpg", "--width", "80")),
            ("new4/scene.blend", ("save", "new4/scene.blend")),
            ("new5/film.mp4", ("video", "frames", "new5/film.mp4")),
            ("new6/frames/0001.png", ("render", "new6/frames", "--end", "1"))):
        code, text = cli(*argv)
        check("%s makes the folder of its file" % argv[0], code == 0 and os.path.exists(path),
              short(str(text)))

    for argv in (("check", "nothing"), ("sheet", "nothing", "s.jpg"),
                 ("video", "nothing", "v.mp4")):
        code, text, sent = counted(*argv)
        check("%s of a folder that does not exist: one line, exit 1, no request" % argv[0],
              code == 1 and text == "No folder nothing\n" and sent == 0, short(str(text)))

    code, text = cli("sheet", "frames", "two.jpg", "--count", "2")
    check("sheet of fewer frames than columns has no empty columns",
          code == 0 and text == "two.jpg 640x180\n", short(str(text)))


def test_stats():
    code, text = cli("stats", "--reset")
    check("stats --reset prints the count so far in one line",
          code == 0 and text.count("\n") == 1 and "requests to Blender" in text, short(str(text)))
    check("and sets it to zero", all(number == 0 for number in usage().values()), str(usage()))
    cli("ping")
    counts = usage()
    check("a fresh count starts after it", counts["commands"] == 1 and counts["requests"] == 1,
          str(counts))


def main():
    blender = blender_path()
    with tempfile.TemporaryDirectory() as directory:
        os.chmod(directory, 0o700)
        os.environ.update(BLENDER_AI_FIRST_DIR=directory, BLENDER_AI_FIRST_PORT="0")
        process, _session = start(blender, directory)
        work = os.path.join(directory, "work")
        os.makedirs(work)
        os.chdir(work)
        times = []
        try:
            run(NEW_FILE)
            run(SCENE_TOON)
            test_syntax()
            test_scene()
            test_errors()
            times.append(test_render(work))
            times.append(test_preview())
            test_folders()
            test_stats()
        finally:
            os.chdir(HERE)
            stop(process)
        check("no Blender of the tests is left running", process.poll() is not None)
    if len(times) == 2:
        print("render of 8 frames (Workbench) %.2f s, preview of 8 frames %.2f s" % tuple(times))
    return finish()


if __name__ == "__main__":
    sys.exit(main())
