# SPDX-License-Identifier: GPL-2.0-or-later

"""
What a model otherwise writes a script for: read the scene, see it, look up the API,
and the few set-up steps that every scene needs.
"""

__all__ = (
    "add",
    "aim",
    "doc",
    "fcurves",
    "look",
    "look_layout",
    "material",
    "scene",
    "select",
)

import contextlib
import inspect
import math
import os
import re
import tempfile

import bmesh
import bpy
from mathutils import Matrix, Vector


def _num(value):
    text = ("%.3f" % value).rstrip("0").rstrip(".")
    return "0" if text in {"-0", ""} else text


def _vec(values, sep=","):
    return sep.join(_num(v) for v in values)


# -----------------------------------------------------------------------------
# scene()

def _object_line(ob, active):
    parts = [("*" if ob == active else "") + ob.name, ob.type, "(%s)" % _vec(ob.matrix_world.translation)]
    data = ob.data
    if ob.type == 'LIGHT':
        parts[1] = "LIGHT:" + data.type
        parts.append(_num(data.energy) + "W")
    elif ob.type == 'CAMERA':
        parts.append(_num(data.lens) + "mm" if data.type == 'PERSP' else data.type)
    elif ob.type == 'EMPTY':
        pass
    elif any(ob.dimensions):
        parts.append(_vec(ob.dimensions, "x"))
    if ob.type == 'MESH':
        parts.append("v%d f%d" % (len(data.vertices), len(data.polygons)))
    if any(abs(a) > 1e-4 for a in ob.rotation_euler):
        parts.append("rot(%s)" % _vec(math.degrees(a) for a in ob.rotation_euler))
    if any(abs(s - 1.0) > 1e-4 for s in ob.scale):
        parts.append("scale(%s)" % _vec(ob.scale))
    materials = [slot.material.name for slot in ob.material_slots if slot.material]
    if materials:
        parts.append("mat:" + ",".join(materials[:3]) + ("+%d" % (len(materials) - 3) if len(materials) > 3 else ""))
    if ob.modifiers:
        parts.append("mod:" + ",".join(mod.type for mod in ob.modifiers))
    if ob.parent:
        parts.append("^" + ob.parent.name)
    if ob.animation_data and ob.animation_data.action:
        parts.append("anim")
    if ob.hide_render or ob.hide_viewport:
        parts.append("hidden")
    return " ".join(parts)


def scene(filter="", limit=40):
    """
    The scene as text: one header line, then one line per object.

    An object line reads ``name TYPE (world location) dimensions``, followed by what applies:
    mesh size, rotation in degrees, scale, materials, modifiers, ``^parent``, ``anim``, ``hidden``.
    The active object is marked with ``*``.

    :param filter: Only objects whose name contains this text, or whose type equals it.
    :type filter: str
    :param limit: Most object lines to return.
    :type limit: int
    :rtype: str
    """
    context = bpy.context
    sc = context.scene
    context.view_layer.update()
    render = sc.render
    lines = ["%s frame %d/%d-%d %s %dx%d camera=%s mode=%s" % (
        sc.name, sc.frame_current, sc.frame_start, sc.frame_end, render.engine,
        render.resolution_x, render.resolution_y,
        sc.camera.name if sc.camera else None, context.mode,
    )]
    needle = filter.lower()
    objects = [ob for ob in sc.objects if needle in ob.name.lower() or filter == ob.type]
    active = context.view_layer.objects.active
    lines.extend(_object_line(ob, active) for ob in objects[:limit])
    if len(objects) > limit:
        lines.append("+%d more (narrow with filter)" % (len(objects) - limit))
    return "\n".join(lines)


# -----------------------------------------------------------------------------
# look()

# Direction from the subject towards the eye.
_VIEWS = {
    "persp": (1.0, -1.0, 0.7),
    "front": (0.0, -1.0, 0.0),
    "back": (0.0, 1.0, 0.0),
    "left": (-1.0, 0.0, 0.0),
    "right": (1.0, 0.0, 0.0),
    "top": (0.0, 0.0, 1.0),
    "bottom": (0.0, 0.0, -1.0),
}
_look_count = 0
# What the last look() wants said beside its picture (the zoom it used), or None.
look_note = None


class _Restore:
    """Set attributes, and put the old values back on exit."""

    def __init__(self):
        self._saved = []

    def set(self, owner, attr, value):
        if not hasattr(owner, attr):
            return
        self._saved.append((owner, attr, getattr(owner, attr)))
        setattr(owner, attr, value)

    def keep(self, owner, first=()):
        """
        Record every writable value of ``owner`` now, to be put back on exit: ``first`` in
        that order, then the rest.

        For settings that depend on each other. Changing an image format, for one, silently
        changes the color mode, so the old color mode has to be read before the format is set
        and written after the format is back.
        """
        names = [
            prop.identifier for prop in owner.bl_rna.properties
            if not prop.is_readonly and prop.type not in {'POINTER', 'COLLECTION'} and prop.identifier != "rna_type"
        ]
        ordered = [name for name in first if name in names] + [name for name in names if name not in first]
        # Exit restores in reverse.
        for name in reversed(ordered):
            value = getattr(owner, name)
            if isinstance(value, bpy.types.bpy_prop_array):
                value = tuple(value)
            self._saved.append((owner, name, value))

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        for owner, attr, value in reversed(self._saved):
            try:
                setattr(owner, attr, value)
            except Exception:
                # A value that was only valid together with another one (already restored).
                pass


def use_gpu():
    """
    Let Cycles render on the graphics card when there is one.

    A session started with factory settings has no device chosen, and Cycles then renders
    on the processor, several times slower.

    :return: Whether a graphics card is set up. The scene still has to ask for it:
       ``scene.cycles.device = 'GPU'``.
    :rtype: bool
    """
    addon = bpy.context.preferences.addons.get("cycles")
    if addon is None:
        return False
    prefs = addon.preferences
    chosen = prefs.compute_device_type
    for kind in ([chosen] if chosen != 'NONE' else ['METAL', 'OPTIX', 'CUDA', 'HIP', 'ONEAPI']):
        try:
            prefs.compute_device_type = kind
        except TypeError:
            # Not built into this Blender.
            continue
        prefs.get_devices()
        devices = [device for device in prefs.devices if device.type == kind]
        if devices:
            for device in prefs.devices:
                device.use = device.type == kind
            return True
    prefs.compute_device_type = chosen
    return False


def _zoom(sc, camera, low, high, window, restore):
    """
    Limit the render to a ``window`` (width, height in pixels) around the box ``low`` to
    ``high`` as the camera sees it, at the scene's own resolution, or smaller if the box
    does not fit the window.

    :return: The scale used, 1.0 for the render's real pixels.
    """
    from bpy_extras.object_utils import world_to_camera_view

    render = sc.render
    full_x, full_y = render.resolution_x, render.resolution_y
    seen = [
        world_to_camera_view(sc, camera, Vector((x, y, z)))
        for x in (low.x, high.x) for y in (low.y, high.y) for z in (low.z, high.z)
    ]
    seen = [point for point in seen if point.z > 0.0] or [Vector((0.5, 0.5, 1.0))]
    u0, u1 = max(min(p.x for p in seen), 0.0), min(max(p.x for p in seen), 1.0)
    v0, v1 = max(min(p.y for p in seen), 0.0), min(max(p.y for p in seen), 1.0)
    if u0 >= u1 or v0 >= v1:
        # Outside the picture: show its middle.
        u0, u1, v0, v1 = 0.45, 0.55, 0.45, 0.55
    margin = 1.15
    scale = min(1.0, window[0] / (margin * (u1 - u0) * full_x), window[1] / (margin * (v1 - v0) * full_y))
    half_u = min(window[0] / (2.0 * full_x * scale), 0.5)
    half_v = min(window[1] / (2.0 * full_y * scale), 0.5)
    # The window stays inside the picture, also when the subject is at its edge.
    center_u = min(max((u0 + u1) / 2.0, half_u), 1.0 - half_u)
    center_v = min(max((v0 + v1) / 2.0, half_v), 1.0 - half_v)
    for attr, value in (
            ("use_border", True), ("use_crop_to_border", True),
            ("border_min_x", center_u - half_u), ("border_max_x", center_u + half_u),
            ("border_min_y", center_v - half_v), ("border_max_y", center_v + half_v),
    ):
        restore.set(render, attr, value)
    render.resolution_x = max(4, round(full_x * scale))
    render.resolution_y = max(4, round(full_y * scale))
    return scale


def _engine_id(name):
    ids = [item.identifier for item in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items]
    ids += ["BLENDER_WORKBENCH", "CYCLES"]
    name = name.upper()
    for identifier in ids:
        if name == identifier or name in identifier:
            return identifier
    raise ValueError("engine %r not found in %s" % (name, sorted(set(ids))))


def _subjects(sc, target):
    if target is None:
        return [ob for ob in sc.objects if not ob.hide_render and ob.type not in {'CAMERA', 'LIGHT'}]
    names = [target] if isinstance(target, str) else list(target)
    found = []
    for name in names:
        ob = sc.objects[name]
        found.append(ob)
        found.extend(ob.children_recursive)
    return found


def _bounds(obs, depsgraph):
    low = Vector((math.inf,) * 3)
    high = Vector((-math.inf,) * 3)
    for ob in obs:
        ob_eval = ob.evaluated_get(depsgraph)
        corners = ob_eval.bound_box if any(ob_eval.dimensions) else ((0.0, 0.0, 0.0),)
        for corner in corners:
            point = ob_eval.matrix_world @ Vector(corner)
            low = Vector(map(min, low, point))
            high = Vector(map(max, high, point))
    if low.x > high.x:
        low, high = Vector((-1.0,) * 3), Vector((1.0,) * 3)
    return low, high


# The four views of `look("all")`, in reading order.
_GRID = ("front", "right", "top", "persp")
# Pixels between the tiles of a picture with several views.
_GAP = 2


def _tiles(view, frame):
    """What each tile of the picture shows: the kind of difference, and (label, view, frame) per tile."""
    views = list(_GRID) if view == "all" else [view] if isinstance(view, str) else list(view)
    for name in views:
        if name != "cam" and name not in _VIEWS:
            raise ValueError("view %r not found in %s" % (name, ["cam", *_VIEWS, "all"]))
    frames = [] if frame is None else [frame] if isinstance(frame, (int, float)) else list(frame)
    if not views or (frame is not None and not frames):
        raise ValueError("no view or no frame given")
    if len(views) > 1 and len(frames) > 1:
        raise ValueError("one picture shows several views or several frames, not both")
    if len(frames) > 1:
        return "frames", [("%g" % f, views[0], f) for f in frames]
    return "views", [(name, name, frames[0] if frames else None) for name in views]


def look_layout(view="cam", frame=None):
    """
    The tile order of the picture ``look(view, frame=frame)`` makes.

    :return: What differs between the tiles, ``views`` or ``frames``, and rows of their
       labels, top row first.
    :rtype: tuple[str, list[list[str]]]
    """
    kind, tiles = _tiles(view, frame)
    labels = [label for label, _view, _frame in tiles]
    columns = 1 if len(labels) == 1 else 2 if len(labels) <= 4 else 3 if len(labels) <= 9 else 4
    return kind, [labels[i:i + columns] for i in range(0, len(labels), columns)]


def _framing_camera(sc, view, low, high, aspect):
    """A new camera looking at the box ``low`` to ``high`` from the direction ``view`` names."""
    center = (low + high) / 2.0
    radius = max((high - low).length / 2.0, 1e-3)
    direction = Vector(_VIEWS[view]).normalized()
    rotation = direction.to_track_quat('Z', 'Y')
    camera_data = bpy.data.cameras.new("look")
    camera = bpy.data.objects.new("look", camera_data)
    sc.collection.objects.link(camera)

    # The box corners as the camera sees them: x right, y up, z towards the eye.
    # Fitting these, not a bounding sphere, fills the picture with the subject.
    to_camera = rotation.inverted()
    corners = [
        to_camera @ (Vector((x, y, z)) - center)
        for x in (low.x, high.x) for y in (low.y, high.y) for z in (low.z, high.z)
    ]
    margin = 1.08
    if view == "persp":
        tan_x = camera_data.sensor_width / 2.0 / camera_data.lens
        tan_y = tan_x * aspect
        distance = margin * max(c.z + max(abs(c.x) / tan_x, abs(c.y) / tan_y) for c in corners)
    else:
        camera_data.type = 'ORTHO'
        camera_data.ortho_scale = margin * 2.0 * max(max(abs(c.x), abs(c.y) / aspect) for c in corners)
        distance = radius * 4.0
    distance = max(distance, 1e-3)
    camera.location = center + direction * distance
    camera.rotation_euler = rotation.to_euler()
    camera_data.clip_start = distance * 0.01
    camera_data.clip_end = distance + radius * 4.0
    return camera


def _compose(tiles, rows, tile_width, tile_height, path):
    """Arrange the rendered ``tiles`` in a grid and write it as one JPEG."""
    import numpy as np

    columns = len(rows[0])
    width = columns * tile_width + (columns - 1) * _GAP
    height = len(rows) * tile_height + (len(rows) - 1) * _GAP
    # White shows as the lines between tiles.
    sheet = np.ones((height, width, 4), dtype=np.float32)
    for index, tile in enumerate(tiles):
        image = bpy.data.images.load(tile)
        try:
            w, h = image.size
            pixels = np.empty(w * h * 4, dtype=np.float32)
            image.pixels.foreach_get(pixels)
        finally:
            bpy.data.images.remove(image)
        row, column = divmod(index, columns)
        # Image rows run bottom to top.
        x = column * (tile_width + _GAP)
        y = (len(rows) - 1 - row) * (tile_height + _GAP)
        # A camera view of another shape sits centered on dark.
        sheet[y:y + tile_height, x:x + tile_width, :3] = 0.05
        pixels = pixels.reshape(h, w, 4)[:tile_height, :tile_width]
        h, w = pixels.shape[:2]
        x += (tile_width - w) // 2
        y += (tile_height - h) // 2
        sheet[y:y + h, x:x + w] = pixels
    image = bpy.data.images.new("look", width, height, alpha=False)
    try:
        image.pixels.foreach_set(sheet.ravel())
        image.filepath_raw = path
        image.file_format = 'JPEG'
        image.save(quality=85)
    finally:
        bpy.data.images.remove(image)


def look(view="cam", size=512, engine="EEVEE", target=None, path=None, frame=None, zoom=False):
    """
    Render a small picture of the scene and return its file path.

    The size is deliberately small: what an image costs a model depends on its pixel count.
    For the same reason several views, or several frames, share one picture instead of
    taking one each. Nothing in the scene is changed, the current frame included.

    :param view: ``cam`` is the scene camera. ``persp``, ``front``, ``back``, ``left``,
       ``right``, ``top`` and ``bottom`` frame the subject automatically (``persp`` in
       perspective, the others orthographic). Without a scene camera, ``cam`` means ``persp``.
       ``all``, or a list of views, puts several in one picture: ``all`` is front and right
       in the top row, top and persp below.
    :type view: str | Sequence[str]
    :param size: Longest side in pixels, of the whole picture.
    :type size: int
    :param engine: ``EEVEE`` (materials and lights as rendered), ``WORKBENCH`` (instant,
       always lit, shows shape and viewport color only) or ``CYCLES``.
    :type engine: str
    :param target: Object name or names to frame, children included. Default: everything visible.
    :type target: str | Sequence[str] | None
    :param path: Where to write the JPEG. Default: a new file in the temporary directory.
    :type path: str | None
    :param frame: The animation frame to show. Several frames, ``frame=(1, 24, 48)``, are put
       in one picture in reading order, which is how to check an animation.
    :type frame: int | Sequence[int] | None
    :param zoom: For the camera view: show only the part of the picture around ``target``, in
       the render's real pixels (or as close as fits ``size``). This is how to judge sharpness,
       noise and small parts, which a whole frame scaled down hides.
    :type zoom: bool
    :rtype: str
    """
    global _look_count, look_note
    look_note = None
    scales = []
    context = bpy.context
    sc = context.scene
    render = sc.render
    _kind, tiles = _tiles(view, frame)
    _kind, rows = look_layout(view, frame)
    single = len(tiles) == 1
    if path is None:
        directory = os.path.join(tempfile.gettempdir(), "blender-ai-%d" % os.getpid())
        os.makedirs(directory, exist_ok=True)
        _look_count += 1
        path = os.path.join(directory, "look_%03d.jpg" % _look_count)

    scene_camera = sc.camera
    scene_frame = sc.frame_current, sc.frame_subframe
    # The pixels a final render has, which `zoom` shows.
    scene_size = (round(render.resolution_x * render.resolution_percentage / 100.0),
                  round(render.resolution_y * render.resolution_percentage / 100.0))
    camera_aspect = (render.resolution_y * render.pixel_aspect_y) / (render.resolution_x * render.pixel_aspect_x)
    # A tile is 4:3, unless every tile is the camera's view: then it has the camera's shape,
    # so no pixels go to bars above and below. A camera view among others keeps its shape
    # inside its tile.
    only_camera = scene_camera is not None and all(name == "cam" for _label, name, _frame in tiles)
    tile_width = size if single else (size - (len(rows[0]) - 1) * _GAP) // len(rows[0])
    tile_height = round(tile_width * (camera_aspect if only_camera else 0.75))
    cameras = []
    files = []
    with _Restore() as restore:
        try:
            restore.set(render, "engine", _engine_id(engine))
            if "EEVEE" in render.engine:
                restore.set(sc.eevee, "taa_render_samples", min(sc.eevee.taa_render_samples, 16))
            elif render.engine == 'CYCLES':
                restore.set(sc.cycles, "samples", min(sc.cycles.samples, 32))
                if use_gpu():
                    restore.set(sc.cycles, "device", 'GPU')
                    if hasattr(sc.cycles, "denoising_use_gpu"):
                        # The picture is on the graphics card already: denoise it there.
                        restore.set(sc.cycles, "denoising_use_gpu", True)
            for attr, value in (
                    ("resolution_x", render.resolution_x), ("resolution_y", render.resolution_y),
                    ("resolution_percentage", 100), ("pixel_aspect_x", 1.0), ("pixel_aspect_y", 1.0),
                    ("use_file_extension", False), ("filepath", path),
            ):
                restore.set(render, attr, value)
            restore.set(sc, "camera", scene_camera)
            image = render.image_settings
            restore.keep(image, first=("media_type", "file_format"))
            if hasattr(image, "media_type"):
                image.media_type = 'IMAGE'
            # Tiles are put together afterwards, so they must not lose anything on the way.
            image.file_format = 'JPEG' if single else 'PNG'
            image.color_mode = 'RGB'
            if single:
                image.quality = 85
            else:
                image.color_depth = '8'
                image.compression = 0

            for index, (_label, name, at_frame) in enumerate(tiles):
                if at_frame is not None:
                    sc.frame_set(int(at_frame), subframe=at_frame - int(at_frame))
                if name == "cam" and scene_camera is None:
                    name = "persp"
                if name == "cam":
                    aspect = camera_aspect
                    sc.camera = scene_camera
                else:
                    aspect = 0.75
                    # Framed anew for every tile: on another frame the subject is elsewhere.
                    context.view_layer.update()
                    box = _bounds(_subjects(sc, target), context.evaluated_depsgraph_get())
                    cameras.append(_framing_camera(sc, name, *box, aspect))
                    sc.camera = cameras[-1]
                if single:
                    # `size` is the longest side, whichever that is.
                    width = size / max(1.0, aspect)
                    height = width * aspect
                else:
                    width = min(tile_width, tile_height / aspect)
                    height = width * aspect
                render.resolution_x = max(4, min(round(width), tile_width))
                render.resolution_y = max(4, round(height) if single else min(round(height), tile_height))
                if zoom and name == "cam":
                    context.view_layer.update()
                    box = _bounds(_subjects(sc, target), context.evaluated_depsgraph_get())
                    window = (render.resolution_x, render.resolution_y)
                    render.resolution_x, render.resolution_y = scene_size
                    scales.append(_zoom(sc, scene_camera, *box, window, restore))
                if not single:
                    files.append("%s.%d.png" % (path, index))
                    render.filepath = files[-1]
                bpy.ops.render.render(write_still=True)
            if not single:
                _compose(files, rows, tile_width, tile_height, path)
        finally:
            for camera in cameras:
                camera_data = camera.data
                bpy.data.objects.remove(camera)
                bpy.data.cameras.remove(camera_data)
            for file in files:
                with contextlib.suppress(OSError):
                    os.remove(file)
            if frame is not None:
                sc.frame_set(scene_frame[0], subframe=scene_frame[1])
    if scales:
        percent = sorted({round(scale * 100) for scale in scales})
        look_note = "zoom: %s%% of the %dx%d render" % (
            "-".join(str(p) for p in (percent[:1] + percent[-1:] if len(percent) > 1 else percent)), *scene_size)
    return path

# -----------------------------------------------------------------------------
# select(), material(), aim()
#
# Each stands for lines a script would otherwise spell out every time, and each of those
# lines is one a model gets wrong: operators cancel without a selection, node inputs are
# renamed between versions, and the pointing axis of a camera is easy to mix up.

def _object(value):
    return bpy.data.objects[value] if isinstance(value, str) else value


def _several(value):
    return [value] if isinstance(value, (str, bpy.types.ID)) else list(value)


def select(*objects):
    """
    Select exactly these objects and make the last one active. Without arguments, select nothing.

    Operators work on the selection and the active object, and cancel without a word when
    there is none.

    :param objects: Objects or their names.
    :return: The active object.
    :rtype: :class:`bpy.types.Object` | None
    """
    if len(objects) == 1 and not isinstance(objects[0], (str, bpy.types.ID)):
        objects = tuple(objects[0])
    chosen = [_object(ob) for ob in objects]
    view_layer = bpy.context.view_layer
    for ob in view_layer.objects:
        if ob.select_get():
            ob.select_set(False)
    for ob in chosen:
        ob.select_set(True)
    view_layer.objects.active = chosen[-1] if chosen else None
    return view_layer.objects.active


def _color(value):
    """``(r, g, b)``, ``(r, g, b, a)``, ``"#rgb"`` or ``"#rrggbb"`` as linear RGBA."""
    if isinstance(value, str):
        text = value.lstrip("#")
        if len(text) in {3, 4}:
            text = "".join(c * 2 for c in text)
        if len(text) not in {6, 8}:
            raise ValueError("color %r is not #rgb or #rrggbb" % value)
        channels = [int(text[i:i + 2], 16) / 255.0 for i in range(0, len(text), 2)]
        # Hex colors are sRGB, Blender computes in linear.
        linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels[:3]]
        return (*linear, channels[3] if len(channels) == 4 else 1.0)
    value = tuple(value)
    return (*value[:3], value[3] if len(value) > 3 else 1.0)


# Which Principled input a texture file feeds, by a word in its name. A file goes to the
# input whose word stands last in the name: `metal_plate_diff_2k.jpg` is a base color.
_MAPS = (
    ("Base Color", "sRGB", ("diffuse", "diff", "albedo", "basecolor", "base_color", "color", "col")),
    ("Roughness", "Non-Color", ("roughness", "rough")),
    ("Metallic", "Non-Color", ("metallic", "metalness", "metal")),
    ("Normal", "Non-Color", ("nor_gl", "normal_gl", "normalgl", "normal", "nor", "nrm")),
    ("Alpha", "Non-Color", ("opacity", "alpha")),
)
_IMAGE_FILES = (".jpg", ".jpeg", ".png", ".exr", ".tif", ".tiff", ".tga", ".webp", ".bmp")
_TEXTURE_NODE = "bl_ai texture"


def _texture_files(textures):
    """The image files ``textures`` names: a folder, the start of their paths, or a list."""
    if not isinstance(textures, str):
        return [bpy.path.abspath(str(file)) for file in textures]
    start = bpy.path.abspath(textures)
    if os.path.isdir(start):
        folder, prefix = start, ""
    else:
        folder, prefix = os.path.split(start)
    if not os.path.isdir(folder):
        raise FileNotFoundError("no folder %r" % folder)
    return sorted(
        os.path.join(folder, file) for file in os.listdir(folder)
        if file.startswith(prefix) and file.lower().endswith(_IMAGE_FILES)
    )


def _texture_maps(files):
    """``{input name: (file, color space)}`` for the files whose names say what they are."""
    found = {}
    for file in files:
        stem = re.sub(r"[^a-z0-9]+", "_", os.path.splitext(os.path.basename(file))[0].lower())
        if re.search(r"(^|_)dx(_|$)", stem):
            # A normal map in the DirectX convention: its green channel points the other way.
            continue
        best = None
        for socket, space, words in _MAPS:
            for word in words:
                for match in re.finditer(r"(?:^|_)%s(?=_|$)" % word, stem):
                    if best is None or match.start() > best[0]:
                        best = (match.start(), socket, space)
        if best is not None and best[1] not in found:
            found[best[1]] = (file, best[2])
    return found


def _textured(mat, shader, textures, tile):
    files = _texture_files(textures)
    maps = _texture_maps(files)
    if not maps:
        raise ValueError("no texture found in %r: file names need a word like diff, rough, nor_gl, metal, alpha; "
                         "found %s" % (textures, [os.path.basename(file) for file in files][:12]))
    tree = mat.node_tree
    for node in [node for node in tree.nodes if node.label == _TEXTURE_NODE]:
        tree.nodes.remove(node)
    vector = None
    if tile is not None:
        # World position, so that one repeat is `tile` metres on any object, however it is
        # scaled or turned.
        position = tree.nodes.new("ShaderNodeNewGeometry")
        mapping = tree.nodes.new("ShaderNodeMapping")
        mapping.inputs["Scale"].default_value = (1.0 / tile,) * 3
        tree.links.new(position.outputs["Position"], mapping.inputs["Vector"])
        position.label = mapping.label = _TEXTURE_NODE
        vector = mapping.outputs["Vector"]
    for socket, (file, space) in maps.items():
        node = tree.nodes.new("ShaderNodeTexImage")
        node.label = _TEXTURE_NODE
        node.image = bpy.data.images.load(file, check_existing=True)
        node.image.colorspace_settings.name = space
        if vector is not None:
            node.projection = 'BOX'
            node.projection_blend = 0.2
            tree.links.new(vector, node.inputs["Vector"])
        if socket == "Normal":
            normal = tree.nodes.new("ShaderNodeNormalMap")
            normal.label = _TEXTURE_NODE
            tree.links.new(node.outputs["Color"], normal.inputs["Color"])
            tree.links.new(normal.outputs["Normal"], shader.inputs["Normal"])
        else:
            tree.links.new(node.outputs["Color"], shader.inputs[socket])
    print("material %s: %s from %s" % (
        mat.name, ", ".join(name.lower() for name in maps), os.path.dirname(next(iter(maps.values()))[0])))


def material(name, color=None, on=None, textures=None, tile=None, **inputs):
    """
    Get or make the material ``name``, set its Principled BSDF, and put it on objects.

    :param name: An existing material of this name is changed, not replaced.
    :type name: str
    :param color: Base color: ``(r, g, b)`` in linear values, or ``"#rrggbb"``.
    :param on: Object or name, or several, to put the material on.
    :param textures: Photographed surface: a folder of image files, the start of their paths
       (``"//tex/asphalt_02_"``), or a list of files. Each file is wired to the input its name
       says: ``diff``/``albedo``/``color``, ``rough``, ``metal``, ``nor_gl``/``normal``, ``alpha``.
    :param tile: Metres that one repeat of the textures covers. The textures are then laid
       out in world space, the same on any object whatever its scale: for ground, roads and
       walls. Without it they follow the object's UV map, which is what a thing that moves needs.
    :type tile: float | None
    :param inputs: Other Principled inputs, named in lower case with underscores:
       ``metallic=1, roughness=0.2, emission_color="#ff0000", emission_strength=5``.
    :return: The material.
    :rtype: :class:`bpy.types.Material`
    """
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    if mat.node_tree is None or not any(n.type == 'BSDF_PRINCIPLED' for n in mat.node_tree.nodes):
        mat.use_nodes = True
    shader = next((n for n in mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None)
    if shader is None:
        raise ValueError("material %r has no Principled BSDF node" % name)
    if textures is not None:
        _textured(mat, shader, textures, tile)
    if color is not None:
        inputs = {**inputs, "base_color": color}
        # What WORKBENCH and the viewport show.
        mat.diffuse_color = _color(color)
    sockets = {socket.name.lower().replace(" ", "_"): socket for socket in shader.inputs}
    for key, value in inputs.items():
        # `emission_color=` and `**{"Emission Color": ...}` both name the same input.
        socket = sockets.get(key.lower().replace(" ", "_"))
        if socket is None:
            raise ValueError("no Principled input %r, available: %s" % (key, ", ".join(sockets)))
        socket.default_value = _color(value) if socket.type == 'RGBA' else value
    if on is not None:
        for ob in _several(on):
            _object(ob).active_material = mat
    return mat


def aim(ob, target):
    """
    Turn ``ob`` so that it points at ``target``. A camera or light then looks at it.

    :param ob: Object or name. Its -Z axis is turned towards the target, +Y stays up.
    :param target: Object or name, or a location.
    :return: ``ob``.
    :rtype: :class:`bpy.types.Object`
    """
    ob = _object(ob)
    # Locations set earlier in the same script are not in the matrices yet.
    bpy.context.view_layer.update()
    if isinstance(target, (str, bpy.types.ID)):
        point = _object(target).matrix_world.translation
    else:
        point = Vector(target)
    location, _rotation, scale = ob.matrix_world.decompose()
    direction = point - location
    if direction.length < 1e-6:
        raise ValueError("the target is where the object is")
    ob.matrix_world = Matrix.LocRotScale(location, direction.to_track_quat('-Z', 'Y'), scale)
    return ob


# -----------------------------------------------------------------------------
# add(), fcurves()
#
# Both come from watching a model build a scene. It wrote its own `box`, `mesh_obj`, `empty`
# and `link` functions, and made its trees with operators, which at the time took 40 times
# as long as the same objects made from data (the add operators no longer re-evaluate the
# scene on every call, see `bpy_operator_function.cc`). And it wrote its own `fcurves`, after code for the old
# `action.fcurves` had silently done nothing.

_LIGHTS = {"point": 'POINT', "sun": 'SUN', "spot": 'SPOT', "area": 'AREA'}


def _shape_cube(bm):
    bmesh.ops.create_cube(bm, size=2.0, calc_uvs=True)


def _shape_plane(bm):
    bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=1.0, calc_uvs=True)


def _shape_grid(bm, x_subdivisions=10, y_subdivisions=10):
    bmesh.ops.create_grid(bm, x_segments=x_subdivisions, y_segments=y_subdivisions, size=1.0, calc_uvs=True)


def _shape_circle(bm, vertices=32, radius=1.0, fill=False):
    bmesh.ops.create_circle(bm, cap_ends=fill, segments=vertices, radius=radius, calc_uvs=True)


def _shape_cylinder(bm, vertices=32, radius=1.0, depth=2.0):
    bmesh.ops.create_cone(
        bm, cap_ends=True, segments=vertices, radius1=radius, radius2=radius, depth=depth, calc_uvs=True)


def _shape_cone(bm, vertices=32, radius1=1.0, radius2=0.0, depth=2.0):
    bmesh.ops.create_cone(
        bm, cap_ends=True, segments=vertices, radius1=radius1, radius2=radius2, depth=depth, calc_uvs=True)


def _shape_uv_sphere(bm, segments=32, ring_count=16, radius=1.0):
    bmesh.ops.create_uvsphere(bm, u_segments=segments, v_segments=ring_count, radius=radius, calc_uvs=True)


def _shape_ico_sphere(bm, subdivisions=2, radius=1.0):
    bmesh.ops.create_icosphere(bm, subdivisions=subdivisions, radius=radius, calc_uvs=True)


def _shape_monkey(bm):
    bmesh.ops.create_monkey(bm, calc_uvs=True)


_SHAPES = {
    "cube": _shape_cube, "plane": _shape_plane, "grid": _shape_grid, "circle": _shape_circle,
    "cylinder": _shape_cylinder, "cone": _shape_cone, "uv_sphere": _shape_uv_sphere,
    "ico_sphere": _shape_ico_sphere, "monkey": _shape_monkey,
}


def _resize(bm, size):
    """Scale the mesh to ``size``: its largest dimension, or its three dimensions."""
    low = Vector(map(min, *(v.co for v in bm.verts)))
    high = Vector(map(max, *(v.co for v in bm.verts)))
    extent = high - low
    if isinstance(size, (int, float)):
        factors = (size / max(extent),) * 3
    else:
        factors = [wanted / have if have > 1e-9 else 1.0 for wanted, have in zip(size, extent)]
    bmesh.ops.scale(bm, vec=factors, verts=bm.verts)


def add(kind="empty", name=None, at=(0.0, 0.0, 0.0), size=None, rot=None, mat=None, parent=None,
        smooth=False, **settings):
    """
    Make an object and put it in the scene, straight from data instead of through an operator.

    It does not touch the selection or the active object, and name, place, size, material
    and parent go in the same call.

    :param kind: A shape: ``cube``, ``plane``, ``grid``, ``circle``, ``cylinder``, ``cone``,
       ``uv_sphere``, ``ico_sphere`` or ``monkey``. Or ``empty``, ``camera``, ``lattice``, or a
       light: ``point``, ``sun``, ``spot``, ``area``. Or the data itself: a bmesh (it is used
       up), or a mesh or other data-block, which several objects may share.
    :param name: Name of the object, and of new data.
    :type name: str | None
    :param at: Location. With a parent, relative to it.
    :param size: For a shape: its largest dimension, or its ``(x, y, z)`` dimensions.
       For a lattice: the ``(x, y, z)`` box it spans, with ``points=(u, v, w)``. Its points
       sit one unit apart in its own space, from ``-(n - 1) / 2`` to ``(n - 1) / 2``.
    :param rot: Rotation, as XYZ Euler angles in radians.
    :param mat: Material or its name.
    :param parent: Object or its name.
    :param smooth: Shade smooth.
    :type smooth: bool
    :param settings: For a shape, its arguments as the operators name them: ``radius``,
       ``depth``, ``vertices``, ``radius1``, ``radius2``, ``subdivisions``, ``segments``,
       ``ring_count``. For a camera, light or empty, properties to set: ``lens=35``, ``energy=5``.
    :return: The new object.
    :rtype: :class:`bpy.types.Object`
    """
    data = None
    if isinstance(kind, str):
        if name is None:
            name = kind.replace("_", " ").title().replace(" ", "")
        if kind == "sphere":
            kind = "uv_sphere"
        if kind in _SHAPES:
            bm = bmesh.new()
            # Without a UV layer to fill, `calc_uvs` does nothing.
            bm.loops.layers.uv.verify()
            try:
                _SHAPES[kind](bm, **settings)
            except TypeError:
                bm.free()
                allowed = list(inspect.signature(_SHAPES[kind]).parameters)[1:]
                raise TypeError("%s takes %s, not %s" % (kind, allowed or "no settings", list(settings))) from None
            settings = {}
            kind = bm
        elif kind == "camera":
            data = bpy.data.cameras.new(name)
        elif kind in _LIGHTS:
            data = bpy.data.lights.new(name, _LIGHTS[kind])
        elif kind == "lattice":
            data = bpy.data.lattices.new(name)
            points = settings.pop("points", None)
            if points is not None:
                data.points_u, data.points_v, data.points_w = points
        elif kind != "empty":
            raise ValueError("kind %r not found in %s" % (kind, [*_SHAPES, "empty", "camera", "lattice", *_LIGHTS]))
    if isinstance(kind, bmesh.types.BMesh):
        if size is not None:
            _resize(kind, size)
        data = bpy.data.meshes.new(name or "Mesh")
        kind.to_mesh(data)
        kind.free()
    elif not isinstance(kind, str):
        data = kind
        if size is not None:
            raise ValueError("size is for shapes; for existing data set the object's scale or dimensions")
    ob = bpy.data.objects.new(name or data.name, data)
    for key, value in settings.items():
        owner = ob if data is None else data
        if not hasattr(owner, key):
            raise TypeError("%s has no setting %r" % (type(owner).__name__, key))
        setattr(owner, key, value)
    (bpy.context.collection or bpy.context.scene.collection).objects.link(ob)
    ob.location = at
    if isinstance(data, bpy.types.Lattice) and size is not None:
        # The box is (points - 1) units wide before scaling: one unit between neighbours.
        box = (size,) * 3 if isinstance(size, (int, float)) else tuple(size)
        counts = (data.points_u, data.points_v, data.points_w)
        ob.scale = [wanted / (count - 1) if count > 1 else wanted for wanted, count in zip(box, counts)]
    if rot is not None:
        ob.rotation_euler = rot
    if parent is not None:
        ob.parent = _object(parent)
    if mat is not None:
        data.materials.append(bpy.data.materials[mat] if isinstance(mat, str) else mat)
    if smooth:
        data.shade_smooth()
    return ob


def fcurves(what):
    """
    Every animation curve of an object, material or other animated thing, as one list.

    Use this instead of ``action.fcurves``, which no longer exists: an action now keeps its
    curves in layers, strips and one channelbag per user of the action.

    :param what: An animated data-block, or an action (then the curves of all its users).
    :return: The F-curves. Empty when nothing is animated.
    :rtype: list[:class:`bpy.types.FCurve`]
    """
    if isinstance(what, bpy.types.Action):
        owners = [(what, None)]
    else:
        # A material's animated node values live on its node tree.
        owners = [
            (owner.animation_data.action, getattr(owner.animation_data, "action_slot", None))
            for owner in (what, getattr(what, "node_tree", None))
            if owner is not None and getattr(owner, "animation_data", None) and owner.animation_data.action
        ]
    curves = []
    for action, slot in owners:
        if not hasattr(action, "layers"):
            curves.extend(action.fcurves)
            continue
        for layer in action.layers:
            for strip in layer.strips:
                bags = strip.channelbags if slot is None else [strip.channelbag(slot)]
                for bag in bags:
                    if bag is not None:
                        curves.extend(bag.fcurves)
    return curves

# -----------------------------------------------------------------------------
# doc()

_TYPE_NAMES = {'BOOLEAN': "bool", 'INT': "int", 'FLOAT': "float", 'STRING': "str"}
# Enum values listed in full for one operator or a narrowed type, and in brief otherwise.
_ENUM_FULL = 100
_ENUM_BRIEF = 10


def _enum_ids(prop, cap):
    ids = [item.identifier for item in prop.enum_items]
    if not ids:
        return ""
    text = "|".join(ids[:cap])
    if len(ids) > cap:
        text += "|+%d" % (len(ids) - cap)
    return "{" + text + "}"


def _prop_type(prop, cap=_ENUM_BRIEF):
    kind = prop.type
    if kind == 'ENUM':
        return "enum" + _enum_ids(prop, cap)
    if kind == 'POINTER':
        return prop.fixed_type.identifier if prop.fixed_type else "?"
    if kind == 'COLLECTION':
        return "[%s]" % (prop.fixed_type.identifier if prop.fixed_type else "?")
    text = _TYPE_NAMES.get(kind, kind.lower())
    if getattr(prop, "array_length", 0):
        text += "[%d]" % prop.array_length
    return text


def _prop_default(prop):
    kind = prop.type
    if kind == 'ENUM':
        return repr(set(prop.default_flag) if prop.is_enum_flag else prop.default) + _enum_ids(prop, _ENUM_FULL)
    if kind in {'POINTER', 'COLLECTION'}:
        return _prop_type(prop)
    if kind == 'STRING':
        return repr(prop.default)
    if getattr(prop, "array_length", 0):
        return "(%s)" % ", ".join(_num(v) if kind == 'FLOAT' else repr(v) for v in prop.default_array)
    return _num(prop.default) if kind == 'FLOAT' else repr(prop.default)


def _operator_doc(group, name):
    rna = getattr(getattr(bpy.ops, group), name).get_rna_type()
    args = ["%s=%s" % (p.identifier, _prop_default(p)) for p in rna.properties if p.identifier != "rna_type"]
    text = "bpy.ops.%s.%s(%s)" % (group, name, ", ".join(args))
    return text + ("\n" + rna.description if rna.description else "")


def _type_doc(rna, filter, limit):
    needle = filter.lower()
    head = rna.identifier
    if rna.base:
        head += "(%s)" % rna.base.identifier
    if rna.description:
        head += ": " + rna.description
    props = [p for p in rna.properties if p.identifier != "rna_type" and needle in p.identifier.lower()]
    cap = _ENUM_FULL if len(props) <= 5 else _ENUM_BRIEF
    props = ["%s:%s%s" % (p.identifier, _prop_type(p, cap), " ro" if p.is_readonly else "") for p in props]
    funcs = []
    for func in rna.functions:
        if needle not in func.identifier.lower():
            continue
        args = [("%s" if p.is_required else "%s=") % p.identifier for p in func.parameters if not p.is_output]
        returns = [_prop_type(p) for p in func.parameters if p.is_output]
        funcs.append("%s(%s)%s" % (func.identifier, ", ".join(args), " -> " + ", ".join(returns) if returns else ""))
    lines = [head]
    for label, items in (("props", props), ("funcs", funcs)):
        if items:
            more = ", +%d more (narrow with filter)" % (len(items) - limit) if len(items) > limit else ""
            lines.append("%s: %s%s" % (label, ", ".join(items[:limit]), more))
    return "\n".join(lines)


# Panels, menus, lists and operator classes of the interface: of no use to a script.
_UI_CLASS = re.compile(r"_(PT|MT|OT|UL|HT|FH|AST|KSI|GGT|GT)_")


def _search(text, limit):
    needle = text.lower()
    # Matched at the start of a word, not anywhere: "aim" is not in "BlendDataImages".
    word = re.compile(r"(?:^|_)" + re.escape(needle))
    ops = [
        (group, name)
        for group in dir(bpy.ops)
        for name in dir(getattr(bpy.ops, group))
        if word.search(name) or group.startswith(needle)
    ]
    # The closest first: a group of that name, then names starting with the text, then short ones.
    ops.sort(key=lambda op: (op[0] != needle, not op[1].startswith(needle), len(op[0]) + len(op[1])))
    ops = ["%s.%s" % op for op in ops]
    types = [
        name for name in dir(bpy.types)
        if not _UI_CLASS.search(name)
        and (needle.capitalize() in name or needle.upper() in name or name.lower().startswith(needle))
    ]
    types.sort(key=lambda name: (not name.lower().startswith(needle), len(name)))
    lines = []
    for label, items in (("ops", ops), ("types", types)):
        if items:
            more = ", +%d more" % (len(items) - limit) if len(items) > limit else ""
            lines.append("%s: %s%s" % (label, ", ".join(items[:limit]), more))
    return "\n".join(lines) or "nothing matches %r" % text


def _plain(docstring):
    """A docstring without the markup that only a documentation builder needs."""
    lines = []
    for line in docstring.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith((":type", ":rtype")):
            continue
        if stripped.startswith(":param "):
            line = stripped[len(":param "):]
        elif stripped.startswith(":return:"):
            line = "returns" + stripped[len(":return"):]
        lines.append(line.replace("``", ""))
    return "\n".join(lines)


_HELPERS = ("scene", "look", "doc", "add", "select", "material", "aim", "fcurves",
            "load", "sky", "animate", "render")


def _helper(name):
    if name in globals():
        return globals()[name]
    from . import stage
    return getattr(stage, name)


def _helper_doc(function):
    return "%s%s\n%s" % (function.__name__, inspect.signature(function), _plain(inspect.getdoc(function) or ""))


def doc(what, filter="", limit=60):
    """
    The API reference, one entry at a time.

    - An operator, as ``bpy.ops.mesh.bevel`` or ``"mesh.bevel"``: its call with every argument,
      default and enum value.
    - A type or a value of it, as ``bpy.types.Object``, ``"Object"`` or ``C.object``: its
      properties with types (``ro`` is read-only) and its functions.
    - One of the helpers of this module, as ``look`` or ``"look"``: its arguments and what it does.
    - Any other text: the operators and types whose name contains it.

    :param what: The operator, type, value or search text.
    :param filter: For a type, only members whose name contains this text.
    :type filter: str
    :param limit: Most names to list per line.
    :type limit: int
    :rtype: str
    """
    if hasattr(what, "get_rna_type") and hasattr(what, "idname_py"):
        group, name = what.idname_py().split(".", 1)
        return _operator_doc(group, name)
    if isinstance(what, str) and what in _HELPERS:
        # "doc(name) explains the helpers", and a model takes that to mean the name as text.
        # The same word is often a search too, so a few API matches follow.
        found = _search(what, 8)
        return _helper_doc(_helper(what)) + ("" if found.startswith("nothing") else "\nIn the API:\n" + found)
    if inspect.isfunction(what):
        return _helper_doc(what)
    if isinstance(what, str):
        text = what.removeprefix("bpy.ops.").removeprefix("bpy.types.")
        group, _, name = text.partition(".")
        if name and group in dir(bpy.ops) and name in dir(getattr(bpy.ops, group)):
            return _operator_doc(group, name)
        rna = getattr(getattr(bpy.types, text, None), "bl_rna", None)
        if rna is None:
            return _search(text, min(limit, 30))
    else:
        rna = getattr(what, "bl_rna", None)
        if rna is None:
            raise TypeError("doc() takes an operator, a Blender type or value, or text, not %s" % type(what).__name__)
    text = _type_doc(rna, filter, limit)
    # A node's inputs and outputs are not properties, and they are what a script sets.
    for label in ("inputs", "outputs"):
        sockets = getattr(what, label, None)
        if isinstance(what, bpy.types.Node) and sockets:
            text += "\n%s: %s" % (label, ", ".join(socket.name for socket in sockets if filter.lower() in socket.name.lower()))
    return text
