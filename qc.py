"""Quality gate for what the agent made. client.py loads this into Blender after kit.py.

It finds output that is broken: missing or black frames, a file that is gone, an empty camera
view, lit materials without light, frames that repeat or flicker, a video that does not match
its frames. The scene is checked before rendering, so a broken scene costs no render. It can
not tell a good picture from a dull one, that stays a job for a person (see `client.py sheet`).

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
# Modifiers that change the object from frame to frame without a key. Geometry nodes may read
# the scene time, nobody can tell from outside.
_SIMULATIONS = {'FLUID', 'CLOTH', 'SOFT_BODY', 'DYNAMIC_PAINT', 'OCEAN', 'NODES', 'WAVE', 'BUILD',
                'EXPLODE', 'PARTICLE_SYSTEM', 'MESH_CACHE', 'MESH_SEQUENCE_CACHE'}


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


def _output(material):
    """The Material Output node that the render uses, picked as Blender does, or None."""
    target = 'CYCLES' if bpy.context.scene.render.engine == 'CYCLES' else 'EEVEE'
    nodes = [node for node in material.node_tree.nodes
             if node.type == 'OUTPUT_MATERIAL' and node.target in {'ALL', target}]
    # An output for this engine wins over one for all engines, then the active one.
    return max(nodes, key=lambda node: (node.target == target, node.is_active_output),
               default=None)


def _gets_shader(material):
    """True when the output gets a surface or, for fog and smoke, a volume."""
    output = _output(material)
    return output is not None and (output.inputs["Surface"].is_linked or
                                   output.inputs["Volume"].is_linked)


def _unlit(material):
    """True when the material shows a color of its own, without light (flat, toon, gradient)."""
    output = material.node_tree and _output(material)
    if output is None or not output.inputs["Surface"].is_linked:
        return False
    return output.inputs["Surface"].links[0].from_node.type == 'EMISSION'


def _shaded(node):
    """True for a node whose result depends on light: a BSDF, also inside a node group."""
    if node.type == 'GROUP':
        return node.node_tree is not None and any(_shaded(n) for n in node.node_tree.nodes)
    if node.type in {'BSDF_TRANSPARENT', 'BSDF_RAY_PORTAL'}:
        return False  # see-through, the same with and without light
    return node.type.startswith('BSDF_') or node.type in {'SUBSURFACE_SCATTERING', 'EEVEE_SPECULAR'}


def _needs_light(material):
    """True when light shades the surface: a BSDF behind the output, as in toon or Principled."""
    if material.node_tree is None:
        return True  # Blender shades it as a plain diffuse surface
    output = _output(material)
    links = list(output.inputs["Surface"].links) if output else []
    done = set()
    while links:
        node = links.pop().from_node
        if node.name not in done:
            done.add(node.name)
            if _shaded(node):
                return True
            links += [link for socket in node.inputs for link in socket.links]
    return False


def _world_light(world):
    """About how much light the world gives: strength times the brightest color channel."""
    if world is None:
        return 0.0
    if world.node_tree is None:
        return max(world.color)
    output = next((node for node in world.node_tree.nodes
                   if node.type == 'OUTPUT_WORLD' and node.is_active_output), None)
    if output is None or not output.inputs["Surface"].is_linked:
        return 0.0
    node = output.inputs["Surface"].links[0].from_node
    color, strength = node.inputs.get("Color"), node.inputs.get("Strength")
    # A sky texture, an HDRI, a mix: taken to give light, there is no cheap way to tell.
    if node.type != 'BACKGROUND' or color.is_linked or strength.is_linked:
        return 1.0
    return strength.default_value * max(color.default_value[:3])


def _scene_animated(scene):
    """True when something can change between frames: a key, driver, simulation or video."""
    if any(ob.particle_systems or ob.rigid_body or
           any(mod.type in _SIMULATIONS for mod in ob.modifiers) for ob in bpy.data.objects):
        return True
    ids = [scene, scene.world, *bpy.data.node_groups, *bpy.data.textures]
    for ob in bpy.data.objects:
        materials = [slot.material for slot in ob.material_slots if slot.material]
        ids += [ob, ob.data, getattr(ob.data, "shape_keys", None), *materials,
                *(mat.node_tree for mat in materials)]
    if scene.world:
        ids.append(scene.world.node_tree)
    for data in ids:
        anim = getattr(data, "animation_data", None)
        if anim and (anim.action or anim.drivers or anim.nla_tracks):
            return True
    # Video strips and movie or image sequence textures change by themselves.
    editor = scene.sequence_editor
    return bool(editor and editor.strips_all) or any(
        image.source in {'MOVIE', 'SEQUENCE'} and image.users for image in bpy.data.images)


def _extent(ob):
    """Size of the evaluated object along its own axes, in world units."""
    box = ob.bound_box
    return [(max(c[i] for c in box) - min(c[i] for c in box)) * abs(s)
            for i, s in enumerate(ob.matrix_world.to_scale())]


def _around(ob, point):
    """True when the point lies inside the box around the evaluated object."""
    local = ob.matrix_world.inverted_safe() @ point
    box = ob.bound_box
    return all(min(c[i] for c in box) <= local[i] <= max(c[i] for c in box) for i in range(3))


def _missing_files():
    """Names of the files, besides images, that the scene uses and that are gone."""
    def gone(path, library):
        return not os.path.exists(bpy.path.abspath(path, library=library))
    lost = [lib.filepath for lib in bpy.data.libraries if gone(lib.filepath, lib.parent)]
    for items in (bpy.data.fonts, bpy.data.sounds, bpy.data.movieclips, bpy.data.volumes,
                  bpy.data.cache_files):
        lost += [item.filepath for item in items
                 if item.users and item.filepath not in {"", "<builtin>"} and
                 not getattr(item, "packed_file", None) and gone(item.filepath, item.library)]
    return [os.path.basename(path) for path in lost]


def qc_scene():
    scene = bpy.context.scene
    found = []
    objects = [ob for ob in scene.objects if _renders(ob)]

    if scene.frame_end < scene.frame_start:
        found.append(["E", "frame-range", "the scene ends at frame {:d}, before it starts at "
                      "{:d}".format(scene.frame_end, scene.frame_start)])

    seen, sized, inside = set(), set(), set()
    if scene.camera is None:
        found.append(["E", "no-camera", "the scene has no camera, nothing can be rendered"])
    else:
        frame_before = scene.frame_current
        for frame in sorted({scene.frame_start, (scene.frame_start + scene.frame_end) // 2,
                             scene.frame_end}):
            scene.frame_set(frame)
            depsgraph = bpy.context.evaluated_depsgraph_get()
            camera = scene.camera.evaluated_get(depsgraph)
            eye = camera.matrix_world.translation
            for ob in objects:
                evaluated = ob.evaluated_get(depsgraph)
                if _in_view(scene, camera, evaluated):
                    seen.add(ob.name)
                extent = _extent(evaluated)
                # Flat in one axis is a plane. Flat in two is a line or a point: nothing shows.
                if sum(size > 1e-6 for size in extent) >= 2:
                    sized.add(ob.name)
                # Only an object with volume can have the camera inside, never a ground plane.
                if min(extent) > 1e-6 and _around(evaluated, eye):
                    inside.add(ob.name)
        scene.frame_set(frame_before)
        if not seen:
            found.append(["E", "nothing-in-view",
                          "the camera sees no object in the first, middle or last frame"])
    if inside:
        found.append(["W", "camera-inside", "the camera is inside, the view is blocked: " +
                      _names(inside)])
    tiny = seen - sized
    if tiny:
        found.append(["W", "zero-size", "zero size in every checked frame, invisible: " +
                      _names(tiny)])

    bare = [ob.name for ob in objects if ob.name in seen and
            (not ob.material_slots or any(slot.material is None for slot in ob.material_slots))]
    if bare:
        found.append(["E", "no-material", "in the picture without a material (plain gray): " +
                      _names(bare)])

    # Workbench renders with its own light and without the material nodes.
    if scene.render.engine != 'BLENDER_WORKBENCH':
        materials = {slot.material for ob in objects if ob.name in seen
                     for slot in ob.material_slots if slot.material}
        unlinked = [mat.name for mat in materials if mat.node_tree and not _gets_shader(mat)]
        if unlinked:
            found.append(["E", "material-output", "no linked Material Output, renders black: " +
                          _names(unlinked)])
        lit = [ob.name for ob in objects if ob.name in seen and any(
            slot.material and _needs_light(slot.material) for slot in ob.material_slots)]
        lights = [ob for ob in scene.objects if ob.type == 'LIGHT' and not ob.hide_render and
                  ob.data.energy > 0 and max(ob.data.color) > 0]
        if lit and not lights and _world_light(scene.world) < 0.02:
            found.append(["W", "no-light", "lit materials but no light, renders dark: " +
                          _names(lit)])

    lost = [image.name for image in bpy.data.images
            if image.source in {'FILE', 'SEQUENCE', 'MOVIE'} and image.users and
            not image.packed_file and not os.path.exists(bpy.path.abspath(image.filepath))]
    if lost:
        found.append(["E", "missing-image", "image files are missing (renders pink): " +
                      _names(lost)])
    lost = _missing_files()
    if lost:
        found.append(["E", "missing-file", "files are missing: " + _names(lost)])

    if scene.frame_end > scene.frame_start and not _scene_animated(scene):
        found.append(["W", "no-animation", "{:d} frames but nothing is animated".format(
            scene.frame_end - scene.frame_start + 1)])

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
    previous = before = None
    steps = []
    # (frame, mean brightness, change from the frame before, change from the one before that)
    rows = []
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
        step = back = None
        if previous is not None and previous.shape == small.shape:
            step = float(np.abs(small - previous).mean())
            steps.append((number, step))
        if before is not None and before.shape == small.shape:
            back = float(np.abs(small - before).mean())
        rows.append((number, float(luma.mean()), step, back))
        previous, before = small, previous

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
            # Black and plain frames are reported already, also when two of them are alike.
            broken = set(codes.get("black-frame", []) + codes.get("single-color", []))
            repeated = _stutter(rows, broken)
            if repeated:
                found.append(["W", "stutter", "frames repeat the frame before: " +
                              _ranges(repeated)])
            flickering = _flicker(rows, broken)
            if flickering:
                found.append(["W", "flicker", "the brightness flickers at frames: " +
                              _ranges(flickering)])
    return found


def _stutter(rows, broken):
    """Frames equal to the one before while the frames around them move: rendered twice.

    A pose held for three frames or more is a pause in the motion, no finding.
    """
    def still(i):
        return rows[i][2] is not None and rows[i][2] < 1e-4
    return [rows[i][0] for i in range(2, len(rows) - 1)
            if still(i) and rows[i - 1][2] is not None and not still(i - 1) and
            rows[i + 1][2] is not None and not still(i + 1) and
            not {rows[i][0], rows[i - 1][0]} & broken]


def _flicker(rows, broken):
    """Frames in a row that are each brighter or darker than both neighbors, which look alike.

    The picture comes back every other frame, so it is not motion: too few samples, two faces
    in one place, a light that blinks. One odd frame alone is a jump, so three in a row count.
    """
    def flick(i):
        (_, before, _, _), (number, luma, step, _), (_, after, step_next, back) = rows[i - 1:i + 2]
        return (None not in (step, step_next, back) and number not in broken and
                min(abs(luma - before), abs(after - luma)) > 0.02 and
                (luma - before) * (after - luma) < 0 and back < 0.5 * min(step, step_next))
    frames, run = [], []
    for i in range(1, len(rows)):
        if i < len(rows) - 1 and flick(i):
            run.append(rows[i][0])
        else:
            frames += run if len(run) >= 3 else []
            run = []
    return frames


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
