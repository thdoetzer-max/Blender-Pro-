"""Shared by the headless tests: starts an AI-first Blender without a window.

The Blender is the first argument of a test, or $AIF_BLENDER, or `blender` on the PATH:

- a Blender executable (4.4 or newer, patched or not): `blender -b --python bl_ai_first.py`
- a Python with the `bpy` module from PyPI: `python bl_ai_first.py`

Session and log files go to a temporary directory, the port is chosen freely, so the tests
never touch a Blender that runs for real.
"""
import json
import os
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
MODULE = os.path.join(ROOT, "bl_ai_first.py")

failures = []


def check(name, condition, detail=""):
    print(("ok    " if condition else "FAIL  ") + name + (("  [%s]" % detail) if detail else ""),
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


def start(blender, directory, timeout=120.0):
    """Start a headless Blender with its session in `directory`. Returns (process, session)."""
    process = subprocess.Popen(headless_command(blender), stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, text=True,
                               env=environment(directory))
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
    raise RuntimeError("Blender did not open the channel:\n" + (process.stdout.read() or ""))


def stop(process, timeout=30.0):
    """End the Blender: a quit request, then kill if it does not go."""
    import client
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


def finish():
    print("%d failed: %s" % (len(failures), ", ".join(failures)) if failures else "all passed",
          flush=True)
    return 1 if failures else 0
