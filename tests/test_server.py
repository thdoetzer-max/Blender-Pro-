"""Tests for the channel of server.py: what comes back from a step, and how the channel holds up.

    python3 tests/test_server.py /path/to/blender       # or a Python with the bpy module

Results come back as plain JSON with short floats, a single expression is its own result,
stderr and warnings of the agent's code come back, relative paths mean the agent's directory,
`reset` forgets the variables but keeps the helpers, `ping` tells memory and age. Clients that
hang up or come at the same time, SIGTERM while code runs, SIGPIPE, the rights of the session
directory and the end after a quit request are tested on Blenders of their own.
"""
import contextlib
import io
import json
import os
import signal
import socket
import stat
import statistics
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import (  # noqa: E402
    blender_path, check, environment, finish, headless_command, spawn, start,
)
import client  # noqa: E402
import harness  # noqa: E402

STOPPED = "TimeoutError: stopped after {:s} s; give it more with --timeout S\n"
PROBE = '''\
import mathutils
import numpy as np
probe = bpy.data.objects.new("Probe", None)
bpy.context.scene.collection.objects.link(probe)
probe.location = (1, 2.5, -3)
probe["nums"] = [1, 2, 3]
probe["group"] = {"a": 0.1, "b": [1, 2]}
paint = bpy.data.materials.new("Probe")
'''
# Plants a helper the way client.py loads kit.py, one that warns.
NOISY_HELPER = ('exec(compile("import warnings\\ndef noisy():\\n'
                '    warnings.warn(\'kit-probe\', DeprecationWarning)\\n", "<kit.py>", "exec"), '
                '_aif)')


def cli(*argv):
    """Run a client.py command like an agent. Returns (exit code, stdout, stderr)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = client.main(list(argv))
        except SystemExit as ex:
            # argparse, for a command the client does not know.
            code = ex.code
    return code, out.getvalue(), err.getvalue()


def show(result):
    return "exit {!r}, out {!r}, err {!r}".format(result[0], result[1][:300], result[2][:300])


def value(code):
    """The result of `run -c CODE`, decoded; the text itself when it is no JSON."""
    exit_code, out, err = cli("run", "-c", code)
    try:
        return json.loads(out) if out else None
    except ValueError:
        return out


def differences(found, expected):
    return {code: found[code] for code in expected if found[code] != expected[code]}


def raw(session, **request):
    """One request on a connection of its own, past the client. Returns (answer, its length)."""
    request.setdefault("token", session["token"])
    with socket.create_connection(("127.0.0.1", session["port"]), timeout=60) as sock:
        sock.sendall(json.dumps(request).encode("utf-8") + b"\n")
        line = sock.makefile("rb").readline()
    return json.loads(line), len(line)


def test_limits(session, process):
    """A wrong token waits and is told of, a request too large is refused, and so is one
    connection more than Blender takes at once; afterwards the channel works as before."""
    began = time.monotonic()
    answer, _length = raw(session, token="wrong", type="ping")
    took = time.monotonic() - began
    check("a wrong token: Invalid token, after a quarter of a second",
          answer == {"ok": False, "error": "Invalid token"} and took >= 0.2, "%.2f s" % took)
    for _ in range(9):
        raw(session, token="wrong", type="ping")
    # Its output comes through a pipe and a reader thread: on a busy runner later than 0.2 s.
    waited = time.monotonic() + 10.0
    while "requests with a wrong token in a minute" not in harness.output(process) and \
            time.monotonic() < waited:
        time.sleep(0.05)
    time.sleep(0.2)
    told = harness.output(process).count("requests with a wrong token in a minute")
    check("10 in a minute: Blender's output tells of them, once", told == 1, str(told))
    with socket.create_connection(("127.0.0.1", session["port"]), timeout=60) as sock:
        sock.sendall(b"x" * (16 * 1024 * 1024 + 10) + b"\n")
        line = sock.makefile("rb").readline()
    check("a request of more than 16 MB: refused", json.loads(line) == {
        "ok": False, "error": "The request is too large"}, line[:100])
    idle = [socket.create_connection(("127.0.0.1", session["port"]), timeout=30)
            for _ in range(32)]
    try:
        time.sleep(0.3)
        with socket.create_connection(("127.0.0.1", session["port"]), timeout=30) as sock:
            sock.sendall(json.dumps({"token": session["token"], "type": "ping"}).encode() + b"\n")
            line = sock.makefile("rb").readline()
        check("one connection more than 32 open: Too many connections",
              json.loads(line) == {"ok": False, "error": "Too many connections"}, line[:100])
    finally:
        for sock in idle:
            sock.close()
    time.sleep(0.3)
    answer, _length = raw(session, type="ping")
    check("once they are closed, the channel answers again", answer.get("ok") is True,
          str(answer)[:100])


def hang_up(session, code, read=0):
    """Send a request and close the connection without reading the answer, at once or once
    the first `read` bytes of it came."""
    with socket.create_connection(("127.0.0.1", session["port"]), timeout=30) as sock:
        sock.sendall(json.dumps({"token": session["token"], "code": code}).encode("utf-8") + b"\n")
        if read:
            sock.recv(read)


def launch(command, directory, cwd=None, session_dir=None, timeout=120.0, **extra):
    """Like harness.start, with a command and a working directory of its own.
    The session file is looked for in `directory`, Blender is told `session_dir`; `extra`
    are more environment variables."""
    process = spawn(command, cwd=cwd, env=environment(session_dir or directory, **extra))
    path = os.path.join(directory, "session-%d.json" % process.pid)
    end = time.monotonic() + timeout
    while time.monotonic() < end and process.poll() is None:
        if os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                return process, json.load(fh)
        time.sleep(0.05)
    process.kill()
    raise RuntimeError("Blender did not open the channel:\n" + (process.stdout.read() or ""))


def ended(process, timeout):
    """Exit code of the process once it ended, None if it still runs after `timeout` s."""
    try:
        return process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        return None


def quit_blender(process, session):
    """End a Blender of a test of its own (harness.stop looks in the main session directory)."""
    with contextlib.suppress(OSError, ValueError):
        raw(session, type="quit")
    if ended(process, 30) is None:
        process.kill()
        process.wait()


# -----------------------------------------------------------------------------
# What comes back from a step

def test_results():
    cli("run", "-c", PROBE)
    expected = {
        "probe.location": [1.0, 2.5, -3.0],
        "mathutils.Euler((math.radians(90), 0, 0))": [1.5708, 0.0, 0.0],
        "mathutils.Quaternion((1, 0, 0, 0))": [1.0, 0.0, 0.0, 0.0],
        "mathutils.Color((1, 0.5, 0.2))": [1.0, 0.5, 0.2],
        # cos(90 degrees) in float32 is -4.37114e-08: noise, it comes back as 0.
        "mathutils.Matrix.Translation((1, 2.5, -3)) @ "
        "mathutils.Matrix.Rotation(math.radians(90), 4, 'X')":
            [[1.0, 0.0, 0.0, 1.0], [0.0, 0.0, -1.0, 2.5], [0.0, 1.0, 0.0, -3.0],
             [0.0, 0.0, 0.0, 1.0]],
    }
    found = {code: value("result = " + code) for code in expected}
    check("vectors, eulers, quaternions, colors and matrices come back as lists of numbers",
          found == expected, differences(found, expected))

    expected = {
        "probe.lock_location": [False, False, False],
        "paint.diffuse_color": [0.8, 0.8, 0.8, 1.0],
        "probe['nums']": [1, 2, 3],
        "probe['group']": {"a": 0.1, "b": [1, 2]},
        "{'b', 'c', 'a'}": ["a", "b", "c"],
        "{2, 'x'}": ["x", 2],
        "(1, (2, 3))": [1, [2, 3]],
        "{1: 'one'}": {"1": "one"},
        "[np.float32(0.1), np.arange(3), np.bool_(True)]": [0.1, [0, 1, 2], True],
        "probe": "bpy.data.objects['Probe']",
    }
    found = {code: value("result = " + code) for code in expected}
    check("Blender arrays, ID properties, sets, tuples and numpy values come back as JSON data",
          found == expected, differences(found, expected))

    result = cli("run", "-c", "result = [0.1 + 0.2, 1.0000001, -0.0, 1 / 3, 2e6 / 3, 123456789, "
                              "1e-20, True, None, 'text 0.30000000000000004', {'x': [0.1 + 0.2]}]")
    check("floats are cut to 6 significant digits, also in lists and dicts; others stay",
          result == (0, '[0.3,1.0,0.0,0.333333,666667.0,123456789,1e-20,true,null,'
                        '"text 0.30000000000000004",{"x":[0.3]}]\n', ""), show(result))


def test_big_result(session):
    result = cli("run", "-c", "big = list(range(100000))\nresult = big")
    check("a huge result is not sent: one line says how big it was and what to do instead",
          result[0] == 0 and result[1] == "" and result[2].count("\n") == 1 and
          result[2].startswith("result not sent: 588891 characters") and "summary" in result[2],
          show(result))
    answer, size = raw(session, code="result = big")
    check("the answer stays small, it counts as done", answer["ok"] and "result" not in answer
          and size < 1000, "{:d} bytes".format(size))
    check("the effects of the step stand", value("result = len(big)") == 100000)


def test_expression():
    count = value("result = len(bpy.data.objects)")
    result = cli("run", "-c", "len(bpy.data.objects)")
    check("a single expression is its own result, like in a REPL",
          result == (0, "{:d}\n".format(count), ""), show(result))
    result = cli("run", "-c", "bpy.data.objects['Probe'].location")
    check("also an attribute: the location of an object",
          result == (0, "[1.0,2.5,-3.0]\n", ""), show(result))
    result = cli("run", "-c", "print('hi')")
    check("a single call that returns None prints only what it printed",
          result == (0, "hi\n", ""), show(result))
    result = cli("run", "-c", "bpy.ops.object.select_all(action='DESELECT')")
    check("an operator that did its work says nothing ({'FINISHED'} is left out)",
          result == (0, "", ""), show(result))
    result = cli("run", "-c", "x = 5\nx")
    check("code of more statements returns only `result`, as before", result == (0, "", ""),
          show(result))
    result = cli("run", "-c", "(result := 'set') + ' and more'")
    check("`result` wins over the value of the expression", result == (0, '"set"\n', ""),
          show(result))
    result = cli("run", "--timeout", "0.5", "-c", "sum(1 for _ in iter(int, 1))")
    check("an endless expression is stopped after its timeout",
          result[0] == 1 and result[2].startswith("line 1 of your code\n") and
          result[2].endswith(STOPPED.format("0.5")), show(result))


def test_stderr(blender):
    result = cli("run", "-c", "import sys\nprint('to stderr', file=sys.stderr)")
    check("what the code writes to stderr comes back on stderr",
          result == (0, "", "to stderr\n"), show(result))
    result = cli("run", "-c", "import warnings\nwarnings.warn('old api', DeprecationWarning)")
    check("a deprecation in the agent's code comes back, with its line",
          result == (0, "", "line 2 of your code: DeprecationWarning: old api\n"), show(result))
    if value("result = bpy.app.version >= (5, 0, 0)") is True:
        result = cli("run", "-c", "old = bpy.data.materials.new('Old')\nold.use_nodes = True")
        check("so does a deprecated bpy API (Blender 5)",
              result[0] == 0 and result[2].startswith("line 2 of your code: DeprecationWarning: ")
              and "use_nodes" in result[2], show(result))
    result = cli("run", "-c", "import warnings\nfor i in range(50):\n"
                              "    warnings.warn('again', DeprecationWarning)")
    check("a warning in a loop comes once", result == (
        0, "", "line 3 of your code: DeprecationWarning: again\n"), show(result))
    result = cli("run", "-c", "path = 'C:\\d'")
    # Python 3.12 made it a SyntaxWarning, Blender 4.x has Python 3.11.
    kind = "SyntaxWarning" if value("import sys\nresult = sys.version_info >= (3, 12)") else \
        "DeprecationWarning"
    check("a warning of the compiler too", result == (
        0, "", "line 1 of your code: {:s}: invalid escape sequence '\\d'\n".format(kind)),
        show(result))
    cli("run", "-c", NOISY_HELPER)
    result = cli("run", "-c", "_aif['noisy']()")
    check("a warning from inside a helper is not the agent's: it is not shown",
          result == (0, "", ""), show(result))

    result = cli("run", "-c", "print('before')\nimport sys\nprint('note', file=sys.stderr)\n1 / 0")
    check("code that fails still shows what it printed before, then the error",
          result == (1, "before\n", "note\nline 4 of your code\n"
                                    "ZeroDivisionError: division by zero\n"), show(result))
    result = cli("run", "-c", "raise ValueError('x' * 100000)")
    check("a huge error message is cut like printed text",
          result[0] == 1 and len(result[2]) < 2000 and "characters left out" in result[2] and
          result[2].startswith("line 1 of your code\nValueError: xxx"),
          "{:d} characters".format(len(result[2])))


def test_directory(session, directory, work):
    """Blender started in `directory`, the agent works in `work`."""
    os.makedirs(os.path.join(work, "out"))
    result = cli("run", "-c", "with open('rel.txt', 'w') as fh:\n    fh.write('here')\n"
                              "bpy.ops.wm.save_as_mainfile(filepath='out/x.blend', copy=True)")
    check("relative paths in the code mean the directory of the agent",
          result[0] == 0 and os.path.exists(os.path.join(work, "rel.txt")) and
          os.path.exists(os.path.join(work, "out", "x.blend")) and
          not os.path.exists(os.path.join(directory, "rel.txt")),
          show(result) + " " + " ".join(os.listdir(work)))
    answer, _size = raw(session, code="import os\nresult = os.getcwd()")
    where = answer.get("result")
    # samefile: Windows may give the short name of a folder (RUNNER~1) for the long one.
    check("a request without a directory runs where Blender started",
          isinstance(where, str) and os.path.isdir(where) and os.path.samefile(where, directory),
          answer)
    missing = os.path.join(work, "gone")
    answer, _size = raw(session, code="x = 1", cwd=missing)
    check("a directory that Blender can not enter: one line that names it",
          answer["ok"] is False and missing in answer["error"] and "\n" not in answer["error"],
          answer)


def test_reset():
    cli("run", "-c", "kept = 'old'\n_aif['_marker'] = 'same kit'\nkey = 5")
    result = cli("reset")
    check("reset prints nothing", result == (0, "", ""), show(result))
    state = value("result = ['kept' in globals(), _aif.get('_marker'), callable(key), "
                  "flat('After Reset', '#ffffff').name, bpy.app.version_string != '']")
    check("reset forgets the variables, keeps bpy and the helpers without loading them again",
          state == [False, "same kit", True, "After Reset", True], state)


def test_ping():
    result = cli("ping")
    try:
        state = json.loads(result[1])
    except ValueError:
        state = {}
    check("ping tells the memory of Blender in MB and its seconds since start, in one short line",
          result[0] == 0 and isinstance(state.get("rss_mb"), int) and state["rss_mb"] > 10 and
          isinstance(state.get("up_s"), int) and state["up_s"] >= 0 and len(result[1]) < 120,
          result[1].strip())


# -----------------------------------------------------------------------------
# How the channel holds up

def test_hang_up(session):
    hang_up(session, "import time\nfor step in range(15):\n    time.sleep(0.1)\nfinished = True")
    time_start = time.monotonic()
    result = cli("run", "-c", "result = 'finished' in globals()")
    seconds = time.monotonic() - time_start
    check("a client that hangs up while its step runs: the step is stopped, nobody waits for it",
          result[:2] == (0, "false\n") and seconds < 1.0,
          "{:s}, {:.2f} s".format(show(result), seconds))
    hang_up(session, "print('x' * 3000000)", read=1)
    result = cli("ping")
    check("and the next client gets its answers, also after a big one was dropped",
          result[0] == 0 and '"pid"' in result[1], show(result))


def test_two_clients(session):
    cli("run", "-c", "log = []")
    answers = {}

    def ask(tag):
        blender = client.Blender(session=session)
        try:
            answers[tag] = blender.request(type="exec", code=(
                "import time\nlog.append({0!r})\ntime.sleep(0.3)\nlog.append({0!r})\n"
                "result = {0!r} * 2".format(tag)))
        finally:
            blender.close()

    threads = [threading.Thread(target=ask, args=(tag,)) for tag in "ab"]
    time_start = time.monotonic()
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)
    seconds = time.monotonic() - time_start
    log = value("result = log")
    check("two clients at once: each gets its own answer",
          {tag: answer.get("result") for tag, answer in answers.items()} == {"a": "aa", "b": "bb"},
          answers)
    check("their steps run one after the other, never mixed",
          log in (["a", "a", "b", "b"], ["b", "b", "a", "a"]) and seconds >= 0.6,
          "{!r}, {:.2f} s".format(log, seconds))


def test_kit_missing(session):
    answer, _size = raw(session, code="x = 1", kit="another version")
    check("code that needs another version of the helper kit is not run",
          answer == {"ok": False, "error": "aif-kit-missing"}, answer)
    cli("run", "-c", "_aif_kit = 'stale'")
    result = cli("run", "--quiet", "-c", "result = flat('Reloaded', '#ffffff').name")
    check("the client loads the kit again then, the step runs once",
          result == (0, '"Reloaded"\n', ""), show(result))
    answer, _size = raw(session, type="pong")
    check("an unknown request type: the answer names the known ones",
          answer == {"ok": False, "error": "Unknown request type 'pong', known: exec ping "
                                           "reset quit alive"}, answer)


def test_latency(session):
    blender = client.Blender(session=session)
    times = {"ping": [], "exec": []}
    try:
        for _number in range(200):
            for kind, request in (("ping", {"type": "ping"}),
                                  ("exec", {"type": "exec", "code": "x = 1"})):
                time_start = time.perf_counter()
                blender.request(**request)
                times[kind].append((time.perf_counter() - time_start) * 1000.0)
    finally:
        blender.close()
    medians = {kind: statistics.median(values) for kind, values in times.items()}
    check("a round trip takes a few ms at most, no polling in between",
          max(medians.values()) < 5.0,
          "median ping {ping:.3f} ms, exec {exec:.3f} ms".format(**medians))


def test_quit(process, directory):
    path = os.path.join(directory, "session-{:d}.json".format(process.pid))
    blender = client.Blender(pid=process.pid)
    answer = blender.request(type="quit")
    time_answer = time.monotonic()
    while os.path.exists(path) and time.monotonic() - time_answer < 5.0:
        time.sleep(0.002)
    seconds = time.monotonic() - time_answer
    blender.close()
    code = ended(process, 30)
    check("after the answer to quit, Blender closes the channel at once",
          answer.get("ok") and seconds < 0.15 and code == 0,
          "{:.3f} s until the session file was gone, exit {!r}".format(seconds, code))
    output = process.stdout.read()
    check("the warnings, the agent's and the helpers', are in the output of Blender",
          "<ai-first>:2: DeprecationWarning: old api" in output and "kit-probe" in output,
          output[-300:].replace("\n", " | "))
    check("and no error of its own", "Traceback" not in output,
          output[-300:].replace("\n", " | "))


def test_terminate(blender, base, started):
    if os.name == "nt":
        # os.kill with SIGTERM terminates the process there, no handler runs.
        print("test_terminate: Windows has no SIGTERM a process can handle, not checked")
        return
    directory = os.path.join(base, "terminate")
    os.makedirs(directory, mode=0o700)
    process, session = start(blender, directory)
    started.append(process)
    answers = []
    # The code marks that it runs: SIGTERM before that (Blender still busy with its warm-up
    # picture, slow on the macOS runner) would test something else.
    marker = os.path.join(base, "terminate-running")
    asking = threading.Thread(target=lambda: answers.append(raw(
        session, code="open({!r}, 'w').close()\nwhile True:\n    pass".format(marker))[0]))
    asking.start()
    waited = time.monotonic() + 30.0
    while not os.path.exists(marker) and time.monotonic() < waited:
        time.sleep(0.05)
    time.sleep(0.1)
    os.kill(process.pid, signal.SIGTERM)
    code = ended(process, 5.0)
    asking.join(10)
    error = answers[0].get("error", "") if answers else ""
    check("SIGTERM while code runs ends Blender like a quit request",
          code == 0 and not os.listdir(directory),
          "exit {!r}, left: {!r}".format(code, os.listdir(directory)))
    check("the client of that code learns why it stopped",
          error.endswith("Blender was ended (SIGTERM) while the code ran\n"),
          error.strip().split("\n")[-1])


def test_sigpipe(blender, base, started):
    """Python ignores SIGPIPE, Blender may not. A Python with bpy is made to behave like that."""
    if not hasattr(signal, "SIGPIPE"):
        print("test_sigpipe: no SIGPIPE here (Windows), not checked")
        return
    directory = os.path.join(base, "sigpipe")
    os.makedirs(directory, mode=0o700)
    command = headless_command(blender)
    if os.path.basename(blender).startswith("python"):
        command = [blender, "-c", (
            "import runpy, signal, sys\nsignal.signal(signal.SIGPIPE, signal.SIG_DFL)\n"
            "sys.argv = [{0!r}]\nrunpy.run_path({0!r}, run_name='__main__')").format(command[1])]
    process, session = launch(command, directory)
    started.append(process)
    hang_up(session, "print('x' * 5000000)", read=1)
    time.sleep(1.5)
    alive = process.poll() is None
    answer = raw(session, code="result = 7")[0] if alive else {}
    check("a client that hangs up during a big answer does not end Blender (SIGPIPE)",
          alive and answer.get("result") == 7, "exit {!r}".format(process.poll()))
    quit_blender(process, session)


def test_private_directory(blender, base, started):
    if os.name == "nt":
        # The rights of a folder there are an access list of the user's profile, not a mode.
        print("test_private_directory: Windows has no mode bits for folders, not checked")
        return
    directory = os.path.join(base, "open")
    os.makedirs(directory)
    os.chmod(directory, 0o755)
    process, session = start(blender, directory)
    started.append(process)
    mode = stat.S_IMODE(os.stat(directory).st_mode)
    check("a session directory others can enter is closed to them at start",
          mode == 0o700, oct(mode))
    quit_blender(process, session)

    shared = os.path.join(base, "shared")
    os.makedirs(shared)
    os.chmod(shared, 0o1777)
    process, session = start(blender, shared)
    started.append(process)
    mode = stat.S_IMODE(os.stat(shared).st_mode)
    check("but not a shared one like /tmp (sticky)", mode == 0o1777, oct(mode))
    quit_blender(process, session)


def test_relative_directory(blender, base, started):
    """Session directory given relative to a start directory that is removed while Blender
    runs: the session file must still go away at the end."""
    if os.name == "nt":
        print("test_relative_directory: Windows removes no folder a process works in, not checked")
        return
    home = os.path.join(base, "home")
    sessions = os.path.join(base, "sessions")
    os.makedirs(home)
    os.makedirs(sessions, mode=0o700)
    process, session = launch(headless_command(blender), sessions, cwd=home,
                              session_dir=os.path.join("..", "sessions"))
    started.append(process)
    os.rmdir(home)
    # Blender can not go back to where it started after this step, it stays in `base`.
    raw(session, code="x = 1", cwd=base)
    raw(session, type="quit")
    code = ended(process, 30)
    check("a relative session directory works, also once Blender's start directory is gone",
          code == 0 and not os.listdir(sessions), "exit {!r}, left: {!r}".format(
              code, os.listdir(sessions)))


def test_timer_thread(blender, base, started):
    """Blender 4.x on Windows has no SIGALRM: a thread keeps the time limit of a step there
    (server.py, `_Timer`). BLENDER_AI_FIRST_TIMER=thread makes any Blender work like that."""
    directory = os.path.join(base, "timer")
    os.makedirs(directory, mode=0o700)
    process, session = launch(headless_command(blender), directory,
                              BLENDER_AI_FIRST_TIMER="thread")
    started.append(process)
    began = time.monotonic()
    answer = raw(session, code="while True:\n    pass", timeout=3)[0]
    took = time.monotonic() - began
    check("without SIGALRM, an endless loop is stopped after its 3 s",
          answer.get("ok") is False and 2.9 <= took < 6.0 and
          answer.get("error", "").endswith(STOPPED.format("3")),
          "%.2f s, %s" % (took, str(answer)[-200:]))
    answer = raw(session, code="result = 7")[0]
    check("and Blender works on after it", answer.get("result") == 7, str(answer)[:200])
    answer = raw(session, code="while True:\n    try:\n        x = 1\n"
                 "    except Exception:\n        pass", timeout=0.5)[0]
    check("except Exception in the code does not catch that stop either",
          answer.get("error", "").endswith(STOPPED.format("0.5")), str(answer)[-200:])
    answer = raw(session, code="import time\ntime.sleep(0.6)\nresult = 8", timeout=5)[0]
    time.sleep(0.5)
    later = raw(session, code="import time\ntime.sleep(5.2)\nresult = 9", timeout=0)[0]
    check("a step that ends in its time is not stopped, nor is the next one later",
          answer.get("result") == 8 and later.get("result") == 9,
          "{!s} | {!s}".format(str(answer)[:200], str(later)[:200]))
    quit_blender(process, session)


def main():
    blender = blender_path()
    started = []
    here = os.getcwd()
    with tempfile.TemporaryDirectory() as base:
        directory = os.path.join(base, "main")
        work = os.path.join(base, "work")
        os.makedirs(directory, mode=0o700)
        os.makedirs(work)
        os.environ.update(BLENDER_AI_FIRST_DIR=directory, BLENDER_AI_FIRST_PORT="0")
        # Blender starts in its session directory, the agent works in another one.
        os.chdir(directory)
        process, session = start(blender, directory)
        started.append(process)
        os.chdir(work)
        tests = ((test_results,), (test_big_result, session), (test_expression,),
                 (test_stderr, blender), (test_directory, session, directory, work),
                 (test_reset,), (test_ping,), (test_hang_up, session),
                 (test_limits, session, process),
                 (test_two_clients, session), (test_kit_missing, session),
                 (test_latency, session), (test_quit, process, directory),
                 (test_terminate, blender, base, started), (test_sigpipe, blender, base, started),
                 (test_private_directory, blender, base, started),
                 (test_relative_directory, blender, base, started),
                 (test_timer_thread, blender, base, started))
        try:
            for test, *args in tests:
                try:
                    test(*args)
                except (RuntimeError, OSError, ValueError, KeyError, IndexError) as ex:
                    # Blender ended or stopped answering.
                    check(test.__name__ + " got its answers", False, repr(ex))
        finally:
            os.chdir(here)
            # Never leave a Blender of the tests behind, whatever failed.
            for process in started:
                if process.poll() is None:
                    process.kill()
                    process.wait()
    check("no Blender of the tests is left running",
          all(process.poll() is not None for process in started))
    return finish()


if __name__ == "__main__":
    sys.exit(main())
