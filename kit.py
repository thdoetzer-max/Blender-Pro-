"""Helper kit that client.py loads into Blender, so the agent does not have to send it.

The helpers run in a namespace of their own and are copied into the one the agent's code runs
in. So a variable of the agent with the name of a helper (`col`, `key`, `camera`) costs it that
one helper and breaks nothing else. REFERENCE below is what the
agent has to read to use them (`client.py help`). Keep it short: it is the price of the kit in
every session. Only general helpers belong here, nothing that is made for one scene.
"""

REFERENCE = """\
Code sent with `client.py run` already has bpy, math, random, Vector and these helpers.
Colors are sRGB hex strings. rot= is in degrees, all else is as in bpy (radians).
A helper name you assign to is your variable from then on (back with name = _aif["name"]),
the other helpers keep working.
  clear(frames=1, fps=24)      remove all objects, set the frame range
  toon(name, base, shadow, split=0.35)   material with two flat colors, needs a light
  flat(name, color, strength=1)          material with one unlit color
  gradient(name, [(pos, color), ...], axis="Y")   unlit gradient across the object
  ink(ob, width=0.03)          dark outline around a mesh object
  add(kind, mat, name=None, loc=(0,0,0), rot=(0,0,0), scale=None, smooth=None,
      ink_width=None, shadow=None, **op)   new mesh object; kind: plane cube circle sphere
      ico cylinder cone; **op goes to the mesh operator (size=, radius=, vertices=, depth=)
  light(kind, name, energy, loc=(0,0,0), rot=(0,0,0), **data)   kind: SUN POINT SPOT AREA
  world(color, strength=1)     background color
  key(ob, frame, *paths, **values)   set values and keyframe them: key(ob, 24, location=(0,0,2))
  camera(loc, target, lens=35) camera that keeps looking at the point target
  render_setup(width, height, fps=24, samples=32, flat_colors=True)
  frame(objects=None, cam=None, margin=0.1)  dolly camera to fit them; None: all but big planes
Set `result = ...` to get a value back, print() works too.
Other commands: start | stop | scene | inspect NAME | look FILE [--frame N] [--fast] |
render DIR | video DIR FILE | sheet DIR FILE | check [DIR] [--video FILE] | save FILE |
checkpoint [NAME] | restore NAME | stats. run stops code after --timeout S (600, 0: never).
check prints only problems: E must be fixed, W is a hint.
"""

import contextlib
import math
import os
import random  # noqa: F401, for the code of the agent

import bpy
from mathutils import Vector  # noqa: F401, for the code of the agent


def col(text):
    """sRGB hex color to linear RGB."""
    def lin(c):
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    text = text.lstrip("#")
    return tuple(lin(int(text[i:i + 2], 16) / 255.0) for i in (0, 2, 4))


def _nodes(owner):
    """The node tree of a material or world. Blender 5 always uses it and warns about use_nodes."""
    if bpy.app.version < (5, 0, 0) and not owner.use_nodes:
        owner.use_nodes = True
    return owner.node_tree


def material(name):
    mat = bpy.data.materials.new(name)
    tree = _nodes(mat)
    tree.nodes.clear()
    return mat, tree


def toon(name, base, shadow, split=0.35):
    """Two flat colors: lit and shadow. Diffuse light is turned into a hard step."""
    mat, tree = material(name)
    diffuse = tree.nodes.new("ShaderNodeBsdfDiffuse")
    diffuse.inputs["Color"].default_value = (1, 1, 1, 1)
    to_rgb = tree.nodes.new("ShaderNodeShaderToRGB")
    ramp = tree.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = 'CONSTANT'
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (*col(shadow), 1)
    ramp.color_ramp.elements[1].position = split
    ramp.color_ramp.elements[1].color = (*col(base), 1)
    emission = tree.nodes.new("ShaderNodeEmission")
    out = tree.nodes.new("ShaderNodeOutputMaterial")
    tree.links.new(diffuse.outputs[0], to_rgb.inputs[0])
    tree.links.new(to_rgb.outputs[0], ramp.inputs[0])
    tree.links.new(ramp.outputs[0], emission.inputs[0])
    tree.links.new(emission.outputs[0], out.inputs[0])
    # Workbench (look --fast) shows the display color, it does not read the nodes.
    mat.diffuse_color = (*col(base), 1)
    return mat


def flat(name, color, strength=1.0):
    mat, tree = material(name)
    emission = tree.nodes.new("ShaderNodeEmission")
    emission.inputs["Color"].default_value = (*col(color), 1)
    emission.inputs["Strength"].default_value = strength
    out = tree.nodes.new("ShaderNodeOutputMaterial")
    tree.links.new(emission.outputs[0], out.inputs[0])
    mat.diffuse_color = (*col(color), 1)
    return mat


def gradient(name, stops, axis="Y"):
    """Unlit gradient along one axis of the object, stops are (position 0 to 1, color)."""
    mat, tree = material(name)
    coords = tree.nodes.new("ShaderNodeTexCoord")
    split = tree.nodes.new("ShaderNodeSeparateXYZ")
    ramp = tree.nodes.new("ShaderNodeValToRGB")
    stops = sorted(stops)
    elements = ramp.color_ramp.elements
    while len(elements) < len(stops):
        elements.new(1.0)
    for element, (position, color) in zip(elements, stops):
        element.position = position
        element.color = (*col(color), 1)
    emission = tree.nodes.new("ShaderNodeEmission")
    out = tree.nodes.new("ShaderNodeOutputMaterial")
    tree.links.new(coords.outputs["Generated"], split.inputs[0])
    tree.links.new(split.outputs[axis], ramp.inputs[0])
    tree.links.new(ramp.outputs[0], emission.inputs[0])
    tree.links.new(emission.outputs[0], out.inputs[0])
    mat.diffuse_color = (*col(stops[len(stops) // 2][1]), 1)
    return mat


def _radians(angles):
    return tuple(math.radians(a) for a in angles)


def ink(ob, width=0.03):
    """Ink outline: a second, slightly larger hull that is only visible from the inside."""
    mat = bpy.data.materials.get("Ink")
    if mat is None:
        mat = flat("Ink", "#1c1626")
        mat.use_backface_culling = True
        # For shadows too. Otherwise the hull shades the object it surrounds, and the object
        # shows nothing but its shadow color.
        mat.use_backface_culling_shadow = True
    ob.data.materials.append(mat)
    mod = ob.modifiers.new("Ink", 'SOLIDIFY')
    mod.thickness = width
    mod.offset = 1.0
    mod.use_flip_normals = True
    mod.use_rim = False
    mod.material_offset = len(ob.data.materials) - 1
    ob.visible_shadow = True
    return ob


def finish(mat, smooth=True, name=None):
    """Give the object that an operator just added its material and name."""
    ob = bpy.context.active_object
    ob.data.materials.append(mat)
    if smooth:
        ob.data.shade_smooth()
    if name:
        ob.name = name
    return ob


_ADD = {
    "plane": ("primitive_plane_add", False),
    "cube": ("primitive_cube_add", False),
    "circle": ("primitive_circle_add", False),
    "sphere": ("primitive_uv_sphere_add", True),
    "ico": ("primitive_ico_sphere_add", True),
    "cylinder": ("primitive_cylinder_add", True),
    "cone": ("primitive_cone_add", True),
}


def add(kind, mat, name=None, loc=(0, 0, 0), rot=(0, 0, 0), scale=None, smooth=None,
        ink_width=None, shadow=None, **op):
    operator, smooth_default = _ADD[kind]
    getattr(bpy.ops.mesh, operator)(location=loc, rotation=_radians(rot), **op)
    ob = finish(mat, smooth_default if smooth is None else smooth, name)
    if scale is not None:
        ob.scale = scale
    if ink_width:
        ink(ob, ink_width)
    if shadow is not None:
        ob.visible_shadow = shadow
    return ob


def key(ob, frame, *paths, **values):
    """Keyframe the given paths as they are, and the given values after setting them."""
    for path in paths:
        ob.keyframe_insert(path, frame=frame)
    for path, value in values.items():
        setattr(ob, path, value)
        ob.keyframe_insert(path, frame=frame)
    return ob


def light(kind, name, energy, loc=(0, 0, 0), rot=(0, 0, 0), **data):
    bpy.ops.object.light_add(type=kind, location=loc, rotation=_radians(rot))
    ob = bpy.context.active_object
    ob.name = name
    ob.data.energy = energy
    for path, value in data.items():
        setattr(ob.data, path, value)
    return ob


def world(color, strength=1.0):
    scene = bpy.context.scene
    if scene.world is None:
        scene.world = bpy.data.worlds.new("World")
    background = next(n for n in _nodes(scene.world).nodes if n.type == 'BACKGROUND')
    background.inputs["Color"].default_value = (*col(color), 1)
    background.inputs["Strength"].default_value = strength
    # The background of Workbench (look --fast).
    scene.world.color = col(color)


def clear(frames=1, fps=24):
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    scene = bpy.context.scene
    scene.frame_start = 1
    scene.frame_end = frames
    scene.render.fps = fps
    # Straight moves between keyframes unless the agent asks for something else.
    bpy.context.preferences.edit.keyframe_new_interpolation_type = 'LINEAR'


def camera(loc, target, lens=35):
    aim = bpy.data.objects.new("Camera Target", None)
    bpy.context.collection.objects.link(aim)
    aim.location = target
    bpy.ops.object.camera_add(location=loc)
    cam = bpy.context.active_object
    cam.data.lens = lens
    track = cam.constraints.new('TRACK_TO')
    track.target = aim
    track.track_axis = 'TRACK_NEGATIVE_Z'
    track.up_axis = 'UP_Y'
    bpy.context.scene.camera = cam
    return cam


_GEOMETRY_TYPES = {'MESH', 'CURVE', 'SURFACE', 'FONT', 'META'}


def _has_surface(ob):
    if ob.hide_render or ob.type not in _GEOMETRY_TYPES:
        return False
    return ob.type != 'MESH' or len(ob.data.polygons) > 0


def _subjects(scene, depsgraph):
    """What frame() fits by default: every object with a surface, except planes (a mesh whose
    box is under 1 % as thick as it is long) that are longer than every solid object, such as
    ground, sky and backdrop. A scene of planes only keeps them all."""
    sides = {ob: sorted(ob.evaluated_get(depsgraph).dimensions) for ob in scene.objects
             if _has_surface(ob)}
    flat = {ob for ob, s in sides.items() if ob.type == 'MESH' and s[0] < 0.01 * s[2]}
    solid = max((s[2] for ob, s in sides.items() if ob not in flat), default=None)
    if solid is None:
        return list(sides)
    return [ob for ob, s in sides.items() if ob not in flat or s[2] <= solid]


def _aim(cam):
    """The point a TRACK_TO or DAMPED_TRACK constraint keeps the camera looking at, or None."""
    for con in cam.constraints:
        if (con.type in {'TRACK_TO', 'DAMPED_TRACK'} and con.target and not con.mute and
                con.influence > 0):
            return con.target.matrix_world.translation
    return None


def frame(objects=None, cam=None, margin=0.1):
    """Move the camera along its view until the boxes of the objects (at the current frame) just
    fit into the picture, with `margin` of its width and height free at each side. The camera
    keeps its direction: a tracking camera moves on the line to its target, and stops before
    it. An orthographic camera gets a new scale."""
    if not 0 <= margin < 0.5:
        raise ValueError("margin is a share of the picture, 0 to 0.5")
    scene = bpy.context.scene
    cam = cam or scene.camera
    depsgraph = bpy.context.evaluated_depsgraph_get()
    if objects is None:
        objects = _subjects(scene, depsgraph)
    # The orientation that the constraints give, in view coordinates: the camera looks along -Z.
    view = cam.evaluated_get(depsgraph).matrix_world.normalized()
    to_view = view.inverted()
    points = [to_view @ (ob.matrix_world @ Vector(corner))
              for ob in (o.evaluated_get(depsgraph) for o in objects) for corner in ob.bound_box]
    if not points:
        raise ValueError("frame() has no objects to fit")
    data = cam.data
    corners = data.view_frame(scene=scene)
    xs, ys = [v.x for v in corners], [v.y for v in corners]
    dx, dy = margin * (max(xs) - min(xs)), margin * (max(ys) - min(ys))
    left, right, bottom, top = min(xs) + dx, max(xs) - dx, min(ys) + dy, max(ys) - dy
    near = data.clip_start * 1.1
    if data.type == 'ORTHO':
        # The frame grows with the scale, the distance does not matter.
        data.ortho_scale *= max(1e-6, max(max(p.x / right, p.x / left, p.y / top, p.y / bottom)
                                          for p in points))
        forward = min(0.0, min(-p.z - near for p in points))
    else:
        depth = -corners[0].z
        left, right, bottom, top = (s / depth for s in (left, right, bottom, top))
        # A point is inside at a distance of x / right or more (and so on for each side). Moving
        # forward takes the same off the distance of every point.
        forward = min(-p.z - max(p.x / right, p.x / left, p.y / top, p.y / bottom, near)
                      for p in points)
    target = _aim(cam)
    if target is not None:
        # Past its target, the constraint would turn the camera around.
        ahead = -(to_view @ target).z
        forward = min(forward, ahead - max(near, 0.01 * ahead))
    step = view.to_3x3() @ Vector((0.0, 0.0, -forward))
    if cam.parent:
        step = (cam.parent.matrix_world @ cam.matrix_parent_inverse).to_3x3().inverted() @ step
    cam.location += step
    data.clip_end = max(data.clip_end, 1.1 * (max(-p.z for p in points) - forward))
    bpy.context.view_layer.update()
    return cam


def render_setup(width, height, fps=24, samples=32, flat_colors=True):
    scene = bpy.context.scene
    engines = [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items]
    scene.render.engine = 'BLENDER_EEVEE' if 'BLENDER_EEVEE' in engines else 'BLENDER_EEVEE_NEXT'
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.fps = fps
    scene.render.image_settings.file_format = 'PNG'
    scene.eevee.taa_render_samples = samples
    if flat_colors:
        # No tone mapping, so the colors on screen are the colors that were chosen.
        scene.view_settings.view_transform = 'Standard'
        scene.view_settings.look = 'None'
    return scene.render.engine


# -----------------------------------------------------------------------------
# Used by the commands of client.py

def aif_scene(limit=25):
    """A summary of the scene that is short enough to read often."""
    scene = bpy.context.scene
    render = scene.render
    kinds = {}
    for ob in scene.objects:
        kinds[ob.type] = kinds.get(ob.type, 0) + 1
    lines = [
        "frames {:d}-{:d} at {:d} fps, now {:d}; render {:d}x{:d} {:s}; camera {:s}".format(
            scene.frame_start, scene.frame_end, render.fps, scene.frame_current,
            render.resolution_x, render.resolution_y, render.engine,
            scene.camera.name if scene.camera else "NONE"),
        "objects: " + (", ".join("{:d} {:s}".format(n, k.lower()) for k, n in sorted(kinds.items()))
                       or "none"),
    ]
    # Objects that share a name up to the number are listed once.
    groups = {}
    for ob in scene.objects:
        groups.setdefault(ob.name.split(".")[0], []).append(ob)
    for i, (name, obs) in enumerate(groups.items()):
        if i == limit:
            lines.append("... and {:d} more names".format(len(groups) - limit))
            break
        ob = obs[0]
        text = "{:s} {:s} at ({:.1f}, {:.1f}, {:.1f})".format(name, ob.type.lower(), *ob.location)
        if len(obs) > 1:
            text = "{:s} x{:d}, first {:s}".format(name, len(obs), text[len(name) + 1:])
        if ob.animation_data and ob.animation_data.action:
            text += " animated"
        lines.append(text)
    return "\n".join(lines)


def _num(value):
    """2 decimals at most, no trailing zeros: 2.50 -> 2.5, 1.00 -> 1, -0.00 -> 0."""
    text = "{:.2f}".format(value).rstrip("0").rstrip(".")
    return "0" if text == "-0" else text


def _vec(values):
    return "(" + ", ".join(_num(v) for v in values) + ")"


def _type_name(item):
    """"Ink (Solidify)" for a modifier or constraint, just the name when it says the type."""
    kind = item.bl_rna.properties["type"].enum_items[item.type].name
    return item.name if kind.startswith(item.name.split(".")[0]) else "{:s} ({:s})".format(
        item.name, kind)


def _animated(owner, prefix=""):
    """["location 1-24", ...]: the animated paths and the frames of their first and last key."""
    from bpy_extras import anim_utils
    data = getattr(owner, "animation_data", None)
    if not data or not data.action:
        return []
    bag = anim_utils.action_get_channelbag_for_slot(data.action, data.action_slot)
    spans = {}
    for curve in bag.fcurves if bag else ():
        start, end = curve.range()
        low, high = spans.get(curve.data_path, (start, end))
        spans[curve.data_path] = (min(low, start), max(high, end))
    return [prefix + path + " " + _num(low) + ("" if high == low else "-" + _num(high))
            for path, (low, high) in spans.items()]


def _kind(ob):
    if ob.type == 'LIGHT':
        return "{:s} light, energy {:s},".format(ob.data.type.lower(), _num(ob.data.energy))
    if ob.type == 'CAMERA':
        data = ob.data
        kind = "scene camera" if bpy.context.scene.camera == ob else "camera"
        if data.type == 'PERSP':
            return "{:s} {:s} mm".format(kind, _num(data.lens))
        return "{:s} {:s} {:s}".format(kind, data.type.lower(), _num(data.ortho_scale))
    return ob.type.lower()


def _facts(ob):
    """One to three lines about the object, what has its default value is left out."""
    head = "{:s}: {:s} at {:s}".format(ob.name, _kind(ob), _vec(ob.location))
    if len(ob.rotation_mode) == 3:
        rotation = ob.rotation_euler
    else:
        rotation = ob.matrix_basis.to_quaternion().to_euler()
    # A tracking constraint replaces the rotation, its own value would only mislead.
    if any(abs(a) > 1e-5 for a in rotation) and _aim(ob) is None:
        head += " rot " + _vec(math.degrees(a) for a in rotation)
    if any(abs(s - 1) > 1e-5 for s in ob.scale):
        head += " scale " + _vec(ob.scale)
    if ob.type in _GEOMETRY_TYPES and any(ob.dimensions):
        head += " size " + _vec(ob.dimensions)
    if ob.parent:
        head += ", parent " + ob.parent.name
    details = []
    if ob.type == 'MESH':
        faces = len(ob.data.polygons)
        details.append("{:d} verts, {:d} face{:s}".format(
            len(ob.data.vertices), faces, "" if faces == 1 else "s"))
    if ob.material_slots:
        details.append("materials " + ", ".join(
            slot.material.name if slot.material else "(empty)" for slot in ob.material_slots))
    elif ob.type in _GEOMETRY_TYPES:
        details.append("no material")
    if ob.modifiers:
        details.append("modifiers " + ", ".join(
            _type_name(m) + ("" if m.show_render else " off") for m in ob.modifiers))
    if ob.constraints:
        details.append("constraints " + ", ".join(
            _type_name(c) + (" -> " + c.target.name if getattr(c, "target", None) else "") +
            (" muted" if c.mute else "") for c in ob.constraints))
    shown = ob.name in bpy.context.view_layer.objects and not ob.hide_get()
    hidden = [where for where, hide in (("render", ob.hide_render),
                                        ("viewport", ob.hide_viewport or not shown)) if hide]
    if hidden:
        details.append("hidden in " + " and ".join(hidden))
    lines = [head] + (["  " + "; ".join(details)] if details else [])
    paths = _animated(ob) + _animated(ob.data, "data.")
    if paths:
        lines.append("  animated " + ", ".join(paths[:6]) + (" ..." if len(paths) > 6 else ""))
    return lines


def aif_inspect(pattern, limit=8):
    """Facts about the objects whose names match the pattern (* and ? work).

    Returns [found, text]. Without a match the text is one line with names that come close.
    """
    import difflib
    import fnmatch
    import re
    scene = bpy.context.scene
    # The values of animated objects at the current frame, not the last ones keyed.
    scene.frame_set(scene.frame_current)
    names = sorted(ob.name for ob in scene.objects)
    matches = [name for name in names if fnmatch.fnmatchcase(name, pattern)]
    if not matches:
        close = difflib.get_close_matches(re.sub(r"[*?\[\]]", "", pattern), names, 3)
        return [False, "no object {:s}{:s}".format(
            pattern, ", close: " + ", ".join(close) if close else "")]
    lines = []
    for name in matches[:limit]:
        lines += _facts(scene.objects[name])
    if len(matches) > limit:
        lines.append("... and {:d} more".format(len(matches) - limit))
    return [True, "\n".join(lines)]


def aif_render_frame(frame, path):
    scene = bpy.context.scene
    scene.frame_set(frame)
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)


def aif_pixels(path):
    """Image file -> array (height, width, 4), top row first, values as stored (0 to 1)."""
    import numpy as np
    image = bpy.data.images.load(path, check_existing=False)
    try:
        width, height = image.size
        data = np.empty(width * height * 4, dtype=np.float32)
        image.pixels.foreach_get(data)
    finally:
        bpy.data.images.remove(image)
    return data.reshape(height, width, 4)[::-1]


def aif_save_image(pixels, path, quality=85):
    """Array (height, width, 3 or 4), top row first -> JPEG or PNG file, by the file ending."""
    import numpy as np
    height, width = pixels.shape[:2]
    data = np.ones((height, width, 4), dtype=np.float32)
    data[:, :, :pixels.shape[2]] = pixels
    image = bpy.data.images.new("aif_save", width, height)
    try:
        image.pixels.foreach_set(data[::-1].ravel())
        image.file_format = 'PNG' if path.lower().endswith(".png") else 'JPEG'
        image.save(filepath=path, quality=quality)
    finally:
        bpy.data.images.remove(image)
    return [width, height]


def _shrink(pixels, width):
    """Nearest-neighbor resize to the given width, good enough for a preview."""
    import numpy as np
    height_new = max(1, round(pixels.shape[0] * width / pixels.shape[1]))
    rows = (np.arange(height_new) * pixels.shape[0] / height_new).astype(int)
    cols = (np.arange(width) * pixels.shape[1] / width).astype(int)
    return pixels[rows][:, cols]


def _shader_color(mat):
    """The color of the shader at the material output, when it is a plain value."""
    tree = mat.node_tree
    for node in tree.nodes if tree else ():
        if node.type == 'OUTPUT_MATERIAL' and node.is_active_output and \
                node.inputs["Surface"].is_linked:
            shader = node.inputs["Surface"].links[0].from_node
            for name in ("Base Color", "Color"):
                socket = shader.inputs.get(name)
                if socket is not None and not socket.is_linked:
                    return tuple(socket.default_value)
    return None


def _fast_settings(scene):
    """Workbench in solid colors: the layout, in a fraction of the time of a real render."""
    shading = scene.display.shading
    changes = [(scene.render, "engine", 'BLENDER_WORKBENCH'), (scene.display, "render_aa", 'FXAA'),
               (shading, "light", 'STUDIO'), (shading, "color_type", 'MATERIAL'),
               (shading, "show_shadows", False), (shading, "show_cavity", False)]
    # Workbench shows the display color of a material. The color in its nodes is closer to
    # what the real render shows, where there is one.
    for mat in bpy.data.materials:
        color = _shader_color(mat)
        if color is not None:
            changes.append((mat, "diffuse_color", color))
    # An outline (ink) is a hull whose material culls back faces, else it covers the object.
    # Workbench does not cull by material: the hulls are left out.
    for ob in scene.objects:
        slots = ob.material_slots
        for mod in ob.modifiers:
            if mod.type == 'SOLIDIFY' and mod.use_flip_normals and mod.show_render and slots:
                hull = slots[min(mod.material_offset, len(slots) - 1)].material
                if hull and hull.use_backface_culling:
                    changes.append((mod, "show_render", False))
    return changes


@contextlib.contextmanager
def _changed(changes):
    """Set (owner, name, value) for a while. Everything is put back, also after an error."""
    before = []
    try:
        for owner, name, value in changes:
            old = getattr(owner, name)
            # Arrays are views of the property, they would change along.
            before.append((owner, name, old if isinstance(old, (str, int, float)) else tuple(old)))
            setattr(owner, name, value)
        yield
    finally:
        for owner, name, value in reversed(before):
            setattr(owner, name, value)


def aif_look(path, width=480, frame=None, fast=False):
    """Render one frame small, `fast` with Workbench. Returns [width, height] of the picture."""
    import tempfile
    scene = bpy.context.scene
    render = scene.render
    # The file path as it is: aif_render_frame() sets it, it is put back afterwards.
    changes = [(render, "filepath", render.filepath), (render, "resolution_percentage", max(
        1, min(100, math.ceil(100 * width / render.resolution_x))))]
    frame_before = scene.frame_current
    with tempfile.TemporaryDirectory() as directory:
        png = os.path.join(directory, "look.png")
        try:
            with _changed(changes + (_fast_settings(scene) if fast else [])):
                aif_render_frame(frame_before if frame is None else frame, png)
        finally:
            scene.frame_set(frame_before)
        return aif_save_image(_shrink(aif_pixels(png)[:, :, :3], width), path)


def aif_sheet(directory, path, count=8, columns=4, width=320):
    """Several frames of an animation in one small picture. Returns [width, height]."""
    import numpy as np
    names = sorted(n for n in os.listdir(directory) if n.endswith(".png"))
    if not names:
        raise RuntimeError("No frames in " + directory)
    count = min(count, len(names))
    picks = [names[round(i * (len(names) - 1) / max(1, count - 1))] for i in range(count)]
    cells = [_shrink(aif_pixels(os.path.join(directory, n))[:, :, :3], width) for n in picks]
    height = cells[0].shape[0]
    rows = math.ceil(count / columns)
    sheet = np.zeros((rows * height, columns * width, 3), dtype=np.float32)
    for i, cell in enumerate(cells):
        y, x = (i // columns) * height, (i % columns) * width
        sheet[y:y + height, x:x + width] = cell[:height]
    return aif_save_image(sheet, path)


def aif_encode(directory, video, fps=None):
    """Cut the frames into an H.264 video inside Blender. Needs a Blender with FFmpeg."""
    if not bpy.app.build_options.codec_ffmpeg:
        raise RuntimeError("This Blender was built without FFmpeg")
    source = bpy.context.scene
    names = sorted(n for n in os.listdir(directory) if n.endswith(".png"))
    if not names:
        raise RuntimeError("No frames in " + directory)
    scene = bpy.data.scenes.new("Edit")
    try:
        scene.render.resolution_x = source.render.resolution_x
        scene.render.resolution_y = source.render.resolution_y
        scene.render.resolution_percentage = 100
        scene.render.fps = fps or source.render.fps
        scene.frame_start = 1
        scene.frame_end = len(names)
        scene.view_settings.view_transform = 'Standard'
        editor = scene.sequence_editor_create()
        strip = editor.strips.new_image("Frames", os.path.join(directory, names[0]), 1, 1)
        for name in names[1:]:
            strip.elements.append(name)
        image = scene.render.image_settings
        if hasattr(image, "media_type"):
            image.media_type = 'VIDEO'
        image.file_format = 'FFMPEG'
        scene.render.ffmpeg.format = 'MPEG4'
        scene.render.ffmpeg.codec = 'H264'
        scene.render.ffmpeg.constant_rate_factor = 'HIGH'
        scene.render.filepath = video
        bpy.ops.render.render(animation=True, scene=scene.name)
    finally:
        bpy.data.scenes.remove(scene)
    return len(names)


# -----------------------------------------------------------------------------
# For the commands render, preview and scene of client.py

@contextlib.contextmanager
def _png(image):
    """PNG files for a while, whatever the scene writes otherwise: the commands that read the
    frames (video, sheet, check) read PNG only."""
    before = [(name, getattr(image, name)) for name in (
        "media_type", "file_format", "color_mode", "color_depth") if hasattr(image, name)]
    try:
        if hasattr(image, "media_type"):
            image.media_type = 'IMAGE'
        image.file_format = 'PNG'
        yield
    finally:
        # In this order: a file format exists for its media type only.
        for name, value in before:
            with contextlib.suppress(TypeError):
                setattr(image, name, value)


def _render_frames(frames, path):
    """Render the frames as the PNG files path(frame). The current frame and the output path of
    the scene are put back afterwards."""
    scene = bpy.context.scene
    frame_before = scene.frame_current
    try:
        with _changed([(scene.render, "filepath", scene.render.filepath)]), \
                _png(scene.render.image_settings):
            for frame in frames:
                aif_render_frame(frame, path(frame))
    finally:
        scene.frame_set(frame_before)


def aif_render(directory, start=None, end=None, every=1, missing=False):
    """Render the frames start to end (those of the scene by default) as DIR/0001.png and so on.
    `every`: every Nth frame only. `missing`: only those that have no file yet. Returns how many
    frames were rendered."""
    scene = bpy.context.scene
    start = scene.frame_start if start is None else start
    end = scene.frame_end if end is None else end

    def path(frame):
        return os.path.join(directory, "{:04d}.png".format(frame))
    frames = [frame for frame in range(start, end + 1, every)
              if not (missing and os.path.exists(path(frame)))]
    _render_frames(frames, path)
    return len(frames)


def aif_preview(path, count=8, columns=4, width=240):
    """`count` frames from the first to the last, each `width` wide, in one picture. Rendered
    fast as by look --fast, the animation itself is not rendered. Returns [width, height]."""
    import tempfile
    scene = bpy.context.scene
    render = scene.render
    first, last = scene.frame_start, scene.frame_end
    count = max(1, min(count, last - first + 1))
    frames = sorted({round(first + i * (last - first) / max(1, count - 1)) for i in range(count)})
    changes = [(render, "resolution_percentage", max(
        1, min(100, math.ceil(100 * width / render.resolution_x))))]
    with tempfile.TemporaryDirectory() as directory:
        with _changed(changes + _fast_settings(scene)):
            _render_frames(frames, lambda frame: os.path.join(
                directory, "{:06d}.png".format(frame - first)))
        return aif_sheet(directory, path, len(frames), min(columns, len(frames)), width)


def _key_range(*owners):
    """(first, last) frame of the keys of the owners, None when none of them is animated."""
    from bpy_extras import anim_utils
    frames = []
    for owner in owners:
        data = getattr(owner, "animation_data", None)
        if data and data.action:
            bag = anim_utils.action_get_channelbag_for_slot(data.action, data.action_slot)
            for curve in bag.fcurves if bag else ():
                frames.extend(curve.range())
    return (min(frames), max(frames)) if frames else None


def aif_summary(limit=25):
    """The scene in a few short lines: frames and render settings once, then a line per name,
    with the frames of the first and the last key of what is animated. At the current frame."""
    scene = bpy.context.scene
    render = scene.render
    # Where animated objects are at this frame, not where the last key put them.
    scene.frame_set(scene.frame_current)
    size = "{:d}x{:d}".format(render.resolution_x, render.resolution_y)
    if render.resolution_percentage != 100:
        size += " at {:d}%".format(render.resolution_percentage)
    lines = ["frames {:d}-{:d} at {:s} fps, now {:d}; render {:s} {:s}; camera {:s}".format(
        scene.frame_start, scene.frame_end, _num(render.fps / render.fps_base),
        scene.frame_current, size, render.engine.replace("BLENDER_", "").lower(),
        scene.camera.name if scene.camera else "NONE")]
    # Objects that share a name up to the number are listed once.
    groups = {}
    for ob in scene.objects:
        groups.setdefault(ob.name.split(".")[0], []).append(ob)
    for name, obs in list(groups.items())[:limit]:
        ob = obs[0]
        text = "{:s} {:s} at {:s}".format(name, ob.type.lower(), _vec(ob.location))
        if len(obs) > 1:
            text = "{:s} x{:d}, first {:s}".format(name, len(obs), text[len(name) + 1:])
        keys = _key_range(ob, ob.data)
        if keys:
            text += " animated " + _num(keys[0]) + (
                "" if keys[1] == keys[0] else "-" + _num(keys[1]))
        if ob.hide_render:
            text += " hidden"
        lines.append(text)
    if len(groups) > limit:
        lines.append("... and {:d} more names".format(len(groups) - limit))
    return "\n".join(lines) if groups else lines[0] + "\nno objects"
