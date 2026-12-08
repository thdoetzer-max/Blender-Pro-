"""Tests for wave 36, simulations and Geometry Nodes: grass(), hair(), soft(), shatter(),
simulate (--detach, --apply), check's E sim-explodes and E fell-through, nodes_text(),
geonodes(), nodes() with a node inside another's arguments, along(), the recipes fence, chain
and lamps.

    python3 tests/test_sims.py /path/to/blender       # or a Python with the bpy module

Starts one headless AI-first Blender and drives it through client.py, the way an agent does.
Checked by numbers: copies and where they stand, strands, how far bodies fall and squash, the
volume of the pieces, which frames check names, what a node tree reads back as.
"""
import os
import re
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import blender_path, check, finish, start, stop  # noqa: E402
from test_helpers import get, new_scene  # noqa: E402
from test_kit import collect, test_output  # noqa: E402
from test_qc import cli  # noqa: E402
from test_shots import failed  # noqa: E402

GROUND = '''
light("SUN", "Sun", 3, rot=(50, 0, 30))
ground = add("plane", pbr("Ground", "#7a7a7a"), "Ground", size=10)
camera((0, -9, 3), (0, 0, 0.5))
'''

COPIES = '''
def copies(holder):
    dg = bpy.context.evaluated_depsgraph_get()
    ob = bpy.data.objects[holder].evaluated_get(dg)
    return [i for i in dg.object_instances if i.is_instance and i.parent and
            i.parent.original.name == holder], ob
'''


def test_nodes_text():
    new_scene()
    found = get('''
made = nodes("Wood", """
noise = Noise(Scale=4)
r = ColorRamp(noise.Fac, stops=[(0.4, "#222222"), (0.6, "#dddddd")])
b = Principled(Base_Color=r, Roughness=0.3, Metallic=1)
Output(b)
""")
text = nodes_text("Wood")
nodes("Copy", text)
def shape(name):
    tree = bpy.data.materials[name].node_tree
    kinds = sorted(n.bl_idname for n in tree.nodes)
    links = sorted((l.from_node.bl_idname, l.from_socket.name, l.to_node.bl_idname,
                    l.to_socket.name) for l in tree.links)
    b = next(n for n in tree.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled")
    ramp = next(n for n in tree.nodes if n.bl_idname == "ShaderNodeValToRGB")
    return [kinds, links, round(b.inputs["Roughness"].default_value, 3),
            [round(e.position, 3) for e in ramp.color_ramp.elements],
            [round(c, 3) for c in ramp.color_ramp.elements[1].color]]
result = [text, shape("Wood") == shape("Copy"), shape("Copy")]''')
    ok = isinstance(found, list)
    check("nodes_text: a line a node, settings that differ only, links by name", ok and
          found[0].split("\n")[0] == "noise = Noise(Scale=4)" and "Roughness=0.3" in found[0]
          and "Metallic=1" in found[0] and "Base_Color=r" in found[0] and
          "Specular" not in found[0], str(found)[:600])
    check("read back and built again: the same nodes, links, values and ramp", ok and
          found[1] is True, str(found)[:600])
    found = get('''
made = nodes("Nest", 'Output(Principled(Base_Color=Noise(Scale=3).Color, Roughness=0.2))')
tree = bpy.data.materials["Nest"].node_tree
result = [sorted(made), sorted(n.bl_idname for n in tree.nodes),
          sorted((l.from_socket.name, l.to_socket.name) for l in tree.links)]''')
    check("nodes: a node inside another's arguments is made first, unnamed", found == [
        [], ["ShaderNodeBsdfPrincipled", "ShaderNodeOutputMaterial", "ShaderNodeTexNoise"],
        [["BSDF", "Surface"], ["Color", "Base Color"]]], str(found))
    passed, text = failed('nodes_text("Nothing")', "no node group, material or object")
    check("nodes_text of a name that is nothing: one line", passed, text)


def test_geonodes():
    new_scene()
    found = get(GROUND + COPIES + '''
rock = add("ico", pbr("Rock", "#777777"), "Rock", loc=(0, 0, -5), radius=0.2)
made = geonodes(ground, """
i = Input()
p = DistributePointsOnFaces(i, Density=2, Seed=3)
o = ObjectInfo(Object="Rock")
c = InstanceOnPoints(p, Instance=o.Geometry)
j = JoinGeometry(Geometry=[i, c])
Output(j)
""", name="Rocks")
n = len(copies("Ground")[0])
text = nodes_text(ground)
other = add("plane", pbr("Other", "#7a7a7a"), "Other", loc=(20, 0, 0), size=10)
geonodes(other, text, name="Rocks")
result = [sorted(made), n, len(copies("Other")[0]), text]''')
    ok = isinstance(found, list)
    check("geonodes: a modifier from text, Input is the object, an object input by name: "
          "about 2 rocks a square meter on 100", ok and found[0] == ["c", "i", "j", "o", "p"]
          and 150 <= found[1] <= 250, str(found)[:400])
    check("nodes_text of an object: its Geometry Nodes; built on another, the same rocks",
          ok and "ObjectInfo(Object='Rock')" in found[3] and "Density=2" in found[3] and
          found[2] == found[1], str(found)[:600])
    passed, text = failed('geonodes(ground, "i = Input()\\nOutput(Nope(i))")', "no node type")
    check("geonodes with a node that does not exist: the line and the close ones", passed, text)


def test_along():
    new_scene()
    found = get(GROUND + COPIES + '''
line = curve("Line", [(-4, 0, 0), (0, 0, 0), (4, 0, 0)], smooth=False)
post = add("cube", pbr("Wood", "#7a5233"), "Post", loc=(9, 9, 3), size=1, scale=(0.1, 0.2, 1))
holder = along(post, line, count=5, base=True)
dg = bpy.context.evaluated_depsgraph_get()
ev = holder.evaluated_get(dg)
points = [ev.matrix_world @ v.co for v in ev.data.vertices]
xs = sorted({round(p.x, 2) for p in points})
result = [holder.name, len(points) // 8, round(min(p.z for p in points), 3),
          round(max(p.z for p in points), 3), xs[0], xs[-1], post.hide_render,
          line.hide_render, len(holder.material_slots)]''')
    ok = isinstance(found, list)
    check("along count=5: five copies from end to end, their bottoms on the line (base), "
          "the size of ob", ok and found[0] == "Post along Line" and found[1] == 5 and
          abs(found[2]) < 1e-3 and abs(found[3] - 1.0) < 1e-3 and
          abs(found[4] + 4.05) < 0.02 and abs(found[5] - 4.05) < 0.02, str(found))
    check("ob and a path without thickness hidden; the copies have ob's material", ok and
          found[6] is True and found[7] is True and found[8] == 1, str(found))
    found = get('''
arc = curve("Arc", [(0, 0, 0), (3, 3, 0), (6, 0, 0)])
stick = add("cube", pbr("Wood", "#7a5233"), "Stick", loc=(0, 0, 0), size=1,
            scale=(1, 0.1, 0.1))
holder = along(stick, arc, spacing=0.5)
dg = bpy.context.evaluated_depsgraph_get()
ev = holder.evaluated_get(dg)
count = len(ev.data.vertices) // 8
pts = [ev.matrix_world @ v.co for v in ev.data.vertices[:8]]
first = max(pts, key=lambda p: p.x) - min(pts, key=lambda p: p.x)
result = [count, round(first.z, 3), round(abs(first.y) / max(1e-6, abs(first.x)), 2)]''')
    check("along spacing=0.5: one each half meter; align: the first turned up the arc, flat",
          isinstance(found, list) and 15 <= found[0] <= 22 and abs(found[1]) < 0.15 and
          0.5 < found[2] < 2.0, str(found))
    passed, text = failed('along("Post", "Ground")', "not a curve")
    check("along a mesh: one line, it needs a curve", passed, text)


def test_grass_hair():
    new_scene()
    found = get(GROUND + '''
blades = grass(ground, height=0.2, density=50, seed=1)
box = add("cube", pbr("Box", "#888888"), "Box", loc=(20, 0, 1), size=2)
on_box = grass(box, density=100)
dg = bpy.context.evaluated_depsgraph_get()
tops = [i.matrix_world.translation.z for i in dg.object_instances
        if i.is_instance and i.parent and i.parent.original.name == "Box"]
result = [blades, on_box, len(tops), round(min(tops), 3) if tops else None,
          bpy.data.objects["Ground Blade"].hide_render]''')
    ok = isinstance(found, list)
    check("grass: density a square meter on the faces that face up (100 m2: 5000 blades; "
          "a box of 2 m: its top only)", ok and found[0] == 5000 and found[1] == 400 and
          300 <= found[2] <= 500 and abs(found[3] - 2.0) < 1e-3 and found[4] is True,
          str(found))
    found = get('''
ball = add("sphere", pbr("Fur", "#c08040"), "Ball", loc=(0, 0, 1), radius=0.5)
s = hair(ball, length=0.08, count=300, color="#6b4a2a", above=1.0, curl=0.5, clump=0.3)
dg = bpy.context.evaluated_depsgraph_get()
ev = ball.evaluated_get(dg)
system = ev.particle_systems[0]
roots = [p.hair_keys[0].co_object(ev, ball.modifiers[-1], p) for p in system.particles]
tips = [p.hair_keys[-1].co_object(ev, ball.modifiers[-1], p) for p in system.particles]
length = sum((t - r).length for r, t in zip(roots, tips)) / len(roots)
result = [s.type, len(system.particles), round(min(r.z for r in roots), 3),
          round(length, 3), s.kink, ball.material_slots[-1].material.name]''')
    ok = isinstance(found, list)
    check("hair: 300 strands 8 cm long, only above z 1 (the top half), curled, its material",
          ok and found[0] == "HAIR" and found[1] == 300 and found[2] >= -0.02 and
          abs(found[3] - 0.08) < 0.01 and found[4] == "CURL" and found[5] == "Ball Hair",
          str(found))
    passed, text = failed('hair("Ball", above=5)', "no point of Ball is above")
    check("hair above everything: one line, how high it reaches", passed, text)
    passed, text = failed('grass(bpy.data.objects["Camera"])', "grass grows on a mesh")
    check("grass on a camera: one line", passed, text)


def test_soft_shatter():
    new_scene(48)
    found = get(GROUND + '''
collider(ground)
jelly = add("sphere", pbr("Jelly", "#40a060"), "Jelly", loc=(-2, 0, 1.5), radius=0.5)
soft(jelly, stiffness=0.4)
block = add("cube", pbr("Glass", "#9090c0"), "Block", loc=(2, 0, 1.5), size=1)
volume = 1.0
pieces = shatter(block, pieces=10, seed=2, when=12)
import bmesh
def closed(ob):
    made = bmesh.new()
    made.from_mesh(ob.data)
    ok = all(e.is_manifold for e in made.edges)
    size = made.calc_volume()
    made.free()
    return ok, abs(size)
shapes = [closed(p) for p in pieces]
bake()
s = bpy.context.scene
def jelly_at(frame):
    s.frame_set(frame)
    ev = jelly.evaluated_get(bpy.context.evaluated_depsgraph_get())
    zs = [(ev.matrix_world @ v.co).z for v in ev.data.vertices]
    return round(min(zs), 3), round(max(zs) - min(zs), 3)
heights = [jelly_at(f) for f in range(1, 49)]
def middles(frame):
    s.frame_set(frame)
    return [p.matrix_world.translation.copy() for p in pieces]
a, b, c = middles(1), middles(11), middles(48)
result = [len(pieces), all(ok for ok, _ in shapes), round(sum(v for _, v in shapes), 3),
          max((x - y).length for x, y in zip(a, b)), max(x.z - y.z for x, y in zip(a, c)),
          min(h for _, h in heights), heights[-1][1], min(z for z, _ in heights),
          block.hide_render, s.rigidbody_world.point_cache.is_baked]''')
    ok = isinstance(found, list)
    check("shatter: 10 closed pieces whose volumes add up to the block's", ok and
          found[0] == 10 and found[1] is True and abs(found[2] - 1.0) < 0.01, str(found))
    check("shatter when=12: the pieces hold still till then, fall after; the block hidden",
          ok and found[3] < 0.06 and found[4] > 0.2 and found[8] is True and found[9] is True,
          str(found))
    check("soft: the ball squashes where it lands, springs back, stays on the ground", ok and
          found[5] < 0.95 and found[6] > 0.95 and found[7] > -0.05, str(found))
    code, text = cli("check")
    check("check of a soft body and pieces that fell well: no sim-explodes, no fell-through; "
          "pieces of one block touching along their cuts are no intersect",
          "sim-explodes" not in text and "fell-through" not in text and
          not re.search(r"Block Piece \d+ and Block Piece", text), text.strip())
    found = get('''
pieces = shatter("Block", pieces=6, seed=1, glue=20)
glue = [o for o in bpy.data.objects if o.get("aif_glue_of") == "Block"]
result = [len(pieces), len([o for o in bpy.data.objects if o.get("aif_piece_of") == "Block"]),
          len(glue) > 0, all(g.rigid_body_constraint.use_breaking and
                             g.rigid_body_constraint.breaking_threshold == 20 for g in glue)]''')
    check("shatter again with glue: the old pieces gone, breakable joints between neighbours",
          found == [6, 6, True, True], str(found))
    passed, text = failed('soft("Jelly", stiffness=2)', "stiffness and damping 0 to 1")
    check("soft too stiff: one line", passed, text)


def test_sim_checks():
    new_scene(72)
    found = get('''
ground = add("plane", pbr("Ground", "#7a7a7a"), "Ground", size=10)
rigid(ground, "PASSIVE", shape="MESH")
ball = add("sphere", pbr("Ball", "#c04040"), "Ball", loc=(0, 0, 12), radius=0.05)
rigid(ball, "ACTIVE", shape="SPHERE")
ball.rigid_body.collision_margin = 0.0
w = bpy.context.scene.rigidbody_world
w.substeps_per_frame = 1
w.solver_iterations = 1
camera((0, -14, 4), (0, 0, 3))
light("SUN", "Sun", 3, rot=(50, 0, 30))
bake()
result = [r for r in _aif["_qc36_sims"](bpy.context.scene)]''')
    check("a small fast ball through a thin plane, one step a frame: E fell-through, where, "
          "the fix", isinstance(found, list) and len(found) == 1 and found[0][:2] == [
              "E", "fell-through"] and "Ball goes through Ground at frame" in found[0][2] and
          "substeps_per_frame = 20" in found[0][2], str(found))
    found = get('''
w.substeps_per_frame = 20
ball.rigid_body.collision_shape = 'SPHERE'
ball.scale = (6, 6, 6)
bake()
result = _aif["_qc36_sims"](bpy.context.scene)''')
    check("finer steps and a bigger ball: it stays on the plane, nothing found", found == [],
          str(found))
    found = get('''
ball.scale = (1, 1, 1)
ball.location = (0, 0, 2)
ball.rigid_body.kinematic = True
ball.keyframe_insert("location", frame=1)
ball.location = (6, 0, 2)
ball.keyframe_insert("location", frame=2)
ball.rigid_body.keyframe_insert("kinematic", frame=2)
ball.rigid_body.kinematic = False
ball.rigid_body.keyframe_insert("kinematic", frame=3)
bake()
result = _aif["_qc36_sims"](bpy.context.scene)''')
    check("a body thrown at 140 m/s: E sim-explodes with its speed and frame",
          isinstance(found, list) and any(f[:2] == ["E", "sim-explodes"] and
                                          "Ball: it moves" in f[2] for f in found), str(found))


def test_simulate(work):
    new_scene(24)
    get(GROUND + '''
collider(ground)
ball = add("sphere", pbr("Ball", "#c04040"), "Ball", loc=(0, 0, 3), radius=0.4)
rigid(ball, shape="SPHERE")''')
    code, text = cli("simulate")
    check("simulate: bake() as a command, what it baked", code == 0 and text.startswith(
        "1 simulations baked over frames 1-24 in "), text.strip())
    get('bpy.ops.ptcache.free_bake_all()')
    code, text = cli("simulate", "--detach")
    check("simulate --detach: a job in the background, what to do then", code == 0 and
          text.startswith("bake-1: 1 simulations over frames 1-24 baked in the background") and
          "wait bake-1 and simulate --apply" in text, text.strip())
    code, text = cli("wait", "bake-1")
    check("wait bake-1: done, simulate --apply loads it", code == 0 and
          "bake-1: done, 1 simulations over 24 frames in" in text and "simulate --apply" in text,
          text.strip())
    found = get('result = bpy.context.scene.rigidbody_world.point_cache.is_baked')
    check("meanwhile the scene here is not baked", found is False, str(found))
    code, text = cli("simulate", "--apply")
    found = get('s = bpy.context.scene\ns.frame_set(24)\n'
                'result = [s.rigidbody_world.point_cache.is_baked, '
                'round(bpy.data.objects["Ball"].matrix_world.translation.z, 2), '
                '"ball" in globals()]')
    check("simulate --apply: the scene baked, the ball down at frame 24, the variables kept",
          code == 0 and text.startswith("bake-1 applied: 1 simulations baked over 24 frames")
          and isinstance(found, list) and found[0] is True and found[1] < 1.0 and
          found[2] is True, text.strip() + " " + str(found))
    code, text = cli("simulate", "--detach")
    cli("wait", "bake-2")
    get('bpy.data.objects["Ball"].location.x = 2')
    code, text = cli("simulate", "--apply")
    check("the scene changed after simulate --detach: --apply says so, loads nothing",
          code == 1 and "The scene changed after simulate --detach (bake-2" in text and
          "--force" in text, text.strip())
    code, text = cli("simulate", "--apply", "--force")
    found = get('result = round(bpy.data.objects["Ball"].location.x, 2)')
    check("--force: the scene as it was, baked", code == 0 and found == 0.0,
          text.strip() + " " + str(found))
    code, text = cli("simulate", "--apply", "bake-9")
    check("simulate --apply of a job that is not there: the ones there are", code == 1 and
          "No job bake-9, there are: bake-1 bake-2" in text, text.strip())
    code, text = cli("jobs")
    check("jobs lists the bakes", "bake-1: applied" in text and "bake-2: applied" in text,
          text.strip())


def test_help():
    code, text = cli("help", "physics")
    check("help physics: soft, shatter, bake, simulate and the checks", code == 0 and all(
        "\n  {:s}".format(name) in text for name in ("soft(", "shatter(", "bake(",
                                                     "simulate [")) and
        "fell-through" in text, text[:300])
    code, text = cli("help", "effects")
    check("help effects: emit, smoke, water, grass, hair", code == 0 and all(
        "\n  {:s}(".format(name) in text for name in ("emit", "smoke", "water", "grass",
                                                     "hair")), text[:300])
    code, text = cli("help", "nodes")
    check("help nodes: geonodes, nodes_text, a node inside another", code == 0 and
          "\n  geonodes(" in text and "\n  nodes_text(" in text and
          "Output(Principled(" in text, text[:300])
    code, text = cli("help", "along")
    check("help along: count, spacing, base", code == 0 and "base" in text and
          "spacing" in text, text[:300])
    code, text = cli("help")
    check("the core names the topic effects and the command simulate", code == 0 and
          " effects" in text and "simulate" in text, text[-400:])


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
            test_nodes_text()
            test_geonodes()
            test_along()
            test_grass_hair()
            test_soft_shatter()
            test_sim_checks()
            test_simulate(work)
            test_help()
        finally:
            os.chdir(HERE)
            stop(process)
            reader.join(10)
        test_output(lines)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
