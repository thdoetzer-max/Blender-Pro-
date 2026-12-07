"""Tests for rigging (wave 10): rig(), pose() and the quality check unweighted.

    python3 tests/test_rigging.py /path/to/blender       # or a Python with the bpy module

Starts one headless Blender and drives it through client.py, the way an agent does. A tube is
rigged with two bones, posed and keyed; the deformed mesh is measured, no picture rendered.
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import blender_path, check, finish, start, stop  # noqa: E402
from test_helpers import get, new_scene  # noqa: E402
from test_qc import cli  # noqa: E402

# A standing tube of many rings, from z 0 to 4, and a camera that sees it.
TENTACLE = '''
tube("Arm", [(0, 0, z * 0.25) for z in range(17)], 0.3, pbr("Skin", "#d0a080"), smooth=False)
add("plane", pbr("Ground", "#808080"), "Ground", size=20)
camera((0, -14, 3), (0, 0, 2))
light("SUN", "Sun", 3, rot=(40, 0, 30))
'''
BONES = '[("Lower", (0, 0, 0), (0, 0, 2)), ("Upper", (0, 0, 2), (0, 0, 4), "Lower")]'

# Where the top of the deformed mesh is: max z and the mean y of its highest vertices.
TOP = '''
ob = bpy.data.objects["Arm"]
shown = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
points = [shown.matrix_world @ v.co for v in shown.data.vertices]
high = max(p.z for p in points)
top = [p for p in points if p.z > high - 0.3]
result = [round(high, 3), round(sum(p.y for p in top) / len(top), 3)]
'''


def gate():
    code, text = cli("check")
    return code, sorted(line.split(":")[0] for line in text.splitlines() if line.strip())


def test_rig():
    new_scene(24)
    get(TENTACLE)
    found = get('arm = rig(bpy.data.objects["Arm"], {})\nob = bpy.data.objects["Arm"]\n'
                'result = [arm.name, arm.type, [b.name for b in arm.data.bones], '
                'arm.data.bones["Upper"].parent.name, ob.parent.name, '
                '[m.type for m in ob.modifiers], sorted(g.name for g in ob.vertex_groups)]'.format(BONES))
    check("rig(ob, bones): an armature with the bones and the parent, ob bound to it",
          found == ["Arm Rig", "ARMATURE", ["Lower", "Upper"], "Lower", "Arm Rig", ["ARMATURE"],
                    ["Lower", "Upper"]], str(found))
    found = get('ob = bpy.data.objects["Arm"]\nresult = {g.name: sum(1 for v in ob.data.vertices '
                'for e in v.groups if e.group == g.index and e.weight > 0.5) '
                'for g in ob.vertex_groups}')
    check("automatic weights: the lower half follows Lower, the upper half Upper",
          isinstance(found, dict) and found.get("Lower", 0) > 50 and found.get("Upper", 0) > 50,
          str(found))
    found = get('result = [ob.name for ob in bpy.data.objects if ob.type == "ARMATURE"]')
    get('rig(bpy.data.objects["Arm"], {})'.format(BONES))
    again = get('ob = bpy.data.objects["Arm"]\nresult = [[o.name for o in bpy.data.objects '
                'if o.type == "ARMATURE"], [m.type for m in ob.modifiers], len(ob.vertex_groups)]')
    check("rig() again replaces the armature, one modifier, the groups made anew",
          found == ["Arm Rig"] and again == [["Arm Rig"], ["ARMATURE"], 2], str(again))
    still = get(TOP)
    check("in rest pose the mesh stands as it was", isinstance(still, list) and
          abs(still[0] - 4) < 0.05 and abs(still[1]) < 0.05, str(still))


def test_pose():
    found = get('pb = pose(bpy.data.objects["Arm Rig"], "Upper", frame=12, rot=(60, 0, 0))\n'
                'result = [pb.rotation_mode, [round(v, 4) for v in pb.rotation_euler]]')
    check("pose(arm, bone, frame, rot=): degrees, XYZ, keyed",
          found == ["XYZ", [round(1.047198, 4), 0.0, 0.0]], str(found))
    bent = get(TOP)
    check("the mesh bends with the bone: its top comes down and swings out",
          isinstance(bent, list) and bent[0] < 3.8 and abs(bent[1]) > 0.8, str(bent))
    get('pose(bpy.data.objects["Arm Rig"], "Upper", frame=1, rot=(0, 0, 0))')
    found = get('scene = bpy.context.scene\nout = []\nfor f in (1, 6, 12):\n'
                '    scene.frame_set(f)\n'
                '    out.append(round(bpy.data.objects["Arm Rig"].pose.bones["Upper"].rotation_euler.x, 3))\n'
                'scene.frame_set(1)\nresult = out')
    check("keyed at frame 1 and 12: it bends over the frames in between",
          isinstance(found, list) and found[0] == 0 and 0 < found[1] < found[2], str(found))
    code, text = cli("run", "--quiet", "-c", 'pose(bpy.data.objects["Arm Rig"], "Uper", rot=(10, 0, 0))')
    check("a bone that is not there: one line with the names that come close",
          code == 1 and "no bone 'Uper' in Arm Rig, close: Upper" in text, text.strip()[-90:])
    code, text = cli("run", "--quiet", "-c", 'rig(bpy.data.objects["Arm"], [("A", (0, 0, 0), (0, 0, 1), "B")])')
    check("a parent that is not a bone of the list: one line",
          code == 1 and "bone A: no bone 'B' to be its parent" in text, text.strip()[-90:])


def test_unweighted():
    new_scene(24)
    get(TENTACLE)
    get('arm = rig(bpy.data.objects["Arm"], {}, weights="NONE")\n'
        'pose(arm, "Upper", frame=1, rot=(0, 0, 0))\npose(arm, "Upper", frame=24, rot=(50, 0, 0))'.format(BONES))
    found = gate()
    check("bound without weights: W unweighted, the mesh would stay behind",
          "W unweighted" in found[1], str(found))
    get('rig(bpy.data.objects["Arm"], {})\narm = bpy.data.objects["Arm Rig"]\n'
        'pose(arm, "Upper", frame=1, rot=(0, 0, 0))\npose(arm, "Upper", frame=24, rot=(50, 0, 0))'.format(BONES))
    found = gate()
    check("with automatic weights: no unweighted", "W unweighted" not in found[1], str(found))


def test_help():
    code, text = cli("help", "rigging")
    check("help rigging: rig() and pose()", code == 0 and "\n  rig(" in text and "\n  pose(" in text,
          text[:200])
    code, text = cli("help")
    check("the core lists the topic now that it has entries",
          "rigging" in text.rpartition("\nTopics: ")[2].split(), text[-200:])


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
            for test in (test_rig, test_pose, test_unweighted, test_help):
                test()
        finally:
            os.chdir(HERE)
            stop(process)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
