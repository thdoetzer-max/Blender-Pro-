"""Tests for the helpers of wave 34: figure, expression, lipsync, ik, auto_rig, load of BVH and
retarget, emit, smoke, water, the fill of rig() and the checks volume-loss and generated faces.

    python3 tests/test_characters.py /path/to/blender       # or a Python with the bpy module

Starts one headless AI-first Blender and drives it through client.py, the way an agent does.
Checked by numbers: heights and joints of bodies, the vertices of a mouth, where a hand reaches,
the directions of bones against their source, particles alive and falling, renders of fire.
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import blender_path, check, finish, start, stop  # noqa: E402
from test_helpers import get, new_scene  # noqa: E402
from test_kit import collect, test_output  # noqa: E402
from test_qc import cli, gate  # noqa: E402
from test_shots import failed  # noqa: E402

# A BVH file: a person in a T-pose, Y up, the left leg swinging 30 degrees, the arms down,
# the hips going forward a little.
BVH = '''
import math as _m
def bvh(path):
    parts = [("Hips", None, (0, 0, 0)), ("LeftUpLeg", "Hips", (0.1, 0, 0)),
             ("LeftLeg", "LeftUpLeg", (0, -0.45, 0)), ("RightUpLeg", "Hips", (-0.1, 0, 0)),
             ("RightLeg", "RightUpLeg", (0, -0.45, 0)), ("Spine", "Hips", (0, 0.15, 0)),
             ("Neck", "Spine", (0, 0.35, 0)), ("Head", "Neck", (0, 0.1, 0)),
             ("LeftArm", "Spine", (0.18, 0.32, 0)), ("LeftForeArm", "LeftArm", (0.27, 0, 0)),
             ("RightArm", "Spine", (-0.18, 0.32, 0)), ("RightForeArm", "RightArm", (-0.27, 0, 0))]
    ends = {"LeftLeg": (0, -0.45, 0), "RightLeg": (0, -0.45, 0), "Head": (0, 0.15, 0),
            "LeftForeArm": (0.25, 0, 0), "RightForeArm": (-0.25, 0, 0)}
    def write(name, depth):
        pad = "  " * depth
        parent, offset = next((p, o) for n, p, o in parts if n == name)
        lines = [pad + ("ROOT " if parent is None else "JOINT ") + name, pad + "{",
                 pad + "  OFFSET %g %g %g" % offset,
                 pad + ("  CHANNELS 6 Xposition Yposition Zposition Zrotation Xrotation "
                        "Yrotation" if parent is None else "  CHANNELS 3 Zrotation Xrotation "
                        "Yrotation")]
        for child, p, _o in parts:
            if p == name:
                lines += write(child, depth + 1)
        if name in ends:
            lines += [pad + "  End Site", pad + "  {", pad + "    OFFSET %g %g %g" % ends[name],
                      pad + "  }"]
        return lines + [pad + "}"]
    rows = []
    for f in range(24):
        s = _m.sin(2 * _m.pi * f / 24)
        turn = {n: [0.0, 0.0, 0.0] for n, _p, _o in parts}
        turn["LeftUpLeg"][1] = 30 * s
        turn["RightUpLeg"][1] = -30 * s
        turn["LeftLeg"][1] = 20 + 20 * s
        turn["LeftArm"][0] = -60
        turn["RightArm"][0] = 60
        turn["LeftForeArm"][0] = -20
        turn["LeftForeArm"][2] = 40 * s
        row = [0.0, 0.95, 0.1 * f / 24]
        for n, _p, _o in parts:
            row += turn[n]
        rows.append(" ".join("%.4f" % v for v in row))
    with open(path, "w") as out:
        out.write("HIERARCHY\\n" + "\\n".join(write("Hips", 0)) + "\\nMOTION\\nFrames: 24\\n"
                  "Frame Time: 0.041667\\n" + "\\n".join(rows) + "\\n")
'''

# Two bursts of a buzzing voice, 0.5 to 1 s and 1.5 to 2 s, faint noise between.
SPEECH = '''
import numpy as np, wave
def speech(path):
    rate = 22050
    t = np.arange(int(rate * 2.5)) / rate
    voice = (np.sin(2 * np.pi * 140 * t) + 0.5 * np.sin(2 * np.pi * 280 * t)) * (
        0.7 + 0.3 * np.sin(2 * np.pi * 5 * t))
    on = ((t > 0.5) & (t < 1.0)) | ((t > 1.5) & (t < 2.0))
    sig = 0.5 * voice * on + 0.002 * np.random.default_rng(1).standard_normal(len(t))
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes((np.clip(sig, -1, 1) * 32767).astype("<i2").tobytes())
'''


def test_figure():
    new_scene()
    found = get('clear(24)\n'
                'body, arm = figure()\n'
                'low = min((body.matrix_world @ v.co).z for v in body.data.vertices)\n'
                'pb = arm.pose.bones\n'
                'hand = (arm.matrix_world @ pb["hand.L"].tail).z\n'
                'shoulder = (arm.matrix_world @ pb["upper_arm.L"].head).z\n'
                'parts = sorted(o.name for o in bpy.data.objects if o.get("aif_face"))\n'
                'result = [round(body.dimensions.z, 3), round(low, 4), len(arm.data.bones), '
                'round(shoulder - hand, 2), parts, walk_cycle(arm)]')
    ok = isinstance(found, list)
    check("figure: 1.8 m tall, standing on the ground, 17 bones", ok and abs(
        found[0] - 1.8) < 0.01 and abs(found[1]) < 0.005 and found[2] == 17, str(found))
    check("its arms hang down (hand 0.4 m and more under the shoulder); a face of five parts; "
          "walk_cycle finds its legs", ok and found[3] > 0.4 and found[4] == [
              "Figure Brow.L", "Figure Brow.R", "Figure Eye.L", "Figure Eye.R",
              "Figure Mouth"] and found[5] == 1.0, str(found))
    found = get('body, arm = figure("Kid", height=1.1, build=1.2, loc=(2, 0, 0), face=False)\n'
                'again, arm2 = figure("Kid", height=1.1, build=1.2, loc=(2, 0, 0), face=False)\n'
                'result = [round(again.dimensions.z, 3), len([o for o in bpy.data.objects '
                'if o.name.startswith("Kid")])]')
    check("a child of 1.1 m without a face; again: replaced, not copied", found == [1.1, 2],
          str(found))
    passed, text = failed('figure(height=9)', "height 0.3 to 5 m")
    check("a height out of reach: one line with the range", passed, text)


def test_expression():
    found = get('mouth = bpy.data.objects["Figure Mouth"]\n'
                'brow = bpy.data.objects["Figure Brow.L"]\n'
                'def shape():\n'
                '    bpy.context.view_layer.update()\n'
                '    dg = bpy.context.evaluated_depsgraph_get()\n'
                '    me = mouth.evaluated_get(dg).data\n'
                '    zs = [v.co.z for v in me.vertices]\n'
                '    m = brow.matrix_world\n'
                '    inner = (m @ Vector((-0.5, 0, 0))).z\n'
                '    outer = (m @ Vector((0.5, 0, 0))).z\n'
                '    return [round(zs[0] - zs[4], 4), round(inner - outer, 4), '
                'round(zs[9] - zs[13], 4)]\n'
                'rows = {}\n'
                'for name in ("neutral", "happy", "angry", "sad", "surprised"):\n'
                '    expression("Figure Rig", "neutral")\n'
                '    expression("Figure Rig", name)\n'
                '    rows[name] = shape()\n'
                'expression("Figure Rig", "neutral")\n'
                'expression("Figure", "blink", frame=10)\n'
                'eye = bpy.data.objects["Figure Eye.L"]\n'
                'scene = bpy.context.scene\n'
                'blink = []\n'
                'for f in (7, 10, 13):\n'
                '    scene.frame_set(f)\n'
                '    blink.append(round(eye.scale.z / eye["aif_rest"][2][2], 2))\n'
                'result = [rows, blink]')
    ok = isinstance(found, list)
    rows = found[0] if ok else {}
    check("happy: the corners of the mouth over its middle; neutral: level", ok and rows[
        "happy"][0] > 0.005 and abs(rows["neutral"][0]) < 0.001, str(rows))
    check("angry: the inner end of a brow lower than the outer; sad: higher", ok and rows[
        "angry"][1] < -0.003 and rows["sad"][1] > 0.003 and rows["neutral"][1] == 0.0,
        str(rows))
    check("surprised: the mouth open (its lower middle drops)", ok and rows["surprised"][2] >
          0.01, str(rows))
    check("blink at 10: shut there, open 3 frames before and after", ok and found[1][1] < 0.2
          and found[1][0] == found[1][2] == 1.0, str(found))
    passed, text = failed('expression("Figure", "grumpy")', "neutral happy sad angry")
    check("an expression it has not: one line with those it has", passed, text)
    passed, text = failed('expression("Kid", "happy")', "has no face")
    check("a figure without a face: says how to make one", passed and "face=True" in text, text)


def test_lipsync(work):
    found = get(SPEECH + 'speech("speech.wav")\n'
                'frames = lipsync("Figure Rig", "speech.wav")\n'
                'block = bpy.data.objects["Figure Mouth"].data.shape_keys.key_blocks["open"]\n'
                'scene = bpy.context.scene\n'
                'row = []\n'
                'for f in (6, 16, 31, 42, 58):\n'
                '    scene.frame_set(f)\n'
                '    row.append(round(block.value, 2))\n'
                'result = [len(frames), min(frames), max(frames), row]')
    ok = isinstance(found, list)
    check("lipsync: open in the two bursts (frames 13-24, 37-48), shut in the pauses", ok and
          found[3][1] > 0.6 and found[3][3] > 0.6 and found[3][0] < 0.05 and found[3][2] < 0.1
          and found[3][4] < 0.05 and 13 <= found[1] <= 14 and 48 <= found[2] <= 52, str(found))
    passed, text = failed('lipsync(add("cube", pbr("Box", "#808080"), "Box"), "speech.wav")',
                          "no shape key")
    check("a mesh without the shape key: says how to add one", passed and "shape_key_add" in
          text, text)


def test_ik():
    found = get('arm = bpy.data.objects["Figure Rig"]\n'
                'arm.animation_data_clear()\n'
                'for pb in arm.pose.bones:\n'
                '    pb.rotation_euler = tuple(pb["aif_base"]) if "aif_base" in pb else (0, 0, 0)\n'
                '    pb.location = (0, 0, 0)\n'
                'goal = ik(arm, "forearm.L", pole=(0.4, 0.6, 1.0))\n'
                'pb = arm.pose.bones\n'
                'reach, behind = [], []\n'
                'for at in ((0.3, -0.35, 1.25), (0.5, -0.1, 1.2), (0.4, -0.1, 1.05)):\n'
                '    goal.location = at\n'
                '    bpy.context.view_layer.update()\n'
                '    w = arm.matrix_world\n'
                '    s, e, h = (w @ pb["upper_arm.L"].head, w @ pb["upper_arm.L"].tail, '
                'w @ pb["forearm.L"].tail)\n'
                '    reach.append(round((h - Vector(at)).length, 3))\n'
                '    t = (e - s).dot(h - s) / (h - s).length_squared\n'
                '    behind.append(round((e - (s + t * (h - s))).y, 3))\n'
                'elbow = min(behind)\n'
                'foot = ik(arm, "shin.R")\n'
                'foot.location.z += 0.3\n'
                'bpy.context.view_layer.update()\n'
                'lifted = round((arm.matrix_world @ pb["shin.R"].tail - foot.location).length, 3)\n'
                'ik(arm, "shin.R", chain=0)\n'
                'kept = "IK forearm.L" in bpy.data.objects\n'
                'ik(arm, "forearm.L", chain=0)\n'
                'result = [reach, round(elbow, 3), lifted, "IK shin.R" in bpy.data.objects, kept, '
                '"IK" in pb["forearm.L"].constraints]')
    ok = isinstance(found, list)
    check("ik: the hand reaches its empty within 5 mm, a pole behind as well (a chain straight "
          "at rest gets a bend)", ok and max(found[0]) < 0.005, str(found))
    check("the elbow bends toward the pole, behind (+Y) the line from shoulder to hand",
          ok and found[1] > 0.02, str(found))
    check("a foot lifted 30 cm by its empty; chain=0 takes it and its constraint away", ok and
          found[2] < 0.005 and found[3] is False and found[4] is True and found[5] is False,
          str(found))


def test_retarget(work):
    found = get(BVH + 'bvh("walk.bvh")\n'
                'root = load("walk.bvh")\n'
                'load("walk.bvh")\n'
                'src = bpy.data.objects["walk armature"]\n'
                'pairs = retarget(src, "Figure Rig")\n'
                'tgt = bpy.data.objects["Figure Rig"]\n'
                'def way(ob, bone):\n'
                '    pb = ob.pose.bones[bone]\n'
                '    return (ob.matrix_world @ pb.tail - ob.matrix_world @ pb.head).normalized()\n'
                'scene = bpy.context.scene\n'
                'worst = 0\n'
                'for f in (1, 5, 9, 13, 17, 21):\n'
                '    scene.frame_set(f)\n'
                '    for t, s in pairs.items():\n'
                '        worst = max(worst, math.degrees(way(src, s).angle(way(tgt, t))))\n'
                'scene.frame_set(1); a = tgt.matrix_world @ tgt.pose.bones["hips"].head\n'
                'scene.frame_set(24); b = tgt.matrix_world @ tgt.pose.bones["hips"].head\n'
                'result = [len(pairs), pairs.get("thigh.L"), pairs.get("forearm.R"), '
                'round(worst, 1), round((b - a).length, 3), '
                'len([o for o in bpy.data.objects if o.name.startswith("walk")])]')
    ok = isinstance(found, list)
    check("load a BVH file twice: one armature, named as the first time", ok and found[5] == 2,
          str(found))
    check("retarget: 12 bones matched by name (LeftUpLeg to thigh.L, RightForeArm to "
          "forearm.R)", ok and found[:3] == [12, "LeftUpLeg", "RightForeArm"], str(found))
    check("each bone points within 6 degrees of its source in every frame; the hips go "
          "forward with the source's", ok and found[3] < 6 and 0.05 < found[4] < 0.2,
          str(found))
    passed, text = failed('a = rig(add("cube", pbr("X", "#808080"), "X", loc=(5, 0, 1)), '
                          '[("bar", (5, 0, 0), (5, 0, 1))], name="Bar", weights="NONE")\n'
                          'retarget("walk armature", a)', "names=")
    check("no bone matches: one line, how to give the names", passed, text)


def test_auto_rig():
    new_scene()
    found = get('clear(24)\n'
                'body, arm = figure("Model", face=False)\n'
                'statue = bpy.data.objects.new("Statue", body.data.copy())\n'
                'bpy.context.scene.collection.objects.link(statue)\n'
                'statue.location = body.location + Vector((2.5, 0, 0))\n'
                'bpy.context.view_layer.update()\n'
                'made = auto_rig(statue)\n'
                'off = max((arm.matrix_world @ b.head_local - (made.matrix_world @ '
                'made.data.bones[b.name].head_local - Vector((2.5, 0, 0)))).length '
                'for b in arm.data.bones)\n'
                'empty = sum(1 for v in statue.data.vertices if not any(g.weight > 0 for g in '
                'v.groups))\n'
                'result = [round(off, 3), empty, walk_cycle(made)]')
    check("auto_rig on figure()'s mesh: every joint within 6 cm of figure()'s, every vertex "
          "weighted, walk_cycle walks it", isinstance(found, list) and found[0] < 0.06 and
          found[1] == 0 and found[2] == 1.0, str(found))
    passed, text = failed('auto_rig(add("cube", pbr("Block", "#808080"), "Block", loc=(6, 0, 1)))',
                          "T-pose")
    check("a block, no arms out: says it wants a T-pose", passed, text)
    # Vertices without a weight go to the bone nearest them: a block and a loose cube above.
    found = get('import bmesh\n'
                'a = add("cube", pbr("A", "#808080"), "Pieces", loc=(0, 6, 0.5), size=1)\n'
                'bm = bmesh.new()\nbm.from_mesh(a.data)\n'
                'top = bmesh.ops.create_cube(bm, size=0.4)\n'
                'bmesh.ops.translate(bm, vec=(0, 0, 2.0), verts=top["verts"])\n'
                'bm.to_mesh(a.data)\nbm.free()\n'
                'r = rig(a, [("low", (0, 6, 0), (0, 6, 1)), ("high", (0, 6, 1), (0, 6, 3), '
                '"low")], weights="NONE")\n'
                'filled = col.__globals__["_rig_fill"](a, r)\n'
                'def group(v):\n'
                '    return [a.vertex_groups[g.group].name for g in v.groups if g.weight > 0]\n'
                'result = [filled, sorted({(round(v.co.z, 1), tuple(group(v))) for v in '
                'a.data.vertices})]')
    check("rig(): vertices without a weight go to the bone nearest them (the loose cube to "
          "high, the block to low)", found == [16, [[-0.5, ["low"]], [0.5, ["low"]],
                                                    [1.8, ["high"]], [2.2, ["high"]]]],
          str(found))


def test_volume_loss():
    new_scene()
    found = get('clear(24)\n'
                'def tube(name, x, turn):\n'
                '    verts, faces = [], []\n'
                '    for i in range(21):\n'
                '        for k in range(16):\n'
                '            a = 2 * math.pi * k / 16\n'
                '            verts.append((x + 0.12 * math.cos(a), 0.12 * math.sin(a), 0.1 * i))\n'
                '    for i in range(20):\n'
                '        for k in range(16):\n'
                '            p, q = i * 16 + k, i * 16 + (k + 1) % 16\n'
                '            faces.append((p, q, q + 16, p + 16))\n'
                '    me = bpy.data.meshes.new(name)\n'
                '    me.from_pydata(verts, [], faces)\n'
                '    ob = bpy.data.objects.new(name, me)\n'
                '    bpy.context.scene.collection.objects.link(ob)\n'
                '    r = rig(ob, [("a", (x, 0, 0), (x, 0, 1)), ("b", (x, 0, 1), (x, 0, 2), '
                '"a")])\n'
                '    pose(r, "b", rot=turn)\n'
                '    return ob\n'
                'tube("Bent", 0, (90, 0, 0))\n'
                'tube("Twisted", 1, (0, 150, 0))\n'
                'tube("Straight", 2, (15, 0, 0))\n'
                'add("plane", pbr("Ground", "#808080"), "Ground", size=20)\n'
                'light("SUN", "Sun", 3, rot=(40, 0, 30))\n'
                'camera((1, -9, 2), (1, 0, 1))')
    code, text = cli("check")
    line = next((row for row in text.splitlines() if row.startswith("W volume-loss")), "")
    check("a tube bent 90 and one twisted 150 degrees: W volume-loss names both and the fix",
          "Bent at b" in line and "Twisted at b" in line and "Straight" not in line and
          "use_deform_preserve_volume" in line, text.strip())
    get('for name in ("Bent", "Twisted"):\n'
        '    bpy.data.objects[name].modifiers["Armature"].use_deform_preserve_volume = True')
    code, findings = gate()
    check("they keep their volume: nothing said", "W volume-loss" not in findings,
          str(findings))
    new_scene()
    get('clear(48)\nbody, arm = figure()\nwalk_cycle(arm)\n'
        'add("plane", pbr("Ground", "#808080"), "Ground", size=20)\n'
        'light("SUN", "Sun", 3, rot=(40, 0, 30))\ncamera((4, -5, 1.5), (0, 0, 0.9))\n'
        'film(motion_blur=True)')
    code, findings = gate()
    check("figure() walking: no volume-loss", "W volume-loss" not in findings, str(findings))


def test_effects():
    new_scene()
    found = get('clear(48)\n'
                'ground = add("plane", pbr("Ground", "#5a5a5a"), "Ground", size=30)\n'
                'spout = add("sphere", pbr("Spout", "#e0a020"), "Spout", loc=(0, 0, 2), '
                'scale=0.3)\n'
                'settings = emit(spout, count=300, lifetime=40, speed=3.0, size=0.08, '
                'bounce=[ground])\n'
                'baked = bake()\n'
                'scene = bpy.context.scene\n'
                'rows = []\n'
                'for f in (1, 12, 24, 48):\n'
                '    scene.frame_set(f)\n'
                '    dg = bpy.context.evaluated_depsgraph_get()\n'
                '    ps = spout.evaluated_get(dg).particle_systems[0]\n'
                '    alive = [p.location.z for p in ps.particles if p.alive_state == "ALIVE"]\n'
                '    rows.append((len(alive), round(min(alive), 2) if alive else None))\n'
                'result = [baked, rows, bpy.data.objects["Spout Bit"].hide_render]')
    ok = isinstance(found, list)
    rows = found[1] if ok else []
    check("emit: more particles alive as frames go by, as many as count * lifetime / frames at "
          "the end", ok and found[0] == 1 and rows[0][0] < rows[1][0] < rows[2][0] < rows[3][0]
          and 230 <= rows[3][0] <= 270, str(found))
    check("they fall and bounce off the ground, not through it; the shape stays out of the "
          "render", ok and rows[2][1] is not None and -0.1 < rows[3][1] < 1.9 and
          found[2] is True, str(found))
    found = get('for o in list(bpy.data.objects):\n'
                '    if o.name in ("Spout", "Spout Bit"):\n'
                '        bpy.data.objects.remove(o)\n'
                'smoke("Smoke", at=(-1.2, 0, 0))\n'
                'smoke("Fire", at=(1.2, 0, 0), fire=True)\n'
                'light("SUN", "Sun", 3, rot=(50, 0, 30))\n'
                'camera((0, -7, 2.0), (0, 0, 1.2))\n'
                'render_setup(64, 36, samples=8, engine="CYCLES")\n'
                'result = [round(x, 2) for x in bpy.data.objects["Smoke"].dimensions]')
    check("smoke: a column as wide as size and twice as high", found == [1.0, 1.0, 2.0],
          str(found))
    code, text = cli("do", "look a.jpg --frame 1; look b.jpg --frame 24")
    found = get('import numpy as np, os\n'
                'img = [np.array(bpy.data.images.load(os.path.abspath(n)).pixels[:]).reshape('
                '36, 64, 4) for n in ("a.jpg", "b.jpg")]\n'
                '# Rows from the bottom: the base of the fire, right of the middle.\n'
                'fire = img[0][9:15, 38:46, :3].mean(axis=(0, 1))\n'
                'smoke = img[0][9:15, 18:26, :3].mean(axis=(0, 1))\n'
                'moved = float(np.abs(img[0][:, 10:54, :3] - img[1][:, 10:54, :3]).mean())\n'
                'result = [[round(float(v), 3) for v in fire], [round(float(v), 3) for v in '
                'smoke], round(moved, 4)]')
    ok = isinstance(found, list)
    check("fire glows red at its base, the smoke is grey; they rise: frame 24 differs from 1",
          ok and found[0][0] > found[0][2] + 0.15 and abs(found[1][0] - found[1][2]) < 0.05 and
          found[2] > 0.002, str(found) + " " + text.strip()[:200])
    found = get('for o in list(bpy.data.objects):\n'
                '    if o.name in ("Smoke", "Fire", "Ground"):\n'
                '        bpy.data.objects.remove(o)\n'
                'sea = water(size=30, waves=1.0)\n'
                'scene = bpy.context.scene\n'
                'tops = []\n'
                'for f in (1, 24):\n'
                '    scene.frame_set(f)\n'
                '    me = sea.evaluated_get(bpy.context.evaluated_depsgraph_get()).data\n'
                '    zs = [v.co.z for v in me.vertices]\n'
                '    tops.append((round(max(zs) - min(zs), 2), round(zs[len(zs) // 3], 3)))\n'
                'camera((0, -18, 4), (0, 0, 0))\n'
                'result = [len(sea.data.vertices), [round(x) for x in sea.dimensions[:2]], tops]')
    ok = isinstance(found, list)
    check("water: a 30 m sea with waves about 1 m from trough to crest, moving", ok and
          found[1] == [30, 30] and 0.6 < found[2][0][0] < 1.6 and found[2][0][1] !=
          found[2][1][1], str(found))
    code, findings = gate()
    check("check sees the sea: its faces come from the modifier (no nothing-in-view)",
          "E nothing-in-view" not in findings, str(findings))
    passed, text = failed('water(choppy=7)', "choppy 0 to 3")
    check("water with a choppiness out of range: one line", passed, text)
    found = get('m = bpy.data.materials.new("Fog")\n'
                'found = nodes(m, "v = PrincipledVolume(Density=0.2)\\nOutput(Volume=v)")\n'
                'result = found["v"].bl_idname')
    check("nodes(): PrincipledVolume is a name for the Principled Volume", found ==
          "ShaderNodeVolumePrincipled", str(found))


def test_help():
    code, text = cli("help", "characters")
    check("help characters: figure, auto_rig, expression, lipsync, retarget", code == 0 and all(
        "\n  {:s}(".format(name) in text for name in ("figure", "auto_rig", "expression",
                                                     "lipsync", "retarget")), text[:300])
    code, text = cli("help", "physics")
    check("help physics: emit, smoke, water", code == 0 and all(
        "\n  {:s}(".format(name) in text for name in ("emit", "smoke", "water")), text[:300])
    code, text = cli("help", "rigging")
    check("help rigging: ik and volume-loss", code == 0 and "\n  ik(" in text and
          "volume-loss" in text, text[:300])
    code, text = cli("help")
    check("the core names the topic characters", code == 0 and "characters" in text, text[-300:])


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
            test_figure()
            test_expression()
            test_lipsync(work)
            test_ik()
            test_retarget(work)
            for test in (test_auto_rig, test_volume_loss, test_effects, test_help):
                test()
        finally:
            os.chdir(HERE)
            stop(process)
            reader.join(10)
        test_output(lines)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
