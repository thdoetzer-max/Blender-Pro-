"""Tests for the command api of client.py: Blender's Python API, looked up in the Blender that runs.

    python3 tests/test_api.py /path/to/blender       # or a Python with the bpy module

An agent remembers the API of Blender 4.x and older, Blender 5 renamed and removed much of it.
`api` answers from the running Blender: what a type has, what a node takes, what an operator
takes, where a name is, which enum items really work. Starts one headless AI-first Blender and
drives it through client.py, the way an agent does. Every answer has to be short, a wrong name
has to cost one line with the names that come close, and nothing of a lookup may stay in the
file.
"""
import contextlib
import io
import json
import os
import re
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import blender_path, check, finish, start, stop  # noqa: E402
import client  # noqa: E402

NEW_FILE = "bpy.ops.wm.read_homefile(use_factory_startup=True)"
# The most an answer may cost: _API_CHARS of kit.py and the line that says how much more there
# is. About 600 tokens, what a step that fails on a wrong name costs with its trace and the
# second try; the Principled BSDF, all inputs, takes 1438.
ANSWER_LIMIT = 2600
# How many data-blocks of each kind the file has, to see that a lookup leaves nothing behind.
COUNTS = ("result = {p.identifier: len(getattr(bpy.data, p.identifier)) "
          "for p in bpy.data.bl_rna.properties if p.type == 'COLLECTION'}")
# (arguments, characters, exit code) of each answer, printed at the end.
sizes = []


def cli(*argv):
    """Run a client.py command like an agent. Returns (exit code, what it printed)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = client.main(list(argv))
        except SystemExit as ex:
            code = ex.code
        except Exception as ex:  # noqa: BLE001, a check that expects an exit code then fails
            code = "raised " + repr(ex)
    return code, out.getvalue() + err.getvalue()


# Blender 5 or newer: what the API tests expect of it (main sets it).
FIVE = True


def api(*argv):
    """`api ...`: (exit code, its lines), its size noted."""
    code, text = cli("api", *argv)
    sizes.append((" ".join(argv), len(text), code))
    return code, text.splitlines()


def value(code):
    exit_code, text = cli("run", "-c", code)
    if exit_code:
        raise RuntimeError(text)
    return json.loads(text)


def short(lines):
    text = " | ".join(lines)
    return text if len(text) < 600 else text[:600] + " ..."


def starting(lines, prefix):
    return [line for line in lines if line.startswith(prefix)]


def after(lines, head, count):
    """The `count` lines after the line `head`, [] when there is none."""
    return lines[lines.index(head) + 1:lines.index(head) + 1 + count] if head in lines else []


def test_before_5():
    """Blender 4.2 to 4.5: what api finds there, without what test_node, test_find and
    test_types expect of the API of 5.x (Menu inputs, channelbags, deprecations)."""
    code, lines = api("ShaderNodeBsdfPrincipled")
    check("before Blender 5: api NODE_TYPE lists the inputs of a new node",
          code == 0 and any(line.startswith("  Base Color") or "Base Color" in line
                            for line in lines), short(lines))
    code, lines = api("find", "fcurves")
    check("api find fcurves finds Action.fcurves, where the F-curves of 4.x are",
          code == 0 and "Action.fcurves: FCurve[]" in lines, short(lines))
    code, lines = api("Scene", "--grep", "frame_end")
    check("api TYPE --grep: the properties of a type", code == 0 and
          any("frame_end" in line for line in lines), short(lines))


def test_node():
    code, lines = api("ShaderNodeBsdfPrincipled")
    check("api NODE_TYPE: the inputs of a new node with their types and defaults",
          code == 0 and "Base Color: Color =(0.8, 0.8, 0.8, 1)" in lines and
          "Roughness: FloatFactor =0.5" in lines, short(lines))
    # Blender 4.0 renamed the input Emission of the Principled BSDF to Emission Color.
    check("Principled BSDF: Emission Color, no plain Emission input as in Blender 3",
          starting(lines, "Emission Color: Color") and not starting(lines, "Emission:"),
          short(lines))
    check("and its output, a node's settings with the value a new node has",
          after(lines, "outputs:", 1) == ["BSDF: Shader"] and
          "subsurface_method: enum {BURLEY RANDOM_WALK RANDOM_WALK_SKIN RANDOM_WALK_LEGACY} "
          "=RANDOM_WALK" in lines, short(lines))
    check("an input the node does not use now is marked off",
          starting(lines, "Subsurface IOR: ") == ["Subsurface IOR: FloatFactor =1.4 off"],
          short(starting(lines, "Subsurface IOR")))
    code, lines = api("ShaderNodeMath")
    check("inputs with the same name come with their index",
          after(lines, "inputs:", 2) == ["[0] Value: Float =0.5", "[1] Value: Float =0.5"],
          short(lines))
    # Blender 5 moved the glare type of the compositor from a property to a menu input.
    code, lines = api("CompositorNodeGlare", "--grep", "type")
    check("a menu input lists the items it takes, compositor nodes work too",
          code == 0 and any("Type: Menu {" in line and "'Bloom'" in line and "'Fog Glow'" in line
                            for line in lines), short(lines))
    code, lines = api("GeometryNodeStoreNamedAttribute", "--grep", "data_type")
    check("the enum of a geometry node lists the items Blender fills in when asked (FLOAT2)",
          code == 0 and any(line.startswith("data_type: enum {") and "FLOAT2" in line and
                            "BYTE_COLOR" in line for line in lines), short(lines))


def test_find():
    code, lines = api("find", "fcurves")
    # Blender 5 keeps the F-curves of an action in channelbags: Action.fcurves is gone.
    check("api find fcurves: ActionChannelbag.fcurves first, where the F-curves of 5.x are",
          code == 0 and lines[:1] == ["ActionChannelbag.fcurves: FCurve[]"] and
          not starting(lines, "Action.fcurves"), short(lines))
    check("a property is named where it is defined, not in every type that inherits it",
          code == 0 and starting(lines, "type FCurveSample") and
          not starting(lines, "FCurveSample.co"), short(lines))
    code, lines = api("find", "emission", "color")
    # Blender 5.4 adds ShaderNodeBsdfOpenPBR, with an input of that name too.
    check("api find searches the inputs of nodes too",
          code == 0 and "ShaderNodeBsdfPrincipled input Emission Color: Color" in lines[:2],
          short(lines))
    code, lines = api("find", "from_pydata")
    check("and what Blender's own Python adds to a type",
          code == 0 and lines == ["Mesh.from_pydata (python)"], short(lines))
    code, lines = api("find", "obj_export")
    check("and operators", code == 0 and "op wm.obj_export" in lines, short(lines))
    code, lines = api("find", "color")
    check("a long list is cut and says how many lines are left out",
          code == 0 and len(lines) == 31 and
          re.fullmatch(r"\.\.\. \d+ more lines: a longer TEXT, or --full", lines[-1]),
          lines[-1] if lines else "")


def test_enums():
    static = value("result = [i.identifier for i in "
                   "bpy.types.RenderSettings.bl_rna.properties['engine'].enum_items]")
    code, lines = api("RenderSettings.engine")
    # bl_rna asks the list without a context: Blender 5 names EEVEE alone there. EEVEE is
    # BLENDER_EEVEE_NEXT in Blender 4.2 to 4.5.
    eevee = value("result = 'BLENDER_EEVEE' if bpy.app.version >= (5, 0, 0) else "
                  "'BLENDER_EEVEE_NEXT'")
    check("api RenderSettings.engine lists CYCLES and WORKBENCH, which bl_rna leaves out",
          code == 0 and "CYCLES" not in static and lines[:1] == [
              "RenderSettings.engine: enum {{{0:s} BLENDER_WORKBENCH CYCLES}} "
              "={0:s}".format(eevee)] and lines[1:2] == ["  Engine to use for rendering"],
          "bl_rna: %s; %s" % (static, short(lines)))
    code, lines = api("Scene.render", "--grep", "engine")
    check("a path follows pointers: Scene.render is RenderSettings",
          code == 0 and lines[0].startswith("Scene.render -> RenderSettings") and any(
              line.startswith("engine: enum {{{:s} BLENDER_WORKBENCH CYCLES}}".format(eevee))
              for line in lines), short(lines))
    code, lines = api("UnitSettings.length_unit")
    check("a stand-in item (DEFAULT) is replaced by the ones that work, no default that fails",
          code == 0 and "METERS" in lines[0] and "DEFAULT" not in lines[0] and "=" not in lines[0],
          short(lines))
    code, lines = api("ImageFormatSettings.color_depth")
    check("items that need other settings are told apart",
          code == 0 and re.match(r"ImageFormatSettings.color_depth: enum \{8 16\} \(with other "
                                 r"settings: 10 12 32\)", lines[0]), short(lines))
    code, lines = api("NodeTreeInterface.new_socket")
    check("a function: its call, and the items of an enum parameter that Blender fills in",
          code == 0 and lines[0].startswith("NodeTreeInterface.new_socket(name, description='', "
                                            "in_out=INPUT, socket_type, parent=None) -> ") and
          any(line.startswith("  socket_type: {") and "NodeSocketFloat " in line and
              "NodeSocketGeometry" in line for line in lines), short(lines))


def test_types():
    # use_nodes: deprecated in 5.0, so in every version tested (compositing_node_group only
    # from 5.3 on).
    deprecated = value("result = [bpy.types.Scene.bl_rna.properties[n].is_deprecated "
                       "for n in ('use_nodes', 'camera')]")
    code, lines = api("Scene", "--grep", "nodes")
    check("a deprecated property says so, since when, until when and what instead",
          deprecated == [True, False] and code == 0 and any(
              line.startswith("use_nodes: bool =False DEPRECATED since 5.0, removed in 6.0: ")
              for line in lines), "%s; %s" % (deprecated, short(lines)))
    code, lines = api("Scene.use_nodes")
    check("one property alone too, with what it is for",
          code == 0 and "DEPRECATED since 5.0" in lines[0] and len(lines) == 2, short(lines))
    code, lines = api("Scene")
    check("api TYPE: its own properties with types, defaults and limits, what it inherits in one "
          "line", code == 0 and "frame_end: int time =250 0..1048574" in lines and
          "camera: Object" in lines and lines[-1].startswith("+ ") and
          lines[-1].endswith(" of ID: api ID"), short(lines[-3:]))
    check("a long type is cut, the line says how to get the rest",
          any(re.fullmatch(r"\.\.\. \d+ more lines: --grep TEXT or --full", line)
              for line in lines), short(lines[-3:]))
    code, full = api("Scene", "--full")
    check("--full shows all of it", code == 0 and len(full) > len(lines) and not any(
        "more lines" in line for line in full), "%d lines" % len(full))
    code, lines = api("Object", "--grep", "rotation_euler")
    check("--grep: only what has the text, angles say they are radians",
          code == 0 and starting(lines, "rotation_euler: float[3] radians =(0, 0, 0)") and
          all("rotation_euler" in line or line.startswith("  ") for line in lines[1:]),
          short(lines))
    code, lines = api("Scene.eevee")
    check("api Scene.eevee lists the struct the pointer leads to",
          code == 0 and lines[0].startswith("Scene.eevee -> SceneEEVEE") and
          starting(lines, "taa_render_samples: int "), short(lines[:3]))
    code, lines = api("ActionChannelbag.fcurves")
    check("a collection: how to add to it and what its items are",
          code == 0 and "fcurves.new(data_path, index=0, group_name='') -> FCurve" in lines and
          "  items: api FCurve" in lines, short(lines))
    code, lines = api("Mesh.from_pydata")
    check("what Blender's own Python adds: its call and doc",
          code == 0 and lines[:1] == ["Mesh.from_pydata(vertices, edges, faces, shade_flat=True)"],
          short(lines))
    code, lines = api("bpy.context.scene.render.engine")
    check("bpy.context. paths go by what is there", code == 0 and "CYCLES" in lines[0],
          short(lines))
    code, lines = api("scene.frame_end")
    check("a type in other case is found when it is the only one",
          code == 0 and lines[0].startswith("Scene.frame_end: int"), short(lines))


def test_operators():
    code, lines = api("op", "wm.obj_export")
    check("api op wm.obj_export: its parameters with types, defaults and items",
          code == 0 and lines[0].startswith("wm.obj_export: ") and
          "filepath: str file_path" in lines and
          "forward_axis: enum {X Y Z NEGATIVE_X NEGATIVE_Y NEGATIVE_Z} =NEGATIVE_Z" in lines,
          short(lines))
    check("without the hidden ones of the file browser (filter_*)",
          code == 0 and "filepath: str file_path" in lines and
          not [line for line in lines if line.startswith(("filter_", "check_existing"))],
          short(lines))
    code_other, other = api("wm.obj_export")
    check("op may be left out", code == code_other == 0 and other == lines, short(other))
    value("bpy.context.view_layer.objects.active = None\nresult = 0")
    code, lines = api("op", "object.modifier_add")
    modifiers = value("result = sum(len(ob.modifiers) for ob in bpy.data.objects)")
    check("an operator that does not run here says why, as Blender would, and nothing runs",
          code == 0 and lines[0].endswith("; poll fails here: Context missing active object") and
          modifiers == 0, "%s; %d modifiers" % (short(lines[:1]), modifiers))
    check("one parameter: all its items, 83 modifier types", code == 0 and len(lines) == 2 and
          all(kind in lines[1] for kind in ("SUBSURF", "WIREFRAME", "PARTICLE_SYSTEM")) and
          "more}" not in lines[1], short(lines))
    code, lines = api("bpy.context.object")
    check("a path through the context to nothing says that it is None now",
          code == 1 and lines == ["Context.object is None now"], short(lines))


def test_unknown():
    code, lines = api("Scene.eevvee")
    check("a wrong name: one line with the names that come close, exit 1",
          code == 1 and lines == ["no Scene.eevvee, close: eevee"], short(lines))
    code, lines = api("Principled")
    check("a part of a type name finds the types that have it",
          code == 1 and len(lines) == 1 and "close: ShaderNodeBsdfPrincipled" in lines[0],
          short(lines))
    code, lines = api("op", "wm.obj_exprot")
    check("an operator too", code == 1 and len(lines) == 1 and
          lines[0].startswith("no op wm.obj_exprot, close: wm.obj_export"), short(lines))
    code, lines = api("find", "Emision_Color")
    check("find with nothing found names what comes close",
          code == 1 and len(lines) == 1 and "close: Emission Color" in lines[0], short(lines))
    code, lines = api("Scene.render.engine.x")
    check("a path past a value says so", code == 1 and lines == [
        "RenderSettings.engine is enum, it has no x"], short(lines))


def test_reload():
    """Reading a file registers the types of add-ons again. A pointer an add-on defined in Python
    can then lead to a type that is freed (WindowManager.addon_tags of the extensions), and
    reading its fixed_type ends Blender: api takes the type from its definition instead."""
    cli("run", "-c", NEW_FILE)
    code, lines = api("find", "tags")
    code_wm, lines_wm = api("WindowManager", "--full")
    alive = cli("ping")[0] == 0
    check("api after a file was read: find and a type with pointers of add-ons, Blender lives",
          alive and code == 0 and code_wm == 0 and "AssetMetaData.tags: AssetTag[]" in lines and
          # The extensions add-on defines it; its type is named, not read from the freed one.
          all(": " in line for line in lines_wm if line.startswith("addon_tags")),
          "alive %s; %s" % (alive, short(lines)))
    code, lines = api("Scene.cycles", "--grep", "samples")
    check("a pointer an add-on defined leads to its type: Scene.cycles",
          code == 0 and lines[0].startswith("Scene.cycles -> CyclesRenderSettings") and
          starting(lines, "samples: int "), short(lines))


def test_leftovers():
    """Nothing of a lookup stays in the file: the node trees it makes, nor what their nodes
    load (String to Curves loads a font). From a file just read: a lookup before could have
    left the font already."""
    cli("run", "-c", NEW_FILE)
    before = value(COUNTS)
    codes = [api(*argv)[0] for argv in (
        ("ShaderNodeBsdfPrincipled",), ("find", "emission", "color"),
        ("NodeTreeInterfaceSocket.socket_type",), ("GeometryNodeStringToCurves",),
        ("CompositorNodeGlare",), ("op", "wm.obj_export"))]
    later = value(COUNTS)
    check("api leaves nothing in bpy.data, also after find made a node of every type",
          codes == [0] * 6 and before == later, "%s %s" % (codes, {
              name: (before[name], later.get(name)) for name in before
              if before[name] != later.get(name)}))


def test_cost():
    code, text = cli("help", "api")
    check("help api: its entry with all its options",
          code == 0 and text.startswith("api NAME [--grep TEXT] [--full] | api op ID | "
                                        "api find TEXT   "), short(text.splitlines()))
    blender = client.Blender()
    try:
        usage = client.Usage(blender)
        before = usage.read()["requests"]
        cli("api", "Scene.frame_end")
        sent = usage.read()["requests"] - before
    finally:
        blender.close()
    check("an answer is one request to Blender", sent == 1, "%d requests" % sent)
    answers = [(argv, size) for argv, size, code in sizes if "--full" not in argv]
    largest = max(answers, key=lambda item: item[1])
    check("every answer stays under %d characters, the long ones are cut" % ANSWER_LIMIT,
          len([code for _argv, _size, code in sizes if code == 0]) >= (30 if FIVE else 15) and
          all(size <= ANSWER_LIMIT for _argv, size in answers), "largest: api %s, %d" % largest)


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
            cli("run", "-c", NEW_FILE)
            global FIVE
            FIVE = value("result = bpy.app.version >= (5, 0, 0)")
            if FIVE:
                tests = (test_node, test_find, test_enums, test_types)
            else:
                tests = (test_before_5, test_enums)
            for test in tests + (test_operators, test_unknown, test_reload, test_leftovers,
                                 test_cost):
                test()
        finally:
            os.chdir(HERE)
            stop(process)
        check("no Blender of the tests is left running", process.poll() is not None)
    print("characters of each answer: " + ", ".join(
        "api {:s} {:d}".format(argv, size) for argv, size, _code in sizes))
    return finish()


if __name__ == "__main__":
    sys.exit(main())
