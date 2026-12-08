"""Memory over a long session: 300 ordinary steps in one Blender, its size every 25 steps.

    AIF_LONGRUN=1 python3 tests/test_longrun.py /path/to/blender   # or a Python with bpy

Without AIF_LONGRUN=1 it prints `skipped: ...` and ends: it takes minutes, and the normal runs
of run_all.py stay as long as they were.

Every step is `python3 client.py ...` as a process of its own, the way an agent types it. The
steps go round in a cycle of twelve that an agent does all day: add an object, give it a
material, look --fast, add another one and undo it, checkpoint and restore, render one frame of
64x64, reset, scene, inspect. Names come back every few rounds (as they do when an agent builds
again), checkpoints too, so a session that holds only what the scene needs stays flat.

`ping` gives `rss_mb` of Blender after every 25th step. The first 50 steps are warm-up: Cycles,
the image buffers, the undo stack and Python's own pools grow to their working size there. From
step 50 to 300 it may grow by at most GROWTH_LIMIT MB; the curve is printed so a failure shows
where the memory went, and the line of the biggest jump names the step kind before it.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import ROOT, blender_path, check, finish  # noqa: E402

CLIENT = os.path.join(ROOT, "client.py")
# AIF_LONGRUN_STEPS: more steps for a hunt, the limit stays the same for the growth after WARM.
STEPS = int(os.environ.get("AIF_LONGRUN_STEPS") or 300)
EVERY = 25
WARM = 50
# Growth allowed from step 50 to step 300. The session itself is bounded: at most 9 objects,
# 9 materials, 3 checkpoints, Blender's undo steps, one 64x64 render result. Linux, bpy 5.3.1,
# five runs: the curve after step 50 moves between -45 and +5 MB (glibc gives freed memory
# back late, undo and checkpoint loads swap whole scenes), never upwards step after step.
# 100 MB is twice that spread. A probe that kept 8 MB per cycle of twelve steps (0.7 MB a
# step) grew by +138 MB and fails here; with the 150 MB first planned it passed.
GROWTH_LIMIT = 100
COMMAND_TIMEOUT = 300.0
SETUP = ("clear(1)\nrender_setup(64, 64, samples=2, engine='CYCLES')\nworld('#203040')\n"
         "camera((0, -12, 6), (0, 0, 0), lens=35)\nlight('SUN', 'Sun', 3)")
KINDS = ("cube", "sphere", "cylinder", "cone", "torus", "monkey", "ico", "plane")
COLORS = ("#e8463a", "#3a6ee8", "#6abe5a", "#f0c040", "#a050d0", "#40c0c0", "#d08040",
          "#808080")


def step_argv(i):
    """The command line of step i (from 0): a cycle of twelve kinds of step."""
    n = i // 12
    slot = n % 8
    kind = i % 12
    if kind == 0:
        return "add", ["run", "-c", "add({!r}, None, 'Thing{:d}', loc=({:d}, 0, 1))".format(
            KINDS[slot], slot, slot - 4)]
    if kind == 1:
        return "material", ["run", "-c",
                            "bpy.data.objects['Thing{:d}'].data.materials.clear(); "
                            "bpy.data.objects['Thing{:d}'].data.materials.append("
                            "pbr('Mat{:d}', {!r}, roughness={:.2f}))".format(
                                slot, slot, slot, COLORS[(slot + n) % 8], (n % 10) / 10)]
    if kind == 2:
        return "look", ["look", "out/look.jpg", "--fast"]
    if kind == 3:
        return "add", ["run", "-c", "add('cube', flat('Tmp', '#ffffff'), 'Tmp', loc=(0, 3, 1))"]
    if kind == 4:
        return "undo", ["undo"]
    if kind == 5:
        return "checkpoint", ["checkpoint", "cp{:d}".format(n % 3)]
    if kind == 6:
        return "run", ["run", "-c", "bpy.data.objects['Thing{:d}'].location.z += 0.5".format(
            slot)]
    if kind == 7:
        return "restore", ["restore", "cp{:d}".format(n % 3)]
    if kind == 8:
        return "render", ["render", "out/frames"]
    if kind == 9:
        return "reset", ["reset"]
    if kind == 10:
        return "scene", ["scene"]
    return "inspect", ["inspect", "Thing{:d}".format(slot)]


class Session:
    def __init__(self, work, env):
        self.work, self.env = work, env

    def __call__(self, *argv):
        try:
            process = subprocess.run([sys.executable, CLIENT, *argv], cwd=self.work,
                                     env=self.env, capture_output=True, text=True,
                                     timeout=COMMAND_TIMEOUT)
            return process.returncode, process.stdout + process.stderr
        except subprocess.TimeoutExpired:
            return "hung", ""

    def rss(self):
        code, text = self("ping")
        try:
            return json.loads(text.splitlines()[0])["rss_mb"] if code == 0 else None
        except (ValueError, IndexError, KeyError, TypeError):
            return None


def main():
    if os.environ.get("AIF_LONGRUN") != "1":
        print("skipped: AIF_LONGRUN=1 not set", flush=True)
        return 0
    blender = blender_path()
    work = tempfile.mkdtemp(prefix="aif-longrun-work-")
    session = tempfile.mkdtemp(prefix="aif-longrun-session-")
    os.chmod(session, 0o700)
    env = dict(os.environ, BLENDER_AI_FIRST_DIR=session, BLENDER_AI_FIRST_PORT="0")
    env.pop("BLENDER_AI_FIRST_BLENDER", None)
    agent = Session(work, env)
    time_start = time.monotonic()
    try:
        code, text = agent("start", "--blender", blender)
        if not check("start: a Blender runs", code == 0, text.strip()[-300:]):
            return finish()
        code, text = agent("run", "-c", "bpy.ops.wm.read_homefile(use_factory_startup=True)")
        code2, text2 = agent("run", "-c", SETUP)
        check("new scene and setup", code == 0 and code2 == 0, (text + text2).strip()[-300:])
        curve = [(0, agent.rss(), "")]
        failed = []
        for i in range(STEPS):
            what, argv = step_argv(i)
            code, text = agent(*argv)
            if code != 0:
                failed.append("step {:d} {:s}: exit {}: {:s}".format(
                    i + 1, " ".join(argv), code, text.strip()[-200:]))
            if (i + 1) % EVERY == 0:
                curve.append((i + 1, agent.rss(), what))
                print("step {:3d}  rss_mb {}".format(*curve[-1][:2]), flush=True)
        check("all {:d} steps ran, exit 0".format(STEPS), not failed, " | ".join(failed[:3]))
        sizes = dict((step, mb) for step, mb, _ in curve)
        check("ping gave rss_mb at every 25th step", all(mb for _, mb, _ in curve),
              str(curve))
        if sizes.get(WARM) and sizes.get(STEPS):
            growth = sizes[STEPS] - sizes[WARM]
            jumps = [(curve[k][1] - curve[k - 1][1], curve[k][0]) for k in range(1, len(curve))
                     if curve[k][1] and curve[k - 1][1]]
            jump = max(jumps) if jumps else (0, 0)
            check("Blender grows by at most {:d} MB from step {:d} to {:d}".format(
                GROWTH_LIMIT, WARM, STEPS), growth <= GROWTH_LIMIT,
                "{:+d} MB ({} -> {}), biggest jump {:+d} MB up to step {:d}".format(
                    growth, sizes[WARM], sizes[STEPS], jump[0], jump[1]))
        print("curve (step, MB): " + ", ".join(
            "({:d}, {})".format(step, mb) for step, mb, _ in curve), flush=True)
        print("{:.0f} s".format(time.monotonic() - time_start), flush=True)
    finally:
        agent("stop")
        shutil.rmtree(work, ignore_errors=True)
        shutil.rmtree(session, ignore_errors=True)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
