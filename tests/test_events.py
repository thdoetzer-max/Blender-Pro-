"""Runs inside the AI-first Blender, started by test_ai_first.py with --enable-event-simulate.

Sends the same input events (key, mouse wheel, mouse click) in every lock state and checks
whether they change anything.

Arguments after "--":  ai | human
  ai:     normal start, the input is locked.
  human:  started with --human-input, the input is never locked.
"""
import os
import sys
import traceback

import bpy

MODE = sys.argv[sys.argv.index("--") + 1]

# Before the window opens: no smooth view, so a wheel step is applied at once. The splash
# screen (only shown with --human-input) would swallow the first events.
bpy.context.preferences.view.smooth_view = 0
bpy.context.preferences.view.show_splash = False

failures = []


def log(*args):
    print("RESULT", *args, flush=True)


def check(name, condition):
    log("ok  " if condition else "FAIL", name)
    if not condition:
        failures.append(name)


def view3d():
    win = bpy.context.window_manager.windows[0]
    area = max((a for a in win.screen.areas if a.type == "VIEW_3D"),
               key=lambda a: a.width * a.height)
    region = next(r for r in area.regions if r.type == "WINDOW")
    return win, area, region


def lock_state():
    return bpy.app.ai_first_input_lock, bpy.app.ai_first_human_control


def key(win, x, y, event_type, **modifiers):
    win.event_simulate(type="MOUSEMOVE", value="NOTHING", x=x, y=y)
    yield
    win.event_simulate(type=event_type, value="PRESS", x=x, y=y, **modifiers)
    yield
    win.event_simulate(type=event_type, value="RELEASE", x=x, y=y, **modifiers)
    yield


def probe(out):
    """Send input like a person would and record what it changed. Restores the scene."""
    win, area, region = view3d()
    rv3d = area.spaces.active.region_3d
    cube = bpy.data.objects["Cube"]
    x, y = region.x + region.width // 2, region.y + region.height // 2

    # Mouse wheel over the viewport: zooms the view.
    distance = rv3d.view_distance
    yield from key(win, x, y, "WHEELUPMOUSE")
    out["wheel"] = rv3d.view_distance != distance
    rv3d.view_distance = distance

    # Click on an empty place: deselects the cube.
    corner = region.x + region.width - 40, region.y + 40
    yield from key(win, corner[0], corner[1], "LEFTMOUSE")
    out["click"] = not cube.select_get()
    cube.select_set(True)
    bpy.context.view_layer.objects.active = cube

    # H over the viewport: hides the selected cube.
    yield from key(win, x, y, "H")
    out["key"] = cube.hide_get()
    cube.hide_set(False)
    cube.select_set(True)
    yield


def chord():
    win, _area, region = view3d()
    x, y = region.x + region.width // 2, region.y + region.height // 2
    yield from key(win, x, y, "U", ctrl=True, alt=True, shift=True)


def steps():
    if MODE == "human":
        check("started with --human-input: not locked, a person has control",
              lock_state() == (False, True))
        out = {}
        yield from probe(out)
        log("effects", out)
        check("unlocked: wheel, click and key all have an effect", all(out.values()))
        return

    check("normal start: locked, no person has control", lock_state() == (True, False))

    out = {}
    yield from probe(out)
    log("locked effects", out)
    check("locked: wheel, click and key have no effect", not any(out.values()))

    try:
        bpy.app.ai_first_input_lock = False
        raised = False
    except ValueError:
        raised = True
    check("a script can not unlock", raised and lock_state() == (True, False))

    # A second window (the agent may open one), its events are discarded too.
    with bpy.context.temp_override(window=bpy.context.window_manager.windows[0]):
        bpy.ops.wm.window_new()
    yield
    win_new = bpy.context.window_manager.windows[-1]
    check("a second window is open", len(bpy.context.window_manager.windows) == 2)
    area_new = win_new.screen.areas[0]
    x, y = area_new.x + area_new.width // 2, area_new.y + area_new.height // 2
    cube = bpy.data.objects["Cube"]
    yield from key(win_new, x, y, "H")
    check("locked: key in the second window has no effect", not cube.hide_get())
    cube.hide_set(False)
    with bpy.context.temp_override(window=win_new):
        bpy.ops.wm.window_close()
    yield

    yield from chord()
    check("Ctrl-Alt-Shift-U: unlocked, a person has control", lock_state() == (False, True))

    out = {}
    yield from probe(out)
    log("unlocked effects", out)
    check("after taking control: wheel, click and key all have an effect", all(out.values()))

    try:
        bpy.app.ai_first_input_lock = True
        raised = False
    except RuntimeError:
        raised = True
    check("a script can not lock while a person has control",
          raised and lock_state() == (False, True))

    yield from chord()
    check("Ctrl-Alt-Shift-U again: locked, control is back with the agent",
          lock_state() == (True, False))

    out = {}
    yield from probe(out)
    log("locked again effects", out)
    check("locked again: wheel, click and key have no effect", not any(out.values()))


def finish(code):
    sys.stdout.flush()
    os._exit(code)


runner = steps()


def tick():
    try:
        next(runner)
    except StopIteration:
        finish(1 if failures else 0)
    except Exception:
        traceback.print_exc()
        log("FAIL exception")
        finish(1)
    # Two passes of the main loop for every step, so the events are handled.
    return 0.15


bpy.app.timers.register(tick, first_interval=1.5)
