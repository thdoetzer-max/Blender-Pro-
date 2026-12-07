"""Tests for starting and ending Blender, finding its session, and checkpoints (client.py).

    python3 tests/test_session.py /path/to/blender       # or a Python with the bpy module

Drives client.py the way an agent does, in a session directory of its own: `start` brings up a
headless Blender, `stop` ends it. In between, session files like those a crashed Blender leaves
behind are planted, and the scene goes back to checkpoints.
"""
import contextlib
import io
import json
import os
import socket
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import ROOT, blender_path, check, finish  # noqa: E402
import client  # noqa: E402

CLIENT = os.path.join(ROOT, "client.py")


def cli(*argv):
    """Run a client.py command in this process. Returns (exit code, what it printed)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = client.main(list(argv))
    return code, out.getvalue() + err.getvalue()


def cli_process(*argv):
    """Run client.py as a process of its own, like an agent. A Blender it starts is then not a
    child of the tests, it has to outlive the client."""
    process = subprocess.run([sys.executable, CLIENT, *argv], capture_output=True, text=True,
                             timeout=300)
    return process.returncode, process.stdout + process.stderr


def run(code):
    exit_code, text = cli("run", "--quiet", "-c", code)
    if exit_code:
        raise RuntimeError(text)
    return json.loads(text) if text else None


def one_line(text):
    return text.endswith("\n") and text.count("\n") == 1


def files(directory, prefix):
    return sorted(name for name in os.listdir(directory) if name.startswith(prefix))


def dead_pid():
    """A process ID that no process has."""
    process = subprocess.Popen([sys.executable, "-c", "pass"])
    process.wait()
    return process.pid


def closed_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def plant(directory, pid, port):
    """A session file, newer than that of the real Blender, so it is tried first."""
    path = os.path.join(directory, "session-%d.json" % pid)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump({"pid": pid, "port": port, "token": "planted", "log": ""}, fh)
    later = time.time() + 60
    os.utime(path, (later, later))
    return path


def test_no_blender(directory):
    for argv in (("ping",), ("scene",), ("run", "-c", "result = 1")):
        code, text = cli(*argv)
        check("no Blender: `%s` prints one line that says how to start one, exit 2" % argv[0],
              code == 2 and text == client.NO_BLENDER + "\n", text.strip())
    code, text = cli("stop")
    check("no Blender: stop says so in one line, exit 0", code == 0 and one_line(text),
          text.strip())

    missing = os.path.join(directory, "no-such-blender")
    code, text = cli("start", "--blender", missing)
    check("start with a Blender that does not exist: one line that names it, exit 1",
          code == 1 and one_line(text) and missing in text, text.strip())
    saved = {name: os.environ.pop(name, None) for name in ("PATH", "BLENDER_AI_FIRST_BLENDER")}
    os.environ["PATH"] = os.path.join(directory, "empty")
    # Nor where an installer puts Blender, nor this Python if it has bpy (CI).
    found = client.install_patterns, client.module_python
    client.install_patterns, client.module_python = (lambda: []), (lambda: None)
    try:
        code, text = cli("start")
    finally:
        os.environ.update((name, value) for name, value in saved.items() if value is not None)
        client.install_patterns, client.module_python = found
    check("start without a Blender on the PATH: one line that says to give its path, exit 1",
          code == 1 and one_line(text) and "--blender" in text, text.strip())
    check("and nothing was started", not files(directory, "session-") and
          not files(directory, "blender-"), " ".join(os.listdir(directory)))


def test_start(directory, blender):
    """Returns the process ID of the Blender that start brought up."""
    time_start = time.monotonic()
    code, text = cli_process("start", "--blender", blender)
    seconds = time.monotonic() - time_start
    state = json.loads(text) if code == 0 else {}
    pid = state.get("pid", 0)
    check("start brings up a headless Blender that answers, its state in one line",
          code == 0 and one_line(text) and state.get("blender") and
          client.pid_alive(pid), "%.2f s until the first ping was answered" % seconds)
    check("it outlives the client, its output goes to a file next to the session",
          files(directory, "blender-") == ["blender-%d.out" % pid], " ".join(os.listdir(directory)))
    code, text = cli("ping")
    check("ping finds it", code == 0 and json.loads(text)["pid"] == pid, text.strip())

    code, text = cli_process("start", "--blender", blender)
    check("a second start finds the Blender that runs and starts no other one",
          code == 0 and one_line(text) and json.loads(text)["pid"] == pid and
          files(directory, "session-") == ["session-%d.json" % pid] and
          files(directory, "blender-") == ["blender-%d.out" % pid], text.strip())
    return pid


def test_sessions(directory, pid):
    dead = dead_pid()
    stale = plant(directory, dead, closed_port())
    leftovers = [os.path.join(directory, name % dead) for name in ("usage-%d.json", "kit-%d")]
    for path in leftovers:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("{}")
    code, text = cli("ping")
    check("the session file of a crashed Blender is skipped and removed",
          code == 0 and json.loads(text)["pid"] == pid and not os.path.exists(stale), text.strip())
    check("and so are its other files", not any(os.path.exists(path) for path in leftovers))

    # A process ID can be given to another program once Blender is gone. This test runs.
    reused = plant(directory, os.getpid(), closed_port())
    code, text = cli("ping")
    check("a session file whose process ID belongs to another program now is skipped",
          code == 0 and json.loads(text)["pid"] == pid, text.strip())
    check("but not removed, the process runs", os.path.exists(reused))
    os.remove(reused)


def test_checkpoints(directory):
    code, text = cli("checkpoint")
    check("checkpoint without a name and none there: one short line",
          code == 0 and text == "no checkpoints\n", text.strip())
    run("clear()\nbox = add('cube', flat('Red', '#e8463a'), 'Box')\nboxes = [box, 1]\n"
        "kept = 'still here'")
    code, text = cli("checkpoint", "base")
    check("checkpoint NAME prints nothing", code == 0 and text == "", text.strip())
    check("it saves a copy, the file that is open stays the same",
          run("result = bpy.data.filepath") == "")

    run("bpy.data.objects.remove(box)")
    code, text = cli("checkpoint", "empty")
    code, text = cli("checkpoint")
    check("checkpoint without a name lists the names in one line",
          code == 0 and text == "base empty\n", text.strip())
    code, text = cli("checkpoint", "../outside")
    check("a name with other characters than A-Z a-z 0-9 _ - is refused in one line",
          code == 1 and one_line(text) and not os.path.exists(os.path.join(directory, "outside.blend")),
          text.strip())

    code, text = cli("restore", "base")
    check("restore NAME prints nothing", code == 0 and text == "", text.strip())
    state = run("result = [sorted(ob.name for ob in bpy.data.objects), kept, box.name, "
                "boxes[0].name, boxes[1], _aif_kit]")
    check("the object removed after the checkpoint is back", state[0] == ["Box"], str(state[0]))
    check("variables of the agent are kept, those of Blender data point to the restored data",
          state[1:5] == ["still here", "Box", "Box", 1], str(state[1:5]))
    check("the helper kit is still loaded", state[5] == client.blender_side()[1], str(state[5]))
    code, text = cli("run", "--quiet", "-c", "result = flat('X', '#ffffff').name")
    check("and its helpers work", code == 0 and text == '"X"\n', text.strip())

    cli("restore", "empty")
    gone = run("result = 'Box' in bpy.data.objects")
    cli("restore", "base")
    back = run("result = [box.name, box.location.z]")
    check("back and forth between checkpoints", gone is False and back == ["Box", 0.0], str(back))

    code, text = cli("restore", "nothing")
    check("restoring an unknown name: exit 1, one line with the names there are",
          code == 1 and text == "No checkpoint nothing, there are: base empty\n", text.strip())


def test_stop(directory, pid):
    blender = client.Blender(pid=pid)
    key = blender.key()
    blender.close()
    # Next to each: how far the history was then (NAME.steps), for restore.
    check("the checkpoints are kept next to the session",
          sorted(name for name in os.listdir(os.path.join(directory, "checkpoints-" + key))
                 if name.endswith(".blend")) == ["base.blend", "empty.blend"])
    code, text = cli("stop")
    check("stop ends Blender and prints nothing", code == 0 and text == "", text.strip())
    check("its process is gone", not client.pid_alive(pid))
    check("its session file, its output and its checkpoints are removed",
          not files(directory, "session-") and not files(directory, "blender-") and
          not files(directory, "checkpoints-"), " ".join(os.listdir(directory)))
    code, text = cli("ping")
    check("after stop: no Blender, the one line to start one, exit 2",
          code == 2 and text == client.NO_BLENDER + "\n", text.strip())


def test_not_blender(directory):
    """A session file whose process ID went to another program, and whose port to a program
    that takes the connection but never answers. stop must not end that program."""
    other = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    planted = plant(directory, other.pid, listener.getsockname()[1])
    timeout = client.ANSWER_TIMEOUT
    client.ANSWER_TIMEOUT = 1.0
    try:
        code, text = cli("stop")
        check("stop does not end a process that is no Blender, it says so in one line",
              code == 1 and one_line(text) and other.poll() is None, text.strip())
    finally:
        client.ANSWER_TIMEOUT = timeout
        other.kill()
        other.wait()
        listener.close()
        os.remove(planted)


def test_names(directory, blender):
    """Two Blenders at once, each by its name: --name NAME before the command."""
    started = []
    for name in ("a", "b"):
        code, text = cli_process("--name", name, "start", "--blender", blender)
        state = json.loads(text) if code == 0 else {}
        started.append(state.get("pid", 0))
        check("--name {:s} start: a Blender of that name, its state says it".format(name),
              code == 0 and state.get("name") == name, text.strip())
    check("two Blenders, two processes", len(set(started)) == 2 and all(
        client.pid_alive(pid) for pid in started), str(started))
    cli_process("--name", "a", "run", "-c", "bpy.context.scene.name = 'SceneA'")
    code_a, text_a = cli_process("--name", "a", "run", "-c", "bpy.context.scene.name")
    code_b, text_b = cli_process("--name", "b", "run", "-c", "bpy.context.scene.name")
    check("each command goes to the Blender of its name",
          (text_a.strip(), text_b.strip()) == ('"SceneA"', '"Scene"'), text_a + text_b)
    code, text = cli_process("--name", "a", "start", "--blender", blender)
    check("start of a name that runs: that one, no third Blender",
          code == 0 and json.loads(text).get("pid") == started[0], text.strip())
    code, text = cli_process("--name", "c", "ping")
    check("a name no Blender has: no Blender, exit 2", code == 2 and
          text.strip() == client.NO_BLENDER, text.strip())
    code, text = cli_process("--name", "a b", "ping")
    check("a name with other characters: refused in one line", code == 2 and
          text.strip() == "A name of a Blender has only A-Z a-z 0-9 _ -", text.strip())
    cli_process("--name", "a", "stop")
    check("--name a stop ends a, b runs on", not client.pid_alive(started[0]) and
          client.pid_alive(started[1]) and cli_process("--name", "b", "ping")[0] == 0,
          str(started))
    cli_process("--name", "b", "stop")
    check("and --name b stop ends b", not client.pid_alive(started[1]), str(started))
    return started


def test_stuck(blender):
    """A Blender stuck in code that does not return: start says so, stop ends it anyway."""
    code, text = cli_process("start", "--blender", blender)
    pid = json.loads(text)["pid"] if code == 0 else 0
    timeout = client.ANSWER_TIMEOUT
    client.ANSWER_TIMEOUT = 2.0
    stuck = subprocess.Popen([sys.executable, CLIENT, "run", "-c", "while True: pass"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        time.sleep(1.0)
        code, text = cli("start", "--blender", blender)
        check("start while Blender is stuck: one line that says to stop it, exit 1",
              code == 1 and one_line(text) and "stop" in text, text.strip())
        time_start = time.monotonic()
        code, text = cli("stop")
        check("stop ends a stuck Blender and says so in one line",
              code == 0 and one_line(text) and not client.pid_alive(pid),
              "%s, %.1f s" % (text.strip(), time.monotonic() - time_start))
        stuck.wait(timeout=30)
    finally:
        client.ANSWER_TIMEOUT = timeout
        if stuck.poll() is None:
            stuck.kill()
    return pid


def main():
    blender = blender_path()
    started = []
    with tempfile.TemporaryDirectory() as directory:
        os.chmod(directory, 0o700)
        os.environ.update(BLENDER_AI_FIRST_DIR=directory, BLENDER_AI_FIRST_PORT="0")
        try:
            test_no_blender(directory)
            started.append(test_start(directory, blender))
            test_sessions(directory, started[-1])
            test_checkpoints(directory)
            test_stop(directory, started[-1])
            test_not_blender(directory)
            started += test_names(directory, blender)
            started.append(test_stuck(blender))
        finally:
            # Never leave a Blender of the tests behind, whatever failed.
            for pid in started:
                if pid and client.pid_alive(pid):
                    os.kill(pid, 9)
    check("no Blender of the tests is left running",
          not any(pid and client.pid_alive(pid) for pid in started), str(started))
    return finish()


if __name__ == "__main__":
    sys.exit(main())
