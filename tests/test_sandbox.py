"""Tests for start --sandbox (wave 25): the agent's code may not start programs, use the
network or ctypes; everything else works as without.

    python3 tests/test_sandbox.py /path/to/blender       # or a Python with the bpy module

Every step is `python3 client.py ...` as a process of its own, the way an agent types it, in a
session directory of its own.
"""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import blender_path, check, finish  # noqa: E402
from test_watch import Agent  # noqa: E402

LIBRARY = "ctypes.WinDLL('kernel32')" if os.name == "nt" else "ctypes.CDLL(None)"
BLOCKED = [
    ("subprocess", "import subprocess, sys\nsubprocess.run([sys.executable, '-c', 'pass'])",
     "subprocess.Popen"),
    ("os.system", "import os\nos.system('echo hi')", "os.system"),
    ("a socket", "import socket\nsocket.create_connection(('127.0.0.1', 9), timeout=1)",
     "socket."),
    ("urllib", "import urllib.request\nurllib.request.urlopen('http://127.0.0.1:9', timeout=1)",
     "urllib.Request"),
    ("ctypes", "import ctypes\n" + LIBRARY, "ctypes.dlopen"),
    ("a signal to a process", "import os\nos.kill(os.getpid(), 0)", "os.kill"),
    ("code compiled in the step", "exec(compile('import os\\nos.system(\"echo hi\")', "
     "'other.py', 'exec'))", "os.system"),
    ("a function of an earlier step", "shell('echo hi')", "os.system"),
]


def test_blocked(agent):
    agent("run", "-c", "import os\ndef shell(text):\n    return os.system(text)")
    for what, code, event in BLOCKED:
        found, out, err = agent("run", "-c", code)
        check("--sandbox: no " + what + ", one line that says why", found == 1 and
              "PermissionError: " + event in err and "runs in a sandbox (start --sandbox)" in
              err and len(err.strip().splitlines()) <= 3, err)


def test_works(agent):
    """What an agent does in a sandbox as without one."""
    agent("run", "-c", "bpy.ops.wm.read_homefile(use_factory_startup=True)")
    found, out, err = agent("run", "-c", "clear(1)\ncamera((0, -6, 3), (0, 0, 0))\nadd('cube', flat('Red', '#e8463a'), "
                            "'Box')\nimport numpy as np\nresult = float(np.ones(3).sum())")
    check("helpers and numpy work", found == 0 and out.strip() == "3.0", out + err)
    found, out, err = agent("look", "out/look.jpg", "--fast")
    check("look --fast works", found == 0 and os.path.exists(
        os.path.join(agent.work, "out", "look.jpg")), out + err)
    found, out, err = agent("do", "checkpoint A; undo; restore A; save out/a.blend")
    check("checkpoint, undo, restore, save work", found == 0 and os.path.exists(
        os.path.join(agent.work, "out", "a.blend")), out + err)
    found, out, err = agent("run", "--timeout", "1", "-c", "while True: pass")
    check("the time limit still stops code (ctypes of the channel itself)", found == 1 and
          "TimeoutError" in err, err)
    found, out, err = agent("run", "-c", "1 / 0")
    check("other errors as without", found == 1 and "ZeroDivisionError" in err, err)


def main():
    blender = blender_path()
    with tempfile.TemporaryDirectory() as base:
        session = os.path.join(base, "session")
        work = os.path.join(base, "work")
        os.makedirs(session, mode=0o700)
        os.makedirs(work)
        env = dict(os.environ, BLENDER_AI_FIRST_DIR=session, BLENDER_AI_FIRST_AUTOSAVE="0")
        env.pop("BLENDER_AI_FIRST_PORT", None)
        if os.name == "nt":
            env["BLENDER_AI_FIRST_PORT"] = "0"
        agent = Agent(work, env)
        try:
            found, out, err = agent("start", "--blender", blender, "--sandbox")
            check("start --sandbox: its state says so", found == 0 and
                  json.loads(out).get("sandbox") is True, out + err)
            test_blocked(agent)
            test_works(agent)
            found, out, err = agent("restart")
            found, out, err = agent("ping")
            check("restart keeps the sandbox", found == 0 and
                  json.loads(out).get("sandbox") is True, out + err)
            agent("stop")
            agent("start", "--blender", blender)
            found, out, err = agent("run", "-c", BLOCKED[0][1] + "\nresult = 'ran'")
            check("without --sandbox: programs as ever", found == 0 and "ran" in out and
                  "sandbox" not in agent("ping")[1], out + err)
        finally:
            agent("stop")
    return finish()


if __name__ == "__main__":
    sys.exit(main())
