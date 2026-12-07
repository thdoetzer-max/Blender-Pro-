# SPDX-FileCopyrightText: 2026 Blender Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later

"""
Bringing things into a scene and getting a film out of it: :func:`load`, :func:`sky`,
:func:`animate` and :func:`render`.

Each replaces a script that was written by hand, and got wrong at least once, while
rebuilding one scene from a car model, scanned trees, photographed textures and a
photographed sky:

- Parts of an appended model stood in the wrong place, because a control rig that was not
  appended held them there.
- The sky's sun was found by scanning its pixels, and turned with a formula that had to
  be checked against a rendered shadow.
- New keys were set on a camera whose old keys, one per frame, were still in the curve.
- The film took 25 minutes, far longer than one call may block.
"""

__all__ = (
    "animate",
    "load",
    "render",
    "sky",
)

import ctypes
import fnmatch
import json
import math
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import traceback

import bpy
from mathutils import Vector

from . import helpers

# -----------------------------------------------------------------------------
# load()

# The kinds of data a model asks for by name, in the order a listing shows them.
_KINDS = (
    "objects", "collections", "materials", "node_groups", "meshes", "worlds", "actions",
    "images", "cameras", "lights", "curves", "textures",
)
_NAMES = 40


def _brief(names, cap=_NAMES):
    names = list(names)
    return ", ".join(names[:cap]) + (" +%d" % (len(names) - cap) if len(names) > cap else "")


def _matching(have, patterns):
    return [name for name in have if any(fnmatch.fnmatchcase(name, pattern) for pattern in patterns)]


def _missing_images(images):
    return [
        image.name for image in images
        if image.source in {'FILE', 'SEQUENCE', 'MOVIE'} and image.packed_file is None and image.filepath
        and not os.path.exists(bpy.path.abspath(image.filepath, library=image.library))
    ]


def _depth(ob):
    depth = 0
    while ob.parent is not None:
        ob = ob.parent
        depth += 1
    return depth


def load(path, names=None, kind="objects", skip=(), link=True, pose=False):
    """
    List what a .blend file holds, or append things from it. Nothing in the file is run.

    ``load(path)`` returns the names in the file, by kind. ``load(path, names)`` appends, and
    prints what a script has to know about the result: objects that are only the source of
    an instanced collection (they are not put in the scene), objects held in place by
    constraints or animation, and image files that are missing.

    :param path: The .blend file.
    :type path: str
    :param names: A name or several. ``*`` and ``?`` match any text: ``"*"`` is everything
       of the kind, ``"Tire*"`` every name that starts so.
    :type names: str | Sequence[str] | None
    :param kind: ``objects``, ``collections``, ``materials``, ``node_groups``, ``meshes``,
       ``worlds``, ``actions``, ``images`` and so on.
    :type kind: str
    :param skip: Names, or patterns, to leave out.
    :type skip: str | Sequence[str]
    :param link: Put appended objects and collections in the scene. Without it they only
       exist as data, for instance to give their mesh to objects of your own.
    :type link: bool
    :param pose: Keep each object where it stands now, and remove its constraints and
       animation. For a model that comes with a control rig you leave behind: without the
       rig in the scene, the parts it holds are no longer where the file shows them.
    :type pose: bool
    :return: The listing, or the appended data-blocks in the file's order.
    :rtype: str | list[:class:`bpy.types.ID`]
    """
    path = bpy.path.abspath(path)
    if not os.path.isfile(path):
        raise FileNotFoundError("no file %r" % path)
    if names is None:
        with bpy.data.libraries.load(path) as (source, _target):
            lines = [
                "%s %d: %s" % (name, len(getattr(source, name)), _brief(getattr(source, name)))
                for name in _KINDS if getattr(source, name, None)
            ]
        return "\n".join(lines) or "nothing to load in this file"

    patterns = [names] if isinstance(names, str) else list(names)
    skips = [skip] if isinstance(skip, str) else list(skip)
    images_before = set(bpy.data.images)
    with bpy.data.libraries.load(path) as (source, target):
        if not hasattr(source, kind):
            raise ValueError("kind %r not found in %s" % (kind, list(_KINDS)))
        have = list(getattr(source, kind))
        unknown = [pattern for pattern in patterns if not _matching(have, [pattern])]
        if unknown:
            raise KeyError("%s %s not in %s, which has: %s" % (kind, unknown, os.path.basename(path), _brief(have)))
        left_out = set(_matching(have, skips))
        setattr(target, kind, [name for name in _matching(have, patterns) if name not in left_out])
    loaded = [block for block in getattr(target, kind) if block is not None]
    sc = bpy.context.scene

    if kind == "collections" and link:
        for collection in loaded:
            sc.collection.children.link(collection)
    if kind == "objects":
        # An object that only exists to be instanced belongs to its collection, not to the scene.
        sources = {
            member for ob in loaded if ob.instance_collection is not None
            for member in ob.instance_collection.all_objects
        }
        placed = [ob for ob in loaded if ob not in sources]
        if link:
            into = bpy.context.collection or sc.collection
            for ob in placed:
                into.objects.link(ob)
        notes = ["loaded %d objects" % len(loaded)]
        if sources & set(loaded):
            notes.append("not put in the scene, they are what the instances show: %s" % _brief(
                ob.name for ob in loaded if ob in sources))
        outside = sorted({ob.parent.name for ob in placed if ob.parent is not None and ob.parent not in loaded})
        if outside:
            notes.append("parents that came along without being asked for, not in the scene: %s" % _brief(outside))
        held = [ob for ob in placed if ob.constraints or (ob.animation_data and (
            ob.animation_data.action or ob.animation_data.drivers))]
        if held and pose and link:
            # What holds them is evaluated once more, then let go.
            bpy.context.view_layer.update()
            depsgraph = bpy.context.evaluated_depsgraph_get()
            world = {ob: ob.evaluated_get(depsgraph).matrix_world.copy() for ob in held}
            for ob in held:
                ob.animation_data_clear()
                for constraint in list(ob.constraints):
                    ob.constraints.remove(constraint)
            for ob in sorted(held, key=_depth):
                ob.matrix_world = world[ob]
                bpy.context.view_layer.update()
            notes.append("kept in place, constraints and animation removed: %s" % _brief(ob.name for ob in held))
        elif held:
            notes.append("held by constraints or animation (pose=True keeps them in place without): %s" % _brief(
                "%s (%s)" % (ob.name, ", ".join([c.type for c in ob.constraints] or ["animation"])) for ob in held))
        gone = _missing_images(set(bpy.data.images) - images_before)
        if gone:
            notes.append("image files missing: %s" % _brief(gone))
        print("\n".join(notes))
    return loaded


# -----------------------------------------------------------------------------
# sky()

def _sun_in_picture(image):
    """
    Where the sun stands in an equirectangular picture.

    :return: Azimuth (from +X towards +Y) and elevation in radians as the picture comes,
       or None when nothing in it stands out as a sun.
    """
    import numpy as np

    # A copy scaled down: the full picture is hundreds of megabytes as numbers, and the
    # sun is still several pixels wide at this size.
    probe = image.copy()
    try:
        width = min(image.size[0], 2048)
        height = max(width // 2, 1)
        probe.scale(width, height)
        pixels = np.empty(width * height * 4, dtype=np.float32)
        probe.pixels.foreach_get(pixels)
    finally:
        bpy.data.images.remove(probe)
    light = pixels.reshape(height, width, 4)[:, :, :3] @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
    y, x = np.unravel_index(int(np.argmax(light)), light.shape)
    if light[y, x] < 30.0 * max(float(np.median(light)), 1e-6):
        return None
    # The picture's middle column is what lies along +X, a quarter to its left what lies
    # along +Y; rows run bottom to top. (Checked against rendered shadows, see the tests.)
    return (0.5 - (x + 0.5) / width) * math.tau, ((y + 0.5) / height - 0.5) * math.pi


def sky(image=None, sun=None, elevation=None, strength=None):
    """
    Light the scene with a sky, and put its sun where you want it.

    With ``image``, a photographed sky (an equirectangular .hdr or .exr) is the world: it
    lights the scene, casts the sun's shadows and shows behind it. (EEVEE can lose or
    misplace that shadow in an orthographic view from above; CYCLES does not.) Without, the sky is
    computed, and a sun lamp named ``Sun`` stands where the sky has its sun. (The computed
    sky's own sun disc is off, or the sun's light would arrive twice.)

    :param image: Path of the picture, or None for a computed sky.
    :type image: str | None
    :param sun: Where the sun stands, seen from the scene: a direction ``(x, y)`` on the
       ground. ``(1, 1)`` puts it over +X +Y, and shadows fall towards -X -Y. Default: as
       the picture has it; for a computed sky ``(-1, -1)``.
    :type sun: Sequence[float] | None
    :param elevation: Degrees above the horizon, for a computed sky. Default 35. A picture's
       sun is as high as it was photographed.
    :type elevation: float | None
    :param strength: Brightness of the sky. Default 1 for a picture, 0.3 for a computed sky.
    :type strength: float | None
    :return: The sun's azimuth and elevation in degrees. Azimuth turns from +X towards +Y.
       None for a picture without a distinct sun.
    :rtype: tuple[float, float] | None
    """
    sc = bpy.context.scene
    world = bpy.data.worlds.new("Sky")
    world.use_nodes = True
    if hasattr(world, "use_sun_shadow"):
        # EEVEE takes the sun out of a sky picture as a light of its own. Let it cast shadows.
        world.use_sun_shadow = True
    tree = world.node_tree
    tree.nodes.clear()
    background = tree.nodes.new("ShaderNodeBackground")
    output = tree.nodes.new("ShaderNodeOutputWorld")
    tree.links.new(background.outputs[0], output.inputs[0])
    wanted = None if sun is None else math.atan2(sun[1], sun[0])

    if image is not None:
        picture = bpy.data.images.load(bpy.path.abspath(image), check_existing=True)
        found = _sun_in_picture(picture)
        texture = tree.nodes.new("ShaderNodeTexEnvironment")
        texture.image = picture
        mapping = tree.nodes.new("ShaderNodeMapping")
        coordinates = tree.nodes.new("ShaderNodeTexCoord")
        tree.links.new(coordinates.outputs["Generated"], mapping.inputs["Vector"])
        tree.links.new(mapping.outputs["Vector"], texture.inputs["Vector"])
        tree.links.new(texture.outputs["Color"], background.inputs["Color"])
        background.inputs["Strength"].default_value = 1.0 if strength is None else strength
        sc.world = world
        if found is None:
            print("sky: no distinct sun in this picture, left as it is")
            return None
        azimuth, height = found
        if wanted is not None:
            # Turning the lookup one way turns the picture the other.
            mapping.inputs["Rotation"].default_value = (0.0, 0.0, azimuth - wanted)
            azimuth = wanted
    else:
        azimuth = math.atan2(-1.0, -1.0) if wanted is None else wanted
        height = math.radians(35.0 if elevation is None else elevation)
        texture = tree.nodes.new("ShaderNodeTexSky")
        if hasattr(texture, "sun_disc"):
            texture.sun_disc = False
        texture.sun_elevation = height
        # The sky texture counts its sun's turn from -Y towards -X.
        texture.sun_rotation = _sky_rotation(azimuth)
        tree.links.new(texture.outputs["Color"], background.inputs["Color"])
        background.inputs["Strength"].default_value = 0.3 if strength is None else strength
        sc.world = world
        lamp = bpy.data.objects.get("Sun")
        if lamp is None or lamp.type != 'LIGHT' or lamp.data.type != 'SUN':
            lamp = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", 'SUN'))
            sc.collection.objects.link(lamp)
            lamp.data.energy = 9.0
            lamp.data.color = (1.0, 0.92, 0.82)
            lamp.data.angle = math.radians(1.0)
        towards_sun = Vector((math.cos(azimuth) * math.cos(height), math.sin(azimuth) * math.cos(height), math.sin(height)))
        # A lamp shines along its -Z.
        lamp.rotation_mode = 'XYZ'
        lamp.rotation_euler = towards_sun.to_track_quat('Z', 'Y').to_euler()
    result = (round(math.degrees(azimuth), 1), round(math.degrees(height), 1))
    print("sky: sun at azimuth %g, elevation %g; shadows fall towards (%.2f, %.2f)" % (
        *result, -math.cos(azimuth), -math.sin(azimuth)))
    return result


def _sky_rotation(azimuth):
    """The sky texture's ``sun_rotation`` that puts its sun at ``azimuth`` (from +X towards +Y)."""
    return (math.pi / 2.0 - azimuth) % math.tau


# -----------------------------------------------------------------------------
# animate()

def _assign(target, path, value):
    if path.startswith('["') and path.endswith('"]'):
        target[path[2:-2]] = value
        return
    owner_path, _, attr = path.rpartition(".")
    owner = target.path_resolve(owner_path) if owner_path else target
    setattr(owner, attr, value)


def animate(target, path, keys, interpolation=None):
    """
    Give a property exactly these keys, replacing the ones it has.

    Keys that were there before are removed first. (Clearing an object's animation data and
    keying again does not do that: the new key can land in the old action, among its keys.)

    :param target: What owns the property: an object or its name, its data, a shape key,
       a modifier, a node socket.
    :param path: The property, as ``keyframe_insert`` takes it: ``"location"``, ``"lens"``,
       ``"value"``, ``"dof.aperture_fstop"``, ``'["my_property"]'``.
    :type path: str
    :param keys: ``{frame: value}``. A value is a number, or one per component.
    :type keys: dict[float, float | Sequence[float]]
    :param interpolation: ``LINEAR``, ``BEZIER`` or ``CONSTANT`` for every key. Default: as
       the preferences say, which is Bezier.
    :type interpolation: str | None
    :return: The property's curves.
    :rtype: list[:class:`bpy.types.FCurve`]
    """
    if isinstance(target, str):
        target = bpy.data.objects[target]
    if not keys:
        raise ValueError("no keys given")
    owner = target.id_data
    try:
        full = target.path_from_id(path)
    except ValueError:
        full = path
    # One key first: if the animation data was cleared, this is what binds the old action
    # again, and only then can its keys be seen and removed.
    first = min(keys)
    _assign(target, path, keys[first])
    target.keyframe_insert(path, frame=first)
    for curve in helpers.fcurves(owner):
        if curve.data_path == full:
            curve.keyframe_points.clear()
    for frame in sorted(keys):
        _assign(target, path, keys[frame])
        target.keyframe_insert(path, frame=frame)
    curves = [curve for curve in helpers.fcurves(owner) if curve.data_path == full]
    for curve in curves:
        if interpolation is not None:
            for point in curve.keyframe_points:
                point.interpolation = interpolation
        curve.update()
    # The property shows the value of the last key until the frame changes. Show this frame's.
    sc = bpy.context.scene
    now = sc.frame_current + sc.frame_subframe
    if len(curves) == 1 and not hasattr(keys[max(keys)], "__len__"):
        _assign(target, path, curves[0].evaluate(now))
    elif curves:
        value = list(keys[max(keys)])
        for curve in curves:
            if curve.array_index < len(value):
                value[curve.array_index] = curve.evaluate(now)
        _assign(target, path, value)
    return curves


# -----------------------------------------------------------------------------
# render()

_VIDEO = {".mp4": 'MPEG4', ".mkv": 'MKV', ".mov": 'QUICKTIME', ".webm": 'WEBM'}
_WORKER = "import sys, bl_ai.stage as stage; stage._work(sys.argv[sys.argv.index('--') + 1])"
_last_job = None


def _read(job_path):
    try:
        with open(job_path, encoding="utf-8") as file:
            return json.load(file)
    except (OSError, ValueError):
        return None


def _write(job_path, job):
    # Replaced in one step: the session may read it at any moment.
    temporary = job_path + ".part"
    with open(temporary, "w", encoding="utf-8") as file:
        json.dump(job, file)
    os.replace(temporary, job_path)


def _alive(pid):
    if not isinstance(pid, int):
        return False
    try:
        # A worker this session started and that has ended stays in the process table
        # until it is collected, and would still answer a signal.
        if os.waitpid(pid, os.WNOHANG)[0] == pid:
            return False
    except ChildProcessError:
        # Started by an earlier session.
        pass
    except OSError:
        return False
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def _stop(job_path):
    job = _read(job_path)
    if job is not None and job["state"] in {"rendering", "encoding"} and _alive(job.get("pid")):
        os.kill(job["pid"], signal.SIGTERM)
        for _ in range(50):
            if not _alive(job["pid"]):
                break
            time.sleep(0.1)


def _status(job_path):
    job = _read(job_path)
    if job is None:
        return "no render job at %s" % job_path
    done, total = job.get("done", 0), job["total"]
    state = job["state"]
    if state == "done":
        return "done: %s, %d frames in %d s%s; render(path, resume=False) renders it again" % (
            job["output"], total, job["seconds"], _each(job, ", "))
    if state == "failed":
        return ("failed after %d of %d frames: %s; render(path, resume=True) tries again from there, "
                "resume=False starts again\nlog: %s" % (done, total, job.get("error", "?"), job["log"]))
    if not _alive(job.get("pid")):
        return ("stopped after %d of %d frames, its process is gone; render(path, resume=True) goes on from there, "
                "resume=False starts again\nlog: %s" % (done, total, job["log"]))
    if state == "encoding":
        return "all %d frames rendered, writing %s" % (total, job["output"])
    rendered = job.get("rendered", 0)
    if not rendered:
        return "rendering %s: frame 1 of %d under way" % (job["output"], total)
    each = job["seconds"] / rendered
    return "rendering %s: %d of %d frames%s, about %d min left at this pace" % (
        job["output"], done, total, _each(job, ", "), math.ceil((total - done) * each / 60.0))


def _each(job, before):
    """The seconds one frame took, and how Cycles says it spent them."""
    rendered = job.get("rendered", 0)
    if not rendered:
        return ""
    text = "%s%.1f s each" % (before, job.get("render_seconds", job["seconds"]) / rendered)
    phases = job.get("phases")
    if phases:
        text += " (%.1f preparing, %.1f sampling, %.1f denoising)" % tuple(seconds / rendered for seconds in phases)
    return text


_PHASES = tuple(re.compile(pattern, re.MULTILINE) for pattern in (
    r"Total render time: ([\d.]+)",
    r"Render time \(without synchronization\): ([\d.]+)",
    r"Path Tracing\s+([\d.]+)\s+[\d.]+\s*$",
    r"Denoiser\s+([\d.]+)\s+[\d.]+\s*$",
))


def _phases(job):
    """Add to the job what Cycles logged about the frame it just rendered."""
    try:
        # Cycles writes through C's buffered output; the log has to be on disk to be read.
        ctypes.CDLL(None).fflush(None)
    except (OSError, TypeError, AttributeError):
        pass
    try:
        with open(job["log"], "rb") as file:
            file.seek(job.get("log_read", 0))
            text = file.read().decode("utf-8", "replace")
            job["log_read"] = file.tell()
    except OSError:
        return
    total, traced, sampling, denoising = (
        sum(float(number) for number in pattern.findall(text)) for pattern in _PHASES)
    if total:
        # Preparing: what changed since the last frame is loaded again, every mesh that
        # moved or changed shape and every smoke or fog object.
        seconds = job.setdefault("phases", [0.0, 0.0, 0.0])
        for index, value in enumerate((total - traced, sampling, denoising)):
            seconds[index] = round(seconds[index] + value, 2)


def render(path=None, frames=None, resume=None, stop=False):
    """
    Render the animation to a video file in the background, and tell how far it is.

    ``render(path)`` starts and returns at once. The work is done by a second Blender on a
    copy of the scene as it is now, so the session stays free, later changes do not get
    into the film, and the render goes on when the session ends. ``render()`` reports on the
    render started last. ``render(path)`` reports too when that file already has a render,
    running, stopped or finished, and starts nothing; so it is also how a new session asks.

    :param path: The video file: .mp4, .mkv, .mov or .webm. Its frames are kept beside it
       in ``<path>.frames`` until the next render to the same file.
    :type path: str | None
    :param frames: ``(first, last)`` or ``(first, last, step)``. Default: the scene's range.
    :type frames: Sequence[int] | None
    :param resume: When the file already has a render: False renders again from the scene
       as it is now. True goes on with one that stopped before its end, from the copy it was
       started with, and keeps the frames that exist. Left out, it is only reported.
    :type resume: bool | None
    :param stop: End the render that is running (for ``path``, or the one started last).
       Its frames stay, so ``resume=True`` can go on with it.
    :type stop: bool
    :return: One line on the state of the render. For CYCLES it splits a frame's seconds:
       preparing (loading what changed since the last frame: meshes that move or change
       shape, each smoke or fog object), sampling (grows with samples and picture size)
       and denoising.
    :rtype: str
    """
    global _last_job
    if path is None:
        if _last_job is None:
            raise ValueError("no render was started in this session; render(path) starts one")
        if stop:
            _stop(_last_job)
        return _status(_last_job)
    path = bpy.path.abspath(path)
    extension = os.path.splitext(path)[1].lower()
    if extension not in _VIDEO:
        raise ValueError("%r is not a video file name; use one of %s" % (os.path.basename(path), ", ".join(_VIDEO)))
    job_path = path + ".job.json"
    frames_dir = path + ".frames"
    if stop:
        _stop(job_path)
        return _status(job_path)
    old = _read(job_path)
    running = old is not None and old["state"] in {"rendering", "encoding"} and _alive(old.get("pid"))
    if old is not None and (resume is None or running):
        # Never start over unasked: the frames of a long render are deleted by that.
        _last_job = job_path
        return _status(job_path)

    sc = bpy.context.scene
    if resume:
        if old is None or not os.path.isfile(old["copy"]):
            raise ValueError("nothing to resume for %s: no stopped render with its scene copy" % path)
        job = old
    else:
        gone = _missing_images(image for image in bpy.data.images if image.users)
        if gone:
            raise FileNotFoundError("image files missing, the film would show pink: %s" % _brief(gone))
        if sc.camera is None:
            raise ValueError("the scene has no camera")
        first, last, step = (sc.frame_start, sc.frame_end, sc.frame_step) if frames is None else (*frames, 1)[:3]
        shutil.rmtree(frames_dir, ignore_errors=True)
        os.makedirs(frames_dir, exist_ok=True)
        # Beside the scene's own file when it has one, so that paths like `//textures` still lead there.
        folder = os.path.dirname(bpy.data.filepath) if bpy.data.filepath else os.path.dirname(path)
        copy = os.path.join(folder, ".%s.render.blend" % os.path.splitext(os.path.basename(path))[0])
        bpy.ops.wm.save_as_mainfile(filepath=copy, copy=True)
        job = {
            "output": path, "frames_dir": frames_dir, "copy": copy, "log": path + ".log",
            "frames": list(range(int(first), int(last) + 1, int(step))), "scene": sc.name,
            "cycles": sc.render.engine == 'CYCLES',
        }
    job.update(state="rendering", done=0, rendered=0, seconds=0.0, total=len(job["frames"]), error=None)
    for key in ("render_seconds", "phases", "log_read"):
        job.pop(key, None)
    _write(job_path, job)
    command = [bpy.app.binary_path, "--background", "--factory-startup"]
    if job.get("cycles"):
        # Cycles then logs how it spent each frame, which the report passes on.
        command.append("--debug-cycles")
    # A scene made in this session may run its drivers there as it does here.
    command.append("--enable-autoexec" if bpy.context.preferences.filepaths.use_scripts_auto_execute else "--disable-autoexec")
    command += [job["copy"], "--python-expr", _WORKER, "--", job_path]
    with open(job["log"], "w", encoding="utf-8") as log:
        # Its own session: it outlives this one, and a Ctrl-C here does not reach it.
        process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    job["pid"] = process.pid
    _write(job_path, job)
    _last_job = job_path
    return "started: %d frames to %s; render() tells how far it is" % (job["total"], path)


def _encode(job, sc):
    """Join the rendered frames into the video file, with the scene's frame rate."""
    source = sc.render
    film = bpy.data.scenes.new("bl_ai film")
    render_settings = film.render
    for attr in ("resolution_x", "resolution_y", "resolution_percentage", "fps", "fps_base"):
        setattr(render_settings, attr, getattr(source, attr))
    # The frames are finished pictures: no second pass through the view transform.
    film.view_settings.view_transform = 'Standard'
    film.view_settings.look = 'None'
    film.view_settings.exposure = 0.0
    film.view_settings.gamma = 1.0
    editor = film.sequence_editor_create()
    strips = editor.strips if hasattr(editor, "strips") else editor.sequences
    names = ["%06d.png" % frame for frame in job["frames"]]
    strip = strips.new_image("frames", os.path.join(job["frames_dir"], names[0]), 1, 1)
    for name in names[1:]:
        strip.elements.append(name)
    film.frame_start, film.frame_end = 1, len(names)
    image = render_settings.image_settings
    if hasattr(image, "media_type"):
        image.media_type = 'VIDEO'
    image.file_format = 'FFMPEG'
    render_settings.ffmpeg.format = _VIDEO[os.path.splitext(job["output"])[1].lower()]
    render_settings.ffmpeg.codec = 'WEBM' if render_settings.ffmpeg.format == 'WEBM' else 'H264'
    render_settings.ffmpeg.constant_rate_factor = 'HIGH'
    render_settings.ffmpeg.ffmpeg_preset = 'GOOD'
    render_settings.use_file_extension = False
    render_settings.filepath = job["output"]
    bpy.ops.render.render(animation=True, scene=film.name)


def _work(job_path):
    """The second Blender's part of :func:`render`: frames first, then the video."""
    job = _read(job_path)
    sc = bpy.data.scenes.get(job["scene"]) or bpy.context.scene
    try:
        render_settings = sc.render
        if render_settings.engine == 'CYCLES':
            # What stays the same from frame to frame is loaded once, not for every frame.
            render_settings.use_persistent_data = True
            if helpers.use_gpu():
                sc.cycles.device = 'GPU'
                if hasattr(sc.cycles, "denoising_use_gpu"):
                    # The frame is on the graphics card already: denoise it there.
                    sc.cycles.denoising_use_gpu = True
        image = render_settings.image_settings
        if hasattr(image, "media_type"):
            image.media_type = 'IMAGE'
        image.file_format = 'PNG'
        image.color_mode = 'RGB'
        image.color_depth = '8'
        image.compression = 15
        render_settings.use_file_extension = False
        started = time.time()
        for index, frame in enumerate(job["frames"]):
            file = os.path.join(job["frames_dir"], "%06d.png" % frame)
            if not (os.path.isfile(file) and os.path.getsize(file) > 0):
                sc.frame_set(frame)
                render_settings.filepath = file
                bpy.ops.render.render(write_still=True, scene=sc.name)
                job["rendered"] += 1
                job["seconds"] = job["render_seconds"] = round(time.time() - started, 1)
                if job.get("cycles"):
                    _phases(job)
            job["done"] = index + 1
            _write(job_path, job)
        job["state"] = "encoding"
        _write(job_path, job)
        _encode(job, sc)
        if not os.path.isfile(job["output"]):
            raise RuntimeError("the video file was not written")
        job["state"] = "done"
        job["seconds"] = round(time.time() - started, 1)
        _write(job_path, job)
        os.remove(job["copy"])
    except Exception as error:
        traceback.print_exc()
        job["state"] = "failed"
        job["error"] = "%s: %s" % (type(error).__name__, error)
        _write(job_path, job)
        sys.exit(1)
