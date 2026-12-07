"""Tests for assets (wave 14): load(), the commands import, export and deliver, and the quality
check external-file.

    python3 tests/test_assets.py /path/to/blender       # or a Python with the bpy module

Starts one headless Blender and drives it through client.py, the way an agent does. Model files
are written by export and read back by import; what comes in is measured.
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import blender_path, check, finish, start, stop  # noqa: E402
from test_helpers import close, get, new_scene  # noqa: E402
from test_qc import cli  # noqa: E402

# A model at a silly scale, as files from elsewhere come: a table 100 times too big, 50 m up.
MODEL = '''
top = add("cube", pbr("Wood", "#8a5636"), "Top", loc=(0, 0, 5075), scale=(100, 60, 5))
leg = add("cylinder", pbr("Steel", "#b0b0b8", 0.3, 1), "Leg", loc=(0, 0, 5035), radius=8, depth=70)
modifier(leg, "BEVEL", width=1)
'''

# The box of an imported root's children, in the world: [low, high].
BOX = '''
root = bpy.data.objects[{name!r}]
low, high = _aif["_asset_box"](root.children_recursive)
result = [[round(v, 3) for v in low], [round(v, 3) for v in high]]
'''


def gate():
    code, text = cli("check")
    return code, sorted(line.split(":")[0] for line in text.splitlines() if line.strip())


def test_export():
    new_scene()
    get(MODEL)
    for ending in ("obj", "glb", "fbx", "usdc", "stl", "ply", "abc"):
        code, text = cli("export", "out/table." + ending)
        check("export out/table.{:s}: one line, read back the same".format(ending),
              code == 0 and text.startswith("out/table.{:s}: 2 meshes".format(ending)) and
              "read back the same" in text and
              os.path.getsize(os.path.join("out", "table." + ending)) > 0, text.strip())
    found = get('result = [len(bpy.data.objects), len(bpy.data.meshes), len(bpy.data.materials)]')
    check("reading back leaves nothing in the scene: 2 objects, 2 meshes, 2 materials",
          found == [2, 2, 2], str(found))
    code, text = cli("export", "out/leg.obj", "--objects", "Le*")
    check("--objects PATTERN: only those", code == 0 and "1 meshes" in text, text.strip())
    code, text = cli("export", "out/table.dae")
    check("a format there is none of: one line with those there are",
          code == 1 and "can not export '.dae'" in text, text.strip()[-90:])


# A model file with one object named Stool.
EXPORT_NAMED = ('clear(1)\nadd("cube", None, "Stool", size=0.5)\n'
                'bpy.ops.object.select_all(action="DESELECT")\n'
                'bpy.data.objects["Stool"].select_set(True)\n'
                'bpy.ops.export_scene.gltf(filepath=os.path.abspath("out/named.glb"), '
                'use_selection=True)')


def test_import_named():
    get(EXPORT_NAMED)
    new_scene()
    code, text = cli("import", "out/named.glb", "--name", "Stool")
    found = get('result = sorted((o.name, o.parent.name if o.parent else None, o.type) '
                'for o in bpy.data.objects)')
    check("--name of an object in the file: the empty takes it, the object stays named apart",
          code == 0 and found == [["Stool", None, "EMPTY"], ["Stool mesh", "Stool", "MESH"]],
          "{} {}".format(text.strip(), found))


def test_import():
    new_scene()
    code, text = cli("import", "out/table.obj", "--size", "2")
    check("import FILE --size 2: one line on what came in, the largest side 2, on the ground",
          code == 0 and text.startswith("table: 2 objects") and "x 2 x" not in text and
          text.strip().endswith("on the ground"), text.strip())
    found = get(BOX.format(name="table"))
    check("its box: 2 m wide, standing on z 0, its middle over 0, 0",
          isinstance(found, list) and abs(found[1][0] - found[0][0] - 2) < 0.01 and
          abs(found[0][2]) < 0.001 and abs(found[0][0] + found[1][0]) < 0.01, str(found))
    code, text = cli("import", "out/table.glb", "--size", "1", "--at", "5,0,1", "--name", "Desk")
    found = get(BOX.format(name="Desk"))
    check("--at 5,0,1 --name Desk: its middle over x 5, standing on z 1, named so",
          code == 0 and text.startswith("Desk:") and isinstance(found, list) and
          abs((found[0][0] + found[1][0]) / 2 - 5) < 0.01 and abs(found[0][2] - 1) < 0.001,
          "{} {}".format(text.strip(), found))
    found = get('result = sorted({s.material.name.split(".")[0] for o in '
                'bpy.data.objects["Desk"].children_recursive for s in o.material_slots if s.material})')
    check("a glb brings its materials", found == ["Steel", "Wood"], str(found))
    first = get('result = len(bpy.data.objects["table"].children_recursive)')
    code, text = cli("import", "out/table.obj", "--size", "2")
    found = get('result = sorted(o.name for o in bpy.data.objects if o.parent is None)')
    check("import again with the same name replaces it: one table", found == ["Desk", "table"],
          str(found))
    again = get('result = len(bpy.data.objects["table"].children_recursive)')
    check("and what came in the first time goes with it: no second model in its place",
          code == 0 and again == first and text.startswith("table: 2 objects"),
          "{} -> {}: {}".format(first, again, text.strip()))
    get('bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath("out/props.blend"), copy=True)')
    new_scene()
    found = get('root = load("out/props.blend", name="Props")\n'
                'result = len(root.children_recursive)')
    check("load(a .blend): its objects come in under one empty", isinstance(found, int) and
          found >= 4, str(found))
    code, text = cli("import", "out/nothing.obj")
    check("a file that is not there: one line", code == 1 and "no file out/nothing.obj" in text,
          text.strip()[-60:])


def test_deliver():
    new_scene()
    outside = os.path.join(os.path.dirname(os.getcwd()), "far", "wood.png")
    os.makedirs(os.path.dirname(outside), exist_ok=True)
    get('image = bpy.data.images.new("w", 4, 4)\nimage.filepath_raw = {!r}\n'
        'image.file_format = "PNG"\nimage.save()\nbpy.data.images.remove(image)\n'
        'add("plane", texture("Board", {!r}), "Board")\ncamera((0, -5, 3), (0, 0, 0))\n'
        'light("SUN", "Sun", 3)\n'
        'bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath("out/scene.blend"))'.format(
            outside, outside))
    check("a texture outside the folder of the .blend: W external-file",
          "W external-file" in gate()[1], str(gate()))
    code, text = cli("deliver", "out/final.blend")
    check("deliver FILE: one line, the texture packed into the .blend",
          code == 0 and "1 files packed" in text and os.path.isfile("out/final.blend"),
          text.strip())
    check("after deliver: no external file", "W external-file" not in gate()[1], str(gate()))
    code, text = cli("deliver", "out/final.zip")
    check("deliver writes a .blend: one line", code == 1 and "deliver writes a .blend" in text,
          text.strip())


def test_help():
    code, text = cli("help", "assets")
    check("help assets: load, import, export, deliver",
          code == 0 and all(w in text for w in ("\n  load(", "\n  import FILE", "\n  export FILE",
                                                 "\n  deliver FILE")), text[:200])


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
            for test in (test_export, test_import, test_import_named, test_deliver, test_help):
                test()
        finally:
            os.chdir(HERE)
            stop(process)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
