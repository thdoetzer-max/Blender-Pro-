# SPDX-License-Identifier: GPL-2.0-or-later

"""
A persistent Python session whose replies are sized for a language model.
"""

__all__ = (
    "Session",
    "fmt",
)

import ast
import contextlib
import difflib
import functools
import io
import itertools
import json
import math
import os
import random
import re
import sys
import time
import weakref

import bmesh
import bpy
import mathutils

from . import helpers
from . import stage

# Reply length cap, in characters.
LIMIT = 4000
# Items shown from any one container.
ITEMS = 50
# Names listed when nothing resembles a wrong one.
NAMES = 80
# Characters of the caller's own code repeated back in an error.
ECHO = 100
# Sources of earlier calls kept, for errors in functions they defined.
SOURCES = 500
# How alike two spellings must be to call one a slip of the other.
SURE = 0.75
# Seconds from which a reply says how long the call took.
SLOW = 2.0

# Progress lines the glTF add-on logs to stdout on every export, never the answer:
# `12:20:15 | INFO: Primitives created: 1` and `INFO Draco is available, use library at <long path>`.
# Kept this narrow on purpose, a looser pattern would also swallow what the caller prints.
_LOG_LINE = re.compile(
    r"^(?:\d\d:\d\d:\d\d \| (?:INFO|DEBUG): .*|INFO \w+ is available, use library at .*)\n?",
    re.MULTILINE,
)
_MATH_TYPES = (mathutils.Vector, mathutils.Color, mathutils.Euler, mathutils.Quaternion)
_RNA_CONTAINERS = (bpy.types.bpy_prop_collection, bpy.types.bpy_prop_array)
_RNA_TYPES = (bpy.types.bpy_struct, *_RNA_CONTAINERS)
_FAILED = object()


# -----------------------------------------------------------------------------
# Compact formatting

def _float(value):
    text = ("%.4f" % value).rstrip("0").rstrip(".")
    return "0" if text in {"-0", ""} else text


def _join(items, total, depth):
    parts = [fmt(item, depth + 1) for item in items]
    if total > len(parts):
        parts.append("+%d more" % (total - len(parts)))
    return ", ".join(parts)


def _head(value):
    """The first ``ITEMS`` items of a container, and its length."""
    total = len(value)
    if total <= ITEMS:
        return value, total
    return [item for item, _ in zip(value, range(ITEMS))], total


def fmt(value, depth=0):
    """
    A short, unambiguous text for ``value``.

    Floats are rounded, vectors lose their type name, data-blocks print as ``Type"name"``
    and long containers are cut after ``ITEMS`` items.
    """
    if isinstance(value, str):
        return value if depth == 0 else repr(value)
    if isinstance(value, float):
        return _float(value)
    if value is None or isinstance(value, (bool, int)):
        return repr(value)
    if depth > 4:
        return "..."
    if isinstance(value, _MATH_TYPES):
        return "(" + ", ".join(_float(x) for x in value) + ")"
    if isinstance(value, mathutils.Matrix):
        return "[" + ", ".join(fmt(row, depth + 1) for row in value) + "]"
    if isinstance(value, bpy.types.bpy_struct):
        name = getattr(value, "name", None)
        kind = type(value).__name__
        return '%s"%s"' % (kind, name) if isinstance(name, str) else "<%s>" % kind
    if isinstance(value, bpy.types.bpy_prop_collection):
        items, total = _head(value)
        return "[" + _join(items, total, depth) + "]"
    if isinstance(value, bpy.types.bpy_prop_array):
        items, total = _head(value)
        return "(" + _join(items, total, depth) + ")"
    if isinstance(value, dict):
        keys, total = _head(list(value))
        parts = ["%s: %s" % (fmt(key, depth + 1), fmt(value[key], depth + 1)) for key in keys]
        if total > len(parts):
            parts.append("+%d more" % (total - len(parts)))
        return "{" + ", ".join(parts) + "}"
    if isinstance(value, (list, tuple, set, frozenset)):
        opening, closing = ("[", "]") if isinstance(value, list) else ("(", ")") if isinstance(value, tuple) else "{}"
        items, total = _head(sorted(value, key=repr) if isinstance(value, (set, frozenset)) else value)
        return opening + _join(items, total, depth) + closing
    return repr(value)


def _names(names, sign):
    if len(names) > 10:
        # A rebuilt scene: ten names out of hundreds tell nothing.
        return "%s%d objects" % (sign, len(names))
    return " ".join(sign + name for name in sorted(names))


def _echo(text):
    text = " ".join(text.split())
    return text if len(text) <= ECHO else text[:ECHO] + "..."


# -----------------------------------------------------------------------------
# Errors that prevent the retry
#
# A wrong guess costs a whole round. Wherever the valid alternatives can be worked out,
# the reply carries them, so the next attempt is the right one.

def _alike(wrong, candidates, cutoff):
    """Candidates that contain ``wrong`` or are contained in it, then those spelled like it."""
    low = wrong.lower()
    contained = [c for c in candidates if len(low) >= 3 and (low in c.lower() or c.lower() in low)]
    similar = [c for c in difflib.get_close_matches(wrong, candidates, n=6, cutoff=cutoff) if c not in contained]
    return contained, (contained + similar)[:6]


def _slip(wrong, name):
    return difflib.SequenceMatcher(None, wrong.lower(), name.lower()).ratio() >= SURE


def _suggest(wrong, candidates):
    candidates = sorted({str(c) for c in candidates if not str(c).startswith("_")} - {"bl_rna", "rna_type"})
    if not candidates:
        return ""
    contained, near = _alike(wrong, candidates, 0.6)
    # Names that start the same way come first in whatever else is listed.
    prefix = wrong.split("_")[0]
    others = sorted((c for c in candidates if c not in near), key=lambda c: not c.startswith(prefix))
    if near:
        text = "did you mean: " + ", ".join(near)
        # A mere resemblance can be a wrong lead (`use_ssr` resembles `use_shadows`, the
        # successor is `use_raytracing`), so then show the names of the same family too.
        family = [c for c in others if c.startswith(prefix)][:12]
        if family and not (contained or _slip(wrong, near[0])):
            text += "; also: " + ", ".join(family)
        return text
    text = "available: " + ", ".join(others[:NAMES])
    if len(others) > NAMES:
        text += ", +%d more" % (len(others) - NAMES)
    return text


def _rna_names(type_name):
    rna = getattr(getattr(bpy.types, type_name, None), "bl_rna", None)
    if rna is None:
        return ()
    return (*rna.properties.keys(), *rna.functions.keys())


def _context_line():
    context = bpy.context
    active = getattr(context, "active_object", None)
    return "context: mode=%s active=%s selected=%d" % (
        context.mode,
        active.name if active else None,
        len(getattr(context, "selected_objects", None) or ()),
    )


def _parse(span):
    try:
        return ast.parse(span, mode="eval").body
    except SyntaxError:
        return None


def _pure(node):
    """Names, attributes and constant subscripts only: reading it again cannot change anything."""
    if isinstance(node, ast.Name):
        return True
    if isinstance(node, ast.Attribute):
        return _pure(node.value)
    if isinstance(node, ast.Subscript):
        return isinstance(node.slice, ast.Constant) and _pure(node.value)
    return False


def _evaluate(node, frame):
    """The value of ``node`` where the error happened, so local names mean what they meant there."""
    if frame is None or not _pure(node):
        return _FAILED
    try:
        return eval(compile(ast.Expression(node), "<hint>", "eval"), frame.f_globals, frame.f_locals)
    except Exception:
        return _FAILED


def _shorten_enum(message):
    """
    Blender lists every valid value of an enum, 83 of them for a modifier type.

    When the wrong value is a slip of the pen, name the one it resembles instead. Otherwise the
    list stays: it holds the answer, and a short reply without the answer costs another round.
    """
    match = re.search(r'enum "(.*?)" not found in \((.*)\)', message, re.DOTALL)
    if not match:
        return message
    items = re.findall(r"'([^']*)'", match.group(2))
    if len(items) <= 12:
        return message
    wrong = match.group(1)
    near = [item for item in difflib.get_close_matches(wrong, items, n=3, cutoff=SURE) if _slip(wrong, item)]
    if not near:
        return message
    # A short word can resemble one value and be part of others (`MESH`: `REMESH`, and
    # `MESH_DEFORM`). Name them all, the caller knows which it meant.
    low = wrong.lower()
    near += [item for item in items if item not in near and len(low) >= 3 and low in item.lower()][:10]
    return '%senum "%s" not found, did you mean: %s' % (message[:match.start()], wrong, ", ".join(near))


def _hint(exc, span, frame):
    message = str(exc)
    # The expression that failed, parsed again so the object it was applied to can be asked.
    node = _parse(span)
    if isinstance(exc, AttributeError):
        # An operator that does not exist.
        match = re.search(r"bpy\.ops\.(\w+)\.(\w+)", message)
        if match:
            group, name = match.groups()
            if group in dir(bpy.ops):
                return _suggest(name, dir(getattr(bpy.ops, group)))
            return _suggest(group, dir(bpy.ops))
        if isinstance(node, ast.Attribute):
            owner = _evaluate(node.value, frame)
            if owner is not _FAILED:
                return _suggest(node.attr, dir(owner))
        name = getattr(exc, "name", None)
        owner = getattr(exc, "obj", None)
        if name and owner is not None:
            return _suggest(name, dir(owner))
        # A Blender struct reached through a call: only the type's name is known.
        match = re.search(r"'(\w+)' object has no attribute '(\w+)'", message)
        if match:
            return _suggest(match.group(2), _rna_names(match.group(1)))
    elif isinstance(exc, KeyError):
        if isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Constant):
            keys = getattr(_evaluate(node.value, frame), "keys", None)
            if callable(keys):
                return _suggest(str(node.slice.value), keys())
        match = re.search(r'key "(.*?)" not found', message)
        if match:
            names = set()
            for attr in ("objects", "materials", "collections", "meshes", "node_groups", "images", "scenes"):
                names.update(getattr(bpy.data, attr).keys())
            return _suggest(match.group(1), names) if names else ""
    elif isinstance(exc, TypeError):
        if "slice steps not supported" in message:
            # `mesh.vertices[::10]`: Blender's collections take a slice, but not every n-th.
            return "use list(x)[::n], or for all values at once: a = np.empty(len(x) * 3, dtype=np.float32); x.foreach_get('co', a)"
        # A wrong argument name. (A wrong enum value already has its valid values in the message.)
        if "operator properties" in message and "unrecognized" in message and isinstance(node, ast.Call):
            operator = _evaluate(node.func, frame)
            if hasattr(operator, "idname_py"):
                signature = helpers.doc(operator).split("\n", 1)[0]
                if len(signature) <= 500:
                    return signature
                match = re.search(r'keyword "(\w+)" unrecognized', message)
                if match:
                    return _suggest(match.group(1), operator.get_rna_type().properties.keys())
    elif isinstance(exc, RuntimeError) and "poll() failed" in message:
        return _context_line()
    return ""


# -----------------------------------------------------------------------------
# Cancelled operators
#
# An operator that cannot do its job returns {'CANCELLED'} and says nothing. Unless it was
# the last line, the caller never learns of it. So operator calls written as statements are
# routed through a check.

_WATCH = "__watch"
_SHOW = "__show"


def _is_operator_call(node):
    """``bpy.ops.mesh.x(...)``: an attribute chain that passes through ``ops``."""
    func = node.func
    while isinstance(func, ast.Attribute):
        if func.attr == "ops":
            return True
        func = func.value
    return isinstance(func, ast.Name) and func.id == "ops"


class _Watch(ast.NodeTransformer):
    def __init__(self, code, filename):
        self._code = code
        self._filename = filename
        self._depth = 0

    def generic_visit(self, node):
        self._depth += 1
        try:
            return super().generic_visit(node)
        finally:
            self._depth -= 1

    def visit_Expr(self, node):
        call = node.value
        if not isinstance(call, ast.Call):
            return node
        # Only operators: wrapping every call statement would slow plain loops for nothing.
        if not _is_operator_call(call):
            # A call on a line of its own, outside any loop or function, that returns text:
            # `doc(x)` or `scene()` in the middle of the code. It was written to be read.
            if self._depth == 1:
                node.value = ast.copy_location(
                    ast.Call(func=ast.Name(_SHOW, ast.Load()), args=[call], keywords=[]), call)
            return node
        text = _echo(ast.get_source_segment(self._code, call) or "")
        node.value = ast.copy_location(ast.Call(
            func=ast.Name(_WATCH, ast.Load()),
            # The text travels with the call: a function may run long after the code that
            # defined it is gone.
            args=[call, ast.Constant(self._filename), ast.Constant(call.lineno), ast.Constant(text)],
            keywords=[],
        ), call)
        return node


def _is_cancelled(value):
    return isinstance(value, set) and 'CANCELLED' in value


def _show(value):
    if isinstance(value, str):
        print(value)
    return value


# -----------------------------------------------------------------------------
# Session

_sessions = weakref.WeakSet()


@bpy.app.handlers.persistent
def _on_load_pre(*_args):
    for session in _sessions:
        session._drop_blender_references()


def _holds_blender_data(value):
    if isinstance(value, _RNA_TYPES):
        return True
    if isinstance(value, (list, tuple, set, frozenset)):
        return any(isinstance(item, _RNA_TYPES) for item in value)
    if isinstance(value, dict):
        return any(isinstance(item, _RNA_TYPES) for item in value.values())
    return False


class Session:
    """
    Runs code in one namespace that persists between calls.

    :param limit: Reply length cap, in characters.
    :type limit: int
    :param log: File that gets two JSON lines per call: the code before it runs, then the
       reply, the time it took and whether it failed. A call that takes Blender down leaves
       the first line only. This is the record of how a model actually used the session,
       which is what this module is tuned by. Default: the ``BLENDER_AI_LOG`` environment variable.
    :type log: str | None
    """

    def __init__(self, limit=LIMIT, log=None):
        import numpy

        self.limit = limit
        self.log = log or os.environ.get("BLENDER_AI_LOG")
        self._images = []
        self._cancelled = {}
        self._dropped = None
        self._count = 0
        # Every call compiles under its own file name, mapped to its source lines here. A
        # function can fail many calls after the one that defined it, and the error must
        # then quote that code, not whatever stands on the same line number now.
        self._sources = {}
        self.ns = {
            "__name__": "__main__",
            _WATCH: self._watch,
            _SHOW: _show,
            "bpy": bpy,
            "C": bpy.context,
            "D": bpy.data,
            "bmesh": bmesh,
            "Vector": mathutils.Vector,
            "Matrix": mathutils.Matrix,
            "Euler": mathutils.Euler,
            "Quaternion": mathutils.Quaternion,
            "Color": mathutils.Color,
            "radians": math.radians,
            "degrees": math.degrees,
            # Modules a script reaches for without thinking. A forgotten import is a wasted round.
            "math": math,
            "os": os,
            "sys": sys,
            "re": re,
            "json": json,
            "time": time,
            "random": random,
            "itertools": itertools,
            "np": numpy,
            "scene": helpers.scene,
            "look": self._look_function(),
            "doc": helpers.doc,
            "add": helpers.add,
            "select": helpers.select,
            "material": helpers.material,
            "aim": helpers.aim,
            "fcurves": helpers.fcurves,
            "load": stage.load,
            "sky": stage.sky,
            "animate": stage.animate,
            "render": stage.render,
        }
        self._builtin = dict(self.ns)
        _sessions.add(self)
        if _on_load_pre not in bpy.app.handlers.load_pre:
            bpy.app.handlers.load_pre.append(_on_load_pre)

    def _look_function(self):
        # `wraps` so that `doc(look)` describes the real thing.
        @functools.wraps(helpers.look)
        def look(view="cam", *args, **kwargs):
            # The picture travels beside the reply text, not inside it.
            self._images.append(helpers.look(view, *args, **kwargs))
            frame = kwargs.get("frame", args[4] if len(args) > 4 else None)
            kind, rows = helpers.look_layout(view, frame)
            if len(rows) > 1 or len(rows[0]) > 1:
                # Which tile is which costs a line of text, not a label drawn into every tile.
                print("%s: %s" % (kind, " / ".join(" ".join(row) for row in rows)))
            if helpers.look_note:
                print(helpers.look_note)
        return look

    def _watch(self, value, filename, lineno, text):
        # Clearing a selection that is already empty also counts as cancelled. It is the
        # usual first line before selecting something, and not worth a warning.
        if _is_cancelled(value) and ".select_all(" not in text:
            self._cancelled.setdefault((filename, lineno, text))
        return value

    def _drop_blender_references(self):
        # Loading a file frees every data-block. A variable still pointing at one
        # would crash Blender on its next use, so forget those variables instead.
        dropped = [
            name for name, value in self.ns.items()
            if _holds_blender_data(value) and value is not self._builtin.get(name)
        ]
        for name in dropped:
            # A ready-made name the script reused, `scene = C.scene` being the usual one,
            # gets its helper back.
            if name in self._builtin:
                self.ns[name] = self._builtin[name]
            else:
                del self.ns[name]
        self._dropped = dropped

    # Describing a failure.

    def _failing_expression(self, exc):
        """
        The innermost expression of the session's own code that failed.

        :return: Its file name, line number, text, function name and frame; or None.
        """
        found = None
        tb = exc.__traceback__
        while tb is not None:
            if tb.tb_frame.f_code.co_filename in self._sources:
                found = tb
            tb = tb.tb_next
        if found is None:
            return None
        code = found.tb_frame.f_code
        lineno, end_lineno, start, end = next(
            itertools.islice(code.co_positions(), found.tb_lasti // 2, None), (None,) * 4)
        lines = self._sources[code.co_filename]
        if lineno is None or not 0 < lineno <= len(lines):
            return None
        line = lines[lineno - 1]
        if start is None:
            span = line
        else:
            # Columns are counted in UTF-8 bytes.
            span = line.encode("utf-8")[start:end if end_lineno == lineno else None].decode("utf-8", "replace")
        return code.co_filename, lineno, span.strip(), code.co_name, found.tb_frame

    def _where(self, filename, lineno, span, function, current):
        if not span:
            return ""
        if filename != current:
            # Code from an earlier call: its line numbers mean nothing to the caller now.
            return "in %s(): %s" % (function, _echo(span))
        lines = self._sources[filename]
        if len(lines) == 1:
            # The caller knows the one line it sent; only say which part of it.
            return "" if span == lines[0].strip() else "at: " + _echo(span)
        return "line %d: %s" % (lineno, _echo(span))

    def _error_text(self, exc, current):
        if isinstance(exc, SyntaxError):
            parts = ["SyntaxError: %s" % exc.msg]
            if exc.filename == current and exc.lineno:
                parts.append(self._where(current, exc.lineno, (exc.text or "").strip(), "", current))
            return "\n".join(filter(None, parts))
        parts = ["%s: %s" % (type(exc).__name__, _shorten_enum(str(exc).strip()))]
        failing = self._failing_expression(exc)
        if failing is not None:
            filename, lineno, span, function, frame = failing
            parts.append(self._where(filename, lineno, span, function, current))
            try:
                parts.append(_hint(exc, span, frame))
            except Exception:
                # A hint is a bonus, never a second failure.
                pass
        return "\n".join(filter(None, parts))

    def _cancelled_text(self, current):
        several = len(self._sources[current]) > 1
        parts = []
        for filename, lineno, text in list(self._cancelled)[:3]:
            here = "line %d " % lineno if several and filename == current else ""
            parts.append("%scancelled: %s" % (here, text))
        if len(self._cancelled) > 3:
            parts.append("+%d more cancelled" % (len(self._cancelled) - 3))
        # Nearly always the reason: nothing selected, no active object, or the wrong mode.
        parts.append(_context_line())
        return "\n".join(parts)

    def run(self, code):
        """
        Run ``code`` and describe what happened.

        :param code: Python source. If it ends in an expression, its value is part of the reply.
        :type code: str
        :return: The reply text, the paths of images made by ``look()``, and whether the code failed.
        :rtype: tuple[str, list[str], bool]
        """
        started = time.perf_counter()
        # A byte order mark that an editor or Windows wrote before the code: no SyntaxError for it.
        code = code.removeprefix("\ufeff")
        # Written before running: the calls most worth reading are those that never return.
        self._log(n=self._count + 1, code=code)
        text, images, failed = self._run(code)
        seconds = time.perf_counter() - started
        if seconds >= SLOW:
            # How long a slow call took is the first thing wanted before repeating it or
            # scaling it up, and otherwise costs timing code around every such call.
            text = "%s%s(%.1fs)" % (text, " " if text == "ok" else "\n" if text else "", seconds)
        self._log(n=self._count, seconds=round(seconds, 3), failed=failed, reply=text, images=images)
        return text, images, failed

    def _log(self, **record):
        if not self.log:
            return
        # A lone surrogate in the code or the reply would raise here and fail the call.
        with contextlib.suppress(OSError), open(self.log, "a", encoding="utf-8",
                                               errors="backslashreplace") as fh:
            fh.write(json.dumps({"pid": os.getpid(), **record}, ensure_ascii=False) + "\n")

    def _run(self, code):
        self._images = []
        self._cancelled = {}
        self._dropped = None
        self._count += 1
        filename = "<ai-%d>" % self._count
        self._sources[filename] = code.splitlines() or [""]
        while len(self._sources) > SOURCES:
            del self._sources[next(iter(self._sources))]
        objects_before = set(bpy.data.objects.keys())
        printed = io.StringIO()
        shown = None
        error = None
        try:
            tree = ast.parse(code, filename)
            last = None
            if tree.body and isinstance(tree.body[-1], ast.Expr):
                last = tree.body.pop().value
            tree = ast.fix_missing_locations(_Watch(code, filename).visit(tree))
            # What the code writes to stderr, its warnings included, is part of the reply too:
            # under `serve` nobody else reads Blender's stderr.
            with contextlib.redirect_stdout(printed), contextlib.redirect_stderr(printed):
                exec(compile(tree, filename, "exec"), self.ns)
                if last is not None:
                    value = eval(compile(ast.Expression(last), filename, "eval"), self.ns)
                    if _is_cancelled(value):
                        text = _echo(ast.get_source_segment(code, last) or "")
                        self._cancelled.setdefault((filename, last.lineno, text))
                    # A finished operator is the normal case, say nothing.
                    elif value is not None and not (isinstance(value, set) and value == {'FINISHED'}):
                        # Inside the guard: formatting reads the value, which fails for removed data.
                        shown = fmt(value)
        except Exception as ex:
            error = self._error_text(ex, filename)

        parts = []
        text = _LOG_LINE.sub("", printed.getvalue()).strip()
        if text:
            parts.append(text)
        if shown is not None:
            parts.append(shown)
        if error:
            parts.append(error)
        if self._cancelled:
            parts.append(self._cancelled_text(filename))

        if self._dropped is not None:
            note = "(file loaded"
            if self._dropped:
                note += ", variables dropped: " + ", ".join(self._dropped)
            parts.append(note + ")")
        else:
            objects_after = set(bpy.data.objects.keys())
            delta = " ".join(filter(None, (
                _names(objects_after - objects_before, "+"),
                _names(objects_before - objects_after, "-"),
            )))
            if delta:
                parts.append(delta)

        text = "\n".join(parts)
        if len(text) > self.limit:
            text = "%s\n...(+%d characters cut)" % (text[:self.limit], len(text) - self.limit)
        if not text and not self._images:
            text = "ok"
        return text, self._images, error is not None
