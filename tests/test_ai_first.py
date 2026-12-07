"""Tests for the AI-first Blender. Starts several Blender processes, a window opens each time.

Run:  python3 tests/test_ai_first.py /path/to/Blender.app/Contents/MacOS/Blender

Needs the patched build with a window, on macOS (real key and mouse events).

Session and log files of the tests go to a temporary directory, not to ~/.blender-ai-first.
The test Blender is only addressed by its process ID, another running Blender is not touched.
"""
import json
import os
import socket
import stat
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from client import Blender, BlenderError  # noqa: E402

# Stops macOS from asking to restore windows after a test Blender was ended.
TAIL = ["-ApplePersistenceIgnoreState", "YES"]
failures = []


def check(name, condition, detail=""):
    print(("ok    " if condition else "FAIL  ") + name + (("  [%s]" % detail) if detail else ""),
          flush=True)
    if not condition:
        failures.append(name)


def environment(directory):
    return dict(os.environ, BLENDER_AI_FIRST_DIR=directory, BLENDER_AI_FIRST_PORT="0")


def run_expr(blender, directory, args, expr):
    cmd = [blender, "--factory-startup", *args, "--python-expr", expr, "--", *TAIL]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=120,
                       env=environment(directory))
    return p.stdout + p.stderr


def start(blender, directory, args=()):
    cmd = [blender, "--factory-startup", "--window-geometry", "0", "0", "1100", "800", *args,
           "--", *TAIL]
    process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                               env=environment(directory))
    path = os.path.join(directory, "session-%d.json" % process.pid)
    for _ in range(600):
        if os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                return process, path, json.load(fh)
        if process.poll() is not None:
            break
        time.sleep(0.1)
    process.kill()
    raise RuntimeError("Blender did not open the channel")


def raw_request(port, line):
    with socket.create_connection(("127.0.0.1", port), timeout=30) as sock:
        sock.sendall(line + b"\n")
        return json.loads(sock.makefile("rb").readline())


def quit_request(pid):
    """What Cmd-Q or the menu entry Quit send: asks exactly this process to quit."""
    script = ('ObjC.import("AppKit"); '
              "$.NSRunningApplication.runningApplicationWithProcessIdentifier(%d).terminate" % pid)
    subprocess.run(["osascript", "-l", "JavaScript", "-e", script], capture_output=True,
                   timeout=30)


def exited(process, seconds):
    try:
        process.wait(timeout=seconds)
        return True
    except subprocess.TimeoutExpired:
        return False


def test_start(blender, directory):
    expr = ("import bpy, os; print('LOCK', bpy.app.ai_first_input_lock, "
            "bpy.app.ai_first_human_control, flush=True); os._exit(0)")
    check("start: locked", "LOCK True False" in run_expr(blender, directory, [], expr))
    check("start with --human-input: not locked, a person has control",
          "LOCK False True" in run_expr(blender, directory, ["--human-input"], expr))
    out = run_expr(blender, os.path.join(os.devnull, "x"), [], expr)
    check("start, channel can not open: not locked",
          "LOCK False False" in out and "the input is not locked" in out)
    before = set(os.listdir(directory))
    out = run_expr(blender, directory, ["-b"], expr)
    check("background mode: no lock, no channel",
          "LOCK False False" in out and set(os.listdir(directory)) == before)
    p = subprocess.run([blender, "--help"], capture_output=True, text=True, timeout=120)
    check("--help lists --human-input", "--human-input" in p.stdout)


def test_events(blender, directory):
    script = os.path.join(HERE, "test_events.py")
    for mode, args in (("ai", []), ("human", ["--human-input"])):
        cmd = [blender, "--factory-startup", "--enable-event-simulate", "--window-geometry",
               "0", "0", "1100", "800", *args, "--python", script, "--", mode, *TAIL]
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=300,
                           env=environment(directory))
        lines = [line for line in p.stdout.splitlines() if line.startswith("RESULT")]
        for line in lines:
            print("      " + line[7:], flush=True)
        check("input events, mode %s" % mode,
              p.returncode == 0 and lines and not any("FAIL" in line for line in lines))


def test_channel(blender, directory):
    process, path, session = start(blender, directory)
    port = session["port"]
    try:
        check("session file is only readable by the user",
              stat.S_IMODE(os.stat(path).st_mode) == 0o600 and
              stat.S_IMODE(os.stat(directory).st_mode) == 0o700)
        p = subprocess.run(["lsof", "-nP", "-a", "-p", str(process.pid), "-iTCP", "-sTCP:LISTEN"],
                           capture_output=True, text=True)
        listen = [line.split()[-2] for line in p.stdout.splitlines()[1:]]
        check("listens on the loopback interface only",
              listen == ["127.0.0.1:%d" % port], ", ".join(listen))

        check("wrong token is rejected",
              raw_request(port, b'{"token": "wrong", "type": "ping"}').get("error") ==
              "Invalid token")
        check("missing token is rejected",
              raw_request(port, b'{"type": "exec", "code": "x = 1"}').get("error") ==
              "Invalid token")
        check("invalid request is rejected",
              raw_request(port, b"not json").get("ok") is False)

        b = Blender(session=session)
        state = b.ping()["result"]
        check("ping: locked", state["locked"] and not state["human_control"])
        count = b.run("bpy.ops.mesh.primitive_uv_sphere_add(location=(3, 0, 0))\n"
                      "result = len(bpy.data.objects)", label="Add a sphere")
        check("code runs while the input is locked", count == 4, str(count))
        b.run("x = 41", label="Set x")
        check("the namespace is kept between requests", b.run("result = x + 1") == 42)
        response = b.request(type="exec", code="print('hello')", label="Print")
        check("output comes back", response.get("stdout") == "hello\n")
        response = b.request(type="exec", code="1 / 0", label="Divide by zero")
        check("an error comes back with its traceback",
              response["ok"] is False and "ZeroDivisionError" in response["error"])
        response = b.request(type="exec", code="import sys\nsys.exit(3)", label="Exit")
        check("sys.exit does not end Blender",
              response["ok"] is False and process.poll() is None)
        response = b.request(type="exec", code="bpy.app.ai_first_input_lock = False",
                             label="Try to unlock")
        check("code can not unlock",
              response["ok"] is False and "only be unlocked by a person" in response["error"] and
              b.ping()["result"]["locked"])

        b.run("bpy.ops.mesh.primitive_cone_add(location=(-3, 0, 0))", label="Add a cone")
        check("every action is an undo step",
              b.run("bpy.ops.ed.undo()\nresult = 'Cone' in bpy.data.objects", undo=False) is False
              and b.run("result = 'Sphere' in bpy.data.objects") is True)

        text = b.run("result = bpy.data.texts['AI First Log'].as_string()")
        check("actions are in the text data-block",
              all(word in text for word in ("Add a sphere", "FAILED  Divide by zero",
                                            "Request with an invalid token rejected")))
        with open(session["log"], encoding="utf-8") as fh:
            records = [json.loads(line) for line in fh]
        check("actions are in the log file, with their code",
              any(r["label"] == "Add a sphere" and "primitive_uv_sphere_add" in r["code"]
                  for r in records))

        b.run("bpy.ops.wm.read_homefile(use_factory_startup=True)", label="New file")
        check("loading a file keeps the lock and the channel",
              b.ping()["result"]["locked"] and b.run("result = len(bpy.data.objects)") == 3)

        # A quit request with unsaved changes: Blender asks, so the person gets control.
        b.run("bpy.ops.mesh.primitive_cube_add()", label="Add a cube")
        quit_request(process.pid)
        time.sleep(3)
        state = b.ping()["result"] if process.poll() is None else {}
        check("quit request with unsaved changes: Blender stays open, the person has control",
              state.get("locked") is False and state.get("human_control") is True)
        try:
            b.request(type="exec", code="bpy.ops.wm.quit_blender()", label="Quit", undo=False)
        except (BlenderError, OSError, ValueError):
            pass
        check("the agent can quit Blender", exited(process, 30))
    finally:
        if process.poll() is None:
            process.kill()

    # A quit request without unsaved changes ends Blender, even while locked.
    process, path, session = start(blender, directory)
    try:
        b = Blender(session=session)
        check("second Blender: locked", b.ping()["result"]["locked"])
        quit_request(process.pid)
        check("quit request while locked ends Blender", exited(process, 30))
    finally:
        if process.poll() is None:
            process.kill()

    # The agent quits while the input is locked and nothing else happens in Blender.
    process, path, session = start(blender, directory)
    try:
        b = Blender(session=session)
        time.sleep(2)
        locked = b.ping()["result"]["locked"]
        try:
            b.request(type="exec", code="bpy.ops.wm.quit_blender()", label="Quit")
        except (BlenderError, OSError, ValueError):
            pass
        # Without input Blender has no events, so this fails if quitting waits for one.
        time_start = time.time()
        check("the agent can quit Blender while the input is locked",
              locked and exited(process, 8), "%.1f s" % (time.time() - time_start))
        check("the session file is removed when Blender quits", not os.path.exists(path))
    finally:
        if process.poll() is None:
            process.kill()


def window_titles(pid):
    """Titles of the windows of this process, None if macOS does not allow reading them."""
    script = ('ObjC.import("CoreGraphics"); var list = ObjC.deepUnwrap(ObjC.castRefToObject('
              "$.CGWindowListCopyWindowInfo($.kCGWindowListOptionOnScreenOnly, 0))); var out = [];"
              "for (var i = 0; i < list.length; i++) { if (list[i].kCGWindowOwnerPID == %d && "
              "list[i].kCGWindowName) out.push(String(list[i].kCGWindowName)); } "
              "JSON.stringify(out);" % pid)
    p = subprocess.run(["osascript", "-l", "JavaScript", "-e", script], capture_output=True,
                       text=True, timeout=60)
    try:
        return json.loads(p.stdout) or None
    except ValueError:
        return None


def test_title(blender, directory):
    process, path, session = start(blender, directory, ["--enable-event-simulate"])
    chord = ("w = bpy.context.window\n"
             "w.event_simulate(type='U', value='RELEASE', x=300, y=300)\n"
             "w.event_simulate(type='U', value='PRESS', x=300, y=300, "
             "ctrl=True, alt=True, shift=True)")
    try:
        b = Blender(session=session)
        time.sleep(2)
        titles = window_titles(process.pid)
        if titles is None:
            print("skip  window title (macOS does not allow reading it here)", flush=True)
            return
        check("window title shows the lock and the key combination",
              "AI-FIRST: input locked, Ctrl-Alt-Shift-U" in titles[0], titles[0])
        b.run(chord, undo=False)
        time.sleep(2)
        titles = window_titles(process.pid) or [""]
        check("window title without the note after taking control",
              "AI-FIRST" not in titles[0] and "Blender" in titles[0], titles[0])
        b.run(chord, undo=False)
        time.sleep(2)
        titles = window_titles(process.pid) or [""]
        check("window title shows the lock again after giving control back",
              "AI-FIRST: input locked" in titles[0])
    finally:
        process.kill()


def key_poster():
    """A function that sends real key events to one process, None if macOS does not allow it.

    Unlike the simulated events these take the same way into Blender as a key press of a
    person. They are addressed to the process ID, so no other program can receive them.
    """
    if sys.platform != "darwin":
        return None
    import ctypes
    cg = ctypes.CDLL("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")
    cg.CGPreflightPostEventAccess.restype = ctypes.c_bool
    if not cg.CGPreflightPostEventAccess():
        return None
    cg.CGEventCreateKeyboardEvent.restype = ctypes.c_void_p
    cg.CGEventCreateKeyboardEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint16, ctypes.c_bool]
    cg.CGEventSetFlags.argtypes = [ctypes.c_void_p, ctypes.c_uint64]
    cg.CGEventSetType.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    cg.CGEventPostToPid.argtypes = [ctypes.c_int, ctypes.c_void_p]
    cg.CFRelease.argtypes = [ctypes.c_void_p]
    # Flag and key code of Shift, Control, Option and Command.
    modifier_keys = {"shift": (0x20000, 0x38), "ctrl": (0x40000, 0x3B), "alt": (0x80000, 0x3A),
                     "cmd": (0x100000, 0x37)}

    def post(pid, keycode, down, flags, flags_changed=False):
        event = cg.CGEventCreateKeyboardEvent(None, keycode, down)
        if flags_changed:
            cg.CGEventSetType(event, 12)
        cg.CGEventSetFlags(event, flags)
        cg.CGEventPostToPid(pid, event)
        cg.CFRelease(event)
        time.sleep(0.05)

    def press(pid, keycode, modifiers):
        flags = 0
        for name in modifiers:
            flags |= modifier_keys[name][0]
            post(pid, modifier_keys[name][1], True, flags, True)
        post(pid, keycode, True, flags)
        post(pid, keycode, False, flags)
        for name in reversed(modifiers):
            flags &= ~modifier_keys[name][0]
            post(pid, modifier_keys[name][1], False, flags, True)
        time.sleep(1.5)

    return press


def test_real_keys(blender, directory):
    press = key_poster()
    if press is None:
        print("skip  real key events (macOS does not allow sending them from here)", flush=True)
        return
    key_u, key_comma = 0x20, 0x2B
    process, path, session = start(blender, directory)
    try:
        b = Blender(session=session)
        time.sleep(2)

        def state():
            result = b.ping()["result"]
            windows = b.run("result = len(bpy.context.window_manager.windows)", undo=False)
            return result["locked"], result["human_control"], windows

        # Cmd-Comma opens the preferences in a second window.
        press(process.pid, key_comma, ["cmd"])
        check("real keys, locked: Cmd-Comma opens nothing", state() == (True, False, 1))
        press(process.pid, key_u, ["ctrl", "alt", "shift"])
        check("real keys: Ctrl-Alt-Shift-U gives the person control", state() == (False, True, 1))
        press(process.pid, key_comma, ["cmd"])
        check("real keys, unlocked: Cmd-Comma opens the preferences", state() == (False, True, 2))
        press(process.pid, key_u, ["ctrl", "alt", "shift"])
        check("real keys: Ctrl-Alt-Shift-U again locks", state() == (True, False, 2))
    finally:
        process.kill()


RENDER = """
import time
scene = bpy.context.scene
scene.render.resolution_x = 320
scene.render.resolution_y = 180
scene.render.resolution_percentage = 100
scene.frame_start = 1
scene.frame_end = %d
scene.render.filepath = %r
def slow(*args):
    time.sleep(0.25)
bpy.app.handlers.frame_change_pre.append(slow)
bpy.ops.render.render('INVOKE_DEFAULT', animation=True)
"""


def test_break(blender, directory):
    """Esc cancels a running render. It must not while the input is locked."""
    press = key_poster()
    if press is None:
        print("skip  Esc during a render (macOS does not allow sending key events from here)",
              flush=True)
        return
    key_escape, frames = 0x35, 20
    for mode, args in (("locked", []), ("unlocked", ["--human-input"])):
        process, path, session = start(blender, directory, args)
        output = os.path.join(directory, "render_" + mode)
        os.makedirs(output)
        try:
            b = Blender(session=session)
            time.sleep(2)
            b.run(RENDER % (frames, output + os.sep), label="Render an animation", undo=False)
            time.sleep(1.5)
            started = len(os.listdir(output))
            press(process.pid, key_escape, [])
            for _ in range(120):
                if not b.run("result = bpy.app.is_job_running('RENDER')", undo=False):
                    break
                time.sleep(0.5)
            written = len(os.listdir(output))
            if mode == "locked":
                check("Esc while locked does not cancel the render of the agent",
                      started < frames and written == frames,
                      "%d of %d frames, %d when Esc was sent" % (written, frames, started))
            else:
                check("Esc without the lock cancels the render (control)",
                      written < frames, "%d of %d frames" % (written, frames))
        finally:
            process.kill()


def mouse_poster():
    """A function that sends real mouse-move events to one process, None if not allowed.

    Like the key events these are addressed to the process ID. The mouse pointer of the
    person at the computer does not move.
    """
    if key_poster() is None:
        return None
    import ctypes
    cg = ctypes.CDLL("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")

    class Point(ctypes.Structure):
        _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double)]

    cg.CGEventCreateMouseEvent.restype = ctypes.c_void_p
    cg.CGEventCreateMouseEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint32, Point,
                                           ctypes.c_uint32]
    cg.CGEventPostToPid.argtypes = [ctypes.c_int, ctypes.c_void_p]
    cg.CFRelease.argtypes = [ctypes.c_void_p]

    def post(process, box, count, pause):
        x, y = box["X"] + box["Width"] / 2, box["Y"] + box["Height"] / 2
        for i in range(count):
            if process.poll() is not None:
                return
            point = Point(x - 150 + (i * 7) % 300, y - 100 + (i * 3) % 200)
            event = cg.CGEventCreateMouseEvent(None, 5, point, 0)
            cg.CGEventPostToPid(process.pid, event)
            cg.CFRelease(event)
            time.sleep(pause)

    return post


def window_bounds(pid):
    """Position and size of the largest window of this process, None if unknown."""
    script = ('ObjC.import("CoreGraphics"); var list = ObjC.deepUnwrap(ObjC.castRefToObject('
              "$.CGWindowListCopyWindowInfo($.kCGWindowListOptionOnScreenOnly, 0))); var out = [];"
              "for (var i = 0; i < list.length; i++) { if (list[i].kCGWindowOwnerPID == %d) "
              "out.push(list[i].kCGWindowBounds); } JSON.stringify(out);" % pid)
    p = subprocess.run(["osascript", "-l", "JavaScript", "-e", script], capture_output=True,
                       text=True, timeout=60)
    try:
        return max(json.loads(p.stdout), key=lambda box: box["Width"] * box["Height"])
    except ValueError:
        return None


# A tool that waits for input, like the ones a person starts. It counts the mouse motion.
COUNT_MOTION = """
counts = {"moved": 0, "still": 0}
class AIF_OT_count_motion(bpy.types.Operator):
    bl_idname = "wm.aif_count_motion"
    bl_label = "Count Mouse Motion"
    def invoke(self, context, event):
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}
    def modal(self, context, event):
        if event.type in {'MOUSEMOVE', 'INBETWEEN_MOUSEMOVE'}:
            moved = event.mouse_x != event.mouse_prev_x or event.mouse_y != event.mouse_prev_y
            counts["moved" if moved else "still"] += 1
        return {'PASS_THROUGH'}
bpy.utils.register_class(AIF_OT_count_motion)
bpy.ops.wm.aif_count_motion('INVOKE_DEFAULT')
"""


def test_real_mouse(blender, directory):
    import threading
    post = mouse_poster()
    if post is None:
        print("skip  real mouse motion (macOS does not allow sending it from here)", flush=True)
        return
    moved = {}
    for mode, args in (("unlocked", ["--human-input"]), ("locked", [])):
        process, path, session = start(blender, directory, args)
        try:
            b = Blender(session=session)
            time.sleep(2)
            box = window_bounds(process.pid)
            if box is None:
                print("skip  real mouse motion (window position unknown)", flush=True)
                return
            b.run(COUNT_MOTION, undo=False)
            post(process, box, 300, 0.004)
            time.sleep(1)
            moved[mode] = b.run("result = counts['moved']", undo=False)
        finally:
            process.kill()
    if moved["unlocked"] == 0:
        print("skip  real mouse motion (macOS does not deliver it to the window)", flush=True)
        return
    check("real mouse, unlocked: the motion reaches a waiting tool (control)",
          moved["unlocked"] > 0, "%d of 300 events" % moved["unlocked"])
    check("real mouse, locked: no motion reaches a waiting tool", moved["locked"] == 0,
          "%d events" % moved["locked"])

    # Quitting uses a mouse-move that Blender sends to itself. Motion of a person at the same
    # time must not get in its way.
    runs, seconds = 6, []
    for _ in range(runs):
        process, path, session = start(blender, directory)
        try:
            b = Blender(session=session)
            time.sleep(2)
            box = window_bounds(process.pid)
            thread = threading.Thread(target=post, args=(process, box, 6000, 0.0005))
            thread.start()
            time.sleep(0.5)
            time_start = time.time()
            try:
                b.request(type="exec", code="bpy.ops.wm.quit_blender()", label="Quit")
            except (BlenderError, OSError, ValueError):
                pass
            if exited(process, 8):
                seconds.append(time.time() - time_start)
        finally:
            if process.poll() is None:
                process.kill()
            thread.join()
    check("the agent can quit while a person moves the mouse",
          len(seconds) == runs,
          "%d of %d runs, slowest %.1f s" % (len(seconds), runs, max(seconds, default=0.0)))


def main():
    blender = os.path.abspath(sys.argv[1])
    names = sys.argv[2:]
    with tempfile.TemporaryDirectory() as directory:
        os.chmod(directory, 0o700)
        for test in (test_start, test_events, test_channel, test_title, test_real_keys,
                     test_break, test_real_mouse):
            if not names or test.__name__[5:] in names:
                test(blender, directory)
    print("%d failed" % len(failures) if failures else "all passed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
