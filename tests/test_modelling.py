"""Tests for the modelling helpers of kit.py: operators that never fail on their context (op,
ctx), apply, uv, join, separate, edit, mesh, boolean, dup, place_on and origin.

    python3 tests/test_modelling.py /path/to/blender       # or a Python with the bpy module

Starts one headless Blender and drives it through client.py, the way an agent does: steps of
`run`, results read as numbers. Most helpers are used from object mode and again from another
mode with another object active, and every time the mode, the active object and the selection
must be as before. A step that fails is no stop here: its checks fail with the error.
"""
import contextlib
import io
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import harness  # noqa: E402
from harness import blender_path, check, finish  # noqa: E402
import client  # noqa: E402

NEW_FILE = "bpy.ops.wm.read_homefile(use_factory_startup=True)"
RED = 'flat("Red", "#e8463a")'
# The state ctx() must leave as it found it: [mode, active object, selected objects].
STATE = ('layer = bpy.context.view_layer.objects\n'
         'result = [bpy.context.mode, layer.active.name if layer.active else None, '
         'sorted(o.name for o in layer if o.select_get())]')
# Other alone selected and active again: add() makes the new object active, the helpers after
# it have to leave Other so.
RESET = ('layer = bpy.context.view_layer.objects\n'
         'for item in layer: item.select_set(item.name == "Other")\n'
         'layer.active = layer["Other"]\n')
# World positions of the vertices of an object, rounded, for "the shape did not move".
WORLD = ('def world(name):\n'
         '    ob = bpy.data.objects[name]\n'
         '    bpy.context.view_layer.update()\n'
         '    return sorted(tuple(round(c, 4) for c in ob.matrix_world @ v.co) '
         'for v in ob.data.vertices)\n')
# The lowest point of an object as it renders, with its modifiers.
LOWEST = 'lowest = _aif["_lowest_z"]\n'
# The UV area of a mesh, from its UV map: 0 when every face lies on a point.
UV_AREA = ('def uv_area(name):\n'
           '    import numpy as np\n'
           '    me = bpy.data.objects[name].data\n'
           '    uvs = np.empty(len(me.loops) * 2)\n'
           '    me.uv_layers.active.data.foreach_get("uv", uvs)\n'
           '    uvs = uvs.reshape(-1, 2)\n'
           '    area = 0.0\n'
           '    for p in me.polygons:\n'
           '        x, y = uvs[p.loop_start:p.loop_start + p.loop_total].T\n'
           '        area += 0.5 * abs(np.dot(x, np.roll(y, 1)) - np.dot(y, np.roll(x, 1)))\n'
           '    return round(float(area), 4) if np.isfinite(uvs).all() else -1\n')
# Takes the UV maps off a mesh, as one made from data has none.
NO_UV = ('def no_uv(ob):\n'
         '    while ob.data.uv_layers:\n'
         '        ob.data.uv_layers.remove(ob.data.uv_layers[0])\n')
# Outputs of all `run` steps, to look for a failed poll in any of them at the end.
outputs = []


def cli(*argv):
    """Run a client.py command like an agent. Returns (exit code, stdout, stderr)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = client.main(list(argv))
        except SystemExit as ex:
            code = ex.code
    if argv[0] == "run":
        outputs.append(out.getvalue() + err.getvalue())
    return code, out.getvalue(), err.getvalue()


def get(code):
    """The result of the code, or "ERROR: ..." with what went wrong."""
    exit_code, out, err = cli("run", "--quiet", "-c", code)
    if exit_code:
        return "ERROR: " + (out + err).strip().replace("\n", " | ")
    try:
        return json.loads(out) if out.strip() else None
    except ValueError:
        return "ERROR: not a value: " + out[:200]


def error(code):
    """(exit code, the lines the agent reads) of code that should fail."""
    exit_code, out, err = cli("run", "--quiet", "-c", code)
    return exit_code, (out + err).strip().split("\n")


def changes(code):
    """(exit code, stderr) of a step with the line on what it changed."""
    exit_code, _out, err = cli("run", "-c", code)
    return exit_code, err


def short(value):
    text = str(value).replace("\n", " | ")
    return text if len(text) < 300 else text[:297] + "..."


def close(a, b, tolerance=1e-3):
    try:
        return all(abs(x - y) < tolerance for x, y in zip(a, b, strict=True))
    except (TypeError, ValueError):
        return False


def new_scene():
    get(NEW_FILE)
    get("clear()")


def other_active(mode="OBJECT"):
    """An object "Other" active and alone selected, in the mode: the agent's state that the
    helpers have to leave as it is."""
    return get('o = add("cube", {:s}, "Other", loc=(0, -6, 1))\n'
               'layer = bpy.context.view_layer.objects\n'
               'for item in layer: item.select_set(False)\n'
               'o.select_set(True)\nlayer.active = o\n'
               'bpy.ops.object.mode_set(mode={!r})\n'.format(RED, mode) + STATE)


def test_op():
    new_scene()
    before = other_active()
    got = get('box = add("cube", {:s}, "Box", loc=(0, 0, 1))\n'
              'bpy.ops.object.mode_set(mode="OBJECT")\n'
              'for item in bpy.context.view_layer.objects: item.select_set(False)\n'
              'bpy.context.view_layer.objects.active = bpy.data.objects["Other"]\n'
              'bpy.data.objects["Other"].select_set(True)\n'
              'ob = op("mesh.bevel", box, offset=0.1, segments=2)\n'.format(RED) + STATE +
              '\nresult = [ob.name, len(box.data.vertices), result]')
    check("op: an edit-mode operator on an object that is neither active nor selected, from "
          "object mode: it runs (bevel: 8 -> 56 verts), returns the object",
          isinstance(got, list) and got[:2] == ["Box", 56], short(got))
    check("op: then the mode, the active object and the selection are as before",
          isinstance(got, list) and got[2] == before == ["OBJECT", "Other", ["Other"]],
          "{} -> {}".format(before, short(got)))

    get(NO_UV + 'ball = add("sphere", {:s}, "Ball", loc=(3, 0, 1))\nno_uv(ball)'.format(RED))
    before = other_active("EDIT")
    got = get('ball = bpy.data.objects["Ball"]\nhad = len(ball.data.uv_layers)\n'
              'op("uv.smart_project", ball)\n'
              'uvs = [had, len(ball.data.uv_layers)]\n' + STATE + '\nresult = [uvs, result]')
    check("op from edit mode of another object: uv.smart_project on Ball runs, Ball has a UV "
          "map", isinstance(got, list) and got[0] == [0, 1], short(got))
    check("op: the other object is still in edit mode, active and selected afterwards",
          isinstance(got, list) and got[1] == before == ["EDIT_MESH", "Other", ["Other"]],
          "{} -> {}".format(before, short(got)))
    get('bpy.ops.object.mode_set(mode="OBJECT")')

    got = get('layer = bpy.context.view_layer.objects\n'
              'made = op("mesh.primitive_cube_add", size=0.5, location=(0, 4, 0))\n'
              'result = [made.name, round(made.dimensions.x, 3), layer.active.name, '
              'bpy.context.mode]')
    check("op: an operator that adds an object runs in object mode and returns the new one; "
          "the active object stays", got == ["Cube", 0.5, "Other", "OBJECT"], short(got))

    got = get('o = bpy.data.objects["Other"]\no.data.polygons[0].use_smooth = False\n'
              'with bpy.context.temp_override(selected_editable_objects=[o]):\n'
              '    op("object.shade_smooth", "Box")\n'
              'result = [all(p.use_smooth for p in bpy.data.objects["Box"].data.polygons), '
              'o.data.polygons[0].use_smooth]')
    check("op: names work for objects, and an override the agent's code is in does not send the "
          "operator to other objects", got == [True, False], short(got))

    got = get('op("geometry.attribute_add", "Box", name="heat", domain="POINT", '
              'data_type="FLOAT")\nresult = "heat" in bpy.data.objects["Box"].data.attributes')
    check("op: name= goes to the operator (geometry.attribute_add), op's own is positional",
          got is True, short(got))

    got = get('x = add("cube", {:s}, "Hidden", loc=(6, 0, 1))\n'
              'x.hide_viewport = True\nx.hide_set(True)\n'
              'op("mesh.subdivide", x)\n'
              'result = [len(x.data.vertices), x.hide_viewport, x.hide_get(), '
              'bpy.context.mode]'.format(RED))
    check("op on a hidden object: it is edited (subdivide: 8 -> 26 verts) and hidden again",
          got == [26, True, True, "OBJECT"], short(got))

    code, lines = error('op("node.add_node", type="ShaderNodeMath")')
    check("op: a poll that fails is one line that says what is missing (a node editor)",
          code == 1 and lines[-1].startswith("RuntimeError: op node.add_node can not run") and
          "node editor" in lines[-1] and len(lines) <= 3, short(lines))
    get('bpy.ops.object.light_add(type="POINT")\nbpy.context.object.name = "Bulb"\n' + RESET)
    before = get(STATE)
    code, lines = error('op("mesh.bevel", "Bulb", offset=0.1)')
    check("op: an object of the wrong kind is one line: Bulb (LIGHT) can not go into EDIT "
          "mode, its modes: OBJECT", code == 1 and lines[-1] == "RuntimeError: Bulb (LIGHT) can "
          "not go into EDIT mode; its modes: OBJECT", short(lines))
    check("op: after that error the mode, active object and selection are as before",
          "can not go into" in lines[-1] and get(STATE) == before, short(get(STATE)))
    code, lines = error('op("mesh.bevl", "Box")')
    check("op: an operator that does not exist: the close names",
          code == 1 and lines[-1] == ("ValueError: no op mesh.bevl, close: mesh.bevel mesh.reveal "
                                      "mesh.delete mesh.bisect"), short(lines))
    code, lines = error('op("mesh.separate", "Box", type="LOOSE")')
    check("op: an operator that was cancelled is an error, not a silent no-op",
          code == 1 and lines[-1] == "RuntimeError: op mesh.separate was cancelled, nothing "
          "changed", short(lines))

    new_scene()
    got = get('box = add("cube", {:s}, "Box")\nbpy.ops.object.mode_set(mode="SCULPT")\n'
              'op("mesh.bevel", box, offset=0.1)\n'.format(RED) + STATE)
    check("op from sculpt mode: it runs, Blender is back in sculpt mode afterwards",
          got == ["SCULPT", "Box", ["Box"]], short(got))
    get('bpy.ops.object.mode_set(mode="OBJECT")')


def test_ctx():
    new_scene()
    before = other_active()
    got = get('a = add("cube", {0:s}, "A", loc=(0, 0, 1))\n'
              'b = add("cube", {0:s}, "B", loc=(3, 0, 1))\n'
              'layer = bpy.context.view_layer.objects\n'
              'for item in layer: item.select_set(item.name == "Other")\n'
              'layer.active = layer["Other"]\n'
              'with ctx([a, b]) as active:\n'
              '    name = active.name\n'
              '    bpy.ops.object.join()\n'
              '    bpy.ops.object.shade_smooth()\n'
              'joined = [name, len(a.data.vertices), "B" in bpy.data.objects, '
              'all(p.use_smooth for p in a.data.polygons)]\n'.format(RED) + STATE +
              '\nresult = [joined, result]')
    check("ctx: several operators in one block on the objects given, the first active "
          "(join: 16 verts, B gone, then smooth)",
          isinstance(got, list) and got[0] == ["A", 16, False, True], short(got))
    check("ctx: an operator that removed an object (join) leaves the rest restored",
          isinstance(got, list) and got[1] == before, short(got))

    got = get('with ctx("A", "EDIT"):\n'
              '    bpy.ops.mesh.inset(thickness=0.1, use_individual=True)\n'
              'result = [len(bpy.data.objects["A"].data.polygons), bpy.context.mode]')
    check("ctx(ob, 'EDIT'): all faces selected in edit mode, an inset adds faces; object mode "
          "after", got == [60, "OBJECT"], short(got))

    get('bpy.context.view_layer.objects.active = bpy.data.objects["Other"]\n'
        'bpy.ops.object.mode_set(mode="EDIT")')
    code, lines = error('with ctx("A", "EDIT"):\n    raise ValueError("the agent\'s mistake")')
    got = get(STATE)
    check("ctx: an error inside the block comes through as it is",
          code == 1 and lines[-1] == "ValueError: the agent's mistake", short(lines))
    check("ctx: and the mode (edit mode of Other), active object and selection come back",
          lines[-1] == "ValueError: the agent's mistake" and
          got == ["EDIT_MESH", "Other", ["Other"]], short(got))
    get('bpy.ops.object.mode_set(mode="OBJECT")')
    code, lines = error('with ctx("A", "EDITT"):\n    pass')
    check("ctx: a mode that does not exist is one line with the modes",
          code == 1 and lines[-1].startswith("ValueError: no mode 'EDITT', modes: OBJECT EDIT"),
          short(lines))


def test_apply():
    new_scene()
    before = other_active()
    got = get(WORLD + 'box = add("cube", {:s}, "Box", loc=(1, 2, 3), rot=(0, 0, 30), '
              'scale=(2, 1, 0.5))\n'
              'kid = add("sphere", {:s}, "Kid", loc=(1, 2, 6), scale=0.3)\n'
              'parent(kid, box)\n'
              'bpy.context.view_layer.update()\n'
              'shape, kid_at = world("Box"), list(kid.matrix_world.translation)\n'
              .format(RED, RED) + RESET + 'apply(box)\n'
              'result = [shape == world("Box"), list(box.scale), list(box.rotation_euler), '
              'list(box.location), list(kid.matrix_world.translation), kid_at]')
    check("apply(ob): scale and rotation baked in, the shape stays where it was in the world",
          isinstance(got, list) and got[0] is True and close(got[1], (1, 1, 1)) and
          close(got[2], (0, 0, 0)) and close(got[3], (1, 2, 3)), short(got))
    check("apply: a child stays where it is in the world",
          isinstance(got, list) and close(got[4], got[5]), short(got))
    check("apply: mode, active object and selection as before",
          isinstance(got, list) and get(STATE) == before, short(get(STATE)))

    got = get(WORLD + 'shape = world("Box")\napply("Box", "all")\n'
              'result = [shape == world("Box"), list(bpy.data.objects["Box"].location)]')
    check("apply(ob, 'all'): the location too", isinstance(got, list) and got[0] is True and
          close(got[1], (0, 0, 0)), short(got))

    got = get(WORLD + 'src = add("cube", {:s}, "Src", loc=(0, 5, 1))\n'
              'copy = dup(src, loc=(3, 5, 1), scale=2)\n'
              'mine = world("Src")\n'
              'apply(copy)\n'
              'result = [copy.data == src.data, mine == world("Src"), list(copy.scale), '
              'round(copy.dimensions.x, 3)]'.format(RED))
    check("apply on a linked copy: it gets its own mesh, the original keeps its shape",
          got == [False, True, [1.0, 1.0, 1.0], 4.0], short(got))

    got = get('m = add("cube", {:s}, "Mods", loc=(0, -3, 1))\n'
              'modifier(m, "BEVEL", width=0.1)\nink(m, 0.05)\n'
              'deps = bpy.context.evaluated_depsgraph_get()\n'
              'shown = len(m.evaluated_get(deps).data.vertices)\n'
              'apply(m, transform=False, modifiers=True)\n'
              'result = [shown, len(m.data.vertices), [x.name for x in m.modifiers]]'
              .format(RED))
    check("apply(ob, modifiers=True): all modifiers in stack order, the mesh is what was shown",
          isinstance(got, list) and got[0] > 8 and got[0] == got[1] and got[2] == [],
          short(got))

    got = get('m = add("cube", {:s}, "Some", loc=(4, -3, 1))\n'
              'modifier(m, "BEVEL", width=0.1)\nmodifier(m, "ARRAY", count=3)\n'
              'apply(m, False, ["Bevel"])\n'
              'result = [len(m.data.vertices), [x.name for x in m.modifiers]]'.format(RED))
    check("apply(ob, False, ['Bevel']): only the modifiers named, the others stay",
          isinstance(got, list) and got[1] == ["Array"] and got[0] > 8, short(got))

    got = get('m = add("cube", {:s}, "Editing", loc=(-4, -3, 1))\n'
              'modifier(m, "SUBSURF", levels=1)\n'
              'layer = bpy.context.view_layer.objects\n'
              'for item in layer: item.select_set(item == m)\n'
              'layer.active = m\n'
              'bpy.ops.object.mode_set(mode="EDIT")\n'
              'apply(m, transform=False, modifiers=True)\n'
              'count = len(m.data.vertices)\n'.format(RED) + STATE +
              '\nbpy.ops.object.mode_set(mode="OBJECT")\nresult = [count, result]')
    check("apply from edit mode: the subdivision is applied, the object is in edit mode again",
          got == [26, ["EDIT_MESH", "Editing", ["Editing"]]], short(got))

    code, lines = error('camera((0, -8, 2), (0, 0, 0))\napply("Camera")')
    check("apply on a camera: one line, it has no shape",
          code == 1 and lines[-1] == "ValueError: apply: Camera is a CAMERA, it has no shape to "
          "bake its transform into", short(lines))


def test_uv():
    new_scene()
    shapes = ('shapes = {"smart": "sphere", "cube": "cube", "cylinder": "cylinder", '
              '"sphere": "sphere", "unwrap": "grid"}\n')
    get(NO_UV + shapes + 'for i, (method, kind) in enumerate(shapes.items()):\n'
        '    no_uv(add(kind, {:s}, "UV " + method, loc=(3 * i, 0, 1)))\n'.format(RED))
    other_active("EDIT")
    got = get(UV_AREA + shapes + 'areas = {}\n'
              'for method in shapes:\n'
              '    ob = bpy.data.objects["UV " + method]\n'
              '    had = len(ob.data.uv_layers)\n'
              '    uv(ob.name, method)\n'
              '    areas[method] = [had, len(ob.data.uv_layers), uv_area(ob.name)]\n' +
              STATE + '\nresult = [areas, result]')
    check("uv: each method (smart cube cylinder sphere unwrap) gives a mesh without UV map one "
          "whose faces have an area", isinstance(got, list) and len(got[0]) == 5 and all(
              value[:2] == [0, 1] and value[2] > 0.05 for value in got[0].values()), short(got))
    check("uv: called with another object in edit mode, that one is in edit mode afterwards",
          isinstance(got, list) and got[1] == ["EDIT_MESH", "Other", ["Other"]], short(got))
    get('bpy.ops.object.mode_set(mode="OBJECT")')
    got = get(UV_AREA + 'm = mesh("Tet", [(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)], '
              '[(0, 1, 2), (0, 1, 3), (1, 2, 3), (0, 2, 3)])\n'
              'had = len(m.data.uv_layers)\nuv(m, angle_limit=1.0, island_margin=0.02)\n'
              'result = [had, len(m.data.uv_layers), uv_area("Tet")]')
    check("uv on a mesh made from data, which has no UV map: it gets one; params go to the "
          "operator", isinstance(got, list) and got[:2] == [0, 1] and got[2] > 0.05, short(got))
    code, lines = error('uv("Tet", "planar")')
    check("uv: a method that does not exist is one line with the methods",
          code == 1 and lines[-1] == "ValueError: uv: no method 'planar', methods: smart cube "
          "cylinder sphere unwrap", short(lines))


def test_join_separate():
    new_scene()
    before = other_active()
    step = ('a = add("cube", {0:s}, "A", loc=(0, 0, 1))\n'
            'b = add("cube", {0:s}, "B", loc=(3, 0, 1))\n'
            'c = add("cube", {0:s}, "C", loc=(6, 0, 1))\n'.format(RED) + RESET +
            'body = join([a, b, "C"], "Body")\n')
    get(step)
    code, err = changes(step)
    got = get('body = bpy.data.objects["Body"]\n'
              'names = sorted(o.name for o in bpy.data.objects)\n' + STATE +
              '\nresult = [len(body.data.vertices), names, result, '
              'sorted(m.name for m in bpy.data.meshes)]')
    check("join: three cubes into one object of that name, 24 verts",
          isinstance(got, list) and got[0] == 24 and got[1] == ["Body", "Other"], short(got))
    check("join run again: the object of that name is replaced, no copies and no meshes left",
          code == 0 and "copy" not in err and isinstance(got, list) and
          got[3] == ["Body", "Other"], short(err) + " " + short(got))
    check("join: mode, active object and selection as before", isinstance(got, list) and
          got[2] == before, short(got))

    got = get('a = add("cube", {:s}, "Shared", loc=(0, 4, 1))\n'
              'outside = dup(a, loc=(0, 8, 1))\n'
              'b = add("sphere", {:s}, "Ball", loc=(3, 4, 1))\n'
              'j = join([a, b])\n'
              'result = [j.name, len(outside.data.vertices), outside.data == j.data]'
              .format(RED, RED))
    check("join: the first one's mesh grows, a copy outside the join that shared it keeps its "
          "own", got == ["Shared", 8, False], short(got))
    code, lines = error('camera((0, -8, 2), (0, 0, 0))\njoin(["Body", "Camera"])')
    check("join of objects of two types: one line", code == 1 and lines[-1] == (
        "ValueError: join: Camera is a CAMERA, Body a MESH: only objects of one type"),
        short(lines))

    code, err = changes('parts = separate("Body")\n'
                        'result = [[p.name, len(p.data.vertices)] for p in parts]')
    got = get('result = [[p.name, len(p.data.vertices), p.data.name] for p in '
              '[bpy.data.objects[n] for n in ("Body", "Body 2", "Body 3")]]')
    check("separate: the loose parts as objects, ob first, named Body, Body 2, Body 3",
          got == [["Body", 8, "Body"], ["Body 2", 8, "Body 2"], ["Body 3", 8, "Body 3"]],
          short(got))
    check("separate: the line on what changed calls the parts no copies of a step run twice",
          code == 0 and "+ Body 2, Body 3" in err and "copy" not in err, short(err))
    got = get('result = [p.name for p in separate("Body 2")]')
    check("separate of a mesh in one piece: just it, no error", got == ["Body 2"], short(got))
    got = get('pair = join([add("cube", {0:s}, "P", loc=(0, 9, 1)), '
              'add("cube", {0:s}, "Q", loc=(3, 9, 1))])\n'
              'twin = dup(pair, loc=(0, 12, 1))\n'
              'parts = separate(pair)\n'
              'result = [len(parts), len(twin.data.vertices), twin.data == pair.data]'.format(RED))
    check("separate of a mesh a linked copy shares: the copy keeps both parts",
          got == [2, 16, False], short(got))
    got = get('m = add("cube", {:s}, "Two", loc=(0, -3, 1))\n'
              'm.data.materials.append(pbr("Blue", "#3355ff"))\n'
              'for i, p in enumerate(m.data.polygons): p.material_index = i % 2\n'
              'parts = separate(m, by="material")\n'
              'result = [len(p.data.polygons) for p in parts]'.format(RED))
    check("separate(by='MATERIAL'): one object per material", got == [3, 3], short(got))
    got = get('m = add("grid", {:s}, "Sel", loc=(0, -6, 0), x_subdivisions=4, y_subdivisions=4)\n'
              'for v in m.data.vertices: v.select = v.co.x < 0\n'
              'for e in m.data.edges: e.select = all(m.data.vertices[i].select for i in e.vertices)\n'
              'for p in m.data.polygons: p.select = all(m.data.vertices[i].select '
              'for i in p.vertices)\n'
              'total = len(m.data.polygons)\n'
              'parts = separate(m, by="SELECTED")\n'
              'result = [total, [len(p.data.polygons) for p in parts]]'.format(RED))
    check("separate(by='SELECTED'): the selection the mesh has is kept, not all selected",
          isinstance(got, list) and len(got[1]) == 2 and min(got[1]) > 0 and
          sum(got[1]) == got[0], short(got))


def test_edit():
    new_scene()
    got = get('import bmesh\nbox = add("cube", {:s}, "Box", loc=(0, 0, 1))\n'
              'with edit(box) as bm:\n'
              '    bm.verts[0].co.z -= 1\n'
              '    bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=1, use_grid_fill=True)\n'
              'result = [len(box.data.vertices), round(min(v.co.z for v in box.data.vertices), 3)]'
              .format(RED))
    check("edit: bm.verts[i] works at once, the changes are in the mesh after the block",
          got == [26, -2.0], short(got))

    got = get('box = bpy.data.objects["Box"]\n'
              'with edit(box) as bm:\n'
              '    for f in bm.faces[:3]: f.normal_flip()\n'
              'c = sum((v.co for v in box.data.vertices), Vector()) / len(box.data.vertices)\n'
              'result = all(p.normal.dot(p.center - c) > 0 for p in box.data.polygons)')
    check("edit: faces turned inside out in the block point outward again after it (closed)",
          got is True, short(got))

    got = get('box = bpy.data.objects["Box"]\nbefore = len(box.data.vertices)\n'
              'try:\n'
              '    with edit(box) as bm:\n'
              '        bm.verts.new((9, 9, 9))\n'
              '        raise ValueError("half way")\n'
              'except ValueError:\n'
              '    pass\n'
              'result = [before, len(box.data.vertices)]')
    check("edit: an error inside the block leaves the mesh as it was",
          got == [26, 26], short(got))

    got = get('p = add("plane", {:s}, "Down")\n'
              'p.data.polygons[0].flip()\n'
              'with edit(p) as bm:\n'
              '    bm.verts[0].co.x -= 0.5\n'
              'result = round(p.data.polygons[0].normal.z, 3)'.format(RED))
    check("edit: an open surface keeps its side (a plane facing down stays so)",
          got == -1.0, short(got))

    got = get('box = bpy.data.objects["Box"]\n'
              'layer = bpy.context.view_layer.objects\n'
              'for item in layer: item.select_set(item == box)\n'
              'layer.active = box\n'
              'bpy.ops.object.mode_set(mode="EDIT")\n'
              'with edit(box) as bm:\n'
              '    bm.verts.new((5, 5, 5))\n'
              'mode = bpy.context.mode\n'
              'bpy.ops.object.mode_set(mode="OBJECT")\n'
              'result = [mode, len(box.data.vertices)]')
    check("edit in edit mode: no mode switch, the mesh being edited gets the change",
          got == ["EDIT_MESH", 27], short(got))


def test_mesh():
    new_scene()
    tetra = ('m = mesh("Tet", [(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)], '
             '[(0, 1, 2), (0, 1, 3), (1, 2, 3), (2, 0, 3)], mat={:s}, loc=(1, 2, 3))\n'.format(RED))
    get(tetra)
    code, err = changes(tetra)
    got = get('m = bpy.data.objects["Tet"]\n'
              'c = sum((v.co for v in m.data.vertices), Vector()) / 4\n'
              'result = [len(m.data.polygons), all(p.normal.dot(p.center - c) > 0 '
              'for p in m.data.polygons), list(m.location), m.data.materials[0].name, '
              'sorted(o.name for o in bpy.data.objects), sorted(x.name for x in bpy.data.meshes)]')
    check("mesh: an object from vertices and faces, with its material and place",
          isinstance(got, list) and got[0] == 4 and got[2] == [1.0, 2.0, 3.0] and
          got[3] == "Red", short(got))
    check("mesh: faces given in mixed winding of a closed shape all point outward",
          isinstance(got, list) and got[1] is True, short(got))
    check("mesh run again: the object of that name is replaced, no Tet.001, no mesh left over",
          code == 0 and "copy" not in err and isinstance(got, list) and
          got[4:] == [["Tet"], ["Tet"]], short(err) + " " + short(got))
    got = get('q = mesh("Quad", [(0, 0, 0), (0, 1, 0), (1, 1, 0), (1, 0, 0)], [(0, 1, 2, 3)])\n'
              'result = round(q.data.polygons[0].normal.z, 3)')
    check("mesh: an open surface keeps the side its winding gives", got == -1.0, short(got))
    code, lines = error('mesh("Bad", [(0, 0, 0), (1, 0, 0), (0, 1, 0)], [(0, 1, 2), (0, 1, 9)])')
    check("mesh: a face with a vertex that does not exist is one line, nothing is made",
          code == 1 and lines[-1] == "ValueError: mesh: face 1 uses vertex 9, there are 3 "
          "(0 to 2)" and get('"Bad" in bpy.data.objects') is False, short(lines))
    code, lines = error('mesh("Bad", [(0, 0), (1, 0, 0)], [])')
    check("mesh: a vertex without 3 coordinates is one line",
          code == 1 and lines[-1] == "ValueError: mesh: vertex 0 has 2 coordinates, not 3",
          short(lines))
    exit_code, out, err = cli("run", "--quiet", "-c",
                              'm = mesh("Twice", [(0, 0, 0), (1, 0, 0), (0, 1, 0)], '
                              '[(0, 1, 2), (0, 1, 2)])\nresult = len(m.data.polygons)')
    check("mesh: a face given twice is removed, with a warning about the line of the agent",
          exit_code == 0 and out.strip() == "1" and err.startswith(
              "line 1 of your code: UserWarning: mesh Twice: Blender removed"), short(out + err))


def test_boolean():
    new_scene()
    before = other_active()
    step = ('box = add("cube", {0:s}, "Box", loc=(0, 0, 1))\n'
            'hole = add("cylinder", {0:s}, "Hole", loc=(0, 0, 1), radius=0.5, depth=3)\n'
            .format(RED) + RESET + 'boolean(box, hole)\nmod = boolean(box, "Hole")\n')
    got = get(step + 'deps = bpy.context.evaluated_depsgraph_get()\n'
              'result = [[m.name for m in box.modifiers], mod.type, mod.operation, '
              'mod.object.name, hole.hide_render, hole.hide_viewport, '
              'len(box.evaluated_get(deps).data.vertices)]')
    check("boolean: a Boolean modifier named after the cutter, DIFFERENCE, the hole cut",
          isinstance(got, list) and got[:4] == [["Hole"], "BOOLEAN", "DIFFERENCE", "Hole"] and
          got[6] > 8, short(got))
    check("boolean: the cutter is hidden in render and viewport",
          isinstance(got, list) and got[4:6] == [True, True], short(got))
    check("boolean run again: still one modifier", isinstance(got, list) and
          got[0] == ["Hole"], short(got))
    check("boolean: mode, active object and selection as before",
          isinstance(got, list) and get(STATE) == before, short(get(STATE)))
    got = get('mod = boolean("Box", "Hole", op="union")\nresult = mod.operation')
    check("boolean: op in any case (union)", got == "UNION", short(got))
    code, lines = error('boolean("Box", text("Hi", {:s}, "Word"))'.format(RED))
    check("boolean with a cutter that is no mesh (Blender would cut nothing, silently): one line",
          code == 1 and lines[-1] == "ValueError: boolean: the cutter Word is a FONT, not a mesh: "
          "op('object.convert', cutter, target='MESH') makes it one", short(lines))

    got = get('box, hole = bpy.data.objects["Box"], bpy.data.objects["Hole"]\n'
              'boolean(box, hole, "DIFFERENCE")\n'
              'deps = bpy.context.evaluated_depsgraph_get()\n'
              'shown = len(box.evaluated_get(deps).data.vertices)\n'
              'boolean(box, hole, apply=True)\n'
              'result = [shown, len(box.data.vertices), len(box.modifiers), '
              '"Hole" in bpy.data.objects]')
    check("boolean(apply=True): the cut is in the mesh, no modifier, the cutter is removed",
          isinstance(got, list) and got[0] > 8 and got[0] == got[1] and got[2:] == [0, False],
          short(got))
    got = get('a = add("cube", {0:s}, "A", loc=(4, 0, 1))\n'
              'b = add("cube", {0:s}, "B", loc=(4, 3, 1))\n'
              'cut = add("sphere", {0:s}, "Cut", loc=(4, 1.5, 1), radius=1)\n'
              'boolean(a, cut)\nboolean(b, cut)\nboolean(a, cut, apply=True)\n'
              'result = ["Cut" in bpy.data.objects, b.modifiers[0].object.name]'.format(RED))
    check("boolean(apply=True): a cutter another Boolean still uses is kept",
          got == [True, "Cut"], short(got))


def test_dup():
    new_scene()
    got = get('box = add("cube", {:s}, "Box", loc=(0, 0, 1))\n'
              'c = dup(box, loc=(3, 0, 1), rot=(0, 0, 90), scale=2)\n'
              'd = dup(box, linked=False)\n'
              'result = [c.name, c.data == box.data, list(c.location), '
              'round(c.rotation_euler.z, 4), list(c.scale), d.data == box.data, '
              'list(c.users_collection) == list(box.users_collection)]'.format(RED))
    check("dup: a linked copy (shares the mesh) placed as given, rot in degrees, a number as "
          "scale; linked=False: its own mesh",
          got == ["Box.001", True, [3.0, 0.0, 1.0], 1.5708, [2.0, 2.0, 2.0], False, True],
          short(got))
    step = 'e = dup("Box", loc=(0, 3, 1), name="Box2")\n'
    get(step)
    code, err = changes(step)
    got = get('result = sorted(o.name for o in bpy.data.objects)')
    check("dup with a name run again: that object is replaced, not doubled",
          code == 0 and got == ["Box", "Box.001", "Box.002", "Box2"], short(got))
    code, err = changes('dup("Box", loc=(0, -3, 1))')
    check("dup without a name: the line on what changed does not call Box.003 a step run "
          "twice", code == 0 and "+ Box.003" in err and "copy" not in err, short(err))
    got = get('scatter(bpy.data.objects["Box"], 3)\nscatter(bpy.data.objects["Box"], 3)\n'
              'result = ["Box.003" in bpy.data.objects, "Box2" in bpy.data.objects]')
    check("dup's copies are not scatter's: scatter run again keeps them",
          got == [True, True], short(got))
    code, lines = error('dup("Box", name="Box")')
    check("dup with the original's own name: one line", code == 1 and
          lines[-1] == "ValueError: dup: name Box is the original's own", short(lines))


def test_place_on():
    new_scene()
    before = other_active()
    get('add("plane", {:s}, "Ground", size=20)\n'.format(RED))
    got = get(LOWEST + 'ball = add("sphere", {:s}, "Ball", loc=(0, 0, 0))\n'.format(RED) +
              RESET + 'half = lowest(ball)\nplace_on(ball)\n'
              'result = [round(half, 3), round(lowest(ball), 4), list(ball.location)]')
    check("place_on: a sphere added at z=0 (half sunk) rests on the ground",
          isinstance(got, list) and got[0] == -1.0 and got[1] == 0.0 and
          close(got[2], (0, 0, 1)), short(got))
    check("place_on: mode, active object and selection as before",
          isinstance(got, list) and get(STATE) == before, short(get(STATE)))
    got = get(LOWEST + 'b = add("sphere", {:s}, "High", loc=(3, 0, 5))\nplace_on(b, gap=0.1)\n'
              'result = round(lowest(b), 4)'.format(RED))
    check("place_on(gap=0.1): from up in the air down to 0.1 over the ground", got == 0.1,
          short(got))
    got = get(LOWEST + 'b = add("sphere", {:s}, "Far", loc=(100, 0, 7))\nplace_on(b)\n'
              'result = round(lowest(b), 4)'.format(RED))
    check("place_on: nothing under it: on z=0", got == 0.0, short(got))
    got = get(LOWEST + 'b = add("sphere", {:s}, "Inked", loc=(6, 0, 3))\nink(b, 0.1)\n'
              'place_on(b)\nresult = [round(lowest(b), 4), round(b.location.z, 3)]'.format(RED))
    check("place_on: the lowest point as it renders, with the outline of ink()",
          got == [0.0, 1.1], short(got))

    got = get(LOWEST + 't = add("cube", {0:s}, "Table", loc=(8, 8, 0.5))\n'
              'cup = add("cylinder", {0:s}, "Cup", loc=(0, -3, 3), radius=0.2, depth=0.4)\n'
              'place_on(cup, t)\n'
              'result = [list(cup.location)[:2], round(lowest(cup), 4)]'.format(RED))
    check("place_on(ob, target) not over it: over the target's middle, on its top",
          isinstance(got, list) and close(got[0], (8, 8)) and got[1] == 1.5, short(got))
    got = get(LOWEST + 'cup = bpy.data.objects["Cup"]\ncup.location.z = 0.6\n'
              'place_on(cup, "Table")\nresult = round(lowest(cup), 4)')
    check("place_on(ob, target) sunk into the target: up onto its top", got == 1.5, short(got))
    got = get(LOWEST + 'top = add("cube", {0:s}, "Top", loc=(-6, 0, 2), scale=(2, 2, 0.1))\n'
              'b = add("sphere", {0:s}, "Under", loc=(-6, 0, 1), radius=0.4)\n'
              'place_on(b)\nresult = round(lowest(b), 4)'.format(RED))
    check("place_on: under a table top, it goes down to the floor, not onto the table",
          got == 0.0, short(got))
    got = get('ramp = add("cube", {0:s}, "Ramp", loc=(0, -8, 0), rot=(0, 30, 0), '
              'scale=(3, 2, 0.2))\n'
              'plank = add("cube", {0:s}, "Plank", loc=(0, -8, 4), rot=(0, 30, 0), '
              'scale=(1, 0.5, 0.1))\n'
              'place_on(plank, ramp)\n'
              'bpy.context.view_layer.update()\n'
              'inside = ramp.matrix_world.inverted() @ plank.matrix_world\n'
              'result = sorted(round((inside @ v.co).z, 3) for v in plank.data.vertices)[:4]'
              .format(RED))
    check("place_on on a slope: a plank parallel to a ramp lies on it, all four bottom corners",
          isinstance(got, list) and close(got, (1, 1, 1, 1), 2e-3), short(got))
    got = get(LOWEST + 'seat = add("cube", {0:s}, "Seat", loc=(5, -5, 3), scale=(1, 1, 0.1))\n'
              'leg = add("cube", {0:s}, "Leg", loc=(5, -5, 2.4), scale=(0.1, 0.1, 0.5))\n'
              'parent(leg, seat)\nplace_on(seat)\n'
              'result = [round(lowest(leg), 4), round(lowest(seat), 3)]'.format(RED))
    check("place_on: the children count, a seat stands on its leg", got == [0.0, 1.0],
          short(got))
    # The table top floats over the ball under it, on purpose. Before place_on the ball was
    # half sunk into the ground, which the gate says.
    get('delete("Top")')
    _code, out, _err = cli("check")
    placed = get(LOWEST + 'result = [round(lowest(bpy.data.objects[n]), 4) for n in '
                 '("Ball", "Cup", "Seat")]')
    check("the quality gate finds nothing sunk or floating after place_on",
          placed == [0.0, 1.5, 1.0] and "sunk" not in out and "floating" not in out,
          short(out) + " " + short(placed))


def test_origin():
    new_scene()
    before = other_active()
    got = get(WORLD + LOWEST + 'box = add("cube", {:s}, "Box", loc=(0, 0, 1), rot=(0, 0, 45), '
              'scale=(1, 2, 0.5))\n'.format(RED) + RESET +
              'shape = world("Box")\norigin(box)\nat = list(box.location)\n'
              'kept = shape == world("Box")\n'
              'origin(box, "CENTER")\ncenter = list(box.location)\n'
              'origin(box, (1, 1, 1))\npoint = list(box.location)\n'
              'result = [at, kept, center, point, shape == world("Box")]')
    check("origin(ob): to the bottom of its box, the shape stays where it is",
          isinstance(got, list) and close(got[0], (0, 0, 0.5)) and got[1] is True, short(got))
    check("origin(ob, 'CENTER') and a point in the world, the shape still in place",
          isinstance(got, list) and close(got[2], (0, 0, 1)) and close(got[3], (1, 1, 1)) and
          got[4] is True, short(got))
    check("origin: mode, active object and selection as before",
          isinstance(got, list) and get(STATE) == before, short(get(STATE)))
    got = get(WORLD + 'src = add("cube", {:s}, "Src", loc=(4, 0, 1))\n'
              'copy = dup(src, loc=(7, 0, 1))\n'
              'kid = add("sphere", {:s}, "Kid", loc=(4, 0, 3), radius=0.2)\nparent(kid, src)\n'
              'bpy.context.view_layer.update()\n'
              'shapes, kid_at = [world("Src"), world(copy.name)], list(kid.matrix_world.translation)\n'
              'origin(src, "BOTTOM")\nbpy.context.view_layer.update()\n'
              'result = [shapes == [world("Src"), world(copy.name)], list(copy.location), '
              'kid_at, list(kid.matrix_world.translation)]'.format(RED, RED))
    check("origin on a mesh a copy shares: the copy keeps its shape where it is too",
          isinstance(got, list) and got[0] is True and close(got[1], (7, 0, 0)), short(got))
    check("origin: a child stays where it is", isinstance(got, list) and
          close(got[2], got[3]), short(got))
    code, lines = error('origin("Src", "TOP")')
    check("origin: a place it does not know is one line",
          code == 1 and lines[-1].startswith("ValueError: origin: where is BOTTOM, CENTER, "
                                             "GEOMETRY or a point"), short(lines))


def test_help():
    """An agent that met a failed poll, or wants bmesh, finds the helpers by that word."""
    _code, _out, err = cli("help", "poll")
    check("help poll: points to op (and the topic mesh)", " op" in err and " mesh" in err,
          short(err))
    _code, _out, err = cli("help", "bmesh")
    check("help bmesh: points to edit", " edit" in err, short(err))
    code, out, _err = cli("help", "mesh")
    check("help mesh: the topic with mesh, edit, uv, origin, op and ctx",
          code == 0 and all("\n  {:s}(".format(name) in out for name in (
              "mesh", "edit", "uv", "origin", "op", "ctx")), short(out))


def main():
    test_help()
    blender = blender_path()
    here = os.getcwd()
    with tempfile.TemporaryDirectory() as base:
        directory = os.path.join(base, "session")
        work = os.path.join(base, "work")
        os.makedirs(directory, mode=0o700)
        os.makedirs(work)
        os.chdir(work)
        os.environ.update(BLENDER_AI_FIRST_DIR=directory, BLENDER_AI_FIRST_PORT="0")
        process, _session = harness.start(blender, directory)
        try:
            for test in (test_op, test_ctx, test_apply, test_uv, test_join_separate, test_edit,
                         test_mesh, test_boolean, test_dup, test_place_on, test_origin):
                try:
                    test()
                except (RuntimeError, OSError, ValueError, KeyError, TypeError) as ex:
                    check(test.__name__ + " got its answers", False, repr(ex))
            # Not one step met the error these helpers are there for, also not inside them.
            check("no step of these tests met 'poll() failed'",
                  get("result = callable(op) and callable(ctx)") is True and
                  not any("poll() failed" in text for text in outputs),
                  short(next((text for text in outputs if "poll() failed" in text), "")))
        finally:
            os.chdir(here)
            if process.poll() is None and not harness.stop(process):
                check("Blender quits", False)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
