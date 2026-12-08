"""Tests for a Blender that cannot draw (wave 24): Cycles stands in for EEVEE and Workbench.

    python3 tests/test_nogpu.py /path/to/blender       # or a Python with the bpy module

A Blender without a GPU context, or one whose drawing ends it (Mesa on some Windows), renders
with Cycles on the CPU in place of EEVEE and Workbench: look, look --fast, visible, render and
render --detach work there. BLENDER_AI_FIRST_GPU=off makes any Blender act so: start --no-gpu
sets it, and start sets it where doctor --fix found that drawing fails. The Blender of the tests
can draw: the variable is set and cleared in it while it runs.
"""
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import ROOT, blender_path, check, finish, start, stop  # noqa: E402
from test_helpers import get, new_scene  # noqa: E402
from test_qc import cli  # noqa: E402
import client  # noqa: E402

CLIENT = os.path.join(ROOT, "client.py")

SCENE = '''
add("plane", flat("Ground", "#808080"), "Ground", size=20)
ball = add("sphere", pbr("Ball", "#3070d0"), "Ball", loc=(0, 0, 1))
add("cube", pbr("Box", "#d04030"), "Box", loc=(2, 1, 0.5))
key(ball, 1, location=(-1, 0, 1))
key(ball, 4, location=(1, 0, 1))
camera((0, -10, 3), (0, 0, 1))
light("SUN", "Sun", 3, rot=(40, 0, 30))
render_setup(96, 54, engine="EEVEE")
'''

GPU = 'os.environ.{:s}'
OFF = GPU.format('__setitem__("BLENDER_AI_FIRST_GPU", "off")')
ON = GPU.format('pop("BLENDER_AI_FIRST_GPU", None)')


def test_stand_in():
    new_scene(4)
    get(SCENE)
    code, drawn = cli("visible")
    get(OFF)
    try:
        code_off, stood = cli("visible")
        # What the test reads is stdout and then stderr.
        check("visible without drawing: the same shares as Workbench, a note on stderr",
              code == code_off == 0 and stood.strip().split("\n") == [
                  drawn.strip(), "no GPU drawing in this Blender: Cycles on the CPU renders in "
                  "place of Workbench (look --fast shows the scene's own lights)"],
              "{} | {}".format(drawn.strip(), stood.strip()))
        code, text = cli("look", "out/fast.jpg", "--fast")
        check("look --fast: a picture, the note only once", code == 0 and
              text == "out/fast.jpg 96x54\n" and os.path.getsize("out/fast.jpg") > 500, text)
        code, text = cli("look", "out/real.jpg")
        check("look of an EEVEE scene: Cycles, said once for EEVEE",
              code == 0 and text == "out/real.jpg 96x54\nno GPU drawing in this Blender: Cycles "
              "on the CPU renders in place of EEVEE\n", text)
        found = get("import numpy as np\n"
                    "p = aif_pixels(os.path.abspath('out/real.jpg'))\n"
                    "result = round(float(p[:, :, :3].mean()), 3)")
        check("and it shows the scene, not black", isinstance(found, float) and found > 0.1,
              str(found))
        code, text = cli("render", "out/frames")
        files = sorted(os.listdir("out/frames")) if os.path.isdir("out/frames") else []
        check("render of an EEVEE scene: all frames", code == 0 and
              files == ["0001.png", "0002.png", "0003.png", "0004.png"], text)
        state = get("result = [bpy.context.scene.render.engine, "
                    "[layer.material_override for layer in bpy.context.scene.view_layers], "
                    "sorted(m.name for m in bpy.data.materials)]")
        check("the scene keeps its engine, no override and no material is left",
              isinstance(state, list) and state[0].startswith("BLENDER_EEVEE") and
              state[1] == [None] and state[2] == ["Ball", "Box", "Ground"], str(state))
        code, text = cli("render", "out/job", "--detach")
        # A Blender that draws EEVEE on the CPU (llvmpipe) takes up to 30 s a frame.
        for _ in range(5):
            if re.search(r": (done|failed|cancelled)", cli("wait", "--timeout", "100")[1]):
                break
        jobs = sorted(os.listdir("out/job")) if os.path.isdir("out/job") else []
        # The Blender of the tests was not started off: the job draws. start --no-gpu below.
        check("render --detach works too", len(jobs) == 4, text + " " + str(jobs))
    finally:
        get(ON)
    code, text = cli("look", "out/again.jpg", "--fast")
    check("with the variable gone it draws again: no note", code == 0 and
          text == "out/again.jpg 96x54\n", text)


def client_process(*argv, environ=None):
    """client.py as an agent runs it, in the folder `work` of the environment."""
    done = subprocess.run([sys.executable, CLIENT, *argv], capture_output=True, text=True,
                          timeout=300, env=environ, cwd=environ.get("AIF_TEST_WORK"))
    return done.returncode, done.stdout + done.stderr


def test_start(blender, base):
    """start --no-gpu, and start after doctor --fix remembered that this Blender cannot draw."""
    sessions = os.path.join(base, "sessions")
    environ = dict(os.environ, BLENDER_AI_FIRST_DIR=sessions, BLENDER_AI_FIRST_PORT="0")
    environ.pop("BLENDER_AI_FIRST_GPU", None)
    work = os.path.join(base, "work")
    os.makedirs(work)
    environ["AIF_TEST_WORK"] = work
    code, text = client_process("start", "--blender", blender, "--no-gpu", environ=environ)
    session = {}
    if code == 0:
        name = "session-{:d}.json".format(json.loads(text)["pid"])
        with open(os.path.join(sessions, name), encoding="utf-8") as fh:
            session = json.load(fh)
    check("start --no-gpu: no note, the session says gpu off", code == 0 and
          text.count("\n") == 1 and session.get("gpu") == "off", text + str(session))
    scene = ('bpy.ops.wm.read_homefile(use_factory_startup=True)\n'
             'result = os.environ.get("BLENDER_AI_FIRST_GPU")')
    code, text = client_process("run", "-c", scene, environ=environ)
    check("the Blender it started has BLENDER_AI_FIRST_GPU=off", code == 0 and
          text.startswith('"off"'), text)
    client_process("run", "-c", "clear(2)\n" + SCENE, environ=environ)
    code, text = client_process("render", "out/job", "--detach", environ=environ)
    code, waited = client_process("wait", "--timeout", "100", environ=environ)
    jobs = os.path.join(work, "out", "job")
    check("render --detach: the job Blender is kept from drawing too, its frames are there",
          code == 0 and sorted(os.listdir(jobs) if os.path.isdir(jobs) else []) ==
          ["0001.png", "0002.png"], waited)
    client_process("stop", environ=environ)

    saved = os.environ.get("BLENDER_AI_FIRST_DIR")
    os.environ["BLENDER_AI_FIRST_DIR"] = sessions
    try:
        client.gpu_remember(blender, "Blender ended with code -1073740791: cs_variant")
        remembered = client.gpu_remembered(blender)
    finally:
        os.environ["BLENDER_AI_FIRST_DIR"] = saved
    check("doctor --fix remembers why a Blender cannot draw, by its path",
          remembered == "Blender ended with code -1073740791: cs_variant", str(remembered))
    code, text = client_process("start", "--blender", blender, environ=environ)
    lines = text.strip().split("\n")
    check("start then keeps it from drawing and says why, in a line on stderr",
          code == 0 and len(lines) == 2 and lines[1] == "no GPU drawing (Blender ended with code "
          "-1073740791: cs_variant, doctor --fix found it): Cycles on the CPU renders in place "
          "of EEVEE and Workbench", text)
    code, text = client_process("run", "-c", "result = os.environ.get('BLENDER_AI_FIRST_GPU')",
                                environ=environ)
    check("and that Blender has BLENDER_AI_FIRST_GPU=off", text.startswith('"off"'), text)
    client_process("stop", environ=environ)


def main():
    blender = blender_path()
    with tempfile.TemporaryDirectory() as directory:
        os.chmod(directory, 0o700)
        os.environ.update(BLENDER_AI_FIRST_DIR=directory, BLENDER_AI_FIRST_PORT="0")
        os.environ.pop("BLENDER_AI_FIRST_GPU", None)
        process, _session = start(blender, directory)
        work = os.path.join(directory, "work")
        os.makedirs(work)
        os.chdir(work)
        try:
            test_stand_in()
        finally:
            os.chdir(HERE)
            stop(process)
        base = os.path.join(directory, "start")
        os.makedirs(base)
        os.chdir(base)
        try:
            test_start(blender, base)
        finally:
            os.chdir(HERE)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
