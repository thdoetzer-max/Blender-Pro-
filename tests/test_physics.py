"""Tests for physics (wave 11): rigid(), collider(), cloth(), bake() and the quality checks
sim-unbaked and sim-range.

    python3 tests/test_physics.py /path/to/blender       # or a Python with the bpy module

Starts one headless Blender and drives it through client.py, the way an agent does. A ball
falls on the ground and a cloth drapes over a box; where they end up is measured.
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import blender_path, check, finish, start, stop  # noqa: E402
from test_helpers import get, new_scene  # noqa: E402
from test_qc import cli  # noqa: E402

# A ball 4 m over the ground, a camera that sees the fall.
DROP = '''
ground = add("plane", pbr("Ground", "#808080"), "Ground", size=20)
ball = add("sphere", pbr("Ball", "#d03030"), "Ball", loc=(0, 0, 5), radius=1)
camera((0, -16, 4), (0, 0, 2))
light("SUN", "Sun", 3, rot=(40, 0, 30))
'''

# The lowest point of an object at a frame, jumped to directly.
BOTTOM = '''
scene = bpy.context.scene
scene.frame_set({frame})
result = round(_aif["_lowest_z"](bpy.data.objects[{name!r}]), 2)
scene.frame_set(1)
'''


def bottom(name, frame):
    return get(BOTTOM.format(name=name, frame=frame))


def gate():
    code, text = cli("check")
    return code, sorted(line.split(":")[0] for line in text.splitlines() if line.strip())


def test_rigid():
    new_scene(60)
    get(DROP)
    found = get('rigid(bpy.data.objects["Ball"], mass=2, bounce=0.2)\n'
                'collider(bpy.data.objects["Ground"])\nscene = bpy.context.scene\n'
                'ball, ground = bpy.data.objects["Ball"], bpy.data.objects["Ground"]\n'
                'result = [ball.rigid_body.type, ball.rigid_body.mass, ground.rigid_body.type, '
                'ground.rigid_body.collision_shape, scene.rigidbody_world.point_cache.frame_end, '
                '[m.type for m in ground.modifiers]]')
    check("rigid(ball) and collider(ground): an active and a passive body, the world over the film",
          found == ["ACTIVE", 2.0, "PASSIVE", "MESH", 60, ["COLLISION"]], str(found))
    jumped = bottom("Ball", 60)
    check("not baked, a jump to frame 60 shows the ball where it started", jumped == 4.0,
          str(jumped))
    found = gate()
    check("the gate says so: W sim-unbaked", "W sim-unbaked" in found[1], str(found))
    count = get("result = bake()")
    landed = bottom("Ball", 60)
    check("bake(): then frame 60 shows the ball lying on the ground",
          count == 1 and isinstance(landed, float) and abs(landed) < 0.15,
          "{} simulations, bottom at {}".format(count, landed))
    found = gate()
    check("baked: nothing to say", found == (0, []), str(found))
    found = get('rigid(bpy.data.objects["Ball"], mass=5)\n'
                'result = [len([o for o in bpy.data.objects if o.rigid_body]), '
                'bpy.data.objects["Ball"].rigid_body.mass]')
    check("rigid() again changes the settings, no second body", found == [2, 5.0], str(found))


def test_range():
    found = get('bpy.context.scene.frame_end = 80\nresult = 0')
    found = gate()
    check("the film made longer than the cache: W sim-range (and unbaked for the new frames)",
          "W sim-range" in found[1], str(found))
    get("bake()")
    check("bake() sets the range: nothing to say", gate() == (0, []), str(gate()))


def test_cloth():
    new_scene(40)
    get('add("cube", pbr("Table", "#806040"), "Table", loc=(0, 0, 1), size=2)\n'
        'add("plane", pbr("Floor", "#808080"), "Floor", size=20)\n'
        'sheet = add("grid", pbr("Sheet", "#e0e0f0"), "Sheet", loc=(0, 0, 3), '
        'x_subdivisions=24, y_subdivisions=24, size=3.5)\n'
        'camera((0, -10, 5), (0, 0, 1))\nlight("SUN", "Sun", 3, rot=(40, 0, 30))')
    found = get('mod = cloth(bpy.data.objects["Sheet"], "silk")\n'
                'collider(bpy.data.objects["Table"])\ncollider(bpy.data.objects["Floor"])\n'
                'result = [mod.type, round(mod.settings.mass, 2), mod.point_cache.frame_end]')
    check("cloth(sheet, 'silk'): a Cloth modifier with the preset, its cache over the film",
          found == ["CLOTH", 0.15, 40], str(found))
    get("bake()")
    found = get('scene = bpy.context.scene\nscene.frame_set(40)\nob = bpy.data.objects["Sheet"]\n'
                'shown = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())\n'
                'zs = [(ob.matrix_world @ v.co).z for v in shown.data.vertices]\n'
                'result = [round(min(zs), 2), round(max(zs), 2)]\nscene.frame_set(1)')
    check("baked, at the last frame the sheet hangs over the table: its edge below the top, "
          "its middle on it",
          isinstance(found, list) and found[0] < 1.6 and 1.9 < found[1] < 2.3, str(found))
    code, text = cli("run", "--quiet", "-c", 'cloth(bpy.data.objects["Sheet"], "wool")')
    check("a preset that is not there: one line with those there are",
          code == 1 and "no preset 'wool', use: cotton silk leather rubber denim" in text,
          text.strip()[-90:])
    code, text = cli("run", "--quiet", "-c", 'cloth(bpy.data.objects["Sheet"], pin="Top")')
    check("a pin group that is not there: one line",
          code == 1 and "no vertex group 'Top' on Sheet to pin" in text, text.strip()[-90:])


def test_nothing():
    new_scene(10)
    code, text = cli("run", "--quiet", "-c", "bake()")
    check("bake() without any simulation: one line", code == 1 and
          "nothing to bake: no rigid body, cloth or particles" in text, text.strip()[-90:])


def test_help():
    code, text = cli("help", "physics")
    check("help physics: rigid, collider, cloth, bake",
          code == 0 and all("\n  {:s}(".format(n) in text for n in (
              "rigid", "collider", "cloth", "bake")), text[:200])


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
            for test in (test_rigid, test_range, test_cloth, test_nothing, test_help):
                test()
        finally:
            os.chdir(HERE)
            stop(process)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
