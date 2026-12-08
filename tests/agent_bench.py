"""Benchmark with a real agent: briefs as a user says them, given to Claude Code (`claude -p`) in
a folder that holds this CLAUDE.md, client.py and its files, and nothing else. Success rate,
tokens, cost and time per brief, proven on what the agent delivered.

    python3 tests/agent_bench.py /path/to/blender [--model haiku] [--runs 1] [--briefs a,b]
        [--budget 1.0] [--turns 80] [--timeout 1500] [--claude PATH] [--json FILE] [--keep]

It costs real usage, so it is not part of run_all.py; test_agent_bench.py tests it with a fake
claude. Each run of a brief gets a fresh Blender and a fresh folder. The agent gets the permissions
of .claude/settings.json of this project (python3 client.py, Write and Edit in out/; anything else
is denied, --permission-mode dontAsk), no MCP servers and no user settings. When it is done the
benchmark proves the result itself: `check` of the delivered frames and video finds no E, and the
numbers the brief asks for hold. Tokens are what the API counted: input, cache writes, cache
reads and output; fresh are those without the cache reads (each turn reads the conversation so
far again, from the cache, at a tenth of the price); cost is what claude reports. Each folder
keeps agent.jsonl, the transcript.
"""
import argparse
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import ROOT, check, finish  # noqa: E402

CLIENT = os.path.join(ROOT, "client.py")
# What the agent gets of this folder: the files CLAUDE.md names and the settings of the project.
SHIPPED = ("CLAUDE.md", "client.py", "clientlib.py", "server.py", "kit.py", "qc.py")
SETTINGS = os.path.join(ROOT, ".claude", "settings.json")
NEW = 'bpy.ops.wm.read_homefile(use_factory_startup=True)'
CHAIR = ('clear(1)\n'
         'oak = pbr("Oak", "#9a6b3f")\n'
         'seat = add("cube", oak, "Seat", loc=(0, 0, 4.5), scale=(4.5, 4.5, 0.4))\n'
         'legs = [add("cube", oak, "Leg%d" % i, loc=(x, y, 2), scale=(0.4, 0.4, 4)) '
         'for i, (x, y) in enumerate([(-2, -2), (2, -2), (-2, 2), (2, 2)])]\n'
         'back = add("cube", oak, "Back", loc=(0, 2, 7), scale=(4.5, 0.4, 5))\n'
         'join([seat] + legs + [back], "Chair")\n')
# The box of the meshes of the open scene that are not flat (a floor plane is): min z, height.
SOLID_BOX = (
    'import mathutils\n'
    'zs = [(o.matrix_world @ mathutils.Vector(c)).z for o in bpy.context.scene.objects '
    'if o.type == "MESH" and o.dimensions.z > 0.02 for c in o.bound_box]\n'
    'print("BOX", min(zs), max(zs) - min(zs)) if zs else print("BOX none")\n')


class Prover:
    """Runs client.py in the folder of a brief, as the agent did, to prove what it delivered."""

    def __init__(self, work, environ):
        self.work, self.environ = work, environ

    def __call__(self, *argv, timeout=300):
        try:
            done = subprocess.run([sys.executable, CLIENT] + list(argv), cwd=self.work,
                                  env=self.environ, capture_output=True, text=True,
                                  timeout=timeout)
            return done.returncode, done.stdout + done.stderr
        except subprocess.TimeoutExpired:
            return None, "timed out"

    def path(self, *parts):
        return os.path.join(self.work, *parts)

    def frames(self, folder="out/frames"):
        try:
            return sorted(name for name in os.listdir(self.path(folder))
                          if name.lower().endswith(".png"))
        except OSError:
            return []


def png_size(path):
    try:
        with open(path, "rb") as fh:
            head = fh.read(24)
    except OSError:
        return None
    if head[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    return int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")


def number(pattern, text):
    match = re.search(pattern, text)
    return float(match.group(1)) if match else None


# Proofs: a function of the Prover that gives (ok, what it found).
def film(count):
    def proof(prove):
        frames = prove.frames()
        if len(frames) != count:
            return False, "{:d} frames in out/frames, not {:d}".format(len(frames), count)
        if not os.path.isfile(prove.path("out", "film.mp4")):
            return False, "no out/film.mp4"
        code, text = prove("check", "out/frames", "--video", "out/film.mp4")
        found = [line for line in text.splitlines() if line.startswith("E ")]
        return code == 0 and not found, (" | ".join(found) or text.strip())[-300:]
    proof.what = "{:d} frames and the film, check finds no E".format(count)
    return proof


def moves(first, second, percent):
    def proof(prove):
        frames = prove.frames()
        if len(frames) <= max(first, second):
            return False, "too few frames"
        code, text = prove("diff", "out/frames/" + frames[first], "out/frames/" + frames[second])
        share = number(r"(\d+(?:\.\d+)?)%", text)
        return code == 0 and share is not None and share > percent, text.strip()[-200:]
    proof.what = "frames {:d} and {:d} differ in more than {:g}%".format(first + 1, second + 1,
                                                                        percent)
    return proof


def still(path, width, height):
    def proof(prove):
        size = png_size(prove.path(path))
        return size == (width, height), "size {}".format(size)
    proof.what = "{:s} of {:d}x{:d}".format(path, width, height)
    return proof


def night(path):
    def proof(prove):
        code, text = prove("imgstats", path)
        bright, white = number(r"brightness (\d+(?:\.\d+)?)", text), number(
            r"(\d+(?:\.\d+)?)% white", text)
        return (code == 0 and bright is not None and bright < 0.35 and white is not None and
                white > 0.01), text.strip()[-200:]
    proof.what = "dark (brightness under 0.35) with a glowing spot (white pixels)"
    return proof


def rigged(prove):
    code, text = prove("run", "-c", 'print("RIGS", sum(o.type == "ARMATURE" '
                                    'for o in bpy.data.objects))')
    count = number(r"RIGS (\d+)", text)
    return code == 0 and count is not None and count >= 1, text.strip()[-200:]


rigged.what = "the scene has a rig"


def chair(prove):
    if not os.path.isfile(prove.path("out", "chair.blend")):
        return False, "no out/chair.blend"
    code, text = prove("run", "-c", "bpy.ops.wm.open_mainfile(filepath={!r})".format(
        prove.path("out", "chair.blend")))
    if code != 0:
        return False, text.strip()[-200:]
    code, text = prove("run", "-c", SOLID_BOX)
    match = re.search(r"BOX (-?[\d.e-]+) (-?[\d.e-]+)", text)
    if code != 0 or not match:
        return False, text.strip()[-200:]
    bottom, height = float(match.group(1)), float(match.group(2))
    return (abs(bottom) < 0.02 and abs(height - 1.0) < 0.05,
            "bottom z {:.3f}, height {:.3f}".format(bottom, height))


chair.what = "out/chair.blend: the chair stands on z 0 and is 1 m high"


def clean(prove):
    code, text = prove("check")
    found = [line for line in text.splitlines() if line.startswith("E ")]
    return code == 0 and not found, (" | ".join(found) or text.strip())[-300:]


clean.what = "check of the scene finds no E"


def bright(path, above):
    def proof(prove):
        code, text = prove("imgstats", path)
        value = number(r"brightness (\d+(?:\.\d+)?)", text)
        return code == 0 and value is not None and value > above, text.strip()[-200:]
    proof.what = "{:s} is bright (brightness over {:g})".format(path, above)
    return proof


def meshes(count):
    def proof(prove):
        code, text = prove("run", "-c", 'print("MESHES", sum(o.type == "MESH" and '
                                        'o.dimensions.z > 0.02 for o in bpy.data.objects))')
        found = number(r"MESHES (\d+)", text)
        return code == 0 and found is not None and found >= count, text.strip()[-200:]
    proof.what = "at least {:d} solid meshes".format(count)
    return proof

# (name, brief, setup, proofs). A setup is commands of client.py run in the folder of the brief
# before the agent starts.
BRIEFS = [
    ("turntable", "A glazed vase on a round table; the camera circles it once. 24 frames at "
     "320x180, rendered to out/frames, the film as out/film.mp4.", None,
     [film(24), moves(0, 11, 5)]),
    ("drop", "A ball falls on a stack of three boxes and they tumble. 30 frames at 320x180, "
     "rendered to out/frames, the film as out/film.mp4.", None,
     [film(30), moves(0, 29, 1)]),
    ("wave", "A bent arm on a rig waves from the elbow. 24 frames at 320x180, rendered to "
     "out/frames, the film as out/film.mp4.", None,
     [film(24), moves(0, 11, 0.5), rigged]),
    ("night", "A street lamp at night that glows: a still at 640x360 with a soft vignette, "
     "saved as out/night.png.", None,
     [still("out/night.png", 640, 360), night("out/night.png")]),
    ("import", "Take the chair model chair.glb in this folder, put it on the floor at 1 m high, "
     "and deliver the scene as out/chair.blend.",
     [("run", "-c", NEW), ("run", "-c", CHAIR), ("export", "chair.glb", "--objects", "Chair"),
      ("run", "-c", NEW)],
     [chair]),
    # Briefs no recipe covers: does the agent manage without code to start from?
    ("snowman", "A snowman of three snowballs with a carrot nose and two coal eyes, standing on "
     "snow: a still at 640x360, saved as out/snowman.png.", None,
     [still("out/snowman.png", 640, 360), bright("out/snowman.png", 0.35), meshes(3), clean]),
    ("bounce", "A ball bounces three times across the floor and squashes a little where it "
     "lands. 48 frames at 320x180, rendered to out/frames, the film as out/film.mp4.", None,
     [film(48), moves(0, 23, 0.5)]),
    ("orbit", "Three small moons circle a planet. 48 frames at 320x180, rendered to out/frames, "
     "the film as out/film.mp4.", None,
     [film(48), moves(0, 23, 0.3), meshes(4)]),
]
for _name, _brief, _setup, _proofs in BRIEFS:
    for _proof in _proofs:
        assert getattr(_proof, "what", None), _proof


def prepare(work):
    """A folder as the agent gets it: CLAUDE.md, client.py and its files, the settings. No out/,
    as in a fresh clone."""
    os.makedirs(os.path.join(work, ".claude"))
    for name in SHIPPED:
        shutil.copy2(os.path.join(ROOT, name), os.path.join(work, name))
    shutil.copy2(SETTINGS, os.path.join(work, ".claude", "settings.json"))


def permissions():
    """The allow and deny lists of the settings of this project."""
    with open(SETTINGS, encoding="utf-8") as fh:
        given = json.load(fh).get("permissions", {})
    return list(given.get("allow", [])), list(given.get("deny", []))


def command(args, brief):
    # Claude Code ignores the permissions of .claude/settings.json in a folder nobody trusted
    # yet, as these are: they go on the command line, as given there.
    allow, deny = permissions()
    # A claude that is a Python script (a stand-in, as in the tests) runs with this Python:
    # Windows runs no script by its first line.
    claude = [sys.executable, args.claude] if args.claude.endswith(".py") else [args.claude]
    return (claude + ["-p", brief, "--output-format", "stream-json", "--verbose",
             "--model", args.model, "--max-turns", str(args.turns),
             "--max-budget-usd", "{:g}".format(args.budget), "--permission-mode", "dontAsk",
             "--setting-sources", "project", "--strict-mcp-config", "--no-session-persistence",
             "--allowedTools"] + allow + ["--disallowedTools"] + deny)


def tally(lines):
    """What a stream-json transcript says: the result, tool calls, commands, pictures read.
    With background tasks claude writes a result each time it stops, and goes on when a task
    ends: turns and usage are per part, cost and modelUsage add up. The last result counts,
    turns and usage of all."""
    result, tools, commands, pictures, turns, parts = {}, {}, [], 0, 0, []
    for line in lines:
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if not isinstance(event, dict):
            continue
        if event.get("type") == "result":
            result = event
            turns += event.get("num_turns") or 0
            parts.append(event.get("usage") or {})
        if event.get("type") != "assistant":
            continue
        for block in (event.get("message") or {}).get("content") or []:
            if not isinstance(block, dict) or block.get("type") != "tool_use":
                continue
            name, given = block.get("name", "?"), block.get("input") or {}
            tools[name] = tools.get(name, 0) + 1
            if name == "Bash":
                commands.append(str(given.get("command", "")))
            if name == "Read" and re.search(r"\.(jpe?g|png)$", str(given.get("file_path", "")),
                                            re.I):
                pictures += 1
    usage = {"input": 0, "cache_write": 0, "cache_read": 0, "output": 0}
    models = result.get("modelUsage") or {}
    if models:
        for counted in models.values():
            usage["input"] += counted.get("inputTokens", 0)
            usage["cache_write"] += counted.get("cacheCreationInputTokens", 0)
            usage["cache_read"] += counted.get("cacheReadInputTokens", 0)
            usage["output"] += counted.get("outputTokens", 0)
    else:
        for counted in parts:
            usage["input"] += counted.get("input_tokens", 0)
            usage["cache_write"] += counted.get("cache_creation_input_tokens", 0)
            usage["cache_read"] += counted.get("cache_read_input_tokens", 0)
            usage["output"] += counted.get("output_tokens", 0)
    return dict(result=result, tools=tools, commands=commands, pictures=pictures, usage=usage,
                turns=turns, parts=len(parts))


def run_brief(args, base, environ, name, brief, setup, proofs, number_of_run):
    work = os.path.join(base, "{:s}-{:d}".format(name, number_of_run))
    session = os.path.join(base, "session-{:s}-{:d}".format(name, number_of_run))
    os.makedirs(session, mode=0o700)
    prepare(work)
    environ = dict(environ, BLENDER_AI_FIRST_DIR=session)
    prove = Prover(work, environ)
    row = dict(brief=name, run=number_of_run, ok=False, why="", turns=0, tokens=0, fresh=0,
               output=0, cost=0.0, seconds=0.0, commands=0, pictures=0, denied=0, proofs=[])
    started = prove("start", "--blender", args.blender, timeout=240)
    if started[0] != 0:
        row["why"] = "no Blender: " + started[1].strip()[-200:]
        return row
    try:
        for step in setup or ():
            done = prove(*step)
            if done[0] != 0:
                row["why"] = "setup failed: " + done[1].strip()[-200:]
                return row
        began = time.monotonic()
        transcript = os.path.join(work, "agent.jsonl")
        with open(transcript, "w", encoding="utf-8") as fh:
            try:
                agent = subprocess.run(command(args, brief), cwd=work, env=environ, stdout=fh,
                                       stderr=subprocess.PIPE, text=True, timeout=args.timeout)
                code, error = agent.returncode, agent.stderr
            except subprocess.TimeoutExpired:
                code, error = None, "the agent ran past {:g} s".format(args.timeout)
        row["seconds"] = round(time.monotonic() - began, 1)
        with open(transcript, encoding="utf-8") as fh:
            found = tally(fh)
        result = found["result"]
        row.update(turns=found["turns"], cost=round(result.get("total_cost_usd", 0.0), 4),
                   tokens=sum(found["usage"].values()), output=found["usage"]["output"],
                   fresh=sum(found["usage"].values()) - found["usage"]["cache_read"],
                   usage=found["usage"], tools=found["tools"],
                   commands=sum(1 for c in found["commands"] if "client.py" in c),
                   pictures=found["pictures"], denied=len(result.get("permission_denials") or []))
        if code != 0 or not result or result.get("is_error"):
            row["why"] = "agent: exit {}, {}".format(code, result.get("subtype") or
                                                     (error or "").strip()[-200:])
        for proof in proofs:
            try:
                ok, detail = proof(prove)
            except (OSError, ValueError) as exc:
                ok, detail = False, "{}: {}".format(type(exc).__name__, exc)
            row["proofs"].append(dict(what=proof.what, ok=bool(ok), found=detail))
        failed = [p["what"] for p in row["proofs"] if not p["ok"]]
        if failed and not row["why"]:
            row["why"] = "not proven: " + "; ".join(failed)
        row["ok"] = not row["why"]
        return row
    finally:
        prove("stop", timeout=90)


def table(rows):
    lines = ["{:<10s} {:>3s} {:>4s} {:>6s} {:>9s} {:>7s} {:>7s} {:>7s} {:>8s} {:>8s} "
             "{:>7s}".format("brief", "run", "ok", "turns", "tokens", "fresh", "output", "cost $",
                             "commands", "pictures", "seconds")]
    for row in rows:
        lines.append("{brief:<10s} {run:>3d} {ok:>4s} {turns:>6d} {tokens:>9d} {fresh:>7d} "
                     "{output:>7d} {cost:>7.3f} {commands:>8d} {pictures:>8d} "
                     "{seconds:>7.1f}".format(
                         **dict(row, ok="yes" if row["ok"] else "NO")))
        if not row["ok"]:
            lines.append("    " + row["why"][:300])
    return "\n".join(lines)


def summary(rows, model):
    done = [row for row in rows if row["ok"]]
    tokens = [row["tokens"] for row in rows]
    return dict(model=model, runs=len(rows), succeeded=len(done),
                rate=round(len(done) / len(rows), 3) if rows else 0.0,
                median_tokens=int(statistics.median(tokens)) if tokens else 0,
                median_fresh=int(statistics.median([row["fresh"] for row in rows]))
                if rows else 0,
                tokens_per_success=round(sum(tokens) / len(done)) if done else None,
                cost=round(sum(row["cost"] for row in rows), 4),
                median_seconds=statistics.median([row["seconds"] for row in rows]) if rows else 0)


def parse(argv):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("blender", help="Blender, or a Python with the bpy module")
    parser.add_argument("--model", default="haiku")
    parser.add_argument("--runs", type=int, default=1, help="runs of each brief")
    parser.add_argument("--briefs", default="", help="names, comma separated; default all")
    parser.add_argument("--budget", type=float, default=1.0, help="USD a run may cost at most")
    parser.add_argument("--turns", type=int, default=80, help="turns a run may take at most")
    parser.add_argument("--timeout", type=float, default=1500.0, help="seconds per run")
    parser.add_argument("--claude", default=shutil.which("claude") or "claude")
    parser.add_argument("--json", help="write the rows and the summary to this file")
    parser.add_argument("--keep", action="store_true", help="keep the folders, print the path")
    args = parser.parse_args(argv)
    names = [name for name, *_rest in BRIEFS]
    args.briefs = [b for b in args.briefs.split(",") if b] or names
    unknown = [b for b in args.briefs if b not in names]
    if unknown:
        parser.error("unknown brief {:s}; there are: {:s}".format(", ".join(unknown),
                                                                 ", ".join(names)))
    return args


def main(argv=None):
    args = parse(sys.argv[1:] if argv is None else argv)
    base = tempfile.mkdtemp(prefix="aif-agent-bench-")
    environ = dict(os.environ, BLENDER_AI_FIRST_PORT="0", BLENDER_AI_FIRST_BLENDER=args.blender)
    # An agent's tool gives up after 120 s: the agents render with the budget an agent has, not
    # with none as the tests (harness).
    environ.pop("BLENDER_AI_FIRST_RENDER_BUDGET", None)
    rows = []
    try:
        for name, brief, setup, proofs in BRIEFS:
            if name not in args.briefs:
                continue
            for run in range(1, args.runs + 1):
                row = run_brief(args, base, environ, name, brief, setup, proofs, run)
                rows.append(row)
                print(table([row]).splitlines()[-1 if row["ok"] else -2], flush=True)
        print(table(rows), flush=True)
        total = summary(rows, args.model)
        print("AGENT-BENCH " + json.dumps(dict(summary=total, rows=rows)), flush=True)
        if args.json:
            with open(args.json, "w", encoding="utf-8") as fh:
                json.dump(dict(summary=total, rows=rows), fh, indent=1)
        print("{model}: {succeeded} of {runs} briefs done ({rate:.0%}), median {median_tokens} "
              "tokens ({median_fresh} fresh), {cost} USD".format(**total), flush=True)
        check("every brief done: {:d} of {:d}".format(total["succeeded"], total["runs"]),
              rows and total["succeeded"] == total["runs"])
    finally:
        if args.keep:
            print("kept:", base)
        else:
            shutil.rmtree(base, ignore_errors=True)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
