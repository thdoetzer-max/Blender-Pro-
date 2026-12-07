"""Tests for going back and seeing what a step changed: `undo [N]`, `run --atomic`, and the line
on stderr after `run` that says what the step added, removed and moved.

    python3 tests/test_undo.py /path/to/blender       # or a Python with the bpy module

All through `client.py` as an agent uses it. Also with what else touches the scene or the steps:
checkpoint and restore, reset, a step stopped by its timeout, a client that was killed.
"""
import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import harness  # noqa: E402
from harness import ROOT, blender_path, check, finish  # noqa: E402
import client  # noqa: E402

CLIENT = os.path.join(ROOT, "client.py")
NEW_SCENE = "bpy.ops.wm.read_homefile(use_factory_startup=True)"
NOTHING = "Nothing to undo: the history starts when Blender starts or loads a file\n"
STOPPED = "TimeoutError: stopped after 0.5 s; give it more with --timeout S\n"
RED = "flat('Red', '#e8463a')"


def cli(*argv):
    """Run a client.py command like an agent. Returns (exit code, stdout, stderr)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = client.main(list(argv))
        except SystemExit as ex:
            code = ex.code
    return code, out.getvalue(), err.getvalue()


def show(result):
    return "exit {!r}, out {!r}, err {!r}".format(result[0], result[1][-300:], result[2][-300:])


def value(code):
    """The result of a step. What it changed is said on stderr, not part of the value."""
    exit_code, out, err = cli("run", "-c", code)
    if exit_code:
        raise RuntimeError(out + err)
    return json.loads(out) if out else None


def objects():
    return value("result = sorted(ob.name for ob in bpy.data.objects)")


def new_scene():
    """A fresh scene without objects, as CLAUDE.md says: the file, then clear()."""
    for code in (NEW_SCENE, "clear()"):
        result = cli("run", "-c", code)
        if result[0]:
            raise RuntimeError(show(result))


def background(*argv):
    """client.py as a process that the test kills, as the tool of an agent does."""
    return subprocess.Popen([sys.executable, CLIENT, *argv], stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL)


def wait_file(path, timeout=60.0):
    end = time.monotonic() + timeout
    while not os.path.exists(path):
        if time.monotonic() > end:
            raise RuntimeError("no " + path)
        time.sleep(0.05)


def kill(process):
    process.kill()
    process.wait()


# -----------------------------------------------------------------------------
# The line on what a step changed

def test_changes():
    new_scene()
    result = cli("run", "-c", "crate = add('cube', {:s}, 'Crate')".format(RED))
    check("a step that adds says so in one line on stderr: + its objects, + material its "
          "materials", result == (0, "", "+ Crate; + material Red\n"), show(result))
    cli("run", "-c", "lamp = light('POINT', 'Lamp', 100, loc=(0, 0, 3))")
    result = cli("run", "-c", "crate.location.x = 1\nlamp.location.z = 4")
    check("objects that a step moved, turned or scaled are counted: ~ N moved",
          result == (0, "", "~ 2 moved\n"), show(result))
    result = cli("run", "-c", "crate.scale = (2, 2, 2)")
    check("a transform is seen at once, without an update of the depsgraph",
          result == (0, "", "~ 1 moved\n"), show(result))
    result = cli("run", "-c", "delete('Lamp')")
    check("removed objects: - names, after the result of the step on stdout",
          result == (0, "1\n", "- Lamp\n"), show(result))
    result = cli("run", "-c", "result = sorted(ob.name for ob in bpy.data.objects)")
    check("a step that changed nothing prints no line", result == (0, '["Crate"]\n', ""),
          show(result))
    result = cli("run", "-c", "for i in range(6):\n    add('cube', {:s}, 'Box%d' % i, "
                              "loc=(i, 3, 0))".format(RED))
    check("more than 4 names: the first 4 and how many more",
          result == (0, "", "+ Box0, Box1, Box2, Box3 +2 more\n"), show(result))
    raw = "bpy.ops.mesh.primitive_monkey_add()\nbpy.data.materials.new('Wood')"
    first = cli("run", "-c", raw)
    again = cli("run", "-c", raw)
    check("names that are copies of existing ones stand out: the step ran twice",
          first == (0, "", "+ Suzanne; + material Wood\n") and again == (
              0, "", "+ Suzanne.001 (copy: step ran twice?); + material Wood.001 "
                     "(copy: step ran twice?)\n"), show(first) + " / " + show(again))
    result = cli("run", "-c", "scatter(bpy.data.objects['Box0'], 3)")
    check("the copies that scatter() and ring() make on purpose are not called copies",
          result[0] == 0 and result[2].startswith("+ Box0.001, Box0.002") and
          "copy" not in result[2], show(result))
    result = cli("run", "-c", "flat('Spare', '#ffffff')\nbpy.data.materials.remove("
                              "bpy.data.materials['Wood.001'])")
    check("materials that came and went", result == (
        0, "", "+ material Spare; - material Wood.001\n"), show(result))
    result = cli("run", "--quiet", "-c", "quiet = add('cube', {:s}, 'Quiet')".format(RED))
    check("run --quiet prints no line on the changes", result == (0, "", ""), show(result))
    result = cli("run", "-c", "add('cube', {:s}, 'Half')\n1 / 0".format(RED))
    check("a step that fails says what it left, after the error",
          result[0] == 1 and result[2].endswith(
              "ZeroDivisionError: division by zero\n+ Half\n"), show(result))


def test_cost():
    """The line and the undo history cost little, also with 2000 objects."""
    new_scene()
    result = cli("run", "-c", "for i in range(2000):\n"
                              "    ob = bpy.data.objects.new('Many%04d' % i, None)\n"
                              "    ob.location = (i % 50, i // 50, 0)\n"
                              "    bpy.context.scene.collection.objects.link(ob)")
    check("2000 new objects: still one short line",
          result == (0, "", "+ Many0000, Many0001, Many0002, Many0003 +1996 more\n"),
          show(result))
    # The functions of server.py around a step, found through the kit.
    costs = value(
        "import time\nserver = _aif['_undo'].__globals__\n"
        "start = time.perf_counter()\nbefore = server['_snapshot']()\n"
        "line = server['_changes'](before, server['_snapshot']())\n"
        "middle = time.perf_counter()\nserver['_undo_push']()\nend = time.perf_counter()\n"
        "result = [line, (middle - start) * 1000, (end - middle) * 1000]")
    print("      2000 objects: snapshots and line {:.1f} ms, undo push {:.1f} ms".format(
        *costs[1:]))
    check("the snapshots before and after a step and the line take under 50 ms with 2000 "
          "objects", costs[0] == "" and costs[1] < 50.0, costs)
    check("an undo step of 2000 objects takes under 200 ms", costs[2] < 200.0, costs)
    start = time.monotonic()
    result = cli("run", "-c", "bpy.data.objects['Many0007'].location.z = 1")
    seconds = time.monotonic() - start
    check("a step that moves one of 2000 objects says so",
          result == (0, "", "~ 1 moved\n") and seconds < 5.0, show(result))
    start = time.monotonic()
    result = cli("undo", "2")
    seconds = time.monotonic() - start
    check("undo 2 takes back the 2000 objects in a few seconds at most",
          result == (0, "undid 2 steps: - Many0000, Many0001, Many0002, Many0003 +1996 more; "
                        "variables now invalid: ob\n", "") and objects() == [] and seconds < 20.0,
          "{:.1f} s, {:s}".format(seconds, show(result)))


# -----------------------------------------------------------------------------
# undo

def test_undo():
    new_scene()
    cli("run", "-c", "crate = add('cube', {:s}, 'Crate')".format(RED))
    cli("run", "-c", "lamp = light('POINT', 'Lamp', 100, loc=(0, 0, 3))\nparts = [crate, lamp]")
    cli("run", "-c", "result = len(bpy.data.objects)")
    cli("run", "-c", "print(crate.name)")
    result = cli("undo")
    check("undo takes back the last step that changed the scene, the queries after it are "
          "passed over; it says what it took back and which variables point to nothing now",
          result == (0, "undid 1 step: - Lamp; variables now invalid: lamp, parts\n", "") and
          objects() == ["Crate"], show(result))
    state = value("try:\n    lamp.name\n    result = 'alive'\nexcept ReferenceError:\n"
                  "    result = 'ReferenceError'\nresult = [result, parts[0].name]")
    check("such a variable raises ReferenceError, never crashes; a list is pointed again in "
          "its items", state == ["ReferenceError", "Crate"], state)

    cli("run", "-c", "bpy.data.materials['Red'].diffuse_color = (0, 1, 0, 1)")
    result = cli("run", "-c", "crate.location.x = 3")
    cli("run", "-c", "result = list(crate.location)")
    undone = cli("undo")
    state = value("result = [crate.name, crate.location.x]")
    check("a variable that points to an object is pointed to it again after undo",
          result == (0, "", "~ 1 moved\n") and undone == (0, "undid 1 step: ~ 1 moved\n", "")
          and state == ["Crate", 0.0], show(undone) + " " + str(state))
    undone = cli("undo")
    color = value("result = list(bpy.data.materials['Red'].diffuse_color)")
    check("undo takes back a change that the line does not show (a material color), and "
          "only that step", undone == (0, "undid 1 step\n", "") and color[1] < 0.5 and
          objects() == ["Crate"], show(undone) + " " + str(color))
    cli("run", "-c", "crate['tag'] = 7")
    undone = cli("undo")
    check("even a custom property counts as a change",
          undone == (0, "undid 1 step\n", "") and value("result = 'tag' in crate") is False,
          show(undone))

    cli("run", "-c", "mod = modifier(crate, 'BEVEL', width=0.1)")
    cli("run", "-c", "a = add('cube', {:s}, 'A')".format(RED))
    cli("run", "-c", "b = add('cube', {:s}, 'B')".format(RED))
    undone = cli("undo", "3")
    state = value("result = [mod is None, len(crate.modifiers), crate.name]")
    check("undo N takes back N steps; a variable that pointed into data that is gone is None, "
          "not memory that was freed",
          undone == (0, "undid 3 steps: - A, B; variables now invalid: mod, a, b\n", "") and
          state == [True, 0, "Crate"], show(undone) + " " + str(state))

    result = cli("run", "-c", "add('cube', {:s}, 'Half')\n1 / 0".format(RED))
    undone = cli("undo")
    check("undo takes back what a step that failed left", result[0] == 1 and
          undone == (0, "undid 1 step: - Half\n", "") and objects() == ["Crate"],
          show(undone))
    check("helpers work after undo, as before",
          value("result = add('cube', {:s}, 'After').name".format(RED)) == "After")

    undone = cli("undo", "50")
    check("undo N with fewer steps in the history goes back as far as it can and says so",
          re.fullmatch(r"undid [0-9]+ of 50 steps, no more history: .*\n", undone[1]) and
          undone[0] == 0 and objects() == ["Camera", "Cube", "Light"], show(undone))
    result = cli("undo")
    check("undo at the start of the history: one line on stderr, exit 1",
          result == (1, "", NOTHING), show(result))
    result = cli("undo", "0")
    check("undo 0 is refused by the client in one line", result[0] == 2 and
          result[2].count("\n") == 1 and "less than 1" in result[2], show(result))


def test_history_edges():
    cli("run", "-c", NEW_SCENE)
    result = cli("undo")
    check("a step that loaded a file starts the history: nothing before it to undo",
          result == (1, "", NOTHING) and objects() == ["Camera", "Cube", "Light"], show(result))
    cli("run", "-c", "clear()")
    cli("run", "-c", "add('cube', {:s}, 'Keep')".format(RED))
    cli("checkpoint", "keep")
    result = cli("undo")
    check("checkpoint is no step: undo after it takes back the step before",
          result == (0, "undid 1 step: - Keep; - material Red\n", "") and objects() == [],
          show(result) + " " + str(objects()))
    cli("run", "-c", "keep = add('cube', {:s}, 'Keep')".format(RED))
    cli("checkpoint", "keep")
    cli("run", "-c", "later = add('cube', {:s}, 'Later')".format(RED))
    restored = cli("restore", "keep")
    result = cli("undo")
    check("restore works as before, then undo has nothing: the history starts at the file "
          "it loaded", restored == (0, "", "") and result == (1, "", NOTHING) and
          objects() == ["Keep"], show(restored) + " " + show(result) + " " + str(objects()))
    cli("run", "-c", "keep.location.x = 2\nafter = add('cube', {:s}, 'After')".format(RED))
    result = cli("undo")
    state = value("result = [keep.name, keep.location.x]")
    check("steps after a restore can be undone, back to the checkpoint; restored variables "
          "follow", result == (0, "undid 1 step: - After; ~ 1 moved; variables now invalid: "
                                  "after\n", "") and state == ["Keep", 0.0],
          show(result) + " " + str(state))

    cli("run", "-c", "gone = add('cube', {:s}, 'Gone')".format(RED))
    reset = cli("reset")
    result = cli("undo")
    check("reset forgets the variables, undo still takes back the step before",
          reset == (0, "", "") and result == (0, "undid 1 step: - Gone\n", "") and
          objects() == ["Keep"], show(result) + " " + str(objects()))

    result = cli("run", "--timeout", "0.5", "-c",
                 "add('cube', {:s}, 'Slow')\nwhile True: pass".format(RED))
    check("a step stopped by its timeout says what it left",
          result[0] == 1 and result[2].endswith(STOPPED + "+ Slow\n"), show(result))
    result = cli("undo")
    check("and undo takes that back", result == (0, "undid 1 step: - Slow\n", "") and
          objects() == ["Keep"], show(result))


# -----------------------------------------------------------------------------
# run --atomic

def test_atomic():
    new_scene()
    cli("run", "-c", "crate = add('cube', {:s}, 'Crate')".format(RED))
    result = cli("run", "--atomic", "-c", "crate.location.y = 1")
    check("run --atomic of a step that works is a step like any other",
          result == (0, "", "~ 1 moved\n"), show(result))
    result = cli("run", "--atomic", "-c",
                 "half = add('cube', flat('Blue', '#0000ff'), 'Half')\n"
                 "bpy.data.materials['Red'].diffuse_color = (0, 0, 1, 1)\ncrate.location.x = 5\n"
                 "1 / 0")
    state = value("result = [sorted(ob.name for ob in bpy.data.objects), "
                  "sorted(bpy.data.materials.keys()), crate.location.x, "
                  "bpy.data.materials['Red'].diffuse_color[2] < 0.5]")
    check("run --atomic of a step that fails: the error as usual, then (rolled back); the "
          "scene is as before the step, half-made objects, materials and changes are gone",
          result[0] == 1 and result[2].endswith(
              "ZeroDivisionError: division by zero\n"
              "(rolled back; variables now invalid: half)\n") and
          state == [["Crate"], ["Red"], 0.0, True], show(result) + " " + str(state))
    result = cli("run", "-c", "add('cube', {:s}, 'Half')\n1 / 0".format(RED))
    check("without --atomic a step that fails leaves what it made, as before",
          result[0] == 1 and "rolled back" not in result[2] and
          objects() == ["Crate", "Half"], show(result))
    cli("undo")
    result = cli("run", "--atomic", "--timeout", "0.5", "-c",
                 "add('cube', {:s}, 'Slow')\nwhile True: pass".format(RED))
    check("run --atomic of a step stopped by its timeout rolls it back too",
          result[0] == 1 and result[2].endswith(STOPPED + "(rolled back)\n") and
          objects() == ["Crate"], show(result))
    result = cli("undo")
    check("a rolled back step is no step: undo takes back the one before",
          result == (0, "undid 1 step: ~ 1 moved\n", "") and
          value("result = crate.location.y") == 0.0, show(result))
    result = cli("run", "--atomic", "-c", NEW_SCENE + "\n1 / 0")
    check("a step that loaded a file can not be rolled back, it says so",
          result[0] == 1 and "(not rolled back: the step loaded a file)\n+ Camera, Cube, "
                             "Light; - Crate; " in result[2]
          and objects() == ["Camera", "Cube", "Light"], show(result))


def test_killed(work):
    """A client killed by the agent's tool: its step stops, undo and --atomic still work."""
    new_scene()
    cli("run", "-c", "add('cube', {:s}, 'Crate')".format(RED))
    for atomic, name in ((False, "Killed"), (True, "Atomic")):
        mark = os.path.join(work, name)
        step = background("run", "--timeout", "0", *(["--atomic"] if atomic else []), "-c", (
            "import time\nadd('cube', {:s}, {!r})\nopen({!r}, 'w').close()\n"
            "while True: time.sleep(0.05)").format(RED, name, mark))
        try:
            wait_file(mark)
            time.sleep(0.5)
        finally:
            kill(step)
        result = cli("ping")
        if atomic:
            check("a killed client of an atomic step: the next command says the step was "
                  "stopped and rolled back, the scene is as before",
                  result[0] == 0 and re.fullmatch(r"previous step stopped: its client left "
                                                  r"after \d+ s \(rolled back\)\n", result[2])
                  and objects() == ["Crate"], show(result))
        else:
            kept = objects()
            undone = cli("undo")
            check("a killed client's step left its work, undo takes it back",
                  result[0] == 0 and result[2].startswith("previous step stopped") and
                  kept == ["Crate", "Killed"] and undone == (0, "undid 1 step: - Killed\n", "")
                  and objects() == ["Crate"], show(undone))


# Steps that Blender and the mirror of its history (server._UndoMirror, for Blender before 5.3)
# both take; the states of both after each. Blender 5.3 shows its own history, there they have
# to be the same.
MIRROR = r'''
import json, sys
sys.path.insert(0, ROOT)
import bpy
import server

mirror = server._UndoMirror()
real = "undo_stack" in bpy.types.WindowManager.bl_rna.properties


def state(stack):
    if stack is None or not len(stack.steps):
        return [[], -1, []]
    return [[s.name for s in stack.steps], stack.active_index, [s.type for s in stack.steps]]


def push(name):
    bpy.ops.ed.undo_push(message=name)
    mirror.push(name)


def back():
    bpy.ops.ed.undo()
    mirror.back()


states = []


def record(what):
    states.append([what, state(bpy.context.window_manager.undo_stack) if real else None,
                   state(mirror)])


bpy.context.preferences.edit.undo_steps = 3
bpy.ops.mesh.primitive_cube_add()
for number in range(5):
    push("p%d" % number)
    record("push p%d" % number)
bpy.ops.object.shade_smooth()
bpy.ops.transform.translate(value=(1, 0, 0))
record("operators from Python")
back()
back()
record("two back")
push("q")
record("a push after going back")
bpy.ops.object.mode_set(mode="EDIT")
push("e")
record("a push in edit mode")
bpy.ops.object.mode_set(mode="OBJECT")
push("o")
record("one in object mode again")
back()
record("back into edit mode")
bpy.ops.wm.read_homefile(use_factory_startup=True)
mirror.clear()
record("a file loaded")
print("MIRROR " + json.dumps(dict(real=real, states=states)), flush=True)
'''


def test_mirror(blender):
    """The mirror of Blender's undo history keeps what Blender keeps, step by step."""
    with tempfile.TemporaryDirectory() as directory:
        script = os.path.join(directory, "mirror.py")
        with open(script, "w", encoding="utf-8") as fh:
            fh.write("ROOT = {!r}\n".format(ROOT) + MIRROR)
        command = [blender, script] if os.path.basename(blender).startswith("python") else \
            [blender, "-b", "--factory-startup", "--python", script]
        text = subprocess.run(command, capture_output=True, text=True, timeout=120).stdout
    found = [json.loads(line[7:]) for line in text.splitlines() if line.startswith("MIRROR ")]
    if not found:
        check("the mirror of the undo history ran", False, text[-300:])
        return
    states = found[0]["states"]
    mirror = {what: own for what, _real, own in states}
    check("the mirror: undo_steps + 1 steps kept, the oldest dropped; operators add none",
          mirror["push p4"] == [["p1", "p2", "p3", "p4"], 3, ["GLOBAL_UNDO"] * 4] and
          mirror["operators from Python"] == mirror["push p4"], str(states[4:6])[:300])
    check("the mirror: back, a push after it drops the steps after, edit mode steps",
          mirror["two back"][1] == 1 and mirror["a push after going back"][:2] ==
          [["p1", "p2", "q"], 2] and mirror["a push in edit mode"][2][-1] == "EDIT_MESH" and
          mirror["a file loaded"] == [[], -1, []], str(states[6:])[:300])
    if found[0]["real"]:
        differ = [(what, real, own) for what, real, own in states if real != own]
        check("the mirror keeps the history as Blender does, step by step (Blender 5.3 shows "
              "its own)", not differ, str(differ))


def main():
    blender = blender_path()
    test_mirror(blender)
    here = os.getcwd()
    with tempfile.TemporaryDirectory() as base:
        directory = os.path.join(base, "session")
        work = os.path.join(base, "work")
        os.makedirs(directory, mode=0o700)
        os.makedirs(work)
        os.chdir(work)
        os.environ.update(BLENDER_AI_FIRST_DIR=directory, BLENDER_AI_FIRST_PORT="0")
        process, _session = harness.start(blender, directory)
        try:
            for test, *args in ((test_changes,), (test_undo,), (test_history_edges,),
                                (test_atomic,), (test_killed, work), (test_cost,)):
                try:
                    test(*args)
                except (RuntimeError, OSError, ValueError, KeyError, TypeError) as ex:
                    check(test.__name__ + " got its answers", False, repr(ex))
            check("Blender still answers after all of it", cli("ping")[0] == 0)
        finally:
            os.chdir(here)
            if process.poll() is None and not harness.stop(process):
                check("Blender quits", False)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
