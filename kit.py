"""Helper kit that client.py loads into Blender, so the agent does not have to send it.

The helpers run in a namespace of their own and are copied into the one the agent's code runs
in. So a variable of the agent with the name of a helper (`col`, `key`, `camera`) costs it that
one helper and breaks nothing else. REFERENCE below is what the agent reads to use them: its
core in every session (`client.py help`), a topic or one entry when it needs them. Keep the core
short: it is the price of the kit in every session. Only general helpers belong here, nothing
that is made for one scene.

An agent often runs a step again after an error. So a helper that is given a name that exists
replaces or rebuilds what has it, and the scene does not fill up with copies (Box.001).
"""

# What `client.py help` prints, read from here without running this file. First the core, which
# the agent reads in every session: keep it short, tests/test_help.py holds its budget. Then the
# topics, each from a line "## NAME: what it holds" on; `help NAME` prints one. In a topic, a
# line with two spaces in front starts the entry of a helper (its signature as in its def, then
# at least three spaces and what it does) or of a command (its arguments as in client.py);
# lines with more spaces go on with it, `help NAME` prints that entry alone. Lines at the left
# are notes of the topic. Every helper and every command has one entry, the core's line of
# commands is made from them. A new helper or command: an entry in the topic of its area. A
# topic without entries is not listed in the core yet.
REFERENCE = """\
Code you `run` has bpy, math, random, Vector and these helpers. One expression returns its
value, else set `result = ...`; print() works. Paths are relative to your directory.
Colors: "#rrggbb", "#rgb" or (r, g, b) 0-1, sRGB (col(color): linear for bpy). rot= is in
degrees, all else as in bpy. A name that exists is replaced, a material rebuilt in place: steps
can run again. Assign to a helper's name and it is yours (back: key = _aif["key"]).
  clear(frames=1, fps=24)   remove all objects and unused data, set the frame range
  add(kind, mat, name=None, loc=(0,0,0), rot=(0,0,0), scale=None, **op)   new mesh object;
      kind: plane cube circle sphere ico cylinder cone torus monkey grid
  flat(name, color)   toon(name, base, shadow)   pbr(name, color, roughness=0.5, metallic=0)
      materials: unlit; lit and shadow color, needs a light; lit
  light(kind, name, energy, loc=(0,0,0), target=None)   kind: SUN POINT SPOT AREA
  world(color, strength=1)   background color
  camera(loc, target, lens=35)   scene camera, looks at target; frame() moves it to fit all
  key(ob, frame, location=(0,0,2), rot_z=90, interp="LINEAR")   set values, keyframe them
  render_setup(width, height, samples=32, engine="EEVEE")   or CYCLES, WORKBENCH
`check` prints only problems: E must be fixed, W is a hint.
## session: the Blender, your code, files
  start [--blender PATH]   a headless Blender, unless one runs; prints its state
  stop   quit Blender, only when the user asks
  ping   state of Blender: version, open file, pid, rss_mb (memory), up_s
  help [TOPIC|NAME ...]   the core; a topic; the entry of a helper or command
  run [FILE|-c CODE] [--timeout S] [--full] [--atomic] [--quiet]   your Python code in
      Blender, from FILE, CODE or stdin (FILE - or none); stopped after S seconds (100, 0:
      never); --full: long output is not shortened; --atomic: if it fails or is stopped, the
      scene goes back to how it was before; stderr says what it changed: + added, - removed,
      ~ moved, Box.001 copies (did it run twice?); --quiet: not that
  stats [--reset]   what this session cost you so far; --reset: then count from zero
  save FILE   save the scene as a .blend file
--pid N before a command talks to the Blender of that process, else to the newest.
Warnings about your code come on stderr: fix them, they mean deprecated or wrong API.
## objects: make, copy, place and remove objects
  clear(frames=1, fps=24)   remove all objects and unused data, set frames 1 to `frames`
  add(kind, mat, name=None, loc=(0,0,0), rot=(0,0,0), scale=None, smooth=None,
      ink_width=None, shadow=None, **op)   new mesh object; kind: plane cube circle sphere
      ico cylinder cone torus monkey grid; scale: a number or (x, y, z); smooth: True, False
      or degrees, sharper edges stay (cylinder, cone: 30); ink_width: an outline;
      shadow=False: casts none; **op goes to the mesh operator (size=, radius=, depth=, ...)
  text(body, mat, name=None, loc=(0,0,0), rot=(90,0,0), size=1, extrude=0.05,
      align="CENTER")   3D text centered on loc, read from -Y
  finish(mat, smooth=True, name=None)   give the object a bpy.ops ..._add() just made the
      material, smoothing (as in add) and name; returns it
  parent(child, parent)   child keeps its place in the world; parent None: unparent
  delete(pattern)   remove the objects matching ("Tree*"; or objects, a list) and their unused
      data; returns how many
  scatter(ob, count, area=(-5,5,-5,5), seed=0, scale=(0.8,1.2), rot_z=True, z=None)
      ob and count-1 linked copies at random in area (x0, x1, y0, y1); returns them
  ring(ob, count, radius, center=(0,0), face=True)   ob and count-1 linked copies on a
      circle, turned along it; returns them
Helpers that make something return it. scatter and ring run again replace their copies.
## modelling: the shape of objects
  modifier(ob, kind, name=None, **settings)   add a modifier, or set the one of that name:
      modifier(ob, "BEVEL", width=0.1); kind as in bpy or as Blender shows it ("Array");
      returns it
## materials: colors and materials
  col(color)   linear (r, g, b) for bpy, from "#rrggbb", "#rgb" or sRGB (r, g, b) 0-1
  flat(name, color, strength=1)   material with one unlit color
  toon(name, base, shadow, split=0.35)   two flat colors, lit and shadow; needs a light
  pbr(name, color, roughness=0.5, metallic=0, emission=None, strength=1)   lit material
      (Principled BSDF); emission: it glows in that color
  gradient(name, stops, axis="Y")   unlit gradient across the object along axis; stops:
      [(position 0-1, color), ...]
  ink(ob, width=0.03)   dark outline around a mesh object; again: the new width
  material(name)   (material, node tree) with the tree emptied, to build your own nodes
A material made again with its name is rebuilt in place, its objects keep it.
## light: lights and the world
  light(kind, name, energy, loc=(0,0,0), rot=(0,0,0), color=None, target=None, **data)
      kind: SUN POINT SPOT AREA; target (x, y, z) or an object aims it; **data sets the
      light: size=, spot_size=, ...
  world(color, strength=1)   background color, it lights the scene too
## camera: cameras and what they see
  camera(loc, target, lens=35, ortho=None, name="Camera")   scene camera that looks at
      target (point or object); ortho: orthographic with that scale
  frame(objects=None, cam=None, margin=0.1)   move the camera along its view until the
      objects (names too) just fit; None: all but big planes
  cut(frame, cam)   cam is the scene camera from frame on
## animation: keyframes
  key(ob, frame, *paths, interp="LINEAR", **values)   set values and keyframe them:
      key(ob, 24, location=(0,0,2)); one axis: location_z=2; rot=, rot_z= in degrees;
      energy=, lens= of ob.data, strength=, color= of a material or world are found;
      other paths: key(ob, 24, "data.energy") keys as is, **{"data.energy": 5} sets;
      interp until the next key: BEZIER EASE_IN EASE_OUT CONSTANT ...
## rigging: armatures and bones; no helpers yet, use bpy
## physics: rigid bodies, cloth, baking; no helpers yet, use bpy
## render: settings and output
  render_setup(width, height, fps=24, samples=32, flat_colors=True, engine="EEVEE")
      engine: EEVEE, CYCLES (CPU, denoised) or WORKBENCH; sizes rounded up to even (video);
      flat_colors: no tone mapping, the colors as chosen
  render DIR [--start N] [--end N] [--every N] [--missing]   the frames as DIR/0001.png ...;
      --every N: every Nth only, a quick look; --missing: the frames without a file
  video DIR FILE   cut the rendered frames into an H.264 video
## compositing: effects on the rendered picture; no helpers yet, use bpy
## check: see the scene and find problems
  scene   short summary of the scene
  inspect NAME   facts about objects (* and ? work), defaults left out
  look FILE [--frame N] [--width 480] [--fast]   one frame as a small picture; --fast:
      Workbench in solid colors, the layout in a fraction of the time
  preview FILE [--count 8] [--columns 4] [--width 240]   frames of the animation in one
      picture, fast like look --fast, nothing rendered
  sheet DIR FILE [--count 8] [--columns 4] [--width 320]   rendered frames in one picture
  check [DIR] [--video FILE] [--frames N]   quality gate: the scene, rendered frames and their
      video; prints only problems, E must be fixed, W is a hint; --frames: how many there are
## assets: import, export, append; no helpers yet, use bpy
## recovery: go back, stopped steps, crashes
  checkpoint [NAME]   keep the scene as it is now; no NAME: list them
  restore NAME   back to a checkpoint, your variables follow; old:NAME: of a crashed Blender
  reset   forget your variables, keep bpy and the helpers
  undo [N]   take back your last N run steps that changed the scene (1), queries are passed
      over; your variables follow, it names those whose data is gone; not past a file load
A step stopped by its timeout leaves the scene as far as the code got (run --atomic: as it
was before). A command your tool killed stops its step; the next one says so. render DIR
--missing goes on with a render.
After a crash, start names the checkpoints left.
"""

import contextlib
import math
import os
import random
import re

import bpy
from mathutils import Matrix, Vector


def col(color):
    """sRGB color to linear RGB: "#rrggbb", "#rgb" (# may be left out) or (r, g, b) from 0 to 1."""
    def lin(c):
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    if isinstance(color, str):
        match = re.fullmatch(r"#?([0-9a-fA-F]{6}|[0-9a-fA-F]{3})", color.strip())
        if not match:
            raise ValueError("bad color {!r}, use '#rrggbb'".format(color))
        text = match.group(1)
        if len(text) == 3:
            text = "".join(c * 2 for c in text)
        return tuple(lin(int(text[i:i + 2], 16) / 255.0) for i in (0, 2, 4))
    try:
        rgb = [float(c) for c in color][:3]
    except (TypeError, ValueError):
        rgb = []
    # Colors from 0 to 255 are a common slip, they would all come out white.
    if len(rgb) != 3 or not all(0.0 <= c <= 1.0 for c in rgb):
        raise ValueError("bad color {!r}, use (r, g, b) from 0 to 1 or '#rrggbb'".format(color))
    return tuple(lin(c) for c in rgb)


def _nodes(owner):
    """The node tree of a material or world. Blender 5 always uses it and warns about use_nodes."""
    if bpy.app.version < (5, 0, 0) and not owner.use_nodes:
        owner.use_nodes = True
    return owner.node_tree


def material(name):
    """A material with an empty node tree. The material of that name is reused if there is one:
    the objects that have it keep it, and a step that runs again makes no Name.001."""
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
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
    # By position only: two stops at one place would compare their colors, "#fff" with a tuple.
    stops = sorted(stops, key=lambda stop: stop[0])
    axis = axis.upper()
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


def pbr(name, color, roughness=0.5, metallic=0.0, emission=None, strength=1.0):
    """A lit material (Principled BSDF), optionally glowing in the color `emission`."""
    mat, tree = material(name)
    bsdf = tree.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (*col(color), 1)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if emission is not None:
        bsdf.inputs["Emission Color"].default_value = (*col(emission), 1)
        bsdf.inputs["Emission Strength"].default_value = strength
    out = tree.nodes.new("ShaderNodeOutputMaterial")
    tree.links.new(bsdf.outputs[0], out.inputs[0])
    mat.diffuse_color = (*col(color), 1)
    mat.roughness = roughness
    mat.metallic = metallic
    return mat


def _radians(angles):
    return tuple(math.radians(a) for a in angles)


def ink(ob, width=0.03):
    """Ink outline: a second, slightly larger hull that is only visible from the inside. An
    outline the object has already gets the new width, a second one would only cost time."""
    mat = bpy.data.materials.get("Ink")
    if mat is None:
        mat = flat("Ink", "#1c1626")
        mat.use_backface_culling = True
        # For shadows too. Otherwise the hull shades the object it surrounds, and the object
        # shows nothing but its shadow color.
        mat.use_backface_culling_shadow = True
    materials = ob.data.materials
    if mat.name not in [m.name for m in materials if m]:
        materials.append(mat)
    mod = ob.modifiers.get("Ink") or ob.modifiers.new("Ink", 'SOLIDIFY')
    mod.thickness = width
    mod.offset = 1.0
    mod.use_flip_normals = True
    mod.use_rim = False
    mod.material_offset = [m.name if m else "" for m in materials].index(mat.name)
    ob.visible_shadow = True
    return ob


def _remove(objects):
    """Remove the objects, then their data (mesh, curve, light, camera) that no object uses now."""
    data = list(dict.fromkeys(ob.data for ob in objects if ob.data is not None))
    # In one go: one by one, every removal looks through the whole file (1 s for 2000).
    bpy.data.batch_remove(objects)
    bpy.data.batch_remove([d for d in data if d.users == 0])


def _replace(name, ob):
    """Give the new object `ob` the name. An object that has the name already is removed, and
    what pointed to it (a child, a constraint, the scene camera) points to `ob` instead."""
    old = bpy.data.objects.get(name)
    if old is not None and old != ob:
        # `ob` takes the place of the old object in its collections, not a second one there.
        homes = list(ob.users_collection)
        for collection in homes:
            collection.objects.unlink(ob)
        old.user_remap(ob)
        if not ob.users_collection:
            for collection in homes:
                collection.objects.link(ob)
        _remove([old])
    ob.name = name
    _name_data(ob)
    return ob


def _name_data(ob):
    """Name the data after the object, unless other objects share it."""
    if ob.data is not None and ob.data.users == 1:
        ob.data.name = ob.name


def _smooth(mesh, smooth):
    """True: smooth faces, False: flat ones, a number: smooth, but edges between faces at a
    larger angle (degrees) stay sharp, like the rims of a cylinder."""
    if smooth is False or smooth is None:
        mesh.shade_flat()
        return
    mesh.shade_smooth()
    if smooth is True:
        return
    if hasattr(mesh, "set_sharp_from_angle"):
        mesh.set_sharp_from_angle(angle=math.radians(smooth))
    else:
        # Blender 4.0 and older.
        mesh.use_auto_smooth = True
        mesh.auto_smooth_angle = math.radians(smooth)


def _object_mode():
    """Leave edit (or another) mode, which code of the agent can leave on. The add operators
    would else put a new mesh into the edited object, and the others refuse to run."""
    if bpy.context.mode != 'OBJECT' and bpy.context.object is not None:
        bpy.ops.object.mode_set(mode='OBJECT')


def _aim_point(target):
    """(x, y, z) of a point, or where an object is in the world."""
    if isinstance(target, bpy.types.Object):
        bpy.context.view_layer.update()
        return target.matrix_world.translation.copy()
    return Vector(target)


def finish(mat, smooth=True, name=None):
    """Give the object that an operator just added its material and name."""
    ob = bpy.context.active_object
    ob.data.materials.append(mat)
    _smooth(ob.data, smooth)
    if name:
        _replace(name, ob)
    return ob


# Kind: mesh operator, smooth by default (an angle: edges sharper than that stay sharp).
_ADD = {
    "plane": ("primitive_plane_add", False),
    "cube": ("primitive_cube_add", False),
    "circle": ("primitive_circle_add", False),
    "sphere": ("primitive_uv_sphere_add", True),
    "ico": ("primitive_ico_sphere_add", True),
    "cylinder": ("primitive_cylinder_add", 30),
    "cone": ("primitive_cone_add", 30),
    "torus": ("primitive_torus_add", True),
    "monkey": ("primitive_monkey_add", True),
    "grid": ("primitive_grid_add", False),
}


def add(kind, mat, name=None, loc=(0, 0, 0), rot=(0, 0, 0), scale=None, smooth=None,
        ink_width=None, shadow=None, **op):
    if kind not in _ADD:
        raise ValueError("no kind {!r}, kinds: {:s}".format(kind, " ".join(_ADD)))
    operator, smooth_default = _ADD[kind]
    _object_mode()
    getattr(bpy.ops.mesh, operator)(location=loc, rotation=_radians(rot), **op)
    ob = finish(mat, smooth_default if smooth is None else smooth, name)
    if isinstance(scale, (int, float)):
        scale = (scale, scale, scale)
    if scale is not None:
        ob.scale = scale
    if ink_width:
        ink(ob, ink_width)
    if shadow is not None:
        ob.visible_shadow = shadow
    return ob


def text(body, mat, name=None, loc=(0, 0, 0), rot=(90, 0, 0), size=1.0, extrude=0.05,
         align="CENTER"):
    """3D text. Standing up by default, so that a camera on the -Y side can read it."""
    data = bpy.data.curves.new(name or "Text", 'FONT')
    data.body = body
    data.size = size
    data.extrude = extrude
    data.align_x = align.upper()
    data.align_y = 'CENTER'
    data.materials.append(mat)
    ob = bpy.data.objects.new(name or "Text", data)
    bpy.context.collection.objects.link(ob)
    if name:
        _replace(name, ob)
    ob.location = loc
    ob.rotation_euler = _radians(rot)
    return ob


def _fcurves(data):
    """The F-curves of the action of an ID. Blender 4.4 and newer keep them per slot."""
    anim = data.animation_data
    if not anim or not anim.action:
        return ()
    if not hasattr(anim, "action_slot"):
        return anim.action.fcurves
    from bpy_extras import anim_utils
    bag = anim_utils.action_get_channelbag_for_slot(anim.action, anim.action_slot)
    return bag.fcurves if bag else ()


def _socket(tree, name):
    """The open input `name` of the shader of a material or world: "strength" is the Strength
    of an Emission or the Emission Strength of a Principled BSDF, "color" its (Base) Color."""
    label = name.replace("_", " ").lower()
    for node in tree.nodes:
        if node.type in {'EMISSION', 'BSDF_PRINCIPLED', 'BACKGROUND'}:
            for socket in node.inputs:
                if not socket.is_linked and socket.name.lower() in (
                        label, "base " + label, "emission " + label):
                    return socket
    return None


def _property(owner, name):
    """(owner, name) of what key() sets: an input of a material or world, a property of the
    data of an object (energy of a light, lens of a camera), or else of the owner itself."""
    tree = getattr(owner, "node_tree", None)
    if tree is not None and isinstance(owner, (bpy.types.Material, bpy.types.World)):
        socket = _socket(tree, name)
        if socket is not None:
            return socket, "default_value"
    data = owner.data if isinstance(owner, bpy.types.Object) else None
    if data is not None and name in data.bl_rna.properties:
        return data, name
    return owner, name


def _split_path(path):
    """'modifiers["A.1"].width' -> ('modifiers["A.1"]', 'width'): at the last dot outside []."""
    depth = 0
    for i in range(len(path) - 1, -1, -1):
        depth += {"]": 1, "[": -1}.get(path[i], 0)
        if path[i] == "." and depth == 0:
            return path[:i], path[i + 1:]
    return "", path


# Names of add() that key() takes too, and whether the values are degrees.
_KEY_ALIASES = {"loc": ("location", False), "rot": ("rotation_euler", True)}


def _key_target(ob, path):
    """(owner, name, index, degrees) of a path of key(): "location", "data.energy",
    "location[2]", "location_z" or ("location", 2). Index -1 is the whole array."""
    index = -1
    if isinstance(path, tuple):
        path, index = path
    match = re.fullmatch(r"(.+)\[(\d+)\]", path) or re.fullmatch(r"(.+)\.([xyzw])", path)
    if match:
        path, number = match.groups()
        index = int(number) if number.isdigit() else "xyzw".index(number)
    head, name = _split_path(path)
    # Blender reads names in double quotes only: modifiers['Bevel'] -> modifiers["Bevel"].
    head = re.sub(r"\['([^'\]]*)'\]", r'["\1"]', head)
    owner = ob
    if head:
        try:
            owner = ob.path_resolve(head)
        except ValueError:
            raise ValueError("no {!r} in {:s}".format(head, ob.name)) from None

    def resolve(name):
        name, degrees = _KEY_ALIASES.get(name, (name, False))
        return (*_property(owner, name), degrees)
    found = resolve(name)
    # One axis: location_z, rot_x, scale_y; unless that is the name of a property (shift_x).
    axis = re.fullmatch(r"(\w+)_([xyzw])", name)
    if index < 0 and axis and not hasattr(found[0], found[1]):
        index = "xyzw".index(axis.group(2))
        found = resolve(axis.group(1))
    return found[0], found[1], index, found[2]


# Easing of the interpolation, for the names that are not one of Blender.
_EASE = {"EASE_IN": ("SINE", 'EASE_IN'), "EASE_OUT": ("SINE", 'EASE_OUT')}


def _interpolate(owner, name, index, frame, interp):
    """Set the interpolation of the keys at that frame, from them to the next key."""
    kind, easing = _EASE.get(interp, (interp, 'AUTO'))
    path = owner.path_from_id(name)
    for curve in _fcurves(owner.id_data):
        if curve.data_path != path or index >= 0 and curve.array_index != index:
            continue
        # Keys are sorted by frame and mostly made in order: from the end it is a short way.
        for point in reversed(curve.keyframe_points):
            if point.co.x < frame - 0.01:
                break
            if point.co.x < frame + 0.01:
                point.interpolation = kind
                point.easing = easing


def key(ob, frame, *paths, interp="LINEAR", **values):
    """Keyframe the given paths as they are, and the given values after setting them.

    Blender 5 gives keys made from Python a Bezier curve, whatever the preferences say, so the
    interpolation is always set here."""
    interp = (interp or "LINEAR").upper()
    kinds = bpy.types.Keyframe.bl_rna.properties["interpolation"].enum_items.keys()
    if interp not in kinds and interp not in _EASE:
        raise ValueError("no interp {!r}, use LINEAR, BEZIER, EASE_IN, EASE_OUT, CONSTANT, "
                         "BOUNCE ...".format(interp))
    targets = [_key_target(ob, path)[:3] for path in paths]
    for path, value in values.items():
        owner, name, index, degrees = _key_target(ob, path)
        if degrees:
            value = math.radians(value) if index >= 0 else _radians(value)
        current = getattr(owner, name)
        if isinstance(value, str) and not isinstance(current, str) and index < 0:
            # A color, for a property of 3 values (light) or 4 (node input).
            value = (*col(value), 1.0)[:len(current)]
        if index >= 0:
            current[index] = value
        else:
            setattr(owner, name, value)
        targets.append((owner, name, index))
    for owner, name, index in targets:
        owner.keyframe_insert(name, index=index, frame=frame)
        _interpolate(owner, name, index, frame, interp)
    return ob


def light(kind, name, energy, loc=(0, 0, 0), rot=(0, 0, 0), color=None, target=None, **data):
    _object_mode()
    bpy.ops.object.light_add(type=kind.upper(), location=loc, rotation=_radians(rot))
    ob = _replace(name, bpy.context.active_object)
    ob.data.energy = energy
    if color is not None:
        ob.data.color = col(color)
    if target is not None:
        # A light shines along its -Z axis.
        direction = _aim_point(target) - Vector(loc)
        ob.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()
    for path, value in data.items():
        setattr(ob.data, path, value)
    return ob


def world(color, strength=1.0):
    scene = bpy.context.scene
    if scene.world is None:
        scene.world = bpy.data.worlds.new("World")
    tree = _nodes(scene.world)
    background = next((n for n in tree.nodes if n.type == 'BACKGROUND'), None)
    if background is None:
        # A tree the agent emptied or built without one: a background at the world output.
        background = tree.nodes.new("ShaderNodeBackground")
        out = next((n for n in tree.nodes if n.type == 'OUTPUT_WORLD' and n.is_active_output),
                   None) or tree.nodes.new("ShaderNodeOutputWorld")
        tree.links.new(background.outputs[0], out.inputs["Surface"])
    background.inputs["Color"].default_value = (*col(color), 1)
    background.inputs["Strength"].default_value = strength
    # The background of Workbench (look --fast).
    scene.world.color = col(color)


# Data that is removed with the objects once nothing uses it. Materials before images, which
# they use.
_UNUSED = ("meshes", "curves", "cameras", "lights", "materials", "node_groups", "textures",
           "images", "actions")


def _purge():
    """Remove the data that nothing uses, so that names start clean. Removing a material can
    leave its image unused, so again a few times."""
    for _round in range(8):
        unused = [d for kind in _UNUSED for d in getattr(bpy.data, kind) if d.users == 0]
        if not unused:
            return
        bpy.data.batch_remove(unused)


def _set_fps(render, fps):
    """A frame rate such as 24 or 29.97: Blender keeps it as fps / fps_base."""
    render.fps = max(1, round(fps))
    render.fps_base = render.fps / fps


def clear(frames=1, fps=24):
    _remove(list(bpy.data.objects))
    _purge()
    scene = bpy.context.scene
    scene.timeline_markers.clear()
    scene.frame_start = 1
    scene.frame_end = frames
    _set_fps(scene.render, fps)
    # Straight moves between keyframes unless the agent asks for something else, also for the
    # keyframe operators.
    bpy.context.preferences.edit.keyframe_new_interpolation_type = 'LINEAR'


def camera(loc, target, lens=35, ortho=None, name="Camera"):
    # Before the old target goes, which may be the object given.
    point = _aim_point(target)
    _object_mode()
    aim = bpy.data.objects.new(name + " Target", None)
    bpy.context.collection.objects.link(aim)
    aim = _replace(name + " Target", aim)
    aim.location = point
    bpy.ops.object.camera_add(location=loc)
    cam = _replace(name, bpy.context.active_object)
    cam.data.lens = lens
    if ortho:
        cam.data.type = 'ORTHO'
        cam.data.ortho_scale = ortho
    track = cam.constraints.new('TRACK_TO')
    track.target = aim
    track.track_axis = 'TRACK_NEGATIVE_Z'
    track.up_axis = 'UP_Y'
    bpy.context.scene.camera = cam
    return cam


def cut(frame, cam):
    """From `frame` on the scene is seen through `cam`: a marker bound to the camera. Before the
    first cut the camera of the first cut is used."""
    markers = bpy.context.scene.timeline_markers
    marker = next((m for m in markers if m.frame == frame), None) or markers.new(
        cam.name, frame=frame)
    marker.name = cam.name
    marker.camera = cam
    return marker


def delete(pattern):
    """Remove the objects whose names match the pattern (* ? [ ] work), or the objects given,
    and their data that no object uses now. Returns how many objects were removed."""
    import fnmatch
    objects = []
    # A list may hold names and patterns too.
    for item in [pattern] if isinstance(pattern, (str, bpy.types.Object)) else pattern:
        if isinstance(item, str):
            objects += [ob for ob in bpy.data.objects if fnmatch.fnmatchcase(ob.name, item)]
        else:
            objects.append(item)
    objects = list(dict.fromkeys(objects))
    _remove(objects)
    return len(objects)


def parent(child, parent):
    """Parent the child, or unparent it with None. It stays where it is in the world."""
    bpy.context.view_layer.update()
    world = child.matrix_world.copy()
    child.parent = parent
    # So the location of the child keeps the numbers it has in the world.
    child.matrix_parent_inverse = parent.matrix_world.inverted() if parent else Matrix()
    child.matrix_world = world
    return child


def _copies(ob, count):
    """[ob] and count - 1 linked copies of it in its collections. Copies that were made of ob
    before are removed first, so that a step that runs again does not double them."""
    _remove([o for o in bpy.data.objects if o.get("aif_copy_of") == ob.name and o != ob])
    # The name of the data may have been taken by the data of the old copies.
    _name_data(ob)
    copies = [ob]
    for i in range(1, count):
        copy = ob.copy()
        copy["aif_copy_of"] = ob.name
        for collection in ob.users_collection:
            collection.objects.link(copy)
        copies.append(copy)
    return copies


def scatter(ob, count, area=(-5, 5, -5, 5), seed=0, scale=(0.8, 1.2), rot_z=True, z=None):
    """ob and count - 1 linked copies at random places in area (x from, x to, y from, y to),
    the same places for the same seed. ob keeps its own size and turn, so that running the step
    again changes nothing."""
    rng = random.Random(seed)
    size, turn = ob.scale.copy(), ob.rotation_euler.z
    height = ob.location.z if z is None else z
    copies = _copies(ob, count)
    for i, item in enumerate(copies):
        item.location = (rng.uniform(area[0], area[1]), rng.uniform(area[2], area[3]), height)
        factor, angle = rng.uniform(*scale), rng.uniform(0.0, 2.0 * math.pi)
        if i:
            item.scale = size * factor
            if rot_z:
                item.rotation_euler.z = turn + angle
    return copies


def ring(ob, count, radius, center=(0, 0), face=True):
    """ob and count - 1 linked copies on a circle around center, at the height of ob unless
    center has a z. With face, each is turned by its angle on the circle (+X points out)."""
    turn = ob.rotation_euler.z
    height = center[2] if len(center) > 2 else ob.location.z
    copies = _copies(ob, count)
    for i, item in enumerate(copies):
        angle = 2.0 * math.pi * i / count
        item.location = (center[0] + radius * math.cos(angle),
                         center[1] + radius * math.sin(angle), height)
        if face:
            item.rotation_euler.z = turn + angle
    return copies


def modifier(ob, kind, name=None, **settings):
    """Add a modifier and set its settings. The one of that name is set again instead, so that
    running a step again does not stack a second one."""
    kind = kind.upper().replace(" ", "_")
    kinds = bpy.types.Modifier.bl_rna.properties["type"].enum_items
    # The names Blender shows work too: "Subdivision Surface" is SUBSURF, "Geometry Nodes" NODES.
    shown = {item.name.upper().replace(" ", "_"): item.identifier for item in kinds}
    kind = kind if kind in kinds else shown.get(kind, kind)
    if kind not in kinds:
        import difflib
        close = difflib.get_close_matches(kind, list(dict.fromkeys([*kinds.keys(), *shown])), 3)
        raise ValueError("no modifier kind {!r}{:s}".format(
            kind, ", close: " + " ".join(close) if close else ""))
    name = name or kinds[kind].name
    mod = ob.modifiers.get(name)
    if mod is not None and mod.type != kind:
        ob.modifiers.remove(mod)
        mod = None
    mod = mod or ob.modifiers.new(name, kind)
    for path, value in settings.items():
        setattr(mod, path, value)
    return mod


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
    if cam is None or cam.type != 'CAMERA':
        raise RuntimeError("no camera: make one with camera(...)" if cam is None else
                           "{:s} is no camera".format(cam.name))
    depsgraph = bpy.context.evaluated_depsgraph_get()
    if objects is None:
        objects = _subjects(scene, depsgraph)
    # One object or names do too.
    if isinstance(objects, (str, bpy.types.Object)):
        objects = [objects]
    objects = [bpy.data.objects[o] if isinstance(o, str) else o for o in objects]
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


def _engine(scene, engine, samples):
    """Set the render engine: EEVEE, CYCLES or WORKBENCH (BLENDER_EEVEE and the like work too)."""
    name = engine.upper().replace("BLENDER_", "").replace("_NEXT", "")
    # The engines are tried by name. The list of the property is no help: Blender fills it by a
    # function that bl_rna does not call, it names EEVEE alone in Blender 5.
    names = {"EEVEE": ('BLENDER_EEVEE', 'BLENDER_EEVEE_NEXT'), "CYCLES": ('CYCLES',),
             "WORKBENCH": ('BLENDER_WORKBENCH',)}
    if name not in names:
        raise ValueError("no engine {!r}, use EEVEE, CYCLES or WORKBENCH".format(engine))
    for identifier in names[name]:
        # BLENDER_EEVEE_NEXT in Blender 4.2 to 4.5, BLENDER_EEVEE before and after.
        with contextlib.suppress(TypeError):
            scene.render.engine = identifier
            break
    else:
        raise RuntimeError("this Blender has no " + name.title())
    if name == "CYCLES":
        # A GPU can not be counted on in a headless Blender.
        scene.cycles.device = 'CPU'
        scene.cycles.samples = samples
        import _cycles
        scene.cycles.use_denoising = bool(getattr(_cycles, "with_openimagedenoise", False))


def render_setup(width, height, fps=24, samples=32, flat_colors=True, engine="EEVEE"):
    scene = bpy.context.scene
    _engine(scene, engine, samples)
    # Even: H.264 takes no odd width or height, and the frames are rendered before the video.
    scene.render.resolution_x = 2 * math.ceil(width / 2)
    scene.render.resolution_y = 2 * math.ceil(height / 2)
    scene.render.resolution_percentage = 100
    _set_fps(scene.render, fps)
    image = scene.render.image_settings
    if hasattr(image, "media_type"):
        # Blender 5: a video output knows no PNG, the type comes first.
        image.media_type = 'IMAGE'
    image.file_format = 'PNG'
    scene.eevee.taa_render_samples = samples
    if flat_colors:
        # No tone mapping, so the colors on screen are the colors that were chosen.
        scene.view_settings.view_transform = 'Standard'
        scene.view_settings.look = 'None'
    return scene.render.engine


# -----------------------------------------------------------------------------
# Used by the commands of client.py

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


def _lowest_z(ob):
    """The lowest z in the world of the object as it renders (with its modifiers): what stands
    on the ground has 0 there."""
    import numpy as np
    shown = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    matrix = np.array(shown.matrix_world)
    if shown.type == 'MESH' and len(shown.data.vertices):
        points = np.empty(len(shown.data.vertices) * 3, dtype=np.float64)
        shown.data.vertices.foreach_get("co", points)
        points = points.reshape(-1, 3)
    else:
        points = np.array([tuple(corner) for corner in shown.bound_box])
    return float((points @ matrix[2, :3] + matrix[2, 3]).min())


def _facts(ob):
    """One to three lines about the object, what has its default value is left out. Where it is
    is said in the world, also for a child."""
    head = "{:s}: {:s} at {:s}".format(ob.name, _kind(ob), _vec(ob.matrix_world.translation))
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
        head += " size " + _vec(ob.dimensions) + " bottom z " + _num(_lowest_z(ob))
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
    """Nearest-neighbor resize to the given width, good enough for a preview. Never wider: the
    pixels would only repeat, and cost the agent more tokens to read than the picture is worth."""
    import numpy as np
    if width >= pixels.shape[1]:
        return pixels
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


@contextlib.contextmanager
def _png(image):
    """PNG files for a while, whatever the scene writes otherwise: the commands that read the
    frames (look, video, sheet, check) read PNG only."""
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


def aif_look(path, width=480, frame=None, fast=False):
    """Render one frame small, `fast` with Workbench. Returns [width, height] of the picture,
    which is never wider than the render."""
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
            with _changed(changes + (_fast_settings(scene) if fast else [])), \
                    _png(render.image_settings):
                aif_render_frame(frame_before if frame is None else frame, png)
        finally:
            scene.frame_set(frame_before)
        return aif_save_image(_shrink(aif_pixels(png)[:, :, :3], width), path)


_FRAME_FILE = re.compile(r"(-?\d+)\.png", re.IGNORECASE)


def _frames_of_scene(directory):
    """The files of the frames of the scene in the directory, as `render` names them (0001.png),
    in the order of their numbers. Other pictures, and frames past the end that an earlier,
    longer render left, are not part of the animation."""
    scene = bpy.context.scene
    first, last = scene.frame_start, scene.frame_end
    numbered = {}
    for name in os.listdir(directory):
        match = _FRAME_FILE.fullmatch(name)
        if match and first <= int(match.group(1)) <= last:
            numbered[int(match.group(1))] = name
    if not numbered:
        raise RuntimeError("No frames {:d}-{:d} in {:s}".format(first, last, directory))
    return [numbered[number] for number in sorted(numbered)]


def _picture_size(path):
    """(width, height) of a picture, from the head of a PNG file without loading it."""
    with open(path, "rb") as fh:
        head = fh.read(24)
    if head[:8] == b"\x89PNG\r\n\x1a\n":
        return int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")
    image = bpy.data.images.load(path, check_existing=False)
    try:
        return tuple(image.size)
    finally:
        bpy.data.images.remove(image)


def aif_sheet(directory, path, count=8, columns=4, width=320):
    """Several frames of an animation in one small picture. Returns [width, height]."""
    import numpy as np
    names = _frames_of_scene(directory)
    count = max(1, min(count, len(names)))
    columns = max(1, min(columns, count))
    picks = [names[round(i * (len(names) - 1) / max(1, count - 1))] for i in range(count)]
    paths = [os.path.join(directory, name) for name in picks]
    # No wider than the frames, and all as wide as the narrowest of them.
    width = min([width] + [_picture_size(p)[0] for p in paths])
    cells = [_shrink(aif_pixels(p)[:, :, :3], width) for p in paths]
    height = max(cell.shape[0] for cell in cells)
    rows = math.ceil(count / columns)
    sheet = np.zeros((rows * height, columns * width, 3), dtype=np.float32)
    for i, cell in enumerate(cells):
        y, x = (i // columns) * height, (i % columns) * width
        sheet[y:y + cell.shape[0], x:x + width] = cell
    return aif_save_image(sheet, path)


def aif_encode(directory, video, fps=None):
    """Cut the frames into an H.264 video inside Blender, in the size of the frames. Needs a
    Blender with FFmpeg."""
    if not bpy.app.build_options.codec_ffmpeg:
        raise RuntimeError("This Blender was built without FFmpeg")
    source = bpy.context.scene
    names = _frames_of_scene(directory)
    width, height = _picture_size(os.path.join(directory, names[0]))
    if width % 2 or height % 2:
        # H.264 takes no odd size. Said here with the way out, before a scene is made for it.
        raise RuntimeError("frames are {:d}x{:d}, a video needs an even width and height: "
                           "render_setup() rounds them".format(width, height))
    scene = bpy.data.scenes.new("Edit")
    try:
        scene.render.resolution_x = width
        scene.render.resolution_y = height
        scene.render.resolution_percentage = 100
        _set_fps(scene.render, fps or source.render.fps / source.render.fps_base)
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

def _cancelled():
    """True when the agent's client has gone or the step's time is up: a long loop stops early.
    server.py puts its own check in place of this one before each step; this one is for a kit
    that runs without it."""
    return False


def _render_frames(frames, path):
    """Render the frames as the PNG files path(frame). The current frame and the output path of
    the scene are put back afterwards."""
    scene = bpy.context.scene
    frame_before = scene.frame_current
    try:
        with _changed([(scene.render, "filepath", scene.render.filepath)]), \
                _png(scene.render.image_settings):
            for done, frame in enumerate(frames):
                if _cancelled():
                    raise RuntimeError("cancelled after {:d} of {:d} frames".format(
                        done, len(frames)))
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
            # Named like the frames of `render`, which is what aif_sheet() takes.
            _render_frames(frames, lambda frame: os.path.join(
                directory, "{:04d}.png".format(frame)))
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
        # In the world: the location of a child is relative to its parent.
        text = "{:s} {:s} at {:s}".format(name, ob.type.lower(), _vec(ob.matrix_world.translation))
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
