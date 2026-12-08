"""Tests for automatic checkpoints, restart and the watchdog of start --watch (wave 25).

    python3 tests/test_watch.py /path/to/blender       # or a Python with the bpy module

Every step is `python3 client.py ...` as a process of its own, the way an agent types it, in a
session directory of its own. The watchdog looks every second here, and a step without a time
limit counts as stuck after 4 s (BLENDER_AI_FIRST_WATCH_EVERY, _STUCK); every second step that changes
the scene keeps checkpoint "auto" (BLENDER_AI_FIRST_AUTOSAVE=2).
"""
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import KILL, ROOT, blender_path, check, finish, pid_alive  # noqa: E402

CLIENT = os.path.join(ROOT, "client.py")


class Agent:
    def __init__(self, work, env):
        self.work, self.env = work, env
        # What the watchdog said: the first command after it did something shows it.
        self.notes = []

    def __call__(self, *argv, timeout=300):
        done = subprocess.run([sys.executable, CLIENT, *argv], cwd=self.work, env=self.env,
                              capture_output=True, text=True, timeout=timeout)
        if done.stderr.startswith("the watchdog "):
            self.notes.append(done.stderr)
        return done.returncode, done.stdout, done.stderr

    def pid(self):
        code, out, _err = self("ping")
        return json.loads(out)["pid"] if code == 0 else 0

    def wait_new(self, old, seconds=90):
        """The process ID of the Blender that answers once it is not `old`, 0 if none came."""
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            time.sleep(0.5)
            code, out, _err = self("ping")
            if code == 0 and json.loads(out)["pid"] != old:
                return json.loads(out)["pid"]
        return 0


def boxes(agent):
    code, out, _err = agent("run", "-c", "sorted(ob.name for ob in bpy.data.objects "
                            "if ob.name.startswith('Box'))")
    return json.loads(out) if code == 0 else out


def test_autosave(agent):
    agent("run", "-c", "bpy.ops.wm.read_homefile(use_factory_startup=True)")
    agent("run", "-c", "clear(1)")
    code, out, _err = agent("checkpoint")
    before = out.split()
    agent("run", "-c", "add('cube', '#c0392b', 'Box1')")
    code, out, _err = agent("checkpoint")
    check("every 2 steps that change the scene: checkpoint auto, kept quietly",
          "auto" not in before and "auto" in out.split(), "{} -> {}".format(before, out.strip()))
    # A step that changes nothing does not count; the second of the next two keeps auto.
    agent("run", "-c", "len(bpy.data.objects)")
    agent("run", "-c", "add('cube', '#2980b9', 'Box2', loc=(2, 0, 0))")
    agent("run", "-c", "bpy.data.objects['Box2'].location.z = 1")
    code, out, _err = agent("restart")
    check("restart: a fresh Blender with the newest checkpoint, in one line",
          code == 0 and out.startswith("restarted (asked): Blender ") and
          "checkpoint auto of " in out and out.strip().endswith("your variables are gone"),
          out + _err)
    check("the scene of the checkpoint is there", boxes(agent) == ["Box1", "Box2"],
          str(boxes(agent)))


def test_crash(agent):
    old = agent.pid()
    agent("run", "-c", "add('cube', '#27ae60', 'Box3', loc=(4, 0, 0))")
    agent("run", "-c", "add('cube', '#8e44ad', 'Box4', loc=(6, 0, 0))")
    os.kill(old, KILL)
    new = agent.wait_new(old)
    agent("scene")
    check("start --watch: a Blender that crashed is restarted by the watchdog",
          new and not pid_alive(old), "{} -> {}".format(old, new))
    check("the next command says so first, once", len(agent.notes) == 1 and
          agent.notes[0].startswith("the watchdog restarted (it crashed): Blender {:d} "
                                    "ended".format(old)) and
          "checkpoint auto of" in agent.notes[0] and agent("scene")[2] == "", str(agent.notes))
    check("with the scene of the newest checkpoint", boxes(agent) == ["Box1", "Box2", "Box3",
                                                                       "Box4"],
          str(boxes(agent)))
    return new


def test_restarting(agent):
    """While the watchdog restarts a Blender, a command waits: before, it found the new Blender
    with an empty scene and without the note (under load, on 4.5)."""
    path = os.path.join(agent.env["BLENDER_AI_FIRST_DIR"], "restarting.pid")
    sleeper = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    try:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(str(sleeper.pid))
        timer = threading.Timer(2.0, os.remove, [path])
        timer.start()
        began = time.monotonic()
        code, out, err = agent("ping")
        took = time.monotonic() - began
        timer.join()
        check("a command while the watchdog restarts Blender waits until it is done",
              code == 0 and took > 1.9, "{:.1f} s {}".format(took, out + err))
    finally:
        sleeper.kill()
        sleeper.wait()
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(str(sleeper.pid))
    began = time.monotonic()
    code, out, err = agent("ping")
    check("not for a watchdog that is gone: the mark goes", code == 0 and
          time.monotonic() - began < 1.5 and not os.path.exists(path),
          "{:.1f} s {}".format(time.monotonic() - began, out + err))


def test_stuck(agent, pid):
    stuck = subprocess.Popen([sys.executable, CLIENT, "run", "--timeout", "0", "-c",
                              "while True: pass"], cwd=agent.work, env=agent.env,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        new = agent.wait_new(pid)
        agent("ping")
        # Blender 4.x answers nothing while a step runs (README): no answer for so long.
        check("a step without a time limit, stuck past BLENDER_AI_FIRST_WATCH_STUCK: restarted",
              new and not pid_alive(pid) and len(agent.notes) == 2 and
              agent.notes[1].startswith(("the watchdog restarted (stuck ",
                                         "the watchdog restarted (no answer for ")),
              str(agent.notes))
        check("its scene is back", boxes(agent) == ["Box1", "Box2", "Box3", "Box4"],
              str(boxes(agent)))
    finally:
        stuck.wait(30)
    return new


def test_memory(agent):
    """--name, the memory note and gc, in a Blender of its own that may use 1.6 times what it
    uses after start (Blender 5.3 starts in 175 MB on Windows, 300 MB on Linux: a fixed limit
    is past half on one and not on the other)."""
    code, out, err = agent("--name", "a b", "ping")
    check("--name: letters, digits, _ and - only, in one line", code == 2 and err.strip() ==
          "A name of a Blender has only A-Z a-z 0-9 _ -", err)
    code, out, err = agent("--name", "mem", "start", "--blender", blender_path())
    check("--name mem start: a Blender of that name", code == 0, out + err)
    try:
        limit = round(json.loads(out)["rss_mb"] * 1.6)
        agent("--name", "mem", "stop")
        agent.env["BLENDER_AI_FIRST_MEMORY_MB"] = str(limit)
        agent("--name", "mem", "start", "--blender", blender_path())
        code, out, err = agent("--name", "mem", "run", "-c", "x = 1")
        check("past half the memory it may use: the step says so, with what to do",
              code == 0 and "memory: Blender uses " in err and "%% of the %.1f GB it may use: "
              "gc frees data nothing uses" % (limit / 1024) in err, err)
        code, out, err = agent("--name", "mem", "run", "-c", "x = 2")
        check("once, not with every step", code == 0 and "memory:" not in err, err)
        code, out, err = agent("--name", "mem", "ping")
        check("other commands do not see the Blender of that name: ping finds only it",
              code == 0 and json.loads(out)["pid"] not in agent.pids, out)
        agent("--name", "mem", "run", "-c", "for i in range(30):\n    bpy.data.meshes.new("
              "'M%d' % i)\nbpy.data.materials.new('Unused')")
        code, out, err = agent("--name", "mem", "gc")
        check("gc: what went, by kind, and the memory before and after", code == 0 and
              re.fullmatch(r"removed 30 meshes, \d+ materials(, \d+ [a-z ]+)*; "
                           r"Blender \d+ -> \d+ MB\n", out),
              out + err)
        code, out, err = agent("--name", "mem", "gc")
        check("gc again: nothing unused", code == 0 and out.startswith("nothing unused; "),
              out + err)
    finally:
        agent("--name", "mem", "stop")


def main():
    blender = blender_path()
    with tempfile.TemporaryDirectory() as base:
        session = os.path.join(base, "session")
        work = os.path.join(base, "work")
        os.makedirs(session, mode=0o700)
        os.makedirs(work)
        env = dict(os.environ, BLENDER_AI_FIRST_DIR=session, BLENDER_AI_FIRST_AUTOSAVE="2",
                   BLENDER_AI_FIRST_WATCH_EVERY="1", BLENDER_AI_FIRST_WATCH_STUCK="4")
        env.pop("BLENDER_AI_FIRST_PORT", None)
        if os.name == "nt":
            env["BLENDER_AI_FIRST_PORT"] = "0"
        agent = Agent(work, env)
        pids = []
        try:
            code, out, err = agent("start", "--blender", blender, "--watch")
            check("start --watch: one line of state, as start", code == 0 and
                  json.loads(out).get("pid"), out + err)
            pids.append(agent.pid())
            test_autosave(agent)
            pids.append(agent.pid())
            test_restarting(agent)
            pids.append(test_crash(agent))
            pids.append(test_stuck(agent, pids[-1]))
            code, out, err = agent("stop")
            time.sleep(3)
            check("stop ends it, and the watchdog starts no other one",
                  code == 0 and agent("ping")[0] == 2, out + err)
            agent.env.update(BLENDER_AI_FIRST_AUTOSAVE="0")
            agent.pids = pids
            test_memory(agent)
        finally:
            for pid in pids:
                if pid and pid_alive(pid):
                    os.kill(pid, KILL)
            agent("stop")
            time.sleep(2)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
