"""Tests for compositing (wave 13): post().

    python3 tests/test_compositing.py /path/to/blender       # or a Python with the bpy module

Starts one headless Blender and drives it through client.py, the way an agent does. A glowing
ball on a dark ground is rendered small with Cycles; each effect is judged by numbers of the
picture: the glow beside the ball, the corners, the spread of a flat area.
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import blender_path, check, finish, start, stop  # noqa: E402
from test_helpers import get, new_scene  # noqa: E402
from test_qc import cli  # noqa: E402

SCENE = '''
add("plane", flat("Back", "#808080"), "Back", loc=(0, 3, 0), rot=(90, 0, 0), size=20)
add("sphere", pbr("Lamp", "#ffffff", emission="#ffffff", strength=30), "Lamp", radius=0.4)
camera((0, -5, 0), (0, 0, 0))
light("SUN", "Sun", 2, rot=(80, 0, 0))
render_setup(64, 64, samples=4, engine="CYCLES")
film(denoise=False)
'''

# Numbers of the picture: [beside the ball, corners, middle, spread of a flat part].
MEASURE = '''
import numpy as np
path = os.path.join(os.getcwd(), "post.png")
scene = bpy.context.scene
scene.render.filepath = path
bpy.ops.render.render(write_still=True)
px = aif_pixels(path)[:, :, :3]
flat = px[48:60, 4:16]
result = [round(float(px[26:38, 14:22].mean()), 3),
          round(float(np.concatenate([px[:5, :5], px[:5, -5:], px[-5:, :5], px[-5:, -5:]]).mean()), 3),
          round(float(px[30:34, 30:34].mean()), 3), round(float(flat.std()), 4)]
'''


# The effects in the tree from left to right: node groups by their group, Blender 5.2's Glare
# node for the Bloom group it lacks by its label.
STEPS = ('result = [n.node_tree.name if n.bl_idname == "CompositorNodeGroup" else n.label '
         'for n in sorted(tree.nodes, key=lambda n: n.location.x) '
         'if n.bl_idname in ("CompositorNodeGroup", "CompositorNodeGlare")]')

# How many effects the scene has: compositor effects of Blender 5.3, else its node group.
EFFECTS = ('scene = bpy.context.scene\n'
           'effects = list(scene.compositor_effects) if hasattr(scene, "compositor_effects") '
           'else [g for g in [scene.compositing_node_group] if g]\n')


def measure():
    return get(MEASURE)


def test_post():
    new_scene()
    get(SCENE)
    plain = measure()
    tree = get('tree = post(bloom=1.5)\n' + STEPS)
    glow = measure()
    check("post(bloom=): a Bloom node group in a compositor effect of the scene",
          tree == ["Bloom"], str(tree))
    check("and the ball glows: the picture beside it is much brighter",
          isinstance(plain, list) and isinstance(glow, list) and glow[0] > plain[0] + 0.1,
          "beside the ball {} -> {}".format(plain and plain[0], glow and glow[0]))
    get('post(vignette=1)')
    dark = measure()
    check("post(vignette=1): the corners get darker, the middle stays",
          isinstance(dark, list) and dark[1] < plain[1] * 0.8 and abs(dark[2] - plain[2]) < 0.1,
          "corners {} -> {}, middle {} -> {}".format(plain[1], dark and dark[1], plain[2],
                                                    dark and dark[2]))
    get('post(grain=1)')
    grainy = measure()
    check("post(grain=1): a flat part of the picture gets grain",
          isinstance(grainy, list) and grainy[3] > plain[3] + 0.005,
          "spread {} -> {}".format(plain[3], grainy and grainy[3]))
    tree = get('tree = post(bloom=1, contrast=0.3, vignette=0.5, grain=0.2, aberration=0.3)\n' +
               STEPS)
    check("several effects in one chain, in the order they work",
          tree == ["Bloom", "Chromatic Aberration", "Tune Image", "Vignette", "Film Grain"],
          str(tree))
    found = get(EFFECTS + 'result = [len(effects), '
                'len([g for g in bpy.data.node_groups if g.name.startswith("AI Post")])]')
    check("post() again sets the effects anew: one effect, one tree", found == [1, 1], str(found))
    get('post()')
    back = measure()
    found = get(EFFECTS + 'result = len(effects)')
    check("post() with nothing: no effect, the picture as it was",
          found == 0 and isinstance(back, list) and abs(back[0] - plain[0]) < 0.03 and
          abs(back[1] - plain[1]) < 0.03, "{} effects, {} vs {}".format(found, back, plain))
    get('post(bloom=1.5)')
    code, text = cli("still", "out/glow.png")
    found = get('px = aif_pixels(os.path.abspath("out/glow.png"))[:, :, :3]\n'
                'result = round(float(px[26:38, 14:22].mean()), 3)')
    check("still renders with the effects too", code == 0 and isinstance(found, float) and
          found > plain[0] + 0.1, "beside the ball {}".format(found))
    effects = get('result = hasattr(bpy.context.scene, "compositor_effects")')
    get('post()\nown = bpy.data.node_groups.new("Mine", "CompositorNodeTree")\nscene = '
        'bpy.context.scene\n' + ('scene.compositor_effects.new(name="Mine").node_group = own'
                                 if effects else 'scene.compositing_node_group = own'))
    code, text = cli("run", "--quiet", "-c", "post(vignette=1)")
    if effects:
        found = get('result = [e.node_group.name for e in bpy.context.scene.compositor_effects]')
        check("Blender 5.3: post() adds its effect after one of the scene's own",
              code == 0 and found == ["Mine", "AI Post"], "{} {}".format(code, found))
        get('post()\nscene = bpy.context.scene\nscene.compositor_effects.remove('
            'scene.compositor_effects["Mine"])')
    else:
        found = get('result = bpy.context.scene.compositing_node_group.name')
        check("Blender 5.2: post() does not replace the scene's own node group, says how",
              code == 1 and "'Mine'" in text and "compositing_node_group = None" in text and
              found == "Mine", text.strip())
        get('bpy.context.scene.compositing_node_group = None')


# Before Blender 5: the nodes post() puts into the scene's own compositing tree, left to right.
NODES = ('tree = bpy.context.scene.node_tree\n'
         'result = [n.label for n in sorted(tree.nodes, key=lambda n: n.location.x) '
         'if n.name.startswith("AI Post")]')


def test_post_before_5():
    """Blender 4.2 to 4.5 have no compositor effects and no node group of the scene: post()
    puts its nodes into the scene's compositing tree there. Judged by the picture as in 5."""
    new_scene()
    get(SCENE)
    plain = measure()
    get('post(bloom=1.5)')
    glow = measure()
    check("before Blender 5, post(bloom=): the ball glows, the picture beside it is brighter",
          isinstance(plain, list) and isinstance(glow, list) and glow[0] > plain[0] + 0.05,
          "beside the ball {} -> {}".format(plain and plain[0], glow and glow[0]))
    get('post(vignette=1)')
    dark = measure()
    check("post(vignette=1): the corners get darker, the middle stays",
          isinstance(dark, list) and dark[1] < plain[1] * 0.8 and abs(dark[2] - plain[2]) < 0.1,
          "corners {} -> {}, middle {} -> {}".format(plain[1], dark and dark[1], plain[2],
                                                    dark and dark[2]))
    get('post(contrast=1)')
    strong = measure()
    check("post(contrast=1): the gray around the ball moves away from the middle gray",
          isinstance(strong, list) and abs(strong[0] - 0.5) > abs(plain[0] - 0.5) + 0.02,
          "beside the ball {} -> {}".format(plain[0], strong and strong[0]))
    code, text = cli("run", "-c", "post(bloom=1, contrast=0.3, vignette=0.5, grain=0.2, "
                     "aberration=0.3)")
    check("grain is the one effect it has not: one line says so, the rest is set",
          code == 0 and "post(): no grain before Blender 5, the rest is set" in text, text)
    nodes = get(NODES)
    check("several effects in one chain, in the order they work",
          nodes == ["Bloom", "Aberration", "Contrast", "Vignette Mask", "Vignette Blur",
                    "Vignette"], str(nodes))
    get('post(bloom=1)')
    nodes = get(NODES)
    check("post() again sets the effects anew", nodes == ["Bloom"], str(nodes))
    get('post()')
    back = measure()
    nodes = get(NODES)
    check("post() with nothing: no effect, the picture as it was",
          nodes == [] and isinstance(back, list) and abs(back[0] - plain[0]) < 0.03 and
          abs(back[1] - plain[1]) < 0.03, "{} vs {}".format(back, plain))
    get('post(bloom=1.5)')
    code, text = cli("still", "out/glow.png")
    found = get('px = aif_pixels(os.path.abspath("out/glow.png"))[:, :, :3]\n'
                'result = round(float(px[26:38, 14:22].mean()), 3)')
    check("still renders with the effects too", code == 0 and isinstance(found, float) and
          found > plain[0] + 0.05, "beside the ball {}".format(found))
    get('post()')


def test_help():
    code, text = cli("help", "compositing")
    check("help compositing: post()", code == 0 and "\n  post(" in text, text[:200])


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
            post = test_post if get("result = bpy.app.version >= (5, 0, 0)") else \
                test_post_before_5
            for test in (post, test_help):
                test()
        finally:
            os.chdir(HERE)
            stop(process)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
