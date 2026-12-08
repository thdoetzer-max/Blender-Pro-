"""Tests for renders in the background (wave 17): render --detach, jobs, wait, jobs --cancel.

    python3 tests/test_jobs.py /path/to/blender       # or a Python with the bpy module

Starts one headless Blender and drives it through client.py, the way an agent does. A second
Blender renders in the background; the first stays free meanwhile.
"""
import os
import re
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
ball = add("sphere", flat("Ball", "#3070d0"), "Ball", loc=(0, 0, 1))
key(ball, 1, location=(-3, 0, 1))
key(ball, 24, location=(3, 0, 1))
camera((0, -12, 3), (0, 0, 1))
render_setup(64, 36, engine="WORKBENCH")
'''

# Share of blue and of red pixels of a frame file.
MEAN = '''
px = aif_pixels(os.path.abspath({!r}))[:, :, :3]
result = [round(float((px[:, :, 2] > px[:, :, 0] + 0.2).mean()), 3),
          round(float((px[:, :, 0] > px[:, :, 2] + 0.2).mean()), 3)]
'''


def test_detach():
    new_scene(24)
    get(SCENE)
    began = time.monotonic()
    code, text = cli("render", "out/bg", "--detach")
    took = time.monotonic() - began
    check("render --detach: back at once with the job's name and how many frames",
          code == 0 and text.strip() == "render-1: 24 frames to out/bg in the background; jobs, wait"
          and took < 5, "{} ({:.1f} s)".format(text.strip(), took))
    # Workbench shows the display color of a material.
    get('bpy.data.materials["Ball"].diffuse_color = (1, 0, 0, 1)')
    found = get('result = len(bpy.data.objects)')
    check("this Blender answers while the other renders", found == 4, str(found))
    code, text = cli("jobs")
    check("jobs: one line a job, how far it is",
          code == 0 and text.startswith("render-1: "), text.strip())
    code, text = cli("wait", "--timeout", "90")
    files = sorted(os.listdir("out/bg")) if os.path.isdir("out/bg") else []
    check("wait: until it is done, then how long it took",
          code == 0 and text.startswith("render-1: done, 24 frames in ") and len(files) == 24,
          "{}; {} files".format(text.strip(), len(files)))
    cli("render", "out/here", "--start", "24", "--end", "24")
    there = get(MEAN.format("out/bg/0024.png"))
    here = get(MEAN.format("out/here/0024.png"))
    check("the frames are the scene as it was when detached: blue, not the red of later",
          isinstance(there, list) and there[0] > 0.01 and there[1] == 0 and
          isinstance(here, list) and here[1] > 0.01 and here[0] == 0,
          "background blue/red {}, now {}".format(there, here))
    code, text = cli("render", "out/rest", "--start", "1", "--end", "4", "--every", "2", "--detach")
    cli("wait", "render-2", "--timeout", "60")
    check("render --detach takes --start --end --every as render does",
          sorted(os.listdir("out/rest")) == ["0001.png", "0003.png"], str(os.listdir("out/rest")))


def test_cancel():
    get('render_setup(640, 360, samples=64, engine="CYCLES")')
    code, text = cli("render", "out/long", "--detach")
    job = text.split(":")[0]
    time.sleep(3)
    code, text = cli("jobs", "--cancel", job)
    check("jobs --cancel ID: it stops, said in one line", code == 0 and
          text.startswith(job + ": cancelled at "), text.strip())
    code, text = cli("wait", job, "--timeout", "5")
    check("and it stays cancelled", text.startswith(job + ": cancelled"), text.strip())
    code, text = cli("wait", "render-99")
    check("wait for a job that is not there: one line", code == 1 and "No job render-99" in text,
          text.strip())


def test_timeout():
    code, text = cli("render", "out/slow", "--detach")
    job = text.split(":")[0]
    began = time.monotonic()
    code, text = cli("wait", job, "--timeout", "2")
    took = time.monotonic() - began
    check("wait --timeout 2: back after 2 s with how far it is, the job goes on",
          code == 0 and 1.5 < took < 6 and "/" in text and "frames" in text,
          "{} ({:.1f} s)".format(text.strip(), took))
    cli("jobs", "--cancel", job)


def test_budget():
    """A render that would take longer than the step should: the frames so far, the rest in
    the background (BLENDER_AI_FIRST_RENDER_BUDGET, 80 s; here 0.05 s)."""
    new_scene(12)
    get(SCENE + 'render_setup(64, 36, samples=4, engine="CYCLES")')
    os.environ["BLENDER_AI_FIRST_RENDER_BUDGET"] = "0.05"
    try:
        code, text = cli("render", "out/budget")
        match = re.match(r"(\d+) of 12 frames in out/budget, \S+ s a frame: all would take about "
                         r"\S+ s, the other (\d+) render in the background: (render-\d+): \2 "
                         r"frames to out/budget in the background; jobs, wait \(render --wait: "
                         r"all in the step\)\n$", text)
        here = len(os.listdir("out/budget"))
        check("render longer than it may take in a step: the first frames, the rest in the "
              "background, in one line", code == 0 and match and int(match.group(1)) == here and
              0 < here < 12, text)
        if match:
            cli("wait", match.group(3), "--timeout", "90")
        check("and then all 12 frames are there", len(os.listdir("out/budget")) == 12,
              str(sorted(os.listdir("out/budget"))))
        code, text = cli("render", "out/whole", "--wait")
        check("render --wait: all in the step, however long", code == 0 and
              text.startswith("12 frames in out/whole, ") and
              len(os.listdir("out/whole")) == 12, text)
    finally:
        os.environ["BLENDER_AI_FIRST_RENDER_BUDGET"] = "0"


def test_help():
    code, text = cli("help", "render")
    check("help render: --detach, jobs, wait",
          code == 0 and "--detach" in text and "\n  jobs [--cancel ID]" in text and
          "\n  wait [ID]" in text, text[:200])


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
            for test in (test_detach, test_cancel, test_timeout, test_budget, test_help):
                test()
        finally:
            os.chdir(HERE)
            stop(process)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
