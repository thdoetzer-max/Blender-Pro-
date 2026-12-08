"""Tests for the helpers of wave 28: align, distribute, fit_inside, scatter on a surface (copies
and Geometry Nodes), bisect, pipe, tree, furniture, from_svg and from_heightmap.

    python3 tests/test_arrange.py /path/to/blender       # or a Python with the bpy module

Starts one headless AI-first Blender and drives it through client.py, the way an agent does.
Checked by numbers: boxes in the world, distances, volumes, where a ray hits.
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import blender_path, check, finish, start, stop  # noqa: E402
from test_helpers import close, error, get, new_scene  # noqa: E402
from test_kit import collect, test_output  # noqa: E402
from test_qc import cli  # noqa: E402

# The box of an object (and its children) in the world, as it renders: [[low], [high]].
BOX = '''
def box(name):
    bpy.context.view_layer.update()
    low, high = _aif["_bounds"](bpy.data.objects[name], bpy.context.evaluated_depsgraph_get())
    return [[round(c, 4) for c in low], [round(c, 4) for c in high]]
'''
# Volume and whether every edge joins two faces, of the mesh in the world.
SOLID = '''
import bmesh
def solid(name):
    ob = bpy.data.objects[name]
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.transform(ob.matrix_world)
    found = [round(bm.calc_volume(signed=True), 4), all(e.is_manifold for e in bm.edges),
             round(max(v.co.z for v in bm.verts), 4), round(min(v.co.z for v in bm.verts), 4)]
    bm.free()
    return found
'''
# What a ray hits first: the name of the object, or None.
RAY = '''
def ray(origin, direction):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    hit, where, _normal, _index, ob, _matrix = bpy.context.scene.ray_cast(
        depsgraph, origin, direction)
    return [getattr(ob, "original", ob).name, [round(c, 3) for c in where]] if hit else None
'''
# A hash of the vertices of an object's mesh: the same shape, the same number.
SHAPE = '''
def shape(name):
    data = bpy.data.objects[name].data
    return hash(tuple(round(c, 5) for v in data.vertices for c in v.co))
'''


def failed(code, needle):
    """The step fails with one line on stderr that holds `needle`: (passed, text)."""
    exit_code, text = error(code)
    last = text.strip().split("\n")[-1]
    return exit_code == 1 and needle in last, last


def test_align_distribute():
    new_scene()
    get('add("cube", "#888888", "Box A")\n'
        'add("sphere", "#888888", "Box B", loc=(3, 1, 2), scale=0.5)\n'
        'add("cylinder", "#888888", "Box C", loc=(7, -1, 0.5), scale=(0.5, 0.5, 1))')
    found = get(BOX + 'align("Box*", "Z", "min")\n'
                'result = [box(n)[0][2] for n in ("Box A", "Box B", "Box C")]')
    check("align: the low sides on one height, that of the first (a pattern names them)",
          isinstance(found, list) and close(found, [-1, -1, -1]), str(found))
    found = get(BOX + 'align(["Box A", "Box B", "Box C"], "XY", "center", target=2.0)\n'
                'result = [box(n) for n in ("Box A", "Box B", "Box C")]')
    centers = [[(b[0][i] + b[1][i]) / 2 for i in (0, 1)] for b in found] \
        if isinstance(found, list) else None
    check("align XY center on a number: every middle there, z kept",
          centers is not None and all(close(c, [2, 2]) for c in centers) and
          close([b[0][2] for b in found], [-1, -1, -1]), str(found))
    found = get(BOX + 'objects = distribute("Box*", "X")\n'
                'boxes = [box(n) for n in ("Box A", "Box B", "Box C")]\n'
                'result = [o.name for o in objects]')
    # All in one place now: their order is by name then. Spread them first.
    get('for i, n in enumerate(("Box C", "Box A", "Box B")):\n'
        '    bpy.data.objects[n].location.x = 4 * i + (0.5 if n == "Box A" else 0)')
    found = get(BOX + 'before = [box(n) for n in ("Box C", "Box B")]\n'
                'objects = distribute("Box*", "X")\n'
                'boxes = [box(o.name) for o in objects]\n'
                'gaps = [round(b[0][0] - a[1][0], 4) for a, b in zip(boxes, boxes[1:])]\n'
                'result = [[o.name for o in objects], gaps, before[0][0][0], boxes[0][0][0], '
                'before[1][1][0], boxes[-1][1][0]]')
    check("distribute: in the order along x, the gaps between the boxes equal, first and last "
          "stay", isinstance(found, list) and found[0] == ["Box C", "Box A", "Box B"] and
          abs(found[1][0] - found[1][1]) < 1e-3 and close(found[2:4], found[2:3] * 2) and
          close(found[4:6], found[4:5] * 2), str(found))
    found = get(BOX + 'objects = distribute(["Box A", "Box B", "Box C"], "X", gap=0.25)\n'
                'boxes = [box(o.name) for o in objects]\n'
                'result = [round(b[0][0] - a[1][0], 4) for a, b in zip(boxes, boxes[1:])]')
    check("distribute(gap=0.25): each box 0.25 m after the one before",
          isinstance(found, list) and close(found, [0.25, 0.25]), str(found))
    get('add("cube", "#888888", "Seat", loc=(0, 5, 0))\n'
        'add("cube", "#888888", "Leg", loc=(0, 5, -2), scale=0.2)\n'
        'parent(bpy.data.objects["Leg"], bpy.data.objects["Seat"])')
    found = get(BOX + 'align(["Seat", "Leg"], "Z", "min", target=0.0)\n'
                'result = [box("Seat"), box("Leg")]')
    check("align: a child among them moves with its parent, once (the box has its children)",
          isinstance(found, list) and close([found[0][0][2], found[1][0][2]], [0, 0]),
          str(found))
    passed, text = failed('align("Box*", "W")', "axis is X, Y, Z")
    check("an axis that is none: one line", passed, text)


def test_fit_inside():
    new_scene()
    get('add("cube", "#888888", "Crate", loc=(10, 0, 0), scale=(2, 1, 0.5))\n'
        'add("cube", "#888888", "Slot", scale=(0.5, 0.5, 0.5), loc=(0, 0, 3))')
    found = get(BOX + 'fit_inside("Crate", "Slot")\nresult = [box("Crate"), box("Slot")]')
    check("fit_inside an object: centered in its box, touching on the tightest side, the "
          "ratio kept (1 x 0.5 x 0.25)", isinstance(found, list) and
          close(found[0][0], [-0.5, -0.25, 2.875]) and close(found[0][1], [0.5, 0.25, 3.125]),
          str(found))
    found = get(BOX + 'fit_inside("Crate", (3, 3, 3), margin=0.5, keep_ratio=False)\n'
                'result = box("Crate")')
    check("a size around where it is, margin 0.5 m, each axis filled: 2 x 2 x 2",
          isinstance(found, list) and close(found[0], [-1, -1, 2]) and
          close(found[1], [1, 1, 4]), str(found))
    found = get(BOX + 'fit_inside("Crate", ((0, 0, 0), (4, 1, 1)))\nresult = box("Crate")')
    check("two corners: inside them", isinstance(found, list) and
          close(found[0], [1.5, 0, 0]) and close(found[1], [2.5, 1, 1]), str(found))
    get('bpy.data.objects["Crate"].rotation_euler.z = 0.5')
    passed, text = failed('fit_inside("Crate", "Slot", keep_ratio=False)', "apply(ob) first")
    check("keep_ratio=False on a turned object: one line (it would shear)", passed, text)
    passed, text = failed('fit_inside("Crate", (1, 1, 1), margin=1)', "no room")
    check("a margin that leaves no room: one line", passed, text)


def test_bisect():
    new_scene()
    get('add("cube", "#888888", "Block")\nadd("torus", "#888888", "Ring", loc=(4, 0, 0))\n'
        'add("sphere", "#888888", "Ball", loc=(0, 4, 0), rot=(30, 0, 0))')
    found = get(SOLID + 'bisect("Block", (0, 0, 0.3))\nresult = solid("Block")')
    check("bisect: a cube cut at z 0.3, the part below kept, the cut closed (volume 5.2)",
          found == [5.2, True, 0.3, -1.0], str(found))
    found = get(SOLID + 'before = solid("Ring")[0]\n'
                'parts = bisect("Ring", (4, 0, 0), (1, 0, 0), keep="both")\n'
                'result = [[p.name for p in parts], before, solid(parts[0].name), '
                'solid(parts[1].name)]')
    check("keep='both': the part above is a new object 'Ring above', both closed, half each",
          isinstance(found, list) and found[0] == ["Ring", "Ring above"] and found[2][1] and
          found[3][1] and close([found[2][0] + found[3][0]], [found[1]], 0.01) and
          close([found[2][0]], [found[3][0]], 0.01), str(found))
    found = get(SOLID + 'bisect("Ball", (0, 4, 0.2), (0, 0, 1), keep="above")\n'
                'result = solid("Ball")')
    check("on an object turned in the world: the plane is in the world (z 0.2 and up)",
          isinstance(found, list) and found[1] and close([found[3]], [0.2]), str(found))
    found = get(SOLID + 'add("plane", "#888888", "Sheet", loc=(8, 0, 0))\n'
                'bisect("Sheet", (8, 0, 0), (1, 0, 0))\n'
                'ob = bpy.data.objects["Sheet"]\n'
                'result = [len(ob.data.polygons), round(max((ob.matrix_world @ v.co).x '
                'for v in ob.data.vertices), 4)]')
    check("an open surface: cut, not filled", found == [1, 8.0], str(found))
    passed, text = failed('bisect("Block", keep="left")', "keep is")
    check("a keep that is none: one line", passed, text)


def test_scatter_on():
    new_scene()
    found = get('ground = terrain(size=20, height=2, seed=3, detail=48)\n'
                'stone = rock(size=0.5, seed=1, name="Stone")\n'
                'copies = scatter(stone, 40, on=ground, seed=2, spacing=1.0, align=True)\n'
                'import itertools\n'
                'bpy.context.view_layer.update()\n'
                'inverse = ground.matrix_world.inverted()\n'
                'bottom = min(c[2] for c in stone.bound_box)\n'
                'gaps, tilts = [], []\n'
                'for c in copies:\n'
                '    up = c.matrix_world.to_quaternion() @ Vector((0, 0, 1))\n'
                '    base = c.matrix_world.translation + up * bottom * c.scale.z\n'
                '    hit, where, _n, _i = ground.ray_cast(inverse @ (base + Vector((0, 0, 9))), '
                'Vector((0, 0, -1)))\n'
                '    gaps.append(abs(base.z - (ground.matrix_world @ where).z) if hit else 9)\n'
                '    tilts.append(math.degrees(up.angle(Vector((0, 0, 1)))))\n'
                'points = [c.matrix_world.translation for c in copies]\n'
                'least = min((a - b).length for a, b in itertools.combinations(points, 2))\n'
                'result = [len(copies), round(least, 3), round(max(gaps), 4), '
                'round(max(tilts), 1), [tuple(round(v, 5) for v in c.location) for c in copies]]')
    check("scatter(on=terrain): 40 copies, at least spacing apart, each base on the surface, "
          "turned with the slope (align)", isinstance(found, list) and found[0] == 40 and
          found[1] >= 1.0 and found[2] < 1e-3 and found[3] > 5, str(found)[:300])
    again = get('copies = scatter("Stone", 40, on="Terrain", seed=2, spacing=1.0, align=True)\n'
                'result = [[tuple(round(v, 5) for v in c.location) for c in copies], '
                'len([o for o in bpy.data.objects if o.name.startswith("Stone")])]')
    check("run again: the same places, no more copies", isinstance(found, list) and
          isinstance(again, list) and again[0] == found[4] and again[1] == 40, str(again)[:200])
    found = get('copies = scatter("Stone", 6, on="Terrain", seed=1, area=(0, 5, 0, 5))\n'
                'result = [len(copies), all(0 <= c.location.x <= 5 and 0 <= c.location.y <= 5 '
                'for c in copies[1:])]')
    check("area limits them on the surface; fewer copies remove the rest", found == [6, True],
          str(found))
    code, text = cli("run", "-c", 'scatter("Stone", 50, on="Terrain", spacing=5)')
    check("no room for all with that spacing: fewer, and a warning says how many",
          code == 0 and "scatter: room for" in text and "of 50" in text, text[-300:])
    found = get('mod = scatter("Stone", 2000, on="Terrain", seed=4)\n'
                'bpy.context.view_layer.update()\n'
                'depsgraph = bpy.context.evaluated_depsgraph_get()\n'
                'ground = bpy.data.objects["Terrain"]\n'
                'count = sum(1 for i in depsgraph.object_instances if i.is_instance and '
                'i.parent and i.parent.original == ground)\n'
                'stone = bpy.data.objects["Stone"]\n'
                'result = [mod.name, mod.type, count, stone.hide_render, '
                'len([o for o in bpy.data.objects if o.name.startswith("Stone")])]')
    check("past 300 on a surface: Geometry Nodes instances, about 2000, ob hidden, no copies",
          isinstance(found, list) and found[:2] == ["Scatter Stone", "NODES"] and
          1800 <= found[2] <= 2200 and found[3] is True and found[4] == 1, str(found))
    found = get('scatter("Stone", 2000, on="Terrain", seed=4, spacing=0.4)\n'
                'from mathutils.kdtree import KDTree\n'
                'bpy.context.view_layer.update()\n'
                'depsgraph = bpy.context.evaluated_depsgraph_get()\n'
                'points = [i.matrix_world.translation.copy() for i in depsgraph.object_instances'
                ' if i.is_instance and i.parent and i.parent.original.name == "Terrain"]\n'
                'kd = KDTree(len(points))\n'
                'for k, p in enumerate(points): kd.insert(p, k)\n'
                'kd.balance()\n'
                'least = min(kd.find_n(p, 2)[1][2] for p in points)\n'
                'result = [len(points), round(least, 3), '
                'len(bpy.data.objects["Terrain"].modifiers)]')
    check("with spacing: no two closer, count or fewer, still one modifier",
          isinstance(found, list) and 0 < found[0] <= 2000 and found[1] >= 0.399 and
          found[2] == 1, str(found))
    found = get('copies = scatter("Stone", 5, on="Terrain")\n'
                'result = [len(copies), [m.name for m in bpy.data.objects["Terrain"].modifiers], '
                'bpy.data.objects["Stone"].hide_render, "Scatter Stone" in bpy.data.node_groups]')
    check("back to a few: copies again, the modifier and its nodes gone, ob shown",
          found == [5, [], False, False], str(found))
    found = get('add("cube", "#888888", "Crate")\ncopies = scatter("Crate", 4, seed=1)\n'
                'result = [len(copies), all(-5 <= c.location.x <= 5 and c.location.z == 0 '
                'for c in copies)]')
    check("without on as before: in -5 to 5 at the height of ob", found == [4, True],
          str(found))


def test_pipe():
    new_scene()
    found = get(SOLID + 'pipe("Pipe", [(0, 0, 0), (4, 0, 0), (4, 3, 0), (4, 3, 2)], 0.2)\n'
                'result = solid("Pipe")')
    # 9 m of runs; each of the two elbows (bend 0.6) cuts 1.2 m and adds a quarter circle.
    length = 9 - 2 * 1.2 + 2 * 0.6 * 3.14159265 / 2
    # A circle of 16 sides has 0.9745 of the area of a round one.
    volume = 3.14159265 * 0.04 * length * 0.97450
    check("pipe: closed, its volume that of the runs and two round elbows of bend 3 * radius",
          isinstance(found, list) and found[1] and abs(found[0] - volume) < 0.01 * volume,
          "{} against {:.4f}".format(found, volume))
    found = get(SOLID + RAY + 'pipe("Hollow", [(0, 2, 0), (3, 2, 0), (3, 5, 0)], 0.2, '
                'wall=0.03)\n'
                'ob = bpy.data.objects["Hollow"]\n'
                'inner = min(((ob.matrix_world @ v.co) - Vector((0, 2, 0))).yz.length '
                'for v in ob.data.vertices if (ob.matrix_world @ v.co).x < 2.3)\n'
                'result = [solid("Hollow")[1], round(inner, 3), ray((-1, 2, 0), (1, 0, 0))]')
    check("wall=0.03: closed, 0.17 inside, a ray along the axis goes in at the open end",
          isinstance(found, list) and found[0] and 0.165 <= found[1] <= 0.171 and
          found[2] is not None and found[2][1][0] > 2.3, str(found))
    found = get(RAY + 'pipe("Flanged", [(0, -2, 0), (3, -2, 0), (3, -5, 0)], 0.2, '
                'flanges=True)\n'
                'result = [ray((-1, -2, 0.3), (1, 0, 0)), ray((1, -2, 0.3), (0, 0, -1))]')
    check("flanges: a ring at the end, wider than the pipe; none along the run",
          isinstance(found, list) and found[0] is not None and close([found[0][1][0]], [0]) and
          found[1] is not None and close([found[1][1][2]], [0.2], 0.01), str(found))
    found = get('pipe("Pipe", [(0, 0, 0), (2, 0, 0)], 0.1)\n'
                'result = sorted(o.name for o in bpy.data.objects if o.name.startswith("Pipe"))')
    check("run again: replaced", found == ["Pipe"], str(found))
    passed, text = failed('pipe("Tight", [(0, 0, 0), (0.5, 0, 0), (0.5, 0.5, 0)], 0.2)',
                          "bend=0.5 fits")
    check("elbows that do not fit between the points: one line with the bend that does",
          passed, text)


def test_plant():
    new_scene()
    found = get(SHAPE + 'leafy = plant(5, seed=1, loc=(1, 2, 0.5), name="Oak")\n'
                'pine = plant(6, kind="pine", seed=3, loc=(4, 0, 0), name="Pine")\n'
                'bpy.context.view_layer.update()\n'
                'result = [[round(o.dimensions.z, 4), round(min((o.matrix_world @ v.co).z '
                'for v in o.data.vertices), 4), [s.material.name for s in o.material_slots], '
                'len({p.material_index for p in o.data.polygons})] for o in (leafy, pine)] + '
                '[shape("Oak")]')
    check("plant: a leafy tree and a pine, exactly as tall as asked, standing on loc, bark and "
          "leaves", isinstance(found, list) and found[0][:2] == [5.0, 0.5] and
          found[1][:2] == [6.0, 0.0] and found[0][2] == ["Tree bark", "Tree leaves"] and
          found[1][2] == ["Tree bark", "Pine needles"] and found[0][3] == found[1][3] == 2,
          str(found))
    again = get(SHAPE + 'plant(5, seed=1, loc=(1, 2, 0.5), name="Oak")\n'
                'first = shape("Oak")\n'
                'plant(5, seed=2, loc=(1, 2, 0.5), name="Oak")\n'
                'result = [first, shape("Oak"), sorted(o.name for o in bpy.data.objects)]')
    check("the same seed the same tree, another seed another; run again: replaced",
          isinstance(found, list) and isinstance(again, list) and again[0] == found[2] and
          again[1] != found[2] and again[2] == ["Oak", "Pine"], str(again))
    passed, text = failed('plant(kind="palm")', "kind is")
    check("a kind that is none: one line", passed, text)


def test_furniture():
    new_scene()
    found = get(BOX + SOLID + 'out = {}\nx = 0\n'
                'for kind, size in furniture().items():\n'
                '    ob = furniture(kind, loc=(x, 0, 0.1))\n'
                '    x += 3\n'
                '    low, high = box(ob.name)\n'
                '    out[kind] = [size, [round(h - l, 3) for l, h in zip(low, high)], low[2], '
                'solid(ob.name)[1]]\n'
                'result = out')
    sizes_ok = isinstance(found, dict) and len(found) == 9 and all(
        all(abs(got - want) <= 0.02 * want for got, want in zip(made, size))
        for size, made, _low, _closed in found.values())
    check("furniture: each of the 9 kinds as big as its usual size (2 %)", sizes_ok,
          str(found)[:400])
    check("each stands on loc, its parts closed", isinstance(found, dict) and all(
        close([low], [0.1]) and closed for _s, _m, low, closed in found.values()),
          str(found)[:300])
    found = get(BOX + 'furniture("table", width=2.4, rot_z=90, name="Long")\n'
                'low, high = box("Long")\n'
                'result = [round(high[0] - low[0], 3), round(high[1] - low[1], 3), '
                'sorted(o.name for o in bpy.data.objects if o.name.startswith("Long")), '
                '[s.material.name for s in bpy.data.objects["Long"].material_slots]]')
    check("width=2.4, turned 90 degrees: 0.9 along x, 2.4 along y; wood and fabric",
          isinstance(found, list) and close(found[:2], [0.9, 2.4], 0.01) and
          found[2] == ["Long"] and found[3] == ["Wood", "Fabric"], str(found))
    passed, text = failed('furniture("chiar")', "(chair?)")
    check("a kind that is none: one line with the one meant and all kinds", passed, text)


SVG = ('<svg xmlns="http://www.w3.org/2000/svg" width="200" height="100" viewBox="0 0 200 100">'
       '<path d="M10 10 H90 V90 H10 Z M30 30 V70 H70 V30 Z" fill="#e8463a" '
       'fill-rule="evenodd"/><circle cx="150" cy="50" r="40" fill="#2a6fdb"/></svg>')


def test_svg(work):
    new_scene()
    path = os.path.join(work, "logo.svg")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(SVG)
    # The shapes span 10 to 190 of 200: 180 units are 2 m.
    unit = 2 / 180
    found = get(RAY + 'before = len(bpy.data.collections)\n'
                'ob = from_svg({!r}, depth=0.1, size=2)\n'
                'bpy.context.view_layer.update()\n'
                'result = [ob.name, [round(v, 3) for v in ob.dimensions], '
                '[s.material.name for s in ob.material_slots], '
                'ray(({hole}, -3, 0), (0, 1, 0)), ray(({side}, -3, 0), (0, 1, 0)), '
                'ray(({circle}, -3, 0), (0, 1, 0)), len(bpy.data.collections) - before]'.format(
                    path, hole=(50 - 100) * unit, side=(20 - 100) * unit,
                    circle=(150 - 100) * unit))
    check("from_svg: 2 m across, 0.1 deep, standing (read from -y), its two colors",
          isinstance(found, list) and found[0] == "logo" and
          close(found[1], [2.0, 0.889, 0.1], 0.002) and
          found[2] == ["SVG #e8463a", "SVG #2a6fdb"], str(found))
    check("the hole of the square is a hole, the square and the circle are there; no "
          "collection left from the import", isinstance(found, list) and found[3] is None and
          found[4] is not None and found[5] is not None and found[6] == 0, str(found))
    found = get('from_svg({!r}, depth=0.1, size=2)\n'
                'result = [sorted(o.name for o in bpy.data.objects), '
                'sorted(m.name for m in bpy.data.materials if m.name.startswith("SVG"))]'.format(
                    path))
    check("run again: replaced, its materials the same ones", found == [
        ["logo"], ["SVG #2a6fdb", "SVG #e8463a"]], str(found))
    found = get('ob = from_svg({!r}, mat="#888888", mesh=True, name="Badge")\n'
                'result = [ob.type, len(ob.data.polygons) > 50, '
                '[s.material.name for s in ob.material_slots]]'.format(path))
    check("mat for all, mesh=True: a mesh object", found == ["MESH", True, ["#888888"]],
          str(found))
    passed, text = failed('from_svg("nothing.svg")', "no file")
    check("a file that is not there: one line", passed, text)


def test_heightmap(work):
    new_scene()
    path = os.path.join(work, "height.png")
    found = get('import numpy as np\n'
                'image = bpy.data.images.new("height", 64, 32, alpha=False)\n'
                'pixels = np.zeros((32, 64, 4), dtype=np.float32)\n'
                'pixels[:, :, :3] = np.linspace(0, 0.5, 64)[None, :, None]\n'
                'pixels[16, 48, :3] = 1.0\n'
                'pixels[:, :, 3] = 1\n'
                'image.pixels.foreach_set(pixels.ravel())\n'
                'image.filepath_raw = {!r}\n'
                'image.file_format = "PNG"\n'
                'image.save()\n'
                'bpy.data.images.remove(image)\n'
                'images = len(bpy.data.images)\n'
                'ob = from_heightmap({!r}, size=10, height=2, detail=63)\n'
                'verts = [ob.matrix_world @ v.co for v in ob.data.vertices]\n'
                'peak = max(verts, key=lambda v: v.z)\n'
                'result = [[round(min(v[i] for v in verts), 3) for i in range(3)], '
                '[round(max(v[i] for v in verts), 3) for i in range(3)], '
                'round(max(v.z for v in verts if v.x < -4.99), 3), '
                'round(min(v.z for v in verts if v.x > 4.99), 3), '
                '[round(c, 2) for c in peak], len(bpy.data.images) - images, '
                'ob.data.uv_layers.active is not None]'.format(path, path))
    check("from_heightmap: 10 x 5 m for a picture of 64 x 32, black at 0, 50 % grey at half "
          "the height", isinstance(found, list) and close(found[0][:2], [-5, -2.5]) and
          close(found[1][:2], [5, 2.5]) and close(found[2:4], [0, 1.0], 0.01), str(found))
    check("the white dot is the peak, where it is in the picture; the picture is not kept; "
          "UVs", isinstance(found, list) and abs(found[4][0] - 2.62) < 0.2 and
          abs(found[4][1]) < 0.3 and found[4][2] > 1.2 and found[5] == 0 and found[6],
          str(found))
    passed, text = failed('from_heightmap("nothing.png")', "no image file")
    check("a file that is not there: one line", passed, text)


def test_help():
    for topic, names in (("arrange", ("scatter", "ring", "align", "distribute", "fit_inside")),
                         ("parts", ("room", "stairs", "pipe", "furniture")),
                         ("nature", ("plant", "terrain", "rock", "from_heightmap")),
                         ("modelling", ("bisect",)), ("assets", ("from_svg",))):
        code, text = cli("help", topic)
        check("help {:s}: an entry for each helper".format(topic), code == 0 and all(
            "\n  {:s}(".format(name) in text for name in names), text[:200])
    code, text = cli("help")
    check("the core lists the new topics", code == 0 and {"arrange", "nature"} <= set(
        text.rpartition("\nTopics: ")[2].split()), text.strip().split("\n")[-1])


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
            for test in (test_align_distribute, test_fit_inside, test_bisect, test_scatter_on,
                         test_pipe, test_plant, test_furniture, test_help):
                test()
            test_svg(work)
            test_heightmap(work)
        finally:
            os.chdir(HERE)
            stop(process)
            reader.join(10)
        test_output(lines)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
