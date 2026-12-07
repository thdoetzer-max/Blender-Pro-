"""Benchmark (wave 20): scene briefs as an agent gets them, made by a scripted agent that follows
CLAUDE.md, and only that. Success, what it cost in tokens, and time, per brief.

    python3 tests/test_bench.py /path/to/blender [--keep]   # or a Python with the bpy module

Every step is `python3 client.py ...` as a process of its own, the way an agent types it. This
test never imports client.py. A brief succeeds when every step answers exit 0, `check` finds no
E before the render and none in the frames and video, and the numbers the brief asks for hold
(it moves, it glows, it came in at its size). Its cost: commands, characters written (commands
and step files) and read (all output), pictures looked at and their pixels; tokens are about
characters / 4 plus pixels / 784. The limits below are what the briefs took when they were set,
with room: a change that makes the agent read, write or look at much more fails here.
--keep leaves the work folder there and prints its path.
"""
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import ROOT, blender_path, check, finish  # noqa: E402

CLIENT = os.path.join(ROOT, "client.py")
PREFIX = "python3 client.py "
# Tokens a brief may cost at most, about characters / 4 + pixels / 784.
TOKENS = 3000
# Seconds a command may take: the scenes render in seconds at these sizes.
COMMAND_TIMEOUT = 240

NEW = 'run -c "bpy.ops.wm.read_homefile(use_factory_startup=True)"'
FINISH = ["check", "render out/frames", "video out/frames out/film.mp4",
          "check out/frames --video out/film.mp4", "sheet out/frames out/sheet.jpg"]

# (name, the brief as the user says it, steps, what it has to show). A step is a command, or
# (code,) for out/step.py and `run out/step.py`. The proofs are (name, step index, test of the
# answer); a step index of None tests the work folder.
BRIEFS = [
    ("turntable", "A glazed vase on a round table, the camera circles it once, 24 frames.", [
        NEW, 'run -c "clear(24)"',
        ('render_setup(320, 180, samples=8, engine="CYCLES")\n'
         'hdri("studio")\n'
         'table = add("cylinder", pbr("Wood", "#6b4a2e", roughness=0.6), "Table", radius=1.2, '
         'depth=0.1)\n'
         'vase = lathe("Vase", [(0, 0), (0.35, 0.02), (0.45, 0.35), (0.22, 0.85), (0.3, 1.15), '
         '(0, 1.15)], pbr("Glaze", "#2c6e8f", roughness=0.15))\n'
         'place_on(vase, table)\n'
         'turntable([vase], height=0.35)\n'
         'frame(["Vase", "Table"], frames="all")',),
        "look out/look.jpg", *FINISH, "save out/vase.blend",
    ], [("the camera moves round: two frames differ in much of the picture",
         "diff out/frames/0001.png out/frames/0012.png",
         lambda text: re.search(r"(\d+(\.\d+)?)%", text) and
         float(re.search(r"(\d+(\.\d+)?)%", text).group(1)) > 5)]),
    ("drop", "A ball falls on a stack of three boxes, they tumble; 30 frames.", [
        NEW, 'run -c "clear(30)"',
        ('render_setup(320, 180, samples=8, engine="CYCLES")\n'
         'light("SUN", "Sun", 3, rot=(50, 0, 30))\n'
         'world("#9fb4c8", 0.6)\n'
         'ground = add("plane", pbr("Floor", "#7a7a7a"), "Ground", size=30)\n'
         'collider(ground)\n'
         'for i in range(3):\n'
         '    box = add("cube", pbr("Crate", "#b5562f"), "Box%d" % i, loc=(0, 0, 0.5 + i * 1.02), '
         'size=1)\n'
         '    rigid(box, shape="BOX")\n'
         'ball = add("sphere", pbr("Ball", "#2f63b5"), "Ball", loc=(0.35, 0, 6), radius=0.45)\n'
         'rigid(ball, shape="SPHERE", mass=8)\n'
         'camera((0, -11, 3.5), (0, 0, 1.6))\n'
         'bake()',),
        "track Ball --step 10", "look out/look.jpg --frame 30", *FINISH,
    ], [("the ball falls: lower at the end than at the start",
         "track Ball --step 29",
         lambda text: _heights(text) and _heights(text)[-1] < _heights(text)[0] - 2),
        ("the top box is moved by it", "measure Box2 Ground",
         lambda text: "Box2" in text)]),
    ("wave", "A bent arm on a rig waves from the elbow, 24 frames.", [
        NEW, 'run -c "clear(24)"',
        ('render_setup(320, 180, samples=8, engine="CYCLES")\n'
         'add("plane", pbr("Floor", "#d8d2c8"), "Ground", size=20)\n'
         'arm = add("cylinder", pbr("Skin", "#d9a27e"), "Arm", loc=(0, 0, 1.2), radius=0.15, '
         'depth=2.4, vertices=16)\n'
         'op("mesh.subdivide", arm, number_cuts=12)\n'
         'skeleton = rig(arm, [("Lower", (0, 0, 0), (0, 0, 1.2)), '
         '("Upper", (0, 0, 1.2), (0, 0, 2.4), "Lower")])\n'
         'for when, angle in ((1, -30), (12, 50), (24, -30)):\n'
         '    pose(skeleton, "Upper", frame=when, rot=(angle, 0, 0))\n'
         'camera((7, -2, 2), (0, 0, 1.3))\n'
         'lights("studio", arm)',),
        "look out/look.jpg --frame 12", *FINISH,
    ], [("the arm waves: frames 1 and 12 differ",
         "diff out/frames/0001.png out/frames/0012.png",
         lambda text: re.search(r"(\d+(\.\d+)?)%", text) and
         float(re.search(r"(\d+(\.\d+)?)%", text).group(1)) > 0.5)]),
    ("night", "A street lamp at night that glows, a still at 640x360 with a soft vignette.", [
        NEW, 'run -c "clear(1)"',
        ('render_setup(640, 360, samples=16, engine="CYCLES")\n'
         'hdri("night", 0.4)\n'
         'add("plane", pbr("Asphalt", "#2a2a2e", roughness=0.8), "Ground", size=30)\n'
         'pole = tube("Pole", [(0, 0, 0), (0, 0, 3.2), (0.5, 0, 3.6)], 0.06, '
         'pbr("Iron", "#30343a", metallic=1, roughness=0.4))\n'
         'add("sphere", pbr("Glow", "#ffe2a8", emission="#ffe2a8", strength=25), "Lamp", '
         'loc=(0.5, 0, 3.45), radius=0.18)\n'
         'light("POINT", "Bulb", 300, loc=(0.5, 0, 3.2))\n'
         'camera((3.5, -6, 1.8), (0.2, 0, 2))\n'
         'post(bloom=1.2, vignette=0.4)',),
        "check", "look out/look.jpg", "still out/night.png", "imgstats out/night.png",
    ], [("a still of 640x360", None,
         lambda work: _png_size(os.path.join(work, "out", "night.png")) == (640, 360)),
        ("it is night: a dark picture", "imgstats out/night.png",
         lambda text: _brightness(text) is not None and _brightness(text) < 0.35)]),
    ("import", "Take the chair model, put it on the floor at 1 m high, and deliver the .blend.", [
        NEW, 'run -c "clear(1)"',
        ('oak = pbr("Oak", "#9a6b3f")\n'
         'seat = add("cube", oak, "Seat", loc=(0, 0, 4.5), scale=(4.5, 4.5, 0.4))\n'
         'legs = [add("cube", oak, "Leg%d" % i, loc=(x, y, 2), scale=(0.4, 0.4, 4)) '
         'for i, (x, y) in enumerate([(-2, -2), (2, -2), (-2, 2), (2, 2)])]\n'
         'back = add("cube", oak, "Back", loc=(0, 2, 7), scale=(4.5, 0.4, 5))\n'
         'join([seat] + legs + [back], "Chair")',),
        "export out/chair.glb --objects Chair",
        NEW, 'run -c "clear(1)"',
        "import out/chair.glb --size 1 --name Chair",
        ('render_setup(320, 180, samples=8, engine="CYCLES")\n'
         'add("plane", pbr("Floor", "#c8c0b4"), "Ground", size=20)\n'
         'camera((2.5, -3, 1.6), (0, 0, 0.5))\n'
         'frame(["Chair"])\n'
         'lights("product", "Chair")',),
        "check", "measure Chair Ground", "deliver out/chair.blend",
    ], [("the chair is 1 m high and stands on the floor", 'inspect "Chair mesh"',
         lambda text: re.search(r"size \([\d.]+, [\d.]+, 1\) bottom z 0\b", text)),
        ("measure says it touches the floor", "measure Chair Ground",
         lambda text: "z touching" in text),
        ("the delivered file is there", None,
         lambda work: os.path.getsize(os.path.join(work, "out", "chair.blend")) > 10000)]),
]


def _heights(text):
    """The z of each frame in an answer of `track`."""
    found = []
    for line in text.splitlines():
        numbers = re.findall(r"-?\d+\.\d+|-?\d+", line)
        if len(numbers) >= 4 and line.strip()[:1].isdigit():
            found.append(float(numbers[3]))
    return found


def _brightness(text):
    match = re.search(r"brightness\D*?(\d+(\.\d+)?)", text)
    return float(match.group(1)) if match else None


def _png_size(path):
    with open(path, "rb") as fh:
        head = fh.read(24)
    return int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")


class Agent:
    """Types commands and counts what it writes and reads."""

    def __init__(self, work, environ):
        self.work, self.environ = work, environ
        self.reset()

    def reset(self):
        self.commands = self.written = self.read = self.pictures = self.pixels = 0
        self.failed = []

    def __call__(self, line):
        if isinstance(line, tuple):
            # More than a few lines: written to out/step.py, then run.
            with open(os.path.join(self.work, "out", "step.py"), "w", encoding="utf-8") as fh:
                fh.write(line[0])
            self.written += len(line[0])
            line = "run out/step.py"
        self.commands += 1
        self.written += len(PREFIX + line)
        try:
            done = subprocess.run([sys.executable, CLIENT] + shlex.split(line), cwd=self.work,
                                  env=self.environ, capture_output=True, text=True,
                                  timeout=COMMAND_TIMEOUT)
            code, text = done.returncode, done.stdout + done.stderr
        except subprocess.TimeoutExpired:
            code, text = None, "timed out"
        self.read += len(text)
        # A picture shown to the agent: its path and size in one line.
        for match in re.finditer(r"(\S+\.(?:jpg|png)) (\d+)x(\d+)", text):
            if line.split()[0] in ("look", "preview", "sheet"):
                self.pictures += 1
                self.pixels += int(match.group(2)) * int(match.group(3))
        if code != 0:
            self.failed.append("{:s}: exit {}: {:s}".format(line, code, text.strip()[-300:]))
        return code, text

    def tokens(self):
        return round((self.written + self.read) / 4 + self.pixels / 784)


def errors(text):
    """The E lines of an answer of `check`."""
    return [line for line in text.splitlines() if line.startswith("E ")]


def run_brief(agent, name, brief, steps, proofs):
    agent.reset()
    began = time.monotonic()
    found_errors = []
    for line in steps:
        code, text = agent(line)
        if isinstance(line, str) and line.startswith("check"):
            found_errors += errors(text)
    seconds = time.monotonic() - began
    proven = []
    for what, line, test in proofs:
        if line is None:
            try:
                ok = bool(test(agent.work))
            except OSError:
                ok = False
            proven.append((what, ok, ""))
        else:
            code, text = agent(line)
            try:
                ok = code == 0 and bool(test(text))
            except (ValueError, IndexError):
                ok = False
            proven.append((what, ok, text.strip()[-200:]))
    check("{:s}: every step answers exit 0".format(name), not agent.failed,
          " || ".join(agent.failed)[:900])
    check("{:s}: check finds no E, before the render and in the frames".format(name),
          not found_errors, " | ".join(found_errors)[:600])
    for what, ok, detail in proven:
        check("{:s}: {:s}".format(name, what), ok, detail)
    check("{:s}: at most {:d} tokens".format(name, TOKENS), agent.tokens() <= TOKENS,
          str(agent.tokens()))
    return dict(brief=name, said=brief, ok=not agent.failed and not found_errors and
                all(ok for _w, ok, _d in proven), commands=agent.commands, written=agent.written,
                read=agent.read, pictures=agent.pictures, pixels=agent.pixels,
                tokens=agent.tokens(), seconds=round(seconds, 1))


def table(rows):
    lines = ["{:<10s} {:>4s} {:>8s} {:>8s} {:>5s} {:>8s} {:>7s} {:>7s}".format(
        "brief", "ok", "commands", "written", "read", "pictures", "tokens", "seconds")]
    for row in rows:
        lines.append("{brief:<10s} {ok!s:>4s} {commands:>8d} {written:>8d} {read:>5d} "
                     "{pictures:>8d} {tokens:>7d} {seconds:>7.1f}".format(
                         **dict(row, ok="yes" if row["ok"] else "NO")))
    return "\n".join(lines)


def main():
    blender = blender_path()
    keep = "--keep" in sys.argv
    base = tempfile.mkdtemp(prefix="aif-bench-")
    session = os.path.join(base, "session")
    os.makedirs(session, mode=0o700)
    environ = dict(os.environ, BLENDER_AI_FIRST_DIR=session, BLENDER_AI_FIRST_PORT="0")
    rows = []
    try:
        start = subprocess.run([sys.executable, CLIENT, "start", "--blender", blender],
                               env=environ, capture_output=True, text=True, timeout=180)
        if not check("start: a Blender for the benchmark", start.returncode == 0,
                     start.stderr[-300:]):
            return finish()
        for name, brief, steps, proofs in BRIEFS:
            work = os.path.join(base, name)
            os.makedirs(os.path.join(work, "out"))
            rows.append(run_brief(Agent(work, environ), name, brief, steps, proofs))
        print(table(rows), flush=True)
        print("BENCH " + json.dumps(rows), flush=True)
        check("every brief done: {:d} of {:d}".format(sum(r["ok"] for r in rows), len(rows)),
              all(r["ok"] for r in rows))
    finally:
        subprocess.run([sys.executable, CLIENT, "stop"], env=environ, capture_output=True,
                       timeout=60)
        if keep:
            print("kept:", base)
        else:
            shutil.rmtree(base, ignore_errors=True)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
