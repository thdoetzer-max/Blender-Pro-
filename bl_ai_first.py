# SPDX-FileCopyrightText: 2026 Blender Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later

"""
AI-first mode.

Blender is operated by an AI agent, people watch. This module:

- Opens a command channel for the agent: a TCP server on the loopback interface that runs
  Python code on the main thread. Every request needs the token from the session file,
  which only the current user can read.
- Shows what the agent did: the last actions are drawn into every 3D viewport, every action
  is written to a log file, to the text data-block "AI First Log" and to the undo history.
- Locks the input devices of people (``bpy.app.ai_first_input_lock``), after the channel
  is running. The lock itself is part of the window-manager, see ``WM_ai_first.hh``.

A person takes control with Ctrl-Alt-Shift-U, by asking to quit or to close a window,
or by starting Blender with ``--human-input``. Scripts can not unlock the input.

The same file works outside the patched build too:

- In a stock Blender (4.4 or newer) with a window: ``blender --python bl_ai_first.py``.
  The channel and the log work, there is no input lock (``"locked": null``).
- Headless, for servers and CI: ``blender -b --python bl_ai_first.py`` or, with the ``bpy``
  module from PyPI, ``python3 bl_ai_first.py``. The channel then runs on the main thread
  until a ``{"type": "quit"}`` request arrives.

Request, one JSON object per line::

   {"token": "...", "type": "exec", "label": "Add the floor", "code": "...", "timeout": 600}

Response, one JSON object per line::

   {"ok": true, "stdout": "...", "result": ..., "ms": 12.3}

The code runs in a namespace that is kept between requests, with a 3D viewport as context.
The value of the variable ``result`` is sent back. Code that runs longer than ``"timeout"``
seconds is stopped with an error, so a runaway loop does not cost the scene (no limit when
it is missing or 0). ``"type": "ping"`` returns the state, ``"type": "quit"`` ends Blender
after the answer.

Environment variables:

- ``BLENDER_AI_FIRST_DIR``: directory for the session and log files (``~/.blender-ai-first``).
- ``BLENDER_AI_FIRST_PORT``: port of the channel (9977, any free port if it is in use).
"""

__all__ = (
    "register",
    "unregister",
)

import bpy

PORT_DEFAULT = 9977
REQUEST_SIZE_MAX = 16 * 1024 * 1024
LOG_LINES_SHOWN = 10
LOG_LINES_TEXT = 2000
LOG_TEXT_NAME = "AI First Log"


class _State:
    __slots__ = (
        "closed",
        "quit",
        "draw_handle",
        "jobs",
        "lines",
        "log_path",
        "namespace",
        "pending",
        "port",
        "running",
        "session_path",
        "socket",
        "token",
    )

    def __init__(self):
        import queue

        # Set when the channel is closed, requests are not accepted anymore.
        self.closed = False
        # Set by a quit request, Blender ends once the answer is sent.
        self.quit = False
        self.draw_handle = None
        self.jobs = queue.Queue()
        # Lines that are shown in the viewport.
        self.lines = []
        self.log_path = ""
        self.namespace = {}
        # The job that runs on the next call of the timer.
        self.pending = None
        self.port = 0
        # Label of the job that is running, shown in the viewport.
        self.running = ""
        self.session_path = ""
        self.socket = None
        self.token = ""


_state = None


# -----------------------------------------------------------------------------
# Log

def _log(label, *, ok=True, **data):
    import json
    import time

    state = _state
    line = "{:s}  {:s}  {:s}".format(time.strftime("%H:%M:%S"), "ok" if ok else "FAILED", label)
    state.lines.append(line)
    del state.lines[:-LOG_LINES_TEXT]

    record = {"time": time.strftime("%Y-%m-%dT%H:%M:%S"), "label": label, "ok": ok}
    record.update(data)
    try:
        with open(state.log_path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, default=repr) + "\n")
    except OSError as ex:
        print("AI-first: can not write the log file:", ex)

    # Keep a copy in the blend-file, so it is saved with the result.
    try:
        text = bpy.data.texts.get(LOG_TEXT_NAME)
        if text is None:
            text = bpy.data.texts.new(LOG_TEXT_NAME)
        text.from_string("\n".join(state.lines) + "\n")
    except Exception as ex:
        print("AI-first: can not write the log text:", ex)


def _tag_redraw():
    wm = bpy.context.window_manager
    if wm is None:
        return
    for window in wm.windows:
        for area in window.screen.areas:
            if area.type == 'VIEW_3D':
                area.tag_redraw()


def _draw_overlay():
    # Never raise from a draw callback, it would be printed on every redraw.
    try:
        _draw_overlay_impl()
    except Exception:
        pass


def _draw_overlay_impl():
    import blf
    import gpu
    from gpu_extras.batch import batch_for_shader

    state = _state
    if state is None:
        return
    locked = _locked()
    if not (locked or state.lines or state.running):
        return

    context = bpy.context
    region = context.region
    area = context.area
    ui_scale = context.preferences.system.ui_scale

    if locked:
        header = "AI-FIRST: input locked. Ctrl-Alt-Shift-U to take control."
        header_color = (1.0, 0.65, 0.2, 1.0)
    elif locked is None:
        header = "AI-FIRST: an agent works here (this Blender has no input lock)."
        header_color = (1.0, 0.65, 0.2, 1.0)
    else:
        header = "AI-FIRST: you have control. Ctrl-Alt-Shift-U to give it back."
        header_color = (0.5, 0.9, 0.5, 1.0)

    lines = [(header, header_color)]
    for line in state.lines[-LOG_LINES_SHOWN:]:
        if len(line) > 100:
            line = line[:99] + "…"
        lines.append((line, (1.0, 1.0, 1.0, 1.0)))
    if state.running:
        lines.append(("working: " + state.running[:90], (1.0, 1.0, 0.4, 1.0)))

    font_id = 0
    blf.size(font_id, 12.0 * ui_scale)
    line_height = round(18.0 * ui_scale)
    pad = round(8.0 * ui_scale)
    width = max(blf.dimensions(font_id, line)[0] for line, _color in lines)

    # Regions that overlap the viewport on the left side.
    x = pad * 2
    if area is not None:
        for region_other in area.regions:
            if region_other.type == 'TOOLS' and region_other.alignment == 'LEFT':
                x += region_other.width
    y = pad * 2
    x_max = min(x + width + pad * 2, region.width - pad)
    y_max = y + line_height * len(lines) + pad * 2

    shader = gpu.shader.from_builtin('UNIFORM_COLOR')
    batch = batch_for_shader(
        shader, 'TRI_FAN', {"pos": ((x, y), (x_max, y), (x_max, y_max), (x, y_max))},
    )
    gpu.state.blend_set('ALPHA')
    shader.uniform_float("color", (0.0, 0.0, 0.0, 0.65))
    batch.draw(shader)
    gpu.state.blend_set('NONE')

    text_y = y_max - pad - round(13.0 * ui_scale)
    for line, color in lines:
        blf.color(font_id, *color)
        blf.position(font_id, x + pad, text_y, 0.0)
        blf.draw(font_id, line)
        text_y -= line_height


# -----------------------------------------------------------------------------
# Running Requests (main thread)

def _context_override():
    """
    The largest 3D viewport, so operators that need one can run.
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


def _locked():
    """
    True or False in the patched build, None in a Blender without the input lock.
    """
    return getattr(bpy.app, "ai_first_input_lock", None)


def _status():
    import os

    return {
        "locked": _locked(),
        "human_control": getattr(bpy.app, "ai_first_human_control", False),
        "headless": bool(bpy.app.background),
        "blender": bpy.app.version_string,
        "file": bpy.data.filepath,
        "pid": os.getpid(),
    }


def _request_label(request):
    label = request.get("label")
    if isinstance(label, str) and label.strip():
        return " ".join(label.split())[:200]
    code = request.get("code")
    if isinstance(code, str):
        for line in code.splitlines():
            if line.strip():
                return line.strip()[:200]
    return "(no label)"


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
        _log("Quit Blender")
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
    label = _request_label(request)

    state = _state
    namespace = state.namespace
    namespace.setdefault("__name__", "__ai_first__")
    namespace.setdefault("bpy", bpy)
    namespace.pop("result", None)

    stdout = io.StringIO()
    error = ""
    time_start = time.perf_counter()
    try:
        code_compiled = compile(code, "<ai-first>", 'exec')
        with contextlib.redirect_stdout(stdout):
            with bpy.context.temp_override(**_context_override()):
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

    # Every action is one undo step, so a person who takes control can step back
    # and sees the actions in the undo history.
    if request.get("undo", True):
        try:
            with bpy.context.temp_override(**_context_override()):
                bpy.ops.ed.undo_push(message="AI: " + label[:50])
        except Exception:
            pass

    response = {"ok": not error, "stdout": stdout.getvalue(), "ms": ms}
    if error:
        response["error"] = error
        _log(label, ok=False, ms=ms, code=code, error=error)
    else:
        result = namespace.pop("result", None)
        try:
            response["result"] = json.loads(json.dumps(result, default=repr))
        except Exception:
            response["result"] = repr(result)
        _log(label, ms=ms, code=code)
    return response


def _job_finish(job, response):
    job["response"] = response
    job["done"].set()


def _timer():
    """
    Runs the requests, one per call so the window is redrawn in between.
    """
    import queue

    state = _state
    if state is None:
        return None

    job = state.pending
    if job is not None:
        state.pending = None
        try:
            response = _request_execute(job["request"])
        except BaseException as ex:
            response = {"ok": False, "error": "Internal error: {!r}".format(ex)}
        state.running = ""
        _job_finish(job, response)
        _tag_redraw()
        return 0.0

    if state.quit:
        # The answer to the quit request went out on the last call.
        bpy.ops.wm.quit_blender()
        return None

    try:
        job = state.jobs.get_nowait()
    except queue.Empty:
        return 0.05

    note = job.get("note")
    if note is not None:
        _log(note, ok=False)
        _tag_redraw()
        return 0.0

    request = job["request"]
    if request.get("type", "exec") == "exec":
        # Show what is about to run, the window is redrawn before the next call.
        state.pending = job
        state.running = _request_label(request)
        _tag_redraw()
        return 0.0

    try:
        response = _request_execute(request)
    except BaseException as ex:
        response = {"ok": False, "error": "Internal error: {!r}".format(ex)}
    _job_finish(job, response)
    if state.quit:
        # Give the connection thread a moment to send the answer.
        return 0.2
    return 0.0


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
                    state.jobs.put({"note": "Request with an invalid token rejected"})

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
        state.log_path = os.path.join(
            directory, "log-{:s}-{:d}.jsonl".format(time.strftime("%Y%m%d-%H%M%S"), pid),
        )
        state.session_path = os.path.join(directory, "session-{:d}.json".format(pid))

        session = {
            "pid": pid,
            "port": state.port,
            "token": state.token,
            "log": state.log_path,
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


def _atexit():
    if _state is not None:
        _server_stop(_state)


# -----------------------------------------------------------------------------
# Registration

def register():
    global _state

    if bpy.app.background:
        # No window, so there is no input from people and nothing to watch.
        return

    state = _State()
    try:
        _server_start(state)
    except Exception as ex:
        # Without the channel nobody could operate Blender, so the input is not locked.
        print("AI-first: the channel could not be started, the input is not locked:", ex)
        return

    import atexit

    _state = state
    state.draw_handle = bpy.types.SpaceView3D.draw_handler_add(
        _draw_overlay, (), 'WINDOW', 'POST_PIXEL',
    )
    bpy.app.timers.register(_timer, persistent=True)
    atexit.register(_atexit)

    print("AI-first: channel on 127.0.0.1:{:d}, session file {:s}".format(
        state.port, state.session_path,
    ))

    if _locked() is None:
        print("AI-first: this Blender has no input lock, people can still use it")
        return
    if bpy.app.ai_first_human_control:
        print("AI-first: a person has control, the input is not locked")
        return
    try:
        bpy.app.ai_first_input_lock = True
        print("AI-first: input locked, Ctrl-Alt-Shift-U to take control")
    except Exception as ex:
        print("AI-first: the input could not be locked:", ex)


def unregister():
    global _state

    state = _state
    if state is None:
        return
    _state = None
    state.closed = True

    import atexit

    atexit.unregister(_atexit)
    if bpy.app.timers.is_registered(_timer):
        bpy.app.timers.unregister(_timer)
    if state.draw_handle is not None:
        bpy.types.SpaceView3D.draw_handler_remove(state.draw_handle, 'WINDOW')
        state.draw_handle = None
    _server_stop(state)

    # Requests that are waiting would never be answered.
    import queue

    response = {"ok": False, "error": "The channel was closed"}
    if state.pending is not None:
        _job_finish(state.pending, response)
        state.pending = None
    while True:
        try:
            job = state.jobs.get_nowait()
        except queue.Empty:
            break
        if "done" in job:
            _job_finish(job, response)


# -----------------------------------------------------------------------------
# Headless (background mode, or the `bpy` module)

def serve():
    """
    Run the channel on the main thread of a Blender without a window, until a quit request.
    """
    import atexit
    import queue

    import signal

    global _state

    def _terminate(_signum, _frame):
        raise KeyboardInterrupt

    # `kill` ends the channel like a quit request, the session file goes away.
    signal.signal(signal.SIGTERM, _terminate)

    state = _State()
    _server_start(state)
    _state = state
    atexit.register(_atexit)
    print("AI-first: headless channel on 127.0.0.1:{:d}, session file {:s}".format(
        state.port, state.session_path,
    ), flush=True)
    try:
        while not state.quit:
            try:
                job = state.jobs.get(timeout=0.5)
            except queue.Empty:
                continue
            note = job.get("note")
            if note is not None:
                _log(note, ok=False)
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
        import time
        time.sleep(0.2)
        unregister()


def _main():
    import sys

    if bpy.app.background:
        serve()
        return
    # With a window: the patched build has already started the channel as a startup module.
    module = sys.modules.get("bl_ai_first")
    if module is not None and getattr(module, "_state", None) is not None:
        print("AI-first: the channel runs already")
        return
    register()


if __name__ == "__main__":
    _main()
