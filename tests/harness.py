"""Shared by the tests: starts a headless Blender with the channel of server.py.

The Blender is the first argument of a test, or $AIF_BLENDER, or `blender` on the PATH:

- a Blender executable (4.4 or newer): `blender -b --factory-startup --python server.py`
- a Python with the `bpy` module from PyPI: `python server.py`

Session and log files go to a temporary directory, the port is chosen freely, so the tests
never touch a Blender that runs for real.

What Blender prints goes to a file, never to a pipe that nobody reads: a full pipe would stop
Blender at its next print. `output(process)` is the text so far; `process.stdout` reads that file
like the pipe it was: line by line while Blender runs, `read()` all once it ended.
"""
import atexit
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
MODULE = os.path.join(ROOT, "server.py")

failures = []
# Where the output of the Blenders of this test goes. Not their session directory: that one
# must hold only what Blender and client.py put there.
_outputs = []

# A render takes as long as it takes in a test: no agent's tool gives up after 120 s here, the
# frames past about 80 s would go on in the background (render, wave 25). test_jobs sets it.
os.environ.setdefault("BLENDER_AI_FIRST_RENDER_BUDGET", "0")


def check(name, condition, detail=""):
    print(("ok    " if condition else "FAIL  ") + name + (("  [%s]" % (detail,)) if detail else ""),
          flush=True)
    if not condition:
        failures.append(name)
    return condition


def blender_path(argv=None):
    argv = sys.argv if argv is None else argv
    args = [a for a in argv[1:] if not a.startswith("-")]
    path = args[0] if args else os.environ.get("AIF_BLENDER") or shutil.which("blender")
    if not path:
        sys.exit("No Blender: give its path as the first argument or set AIF_BLENDER")
    return os.path.abspath(path) if os.path.exists(path) else path


def headless_command(blender):
    if os.path.basename(blender).startswith("python"):
        return [blender, MODULE]
    return [blender, "-b", "--factory-startup", "--python", MODULE]


def environment(directory, **extra):
    return dict(os.environ, BLENDER_AI_FIRST_DIR=directory, BLENDER_AI_FIRST_PORT="0", **extra)


def _text(data):
    """Bytes a process printed, as a pipe in text mode gives them: Windows ends lines in \\r\\n."""
    return data.decode("utf-8", "replace").replace("\r\n", "\n")


class Output:
    """What a process prints to its file, read like a pipe: `process.stdout` of `spawn`."""

    def __init__(self, path, process):
        self.path = path
        self.process = process
        self.done = 0

    def text(self):
        """All it printed so far."""
        with open(self.path, encoding="utf-8", errors="replace") as fh:
            return fh.read()

    def __iter__(self):
        """Its lines as it prints them, until it ended."""
        with open(self.path, "rb") as fh:
            part = b""
            while True:
                ended = self.process.poll() is not None
                for line in iter(fh.readline, b""):
                    part += line
                    if part.endswith(b"\n"):
                        yield _text(part)
                        part = b""
                if ended:
                    break
                time.sleep(0.05)
            if part:
                yield _text(part)

    def read(self):
        """All it printed that was not read yet, once it ended."""
        self.process.wait()
        with open(self.path, "rb") as fh:
            fh.seek(self.done)
            data = fh.read()
        self.done += len(data)
        return _text(data)

    def close(self):
        pass


def _output_file():
    if not _outputs:
        _outputs.append(tempfile.mkdtemp(prefix="aif-test-output-"))
        atexit.register(shutil.rmtree, _outputs[0], True)
    fd, path = tempfile.mkstemp(prefix="blender-", suffix=".out", dir=_outputs[0])
    return fd, path


def spawn(command, **options):
    """Popen with stdout and stderr to a file, `process.stdout` reads it (`Output`)."""
    fd, path = _output_file()
    try:
        process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=fd,
                                   stderr=subprocess.STDOUT, **options)
    finally:
        os.close(fd)
    process.stdout = Output(path, process)
    return process


def output(process):
    """All that a process of `spawn` or `start` printed so far."""
    return process.stdout.text()


def start(blender, directory, timeout=120.0):
    """Start a headless Blender with its session in `directory`. Returns (process, session).
    Once more when the bpy module did not load (Windows on ARM, now and then), as start does."""
    for attempt in range(2):
        process = spawn(headless_command(blender), env=environment(directory))
        path = os.path.join(directory, "session-%d.json" % process.pid)
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if os.path.exists(path):
                with open(path, encoding="utf-8") as fh:
                    return process, json.load(fh)
            if process.poll() is not None:
                break
            time.sleep(0.1)
        process.kill()
        text = process.stdout.read()
        if attempt or "DLL load failed" not in text:
            break
        print("Blender did not load bpy, once more: " + text.strip().splitlines()[-1], flush=True)
    raise RuntimeError("Blender did not open the channel:\n" + text)


def stop(process, timeout=30.0):
    """End the Blender: a quit request, then kill if it does not go. One that ended before
    (a crash under load, once in many runs) leaves the end of its output in the test's."""
    import client
    if process.poll() is not None:
        # Also with code 0: then its channel ended (a quit request, SIGTERM, Ctrl-C), which
        # its output says.
        tail = "\n".join(output(process).strip().splitlines()[-40:])
        print("Blender ended with code {:d} during the test, the end of its output:\n{:s}"
              .format(process.returncode, tail), flush=True)
        return True
    try:
        client.Blender(pid=process.pid).request(type="quit")
    except (client.BlenderError, OSError, ValueError, RuntimeError):
        pass
    try:
        process.wait(timeout=timeout)
        return True
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()
        return False


# Ends a process at once. Windows has no SIGKILL: os.kill with SIGTERM terminates it there.
KILL = getattr(signal, "SIGKILL", signal.SIGTERM)


def pid_alive(pid):
    """Whether the process runs. On Windows os.kill(pid, 0) would end it: the API asks there."""
    if not pid or pid <= 0:
        return False
    if os.name == "nt":
        import ctypes
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return ctypes.get_last_error() == 5  # Access denied: it runs, as another user.
        code = ctypes.c_ulong()
        ok = kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
        kernel32.CloseHandle(handle)
        return bool(ok) and code.value == 259  # STILL_ACTIVE
    try:
        os.kill(pid, 0)
    except (ProcessLookupError, OverflowError):
        return False
    except PermissionError:
        return True
    # An ended process whose parent has not waited for it yet is gone as well.
    try:
        with open("/proc/{:d}/stat".format(pid), encoding="utf-8") as fh:
            return fh.read().rsplit(")", 1)[1].split()[0] != "Z"
    except (OSError, IndexError):
        return True


def ended_outputs(directory):
    """The end of the output files a client's start left in a session folder (blender-PID.out,
    crash-PID.out) of Blenders that crashed or whose channel closed: for a test whose Blender
    went away in the middle."""
    import glob
    shown = []
    for path in sorted(glob.glob(os.path.join(directory, "*.out"))):
        try:
            with open(path, "rb") as fh:
                text = _text(fh.read())
        except OSError:
            continue
        if re.search(r"Fatal Python error|Segmentation fault|channel closed|Traceback", text):
            shown.append("{:s}:\n{:s}".format(os.path.basename(path), "\n".join(
                text.strip().splitlines()[-40:])))
    return "\n".join(shown)


def finish():
    print("%d failed: %s" % (len(failures), ", ".join(failures)) if failures else "all passed",
          flush=True)
    return 1 if failures else 0
