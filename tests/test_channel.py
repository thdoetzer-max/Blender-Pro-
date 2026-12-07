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

STOPPED = "TimeoutError: the code ran longer than {:s} s and was stopped\n"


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
    check("Blender answers right after", result[0] == 0 and '"headless":true' in result[1],
          show(*result))
    result = cli("run", "-c", "result = [kept, count > 1000]")
    check("the namespace is kept, with what the stopped code did",
          result[:3] == (0, "[41,true]\n", ""), show(*result))

    with open(session["log"], encoding="utf-8") as fh:
        records = [json.loads(line) for line in fh]
    stopped = [record for record in records if "while True: count" in record.get("code", "")]
    check("the stopped step is in the log as failed",
          len(stopped) == 1 and stopped[0]["ok"] is False and stopped[0]["ms"] >= 2000 and
          stopped[0]["error"].endswith(STOPPED.format("2")),
          [(record["ok"], record["ms"], record.get("error", "").splitlines()[-1:])
           for record in stopped])

    result = cli("run", "--timeout", "5", "-c", "print('hi')\nresult = sum(range(1000))")
    check("a normal step with a timeout is not affected", result[:3] == (0, "hi\n499500\n", ""),
          show(*result))

    result = cli("run", "--timeout", "0.5", "-c",
                 "while True:\n    try:\n        x = 1\n    except Exception:\n        pass")
    check("except Exception in the code does not catch the stop",
          result[0] == 1 and result[2].endswith(STOPPED.format("0.5")), show(*result))

    # A call into C is not interrupted, the stop comes when it returns.
    result = cli("run", "--timeout", "0.5", "-c", "import time\ntime.sleep(1.5)\nafter = 1")
    check("a long call into C is stopped when it returns",
          result[0] == 1 and result[3] >= 1.5 and
          result[2] == "line 2 of your code\n" + STOPPED.format("0.5"), show(*result))

    busy = "import time\nend = time.monotonic() + 0.8\nwhile time.monotonic() < end: pass"
    unlimited = cli("run", "--timeout", "0", "-c", busy)
    limited = cli("run", "--timeout", "0.3", "-c", busy)
    check("--timeout 0 is no limit", unlimited[0] == 0 and limited[0] == 1,
          "{:s} | {:s}".format(show(*unlimited), show(*limited)))


def test_client(session):
    args = client.build_parser().parse_args(["run", "-c", "x = 1"])
    check("run stops code after 600 s unless told otherwise", args.timeout == 600.0, args.timeout)

    blender = client.Blender()
    waits = []
    for timeout in (5000, 0, None, 2):
        blender.run("x = 1", timeout=timeout)
        waits.append(blender.sock.gettimeout())
    check("the client waits at least as long as the code may run",
          waits[0] >= 5000 and waits[1] is None and waits[2] == waits[3] == 3600.0, waits)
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
        blender.request(type="exec", code="total = sum(range(2000))", timeout=0.05, undo=False)
        for _number in range(200)) if not response.get("ok")]
    check("200 short steps with a tiny timeout all pass", not failed, failed[:2])

    # Work half as long as the timeout up to half as long again: the exception is sent while
    # the code runs, or when it just ended, or not at all. Each step is followed by one without
    # a timeout, which would get an exception that came too late.
    stopped = other = late = 0
    for number in range(200):
        seconds = 0.02 * (0.5 + 0.1 * (number % 11))
        response = blender.request(type="exec", undo=False, timeout=0.02, code=(
            "import time\nend = time.perf_counter() + {:f}\n"
            "while time.perf_counter() < end: pass".format(seconds)))
        if not response["ok"]:
            if response["error"].endswith(STOPPED.format("0.02")):
                stopped += 1
            else:
                other += 1
        response = blender.request(type="exec", undo=False, code="for i in range(20000): pass")
        late += not response["ok"]
    check("steps that end around their timeout are stopped or pass, nothing else",
          other == 0 and 0 < stopped < 200, "{:d} stopped, {:d} other errors".format(stopped, other))
    check("no stop ever arrives after the step ended", late == 0, "{:d} late".format(late))

    response = blender.request(type="exec", code="print('still here')\nresult = total")
    check("Blender still answers, the namespace is kept",
          response.get("ok") and response["stdout"] == "still here\n" and
          response["result"] == 1999000, response)
    blender.close()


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
        tests = ((test_timeout, session), (test_client, session), (test_race,),
                 (test_quit, process, directory))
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
