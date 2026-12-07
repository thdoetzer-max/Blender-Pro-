"""Tests for renders split across several Blenders (wave 18): render --detach N.

    python3 tests/test_parallel.py /path/to/blender       # or a Python with the bpy module

Starts one headless Blender and drives it through client.py, the way an agent does. N
Blenders in the background each render every Nth frame into the same folder.
"""
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import blender_path, check, finish, start, stop  # noqa: E402
from test_helpers import get, new_scene  # noqa: E402
from test_qc import cli  # noqa: E402

SCENE = '''
add("plane", flat("Ground", "#808080"), "Ground", size=40)
ball = add("sphere", pbr("Ball", "#3070d0"), "Ball", loc=(0, 0, 1))
key(ball, 1, location=(-3, 0, 1))
key(ball, 24, location=(3, 0, 1))
camera((0, -12, 3), (0, 0, 1))
light("SUN", "Sun", 3, rot=(40, 0, 30))
render_setup(64, 36, engine="WORKBENCH")
'''

SAME = '''
import numpy as np
a = aif_pixels(os.path.abspath({!r}))
b = aif_pixels(os.path.abspath({!r}))
result = round(float(np.abs(a - b).max()), 4)
'''


def wait_all(seconds=120):
    return cli("wait", "--timeout", str(seconds))


def test_parts():
    new_scene(24)
    get(SCENE)
    code, text = cli("render", "out/split", "--detach", "3")
    check("render --detach 3: three jobs, the frames shared out, back at once",
          code == 0 and text.strip() == "render-1 to render-3: 24 frames in 3 parts to out/split "
          "in the background; jobs, wait", text.strip())
    code, text = wait_all()
    lines = text.strip().split("\n")
    files = sorted(os.listdir("out/split")) if os.path.isdir("out/split") else []
    check("wait: all three done, 8 frames each, 24 files, each frame once",
          code == 0 and len(lines) == 3 and all(": done, 8 frames in" in line for line in lines)
          and files == ["{:04d}.png".format(n) for n in range(1, 25)], text.strip())
    cli("render", "out/one", "--start", "7", "--end", "7")
    found = get(SAME.format("out/split/0007.png", "out/one/0007.png"))
    check("a frame of a part is the frame this Blender renders", found == 0.0, str(found))
    code, text = cli("jobs")
    check("jobs lists every part", code == 0 and len(text.strip().split("\n")) == 3, text.strip())


def test_more_parts_than_frames():
    new_scene(2)
    get(SCENE)
    code, text = cli("render", "out/two", "--detach", "8")
    wait_all()
    check("more parts than frames: no more parts than frames",
          code == 0 and "2 frames in 2 parts" in text and
          sorted(os.listdir("out/two")) == ["0001.png", "0002.png"], text.strip())


def test_speed():
    if (os.cpu_count() or 1) < 4:
        # Four parts on fewer cores share them: four starts of Blender for nothing (CI: 2).
        print("test_speed: {:d} cores, fewer than the 4 parts, not checked".format(
            os.cpu_count() or 1))
        return
    new_scene(24)
    get(SCENE + 'render_setup(96, 54, samples=24, engine="CYCLES")')
    timings = {}
    # Twice, the better time of each: other programs on the machine (other tests at once)
    # take cores from one of them now and then.
    for attempt in range(2):
        for parts in (1, 4):
            began = time.monotonic()
            cli("render", "out/speed{:d}-{:d}".format(parts, attempt), "--detach", str(parts))
            wait_all(300)
            timings[parts] = min(timings.get(parts, 1e9), time.monotonic() - began)
        if timings[4] < 1.25 * timings[1]:
            break
    print("cycles, 24 frames: 1 part {:.1f} s, 4 parts {:.1f} s".format(timings[1], timings[4]))
    check("4 parts with a quarter of the cores each are no slower than one with all of them",
          timings[4] < 1.25 * timings[1] and
          len(os.listdir("out/speed4-0")) == 24, "1 part {:.1f} s, 4 parts {:.1f} s".format(
              timings[1], timings[4]))


def test_help():
    code, text = cli("help", "render")
    check("help render: --detach [N]", code == 0 and "[--detach [N]]" in text, text[:200])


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
            for test in (test_parts, test_more_parts_than_frames, test_speed, test_help):
                test()
        finally:
            os.chdir(HERE)
            stop(process)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
