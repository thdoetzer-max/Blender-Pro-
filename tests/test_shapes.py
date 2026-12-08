"""Tests for the shape helpers of kit.py (wave 6b): lathe, extrude, tube, curve, essentials,
array and mirror.

    python3 tests/test_shapes.py /path/to/blender       # or a Python with the bpy module

Starts one headless AI-first Blender and drives it through client.py, the way an agent does.
The shapes are checked by numbers, not by pictures: vertices and faces, the box they fill, no
open edge where the solid must be closed, and the signed volume, which is positive only when
the normals point out.
"""
import math
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import blender_path, check, finish, start, stop  # noqa: E402
from test_helpers import DATA, close, error, get, new_scene  # noqa: E402
from test_kit import collect, test_output  # noqa: E402
from test_qc import cli  # noqa: E402

# Facts of the mesh an object shows (modifiers applied), in the world: what the agent's eye
# would judge, as numbers.
MEASURE = '''
import bmesh
def measure(name):
    ob = bpy.data.objects[name]
    shown = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = shown.to_mesh()
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bm.transform(shown.matrix_world)
    points = [v.co.copy() for v in bm.verts]
    facts = dict(
        verts=len(bm.verts), faces=len(bm.faces),
        closed=all(len(e.link_faces) == 2 for e in bm.edges),
        open=sum(1 for e in bm.edges if len(e.link_faces) == 1),
        volume=bm.calc_volume(signed=True),
        low=[min(p[i] for p in points) for i in range(3)],
        high=[max(p[i] for p in points) for i in range(3)],
        sharp=sum(1 for e in mesh.edges if e.use_edge_sharp),
        smooth=sum(1 for p in mesh.polygons if p.use_smooth),
        uv=[layer.name for layer in mesh.uv_layers], type=ob.type,
        modifiers=[m.name for m in ob.modifiers])
    bm.free()
    shown.to_mesh_clear()
    return facts
'''

# The step of a lathe, run twice to see that it replaces what it made.
CYLINDER = 'lathe("Cyl", [(0, 0), (1, 0), (1, 2), (0, 2)], pbr("Clay", "#c8683c"))\n'


def measure(step, name):
    """measure(name) after the step, or "ERROR: ..."."""
    return get(MEASURE + step + "\nresult = measure({!r})".format(name))


def fact(found, key, default=None):
    return found.get(key, default) if isinstance(found, dict) else default


def solid(found, verts=None, faces=None):
    """A closed mesh with outward normals, of so many vertices and faces."""
    return (isinstance(found, dict) and found["closed"] and found["volume"] > 0 and
            (verts is None or found["verts"] == verts) and
            (faces is None or found["faces"] == faces))


def box(found, low, high, tolerance=1e-3):
    return close(fact(found, "low", ()), low, tolerance) and \
        close(fact(found, "high", ()), high, tolerance)


def oneline(text):
    """An error the agent reads, as one line of a check."""
    return text.strip().replace("\n", " | ")[-240:]


def short(found):
    if not isinstance(found, dict):
        return str(found)[:300]
    return ", ".join("{:s} {}".format(key, [round(v, 3) for v in value] if key in (
        "low", "high") else round(value, 4) if isinstance(value, float) else value)
                     for key, value in found.items())


def test_lathe():
    new_scene()
    cylinder = measure(CYLINDER, "Cyl")
    check("lathe: a profile from the axis out and back to it is closed: 66 verts, 96 faces, no "
          "open edge", solid(cylinder, 66, 96), short(cylinder))
    check("lathe: normals point out, the volume is that of a 32-gon of radius 1 and height 2",
          abs(fact(cylinder, "volume", 0) - 32 * math.sin(2 * math.pi / 32)) < 1e-3,
          short(cylinder))
    check("lathe: as big as the profile, x and y from -1 to 1, z from 0 to 2",
          box(cylinder, (-1, -1, 0), (1, 1, 2)), short(cylinder))
    check("lathe: smooth, the two rims where the profile turns 90 degrees stay sharp (64 edges)",
          fact(cylinder, "smooth") == 96 and fact(cylinder, "sharp") == 64, short(cylinder))
    uv = get('us = [d.uv[0] for d in bpy.data.objects["Cyl"].data.uv_layers["UVMap"].data]\n'
             'result = [min(us), max(us)]')
    check("lathe: a UV map, u once around from 0 to 1", close(uv, (0, 1)), str(uv))
    backwards = measure('lathe("Back", [(0, 2), (1, 2), (1, 0), (0, 0)])', "Back")
    check("lathe: the profile the other way round: normals still out, the same volume",
          solid(backwards, 66, 96) and
          abs(fact(backwards, "volume", 0) - fact(cylinder, "volume", 1)) < 1e-6,
          short(backwards))
    ring = measure('lathe("Ring", [(1, 0), (1.5, 0), (1.5, 0.5), (1, 0.5), (1, 0)])', "Ring")
    inner = get('result = min(v.co.xy.length for v in bpy.data.objects["Ring"].data.vertices)')
    check("lathe: a profile that ends where it starts is a ring: closed, normals out, a hole of "
          "radius 1", solid(ring, 128, 128) and box(ring, (-1.5, -1.5, 0), (1.5, 1.5, 0.5)) and
          isinstance(inner, float) and abs(inner - 1) < 1e-3, short(ring) + "; inner " + str(inner))
    half = measure('lathe("Half", [(0, 0), (1, 0), (1, 2), (0, 2)], angle=180)', "Half")
    check("lathe angle=180: half a turn, 33 points a ring, y from 0 to 1",
          fact(half, "verts") == 68 and box(half, (-1, 0, 0), (1, 1, 2)), short(half))
    vase = measure('lathe("Vase", [(0, 0), (1, 0), (1.3, 1), (0.8, 2)])', "Vase")
    outward = get('mesh = bpy.data.objects["Vase"].data\n'
                  'result = [p.index for p in mesh.polygons if Vector((p.center.x, p.center.y, '
                  '0)).dot(p.normal) < -1e-6 or p.center.z < 1e-6 and p.normal.z > 0]')
    check("lathe: an open vase is open only at its rim (32 edges), every face faces out",
          fact(vase, "open") == 32 and outward == [], short(vase) + "; inward " + str(outward))
    first = get(DATA)
    get(CYLINDER)
    check("lathe again with its name replaces the object: no Cyl.001, no mesh left over",
          isinstance(first, dict) and get(DATA) == first and "Cyl" in first["objects"],
          str(first)[:300])
    code, text = error('lathe("Bad", [(1, 0)])')
    check("lathe with one point: one error line that says what a profile is",
          code == 1 and text.splitlines()[-1] ==
          "ValueError: a profile needs 2 points or more: [(r, z), ...]", oneline(text))


def test_extrude():
    new_scene()
    square = measure('extrude("Box", [(0, 0), (2, 0), (2, 2), (0, 2)], 1, loc=(1, 0, 0))', "Box")
    check("extrude: a square outline is a closed box at loc, 8 verts, 6 faces, volume 4",
          solid(square, 8, 6) and abs(square["volume"] - 4) < 1e-6 and
          box(square, (1, 0, 0), (3, 2, 1)), short(square))
    clockwise = measure('extrude("Turned", [(0, 0), (0, 2), (2, 2), (2, 0)], 1)', "Turned")
    check("extrude: an outline drawn clockwise has outward normals too (volume 4)",
          solid(clockwise, 8, 6) and abs(clockwise["volume"] - 4) < 1e-6, short(clockwise))
    holed = measure('extrude("Holed", [[(0, 0), (4, 0), (4, 4), (0, 4)], '
                    '[(1, 1), (2, 1), (2, 2), (1, 2)]], 0.5)', "Holed")
    check("extrude: [outer, hole]: the hole goes through (volume 7.5 of 8), closed",
          solid(holed, 16) and abs(holed["volume"] - 7.5) < 1e-6, short(holed))
    star = [((1 if i % 2 == 0 else 0.4) * math.cos(math.pi * i / 5),
             (1 if i % 2 == 0 else 0.4) * math.sin(math.pi * i / 5)) for i in range(10)]
    # Its area by the shoelace formula.
    area = 0.5 * abs(sum(x0 * y1 - x1 * y0
                         for (x0, y0), (x1, y1) in zip(star, star[1:] + star[:1])))
    concave = measure('extrude("Star", {!r}, 0.3)'.format(star), "Star")
    check("extrude: a concave star is filled exactly, volume its area x depth",
          solid(concave, 20) and abs(concave["volume"] - 0.3 * area) < 1e-6, short(concave))
    standing = measure('extrude("Sign", [(0, 0), (2, 0), (2, 1), (0, 1)], 0.2, rot=(90, 0, 0))',
                       "Sign")
    check("extrude rot=(90, 0, 0): stands up, the outline's y is z, the depth goes to -y",
          box(standing, (0, -0.2, 0), (2, 0, 1)), short(standing))
    bevelled = measure('extrude("Soft", [(0, 0), (2, 0), (2, 2), (0, 2)], 1, bevel=0.1)', "Soft")
    check("extrude bevel=0.1: a Bevel modifier rounds the edges, still closed, a bit smaller",
          solid(bevelled) and bevelled["modifiers"] == ["Bevel"] and bevelled["verts"] > 8 and
          3.8 < bevelled["volume"] < 4 and box(bevelled, (0, 0, 0), (2, 2, 1)), short(bevelled))
    first = get(DATA)
    get('extrude("Box", [(0, 0), (2, 0), (2, 2), (0, 2)], 1, loc=(1, 0, 0))')
    check("extrude again with its name: no Box.001, no mesh left over",
          isinstance(first, dict) and get(DATA) == first and "Box" in first["meshes"],
          str(first)[:300])
    code, text = error('extrude("Bad", [(0, 0), (1, 1)], 1)')
    check("extrude with two points: one error line", code == 1 and text.splitlines()[-1] ==
          "ValueError: an outline needs 3 points or more: [(x, y), ...]", oneline(text))


def test_tube():
    new_scene()
    rod = measure('tube("Rod", [(0, 0, 0), (0, 0, 2)], 0.5, pbr("Steel", "#888888", 0.3, 1))',
                  "Rod")
    check("tube: straight, closed by its caps: 24 verts, 14 faces, volume of a 12-gon x 2",
          solid(rod, 24, 14) and abs(rod["volume"] - 1.5) < 1e-6 and
          box(rod, (-0.5, -0.5, 0), (0.5, 0.5, 2)), short(rod))
    check("tube: smooth sides, the rims of the caps sharp, a UV map",
          fact(rod, "smooth") == 12 and fact(rod, "sharp") == 24 and
          fact(rod, "uv") == ["UVMap"], short(rod))
    pipe = measure('tube("Pipe", [(0, 0, 0), (2, 0, 0), (2, 2, 0)], 0.25, smooth=False)', "Pipe")
    check("tube smooth=False: a mitered corner keeps the width (to x 2.25) and the volume "
          "(area x length 4)", solid(pipe, 36) and abs(pipe["volume"] - 0.75) < 1e-4 and
          box(pipe, (0, -0.25, -0.25), (2.25, 2, 0.25)), short(pipe))
    points = [(-4, -1.5, 0.05), (-1, -2, 0.05), (1, -1, 0.6), (4, -2, 0.05)]
    cable = measure('tube("Cable", {!r}, 0.05)'.format(points), "Cable")
    gaps = get('verts = bpy.data.objects["Cable"].data.vertices\n'
               'result = [min((v.co - Vector(p)).length for v in verts) for p in {!r}]'.format(
                   points))
    check("tube smooth: round bends through the points, every point one radius from the "
          "surface, more rings than points, no corner (only the caps sharp)",
          solid(cable) and cable["verts"] > 12 * 8 and cable["sharp"] == 24 and
          isinstance(gaps, list) and all(abs(gap - 0.05) < 0.005 for gap in gaps),
          short(cable) + "; gaps " + str(gaps))
    loop = measure('tube("Loop", [(0, 0, 0), (2, 0, 0), (2, 2, 0), (0, 2, 0)], 0.25, '
                   'closed=True, smooth=False)', "Loop")
    check("tube closed=True: a loop without caps, closed, volume area x length 8",
          solid(loop, 48, 48) and abs(loop["volume"] - 1.5) < 1e-4, short(loop))
    hoop = [(2, 0, 0), (0, 2, 2), (-2, 0, 0), (0, -1, 0.5), (1, 0, 2)]
    wavy = measure('tube("Hoop", {!r}, 0.2, closed=True)\n'
                   'length = curve("Hoop path", {!r}, closed=True).data.splines[0].calc_length()'
                   .format(hoop, hoop), "Hoop")
    length = get("result = length")
    check("tube closed and smooth up and down: closed, volume area x length of the curve",
          solid(wavy) and isinstance(length, float) and
          abs(wavy["volume"] - 3 * 0.04 * length) < 0.02 * wavy["volume"],
          short(wavy) + "; length " + str(length))
    # The rings of the tube are its vertices 12 by 12. An edge from one ring to the next runs
    # along the tube, unless the tube twists there: the largest angle between them and the
    # line of the ring centers. Around a loop that goes up and down, the frame of the rings
    # comes back turned; put into one band, that band would twist.
    skew = get('verts = [v.co for v in bpy.data.objects["Hoop"].data.vertices]\n'
               'rings = [verts[i:i + 12] for i in range(0, len(verts), 12)]\n'
               'centers = [sum(ring, Vector()) / 12 for ring in rings]\n'
               'result = max(math.degrees((rings[(i + 1) % len(rings)][k] - rings[i][k]).angle('
               'centers[(i + 1) % len(rings)] - centers[i])) for i in range(len(rings)) '
               'for k in range(12))')
    check("tube around a loop does not twist where it closes: every edge along the tube within "
          "10 degrees of its middle line", isinstance(skew, float) and skew < 10, str(skew))
    hose = measure('path = curve("Path", [(0, 0, 0), (1, 0, 0), (1, 1, 1)])\n'
                   'path.location = (5, 0, 0)\ntube("Hose", path, 0.1)', "Hose")
    # The box of the curve as it runs, in the world: the tube is around it, a radius wider.
    line = get('result = [list(path.matrix_world @ Vector(path.bound_box[i])) for i in (0, 6)]')
    check("tube along a curve object: around the curve where it is (moved to x 5), closed",
          solid(hose) and isinstance(line, list) and line[0][0] > 4.9 and
          all(-0.001 < line[0][i] - hose["low"][i] < 0.101 and
              -0.001 < hose["high"][i] - line[1][i] < 0.101 for i in range(3)),
          short(hose) + "; curve " + str(line))
    first = get(DATA)
    get('tube("Pipe", [(0, 0, 0), (2, 0, 0), (2, 2, 0)], 0.25, smooth=False)')
    data = get(DATA)
    check("tube again with its name: no Pipe.001, no mesh or curve data left over",
          isinstance(first, dict) and data == first and "Pipe" in first["meshes"] and
          all(not name.startswith(".") for name in first["curves"]), str(data)[:300])
    code, text = error('tube("Bad", [(0, 0, 0), (0, 0, 0)], 0.1)')
    check("tube along no length: one error line", code == 1 and
          text.splitlines()[-1] == "ValueError: the path has no length", oneline(text))


def test_curve():
    new_scene()
    path = get('c = curve("Path", [(0, 0, 0), (1, 0, 0), (1, 1, 1)], flat("Red", "#ff0000"))\n'
               's = c.data.splines[0]\n'
               'result = [c.type, c.data.dimensions, c.data.use_path, s.type, s.use_cyclic_u, '
               '[list(p.co) for p in s.bezier_points], c.data.materials[0].name]')
    check("curve: a 3D Bezier path through the points, use_path on, with the material",
          path == ["CURVE", "3D", True, "BEZIER", False, [[0, 0, 0], [1, 0, 0], [1, 1, 1]],
                   "Red"], str(path))
    poly = get('c = curve("Fence", [(0, 0), (2, 0), (2, 2)], closed=True, smooth=False)\n'
               's = c.data.splines[0]\n'
               'result = [s.type, s.use_cyclic_u, [list(p.co) for p in s.points]]')
    check("curve smooth=False closed=True: straight lines in a loop, (x, y) points at z 0",
          poly == ["POLY", True, [[0, 0, 0, 1], [2, 0, 0, 1], [2, 2, 0, 1]]], str(poly))
    first = get(DATA)
    get('curve("Path", [(0, 0, 0), (1, 0, 0), (1, 1, 1)], flat("Red", "#ff0000"))')
    check("curve again with its name: no Path.001, no curve data left over",
          isinstance(first, dict) and get(DATA) == first and first["curves"] == [
              "Fence", "Path"], str(first)[:300])


def test_essentials_4():
    """Blender 4.x ships the hair groups and Smooth by Angle only."""
    before = get('result = [len(bpy.data.node_groups), len(bpy.data.libraries)]')
    code, text = cli("run", "--quiet", "-c", "essentials()")
    after = get('result = [len(bpy.data.node_groups), len(bpy.data.libraries)]')
    check("essentials() in Blender 4.x: the groups it ships in a few lines, adds nothing",
          code == 0 and all(name in text for name in ("Smooth by Angle", "Curl Hair Curves")) and
          len(text) < 2000 and before == after, "{:d} characters, {} -> {}: {:s}".format(
              len(text), before, after, text[:120]))
    found = get('box = add("cube", None, "Box")\n'
                'mod = essentials("Smooth by Angle", box, angle=0.5)\n'
                'names = {i.name: i.identifier for i in mod.node_group.interface.items_tree}\n'
                'again = essentials("smooth by angle", "Box", angle=0.25)\n'
                'result = [mod.type, mod.name, round(mod[names["Angle"]], 3), again == mod, '
                'len(box.modifiers)]')
    check("essentials('Smooth by Angle', object, angle=) in Blender 4.x: a modifier, the input "
          "set, once", found == ["NODES", "Smooth by Angle", 0.25, True, 1], str(found))
    code, text = error('essentials("Smooth by Angel", "Box")')
    check("and a misspelled group: the close names", code == 1 and text.splitlines()[-1].startswith(
        "ValueError: no node group Smooth by Angel in Blender's essentials, close: Smooth by "
        "Angle"), oneline(text))
    loaded = get('found, wrong = 0, []\n'
                 'for file, names in _aif["_SHAPE_ASSETS"].items():\n'
                 '    for name in names:\n'
                 '        group = _aif["_shape_load"](file, name)\n'
                 '        found += 1\n'
                 '        if not (group.name.startswith(name) and '
                 'group.bl_idname == _aif["_shape_kind"](file)):\n'
                 '            wrong.append(name)\n'
                 'result = [found, wrong]')
    check("every node group essentials() lists loads in Blender 4.x, of the kind of its file",
          isinstance(loaded, list) and loaded[0] >= 20 and loaded[1] == [], str(loaded)[:300])
    left = get('clear(1)\nresult = [g.name for g in bpy.data.node_groups]')
    check("what essentials loaded goes with clear(): no node group left", left == [], str(left))


def test_essentials():
    new_scene()
    if get("result = bpy.app.version >= (5, 0, 0)") is not True:
        return test_essentials_4()
    before = get('result = [len(bpy.data.node_groups), len(bpy.data.libraries)]')
    code, text = cli("run", "--quiet", "-c", "essentials()")
    after = get('result = [len(bpy.data.node_groups), len(bpy.data.libraries)]')
    check("essentials(): prints the node groups Blender ships in a few lines, adds nothing to "
          "the file", code == 0 and all(name in text for name in (
              "Curve to Tube", "Scatter on Surface", "Film Grain", "Vignette")) and
          len(text) < 2000 and before == after, "{:d} characters, {} -> {}: {:s}".format(
              len(text), before, after, text[:120]))
    found = get('path = curve("Path", [(0, 0, 0), (1, 0, 0), (1, 1, 1)])\n'
                'mod = essentials("Curve to Tube", path, scale=0.2, profile_resolution=6)\n'
                'names = {i.name: i.identifier for i in mod.node_group.interface.items_tree}\n'
                'inputs = mod.properties.inputs\n'
                'result = [mod.type, mod.name, getattr(inputs, names["Scale"]).value, '
                'getattr(inputs, names["Profile Resolution"]).value]')
    check("essentials('Curve to Tube', curve, scale=, profile_resolution=): a geometry nodes "
          "modifier, the inputs set by socket name", isinstance(found, list) and
          found[:2] == ["NODES", "Curve to Tube"] and close(found[2:], (0.2, 6)), str(found))
    tubed = get(MEASURE + "result = measure('Path')")
    check("the curve has faces now: a closed tube", solid(tubed), short(tubed))
    again = get('essentials("curve to tube", "Path", shade_smooth=False)\n'
                'result = [[m.name for m in path.modifiers], '
                'sorted(g.name for g in bpy.data.node_groups if not g.name.startswith("."))]')
    check("essentials again (any case, the object by name): the same modifier and group, no "
          "Curve to Tube.001", again == [["Curve to Tube"], ["Curve to Tube"]], str(again))
    code, text = error('essentials("Curve to Tub", path)')
    check("essentials with a misspelled group: one error line with the close names",
          code == 1 and text.splitlines()[-1].startswith(
              "ValueError: no node group Curve to Tub in Blender's essentials, close: "
              "Curve to Tube"), oneline(text))
    code, text = error('essentials("Curve to Tube", path, scael=1)')
    check("and with a misspelled input: the close names of the inputs", code == 1 and
          text.splitlines()[-1].startswith(
              "ValueError: Curve to Tube has no input scael, close: scale; inputs: scale "),
          oneline(text))
    code, text = error('essentials("Edge Length", path)')
    check("a node for node trees on an object: says it is no modifier", code == 1 and
          "Edge Length is a node for node trees, no modifier" in text, oneline(text))
    # Vignette: a compositor group of every version tested (Bloom only from Blender 5.3 on).
    code, text = error('essentials("Vignette", path)')
    check("a compositor group on an object: says where it goes", code == 1 and
          text.splitlines()[-1] == "ValueError: Vignette goes on a scene or a compositor node "
          "tree", oneline(text))
    vignette = get('group = essentials("Vignette")\n'
                   'tree = bpy.data.node_groups.new("Comp", "CompositorNodeTree")\n'
                   'node = essentials("Vignette", tree, factor=0.25)\n'
                   'essentials("Vignette", tree, factor=0.5)\n'
                   'result = [group.bl_idname, node.bl_idname, node.inputs["Factor"]'
                   '.default_value, len(tree.nodes)]')
    check("essentials('Vignette'): the compositor group; on a compositor tree a group node with "
          "the inputs, once", vignette == ["CompositorNodeTree", "CompositorNodeGroup", 0.5, 1],
          str(vignette))
    code, text = error('bpy.context.scene.render.use_compositing = False\npost()\n'
                       'essentials("Vignette", bpy.context.scene)')
    check("on a scene without compositor nodes: says so", code == 1 and
          "the scene has no compositor nodes yet" in text, oneline(text))
    found = get('post(vignette=0.4)\nnode = essentials("Vignette", bpy.context.scene, '
                'factor=0.3)\nresult = [node.bl_idname, node.id_data.bl_idname, '
                'round(node.inputs["Factor"].default_value, 2)]')
    check("on the scene: a node in the compositor post() made (Blender 5.3: in its effect)",
          found == ["CompositorNodeGroup", "CompositorNodeTree", 0.3], str(found))
    get("post()")
    loaded = get('found, wrong = 0, []\n'
                 'for file, names in _aif["_SHAPE_ASSETS"].items():\n'
                 '    for name in names:\n'
                 '        group = _aif["_shape_load"](file, name)\n'
                 '        found += 1\n'
                 '        if not (group.name.startswith(name) and '
                 'group.bl_idname == _aif["_shape_kind"](file)):\n'
                 '            wrong.append(name)\n'
                 'result = [found, wrong, len(bpy.data.libraries)]')
    check("every node group essentials() lists loads in this Blender, of the kind of its "
          "file, and leaves no library behind", isinstance(loaded, list) and loaded[0] >= 50 and
          loaded[1:] == [[], 0], str(loaded)[:300])
    left = get('bpy.data.node_groups.remove(tree)\nclear(1)\n'
               'result = [g.name for g in bpy.data.node_groups]')
    check("what essentials loaded goes with clear(): no node group left", left == [], str(left))


def test_array_and_mirror():
    new_scene()
    row = measure('cube = add("cube", None, "Cube")\narray(cube, 3)', "Cube")
    check("array(ob, 3): three in a row, each one size further (x from -1 to 5)",
          fact(row, "verts") == 24 and box(row, (-1, -1, -1), (5, 1, 1)), short(row))
    spaced = measure('array(cube, 3, (3, 0, 0), relative=False)', "Cube")
    check("array relative=False: the offset in meters (x to 7), the same one Array modifier",
          box(spaced, (-1, -1, -1), (7, 1, 1)) and fact(spaced, "modifiers") == ["Array"],
          short(spaced))
    welded = measure('array(cube, 3, merge=True)', "Cube")
    check("array merge=True: copies that touch are welded (16 verts, not 24)",
          fact(welded, "verts") == 16, short(welded))
    both = measure('side = add("cube", None, "Side")\n'
                   'side.data.transform(Matrix.Translation((2, 0, 0)))\nmirror(side)', "Side")
    check("mirror(ob): the mesh shows on both sides of the origin (x from -3 to 3)",
          fact(both, "verts") == 16 and box(both, (-3, -1, -1), (3, 1, 1)), short(both))
    four = measure('mirror(side, "XY")', "Side")
    check("mirror(ob, 'XY'): on two axes, four times", fact(four, "verts") == 32 and
          fact(four, "modifiers") == ["Mirror"], short(four))
    cut = measure('middle = add("cube", None, "Middle")\nmirror(middle, bisect=True)', "Middle")
    check("mirror bisect=True: cut at the plane first, no half shown twice (12 verts, not 16)",
          fact(cut, "verts") == 12 and solid(cut) and abs(cut["volume"] - 8) < 1e-6, short(cut))
    code, text = error('mirror(middle, "W")')
    check("mirror with a wrong axis: one error line", code == 1 and text.splitlines()[-1] ==
          "ValueError: axis is one or more of X Y Z, as 'X' or 'XY'", oneline(text))


def test_help():
    code, text = cli("help", "shapes")
    check("help shapes: the topic with an entry for each shape helper",
          code == 0 and all("\n  {:s}(".format(name) in text for name in (
              "lathe", "extrude", "tube", "curve", "essentials", "array", "mirror")), text[:200])
    code, text = cli("help")
    check("the core lists the topic", code == 0 and
          "shapes" in text.rpartition("\nTopics: ")[2].split(),
          text.strip().split("\n")[-1])


def main():
    blender = blender_path()
    with tempfile.TemporaryDirectory() as directory:
        os.chmod(directory, 0o700)
        os.environ.update(BLENDER_AI_FIRST_DIR=directory, BLENDER_AI_FIRST_PORT="0")
        process, _session = start(blender, directory)
        lines, reader = collect(process)
        work = os.path.join(directory, "work")
        os.makedirs(work)
        os.chdir(work)
        try:
            # Python hides deprecations outside of __main__. Shown, they land in the output.
            get("import warnings\nwarnings.simplefilter('always')\n"
                "warnings.warn('aif-probe', DeprecationWarning)")
            for test in (test_lathe, test_extrude, test_tube, test_curve, test_essentials,
                         test_array_and_mirror, test_help):
                test()
        finally:
            os.chdir(HERE)
            stop(process)
            reader.join(10)
        test_output(lines)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
