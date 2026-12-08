"""Tests for what keeps an agent's work and keeps the agent from waiting: killed clients, a crash
of Blender, a Blender ended by force, a Blender that prints a lot.

    python3 tests/test_recovery.py /path/to/blender       # or a Python with the bpy module

The tool of an agent kills a command that takes longer than its limit, often 120 s. The step of
that command must then stop and not block the next commands, and `run` should stop a step itself
before that limit. A Blender that crashes, or that `stop` has to end by force, leaves its
checkpoints: the next Blender restores them, and `start` says that there are some.
"""
import contextlib
import io
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import harness  # noqa: E402
from harness import ROOT, blender_path, check, finish  # noqa: E402
import client  # noqa: E402

CLIENT = os.path.join(ROOT, "client.py")
STOPPED = "TimeoutError: stopped after {:s} s; give it more with --timeout S\n"
NOTE = re.compile(r"previous step stopped: its client left after \d+ s( at [^\n]+)?\n")
# A helper as kit.py has them: it runs in the namespace of the kit and asks _cancelled() between
# its parts. It swallows the stop, as Blender does during a render, so only the question can end
# it; then it raises, as the render of the kit does.
HELPER = '''
def wait_stop(mark, seconds):
    import time
    open(mark, "w").close()
    end = time.monotonic() + seconds
    swallowed, noticed = 0, False
    while time.monotonic() < end and not noticed:
        try:
            while time.monotonic() < end and not noticed:
                noticed = _cancelled()
                time.sleep(0.05)
        except NameError:
            break
        except BaseException:
            swallowed += 1
    globals()["_stop_seen"] = [swallowed, noticed]
    if noticed:
        raise RuntimeError("cancelled")
'''
# Many frames, each fast: a render that a killed client must stop between two of them.
FRAMES = 400
SCENE = '''
clear({:d})
add('cube', flat('Red', '#e8463a'), 'Box')
camera((0, -6, 2), (0, 0, 0))
render_setup(64, 48, engine='WORKBENCH')
'''.format(FRAMES)


def cli(*argv):
    """Run a client.py command like an agent. Returns (exit code, stdout, stderr)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = client.main(list(argv))
        except SystemExit as ex:
            code = ex.code
    return code, out.getvalue(), err.getvalue()


def cli_process(*argv):
    """Run client.py as a process of its own, like an agent: a Blender it starts outlives it.
    Returns (exit code, stdout, stderr)."""
    process = subprocess.run([sys.executable, CLIENT, *argv], capture_output=True, text=True,
                             timeout=300)
    return process.returncode, process.stdout, process.stderr


def background(*argv):
    """client.py as a process that the test kills, as the tool of an agent does."""
    return subprocess.Popen([sys.executable, CLIENT, *argv], stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL)


def value(code):
    exit_code, out, err = cli("run", "-c", code)
    if exit_code:
        raise RuntimeError(out + err)
    return json.loads(out) if out else None


def show(result):
    return "exit {!r}, out {!r}, err {!r}".format(result[0], result[1][-200:], result[2][-300:])


def wait_file(path, timeout=60.0):
    end = time.monotonic() + timeout
    while not os.path.exists(path):
        if time.monotonic() > end:
            raise RuntimeError("no " + path)
        time.sleep(0.05)


def timed(*argv):
    time_start = time.monotonic()
    result = cli(*argv)
    return result, time.monotonic() - time_start


def kill(process):
    process.kill()
    process.wait()


# -----------------------------------------------------------------------------
# The time a step gets, and clients that are gone

def test_timeout():
    args = client.build_parser().parse_args(["run", "-c", "x = 1"])
    check("run gives code 100 s by default, less than the 120 s an agent's tool waits",
          args.timeout == 100.0, args.timeout)
    result = cli("run", "--timeout", "0.3", "-c", "while True: pass")
    check("a step stopped by its timeout says how to give it more time",
          result[0] == 1 and result[2].endswith("\n" + STOPPED.format("0.3")), show(result))


def test_killed_client(work):
    mark = os.path.join(work, "long-step")
    step = background("run", "--timeout", "0", "-c", (
        "import time\nprogress = 0\nopen({!r}, 'w').close()\nfor number in range(250):\n"
        "    time.sleep(0.1)\n    progress += 1").format(mark))
    try:
        wait_file(mark)
        time.sleep(1.0)
    finally:
        kill(step)
    result, seconds = timed("ping")
    check("a step of 25 s whose client was killed is stopped: the next command does not wait",
          result[0] == 0 and '"pid":' in result[1] and seconds < 3.0,
          "{:.2f} s, {:s}".format(seconds, show(result)))
    check("that command says so in one line on stderr",
          NOTE.fullmatch(result[2]) is not None, show(result))
    result = cli("ping")
    check("only once", result[0] == 0 and result[2] == "", show(result))
    progress = value("result = progress")
    check("the scene stays as far as the step got", 0 < progress < 250, progress)


def test_queued_client(session, work):
    mark = os.path.join(work, "first-step")
    first = background("run", "--timeout", "0", "-c",
                       "import time\nopen({!r}, 'w').close()\ntime.sleep(2)".format(mark))
    try:
        wait_file(mark)
        # A client that sends its step and goes, while the first one runs.
        with socket.create_connection(("127.0.0.1", session["port"]), timeout=10) as sock:
            sock.sendall(json.dumps({"token": session["token"], "type": "exec",
                                     "code": "queued_ran = True"}).encode("utf-8") + b"\n")
        first.wait(timeout=60)
    finally:
        if first.poll() is None:
            kill(first)
    check("a step whose client left while it waited in the queue is not run",
          value("result = 'queued_ran' in globals()") is False)


def test_cancel_hook(work):
    value("exec(compile({!r}, '<kit.py>', 'exec'), _aif)".format(HELPER))
    result = cli("run", "-c", "result = _aif['_cancelled']()")
    check("_cancelled() of the kit is False while a step may go on",
          result[:2] == (0, "false\n"), show(result))

    mark = os.path.join(work, "helper-step")
    step = background("run", "--timeout", "0", "-c",
                      "_aif['wait_stop']({!r}, 15)".format(mark))
    try:
        wait_file(mark)
        time.sleep(0.5)
    finally:
        kill(step)
    result, seconds = timed("ping")
    seen = value("result = _aif.get('_stop_seen')")
    check("a kit helper that asks _cancelled() between its parts ends once its client is gone, "
          "also when the stop itself was swallowed", seen == [1, True] and seconds < 3.0,
          "{!r}, {:.2f} s".format(seen, seconds))
    check("and the step counts as stopped, not as failed",
          NOTE.fullmatch(result[2]) is not None, show(result))

    mark = os.path.join(work, "helper-timeout")
    result, seconds = timed("run", "--timeout", "0.5", "-c",
                            "_aif['wait_stop']({!r}, 15)".format(mark))
    check("such a helper also ends at the timeout of its step, which says it was stopped",
          result[0] == 1 and result[2] == STOPPED.format("0.5") and seconds < 10.0,
          "{:.2f} s, {:s}".format(seconds, show(result)))


def test_killed_render(work):
    value(SCENE)
    frames = os.path.join(work, "frames")
    step = background("render", frames)
    try:
        end = time.monotonic() + 60
        while time.monotonic() < end and len(os.listdir(frames) if os.path.isdir(frames) else
                                             ()) < 3:
            time.sleep(0.05)
        time.sleep(0.5)
    finally:
        kill(step)
    result, seconds = timed("ping")
    count = len(os.listdir(frames))
    time.sleep(1.5)
    later = len(os.listdir(frames))
    check("a render of {:d} frames whose client was killed stops between two frames, the next "
          "command is answered at once".format(FRAMES),
          result[0] == 0 and seconds < 3.0 and 3 <= count == later < FRAMES,
          "{:.2f} s, {:d} frames, {:d} after 1.5 s more".format(seconds, count, later))
    check("and says that it was stopped", NOTE.fullmatch(result[2]) is not None, show(result))
    result = cli("render", frames, "--missing")
    check("render --missing then renders the rest",
          result[0] == 0 and len(os.listdir(frames)) == FRAMES, show(result))


# -----------------------------------------------------------------------------
# A Blender that prints a lot (tests/harness.py)

def test_chatty(blender, directory):
    process, session = harness.start(blender, directory)
    try:
        answer = None
        with socket.create_connection(("127.0.0.1", session["port"]), timeout=30) as sock:
            sock.sendall(json.dumps({"token": session["token"], "code": (
                "import sys\nsys.__stdout__.write('aif-chatty ' + 'x' * 1000000 + '\\n')\n"
                "sys.__stdout__.flush()\nresult = 1")}).encode("utf-8") + b"\n")
            with contextlib.suppress(OSError, ValueError):
                answer = json.loads(sock.makefile("rb").readline())
        check("a Blender of the tests that prints 1 MB does not hang: its output goes to a file",
              answer is not None and answer.get("result") == 1, answer)
        if answer is None:
            # A full pipe: nothing would end it but a kill.
            kill(process)
            return
        try:
            text = harness.output(process)
        except AttributeError as ex:
            text = repr(ex)
        check("harness.output() has what it printed so far",
              "AI-first: channel on" in text and "aif-chatty xxx" in text, text[:100])

        lines = []
        reader = threading.Thread(target=lambda: lines.extend(process.stdout), daemon=True)
        reader.start()
        with socket.create_connection(("127.0.0.1", session["port"]), timeout=30) as sock:
            sock.sendall(json.dumps({"token": session["token"], "code": (
                "import sys\nsys.__stdout__.write('aif-later\\n')\nsys.__stdout__.flush()"
            )}).encode("utf-8") + b"\n")
            sock.makefile("rb").readline()
        time.sleep(0.5)
        later = "aif-later\n" in lines
        harness.stop(process)
        reader.join(10)
        check("process.stdout gives the lines while Blender runs, and ends when it ends",
              later and not reader.is_alive(), "{:d} lines".format(len(lines)))
        text = process.stdout.read()
        check("process.stdout.read() after the end has all of it",
              "aif-chatty xxx" in text and "aif-later" in text, text[-100:])
    finally:
        if process.poll() is None:
            kill(process)


# -----------------------------------------------------------------------------
# Blenders started by client.py that crash or are ended by force

def objects():
    return value("result = sorted(ob.name for ob in bpy.data.objects)")


def start_pid(blender, started):
    code, out, err = cli_process("start", "--blender", blender)
    pid = json.loads(out)["pid"] if code == 0 else 0
    started.append(pid)
    return pid, code, out, err


def test_crash(blender, directory, started):
    pid, _code, _out, _err = start_pid(blender, started)
    value("clear()\nadd('cube', flat('Red', '#e8463a'), 'Saved')")
    cli("checkpoint", "base")
    value("add('cube', flat('Red', '#e8463a'), 'Lost')")
    os.kill(pid, harness.KILL)
    client.wait_gone(pid, 30)

    pid_new, code, out, err = start_pid(blender, started)
    output = os.path.join(directory, "crash-%d.out" % pid)
    check("start after a crash says so in one line: the checkpoints to restore, its output",
          code == 0 and out.count("\n") == 1 and pid_new != pid and
          err == "The last Blender crashed. Checkpoints to restore: base. Its output: %s\n" % (
              output,) and os.path.exists(output), show((code, out, err)))
    result = cli("checkpoint")
    check("checkpoint lists those of the Blender that crashed as old:NAME",
          result == (0, "old:base\n", ""), show(result))
    result = cli("restore", "base")
    check("restore NAME brings the scene of the checkpoint back after a crash",
          result == (0, "", "") and objects() == ["Saved"], show(result))

    value("add('cube', flat('Red', '#e8463a'), 'Later')")
    cli("checkpoint", "base")
    result = cli("checkpoint")
    check("a checkpoint of the same name in the new Blender does not replace the old one",
          result == (0, "base old:base\n", ""), show(result))
    cli("restore", "old:base")
    old = objects()
    cli("restore", "base")
    check("restore old:NAME and restore NAME tell them apart",
          old == ["Saved"] and objects() == ["Later", "Saved"], "{!r}".format(old))
    result = cli("restore", "nothing")
    check("an unknown name: one line with all names there are",
          result == (1, "", "No checkpoint nothing, there are: base old:base\n"), show(result))

    code, out, err = cli_process("start", "--blender", blender)
    check("the next start says nothing more about the crash",
          code == 0 and out.count("\n") == 1 and err == "", show((code, out, err)))
    result = cli("stop")
    _pid, code, out, err = start_pid(blender, started)
    check("nor does a start after a stop", code == 0 and err == "", show((code, out, err)))
    cli("stop")


def test_forced_stop(blender, directory, started):
    pid, _code, _out, _err = start_pid(blender, started)
    value("clear()\nadd('cube', flat('Red', '#e8463a'), 'Kept')")
    cli("checkpoint", "kept")
    mark = os.path.join(directory, "stuck")
    stuck = background("run", "--timeout", "0", "-c",
                       "open({!r}, 'w').close()\nwhile True: pass".format(mark))
    timeout = client.ANSWER_TIMEOUT
    client.ANSWER_TIMEOUT = 2.0
    seconds = 0.0
    try:
        wait_file(mark)
        busy, waited = timed("start", "--blender", blender)
        check("start while Blender is stuck says so after ANSWER_TIMEOUT, not after 60 s",
              busy[0] == 1 and "stop" in busy[2] and waited < 2.0 + 5.0,
              "{:.1f} s, {:s}".format(waited, show(busy)))
        result, seconds = timed("stop")
    finally:
        client.ANSWER_TIMEOUT = timeout
        try:
            stuck.wait(timeout=30)
        except subprocess.TimeoutExpired:
            kill(stuck)
    check("stop gives up waiting for a stuck Blender after ANSWER_TIMEOUT, not after 60 s",
          seconds < 2.0 + 12.0, "{:.1f} s".format(seconds))
    key = [name for name in os.listdir(directory) if name.startswith("checkpoints-")]
    check("stop that has to end a stuck Blender keeps its checkpoints and says so",
          result == (0, "Blender %d did not quit within 2 s and was ended. Its checkpoints "
                        "stay: kept\n" % pid, "") and not client.pid_alive(pid) and len(key) == 1
          and [name for name in os.listdir(os.path.join(directory, key[0]))
               if name.endswith(".blend")] == ["kept.blend"],
          show(result) + " " + " ".join(os.listdir(directory)))
    _pid, code, out, err = start_pid(blender, started)
    result = cli("restore", "kept")
    check("the next Blender restores them",
          code == 0 and result == (0, "", "") and objects() == ["Kept"], show(result))
    cli("stop")


def main():
    blender = blender_path()
    started = []
    here = os.getcwd()
    with tempfile.TemporaryDirectory() as base:
        parts = {name: os.path.join(base, name) for name in ("main", "chatty", "crash", "force")}
        for path in parts.values():
            os.makedirs(path, mode=0o700)
        work = os.path.join(base, "work")
        os.makedirs(work)
        os.chdir(work)
        os.environ.update(BLENDER_AI_FIRST_DIR=parts["main"], BLENDER_AI_FIRST_PORT="0")
        process, session = harness.start(blender, parts["main"])
        try:
            for test, *args in ((test_timeout,), (test_killed_client, work),
                                (test_queued_client, session, work), (test_cancel_hook, work),
                                (test_killed_render, work)):
                try:
                    test(*args)
                except (RuntimeError, OSError, ValueError, KeyError, TypeError) as ex:
                    check(test.__name__ + " got its answers", False, repr(ex))
        finally:
            if not harness.stop(process):
                check("Blender quits after the killed clients", False)
        test_chatty(blender, parts["chatty"])
        try:
            for name, test in (("crash", test_crash), ("force", test_forced_stop)):
                os.environ["BLENDER_AI_FIRST_DIR"] = parts[name]
                try:
                    test(blender, parts[name], started)
                except (RuntimeError, OSError, ValueError, KeyError, TypeError) as ex:
                    check(test.__name__ + " got its answers", False, repr(ex))
                    print(harness.ended_outputs(parts[name]), flush=True)
        finally:
            os.chdir(here)
            # Never leave a Blender of the tests behind, whatever failed.
            for pid in started:
                if pid and client.pid_alive(pid):
                    os.kill(pid, harness.KILL)
    check("no Blender of the tests is left running",
          not any(pid and client.pid_alive(pid) for pid in started), str(started))
    return finish()


if __name__ == "__main__":
    sys.exit(main())
