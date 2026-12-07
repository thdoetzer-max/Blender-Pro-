"""Tests for noui.py: the headless Blender without its user interface.

    python3 tests/test_noui.py /path/to/blender       # or a Python with the bpy module

Starts one headless AI-first Blender, which removes its interface when the channel starts.
The interface has to stay gone after every kind of file load, the add-ons for people have to
be off, and the work of an agent has to go as before: objects, modifiers, modes, materials,
keys, three render engines, glTF and FBX, a video. Add-ons expect the interface when they are
enabled or disabled, also when Blender ends: so in the end Blender quits, and its output must
not have a single error trace.
"""
import os
import re
import sys
import tempfile
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import blender_path, check, finish, start, stop  # noqa: E402
import client  # noqa: E402

NEW_FILE = "bpy.ops.wm.read_homefile(use_factory_startup=True)"
ADDONS_UI = ["bl_pkg", "pose_library"]
ADDONS_KEPT = ["cycles", "io_scene_fbx", "io_scene_gltf2"]

# What is registered of the interface, and which add-ons are enabled.
STATE = '''
import sys
import addon_utils
def ui_state():
    counts = {}
    for name in ("Panel", "Menu", "Header", "UIList", "AssetShelf"):
        seen, stack, registered = set(), list(getattr(bpy.types, name).__subclasses__()), []
        while stack:
            cls = stack.pop()
            if cls in seen:
                continue
            seen.add(cls)
            stack.extend(cls.__subclasses__())
            if getattr(cls, "is_registered", False):
                registered.append(cls)
        counts[name] = len(registered)
        # Preset menus and panels stay, the preset operators look them up by name.
        counts["other " + name] = sum(not getattr(cls, "preset_subdir", "") for cls in registered)
    addons = sorted(name for name, mod in sys.modules.items()
                    if type(getattr(mod, "__dict__", None)) is dict and mod.__dict__.get("__addon_enabled__"))
    return {"ui": counts, "addons": addons}
'''

# Typical work of an agent, the way it writes it: operators with the context of the channel.
WORK = '''
for ob in list(bpy.data.objects):
    bpy.data.objects.remove(ob)
scene = bpy.context.scene
bpy.ops.mesh.primitive_cube_add(location=(0, 0, 1))
cube = bpy.context.active_object
bpy.ops.object.modifier_add(type='BEVEL')
cube.modifiers.new("Smooth", 'SUBSURF')
bpy.ops.object.shade_smooth()
bpy.ops.object.mode_set(mode='EDIT')
bpy.ops.mesh.select_all(action='SELECT')
bpy.ops.mesh.subdivide()
bpy.ops.object.mode_set(mode='SCULPT')
bpy.ops.object.mode_set(mode='OBJECT')
bpy.ops.mesh.primitive_uv_sphere_add(location=(3, 0, 1))
ball = bpy.context.active_object
bpy.ops.object.shade_smooth()
bpy.ops.node.new_geometry_nodes_modifier()
bpy.ops.mesh.primitive_monkey_add(location=(-3, 0, 1))
bpy.ops.mesh.primitive_plane_add(size=30)
bpy.ops.object.text_add(location=(0, -3, 0))
bpy.ops.object.armature_add(location=(5, 0, 0))
bpy.ops.object.mode_set(mode='POSE')
bpy.ops.object.mode_set(mode='OBJECT')
for i, ob in enumerate(ob for ob in scene.objects if ob.type in {'MESH', 'FONT'}):
    mat, tree = material("Paint %d" % i)
    bsdf = tree.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.8, 0.3 * i % 1, 0.2, 1)
    tree.links.new(bsdf.outputs[0], tree.nodes.new("ShaderNodeOutputMaterial").inputs[0])
    ob.data.materials.append(mat)
scene.frame_start, scene.frame_end = 1, 4
scene.frame_set(1)
bpy.ops.object.select_all(action='DESELECT')
ball.select_set(True)
bpy.context.view_layer.objects.active = ball
bpy.ops.anim.keyframe_insert_by_name(type="Location")
key(ball, 4, location=(3, 0, 3))
light('SUN', "Sun", 3.0, rot=(45, 0, 30))
bpy.ops.object.camera_add(location=(0, -14, 5), rotation=(1.3, 0, 0))
scene.camera = bpy.context.active_object
bpy.ops.object.select_all(action='SELECT')
bpy.ops.view3d.camera_to_view_selected()
scene.render.resolution_x, scene.render.resolution_y = 160, 90
heights = []
for frame in (1, 4):
    scene.frame_set(frame)
    heights.append(round(ball.location.z, 3))
result = {
    "objects": sorted(ob.type for ob in scene.objects),
    "modifiers": [mod.type for mod in cube.modifiers] + [mod.type for mod in ball.modifiers],
    "smooth": bool(ball.data.polygons[0].use_smooth),
    "edited": len(cube.data.vertices),
    "heights": heights,
}
'''

RENDER = '''
import numpy as np
scene = bpy.context.scene
engine = {engine!r}
if engine == 'BLENDER_EEVEE' and bpy.app.version < (5, 0, 0):
    engine = 'BLENDER_EEVEE_NEXT'
scene.render.engine = engine
scene.eevee.taa_render_samples = 4
scene.cycles.samples = 4
scene.cycles.device = 'CPU'
path = os.path.join({directory!r}, {engine!r} + ".png")
scene.render.filepath = path
bpy.ops.render.render(write_still=True)
pixels = aif_pixels(path)[:, :, :3]
result = [list(pixels.shape), float(pixels.std())]
'''

EXPORT = '''
path = os.path.join({directory!r}, "scene")
bpy.ops.export_scene.gltf(filepath=path + ".glb", export_format='GLB')
bpy.ops.export_scene.fbx(filepath=path + ".fbx")
before = len(bpy.data.objects)
bpy.ops.import_scene.gltf(filepath=path + ".glb")
from_gltf = len(bpy.data.objects) - before
before = len(bpy.data.objects)
bpy.ops.import_scene.fbx(filepath=path + ".fbx")
result = [os.path.getsize(path + ".glb"), from_gltf, os.path.getsize(path + ".fbx"),
          len(bpy.data.objects) - before]
'''

# The modules that the functions in the handler lists come from.
HANDLERS = '''
modules = set()
for name in dir(bpy.app.handlers):
    handlers = getattr(bpy.app.handlers, name)
    if isinstance(handlers, list):
        modules.update(getattr(f, "__module__", "").split(".")[0] for f in handlers)
result = sorted(modules)
'''

PRESET = '''
scene = bpy.context.scene
scene.render.fps = 30
done = bpy.ops.script.execute_preset(filepath=bpy.utils.preset_find("24", "framerate"),
                                     menu_idname="RENDER_MT_framerate_presets")
result = [sorted(done), scene.render.fps]
'''

# A Python exception, or a line of noui or of the channel about the interface.
ERRORS = re.compile(r"Traceback|Exception in|\w+Error: |noui:|interface stays")


def run(blender, code, label="Test"):
    return blender.run(code, kit=True)


def ui_gone(state):
    ui = state["ui"]
    return (all(ui[name] == 0 for name in ("Header", "UIList", "AssetShelf")) and
            ui["other Panel"] == 0 and ui["other Menu"] == 0 and ui["Panel"] + ui["Menu"] < 40)


def addons_right(state):
    return (not any(name in state["addons"] for name in ADDONS_UI) and
            all(name in state["addons"] for name in ADDONS_KEPT))


def describe(state):
    ui = state["ui"]
    return "%d panels, %d menus, %d headers, %d lists, %d shelves; add-ons %s" % (
        ui["Panel"], ui["Menu"], ui["Header"], ui["UIList"], ui["AssetShelf"],
        " ".join(state["addons"]))


def test_start(blender):
    state = run(blender, STATE + "result = ui_state()")
    check("the channel starts without the interface, only preset menus and panels are left",
          ui_gone(state), describe(state))
    check("the add-ons for people are off, render engine and exporters on",
          addons_right(state), " ".join(state["addons"]))
    left = run(blender, HANDLERS)
    check("their handlers are gone, the one of noui is there",
          not set(left) & set(ADDONS_UI) and "noui" in left, " ".join(left))
    operators = run(blender, "result = sorted({cls.__module__.split('.')[0] for cls in "
                             "bpy.types.Operator.__subclasses__() if cls.is_registered})")
    check("their operators are gone, the others are there",
          not set(operators) & set(ADDONS_UI) and
          all(name in operators for name in ["bl_operators", "cycles", "io_scene_gltf2"]),
          " ".join(operators))
    check("a preset operator still finds its menu", run(blender, PRESET) == [["FINISHED"], 24])
    return state


def test_work(blender, directory):
    run(blender, NEW_FILE, "New scene")
    made = run(blender, WORK, "Build a scene")
    check("objects, modifiers, edit and sculpt mode, smooth shading, materials and keys",
          made["objects"].count("MESH") == 4 and "FONT" in made["objects"] and
          "ARMATURE" in made["objects"] and made["modifiers"] == ["BEVEL", "SUBSURF", "NODES"] and
          made["smooth"] and made["edited"] > 8 and made["heights"] == [1.0, 3.0], str(made))
    for engine in ("BLENDER_WORKBENCH", "BLENDER_EEVEE", "CYCLES"):
        shape, spread = run(blender, RENDER.format(engine=engine, directory=directory), "Render")
        check("renders with " + engine, shape == [90, 160, 3] and spread > 0.01,
              "%s, spread %.3f" % (shape, spread))
    sizes = run(blender, EXPORT.format(directory=directory), "Export")
    check("glTF and FBX export, and import again", sizes[0] > 1000 and sizes[1] > 0 and
          sizes[2] > 1000 and sizes[3] > 0, str(sizes))

    frames = os.path.join(directory, "frames")
    video = os.path.join(directory, "film.mp4")
    run(blender, "scene = bpy.context.scene\nscene.render.engine = 'BLENDER_WORKBENCH'\n"
                 "for frame in range(1, 5):\n"
                 "    aif_render_frame(frame, os.path.join({!r}, '%04d.png' % frame))".format(frames))
    count = run(blender, "result = aif_encode({!r}, {!r})".format(frames, video), "Video")
    check("a video cut in the sequencer, H.264", count == 4 and os.path.getsize(video) > 1000,
          "%s frames, %d bytes" % (count, os.path.getsize(video) if os.path.exists(video) else 0))


def test_loads(blender, directory):
    after = {}
    after["a new file"] = run(blender, NEW_FILE + "\n" + "result = ui_state()")
    path = os.path.join(directory, "saved.blend")
    run(blender, "bpy.ops.mesh.primitive_cube_add()\nbpy.context.active_object.name = 'Kept'\n"
                 "bpy.ops.wm.save_mainfile(filepath={!r})\n".format(path) + NEW_FILE)
    opened = run(blender, "bpy.ops.wm.open_mainfile(filepath={!r})\n"
                          "result = dict(ui_state(), kept='Kept' in bpy.data.objects)".format(path))
    after["an opened file"] = opened
    check("the opened file is the saved one", opened["kept"])
    # Blender disables and enables every add-on here, as the factory preferences say.
    after["the factory settings"] = run(blender, "bpy.ops.wm.read_factory_settings()\n"
                                                 "result = ui_state()")
    for name, state in after.items():
        check("after loading %s the interface is still gone" % name, ui_gone(state), describe(state))
        check("after loading %s the add-ons are as at the start" % name, addons_right(state),
              " ".join(state["addons"]))
    # Cycles was disabled and enabled again, its panels are below those of Blender. The factory
    # scene has a cube, a light and a camera.
    shape, spread = run(blender, "render = bpy.context.scene.render\n"
                                 "render.resolution_x, render.resolution_y = 160, 90\n" +
                        RENDER.format(engine="CYCLES", directory=directory), "Render")
    check("Cycles renders after the factory settings", shape == [90, 160, 3] and spread > 0.01,
          "%s, spread %.3f" % (shape, spread))


def test_addons(blender):
    # Rigify appends to menus that are gone: it gets them back while it is enabled.
    state = run(blender, "bpy.ops.preferences.addon_enable(module='rigify')\n"
                         "bpy.ops.object.armature_human_metarig_add()\n"
                         "result = dict(ui_state(), bones=len(bpy.context.active_object.data.bones))")
    check("an add-on enabled by code works, the interface stays gone",
          "rigify" in state["addons"] and state["bones"] > 20 and ui_gone(state),
          "%d bones; %s" % (state["bones"], describe(state)))
    state = run(blender, "addon_utils.enable('pose_library')\n" + NEW_FILE + "\nresult = ui_state()")
    check("an add-on for people that the agent enables stays enabled after a new file",
          "pose_library" in state["addons"] and ui_gone(state), describe(state))
    state = run(blender, "bpy.ops.preferences.addon_disable(module='rigify')\n"
                         "addon_utils.disable('pose_library')\nresult = ui_state()")
    check("and both can be disabled again", "rigify" not in state["addons"] and
          addons_right(state) and ui_gone(state), describe(state))
    again = run(blender, "import noui\nresult = [noui.strip(), ui_state()]")
    check("strip() can run again", again[0]["addons"] == [] and ui_gone(again[1]), str(again[0]))


def main():
    blender_exe = blender_path()
    with tempfile.TemporaryDirectory() as directory:
        os.chmod(directory, 0o700)
        os.environ.update(BLENDER_AI_FIRST_DIR=directory, BLENDER_AI_FIRST_PORT="0")
        process, _session = start(blender_exe, directory)
        # Read what Blender prints while it runs, a full pipe would stop it.
        output = []
        reader = threading.Thread(target=lambda: output.extend(process.stdout), daemon=True)
        reader.start()
        ended = False
        try:
            blender = client.Blender(pid=process.pid)
            test_start(blender)
            test_work(blender, directory)
            test_loads(blender, directory)
            test_addons(blender)
            blender.close()
        finally:
            ended = stop(process)
            reader.join(10)
        errors = [line.rstrip() for line in output if ERRORS.search(line)]
        check("Blender quits by itself", ended and process.returncode == 0, "exit %s" % process.returncode)
        check("no error trace in the output of Blender, also not at the end", not errors,
              " | ".join(errors[:6]))
    return finish()


if __name__ == "__main__":
    sys.exit(main())
