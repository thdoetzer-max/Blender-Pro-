"""Tests for errors that tell the agent the fix: what a name of Blender 4.x is in 5.x, the names
close to a wrong key, attribute or operator, what an operator whose poll failed needs.

    python3 tests/test_hints.py /path/to/blender       # or a Python with the bpy module

Every hint comes from a real failing step through `client.py run`, the way an agent meets it, and
the fix that a hint names is run too: it has to work on this Blender. Errors without a known fix
get nothing added. Looking for a hint must never cost the error itself, nor slow it down.
"""
import ast
import contextlib
import io
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import ROOT, blender_path, check, finish, start, stop  # noqa: E402
import client  # noqa: E402

# The lines an error may get, one each, at most two in all.
ADDED = ("hint: ", "close: ", "keys: ", "takes: ", "get(")
# Characters of one added line, at most: one line for the agent to read, not a paragraph.
WIDTH = 140

NEW_SCENE = "bpy.ops.wm.read_homefile(use_factory_startup=True)"
SETUP = """\
ob = bpy.data.objects['Cube']
m = bpy.data.materials.new('M')
if m.node_tree is None:
    m.use_nodes = True  # Blender 4.x
p = m.node_tree.nodes['Principled BSDF']
tree = bpy.data.node_groups.new('Comp', 'CompositorNodeTree')
"""

# (what, a step that fails as 4.x code would, what its hint says, the fix it names, what the fix
# prints or None). The fix runs in the same scene, after the failing step.
FIXES = [
    ("OBJ export", "bpy.ops.export_scene.obj(filepath='out/a.obj')",
     "hint: 5.x: bpy.ops.wm.obj_import / bpy.ops.wm.obj_export",
     "bpy.ops.wm.obj_export(filepath='out/a.obj')", None),
    ("STL import", "bpy.ops.import_mesh.stl(filepath='out/a.stl')",
     "hint: 5.x: bpy.ops.wm.stl_import / bpy.ops.wm.stl_export",
     "bpy.ops.wm.stl_export(filepath='out/a.stl')\nbefore = len(bpy.data.objects)\n"
     "bpy.ops.wm.stl_import(filepath='out/a.stl')\nresult = len(bpy.data.objects) - before", "1"),
    ("PLY export", "bpy.ops.export_mesh.ply(filepath='out/a.ply')",
     "hint: 5.x: bpy.ops.wm.ply_import / bpy.ops.wm.ply_export",
     "bpy.ops.wm.ply_export(filepath='out/a.ply')", None),
    ("Collada", "bpy.ops.wm.collada_export(filepath='out/a.dae')",
     "hint: Collada is gone in 5.x: bpy.ops.wm.usd_export",
     "bpy.ops.wm.usd_export(filepath='out/a.usdc')", None),
    ("compositor of the scene", "bpy.context.scene.node_tree.nodes.clear()",
     "scene.compositor_effects.new('Comp').node_group = tree",
     "bpy.context.scene.compositor_effects.new('Comp').node_group = tree", None),
    ("F-curves of an action",
     "ob.keyframe_insert('location', frame=1)\nob.animation_data.action.fcurves[0]",
     "hint: 5.x: action.layers[0].strips[0].channelbag(ob.animation_data.action_slot).fcurves",
     "action = ob.animation_data.action\n"
     "result = len(action.layers[0].strips[0].channelbag(ob.animation_data.action_slot).fcurves)",
     "3"),
    ("bloom", "bpy.context.scene.eevee.use_bloom = True",
     "CompositorNodeGlare, inputs['Type'] 'Bloom'",
     "glare = tree.nodes.new('CompositorNodeGlare')\nglare.inputs['Type'].default_value = 'Bloom'\n"
     "result = glare.inputs['Type'].default_value", '"Bloom"'),
    ("screen space reflections", "bpy.context.scene.eevee.use_ssr = True",
     "hint: 5.x: scene.eevee.use_raytracing", "bpy.context.scene.eevee.use_raytracing = True",
     None),
    ("ambient occlusion", "bpy.context.scene.eevee.gtao_distance = 2",
     "scene.eevee.use_fast_gi, fast_gi_method 'AMBIENT_OCCLUSION_ONLY', fast_gi_distance",
     "e = bpy.context.scene.eevee\ne.use_fast_gi = True\n"
     "e.fast_gi_method = 'AMBIENT_OCCLUSION_ONLY'\ne.fast_gi_distance = 2", None),
    ("motion blur", "bpy.context.scene.eevee.use_motion_blur = True",
     "hint: 5.x: scene.render.use_motion_blur", "bpy.context.scene.render.use_motion_blur = True",
     None),
    ("soft shadows", "bpy.context.scene.eevee.use_soft_shadows = True", "shadow_soft_size",
     "bpy.data.lights['Light'].shadow_soft_size = 0.5", None),
    ("shadow method", "m.shadow_method = 'NONE'", "hint: 5.x: ob.visible_shadow = False",
     "ob.visible_shadow = False", None),
    ("auto smooth", "ob.data.use_auto_smooth = True",
     "shade_auto_smooth(angle=A) or mesh.set_sharp_from_angle(angle=A)",
     "ob.data.set_sharp_from_angle(angle=0.5)\nbpy.context.view_layer.objects.active = ob\n"
     "ob.select_set(True)\nbpy.ops.object.shade_auto_smooth(angle=0.5)", None),
    ("auto smooth of an operator", "bpy.ops.object.shade_smooth(use_auto_smooth=True)",
     "hint: 5.x: bpy.ops.object.shade_auto_smooth(angle=A)", None, None),
    ("normals", "ob.data.calc_normals()", "normals are always up to date",
     "result = len(ob.data.vertex_normals)", "8"),
    ("split normals", "ob.data.calc_normals_split()", "hint: 5.x: mesh.corner_normals",
     "result = len(ob.data.corner_normals)", "24"),
    ("sequences", "bpy.context.scene.sequence_editor_create().sequences.new_effect",
     "hint: 5.x: sequence_editor.strips\n",
     "result = len(bpy.context.scene.sequence_editor_create().strips)", "0"),
    ("all sequences", "bpy.context.scene.sequence_editor.sequences_all",
     "hint: 5.x: sequence_editor.strips_all",
     "result = len(bpy.context.scene.sequence_editor.strips_all)", "0"),
    ("strip types", "bpy.types.MovieSequence", "hint: 5.x: bpy.types.MovieStrip",
     "result = bpy.types.MovieStrip.__name__", '"MovieStrip"'),
    ("Composite node", "tree.nodes.new('CompositorNodeComposite')", "NodeGroupOutput",
     "tree.interface.new_socket('Image', in_out='OUTPUT', socket_type='NodeSocketColor')\n"
     "result = tree.nodes.new('NodeGroupOutput').inputs[0].name", '"Image"'),
    ("MixRGB node", "tree.nodes.new('CompositorNodeMixRGB')", "ShaderNodeMix, data_type 'RGBA'",
     "mix = tree.nodes.new('ShaderNodeMix')\nmix.data_type = 'RGBA'", None),
    ("Math node", "tree.nodes.new('CompositorNodeMath')", "hint: 5.x compositor: ShaderNodeMath",
     "math = tree.nodes.new('ShaderNodeMath')", None),
    ("Musgrave texture", "m.node_tree.nodes.new('ShaderNodeTexMusgrave')", "ShaderNodeTexNoise",
     "m.node_tree.nodes.new('ShaderNodeTexNoise').noise_type = 'FBM'", None),
    ("video format", "bpy.context.scene.render.image_settings.file_format = 'FFMPEG'",
     "media_type = 'VIDEO' first",
     "image = bpy.context.scene.render.image_settings\nimage.media_type = 'VIDEO'\n"
     "image.file_format = 'FFMPEG'\nresult = image.file_format\nimage.media_type = 'IMAGE'\n"
     "image.file_format = 'PNG'", '"FFMPEG"'),
    ("Principled inputs", "p.inputs['Emission'].default_value = (1, 0, 0, 1)",
     "Emission Color, Specular IOR Level, Subsurface Weight, Transmission Weight, Coat Weight, "
     "Sheen Weight",
     "result = len([p.inputs[n] for n in ('Emission Color', 'Specular IOR Level', "
     "'Subsurface Weight', 'Transmission Weight', 'Coat Weight', 'Sheen Weight')])", "6"),
    ("bgl", "import bgl", "hint: bgl is gone, use the gpu module", "import gpu", None),
    ("select", "ob.select = True", "hint: ob.select_set(True)", "ob.select_set(True)", None),
    ("hide", "ob.hide = True", "hint: ob.hide_set(True)", "ob.hide_set(True)\nob.hide_set(False)",
     None),
    ("link to the scene", "bpy.context.scene.objects.link(bpy.data.objects.new('E', None))",
     "bpy.context.collection.objects.link(ob)",
     "bpy.context.collection.objects.link(bpy.data.objects.new('E2', None))", None),
    ("scene update", "bpy.context.scene.update()", "hint: bpy.context.view_layer.update()",
     "bpy.context.view_layer.update()", None),
    ("matrix product", "ob.matrix_world * ob.location", "hint: matrix products use @",
     "result = list(ob.matrix_world @ ob.location)", "[0.0,0.0,0.0]"),
    ("color without alpha", "p.inputs['Base Color'].default_value = (1, 0, 0)",
     "a color with alpha (r, g, b, 1)", "p.inputs['Base Color'].default_value = (1, 0, 0, 1)",
     None),
    ("color with alpha", "bpy.data.worlds['World'].color = (1, 0, 0, 1)",
     "this color has no alpha, (r, g, b)", "bpy.data.worlds['World'].color = (1, 0, 0)", None),
]

# (what, a failing step, what the error must end with). Each in a fresh scene after SETUP and a
# Bevel modifier on the cube.
CLOSE = [
    ("a mistyped object name", "x = 1\ny = 2\nbpy.data.objects['Cubee'].location",
     "line 3 of your code\nKeyError: 'bpy_prop_collection[key]: key \"Cubee\" not found'\n"
     "close: Cube\n"),
    ("a node by part of its name", "m.node_tree.nodes['Principled'].inputs[0]",
     "close: Principled BSDF\n"),
    ("a mistyped modifier", "ob.modifiers['Bevl'].width = 0.1", "close: Bevel\n"),
    ("a renamed input: the fix and the inputs of this node", "p.inputs['Emission']",
     "Sheen Weight\nclose: Emission Color, Emission Strength\n"),
    ("a key of a collection with a few: all of them", "bpy.data.objects['Zork']",
     "keys: Camera, Cube, Light\n"),
    ("a key of an empty collection", "ob.constraints['Track']", "keys: none, it is empty\n"),
    ("a key inside a function of the step", "def find(name):\n    return bpy.data.objects[name]\n"
     "find('Cubee')", "close: Cube\n"),
    ("a key of a subscript over two lines", "x = (bpy.data.objects\n     ['Cubee'])",
     "close: Cube\n"),
    ("a get() that found nothing", "bpy.data.objects.get('Cubee').location = (0, 0, 1)",
     "get('Cubee') found nothing; close: Cube\n"),
    ("an attribute that begins a few: Python offers location, not these", "ob.rotation = (0, 0, 1)",
     "close: rotation_mode, rotation_euler, rotation_axis_angle, rotation_quaternion\n"),
    ("an attribute that Python finds nothing for", "m.diffuse = (1, 0, 0, 1)",
     "AttributeError: 'Material' object has no attribute 'diffuse'\nclose: diffuse_color\n"),
    ("a mistyped operator", "bpy.ops.mesh.primitive_cube_addd()",
     "close: bpy.ops.mesh.primitive_cube_add, bpy.ops.mesh.primitive_cone_add\n"),
    ("an operator of a mistyped module", "bpy.ops.objectt.select_all(action='SELECT')",
     "close: bpy.ops.object.select_all"),
    ("a keyword an operator does not take: those it takes",
     "bpy.ops.mesh.primitive_cube_add(radius=1)",
     "takes: size, calc_uvs, enter_editmode, align, location, rotation, scale\n"),
    ("a mistyped keyword of an operator", "bpy.ops.mesh.primitive_cube_add(sise=1)",
     "close: size\n"),
    ("no active object", "bpy.context.view_layer.objects.active = None\n"
     "bpy.context.object.location.x = 1",
     "hint: bpy.context.object is None, no object is active: bpy.data.objects[NAME], or "
     "bpy.context.view_layer.objects.active = ob\n"),
]

# (what, a step whose operator fails its poll, what the hint says, the fix it names, a check of
# the fix's result or None). In a fresh scene after SETUP.
POLLS = [
    ("mesh.* in object mode",
     "bpy.context.view_layer.objects.active = ob\nbpy.ops.mesh.subdivide()",
     "hint: mesh.subdivide needs edit mode, now OBJECT: bpy.ops.object.mode_set(mode='EDIT')",
     "bpy.ops.object.mode_set(mode='EDIT')\nbpy.ops.mesh.select_all(action='SELECT')\n"
     "bpy.ops.mesh.subdivide()\nbpy.ops.object.mode_set(mode='OBJECT')\n"
     "result = len(ob.data.vertices) > 8", "true"),
    ("uv.* in object mode", "bpy.ops.uv.smart_project()",
     "hint: uv.smart_project needs edit mode with faces selected, now OBJECT",
     "bpy.ops.object.mode_set(mode='EDIT')\nbpy.ops.mesh.select_all(action='SELECT')\n"
     "bpy.ops.uv.smart_project()\nbpy.ops.object.mode_set(mode='OBJECT')", None),
    ("object.join without an active object",
     "bpy.ops.mesh.primitive_cube_add(location=(3, 0, 0))\nother = bpy.context.object\n"
     "bpy.context.view_layer.objects.active = None\nbpy.ops.object.join()",
     "hint: object.join needs an active object, now none in OBJECT: run it in with "
     "bpy.context.temp_override(active_object=ob):",
     "with bpy.context.temp_override(active_object=ob, selected_editable_objects=[ob, other]):\n"
     "    bpy.ops.object.join()\nresult = len(bpy.data.objects)", "3"),
    ("object.modifier_apply without an active object",
     "bpy.context.view_layer.objects.active = None\n"
     "bpy.ops.object.modifier_apply(modifier='Bevel')",
     "hint: object.modifier_apply needs an active object, now none in OBJECT",
     "with bpy.context.temp_override(active_object=ob):\n"
     "    bpy.ops.object.modifier_apply(modifier='Bevel')\nresult = len(ob.modifiers)", "0"),
    ("transform.* without a 3D view",
     "with bpy.context.temp_override(window=None, screen=None, area=None, region=None):\n"
     "    bpy.ops.transform.translate(value=(1, 0, 0))",
     "hint: transform.translate needs a 3D view and a selection: set ob.location",
     "ob.location.x += 1", None),
    ("node.* without a node editor", "bpy.ops.node.add_node(type='ShaderNodeMath')",
     "hint: node.add_node needs a node editor, there is none: tree.nodes.new(TYPE)",
     "math = m.node_tree.nodes.new('ShaderNodeMath')", None),
    ("pose.* in object mode", "bpy.ops.pose.select_all(action='SELECT')",
     "hint: pose.select_all needs pose mode, now OBJECT", None, None),
]

# Errors no hint is known for: they come as they are, nothing added.
PLAIN = [
    ("1 / 0", "line 1 of your code\nZeroDivisionError: division by zero\n"),
    ("undefined_name", "line 1 of your code\nNameError: name 'undefined_name' is not defined\n"),
    ("{'a': 1}['b']", "line 1 of your code\nKeyError: 'b'\n"),
    ("raise ValueError('wrong')", "line 1 of your code\nValueError: wrong\n"),
    ("bpy.data.objects[7]", "line 1 of your code\nIndexError: bpy_prop_collection[index]: "
                            "index 7 out of range, size 3\n"),
    ("ob.location.w", None),
    ("bpy.ops.wm.open_mainfile(filepath='out/none.blend')", None),
    ("add('teapot', None)", None),
]


def cli(*argv):
    """Run a client.py command like an agent. Returns (exit code, all it printed)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = client.main(list(argv))
        except SystemExit as ex:
            code = ex.code
        except Exception as ex:  # noqa: BLE001, a crash of the client is a failed check
            code = "raised " + repr(ex)
    return code, out.getvalue() + err.getvalue()


def run(code):
    exit_code, text = cli("run", "--quiet", "-c", code)
    if exit_code:
        raise RuntimeError(text)
    return text


def added(text):
    return [line for line in text.splitlines() if line.startswith(ADDED)]


def printed(text):
    """What a step printed, without the reports of operators ("Info: File exported")."""
    return "\n".join(line for line in text.strip().splitlines() if not line.startswith("Info: "))


def short(text):
    return text.strip().replace("\n", " | ")[-400:]


def fresh():
    run(NEW_SCENE)
    run(SETUP + "ob.modifiers.new('Bevel', 'BEVEL')")


def test_fixes(seen):
    run(NEW_SCENE)
    if run("result = bpy.app.version >= (5, 0, 0)").strip() != "true":
        # The hints translate code of 4.x into 5.x; in Blender 4.x most of that code just runs.
        print("test_fixes: Blender before 5, the hints for code of 4.x are not checked")
        return
    run(SETUP)
    effects = run("result = 'compositor_effects' in bpy.types.Scene.bl_rna.properties").strip()
    for what, code, hint, fix, shown in FIXES:
        if effects != "true" and fix and "compositor_effects" in fix:
            # Blender 5.0 to 5.2 have no compositor effects: the scene's node group is the fix.
            hint, fix = (text.replace("scene.compositor_effects.new('Comp').node_group = tree",
                                      "scene.compositing_node_group = tree") for text in (hint, fix))
        exit_code, text = cli("run", "--quiet", "-c", code)
        seen.append(text)
        ok = exit_code == 1 and hint in text
        fixed = ""
        if ok and fix is not None:
            fix_code, fixed = cli("run", "--quiet", "-c", fix)
            # The fix runs, and without a warning on stderr: no deprecated name either.
            ok = fix_code == 0 and printed(fixed) == (shown or "")
        check("4.x code, the hint names its 5.x fix, which runs: " + what, ok,
              short(text) + (" || fix: " + short(fixed) if fixed else ""))


def test_close(seen):
    fresh()
    for what, code, end in CLOSE:
        exit_code, text = cli("run", "--quiet", "-c", code)
        seen.append(text)
        check("did you mean, " + what, exit_code == 1 and end in text, short(text))
    exit_code, text = cli("run", "--quiet", "-c", "ob.locaton = (0, 0, 1)")
    seen.append(text)
    start = "line 1 of your code\nAttributeError: 'Object' object has no attribute 'locaton'"
    if run("import sys\nresult = sys.version_info >= (3, 12)").strip() == "true":
        check("a typo Python finds itself: its 'Did you mean', nothing added",
              exit_code == 1 and text == start + ". Did you mean: 'location'?\n", short(text))
    else:
        # Python 3.11 (Blender 4.x) names no attribute of Blender itself: the channel does.
        check("a typo Python 3.11 finds nothing for: the close names, location first",
              exit_code == 1 and text.startswith(start + "\nclose: location"), short(text))


def test_polls(seen):
    five = run("result = bpy.app.version >= (5, 0, 0)").strip() == "true"
    for what, code, hint, fix, shown in POLLS:
        if not five and "window=None" in code:
            # Blender 4.x crashes in the poll of transform.* in such an override, even without
            # the channel; there the operator runs without it.
            print("test_polls: Blender before 5, not checked: " + what)
            continue
        fresh()
        exit_code, text = cli("run", "--quiet", "-c", code)
        seen.append(text)
        ok = exit_code == 1 and hint in text
        fixed = ""
        if ok and fix is not None:
            fix_code, fixed = cli("run", "--quiet", "-c", fix)
            ok = fix_code == 0 and printed(fixed) == (shown or "")
        check("poll failed, the hint says what the operator needs: " + what, ok,
              short(text) + (" || fix: " + short(fixed) if fixed else ""))


def test_plain():
    fresh()
    for code, expected in PLAIN:
        exit_code, text = cli("run", "--quiet", "-c", code)
        check("an error without a known fix comes as it is: " + code,
              exit_code == 1 and not added(text) and (expected is None or text == expected),
              short(text))


def test_short(seen):
    hinted = [text for text in seen if added(text)]
    many = [text for text in hinted if len(added(text)) > 2]
    check("at most two lines are added to an error", hinted and not many,
          "%d hinted, %s" % (len(hinted), short(many[0]) if many else ""))
    wide = [line for text in hinted for line in added(text) if len(line) > WIDTH]
    check("every added line is one line of at most %d characters" % WIDTH, not wide,
          "; ".join(wide)[:400])
    last = [text for text in hinted
            if text.rstrip("\n").split("\n")[-len(added(text)):] != added(text)]
    check("the added lines come last, after the message of the error", not last,
          short(last[0]) if last else "")
    # The table of known fixes stays one place, each fix one line: the agent reads every one.
    with open(os.path.join(ROOT, "server.py"), encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    tables = {node.targets[0].id: ast.literal_eval(node.value) for node in tree.body
              if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name) and
              node.targets[0].id in ("FIXES", "POLL")}
    long_lines = [
        text for _key, text in tables.get("FIXES", ()) + tables.get("POLL", ())
        if len("hint: " + text.format("x" * 8, op="object.modifier_apply", mode="EDIT_MESH",
                                       active="Cube.001", compositor="x" * 54)) > WIDTH]
    check("every known fix and poll hint fits in one line of %d characters" % WIDTH,
          len(tables) == 2 and not long_lines, "; ".join(long_lines)[:300])

    trace = ('Traceback (most recent call last):\n'
             '  File "/x/server.py", line 299, in _exec\n'
             '    value = eval(code_compiled, namespace)\n'
             '  File "<ai-first>", line 4, in <module>\n'
             "KeyError: 'bpy_prop_collection[key]: key \"Cubee\" not found'\n"
             "close: Cube\n")
    check("trim_error keeps its line numbers and the added line, last",
          client.trim_error(trace, shift=1) ==
          "line 3 of your code\nKeyError: 'bpy_prop_collection[key]: key \"Cubee\" not found'\n"
          "close: Cube", client.trim_error(trace, shift=1))


def test_robust(work):
    fresh()
    exit_code, text = cli("run", "--quiet", "-c", "class Odd(Exception):\n    def __str__(self):\n"
                                       "        raise RuntimeError('no text')\nraise Odd()")
    check("an error whose message itself fails: the error comes, nothing added, no internal error",
          exit_code == 1 and text.startswith("line 4 of your code\n") and "Odd" in text and
          not added(text) and "Internal error" not in text, short(text))
    # A dict raises its KeyError in C, as a bpy collection does: the subscript of the agent is
    # where it failed, the search asks keys() of it.
    exit_code, text = cli("run", "--quiet", "-c", (
        "class Broken(dict):\n"
        "    def keys(self):\n"
        "        raise RuntimeError('keys broke')\n"
        "broken = Broken()\n"
        "broken['bpy_prop_collection[key]: key \"x\" not found']"))
    check("a failure inside the hint search loses nothing of the error",
          exit_code == 1 and text == "line 5 of your code\n"
          "KeyError: 'bpy_prop_collection[key]: key \"x\" not found'\n", short(text))
    exit_code, text = cli("run", "--quiet", "-c", "calls = []\ndef objects():\n    calls.append(1)\n"
                                       "    return bpy.data.objects\nobjects()['Cubee']")
    calls = run("result = len(calls)").strip()
    check("the hint search only looks things up, it never calls the agent's code again",
          exit_code == 1 and calls == "1" and not added(text),
          "%s calls, %s" % (calls, short(text)))
    run("def find(key):\n    return things[key]\nthings = bpy.data.objects")
    exit_code, text = cli("run", "--quiet", "-c", "def other(key):\n    return mats__[key]\n"
                                       "mats__ = bpy.data.materials\nfind('Cubee')")
    check("a function of an earlier step: no names from this step's code at its columns",
          exit_code == 1 and "KeyError" in text and not added(text), short(text))

    blender = client.Blender()
    try:
        slowest = 0.0
        for code in ("bpy.data.objects['Cubee']", "ob.rotation = 1", "p.inputs['Emission']",
                     "bpy.ops.mesh.primitive_cube_addd()", "bpy.ops.mesh.subdivide()",
                     "bpy.ops.mesh.primitive_cube_add(radius=1)"):
            answer = blender.request(type="exec", code=code, timeout=30)
            slowest = max(slowest, answer.get("ms", 1e9))
        big = ("class Big(dict):\n"
               "    def keys(self):\n"
               "        return ['item%d' % i for i in range(100000)]\n"
               "big = Big()\n"
               "big['bpy_prop_collection[key]: key \"item7x\" not found']")
        answer = blender.request(type="exec", code=big, timeout=30)
    finally:
        blender.close()
    check("a hinted error is answered fast", slowest < 500, "%.1f ms" % slowest)
    check("also with 100000 names to look through",
          not answer["ok"] and "\nclose: item7" in answer["error"] and answer["ms"] < 1500,
          "%s ms, %s" % (answer.get("ms"), short(answer.get("error", ""))))

    time_start = time.monotonic()
    process = subprocess.run(
        [sys.executable, os.path.join(ROOT, "client.py"), "run", "-c",
         "bpy.data.objects['Cubee']"], cwd=work, capture_output=True, text=True, timeout=120)
    check("python3 client.py run: exit 1, the error and its hint on stderr, nothing on stdout",
          process.returncode == 1 and process.stdout == "" and
          process.stderr.endswith("not found'\nclose: Cube\n"),
          "exit %d, %.1f s, %s" % (process.returncode, time.monotonic() - time_start,
                                   short(process.stdout + process.stderr)))


def test_shadowed(seen):
    """A helper's name taken by a variable of the agent (mesh = ob.data, for frame in ...):
    nothing is said then, it is the agent's name; a call to it later gets a hint."""
    run(NEW_SCENE)
    code, text = cli("run", "--quiet", "-c", "for frame, angle in ((1, 30), (12, 50)):\n    pass\n"
                     "mesh = bpy.data.objects['Cube'].data")
    check("a step that takes helpers' names: nothing said, it costs no tokens",
          code == 0 and text == "", text)
    code, text = cli("run", "--quiet", "-c", "x = 2\nframe(['Camera'])")
    seen.append(text)
    check("calling one later: the error and a hint that names the helper and how to get it back",
          code == 1 and text.rstrip().endswith('TypeError: \'int\' object is not callable\n'
                                                'hint: frame is your int, no longer the helper '
                                                'frame(): frame = _aif["frame"]'), short(text))
    code, text = cli("run", "--quiet", "-c", "camera = bpy.data.objects['Camera']\n"
                     "camera((0, -6, 2), (0, 0, 0))")
    check("an object in a helper's name: the hint names its type",
          code == 1 and text.rstrip().endswith('hint: camera is your Object, no longer the helper '
                                                'camera(): camera = _aif["camera"]'), short(text))
    code, text = cli("run", "--quiet", "-c", 'frame = _aif["frame"]\ncamera = _aif["camera"]\n'
                     'mesh = _aif["mesh"]\nresult = frame.__name__')
    check("the helpers back as the hint says", code == 0 and text == '"frame"\n', text)
    code, text = cli("run", "--quiet", "-c", "y = len(3)")
    check("a TypeError of another kind: no such hint", code == 1 and "hint:" not in text,
          short(text))
    code, text = cli("run", "--quiet", "-c", "z = 3\nz()")
    check("a call to a variable that was never a helper: no such hint",
          code == 1 and "hint:" not in text, short(text))


def main():
    blender = blender_path()
    with tempfile.TemporaryDirectory() as directory:
        os.chmod(directory, 0o700)
        os.environ.update(BLENDER_AI_FIRST_DIR=directory, BLENDER_AI_FIRST_PORT="0")
        process, _session = start(blender, directory)
        work = os.path.join(directory, "work")
        os.makedirs(os.path.join(work, "out"))
        os.chdir(work)
        seen = []
        try:
            test_fixes(seen)
            test_close(seen)
            test_polls(seen)
            test_plain()
            test_short(seen)
            test_robust(work)
            test_shadowed(seen)
        finally:
            os.chdir(HERE)
            stop(process)
        check("no Blender of the tests is left running", process.poll() is not None)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
