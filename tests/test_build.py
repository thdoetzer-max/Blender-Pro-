"""Tests for `build FILE`: a scene from YAML or JSON, made by the helpers in a fixed order.

The parser of scene files (a YAML subset, no YAML library needed) is tested without Blender;
then scene files are built: what they describe is there, `check` finds nothing, --code and
--to give code that makes the same scene again, a failing part says where and leaves the scene
as it was.

    python3 tests/test_build.py /path/to/blender       # or a Python with the bpy module
"""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import ROOT, blender_path, check, finish, start, stop  # noqa: E402
from test_helpers import get, new_scene  # noqa: E402
from test_qc import cli  # noqa: E402

sys.path.insert(0, ROOT)
import client  # noqa: E402

VASE = """# A vase on a table, the camera circles it.
frames: 24
render: {width: 320, height: 180, samples: 4, engine: CYCLES}
hdri: studio
materials:
  Wood: {pbr: #6b4a2e, roughness: 0.6}   # a color needs no quotes
  Glaze: {pbr: "#2c6e8f", roughness: 0.15}
objects:
  - add: cylinder
    name: Table
    mat: Wood
    radius: 1.2
    depth: 0.1
  - lathe: [[0, 0], [0.35, 0.02], [0.45, 0.35], [0.22, 0.85],
            [0.3, 1.15], [0, 1.15]]
    name: Vase
    mat: Glaze
    place_on: Table
steps:
  - turntable: [Vase]
    height: 0.35
frame: {objects: [Vase, Table], frames: all}
"""

DROP = """frames: 24
render: {width: 320, height: 180, samples: 4, engine: CYCLES}
world: {color: #9fb4c8, strength: 0.6}
materials:
  Floor: #7a7a7a
  Crate: #b5562f
objects:
  - {light: SUN, name: Sun, energy: 3, rot: [50, 0, 30]}
  - {add: plane, name: Ground, mat: Floor, size: 30, collider: true}
  - {add: cube, name: Box, mat: Crate, loc: [0, 0, 0.5], size: 1, rigid: {shape: BOX}}
  - {add: sphere, name: Ball, mat: #2f63b5, loc: [0.35, 0, 5], radius: 0.45,
     rigid: {shape: SPHERE, mass: 8}}
  - add: cube
    name: Spinner
    mat: Crate
    loc: [3, 0, 0.5]
    key:
      - {frame: 1, rot_z: 0}
      - {frame: 24, rot_z: 180}
camera: {loc: [0, -14, 4], target: [0, 0, 2]}
bake: true
"""

PARSED = [
    ("a: 1\nb: [1, 2, three]\nc: {x: 1, y: '#fff'}\n",
     {"a": 1, "b": [1, 2, "three"], "c": {"x": 1, "y": "#fff"}}),
    ("color: #c0392b  # red\nshort: #fff\n", {"color": "#c0392b", "short": "#fff"}),
    ("objects:\n  - add: cube\n    loc: [0, 0, 1]\n  - add: sphere\n    rigid: {mass: 8}\n",
     {"objects": [{"add": "cube", "loc": [0, 0, 1]}, {"add": "sphere", "rigid": {"mass": 8}}]}),
    ("objects:\n- add: cube\n  key:\n    - {frame: 1}\n    - {frame: 36, interp: BEZIER}\n",
     {"objects": [{"add": "cube", "key": [{"frame": 1}, {"frame": 36, "interp": "BEZIER"}]}]}),
    ("p: [[0, 0],\n    [0.4, 0.3]]\nbake: true\nx: null\ny:\n",
     {"p": [[0, 0], [0.4, 0.3]], "bake": True, "x": None, "y": None}),
    ('{"a": [1, 2], "b": "#fff"}', {"a": [1, 2], "b": "#fff"}),
    ("t: Hello world\nq: \"a: b\"\nr: 'it''s'\nf: 1e3\nn: -0.5\nno: false\n",
     {"t": "Hello world", "q": "a: b", "r": "it's", "f": 1000.0, "n": -0.5, "no": False}),
]
BROKEN = [
    ("a: 1\n  b: 2\n", "s.yaml line 2: indented more than the line before"),
    ("a: [1, 2\n", "s.yaml line 1: a bracket that does not close"),
    ("a: 1\na: 2\n", "s.yaml line 2: the key a a second time"),
    ("a:\n\tb: 1\n", "s.yaml line 2: indent with spaces, not tabs"),
    ("a: {b 1}\n", "s.yaml line 1: {key: value} needs the colon after 'b 1'"),
]


def test_parser():
    wrong = [(text, client.parse_scene_file(text)) for text, want in PARSED
             if client.parse_scene_file(text) != want]
    check("the scene file parser reads mappings, lists, flow, scalars, comments, colors "
          "without quotes, flow over lines, and JSON", not wrong, str(wrong))
    said = []
    for text, want in BROKEN:
        try:
            client.parse_scene_file(text, "s.yaml")
            said.append((text, "no error"))
        except client.SceneFileError as ex:
            if str(ex) != want:
                said.append((text, str(ex)))
    check("a broken file: one line with the file, the line and what is wrong", not said,
          str(said))


def write(name, text):
    with open(name, "w", encoding="utf-8") as fh:
        fh.write(text)
    return name


def test_build():
    write("vase.yaml", VASE)
    code, text = cli("build", "vase.yaml", "--code", "--to", "out/vase.py")
    lines = text.splitlines()
    check("build: a new scene from the file, one line on it, then the code with --code",
          code == 0 and lines[0] == "built vase.yaml: 10 helper calls, the code in out/vase.py"
          and "table = add('cylinder', 'Wood', radius=1.2, depth=0.1, name='Table')" in lines and
          "vase = lathe('Vase', [[0, 0], [0.35, 0.02], [0.45, 0.35], [0.22, 0.85], [0.3, 1.15], "
          "[0, 1.15]], mat='Glaze')" in lines and "place_on(vase, table)" in lines and
          "turntable([vase], height=0.35)" in lines, text)
    found = get('result = sorted(o.name for o in bpy.data.objects if o.type == "MESH")')
    check("what the file describes is there, and only that (a new scene)",
          found == ["Table", "Vase"], str(found))
    code, text = cli("check")
    check("check finds nothing in the built scene", code == 0 and text.strip() == "", text)
    moved = get('cam = bpy.context.scene.camera\nbpy.context.scene.frame_set(1)\n'
                'a = cam.matrix_world.translation.copy()\nbpy.context.scene.frame_set(12)\n'
                'result = round((cam.matrix_world.translation - a).length, 2)')
    check("steps run: the camera circles", isinstance(moved, float) and moved > 1, str(moved))
    with open("out/vase.py", encoding="utf-8") as fh:
        written = fh.read()
    new_scene(1)
    code, text = cli("run", "out/vase.py")
    again = get('result = sorted(o.name for o in bpy.data.objects if o.type == "MESH")')
    check("--to writes code that makes the same scene again with run",
          written.startswith("# built from vase.yaml\nclear(24, fps=24)\n") and code == 0 and
          again == ["Table", "Vase"], text + str(again))

    write("drop.yaml", DROP)
    code, text = cli("build", "drop.yaml")
    check("physics, lights, keys and bake from a file", code == 0 and
          text.startswith("built drop.yaml: 17 helper calls\n+ Ball, Box, "), text)
    fall = get('ball = bpy.data.objects["Ball"]\nbpy.context.scene.frame_set(1)\n'
               'a = ball.matrix_world.translation.z\nbpy.context.scene.frame_set(24)\n'
               'b = ball.matrix_world.translation.z\nspin = bpy.data.objects["Spinner"]\n'
               'result = [round(a - b, 1) > 1, round(math.degrees(spin.rotation_euler.z))]')
    check("the ball falls, the keys turn the spinner", fall == [True, 180], str(fall))
    code, text = cli("check")
    check("check finds no E in it", code == 0 and "E " not in text, text)

    write("scene.json", json.dumps({"frames": 1, "objects": [
        {"add": "cube", "name": "Jay", "mat": "#336699"}],
        "camera": {"loc": [4, -6, 3], "target": [0, 0, 0]}}))
    code, text = cli("build", "scene.json")
    jay = get('result = [o.name for o in bpy.data.objects if o.type == "MESH"]')
    check("a JSON file is a scene file too", code == 0 and jay == ["Jay"], text + str(jay))
    write("more.yaml",
          "objects:\n  - {add: sphere, name: Extra, mat: '#ffffff', loc: [3, 0, 1]}\n")
    code, text = cli("build", "more.yaml", "--add")
    both = get('result = sorted(o.name for o in bpy.data.objects if o.type == "MESH")')
    check("--add builds into the scene as it is", code == 0 and both == ["Extra", "Jay"],
          text + str(both))


def test_errors():
    write("typo.yaml", "frames: 1\nobjekts: []\n")
    code, text = cli("build", "typo.yaml")
    check("a part that does not exist: its name and the one meant",
          code == 1 and "ValueError: no part objekts in a scene (objects?); there are: frames "
          "fps render world hdri sky materials objects camera steps shots frame post bake "
          "accept\n" in text,
          text)
    write("maker.yaml", "objects:\n  - {name: Box, loc: [0, 0, 1]}\n")
    code, text = cli("build", "maker.yaml")
    check("an object without a helper that makes it: which entry, the helpers there are",
          code == 1 and "ValueError: objects[0]: name one of add text lathe tube curve extrude "
          "mesh load light, not none" in text, text)
    build = get('result = sorted(o.name for o in bpy.data.objects)')
    write("half.yaml", "objects:\n  - {add: cube, name: Good}\n"
                       "  - {add: cube, name: Bad, mat: Nope}\n")
    code, text = cli("build", "half.yaml", "--add")
    after = get('result = sorted(o.name for o in bpy.data.objects)')
    check("a part that fails says where, the line of code, the error; the scene stays as it was",
          code == 1 and "objects[1] (Bad): add('cube', 'Nope', name='Bad'): mat 'Nope' is no "
          "material" in text and after == build, text + str(after))
    write("bad.yaml", "objects:\n  - add: cube\n     name: Box\n")
    code, text = cli("build", "bad.yaml")
    check("a file that is no scene file: one line, nothing built",
          code == 1 and text == "bad.yaml line 3: indented more than the line before\n", text)
    code, text = cli("build", "none.yaml")
    check("a file that is not there: one line", code == 1 and
          text == "none.yaml: No such file or directory\n", text)
    code, text = cli("help", "recipes")
    check("help recipes says how a scene file looks", code == 0 and "build FILE" in text and
          "objects [{add:" in text and "recipe [NAME]" in text, text)


def main():
    test_parser()
    blender = blender_path()
    with tempfile.TemporaryDirectory() as directory:
        os.chmod(directory, 0o700)
        os.environ.update(BLENDER_AI_FIRST_DIR=directory, BLENDER_AI_FIRST_PORT="0")
        process, _session = start(blender, directory)
        work = os.path.join(directory, "work")
        os.makedirs(os.path.join(work, "out"))
        os.chdir(work)
        try:
            test_build()
            test_errors()
        finally:
            os.chdir(HERE)
            stop(process)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
