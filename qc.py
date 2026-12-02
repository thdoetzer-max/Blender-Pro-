"""Quality gate for what the agent made. client.py loads this into Blender after kit.py.

It finds output that is broken: missing or black frames, a texture whose file is gone, an
empty camera view, a video that does not match its frames. It can not tell a good picture from
a dull one, that stays a job for a person (see `client.py sheet`).

A finding is [level, code, text]. Level "E" is a defect in every style and has to be fixed.
Level "W" depends on the style and is a hint.
"""
import math
import os
import re

import bpy

_DEFAULT_NAME = re.compile(
    r"^(Cube|Sphere|Icosphere|Cylinder|Cone|Plane|Circle|Torus|Grid|Suzanne|Text|BezierCurve)"
    r"(\.\d+)?$")
_GEOMETRY = {'MESH', 'CURVE', 'SURFACE', 'FONT', 'META'}


def _names(names, limit=4):
    names = sorted(names)
    text = ", ".join(names[:limit])
    if len(names) > limit:
        text += " and {:d} more".format(len(names) - limit)
    return text


def _ranges(numbers):
    """[1, 2, 3, 7] -> "1-3, 7"."""
    parts = []
    numbers = sorted(numbers)
    start = previous = None
    for n in numbers + [None]:
        if start is None:
            start = previous = n
        elif n is not None and n == previous + 1:
            previous = n
        else:
            parts.append(str(start) if start == previous else "{:d}-{:d}".format(start, previous))
            start = previous = n
    return ", ".join(parts[:6]) + (" ..." if len(parts) > 6 else "")


# -----------------------------------------------------------------------------
# The scene

def _renders(ob):
    if ob.hide_render or ob.type not in _GEOMETRY:
        return False
    return ob.type != 'MESH' or len(ob.data.polygons) > 0


def _in_view(scene, camera, ob):
    """False when the box around the object is sure to be outside the picture of the camera."""
    from mathutils import Vector
    data = camera.data
    if data.type not in {'PERSP', 'ORTHO'}:
        return True
    to_camera = camera.matrix_world.normalized().inverted() @ ob.matrix_world
    corners = [to_camera @ Vector(corner) for corner in ob.bound_box]
    frame = data.view_frame(scene=scene)
    left, right = min(v.x for v in frame), max(v.x for v in frame)
    bottom, top = min(v.y for v in frame), max(v.y for v in frame)
    depth = -frame[0].z
    # The camera looks along -Z. For every side of the view volume: how far outside is a point?
    if data.type == 'PERSP':
        sides = (lambda v: v.x * depth - right * -v.z, lambda v: left * -v.z - v.x * depth,
                 lambda v: v.y * depth - top * -v.z, lambda v: bottom * -v.z - v.y * depth)
    else:
        sides = (lambda v: v.x - right, lambda v: left - v.x,
                 lambda v: v.y - top, lambda v: bottom - v.y)
    sides += (lambda v: data.clip_start - -v.z, lambda v: -v.z - data.clip_end)
    # The box is outside when all of its corners are beyond one side.
    return not any(all(side(v) > 0.0 for v in corners) for side in sides)


def _unlit(material):
    """True when the material shows a color of its own, without light (flat, toon, gradient)."""
    tree = material.node_tree
    if tree is None:
        return False
    for node in tree.nodes:
        if node.type == 'OUTPUT_MATERIAL' and node.inputs["Surface"].is_linked:
            return node.inputs["Surface"].links[0].from_node.type == 'EMISSION'
    return False


def qc_scene():
    scene = bpy.context.scene
    found = []
    objects = [ob for ob in scene.objects if _renders(ob)]

    seen = set()
    if scene.camera is None:
        found.append(["E", "no-camera", "the scene has no camera, nothing can be rendered"])
    else:
        frame_before = scene.frame_current
        for frame in sorted({scene.frame_start, (scene.frame_start + scene.frame_end) // 2,
                             scene.frame_end}):
            scene.frame_set(frame)
            depsgraph = bpy.context.evaluated_depsgraph_get()
            camera = scene.camera.evaluated_get(depsgraph)
            seen.update(ob.name for ob in objects
                        if _in_view(scene, camera, ob.evaluated_get(depsgraph)))
        scene.frame_set(frame_before)
        if not seen:
            found.append(["E", "nothing-in-view",
                          "the camera sees no object in the first, middle or last frame"])

    bare = [ob.name for ob in objects if ob.name in seen and
            (not ob.material_slots or any(slot.material is None for slot in ob.material_slots))]
    if bare:
        found.append(["E", "no-material", "in the picture without a material (plain gray): " +
                      _names(bare)])

    lost = [image.name for image in bpy.data.images
            if image.source in {'FILE', 'SEQUENCE', 'MOVIE'} and image.users and
            not image.packed_file and not os.path.exists(bpy.path.abspath(image.filepath))]
    if lost:
        found.append(["E", "missing-image", "image files are missing (renders pink): " +
                      _names(lost)])

    default = [ob.name for ob in objects if _DEFAULT_NAME.match(ob.name)]
    if len(default) >= 3:
        found.append(["W", "default-names", "{:d} objects still have default names: {:s}".format(
            len(default), _names(default))])

    transform = scene.view_settings.view_transform
    if transform != 'Standard':
        unlit = {slot.material.name for ob in objects for slot in ob.material_slots
                 if slot.material and _unlit(slot.material)}
        if unlit:
            found.append(["W", "tone-mapped",
                          "view transform {:s} changes the colors chosen for unlit materials "
                          "({:s}), use Standard to keep them".format(transform, _names(unlit))])
    return found


# -----------------------------------------------------------------------------
# The frames

def _frame_files(directory):
    """{frame number: file name} of the PNG files in the directory."""
    files = {}
    for name in sorted(os.listdir(directory)) if os.path.isdir(directory) else []:
        digits = re.findall(r"\d+", os.path.splitext(name)[0])
        if name.lower().endswith(".png") and digits:
            files[int(digits[-1])] = name
    return files


def _small(pixels, width=160):
    step = max(1, pixels.shape[1] // width)
    return pixels[::step, ::step, :3]


def qc_frames(directory, expect=None):
    import numpy as np
    scene = bpy.context.scene
    found = []
    files = _frame_files(directory)
    if expect is None:
        expect = scene.frame_end - scene.frame_start + 1
    if not files:
        return [["E", "missing-frames", "no frames in " + directory]]
    numbers = sorted(files)
    gaps = sorted(set(range(numbers[0], numbers[-1] + 1)) - set(numbers))
    if gaps:
        found.append(["E", "missing-frames", "frames are missing in the row: " + _ranges(gaps)])
    elif len(numbers) != expect:
        found.append(["E", "missing-frames", "{:d} frames, the scene has {:d}".format(
            len(numbers), expect)])

    size_want = (round(scene.render.resolution_x * scene.render.resolution_percentage / 100),
                 round(scene.render.resolution_y * scene.render.resolution_percentage / 100))
    codes = {}
    sizes = set()
    previous = None
    steps = []
    for number in numbers:
        pixels = aif_pixels(os.path.join(directory, files[number]))  # noqa: F821, from kit.py
        sizes.add((pixels.shape[1], pixels.shape[0]))
        small = _small(pixels)
        luma = small @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
        low, high = np.percentile(luma, [5, 95])
        pink = ((small[:, :, 0] > 0.9) & (small[:, :, 1] < 0.15) & (small[:, :, 2] > 0.9)).mean()
        if small.max() < 0.02:
            codes.setdefault("black-frame", []).append(number)
        elif small.reshape(-1, 3).std(axis=0).max() < 0.004:
            codes.setdefault("single-color", []).append(number)
        else:
            if luma.mean() < 0.1:
                codes.setdefault("dark", []).append(number)
            if (small.min(axis=2) > 0.98).mean() > 0.4:
                codes.setdefault("blown-out", []).append(number)
            if high - low < 0.08:
                codes.setdefault("low-contrast", []).append(number)
        if pink > 0.01:
            codes.setdefault("missing-texture", []).append(number)
        if previous is not None and previous.shape == small.shape:
            steps.append((number, float(np.abs(small - previous).mean())))
        previous = small

    if sizes != {size_want}:
        found.append(["E", "wrong-size", "frames are {:s}, the scene is set to {:d}x{:d}".format(
            ", ".join("{:d}x{:d}".format(*s) for s in sorted(sizes)), *size_want)])
    texts = {
        "black-frame": ("E", "black frames: "),
        "single-color": ("E", "frames with one plain color and nothing else: "),
        "missing-texture": ("W", "the pink of a missing texture or a failed shader in frames: "),
        "dark": ("W", "very dark frames: "),
        "blown-out": ("W", "large areas of pure white in frames: "),
        "low-contrast": ("W", "hardly any contrast in frames: "),
    }
    for code, (level, text) in texts.items():
        if code in codes:
            found.append([level, code, text + _ranges(codes[code])])
    if steps:
        if max(step for _number, step in steps) < 1e-4:
            found.append(["W", "no-motion", "all {:d} frames show the same picture".format(
                len(numbers))])
        else:
            median = float(np.median([step for _number, step in steps]))
            jumps = [number for number, step in steps if step > max(0.08, 6.0 * median)]
            if jumps:
                found.append(["W", "jump", "the picture jumps at frames: " + _ranges(jumps)])
    return found


# -----------------------------------------------------------------------------
# The video

def _video_frame(video, frame, size, fps):
    """Decode one frame of the video with the sequencer of Blender."""
    import tempfile
    scene = bpy.data.scenes.new("QC")
    try:
        scene.render.resolution_x, scene.render.resolution_y = size
        scene.render.resolution_percentage = 100
        scene.render.fps = max(1, round(fps))
        scene.render.fps_base = scene.render.fps / fps
        scene.view_settings.view_transform = 'Standard'
        scene.render.image_settings.file_format = 'PNG'
        editor = scene.sequence_editor_create()
        editor.strips.new_movie("Video", video, 1, 1)
        with tempfile.TemporaryDirectory() as directory:
            scene.render.filepath = os.path.join(directory, "frame.png")
            # As the scene of the context. Passed to the operator by name, the strip would
            # show the frame that the scene in the window is at.
            with bpy.context.temp_override(scene=scene):
                scene.frame_set(frame)
                bpy.ops.render.render(write_still=True)
            return aif_pixels(scene.render.filepath)  # noqa: F821, from kit.py
    finally:
        bpy.data.scenes.remove(scene)


def qc_video(video, directory):
    import numpy as np
    if not os.path.isfile(video) or os.path.getsize(video) == 0:
        return [["E", "video-missing", "no video file at " + video]]
    try:
        clip = bpy.data.movieclips.load(video)
    except RuntimeError:
        return [["E", "video-unreadable", "the video file can not be read"]]
    try:
        frames, size, fps = clip.frame_duration, tuple(clip.size), clip.fps
    finally:
        bpy.data.movieclips.remove(clip)
    if not frames or not size[0] or not size[1] or not fps:
        return [["E", "video-unreadable", "the video file can not be read"]]

    scene = bpy.context.scene
    found = []
    files = _frame_files(directory)
    numbers = sorted(files)
    if frames != len(numbers):
        found.append(["E", "video-frames", "the video has {:d} frames, there are {:d} frame "
                      "files".format(frames, len(numbers))])
    fps_want = scene.render.fps / scene.render.fps_base
    if not math.isclose(fps, fps_want, abs_tol=0.01):
        found.append(["E", "video-rate", "the video runs at {:g} frames per second, the scene at "
                      "{:g}".format(fps, fps_want)])
    if not numbers:
        return found
    first = aif_pixels(os.path.join(directory, files[numbers[0]]))  # noqa: F821, from kit.py
    if size != (first.shape[1], first.shape[0]):
        found.append(["E", "video-size", "the video is {:d}x{:d}, the frames are {:d}x{:d}".format(
            *size, first.shape[1], first.shape[0])])
    if found:
        return found

    # The same picture in the file as in the frames? Checked at the start, middle and end.
    differ = []
    for index in sorted({0, frames // 2, frames - 1}):
        source = _small(aif_pixels(os.path.join(directory, files[numbers[index]])))  # noqa: F821
        decoded = _small(_video_frame(video, index + 1, size, fps))
        if float(np.abs(source - decoded).mean()) > 0.05:
            differ.append(index + 1)
    if differ:
        found.append(["E", "video-content", "the video shows another picture than the frame "
                      "files at video frames: " + _ranges(differ)])
    return found


def qc_run(directory=None, video=None, expect=None):
    found = qc_scene()
    if directory:
        found += qc_frames(directory, expect)
        if video:
            found += qc_video(video, directory)
    return found
