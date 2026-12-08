"""Tests for the command channel: the timeout for runaway code, and the end of a headless Blender.

    python3 tests/test_channel.py /path/to/blender       # or a Python with the bpy module

Starts one headless AI-first Blender with a session directory of its own and drives it through
client.py, the way an agent does.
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
from harness import blender_path, check, finish, start, stop  # noqa: E402
import client  # noqa: E402

STOPPED = "TimeoutError: stopped after {:s} s; give it more with --timeout S\n"


def cli(*argv):
    """Run a client.py command like an agent. Returns (exit code, stdout, stderr, seconds)."""
    out, err = io.StringIO(), io.StringIO()
    time_start = time.monotonic()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = client.main(list(argv))
    return code, out.getvalue(), err.getvalue(), time.monotonic() - time_start


def show(code, out, err, seconds):
    return "exit {:d}, {:.1f} s, out {!r}, err {!r}".format(code, seconds, out, err)


def test_timeout(session):
    result = cli("run", "-c", "kept = 41")
    check("a step without a timeout of its own runs", result[:3] == (0, "", ""), show(*result))

    result = cli("run", "--timeout", "2", "-c", "count = 0\nwhile True: count += 1")
    code, out, err, seconds = result
    check("an endless loop is stopped after its timeout", code == 1 and 2.0 <= seconds < 5.0,
          show(*result))
    check("the agent reads only its line and the reason",
          out == "" and err == "line 2 of your code\n" + STOPPED.format("2"), show(*result))

    result = cli("ping")
    check("Blender answers right after", result[0] == 0 and '"pid":' in result[1],
          show(*result))
    result = cli("run", "-c", "result = [kept, count > 1000]")
    check("the namespace is kept, with what the stopped code did",
          result[:3] == (0, "[41,true]\n", ""), show(*result))

    response = client.Blender(session=session).request(
        type="exec", code="while True: pass", timeout=1)
    check("the answer of a stopped step says failed, with its time and the reason",
          response["ok"] is False and response["ms"] >= 1000 and
          response["error"].endswith(STOPPED.format("1")),
          (response["ok"], response["ms"], response["error"].splitlines()[-1:]))

    result = cli("run", "--timeout", "5", "-c", "print('hi')\nresult = sum(range(1000))")
    check("a normal step with a timeout is not affected", result[:3] == (0, "hi\n499500\n", ""),
          show(*result))

    result = cli("run", "--timeout", "0.5", "-c",
                 "while True:\n    try:\n        x = 1\n    except Exception:\n        pass")
    check("except Exception in the code does not catch the stop",
          result[0] == 1 and result[2].endswith(STOPPED.format("0.5")), show(*result))

    # A call into C is not interrupted, the stop comes when it returns. Before Blender 5 the
    # stop is a SIGALRM (server.py, `_quiet_install`): it ends a sleep at once.
    new = cli("run", "-c", "result = bpy.app.version >= (5, 0, 0)")[1] == "true\n"
    result = cli("run", "--timeout", "0.5", "-c", "import time\ntime.sleep(1.5)\nafter = 1")
    check("a long call into C is stopped when it returns" if new else
          "before Blender 5, a sleep is stopped at the limit",
          result[0] == 1 and (result[3] >= 1.5 if new else result[3] < 1.4) and
          result[2] == "line 2 of your code\n" + STOPPED.format("0.5"), show(*result))

    busy = "import time\nend = time.monotonic() + 0.8\nwhile time.monotonic() < end: pass"
    unlimited = cli("run", "--timeout", "0", "-c", busy)
    limited = cli("run", "--timeout", "0.3", "-c", busy)
    check("--timeout 0 is no limit", unlimited[0] == 0 and limited[0] == 1,
          "{:s} | {:s}".format(show(*unlimited), show(*limited)))


def test_client(session):
    args = client.build_parser().parse_args(["run", "-c", "x = 1"])
    check("run stops code after 100 s unless told otherwise, before the agent's tool gives up",
          args.timeout == 100.0, args.timeout)

    blender = client.Blender()
    waits = []
    for timeout in (5000, 0, None, 2):
        blender.run("x = 1", timeout=timeout)
        waits.append(blender.sock.gettimeout())
    check("the client waits at least as long as the code may run",
          waits[0] >= 5000 and waits[1] is None and waits[2] == waits[3] == 3600.0, waits)
    check("a segfault would print where it happened: the faulthandler is on",
          blender.run("import faulthandler\nresult = faulthandler.is_enabled()") is True)
    blender.close()

    # Past the client, which only sends numbers.
    with socket.create_connection(("127.0.0.1", session["port"]), timeout=30) as sock:
        sock.sendall(json.dumps({"token": session["token"], "type": "exec", "code": "x = 1",
                                 "timeout": "soon"}).encode("utf-8") + b"\n")
        response = json.loads(sock.makefile("rb").readline())
    check("a timeout that is not a number is refused",
          response == {"ok": False, "error": "The timeout is not a number"}, response)


def test_race():
    """Code that ends just when its time is up. The exception must never come later."""
    blender = client.Blender()
    failed = [response for response in (
        blender.request(type="exec", code="total = sum(range(2000))", timeout=0.05)
        for _number in range(200)) if not response.get("ok")]
    check("200 short steps with a tiny timeout all pass", not failed, failed[:2])

    # Work half as long as the timeout up to half as long again: the exception is sent while
    # the code runs, or when it just ended, or not at all. Each step is followed by one without
    # a timeout, which would get an exception that came too late.
    # Windows wakes a waiting thread every 15.6 ms: there the times are five times as long.
    unit = 0.1 if os.name == "nt" else 0.02
    stopped = other = late = 0
    for number in range(200):
        seconds = unit * (0.5 + 0.1 * (number % 11))
        response = blender.request(type="exec", timeout=unit, code=(
            "import time\nend = time.perf_counter() + {:f}\n"
            "while time.perf_counter() < end: pass".format(seconds)))
        if not response["ok"]:
            if response["error"].endswith(STOPPED.format("{:g}".format(unit))):
                stopped += 1
            else:
                other += 1
        response = blender.request(type="exec", code="for i in range(20000): pass")
        late += not response["ok"]
    check("steps that end around their timeout are stopped or pass, nothing else",
          other == 0 and 0 < stopped < 200, "{:d} stopped, {:d} other errors".format(stopped, other))
    check("no stop ever arrives after the step ended", late == 0, "{:d} late".format(late))

    response = blender.request(type="exec", code="print('still here')\nresult = total")
    check("Blender still answers, the namespace is kept",
          response.get("ok") and response["stdout"] == "still here\n" and
          response["result"] == 1999000, response)
    blender.close()


# What the other threads of Blender do while a step runs: the function each is in.
THREADS = ("import sys, threading\n"
           "main = threading.main_thread().ident\n"
           "result = [bpy.app.version[0], sorted(frame.f_code.co_name for ident, frame in "
           "sys._current_frames().items() if ident != main)]")


def test_asleep():
    """Blender 4.x crashes now and then when another Python thread runs while an operator runs:
    the connection thread of a step must sleep before the step's first operator (its undo push)."""
    blender = client.Blender()
    answers = [blender.request(type="exec", code=THREADS) for _number in range(50)]
    blender.close()
    results = [answer.get("result") for answer in answers]
    if all(result and result[0] < 5 for result in results):
        asleep = [result[1].count("_asleep_on") for result in results]
        check("Blender 4.x: in each of 50 steps the thread of the request already sleeps "
              "(_asleep_on), no other runs Python", asleep == [1] * 50,
              "{} {}".format(asleep[:5], results[:1]))
    else:
        check("Blender 5: its threads keep looking after the step", all(
            result and "_asleep_on" not in result[1] for result in results), results[:1])


# A thread of the channel's name that sleeps 0.3 s, then waits on an event: _until_parked of the
# server must wait for it to get there; one that waits already does not hold it up.
PROBE = """import sys, threading, time
frame = sys._getframe()
while frame is not None and "_until_parked" not in frame.f_globals:
    frame = frame.f_back
until_parked = frame.f_globals["_until_parked"]
woken = threading.Event()
def probe(pause):
    time.sleep(pause)
    woken.wait()
took = []
for pause in (0.3, 0.0):
    thread = threading.Thread(target=probe, args=(pause,), name="ai_first_probe")
    thread.start()
    time.sleep(0.05)
    began = time.monotonic()
    until_parked()
    took.append(round(time.monotonic() - began, 2))
    woken.set()
    thread.join()
    woken.clear()
result = took
"""


def test_parked():
    blender = client.Blender()
    took = blender.run(PROBE)
    blender.close()
    check("before a step the channel waits for each of its threads to sleep where it runs no "
          "Python (one 0.25 s away from it: about that long; one there: at once)",
          isinstance(took, list) and 0.15 <= took[0] <= 1.0 and took[1] < 0.1, str(took))


def test_quit(process, directory):
    path = os.path.join(directory, "session-{:d}.json".format(process.pid))
    existed = os.path.exists(path)
    response = client.Blender(pid=process.pid).request(type="quit")
    try:
        code = process.wait(timeout=30)
    except subprocess.TimeoutExpired:
        code = None
    check("a quit request ends the headless Blender and removes its session file",
          existed and response.get("ok") and code == 0 and not os.path.exists(path),
          "answer {!r}, exit {!r}, session file left: {!r}".format(
              response, code, os.path.exists(path)))
    output = process.stdout.read()
    clean = not any(word in output for word in ("Traceback", "Exception", "_Timeout"))
    check("Blender printed no error of its own", clean, "" if clean else output[-500:])


def main():
    blender = blender_path()
    with tempfile.TemporaryDirectory() as directory:
        os.chmod(directory, 0o700)
        os.environ.update(BLENDER_AI_FIRST_DIR=directory, BLENDER_AI_FIRST_PORT="0")
        process, session = start(blender, directory)
        tests = ((test_timeout, session), (test_client, session), (test_race,), (test_asleep,),
                 (test_parked,), (test_quit, process, directory))
        try:
            for test, *args in tests:
                try:
                    test(*args)
                except (RuntimeError, OSError, ValueError) as ex:
                    # Blender ended or stopped answering: a stray exception can do that.
                    check(test.__name__ + " got its answers", False, repr(ex))
        finally:
            if process.poll() is None:
                stop(process)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
