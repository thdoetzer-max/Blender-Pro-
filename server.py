# SPDX-License-Identifier: GPL-2.0-or-later

"""
The channel of a headless Blender that only an AI agent operates. No window, no people.

Start::

   blender -b --factory-startup --python server.py
   python3 server.py                  # with the bpy module from PyPI

or let the agent do it: ``python3 client.py start``.

A TCP server on the loopback interface runs Python code on the main thread of Blender.
Every request needs the token from the session file, which only the current user can read.
Requests of several clients run one after the other.

Request, one JSON object per line::

   {"token": "...", "type": "exec", "code": "...", "timeout": 600, "cwd": "/work"}

Response, one JSON object per line::

   {"ok": true, "stdout": "...", "stderr": "...", "result": ..., "ms": 12.3}

The code runs in a namespace that is kept between requests, in the directory ``"cwd"`` (the one
of the client, so relative paths mean the same to both). The value of the variable ``result``
is sent back. Code that is a single expression sends its value, like a REPL: nothing for None
and for the ``{'FINISHED'}`` of an operator. Results are plain JSON: vectors, matrices and
arrays of Blender become lists, sets sorted lists, floats keep 6 significant digits. A result
longer than ``RESULT_SIZE_MAX`` is left out, a line in ``"stderr"`` says so. ``"stderr"`` (only
there when not empty) has what the code wrote to stderr and the warnings of its own lines.

Code that runs longer than ``"timeout"`` seconds is stopped with an error, so a runaway loop does
not cost the scene (no limit when it is missing or 0). With ``"kit": VERSION`` the code runs only
when the helper kit of client.py is loaded in that version, else the error is ``KIT_MISSING``.

``"type": "ping"`` returns the state, ``"type": "reset"`` forgets the variables of the agent
(bpy and the helper kit stay), ``"type": "quit"`` ends Blender after the answer. SIGTERM ends it
like a quit request, also while code runs.

Environment variables:

- ``BLENDER_AI_FIRST_DIR``: directory for the session files (``~/.blender-ai-first``).
- ``BLENDER_AI_FIRST_PORT``: port of the channel (9977, any free port if it is in use).
"""

import bpy

PORT_DEFAULT = 9977
REQUEST_SIZE_MAX = 16 * 1024 * 1024
# Characters of JSON. A longer result would flood the context of the agent, it is left out.
RESULT_SIZE_MAX = 100000
# The file name of the agent's code in tracebacks and warnings, client.py looks for it.
CODE_NAME = "<ai-first>"
# The answer to code that needs the helper kit when it is not loaded, client.py loads it then.
KIT_MISSING = "aif-kit-missing"


class _State:
    __slots__ = (
        "closed",
        "home",
        "jobs",
        "namespace",
        "port",
        "quit",
        "session_path",
        "socket",
        "started",
        "token",
    )

    def __init__(self):
        import queue
        import time

        # Set when the channel is closed, requests are not accepted anymore.
        self.closed = False
        # The directory Blender started in. Requests without "cwd" run there.
        self.home = None
        self.jobs = queue.Queue()
        self.namespace = {}
        self.port = 0
        # Set by a quit request or SIGTERM, Blender ends once the answer is sent.
        self.quit = False
        self.session_path = ""
        self.socket = None
        self.started = time.monotonic()
        self.token = ""


_state = None


# -----------------------------------------------------------------------------
# Running requests (main thread)

def _memory_mb():
    """Resident memory of Blender now, in MB. The peak where /proc is missing, None on Windows."""
    import os
    import sys

    try:
        with open("/proc/self/statm", "rb") as fh:
            return round(int(fh.read().split()[1]) * os.sysconf("SC_PAGE_SIZE") / 1048576)
    except (OSError, ValueError, IndexError):
        pass
    try:
        import resource
    except ImportError:
        return None
    # Kilobytes on Linux, bytes on macOS.
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return round(peak / (1048576 if sys.platform == "darwin" else 1024))


def _status():
    import os
    import time

    return {
        "blender": bpy.app.version_string,
        "file": bpy.data.filepath,
        "pid": os.getpid(),
        # Growing from step to step: data that is never removed, or a leak.
        "rss_mb": _memory_mb(),
        "up_s": round(time.monotonic() - _state.started),
    }


class _Timeout(BaseException):
    """
    Stops code that runs longer than the timeout of its request. Not an ``Exception``,
    so ``except Exception`` in that code does not catch it.
    """


class _Terminate(BaseException):
    """
    Raised by SIGTERM. Stops the code that runs, then Blender ends like after a quit request.
    """


class _Watchdog:
    """
    Raises `_Timeout` in the thread that creates it once ``seconds`` have passed,
    unless `stop` was called before.

    Python checks for this exception between its own instructions only. A long call into C
    (a render, a bake, ``time.sleep``) can not be interrupted, the exception arrives when that
    call returns and Python runs again.
    """
    __slots__ = (
        "exception",
        "fired",
        "ident",
        "lock",
        "running",
        "set_async_exc",
        "timer",
    )

    def __init__(self, seconds):
        import ctypes
        import threading

        # Prepared here, so `stop` runs as little Python as possible.
        self.exception = ctypes.py_object(_Timeout)
        self.ident = ctypes.c_ulong(threading.get_ident())
        self.set_async_exc = ctypes.pythonapi.PyThreadState_SetAsyncExc
        # Checking `running` and sending the exception are one step under the lock,
        # so the exception is never sent after `stop`.
        self.lock = threading.Lock()
        self.running = True
        self.fired = False
        self.timer = threading.Timer(seconds, self._fire)
        self.timer.daemon = True
        self.timer.start()

    def _fire(self):
        with self.lock:
            if self.running:
                self.fired = True
                self.set_async_exc(self.ident, self.exception)

    def stop(self):
        """
        Call right after the code ended. No exception arrives after this.
        """
        with self.lock:
            self.running = False
            if self.fired:
                # Sent but maybe not raised yet, the code ended in between.
                # Take it back, it must not hit Blender's own code later.
                self.set_async_exc(self.ident, None)
        self.timer.cancel()


def _compile(code):
    """
    Code that is a single expression is compiled to give its value, all other code gives None.
    """
    try:
        return compile(code, CODE_NAME, "eval")
    except SyntaxError:
        pass
    # Outside of the except block: a mistake in the code is reported alone, without the one above.
    return compile(code, CODE_NAME, "exec")


def _exec(code_compiled, namespace, timeout):
    """
    Run the code, stopped by `_Timeout` after ``timeout`` seconds (0 for no limit).
    Returns the value of an expression.
    """
    import threading

    if not 0.0 < timeout < threading.TIMEOUT_MAX:
        return eval(code_compiled, namespace)
    watchdog = _Watchdog(timeout)
    try:
        return eval(code_compiled, namespace)
    finally:
        watchdog.stop()


def _float(number):
    """
    6 significant digits: 0.30000000000000004 is 0.3, the float32 1.0000001 is 1.0, -0.0 is 0.0.
    """
    return float("{:.6g}".format(number)) + 0.0


def _floats(values):
    """
    The parts of a vector of mathutils. It computes in float32: a part below a millionth of the
    largest is noise of that math (cos(90 degrees) is -4.37114e-08), it becomes 0.
    """
    values = [float(value) for value in values]
    noise = max(map(abs, values), default=0.0) * 1e-6
    return [0.0 if abs(value) < noise else _float(value) for value in values]


def _repr(value):
    try:
        return repr(value)
    except Exception:
        return "<{:s}>".format(type(value).__name__)


def _sorted(values):
    try:
        return sorted(values)
    except TypeError:
        return sorted(values, key=_repr)


def _plain(value):
    """
    The value as JSON data the agent can use, with short floats. Data of Blender is its path
    (``bpy.data.objects['Box']``), other objects their ``repr``.
    """
    import json
    import idprop.types
    import mathutils

    arrays = (list, tuple, bpy.types.bpy_prop_array, idprop.types.IDPropertyArray)
    vectors = (mathutils.Vector, mathutils.Euler, mathutils.Quaternion, mathutils.Color)

    def key(name):
        name = plain(name, 1)
        return name if isinstance(name, str) else json.dumps(name)

    def plain(value, depth):
        if value is None or isinstance(value, (bool, int, str)):
            return value
        if isinstance(value, float):
            return _float(value)
        if depth > 32:
            return _repr(value)
        depth += 1
        if isinstance(value, arrays):
            return [plain(item, depth) for item in value]
        if isinstance(value, dict):
            return {key(name): plain(item, depth) for name, item in value.items()}
        if isinstance(value, (set, frozenset)):
            return [plain(item, depth) for item in _sorted(value)]
        if isinstance(value, vectors):
            return _floats(value)
        if isinstance(value, mathutils.Matrix):
            # A column is an axis or the move, its parts are of one size, the rows mix them.
            return [list(row) for row in zip(*(_floats(column) for column in value.col))]
        if isinstance(value, idprop.types.IDPropertyGroup):
            return plain(value.to_dict(), depth)
        if type(value).__module__ == "numpy" and hasattr(value, "tolist"):
            return plain(value.tolist(), depth)
        return _repr(value)

    return plain(value, 0)


def _result(value):
    """
    (the value as plain JSON data, "") or (None, the line that says why it is not sent).
    """
    import json

    try:
        value = _plain(value)
        size = len(json.dumps(value, separators=(",", ":")))
    except Exception as ex:
        # Data removed by the code, or an int of more than 4300 digits.
        return None, "result not sent: {:s}: {!s}\n".format(type(ex).__name__, ex)
    if size > RESULT_SIZE_MAX:
        return None, (
            "result not sent: {:d} characters of JSON, more than {:d}. "
            "Return a summary, or write it to a file\n"
        ).format(size, RESULT_SIZE_MAX)
    return value, ""


def _warnings_to(stderr, log):
    """
    ``showwarning`` for the agent's code. A warning about its own lines goes to it, in short and
    once per step. Every warning also goes to the output of Blender, as without the channel.
    Those of kit.py and qc.py are not the agent's to fix, they only go there.
    """
    import warnings

    seen = set()

    def show(message, category, filename, lineno, file=None, line=None):
        text = warnings.formatwarning(message, category, filename, lineno, line)
        if file is not None:
            file.write(text)
            return
        if filename == CODE_NAME and (lineno, category, str(message)) not in seen:
            seen.add((lineno, category, str(message)))
            stderr.write("line {:d} of your code: {:s}: {!s}\n".format(
                lineno, category.__name__, message,
            ))
        try:
            log.write(text)
        except (OSError, ValueError):
            # The output of Blender is closed, the agent's answer matters more.
            pass

    return show


def _directory_enter(cwd):
    """
    Go to the directory of the client. Returns an error in one line, "" when that worked.
    """
    import os

    if cwd is None:
        return ""
    try:
        os.chdir(cwd)
    except (OSError, TypeError, ValueError) as ex:
        return "Blender can not work in the directory of the client {!r}: {:s}".format(
            cwd, getattr(ex, "strerror", None) or str(ex),
        )
    return ""


def _directory_leave():
    """
    Back to the directory Blender started in, so a request without "cwd" runs there.
    """
    import os

    if _state.home is not None:
        try:
            os.chdir(_state.home)
        except OSError:
            # Removed since, the session paths are absolute and do not need it.
            pass


def _namespace_prepare(namespace):
    namespace.setdefault("__name__", "__ai_first__")
    namespace.setdefault("bpy", bpy)


def _namespace_reset(namespace):
    """
    Forget the variables of the agent. Kept: bpy and the helper kit of client.py, that is
    ``_aif``, its version ``_aif_kit`` and its helpers, also those the agent had assigned to.
    """
    kit = {name: namespace[name] for name in ("_aif", "_aif_kit") if name in namespace}
    namespace.clear()
    _namespace_prepare(namespace)
    helpers = kit.get("_aif")
    if isinstance(helpers, dict):
        namespace.update(
            (name, value) for name, value in helpers.items() if not name.startswith("_")
        )
    namespace.update(kit)


def _trace_without_last_line():
    import traceback

    return traceback.format_exc().rstrip("\n").rpartition("\n")[0]


def _code_run(request):
    code = request.get("code")
    if not isinstance(code, str):
        return {"ok": False, "error": "The request has no code"}
    timeout = request.get("timeout") or 0.0
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)):
        return {"ok": False, "error": "The timeout is not a number"}

    namespace = _state.namespace
    _namespace_prepare(namespace)
    kit = request.get("kit")
    if kit is not None and namespace.get("_aif_kit") != kit:
        return {"ok": False, "error": KIT_MISSING}
    error = _directory_enter(request.get("cwd"))
    if error:
        return {"ok": False, "error": error}
    try:
        return _code_answer(code, namespace, timeout)
    finally:
        _directory_leave()


def _context_override():
    """
    The largest 3D viewport of the file, so operators that need one can run. Headless Blender
    has no window on a screen, but the file still holds windows, screens and areas, and many
    operators (keyframes, view3d, modes) only run with an area of their kind in the context.
    """
    wm = bpy.context.window_manager
    for window in wm.windows:
        screen = window.screen
        areas = [area for area in screen.areas if area.type == 'VIEW_3D']
        if not areas:
            continue
        area = max(areas, key=lambda area: area.width * area.height)
        for region in area.regions:
            if region.type == 'WINDOW':
                return {"window": window, "screen": screen, "area": area, "region": region}
    if wm.windows:
        return {"window": wm.windows[0]}
    return {}


def _code_answer(code, namespace, timeout):
    """
    Run the code, its output and warnings caught. Returns the response.
    """
    import contextlib
    import io
    import sys
    import time
    import traceback
    import warnings

    namespace.pop("result", None)
    stdout = io.StringIO()
    stderr = io.StringIO()
    log = sys.stderr
    error = ""
    time_start = time.perf_counter()
    try:
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            with warnings.catch_warnings():
                # Python hides deprecations outside of __main__, the agent has to learn of them.
                warnings.simplefilter("default")
                warnings.showwarning = _warnings_to(stderr, log)
                with bpy.context.temp_override(**_context_override()):
                    value = _exec(_compile(code), namespace, timeout)
    except _Timeout:
        # The last line would name the class of this module, say what happened instead.
        error = _trace_without_last_line() + (
            "\nTimeoutError: the code ran longer than {:g} s and was stopped\n".format(timeout)
        )
    except _Terminate:
        error = _trace_without_last_line() + "\nBlender was ended (SIGTERM) while the code ran\n"
    except BaseException:
        # Also `SystemExit`, the code of the agent must not end Blender by accident.
        error = traceback.format_exc()
    ms = round((time.perf_counter() - time_start) * 1000.0, 1)

    response = {"ok": not error, "stdout": stdout.getvalue(), "ms": ms}
    if error:
        response["error"] = error
    else:
        result, note = _result(_result_value(namespace, value))
        if note:
            stderr.write(note)
        else:
            response["result"] = result
    if stderr.getvalue():
        response["stderr"] = stderr.getvalue()
    return response


def _result_value(namespace, value):
    """
    The variable ``result``, else the value of code that is one expression.
    """
    if "result" in namespace:
        return namespace.pop("result")
    if isinstance(value, set) and value == {"FINISHED"}:
        # What an operator returns when it did its work: nothing to say.
        return None
    return value


def _request_execute(request):
    kind = request.get("type", "exec")
    if kind == "exec":
        return _code_run(request)
    if kind == "ping":
        return {"ok": True, "result": _status()}
    if kind == "reset":
        _namespace_reset(_state.namespace)
        return {"ok": True, "result": None}
    if kind == "quit":
        _state.quit = True
        return {"ok": True, "result": None}
    return {"ok": False, "error": "Unknown request type {!r}, known: exec ping reset quit".format(
        kind,
    )}


def _job_finish(job, response):
    job["response"] = response
    job["done"].set()


# -----------------------------------------------------------------------------
# Server (other threads, no access to `bpy` data here)

def _connection_handle(state, connection):
    import hmac
    import json
    import threading

    with connection:
        stream = connection.makefile("rwb")
        while True:
            try:
                line = stream.readline(REQUEST_SIZE_MAX + 1)
            except OSError:
                return
            if not line:
                return

            response = None
            request = None
            if len(line) > REQUEST_SIZE_MAX:
                response = {"ok": False, "error": "The request is too large"}
            else:
                try:
                    request = json.loads(line)
                except ValueError:
                    response = {"ok": False, "error": "The request is not valid JSON"}
                if response is None and not isinstance(request, dict):
                    response = {"ok": False, "error": "The request is not an object"}

            if response is None:
                token = request.get("token")
                if not (
                        isinstance(token, str) and
                        hmac.compare_digest(token.encode("utf-8"), state.token.encode("utf-8"))
                ):
                    response = {"ok": False, "error": "Invalid token"}

            close = response is not None
            job = None
            if response is None:
                job = {
                    "request": request,
                    "done": threading.Event(),
                    "response": None,
                    # Set once the answer is written (or the client is gone).
                    "sent": threading.Event(),
                }
                state.jobs.put(job)
                while not job["done"].wait(0.5):
                    if state.closed:
                        break
                response = job["response"]
                if response is None:
                    response = {"ok": False, "error": "The channel was closed"}
                    close = True

            try:
                stream.write(json.dumps(response).encode("utf-8") + b"\n")
                stream.flush()
            except OSError:
                # The client hung up while its request ran. Its answer is dropped.
                return
            finally:
                if job is not None:
                    job["sent"].set()
            if close:
                return


def _server_run(state, sock):
    import threading

    while True:
        try:
            connection, _address = sock.accept()
        except OSError:
            # The socket was closed.
            return
        threading.Thread(
            target=_connection_handle,
            args=(state, connection),
            name="ai_first_connection",
            daemon=True,
        ).start()


def _directory_private(directory):
    """
    Close the session directory to others. Who can write there can put a session file of their
    own in, a client would send its code and the token to them. Not a shared directory like /tmp
    (sticky), not the home directory, not one of another user.
    """
    import os
    import stat

    if os.name == "nt":
        return
    info = os.stat(directory)
    if not info.st_mode & 0o077 or info.st_mode & stat.S_ISVTX or info.st_uid != os.getuid():
        return
    if os.path.realpath(directory) == os.path.realpath(os.path.expanduser("~")):
        return
    try:
        os.chmod(directory, 0o700)
    except OSError:
        # A read-only file system, say. The session file is only readable by its user anyway.
        pass


def _server_start(state):
    import json
    import os
    import secrets
    import socket
    import threading
    import time

    # Absolute: code of the agent changes the working directory.
    directory = os.path.abspath(os.environ.get("BLENDER_AI_FIRST_DIR") or os.path.join(
        os.path.expanduser("~"), ".blender-ai-first",
    ))
    os.makedirs(directory, mode=0o700, exist_ok=True)
    _directory_private(directory)
    try:
        state.home = os.getcwd()
    except OSError:
        # Started in a directory that was removed since.
        state.home = None

    try:
        port = int(os.environ.get("BLENDER_AI_FIRST_PORT", PORT_DEFAULT))
    except ValueError:
        port = PORT_DEFAULT

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        # Only the loopback interface, never reachable from other machines.
        try:
            sock.bind(("127.0.0.1", port))
        except OSError:
            # In use, for example by another Blender. Use any free port.
            sock.bind(("127.0.0.1", 0))
        sock.listen(8)

        pid = os.getpid()
        state.port = sock.getsockname()[1]
        state.token = secrets.token_urlsafe(32)
        state.session_path = os.path.join(directory, "session-{:d}.json".format(pid))

        session = {
            "pid": pid,
            "port": state.port,
            "token": state.token,
            "started": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "blender": bpy.app.version_string,
        }
        # Only readable by the current user, it contains the token.
        path_temp = state.session_path + ".tmp"
        if os.path.exists(path_temp):
            os.remove(path_temp)
        fd = os.open(path_temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(session, fh)
        os.replace(path_temp, state.session_path)
    except BaseException:
        sock.close()
        raise

    state.socket = sock
    threading.Thread(
        target=_server_run, args=(state, sock), name="ai_first_server", daemon=True,
    ).start()


def _server_stop(state):
    import os
    import queue

    state.closed = True
    if state.socket is not None:
        try:
            state.socket.close()
        except OSError:
            pass
        state.socket = None
    if state.session_path:
        try:
            os.remove(state.session_path)
        except OSError:
            pass
        state.session_path = ""
    # Requests that are waiting would never be answered.
    response = {"ok": False, "error": "The channel was closed"}
    while True:
        try:
            job = state.jobs.get_nowait()
        except queue.Empty:
            break
        _job_finish(job, response)


def _atexit():
    if _state is not None:
        _server_stop(_state)


# -----------------------------------------------------------------------------
# Main loop

def _signals(state):
    import signal

    def _terminate(_signum, _frame):
        # `kill` ends the channel like a quit request, the session file goes away. Code that
        # runs is stopped first, else Blender would go on with the next request.
        if not state.quit:
            state.quit = True
            raise _Terminate

    signal.signal(signal.SIGTERM, _terminate)
    if hasattr(signal, "SIGPIPE"):
        # Python ignores it, Blender does not let Python do so: an answer to a client that hung
        # up would end Blender instead of failing to send.
        signal.signal(signal.SIGPIPE, signal.SIG_IGN)


def serve():
    """
    Run the channel on the main thread until a quit request, SIGTERM or Ctrl-C.
    """
    import atexit
    import queue

    global _state

    state = _State()
    _signals(state)
    _server_start(state)
    _state = state
    atexit.register(_atexit)
    print("AI-first: channel on 127.0.0.1:{:d}, session file {:s}".format(
        state.port, state.session_path,
    ), flush=True)
    _noui()
    job = None
    try:
        while not state.quit:
            try:
                job = state.jobs.get(timeout=0.5)
            except queue.Empty:
                continue
            try:
                response = _request_execute(job["request"])
            except BaseException as ex:
                response = {"ok": False, "error": "Internal error: {!r}".format(ex)}
            _job_finish(job, response)
    except (KeyboardInterrupt, _Terminate):
        pass
    finally:
        answered = state.quit
        # Blender ends now, SIGTERM must not stop that half way.
        state.quit = True
        if answered and job is not None:
            # Let the connection thread send the answer to the quit request, or to the code
            # that SIGTERM stopped.
            job["sent"].wait(1.0)
        atexit.unregister(_atexit)
        _server_stop(state)
        _state = None


def _noui():
    """
    Remove Blender's user interface, nobody sees it here (noui.py, next to this file).
    """
    import os
    import sys

    try:
        directory = os.path.dirname(os.path.abspath(__file__))
        if directory not in sys.path:
            sys.path.append(directory)
        import noui
        noui.strip()
    except Exception as ex:
        # The channel works with the interface too.
        print("AI-first: the user interface stays:", ex, flush=True)


if __name__ == "__main__":
    if not bpy.app.background:
        import sys
        print("server.py runs headless only: blender -b --factory-startup --python server.py")
        sys.exit(1)
    serve()
