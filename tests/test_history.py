"""Tests for history and replay (wave 25): every step that worked, as a file to run again.

    python3 tests/test_history.py /path/to/blender       # or a Python with the bpy module

Every step is `python3 client.py ...` as a process of its own, the way an agent types it, in a
session directory of its own.
"""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import blender_path, check, finish  # noqa: E402
from test_watch import Agent, boxes  # noqa: E402


def lines(agent, *argv):
    code, out, err = agent("history", *argv)
    return out.splitlines() if code == 0 else err


def test_history(agent):
    agent("run", "-c", "bpy.ops.wm.read_homefile(use_factory_startup=True)")
    agent("run", "-c", "clear(1)")
    agent("run", "-c", "add('cube', '#c0392b', 'Box1')")
    agent("run", "-c", "x = 5")
    agent("run", "-c", "# the second\nadd('cube', '#2980b9', 'Box2', loc=(2, 0, 0))\nx += 1")
    found = lines(agent)
    check("history: a line per step that worked, ~ where it changed the scene", len(found) == 5
          and found[2].endswith(" ~ add('cube', '#c0392b', 'Box1')") and
          found[3].endswith("   x = 5") and
          found[4].endswith(" ~ add('cube', '#2980b9', 'Box2', loc=(2, 0, 0)) (+2 lines)"),
          "\n".join(found))
    agent("run", "-c", "1 / 0")
    check("a step that failed is not in it", len(lines(agent)) == 5, str(lines(agent)))
    agent("checkpoint", "A")
    agent("run", "-c", "add('cube', '#27ae60', 'Box3', loc=(4, 0, 0))")
    agent("undo")
    check("undo takes the step out", len(lines(agent)) == 5, str(lines(agent)))
    agent("run", "-c", "add('cube', '#27ae60', 'Box4', loc=(6, 0, 0))")
    agent("run", "-c", "y = 1")
    agent("restore", "A")
    check("restore A: the history as it was at checkpoint A", len(lines(agent)) == 5,
          str(lines(agent)))
    found = lines(agent, "2")
    check("history 2: the last two, and how many came before", len(found) == 3 and
          found[0].startswith("  4 ") and found[2] == "3 steps before; history --save FILE "
          "has all", "\n".join(found))
    code, out, err = agent("history", "--save", "out/session.py")
    with open(os.path.join(agent.work, "out", "session.py"), encoding="utf-8") as fh:
        saved = fh.read()
    check("history --save FILE: all steps, as replay runs them", code == 0 and
          out.strip() == "saved 5 steps to out/session.py: replay out/session.py runs them "
          "again" and saved.count("\n# step ") == 5 and "# the second\nadd(" in saved,
          out + err + saved)


def test_replay(agent):
    agent("run", "-c", "bpy.ops.wm.read_homefile(use_factory_startup=True)")
    agent("run", "-c", "del x")
    before = len(lines(agent, "1000"))
    code, out, err = agent("replay", "out/session.py")
    check("replay FILE: the steps again, one by one", code == 0 and
          out.startswith("replayed 5 steps of out/session.py in "), out + err)
    found = lines(agent, "1000")
    check("replayed steps are steps of the history", len(found) == before + 5 and
          found[-1].endswith("(+2 lines)"), "{} -> {}".format(before, len(found)))
    check("the scene and the variables of the session", boxes(agent) == ["Box1", "Box2"] and
          agent("run", "-c", "x")[1].strip() == "6", str(boxes(agent)))
    with open(os.path.join(agent.work, "out", "bad.py"), "w", encoding="utf-8") as fh:
        fh.write("# step 1\nadd('cube', '#ffffff', 'Box9', loc=(0, 3, 0))\n# step 2\n"
                 "1 / 0\n# step 3\nz = 3\n")
    code, out, err = agent("replay", "out/bad.py")
    check("a step that fails stops it, in a few lines: which, and how to go on", code == 1 and
          "ZeroDivisionError" in err and "replay stopped at step 2 of 3 (1 / 0): the scene as "
          "far as it got; replay out/bad.py --from 2 once it is fixed" in err and
          "Box9" in boxes(agent), err)
    code, out, err = agent("replay", "out/bad.py", "--from", "3")
    check("--from N: from that step on", code == 0 and out.startswith(
        "replayed 1 step of out/bad.py") and agent("run", "-c", "z")[1].strip() == "3",
        out + err)
    with open(os.path.join(agent.work, "out", "one.py"), "w", encoding="utf-8") as fh:
        fh.write("w = 7\nw += 1\n")
    code, out, err = agent("replay", "out/one.py")
    check("a file without # step lines: one step", code == 0 and
          out.startswith("replayed 1 step of") and agent("run", "-c", "w")[1].strip() == "8",
          out + err)
    code, out, err = agent("replay", "out/one.py", "--from", "2")
    check("--from past the end: one line", code == 1 and
          err.strip() == "No step 2 in out/one.py, it has 1", err)


# A scene with much of what Blender has, and three variables of data that is gone since: the
# strips of a sequencer cleared, the settings of a cloth removed, the data of a UV map removed.
FULL_SCENE = """clear(10)
scene = bpy.context.scene
ob = add('cube', flat('Full', '#808080'), 'Full')
for kind in ('SUBSURF', 'BEVEL', 'ARRAY', 'SOLIDIFY', 'NODES', 'PARTICLE_SYSTEM', 'COLLISION'):
    ob.modifiers.new(kind.title(), kind)
cloth = ob.modifiers.new('Cloth', 'CLOTH')
cloth_settings = cloth.settings
ob.constraints.new('TRACK_TO')
ob.constraints.new('COPY_LOCATION')
bpy.context.view_layer.objects.active = ob
bpy.ops.rigidbody.object_add()
ob.field.type = 'WIND'
editor = scene.sequence_editor_create()
editor.sequences.new_effect('Color', 'COLOR', 1, frame_start=1, frame_end=10) \
    if hasattr(editor, 'sequences') else editor.strips.new_effect('Color', 'COLOR', 1,
                                                                  frame_start=1, length=9)
strips = editor.sequences if hasattr(editor, 'sequences') else editor.strips
scene.timeline_markers.new('M', frame=3)
scene.keying_sets.new(idname='K')
layer = ob.data.uv_layers.new(name='Gone')
uv_data = layer.data
ob.modifiers.remove(cloth)
ob.data.uv_layers.remove(layer)
scene.sequence_editor_clear()
"""


def test_dangling(agent):
    """Variables that point inside an ID (a modifier, a UV map, vertices): a checkpoint, undo
    and restore follow them while the ID lives, and do not read its memory once it is gone."""
    agent("run", "-c", "bpy.ops.wm.read_homefile(use_factory_startup=True)")
    agent("run", "-c", "clear(1)\nm = add('cube', flat('Red', '#e8463a'), 'Inner')\n"
          "layer = m.data.uv_layers.new(name='Extra')\nmod = m.modifiers.new('S', 'SUBSURF')\n"
          "verts = m.data.vertices\nitems = [mod, layer, 1]")
    pid = agent.pid()
    agent("checkpoint", "K")
    agent("run", "-c", "mod.levels = 3")
    agent("restore", "K")
    code, out, err = agent("run", "-c", "result = [mod.levels, layer.name, len(verts), "
                           "items[0].levels]")
    check("restore: variables inside an ID follow, as before", code == 0 and
          out.strip() == '[1,"Extra",8,1]', out + err)
    agent("run", "-c", "render = bpy.context.scene.render\nrender.resolution_x = 640")
    agent("checkpoint", "R")
    agent("run", "-c", "render.resolution_x = 320")
    agent("restore", "R")
    code, out, err = agent("run", "-c", "result = render.resolution_x")
    check("restore: data outside of collections (scene.render) follows", out.strip() == "640",
          out + err)
    agent("run", "-c", "clear(1)")
    agent("run", "-c", "gone, tree = material('Gone')\nnode = tree.nodes.new('ShaderNodeEmission')"
          "\nbpy.data.materials.remove(gone)\nkept = add('cube', flat('K', '#808080'), 'Kept')"
          "\nbevel = kept.modifiers.new('B', 'BEVEL')\nkept.modifiers.remove(bevel)")
    found = [agent("checkpoint", "D")[0], agent("undo")[0], agent("restore", "D")[0]]
    code, out, err = agent("ping")
    check("their ID removed, in the step or before; data removed from an object that stays: "
          "checkpoint, undo, restore work, Blender stays", found == [0, 0, 0] and code == 0 and
          json.loads(out)["pid"] == pid, "{} {}".format(found, out + err))
    # Data inside data that goes while its ID stays: the inputs of a node removed from its tree,
    # the settings of a modifier removed from its object.
    code, out, err = agent("run", "-c", "tree = bpy.data.node_groups.new('T', 'GeometryNodeTree')"
                           "\nnode = tree.nodes.new('GeometryNodeSetPosition')\nins = node.inputs"
                           "\nkept = add('cube', flat('K', '#808080'), 'Kept')\n"
                           "cloth = kept.modifiers.new('C', 'CLOTH')\nsettings = cloth.settings\n"
                           "tree.nodes.remove(node)\nkept.modifiers.remove(cloth)\n"
                           "paths = _aif['_safe_paths'](globals())\n"
                           "result = [paths['ins'], paths['settings'], paths['tree']]\n"
                           "del paths")
    check("data inside data removed from an ID that stays (a node's inputs, a modifier's "
          "settings): not read, its ID still is", code == 0 and
          out.strip() == '[null,null,"bpy.data.node_groups[\'T\']"]', out + err)
    # Data gone whose ID stays, so that the search walks all the data of a full scene, of an
    # object with physics, modifiers, constraints and particles, of a mesh.
    code, out, err = agent("run", "-c", FULL_SCENE + "paths = _aif['_safe_paths'](globals())\n"
                           "result = [paths[name] for name in ('strips', 'cloth_settings', "
                           "'uv_data')]\ndel paths")
    check("the search for data that is gone walks the whole of a scene, an object and a mesh, "
          "Blender stays", code == 0 and out.strip() == '[null,null,null]',
          out + err)
    agent("run", "-c", "objects = bpy.data.objects\nrender = bpy.context.scene.render")
    agent("checkpoint", "M")
    agent("run", "-c", "add('cube', flat('More', '#808080'), 'More')")
    agent("restore", "M")
    code, out, err = agent("run", "-c", "result = [len(objects), 'More' in objects]")
    check("bpy.data.objects in a variable follows a restore", out.strip() == "[1,false]",
          out + err)
    # A file loaded frees bpy.data (Main) and every ID; data at those addresses may be new.
    agent("run", "-c", "bpy.ops.wm.read_homefile(use_factory_startup=True)")
    code, out, err = agent("run", "-c", "paths = _aif['_safe_paths'](globals())\n"
                           "result = [paths['objects'], paths['render']]\ndel paths")
    check("after a file loaded: the bpy.data and the scene.render of before are gone, their "
          "memory is not read", code == 0 and out.strip() == '["",""]', out + err)
    found = [agent("checkpoint", "L")[0], agent("restore", "L")[0]]
    code, out, err = agent("ping")
    check("checkpoint and restore after that, Blender stays", found == [0, 0] and code == 0 and
          json.loads(out)["pid"] == pid, "{} {}".format(found, out + err))


def main():
    blender = blender_path()
    with tempfile.TemporaryDirectory() as base:
        session = os.path.join(base, "session")
        work = os.path.join(base, "work")
        os.makedirs(session, mode=0o700)
        os.makedirs(work)
        env = dict(os.environ, BLENDER_AI_FIRST_DIR=session, BLENDER_AI_FIRST_AUTOSAVE="0")
        env.pop("BLENDER_AI_FIRST_PORT", None)
        if os.name == "nt":
            env["BLENDER_AI_FIRST_PORT"] = "0"
        agent = Agent(work, env)
        try:
            code, out, err = agent("start", "--blender", blender)
            check("start", code == 0, out + err)
            code, out, err = agent("history")
            check("history of a fresh Blender: none yet, in one line", code == 1 and
                  err.strip() == "No steps yet: the history keeps every run and build step "
                  "that worked", err)
            test_history(agent)
            test_replay(agent)
            test_dangling(agent)
        finally:
            agent("stop")
    return finish()


if __name__ == "__main__":
    sys.exit(main())
