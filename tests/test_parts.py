"""Tests for the helpers of wave 27: detail (bevel, subdivide, solidify, decimate, remesh), text
with bevel, font and as a mesh, and the parts (room, stairs, terrain, rock).

    python3 tests/test_parts.py /path/to/blender       # or a Python with the bpy module

Starts one headless AI-first Blender and drives it through client.py, the way an agent does.
Checked by numbers: the box a shape fills, faces, closed or open edges, where a ray hits.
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
from test_shapes import MEASURE, measure  # noqa: E402

# Where a ray from a point along a direction hits first: [x, y, z, name] or None.
RAY = '''
def ray(origin, direction):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    hit, where, _normal, _index, ob, _matrix = bpy.context.scene.ray_cast(
        depsgraph, origin, direction)
    return [round(c, 3) for c in where] + [ob.name] if hit else None
'''
# The loose parts of the mesh an object shows, by its edges.
PARTS = '''
import bmesh
def parts(name):
    ob = bpy.data.objects[name]
    shown = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    bm = bmesh.new()
    bm.from_mesh(shown.to_mesh())
    seen, count = set(), 0
    for start in bm.verts:
        if start.index in seen:
            continue
        count += 1
        todo = [start]
        while todo:
            vert = todo.pop()
            if vert.index in seen:
                continue
            seen.add(vert.index)
            todo.extend(edge.other_vert(vert) for edge in vert.link_edges)
    bm.free()
    shown.to_mesh_clear()
    return count
'''
# Top face of an object: the extent in x and y of its largest face that looks up, in the world.
TOP = '''
def top(name):
    ob = bpy.data.objects[name]
    shown = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = shown.to_mesh()
    up = [p for p in mesh.polygons if p.normal.z > 0.99]
    face = max(up, key=lambda p: p.area)
    points = [shown.matrix_world @ mesh.vertices[i].co for i in face.vertices]
    extent = [round(max(p[i] for p in points) - min(p[i] for p in points), 4) for i in (0, 1)]
    shown.to_mesh_clear()
    return extent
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


def test_bevel():
    new_scene()
    get('add("cube", "#888888", "Box", scale=(2, 1, 0.5))')
    found = get(MEASURE + TOP + 'mod = bevel("Box", 0.05)\nfacts = measure("Box")\n'
                'ob = bpy.data.objects["Box"]\n'
                'result = [facts, top("Box"), list(ob.scale), mod.width, '
                '[m.type for m in ob.modifiers]]')
    facts, extent, scale, width, kinds = found if isinstance(found, list) else ({}, 0, 0, 0, 0)
    check("bevel: a cube scaled (2, 1, 0.5) keeps its box, closed, more faces",
          close(facts.get("low", []), [-2, -1, -0.5]) and close(facts.get("high", []), [2, 1, 0.5])
          and facts.get("closed") and facts.get("faces", 0) > 6, str(found)[:300])
    check("its uneven scale went into the mesh first: the bevel is as wide on every side "
          "(top 3.9 x 1.9 m)", close(scale, [1, 1, 1]) and close(extent, [3.9, 1.9]) and
          close([width], [0.05]), str(found)[:300])
    found = get('mod = bevel("Box")\nresult = [mod.width, len(bpy.data.objects["Box"].modifiers)]')
    check("bevel again: the same modifier, set again; width None: 5 % of the thinnest side",
          isinstance(found, list) and close(found, [0.05, 1]), str(found))
    get('add("cube", "#888888", "Cube")')
    found = get('result = bevel("Cube").width')
    check("on a cube of 2 m: 0.1 m", close([found], [0.1]), str(found))
    get('dup("Cube", name="Twin")\nbpy.data.objects["Cube"].scale = (2, 1, 1)')
    passed, text = failed('bevel("Cube")', "apply(ob) first")
    check("a mesh another object shares, scaled unevenly: one line, apply(ob) first", passed,
          text)
    passed, text = failed('text("Hi", "#ffffff", "Hi")\nbevel("Hi")', "object.convert")
    check("a text object: one line that says how it becomes a mesh", passed, text)
    passed, text = failed('bevel("Box", angle=0)', "angle")
    check("an angle of 0: one line", passed, text)


def test_solidify_subdivide():
    new_scene()
    get('add("plane", "#888888", "Sheet")')
    found = measure('solidify("Sheet", 0.1)', "Sheet")
    check("solidify: a plane becomes a closed slab 0.1 m thick, behind its normals",
          isinstance(found, dict) and found["closed"] and close(found["low"], [-1, -1, -0.1])
          and close(found["high"], [1, 1, 0]), str(found)[:300])
    found = measure('solidify("Sheet", 0.1, offset=0)', "Sheet")
    check("offset 0: half each way, still one modifier", isinstance(found, dict) and
          close(found["low"], [-1, -1, -0.05]) and found["modifiers"] == ["Solidify"],
          str(found)[:300])
    get('add("cube", "#888888", "Box")')
    found = get(MEASURE + 'mod = subdivide("Box")\nfacts = measure("Box")\n'
                'result = [facts["faces"], facts["smooth"], mod.render_levels, facts["closed"]]')
    check("subdivide: a cube at level 2 has 96 faces, all smooth, 2 in renders too",
          found == [96, 96, 2, True], str(found))
    found = get('mod = subdivide("Box", 1, simple=True, render=3)\n'
                'result = [mod.levels, mod.render_levels, mod.subdivision_type, '
                'len(bpy.data.objects["Box"].modifiers)]')
    check("again: the same modifier; simple, render levels of their own",
          found == [1, 3, "SIMPLE", 1], str(found))
    get('add("grid", "#888888", "Field", x_subdivisions=100, y_subdivisions=100)')
    passed, text = failed('subdivide("Field", 6)', "level 3 fits")
    check("a level that makes over 2 million faces: one line with the level that fits",
          passed, text)


def test_decimate_remesh():
    new_scene()
    get('add("sphere", "#888888", "Ball")')
    found = get('mod = decimate("Ball", faces=200)\nresult = [mod.face_count, mod.ratio]')
    check("decimate(faces=200): about 200 faces", isinstance(found, list) and
          abs(found[0] - 200) <= 30, str(found))
    found = get('mod = decimate("Ball", ratio=0.5)\n'
                'result = [mod.ratio, len(bpy.data.objects["Ball"].modifiers)]')
    check("decimate(ratio=0.5): the same modifier set again", found == [0.5, 1], str(found))
    passed, text = failed('decimate("Ball")', "one of them")
    check("decimate without ratio or faces: one line", passed, text)
    get('a = add("sphere", "#888888", "Blob")\nb = add("sphere", "#888888", "B2", loc=(1, 0, 0))\n'
        'join([a, b], "Blob")')
    found = get(MEASURE + PARTS + 'before = parts("Blob")\nremesh("Blob", 0.05)\n'
                'facts = measure("Blob")\nresult = [before, parts("Blob"), facts["closed"]]')
    check("remesh: two overlapping spheres become one closed shell", found == [2, 1, True],
          str(found))
    passed, text = failed('remesh("Blob", 0.0001)', "fits")
    check("a voxel that would make millions of faces: one line with a voxel that fits",
          passed, text)


def test_text():
    new_scene()
    found = get('t = text("Hi", "#ffffff", "Title", bevel=0.02)\n'
                'result = [t.type, t.data.bevel_depth]')
    check("text(bevel=0.02): rounded edges", isinstance(found, list) and found[0] == "FONT" and
          close(found[1:], [0.02]), str(found))
    found = get(MEASURE + 't = text("Hi", "#ffffff", "Title", mesh=True)\nfacts = measure("Title")\n'
                'result = [t.type, t.name, facts["faces"] > 0, t.data.materials[0].name, '
                'sorted(c.name for c in bpy.data.curves), len(bpy.data.objects)]')
    check("text(mesh=True): a mesh of the same name and material, no text data left",
          isinstance(found, list) and found[:3] == ["MESH", "Title", True] and found[4] == [] and
          found[5] == 1, str(found))
    found = get('t = text("Hi", "#ffffff", "Title", mesh=True)\nresult = bevel(t, 0.01).type')
    check("a modifier on it works", found == "BEVEL", str(found))
    found = get('import os\npath = os.path.join(bpy.utils.system_resource("DATAFILES", '
                'path="fonts"), "DejaVuSansMono.woff2")\n'
                't = text("Hi", "#ffffff", "Mono", font=path)\n'
                'result = [os.path.basename(t.data.font.filepath), t.data.font.name != "Bfont"]')
    check("text(font=FILE): the letters in that font", found == ["DejaVuSansMono.woff2", True],
          str(found))
    passed, text = failed('text("Hi", "#ffffff", font="no/such.ttf")', "no font file")
    check("a font file that is not there: one line", passed, text)


def test_room():
    new_scene()
    step = ('room(4, 3, 2.5, 0.2, doors=[("S", 0, 0.9, 2.0)], windows=[("E", 0.5, 1.0, 1.2)], '
            'mat="#ddd8cc")\n')
    found = get(MEASURE + RAY + step + 'facts = measure("Room")\nresult = [facts["closed"], '
                'facts["low"], facts["high"], ray((0, 0, 1.5), (1, 0, 0)), '
                'ray((5, 0.5, 1.5), (-1, 0, 0)), ray((5, -1.0, 1.5), (-1, 0, 0)), '
                'ray((0, -5, 1.0), (0, 1, 0)), ray((1.5, -5, 1.0), (0, 1, 0))]')
    ok = isinstance(found, list) and len(found) == 8
    check("room: the walls are one closed mesh round 4 x 3 m inside, 0.2 thick, 2.5 high",
          ok and found[0] and close(found[1], [-2.2, -1.7, 0]) and close(found[2], [2.2, 1.7, 2.5]),
          str(found)[:400])
    check("from the middle the wall is 2 m away", ok and found[3] and close(found[3][:3],
                                                                             [2, 0, 1.5]),
          str(found and found[3:4]))
    check("through the window the ray meets the far wall inside, beside it the outer wall",
          ok and found[4] and close(found[4][:1], [-2]) and found[5] and
          close(found[5][:1], [2.2]), str(found and found[4:6]))
    check("through the door the same, beside it the outer wall",
          ok and found[6] and close(found[6][1:2], [1.5]) and found[7] and
          close(found[7][1:2], [-1.7]), str(found and found[6:8]))
    found = get(step + 'floor = bpy.data.objects["Room Floor"]\n'
                'result = [floor.parent.name, round(floor.matrix_world.translation.z, 3), '
                'round(max((floor.matrix_world @ v.co).z for v in floor.data.vertices), 3), '
                'sorted(ob.name for ob in bpy.data.objects)]')
    check("run again: no copies; the floor is a child of the walls, its top at the room's foot",
          found == ["Room", -0.05, 0.0, ["Room", "Room Floor"]], str(found))
    found = get('room(4, 3, 2.5, ceiling="#ffffff", loc=(10, 0, 1))\n'
                'c = bpy.data.objects["Room Ceiling"]\n'
                'result = [round(min((c.matrix_world @ v.co).z for v in c.data.vertices), 3), '
                'round(bpy.data.objects["Room"].location.z, 3), c.data.materials[0].name]')
    check("ceiling: a material of its own, at the top of the walls; loc moves it all",
          isinstance(found, list) and close(found[:2], [3.5, 1.0]) and found[2] != "#ddd8cc",
          str(found))
    passed, text = failed('room(4, 3, doors=[("S", 1.8, 0.9, 2.0)])', "does not fit the wall")
    check("a door past the end of its wall: one line", passed, text)
    passed, text = failed('room(4, 3, 2.5, windows=[("N", 0, 1, 1.5, 1.2)])', "reaches the top")
    check("a window up into the top of the wall: one line", passed, text)
    passed, text = failed('room(doors=[("X", 0, 1, 2)])', "side is N, S, E or W")
    check("a side that is no wall: one line", passed, text)


def test_stairs():
    new_scene()
    found = get(MEASURE + RAY + 'stairs(10, 1.2, 0.2, 0.3, "#999999")\nfacts = measure("Stairs")\n'
                'result = [facts["closed"], facts["volume"], facts["low"], facts["high"], '
                'ray((0, 1.05, 10), (0, 0, -1))]')
    ok = isinstance(found, list) and len(found) == 5
    check("stairs: closed, outward, 1.2 wide, 3 m long, 2 m high", ok and found[0] and
          found[1] > 0 and close(found[2], [-0.6, 0, 0]) and close(found[3], [0.6, 3, 2]),
          str(found)[:300])
    check("a ray down onto the fourth step meets it at 0.8 m", ok and found[4] and
          close(found[4][2:3], [0.8]), str(found and found[4]))
    found = measure('stairs(10, 1.2, 0.2, 0.3, rot_z=90)', "Stairs")
    check("rot_z=90: up along -x", isinstance(found, dict) and close(found["low"], [-3, -0.6, 0])
          and close(found["high"], [0, 0.6, 2]), str(found)[:300])


def test_terrain_rock():
    new_scene()
    found = get(MEASURE + SHAPE + 'terrain(10, 3, seed=1, detail=16)\nfacts = measure("Terrain")\n'
                'a = shape("Terrain")\nterrain(10, 3, seed=1, detail=16)\nb = shape("Terrain")\n'
                'terrain(10, 3, seed=2, detail=16)\nc = shape("Terrain")\n'
                'result = [facts["verts"], facts["faces"], facts["low"], facts["high"], '
                'facts["uv"], a == b, a != c, len(bpy.data.objects)]')
    ok = isinstance(found, list) and len(found) == 8
    check("terrain: 17 x 17 points, 256 faces, 10 x 10 m, from 0 to 3 m high, UVs",
          ok and found[:2] == [289, 256] and close(found[2], [-5, -5, 0]) and
          close(found[3], [5, 5, 3]) and found[4] == ["UVMap"], str(found)[:300])
    check("the same seed the same land, another seed another; run again: replaced",
          ok and found[5:] == [True, True, 1], str(found and found[5:]))
    found = get(RAY + 'ground = ray((1, 1, 10), (0, 0, -1))\n'
                'b = add("cube", "#888888", "Box", scale=0.2, loc=(1, 1, 5))\n'
                'place_on(b, "Terrain")\nbpy.context.view_layer.update()\n'
                'result = [round(b.location.z - 0.2, 3), ground]')
    check("place_on puts a box on the hills: its foot on the ground under it, not sunk",
          isinstance(found, list) and found[1] and
          found[1][2] - 0.01 <= found[0] <= found[1][2] + 0.5, str(found))
    found = get(MEASURE + SHAPE + 'rock(2, seed=3, loc=(0, 0, 1))\nfacts = measure("Rock")\n'
                'a = shape("Rock")\nrock(2, seed=4, loc=(0, 0, 1))\nb = shape("Rock")\n'
                'result = [facts["closed"], facts["volume"] > 0, '
                'max(h - l for h, l in zip(facts["high"], facts["low"])), facts["low"][2], a != b]')
    check("rock: closed, outward, 2 m at its longest, resting on z=1; seeds differ",
          isinstance(found, list) and found[0] and found[1] and close(found[2:4], [2, 1]) and
          found[4], str(found))
    passed, text = failed('rock(detail=9)', "detail is 1 to 5")
    check("a detail out of range: one line", passed, text)


def test_help():
    for topic, names in (("detail", ("bevel", "subdivide", "solidify", "decimate", "remesh")),
                         ("parts", ("room", "stairs")), ("nature", ("terrain", "rock"))):
        code, text = cli("help", topic)
        check("help {:s}: an entry for each helper".format(topic), code == 0 and all(
            "\n  {:s}(".format(name) in text for name in names), text[:200])
    code, text = cli("help")
    check("the core lists the topics", code == 0 and {"detail", "parts", "nature"} <= set(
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
            for test in (test_bevel, test_solidify_subdivide, test_decimate_remesh, test_text,
                         test_room, test_stairs, test_terrain_rock, test_help):
                test()
        finally:
            os.chdir(HERE)
            stop(process)
            reader.join(10)
        test_output(lines)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
