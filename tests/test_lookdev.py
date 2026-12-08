"""Tests for the helpers of wave 30: kelvin and colors by temperature, palette, nodes from text,
texture_set, the checks albedo, uv-stretch and no-bloom, lights(ratio=), time_of_day and fog.

    python3 tests/test_lookdev.py /path/to/blender       # or a Python with the bpy module

Starts one headless AI-first Blender and drives it through client.py, the way an agent does.
Checked by numbers: colors, links between nodes, the light's energies, the sun's angles, the
fog's box and density, pixels of small renders.
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import blender_path, check, finish, start, stop  # noqa: E402
from test_helpers import error, get, new_scene  # noqa: E402
from test_kit import collect, test_output  # noqa: E402
from test_qc import cli, gate  # noqa: E402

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
'''

# Small maps of a texture set, named as ambientCG and Poly Haven name them.
MAPS = '''
import os, numpy as np
folder = os.path.abspath("maps")
os.makedirs(folder, exist_ok=True)
for name in os.listdir(folder):
    os.remove(os.path.join(folder, name))
def png(name, value, size=8):
    img = bpy.data.images.new("map", size, size)
    px = np.ones((size, size, 4), np.float32)
    px[:, :, :3] = value
    img.pixels.foreach_set(px.ravel())
    img.filepath_raw = os.path.join(folder, name)
    img.file_format = 'PNG'
    img.save()
    bpy.data.images.remove(img)
for name, value in (("Rock051_1K_Color.png", 0.5), ("Rock051_2K_Color.png", 0.6),
                    ("Rock051_2K_Roughness.png", 0.7), ("Rock051_2K_NormalDX.png", (0.5, 0.5, 1)),
                    ("Rock051_2K_NormalGL.png", (0.5, 0.5, 1)),
                    ("Rock051_2K_Displacement.png", 0.5),
                    ("Rock051_2K_AmbientOcclusion.png", 0.9), ("Rock051.png", 0.3),
                    ("tile_diff_2k.png", 0.4), ("tile_rough_2k.png", 0.2),
                    ("tile_disp_2k.png", 0.5), ("Other_Color.png", 0.1)):
    png(name, value)
'''


def failed(code, needle):
    """The step fails with one line on stderr that holds `needle`: (passed, text)."""
    exit_code, text = error(code)
    last = text.strip().split("\n")[-1]
    return exit_code == 1 and needle in last, last


def test_kelvin():
    new_scene()
    found = get('result = [kelvin(k) for k in (1900, 2700, 6500, 10000)]')
    rgb = [[int(h[i:i + 2], 16) for i in (1, 3, 5)] for h in found] if isinstance(
        found, list) else []
    check("kelvin: a candle and a bulb are warm (red over green over blue), 6500 K nearly "
          "white, 10000 K blue", len(rgb) == 4 and rgb[0][0] > rgb[0][1] > rgb[0][2] and
          rgb[1][0] > rgb[1][1] > rgb[1][2] and min(rgb[2]) >= 240 and rgb[3][2] > rgb[3][0],
          str(found))
    found = get('l = light("POINT", "Bulb", 100, color=2700)\n'
                'a, b = col("2700K"), col(kelvin(2700))\n'
                'result = [max(abs(x - y) for x, y in zip(a, b)), list(col(2700)) == '
                'list(a), [round(c, 3) for c in l.data.color]]')
    check("col('2700K'), col(2700) and the color of kelvin(2700) are one color; a light takes "
          "color=2700", isinstance(found, list) and found[0] < 0.01 and found[1] and
          found[2][0] == 1.0 and found[2][0] > found[2][1] > found[2][2], str(found))
    passed, text = failed('kelvin(500)', "1000 to 40000")
    check("a temperature out of range: one line", passed, text)
    passed, text = failed('col("3200 kelvins")', "3200K")
    check("a color that is none: the line names the forms, '3200K' among them", passed, text)


def test_palette():
    found = get('result = [palette("warm", 5), palette("gray", 3), palette("pastel", 8)]')
    check("palette: n colors as #rrggbb, all different", isinstance(found, list) and
          [len(p) for p in found] == [5, 3, 8] and all(
              len(set(p)) == len(p) and all(c.startswith("#") and len(c) == 7 for c in p)
              for p in found), str(found))
    found = get('def lum(h):\n'
                '    r, g, b = col(h)\n'
                '    return 0.2126 * r + 0.7152 * g + 0.0722 * b\n'
                'warm = palette("warm", 5)\n'
                'shades = palette("#3366cc", 5, "shades")\n'
                'K = col.__globals__\n'
                'def hue(h):\n'
                '    import math\n'
                '    L, a, b = K["_oklab"](col(h))\n'
                '    return math.degrees(math.atan2(b, a)) % 360\n'
                'comp = palette("#3366cc", 2, "complementary")\n'
                'tri = palette("#3366cc", 3, "triadic")\n'
                'result = [[round(lum(c), 3) for c in warm], [round(lum(c), 3) for c in shades], '
                'round((hue(comp[1]) - hue(comp[0])) % 360), '
                '[round((hue(c) - hue(tri[0])) % 360) for c in tri], comp[0], '
                'all(col(c)[0] > col(c)[2] for c in warm)]')
    check("warm: dark to light, red over blue; shades: light to dark; complementary: the hue "
          "turned 180 degrees, triadic 120 and 240; the first color the one given",
          isinstance(found, list) and found[0] == sorted(found[0]) and
          found[1] == sorted(found[1], reverse=True) and abs(found[2] - 180) <= 3 and
          [abs(a - b) <= 3 for a, b in zip(found[3], (0, 120, 240))] == [True] * 3 and
          found[4] == "#3366cc" and found[5], str(found))
    passed, text = failed('palette("boring")', "warm")
    check("a palette that is none: one line with the names", passed, text)
    passed, text = failed('palette("#3366cc", 4, "tetradic")', "analogous")
    check("a harmony that is none: one line with the names", passed, text)


def test_nodes():
    new_scene()
    found = get('made = nodes("Rock", """\n'
                'coords = Coords()\n'
                'noise = Noise(coords.Object, Scale=4, Detail=8)\n'
                'ramp = ColorRamp(noise.Fac, stops=[(0.4, "#202020"), (0.6, "#e0e0e0")])\n'
                'rough = Math(noise.Fac, 0.5, operation="multiply")\n'
                'bsdf = Principled(Base_Color=ramp, Roughness=rough, Metallic=0.0)\n'
                'Output(bsdf)\n'
                '""")\n'
                'tree = bpy.data.materials["Rock"].node_tree\n'
                'ramp = made["ramp"].color_ramp.elements\n'
                'result = [sorted(made), sorted((l.from_node.name, l.to_node.name, '
                'l.to_socket.identifier) for l in tree.links), made["noise"].inputs["Scale"]'
                '.default_value, made["rough"].operation, [round(e.position, 2) for e in ramp], '
                '[n.location.x for n in (made["coords"], made["noise"], made["ramp"], '
                'made["bsdf"])], len(tree.nodes)]')
    check("nodes: a material from text, nodes named and linked as written, settings and stops "
          "set, laid out left to right", isinstance(found, list) and
          found[0] == ["bsdf", "coords", "noise", "ramp", "rough"] and
          found[1] == sorted([["coords", "noise", "Vector"], ["noise", "ramp", "Fac"],
                              ["noise", "rough", "Value"], ["ramp", "bsdf", "Base Color"],
                              ["rough", "bsdf", "Roughness"],
                              ["bsdf", "Material Output", "Surface"]]) and
          found[2] == 4.0 and found[3] == "MULTIPLY" and found[4] == [0.4, 0.6] and
          found[5] == sorted(found[5]) and len(set(found[5])) == 4 and found[6] == 6, str(found))
    found = get('nodes("Rock", "bsdf = Principled(Base_Color=\\"#ff0000\\")\\nOutput(bsdf)")\n'
                'm = bpy.data.materials["Rock"]\n'
                'result = [len(m.node_tree.nodes), [round(c, 3) for c in m.diffuse_color]]')
    check("again: the tree built anew; the color shown by look --fast is the base color",
          found == [2, [1.0, 0.0, 0.0, 1.0]], str(found))
    found = get('made = nodes("Doc", \'n = Noise(Scale=4); r = ColorRamp(n.Fac, stops=[(0.4, '
                '"#222"), (0.6, "#ddd")])\\nb = Principled(Base_Color=r, Roughness=0.5); '
                'Output(b)\')\n'
                'result = [sorted(made), len(bpy.data.materials["Doc"].node_tree.links)]')
    check("the example of help nodes works: two statements a line", found == [
        ["b", "n", "r"], 3], str(found))
    found = get('made = nodes("Gray", \'m = Mix(data_type="RGBA", A=0.2, B=3200, Factor=0.5)\\n'
                'r = ColorRamp(stops=[(0, 0.1), (1, 0.9)])\')\n'
                'a = [s for s in made["m"].inputs if s.enabled and s.identifier == "A_Color"][0]\n'
                'b = [s for s in made["m"].inputs if s.enabled and s.identifier == "B_Color"][0]\n'
                'e = made["r"].color_ramp.elements\n'
                'result = [[round(c, 3) for c in a.default_value], b.default_value[0] == 1.0 and '
                'b.default_value[0] > b.default_value[2], [round(x.color[0], 3) for x in e]]')
    check("a number into a color is a gray as it is, 1000 and up a temperature; Color Ramp "
          "stops of numbers too", found == [[0.2, 0.2, 0.2, 1.0], True, [0.1, 0.9]], str(found))
    found = get('nodes(bpy.context.scene.world, """\n'
                'sky = Sky()\n'
                'bg = Background(sky, Strength=0.5)\n'
                'Output(bg)\n"""\n)\n'
                'tree = bpy.context.scene.world.node_tree\n'
                'result = sorted(n.bl_idname for n in tree.nodes)')
    check("a world: its Output is the World Output", found == [
        "ShaderNodeBackground", "ShaderNodeOutputWorld", "ShaderNodeTexSky"], str(found))
    found = get('g = bpy.data.node_groups.new("Lift", "GeometryNodeTree")\n'
                'g.interface.new_socket("Geometry", in_out="INPUT", '
                'socket_type="NodeSocketGeometry")\n'
                'g.interface.new_socket("Geometry", in_out="OUTPUT", '
                'socket_type="NodeSocketGeometry")\n'
                'nodes(g, "inp = Input()\\nmove = Transform(inp, Translation=(0, 0, 1))\\n'
                'Output(move)")\n'
                'result = sorted((l.from_node.bl_idname, l.to_node.bl_idname) for l in g.links)')
    check("a geometry node group: Transform is the geometry node, Input and Output the group's",
          found == [["GeometryNodeTransform", "NodeGroupOutput"],
                    ["NodeGroupInput", "GeometryNodeTransform"]], str(found))
    for code, needle, what in (
            ('nodes("Bad", "x = Nois(Scale=1)")', "close: noise", "a type that is none: close "
             "names"),
            ('nodes("Bad", "x = Noise(Scal=1)")', "it has: Vector, Scale",
             "an input that is none: the inputs it has"),
            ('nodes("Bad", "a = Noise()\\nb = Math(a.Colr)")', "line 2", "an output that is "
             "none: its line"),
            ('nodes("Bad", "b = Principled()\\nm = Math(b)")', "a shader", "a shader into a "
             "number: said"),
            ('nodes("Bad", "x = Noise(Scale=c)")', "no node 'c' above", "a node not made yet"),
            ('nodes("Bad", "\\nx = Noise(")', "line 2", "a syntax error: its line"),
            ('nodes("Bad", "x = Math(operation=\\"multiplyy\\")")', "close: MULTIPLY",
             "a setting that is none: close values")):
        passed, text = failed(code, needle)
        check("nodes: " + what, passed, text)


def test_texture_set():
    new_scene()
    get(MAPS)
    code, text = cli("run", "-c", 'result = texture_set("RockMat", "maps/Rock051")')
    found = get('tree = bpy.data.materials["RockMat"].node_tree\n'
                'result = sorted(os.path.basename(n.image.filepath) for n in tree.nodes '
                'if n.type == "TEX_IMAGE")')
    check("texture_set by the start of the names: the 2K color over the 1K, roughness, the "
          "OpenGL normal over the DirectX one; height left out (the normal map has the relief)",
          found == ["Rock051_2K_Color.png", "Rock051_2K_NormalGL.png",
                    "Rock051_2K_Roughness.png"], str(found))
    check("it says what it left out and why: ao, the 1K color, the DirectX normal, the height, "
          "the unknown file", code == 0 and all(name in text for name in (
              "AmbientOcclusion.png (ambient occlusion", "Rock051_1K_Color.png (another color",
              "NormalDX.png (another normal", "Displacement.png (the normal map",
              "Rock051.png (unknown")) and "Other_Color" not in text, text.strip())
    found = get('import contextlib, io\n'
                'os.remove(os.path.join(folder, "Rock051_2K_NormalGL.png"))\n'
                'with contextlib.redirect_stdout(io.StringIO()):\n'
                '    texture_set("RockMat", "maps/Rock051_2K")\n'
                'tree = bpy.data.materials["RockMat"].node_tree\n'
                'nm = next(n for n in tree.nodes if n.type == "NORMAL_MAP")\n'
                'join = nm.inputs["Color"].links[0].from_node\n'
                'flip = join.inputs[1].links[0].from_node\n'
                'split = flip.inputs[1].links[0].from_node\n'
                'image = split.inputs[0].links[0].from_node\n'
                'result = [join.bl_idname, flip.operation, flip.inputs[0].default_value, '
                'split.bl_idname, os.path.basename(image.image.filepath), '
                'image.image.colorspace_settings.name]')
    check("a DirectX normal map only: its green turned over (1 - G) on the way to the Normal "
          "Map node, the image read as data", found == [
              "ShaderNodeCombineColor", "SUBTRACT", 1.0, "ShaderNodeSeparateColor",
              "Rock051_2K_NormalDX.png", "Non-Color"], str(found))
    found = get('with contextlib.redirect_stdout(io.StringIO()):\n'
                '    paths = texture_set("Tile", "maps/tile")\n'
                'tree = bpy.data.materials["Tile"].node_tree\n'
                'result = [sorted(paths), sorted(n.bl_idname for n in tree.nodes '
                'if n.bl_idname in ("ShaderNodeBump", "ShaderNodeNormalMap"))]')
    check("Poly Haven names (diff, rough, disp): color, roughness and the height as a bump",
          found == [["bump", "color", "roughness"], ["ShaderNodeBump"]], str(found))
    passed, text = failed('texture_set("Tile", "maps/Nothing")', "no image files")
    check("a set that is not there: one line", passed, text)


def test_checks():
    new_scene()
    get('camera((0, -9, 3), (0, 0, 0.5))\n'
        'add("plane", pbr("Floor", "#808080"), "Floor", size=20)\n'
        'add("cube", pbr("Snow", "#ffffff"), "Snowbox", loc=(-2, 0, 0.5), size=1)\n'
        'add("cube", pbr("Coal", "#000000"), "Coalbox", loc=(0, 0, 0.5), size=1)\n'
        'add("cube", glass("Pane"), "Glassbox", loc=(2, 0, 0.5), size=1)\n'
        'lights("studio")\n'
        'render_setup(engine="CYCLES", width=64, height=36, samples=4)')
    code, text = cli("check")
    albedo = next((line for line in text.splitlines() if line.startswith("W albedo")), "")
    check("albedo: the white and the black named, the glass and the gray floor not",
          "Snow 1.00" in albedo and "Coal 0.000" in albedo and "Pane" not in albedo and
          "Floor" not in albedo and "#f0f0f0" in albedo, text.strip())
    get('pbr("Snow", "#f0f0f0")\npbr("Coal", "#2a2a2a")\nmetal("Coal", "#1a1a1a")')
    code, text = cli("check")
    check("an off-white is fine, a dark metal is not", "Snow" not in text and
          "Coal 0.01 metal" in text, text.strip())
    get('metal("Coal", "iron")\n'
        'add("sphere", pbr("Neon", "#ff00ff", emission="#ff00ff", strength=10), "Lamp", '
        'loc=(0, 2, 1), radius=0.5)')
    code, findings = gate()
    code, text = cli("check")
    check("no-bloom: a glow ten times white and no bloom, post(bloom=1) named",
          "W no-bloom" in findings and "Neon (10)" in text and "post(bloom=1)" in text,
          text.strip())
    get('post(bloom=1)')
    code, findings = gate()
    check("with a bloom: nothing said", "W no-bloom" not in findings and
          "W albedo" not in findings, str(findings))
    get('post()\ndelete("Lamp")\n'
        'import os\n'
        'img = bpy.data.images.new("Grid", 32, 32)\n'
        'img.filepath_raw = os.path.abspath("grid.png")\n'
        'img.file_format = "PNG"\n'
        'img.save()\n'
        'add("plane", texture("Poster", "grid.png"), "Poster", loc=(0, 3, 2), rot=(90, 0, 0), '
        'scale=(3, 1, 1))')
    code, text = cli("check")
    check("uv-stretch: a plane scaled 3:1 with a square image on its UV map, named, the fix "
          "named", "W uv-stretch" in text and "Poster 100%" in text and "uv(" in text,
          text.strip())
    get('bpy.data.objects["Poster"].scale = (1, 1, 1)')
    code, findings = gate()
    check("unscaled: nothing said", "W uv-stretch" not in findings, str(findings))
    get('bpy.data.objects["Poster"].data.uv_layers.active.data.foreach_set("uv", '
        '[0.0] * 2 * len(bpy.data.objects["Poster"].data.loops))')
    code, findings = gate()
    check("a UV map with no room (all at one point): said", "W uv-stretch" in findings,
          str(findings))


def test_lights_ratio():
    new_scene()
    found = get('add("cube", pbr("Box", "#808080"), "Box")\n'
                'camera((0, -6, 2), (0, 0, 0))\n'
                'made = lights("studio", ratio=4)\n'
                'e = {l.name: l.data.energy for l in made}\n'
                'again = lights("studio")\n'
                'f = {l.name: l.data.energy for l in again}\n'
                'result = [round(e["Key"] / e["Fill"], 3), round(f["Key"] / f["Fill"], 3), '
                'round(e["Rim"] / e["Key"], 3)]')
    check("lights(ratio=4): the key four times the fill, the rim as before; no ratio: the "
          "style's own", found == [4.0, round(1 / 0.35, 3), 0.6], str(found))
    passed, text = failed('lights("studio", ratio=0.5)', "1 or more")
    check("a ratio under 1: one line", passed, text)
    passed, text = failed('lights("night", ratio=2)', "no fill")
    check("a style without a fill light: one line", passed, text)


def test_time_of_day():
    new_scene()
    found = get('days = {d: [time_of_day(h, day=d) for h in (6, 9, 12, 15, 18)] '
                'for d in (80, 172)}\n'
                'result = [days[80], days[172], time_of_day(12, latitude=0, day=80), '
                'time_of_day(12, latitude=-33, day=172)]')
    if isinstance(found, list):
        spring, summer, equator, south = found
    check("time_of_day: at the equinox the sun rises in the east at 6 and sets in the west at "
          "18, south at noon, 42 degrees high at 48 north; higher in summer; overhead at the "
          "equator; north at noon in the south", isinstance(found, list) and
          abs(spring[0][0]) < 1 and abs(spring[0][1] - 90) < 1 and abs(spring[4][1] - 270) < 1 and
          abs(spring[2][0] - 42) < 0.5 and spring[2][1] == 180 and
          summer[2][0] > 65 and summer[0][0] > 10 and
          spring[1][1] < 180 < spring[3][1] and equator[0] > 89 and south[1] in (0, 360),
          str(found))
    found = get('time_of_day(10)\n'
                'a = sorted(n.bl_idname for n in bpy.context.scene.world.node_tree.nodes)\n'
                'night = time_of_day(23)\n'
                'tree = bpy.context.scene.world.node_tree\n'
                'result = [a, sorted(n.bl_idname for n in tree.nodes), night[0] < -6, '
                'max(bpy.context.scene.world.color) < 0.05]')
    check("by day a physical sky, after dusk a dark blue world without one",
          isinstance(found, list) and "ShaderNodeTexSky" in found[0] and
          found[1] == ["ShaderNodeBackground", "ShaderNodeOutputWorld"] and found[2] and
          found[3], str(found))
    passed, text = failed('time_of_day(25)', "0 to 24")
    check("an hour that is none: one line", passed, text)


def test_fog(work):
    new_scene()
    get(PIXEL)
    found = get('import os\n'
                'add("plane", pbr("Ground", "#808080"), "Ground", size=40)\n'
                'add("cube", pbr("Wall", "#c02020"), "Wall", loc=(0, 12, 2), scale=(4, 0.2, 2))\n'
                'camera((0, -6, 2), (0, 12, 2))\n'
                'world("#ffffff", 1.0)\n'
                'render_setup(engine="CYCLES", width=32, height=18, samples=8)\n'
                'clear_ = pixel(os.path.abspath("clear.png"))\n'
                'box = fog(6)\n'
                'foggy = pixel(os.path.abspath("fog.png"))\n'
                'lo = [min((box.matrix_world @ v.co)[i] for v in box.data.vertices) '
                'for i in range(3)]\n'
                'hi = [max((box.matrix_world @ v.co)[i] for v in box.data.vertices) '
                'for i in range(3)]\n'
                'vol = box.active_material.node_tree.nodes["Principled Volume"]\n'
                'result = [clear_, foggy, lo, hi, round(vol.inputs["Density"].default_value, 4), '
                'box.display_type, col.__globals__["_has_surface"](box)]')
    ok = isinstance(found, list)
    check("fog(6): the red wall 18 m away fades to the gray of the fog",
          ok and found[0][0] > 2 * found[0][1] and found[1][0] < 1.2 * found[1][1],
          str(found[:2]) if ok else str(found))
    check("its box holds the scene and the camera (-6 m), its density 3 / 6 per meter; it "
          "draws as a wire, frame() leaves it out", ok and found[2][1] < -6 and
          found[3][1] > 12 and found[2][2] <= 0 and found[3][2] > 2 and
          abs(found[4] - 2.9957 / 6) < 1e-3 and found[5] == "WIRE" and found[6] is False,
          str(found[2:]) if ok else str(found))
    code, text = cli("check")
    check("check says nothing of the fog box (no camera inside, no size outlier)",
          "Fog" not in text, text.strip())
    found = get('fog(30, height=1.0)\n'
                'box = bpy.data.objects["Fog"]\n'
                'zs = sorted({round((box.matrix_world @ v.co).z, 3) for v in box.data.vertices})\n'
                'n = len([o for o in bpy.data.objects if o.name.startswith("Fog")])\n'
                'fog(None)\n'
                'result = [zs, n, "Fog" in bpy.data.objects]')
    check("height=1: a layer from the ground 1 m up; again: one box; fog(None): gone",
          found == [[0.0, 1.0], 1, False], str(found))


def test_help():
    for topic, names in (("light", ("time_of_day", "fog", "kelvin")),
                         ("textures", ("texture_set",)),
                         ("surfaces", ("palette",)), ("nodes", ("nodes",))):
        code, text = cli("help", topic)
        check("help {:s}: an entry for each helper".format(topic), code == 0 and all(
            "\n  {:s}(".format(name) in text for name in names), text[:200])
    code, text = cli("help", "lights")
    check("help lights shows ratio", code == 0 and "ratio" in text, text[:200])
    code, text = cli("help")
    check("the core lists the topic nodes", code == 0 and "nodes" in set(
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
            for test in (test_kelvin, test_palette, test_nodes, test_texture_set, test_checks,
                         test_lights_ratio, test_time_of_day, test_help):
                test()
            test_fog(work)
        finally:
            os.chdir(HERE)
            stop(process)
            reader.join(10)
        test_output(lines)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
