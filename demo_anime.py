"""Demo: an agent builds and renders a short toon-shaded scene in the AI-first Blender.

Start the AI-first Blender (its input stays locked), then:

    python3 demo_anime.py /path/to/output [--pid PID] [--frames 72]

Every entry of COMMANDS is one command an agent would type: `python3 client.py ...`. The labels
show up in the 3D viewport, in the log and in the undo history. Nothing here needs a person at
the keyboard. The run ends with the quality gate (`client.py check`) and fails if it finds a
defect. This is a small demonstration of the channel, not a production pipeline.

A script plays the agent here, not a language model. `client.py stats` at the end shows what
the same commands cost an agent: characters written and read, and the pixels of the pictures.
"""
import argparse
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import client  # noqa: E402

# N stands for the number of frames. File names are relative to the output directory.
COMMANDS = [
    ("help",),
    ("ping",),
    ("run", "-l", "Start a new file and clear it", "-c",
     "bpy.ops.wm.read_homefile(use_factory_startup=True)"),
    ("run", "-l", "Remove the default objects", "-c", "clear(N)"),
    ("run", "-l", "Mix the toon colors", "-c", r'''
M = dict(grass=toon("Grass", "#8fd45a", "#4f9f45"), hill=toon("Hill", "#5fb86a", "#3b8a5c"),
         path=toon("Path", "#eadfca", "#b9a98f"), mountain=toon("Mountain", "#6f8fd6", "#4763ad"),
         snow=toon("Snow", "#ffffff", "#cfd9f5"), red=toon("Torii Red", "#e8463a", "#a3262a"),
         roof=toon("Torii Roof", "#3a3550", "#211d33"), bark=toon("Bark", "#8a5636", "#55301f"),
         blossom=toon("Blossom", "#ffbfd6", "#f284b1"),
         cloud=toon("Cloud", "#ffffff", "#f3d3e6", split=0.25),
         petal=flat("Petal", "#ffd9e6"), sun=flat("Sun", "#fff6cf", 1.2))
'''),
    ("run", "-l", "Paint the evening sky", "-c", r'''
sky = gradient("Sky", [(0.18, "#ffe2a8"), (0.42, "#ff9fc0"), (0.95, "#5f8fe8")])
add("plane", sky, "Sky", loc=(0, 90, 30), rot=(90, 0, 0), scale=(400, 110, 1), shadow=False, size=1)
world("#b9a6d9", 0.12)
'''),
    ("run", "-l", "Add the sun and the key light", "-c", r'''
add("circle", M["sun"], "Sun Disc", loc=(-11, 80, 13), rot=(90, 0, 0), shadow=False,
    vertices=96, radius=7, fill_type='NGON')
light('SUN', "Key Light", 3.0, rot=(52, 0, -38), angle=math.radians(1.0))
'''),
    ("run", "-l", "Lay out the meadow, the hills and the path", "-c", r'''
add("plane", M["grass"], "Meadow", loc=(0, 30, 0), scale=(300, 160, 1), size=1)
for i, (x, y, sx, sz) in enumerate([(-22, 30, 20, 3.4), (18, 34, 24, 4.2), (-3, 40, 30, 3.0),
                                    (34, 27, 14, 2.6), (-38, 36, 18, 3.8)]):
    add("sphere", M["hill"], "Hill %d" % (i + 1), loc=(x, y, -0.4), scale=(sx, 9, sz),
        segments=48, ring_count=24)
add("plane", M["path"], "Path", loc=(0, -2, 0.02), scale=(1.5, 22, 1), size=1)
'''),
    ("run", "-l", "Raise the mountain with its snow cap", "-c", r'''
import bmesh
add("cone", M["mountain"], "Mountain", loc=(4, 62, 8.5), ink_width=0.12, vertices=64,
    radius1=22, radius2=2.6, depth=17)
snow = add("cone", M["snow"], "Snow Cap", loc=(4, 62, 14.42), scale=(1.01, 1.01, 1.0),
           vertices=64, radius1=8.6, radius2=2.65, depth=5.3, end_fill_type='NOTHING')
# A zigzag lower edge, so the snow line looks drawn.
bm = bmesh.new()
bm.from_mesh(snow.data)
low = min(v.co.z for v in bm.verts)
random.seed(7)
for i, v in enumerate(sorted((v for v in bm.verts if v.co.z < low + 0.01),
                             key=lambda v: math.atan2(v.co.y, v.co.x))):
    v.co.z += (1.6 if i % 2 else -0.6) * random.uniform(0.5, 1.0)
bm.to_mesh(snow.data)
bm.free()
'''),
    ("run", "-l", "Build the torii gate", "-c", r'''
for x in (-1.9, 1.9):
    add("cylinder", M["red"], "Torii Post", loc=(x, 3, 2.3), ink_width=0.035, vertices=24,
        radius=0.24, depth=4.6)
for name, mat, size, z in (("Torii Beam", M["red"], (5.0, 0.34, 0.3), 3.55),
                           ("Torii Lintel", M["red"], (6.0, 0.46, 0.36), 4.55),
                           ("Torii Roof", M["roof"], (6.6, 0.6, 0.2), 4.83)):
    add("cube", mat, name, loc=(0, 3, z), scale=size, ink_width=0.035, size=1)
'''),
    ("run", "-l", "Plant two cherry trees", "-c", r'''
random.seed(11)
for x, y, size in ((4.6, 5.5, 1.0), (-6.5, 11, 1.25)):
    add("cone", M["bark"], "Trunk", loc=(x, y, 1.7 * size), ink_width=0.03, vertices=16,
        radius1=0.42 * size, radius2=0.2 * size, depth=3.4 * size)
    for i in range(9):
        offset = Vector((random.uniform(-1.6, 1.6), random.uniform(-1.0, 1.0),
                         random.uniform(-0.5, 1.3))) * size
        add("ico", M["blossom"], "Blossom", loc=Vector((x, y, 4.1 * size)) + offset,
            ink_width=0.035, subdivisions=3, radius=random.uniform(0.95, 1.5) * size)
'''),
    ("run", "-l", "Let the clouds drift", "-c", r'''
random.seed(3)
for i, (x, y, z) in enumerate([(-30, 70, 24), (16, 74, 27), (38, 68, 20), (-6, 76, 31)]):
    for j in range(4):
        cloud = add("sphere", M["cloud"], "Cloud",
                    loc=(x + j * 3.2 + random.uniform(-0.6, 0.6), y, z + random.uniform(-0.5, 0.7)),
                    scale=(random.uniform(2.6, 4.2), 1.5, random.uniform(1.2, 1.9)),
                    shadow=False, segments=32, ring_count=16)
        key(cloud, 1, "location")
        cloud.location.x += 2.0 + i * 0.4
        key(cloud, N, "location")
'''),
    ("run", "-l", "Scatter the falling petals", "-c", r'''
random.seed(21)
mesh = bpy.data.meshes.new("Petal")
mesh.from_pydata([(-0.05, -0.08, 0), (0.05, -0.08, 0), (0.07, 0.03, 0), (0, 0.09, 0), (-0.07, 0.03, 0)],
                 [], [(0, 1, 2, 3, 4)])
mesh.materials.append(M["petal"])
seconds = N / 24.0
for i in range(140):
    petal = bpy.data.objects.new("Petal", mesh)
    bpy.context.collection.objects.link(petal)
    petal.visible_shadow = False
    start = Vector((random.uniform(-7, 9), random.uniform(-7, 9), random.uniform(0.8, 6.5)))
    spin = Vector((random.uniform(0, 6.3), random.uniform(0, 6.3), random.uniform(0, 6.3)))
    key(petal, 1, location=start, rotation_euler=spin)
    key(petal, N, location=start + Vector((-0.9, -0.3, -random.uniform(0.5, 0.9))) * seconds,
        rotation_euler=spin + Vector((random.uniform(-3, 3), random.uniform(-3, 3),
                                      random.uniform(-3, 3))) * seconds)
'''),
    ("run", "-l", "Set up the camera with a slow move forward", "-c", r'''
cam = camera((0.5, -13, 1.5), (0.8, 40, 7.2), lens=30)
key(cam, 1, "location")
key(cam, N, location=(0.2, -10.6, 1.75))
'''),
    ("run", "-l", "Choose the render settings", "-c", "result = render_setup(1280, 720)"),
    ("run", "-l", "Show the camera view in the viewport", "-c",
     "viewport()\nbpy.context.scene.frame_set(1)"),
    ("scene",),
    ("check",),   # the scene, before 72 frames are spent on it
    ("look", "look.jpg", "--frame", "MIDDLE"),
    ("shot", "window.png"),
    ("render", "frames"),
    ("save", "demo.blend"),
    ("video", "frames", "demo.mp4"),
    ("check", "frames", "--video", "demo.mp4"),
    ("sheet", "frames", "sheet.jpg"),
    ("run", "--no-undo", "-l", "Play the animation in the viewport", "-c",
     "bpy.context.scene.frame_set(1)\nbpy.ops.screen.animation_play()"),
    ("log", "actions.txt"),
    ("shot", "window_end.png"),
]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("output")
    parser.add_argument("--pid", type=int)
    parser.add_argument("--frames", type=int, default=72)
    parser.add_argument("--pause", type=float, default=0.0,
                        help="seconds between the commands, to watch them")
    args = parser.parse_args(argv)

    output = os.path.abspath(args.output)
    os.makedirs(output, exist_ok=True)
    os.chdir(output)
    pid = [] if args.pid is None else ["--pid", str(args.pid)]
    words = (("MIDDLE", str(args.frames // 2)), ("N", str(args.frames)))
    for command in COMMANDS:
        command = list(command)
        for i, part in enumerate(command):
            if i and command[i - 1] != "-l":
                for word, value in words:
                    # Only the stand-alone word, "N" is part of many names.
                    part = re.sub(r"\b{:s}\b".format(word), lambda _match: value, part)
                command[i] = part
        code = client.main(pid + command)
        if code:
            print("failed:", *command[:3], file=sys.stderr)
            return code
        time.sleep(args.pause)
    client.main(pid + ["stats"])
    print("output in", output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
