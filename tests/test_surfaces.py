"""Tests for the helpers of wave 29: symmetrize, the checks of boolean(), lowpoly, the material
presets (glass, metal, plastic, fabric, skin), cel, wood, marble, rust, decal and
bake_textures.

    python3 tests/test_surfaces.py /path/to/blender       # or a Python with the bpy module

Starts one headless AI-first Blender and drives it through client.py, the way an agent does.
Checked by numbers: vertices and their mirror images, socket values, nodes, pixels of small
renders and of baked files.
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

# The color (linear RGB) in the middle of a small Cycles render of the scene as it is.
PIXEL = '''
import numpy as np
def pixel(path, x=0.5, y=0.5):
    scene = bpy.context.scene
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    image = bpy.data.images.load(path, check_existing=False)
    width, height = image.size
    data = np.empty(width * height * 4, dtype=np.float32)
    image.pixels.foreach_get(data)
    bpy.data.images.remove(image)
    data = data.reshape(height, width, 4)
    return [round(float(c), 3) for c in data[int(y * (height - 1)), int(x * (width - 1)), :3]]
def spread(path):
    scene = bpy.context.scene
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    image = bpy.data.images.load(path, check_existing=False)
    data = np.empty(image.size[0] * image.size[1] * 4, dtype=np.float32)
    image.pixels.foreach_get(data)
    bpy.data.images.remove(image)
    return round(float(data.reshape(-1, 4)[:, :3].mean(axis=1).std()), 4)
'''


def failed(code, needle):
    """The step fails with one line on stderr that holds `needle`: (passed, text)."""
    exit_code, text = error(code)
    last = text.strip().split("\n")[-1]
    return exit_code == 1 and needle in last, last


def test_symmetrize():
    new_scene()
    found = get('from mathutils.kdtree import KDTree\n'
                'm = add("monkey", "#888888", "Head")\n'
                'with edit(m) as bm:\n'
                '    for v in bm.verts:\n'
                '        if v.co.x > 0.3: v.co.z += 0.3\n'
                'symmetrize(m, "X")\n'
                'points = [v.co.copy() for v in m.data.vertices]\n'
                'kd = KDTree(len(points))\n'
                'for i, p in enumerate(points): kd.insert(p, i)\n'
                'kd.balance()\n'
                'result = [round(max(kd.find(Vector((-p.x, p.y, p.z)))[2] for p in points), 6), '
                'round(max(p.z for p in points if p.x < -0.3), 3), '
                'round(max(p.z for p in points if p.x > 0.3), 3)]')
    check("symmetrize: every vertex has its mirror image across X, the + half (raised) copied "
          "onto the - side", isinstance(found, list) and found[0] < 1e-4 and
          found[1] == found[2] and found[1] > 1.1, str(found))
    found = get('b = add("cube", "#888888", "Box")\ndup(b, name="Twin")\n'
                'with edit(b) as bm:\n'
                '    for v in bm.verts:\n'
                '        if v.co.y < 0: v.co.y = -3\n'
                'symmetrize(b, "Y", keep="-")\n'
                'result = [sorted({round(v.co.y, 3) for v in b.data.vertices}), '
                'b.data != bpy.data.objects["Twin"].data, '
                'sorted({round(v.co.y, 3) for v in bpy.data.objects["Twin"].data.vertices})]')
    check("keep='-' on Y: the - side copied over; a mesh another object shared got its own",
          isinstance(found, list) and found[0] == [-3.0, 0.0, 3.0] and found[1] and
          found[2] == [-3.0, 1.0], str(found))
    passed, text = failed('symmetrize("Box", "XY")', "one axis")
    check("two axes: one line", passed, text)


def test_boolean_checks():
    new_scene()
    code, text = cli("run", "-c", 'a = add("cube", "#888888", "A")\n'
                     'boolean(a, add("cube", "#888888", "Big", scale=3))')
    check("boolean: a cutter that covers ob: a warning that nothing of it is left",
          code == 0 and "boolean: nothing of A is left: the cutter Big covers it all" in text,
          text[-300:])
    code, text = cli("run", "-c", 'd = add("cube", "#888888", "D", loc=(5, 0, 0))\n'
                     'boolean(d, add("plane", "#888888", "Sheet", loc=(5, 0, 0.5)))')
    check("a cutter that is not closed: a warning that the result has open edges, and why",
          code == 0 and "the result has 4 open edges, D had 0: the cutter Sheet is not closed"
          in text, text[-300:])
    code, text = cli("run", "-c", 'e = add("cube", "#888888", "E", loc=(10, 0, 0))\n'
                     'boolean(e, add("sphere", "#888888", "Ball", loc=(10, 0, 1)))\n'
                     'boolean(e, "Ball")')
    check("a clean cut, also run again (the modifier there is not counted before): nothing "
          "said", code == 0 and "boolean:" not in text, text[-300:])
    passed, text = failed('f = add("cube", "#888888", "F", loc=(15, 0, 0))\n'
                          'boolean(f, add("cube", "#888888", "G", loc=(15, 0, 0), scale=2), '
                          'apply=True)', "nothing of F is left")
    found = get('result = [len(bpy.data.objects["F"].modifiers), '
                'bpy.data.objects["G"].hide_render, len(bpy.data.objects["F"].data.polygons)]')
    check("apply=True that would leave nothing: an error, and ob, its modifiers and the cutter "
          "as they were", passed and found == [0, False, 6], "{} {}".format(text, found))


def test_lowpoly():
    new_scene()
    found = get('s = add("sphere", "#888888", "Ball")\n'
                'mod = lowpoly(s, faces=80)\nlowpoly(s, faces=80)\n'
                'bpy.context.view_layer.update()\n'
                'shown = s.evaluated_get(bpy.context.evaluated_depsgraph_get()).data\n'
                'result = [len(shown.polygons), all(not p.use_smooth for p in shown.polygons), '
                '[m.type for m in s.modifiers]]')
    check("lowpoly: about 80 faces, each flat; run again: one modifier",
          isinstance(found, list) and 70 <= found[0] <= 90 and found[1] and
          found[2] == ["DECIMATE"], str(found))


def test_presets(work):
    new_scene()
    found = get('def inputs(mat, *names):\n'
                '    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")\n'
                '    return [[round(c, 3) for c in bsdf.inputs[n].default_value] if hasattr('
                'bsdf.inputs[n].default_value, "__len__") else round(bsdf.inputs[n].default_value, '
                '3) for n in names]\n'
                'result = [inputs(glass("Glass", ior=1.5), "Transmission Weight", "IOR", '
                '"Roughness"), inputs(metal("Gold", "gold"), "Base Color", "Metallic"), '
                'inputs(metal("Red metal", "#ff0000"), "Metallic"), '
                'inputs(plastic("Toy", "#2a6fdb", coat=1), "Coat Weight", "Roughness"), '
                'inputs(fabric("Cloth", "#7a3fa0"), "Sheen Weight", "Roughness"), '
                'inputs(skin("Skin"), "Subsurface Weight", "Subsurface Scale")]')
    check("glass, metal (by name or a color), plastic, fabric, skin: the inputs of each look",
          isinstance(found, list) and found[0] == [1.0, 1.5, 0.0] and
          close(found[1][0][:3], [1.0, 0.766, 0.336], 0.01) and found[1][1] == 1.0 and
          found[2] == [1.0] and found[3] == [1.0, 0.35] and found[4] == [1.0, 1.0] and
          found[5] == [1.0, 0.01], str(found))
    passed, text = failed('metal("M", "unobtainium")', "")
    check("a color that is no metal and no color: one line", passed and "unobtainium" in text,
          text)
    found = get(PIXEL + 'clear()\n'
                'add("cube", flat("Red", "#ff0000"), "Wall", loc=(0, 4, 0), scale=(6, 0.1, 6))\n'
                'ball = add("sphere", glass("Clear"), "Ball", scale=1.2)\n'
                'camera((0, -6, 0), (0, 0, 0), lens=60)\n'
                'render_setup(48, 48, samples=8, engine="CYCLES")\n'
                'seen = pixel({!r})\n'
                'ball.data.materials.clear()\n'
                'ball.data.materials.append(plastic("White", "#ffffff"))\n'
                'world("#ffffff", 1)\n'
                'solid = pixel({!r})\n'
                'result = [seen, solid]'.format(os.path.join(work, "glass.png"),
                                                os.path.join(work, "plastic.png")))
    check("a Cycles render: the red wall shows through the glass ball, not through plastic",
          isinstance(found, list) and found[0][0] > 2 * max(found[0][1:]) and
          found[1][1] > 0.3 * found[1][0], str(found))


def test_cel():
    new_scene()
    found = get('m = add("monkey", "#ffffff", "Mono")\ncel(m, "#f0a030")\ncel(m, "#f0a030")\n'
                'mat = m.data.materials[0]\n'
                'result = [[x.name for x in m.data.materials], [x.type for x in m.modifiers], '
                'sorted({n.type for n in mat.node_tree.nodes})]')
    check("cel: the toon material 'Cel Name' and an ink outline; run again: one of each",
          isinstance(found, list) and found[0] == ["Cel Mono", "Ink"] and
          found[1] == ["SOLIDIFY"] and "SHADERTORGB" in found[2], str(found))
    found = get('cel("Mono", "#f0a030", outline=0)\nm = bpy.data.objects["Mono"]\n'
                'result = [[x.name for x in m.data.materials], len(m.modifiers)]')
    check("outline=0: no outline", found == [["Cel Mono"], 0], str(found))


def test_patterns(work):
    new_scene()
    found = get('mat = pbr("Oak", "#ffffff")\nwood(mat)\nwood(mat)\n'
                'tree = mat.node_tree\n'
                'wave = next(n for n in tree.nodes if n.type == "TEX_WAVE")\n'
                'result = [len(tree.nodes), wave.wave_type, wave.rings_direction]')
    check("wood: rings of a wave along X into the color; run again: no more nodes",
          isinstance(found, list) and found[1:] == ["RINGS", "X"], str(found))
    count = found[0] if isinstance(found, list) else None
    found = get('mat = bpy.data.materials["Oak"]\nn = len(mat.node_tree.nodes)\nwood(mat)\n'
                'result = len(mat.node_tree.nodes) - n')
    check("again: the same count of nodes", found == 0, str(found))
    found = get('mat = pbr("Stone", "#ffffff")\nmarble(mat, veins=0)\n'
                'wave = next(n for n in mat.node_tree.nodes if n.type == "TEX_WAVE")\n'
                'ramp = next(n for n in mat.node_tree.nodes if n.type == "VALTORGB")\n'
                'result = [wave.wave_type, [round(e.position, 3) for e in '
                'ramp.color_ramp.elements]]')
    check("marble: bent bands; veins 0: thin (the ramp from dark to the stone in 0.015)",
          isinstance(found, list) and found[0] == "BANDS" and close(found[1], [0, 0.015]),
          str(found))
    found = get('mat = bpy.data.materials["Oak"]\nrust(mat, 0.5)\nrust(mat, 0.7)\n'
                'tree = mat.node_tree\n'
                'bsdf = next(n for n in tree.nodes if n.type == "BSDF_PRINCIPLED")\n'
                'mixes = [n for n in tree.nodes if n.type == "MIX"]\n'
                'color = bsdf.inputs["Base Color"].links[0].from_node\n'
                'first = next(s for s in color.inputs if s.enabled and '
                's.identifier == "A_Color")\n'
                'result = [len(mixes), color.type, first.links[0].from_node.type, '
                'bsdf.inputs["Roughness"].links[0].from_node.type]')
    check("rust over wood: a mix of the wood and rust in the color and the roughness; run "
          "again: still two mixes", found == [2, "MIX", "VALTORGB", "MIX"], str(found))
    found = get('mat = bpy.data.materials["Oak"]\nrust(mat, 0)\n'
                'tree = mat.node_tree\n'
                'bsdf = next(n for n in tree.nodes if n.type == "BSDF_PRINCIPLED")\n'
                'result = [len([n for n in tree.nodes if n.type == "MIX"]), '
                'bsdf.inputs["Base Color"].links[0].from_node.type, '
                'bsdf.inputs["Roughness"].is_linked, '
                'round(bsdf.inputs["Roughness"].default_value, 3), len(tree.nodes)]')
    check("rust(mat, 0): the rust gone, the wood and the roughness as they were",
          isinstance(found, list) and found[:4] == [0, "VALTORGB", False, 0.5] and
          found[4] == count, "{} {}".format(found, count))
    found = get(PIXEL + 'clear()\n'
                'mat = pbr("Oak", "#ffffff")\nwood(mat)\n'
                'add("cube", mat, "Block", scale=2)\n'
                'camera((0, -7, 0), (0, 0, 0), lens=80)\n'
                'light("SUN", "Sun", 3, rot=(60, 0, 20))\n'
                'render_setup(48, 48, samples=4, engine="CYCLES")\n'
                'result = spread({!r})'.format(os.path.join(work, "wood.png")))
    check("a render of the wood: light and dark rings (the brightness varies)",
          isinstance(found, float) and found > 0.03, str(found))


def test_decal(work):
    new_scene()
    path = os.path.join(work, "sticker.png")
    found = get('import numpy as np\n'
                'image = bpy.data.images.new("sticker", 64, 32, alpha=True)\n'
                'pixels = np.zeros((32, 64, 4), dtype=np.float32)\n'
                'pixels[:, :, 0] = 1\npixels[8:24, 16:48, 3] = 1\n'
                'image.pixels.foreach_set(pixels.ravel())\n'
                'image.filepath_raw = {!r}\nimage.file_format = "PNG"\nimage.save()\n'
                'bpy.data.images.remove(image)\n'
                'wall = add("cube", "#dddddd", "Wall", loc=(0, 3, 1.5), scale=(4, 0.1, 1.5))\n'
                'd = decal(wall, {!r}, (0.5, 2, 1.2), size=1.0)\n'
                'decal(wall, {!r}, (0.5, 2, 1.2), size=1.0)\n'
                'bpy.context.view_layer.update()\n'
                'd = bpy.data.objects["Decal"]\n'
                'm = d.matrix_world\n'
                'tree = d.active_material.node_tree\n'
                'bsdf = next(n for n in tree.nodes if n.type == "BSDF_PRINCIPLED")\n'
                'result = [[round(c, 4) for c in m.translation], '
                '[round(c, 3) for c in (m.to_3x3() @ Vector((0, 0, 1))).normalized()], '
                '[round(c, 3) for c in (m.to_3x3() @ Vector((0, 1, 0))).normalized()], '
                '[round(c, 3) for c in d.dimensions], d.parent.name, d.visible_shadow, '
                'bsdf.inputs["Alpha"].is_linked, '
                'sorted(o.name for o in bpy.data.objects)]'.format(path, path, path))
    check("decal: on the wall's face nearest the point, 0.5 mm in front of it, facing out, "
          "the picture's top up, 1 x 0.5 m as the picture is", isinstance(found, list) and
          close(found[0], [0.5, 2.8995, 1.2], 1e-4) and close(found[1], [0, -1, 0]) and
          close(found[2], [0, 0, 1]) and close(found[3], [1, 0.5, 0]), str(found))
    check("a child of the wall, no shadow, its alpha used; run again: replaced",
          isinstance(found, list) and found[4:7] == ["Wall", False, True] and
          found[7] == ["Decal", "Wall"], str(found))


def test_bake(work):
    new_scene()
    found = get('import numpy as np\n'
                'ob = add("cube", pbr("Blue", "#336699", roughness=0.7), "Crate")\n'
                'render_setup(64, 64, engine="EEVEE")\n'
                'paths = bake_textures(ob, folder={!r}, size=64)\n'
                'image = bpy.data.images.load(paths["color"], check_existing=False)\n'
                'pixels = np.empty(64 * 64 * 4, dtype=np.float32)\n'
                'image.pixels.foreach_get(pixels)\n'
                'size = list(image.size)\n'
                'bpy.data.images.remove(image)\n'
                'pixels = pixels.reshape(-1, 4)\n'
                'inside = pixels[pixels[:, 3] > 0.5][:, :3]\n'
                'baked = bpy.data.materials["Crate baked"]\n'
                'result = [sorted(paths), all(os.path.isfile(p) for p in paths.values()), size, '
                '[round(float(c), 2) for c in np.median(inside, axis=0)], '
                'sorted(n.type for n in baked.node_tree.nodes), '
                'bpy.context.scene.render.engine, len(ob.data.uv_layers)]'.format(
                    os.path.join(work, "textures")))
    check("bake_textures: color, roughness and normal files of 64 pixels, the color that of "
          "the material (#336699)", isinstance(found, list) and
          found[0] == ["color", "normal", "roughness"] and found[1] and found[2] == [64, 64] and
          close(found[3], [0.2, 0.4, 0.6], 0.03), str(found))
    check("the material 'Crate baked' of the files; the engine as it was",
          isinstance(found, list) and found[4] == ["BSDF_PRINCIPLED", "NORMAL_MAP",
                                                   "OUTPUT_MATERIAL", "TEX_IMAGE", "TEX_IMAGE",
                                                   "TEX_IMAGE"] and
          found[5] in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT") and found[6] == 1, str(found))
    passed, text = failed('bake_textures("Crate", kinds=("shine",))', "kinds are")
    check("a kind that is none: one line", passed, text)


def test_help():
    for topic, names in (("surfaces", ("wood", "marble", "rust", "decal", "bake_textures")),
                         ("materials", ("glass", "metal", "plastic", "fabric", "skin", "cel")),
                         ("detail", ("lowpoly", "symmetrize"))):
        code, text = cli("help", topic)
        check("help {:s}: an entry for each helper".format(topic), code == 0 and all(
            "\n  {:s}(".format(name) in text for name in names), text[:200])
    code, text = cli("help")
    check("the core lists the topic surfaces", code == 0 and "surfaces" in set(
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
            for test in (test_symmetrize, test_boolean_checks, test_lowpoly, test_cel,
                         test_help):
                test()
            for test in (test_presets, test_patterns, test_decal, test_bake):
                test(work)
        finally:
            os.chdir(HERE)
            stop(process)
            reader.join(10)
        test_output(lines)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
