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
  viewport(shading="RENDERED", camera=True)   what people see in the window
Set `result = ...` to get a value back, print() works too.
Other commands: scene | look FILE [--frame N] | shot FILE | render DIR | video DIR FILE |
sheet DIR FILE | check [DIR] [--video FILE] | save FILE | log FILE | stats.
check prints only problems: E must be fixed, W is a hint.
"""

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


def material(name):
    mat = bpy.data.materials.new(name)
    if mat.node_tree is None:
        mat.use_nodes = True
    mat.node_tree.nodes.clear()
    return mat, mat.node_tree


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
    return mat


def flat(name, color, strength=1.0):
    mat, tree = material(name)
    emission = tree.nodes.new("ShaderNodeEmission")
    emission.inputs["Color"].default_value = (*col(color), 1)
    emission.inputs["Strength"].default_value = strength
    out = tree.nodes.new("ShaderNodeOutputMaterial")
    tree.links.new(emission.outputs[0], out.inputs[0])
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
    scene.world.use_nodes = True
    background = next(n for n in scene.world.node_tree.nodes if n.type == 'BACKGROUND')
    background.inputs["Color"].default_value = (*col(color), 1)
    background.inputs["Strength"].default_value = strength


def clear(frames=1, fps=24):
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    scene = bpy.context.scene
    scene.frame_start = 1
    scene.frame_end = frames
    scene.render.fps = fps
    # Straight moves between keyframes unless the agent asks for something else.
    bpy.context.preferences.edit.keyframe_new_interpolation_type = 'LINEAR'


def viewport(shading='RENDERED', camera=True):
    space = bpy.context.area.spaces.active
    space.shading.type = shading
    if camera:
        space.region_3d.view_perspective = 'CAMERA'
    space.overlay.show_floor = False
    space.overlay.show_axis_x = False
    space.overlay.show_axis_y = False
    bpy.ops.object.select_all(action='DESELECT')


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


def aif_look(path, width=480, frame=None):
    """Render one frame small. Returns [width, height] of the picture."""
    import tempfile
    scene = bpy.context.scene
    render = scene.render
    before = (render.filepath, render.resolution_percentage, scene.frame_current)
    with tempfile.TemporaryDirectory() as directory:
        png = os.path.join(directory, "look.png")
        try:
            render.resolution_percentage = max(1, min(100, math.ceil(100 * width / render.resolution_x)))
            aif_render_frame(scene.frame_current if frame is None else frame, png)
        finally:
            render.filepath, render.resolution_percentage = before[:2]
            scene.frame_set(before[2])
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
