"""Quality gate for what the agent made. client.py loads this into Blender after kit.py.

It finds output that is broken: missing or black frames, a file that is gone, an empty camera
view, lit materials without light, frames that repeat or flicker, a video that does not match
its frames; and things placed wrong: floating, sunk into the ground, cut by the edge of the
picture, left twice by a step that ran twice. The scene is checked before rendering, so a broken
scene costs no render. It can not tell a good picture from a dull one, that stays a job for a
person (see `client.py sheet`).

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
# The name Blender gives a copy when the name is taken: "Box.001".
_COPY_NAME = re.compile(r"^(.+)\.\d{3,}$")
# A gap or an overlap under 5 mm (a scene in meters) is a detail of the model, nobody sees it.
_TOUCH = 0.005


def _num_qc(value):
    return "{:g}".format(round(value, 3))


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

# Modifiers that make faces of a mesh that has none: a sea, nodes, a skin on edges, a lathe.
_GENERATORS = {'OCEAN', 'NODES', 'SKIN', 'SCREW'}


def _renders(ob):
    # A fog or smoke box is no object anybody sees.
    if ob.hide_render or ob.type not in _GEOMETRY or _volume_only(ob):  # noqa: F821, kit.py
        return False
    return ob.type != 'MESH' or len(ob.data.polygons) > 0 or any(
        m.type in _GENERATORS and m.show_render for m in ob.modifiers)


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
    # By bl_idname: Blender 4.4 calls the Diffuse BSDF of node.type DIFFUSE_BSDF, not BSDF_DIFFUSE.
    kind = node.bl_idname
    if kind in {'ShaderNodeBsdfTransparent', 'ShaderNodeBsdfRayPortal'}:
        return False  # see-through, the same with and without light
    return kind.startswith('ShaderNodeBsdf') or kind in {'ShaderNodeSubsurfaceScattering',
                                                         'ShaderNodeEeveeSpecular'}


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


def _cuts(scene):
    """Frames at which a marker switches to another camera (cut() of kit.py): a planned jump."""
    frames, before = [], None
    for marker in sorted((m for m in scene.timeline_markers if m.camera), key=lambda m: m.frame):
        if before is not None and marker.camera != before:
            frames.append(marker.frame)
        before = marker.camera
    return frames


def _scene_animated(scene):
    """True when something can change between frames: a key, driver, simulation, video or a
    cut to another camera."""
    if _cuts(scene) or any(ob.particle_systems or ob.rigid_body or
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
    strips = ()
    if editor:
        # sequences_all before Blender 4.4.
        strips = editor.strips_all if hasattr(editor, "strips_all") else editor.sequences_all
    return bool(strips) or any(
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


def _output_size(scene):
    """Size of the rendered picture. Blender cuts the percentage down: 335 at 50 % is 167."""
    render = scene.render
    return (render.resolution_x * render.resolution_percentage // 100,
            render.resolution_y * render.resolution_percentage // 100)


def _world_points(ob):
    """World positions (n x 3) of the vertices of the evaluated object, of the corners of its box
    for other types."""
    import numpy as np
    if ob.type == 'MESH' and len(ob.data.vertices):
        local = np.empty(len(ob.data.vertices) * 3, dtype=np.float32)
        ob.data.vertices.foreach_get("co", local)
        local = local.reshape(-1, 3)
    else:
        local = np.array([tuple(corner) for corner in ob.bound_box])
    matrix = np.array(ob.matrix_world)
    return local @ matrix[:3, :3].T + matrix[:3, 3]


def _scenery(evaluated):
    """Names of the big planes, ground, sky and backdrop, by the rule frame() of kit.py has: a mesh
    whose box is under 1 % as thick as it is long, and longer than every solid object."""
    sides = {name: sorted(ob.dimensions) for name, ob in evaluated.items()}
    flat = {name for name, s in sides.items()
            if evaluated[name].type == 'MESH' and s[0] < 0.01 * s[2]}
    solid = max((s[2] for name, s in sides.items() if name not in flat), default=None)
    return {name for name in flat if solid is not None and sides[name][2] > solid}


def _on_picture(scene, camera, points):
    """The box around the points (world) on the picture of the camera: (share of it outside the
    picture, its width, its height), sizes in picture widths and heights. None when the box has
    no area or reaches behind the camera."""
    import numpy as np
    data = camera.data
    if data.type not in {'PERSP', 'ORTHO'}:
        return None
    to_camera = np.array(camera.matrix_world.normalized().inverted())
    points = points @ to_camera[:3, :3].T + to_camera[:3, 3]
    frame = data.view_frame(scene=scene)
    left, right = min(v.x for v in frame), max(v.x for v in frame)
    bottom, top = min(v.y for v in frame), max(v.y for v in frame)
    x, y = points[:, 0], points[:, 1]
    if data.type == 'PERSP':
        if (points[:, 2] > -data.clip_start).any():
            return None
        x, y = x * -frame[0].z / -points[:, 2], y * -frame[0].z / -points[:, 2]
    width, height = x.max() - x.min(), y.max() - y.min()
    if width * height <= 0.0:
        return None
    inner = (max(0.0, min(x.max(), right) - max(x.min(), left)) *
             max(0.0, min(y.max(), top) - max(y.min(), bottom)))
    return 1.0 - inner / (width * height), width / (right - left), height / (top - bottom)


def _keyed(ob):
    """True when the object or one it hangs on has keys, drivers, constraints or physics."""
    while ob is not None:
        anim = ob.animation_data
        if (anim and (anim.action or anim.drivers or anim.nla_tracks)) or ob.constraints or \
                ob.rigid_body:
            return True
        ob = ob.parent
    return False


def _surface_under(scene, depsgraph, name, x, y, z, lowest=False):
    """(height, normal z, name) of the first surface straight under the point that is not part
    of the object `name`. With `lowest` the last one that faces up: the floor. Or None."""
    from mathutils import Vector
    origin, down = Vector((x, y, z)), Vector((0.0, 0.0, -1.0))
    floor = None
    for _step in range(32):
        hit, where, normal, _index, other, _matrix = scene.ray_cast(depsgraph, origin, down)
        if not hit:
            return floor
        if other.name != name:
            if not lowest:
                return where.z, normal.z, other.name
            if normal.z > 0.0:
                floor = where.z, normal.z, other.name
        origin = where + down * 1e-4
    return floor


def _resting(scene, depsgraph, evaluated, names):
    """(floating, sunk, standing) of the objects `names`: lists of (name, how far, name of the
    surface); standing: (name, surface) of those that stand on it.

    Floating: at each of a few points of its bottom, the lowest point is more than _TOUCH and
    15 % of its height above the surface straight under it, and its box meets no other box.
    Less is a detail: an outline, scattered copies of another size. Higher than one and a half
    times its height is flying on purpose: a cloud, a bird, and so is a text: a title. A box
    that meets another is a part of something: a roof, a beam on posts, a lamp on its cord.
    When more than three quarters of the objects with something under them are up in the air
    over the floor, the scene is made of things in the air (planets, an arrangement): no hint.
    Sunk: more than a quarter of its height is under a level surface twice as wide as itself,
    the ground or a table, while its middle is still above it: a ball placed at z = 0 on the
    ground. Deeper is buried on purpose (a hill, a rock in the ground), less is a detail.
    """
    import numpy as np
    from mathutils import Vector
    vertices = {name: _world_points(evaluated[name]) for name in names}
    order = list(evaluated)
    corners = [vertices[name] if name in vertices else np.array(
        [tuple(evaluated[name].matrix_world @ Vector(c)) for c in evaluated[name].bound_box])
        for name in order]
    lows = np.array([c.min(axis=0) for c in corners])
    highs = np.array([c.max(axis=0) for c in corners])
    boxes = {name: (lows[i], highs[i]) for i, name in enumerate(order)}

    def touches(low, high):
        meet = ~((low > highs + _TOUCH).any(axis=1) | (lows > high + _TOUCH).any(axis=1))
        within = ((low >= lows - _TOUCH) & (high <= highs + _TOUCH)).all(axis=1)
        around = ((lows >= low - _TOUCH) & (highs <= high + _TOUCH)).all(axis=1)
        return (meet & ~within & ~around).any()  # its own box is both within and around

    def under(name, spot, top):
        hit = _surface_under(scene, depsgraph, name, spot[0], spot[1], top + 1e-3)
        # Under a face that looks down it is inside another object (an eye in a head) or under
        # it. On something that does not render, it may stand on purpose.
        return hit if hit is None or (hit[1] > 0.0 and hit[2] in boxes) else False

    floating, sunk, checked, standing = [], [], [], []
    # A ray costs more the more objects there are: the 250 biggest are enough.
    for name in sorted(vertices, key=lambda n: -(boxes[n][1] - boxes[n][0]).max())[:250]:
        points, (low, high) = vertices[name], boxes[name]
        size = high - low
        if size[2] <= 0.01 * size.max():
            continue  # flat: a ground plane, a rug, a picture on a wall; or of no size
        foot = points[points[:, 2] <= low[2] + max(_TOUCH, 0.02 * size[2]), :2]
        middle = foot.mean(axis=0)
        hit = under(name, middle, high[2])
        if not hit:
            continue
        checked.append((name, middle, low[2], high[2]))
        gap = low[2] - hit[0]
        if abs(gap) <= max(_TOUCH, 0.15 * size[2]):
            standing.append((name, hit[2]))
        if max(_TOUCH, 0.15 * size[2]) < gap <= 1.5 * size[2] and \
                evaluated[name].type != 'FONT' and not touches(low, high):
            # Also free at the sides of the bottom, not standing on the edge of something.
            hits = [hit] + [under(name, middle + 0.9 * (foot[i] - middle), high[2]) for i in {
                foot[:, 0].argmin(), foot[:, 0].argmax(), foot[:, 1].argmin(),
                foot[:, 1].argmax()}]
            if False not in hits:
                gap, below = min((low[2] - h[0], h[2]) for h in hits if h)
                if gap > max(_TOUCH, 0.15 * size[2]):
                    floating.append((name, gap, below))
        if hit[1] < 0.9 or hit[0] - low[2] <= max(_TOUCH, 0.25 * size[2]) or \
                (low[2] + high[2]) / 2.0 < hit[0] - _TOUCH:
            continue
        ground = boxes[hit[2]][1] - boxes[hit[2]][0]
        if (ground[:2] >= 2.0 * size[:2]).all():
            sunk.append((name, hit[0] - low[2], hit[2]))
    if floating:
        floors = [(bottom, top, _surface_under(
            scene, depsgraph, name, *middle, top + 1e-3, lowest=True))
            for name, middle, bottom, top in checked]
        aloft = sum(1 for bottom, top, floor in floors
                    if floor and bottom - floor[0] > max(_TOUCH, 0.15 * (top - bottom)))
        if aloft > 0.75 * len(floors):
            floating = []
    return floating, sunk, standing


def _plain(value):
    """A setting as something to compare: numbers rounded, arrays as tuples, data by name."""
    if isinstance(value, float):
        return round(value, 5)
    if isinstance(value, (bool, int, str)) or value is None:
        return value
    if isinstance(value, (set, frozenset)):
        return tuple(sorted(value))
    if isinstance(value, bpy.types.ID):
        return value.name
    if isinstance(value, bpy.types.ColorRamp):
        return value.interpolation, tuple((round(e.position, 5), _plain(e.color))
                                          for e in value.elements)
    if isinstance(value, bpy.types.CurveMapping):
        return tuple(_plain(point.location) for curve in value.curves for point in curve.points)
    try:
        return tuple(_plain(item) for item in value)
    except TypeError:
        return None


def _node_setup(material):
    """What decides how a material looks: its nodes with their settings and links."""
    tree = material.node_tree
    if tree is None:
        return _plain(material.diffuse_color)
    common = {prop.identifier for prop in bpy.types.Node.bl_rna.properties}
    nodes = []
    for node in tree.nodes:
        settings = [node.bl_idname, node.name]
        settings += [_plain(getattr(node, prop.identifier)) for prop in node.bl_rna.properties
                     if prop.identifier not in common and prop.type != 'COLLECTION']
        settings += [_plain(socket.default_value) for socket in node.inputs
                     if not socket.is_linked and hasattr(socket, "default_value")]
        nodes.append(tuple(settings))
    links = [(link.from_node.name, link.from_socket.identifier, link.to_node.name,
              link.to_socket.identifier) for link in tree.links]
    return (sorted(nodes, key=repr), sorted(links), _plain(material.diffuse_color),
            material.use_backface_culling)


def _twins(scene):
    """"Box.001 = Box" for every copy that a step left on top of its original when it ran
    twice: an object of the same kind at the same place, with the same mesh and size, or a
    material with the same nodes."""
    pairs = []
    groups = {}
    for ob in scene.objects:
        if ob.type in _GEOMETRY or ob.type == 'LIGHT':
            match = _COPY_NAME.match(ob.name)
            groups.setdefault(match.group(1) if match else ob.name, []).append(ob)
    for name, obs in groups.items():
        places = {}
        for ob in sorted(obs, key=lambda ob: ob.name):
            mesh = (len(ob.data.vertices), len(ob.data.polygons)) if ob.type == 'MESH' else ()
            place = (ob.type, mesh, tuple(round(v, 4) for v in ob.dimensions),
                     tuple(round(v, 4) for row in ob.matrix_world for v in row))
            if place in places:
                pairs.append("{:s} = {:s}".format(ob.name, places[place]))
            else:
                places[place] = ob.name
    for mat in bpy.data.materials:
        match = _COPY_NAME.match(mat.name)
        original = match and bpy.data.materials.get(match.group(1))
        if (original and not mat.library and not original.library and
                (mat.users or original.users) and _node_setup(mat) == _node_setup(original)):
            pairs.append("material {:s} = {:s}".format(mat.name, original.name))
    return pairs


def _qc7_reads_uv(material):
    """True when an image texture of the material takes its place on the image from a UV map:
    its Vector input is free (UV is the default) or comes from a UV output. Without a UV map
    every point of the mesh reads the same pixel."""
    tree = material.node_tree
    if tree is None:
        return False
    for node in tree.nodes:
        if node.type != 'TEX_IMAGE' or node.image is None or node.projection != 'FLAT':
            continue
        vector = node.inputs["Vector"]
        if not vector.is_linked:
            return True
        source = vector.links[0].from_node
        # Through a Mapping node, look at what feeds it.
        if source.type == 'MAPPING' and source.inputs["Vector"].is_linked:
            link = source.inputs["Vector"].links[0]
            source, socket = link.from_node, link.from_socket.name
        else:
            socket = vector.links[0].from_socket.name
        if source.type == 'UVMAP' or (source.type == 'TEX_COORD' and socket == "UV"):
            return True
    return False


def _qc9_keys(scene):
    """(first and last key frame of everything keyed, keys outside the range per object, endless)
    endless: a curve repeats (Cycles, Noise) or drivers move things: motion has no end."""
    first = last = None
    endless = False
    outside = {}
    for ob in scene.objects:
        owners = [ob, ob.data] + [slot.material for slot in ob.material_slots if slot.material]
        frames = []
        for owner in owners:
            anim = getattr(owner, "animation_data", None)
            if anim is None:
                continue
            endless = endless or bool(anim.drivers)
            for curve in _fcurves(owner):  # noqa: F821, from kit.py
                endless = endless or any(not m.mute for m in curve.modifiers)
                frames += [point.co.x for point in curve.keyframe_points]
        if frames:
            first = min(frames + ([first] if first is not None else []))
            last = max(frames + ([last] if last is not None else []))
            if max(frames) < scene.frame_start or min(frames) > scene.frame_end:
                outside[ob.name] = (min(frames), max(frames))
    return first, last, outside, endless


def _qc10_unweighted(ob):
    """Share of the vertices of a mesh bound to an armature that no deforming bone moves."""
    mod = next((m for m in ob.modifiers if m.type == 'ARMATURE' and m.object and m.show_render),
               None)
    if mod is None or ob.type != 'MESH' or not len(ob.data.vertices) or \
            not mod.use_vertex_groups:
        return 0.0
    deform = {bone.name for bone in mod.object.data.bones if bone.use_deform}
    groups = {group.index for group in ob.vertex_groups if group.name in deform}
    free = sum(1 for vertex in ob.data.vertices
               if not any(e.group in groups and e.weight > 0 for e in vertex.groups))
    return free / len(ob.data.vertices)


def _qc15_inside(point, ob, depsgraph):
    """True when the point is inside the closed mesh of ob: a ray from it crosses the surface an
    odd number of times."""
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    tree = BVHTree.FromObject(ob, depsgraph)
    to_local = ob.matrix_world.inverted()
    start, direction, hits = to_local @ point, Vector((0.0, 0.0, 1.0)), 0
    for _step in range(64):
        hit = tree.ray_cast(start, direction)
        if hit[0] is None:
            break
        hits += 1
        start = hit[0] + direction * 1e-4
    return hits % 2 == 1


def _qc15_lights_inside(scene, depsgraph):
    """Point, spot and area lights inside a closed mesh: their light can not get out."""
    from mathutils import Vector
    found = []
    solids = [ob for ob in scene.objects if ob.type == 'MESH' and not ob.hide_render and
              min(ob.dimensions) > 0]
    for lamp in scene.objects:
        if lamp.type != 'LIGHT' or lamp.hide_render or lamp.data.type == 'SUN':
            continue
        point = lamp.matrix_world.translation
        for ob in solids:
            corners = [ob.matrix_world @ Vector(c) for c in ob.bound_box]
            if all(min(c[i] for c in corners) <= point[i] <= max(c[i] for c in corners)
                   for i in range(3)) and _qc15_inside(point, ob.evaluated_get(depsgraph),
                                                       depsgraph):
                found.append("{:s} in {:s}".format(lamp.name, ob.name))
                break
    return found


def _qc15_sizes(objects, scenery):
    """Objects far bigger or smaller than the rest, or of sizes no scene has: a sign of mixed
    units (centimeters taken as meters) on import."""
    sizes = {ob.name: max(ob.dimensions) for ob in objects
             if ob.name not in scenery and max(ob.dimensions) > 0}
    if not sizes:
        return []
    ordered = sorted(sizes.values())
    middle = ordered[len(ordered) // 2]
    return sorted("{:s} {:s} m".format(name, "{:.3g}".format(size)) for name, size in sizes.items()
                  if size > 10000 or size < 0.001 or
                  (len(sizes) >= 3 and (size > 1000 * middle or size < middle / 1000)))


def _qc15_clipped(scene, depsgraph, objects, scenery):
    """Objects in front of the camera that reach past its clip end or come nearer than its clip
    start: cut off in the picture."""
    from mathutils import Vector
    camera = scene.camera.evaluated_get(depsgraph)
    data = camera.data
    to_camera = camera.matrix_world.normalized().inverted()
    found = []
    for ob in objects:
        if ob.name in scenery:
            continue
        shown = ob.evaluated_get(depsgraph)
        depths = [-(to_camera @ (shown.matrix_world @ Vector(c))).z for c in shown.bound_box]
        if max(depths) <= 0:
            continue
        if max(depths) > data.clip_end and min(depths) < data.clip_end:
            found.append(ob.name)
        elif 0 < min(depths) < data.clip_start < max(depths):
            found.append(ob.name)
    return found


# Wave 21: faces of two objects in one plane (z-fight), objects that pass through each other
# (intersect), broken meshes (mesh-health), subjects too small in the picture (tiny-subject).

# Offsets of two planes closer than this are one plane: the depth buffer can not tell them.
_ZFIGHT = 1e-4
# Faces of a mesh, at most, that the checks of a mesh look at: a bigger one costs too long.
_FACES_MAX = 50000


def _qc21_faces(ob):
    """Of the evaluated mesh: world normals (n x 3), plane offsets (n) and boxes of the faces
    (n x 3 low, n x 3 high). None for a mesh without faces or with too many."""
    import numpy as np
    mesh = ob.data
    count = len(mesh.polygons)
    if not count or count > _FACES_MAX:
        return None
    normals = np.empty(count * 3, dtype=np.float64)
    mesh.polygons.foreach_get("normal", normals)
    starts = np.empty(count, dtype=np.int64)
    mesh.polygons.foreach_get("loop_start", starts)
    loops = np.empty(len(mesh.loops), dtype=np.int64)
    mesh.loops.foreach_get("vertex_index", loops)
    local = np.empty(len(mesh.vertices) * 3, dtype=np.float64)
    mesh.vertices.foreach_get("co", local)
    matrix = np.array(ob.matrix_world)
    points = local.reshape(-1, 3) @ matrix[:3, :3].T + matrix[:3, 3]
    turn = np.linalg.inv(matrix[:3, :3]) if abs(np.linalg.det(matrix[:3, :3])) > 1e-12 else None
    if turn is None:
        return None
    normals = normals.reshape(-1, 3) @ turn
    normals /= np.maximum(np.linalg.norm(normals, axis=1), 1e-12)[:, None]
    corners = points[loops]
    low = np.minimum.reduceat(corners, starts, axis=0)
    high = np.maximum.reduceat(corners, starts, axis=0)
    offsets = (normals * points[loops[starts]]).sum(axis=1)
    return normals, offsets, low, high


def _qc21_zfight(evaluated, names, eye):
    """Pairs of objects with faces in one plane, facing the same way and the camera at `eye`,
    that overlap: they flicker in EEVEE and Workbench and show noise in Cycles. Not a box on
    the floor: its bottom faces away from a camera above. Not a copy in the same place: the
    check duplicate tells that. [(name, name)]"""
    import numpy as np
    planes, places = {}, {}
    for name in names:
        ob = evaluated[name]
        faces = _qc21_faces(ob) if ob.type == 'MESH' else None
        if faces is None:
            continue
        normals, offsets, low, high = faces
        places[name] = (tuple(np.round(low.min(axis=0), 4)), tuple(np.round(high.max(axis=0), 4)))
        seen = ((np.array(eye) - (low + high) / 2) * normals).sum(axis=1) > 0
        keys = {}
        for key, index in zip(map(tuple, np.round(normals, 3)), range(len(offsets))):
            if seen[index]:
                keys.setdefault(key, []).append(index)
        planes[name] = [(key, offsets[ix], low[ix], high[ix]) for key, ix in
                        ((key, np.array(ix)) for key, ix in keys.items())]
    found = []
    ordered = sorted(planes)
    for i, first in enumerate(ordered):
        for second in ordered[i + 1:]:
            if places[first] != places[second] and _qc21_coplanar(planes[first],
                                                                    planes[second]):
                found.append((first, second))
    return found


def _qc21_coplanar(mine, theirs):
    """True when a face of one lies in a plane of a face of the other, facing the same way, and
    the two overlap in that plane by more than a speck."""
    import numpy as np
    by_key = {}
    for key, offsets, low, high in theirs:
        by_key[key] = (offsets, low, high)
    for key, offsets, low, high in mine:
        other = by_key.get(key)
        if other is None:
            continue
        axis = int(np.argmax(np.abs(key)))
        keep = [i for i in range(3) if i != axis]
        for a in range(len(offsets)):
            near = np.abs(other[0] - offsets[a]) < _ZFIGHT
            if not near.any():
                continue
            lo = np.maximum(other[1][near][:, keep], low[a][keep])
            hi = np.minimum(other[2][near][:, keep], high[a][keep])
            area = np.clip(hi - lo, 0, None).prod(axis=1)
            if (area > 1e-6).any():
                return True
    return False


def _qc21_tree(ob, shrink):
    """A BVH tree of the evaluated mesh in world space; `shrink`: its faces moved 1 cm in
    towards its middle. Of two objects the smaller is shrunk: faces that only touch (a box on a
    box, a ball on the floor of a room around it) then do not meet, ones that pass through do.
    A fixed distance, a share of a big room would lift its floor."""
    import numpy as np
    from mathutils.bvhtree import BVHTree
    mesh = ob.data
    local = np.empty(len(mesh.vertices) * 3, dtype=np.float64)
    mesh.vertices.foreach_get("co", local)
    matrix = np.array(ob.matrix_world)
    points = local.reshape(-1, 3) @ matrix[:3, :3].T + matrix[:3, 3]
    low, high = points.min(axis=0), points.max(axis=0)
    middle, half = (low + high) / 2, (high - low) / 2
    # An outline (ink) is a hull around the object that may dip into what it stands on.
    ink = sum(abs(mod.thickness) for mod in ob.original.modifiers if mod.type == 'SOLIDIFY' and
              mod.use_flip_normals and mod.show_render)
    factor = np.where(half > 0, np.maximum(0.5, 1 - (0.01 + ink) / np.maximum(half, 1e-9)),
                      1.0) if shrink else np.ones(3)
    points = middle + (points - middle) * factor
    return BVHTree.FromPolygons(points.tolist(), [tuple(p.vertices) for p in mesh.polygons])


def _qc21_intersect(evaluated, names):
    """Pairs of objects whose surfaces pass through each other now: [(name, name)]. Not parts
    of one model (one parent), not a child and its parent."""
    import numpy as np
    from mathutils import Vector
    solid = [name for name in sorted(names) if evaluated[name].type == 'MESH' and
             0 < len(evaluated[name].data.polygons) <= _FACES_MAX]
    boxes = {}
    for name in solid:
        ob = evaluated[name]
        corners = np.array([tuple(ob.matrix_world @ Vector(c)) for c in ob.bound_box])
        boxes[name] = (corners.min(axis=0), corners.max(axis=0))
    trees, found = {}, []
    for i, first in enumerate(solid):
        for second in solid[i + 1:]:
            a, b = evaluated[first].original, evaluated[second].original
            if a.parent == b or b.parent == a or (a.parent is not None and
                                                  a.parent == b.parent):
                continue
            (low_a, high_a), (low_b, high_b) = boxes[first], boxes[second]
            if (np.minimum(high_a, high_b) - np.maximum(low_a, low_b) <= 0).any():
                continue
            size_a = float(np.linalg.norm(high_a - low_a))
            size_b = float(np.linalg.norm(high_b - low_b))
            for name, shrink in ((first, size_a <= size_b), (second, size_b < size_a)):
                if (name, shrink) not in trees:
                    trees[name, shrink] = _qc21_tree(evaluated[name], shrink)
            if trees[first, size_a <= size_b].overlap(trees[second, size_b < size_a]):
                found.append((first, second))
    return found


# Frames that intersections of moving objects are checked at, at most.
_MEET_FRAMES = 60


def _qc33_near_moving(evaluated, moving):
    """The names of the moving objects and of those whose boxes overlap one of them now."""
    from mathutils import Vector
    boxes = {}
    for name, ob in evaluated.items():
        corners = [ob.matrix_world @ Vector(c) for c in ob.bound_box]
        boxes[name] = ([min(c[i] for c in corners) for i in range(3)],
                       [max(c[i] for c in corners) for i in range(3)])
    near = {name for name in moving if name in boxes}
    for name, (low, high) in boxes.items():
        if name not in near and any(all(low[i] <= boxes[m][1][i] and boxes[m][0][i] <= high[i]
                                        for i in range(3)) for m in moving if m in boxes):
            near.add(name)
    return near


def _qc21_moving_meets(scene, objects, moving, meets):
    """{(name, name): first frame} of the pairs, one of them moving, that pass through each
    other in some of up to 12 frames and not in all: a ball through a wall, not a tree of
    overlapping parts. `meets`: {frame: pairs} of the frames qc_scene checked, filled up here."""
    span = scene.frame_end - scene.frame_start
    count = min(span + 1, _MEET_FRAMES)
    before = scene.frame_current
    try:
        for frame in sorted({scene.frame_start + round(i * span / max(1, count - 1))
                             for i in range(count)} - set(meets)):
            scene.frame_set(frame)
            depsgraph = bpy.context.evaluated_depsgraph_get()
            evaluated = {ob.name: ob.evaluated_get(depsgraph) for ob in objects}
            names = _qc33_near_moving(evaluated, moving)
            meets[frame] = set(_qc21_intersect(evaluated, sorted(
                names - _scenery(evaluated))))
    finally:
        scene.frame_set(before)
    every = set.intersection(*meets.values())
    found = {}
    for frame in sorted(meets):
        for pair in meets[frame] - every:
            if pair[0] in moving or pair[1] in moving:
                found.setdefault(pair, frame)
    return found


def _qc21_mesh_health(ob):
    """What is broken in the evaluated mesh, as short phrases: faces whose normals point the
    other way than their neighbours', faces of no area, edges of more than two faces, loose
    vertices and edges."""
    import bmesh
    if not 0 < len(ob.data.polygons) <= _FACES_MAX:
        return []
    bm = bmesh.new()
    try:
        bm.from_mesh(ob.data)
        flipped = sum(1 for e in bm.edges if len(e.link_faces) == 2 and not e.is_contiguous)
        multi = sum(1 for e in bm.edges if len(e.link_faces) > 2)
        zero = sum(1 for f in bm.faces if f.calc_area() < 1e-12)
        loose = sum(1 for v in bm.verts if not v.link_edges) + \
            sum(1 for e in bm.edges if not e.link_faces)
    finally:
        bm.free()
    return [text for count, text in (
        (flipped, "{:d} edges between faces facing opposite ways"),
        (zero, "{:d} faces of no area"), (multi, "{:d} edges of 3+ faces"),
        (loose, "{:d} loose vertices or edges")) if count for text in [text.format(count)]]


def _qc21_picture_box(scene, camera, points):
    """(left, right, bottom, top) of the box around the points (world) on the picture of the
    camera, in picture widths and heights, cut to the picture; None when it reaches behind the
    camera or misses the picture."""
    import numpy as np
    data = camera.data
    if data.type not in {'PERSP', 'ORTHO'}:
        return None
    to_camera = np.array(camera.matrix_world.normalized().inverted())
    points = points @ to_camera[:3, :3].T + to_camera[:3, 3]
    frame = data.view_frame(scene=scene)
    left, right = min(v.x for v in frame), max(v.x for v in frame)
    bottom, top = min(v.y for v in frame), max(v.y for v in frame)
    x, y = points[:, 0], points[:, 1]
    if data.type == 'PERSP':
        if (points[:, 2] > -data.clip_start).any():
            return None
        x, y = x * -frame[0].z / -points[:, 2], y * -frame[0].z / -points[:, 2]
    box = (max(0.0, (x.min() - left) / (right - left)), min(1.0, (x.max() - left) / (right - left)),
           max(0.0, (y.min() - bottom) / (top - bottom)), min(1.0, (y.max() - bottom) /
                                                              (top - bottom)))
    return box if box[1] > box[0] and box[3] > box[2] else None


# Wave 30: surfaces. Base colors nothing real has (linear luminance): fresh snow reflects about
# 0.85 of the light, charcoal 0.03; a white of 1.0 burns out once lit, a black of 0 is a hole
# without shading. Metals reflect half the light and more.
_ALBEDO = (0.012, 0.92)
_METAL_ALBEDO = 0.3
# A texture stretched more than this, one way against the other, and on more than this share of
# the surface of a mesh.
_UV_STRETCH = (2.1, 0.25)
# Emission over this (strength times its brightest channel) shines brighter than white.
_GLOW = 2.0


def _qc30_albedo(material):
    """The lit shaders of the material whose base color nothing real has: ["0.98", ...]."""
    tree = material.node_tree
    if tree is None or any(n.bl_idname == "ShaderNodeShaderToRGB" for n in tree.nodes):
        return []
    odd = []
    for node in tree.nodes:
        if node.bl_idname == "ShaderNodeBsdfPrincipled":
            color, metal = node.inputs["Base Color"], node.inputs["Metallic"]
            clear = node.inputs.get("Transmission Weight") or node.inputs.get("Transmission")
            if metal.is_linked or (clear is not None and (clear.is_linked or
                                                          clear.default_value > 0.5)):
                continue
            is_metal = metal.default_value >= 0.5
        elif node.bl_idname == "ShaderNodeBsdfDiffuse":
            color, is_metal = node.inputs["Color"], False
        else:
            continue
        if color.is_linked or not node.outputs[0].is_linked:
            continue
        r, g, b = color.default_value[:3]
        value = 0.2126 * r + 0.7152 * g + 0.0722 * b
        if is_metal and value < _METAL_ALBEDO:
            odd.append("{:.2f} metal".format(value))
        elif not is_metal and not _ALBEDO[0] <= value <= _ALBEDO[1]:
            odd.append("{:.3f}".format(value) if value < 0.1 else "{:.2f}".format(value))
    return odd


def _qc30_uv_images(material):
    """How wide each image that a UV map places is per height, times the scale of a Mapping
    node in front of it: what one unit of the UV map is on the picture."""
    tree = material.node_tree
    aspects = []
    if tree is None or not _qc7_reads_uv(material):
        return aspects
    for node in tree.nodes:
        if node.type != 'TEX_IMAGE' or node.image is None or node.projection != 'FLAT':
            continue
        width, height = node.image.size
        aspect = width / height if width and height else 1.0
        vector = node.inputs["Vector"]
        if vector.is_linked and vector.links[0].from_node.type == 'MAPPING':
            scale = vector.links[0].from_node.inputs["Scale"]
            if not scale.is_linked and scale.default_value[1]:
                aspect *= scale.default_value[0] / scale.default_value[1]
        aspects.append(aspect)
    return aspects


def _qc30_uv_stretch(ob, aspect):
    """Share of the surface of the mesh (its size in the world) where the image is stretched
    over 2:1 or the UV map has no room."""
    import numpy as np
    mesh = ob.data
    layer = mesh.uv_layers.active
    if layer is None or not len(mesh.polygons):
        return 0.0
    mesh.calc_loop_triangles()
    count = len(mesh.loop_triangles)
    if not count:
        return 0.0
    co = np.empty(len(mesh.vertices) * 3, np.float64)
    mesh.vertices.foreach_get("co", co)
    matrix = np.array(ob.matrix_world, np.float64)
    co = co.reshape(-1, 3) @ matrix[:3, :3].T + matrix[:3, 3]
    corners = np.empty(count * 3, np.int64)
    mesh.loop_triangles.foreach_get("vertices", corners)
    loops = np.empty(count * 3, np.int64)
    mesh.loop_triangles.foreach_get("loops", loops)
    uv = np.empty(len(mesh.loops) * 2, np.float64)
    layer.data.foreach_get("uv", uv)
    p = co[corners.reshape(-1, 3)]
    q = uv.reshape(-1, 2)[loops.reshape(-1, 3)]
    q[:, :, 0] *= aspect
    e1, e2 = p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]
    q1, q2 = q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]
    length = np.linalg.norm(e1, axis=1)
    normal = np.cross(e1, e2)
    area = np.linalg.norm(normal, axis=1) / 2
    keep = (area > 1e-12) & (length > 1e-9)
    if not keep.any():
        return 0.0
    e1, e2, q1, q2, length, normal, area = (a[keep] for a in (e1, e2, q1, q2, length, normal,
                                                              area))
    u = e1 / length[:, None]
    v = np.cross(normal, e1)
    v /= np.linalg.norm(v, axis=1)[:, None]
    # The triangle in its own plane: (length, 0) and (x2, y2).
    x2, y2 = (e2 * u).sum(axis=1), (e2 * v).sum(axis=1)
    # J maps the plane onto the image: J @ [[length, x2], [0, y2]] = [q1 q2].
    a = q1[:, 0] / length
    c = q1[:, 1] / length
    b = (q2[:, 0] - a * x2) / y2
    d = (q2[:, 1] - c * x2) / y2
    e, f, g, h = (a + d) / 2, (a - d) / 2, (c + b) / 2, (c - b) / 2
    first, second = np.hypot(e, h), np.hypot(f, g)
    big, small = first + second, np.abs(first - second)
    bad = (big < 1e-9) | (big > _UV_STRETCH[0] * np.maximum(small, 1e-12))
    return float(area[bad].sum() / area.sum())


def _qc30_glow(material):
    """How bright the material shines by itself: the largest emission strength times its
    brightest channel, 0 for none."""
    tree = material.node_tree
    best = 0.0
    if tree is None:
        return best
    for node in tree.nodes:
        if node.bl_idname == "ShaderNodeEmission":
            color, strength = node.inputs["Color"], node.inputs["Strength"]
        elif node.bl_idname == "ShaderNodeBsdfPrincipled":
            color = node.inputs.get("Emission Color") or node.inputs.get("Emission")
            strength = node.inputs.get("Emission Strength")
        else:
            continue
        if color is None or strength is None or strength.is_linked or \
                not node.outputs[0].is_linked:
            continue
        bright = 1.0 if color.is_linked else max(color.default_value[:3])
        best = max(best, strength.default_value * bright)
    return best


def _qc30_glares(tree, seen=None):
    """True when a compositor node tree has a glare or bloom, in a group too."""
    seen = seen if seen is not None else set()
    if tree is None or tree.name in seen:
        return False
    seen.add(tree.name)
    for node in tree.nodes:
        if node.bl_idname == "CompositorNodeGlare" or (
                node.type == 'GROUP' and node.node_tree is not None and (
                    node.node_tree.name.startswith("Bloom") or
                    _qc30_glares(node.node_tree, seen))):
            return True
    return False


def _qc30_bloom(scene):
    """True when the rendered picture gets a bloom: a glare in the compositor. Read as post()
    of kit.py writes it: effects (5.3), the compositing node group (5.0 to 5.2), the scene's
    own node tree (4.x); each of the others is deprecated where it is not used."""
    if not scene.render.use_compositing:
        return False
    effects = getattr(scene, "compositor_effects", None)
    if effects is not None:
        return any(getattr(effect, "enable_for_render", True) and
                   _qc30_glares(effect.node_group) for effect in effects)
    if hasattr(scene, "compositing_node_group"):
        return _qc30_glares(scene.compositing_node_group)
    return bool(scene.use_nodes) and _qc30_glares(scene.node_tree)


def _qc31_textured_world(world):
    """True when the world's light comes from a sky or an image (it has a sun that casts
    shadows), not from one color."""
    if world is None or world.node_tree is None:
        return False
    output = next((node for node in world.node_tree.nodes
                   if node.type == 'OUTPUT_WORLD' and node.is_active_output), None)
    if output is None or not output.inputs["Surface"].is_linked:
        return False
    node = output.inputs["Surface"].links[0].from_node
    return node.type != 'BACKGROUND' or node.inputs["Color"].is_linked


def _qc31_no_shadow(scene, standing):
    """W no-shadow: what stands on something but casts no shadow there looks pasted on, as if
    it floated: its visible_shadow is off, or no light casts shadows (and the world is one
    color)."""
    if scene.render.engine == 'BLENDER_WORKBENCH' or not standing:
        return []
    lights = [ob for ob in scene.objects if ob.type == 'LIGHT' and not ob.hide_render and
              ob.data.energy > 0]
    unlit = bool(lights) and not any(getattr(ob.data, "use_shadow", True) for ob in lights) \
        and not _qc31_textured_world(scene.world)
    off = ["{:s} on {:s}".format(name, below) for name, below in standing
           if not getattr(bpy.data.objects[name], "visible_shadow", True)]
    found = []
    if off:
        found.append(["W", "no-shadow", "stands on something but casts no shadow (visible_shadow "
                      "off), it looks pasted on: " + _names(off) + "; ob.visible_shadow = True"])
    if unlit:
        found.append(["W", "no-shadow", "no light casts a shadow (use_shadow off: {:s}), what "
                      "stands on something looks pasted on: {:s}".format(
                          _names(ob.name for ob in lights), _names(
                              "{:s} on {:s}".format(*hint) for hint in standing))])
    return found



# Shots: under half a second on screen is a flash; two cameras less than 30 degrees apart
# around the subject, the subject about as big, make a jump cut.
_SHOT_MIN = 0.5
_JUMP = (30.0, 1.25)
# The horizon: a tilt under half a degree is not seen, one over 10 is a Dutch angle on purpose.
_TILT = (0.5, 10.0)
# A moving camera is checked on every 2nd frame, at most this many frames.
_THROUGH_FRAMES = 120


def _qc32_shots(scene):
    """(camera, first frame, last frame) of each shot in the frame range: markers bound to
    cameras cut (cut() of kit.py), before the first marker its camera is used."""
    marks = sorted(((m.frame, m.camera) for m in scene.timeline_markers if m.camera),
                   key=lambda mark: mark[0])
    if not marks:
        return [(scene.camera, scene.frame_start, scene.frame_end)] if scene.camera else []
    start, end = scene.frame_start, scene.frame_end
    earlier = [cam for frame, cam in marks if frame <= start]
    shots = [[start, earlier[-1] if earlier else marks[0][1]]]
    for frame, cam in marks:
        if start < frame <= end and cam != shots[-1][1]:
            shots.append([frame, cam])
    return [(cam, first, shots[i + 1][0] - 1 if i + 1 < len(shots) else end)
            for i, (first, cam) in enumerate(shots)]


def _qc32_roll(matrix):
    """How far the horizon tilts on the picture of a camera at this matrix, in degrees; 0 for
    one that looks nearly straight down or up, which shows no horizon."""
    axes = matrix.to_3x3()
    right, up, back = axes.col[0], axes.col[1], axes.col[2]
    if abs(back.normalized().z) > 0.95:
        return 0.0
    return math.degrees(math.atan2(right.z, up.z))


def _qc32_noisy(cam):
    """True when a NOISE modifier shakes the camera's rotation (handheld()): its tilt sways."""
    return any(mod.type == 'NOISE' for curve in _fcurves(cam)  # noqa: F821, from kit.py
               if curve.data_path.startswith("rotation") for mod in curve.modifiers)


def _qc32_width(scene, cam, matrix, center):
    """How wide the picture of the camera at this matrix is where the point center is: meters."""
    corners = cam.data.view_frame(scene=scene)
    width = max(c.x for c in corners) - min(c.x for c in corners)
    if cam.data.type == 'ORTHO':
        return width
    depth = -(matrix.inverted() @ center).z
    return width / -corners[0].z * depth if depth > 0 else None


def _qc32_jump(scene, before, after):
    """(camera before, camera after, frame, degrees) when the cut from shot `before` to shot
    `after` is a jump cut: the subject seen from nearly the same side at about the same size."""
    cam_a, _first, last = before
    cam_b, first, _last = after
    if cam_a.data.type != cam_b.data.type or cam_a.data.type not in {'PERSP', 'ORTHO'}:
        return None
    scene.frame_set(last)
    a = cam_a.matrix_world.copy()
    scene.frame_set(first)
    b = cam_b.matrix_world.copy()
    try:
        center, _radius = _cam_bounds(None)  # noqa: F821, from kit.py
    except ValueError:
        return None
    to_a, to_b = a.translation - center, b.translation - center
    if to_a.length < 1e-6 or to_b.length < 1e-6:
        return None
    angle = math.degrees(to_a.angle(to_b))
    width_a, width_b = _qc32_width(scene, cam_a, a, center), _qc32_width(scene, cam_b, b, center)
    if not width_a or not width_b:
        return None
    if angle < _JUMP[0] and max(width_a, width_b) / min(width_a, width_b) < _JUMP[1]:
        return cam_a.name, cam_b.name, first, angle
    return None


def _qc32_closed(ob):
    """True when every edge of the mesh borders two faces or more: it has an inside."""
    import numpy as np
    mesh = ob.data
    if not len(mesh.edges) or not len(mesh.polygons):
        return False
    edges = np.empty(len(mesh.loops), dtype=np.int64)
    mesh.loops.foreach_get("edge_index", edges)
    return bool((np.bincount(edges, minlength=len(mesh.edges)) >= 2).all())


def _qc32_through_at(cam, meshes, depsgraph, closed, rooms):
    """Names of the meshes the camera is inside of (closed ones, not rooms) or nearer to than
    its clip_start, now."""
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    eye = cam.evaluated_get(depsgraph).matrix_world.translation
    clip = cam.data.clip_start
    hits = []
    for ob in meshes:
        evaluated = ob.evaluated_get(depsgraph)
        corners = [evaluated.matrix_world @ Vector(c) for c in evaluated.bound_box]
        if any(eye[i] < min(c[i] for c in corners) - clip or eye[i] > max(c[i] for c in corners)
               + clip for i in range(3)):
            continue
        if len(evaluated.data.polygons) > _FACES_MAX:
            continue
        tree = BVHTree.FromObject(evaluated, depsgraph)
        to_local = evaluated.matrix_world.inverted_safe()
        nearest = tree.find_nearest(to_local @ eye)
        if nearest[0] is not None and (evaluated.matrix_world @ nearest[0] - eye).length < clip:
            hits.append(ob.name)
            continue
        if ob.name not in rooms:
            if ob.name not in closed:
                closed[ob.name] = _qc32_closed(evaluated)
            if closed[ob.name] and _qc15_inside(eye, evaluated, depsgraph):
                hits.append(ob.name)
    return hits


def _qc32_title_safe(scene, objects, frames):
    """Names of the texts that reach outside the title-safe area in every checked frame that
    shows them (at least half of them on the picture)."""
    texts = [ob for ob in objects if ob.type == 'FONT']
    if not texts:
        return []
    margin_x, margin_y = scene.safe_areas.title[0] / 2, scene.safe_areas.title[1] / 2
    shown, unsafe = {}, {}
    for frame in frames:
        scene.frame_set(frame)
        if scene.camera is None:
            continue
        depsgraph = bpy.context.evaluated_depsgraph_get()
        camera = scene.camera.evaluated_get(depsgraph)
        for ob in texts:
            box = _qc32_span(scene, camera, _world_points(ob.evaluated_get(depsgraph)))
            if box is None:
                continue
            left, right, bottom, top = box
            area = (right - left) * (top - bottom)
            seen = max(0.0, min(right, 1.0) - max(left, 0.0)) * \
                max(0.0, min(top, 1.0) - max(bottom, 0.0))
            if area <= 0 or seen < 0.5 * area:
                continue
            shown[ob.name] = shown.get(ob.name, 0) + 1
            if left < margin_x or right > 1 - margin_x or bottom < margin_y or \
                    top > 1 - margin_y:
                unsafe[ob.name] = unsafe.get(ob.name, 0) + 1
    return sorted(name for name, count in shown.items() if unsafe.get(name) == count)


def _qc32_span(scene, camera, points):
    """(left, right, bottom, top) of the box around the points (world) on the picture of the
    camera, in picture widths and heights, not cut to the picture; None when a point is behind
    the camera."""
    import numpy as np
    data = camera.data
    if data.type not in {'PERSP', 'ORTHO'}:
        return None
    to_camera = np.array(camera.matrix_world.normalized().inverted())
    points = points @ to_camera[:3, :3].T + to_camera[:3, 3]
    frame = data.view_frame(scene=scene)
    left, right = min(v.x for v in frame), max(v.x for v in frame)
    bottom, top = min(v.y for v in frame), max(v.y for v in frame)
    x, y = points[:, 0], points[:, 1]
    if data.type == 'PERSP':
        if (points[:, 2] > -data.clip_start).any():
            return None
        x, y = x * -frame[0].z / -points[:, 2], y * -frame[0].z / -points[:, 2]
    return ((x.min() - left) / (right - left), (x.max() - left) / (right - left),
            (y.min() - bottom) / (top - bottom), (y.max() - bottom) / (top - bottom))


def _qc32_rooms(meshes, objects):
    """Names of the meshes that hold another object whole, inside their box: rooms, where the
    camera belongs inside."""
    from mathutils import Vector
    rooms = set()
    for ob in meshes:
        to_local = ob.matrix_world.inverted_safe()
        low = [min(c[i] for c in ob.bound_box) for i in range(3)]
        high = [max(c[i] for c in ob.bound_box) for i in range(3)]
        margin = [1e-3 * max(1e-6, high[i] - low[i]) for i in range(3)]
        for other in objects:
            if other is ob:
                continue
            corners = [to_local @ (other.matrix_world @ Vector(c)) for c in other.bound_box]
            if all(low[i] + margin[i] < c[i] < high[i] - margin[i]
                   for c in corners for i in range(3)):
                rooms.add(ob.name)
                break
    return rooms


def _qc32_spans(frames, step):
    """[40, 42, 44, 60] checked every 2nd frame -> "40-44, 60"."""
    parts, first, previous = [], None, None
    for frame in sorted(frames) + [None]:
        if first is None:
            first = previous = frame
        elif frame is not None and frame - previous <= step:
            previous = frame
        else:
            parts.append(str(first) if first == previous else "{:d}-{:d}".format(first, previous))
            first = previous = frame
    return ", ".join(parts[:4]) + (" ..." if len(parts) > 4 else "")


def _qc32_camera(scene, objects, inside, checked):
    """What the shots and their cameras do wrong: W short-shot, cut-jump, tilted,
    camera-through, title-safe."""
    found = []
    shots = _qc32_shots(scene)
    if not shots:
        return found
    fps = scene.render.fps / scene.render.fps_base
    now = scene.frame_current
    jumps, rolls, through, step = [], {}, {}, 2
    try:
        # Only between two cuts: a film may start or end on a short shot of a title.
        short = ["{:s} {:d}-{:d}".format(cam.name, first, last)
                 for cam, first, last in shots[1:-1] if last - first + 1 < _SHOT_MIN * fps]
        if short:
            found.append(["W", "short-shot", "on screen under half a second between cuts, a "
                          "flash: " + _names(short) + "; cut() later or leave it out"])
        meshes = [ob for ob in objects if ob.type == 'MESH']
        rooms = _qc32_rooms(meshes, objects)
        closed = {}
        total = sum(last - first + 1 for _cam, first, last in shots)
        step = max(2, math.ceil(total / _THROUGH_FRAMES))
        for index, (cam, first, last) in enumerate(shots):
            eyes = []
            for frame in sorted({first, (first + last) // 2, last}):
                scene.frame_set(frame)
                eyes.append(cam.matrix_world.translation.copy())
                rolls.setdefault(cam.name, []).append(_qc32_roll(cam.matrix_world))
            if max((eye - eyes[0]).length for eye in eyes) > 1e-4:
                for frame in range(first, last + 1, step):
                    scene.frame_set(frame)
                    for name in _qc32_through_at(cam, meshes, bpy.context.evaluated_depsgraph_get(),
                                                 closed, rooms):
                        through.setdefault(name, []).append(frame)
            if index:
                jump = _qc32_jump(scene, shots[index - 1], shots[index])
                if jump:
                    jumps.append(jump)
        unsafe = _qc32_title_safe(scene, objects, checked)
    finally:
        scene.frame_set(now)
    if jumps:
        found.append(["W", "cut-jump", "a cut between cameras that see the subject from nearly "
                      "the same side at the same size, a jump: " + _names(
                          "{:s} to {:s} at {:d} ({:.0f}° apart)".format(*jump)
                          for jump in jumps) + "; move one 30° or more around, or change the "
                      "size of the shot"])
    cameras = {cam.name: cam for cam, _first, _last in shots}
    tilted = ["{:s} {:+.1f}°".format(name, sum(values) / len(values))
              for name, values in sorted(rolls.items())
              if not _qc32_noisy(cameras[name]) and
              all(_TILT[0] <= abs(v) <= _TILT[1] for v in values) and
              len({v > 0 for v in values}) == 1 and max(values) - min(values) < 1.0]
    if tilted:
        found.append(["W", "tilted", "the horizon tilts a little, it looks like a mistake: " +
                      _names(tilted) + "; level it with aim(cam, target), or tilt it over "
                      "10° on purpose"])
    through = {name: frames for name, frames in through.items() if name not in inside}
    if through:
        found.append(["W", "camera-through", "the moving camera goes through an object (inside "
                      "it or nearer than its clip_start): " + _names(
                          "{:s} ({:s})".format(name, _qc32_spans(frames, step))
                          for name, frames in sorted(through.items())) +
                      "; move the camera's path"])
    if unsafe:
        found.append(["W", "title-safe", "text reaches outside the title-safe area, {:g} % in "
                      "from left and right, {:g} % from top and bottom (scene.safe_areas.title): "
                      "{:s}; move it in or make it smaller".format(
                          round(50 * scene.safe_areas.title[0], 1),
                          round(50 * scene.safe_areas.title[1], 1), _names(unsafe))])
    return found



# Motion: over 8 % of the picture's width a frame (across it in half a second), two frames
# running, strobes without motion blur (one frame is a jump: a loop starting again, motion blur
# would smear it). A camera whose
# velocity changes by over half its top speed from one frame to the next, and three times as
# much as it usually does a frame, jerks: a start or a stop at once changes it by all of it, a
# corner of 90 degrees by 1.4 times; a steady circle or a fast pan turns it a little every
# frame and is smooth.
_FAST = 0.08
_JERK = 0.5
# Frames checked for motion: every frame, at most this many.
_MOTION_FRAMES = 240


def _qc33_motion(scene, objects, shots):
    """W fast-motion and camera-jerk: the subjects' places on the picture and the camera's place
    and view, frame by frame (at most _MOTION_FRAMES), within each shot."""
    import numpy as np
    from mathutils import Vector
    found = []
    total = sum(last - first + 1 for _cam, first, last in shots)
    step = max(1, math.ceil(total / _MOTION_FRAMES))
    now = scene.frame_current
    fast, jerks = {}, {}
    try:
        for cam, first, last in shots:
            frames = list(range(first, last + 1, step))
            if len(frames) < 3:
                continue
            places, eyes, views = [], [], []
            for frame in frames:
                scene.frame_set(frame)
                depsgraph = bpy.context.evaluated_depsgraph_get()
                camera = cam.evaluated_get(depsgraph)
                eyes.append(np.array(camera.matrix_world.translation))
                views.append(np.array(camera.matrix_world.to_3x3() @ Vector((0.0, 0.0, -1.0))))
                row = {}
                for ob in objects:
                    evaluated = ob.evaluated_get(depsgraph)
                    corners = [evaluated.matrix_world @ Vector(c) for c in evaluated.bound_box]
                    middle = sum(corners, Vector()) / 8.0
                    box = _qc32_span(scene, camera, np.array([tuple(middle)]))
                    if box is not None and 0 <= box[0] <= 1 and 0 <= box[2] <= 1:
                        row[ob.name] = (box[0], box[2])
                places.append(row)
            quick = {}
            for i in range(1, len(frames)):
                for name, (x, y) in places[i].items():
                    if name in places[i - 1]:
                        x0, y0 = places[i - 1][name]
                        move = math.hypot(x - x0, (y - y0) * scene.render.resolution_y /
                                          max(1, scene.render.resolution_x)) / step
                        if move > _FAST:
                            quick.setdefault(name, {})[i] = move
            for name, steps in quick.items():
                rows = [(frames[i], move) for i, move in steps.items()
                        if i - 1 in steps or i + 1 in steps]
                if rows:
                    fast.setdefault(name, []).extend(rows)
            if _qc32_noisy(cam):
                continue
            # How the place and the view change a frame, and how that changes: a corner or a
            # stop without easing changes it at once.
            for kind, values in (("moves", np.array(eyes)), ("turns", np.array(views))):
                velocity = np.diff(values, axis=0)
                top = float(np.linalg.norm(velocity, axis=1).max())
                if top <= 1e-4:
                    continue
                change = np.linalg.norm(np.diff(velocity, axis=0), axis=1)
                usual = float(np.median(change)) if len(change) >= 3 else 0.0
                for i in np.nonzero((change > _JERK * top) & (change > 3.0 * usual))[0]:
                    jerks.setdefault(cam.name, []).append((frames[i + 1], kind))
    finally:
        scene.frame_set(now)
    if fast and not scene.render.use_motion_blur:
        found.append(["W", "fast-motion", "moves over {:.0f} % of the picture a frame, it "
                      "strobes without motion blur: ".format(100 * _FAST) + _names(
                          "{:s} ({:.0f} % at {:d})".format(name, 100 * max(r[1] for r in rows),
                                                          max(rows, key=lambda r: r[1])[0])
                          for name, rows in fast.items()) + "; film(motion_blur=True)"])
    if jerks:
        found.append(["W", "camera-jerk", "the camera starts or stops at once, it jerks: " +
                      _names("{:s} {:s} ({:s})".format(name, rows[0][1], _qc32_spans(
                          [frame for frame, _kind in rows], step)) for name, rows in
                          jerks.items()) + "; ease(cam, \"smooth\") or ease=True"])
    return found


# Volume loss: where two bones blend, linear skinning pulls the skin toward the bones as they
# bend or twist (to cos(angle / 2) of its thickness half way); under this share it shows.
_THIN = 0.7


def _qc34_segment(points, head, tail):
    """Distances of the points (n x 3) to the segment from head to tail."""
    import numpy as np
    axis = tail - head
    length = float(axis @ axis) or 1e-12
    t = np.clip((points - head) @ axis / length, 0.0, 1.0)
    return np.linalg.norm(points - (head + t[:, None] * axis), axis=1)


def _qc34_thinning(ob, depsgraph):
    """(share, bone) where the skin of ob is thinnest against its rest pose, among the
    vertices two bones share (the strongest under 0.9 of the weight): their distance to the
    bone that moves them most, posed against at rest, the thinnest tenth by bone; None when ob is not
    deformed by an armature alone or has nothing to measure."""
    import numpy as np
    mods = [m for m in ob.modifiers if m.show_render]
    armature = next((m.object for m in mods if m.type == 'ARMATURE' and m.object), None)
    if armature is None or _qc34_preserves(mods) or len(ob.data.vertices) > _FACES_MAX:
        return None
    evaluated = ob.evaluated_get(depsgraph)
    mesh = evaluated.data
    if len(mesh.vertices) != len(ob.data.vertices):
        return None
    names = {group.index: group.name for group in ob.vertex_groups}
    bones = armature.data.bones
    pose = armature.evaluated_get(depsgraph).pose
    rows = {}
    for vertex in ob.data.vertices:
        weights = sorted(((g.weight, names.get(g.group)) for g in vertex.groups
                          if names.get(g.group) in bones and g.weight > 0), reverse=True)
        if len(weights) < 2 or weights[0][0] > 0.9 * sum(w for w, _n in weights):
            continue
        rows.setdefault(weights[0][1], []).append(vertex.index)
    if not rows:
        return None
    rest_world = np.array(ob.matrix_world)
    now_world = np.array(evaluated.matrix_world)
    to_world = np.array(armature.matrix_world)
    count = len(ob.data.vertices)
    rest = np.empty(count * 3)
    ob.data.vertices.foreach_get("co", rest)
    rest = rest.reshape(-1, 3) @ rest_world[:3, :3].T + rest_world[:3, 3]
    now = np.empty(count * 3)
    mesh.vertices.foreach_get("co", now)
    now = now.reshape(-1, 3) @ now_world[:3, :3].T + now_world[:3, 3]
    worst = None
    for bone, index in rows.items():
        if len(index) < 4:
            continue
        data, posed = bones[bone], pose.bones[bone]
        point = lambda v: to_world[:3, :3] @ np.array(v) + to_world[:3, 3]  # noqa: E731
        before = _qc34_segment(rest[index], point(data.head_local), point(data.tail_local))
        after = _qc34_segment(now[index], point(posed.head), point(posed.tail))
        keep = before > 1e-6
        if keep.sum() < 4:
            continue
        share = float((after[keep] / before[keep]).min())
        if worst is None or share < worst[0]:
            worst = (share, bone)
    return worst


def _qc34_preserves(mods):
    """True when an Armature modifier keeps the volume (dual quaternions)."""
    return any(m.type == 'ARMATURE' and m.use_deform_preserve_volume for m in mods)


def _qc34_volume(scene, objects, frames):
    """W volume-loss: skin that thins where bones bend or twist, in a checked frame."""
    now = scene.frame_current
    thin = {}
    try:
        for frame in frames:
            scene.frame_set(frame)
            depsgraph = bpy.context.evaluated_depsgraph_get()
            for ob in objects:
                if ob.type != 'MESH':
                    continue
                found = _qc34_thinning(ob, depsgraph)
                if found and found[0] < _THIN and (ob.name not in thin or
                                                   found[0] < thin[ob.name][0]):
                    thin[ob.name] = (found[0], found[1], frame)
    finally:
        scene.frame_set(now)
    if not thin:
        return []
    return [["W", "volume-loss", "the skin thins where bones bend or twist (candy wrapper): " +
             _names("{:s} at {:s} {:.0f} % thick (frame {:d})".format(name, bone, 100 * share,
                                                                    frame)
                    for name, (share, bone, frame) in thin.items()) +
             "; ob.modifiers[\"Armature\"].use_deform_preserve_volume = True"]]


# Criteria of accept(): at most this many frames of a range are looked at.
_ACCEPT_FRAMES = 24


def _qc35_frames(scene, when):
    """The frames a criterion is about: WHEN of accept() (in shot N, at N, N-M, start, end),
    None: the whole range; at most _ACCEPT_FRAMES of a range, its ends among them."""
    first, last = scene.frame_start, scene.frame_end
    if when:
        words = when.lower().split()
        if words[0] == "in":
            shots = _qc32_shots(scene)
            number = int(words[-1])
            if not 1 <= number <= len(shots):
                raise ValueError("there is no shot {:d}, there are {:d}".format(
                    number, len(shots)))
            _cam, first, last = shots[number - 1]
        elif words[0] == "start":
            return [first]
        elif words[0] == "end":
            return [last]
        else:
            span = words[-1].split("-")
            first, last = int(span[0]), int(span[-1])
    count = min(last - first + 1, _ACCEPT_FRAMES)
    return sorted({first + round(i * (last - first) / max(1, count - 1)) for i in range(count)})


def _qc35_box(scene, ob, depsgraph):
    """(left, right, bottom, top) of ob on the picture, cut to it, or None out of it: of its
    vertices, as lens_for() frames it (the corners of its box stand out of a ball)."""
    evaluated = ob.evaluated_get(depsgraph)
    camera = scene.camera.evaluated_get(depsgraph)
    return _qc21_picture_box(scene, camera, _lens_points(evaluated))  # noqa: F821, kit.py


def _qc35_one(scene, form, parts, codes):
    """(met, what it found) of one criterion."""
    if form == "length":
        fps = scene.render.fps / scene.render.fps_base
        frames = scene.frame_end - scene.frame_start + 1
        want = float(parts["value"])
        if parts["unit"].startswith("s"):
            return abs(frames / fps - want) <= 0.5 / fps, "{:g} s".format(round(frames / fps, 2))
        return frames == round(want), "{:d} frames".format(frames)
    if form == "shots":
        count = len(_qc32_shots(scene))
        return count == int(parts["value"]), "{:d} shots".format(count)
    if form == "no":
        code = parts["code"]
        hits = [c for c in codes if c.split()[0] == code or c.split()[-1] == code]
        return not hits, ", ".join(sorted(set(hits))) or "none"
    ob = bpy.data.objects.get(parts["name"])
    if ob is None:
        import difflib
        close = difflib.get_close_matches(parts["name"], bpy.data.objects.keys(), 2)
        return False, "no object {:s}{:s}".format(parts["name"], (
            ", close: " + ", ".join(close)) if close else "")
    other = None
    if form == "where":
        other = bpy.data.objects.get(parts["other"])
        if other is None:
            return False, "no object {:s}".format(parts["other"])
    frames = _qc35_frames(scene, parts.get("when"))
    now = scene.frame_current
    bad, values, places = [], [], []
    try:
        for frame in frames:
            scene.frame_set(frame)
            depsgraph = bpy.context.evaluated_depsgraph_get()
            if scene.camera is None:
                return False, "no camera"
            box = _qc35_box(scene, ob, depsgraph)
            shown = box is not None and not ob.hide_render
            if form == "state":
                what = parts["what"].lower()
                if what in ("visible", "hidden"):
                    if shown != (what == "visible"):
                        bad.append(frame)
                else:
                    places.append(ob.evaluated_get(depsgraph).matrix_world.translation.copy())
            elif form == "fills":
                share = max(box[1] - box[0], box[3] - box[2]) if shown else 0.0
                values.append(share)
                low = float(parts["low"]) / 100
                high = float(parts["high"]) / 100 if "high" in parts else None
                if share < low - 1e-6 or (high is not None and share > high + 1e-6):
                    bad.append(frame)
            else:
                there = _qc35_box(scene, other, depsgraph)
                if box is None or there is None:
                    bad.append(frame)
                    continue
                a = ((box[0] + box[1]) / 2, (box[2] + box[3]) / 2)
                b = ((there[0] + there[1]) / 2, (there[2] + there[3]) / 2)
                rel = parts["rel"].lower()
                ok = {"left of": a[0] < b[0], "right of": a[0] > b[0], "above": a[1] > b[1],
                      "below": a[1] < b[1]}[rel]
                if not ok:
                    bad.append(frame)
    finally:
        scene.frame_set(now)
    if form == "state" and parts["what"].lower() in ("moves", "still"):
        far = max(((p - places[0]).length for p in places), default=0.0)
        moved = far > 0.01
        return moved == (parts["what"].lower() == "moves"), "moves {:.2f} m".format(far)
    span = "frames {:d}-{:d}".format(frames[0], frames[-1]) if len(frames) > 1 else \
        "frame {:d}".format(frames[0])
    if form == "fills":
        found = "{:.0f}-{:.0f} % in {:s}".format(100 * min(values), 100 * max(values), span)
    else:
        found = span
    if bad:
        found += ", not at " + _qc32_spans(bad, max(1, frames[1] - frames[0]) if len(
            frames) > 1 else 1)
    return not bad, found


def _qc35_accept(scene, found):
    """The criteria of accept(): E accept for each one not met, one line with those met."""
    lines = list(scene.get("aif_accept", []))
    if not lines:
        return []
    codes = ["{:s} {:s}".format(level, code) for level, code, _text in found]
    out, met = [], []
    for line in lines:
        try:
            form, parts = _accept_parse(line)  # noqa: F821 (kit.py, same namespace)
            ok, what = _qc35_one(scene, form, parts, codes)
        except ValueError as exc:
            ok, what = False, str(exc)
        if ok:
            met.append(line)
        else:
            out.append(["E", "accept", "{:s}: {:s}".format(line, what)])
    if met:
        out.append(["ok", "accept", "{:d} of {:d} met: {:s}".format(
            len(met), len(lines), "; ".join(met))])
    return out


# Wave 36: simulations that went wrong, judged from their bake (an unbaked one is W sim-unbaked).
# Faster than this, meters a second, nothing in a scene of things falling moves: the solver blew
# up. A cloth or soft body that grows to this many times its size at the start blew up too.
_BLOWN_SPEED = 60.0
_BLOWN_GROWTH = 4.0
# At most this many frames looked at, this many points of a cloth or soft body followed; a
# share of them over this that cross a collider's surface between two frames went through it.
_SIM_FRAMES = 120
_SIM_POINTS = 200
_THROUGH = 0.25


def _qc36_bodies(scene):
    """[(object, kind)] of what a baked simulation moves: rigid, cloth, soft."""
    world = scene.rigidbody_world
    rigid_baked = world is not None and world.enabled and world.point_cache.is_baked
    bodies = []
    for ob in scene.objects:
        if ob.type != 'MESH' or ob.hide_render:
            continue
        if rigid_baked and ob.rigid_body is not None and ob.rigid_body.type == 'ACTIVE' and \
                ob.rigid_body.enabled:
            bodies.append((ob, "rigid"))
            continue
        for mod in ob.modifiers:
            if mod.type in ('CLOTH', 'SOFT_BODY') and mod.show_render and \
                    mod.point_cache.is_baked:
                bodies.append((ob, "cloth" if mod.type == 'CLOTH' else "soft"))
                break
    return bodies


def _qc36_colliders(scene, bodies):
    """Objects others fall on: passive rigid bodies and those with a Collision modifier."""
    moving = {ob.name for ob, _kind in bodies}
    return [ob for ob in scene.objects if ob.type == 'MESH' and ob.name not in moving and (
        (ob.rigid_body is not None and ob.rigid_body.type == 'PASSIVE') or
        any(m.type == 'COLLISION' for m in ob.modifiers))]


def _qc36_points(ob, depsgraph, picks):
    """World points of ob as the simulation has it: the middle of its box (rigid) or some of
    its vertices (cloth, soft)."""
    import numpy as np
    evaluated = ob.evaluated_get(depsgraph)
    matrix = np.array(evaluated.matrix_world)
    if picks is None:
        corners = np.array([tuple(c) for c in evaluated.bound_box])
        middle = (corners.min(axis=0) + corners.max(axis=0)) / 2
        return (matrix[:3, :3] @ middle + matrix[:3, 3])[None, :]
    mesh = evaluated.data
    local = np.empty(len(mesh.vertices) * 3)
    mesh.vertices.foreach_get("co", local)
    local = local.reshape(-1, 3)[picks[picks < len(mesh.vertices)]]
    return local @ matrix[:3, :3].T + matrix[:3, 3]


def _qc36_crosses(collider, starts, ends):
    """How many of the steps from starts to ends (world points) pass through the surface of
    the collider (evaluated)."""
    from mathutils import Vector
    inverse = collider.matrix_world.inverted()
    count = 0
    for start, end in zip(starts, ends):
        a, b = inverse @ Vector(start), inverse @ Vector(end)
        way = b - a
        if way.length < 1e-6:
            continue
        hit = collider.ray_cast(a, way.normalized(), distance=way.length)[0]
        count += bool(hit)
    return count


def _qc36_sims(scene):
    """E sim-explodes: something a simulation moves flies faster than anything falling would,
    or a cloth or soft body grows to several times its size. E fell-through: it passes through
    a collider's surface (the middle of a rigid body, a quarter of the points of a cloth)."""
    import numpy as np
    bodies = _qc36_bodies(scene)
    if not bodies:
        return []
    colliders = _qc36_colliders(scene, bodies)
    first, last = scene.frame_start, scene.frame_end
    step = max(1, math.ceil((last - first + 1) / _SIM_FRAMES))
    frames = list(range(first, last + 1, step))
    if frames[-1] != last:
        frames.append(last)
    fps = scene.render.fps / scene.render.fps_base
    rng = np.random.default_rng(0)
    picks = {}
    for ob, kind in bodies:
        if kind != "rigid":
            count = len(ob.data.vertices)
            picks[ob.name] = np.sort(rng.choice(count, min(count, _SIM_POINTS), replace=False))
    blown, through = {}, {}
    now = scene.frame_current
    try:
        before, size0, frame0 = {}, {}, None
        for frame in frames:
            scene.frame_set(frame)
            depsgraph = bpy.context.evaluated_depsgraph_get()
            solid = {c.name: c.evaluated_get(depsgraph) for c in colliders}
            for ob, kind in bodies:
                points = _qc36_points(ob, depsgraph, picks.get(ob.name))
                if not np.isfinite(points).all():
                    blown.setdefault(ob.name, "its points are not numbers at frame {:d}".format(
                        frame))
                    continue
                if kind != "rigid":
                    size = float(np.linalg.norm(points.max(axis=0) - points.min(axis=0)))
                    size0.setdefault(ob.name, max(size, 1e-6))
                    if size > _BLOWN_GROWTH * size0[ob.name]:
                        blown.setdefault(ob.name, "it grows to {:.0f}x its size at frame "
                                                  "{:d}".format(size / size0[ob.name], frame))
                old = before.get(ob.name)
                if old is not None:
                    seconds = (frame - frame0) / fps
                    speed = float(np.linalg.norm(points - old, axis=1).max()) / seconds
                    if speed > _BLOWN_SPEED:
                        blown.setdefault(ob.name, "it moves {:.0f} m/s at frame {:d}".format(
                            speed, frame))
                    if ob.name not in through:
                        for name, collider in solid.items():
                            crossed = _qc36_crosses(collider, old, points)
                            if crossed and crossed >= max(1, _THROUGH * len(points)):
                                through[ob.name] = (name, frame, kind)
                                break
                before[ob.name] = points
            frame0 = frame
    finally:
        scene.frame_set(now)
    found = []
    if blown:
        found.append(["E", "sim-explodes", "the simulation blew up: " + "; ".join(
            "{:s}: {:s}".format(name, what) for name, what in sorted(blown.items())[:4]) +
            "; start them apart (no overlap), finer steps (rigidbody_world.substeps_per_frame "
            "= 20, cloth(quality=10)), then bake()"])
    if through:
        kinds = {kind for _name, _frame, kind in through.values()}
        found.append(["E", "fell-through", "; ".join(
            "{:s} goes through {:s} at frame {:d}".format(name, other, frame)
            for name, (other, frame, _kind) in sorted(through.items())[:4]) +
            ": finer steps (" + ", ".join(
                (["bpy.context.scene.rigidbody_world.substeps_per_frame = 20"]
                 if "rigid" in kinds else []) +
                (["cloth(ob, quality=10), collider(ground) for its Collision"]
                 if "cloth" in kinds else []) +
                (["soft(ob, quality=2)"] if "soft" in kinds else [])) +
            "), a thicker collider, then bake()"])
    return found


def _qc36_kin(pair):
    """True for two pieces of one object shatter() broke: they touch along their cut."""
    one, two = (bpy.data.objects.get(name) for name in pair)
    return one is not None and two is not None and one.get("aif_piece_of") is not None and \
        one.get("aif_piece_of") == two.get("aif_piece_of")


def qc_scene():
    scene = bpy.context.scene
    found = []
    objects = [ob for ob in scene.objects if _renders(ob)]

    if scene.frame_end < scene.frame_start:
        found.append(["E", "frame-range", "the scene ends at frame {:d}, before it starts at "
                      "{:d}".format(scene.frame_end, scene.frame_start)])

    picture = _output_size(scene)
    if picture[0] % 2 or picture[1] % 2:
        found.append(["E", "odd-size", "the render size {:d}x{:d} is odd, the H.264 video fails "
                      "after every frame is rendered: use even sizes".format(*picture)])

    if scene.render.engine == 'CYCLES':
        used = {slot.material for ob in objects for slot in ob.material_slots
                if slot.material is not None}
        toon = sorted(mat.name for mat in used if mat.node_tree is not None and any(
            node.bl_idname == "ShaderNodeShaderToRGB" for node in mat.node_tree.nodes))
        if toon:
            found.append(["E", "toon-cycles", "toon materials lose their two tones in Cycles (no "
                          "Shader to RGB there): {:s}; render_setup(..., engine=\"EEVEE\")".format(
                              ", ".join(toon[:4]) + (" +{:d} more".format(len(toon) - 4)
                                                     if len(toon) > 4 else ""))])

    seen, sized, inside = set(), set(), set()
    # (camera, object name) -> {frame: in view}, name -> places in the world,
    # name -> [(share outside the picture, width, height)] for the frames that show it
    views, places, edges = {}, {}, {}
    # Per checked frame that shows subjects: the box around all of them on the picture.
    spans = []
    # Per checked frame: the pairs of objects that pass through each other then.
    meets = {}
    floating = sunk = standing = ()
    if scene.camera is None:
        found.append(["E", "no-camera", "the scene has no camera, nothing can be rendered"])
    else:
        frame_before = scene.frame_current
        frames = sorted({scene.frame_start, (scene.frame_start + scene.frame_end) // 2,
                         scene.frame_end})
        for frame in frames:
            scene.frame_set(frame)
            depsgraph = bpy.context.evaluated_depsgraph_get()
            camera = scene.camera.evaluated_get(depsgraph)
            eye = camera.matrix_world.translation
            evaluated = {ob.name: ob.evaluated_get(depsgraph) for ob in objects}
            now = {name for name, ob in evaluated.items() if _in_view(scene, camera, ob)}
            seen |= now
            # One of many linked copies (scatter, ring) is set dressing, not a subject.
            subjects = {ob.name for ob in objects if not (ob.data and ob.data.users > 1)}
            subjects -= _scenery(evaluated)
            span = None
            for name, ob in evaluated.items():
                views.setdefault((scene.camera.name, name), {})[frame] = name in now
                # Where it is and its box: a rig that walks moves too, its object stays.
                places.setdefault(name, set()).add(tuple(
                    round(v, 4) for row in (*ob.matrix_world, *ob.bound_box) for v in row))
                extent = _extent(ob)
                # Flat in one axis is a plane. Flat in two is a line or a point: nothing shows.
                if sum(size > 1e-6 for size in extent) >= 2:
                    sized.add(name)
                # Only an object with volume can have the camera inside, never a ground plane.
                # A room or a sky dome holds what the camera sees, a box around it does not.
                if min(extent) > 1e-6 and _around(ob, eye) and not any(
                        _around(ob, evaluated[other].matrix_world.translation)
                        for other in now if other != name):
                    inside.add(name)
                if name in now and name in subjects:
                    box = _on_picture(scene, camera, _world_points(ob)) or (0.0, 0.0, 0.0)
                    if box[0] < 1.0:
                        edges.setdefault(name, []).append(box)
                    part = _qc21_picture_box(scene, camera, _world_points(ob))
                    if part is not None:
                        span = part if span is None else (
                            min(span[0], part[0]), max(span[1], part[1]),
                            min(span[2], part[2]), max(span[3], part[3]))
            if span is not None:
                spans.append(span)
            meets[frame] = set(_qc21_intersect(evaluated, sorted(
                set(evaluated) - _scenery(evaluated))))
            if frame == frames[0]:
                # Seen from inside, nobody sees what it stands on.
                floating, sunk, standing = _resting(scene, depsgraph, evaluated, [
                    ob.name for ob in objects if ob.name in now and not _keyed(ob) and
                    not _around(evaluated[ob.name], eye)])
        scene.frame_set(frame_before)
        if not seen:
            found.append(["E", "nothing-in-view",
                          "the camera sees no object in the first, middle or last frame"])
    if inside:
        found.append(["W", "camera-inside", "the camera is inside, the view is blocked: " +
                      _names(inside)])
    if scene.camera is not None:
        found += _qc32_camera(scene, objects, inside, sorted({
            scene.frame_start, (scene.frame_start + scene.frame_end) // 2, scene.frame_end}))
        if scene.frame_end > scene.frame_start:
            found += _qc33_motion(scene, [ob for ob in objects if ob.name in seen][:60],
                                  _qc32_shots(scene))
    found += _qc34_volume(scene, [ob for ob in objects if ob.type == 'MESH' and any(
        m.type == 'ARMATURE' for m in ob.modifiers)][:20], sorted({
            scene.frame_start, (scene.frame_start + scene.frame_end) // 2, scene.frame_end}))
    tiny = seen - sized
    if tiny:
        found.append(["W", "zero-size", "zero size in every checked frame, invisible: " +
                      _names(tiny)])

    # Only what moves: a camera that pans away from a tree is no hint.
    out = {name: [frame for frame, shown in frames_shown.items() if not shown]
           for (_camera, name), frames_shown in views.items()
           if len(places[name]) > 1 and len(set(frames_shown.values())) > 1}
    if out:
        found.append(["W", "leaves-view", "in and out of the picture: " + _names(
            "{:s} (out at {:s})".format(name, _ranges(frames)) for name, frames in out.items())])
    # More than a quarter of its box outside in every checked frame that shows it: not a ball
    # at the top of its jump. A subject: 15 % of the picture wide or high (not a pebble at the
    # edge) and at most half (not a hill or a close-up, which can not be shown whole).
    cut = [name for name, rows in edges.items() if name not in out and all(
        share > 0.25 and 0.15 <= max(width, height) and width <= 0.5 and height <= 0.5
        for share, width, height in rows)]
    if cut:
        found.append(["W", "cut-off", "cut by the edge of the picture: " + _names(cut)])
    # The subjects together under a tenth of the picture wide and high in every checked frame:
    # a speck in the middle of nothing.
    if spans and all(max(s[1] - s[0], s[3] - s[2]) < 0.1 for s in spans):
        found.append(["W", "tiny-subject", "the subjects fill at most {:.0f} % of the picture's "
                      "width or height: frame(), or move the camera closer".format(
                          100 * max(max(s[1] - s[0], s[3] - s[2]) for s in spans))])
    floating = [hint for hint in floating if len(places[hint[0]]) == 1]
    if floating:
        found.append(["W", "floating", "floats above the surface under it: " + _names(
            "{:s} ({:.2g} over {:s})".format(*hint) for hint in floating)])
    sunk = [hint for hint in sunk if len(places[hint[0]]) == 1]
    if sunk:
        found.append(["W", "sunk", "sunk into the ground, the middle still above it: " + _names(
            "{:s} ({:.2g} deep in {:s})".format(*hint) for hint in sunk)])
    found += _qc31_no_shadow(scene, [hint for hint in standing if len(places[hint[0]]) == 1])
    twins = _twins(scene)
    if twins:
        found.append(["W", "duplicate", "a copy on top of the original, a step ran twice? " +
                      _names(twins)])

    bare = [ob.name for ob in objects if ob.name in seen and
            (not ob.material_slots or any(slot.material is None for slot in ob.material_slots))]
    if bare:
        found.append(["E", "no-material", "in the picture without a material (plain gray): " +
                      _names(bare)])

    flat = [ob.name for ob in objects if ob.name in seen and ob.type == 'MESH' and
            not ob.data.uv_layers and any(_qc7_reads_uv(slot.material)
                                          for slot in ob.material_slots if slot.material)]
    if flat:
        found.append(["W", "no-uv", "an image texture reads a UV map the mesh does not have "
                      "(one flat color): " + _names(flat) + "; uv(ob) or projection='BOX'"])
    stretched = {}
    for ob in objects:
        if ob.name in seen and ob.type == 'MESH' and ob.data.uv_layers:
            aspects = [aspect for slot in ob.material_slots if slot.material
                       for aspect in _qc30_uv_images(slot.material)]
            share = _qc30_uv_stretch(ob, aspects[0]) if aspects else 0.0
            if share > _UV_STRETCH[1]:
                stretched[ob.name] = share
    if stretched:
        found.append(["W", "uv-stretch", "the image is stretched over 2:1 (or squeezed to a "
                      "point) on a share of the surface: " + _names(
                          "{:s} {:.0f}%".format(name, 100 * share)
                          for name, share in sorted(stretched.items())) +
                      "; uv(ob, 'smart') on the mesh as scaled, or projection='BOX'"])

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
        odd = ["{:s} {:s}".format(mat.name, ", ".join(values)) for mat in sorted(
            materials, key=lambda m: m.name) for values in [_qc30_albedo(mat)] if values]
        if odd:
            found.append(["W", "albedo", "base colors no real surface has (the share of light "
                          "it gives back): " + _names(odd) + "; lit colors between #1e1e1e "
                          "and #f0f0f0 (charcoal to snow), metals over #969696"])
        glowing = {mat.name: value for mat in materials for value in [_qc30_glow(mat)]
                   if value > _GLOW}
        if glowing and not _qc30_bloom(scene):
            found.append(["W", "no-bloom", "glows brighter than white but nothing glows around "
                          "it: " + _names("{:s} ({:g})".format(name, round(value, 1))
                                          for name, value in sorted(glowing.items())) +
                          "; post(bloom=1)"])

    lost = [image for image in bpy.data.images
            if image.source in {'FILE', 'SEQUENCE', 'MOVIE'} and image.users and
            not image.packed_file and
            not os.path.exists(bpy.path.abspath(image.filepath, library=image.library))]
    # Not one that only a material uses that no object has any more: it does not render.
    users = bpy.data.user_map(subset=lost) if lost else {}
    lost = [image.name for image in lost if any(user.users for user in users[image])]
    if lost:
        found.append(["E", "missing-image", "image files are missing (renders pink): " +
                      _names(lost)])
    lost = _missing_files()
    if lost:
        found.append(["E", "missing-file", "files are missing: " + _names(lost)])

    if scene.frame_end > scene.frame_start and not _scene_animated(scene):
        found.append(["W", "no-animation", "{:d} frames but nothing is animated".format(
            scene.frame_end - scene.frame_start + 1)])

    first, last, outside, endless = _qc9_keys(scene)
    if outside:
        found.append(["W", "keys-outside", "keys only outside frames {:d}-{:d}, the motion is "
                      "never seen: {:s}".format(scene.frame_start, scene.frame_end, ", ".join(
                          "{:s} ({:g}-{:g})".format(name, *span) for name, span in
                          sorted(outside.items())[:4]))])
    moving = any(ob.particle_systems or ob.rigid_body or
                 any(mod.type in _SIMULATIONS for mod in ob.modifiers) for ob in scene.objects)
    span = scene.frame_end - scene.frame_start
    # Half the film or more without any key: the motion stopped and the rest is a still.
    if (last is not None and not endless and not moving and span >= 8 and not outside and
            last < scene.frame_start + span / 2):
        found.append(["W", "motion-ends", "everything stops at frame {:g} of {:d}-{:d}, the "
                      "rest is a still: key later, loop() it or shorten clear(N)".format(
                          last, scene.frame_start, scene.frame_end)])

    loose = {ob.name: share for ob in objects if ob.name in seen
             for share in [_qc10_unweighted(ob)] if share > 0.02}
    if loose:
        found.append(["W", "unweighted", "vertices that no bone moves stay behind: " +
                      ", ".join("{:s} {:.0f}%".format(name, 100 * share)
                                for name, share in sorted(loose.items())[:4]) +
                      "; rig(ob, bones) with weights AUTO"])

    sims = _phys_caches(scene)  # noqa: F821, from kit.py
    unbaked = sorted({owner for owner, cache in sims if not cache.is_baked})
    if unbaked:
        found.append(["W", "sim-unbaked", "simulations not baked, a frame jumped to shows the "
                      "start (look --frame, render --every): bake(): " + _names(unbaked)])
    short = sorted({(owner, cache.frame_end) for owner, cache in sims
                    if cache.frame_end < scene.frame_end})
    if short:
        found.append(["W", "sim-range", "the simulation stops before the film ends at {:d}: "
                      "{:s}; bake() sets the range".format(scene.frame_end, ", ".join(
                          "{:s} at {:d}".format(owner, end) for owner, end in short[:4]))])
    found += _qc36_sims(scene)

    cycles = getattr(scene, "cycles", None)
    if (scene.render.engine == 'CYCLES' and cycles is not None and cycles.samples > 1000 and
            not cycles.time_limit):
        found.append(["W", "slow-render", "Cycles at {:d} samples without a time limit: minutes "
                      "a frame; render_setup(samples=128) or film(time_limit=S), "
                      "render --estimate".format(cycles.samples)])
    if scene.render.film_transparent:
        found.append(["W", "transparent", "the film is transparent: PNG frames keep it, an H.264 "
                      "video shows black behind; film(transparent=False) for a video"])

    if bpy.data.filepath:
        home = os.path.dirname(bpy.path.abspath("//"))
        outside = sorted(os.path.basename(data.filepath) for data in
                         list(bpy.data.images) + list(bpy.data.fonts) + list(bpy.data.sounds)
                         if data.users and getattr(data, "filepath", "") and
                         not data.filepath.startswith("<") and data.library is None and
                         not getattr(data, "packed_file", None) and
                         getattr(data, "source", 'FILE') in {'FILE', 'SEQUENCE', 'MOVIE'} and
                         not os.path.abspath(bpy.path.abspath(data.filepath)).startswith(
                             home + os.sep))
        if outside:
            found.append(["W", "external-file", "files outside the folder of the .blend, lost when "
                          "it moves: " + _names(outside) + "; deliver FILE packs them"])

    depsgraph = bpy.context.evaluated_depsgraph_get()
    blocked = _qc15_lights_inside(scene, depsgraph)
    if blocked:
        found.append(["W", "light-inside", "lights inside closed objects, their light can not "
                      "get out: " + ", ".join(blocked[:4])])
    evaluated = {ob.name: ob.evaluated_get(depsgraph) for ob in objects}
    scenery = _scenery(evaluated)
    odd = _qc15_sizes([evaluated[name] for name in evaluated], scenery)
    if odd:
        found.append(["W", "size-outlier", "sizes far from the rest or from any scene (units?): " +
                      ", ".join(odd[:4])])
    shown = [name for name in sorted(seen) if name in evaluated]
    pairs = _qc21_zfight(evaluated, shown, tuple(scene.camera.matrix_world.translation)
                         ) if scene.camera is not None else []
    if pairs:
        found.append(["W", "z-fight", "faces of two objects in one plane, they flicker: " +
                      _names("{:s} and {:s}".format(*pair) for pair in pairs) +
                      "; move one by 1 mm"])
    # Built of parts that overlap (a tree of spheres) is no hint: only what passes through
    # something else as it moves, in some frames and not in others. Fast motion passes
    # through a wall between the three frames above: more frames for what moves.
    moving = {name for name, where in places.items() if len(where) > 1}
    moved = _qc21_moving_meets(scene, objects, moving, meets) if moving and meets else {}
    # Pieces of one shattered object touch along their cuts until they fall apart.
    moved = {pair: frame for pair, frame in moved.items() if not _qc36_kin(pair)}
    if moved:
        # Rigid bodies that sink into each other at an impact: the simulation steps too coarse.
        solid = any(getattr(bpy.data.objects.get(name), "rigid_body", None) is not None
                    for pair in moved for name in pair)
        found.append(["W", "intersect", "pass through each other as they move: " + _names(
            "{:s} and {:s} (frame {:d})".format(*pair, frame) for pair, frame in
            sorted(moved.items())) + "; track NAME shows where" + (
                "; rigid bodies: finer steps, bpy.context.scene.rigidbody_world."
                "substeps_per_frame = 20, then bake()" if solid else "")])
    broken = [(name, problems) for name in shown if evaluated[name].type == 'MESH'
              for problems in [_qc21_mesh_health(evaluated[name])] if problems]
    if broken:
        found.append(["W", "mesh-health", "; ".join(
            "{:s}: {:s}".format(name, ", ".join(problems)) for name, problems in broken[:3]) +
            "; op('mesh.normals_make_consistent', ob), op('mesh.delete_loose', ob) or "
            "op('mesh.dissolve_degenerate', ob)"])
    if scene.camera is not None:
        cut = _qc15_clipped(scene, depsgraph, [ob for ob in objects if ob.name in seen], scenery)
        if cut:
            found.append(["W", "clip", "cut by the camera's clip range ({:s} to {:s} m): {:s}; "
                          "set cam.data.clip_start/clip_end".format(
                              _num_qc(scene.camera.data.clip_start),
                              _num_qc(scene.camera.data.clip_end), _names(cut))])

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


def _scene_frames(directory, expect):
    """({frame number: file name} of the frames of the scene range, numbers of the frames
    outside it). With `expect`, the count the agent gives, or when no frame lies in the range,
    all frames count: they were rendered on purpose."""
    scene = bpy.context.scene
    files = _frame_files(directory)
    inside = {n: name for n, name in files.items() if scene.frame_start <= n <= scene.frame_end}
    if expect is not None or not inside:
        return files, []
    return inside, sorted(set(files) - set(inside))


def _small(pixels, width=160):
    step = max(1, pixels.shape[1] // width)
    return pixels[::step, ::step, :3]


def _qc31_stops(code, values):
    """For dark and blown-out frames: by how many stops exposure() would bring their middle
    brightness to that of a picture lit right, as one says it ("" for other codes)."""
    if code not in ("dark", "blown-out") or not values:
        return ""
    middle = max(1e-3, sorted(values)[len(values) // 2])
    stops = max(-10.0, min(10.0, 2.2 * math.log2(0.45 / middle)))
    if (code == "dark") != (stops > 0.5) or abs(stops) <= 0.5:
        return ""
    return " (mean {:.2f}: about {:+.1f} stops, exposure() or {:s} light)".format(
        middle, stops, "more" if stops > 0 else "less")


def qc_frames(directory, expect=None):
    import numpy as np
    scene = bpy.context.scene
    found = []
    files, extra = _scene_frames(directory, expect)
    if expect is None:
        expect = scene.frame_end - scene.frame_start + 1
    if not files:
        return [["E", "missing-frames", "no frames in " + directory]]
    if extra:
        found.append(["W", "extra-frames", "frames outside the range {:s}: {:s}, left from an "
                      "earlier render: delete them".format(
                          _ranges(list(range(scene.frame_start, scene.frame_end + 1))),
                          _ranges(extra))])
    numbers = sorted(files)
    gaps = sorted(set(range(numbers[0], numbers[-1] + 1)) - set(numbers))
    if gaps:
        found.append(["E", "missing-frames", "frames are missing in the row: " + _ranges(gaps)])
    elif len(numbers) != expect:
        found.append(["E", "missing-frames", "{:d} frames, the scene has {:d}".format(
            len(numbers), expect)])

    size_want = _output_size(scene)
    # Drafts (render --draft) have the size they were rendered at, half of the scene's.
    record = _render_record(directory)  # noqa: F821, from kit.py
    drafts = set(record.get("draft") or []) & set(numbers)
    size_draft = tuple(record.get("draft_size") or ())
    codes = {}
    sizes = set()
    wrong = set()
    previous = before = None
    steps = []
    # (frame, mean brightness, change from the frame before, change from the one before that)
    rows = []
    for number in numbers:
        pixels = aif_pixels(os.path.join(directory, files[number]))  # noqa: F821, from kit.py
        size = (pixels.shape[1], pixels.shape[0])
        if size != (size_draft if number in drafts else size_want):
            sizes.add(size)
            wrong.add(number)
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

    if wrong:
        found.append(["E", "wrong-size", "frames {:s} are {:s}, the scene is set to {:d}x{:d}"
                      .format(_ranges(sorted(wrong)),
                              ", ".join("{:d}x{:d}".format(*s) for s in sorted(sizes)),
                              *size_want)])
    if drafts:
        found.append(["W", "draft", "frames {:s} are drafts (render --draft: half the size, fewer "
                      "samples): render without --draft for the film".format(
                          _ranges(sorted(drafts)))])
    texts = {
        "black-frame": ("E", "black frames: "),
        "single-color": ("E", "frames with one plain color and nothing else: "),
        "missing-texture": ("W", "the pink of a missing texture or a failed shader in frames: "),
        "dark": ("W", "very dark frames: "),
        "blown-out": ("W", "large areas of pure white in frames: "),
        "low-contrast": ("W", "hardly any contrast in frames: "),
    }
    means = {number: mean for number, mean, _step, _back in rows}
    for code, (level, text) in texts.items():
        if code in codes:
            found.append([level, code, text + _ranges(codes[code]) + _qc31_stops(
                code, [means[number] for number in codes[code] if number in means])])
    if steps:
        if max(step for _number, step in steps) < 1e-4:
            found.append(["W", "no-motion", "all {:d} frames show the same picture".format(
                len(numbers))])
        else:
            median = float(np.median([step for _number, step in steps]))
            cuts = set(_cuts(scene))
            jumps = [number for number, step in steps
                     if step > max(0.08, 6.0 * median) and number not in cuts]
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
        # `sequences` before Blender 4.4.
        strips = editor.strips if hasattr(editor, "strips") else editor.sequences
        strips.new_movie("Video", video, 1, 1)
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


def qc_video(video, directory, expect=None):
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
    files, extra = _scene_frames(directory, expect)
    numbers = sorted(files)
    if frames != len(numbers):
        found.append(["E", "video-frames", "the video has {:d} frames, there are {:d} frame "
                      "files{:s}".format(frames, len(numbers), " in the range" if extra else "")])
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
            found += qc_video(video, directory, expect)
    # The scene's criteria last: "no E" and "no W" go by what was found before them.
    return found + _qc35_accept(bpy.context.scene, found)
