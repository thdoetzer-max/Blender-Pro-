"""Fuzz test of the command channel (B4): broken requests must not hurt Blender.

    python3 tests/test_fuzz.py /path/to/blender       # or a Python with the bpy module

Starts one headless Blender on the channel it takes by default (a Unix socket in the session
directory on Linux and macOS, TCP on 127.0.0.1 on Windows) and sends it what no client.py
sends: cut-off JSON, wrong types, an empty request, more than 16 MB, 40 connections at once,
connections closed in the middle of a request, 50 wrong tokens in a row, Unicode garbage in the
code, and seeded random bytes. Every case is a check of its own; after each, `ping` must answer
as usual and Blender must still run. At the end its memory must not have grown by 50 MB.
"""
import json
import os
import random
import socket
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import blender_path, check, environment, finish, spawn, headless_command  # noqa: E402
import harness  # noqa: E402

TOO_LARGE = 16 * 1024 * 1024 + 10
# MB the memory of Blender may grow by over all cases.
RSS_GROWTH_MAX = 50.0


def start(blender, directory):
    """A Blender on its default channel: the Unix socket where there is one, else TCP."""
    # No first picture after the start: its memory would count as grown in the first case.
    env = environment(directory, BLENDER_AI_FIRST_WARM="0")
    if os.name != "nt":
        env["BLENDER_AI_FIRST_PORT"] = "unix"
    process = spawn(headless_command(blender), env=env)
    path = os.path.join(directory, "session-%d.json" % process.pid)
    end = time.monotonic() + 120.0
    while time.monotonic() < end:
        if os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                return process, json.load(fh)
        if process.poll() is not None:
            break
        time.sleep(0.1)
    process.kill()
    raise RuntimeError("Blender did not open the channel:\n" + process.stdout.read())


def connect(session, timeout=60.0):
    if session.get("socket"):
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(timeout)
        sock.connect(session["socket"])
        return sock
    return socket.create_connection(("127.0.0.1", session["port"]), timeout=timeout)


def answer(sock):
    """The next line of the server, decoded; None when it closed the connection first."""
    line = sock.makefile("rb").readline()
    return json.loads(line) if line else None


def send(session, data, timeout=60.0):
    """Send bytes as they are on a connection of its own. The answer, None for none."""
    with connect(session, timeout) as sock:
        sock.sendall(data)
        return answer(sock)


def ask(session, **request):
    request.setdefault("token", session["token"])
    return send(session, json.dumps(request).encode("utf-8") + b"\n")


def error_is(found, text):
    return isinstance(found, dict) and found.get("ok") is False and text in str(
        found.get("error"))


class Fuzz:
    def __init__(self, session, process):
        self.session = session
        self.process = process
        self.rss = [self.ping_rss()]

    def ping_rss(self):
        found = ask(self.session, type="ping")
        if not (isinstance(found, dict) and found.get("ok")):
            return None
        return found["result"].get("rss_mb")

    def case(self, name, run):
        """Run one case and check its answers, then that Blender is fine."""
        try:
            ok, detail = run()
        except (OSError, ValueError) as ex:
            ok, detail = False, repr(ex)
        check(name, ok, detail)
        alive = self.process.poll() is None
        rss = None
        try:
            rss = self.ping_rss() if alive else None
        except (OSError, ValueError) as ex:
            detail = repr(ex)
        else:
            detail = "rss {!r} MB".format(rss)
        check("after it: Blender runs and ping answers", alive and rss is not None,
              detail if alive else "Blender ended: " + harness.output(self.process)[-500:])
        if rss is not None:
            self.rss.append(rss)


def cut_off(session):
    token = json.dumps(session["token"])
    results = [send(session, data) for data in (
        b'{"token": ' + token.encode() + b', "type": "pi\n',
        b'{"token": ' + token.encode() + b', "code": "1 + \n',
        b'{"token"\n',
        b'{\n',
        b'"\n',
        b'[1, 2\n',
    )]
    return all(error_is(r, "not valid JSON") for r in results), str(results)[:300]


def wrong_types(session):
    expected = [
        (b"[1, 2]\n", "not an object"),
        (b'"ping"\n', "not an object"),
        (b"null\n", "not an object"),
        (b"42\n", "not an object"),
        (json.dumps({"token": 42, "type": "ping"}).encode() + b"\n", "Invalid token"),
        (json.dumps({"token": None}).encode() + b"\n", "Invalid token"),
        (json.dumps({"token": [session["token"]]}).encode() + b"\n", "Invalid token"),
    ]
    results = [(send(session, data), text) for data, text in expected]
    for request, text in (
            (dict(type=["exec"]), "Unknown request type"),
            (dict(type={"a": 1}), "Unknown request type"),
            (dict(type=None), "Unknown request type"),
            (dict(code=12), "has no code"),
            (dict(code=["1"]), "has no code"),
            (dict(code=None), "has no code"),
            (dict(code="1", timeout="3"), "timeout is not a number"),
            (dict(code="1", timeout=[3]), "timeout is not a number"),
            (dict(code="1", timeout=True), "timeout is not a number"),
            (dict(code="1", cwd=17), "can not work in the directory"),
            (dict(code="1", cwd=["/"]), "can not work in the directory"),
            (dict(code="1", cwd="\x00"), "can not work in the directory"),
            (dict(code="1", kit={"v": 1}), "aif-kit-missing")):
        results.append((ask(session, **request), text))
    # Odd but valid: runs, a timeout that is no limit.
    for request in (dict(code="1 + 1", timeout=-5), dict(code="1 + 1", timeout=1e308),
                    dict(code="1 + 1", step="yes", quiet=[1]), dict(code="1 + 1", stream=7)):
        results.append((ask(session, **request), None))
    for data in (b'{"token": ' + json.dumps(session["token"]).encode() +
                 b', "code": "1 + 1", "timeout": NaN}\n',
                 b'{"token": ' + json.dumps(session["token"]).encode() +
                 b', "code": "1 + 1", "timeout": Infinity}\n'):
        results.append((send(session, data), None))
    bad = [(r, text) for r, text in results if not (
        error_is(r, text) if text else isinstance(r, dict) and r.get("ok") is True and
        r.get("result") == 2)]
    return not bad, str(bad)[:400]


def empty(session):
    results = [send(session, data) for data in (b"\n", b"\r\n", b"   \n", b"{}\n")]
    ok = all(error_is(r, "not valid JSON") for r in results[:3]) and error_is(
        results[3], "Invalid token")
    with connect(session, 10.0) as sock:
        sock.shutdown(socket.SHUT_WR)
        closed = answer(sock) is None
    return ok and closed, str(results)


def too_large(session):
    """One line of more than 16 MB, and as much without an end of line."""
    results = []
    for data in (b"x" * TOO_LARGE + b"\n",
                 b'{"token": ' + json.dumps(session["token"]).encode() + b', "code": "' +
                 b"a" * TOO_LARGE + b'"}\n',
                 b"y" * TOO_LARGE):
        with connect(session) as sock:
            try:
                sock.sendall(data)
            except OSError:
                # The server answered and closed before it read everything.
                pass
            try:
                results.append(answer(sock))
            except OSError as ex:
                results.append(repr(ex))
    return all(error_is(r, "too large") for r in results), str(results)[:300]


def many_at_once(session):
    """40 connections at once, each a ping: every one gets an answer, at most 8 are refused."""
    results = [None] * 40
    go = threading.Event()

    def one(index):
        try:
            with connect(session, 60.0) as sock:
                go.wait()
                try:
                    sock.sendall(json.dumps({"token": session["token"], "type": "ping"})
                                 .encode() + b"\n")
                except OSError:
                    # Refused and closed before it sent: the refusal is there to read.
                    pass
                results[index] = answer(sock)
        except (OSError, ValueError) as ex:
            results[index] = repr(ex)

    threads = [threading.Thread(target=one, args=(i,)) for i in range(40)]
    for thread in threads:
        thread.start()
    time.sleep(0.5)
    go.set()
    for thread in threads:
        thread.join(90)
    ok = sum(1 for r in results if isinstance(r, dict) and r.get("ok") is True)
    refused = sum(1 for r in results if error_is(r, "Too many connections"))
    return ok + refused == 40 and ok >= 32, "{:d} ok, {:d} refused, others {!s}".format(
        ok, refused, [r for r in results if not isinstance(r, dict)][:3])


def many_idle(session):
    """40 connections open at once that send nothing, then all closed: the threads come back."""
    socks = []
    try:
        for _ in range(40):
            socks.append(connect(session, 30.0))
        time.sleep(0.5)
    finally:
        for sock in socks:
            sock.close()
    time.sleep(0.5)
    # As many as Blender takes at once, after they left: none refused.
    return many_at_once(session)


def closed_midway(session):
    """Connections closed in the middle of a request: of the JSON, before its end of line, of a
    step that runs; and one reset by the client."""
    token = json.dumps(session["token"]).encode()
    for data in (b'{"token": ' + token + b', "co',
                 b'{"token": ' + token + b', "code": "x = 1"}',
                 b'{"token": ' + token[:10]):
        with connect(session) as sock:
            sock.sendall(data)
    with connect(session) as sock:
        sock.sendall(b'{"token": ' + token + b', "code": "import time\\ntime.sleep(0.5)", '
                     b'"step": true}\n')
        time.sleep(0.1)
    with connect(session) as sock:
        sock.sendall(b'{"token": ' + token + b', "code": "')
        # RST instead of FIN.
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, b"\x01\x00\x00\x00\x00\x00\x00\x00")
    time.sleep(1.0)
    found = ask(session, code="x")
    # x = 1 was never complete: never run.
    return error_is(found, "NameError"), str(found)[:200]


def wrong_tokens(session):
    """50 wrong tokens in a row, of all sorts: each Invalid token, each after a delay."""
    tokens = ["wrong", "", " ", session["token"][:-1], session["token"] + "x",
              session["token"].upper(), "\ud800", "\udfff" * 40, "\x00" * 43, "\u00e9" * 43,
              "\U0001F600" * 11, "a" * 100000]
    rng = random.Random(4)
    while len(tokens) < 50:
        tokens.append("".join(chr(rng.randrange(1, 0x10FFFF)) for _ in range(rng.randrange(60)))
                      .encode("utf-8", "surrogatepass").decode("utf-8", "replace"))
    began = time.monotonic()
    bad = []
    for token in tokens:
        found = ask(session, token=token, type="ping")
        if not error_is(found, "Invalid token"):
            bad.append((token[:20], found))
    took = time.monotonic() - began
    return not bad and took >= 50 * 0.2, "{:.1f} s {!s}".format(took, bad[:3])


def unicode_code(session):
    """Unicode garbage in the code: each gets an answer, the right one where it runs."""
    results = []
    for code, wanted in (
            ("result = '\U0001F600\u202e\\x00\ufeff'", "\U0001F600\u202e\u0000\ufeff"),
            ("'\u00e4\u00f6\u00fc' * 3", "\u00e4\u00f6\u00fc" * 3),
            ("\ufeff1 + 1", 2),
            ("result = len('\\ud800\\udfff')", 2),
            ("result = '\ud800'", None),
            ("print('\udcff'); 3", None),
            ("\ud800", None),
            ("x = 1\x00", None),
            ("\u202e\u202d\u2066", None),
            ("\U0001F600 = 1", None),
            ("\x1b[2J\x07\x08", None),
            ("result = '\U0010FFFF' * 1000", "\U0010FFFF" * 1000),
    ):
        found = ask(session, code=code)
        good = isinstance(found, dict) and "ok" in found and (
            wanted is None or found.get("result") == wanted)
        if not good:
            results.append((code[:20], found))
    # Not UTF-8 at all.
    for data in (b'{"token": ' + json.dumps(session["token"]).encode() + b', "code": "\xff\xfe"}\n',
                 b"\xc3\x28\xa0\xa1\n", b"\xed\xa0\x80\n"):
        found = send(session, data)
        if not error_is(found, "not valid JSON"):
            results.append((data[-12:], found))
    return not results, str(results)[:400]


def random_bytes(session):
    """Seeded random lines: bytes, JSON with random fields. Each gets an answer, no crash."""
    rng = random.Random(25)
    keys = ["token", "type", "code", "timeout", "cwd", "kit", "step", "atomic", "quiet",
            "stream"]
    values = [None, True, 0, -1, 1.5, "", "x", [], {}, [None], {"a": []}, "\ud800",
              session["token"], "exec", "ping", "reset", "alive", 10 ** 30]
    bad = []
    for i in range(150):
        if i % 3 == 0:
            data = bytes(rng.randrange(256) for _ in range(rng.randrange(1, 300)))
            data = data.replace(b"\n", b"") + b"\n"
        else:
            request = {rng.choice(keys): rng.choice(values) for _ in range(rng.randrange(6))}
            if rng.random() < 0.7:
                request["token"] = session["token"]
            if request.get("type") in ("quit", "reset"):
                request["type"] = "ping"
            data = json.dumps(request).encode("utf-8", "surrogatepass") + b"\n"
        try:
            found = send(session, data, 30.0)
        except (OSError, ValueError) as ex:
            found = repr(ex)
        if not (isinstance(found, dict) and "ok" in found):
            bad.append((data[:40], found))
    return not bad, str(bad[:3])[:400]


def main():
    blender = blender_path()
    with tempfile.TemporaryDirectory() as base:
        directory = os.path.join(base, "session")
        os.makedirs(directory, mode=0o700)
        os.environ["BLENDER_AI_FIRST_DIR"] = directory
        process, session = start(blender, directory)
        try:
            fuzz = Fuzz(session, process)
            check("the channel is the default one: a Unix socket, TCP on Windows",
                  bool(session.get("socket")) == (os.name != "nt"), str(session.get("socket")))
            for name, run in (
                    ("cut-off JSON: not valid JSON, each", cut_off),
                    ("wrong types: each its own error, odd but valid ones run", wrong_types),
                    ("an empty request: an error; a connection closed at once: no answer",
                     empty),
                    ("more than 16 MB, with an end of line or without: too large", too_large),
                    ("40 connections at once: each answered, at most 8 refused", many_at_once),
                    ("40 idle connections, closed: then 40 at once as before", many_idle),
                    ("connections closed in the middle of a request: nothing half runs",
                     closed_midway),
                    ("50 wrong tokens in a row, Unicode ones too: Invalid token, each slow",
                     wrong_tokens),
                    ("Unicode garbage in the code: an answer for each, right where it runs",
                     unicode_code),
                    ("150 seeded random requests: an answer for each", random_bytes)):
                fuzz.case(name, lambda run=run: run(session))
            rss = [r for r in fuzz.rss if r is not None]
            check("Blender's memory grew by less than {:g} MB over all cases".format(
                RSS_GROWTH_MAX), rss and max(rss) - rss[0] < RSS_GROWTH_MAX,
                "{!s} MB".format(rss))
        finally:
            harness.stop(process)
            if process.poll() is None:
                process.kill()
                process.wait()
    return finish()


if __name__ == "__main__":
    sys.exit(main())
