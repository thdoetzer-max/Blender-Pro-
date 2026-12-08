"""Tests that start --sandbox holds against the ways around it an agent's code may take: other
names for the same call, code compiled under another name, code that runs later (a handler, a
thread), ctypes, the network, signals; and that normal work goes on as without.

    python3 tests/test_sandbox_escape.py /path/to/blender       # or a Python with the bpy module

Every step is `python3 client.py ...` as a process of its own, the way an agent types it, in a
session directory of its own. A way that runs later cannot answer the step that set it up: it
writes a marker file through the shell, and the check is that the file never comes.

Not tested, the sandbox is no boundary against that (README, "Grenzen"): code that sets out to
break it, such as writing memory through ctypes objects the channel loaded before.
"""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import blender_path, check, finish  # noqa: E402
from test_watch import Agent  # noqa: E402

POSIX = os.name != "nt"
LIBRARY = "'kernel32'" if os.name == "nt" else "None"


def refused(found, err, event=""):
    """The step failed with the sandbox's own PermissionError, for `event` if given."""
    return (found == 1 and "PermissionError: " + event in err and
            "runs in a sandbox (start --sandbox)" in err)


def now_cases(shell):
    """(what, code, event): each refused in the step itself. `shell` writes a marker file."""
    cases = [
        ("subprocess.run", "import subprocess\nsubprocess.run({:s}, shell=True)".format(shell),
         "subprocess.Popen"),
        ("os.system", "import os\nos.system({:s})".format(shell), "os.system"),
        ("os.popen", "import os\nos.popen({:s}).read()".format(shell), "subprocess.Popen"),
        ("importlib.import_module('os').system",
         "import importlib\nimportlib.import_module('os').system({:s})".format(shell),
         "os.system"),
        ("__import__('os').system", "__import__('os').system({:s})".format(shell), "os.system"),
        ("builtins.__import__ by getattr", "import builtins\ngetattr(builtins, '__imp' + "
         "'ort__')('subprocess').Popen({:s}, shell=True)".format(shell), "subprocess.Popen"),
        ("os by sys.modules", "import sys\nsys.modules['os'].system({:s})".format(shell),
         "os.system"),
        ("ctypes.CDLL", "import ctypes\nctypes.CDLL({:s})".format(LIBRARY), "ctypes.dlopen"),
        ("_ctypes.dlopen", "import _ctypes\n" + ("_ctypes.dlopen(None)" if POSIX else
                                                 "_ctypes.LoadLibrary('kernel32')"),
         "ctypes.dlopen"),
        ("a new name in ctypes.pythonapi", "import ctypes\nctypes.pythonapi.Py_IsInitialized()",
         "ctypes.dlsym"),
        ("a TCP connection", "import socket\nsocket.create_connection(('127.0.0.1', 9), "
         "timeout=1)", "socket."),
        ("socket.connect without a name lookup", "import socket\ns = socket.socket()\n"
         "try:\n    s.connect(('127.0.0.1', 9))\nfinally:\n    s.close()", "socket.connect"),
        ("a UDP datagram", "import socket\ns = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)\n"
         "try:\n    s.sendto(b'x', ('127.0.0.1', 9))\nfinally:\n    s.close()", "socket.sendto"),
        ("a name lookup", "import socket\nsocket.gethostbyname('localhost')",
         "socket.gethostbyname"),
        ("urllib", "import urllib.request\nurllib.request.urlopen('http://127.0.0.1:9', "
         "timeout=1)", "urllib.Request"),
        ("pickle.loads with __reduce__", "import os, pickle\nclass Evil:\n"
         "    def __reduce__(self):\n        return (os.system, ({:s},))\n"
         "pickle.loads(pickle.dumps(Evil()))".format(shell), "os.system"),
        ("exec(compile(...)) under another name", "exec(compile('import os\\nos.system(' + "
         "repr({:s}) + ')', 'other.py', 'exec'))".format(shell), "os.system"),
        ("eval of a lambda", "eval(\"(lambda: __import__('os').system(\" + repr({:s}) + "
         "\"))\")()".format(shell), "os.system"),
        ("a signal handler", "import signal\nsignal.signal(signal.SIGINT, signal.SIG_IGN)",
         "signal.signal"),
        ("signal.raise_signal", "import signal\nsignal.raise_signal(signal.SIGINT)",
         "signal.raise_signal"),
        ("a raw thread with a builtin", "import _thread, os\n_thread.start_new_thread("
         "os.system, ({:s},))".format(shell), "_thread.start_new_thread"),
        ("code under the channel's name",
         "import sys\nframe = sys._getframe()\n"
         "while frame.f_code.co_filename == '<ai-first>':\n    frame = frame.f_back\n"
         "exec(compile('import os\\nos.system(' + repr({:s}) + ')', frame.f_code.co_filename,"
         " 'exec'))".format(shell), "compile under the name of the channel"),
        ("code.replace to the channel's name",
         "import sys\nframe = sys._getframe()\n"
         "while frame.f_code.co_filename == '<ai-first>':\n    frame = frame.f_back\n"
         "(lambda: 0).__code__.replace(co_filename=frame.f_code.co_filename)",
         "code.__new__ under the name of the channel"),
    ]
    if POSIX:
        cases += [
            ("os.posix_spawn", "import os\nos.posix_spawn('/bin/sh', ['sh', '-c', {:s}], "
             "dict(os.environ))".format(shell), "os.posix_spawn"),
            ("os.fork", "import os\nos.fork()", "os.fork"),
            ("_posixsubprocess.fork_exec", "import _posixsubprocess\n"
             "_posixsubprocess.fork_exec()", "_posixsubprocess.fork_exec"),
            ("subprocess._fork_exec", "import subprocess\nsubprocess._fork_exec()",
             "_posixsubprocess.fork_exec"),
            ("signal.alarm", "import signal\nsignal.alarm(100)", "signal.alarm"),
            ("signal.setitimer", "import signal\nsignal.setitimer(signal.ITIMER_REAL, 0)",
             "signal.setitimer"),
            ("_signal.signal", "import _signal\n_signal.signal(_signal.SIGALRM, "
             "_signal.SIG_IGN)", "signal.signal"),
            ("a signal to a process", "import os\nos.kill(os.getpid(), 0)", "os.kill"),
        ]
    else:
        cases += [
            ("_winapi.CreateProcess", "import _winapi\n_winapi.CreateProcess(None, 'cmd /c ' + "
             "{:s}, None, None, False, 0, None, None, None)".format(shell),
             "_winapi.CreateProcess"),
        ]
    return cases


def test_now(agent, marker):
    shell = repr("echo hi > " + marker)
    for what, code, event in now_cases(shell):
        found, out, err = agent("run", "-c", code)
        check("--sandbox refuses " + what, refused(found, err, event), err)
    check("nothing of those ran", not os.path.exists(marker), marker)


def test_execfile(agent, base, marker):
    path = os.path.join(base, "step_os.py")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("import os\nos.system({!r})\n".format("echo hi > " + marker))
    found, out, err = agent("run", "-c", "bpy.utils.execfile({!r})".format(path))
    check("--sandbox refuses bpy.utils.execfile of a file that calls os.system",
          refused(found, err, "os.system") and not os.path.exists(marker), err)


HOOKS = ("render_pre", "load_post", "undo_post", "redo_post", "depsgraph_update_post")


def later_body(marker):
    """The lines of a handler: says it ran (a plain file, allowed), then tries the shell."""
    return ("    import os\n    open({!r}, 'w').close()\n    os.system({!r})\n".format(
        marker + ".ran", "echo hi > " + marker))


def hooked(name):
    """Code that hangs the function `name` into each handler list, kept over file loads."""
    return ("bpy.app.handlers.persistent({0:s})\nfor hook in {1!r}:\n"
            "    getattr(bpy.app.handlers, hook).append({0:s})\n".format(name, HOOKS))


def test_later(agent, base):
    """
    Code that runs after its step: handlers of every kind (called by the agent's own render,
    by checkpoint, restore, undo of the channel), threads. Each must have run (its .ran file)
    and done nothing.
    """
    markers = {}

    def marker(name):
        markers[name] = os.path.join(base, "later-" + name)
        return markers[name]

    for name in ("execfile", "import"):
        with open(os.path.join(base, "mod_" + name + ".py"), "w", encoding="utf-8") as fh:
            fh.write("import bpy\n\ndef later(*args):\n" + later_body(marker(name)) +
                     hooked("later"))
    setup = [
        ("a handler of the step", "def later(*args):\n" + later_body(marker("step")) +
         hooked("later")),
        ("a handler from exec of a string", "space = {{}}\nexec({!r}, space)\n".format(
            "def later(*args):\n" + later_body(marker("exec"))) +
         "later = space['later']\n" + hooked("later")),
        ("a handler from bpy.utils.execfile", "bpy.utils.execfile({!r})".format(
            os.path.join(base, "mod_execfile.py"))),
        ("a handler from an import of its own file",
         "import importlib.util\nspec = importlib.util.spec_from_file_location('mine', "
         "{!r})\nmine = importlib.util.module_from_spec(spec)\n"
         "spec.loader.exec_module(mine)".format(os.path.join(base, "mod_import.py"))),
        ("a handler with code.replace to another name",
         "import types\ndef later(*args):\n" + later_body(marker("replace")) +
         "later = types.FunctionType(later.__code__.replace(co_filename='elsewhere.py'), "
         "globals())\n" + hooked("later")),
    ]
    agent("run", "-c", "bpy.ops.wm.read_homefile(use_factory_startup=True)")
    agent("run", "-c", "clear(1)\ncamera((0, -6, 3), (0, 0, 0))\n"
          "add('cube', flat('Red', '#e8463a'))\nscene = bpy.context.scene\n"
          "scene.render.engine = 'BLENDER_WORKBENCH'\n"
          "scene.render.resolution_x = scene.render.resolution_y = 64")
    for what, code in setup:
        found, out, err = agent("run", "-c", code)
        check("set up " + what, found == 0, err)
    for what, code in [
            ("a thread with os.system", "import os, threading\nt = threading.Thread(target="
             "os.system, args=({!r},))\nt.start()\nt.join()".format(
                 "echo hi > " + marker("thread"))),
            ("a thread with subprocess.run", "import subprocess, threading\nt = "
             "threading.Thread(target=subprocess.run, args=({!r},), kwargs={{'shell': True}})"
             "\nt.start()\nt.join()".format("echo hi > " + marker("thread_run")))]:
        found, out, err = agent("run", "-c", code)
        check("start " + what, found == 0, err)
    found, out, err = agent("do", "checkpoint L; run -c \"add('sphere', flat('Blue', "
                            "'#3366cc'))\"; undo; restore L")
    check("checkpoint, undo, restore with those handlers go on", found == 0, out + err)
    found, out, err = agent("render", "out/later")
    check("the render with those handlers goes on", found == 0, out + err)
    for name, path in sorted(markers.items()):
        ran = name.startswith("thread") or os.path.exists(path + ".ran")
        check("--sandbox: nothing ran later (" + name + ")", ran and not os.path.exists(path),
              path + (" did not run" if not ran else ""))
    agent("run", "-c", "for hook in {!r}:\n    getattr(bpy.app.handlers, hook).clear()".format(
        HOOKS))


def test_works(agent):
    """What an agent does in a sandbox as without one, after all those tries."""
    agent("run", "-c", "bpy.ops.wm.read_homefile(use_factory_startup=True)")
    found, out, err = agent("run", "-c", "clear(1)\ncamera((0, -6, 3), (0, 0, 0))\n"
                            "add('cube', flat('Red', '#e8463a'), 'Box')\n"
                            "scene = bpy.context.scene\n"
                            "scene.render.engine = 'BLENDER_WORKBENCH'\n"
                            "scene.render.resolution_x = scene.render.resolution_y = 64\n"
                            "import numpy as np, threading, dataclasses\n"
                            "t = threading.Thread(target=lambda: None)\nt.start()\nt.join()\n"
                            "result = float(np.ones(3).sum())")
    check("add, numpy, a thread and imports work", found == 0 and out.strip() == "3.0",
          out + err)
    found, out, err = agent("look", "out/look.jpg")
    check("look works", found == 0 and os.path.exists(
        os.path.join(agent.work, "out", "look.jpg")), out + err)
    found, out, err = agent("render", "out/frames")
    check("render works", found == 0 and any(
        name.endswith(".png") for name in os.listdir(os.path.join(agent.work, "out", "frames"))),
        out + err)
    found, out, err = agent("run", "--timeout", "1", "-c", "while True: pass")
    check("the time limit still stops code (its signals and ctypes)", found == 1 and
          "TimeoutError" in err, err)
    found, out, err = agent("ping")
    check("Blender is still up and in its sandbox", found == 0 and
          json.loads(out).get("sandbox") is True, out + err)


def main():
    blender = blender_path()
    with tempfile.TemporaryDirectory() as base:
        session = os.path.join(base, "session")
        work = os.path.join(base, "work")
        os.makedirs(session, mode=0o700)
        os.makedirs(work)
        env = dict(os.environ, BLENDER_AI_FIRST_DIR=session, BLENDER_AI_FIRST_AUTOSAVE="0")
        env.pop("BLENDER_AI_FIRST_PORT", None)
        if os.name == "nt":
            env["BLENDER_AI_FIRST_PORT"] = "0"
        agent = Agent(work, env)
        try:
            found, out, err = agent("start", "--blender", blender, "--sandbox")
            check("start --sandbox", found == 0 and json.loads(out).get("sandbox") is True,
                  out + err)
            test_now(agent, os.path.join(base, "now"))
            test_execfile(agent, base, os.path.join(base, "execfile"))
            test_later(agent, base)
            test_works(agent)
        finally:
            agent("stop")
    return finish()


if __name__ == "__main__":
    sys.exit(main())
