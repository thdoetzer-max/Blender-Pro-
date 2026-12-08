# SPDX-License-Identifier: GPL-2.0-or-later

"""
The channel of a headless Blender that only an AI agent operates. No window, no people.

Start::

   blender -b --factory-startup --python server.py
   python3 server.py                  # with the bpy module from PyPI

or let the agent do it: ``python3 client.py start``.

A server runs Python code on the main thread of Blender: on Linux and macOS on a Unix socket in
the session directory (channel-PID.sock, only the current user can open it), on Windows, or with
BLENDER_AI_FIRST_PORT set to a number, on TCP on the loopback interface (0: any free port).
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

Code that fails answers ``{"ok": false, "error": "<its trace>"}``. When its fix is known (a name of
Blender 4.x that 5.x lacks, an operator whose poll failed), or names come close to a wrong key,
attribute or operator, at most two short lines at the end of the trace say so (``hint: ...``,
``close: ...``).

Code that runs longer than ``"timeout"`` seconds is stopped with an error, so a runaway loop does
not cost the scene (no limit when it is missing or 0). With ``"kit": VERSION`` the code runs only
when the helper kit of client.py is loaded in that version, else the error is ``KIT_MISSING``.

``"step": true`` makes the code a step of the agent (``client.py run``): Blender's own undo
history keeps the scene after it, so ``_aif["_undo"](N)`` (``client.py undo N``) can go back.
``"changes"`` of the answer says in one line what it added, removed and moved, unless
``"quiet"``. With ``"atomic"`` a step that fails or is stopped leaves the scene as it was before
it, ``"rollback"`` of the answer says so.

A client that hangs up before its answer (killed by the time limit of the agent's tool, say) has its
code stopped like a timeout, or not run at all while it still waits: nobody reads that answer, and
the next request must not wait behind it. The next answer has a ``"note"`` that says so.
Blender may swallow that stop in a long call into C, as a render. So helpers of the kit that make
many such calls (a render of many frames) ask ``_cancelled()`` between them: before each step the
server puts its own in the namespace of the kit, ``_aif["_cancelled"]``.

``"type": "ping"`` returns the state, ``"type": "reset"`` forgets the variables of the agent
(bpy and the helper kit stay), ``"type": "quit"`` ends Blender after the answer. SIGTERM ends it
like a quit request, also while code runs.

Environment variables:

- ``BLENDER_AI_FIRST_DIR``: directory for the session files (``~/.blender-ai-first``).
- ``BLENDER_AI_FIRST_PORT``: port of the channel (9977, any free port if it is in use).
- ``BLENDER_AI_FIRST_TIMER=thread``: for tests, behave like Blender 4.x on Windows: the channel's
  threads sleep while a step runs and the thread of `_Timer` stops it, not SIGALRM.
"""

import atexit as _atexit


def _exit_last():
    """
    Runs last when Python ends, after the bpy module closed Blender: registered before
    ``import bpy``. Blender 4.2 to 4.5 as the bpy module hang after that, a C++ destructor waits
    forever once a Python function was in one of its handlers (load_post, ...). Ends at once.
    """
    if _exit_code is not None:
        import os
        import sys

        for stream in (sys.stdout, sys.stderr):
            try:
                stream.flush()
            except Exception:
                pass
        os._exit(_exit_code)


# The exit code `_exit_last` ends with; None: the usual way (Blender 5, Blender the program).
_exit_code = None
_atexit.register(_exit_last)

import bpy  # noqa: E402

PORT_DEFAULT = 9977
REQUEST_SIZE_MAX = 16 * 1024 * 1024
# Bytes from which glibc maps memory of its own for a block, given back when it is freed
# (`_memory_return`).
MMAP_FROM = 4 * 1024 * 1024
# Characters of JSON. A longer result would flood the context of the agent, it is left out.
RESULT_SIZE_MAX = 100000
# The file name of the agent's code in tracebacks and warnings, client.py looks for it.
CODE_NAME = "<ai-first>"
# The answer to code that needs the helper kit when it is not loaded, client.py loads it then.
KIT_MISSING = "aif-kit-missing"
# Undo steps Blender keeps, two per step of the agent (before and after it): about 50 steps that
# `undo` can go back, queries included. Blender shares the data a step did not change with the
# steps before: an undo step that changed nothing costs about 0.1 MB in a scene of 2000 objects.
UNDO_STEPS = 100
# Lines on how far a long step is, seconds: the first after PROGRESS_FIRST, then at most one
# every PROGRESS_EVERY; without news one every PROGRESS_QUIET. Each costs the agent a line.
PROGRESS_FIRST = 5.0
PROGRESS_EVERY = 10.0
PROGRESS_QUIET = 30.0
# The name of an undo step that keeps the scene after a step of the agent, then its number.
# `undo` counts only these, Blender's own and the other ones of server.py are passed over.
UNDO_STEP = "aif step "
# Names in the line on what a step changed, more are counted.
CHANGES_NAMES_MAX = 4
# Connection threads started with the channel, more start when all are busy (`_server_run`).
CONNECTION_THREADS = 4
# Connections open at once. One more is answered "Too many connections" and closed: a program
# that opens them without end does not take Blender's memory and threads.
CONNECTION_MAX = 32
# Connections past CONNECTION_MAX that wait for their refusal (`_refuse`); more are closed at once.
REFUSE_QUEUE = 64
# Seconds a refused connection may take to send its request before it is closed.
REFUSE_WAIT = 2.0
# Seconds before the answer to a wrong token: guessing it costs time (a token has 256 bits).
WRONG_TOKEN_DELAY = 0.25
# Wrong tokens within a minute that Blender's output tells of, once a minute.
WRONG_TOKEN_TOLD = 10
# Shares of the memory Blender may use, in percent: a step that takes it past one says so.
MEMORY_TOLD = (50, 75, 90)
# Seconds between two looks at the job that runs, before Blender 5.0 (`_tick`).
TICK = 0.25


class _State:
    __slots__ = (
        "clean",
        "closed",
        "home",
        "jobs",
        "memory_told",
        "lock",
        "namespace",
        "note",
        "port",
        "pushes",
        "quit",
        "running",
        "session_path",
        "socket",
        "socket_path",
        "started",
        "token",
        "wrong",
    )

    def __init__(self):
        import queue
        import threading
        import time

        # The undo step after the last step of the agent while nothing else ran since: the scene
        # is still that one, `undo` starts from it. None once code ran that is no step.
        self.clean = None
        # Set when the channel is closed, requests are not accepted anymore.
        self.closed = False
        # The directory Blender started in. Requests without "cwd" run there.
        self.home = None
        self.jobs = queue.Queue()
        # The share of the memory Blender may use (MEMORY_TOLD) that the agent was told of last.
        self.memory_told = 0
        # For "left" and "watchdog" of a job, which a connection and the main thread both use.
        self.lock = threading.Lock()
        self.namespace = {}
        # One line for the next answer: the step before was stopped, its client had left.
        self.note = ""
        self.port = 0
        # Undo steps pushed so far, each is named after its number.
        self.pushes = 0
        # Set by a quit request or SIGTERM, Blender ends once the answer is sent.
        self.quit = False
        # The job that runs on the main thread now, None in between.
        self.running = None
        self.session_path = ""
        self.socket = None
        # The file of the Unix socket, "" for TCP.
        self.socket_path = ""
        self.started = time.monotonic()
        self.token = ""
        # When requests with a wrong token came, by time.monotonic(), of the last minute; and
        # when Blender's output last told of them. Never yet: not 0.0, time.monotonic() counts
        # from the start of the machine, less than a minute on a fresh CI runner.
        self.wrong = [[], float("-inf")]


_state = None


# -----------------------------------------------------------------------------
# Running requests (main thread)

def _memory_mb():
    """Resident memory of Blender now, in MB; the peak on macOS. None if it can not be read."""
    import os
    import sys

    try:
        with open("/proc/self/statm", "rb") as fh:
            return round(int(fh.read().split()[1]) * os.sysconf("SC_PAGE_SIZE") / 1048576)
    except (OSError, ValueError, IndexError):
        pass
    if os.name == "nt":
        return _memory_mb_windows()
    try:
        import resource
    except ImportError:
        return None
    # Kilobytes on Linux, bytes on macOS.
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return round(peak / (1048576 if sys.platform == "darwin" else 1024))


def _memory_mb_windows():
    """The working set of this process: GetProcessMemoryInfo of psapi."""
    import ctypes
    from ctypes import wintypes

    class Counters(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD)] + [
            (name, ctypes.c_size_t) for name in (
                "PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage",
                "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage", "QuotaNonPagedPoolUsage",
                "PagefileUsage", "PeakPagefileUsage")]

    try:
        psapi, kernel32 = ctypes.WinDLL("psapi"), ctypes.WinDLL("kernel32")
        kernel32.GetCurrentProcess.restype = wintypes.HANDLE
        psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters),
                                               wintypes.DWORD]
        counters = Counters()
        counters.cb = ctypes.sizeof(Counters)
        if not psapi.GetProcessMemoryInfo(kernel32.GetCurrentProcess(), ctypes.byref(counters),
                                          counters.cb):
            return None
    except (OSError, AttributeError):
        return None
    return round(counters.WorkingSetSize / 1048576)


def _memory_limit_mb():
    """
    The memory Blender may use, in MB: BLENDER_AI_FIRST_MEMORY_MB, else the least of the
    machine's memory and the limit of its container (cgroup). None when it is not known.
    """
    import os

    given = os.environ.get("BLENDER_AI_FIRST_MEMORY_MB", "").strip()
    if given:
        try:
            return max(1, round(float(given)))
        except ValueError:
            pass
    limits = []
    try:
        limits.append(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1048576)
    except (ValueError, OSError, AttributeError):
        pass
    for path in ("/sys/fs/cgroup/memory.max", "/sys/fs/cgroup/memory/memory.limit_in_bytes"):
        try:
            with open(path, encoding="utf-8") as fh:
                value = fh.read().strip()
        except OSError:
            continue
        # "max", or a number that stands for none.
        if value.isdigit() and int(value) < 1 << 50:
            limits.append(int(value) / 1048576)
    if os.name == "nt":
        import ctypes

        class Status(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong)] + [
                (name, ctypes.c_ulonglong) for name in (
                    "ullAvailPhys", "ullTotalPageFile", "ullAvailPageFile", "ullTotalVirtual",
                    "ullAvailVirtual", "ullAvailExtendedVirtual")]

        status = Status()
        status.dwLength = ctypes.sizeof(Status)
        try:
            if ctypes.WinDLL("kernel32").GlobalMemoryStatusEx(ctypes.byref(status)):
                limits.append(status.ullTotalPhys / 1048576)
        except (OSError, AttributeError):
            pass
    return round(min(limits)) if limits else None


def _memory_note():
    """
    One line when Blender has come past a share of the memory it may use (MEMORY_TOLD) that the
    agent was not told of yet, else None. Below the first share again, it is told anew.
    """
    used, limit = _memory_mb(), _memory_limit_mb()
    if not used or not limit:
        return None
    share = 100.0 * used / limit
    passed = [told for told in MEMORY_TOLD if share >= told]
    if not passed:
        if share < MEMORY_TOLD[0] - 10:
            _state.memory_told = 0
        return None
    if passed[-1] <= _state.memory_told:
        return None
    _state.memory_told = passed[-1]
    return ("memory: Blender uses {:.1f} GB, {:.0f}% of the {:.1f} GB it may use: gc frees "
            "data nothing uses; or save, stop and start a fresh Blender".format(
                used / 1024, share, limit / 1024))


# What start --sandbox stops in the agent's code (audit events, PEP 578): other programs, the
# network (names too), signals; and every event of ctypes, which could undo all of it. The
# names of _posixsubprocess and _signal have no event of their own: _sandbox gives them one.
SANDBOX_EVENTS = frozenset((
    "subprocess.Popen", "os.system", "os.exec", "os.posix_spawn", "os.spawn", "os.fork",
    "os.forkpty", "os.startfile", "os.kill", "os.killpg", "socket.connect", "socket.bind",
    "socket.sendto", "socket.sendmsg", "socket.getaddrinfo", "socket.gethostbyname",
    "socket.gethostbyaddr", "socket.getnameinfo", "urllib.Request", "_winapi.CreateProcess",
    "_posixsubprocess.fork_exec", "signal.pthread_kill", "signal.signal", "signal.alarm",
    "signal.setitimer", "signal.siginterrupt", "signal.raise_signal",
))


def _sandbox_on():
    """True when Blender was started with start --sandbox (BLENDER_AI_FIRST_SANDBOX)."""
    import os
    return os.environ.get("BLENDER_AI_FIRST_SANDBOX", "").strip().lower() in ("1", "on", "yes")


def _sandbox():
    """
    start --sandbox: an audit hook that refuses SANDBOX_EVENTS to the agent's code. Code is the
    agent's when a frame of CODE_NAME, or of code the agent's code compiled (exec, compile,
    bpy.utils.execfile, an import of its own file; not a file of Python or Blender), is on the
    stack below the event with no frame of this file in between, or when it runs in a thread
    the agent started: so a handler or thread of the agent is refused later too, the channel
    itself, its time limit (ctypes, signals) and its memory reading stay as they are. A hook
    cannot be removed again. A guard against code that should not do so, no security boundary:
    the channel runs any code of whoever has the token, and ctypes objects loaded before (no
    event) can still write any memory.
    """
    import os
    import sys
    import threading
    import weakref

    import bpy

    own = _sandbox.__code__.co_filename
    agent_files = {CODE_NAME}
    agent_threads = weakref.WeakSet()
    wrappers = set()
    roots = [sys.prefix, sys.base_prefix, sys.exec_prefix, sys.base_exec_prefix]
    for kind in ("LOCAL", "SYSTEM"):
        try:
            roots.append(bpy.utils.resource_path(kind))
        except Exception:
            pass
    roots = tuple(os.path.join(os.path.normcase(os.path.abspath(root)), "")
                  for root in roots if root)

    def python_or_blender(name):
        return os.path.isabs(name) and os.path.normcase(os.path.abspath(name)).startswith(roots)

    def agents(frame):
        """True: the agent's code is below, False: this file is first, None: neither."""
        while frame is not None:
            name = frame.f_code.co_filename
            if name == own and frame.f_code not in wrappers:
                return False
            if name in agent_files:
                return True
            frame = frame.f_back
        return None

    def refuse(event):
        raise PermissionError(
            "{:s}: not in this Blender, it runs in a sandbox (start --sandbox): no other "
            "programs, network, signals or ctypes".format(event))

    def hook(event, args):
        if event in ("compile", "exec", "code.__new__", "_thread.start_new_thread",
                     "_thread.start_joinable_thread"):
            if not agents(sys._getframe(1)):
                return
            if event.startswith("_thread."):
                thread = getattr(args[0], "__self__", None)
                if not isinstance(thread, threading.Thread):
                    refuse(event)
                agent_threads.add(thread)
                return
            name = getattr(args[0], "co_filename", None) if event == "exec" else args[1]
            if name == own:
                refuse(event + " under the name of the channel")
            if isinstance(name, str) and not python_or_blender(name):
                agent_files.add(name)
            return
        if event not in SANDBOX_EVENTS and not event.startswith("ctypes."):
            return
        try:
            frame = sys._getframe(1)
        except ValueError:
            # Called from C with no Python below: a builtin the agent handed to a callback.
            refuse(event)
        found = agents(frame)
        if found or (found is None and threading.current_thread() in agent_threads):
            refuse(event)

    def audited(module, name, event):
        original = getattr(module, name, None)
        if original is None:
            return

        def wrapper(*args, **kwargs):
            sys.audit(event, *args)
            return original(*args, **kwargs)

        wrapper.__name__ = wrapper.__qualname__ = name
        wrapper.__doc__ = original.__doc__
        wrappers.add(wrapper.__code__)
        setattr(module, name, wrapper)
        return original, wrapper

    sys.addaudithook(hook)
    import signal
    import _signal
    for name in ("signal", "alarm", "setitimer", "siginterrupt", "raise_signal"):
        done = audited(_signal, name, "signal." + name)
        if done and getattr(signal, name, None) is done[0]:
            setattr(signal, name, done[1])
    if os.name != "nt":
        import subprocess
        import _posixsubprocess
        done = audited(_posixsubprocess, "fork_exec", "_posixsubprocess.fork_exec")
        if done and getattr(subprocess, "_fork_exec", None) is done[0]:
            subprocess._fork_exec = done[1]
    if sys.version_info < (3, 12):
        # Python 3.11 (Blender 4.x) has no event for a new thread.
        import _thread
        for name in ("start_new_thread", "start_new"):
            done = audited(_thread, name, "_thread.start_new_thread")
            if done and getattr(threading, "_start_new_thread", None) is done[0]:
                threading._start_new_thread = done[1]


def _status():
    import os
    import time

    status = {
        "blender": bpy.app.version_string,
        "file": bpy.data.filepath,
        "pid": os.getpid(),
        # Growing from step to step: data that is never removed, or a leak.
        "rss_mb": _memory_mb(),
        "up_s": round(time.monotonic() - _state.started),
    }
    if os.environ.get("BLENDER_AI_FIRST_NAME"):
        status["name"] = os.environ["BLENDER_AI_FIRST_NAME"]
    if _sandbox_on():
        status["sandbox"] = True
    return status


class _Timeout(BaseException):
    """
    Stops code that runs longer than the timeout of its request. Not an ``Exception``,
    so ``except Exception`` in that code does not catch it.
    """


class _ClientLeft(BaseException):
    """
    Stops code whose client hung up, like `_Timeout`: nobody waits for its answer anymore.
    """


class _Terminate(BaseException):
    """
    Raised by SIGTERM. Stops the code that runs, then Blender ends like after a quit request.
    """


class _Watchdog:
    """
    Raises `_Timeout` in the thread that creates it once ``seconds`` have passed (never for 0;
    `_due` sends it), or the exception given to `fire` by another thread, unless `stop` was called
    before.
    Only the first of them is sent.

    Python checks for this exception between its own instructions only. A long call into C
    (a render, a bake, ``time.sleep``) can not be interrupted, the exception arrives when that
    call returns and Python runs again. Code that must not wait for that asks `_cancelled`.
    """
    __slots__ = (
        "due",
        "fired",
        "ident",
        "lock",
        "noticed",
        "running",
        "set_async_exc",
    )

    def __init__(self, seconds):
        import ctypes
        import signal
        import threading
        import time

        # Prepared here, so `stop` runs as little Python as possible.
        self.ident = ctypes.c_ulong(threading.get_ident())
        self.set_async_exc = ctypes.pythonapi.PyThreadState_SetAsyncExc
        # Checking `running` and sending the exception are one step under the lock,
        # so the exception is never sent after `stop`.
        # Reentrant: before Blender 5, `fire` runs in a signal handler on the main thread, also
        # while `stop` holds it there.
        self.lock = threading.RLock()
        self.running = True
        # The class of the exception once it was sent.
        self.fired = None
        # Set once the code asked `_cancelled` and learned that it has to end.
        self.noticed = False
        # time.monotonic() when the time is up, None for no limit. The connection thread of the
        # step waits until then and fires (`_due`); before Blender 5 a SIGALRM (`_quiet`).
        self.due = None
        if 0.0 < seconds < threading.TIMEOUT_MAX:
            self.due = time.monotonic() + seconds
            if _alarm:
                # The tick of `_tick` comes when the time is up, if that is before the next one.
                signal.setitimer(signal.ITIMER_REAL, min(TICK, seconds), TICK)
            elif _timer is not None:
                _timer.arm(self)

    def fire(self, exception):
        """
        Stop the code with the class ``exception``, from any thread. Nothing once it ended.
        """
        import ctypes

        with self.lock:
            if self.running and self.fired is None:
                self.fired = exception
                self.set_async_exc(self.ident, ctypes.py_object(exception))

    def stop(self):
        """
        Call right after the code ended. No exception arrives after this.
        """
        with self.lock:
            self.running = False
            if self.fired is not None:
                # Sent but maybe not raised yet, the code ended in between.
                # Take it back, it must not hit Blender's own code later.
                self.set_async_exc(self.ident, None)
        if _timer is not None and self.due is not None:
            _timer.disarm(self)


class _Done:
    """
    What the connection thread of a job waits on: like ``threading.Event``, and `ring` wakes it
    without setting it: the step began with a time limit, it waits until that is due then.
    """
    __slots__ = (
        "condition",
        "flag",
        "rung",
    )

    def __init__(self):
        import threading

        self.condition = threading.Condition()
        self.flag = False
        self.rung = False

    def set(self):
        with self.condition:
            self.flag = True
            self.condition.notify_all()

    def ring(self):
        with self.condition:
            self.rung = True
            self.condition.notify_all()

    def wait(self, timeout):
        """True once set; False after ``timeout`` seconds or when rung."""
        with self.condition:
            if not self.flag and not self.rung:
                self.condition.wait(timeout)
            self.rung = False
            return self.flag


def _wait_time(job):
    """
    How long the connection thread of ``job`` waits before it looks again: 0.1 s at most; None,
    until the job is done, before Blender 5 (`_quiet`).
    """
    import time

    if _quiet:
        return None
    watchdog = job["watchdog"]
    if watchdog is None or watchdog.due is None or watchdog.fired is not None:
        return 0.1
    return min(0.1, max(0.0, watchdog.due - time.monotonic()))


def _due(job):
    """
    Fire `_Timeout` into the step of ``job`` once its time is up (its connection thread).
    """
    import time

    watchdog = job["watchdog"]
    if watchdog is not None and watchdog.due is not None and time.monotonic() >= watchdog.due:
        watchdog.fire(_Timeout)


# Blender before 5.0: no Python thread may run while a step runs, not even for a moment (see
# `_quiet_install`). Its connection threads sleep until the step is done, the time limit comes
# by SIGALRM. False for Blender 5.
_quiet = False
# Before Blender 5 where SIGALRM is: `_tick` runs on it.
_alarm = False
# Before Blender 5 without SIGALRM (Windows), or with BLENDER_AI_FIRST_TIMER=thread: the `_Timer`
# that stops a step at its time limit. None otherwise.
_timer = None


class _Timer:
    """
    The time limit of a step before Blender 5 where there is no SIGALRM (Windows): one thread,
    started before any step, sleeps in ``Condition.wait`` (a point of `_PARKED`) until the time of
    the step that runs is up, then fires `_Timeout` into it. It runs Python only then, and when
    `arm` and `disarm` wake it, which wait until it sleeps again (`_until_parked`), before
    the code of the step begins and after it ended. Unlike SIGALRM it can not end a call into C
    (``time.sleep``, a render) early, and it does not notice a client that hung up.
    """
    __slots__ = (
        "armed",
        "condition",
    )

    def __init__(self):
        import threading

        self.condition = threading.Condition()
        # The `_Watchdog` of the step that runs, while its time is not up.
        self.armed = None
        ready = threading.Event()
        threading.Thread(target=self._run, args=(ready,), name="ai_first_timer",
                         daemon=True).start()
        ready.wait()
        _until_parked()

    def arm(self, watchdog):
        """Stop the code of ``watchdog`` once its time is up (its thread, before the code)."""
        with self.condition:
            self.armed = watchdog
            self.condition.notify_all()
        _until_parked()

    def disarm(self, watchdog):
        """The code of ``watchdog`` ended."""
        with self.condition:
            if self.armed is not watchdog:
                return
            self.armed = None
            self.condition.notify_all()
        _until_parked()

    def _run(self, ready):
        import time

        ready.set()
        while True:
            with self.condition:
                watchdog = self.armed
                if watchdog is None:
                    self.condition.wait()
                    continue
                left = watchdog.due - time.monotonic()
                if left > 0.0:
                    self.condition.wait(left)
                    continue
                self.armed = None
            try:
                watchdog.fire(_Timeout)
            except Exception as ex:
                print("AI-first: the timer failed:", repr(ex), flush=True)


def _quiet_install():
    """
    Blender 4.2 to 4.5 crash, now and then, when another Python thread runs while a step runs
    operators, as loading a file and pushing an undo step after it (they let go of Python's lock
    and change its state meanwhile); 5.x does not. A thread that starts crashes them most. So
    there: the connection threads are started before any step and sleep while one runs, and a
    SIGALRM looks after the job instead (time limit, client gone, progress), which Python
    handles on the main thread: `_tick` does there what the connection thread does in 5.x.
    Where there is none (Windows), `_Timer` keeps the time limit; a step is not stopped there
    when its client left. BLENDER_AI_FIRST_TIMER=thread does that also in 5.x and with SIGALRM.
    """
    global _alarm, _quiet, _timer
    import os
    import signal

    forced = os.environ.get("BLENDER_AI_FIRST_TIMER", "").strip().lower() == "thread"
    if bpy.app.version >= (5, 0, 0) and not forced:
        return
    _quiet = True
    if forced or not hasattr(signal, "setitimer"):
        _timer = _Timer()
        return
    _alarm = True
    signal.signal(signal.SIGALRM, _tick)
    # System calls that the tick interrupts in Blender's code go on.
    signal.siginterrupt(signal.SIGALRM, False)


def _asleep_on(lock):
    """
    Where the connection thread of a job sleeps while its step runs, before Blender 5: in the C
    call of `acquire`, until `_job_finish` lets go of the lock. `_until_parked` looks for it here.
    """
    lock.acquire()


def _parked_points():
    """
    {code: offsets} of the calls in C where a thread of the channel sleeps, before Blender 5: in
    `_asleep_on` (a job's connection thread), in a blocking acquire of Condition.wait (an idle
    worker, queue.get), in accept (the server thread), in recv_into (a connection thread that
    waits for the next request). A frame at one of them runs no Python until woken.
    """
    import dis
    import socket
    import threading

    def calls(code, names):
        found, wanted = [], False
        for instruction in dis.get_instructions(code):
            if instruction.opname in ("LOAD_METHOD", "LOAD_ATTR") and \
                    instruction.argval in names:
                wanted = True
            elif wanted and instruction.opname in ("CALL", "CALL_METHOD", "CALL_FUNCTION"):
                found.append(instruction.offset)
                wanted = False
        return found

    waits = calls(threading.Condition.wait.__code__, ("acquire",))
    points = {
        _asleep_on.__code__: set(calls(_asleep_on.__code__, ("acquire",))),
        # The first acquire is of a new lock, it returns at once; the last does not block.
        threading.Condition.wait.__code__: set(waits[1:3] if len(waits) == 4 else waits[1:-1]),
        socket.socket.accept.__code__: set(calls(socket.socket.accept.__code__, ("_accept",))),
        socket.SocketIO.readinto.__code__: set(calls(socket.SocketIO.readinto.__code__,
                                                     ("recv_into",))),
    }
    return points


_PARKED = _parked_points()
# How long the main thread waits for the channel's threads to sleep, at most (`_until_parked`).
ASLEEP_WAIT = 2.0


def _until_parked():
    """
    Before Blender 5: wait until every thread of the channel ("ai_first_...") sleeps in one of
    `_PARKED`. Until then one runs Python: the connection thread of the job on its way from
    queueing it to `_asleep_on`, the one of the job before on its way back from its answer.
    Preempted half way (a busy machine), it went on while the step's first operator (the undo
    push) had let go of Python's lock, and Blender 4.x crashed.
    """
    import sys
    import threading
    import time

    ours = {thread.ident for thread in threading.enumerate()
            if thread.name.startswith("ai_first_") and thread is not threading.current_thread()}
    end = time.monotonic() + ASLEEP_WAIT
    while time.monotonic() < end:
        frames = sys._current_frames()
        if all(ident not in frames or
               frames[ident].f_lasti in _PARKED.get(frames[ident].f_code, ())
               for ident in ours):
            return
        # Lets go of Python's lock: those threads get there.
        time.sleep(0.0005)


def _tick(_number, _frame):
    """
    SIGALRM every TICK seconds while a job runs, before Blender 5.0: what the connection thread
    does there in 5.x. Fires `_Timeout` once the time is up, `_ClientLeft` once the client hung
    up, sends the progress line that is due. On the main thread between two Python instructions,
    so without `_State.lock`, which that thread may hold just then.
    """
    try:
        _tick_job()
    except Exception as ex:
        # Never into the code of the agent.
        print("AI-first: the tick failed:", repr(ex), flush=True)


def _tick_job():
    import json
    import signal
    import time

    job = _state.running if _state is not None else None
    if job is None:
        return
    now = time.monotonic()
    watchdog = job["watchdog"]
    _due(job)
    if watchdog is not None and watchdog.due is not None and watchdog.fired is None and \
            0.0 < watchdog.due - now < TICK:
        signal.setitimer(signal.ITIMER_REAL, watchdog.due - now, TICK)
    if job["left"] is not None:
        return
    line = None
    if job["request"].get("stream"):
        line = _progress_line(job, job["progress_sent"], now)
    try:
        if _hung_up(job["connection"]):
            raise OSError("hung up")
        if line is not None:
            job["stream"].write(json.dumps({"progress": line}).encode("utf-8") + b"\n")
            job["stream"].flush()
    except OSError:
        job["left"] = now
        watchdog = job["watchdog"]
        if watchdog is not None:
            watchdog.fire(_ClientLeft)


def _ticking(on):
    """Start `_tick` for the job that begins, or stop it after (Blender before 5.0)."""
    import signal

    if _alarm:
        signal.setitimer(signal.ITIMER_REAL, TICK if on else 0.0, TICK if on else 0.0)


def _cancelled():
    """
    ``_cancelled()`` of the kit (``_aif["_cancelled"]``): True once the step that runs has to end,
    its time is up or its client hung up. For helpers that Python can not stop half way, as a
    render of many frames, whose stop Blender may swallow: they ask between frames and end once it
    is True. The step then counts as stopped (timeout or client left), whatever they return or
    raise.
    """
    job = _state.running if _state is not None else None
    watchdog = job["watchdog"] if job is not None else None
    if watchdog is None or watchdog.fired is None:
        return False
    watchdog.noticed = True
    return True


def _progress_set(text):
    """
    ``_progress()`` of the kit (``_aif["_progress"]``): how far the step that runs is, one short
    line. The connection thread sends it to the client while the step runs (`_progress_line`),
    a stop message names it.
    """
    job = _state.running if _state is not None else None
    if job is not None:
        job["progress"] = str(text)[:120]


def _progress_line(job, sent, now):
    """
    The line on how far the job is that its client gets now, None when none is due. ``sent``:
    [time, text] of the last one sent, changed here. With a line from the code: after
    PROGRESS_FIRST seconds, then when it changed and PROGRESS_EVERY passed; without one, or with
    the same, every PROGRESS_QUIET seconds, that the client sees the step is alive.
    """
    began = job.get("began")
    if began is None:
        return None
    text = job.get("progress")
    since = now - (sent[0] if sent[0] is not None else began)
    due = (text and (sent[0] is None and now - began >= PROGRESS_FIRST or
                     sent[0] is not None and text != sent[1] and since >= PROGRESS_EVERY)) or \
        since >= PROGRESS_QUIET
    if not due:
        return None
    sent[0], sent[1] = now, text
    return "{:s} after {:.0f} s".format(text or "still running", now - began)


def _watch(watchdog):
    """
    Let `_client_left` stop the job that runs with ``watchdog``, once its client hung up.
    """
    job = _state.running if _state is not None else None
    if job is None:
        return
    with _state.lock:
        job["watchdog"] = watchdog
        left = job["left"] is not None
    # Its connection thread waits until the time of the step is up from now on (`_wait_time`).
    if not _quiet:
        job["done"].ring()
    if left:
        # It hung up before its code began.
        watchdog.fire(_ClientLeft)


def _client_left(state, job):
    """
    The client of the job hung up (connection thread). Its code is stopped when it runs, it is
    not run when it waits.
    """
    import time

    with state.lock:
        job["left"] = time.monotonic()
        watchdog = job["watchdog"]
    if watchdog is not None:
        watchdog.fire(_ClientLeft)


def _compile(code):
    """
    Code that is a single expression is compiled to give its value, all other code gives None.
    """
    # A file saved with a byte order mark (Notepad): Python reads it, compile() of a str not.
    code = code.removeprefix("\ufeff")
    try:
        return compile(code, CODE_NAME, "eval")
    except SyntaxError:
        pass
    # Outside of the except block: a mistake in the code is reported alone, without the one above.
    return compile(code, CODE_NAME, "exec")


def _exec(code_compiled, namespace, timeout):
    """
    Run the code, stopped by `_Timeout` after ``timeout`` seconds (0 for no limit), or by
    `_ClientLeft` once its client hung up. Returns the value of an expression.
    """
    watchdog = _Watchdog(timeout)
    value = None
    try:
        _watch(watchdog)
        value = eval(code_compiled, namespace)
    except (Exception, _Timeout, _ClientLeft):
        if not watchdog.noticed:
            raise
    finally:
        watchdog.stop()
    if watchdog.noticed:
        # It ended early, also with an error of its own, because `_cancelled` told it to:
        # stopped all the same. Raised here, so the trace has no other error in it.
        raise watchdog.fired
    return value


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
        # Quoted, not repr(): that doubles the backslashes of a Windows path.
        return "Blender can not work in the directory of the client '{!s}': {:s}".format(
            cwd, getattr(ex, "strerror", None) or str(ex),
        )
    _pwd()
    return ""


def _pwd():
    """
    $PWD as the working directory: Blender 4.x reads it for relative paths of operators
    (save_as_mainfile, open_mainfile, ...) where it is set, not the directory Python went to.
    """
    import os

    if "PWD" in os.environ:
        try:
            os.environ["PWD"] = os.getcwd()
        except OSError:
            pass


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
        _pwd()


def _namespace_prepare(namespace):
    namespace.setdefault("__name__", "__ai_first__")
    namespace.setdefault("bpy", bpy)
    # In place of the one of kit.py, which says False: the kit was loaded by a request.
    kit = namespace.get("_aif")
    if isinstance(kit, dict):
        kit["_cancelled"] = _cancelled
        kit["_progress"] = _progress_set
        # For `client.py undo`, it needs the variables of the agent and the undo history.
        kit["_undo"] = _undo
        # For checkpoint and restore: where variables point, without reading freed memory.
        kit["_safe_paths"] = _safe_paths


def _namespace_reset(namespace):
    """
    Forget the variables of the agent. Kept: bpy and the helper kit of client.py, that is
    ``_aif``, its version ``_aif_kit`` and its helpers, also those the agent had assigned to.
    """
    kit = {name: namespace[name] for name in ("_aif", "_aif_kit") if name in namespace}
    namespace.clear()
    _OWNERS.clear()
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
        if request.get("step"):
            return _step(code, namespace, timeout, request)
        try:
            return _code_answer(code, namespace, timeout)
        finally:
            # It may have changed the scene: `undo` keeps it before it goes back.
            _state.clean = None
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
    started = time.monotonic()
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
            "\nTimeoutError: stopped after {:g} s{:s}; give it more with --timeout S\n".format(
                timeout, _progress_at())
        )
    except _ClientLeft:
        # Nobody reads this answer. The next one says what happened.
        job = _state.running
        left = job["left"] if job is not None and job["left"] is not None else time.monotonic()
        _state.note = "previous step stopped: its client left after {:.0f} s{:s}".format(
            max(0.0, left - started), _progress_at(),
        )
        error = _trace_without_last_line() + "\nstopped: the client left\n"
    except _Terminate:
        error = _trace_without_last_line() + "\nBlender was ended (SIGTERM) while the code ran\n"
    except BaseException:
        # Also `SystemExit`, the code of the agent must not end Blender by accident.
        error = _hinted(traceback.format_exc(), code)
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


def _progress_at():
    """ " at 37/100 frames": how far the step that runs said it is, else empty."""
    job = _state.running if _state is not None else None
    text = job.get("progress") if job is not None else None
    return " at " + text if text else ""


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


# -----------------------------------------------------------------------------
# Steps of the agent: undo, rollback, what a step changed (main thread)
#
# Blender's own undo works headless: an undo step keeps the scene in memory, sharing the data
# that did not change with the step before. Measured with the bpy module of Blender 5.3: a push
# takes 0.5 ms in the start scene, 10 ms with 2000 objects; going back one step 3 ms and 100 to
# 200 ms. A copy of the file per step (save_as_mainfile) would take 25 ms to write and 340 ms to
# open with 2000 objects, so Blender's undo it is.

class _UndoMirror:
    """
    Blender's undo history as this channel made it, for Blender before 5.3: its Python has no
    ``window_manager.undo_stack``. As that one: ``steps`` (each with ``name`` and ``type``),
    ``active_index``, ``active``. Only `_undo_push` adds steps, operators that run from Python
    add none (measured with 5.3, which shows its history). Blender keeps ``undo_steps`` + 1
    steps, a push after going back drops the ones after, loading a file empties it.
    """

    class Step:
        __slots__ = ("name", "type")

        def __init__(self, name, kind):
            self.name, self.type = name, kind

    def __init__(self):
        self.steps, self.active_index = [], -1

    @property
    def active(self):
        return self.steps[self.active_index] if self.steps else None

    def push(self, name):
        mode = bpy.context.mode
        del self.steps[self.active_index + 1:]
        self.steps.append(self.Step(name, "GLOBAL_UNDO" if mode in ("OBJECT", "POSE") else mode))
        del self.steps[:max(0, len(self.steps) - bpy.context.preferences.edit.undo_steps - 1)]
        self.active_index = len(self.steps) - 1

    def back(self):
        self.active_index -= 1

    def clear(self):
        self.steps, self.active_index = [], -1


_undo_mirror = _UndoMirror()


def _undo_stack():
    """Blender's undo history: its own from 5.3 on (None while empty), else `_undo_mirror`."""
    if "undo_stack" in bpy.types.WindowManager.bl_rna.properties:
        return bpy.context.window_manager.undo_stack
    return _undo_mirror


def _undo_back():
    """One undo step back, in the mirror too."""
    bpy.ops.ed.undo()
    if _undo_stack() is _undo_mirror:
        _undo_mirror.back()


def _undo_history():
    """Blender's undo history, None while it is empty: at the start, after a file was loaded."""
    stack = _undo_stack()
    return stack if stack is not None and len(stack.steps) else None


def _undo_push(step=False):
    """
    Keep the scene as it is now in Blender's undo history, ``step``: after a step of the agent.
    Returns the name of that undo step, None when Blender can not, without a window.
    """
    edit = bpy.context.preferences.edit
    if edit.undo_steps != UNDO_STEPS:
        # Blender keeps 32, the queries of the agent are steps too. Again after the agent's code
        # reset the preferences.
        edit.undo_steps = UNDO_STEPS
    _state.pushes += 1
    name = "{:s}{:d}".format(UNDO_STEP if step else "aif ", _state.pushes)
    try:
        with bpy.context.temp_override(**_context_override()):
            bpy.ops.ed.undo_push(message=name)
            if _undo_stack() is _undo_mirror:
                _undo_mirror.push(name)
    except (RuntimeError, TypeError):
        return None
    return name


def _step(code, namespace, timeout, request):
    """
    Run a step of the agent (``client.py run``), then keep the scene after it in the undo
    history, also after an error: `_undo` can take it back. An "atomic" step that fails or is
    stopped is taken back at once. The answer says in "changes" what the step changed.
    """
    import sys

    atomic = bool(request.get("atomic"))
    mark = before = None
    try:
        # The scene before the step: an atomic step that fails goes back to it. Blender writes
        # into an undo step which data changed since the one before (an undo too, a command that
        # is no step, the step before) and forgets it then. So the one after the step differs
        # from this one only in what the step did: `undo` sees exactly whether it changed
        # something. So it is needed right after a step too: two undo steps per step, 1 ms in
        # all, 20 ms with 2000 objects.
        # Set again after the step. Not after a rollback: going back leaves marks of its own.
        _state.clean = None
        mark = _undo_push()
        before = _snapshot()
    except Exception as ex:
        # Never a reason not to run the step.
        print("AI-first: no undo for this step:", repr(ex), file=sys.stderr, flush=True)
    response = _code_answer(code, namespace, timeout)
    if _state.quit:
        # SIGTERM stopped it, Blender ends now.
        return response
    try:
        _owners_remember(namespace)
    except Exception as ex:
        print("AI-first: variables not looked at:", repr(ex), file=sys.stderr, flush=True)
    try:
        if atomic and not response["ok"]:
            response["rollback"] = _rollback(mark, namespace)
            job = _state.running
            if job is not None and job["left"] is not None and _state.note:
                # Its client left, the next answer says what became of the step.
                _state.note += " " + response["rollback"]
            if response["rollback"].startswith("(rolled back"):
                return response
        _state.clean = _undo_push(step=True)
        if before is not None and not request.get("quiet"):
            changes = _changes(before, _snapshot())
            if changes:
                response["changes"] = changes
    except Exception as ex:
        print("AI-first: no undo for this step:", repr(ex), file=sys.stderr, flush=True)
    try:
        memory = _memory_note()
    except Exception:
        memory = None
    if memory:
        response["memory"] = memory
    return response


def _undo_clean():
    """The name of the undo step the scene still is, after a step of the agent; else None."""
    stack = _undo_history()
    if _state.clean is None or stack is None or stack.active is None:
        return None
    return _state.clean if stack.active.name == _state.clean else None


def _rollback(mark, namespace):
    """
    Back to the undo step ``mark``: the scene before an atomic step that failed. Returns the line
    for the agent, in parentheses.
    """
    stack = _undo_history()
    if mark is None:
        return "(not rolled back: Blender has no undo history here)"
    if stack is None or not any(step.name == mark for step in stack.steps):
        return "(not rolled back: the step loaded a file)"
    paths = _paths(namespace)
    # The scene the step left: Blender goes back from an undo step to the one before.
    _undo_push()
    try:
        with bpy.context.temp_override(**_context_override()):
            for _step_back in range(len(stack.steps)):
                stack = _undo_stack()
                if stack.active is None or stack.active.name == mark:
                    break
                _undo_back()
    except RuntimeError as ex:
        return "(not rolled back: {!s})".format(ex).replace("\n", " ")
    finally:
        gone = _repoint(namespace, paths)
    return "(rolled back{:s})".format(
        "; variables now invalid: " + ", ".join(gone) if gone else "")


def _undo(count=1):
    """
    ``client.py undo N``: back N steps of the agent that changed the scene. Steps that changed
    nothing, as queries, are passed over: going back over one, Blender reloads no data-block,
    so references to all of them stay valid. Over a change it reloads those that changed. The
    other undo steps in between (`_step`) are passed over too.
    Returns [steps taken back, the line for the agent].
    """
    if isinstance(count, bool) or not isinstance(count, int) or count < 1:
        raise ValueError("undo takes a whole number of 1 or more, not {!r}".format(count))
    namespace = _state.namespace
    nothing = "Nothing to undo: the history starts when Blender starts or loads a file"
    if _undo_history() is None:
        return [0, nothing]
    before = _snapshot()
    paths = _paths(namespace)
    if not _undo_clean():
        # The scene as it is now, with what commands that are no step changed since the last
        # step. Going back from it takes those back, that does not count.
        _undo_push()
    undone = 0
    with bpy.context.temp_override(**_context_override()):
        for _step_back in range(UNDO_STEPS + 2):
            stack = _undo_stack()
            if undone == count or stack is None or stack.active_index < 1:
                break
            step = stack.active.name.startswith(UNDO_STEP)
            # A step in edit mode keeps the mesh being edited, no data-block: a change.
            edit = stack.active.type != 'GLOBAL_UNDO'
            ids = _ids() if step else ()
            try:
                _undo_back()
            except RuntimeError:
                break
            if step and (edit or _reloaded(ids)):
                undone += 1
    gone = _repoint(namespace, paths)
    if not undone:
        return [0, nothing]
    changes = _changes(before, _snapshot())
    return [undone, "undid {:s} step{:s}{:s}{:s}{:s}".format(
        "{:d} of {:d}".format(undone, count) if undone < count else str(undone),
        "s" if count > 1 else "", ", no more history" if undone < count else "",
        ": " + changes if changes else "",
        "; variables now invalid: " + ", ".join(gone) if gone else "",
    )]


def _ids():
    """All data-blocks of the file."""
    return [
        item
        for prop in bpy.types.BlendData.bl_rna.properties if prop.type == 'COLLECTION'
        for item in getattr(bpy.data, prop.identifier)
    ]


def _reloaded(ids):
    """
    True when an undo step changed the data-blocks ``ids``: it reloaded one of them, which makes
    the old reference invalid, or added or removed some.
    """
    if len(_ids()) != len(ids):
        return True
    for item in ids:
        try:
            item.name
        except ReferenceError:
            return True
    return False


# A collection inside an ID longer than this is not searched for the data of a variable.
LIVE_MAX = 20000


# Data looked at, at most, to find whether data is still part of its ID (_reachable).
REACH_MAX = 20000
# Data not searched: what Blender evaluates (ViewLayer.depsgraph) and the settings of its tools
# and paint modes (scene.tool_settings), no data of the agent's; reading them outside of an
# evaluation or a window ends Blender 4.x.
REACH_NOT = ("Depsgraph", "ToolSettings")


def _reach_props(cls, collections, cache={}):
    """[(name, is a collection)] of the properties of a type of Blender that _reachable follows:
    its pointers to data that is no ID, and with `collections` its collections."""
    key = (cls, collections)
    if key not in cache:
        found = []
        for prop in cls.bl_rna.properties:
            fixed = getattr(prop, "fixed_type", None)
            if prop.identifier == "rna_type" or getattr(prop, "is_deprecated", False) or \
                    fixed is None or fixed.identifier.startswith(REACH_NOT):
                continue
            kind = getattr(bpy.types, fixed.identifier, None)
            if isinstance(kind, type) and issubclass(kind, bpy.types.ID):
                continue
            if prop.type == 'POINTER' or (prop.type == 'COLLECTION' and collections):
                found.append((prop.identifier, prop.type == 'COLLECTION'))
        cache[key] = found
    return cache[key]


def _reachable(root, address):
    """
    Whether the data at `address` is still part of the ID `root`: True once it is found; None
    when not. Data inside an ID can go while the ID stays (a modifier's inputs when its node
    group changes, a node removed): its Python object then points to freed memory, so only data
    found here is read. Searched as _live searches, which reads nothing Blender 4.x cannot
    take: the ID's pointers and the items of its collections, then from those two more steps
    of pointers (modifier.properties.inputs, cloth.settings, scene.render.image_settings); no
    collections inside them (an attribute's data, read so, ends Blender 4.2).
    """
    from collections import deque

    todo, seen = deque([(root, 0)]), set()
    while todo:
        struct, depth = todo.popleft()
        try:
            pointer = struct.as_pointer()
        except ReferenceError:
            continue
        if pointer == address:
            return True
        if pointer in seen or depth >= 3:
            continue
        seen.add(pointer)
        if len(seen) > REACH_MAX:
            return None
        for name, collection in _reach_props(type(struct), depth == 0):
            try:
                item = getattr(struct, name)
                items = () if item is None else (item if collection else (item,))
                if collection and len(items) > LIVE_MAX:
                    continue
                for each in items:
                    if isinstance(each, bpy.types.bpy_struct) and \
                            not isinstance(each, bpy.types.ID):
                        todo.append((each, depth + 1))
            except Exception:
                continue
    return None


def _id_collections(found=[]):
    """The names of the collections of bpy.data that hold IDs."""
    if not found:
        found += [prop.identifier for prop in bpy.types.BlendData.bl_rna.properties
                  if prop.type == 'COLLECTION' and prop.identifier != "window_managers"]
    return found


def _collections_of(cls, cache={}):
    """[(name, class of its items)] of the collections of a type of Blender."""
    if cls not in cache:
        found = []
        for prop in cls.bl_rna.properties:
            if prop.type == 'COLLECTION' and prop.fixed_type is not None:
                item = getattr(bpy.types, prop.fixed_type.identifier, None)
                if isinstance(item, type) and not issubclass(item, bpy.types.ID):
                    found.append((prop.identifier, item))
        cache[cls] = found
    return cache[cls]


def _live(kinds):
    """
    ({as_pointer(): the data}, the classes searched) of the types `kinds` that live in the
    collections of the IDs of the file (a modifier, a node, a UV map, a bone), in the sockets of
    their nodes and in the bones of the poses of their objects.
    """
    found, searched, skipped = {}, set(), set()

    def wanted(cls):
        return any(issubclass(kind, cls) or issubclass(cls, kind) for kind in kinds)

    def add(item):
        if isinstance(item, kinds):
            try:
                found[item.as_pointer()] = item
            except ReferenceError:
                pass

    def visit(owner):
        for name, cls in _collections_of(type(owner)):
            node = issubclass(cls, bpy.types.Node)
            if not (wanted(cls) or node):
                continue
            try:
                items = getattr(owner, name)
            except Exception:
                skipped.add(cls)
                continue
            if len(items) > LIVE_MAX:
                skipped.add(cls)
                continue
            searched.add(cls)
            for item in items:
                add(item)
                if node:
                    searched.add(bpy.types.NodeSocket)
                    for socket in list(item.inputs) + list(item.outputs):
                        add(socket)
        pose = getattr(owner, "pose", None) if isinstance(owner, bpy.types.Object) else None
        if pose is not None:
            searched.update((bpy.types.PoseBone, bpy.types.Constraint))
            for bone in pose.bones:
                add(bone)
                for constraint in bone.constraints:
                    add(constraint)

    for owner in _ids_all():
        visit(owner)
    # A kind is known to be gone only where every collection of it was searched.
    return found, tuple(searched - skipped)


def _ids_all():
    """Every ID of the file, the embedded ones too (node trees of materials, worlds, lights,
    the master collection of a scene)."""
    for name in _id_collections():
        for owner in getattr(bpy.data, name):
            yield owner
            for embedded in (getattr(owner, "node_tree", None),
                             getattr(owner, "collection", None)):
                if isinstance(embedded, bpy.types.ID) and embedded.is_embedded_data:
                    yield embedded


def _pointer_offsets(found=[]):
    """
    Where the Python object of data of Blender keeps the pointers of its PointerRNA: (owner_id,
    data), found once on scene.render.views and scene.render (64-bit: 16 and 32); None when not
    found. Read with ctypes from the Python object itself, they say which ID data belongs to
    without reading the memory of that ID, which may be freed.
    """
    if not found:
        found.append(None)
        try:
            import ctypes
            import sys

            scene = bpy.data.scenes[0]
            size = ctypes.sizeof(ctypes.c_void_p)
            places = []
            for value in (scene.render.views, scene.render):
                raw = ctypes.string_at(id(value), sys.getsizeof(value))

                def at(address):
                    wanted = address.to_bytes(size, sys.byteorder)
                    return [i for i in range(0, len(raw) - size + 1, size)
                            if raw[i:i + size] == wanted]
                places.append((at(scene.as_pointer()), at(scene.render.as_pointer())))
            (owner, data), (owner_struct, data_struct) = places
            if owner and len(data) == 1 and owner[0] != data[0] and \
                    owner_struct[:1] == owner[:1] and data_struct[:1] == data:
                found[0] = (owner[0], data[0])
        except Exception:
            pass
    return found[0]


def _owner(value, data=False):
    """The address of the ID that data of Blender belongs to, read from its Python object; with
    `data` (that address, the address of the data itself). None when _pointer_offsets found
    none."""
    offsets = _pointer_offsets()
    if offsets is None:
        return None
    import ctypes
    import sys

    size = ctypes.sizeof(ctypes.c_void_p)
    raw = ctypes.string_at(id(value), max(offsets) + size)
    owner, inside = (int.from_bytes(raw[at:at + size], sys.byteorder) for at in offsets)
    return (owner, inside) if data else owner


# {id(value): (value, session_uid of its ID)} of the agent's variables that are data inside an ID
# (scene.render, bpy.context.view_layer): _owners_remember. Holds the values, so no id() of them
# goes to another object meanwhile.
_OWNERS = {}
# Addresses of the bpy.data (Main) of files loaded before: what a loaded file freed.
_MAINS = set()


def _inner_values(namespace):
    """The agent's variables that are data of Blender inside an ID, those in a list or tuple too."""
    kinds = (bpy.types.bpy_struct, bpy.types.bpy_prop_collection)
    for value in list(namespace.values()):
        for item in value if type(value) in (list, tuple) else (value,):
            if isinstance(item, kinds) and not isinstance(item, bpy.types.ID):
                yield item


def _owners_remember(namespace):
    """
    Which ID, by its session_uid, the data of each variable belongs to: after each step of the
    agent and before a file loads, while that ID is still there. Freed (a file loaded, clear()),
    its address can go to a new ID; data inside the old one would pass for the new one's then,
    and reading it would end Blender. _safe_texts takes no path where the ID differs.
    """
    if _state is None:
        return
    _MAINS.add(bpy.data.as_pointer())
    kept, ids = {}, None
    for value in _inner_values(namespace):
        known = _OWNERS.get(id(value))
        if known is not None and known[0] is value:
            kept[id(value)] = known
            continue
        owner = _owner(value)
        if not owner:
            continue
        if ids is None:
            ids = {item.as_pointer(): item for item in _ids_all()}
        found = ids.get(owner)
        # Gone already: no ID that comes to that address is it.
        kept[id(value)] = (value, found.session_uid if found is not None else None)
    _OWNERS.clear()
    _OWNERS.update(kept)


def _data_path(value):
    """"bpy.data.objects" of bpy.data.objects, "bpy.data" of bpy.data, None of other data of
    it (their repr is no path)."""
    if isinstance(value, bpy.types.BlendData):
        return "bpy.data"
    for prop in bpy.types.BlendData.bl_rna.properties:
        if prop.type == 'COLLECTION' and getattr(bpy.data, prop.identifier, None) == value:
            return "bpy.data." + prop.identifier
    return None


def _safe_texts(values):
    """
    repr() of each value that is data of Blender, as ``bpy.data.objects['Ball'].modifiers['S']``;
    "" for data that was removed; None for anything else, and where that cannot be known. repr()
    of data inside an ID reads the memory of the ID, freed once it was removed (clear(), a file
    loaded): that would end Blender. So of such data first only its type, its address and the
    address of its ID are read (_owner), which read no memory of Blender: data of a kind that
    lives in a collection (a modifier, a node) is taken where it lives now (_live); other data
    (scene.render, a collection like mesh.vertices) only while its ID is there.
    """
    inner = [value for value in values if isinstance(value, (bpy.types.bpy_struct,
             bpy.types.bpy_prop_collection)) and not isinstance(value, bpy.types.ID)]
    kinds = tuple({type(value) for value in inner if isinstance(value, bpy.types.bpy_struct)})
    live, searched = _live(kinds) if kinds else ({}, ())
    ids = {owner.as_pointer(): owner for owner in _ids_all()} if inner else {}
    texts = []
    for value in values:
        text = None
        if isinstance(value, bpy.types.ID):
            try:
                text = repr(value)
            except ReferenceError:
                text = ""
        elif isinstance(value, bpy.types.bpy_struct) and isinstance(value, searched):
            try:
                same = live.get(value.as_pointer())
            except ReferenceError:
                # Removed by a call that invalidated it (modifiers.remove(it)).
                same = None
            text = repr(same) if same is not None and type(same) is type(value) else ""
        elif isinstance(value, (bpy.types.bpy_struct, bpy.types.bpy_prop_collection)):
            owner, inside = _owner(value, data=True) or (None, None)
            known = _OWNERS.get(id(value))
            if owner == 0:
                # Of no ID: bpy.data and its collections, whose Main a loaded file frees; the
                # context, the preferences, a depsgraph: no path of bpy.data, not read.
                if inside == bpy.data.as_pointer():
                    text = _data_path(value)
                elif inside in _MAINS:
                    text = ""
            elif known is not None and known[0] is value and owner is not None and (
                    owner not in ids or ids[owner].session_uid != known[1]):
                # Its ID went, another may be at its address now.
                text = ""
            elif owner is not None:
                # Its ID is there, but the data itself may have gone (_reachable): its address
                # must still be reached from the ID. A collection's is that of what holds it.
                if owner not in ids:
                    text = ""
                elif owner == inside or (inside is not None and _reachable(ids[owner], inside)):
                    try:
                        text = repr(value)
                    except ReferenceError:
                        text = ""
        texts.append(text)
    return texts


def _safe_paths(namespace):
    """
    {variable: repr, or a list of them for a list or tuple} of the agent's variables that point
    to data of Blender (_safe_texts: "" removed, None unknown). For checkpoint and restore
    (_aif["_safe_paths"]) and undo.
    """
    kinds = (bpy.types.bpy_struct, bpy.types.bpy_prop_collection)
    names, values = [], []
    for name, value in list(namespace.items()):
        if type(value) in (list, tuple):
            items = [item for item in value if isinstance(item, kinds)]
            if items:
                names.append((name, len(values), len(value)))
                values += list(value)
        elif isinstance(value, kinds):
            names.append((name, len(values), None))
            values.append(value)
    texts = _safe_texts(values)
    return {name: texts[at] if count is None else texts[at:at + count]
            for name, at, count in names}


def _paths(namespace):
    """
    {variable: (path, points to an ID)} of the variables of the agent that point to data of
    Blender, as ``bpy.data.objects['Ball']``; a list of them (None for other items) for a list
    or tuple. Taken before the scene goes back, which frees the data that changed.
    """
    texts = _safe_paths(namespace)

    def where(value, text):
        if not text:
            # Removed before, nothing to point to; or its path cannot be taken safely.
            return None
        if not text.startswith("bpy.data."):
            return None
        return text, isinstance(value, bpy.types.ID)

    paths = {}
    for name, text in texts.items():
        value = namespace[name]
        if type(value) in (list, tuple):
            found = [where(item, part) for item, part in zip(value, text)]
            if any(found):
                paths[name] = found
        else:
            found = where(value, text)
            if found:
                paths[name] = found
    return paths


def _repoint(namespace, paths):
    """
    After the scene went back: the variables of `_paths` point to the data of their path again,
    like after ``client.py restore``. Returns the names of those whose data is not there
    anymore. A reference to an ID then raises ReferenceError when used; one to data inside an
    ID becomes None, its memory may be gone.
    """
    gone = []

    def again(found, value):
        if not found:
            return value, False
        path, is_id = found
        try:
            return eval(path, {"bpy": bpy}), False
        except Exception:
            return (value if is_id else None), True

    for name, found in paths.items():
        if name not in namespace:
            continue
        value = namespace[name]
        if isinstance(found, list):
            pairs = [again(item, old) for item, old in zip(found, value)]
            items = [item for item, _dead in pairs]
            if type(value) is list:
                value[:] = items
            else:
                namespace[name] = tuple(items)
            dead = any(dead for _item, dead in pairs)
        else:
            namespace[name], dead = again(found, value)
        if dead:
            gone.append(name)
    return gone


def _snapshot():
    """
    What `_changes` compares: {object name: its local transform as bytes}, the names of the
    materials. 0.5 ms for 2000 objects. The local transform is right without an update of the
    depsgraph, the world matrix only after one.
    """
    import array

    objects = bpy.data.objects
    names = objects.keys()
    matrices = array.array("f", bytes(64 * len(names)))
    objects.foreach_get("matrix_basis", matrices)
    data = matrices.tobytes()
    return (
        {name: data[64 * index:64 * (index + 1)] for index, name in enumerate(names)},
        bpy.data.materials.keys(),
    )


def _changes(before, after):
    """
    One line on what changed between two `_snapshot`: "+ Crate, Lamp; - Cube; ~ 3 moved;
    + material Wood", "" for nothing. New names like Crate.001 next to a Crate are copies, mostly
    of a step that ran twice: the line says so.
    """
    import re

    def names(found):
        text = ", ".join(found[:CHANGES_NAMES_MAX])
        if len(found) > CHANGES_NAMES_MAX:
            text += " +{:d} more".format(len(found) - CHANGES_NAMES_MAX)
        return text

    def added(old, new, kind, data):
        """The parts on the names that came and went, of objects or materials."""
        old_set, new_set = set(old), set(new)
        came = [name for name in new if name not in old_set]
        copies = []
        for name in came:
            match = re.fullmatch(r"(.+)\.\d{3,}", name)
            # Copies that kit.py makes on purpose (scatter, ring) are marked.
            if match and match.group(1) in new_set and data[name].get("aif_copy_of") is None:
                copies.append(name)
        parts = []
        came = [name for name in came if name not in copies]
        if came:
            parts.append("+ " + kind + names(came))
        if copies:
            parts.append("+ {:s}{:s} (cop{:s}: step ran twice?)".format(
                kind, names(copies), "ies" if len(copies) > 1 else "y"))
        went = [name for name in old if name not in new_set]
        if went:
            parts.append("- " + kind + names(went))
        return parts

    objects, materials = before
    objects_now, materials_now = after
    parts = added(list(objects), list(objects_now), "", bpy.data.objects)
    moved = sum(1 for name, matrix in objects_now.items()
                if name in objects and objects[name] != matrix)
    if moved:
        parts.append("~ {:d} moved".format(moved))
    parts += added(materials, materials_now, "material ", bpy.data.materials)
    return "; ".join(parts)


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
    return {"ok": False, "error": "Unknown request type {!r}, known: exec ping reset quit "
            "alive".format(kind)}


def _job_run(state, job):
    """
    The answer to the job, None for code whose client hung up while it waited: it is not run.
    """
    import time

    request = job["request"]
    if _quiet and job["left"] is None and _hung_up(job["connection"]):
        # Its connection thread sleeps there, nobody else looked.
        job["left"] = time.monotonic()
    with state.lock:
        if job["left"] is not None and request.get("type", "exec") == "exec":
            return None
        state.running = job
        job["began"] = time.monotonic()
    try:
        _ticking(True)
        response = _request_execute(request)
    except BaseException as ex:
        response = {"ok": False, "error": "Internal error: {!r}".format(ex)}
    finally:
        _ticking(False)
        state.running = None
    if state.note and job["left"] is None:
        response["note"] = state.note
        state.note = ""
    return response


def _job_finish(job, response):
    job["response"] = response
    job["done"].set()
    asleep = job.pop("asleep", None)
    if asleep is not None:
        # Wakes its connection thread (`_asleep_on`), once.
        asleep.release()


# -----------------------------------------------------------------------------
# Errors that name the fix (main thread, right after the agent's code failed)

# At most this many lines are added to an error, one line each: every error costs the agent
# the tokens to read them.
HINTS_MAX = 2
# Characters of a line of names; a collection can hold thousands, it is cut.
HINT_WIDTH = 110
# Names of a collection or an object looked at, at most. More would slow the answer.
NAMES_MAX = 5000

# Errors whose fix is known: mostly names of Blender 4.x and older that 5.x does not have, as the
# agent writes them from what it learned. A pattern of the error ("Type: message") and the line
# that names the fix; {0} is the first group of the pattern, {compositor} how this Blender takes a
# compositor node group. Every fix was checked on Blender 5.3 (tests/test_hints.py runs them).
FIXES = (
    (r'"bpy\.ops\.(?:im|ex)port_(?:mesh|scene)\.(obj|stl|ply)"',
     "5.x: bpy.ops.wm.{0}_import / bpy.ops.wm.{0}_export"),
    (r'"bpy\.ops\.wm\.collada_',
     "Collada is gone in 5.x: bpy.ops.wm.usd_export or bpy.ops.export_scene.gltf"),
    (r"'Scene' object has no attribute 'node_tree'",
     "5.x: tree = bpy.data.node_groups.new('Comp', 'CompositorNodeTree'); {compositor}"),
    (r"'Action' object has no attribute '(fcurves|groups)'",
     "5.x: action.layers[0].strips[0].channelbag(ob.animation_data.action_slot).{0}"),
    (r"'SceneEEVEE' object has no attribute '\w*bloom",
     "no bloom in 5.x EEVEE: compositor node CompositorNodeGlare, inputs['Type'] 'Bloom'"),
    (r"'SceneEEVEE' object has no attribute '\w*ssr", "5.x: scene.eevee.use_raytracing"),
    (r"'SceneEEVEE' object has no attribute '\w*gtao",
     "5.x: scene.eevee.use_fast_gi, fast_gi_method 'AMBIENT_OCCLUSION_ONLY', fast_gi_distance"),
    (r"'SceneEEVEE' object has no attribute '(use_motion_blur|motion_blur_shutter)'",
     "5.x: scene.render.{0}"),
    (r"'SceneEEVEE' object has no attribute 'use_soft_shadows'",
     "soft shadows are always on in 5.x, a light's shadow_soft_size sets how soft"),
    (r"'Material' object has no attribute 'shadow_method'",
     "5.x: ob.visible_shadow = False on the object"),
    (r"'Mesh' object has no attribute '(?:use_auto_smooth|auto_smooth_angle)'|"
     r'keyword "use_auto_smooth" unrecognized',
     "5.x: bpy.ops.object.shade_auto_smooth(angle=A) or mesh.set_sharp_from_angle(angle=A)"),
    (r"'Mesh' object has no attribute 'calc_normals'",
     "normals are always up to date in 5.x, leave the call out"),
    (r"'Mesh' object has no attribute 'calc_normals_split'", "5.x: mesh.corner_normals"),
    (r"'SequenceEditor' object has no attribute 'sequences(_all)?'",
     "5.x: sequence_editor.strips{0}"),
    (r"'module' object has no attribute '(\w*)Sequence'", "5.x: bpy.types.{0}Strip"),
    (r"Node type CompositorNodeComposite undefined",
     "5.x: a NodeGroupOutput node, its socket: tree.interface.new_socket('Image', "
     "in_out='OUTPUT', socket_type='NodeSocketColor')"),
    (r"Node type CompositorNodeMixRGB undefined",
     "5.x compositor: ShaderNodeMix, data_type 'RGBA'"),
    (r"Node type CompositorNode(Math|ValToRGB) undefined", "5.x compositor: ShaderNode{0}"),
    (r"Node type ShaderNodeTexMusgrave undefined",
     "5.x: ShaderNodeTexNoise, its noise_type has the Musgrave kinds ('FBM', 'MULTIFRACTAL', ...)"),
    (r'enum "FFMPEG" not found',
     "5.x: image_settings.media_type = 'VIDEO' first, then file_format = 'FFMPEG'"),
    (r'key "(?:Emission|Specular|Subsurface|Transmission|Clearcoat|Clearcoat Roughness|Sheen)" '
     r'not found',
     "Principled BSDF 4.0+: Emission Color, Specular IOR Level, Subsurface Weight, "
     "Transmission Weight, Coat Weight, Sheen Weight"),
    (r"No module named 'bgl'", "bgl is gone, use the gpu module"),
    (r"'Object' object has no attribute 'select'", "ob.select_set(True)"),
    (r"'Object' object has no attribute 'hide'",
     "ob.hide_set(True), or ob.hide_viewport, hide_render"),
    (r'bpy_prop_collection: attribute "link" not found',
     "objects go into a collection: bpy.context.collection.objects.link(ob)"),
    (r"'Scene' object has no attribute 'update'", "bpy.context.view_layer.update()"),
    (r"Element-wise multiplication: not supported between 'Matrix'",
     "matrix products use @: matrix @ vector"),
    (r"should contain 4 items, not 3", "4 values: a color with alpha (r, g, b, 1), a quaternion"),
    (r"should contain 3 items, not 4", "3 values: this color has no alpha, (r, g, b)"),
)

# What an operator whose poll failed most likely lacks, by the start of its name, the first that
# fits. The agent's code runs with a 3D view in the context (_context_override): what is missing
# is a mode, an active object, or an editor that a Blender without a window does not have.
POLL = (
    ("mesh.", "{op} needs edit mode, now {mode}: bpy.ops.object.mode_set(mode='EDIT') with the "
              "mesh active, or bmesh"),
    ("uv.", "{op} needs edit mode with faces selected, now {mode}: "
            "bpy.ops.object.mode_set(mode='EDIT') with the mesh active"),
    (("curve.", "armature.", "font.", "lattice."),
     "{op} needs edit mode, now {mode}: bpy.ops.object.mode_set(mode='EDIT') with it active"),
    ("pose.", "{op} needs pose mode, now {mode}: bpy.ops.object.mode_set(mode='POSE') with the "
              "armature active"),
    (("object.", "rigidbody.", "sculpt.", "paint."),
     "{op} needs an active object, now {active} in {mode}: run it in "
     "with bpy.context.temp_override(active_object=ob):"),
    ("transform.", "{op} needs a 3D view and a selection: set ob.location, ob.rotation_euler, "
                   "ob.scale instead"),
    ("node.", "{op} needs a node editor, there is none: tree.nodes.new(TYPE), "
              "tree.links.new(output, input)"),
    ("sequencer.", "{op} needs a sequencer, there is none: "
                   "scene.sequence_editor_create().strips.new_movie(...)"),
    (("graph.", "action."), "{op} needs an animation editor, there is none: change "
                            "fcurve.keyframe_points directly"),
    ("anim.", "{op} needs an animation editor, there is none: ob.keyframe_insert('location', "
              "frame=F)"),
    ("image.", "{op} needs an image editor, there is none: image.save() or "
               "image.save_render(path)"),
    ("", "{op} needs another mode or editor, now {active} in {mode}; the data API needs neither"),
)


def _hinted(error, code):
    """
    ``error``, the trace of the exception that ended the agent's ``code``, with at most two lines
    that tell the fix: what a 4.x name is in 5.x, what an operator whose poll failed lacks, the
    names close to a wrong one. Called in the except block that caught it. The lines must never
    cost the error itself: whatever goes wrong while looking for them, they are left out.
    """
    import sys

    try:
        hints = _hints(sys.exc_info()[1], code, error)
    except BaseException:
        # Even a SIGTERM: its handler has set `quit` already, Blender ends after this answer.
        return error
    if not hints:
        return error
    return error.rstrip("\n") + "\n" + "".join(line + "\n" for line in hints[:HINTS_MAX])


def _hints(exc, code, error):
    """
    The lines for `_hinted`, at most `HINTS_MAX`. One that can not be found is left out, the
    others still come.
    """
    import re

    message = "{:s}: {!s}".format(type(exc).__name__, exc)
    hints = []
    fix = _tried(_hint_fix, message)
    if fix:
        hints.append(fix)
    else:
        match = re.match(r"RuntimeError: Operator bpy\.ops\.(\w+\.\w+)\.poll\(\)", message)
        if match:
            hints.append(_tried(_hint_poll, match.group(1)))
    match = re.match(r"TypeError: '(\w+)' object is not callable", message)
    if match and not fix:
        hints.append(_tried(_hint_shadowed, exc, match.group(1), code))
    # Python names one close attribute itself, at the end of its message in the trace.
    suggested = re.findall(r"Did you mean: '(\w+)'\?", error[-500:])
    hints.append(_tried(_hint_close, exc, message, code, fix, suggested))
    return [line for line in hints if line][:HINTS_MAX]


def _hint_shadowed(exc, kind, code):
    """
    The helper the agent's code called that is a variable of the agent now (``frame = 24`` in a
    step before): its name and how to get it back. None when the call is not to one.
    """
    import re

    namespace = _state.namespace if _state is not None else None
    kit = namespace.get("_aif") if namespace is not None else None
    if not isinstance(kit, dict):
        return None
    # The line of the agent's code where it failed: its last frame in the trace.
    number, trace = None, exc.__traceback__
    while trace is not None:
        if trace.tb_frame.f_code.co_filename == CODE_NAME:
            number = trace.tb_lineno
        trace = trace.tb_next
    lines = code.splitlines()
    if number is None or not 0 < number <= len(lines):
        return None
    line = lines[number - 1]
    for name in re.findall(r"\b([A-Za-z_]\w*)\s*\(", line):
        value = namespace.get(name)
        if callable(kit.get(name)) and value is not kit[name] and type(value).__name__ == kind:
            return "hint: {0:s} is your {1:s}, no longer the helper {0:s}(): {0:s} = " \
                   "_aif[\"{0:s}\"]".format(name, kind)
    return None


def _tried(function, *args):
    """What `function` returns, None when it fails: a hint is never worth an error of its own."""
    try:
        return function(*args)
    except Exception:
        return None


def _hint_fix(message):
    """The line of `FIXES` for the error, None when none fits."""
    import re

    for pattern, text in FIXES:
        match = re.search(pattern, message)
        if match:
            # Blender 5.3 deprecates the property that 5.0 brought, its effects replace it.
            effects = "compositor_effects" in bpy.types.Scene.bl_rna.properties
            return "hint: " + text.format(*match.groups(""), compositor=(
                "scene.compositor_effects.new('Comp').node_group = tree" if effects else
                "scene.compositing_node_group = tree"
            ))
    return None


def _hint_poll(op):
    """What the operator ``op`` ("mesh.subdivide") likely lacks, with the mode and active object."""
    active = bpy.context.view_layer.objects.active
    for start, text in POLL:
        if op.startswith(start):
            return "hint: " + text.format(
                op=op, mode=bpy.context.mode, active=active.name if active else "none",
            )
    return None


def _hint_close(exc, message, code, fix, suggested):
    """
    The keys, attributes or operators close to the wrong one that the error names, in one line.
    Or what is None: no active object, or a .get() that found nothing. Attributes and operators
    close to one that a known fix replaces would only distract from it.
    """
    import ast
    import re

    match = re.search(r'Calling operator "bpy\.ops\.(\w+)\.(\w+)" error, could not be found',
                      message)
    if match:
        return None if fix else _operator_close(*match.groups())
    structs = (bpy.types.bpy_struct, bpy.types.bpy_prop_collection)
    if isinstance(exc, AttributeError) and not fix:
        name, obj = getattr(exc, "name", None), getattr(exc, "obj", None)
        if isinstance(name, str) and isinstance(obj, structs):
            # Python finds a name spelled alike itself. These begin with or hold the wrong one:
            # "rotation" is rotation_euler, not the location Python offers.
            names = [n for n in _names(dir(obj)) if not n.startswith("_") and n not in suggested]
            return _names_line("close: ", _close(name, names, alike=False))

    # The rest needs the expression of the agent's code that failed, and its value.
    node, frame = _failed_at(exc, code)
    if node is None:
        return None
    if (isinstance(exc, AttributeError) and not fix and getattr(exc, "obj", None) is None and
            isinstance(node, ast.Attribute)):
        # Python 3.11 (Blender 4.x) gives no name and object for an attribute of Blender, and
        # finds no name spelled alike: the expression has both, and the spelled alike come too.
        obj = _tried(_value_of, node.value, frame)
        if isinstance(obj, structs):
            names = [n for n in _names(dir(obj)) if not n.startswith("_")]
            return _names_line("close: ", _close(node.attr, names))
    # The key as it is: the message has its repr, with quotes escaped.
    key = exc.args[0] if isinstance(exc, KeyError) and exc.args else None
    match = re.fullmatch(r'bpy_prop_collection\[key\]: key "(.*)" not found',
                         key if isinstance(key, str) else "", re.S)
    if match and isinstance(node, ast.Subscript):
        return _keys_line(match.group(1), _value_of(node.value, frame))
    match = re.search(r'keyword "(\w+)" unrecognized', message)
    if match and isinstance(node, ast.Call):
        op = _value_of(node.func, frame)
        names = [n for n in op.get_rna_type().properties.keys() if n != "rna_type"]
        return (_names_line("close: ", _close(match.group(1), names)) or
                _names_line("takes: ", names))
    if message.startswith("AttributeError: 'NoneType' object") and isinstance(node, ast.Attribute):
        value = node.value
        text = ast.unparse(value)
        if re.search(r"context\.(?:object|active_object)$|objects\.active$", text):
            return ("hint: {:s} is None, no object is active: bpy.data.objects[NAME], or "
                    "bpy.context.view_layer.objects.active = ob".format(text))
        if (isinstance(value, ast.Call) and isinstance(value.func, ast.Attribute) and
                value.func.attr == "get" and value.args and
                isinstance(value.args[0], ast.Constant) and isinstance(value.args[0].value, str)):
            line = _keys_line(value.args[0].value, _value_of(value.func.value, frame))
            return line and "get({!r}) found nothing; {:s}".format(value.args[0].value, line)
    return None


def _failed_at(exc, code):
    """
    (the expression of the agent's code that raised, the frame it ran in), or (None, None).
    Python 3.11 and newer keep the columns of every instruction: those of the one that raised
    find the expression in the parsed code.
    """
    import ast
    import itertools
    import os
    import types

    tb = exc.__traceback__
    step = mine = None
    while tb is not None:
        if tb.tb_frame.f_code.co_filename == CODE_NAME:
            mine = tb
            if step is None:
                # The outermost frame of the agent's code: that of this step.
                step = tb.tb_frame.f_code
        if tb.tb_next is None:
            break
        tb = tb.tb_next
    if tb is None or step is None:
        return None, None
    if mine is not None and os.path.normcase(tb.tb_frame.f_code.co_filename).endswith(
            os.path.normcase(os.path.join("bpy", "ops.py"))):
        # An operator raised in the Python of bpy.ops (Blender 4.x): the call in the agent's code.
        tb = mine
    frame = tb.tb_frame
    if frame.f_code.co_filename != CODE_NAME or not hasattr(frame.f_code, "co_positions"):
        # Raised in kit.py or in Python of Blender: not the agent's expression.
        return None, None
    # A function of an earlier step has the columns of that step's code, not of `code`.
    codes = [step]
    for each in codes:
        codes.extend(const for const in each.co_consts if isinstance(const, types.CodeType))
    if not any(each is frame.f_code for each in codes):
        return None, None
    position = next(itertools.islice(frame.f_code.co_positions(), tb.tb_lasti // 2, None), None)
    if position is None or None in position:
        return None, None
    line, end_line, column, end_column = position
    found = None
    for node in ast.walk(ast.parse(code)):
        if not isinstance(node, (ast.Attribute, ast.Call, ast.Subscript)):
            continue
        if (node.end_lineno, node.end_col_offset) != (end_line, end_column):
            continue
        if (node.lineno, node.col_offset) == (line, column):
            return node, frame
        # An attribute over several lines starts where its name does.
        found = node
    return found, frame


def _value_of(node, frame):
    """
    The value of an expression of the agent's code in the frame it failed in. Only one that looks
    things up is run again, names, attributes, subscripts and .get() of constants: anything else
    could change the scene. ValueError for those.
    """
    import ast

    for part in ast.walk(node):
        if isinstance(part, ast.Call):
            func = part.func
            if not (isinstance(func, ast.Attribute) and func.attr == "get" and not part.keywords and
                    all(isinstance(arg, ast.Constant) for arg in part.args)):
                raise ValueError("not a lookup")
        elif isinstance(part, ast.Attribute):
            if part.attr.startswith("_"):
                raise ValueError("not a lookup")
        elif not isinstance(part, (ast.Name, ast.Constant, ast.Subscript, ast.Load, ast.UnaryOp,
                                   ast.USub)):
            raise ValueError("not a lookup")
    expression = compile(ast.Expression(body=node), CODE_NAME, "eval")
    return eval(expression, frame.f_globals, frame.f_locals)


def _names(values):
    """The strings among the first `NAMES_MAX` values, each once."""
    import itertools

    return list(dict.fromkeys(
        value for value in itertools.islice(values, NAMES_MAX) if isinstance(value, str)
    ))


def _close(name, names, alike=True, cutoff=0.6):
    """
    At most 4 of ``names`` close to ``name``: those that begin with it, those that hold it, the
    shortest first; with ``alike`` also those that difflib finds spelled alike.
    """
    import difflib

    low = name.lower()
    if not low:
        return []
    names = [n for n in names if n != name]
    found = sorted((n for n in names if n.lower().startswith(low)), key=len)
    if len(low) > 2:
        found += sorted((n for n in names if low in n.lower() and n not in found), key=len)
    if alike:
        lowered = {}
        for n in names:
            lowered.setdefault(n.lower(), n)
        found += [lowered[n] for n in difflib.get_close_matches(low, list(lowered), 4, cutoff)
                  if lowered[n] not in found]
    return found[:4]


def _names_line(start, names):
    """``start`` and the names, cut to `HINT_WIDTH`. None for no names."""
    if not names:
        return None
    line = start + ", ".join(names)
    return line if len(line) <= HINT_WIDTH else line[:HINT_WIDTH - 4].rstrip(", ") + " ..."


def _keys_line(key, collection):
    """The keys of a bpy collection close to ``key``; all of them when it has few."""
    keys = _names(collection.keys())
    if not keys:
        return "keys: none, it is empty"
    return (_names_line("close: ", _close(key, keys)) or
            (_names_line("keys: ", keys) if len(keys) <= 8 else None))


def _operator_close(module, name):
    """The operators close to ``bpy.ops.module.name``, which does not exist."""
    import difflib

    modules = [n for n in dir(bpy.ops) if not n.startswith("_")]
    if module not in modules:
        modules = difflib.get_close_matches(module, modules, 2, 0.75)
    else:
        modules = [module]
    names = ["{:s}.{:s}".format(part, op) for part in modules
             for op in dir(getattr(bpy.ops, part)) if not op.startswith("_")]
    found = _close("{:s}.{:s}".format(module, name), names, cutoff=0.8)[:2]
    return _names_line("close: ", ["bpy.ops." + n for n in found])


# -----------------------------------------------------------------------------
# Server (other threads, no access to `bpy` data here)

def _hung_up(connection):
    """
    True once the client closed its end of the connection. What it sent is not read.
    """
    import socket

    try:
        connection.setblocking(False)
        try:
            return connection.recv(1, socket.MSG_PEEK) == b""
        finally:
            connection.setblocking(True)
    except BlockingIOError:
        # Nothing to read: it waits for its answer.
        return False
    except OSError:
        # Reset by the client.
        return True


def _memory_return():
    """
    Have glibc give large blocks back to the system when they are freed. By default it raises
    its threshold for that to the largest block freed (up to 32 MB): after a request of 16 MB,
    each connection thread kept 16 to 32 MB in its arena, Blender grew by 65 MB for good.
    A fixed threshold turns that off. Nothing where the C library is not glibc.
    """
    import ctypes
    import sys

    if not sys.platform.startswith("linux"):
        return
    try:
        # M_MMAP_THRESHOLD of malloc.h.
        ctypes.CDLL(None).mallopt(-3, MMAP_FROM)
    except (OSError, AttributeError):
        # Not glibc (musl).
        pass


def _close_after_answer(connection, wait=1.0):
    """
    End a connection that was refused, once its answer is sent: say no more (FIN), read what the
    client still sends until it closes or `wait` s passed, then close. A socket closed with
    unread data sends a reset, and on Windows a reset throws away the answer the client has not
    read yet (ConnectionAbortedError 10053 instead of "Too many connections").
    """
    import socket
    import time

    try:
        connection.shutdown(socket.SHUT_WR)
        end = time.monotonic() + wait
        while True:
            left = end - time.monotonic()
            if left <= 0:
                break
            connection.settimeout(left)
            if not connection.recv(65536):
                break
    except OSError:
        pass
    finally:
        connection.close()


def _wrong_token(state):
    """
    A request with a wrong token: wait before the answer; tell Blender's output when many came.
    """
    import time

    now = time.monotonic()
    with state.lock:
        times = state.wrong[0] = [t for t in state.wrong[0] if now - t < 60.0] + [now]
        # None: never told. Not 0.0: time.monotonic() counts from the boot of the machine, a
        # CI runner may be younger than a minute.
        tell = len(times) >= WRONG_TOKEN_TOLD and (
            state.wrong[1] is None or now - state.wrong[1] >= 60.0)
        if tell:
            state.wrong[1] = now
    if tell:
        print("AI-first: {:d} requests with a wrong token in a minute: a program other than "
              "client.py tries the channel".format(len(times)), flush=True)
    time.sleep(WRONG_TOKEN_DELAY)


def _connection_handle(state, connection):
    import hmac
    import json
    import threading
    import time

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
            elif not line.endswith(b"\n"):
                # The client hung up in the middle of its request: not run, not answered.
                return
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
                        # surrogatepass: a token of lone surrogates ("\\ud800") is wrong too,
                        # it must not end the connection without an answer and the delay.
                        hmac.compare_digest(token.encode("utf-8", "surrogatepass"),
                                            state.token.encode("utf-8"))
                ):
                    response = {"ok": False, "error": "Invalid token"}
                    _wrong_token(state)

            if response is None and request.get("type") == "alive":
                # Answered here, not by the main thread: whether a step runs and how long, for
                # a watchdog that tells a long step from a stuck one (start --watch).
                running = state.running
                began = running.get("began") if running else None
                try:
                    stream.write(json.dumps({"ok": True, "result": {
                        "busy": round(time.monotonic() - began, 1) if began else None,
                        "limit": running["request"].get("timeout") if running else None,
                    }}).encode("utf-8") + b"\n")
                    stream.flush()
                except OSError:
                    return
                continue

            close = response is not None
            job = None
            if response is None:
                job = {
                    "request": request,
                    "done": _Done(),
                    "response": None,
                    # Set once the answer is written (or the client is gone).
                    "sent": threading.Event(),
                    # When the client hung up, by time.monotonic().
                    "left": None,
                    # Stops the code of the job while it runs.
                    "watchdog": None,
                    # For `_tick`, before Blender 5.0.
                    "connection": connection,
                    "stream": stream,
                    "progress_sent": [None, None],
                }
                if _quiet:
                    # This thread sleeps in `_asleep_on` before the step runs (`_until_parked`).
                    job["asleep"] = threading.Lock()
                    job["asleep"].acquire()
                asleep = job.get("asleep")
                state.jobs.put(job)
                if asleep is not None:
                    _asleep_on(asleep)
                # Done wakes this at once. In between, look every 0.1 s whether the client
                # is still there: the agent's tool may have killed it after its time limit;
                # and whether the time of the step is up, then at that time.
                sent = [None, None]
                while not job["done"].wait(_wait_time(job)):
                    if state.closed:
                        break
                    _due(job)
                    if _hung_up(connection):
                        _client_left(state, job)
                        job["sent"].set()
                        return
                    line = _progress_line(job, sent, time.monotonic()) if request.get(
                        "stream") else None
                    if line is not None:
                        try:
                            stream.write(json.dumps({"progress": line}).encode("utf-8") +
                                         b"\n")
                            stream.flush()
                        except OSError:
                            _client_left(state, job)
                            job["sent"].set()
                            return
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
                _close_after_answer(connection)
                return


def _server_run(state, sock):
    """
    Take the connections. Connection threads are kept and used again, a new one starts only when
    all are busy: in Blender 4.2 to 4.5 a thread that starts while a step runs can crash it
    (`_quiet_install`). Four are started before any step.
    """
    import queue
    import threading

    waiting = queue.Queue()
    lock = threading.Lock()
    idle = [0]

    def work(ready):
        ready.set()
        while True:
            connection = waiting.get()
            try:
                _connection_handle(state, connection)
            except Exception as ex:
                print("AI-first: a connection failed:", repr(ex), flush=True)
            finally:
                with lock:
                    idle[0] += 1

    def worker():
        # Up and waiting before its first request can start a step.
        ready = threading.Event()
        threading.Thread(target=work, args=(ready,), name="ai_first_connection",
                         daemon=True).start()
        ready.wait()

    for _ in range(CONNECTION_THREADS):
        worker()
    refused = queue.Queue(REFUSE_QUEUE)
    threading.Thread(target=_refuse, args=(refused,), name="ai_first_refuse",
                     daemon=True).start()
    idle[0] = CONNECTION_THREADS
    threads = [CONNECTION_THREADS]
    while True:
        try:
            connection, _address = sock.accept()
        except OSError:
            # The socket was closed.
            return
        with lock:
            spare = idle[0] > 0
            busy = threads[0] - idle[0]
            if spare:
                idle[0] -= 1
        if busy >= CONNECTION_MAX:
            try:
                refused.put_nowait(connection)
            except queue.Full:
                connection.close()
            continue
        if not spare:
            threads[0] += 1
            worker()
        waiting.put(connection)


def _refuse(refused):
    """
    Answer connections past CONNECTION_MAX "Too many connections", one after the other. Their
    request is read first: closed with it unread, Windows resets the connection, and the client
    loses the answer it had not read yet.
    """
    import socket

    while True:
        connection = refused.get()
        try:
            connection.settimeout(REFUSE_WAIT)
            data = b""
            try:
                while b"\n" not in data and len(data) < 65536:
                    part = connection.recv(65536)
                    if not part:
                        break
                    data += part
            except OSError:
                pass
            connection.sendall(b'{"ok": false, "error": "Too many connections"}\n')
            connection.shutdown(socket.SHUT_WR)
            # Until the client closed its end, which it does once it read the answer; at most
            # REFUSE_WAIT, a client that keeps sending does not hold the others back.
            connection.recv(65536)
        except OSError:
            pass
        finally:
            connection.close()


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


def _socket_unix(path):
    """
    A Unix socket bound at `path`, open to the current user alone; None where there is none to
    have: Windows, BLENDER_AI_FIRST_PORT set to a number, a path longer than a socket takes.
    """
    import os
    import socket

    wanted = os.environ.get("BLENDER_AI_FIRST_PORT", "").strip().lower()
    if os.name == "nt" or not hasattr(socket, "AF_UNIX") or wanted not in ("", "unix"):
        return None
    # macOS takes 104 bytes, Linux 108.
    if len(os.fsencode(path)) > 100:
        return None
    if os.path.exists(path):
        # Of a Blender that crashed and had this process ID.
        os.remove(path)
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        umask = os.umask(0o177)
        try:
            sock.bind(path)
        finally:
            os.umask(umask)
    except OSError:
        sock.close()
        return None
    return sock


def _server_start(state):
    import sys
    import json
    import os
    import secrets
    import socket
    import threading
    import time

    _memory_return()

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

    pid = os.getpid()
    sock = _socket_unix(os.path.join(directory, "channel-{:d}.sock".format(pid)))
    if sock is not None:
        state.socket_path = sock.getsockname()
    else:
        try:
            port = int(os.environ.get("BLENDER_AI_FIRST_PORT") or PORT_DEFAULT)
        except ValueError:
            port = PORT_DEFAULT
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        if not state.socket_path:
            # Only the loopback interface, never reachable from other machines.
            try:
                sock.bind(("127.0.0.1", port))
            except OSError:
                # In use, for example by another Blender. Use any free port.
                sock.bind(("127.0.0.1", 0))
            state.port = sock.getsockname()[1]
        # A long queue: a full one refuses a client of a Unix socket at once (EAGAIN), not after
        # a wait as TCP does. CONNECTION_MAX limits the connections that are taken.
        sock.listen(socket.SOMAXCONN)

        state.token = secrets.token_urlsafe(32)
        state.session_path = os.path.join(directory, "session-{:d}.json".format(pid))

        session = {
            "pid": pid,
            "token": state.token,
            "started": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "blender": bpy.app.version_string,
            # What runs this Blender, for renders in a second one (render --detach): the Blender
            # executable, or the Python that has the bpy module.
            "executable": bpy.app.binary_path or sys.executable,
            "module": not bpy.app.binary_path,
            # start --no-gpu, or doctor --fix found drawing ends Blender: the renders in a second
            # one must not draw either.
            "gpu": "off" if os.environ.get("BLENDER_AI_FIRST_GPU", "").strip().lower() in (
                "off", "0", "no") else "on",
        }
        if os.environ.get("BLENDER_AI_FIRST_NAME"):
            # client.py --name NAME: several Blenders at once, each by its name.
            session["name"] = os.environ["BLENDER_AI_FIRST_NAME"]
        if _sandbox_on():
            session["sandbox"] = True
        if state.socket_path:
            session["socket"] = state.socket_path
        else:
            session["port"] = state.port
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
        if state.socket_path:
            os.remove(state.socket_path)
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
    if state.socket_path:
        try:
            os.remove(state.socket_path)
        except OSError:
            pass
        state.socket_path = ""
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


# Seconds Blender waits idle after its start before it draws a first picture for itself
# (_warm_up): just after `start` answered, while the agent thinks about its first step.
WARM_IDLE = 0.1


def _warm_wanted():
    """Whether to draw a first picture after the start: not with BLENDER_AI_FIRST_WARM=0, not
    in a Blender that must not draw (BLENDER_AI_FIRST_GPU=off), not on Windows unless
    BLENDER_AI_FIRST_WARM=1: Mesa's llvmpipe ends Blender there when it draws (README), not on
    Linux without libEGL (`_egl_loadable`). Never before Blender 5: the agent's first request,
    coming in while it renders, runs Python on a connection thread meanwhile, which 4.x does
    not survive every time (`_quiet_install`)."""
    import os
    import sys

    if bpy.app.version < (5, 0, 0):
        return False

    def setting(name):
        return os.environ.get(name, "").strip().lower()
    if setting("BLENDER_AI_FIRST_WARM") in ("0", "off", "no") or \
            setting("BLENDER_AI_FIRST_GPU") in ("off", "0", "no"):
        return False
    if sys.platform.startswith("linux") and not _egl_loadable():
        return False
    return sys.platform != "win32" or setting("BLENDER_AI_FIRST_WARM") in ("1", "on", "yes")


def _egl_loadable():
    """Whether libEGL loads. Blender opens its GPU context through it on Linux: without it the
    first picture aborts Blender in gpu.init, no exception to catch (no libegl1 installed).
    Asked before the sandbox, which takes ctypes away."""
    import ctypes

    for name in ("libEGL.so.1", "libEGL.so"):
        try:
            ctypes.CDLL(name)
            return True
        except OSError:
            pass
    return False


def _warm_up():
    """
    A first picture right after the start, while the agent thinks: Blender opens its GPU
    context and compiles the shaders of Workbench there, 160 ms of the first look --fast,
    visible or preview. EEVEE too where a real GPU draws, whose first render compiles its
    shaders (on llvmpipe EEVEE takes seconds a frame: not there). 32 x 32 pixels, the scene's
    engine, size, samples and output path are put back. Returns what it drew, as a line.
    """
    import gpu
    import time

    scene = bpy.context.scene
    if scene is None or scene.camera is None:
        return None
    render = scene.render
    keep = [(render, name, getattr(render, name)) for name in (
        "engine", "resolution_x", "resolution_y", "resolution_percentage", "filepath")]
    keep.append((scene.eevee, "taa_render_samples", scene.eevee.taa_render_samples))
    drawn = []
    try:
        render.resolution_x = render.resolution_y = 32
        render.resolution_percentage = 100
        scene.eevee.taa_render_samples = 1
        engines = ["BLENDER_WORKBENCH"]
        for engine in engines:
            began = time.perf_counter()
            render.engine = engine
            bpy.ops.render.render()
            drawn.append("{:s} in {:.0f} ms".format(
                engine.replace("BLENDER_", "").title(), 1000 * (time.perf_counter() - began)))
            if engine == "BLENDER_WORKBENCH":
                try:
                    kind = gpu.platform.device_type_get()
                except Exception:
                    kind = "SOFTWARE"
                if kind != "SOFTWARE":
                    names = bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items
                    engines.append("BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in names
                                   else "BLENDER_EEVEE")
    finally:
        for owner, name, value in keep:
            try:
                setattr(owner, name, value)
            except Exception:
                pass
    return ", ".join(drawn)


def _faults_shown():
    """
    A crash of Blender (a segfault) prints the Python stack of every thread first, into its
    output, which `start` names after a crash: where it happened, not only that it did.
    """
    import faulthandler
    import sys

    try:
        if not faulthandler.is_enabled():
            faulthandler.enable(file=sys.stderr, all_threads=True)
    except (AttributeError, OSError, RuntimeError, ValueError):
        # No file behind stderr (a console of Windows without one).
        pass


def serve():
    """
    Run the channel on the main thread until a quit request, SIGTERM or Ctrl-C.
    """
    import atexit
    import queue
    import time

    global _state

    _faults_shown()
    state = _State()
    _signals(state)
    _server_start(state)
    _state = state
    atexit.register(_atexit)
    print("AI-first: channel on {:s}, session file {:s}{:s}".format(
        state.socket_path or "127.0.0.1:{:d}".format(state.port), state.session_path,
        ", sandbox" if _sandbox_on() else "",
    ), flush=True)
    # Before the sandbox: it needs ctypes.
    warm = _warm_wanted()
    if _sandbox_on():
        _sandbox()
    _undo_watch()
    _owners_watch()
    _quiet_install()
    job = None
    why = None
    try:
        while not state.quit:
            try:
                job = state.jobs.get(timeout=WARM_IDLE if warm else 0.5)
            except queue.Empty:
                if warm:
                    # Once, when no request waits: one that comes meanwhile waits for it.
                    # Only before the agent's first code, it may change the scene after.
                    warm = False
                    try:
                        drawn = _warm_up()
                        if drawn:
                            print("AI-first: warmed up, " + drawn, flush=True)
                    except Exception as ex:
                        print("AI-first: not warmed up:", repr(ex), flush=True)
                continue
            if job["request"].get("type", "exec") == "exec":
                # The agent works already (start's ping is no work): no picture of its own now.
                warm = False
            if _quiet:
                _until_parked()
            response = _job_run(state, job)
            _job_finish(job, response or {"ok": False, "error": "Not run, its client left"})
            if _quiet:
                # Its connection thread sends the answer before the next job runs operators.
                job["sent"].wait(5.0)
                time.sleep(0.002)
    except KeyboardInterrupt:
        why = "Ctrl-C (SIGINT)"
    except _Terminate:
        why = "SIGTERM"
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
        # Why it ended, for whoever reads its output after (start names it after a crash).
        print("AI-first: channel closed: " + (why or ("a quit request" if answered else
                                                     "an error")), flush=True)


def _undo_watch():
    """
    Loading a file empties Blender's undo history, so `_undo_mirror` too (before Blender 5.3).
    """
    @bpy.app.handlers.persistent
    def undo_loaded(*_args):
        _undo_mirror.clear()

    if "undo_stack" not in bpy.types.WindowManager.bl_rna.properties:
        bpy.app.handlers.load_post.append(undo_loaded)


def _owners_watch():
    """A file that loads frees every ID: _owners_remember before, also inside a step."""
    @bpy.app.handlers.persistent
    def owners_before_load(*_args):
        try:
            _owners_remember(_state.namespace)
        except Exception:
            pass

    bpy.app.handlers.load_pre.append(owners_before_load)


if __name__ == "__main__":
    if not bpy.app.background:
        import sys
        print("server.py runs headless only: blender -b --factory-startup --python server.py")
        sys.exit(1)
    if bpy.app.binary_path == "" and bpy.app.version < (5, 0, 0):
        _exit_code = 0
    try:
        serve()
    except BaseException:
        if _exit_code is not None:
            _exit_code = 1
        raise
