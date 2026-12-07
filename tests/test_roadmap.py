"""Tests for the items of the roadmap that were left (wave 21): pick, look --views and
--shading, render_setup(engine="AUTO"), append(), progress() and the checks z-fight, intersect,
mesh-health and tiny-subject.

    python3 tests/test_roadmap.py /path/to/blender       # or a Python with the bpy module

Starts one headless Blender and drives it through client.py, the way an agent does.
"""
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import ROOT, blender_path, check, finish, start, stop  # noqa: E402
from test_helpers import get, new_scene  # noqa: E402
from test_qc import cli, gate  # noqa: E402

SCENE = '''
add("plane", pbr("Floor", "#808080"), "Ground", size=40)
add("cube", pbr("Gray", "#909090"), "Box", loc=(0, 0, 1))
add("sphere", pbr("Blue", "#2040c0"), "Ball", loc=(2.5, 0, 0.8), radius=0.8)
camera((6, -8, 4), (1, 0, 0.8))
light("SUN", "Sun", 3, rot=(50, 0, 30))
render_setup(320, 180, samples=4, engine="CYCLES")
'''

# Mean color of a picture, and the share of pixels that are clearly red.
COLORS = '''
px = aif_pixels(os.path.abspath({!r}))[:, :, :3]
red = (px[:, :, 0] > 0.5) & (px[:, :, 1] < 0.25) & (px[:, :, 2] < 0.25)
result = [[round(float(v), 3) for v in px.mean(axis=(0, 1))], round(float(red.mean()), 4),
          list(px.shape[:2])]
'''

DIFFER = '''
import numpy as np
a = aif_pixels(os.path.abspath({!r}))[:, :, :3]
b = aif_pixels(os.path.abspath({!r}))[:, :, :3]
result = round(float(np.abs(a - b).mean()), 4) if a.shape == b.shape else -1
'''

COUNTS = ('result = [len(bpy.data.objects), len(bpy.data.cameras), len(bpy.data.meshes), '
          'len(bpy.data.materials)]')


def test_pick():
    new_scene(8)
    get(SCENE)
    code, text = cli("pick", "240", "120")
    check("pick X Y: the object there, the point, its distance, which way it faces, material",
          code == 0 and text.startswith("240 120: Box at (1, ") and "m from the camera" in text
          and "faces (1, 0, 0)" in text and text.strip().endswith("material Gray"), text.strip())
    code, text = cli("pick", "3", "3")
    check("pick on the sky: nothing, the background", code == 0 and
          text.strip() == "3 3: nothing, the background (world)", text.strip())
    code, text = cli("pick", "700", "3")
    check("pick outside the picture: one line with its size", code == 1 and
          "outside the picture of 480x270" in text and len(text.strip().split("\n")) <= 2,
          text.strip())
    code, text = cli("pick", "120", "60", "--width", "240")
    check("--width: the pixels of a smaller picture, the same place",
          code == 0 and text.startswith("120 60: Box at (1, "), text.strip())
    get('ball = bpy.data.objects["Ball"]\nkey(ball, 1, location=(2.5, 0, 0.8))\n'
        'key(ball, 8, location=(-6, 0, 0.8))')
    first = cli("pick", "330", "150", "--frame", "1")[1]
    last = cli("pick", "330", "150", "--frame", "8")[1]
    now = get("result = bpy.context.scene.frame_current")
    check("pick --frame N: what is there in that frame, the frame put back after",
          "Ball" in first and "Ball" not in last and now == 1, "{} | {} | {}".format(
              first.strip(), last.strip(), now))
    get('ball.animation_data_clear()\nball.location = (2.5, 0, 0.8)\n'
        'cam = bpy.data.objects["Camera"]\ncam.data.type = "ORTHO"\ncam.data.ortho_scale = 12')
    code, text = cli("pick", "240", "135")
    check("an orthographic camera: picked along its view", code == 0 and
          " at (" in text and "m from the camera" in text, text.strip())
    get('cam.data.type = "PERSP"')


def test_views():
    before = get(COUNTS)
    code, text = cli("look", "out/views.jpg", "--views")
    found = get(COLORS.format("out/views.jpg"))
    after = get(COUNTS)
    check("look --views: one picture of four cells and a line between, as wide as asked",
          code == 0 and text.strip() == "out/views.jpg 482x272", text.strip())
    check("the camera is a red cone in the three side views (nothing else is red)",
          isinstance(found, list) and found[1] > 0.0005, str(found))
    check("and nothing of it is left in the scene", before == after, "{} -> {}".format(
        before, after))
    get('bpy.data.objects["Camera"].hide_render = False\n'
        'bpy.context.scene.camera = None')
    code, text = cli("look", "out/nocam.jpg", "--views")
    check("without a camera: the three sides, the camera's cell dark",
          code == 0 and text.strip().startswith("out/nocam.jpg"), text.strip())
    get('bpy.context.scene.camera = bpy.data.objects["Camera"]')


def test_shading():
    cli("look", "out/fast.jpg", "--fast")
    differ = {}
    for mode in ("random", "xray", "matcap", "flat", "cavity", "texture"):
        code, text = cli("look", "out/{:s}.jpg".format(mode), "--shading", mode)
        differ[mode] = get(DIFFER.format("out/fast.jpg", "out/{:s}.jpg".format(mode))) \
            if code == 0 else text.strip()
    check("look --shading MODE: each mode a picture; random, xray, matcap, flat differ from "
          "--fast", all(isinstance(v, float) for v in differ.values()) and
          all(differ[m] > 0.005 for m in ("random", "xray", "matcap", "flat")), str(differ))
    get('add("sphere", pbr("Hidden", "#20c020"), "Hidden", loc=(-0.2, 0.2, 1), radius=0.6)')
    cli("look", "out/solid.jpg", "--fast")
    cli("look", "out/through.jpg", "--shading", "xray")
    green = ('px = aif_pixels(os.path.abspath({!r}))[:, :, :3]\n'
             'result = round(float(((px[:, :, 1] > px[:, :, 0] + 0.08) & '
             '(px[:, :, 1] > px[:, :, 2] + 0.08)).mean()), 4)')
    hidden = [get(green.format("out/solid.jpg")), get(green.format("out/through.jpg"))]
    check("--shading xray shows what the box hides", hidden[0] < 0.0002 and hidden[1] > 0.002,
          str(hidden))
    get('delete("Hidden")')
    code, text = cli("look", "out/x.jpg", "--shading", "toon")
    check("an unknown mode: one line with the modes there are", code == 1 and
          "no shading 'toon': cavity flat matcap random texture xray" in text, text.strip())


def test_auto_engine():
    # BLENDER_EEVEE_NEXT in Blender 4.2 to 4.5.
    eevee = get("result = 'BLENDER_EEVEE' if bpy.app.version >= (5, 0, 0) else "
                "'BLENDER_EEVEE_NEXT'")
    found = get('result = [render_setup(64, 36, engine="auto"), _aif["_gpu_device"]()]')
    expect = "CYCLES" if found and found[1] in (None, "SOFTWARE") else eevee
    check("engine AUTO: Cycles where the GPU is software (llvmpipe) or none, EEVEE on a real one",
          isinstance(found, list) and found[0] == expect, str(found))
    found = get('real = _aif["_gpu_device"]\n_aif["_gpu_device"] = lambda: "NVIDIA"\n'
                'try:\n    result = render_setup(64, 36, engine="AUTO")\n'
                'finally:\n    _aif["_gpu_device"] = real')
    check("and EEVEE when the GPU is a real one", found == eevee, str(found))
    code, text = cli("run", "--quiet", "-c", 'render_setup(64, 36, engine="fast")')
    check("an unknown engine names AUTO among them", code == 1 and
          "use EEVEE, CYCLES, WORKBENCH or AUTO" in text, text.strip()[-120:])
    soft = ('real = _aif["_gpu_device"]\n_aif["_gpu_device"] = lambda: "SOFTWARE"\ntry:\n'
            '{}\nfinally:\n    _aif["_gpu_device"] = real')
    new_scene(1)
    code, text = cli("run", "-c", soft.format(
        '    result = [render_setup(64, 36)]\n'
        '    add("sphere", toon("Toon", "#e63946", "#7b1e26"), "Ball")\n'
        '    result.append(bpy.context.scene.render.engine)'))
    check("AUTO is the default; toon() moves a scene AUTO set to Cycles to EEVEE (Cycles has no "
          "Shader to RGB, toon would lose its two tones), and says so",
          code == 0 and text.startswith("toon(): the scene renders with EEVEE now, Cycles has no "
                                        "toon shading\n[\"CYCLES\",\"%s\"]" % eevee), text)
    found = get(soft.format('    result = render_setup(64, 36)'))
    check("AUTO takes EEVEE where toon materials are in use already", found == eevee,
          str(found))
    found = get('render_setup(64, 36, engine="CYCLES")\ntoon("Toon", "#e63946", "#7b1e26")\n'
                'result = bpy.context.scene.render.engine')
    code, text = cli("check")
    check("an engine chosen by name stays; check says toon loses its tones in Cycles: E",
          found == "CYCLES" and code == 1 and "E toon-cycles: toon materials lose their two "
          "tones in Cycles (no Shader to RGB there): Toon; render_setup(..., engine=\"EEVEE\")"
          in text, text)
    new_scene(8)
    get(SCENE)


def test_append():
    get('mat = pbr("Gold", "#ffcc00", metallic=1)\n'
        'add("torus", mat, "Ring", loc=(5, 5, 1))\n'
        'bpy.data.worlds.new("Night").use_fake_user = True\n'
        'bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath("out/library.blend"), copy=True)')
    new_scene()
    get('add("cube", pbr("Gold", "#808080"), "Box", loc=(0, 0, 1))')
    code, text = cli("run", "--quiet", "-c", 'append("out/library.blend")')
    check("append(path): what the file has, by kind, in a few lines", code == 0 and
          "materials" in text and "Gold" in text and "objects" in text and "Ring" in text and
          len(text.strip().split("\n")) <= 8, text.strip())
    found = get('came = append("out/library.blend", "materials", "Gold")\n'
                'box = bpy.data.objects["Box"]\n'
                'result = [[m.name for m in came], box.material_slots[0].material.name, '
                'sorted(m.name for m in bpy.data.materials if m.name.startswith("Gold")), '
                'round(box.material_slots[0].material.metallic, 2)]')
    check("append a material whose name exists: it replaces the old one, the box uses it",
          found == [["Gold"], "Gold", ["Gold"], 1.0], str(found))
    found = get('came = append("out/library.blend", "objects", ["Ring"])\n'
                'result = [[o.name for o in came], "Ring" in bpy.context.scene.objects]')
    check("append objects: into the scene", found == [["Ring"], True], str(found))
    code, text = cli("run", "--quiet", "-c", 'append("out/library.blend", "worlds", "Nite")')
    check("a name the file has not: one line with the close names", code == 1 and
          "has no worlds 'Nite', close: Night" in text, text.strip()[-120:])


def test_progress(work):
    started = time.monotonic()
    code, text = cli("run", "-c", "import time\nfor i in range(12):\n"
                     "    progress(i + 1, 12, 'parts')\n    time.sleep(1)")
    lines = [line for line in text.split("\n") if line.startswith("... ")]
    check("progress() in a long step: a line after 5 s, one every 10 s at most",
          code == 0 and 1 <= len(lines) <= 2 and lines[0].startswith("... ") and
          "/12 parts after 5 s" in lines[0], "{} ({:.0f} s)".format(lines, time.monotonic() -
                                                                     started))
    code, text = cli("run", "-c", "import time\ntime.sleep(3)\nresult = 1")
    check("a short step: no such line", code == 0 and "..." not in text, text.strip())
    code, text = cli("run", "--timeout", "3", "-c", "import time\nfor i in range(30):\n"
                     "    progress(i + 1, 30, 'steps')\n    time.sleep(0.5)")
    check("a step stopped by its timeout says how far it got",
          code == 1 and "stopped after 3 s at " in text and "/30 steps" in text, text.strip())
    environ = dict(os.environ)
    process = subprocess.Popen(
        [sys.executable, os.path.join(ROOT, "client.py"), "run", "-c",
         "import time\nfor i in range(60):\n    progress(i + 1, 60, 'steps')\n    "
         "time.sleep(0.25)"], cwd=work, env=environ, stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, text=True)
    time.sleep(7)
    process.kill()
    seen = process.communicate()[0]
    code, text = cli("ping")
    check("a client killed by the agent's tool: what it printed shows how far, the next "
          "command says where it stopped", "... " in seen and "/60 steps after" in seen and
          "previous step stopped: its client left after" in text and " at " in text and
          "/60 steps" in text, "{!r} | {}".format(seen.strip(), text.strip()))


def test_checks():
    new_scene(8)
    get(SCENE)
    get('add("plane", pbr("Rug", "#a03030"), "Rug", loc=(0, -2.5, 0), size=2)')
    code, findings = gate()
    check("z-fight: a rug in the plane of the floor", "W z-fight" in findings, str(findings))
    code, text = cli("check")
    check("it names both and the fix", "Ground and Rug" in text and "1 mm" in text,
          text.strip())
    get('bpy.data.objects["Rug"].location.z = 0.002')
    code, findings = gate()
    check("2 mm above it: no z-fight; a box on the floor is none either",
          "W z-fight" not in findings, str(findings))
    get('delete("Rug")\n'
        'add("cube", pbr("Wall", "#c0c0c0"), "Wall", loc=(-3, 0, 1), scale=(0.2, 2, 1))\n'
        'ball = bpy.data.objects["Ball"]\nkey(ball, 1, location=(2.5, 0, 0.8))\n'
        'key(ball, 8, location=(-6, 0, 0.8))')
    code, text = cli("check")
    check("intersect: a ball that moves through a wall", "W intersect" in text and
          "Ball and Wall" in text, text.strip())
    get('ball.animation_data_clear()\nball.location = (2.5, 0, 0.8)\n'
        'for i, z in enumerate((0.6, 1.5, 2.2)):\n'
        '    add("sphere", pbr("Snow", "#f0f0f0"), "Snow%d" % i, loc=(4, 2, z), radius=0.6 - i * 0.1)')
    code, findings = gate()
    check("a snowman of spheres that overlap and stand still: no intersect",
          "W intersect" not in findings, str(findings))
    get('delete("Snow*")\ndelete("Wall")\n'
        'import bmesh\nbox = bpy.data.objects["Box"]\nbm = bmesh.new()\nbm.from_mesh(box.data)\n'
        'bmesh.ops.reverse_faces(bm, faces=bm.faces[:1])\n'
        'bm.verts.new((0, 0, 3))\nbm.to_mesh(box.data)\nbm.free()')
    code, text = cli("check")
    check("mesh-health: a face turned the wrong way and a loose vertex, with the fixes",
          "W mesh-health: Box: 4 edges between faces facing opposite ways, 1 loose vertices or "
          "edges" in text and "normals_make_consistent" in text, text.strip())
    get('op("mesh.normals_make_consistent", box)\nop("mesh.delete_loose", box)')
    code, findings = gate()
    check("after the fixes it names: no mesh-health", "W mesh-health" not in findings,
          str(findings))
    get('cam = bpy.data.objects["Camera"]\ncam.location = (60, -80, 40)')
    code, text = cli("check")
    check("tiny-subject: the camera far away, the subjects a speck",
          "W tiny-subject: the subjects fill at most" in text and "frame()" in text,
          text.strip())
    get('frame()')
    code, findings = gate()
    check("after frame(): no tiny-subject", "W tiny-subject" not in findings, str(findings))


def test_help():
    code, text = cli("help", "pick", "look", "append", "progress", "render_setup")
    check("help: pick, look --views --shading, append, progress, engine AUTO",
          code == 0 and "pick X Y" in text and "--views" in text and "--shading" in text and
          "append(path" in text and "progress(done" in text and "AUTO" in text, text[:300])


def main():
    blender = blender_path()
    with tempfile.TemporaryDirectory() as directory:
        os.chmod(directory, 0o700)
        os.environ.update(BLENDER_AI_FIRST_DIR=directory, BLENDER_AI_FIRST_PORT="0")
        process, _session = start(blender, directory)
        work = os.path.join(directory, "work")
        os.makedirs(os.path.join(work, "out"))
        os.chdir(work)
        try:
            test_pick()
            test_views()
            test_shading()
            test_auto_engine()
            test_append()
            test_progress(work)
            test_checks()
            test_help()
        finally:
            os.chdir(HERE)
            stop(process)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
