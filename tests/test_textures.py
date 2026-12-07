"""Tests for textures and world light (wave 7): texture(), the patterns, hdri(), sky() and the
quality check no-uv.

    python3 tests/test_textures.py /path/to/blender       # or a Python with the bpy module

Starts one headless Blender and drives it through client.py, the way an agent does. Pictures
are rendered small with Cycles (fast without a GPU) and judged by numbers: which colors show,
how much the picture varies, how bright it is.
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import blender_path, check, finish, start, stop  # noqa: E402
from test_helpers import get, new_scene  # noqa: E402
from test_qc import cli  # noqa: E402

# A camera looking down at a plane that fills the picture, Cycles at a few samples.
STAGE = '''
add("plane", pbr("Ground", "#808080"), "Ground", size=2)
camera((0, 0, 3), (0, 0, 0), lens=50)
light("SUN", "Sun", 3)
render_setup(64, 64, engine="CYCLES", samples=4)
'''

# Render the scene and measure the picture: [mean RGB, spread, share of red, share of blue].
SHOT = '''
import numpy as np
path = os.path.join(os.getcwd(), "shot.png")
bpy.context.scene.render.filepath = path
bpy.ops.render.render(write_still=True)
px = aif_pixels(path)[:, :, :3]
red = float((px[:, :, 0] > px[:, :, 2] + 0.2).mean())
blue = float((px[:, :, 2] > px[:, :, 0] + 0.2).mean())
result = [px.mean(axis=(0, 1)).tolist(), float(px.std()), red, blue]
'''

# An image file of the agent: left half red, right half blue.
IMAGE = '''
import numpy as np
image = bpy.data.images.new("made", 16, 16)
data = np.zeros((16, 16, 4), dtype=np.float32)
data[:, :8] = (1, 0, 0, 1)
data[:, 8:] = (0, 0, 1, 1)
image.pixels.foreach_set(data.ravel())
image.filepath_raw = os.path.join(os.getcwd(), "halves.png")
image.file_format = 'PNG'
image.save()
bpy.data.images.remove(image)
'''


def shot():
    return get(SHOT)


def nodes_of(material):
    return get("result = sorted(n.type for n in bpy.data.materials[{!r}].node_tree.nodes)".format(
        material))


def gate():
    code, text = cli("check")
    return code, sorted(line.split(":")[0] for line in text.splitlines() if line.strip())


def test_texture():
    new_scene()
    get(STAGE + IMAGE)
    flat = shot()
    get('texture(bpy.data.objects["Ground"], "halves.png")')
    seen = shot()
    check("texture(): the image file shows on the plane, red on one side, blue on the other",
          isinstance(seen, list) and seen[2] > 0.2 and seen[3] > 0.2 and
          isinstance(flat, list) and flat[2] < 0.05, "flat {!r}, textured {!r}".format(flat, seen))
    kinds = nodes_of("Ground")
    get('texture("Ground", "halves.png")')
    check("texture() again into the same input replaces the image node, none stacks up",
          kinds == nodes_of("Ground") and kinds.count("TEX_IMAGE") == 1, str(kinds))
    found = get('mat = texture("Wood", "halves.png")\n'
                'tex = next(n for n in mat.node_tree.nodes if n.type == "TEX_IMAGE")\n'
                'result = [mat.name, tex.outputs["Color"].links[0].to_socket.name]')
    check("texture() with a new name makes a pbr() material, the image in its Base Color",
          found == ["Wood", "Base Color"], str(found))
    found = get('mat = texture("Wood", "halves.png", kind="roughness")\n'
                'tex = next(n for n in mat.node_tree.nodes if n.type == "TEX_IMAGE" and '
                'n.outputs["Color"].links[0].to_socket.name == "Roughness")\n'
                'result = tex.image.colorspace_settings.name')
    check("kind='roughness': read as data (Non-Color), into Roughness, the color stays",
          found == "Non-Color" and nodes_of("Wood").count("TEX_IMAGE") == 2, str(found))
    found = get('mat = texture("Wood", "halves.png", kind="normal")\n'
                'nm = next(n for n in mat.node_tree.nodes if n.type == "NORMAL_MAP")\n'
                'result = [nm.inputs["Color"].links[0].from_node.type, '
                'nm.outputs["Normal"].links[0].to_socket.name]')
    check("kind='normal': through a Normal Map node into Normal",
          found == ["TEX_IMAGE", "Normal"], str(found))
    found = get('result = list(bpy.data.materials["Ground"].diffuse_color)[:3]')
    check("the material's display color is the image's middle color, for look --fast",
          isinstance(found, list) and found[0] > 0.1 and found[2] > 0.1 and found[1] < 0.05,
          str(found))
    code, text = cli("run", "--quiet", "-c", 'texture("Ground", "halvs.png")')
    check("a missing file: one line, the names that come close",
          code == 1 and "no image file halvs.png, close: halves.png" in text, text.strip()[-120:])
    found = get('toon("Paint", "#ffffff", "#808080")\nmat = texture("Paint", "halves.png")\n'
                'out = next(n for n in mat.node_tree.nodes if n.type == "EMISSION")\n'
                'result = out.inputs["Color"].links[0].from_node.type')
    check("into a toon() material: the image is its lit color, the shading stays (a Multiply)",
          found == "MIX", str(found))


def test_patterns():
    new_scene()
    get(STAGE)
    flat = shot()
    spreads = {}
    for call in ('noise("Ground", scale=8)', 'voronoi("Ground", scale=6)',
                 'checker("Ground", scale=4)', 'bricks("Ground", scale=3)',
                 'stripes("Ground", scale=4, axis="X")'):
        found = get(call + "\n" + SHOT)
        spreads[call.split("(")[0]] = round(found[1], 3) if isinstance(found, list) else found
    check("every pattern varies the picture of a flat plane",
          isinstance(flat, list) and all(isinstance(v, float) and v > flat[1] + 0.02
                                         for v in spreads.values()),
          "flat {:.3f}, {!r}".format(flat[1] if isinstance(flat, list) else -1, spreads))
    kinds = nodes_of("Ground")
    get('stripes("Ground", scale=4, axis="X")')
    check("a pattern again into the same input replaces the one before",
          kinds == nodes_of("Ground"), str(kinds))
    found = get('mat = noise("Ground", into="roughness", colors=(0.2, 0.8))\n'
                'bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")\n'
                'result = [bsdf.inputs["Roughness"].is_linked, bsdf.inputs["Base Color"].is_linked]')
    check("into='roughness' with numbers: Roughness gets the pattern, the color keeps its own",
          found == [True, True], str(found))
    found = get('mat = bricks("Ground", into="bump")\n'
                'bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")\n'
                'result = bsdf.inputs["Normal"].links[0].from_node.type')
    check("into='bump': through a Bump node into Normal", found == "BUMP", str(found))
    code, text = cli("run", "--quiet", "-c", 'noise("Ground", into="shine")')
    check("an input a texture can not go to: one line with those it can",
          code == 1 and "no input 'shine' for a texture, use: color roughness" in text,
          text.strip()[-120:])


def test_world():
    new_scene()
    get('add("sphere", pbr("Ball", "#b0b0b0", 0.4), "Ball")\n'
        'camera((0, -6, 1), (0, 0, 0), lens=50)\n'
        'render_setup(64, 64, engine="CYCLES", samples=4)')
    dark = shot()
    found = get('world_ = hdri("studio", strength=1.0, rot=30)\n'
                'env = next(n for n in world_.node_tree.nodes if n.type == "TEX_ENVIRONMENT")\n'
                'result = [os.path.basename(env.image.filepath), os.path.isfile(env.image.filepath)]')
    lit = shot()
    check("hdri('studio'): the world is an HDRI that ships with Blender, its file is there",
          found == ["studio.exr", True], str(found))
    check("and it lights the sphere: the picture is far from black and not white",
          isinstance(lit, list) and isinstance(dark, list) and
          0.08 < sum(lit[0]) / 3 < 0.9 and sum(lit[0]) > sum(dark[0]) + 0.1,
          "without {!r}, with {!r}".format(dark and dark[0], lit and lit[0]))
    check("the quality gate finds no missing light", "W no-light" not in gate()[1], str(gate()))
    code, text = cli("run", "--quiet", "-c", 'hdri("beach")')
    check("an HDRI that is not there: one line with those there are",
          code == 1 and "no HDRI 'beach'" in text and "studio" in text, text.strip()[-150:])
    found = get('world_ = sky(elevation=40, rotation=90)\n'
                'node = next(n for n in world_.node_tree.nodes if n.type == "TEX_SKY")\n'
                'result = [node.sky_type, round(math.degrees(node.sun_elevation))]')
    day = shot()
    check("sky(): a physical sky with its sun at 40 degrees",
          isinstance(found, list) and found[1] == 40 and found[0] in
          ("MULTIPLE_SCATTERING", "NISHITA"), str(found))
    check("it lights the scene by day: not black, not blown out",
          isinstance(day, list) and 0.08 < sum(day[0]) / 3 < 0.95, str(day and day[0]))


def test_no_uv():
    new_scene()
    get(STAGE + IMAGE)
    get('mesh("Sheet", [(-1, -1, 0.01), (1, -1, 0.01), (1, 1, 0.01), (-1, 1, 0.01)], '
        '[(0, 1, 2, 3)])\n'
        'bpy.data.objects["Sheet"].data.materials.append(texture("Poster", "halves.png"))')
    check("an image read through a UV map the mesh does not have: W no-uv",
          gate() == (0, ["W no-uv"]), str(gate()))
    get('uv(bpy.data.objects["Sheet"])')
    check("after uv(ob): nothing", gate() == (0, []), str(gate()))
    get('bpy.data.objects["Sheet"].data.uv_layers.remove(bpy.data.objects["Sheet"].data.uv_layers[0])\n'
        'texture("Poster", "halves.png", projection="BOX")')
    check("projection='BOX' needs no UV map: nothing", gate() == (0, []), str(gate()))


def test_help():
    code, text = cli("help", "textures")
    check("help textures: an entry for each texture helper",
          code == 0 and all("\n  {:s}(".format(name) in text for name in (
              "texture", "noise", "voronoi", "checker", "bricks", "stripes")), text[:200])
    code, text = cli("help", "light")
    check("help light: hdri() and sky()", code == 0 and "\n  hdri(" in text and "\n  sky(" in text,
          text[:200])


def main():
    blender = blender_path()
    with tempfile.TemporaryDirectory() as directory:
        os.chmod(directory, 0o700)
        os.environ.update(BLENDER_AI_FIRST_DIR=directory, BLENDER_AI_FIRST_PORT="0")
        process, _session = start(blender, directory)
        work = os.path.join(directory, "work")
        os.makedirs(work)
        os.chdir(work)
        try:
            for test in (test_texture, test_patterns, test_world, test_no_uv, test_help):
                test()
        finally:
            os.chdir(HERE)
            stop(process)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
