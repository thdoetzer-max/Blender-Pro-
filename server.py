# SPDX-License-Identifier: GPL-2.0-or-later

"""
The channel of a headless Blender that only an AI agent operates. No window, no people.

Start::

   blender -b --factory-startup --python server.py
   python3 server.py                  # with the bpy module from PyPI

or let the agent do it: ``python3 client.py start``.

A TCP server on the loopback interface runs Python code on the main thread of Blender.
Every request needs the token from the session file, which only the current user can read.

Request, one JSON object per line::

   {"token": "...", "type": "exec", "code": "...", "timeout": 600}

Response, one JSON object per line::

   {"ok": true, "stdout": "...", "result": ..., "ms": 12.3}

The code runs in a namespace that is kept between requests. The value of the variable
``result`` is sent back. Code that runs longer than ``"timeout"`` seconds is stopped with an
error, so a runaway loop does not cost the scene (no limit when it is missing or 0).
``"type": "ping"`` returns the state, ``"type": "quit"`` ends Blender after the answer.

Environment variables:

- ``BLENDER_AI_FIRST_DIR``: directory for the session files (``~/.blender-ai-first``).
- ``BLENDER_AI_FIRST_PORT``: port of the channel (9977, any free port if it is in use).
"""

import bpy

PORT_DEFAULT = 9977
REQUEST_SIZE_MAX = 16 * 1024 * 1024


class _State:
    __slots__ = (
        "closed",
        "jobs",
        "namespace",
        "port",
        "quit",
        "session_path",
        "socket",
        "token",
    )

    def __init__(self):
        import queue

        # Set when the channel is closed, requests are not accepted anymore.
        self.closed = False
        self.jobs = queue.Queue()
        self.namespace = {}
        self.port = 0
        # Set by a quit request, Blender ends once the answer is sent.
        self.quit = False
        self.session_path = ""
        self.socket = None
        self.token = ""


_state = None


# -----------------------------------------------------------------------------
# Running requests (main thread)

def _status():
    import os

    return {
        "blender": bpy.app.version_string,
        "file": bpy.data.filepath,
        "pid": os.getpid(),
    }


class _Timeout(BaseException):
    """
    Stops code that runs longer than the timeout of its request. Not an ``Exception``,
    so ``except Exception`` in that code does not catch it.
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


def _exec(code_compiled, namespace, timeout):
    """
    Run the code, stopped by `_Timeout` after ``timeout`` seconds (0 for no limit).
    """
    import threading

    if not 0.0 < timeout < threading.TIMEOUT_MAX:
        exec(code_compiled, namespace)
        return
    watchdog = _Watchdog(timeout)
    try:
        exec(code_compiled, namespace)
    finally:
        watchdog.stop()


def _request_execute(request):
    import contextlib
    import io
    import json
    import time
    import traceback

    kind = request.get("type", "exec")
    if kind == "ping":
        return {"ok": True, "result": _status()}
    if kind == "quit":
        _state.quit = True
        return {"ok": True, "result": None}
    if kind != "exec":
        return {"ok": False, "error": "Unknown request type {!r}".format(kind)}

    code = request.get("code")
    if not isinstance(code, str):
        return {"ok": False, "error": "The request has no code"}
    timeout = request.get("timeout") or 0.0
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)):
        return {"ok": False, "error": "The timeout is not a number"}

    namespace = _state.namespace
    namespace.setdefault("__name__", "__ai_first__")
    namespace.setdefault("bpy", bpy)
    namespace.pop("result", None)

    stdout = io.StringIO()
    error = ""
    time_start = time.perf_counter()
    try:
        code_compiled = compile(code, "<ai-first>", 'exec')
        with contextlib.redirect_stdout(stdout):
            _exec(code_compiled, namespace, timeout)
    except _Timeout:
        # The last line would name the class of this module, say what happened instead.
        error = traceback.format_exc().rstrip("\n").rpartition("\n")[0] + (
            "\nTimeoutError: the code ran longer than {:g} s and was stopped\n".format(timeout)
        )
    except BaseException:
        # Also `SystemExit`, the code of the agent must not end Blender by accident.
        error = traceback.format_exc()
    ms = round((time.perf_counter() - time_start) * 1000.0, 1)

    response = {"ok": not error, "stdout": stdout.getvalue(), "ms": ms}
    if error:
        response["error"] = error
    else:
        result = namespace.pop("result", None)
        try:
            response["result"] = json.loads(json.dumps(result, default=repr))
        except Exception:
            response["result"] = repr(result)
    return response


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
            if response is None:
                job = {"request": request, "done": threading.Event(), "response": None}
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
                return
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


def _server_start(state):
    import json
    import os
    import secrets
    import socket
    import threading
    import time

    directory = os.environ.get("BLENDER_AI_FIRST_DIR") or os.path.join(
        os.path.expanduser("~"), ".blender-ai-first",
    )
    os.makedirs(directory, mode=0o700, exist_ok=True)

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

def serve():
    """
    Run the channel on the main thread until a quit request, SIGTERM or Ctrl-C.
    """
    import atexit
    import queue
    import signal
    import time

    global _state

    def _terminate(_signum, _frame):
        raise KeyboardInterrupt

    # `kill` ends the channel like a quit request, the session file goes away.
    signal.signal(signal.SIGTERM, _terminate)

    state = _State()
    _server_start(state)
    _state = state
    atexit.register(_atexit)
    print("AI-first: channel on 127.0.0.1:{:d}, session file {:s}".format(
        state.port, state.session_path,
    ), flush=True)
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
    except KeyboardInterrupt:
        pass
    finally:
        # Let the connection thread send the answer to the quit request.
        time.sleep(0.2)
        atexit.unregister(_atexit)
        _server_stop(state)
        _state = None


if __name__ == "__main__":
    if not bpy.app.background:
        import sys
        print("server.py runs headless only: blender -b --factory-startup --python server.py")
        sys.exit(1)
    serve()
