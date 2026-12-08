"""Tests for the scene helpers of kit.py: steps that run again, and helpers that save bpy code.

    python3 tests/test_helpers.py /path/to/blender       # or a Python with the bpy module

Starts one headless AI-first Blender and drives it through client.py, the way an agent does.
A step that fails is no stop here: its checks fail with the error, the next ones still run.
"""
import ast
import json
import math
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import blender_path, check, finish, start, stop  # noqa: E402
from test_kit import collect, test_output  # noqa: E402
from test_qc import NEW_FILE, cli  # noqa: E402
import client  # noqa: E402

# The names of the objects and of the data of some kinds, as one value.
DATA = ('result = {kind: sorted(d.name for d in getattr(bpy.data, kind)) for kind in '
        '("objects", "meshes", "materials", "lights", "cameras", "curves")}')


def get(code):
    """The result of the code, or "ERROR: ..." with what went wrong."""
    exit_code, text = cli("run", "--quiet", "-c", code)
    if exit_code:
        return "ERROR: " + text.strip().replace("\n", " | ")
    try:
        return json.loads(text) if text.strip() else None
    except ValueError:
        return "ERROR: not a value: " + text[:200]


def error(code):
    """What the agent reads when the code fails: (exit code, text)."""
    return cli("run", "--quiet", "-c", code)


def close(a, b, tolerance=1e-3):
    try:
        return all(abs(x - y) < tolerance for x, y in zip(a, b, strict=True))
    except (TypeError, ValueError):
        return False


def new_scene(frames=1):
    get(NEW_FILE)
    return get("clear({:d})".format(frames))


def test_colors():
    new_scene()
    colors = get('result = [col("#f80"), col("ff8800"), col("#FF8800"), col((1.0, 0.5, 0.0)), '
                 'col("#ff8000")]')
    check("col: '#rgb' and 'rrggbb' without # are the same as '#rrggbb'",
          isinstance(colors, list) and colors[0] == colors[1] == colors[2], str(colors))
    check("col: an (r, g, b) tuple is sRGB from 0 to 1, like hex",
          isinstance(colors, list) and close(colors[3], (1.0, 0.2140, 0.0)) and
          close(colors[3], colors[4], 0.01), str(colors))
    code, text = error('flat("Bad", "nope")')
    check("a bad color is one short error line that names the value",
          code == 1 and text.splitlines()[-1] ==
          "ValueError: bad color 'nope', use '#rrggbb' or '3200K'",
          text.strip().replace("\n", " | "))
    code, text = error('col((255, 128, 0))')
    check("so is a color from 0 to 255", code == 1 and
          text.splitlines()[-1].startswith("ValueError: bad color (255, 128, 0)"),
          text.strip().replace("\n", " | "))
    color = get('result = list(light("POINT", "Lamp", 100, color="#ff8000").data.color)')
    check("light(color='#rrggbb') converts the hex color",
          close(color, (1.0, 0.2159, 0.0)), str(color))


def test_materials():
    new_scene()
    state = get('box = add("cube", toon("Grass", "#00ff00", "#008800"), "Box")\n'
                'again = toon("Grass", "#ff0000", "#880000")\n'
                'flat("Sky", "#ffffff"); flat("Sky", "#000000")\n'
                'gradient("Fade", [(0, "#000000"), (1, "#ffffff")])\n'
                'gradient("Fade", [(0, "#ffffff"), (1, "#000000")])\n'
                'result = [sorted(m.name for m in bpy.data.materials), '
                'box.material_slots[0].material.name, list(box.material_slots[0].material'
                '.diffuse_color)[:3], len(again.node_tree.nodes)]')
    check("a material made again with its name is rebuilt, there is no Name.001",
          isinstance(state, list) and state[0] == ["Fade", "Grass", "Sky"], str(state))
    check("the object that had it keeps it, with the new colors",
          isinstance(state, list) and state[1] == "Grass" and close(state[2], (1, 0, 0)) and
          state[3] == 5, str(state))


def test_objects():
    new_scene()
    first = get('kid = add("sphere", flat("Red", "#ff0000"), "Kid", loc=(0, 0, 2))\n'
                'kid.parent = add("cube", flat("Red", "#ff0000"), "Box", loc=(1, 0, 1))\n' + DATA)
    again = get('box = add("cube", flat("Red", "#ff0000"), "Box", loc=(1, 0, 1))\n'
                'bpy.context.view_layer.update()\n'
                'result = [kid.parent.name, list(kid.matrix_world.translation), '
                '[o.name for o in bpy.context.collection.objects]]')
    data = get(DATA)
    check("add() with a name that exists replaces the object, its old mesh goes too",
          isinstance(first, dict) and data == first and data["objects"] == ["Box", "Kid"] and
          len(data["meshes"]) == 2, "%s -> %s" % (first, data))
    check("what pointed to the old object points to the new one, once in its collection",
          again == ["Box", [1.0, 0.0, 3.0], ["Kid", "Box"]], str(again))
    unnamed = get('add("cube", flat("Red", "#ff0000")); add("cube", flat("Red", "#ff0000"))\n'
                  'result = sorted(o.name for o in bpy.data.objects)')
    check("without a name nothing is replaced", unnamed == ["Box", "Cube", "Cube.001", "Kid"],
          str(unnamed))

    new_scene()
    step = ('light("SUN", "Sun", 3, rot=(40, 0, 30))\n'
            'cam = camera((0, -8, 2), (0, 0, 1))\n'
            'text("Hello", flat("White", "#ffffff"), "Title", loc=(0, 0, 2))\n')
    get(step)
    first = get(DATA)
    get(step)
    data = get(DATA)
    state = get('result = [bpy.context.scene.camera.name, cam.constraints[0].target.name]')
    check("light(), camera() and text() with a name that exists replace it",
          isinstance(data, dict) and data == first and data["objects"] == [
              "Camera", "Camera Target", "Sun", "Title"] and len(data["lights"]) == 1 and
          len(data["cameras"]) == 1 and len(data["curves"]) == 1, "%s -> %s" % (first, data))
    check("the new camera is the scene camera and looks at the new target",
          state == ["Camera", "Camera Target"], str(state))
    code, text = cli("scene")
    check("the scene summary shows each once", code == 0 and " x2" not in text,
          text.strip().replace("\n", " | "))


def test_pbr():
    new_scene(8)
    values = get('mat = pbr("Brass", "#d9a441", 0.25, 1.0, emission="#ff0000", strength=3)\n'
                 'bsdf = mat.node_tree.nodes["Principled BSDF"]\n'
                 'result = [list(bsdf.inputs["Base Color"].default_value), '
                 'bsdf.inputs["Roughness"].default_value, bsdf.inputs["Metallic"].default_value, '
                 'list(bsdf.inputs["Emission Color"].default_value), '
                 'bsdf.inputs["Emission Strength"].default_value, '
                 'mat.node_tree.nodes["Material Output"].inputs[0].links[0].from_node.name]')
    check("pbr() makes a Principled material with color, roughness, metallic and glow",
          isinstance(values, list) and close(values[0], (*get('result = col("#d9a441")'), 1)) and
          close(values[1:3], (0.25, 1.0)) and close(values[3], (1, 0, 0, 1)) and
          values[4] == 3 and values[5] == "Principled BSDF", str(values))
    names = get('pbr("Brass", "#d9a441")\nresult = [m.name for m in bpy.data.materials]')
    check("and rebuilds it when made again", names == ["Brass"], str(names))
    get('add("plane", pbr("Floor", "#8a8f98", 0.8), "Floor", scale=(40, 40, 1), size=1)\n'
        'add("cylinder", pbr("Clay", "#c8683c", 0.6), "Vase", loc=(0, 0, 1), radius=0.7)\n'
        'light("AREA", "Soft Box", 1500, loc=(-3, -4, 6), target=(0, 0, 1), size=5)\n'
        'world("#30343c")\ncamera((0, -8, 2.5), (0, 0, 1), lens=50)\n'
        'render_setup(320, 180, samples=8, flat_colors=False)\n'
        # A still: 8 frames with nothing animated would be the hint no-animation.
        'bpy.context.scene.frame_end = 1')
    code, text = cli("check")
    check("a studio scene of pbr() materials passes the gate",
          code == 0 and text == "", text.strip().replace("\n", " | "))


def test_kinds():
    new_scene()
    counts = get('result = {kind: len(add(kind, flat("Gray", "#888888"), kind.title()).data'
                 '.vertices) for kind in ("torus", "monkey", "grid")}')
    check("add() knows torus, monkey and grid",
          counts == {"torus": 576, "monkey": 507, "grid": 121}, str(counts))
    code, text = error('add("teapot", None)')
    check("an unknown kind is one line that lists the kinds",
          code == 1 and text.splitlines()[-1] == "ValueError: no kind 'teapot', kinds: plane cube "
          "circle sphere ico cylinder cone torus monkey grid", text.strip().replace("\n", " | "))


def test_text():
    new_scene()
    box = get('title = text("Hello", flat("White", "#ffffff"), "Title", loc=(1, 0, 2), size=2)\n'
              'bpy.context.view_layer.update()\n'
              'corners = [title.matrix_world @ Vector(c) for c in title.bound_box]\n'
              'result = [title.type, title.data.body, title.material_slots[0].material.name] + '
              '[[min(c[i] for c in corners), max(c[i] for c in corners)] for i in range(3)]')
    check("text() makes a 3D text with its material",
          isinstance(box, list) and box[:3] == ["FONT", "Hello", "White"], str(box))
    if isinstance(box, list):
        (x0, x1), (y0, y1), (z0, z1) = box[3:]
        check("it stands up, centered on loc, thin along Y (a camera on -Y reads it)",
              abs((x0 + x1) / 2 - 1) < 0.15 and abs((z0 + z1) / 2 - 2) < 0.15 and
              x1 - x0 > 3 and 1 < z1 - z0 and y1 - y0 < 0.15,
              "x %.2f..%.2f y %.2f..%.2f z %.2f..%.2f" % (x0, x1, y0, y1, z0, z1))
    get('camera((1, -10, 2), (1, 0, 2))\nrender_setup(320, 180)')
    code, text = cli("check")
    check("the gate finds nothing wrong with it", code == 0 and text == "",
          text.strip().replace("\n", " | "))


def test_key():
    new_scene(24)
    height = get('mat = flat("Glow", "#ffaa00", 0)\nob = add("cube", mat, "Move")\n'
                 'key(ob, 1, location=(0, 0, 0)); key(ob, 11, location=(0, 0, 10))\n'
                 'bpy.context.scene.frame_set(3)\nresult = round(ob.location.z, 3)')
    check("key() moves in a straight line by default (Blender 5 makes Bezier keys)",
          height == 2.0, str(height))
    heights = get('moves = {}\n'
                  'for interp in ("LINEAR", "BEZIER", "CONSTANT", "EASE_IN", "EASE_OUT"):\n'
                  '    ob = add("cube", mat, "Move " + interp)\n'
                  '    key(ob, 1, location=(0, 0, 0), interp=interp)\n'
                  '    key(ob, 11, location=(0, 0, 10))\n'
                  '    moves[interp] = ob\n'
                  'bpy.context.scene.frame_set(3)\n'
                  'result = {name: round(ob.location.z, 3) for name, ob in moves.items()}')
    check("interp= sets the curve from that key on: LINEAR, BEZIER, CONSTANT, EASE_IN, EASE_OUT",
          isinstance(heights, dict) and heights["LINEAR"] == 2.0 and heights["CONSTANT"] == 0 and
          0.5 < heights["BEZIER"] < 1.8 and heights["EASE_IN"] < 1.5 and
          heights["EASE_OUT"] > 2.5, str(heights))
    values = get('lamp = light("POINT", "Lamp", 0)\n'
                 'key(lamp, 1, energy=0, color="#000000")\n'
                 'key(lamp, 11, energy=100, color="#ffffff")\n'
                 'cam = camera((0, -5, 0), (0, 0, 0), lens=20)\n'
                 'key(cam, 1, "lens"); key(cam, 11, lens=50)\n'
                 'bpy.context.scene.frame_set(6)\n'
                 'result = [lamp.data.energy, *lamp.data.color, cam.data.lens]')
    check("key() reaches the data of an object (energy, color of a light, lens of a camera)",
          close(values, [50, 0.5, 0.5, 0.5, 35]), str(values))
    values = get('key(mat, 1, "strength"); key(mat, 11, strength=4)\n'
                 'world("#ffffff"); sky = bpy.context.scene.world\n'
                 'key(sky, 1, "color"); key(sky, 11, color="#000000")\n'
                 'bpy.context.scene.frame_set(6)\n'
                 'result = [mat.node_tree.nodes["Emission"].inputs["Strength"].default_value, '
                 'sky.node_tree.nodes["Background"].inputs["Color"].default_value[0]]')
    check("and the inputs of a material and a world (strength, color)",
          close(values, [2, 0.5]), str(values))
    code, text = cli("inspect", "Lamp")
    check("inspect shows the keys on the data of the light",
          code == 0 and "animated data.energy 1-11, data.color 1-11" in text, text.strip())
    code, text = error('key(lamp, 1, "location", interp="wobble")')
    check("an unknown interp is one short line", code == 1 and
          text.splitlines()[-1].startswith("ValueError: no interp 'WOBBLE', use LINEAR"),
          text.strip().replace("\n", " | "))


def test_delete_and_clear():
    new_scene()
    state = get('wood = flat("Wood", "#a0522d")\n'
                'tree = add("cone", wood, "Tree")\n'
                'twin = tree.copy(); twin.name = "Twin"\n'
                'bpy.context.collection.objects.link(twin)\n'
                'add("cube", wood, "Tree Stump"); add("cube", wood, "Rock")\n'
                'count = delete("Tree*")\n'
                'result = [count, sorted(o.name for o in bpy.data.objects), '
                'sorted(m.name for m in bpy.data.meshes), delete(twin)]\n'
                'result.append(sorted(m.name for m in bpy.data.meshes))')
    check("delete(pattern) removes the matching objects and returns the count",
          isinstance(state, list) and state[:2] == [2, ["Rock", "Twin"]], str(state))
    check("their data goes when no object uses it anymore, shared data stays",
          isinstance(state, list) and state[2] == ["Rock", "Tree"] and state[3] == 1 and
          state[4] == ["Rock"], str(state))
    get('ball = add("sphere", toon("Grass", "#00ff00", "#008800"), "Ball")\n'
        'key(ball, 1, "location")\nlight("SUN", "Sun", 3)\ncamera((0, -5, 1), (0, 0, 0))\n'
        'text("Hi", flat("Ink Blue", "#0000ff"), "Hi")\ncut(1, bpy.context.scene.camera)')
    get("clear(10)")
    left = get('result = {kind: len(getattr(bpy.data, kind)) for kind in ("objects", "meshes", '
               '"materials", "lights", "cameras", "curves", "actions")}\n'
               'result["markers"] = len(bpy.context.scene.timeline_markers)\n'
               'result["name"] = toon("Grass", "#00ff00", "#008800").name\n'
               'result["frames"] = bpy.context.scene.frame_end')
    check("clear() removes the data no object uses anymore, so names start clean",
          left == {"objects": 0, "meshes": 0, "materials": 0, "lights": 0, "cameras": 0,
                   "curves": 0, "actions": 0, "markers": 0, "name": "Grass", "frames": 10},
          str(left))
    # Removed one by one, every object costs a look through the whole file: about 1 s here.
    seconds = get('base = add("cube", flat("Gray", "#888888"), "Base")\n'
                  'for i in range(2000):\n'
                  '    bpy.context.collection.objects.link(base.copy())\n'
                  'import time\nstart = time.perf_counter()\nclear()\n'
                  'result = [time.perf_counter() - start, len(bpy.data.objects)]')
    check("clear() of 2000 objects takes a fraction of a second",
          isinstance(seconds, list) and seconds[0] < 0.3 and seconds[1] == 0, str(seconds))


def test_scatter_and_ring():
    new_scene()
    step = ('tree = add("cone", flat("Leaf", "#22aa66"), "Tree", loc=(0, 0, 1), scale=(1, 1, 2))\n'
            'trees = scatter(tree, 12, area=(-10, 10, 0, 20), seed=3)\n'
            'result = [[[round(v, 3) for v in t.location], [round(v, 3) for v in t.scale], '
            'round(t.rotation_euler.z, 3), t.data.name] for t in trees]')
    first = get(step)
    again = get(step)
    names = get('result = sorted(o.name for o in bpy.data.objects)')
    check("scatter() gives ob and count-1 copies named NAME.001 ...",
          names == ["Tree"] + ["Tree.%03d" % i for i in range(1, 12)], str(names))
    ok = isinstance(first, list) and len(first) == 12
    check("at random places inside the area, at the height of ob",
          ok and all(-10 <= p[0][0] <= 10 and 0 <= p[0][1] <= 20 and p[0][2] == 1 for p in first)
          and len({tuple(p[0]) for p in first}) == 12, str(first)[:200])
    check("linked copies with sizes from 0.8 to 1.2 times that of ob, turned at random",
          ok and len({p[3] for p in first}) == 1 and
          all(0.8 <= p[1][0] <= 1.2 and abs(p[1][2] / p[1][0] - 2) < 0.01 for p in first) and
          len({round(p[2], 3) for p in first}) > 6, str(first)[:200])
    check("the same seed gives the same places: the step runs again without a change",
          ok and first == again, "")
    other = get('result = [[round(v, 3) for v in t.location] '
                'for t in scatter(tree, 12, (-10, 10, 0, 20), 4)]')
    check("another seed, other places",
          ok and isinstance(other, list) and other != [p[0] for p in first])

    step = ('post = add("cylinder", flat("Wood", "#a0522d"), "Post", loc=(0, 0, 0.5), '
            'radius=0.2)\nposts = ring(post, 8, 4, center=(1, 2))\n'
            'result = [[round(v, 4) for v in (*p.location, math.degrees(p.rotation_euler.z))] '
            'for p in posts]')
    get(step)
    placed = get(step)
    count = get('result = len([o for o in bpy.data.objects if o.name.startswith("Post")])')
    expected = [[round(1 + 4 * math.cos(a), 4), round(2 + 4 * math.sin(a), 4), 0.5,
                 round(math.degrees(a), 4)] for a in (i * math.pi / 4 for i in range(8))]
    check("ring() places ob and its copies on a circle, turned along it",
          isinstance(placed, list) and all(close(p, e) for p, e in zip(placed, expected)) and
          len(placed) == 8, str(placed)[:200])
    check("and a second run replaces the copies", count == 8, str(count))


def test_parent():
    new_scene()
    state = get('body = add("cube", flat("Red", "#ff0000"), "Body", loc=(2, 1, 1), rot=(0, 0, 45), '
                'scale=(2, 2, 2))\n'
                'hat = add("cone", flat("Red", "#ff0000"), "Hat", loc=(0, 0, 3), rot=(10, 0, 0))\n'
                'bpy.context.view_layer.update()\nbefore = hat.matrix_world.copy()\n'
                'parent(hat, body)\nbpy.context.view_layer.update()\n'
                'after = hat.matrix_world.copy()\n'
                'body.location.x += 1\nbpy.context.view_layer.update()\n'
                'moved = hat.matrix_world.translation.x\n'
                'parent(hat, None)\nbpy.context.view_layer.update()\n'
                'result = [hat.parent is None and body.name, '
                'max(abs(a - b) for r, s in zip(before, after) for a, b in zip(r, s)), moved, '
                'list(hat.matrix_world.translation)]')
    check("parent() keeps the child where it is in the world, under a turned, scaled parent",
          isinstance(state, list) and state[1] < 1e-5, str(state))
    check("the child moves with its parent, and parent(child, None) leaves it there",
          isinstance(state, list) and state[0] == "Body" and abs(state[2] - 1) < 1e-5 and
          close(state[3], (1, 0, 3)), str(state))


def test_render_setup():
    new_scene()
    get('add("sphere", pbr("Ball", "#d04030", 0.3), "Ball", loc=(0, 0, 1))\n'
        'add("plane", pbr("Floor", "#808080", 0.8), "Floor", scale=(10, 10, 1))\n'
        'light("AREA", "Key", 500, loc=(3, -3, 5), target=(0, 0, 0), size=3)\n'
        'camera((0, -6, 2), (0, 0, 1))')
    state = get('engine = render_setup(320, 180, samples=8, engine="CYCLES")\n'
                'cycles = bpy.context.scene.cycles\n'
                'result = [engine, cycles.device, cycles.samples, cycles.use_denoising, '
                'bpy.context.scene.view_settings.view_transform]')
    check("render_setup(engine='CYCLES'): Cycles on the CPU with the samples, denoised",
          state == ["CYCLES", "CPU", 8, True, "Standard"], str(state))
    code, text = cli("look", "cycles.jpg", "--width", "160")
    lit = get('import numpy as np\nresult = float(aif_pixels({!r})[:, :, :3].mean())'.format(
        os.path.abspath("cycles.jpg")))
    check("and look renders with it", code == 0 and text == "cycles.jpg 160x90\n" and
          isinstance(lit, float) and lit > 0.1, "%s, mean %s" % (text.strip(), lit))
    engines = get('result = [render_setup(320, 180, engine="workbench"), render_setup(320, 180, '
                  'engine="EEVEE"), render_setup(320, 180), render_setup(320, 180, engine="AUTO")]')
    # EEVEE is BLENDER_EEVEE_NEXT in Blender 4.2 to 4.5.
    eevee = ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT")
    check("WORKBENCH and EEVEE work too; the default is AUTO (Cycles without a real GPU)",
          engines[0] == "BLENDER_WORKBENCH" and engines[1] in eevee and
          engines[2] == engines[3] and (engines[2] == "CYCLES" or engines[2] in eevee),
          str(engines))
    code, text = error('render_setup(320, 180, engine="luxcore")')
    check("an unknown engine is one short line", code == 1 and text.splitlines()[-1] ==
          "ValueError: no engine 'luxcore', use EEVEE, CYCLES, WORKBENCH or AUTO",
          text.strip().replace("\n", " | "))


def test_camera():
    new_scene()
    get('camera((0, -8, 2), (0, 0, 1), ortho=6)')
    code, text = cli("inspect", "Camera")
    check("camera(ortho=scale) makes an orthographic camera",
          code == 0 and text.startswith("Camera: scene camera ortho 6 at (0, -8, 2)"),
          text.strip().replace("\n", " | "))
    cameras = get('wide = camera((0, -8, 2), (0, 0, 1), name="Wide")\n'
                  'close = camera((2, -3, 1), (0, 0, 1), lens=80, name="Close")\n'
                  'cut(1, wide); cut(12, close); cut(12, close)\nscene = bpy.context.scene\n'
                  'result = []\nfor number in (1, 11, 12, 20):\n'
                  '    scene.frame_set(number)\n    result.append(scene.camera.name)\n'
                  'result.append(len(scene.timeline_markers))\n'
                  'result.append(sorted(o.name for o in bpy.data.objects))')
    check("camera(name=) and cut(frame, cam): the scene camera changes at the cut",
          cameras == ["Wide", "Wide", "Close", "Close", 2,
                      ["Camera", "Camera Target", "Close", "Close Target", "Wide",
                       "Wide Target"]], str(cameras))


def test_smooth():
    new_scene()
    # Corner normals along Z: the flat caps of a cylinder, not bent by smoothing.
    caps = get('def caps(ob):\n'
               '    return sum(abs(abs(n.vector.z) - 1) < 1e-4 for n in ob.data.corner_normals)\n'
               'gray = flat("Gray", "#888888")\n'
               'result = [caps(add("cylinder", gray, "A", vertices=32)), '
               'caps(add("cylinder", gray, "B", vertices=32, smooth=True)), '
               'caps(add("cylinder", gray, "C", vertices=32, smooth=20))]\n'
               'hexagon = add("cylinder", gray, "D", vertices=6, smooth=45)\n'
               'result.append(len({tuple(round(v, 3) for v in n.vector) '
               'for n in hexagon.data.corner_normals}))')
    check("a cylinder is smoothed with its rims kept sharp, smooth=True smooths everything",
          isinstance(caps, list) and caps[:3] == [64, 0, 64], str(caps))
    check("smooth=angle keeps edges sharp that are sharper than the angle (a hexagon prism)",
          isinstance(caps, list) and caps[3] == 8, str(caps))


def test_extras():
    new_scene()
    state = get('ball = add("sphere", flat("Red", "#ff0000"), "Ball", ink_width=0.03)\n'
                'ink(ball, 0.05)\n'
                'result = [[m.name for m in ball.data.materials], '
                '[(m.name, round(m.thickness, 3), m.material_offset) for m in ball.modifiers]]')
    check("ink() again changes the outline, it does not add a second one",
          state == [["Red", "Ink"], [["Ink", 0.05, 1]]], str(state))
    aim = get('spot = light("SPOT", "Spot", 500, loc=(3, -3, 4), target=(0, 1, 0))\n'
              'bpy.context.view_layer.update()\n'
              'shine = spot.matrix_world.to_3x3() @ Vector((0, 0, -1))\n'
              'result = shine.normalized().dot((Vector((0, 1, 0)) - spot.location).normalized())')
    check("light(target=) turns the light to shine at the point",
          isinstance(aim, float) and aim > 0.9999, str(aim))
    mods = get('box = add("cube", flat("Red", "#ff0000"), "Box")\n'
               'modifier(box, "bevel", width=0.05, segments=3)\n'
               'modifier(box, "BEVEL", width=0.1)\n'
               'modifier(box, "ARRAY", count=3, relative_offset_displace=(1.5, 0, 0))\n'
               'bpy.context.view_layer.update()\n'
               'result = [[(m.name, m.type) for m in box.modifiers], '
               'round(box.modifiers["Bevel"].width, 3), box.modifiers["Bevel"].segments, '
               'round(box.dimensions.x, 3)]')
    check("modifier() adds a modifier with settings, again it sets the one it made",
          mods == [[["Bevel", "BEVEL"], ["Array", "ARRAY"]], 0.1, 3, 8.0], str(mods))
    code, text = error('modifier(box, "BEVL")')
    check("an unknown modifier kind is one line with the kinds that come close",
          code == 1 and text.splitlines()[-1] == "ValueError: no modifier kind 'BEVL', close: "
          "BEVEL", text.strip().replace("\n", " | "))


def helpers():
    """The public functions of kit.py and qc.py that the agent's code calls. Those for the
    commands of client.py start with aif_ or qc_."""
    names = set()
    for name in ("kit.py", "qc.py"):
        with open(os.path.join(os.path.dirname(HERE), name), encoding="utf-8") as fh:
            names |= {node.name for node in ast.parse(fh.read()).body
                      if isinstance(node, ast.FunctionDef) and
                      not node.name.startswith(("_", "aif_", "qc_"))}
    return names


def test_reference():
    """Every helper has one entry in the topics of the reference, every entry there exists.
    The core that `help` prints shows only some, test_help.py checks it and the commands."""
    names, ref = helpers(), client.reference()
    listed = {name for name, places in ref.entries.items()
              if places[0][1][0].startswith("  " + name + "(")}
    check("the reference has an entry for every helper and only for those", listed == names,
          "missing %s, unknown %s" % (sorted(names - listed), sorted(listed - names)))
    twice = sorted(name for name in listed if len(ref.entries[name]) > 1)
    check("each helper has one entry only", not twice, " ".join(twice))
    text = "\n".join([ref.core()] + [ref.topic(topic) for topic in ref.topics])
    check("its lines are short", max(len(line) for line in text.splitlines()) <= 96)
    print("reference: core %d characters, %d in all" % (len(ref.core()), len(text)))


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
            for test in (test_colors, test_materials, test_objects, test_pbr, test_kinds,
                         test_text, test_key, test_delete_and_clear, test_scatter_and_ring,
                         test_parent, test_render_setup, test_camera, test_smooth,
                         test_extras):
                test()
        finally:
            os.chdir(HERE)
            stop(process)
            reader.join(10)
        test_output(lines)
    test_reference()
    return finish()


if __name__ == "__main__":
    sys.exit(main())
