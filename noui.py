# SPDX-FileCopyrightText: 2026 Blender Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later

"""
No UI: removes the user interface from a headless Blender that only an agent operates.

Even without a window, Blender registers its whole interface: about 2000 panels, menus,
headers, lists and asset shelves, the extensions manager and the pose library. Nothing of it
is ever drawn, the agent works through code. ``strip()`` removes it from the running Blender:

- Unregisters every class of the types Panel, Menu, Header, UIList and AssetShelf, except the
  preset menus and panels: the preset operators look them up by name.
- Disables the add-ons that only serve people: the extensions manager (``bl_pkg``) and the
  pose library (asset browser). An agent that wants one back enables it by code, it stays.

Kept, because code uses it: operators, render engines (Cycles), the importers and exporters
(glTF, FBX, ...), file handlers (collection exporters), keying sets, the window and its
screens (operators take their context from them), the Python modules of the interface (the
tool system of Blender calls them when a mode is entered) and the key maps (a dozen items
without a window, and modal operators point to theirs). No translation is loaded headless.

This saves no memory and no time that could be measured (Blender 5.3, bpy module): the
interface costs little where nothing is drawn. What it gives is a Blender with only what the
agent can use: half the names in `bpy.types` (4121 -> 2082), and nothing of the extensions
manager and the pose library in `bpy.ops` and the handlers. It costs 10 ms at the start and
1 ms per file load (the handler).

Add-ons expect the interface when they are enabled and disabled: they append to its menus
and put their panels below its panels. So while an add-on is enabled or disabled, by code,
by a reset to the factory settings or when Blender ends, the interface is registered again
(20 ms), and removed again afterwards. Loading a file brings nothing back, a handler checks
all the same.
"""

__all__ = (
    "strip",
)

import contextlib
import functools

import bpy

# Add-ons for people: the extensions manager and the pose library of the asset browser.
ADDONS_UI = ("bl_pkg", "pose_library")
# Classes that are drawn into the regions of a window, and nothing else.
UI_TYPES = ("Panel", "Menu", "Header", "UIList", "AssetShelf")

# Classes taken out of the interface, in the order they were unregistered (children first).
_removed = []
# How many add-on functions run with the interface back right now.
_ui_users = 0
# Set when Blender ends: the interface stays for the add-ons that are disabled then.
_final = False
_installed = False


def strip():
    """
    Remove the user interface from this Blender. Only headless, a window would lose its menus.
    Returns what was removed: {"ui_classes": number, "addons": [names]}.
    """
    if not bpy.app.background:
        return {"ui_classes": 0, "addons": []}
    _install()
    with _ui_back():
        addons = _addons_off()
    return {"ui_classes": len(_removed), "addons": addons}


# -----------------------------------------------------------------------------
# Classes of the Interface

def _ui_registered():
    """The registered classes of the interface, preset menus and panels left out."""
    found = []
    seen = set()
    for name in UI_TYPES:
        base = getattr(bpy.types, name, None)
        stack = list(base.__subclasses__()) if base is not None else []
        while stack:
            cls = stack.pop()
            if cls in seen:
                continue
            seen.add(cls)
            stack.extend(cls.__subclasses__())
            if getattr(cls, "is_registered", False) and not getattr(cls, "preset_subdir", ""):
                found.append(cls)
    return found


def _idname(cls):
    return getattr(cls, "bl_idname", None) or cls.__name__


def _nesting(cls, names):
    """How many panels a panel is nested in. A parent has to be registered before its children."""
    depth = 0
    while depth < 16 and (cls := names.get(getattr(cls, "bl_parent_id", ""))) is not None:
        depth += 1
    return depth


def _ui_remove():
    classes = _ui_registered()
    names = {_idname(cls): cls for cls in classes}
    classes.sort(key=lambda cls: _nesting(cls, names), reverse=True)
    for cls in classes:
        try:
            bpy.utils.unregister_class(cls)
        except Exception as ex:
            print("noui: {:s} stays: {!s}".format(cls.__name__, ex))
            continue
        _removed.append(cls)


def _ui_restore():
    """Register what was removed again, parents first."""
    while _removed:
        cls = _removed.pop()
        if cls.is_registered:
            continue
        try:
            bpy.utils.register_class(cls)
        except Exception as ex:
            print("noui: {:s} can not come back: {!s}".format(cls.__name__, ex))


@contextlib.contextmanager
def _ui_back(keep=False):
    """The interface is registered while the block runs, and removed afterwards unless `keep`."""
    global _ui_users
    if _ui_users == 0:
        _ui_restore()
    _ui_users += 1
    try:
        yield
    finally:
        _ui_users -= 1
        if _ui_users == 0 and not (keep or _final):
            _ui_remove()


# -----------------------------------------------------------------------------
# Add-ons

def _addons_off():
    """Disable the add-ons for people that are enabled. Needs the interface (`_ui_back`)."""
    import addon_utils
    names = [name for name in ADDONS_UI if addon_utils.check(name)[1]]
    for name in names:
        # Not `default_set`: the preferences stay as they are, they may be saved by a person.
        addon_utils.disable(name)
        _handlers_drop(name)
    return names


def _handlers_drop(name):
    """Handlers that an add-on leaves behind when disabled (the pose library forgets its own)."""
    for attribute in dir(bpy.app.handlers):
        handlers = getattr(bpy.app.handlers, attribute)
        if not isinstance(handlers, list):
            continue
        for function in list(handlers):
            module = getattr(function, "__module__", None) or ""
            if module == name or module.startswith(name + "."):
                handlers.remove(function)


def _with_ui(function, keep=False, then=None):
    """`function` runs with the interface back, then `then` (still with it)."""
    @functools.wraps(function)
    def wrapper(*args, **kwargs):
        with _ui_back(keep):
            result = function(*args, **kwargs)
            if then is not None:
                then()
            return result
    wrapper.noui = True
    return wrapper


# -----------------------------------------------------------------------------
# Hooks

@bpy.app.handlers.persistent
def _load_post(*_args):
    # Scripts of a file or an app template could register classes. Never raise from a handler.
    try:
        if _ui_users == 0 and not _final:
            _ui_remove()
    except Exception as ex:
        print("noui: the interface could not be removed after loading:", ex)


def _exit():
    """Blender ends and disables every add-on: give them the interface they expect, once."""
    global _final
    _final = True
    _ui_restore()


def _install():
    global _installed
    if _installed:
        return
    _installed = True

    import addon_utils
    import atexit

    hooks = (
        ("enable", False, None),
        ("disable", False, None),
        # Sets the add-ons as the preferences say, after a reset to the factory settings: the
        # add-ons for people come back with the preferences and are disabled again.
        ("reset_all", False, _addons_off),
        # Comes before Blender ends or before `reset_all`: nothing to remove afterwards.
        ("disable_all", True, None),
    )
    for name, keep, then in hooks:
        function = getattr(addon_utils, name)
        if not getattr(function, "noui", False):
            setattr(addon_utils, name, _with_ui(function, keep=keep, then=then))

    bpy.app.handlers.load_post.append(_load_post)
    # Runs before the exit function of the `bpy` module, which disables the add-ons. Blender
    # started with `-b --python` disables them earlier, with `disable_all`, which keeps the
    # interface for what is unregistered after it.
    atexit.register(_exit)
