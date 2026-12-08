"""End to end: an agent that follows CLAUDE.md, and only that, makes a short film.

    python3 tests/test_e2e.py /path/to/blender [--keep]   # or a Python with the bpy module

Every step is `python3 client.py ...` as a process of its own, the way an agent types it in a
shell. This test never imports client.py. The commands run in a work folder of their own, so
`out/` lands there; the session lives in another temporary directory (BLENDER_AI_FIRST_DIR), and
so does the channel: a Unix socket in it as an agent gets it on Linux and macOS (a free port on
Windows). A Blender that runs for real, or one of another test, is never touched. --keep leaves
the work folder there and prints its path.

The film: 8 frames, a red ball rolls towards a blue box on a green ground, lit by a sun. Built with
the helpers of `help` only. Rendered with CYCLES at 8 samples: the flat and pbr materials and the
sun are rendered for real, at about 0.1 s a frame of 320x180 here (toon needs EEVEE: check says
so). WORKBENCH shows display colors only, so `look` would be the picture of `look --fast` and a
broken material or light would go unnoticed; EEVEE costs 3 to 25 s a frame on the machines this
runs on.

`stats` has to agree with what the agent really wrote and read, and stay under limits: a change
that makes the agent read or look at more fails here. The limits are explained where they are set.
"""
import json
import os
import re
import shlex
import shutil
import struct
import stat
import subprocess
import sys
import tempfile
import time
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import KILL, ROOT, blender_path, check, finish, pid_alive  # noqa: E402

CLIENT = os.path.join(ROOT, "client.py")
# What the agent types in front of every command; `stats` counts it as written.
PREFIX = "python3 client.py "
# A command that takes longer is a hang, not a slow machine: the scene renders in seconds.
COMMAND_TIMEOUT = 300.0
FRAMES = 8
WIDTH, HEIGHT = 320, 180

# Read once per session. About 1000 tokens; 3467 characters at 7379fb1.
HELP_LIMIT = 4000
# The longest answer of a step: the scene summary of 6 objects, 241 characters at 7379fb1.
ANSWER_LIMIT = 600
# All answers of the session (30 commands): 1914 characters at 7379fb1, short lines mostly,
# the scene summary seven times. 3000 characters are about 750 tokens.
READ_LIMIT = 3000
# All the agent typed: the commands and the step file, 1703 characters at 7379fb1.
WRITTEN_LIMIT = 3000
# Two looks, a preview and a sheet. 979200 pixels at 7379fb1 (look upsampled to 480x270),
# 835200 once look stays at the 320x180 of the render. 1e6 pixels are about 1275 tokens.
PIXEL_LIMIT = 1000000
# A runaway step with --timeout 2 has to come back well before this, also on a busy machine.
RUNAWAY_LIMIT = 10.0
# Warnings of `check` this scene may get, with the reason it is fine. None so far: every W is
# a question the agent has to answer, so a new one here needs a look and a reason.
ALLOWED_WARNINGS = {}

HELPERS = ("clear", "render_setup", "world", "toon", "flat", "pbr", "add", "key", "camera",
           "light")
COMMANDS = ("start", "stop", "scene", "inspect", "look", "preview", "render", "video", "sheet",
            "check", "save", "checkpoint", "restore", "stats")

NEW_SCENE = "bpy.ops.wm.read_homefile(use_factory_startup=True)"
SETUP = "render_setup({:d}, {:d}, samples=8, engine='CYCLES')\nworld('#1d2b3a')".format(
    WIDTH, HEIGHT)
STEP = '''\
ground = add("plane", flat("Grass", "#6abe5a"), "Ground", size=30)
ball = add("sphere", pbr("Red", "#e8463a", roughness=0.4), "Ball", loc=(-3, 0, 1), smooth=True)
box = add("cube", flat("Blue", "#3a6ee8"), "Box", loc=(2.5, 0, 0.75), scale=(0.75, 0.75, 0.75))
key(ball, 1, location=(-3, 0, 1))
key(ball, 8, location=(0, 0, 1))
camera((0, -9, 4), (0, 0, 0.8), lens=35)
'''
LIGHT = 'light("SUN", "Sun", 3, rot=(40, 0, 30))'
# The light, then a name that does not exist: the step fails on its second line.
BAD_STEP = LIGHT + '\nlight("POINT", "Fill", fill_energy, loc=(3, -3, 4))'
RUNAWAY = "while True: pass"


class Answer:
    def __init__(self, argv, code, out, err, seconds, counted, written):
        self.argv, self.code, self.out, self.err = argv, code, out, err
        self.seconds, self.counted, self.written = seconds, counted, written
        self.text = out + err

    def short(self, limit=160):
        text = "exit {}: {}".format(self.code, self.text.strip().replace("\n", " | "))
        return text if len(text) <= limit else text[:limit - 3] + "..."


class Agent:
    """Runs `python3 client.py ...` in the work folder and keeps a ledger of what it cost."""

    def __init__(self, work, env):
        self.work, self.env = work, env
        self.log = []
        self.help_size = 0
        # A Blender runs: its commands count in `stats`, except start, stop and stats itself.
        self.up = False

    def __call__(self, *argv, timeout=COMMAND_TIMEOUT):
        time_start = time.monotonic()
        try:
            process = subprocess.run([sys.executable, CLIENT, *argv], cwd=self.work,
                                     env=self.env, capture_output=True, text=True,
                                     timeout=timeout)
            code, out, err = process.returncode, process.stdout, process.stderr
        except subprocess.TimeoutExpired as ex:
            code, out, err = "hung", ex.stdout or "", ex.stderr or ""
            out = out.decode("utf-8", "replace") if isinstance(out, bytes) else out
            err = err.decode("utf-8", "replace") if isinstance(err, bytes) else err
        written = len(PREFIX + shlex.join(argv))
        if argv[0] == "run" and "-c" not in argv:
            # The code of a step file is written by the agent as well, `run` counts it.
            with open(os.path.join(self.work, argv[-1]), encoding="utf-8") as fh:
                written += len(fh.read())
        counted = self.up and argv[0] not in ("start", "stop", "stats")
        answer = Answer(argv, code, out, err, time.monotonic() - time_start, counted, written)
        self.log.append(answer)
        return answer

    def counted(self):
        return [answer for answer in self.log if answer.counted]

    def ledger(self):
        """What `stats` should say, from what the agent really typed and read."""
        answers = self.counted()
        pictures = [picture_reported(answer) for answer in answers
                    if answer.argv[0] in ("look", "preview", "sheet") and answer.code == 0]
        pictures = [size for size in pictures if size]
        return dict(commands=len(answers), written=sum(a.written for a in answers),
                    read=sum(len(a.text) for a in answers), pictures=len(pictures),
                    pixels=sum(w * h for w, h in pictures))


# -----------------------------------------------------------------------------
# Files and processes, read without Blender

def one_line(text):
    return text.endswith("\n") and text.count("\n") == 1


def picture_reported(answer):
    """(width, height) from the answer `out/look.jpg 480x270`, None when there is none."""
    match = re.search(r"(\d+)x(\d+)\s*$", answer.out)
    return (int(match.group(1)), int(match.group(2))) if match else None


def jpeg_size(data):
    if data[:2] != b"\xff\xd8":
        return None
    i = 2
    while i + 9 <= len(data):
        if data[i] != 0xFF:
            return None
        marker = data[i + 1]
        if marker == 0xFF:
            i += 1
            continue
        if marker == 0x01 or 0xD0 <= marker <= 0xD8:
            i += 2
            continue
        # A start of frame (baseline, progressive, ...), not DHT (C4), JPG (C8) or DAC (CC).
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            height, width = struct.unpack(">HH", data[i + 5:i + 9])
            return width, height
        i += 2 + struct.unpack(">H", data[i + 2:i + 4])[0]
    return None


def png_chunks(data):
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        return
    i = 8
    while i + 8 <= len(data):
        length, kind = struct.unpack(">I4s", data[i:i + 8])
        yield kind, data[i + 8:i + 8 + length]
        i += 12 + length


def picture_size(path):
    """(width, height) of a JPEG or PNG file, None when it is neither or missing."""
    try:
        with open(path, "rb") as fh:
            data = fh.read()
    except OSError:
        return None
    for kind, body in png_chunks(data):
        return struct.unpack(">II", body[:8]) if kind == b"IHDR" else None
    return jpeg_size(data)


def png_rows(path):
    """(width, channels, rows of 8-bit values) of a PNG as Blender writes it (RGB or RGBA)."""
    with open(path, "rb") as fh:
        data = fh.read()
    idat = []
    for kind, body in png_chunks(data):
        if kind == b"IHDR":
            width, height, depth, color, _c, _f, interlace = struct.unpack(">IIBBBBB", body)
        elif kind == b"IDAT":
            idat.append(body)
    if color not in (2, 6) or depth not in (8, 16) or interlace:
        raise ValueError("PNG color type {:d}, depth {:d}".format(color, depth))
    channels = 3 if color == 2 else 4
    step = channels * depth // 8
    stride = width * step
    raw = zlib.decompress(b"".join(idat))
    rows, prior = [], bytearray(stride)
    for y in range(height):
        start = y * (stride + 1)
        kind, line = raw[start], bytearray(raw[start + 1:start + 1 + stride])
        for x in range(stride):
            left = line[x - step] if x >= step else 0
            up, corner = prior[x], (prior[x - step] if x >= step else 0)
            if kind == 1:
                line[x] = (line[x] + left) & 255
            elif kind == 2:
                line[x] = (line[x] + up) & 255
            elif kind == 3:
                line[x] = (line[x] + ((left + up) >> 1)) & 255
            elif kind == 4:
                p = left + up - corner
                pa, pb, pc = abs(p - left), abs(p - up), abs(p - corner)
                line[x] = (line[x] + (left if pa <= pb and pa <= pc else
                                      up if pb <= pc else corner)) & 255
        rows.append(line if depth == 8 else line[::2])
        prior = line
    return width, channels, rows


def red_center(path):
    """(mean x, count) of the clearly red pixels: where the ball is in a frame."""
    width, channels, rows = png_rows(path)
    xs = [x for row in rows for x in range(width)
          if row[x * channels] > 120 and row[x * channels + 1] < 90 and row[x * channels + 2] < 90]
    return (sum(xs) / len(xs) if xs else None), len(xs)


    # An ended process whose parent has not waited for it yet is gone as well.
    try:
        with open("/proc/{:d}/stat".format(pid), encoding="utf-8") as fh:
            return fh.read().rsplit(")", 1)[1].split()[0] != "Z"
    except (OSError, IndexError):
        return True


def processes_of(session):
    """Processes that run with this session directory in their environment, None without
    /proc. Each process the test brings up, Blender included, has it from the client."""
    if not os.path.isdir("/proc"):
        return None
    marker = ("BLENDER_AI_FIRST_DIR=" + session).encode("utf-8")
    found = []
    for name in os.listdir("/proc"):
        if not name.isdigit() or int(name) == os.getpid():
            continue
        try:
            with open("/proc/{:s}/environ".format(name), "rb") as fh:
                env = fh.read().split(b"\0")
        except OSError:
            continue
        if marker in env and pid_alive(int(name)):
            found.append(int(name))
    return sorted(found)


def findings(answer):
    """(errors, warnings) of a `check` answer: its lines `E code: ...` and `W code: ...`."""
    lines = answer.text.splitlines()
    errors = [line for line in lines if line.startswith("E ")]
    warnings = [line for line in lines if line.startswith("W ")]
    return errors, warnings


def unexplained(warnings):
    return [line for line in warnings if line[2:].split(":")[0] not in ALLOWED_WARNINGS]


# -----------------------------------------------------------------------------
# The session, step by step as CLAUDE.md says

def begin(agent, blender):
    """help, ping, start. Returns the process ID of the Blender, 0 when none came up."""
    answer = agent("help")
    agent.help_size = len(answer.text)
    check("help without a Blender: the reference, exit 0, at most {:d} characters".format(
        HELP_LIMIT), answer.code == 0 and not answer.err and 1000 < agent.help_size <= HELP_LIMIT,
        "{:d} characters".format(agent.help_size))
    names = re.findall(r"[\w-]+", answer.out)
    missing = [name for name in HELPERS + COMMANDS if name not in names]
    check("help names every helper and command this session uses", not missing,
          " ".join(missing))

    answer = agent("ping")
    check("ping finds no Blender: exit 2, one line that says how to start one",
          answer.code == 2 and one_line(answer.text) and "client.py start" in answer.text,
          answer.short())

    answer = agent("start", "--blender", blender)
    try:
        state = json.loads(answer.out)
    except ValueError:
        state = {}
    pid = state.get("pid", 0) if isinstance(state, dict) else 0
    agent.up = answer.code == 0 and pid_alive(pid)
    check("start --blender brings up a headless Blender: its state in one line, exit 0",
          agent.up and one_line(answer.text) and "blender" in state,
          "{:s}, {:.1f} s".format(answer.short(), answer.seconds))
    running = processes_of(agent.env["BLENDER_AI_FIRST_DIR"])
    check("one process runs for this session, the Blender that start reported",
          running is None or running == [pid], "{} for {:d}".format(running, pid))
    if os.name != "nt" and pid:
        directory = agent.env["BLENDER_AI_FIRST_DIR"]
        try:
            with open(os.path.join(directory, "session-{:d}.json".format(pid)),
                      encoding="utf-8") as fh:
                session = json.load(fh)
        except (OSError, ValueError):
            session = {}
        path = session.get("socket", "")
        mode = stat.S_IMODE(os.stat(path).st_mode) if path and os.path.exists(path) else None
        check("its channel: a Unix socket in the session directory, only for this user, no port",
              path == os.path.join(directory, "channel-{:d}.sock".format(pid)) and
              mode == 0o600 and "port" not in session, "{} {}".format(session.get("socket"),
                                                                       oct(mode or 0)))
    return pid if agent.up else 0


def new_scene(agent):
    answer = agent("run", "-c", NEW_SCENE)
    check("new scene, step 1: read_homefile as a step of its own, exit 0, prints nothing",
          answer.code == 0 and not answer.text, answer.short())
    answer = agent("run", "-c", "clear({:d})".format(FRAMES))
    check("new scene, step 2: clear(8), exit 0, prints only one line on what it removed",
          answer.code == 0 and not answer.out and one_line(answer.err) and
          answer.err.startswith("- Camera, Cube, Light; - material "), answer.short())
    answer = agent("scene")
    check("scene: frames 1-8 and no objects",
          answer.code == 0 and "frames 1-{:d} ".format(FRAMES) in answer.out and
          answer.out.rstrip().endswith("no objects"), answer.short())


def build(agent):
    """The steps of the film up to the light. Returns the scene and Ball as the agent saw them."""
    answer = agent("run", "-c", SETUP)
    check("build step 1, run -c: render_setup 320x180 CYCLES 8 samples and world, exit 0",
          answer.code == 0 and not answer.err, answer.short())

    os.makedirs(os.path.join(agent.work, "out"), exist_ok=True)
    with open(os.path.join(agent.work, "out", "step.py"), "w", encoding="utf-8") as fh:
        fh.write(STEP)
    answer = agent("run", "out/step.py")
    check("build step 2 from a file, run out/step.py: pbr, flat, add, key, camera, exit 0, "
          "one line on what it added", answer.code == 0 and not answer.out and answer.err ==
          "+ Ball, Box, Camera, Camera Target +1 more; + material Blue, Grass, Red\n",
          answer.short())

    scene = agent("scene")
    lines = scene.out.splitlines()
    first = lines[0] if lines else ""
    ball = [line for line in lines if line.startswith("Ball ")]
    expected = ["Ground mesh at (0, 0, 0)", "Box mesh at (2.5, 0, 0.75)",
                "Camera camera at (0, -9, 4)"]
    check("scene: short and correct: frames, size, engine, camera, every object, Ball animated",
          scene.code == 0 and len(scene.text) <= ANSWER_LIMIT and
          all(part in first for part in ("frames 1-8", "24 fps", "320x180", "cycles",
                                         "camera Camera")) and
          all(line in lines for line in expected) and len(ball) == 1 and
          ball[0].startswith("Ball mesh at (-3, 0, 1)") and "animated 1-8" in ball[0],
          "{:d} characters: {:s}".format(len(scene.text), scene.short(400)))

    inspect = agent("inspect", "Ball")
    lines = inspect.out.splitlines()
    check("inspect Ball: a few lines, where it is, its size, material Red, location keyed 1-8",
          inspect.code == 0 and not inspect.err and 1 <= len(lines) <= 4 and
          lines[0].startswith("Ball: mesh at (-3, 0, 1)") and "size (2, 2, 2)" in lines[0] and
          "materials Red" in inspect.out and "animated location 1-8" in inspect.out,
          inspect.short(300))
    answer = agent("inspect", "Bal")
    check("inspect a name that is not there: exit 1, one line that names Ball",
          answer.code == 1 and one_line(answer.text) and "Ball" in answer.text, answer.short())
    return scene.out, inspect.out


def bad_step(agent, before):
    answer = agent("checkpoint", "before-light")
    check("checkpoint before-light: exit 0, prints nothing",
          answer.code == 0 and not answer.text, answer.short())

    answer = agent("run", "-c", BAD_STEP)
    lines = answer.err.splitlines()
    check("a bad step fails: exit 1, a short message on line 2 of your code and the error",
          answer.code == 1 and not answer.out and 2 <= len(lines) <= 4 and
          len(answer.err) < 300 and "line 2 of your code" in answer.err and
          "NameError" in answer.err and "fill_energy" in answer.err, answer.short(300))
    answer = agent("scene")
    check("the bad step left the scene as far as it got: its first line added Sun",
          answer.code == 0 and "\nSun light at" in answer.out, answer.short(400))

    answer = agent("restore", "before-light")
    check("restore before-light: exit 0, prints nothing",
          answer.code == 0 and not answer.text, answer.short())
    answer = agent("scene")
    check("after restore the scene is exactly as at the checkpoint",
          answer.code == 0 and answer.out == before, answer.short(400))


def light_step(agent):
    answer = agent("run", "-c", LIGHT)
    check("light step after the restore: the helpers still work, exit 0",
          answer.code == 0 and answer.err == "+ Sun\n", answer.short())
    answer = agent("inspect", "Sun")
    check("inspect Sun: sun light, energy 3, turned 40 and 30 degrees",
          answer.code == 0 and answer.out.startswith("Sun: sun light, energy 3,") and
          "rot (40, 0, 30)" in answer.out and len(answer.text) < 200, answer.short())
    answer = agent("scene")
    check("scene now lists Sun too", answer.code == 0 and "\nSun light at" in answer.out,
          answer.short(400))
    return answer.out


def picture(agent, name, *argv):
    """A command that writes a picture and names it with its size. Returns the size."""
    answer = agent(*argv)
    path = [arg for arg in argv if arg.endswith(".jpg")][0]
    reported = picture_reported(answer)
    actual = picture_size(os.path.join(agent.work, path))
    check(name, answer.code == 0 and one_line(answer.text) and not answer.err and
          answer.out.startswith(path + " ") and reported is not None and reported == actual,
          "{:s}; the file is {}, {:.1f} s".format(answer.short(), actual, answer.seconds))
    return reported


def look(agent):
    fast = picture(agent, "look out/look.jpg --fast writes a picture of the size it reports",
                   "look", "out/look.jpg", "--fast")
    real = picture(agent, "look out/look.jpg writes a picture of the size it reports",
                   "look", "out/look.jpg")
    sizes = [size for size in (fast, real) if size]
    # A picture larger than the render shows nothing more and costs the agent more tokens.
    check("look: the pictures are no larger than the 320x180 render, nothing upsampled",
          sizes and all(w <= WIDTH and h <= HEIGHT for w, h in sizes),
          "look --fast {}, look {}".format(fast, real))
    picture(agent, "preview out/preview.jpg writes a picture of the size it reports",
            "preview", "out/preview.jpg")


def render(agent):
    answer = agent("check")
    errors, warnings = findings(answer)
    check("check before rendering: no E, no W without a reason, exit 0",
          answer.code == 0 and not errors and not unexplained(warnings) and not answer.err,
          answer.short(400) if answer.text else "nothing to say")

    answer = agent("render", "out/frames")
    frames = os.path.join(agent.work, "out", "frames")
    names = sorted(os.listdir(frames)) if os.path.isdir(frames) else []
    expected = ["{:04d}.png".format(frame) for frame in range(1, FRAMES + 1)]
    sizes = {picture_size(os.path.join(frames, name)) for name in names}
    # A render longer than 5 s also says how far it is ("... 7/8 frames after 5 s").
    said = "".join(line for line in answer.text.splitlines(True) if not line.startswith("... "))
    check("render out/frames: one line (and the progress), 8 PNG frames of 320x180",
          answer.code == 0 and one_line(said) and names == expected and
          sizes == {(WIDTH, HEIGHT)},
          "{:s}; {:d} files of {}".format(answer.short(), len(names), sorted(sizes)))
    try:
        first = red_center(os.path.join(frames, expected[0]))
        last = red_center(os.path.join(frames, expected[-1]))
    except (OSError, ValueError, IndexError, UnboundLocalError) as ex:
        first = last = (None, 0)
        print("      could not read the frames: {!r}".format(ex))
    check("the frames show the film: the red ball moves to the right from frame 1 to 8",
          first[0] is not None and last[0] is not None and first[1] > 300 and
          last[1] > 300 and last[0] - first[0] > 40,
          "ball at x {} ({:d} px) in frame 1, at {} ({:d} px) in frame 8".format(
              first[0] and round(first[0]), first[1], last[0] and round(last[0]), last[1]))

    answer = agent("video", "out/frames", "out/film.mp4")
    path = os.path.join(agent.work, "out", "film.mp4")
    try:
        with open(path, "rb") as fh:
            head = fh.read(12)
        size = os.path.getsize(path)
    except OSError:
        head, size = b"", 0
    check("video out/frames out/film.mp4: one line naming 8 frames, an MP4 file",
          answer.code == 0 and one_line(answer.text) and "8 frames" in answer.out and
          head[4:8] == b"ftyp" and size > 1000,
          "{:s}; {:d} bytes".format(answer.short(), size))

    answer = agent("check", "out/frames", "--video", "out/film.mp4")
    errors, warnings = findings(answer)
    check("check out/frames --video out/film.mp4: no E, no W without a reason, exit 0",
          answer.code == 0 and not errors and not unexplained(warnings) and not answer.err,
          answer.short(400) if answer.text else "nothing to say")

    picture(agent, "sheet out/frames out/sheet.jpg writes a picture of the size it reports",
            "sheet", "out/frames", "out/sheet.jpg")


def save(agent, scene, ball):
    answer = agent("save", "out/scene.blend")
    path = os.path.join(agent.work, "out", "scene.blend")
    try:
        with open(path, "rb") as fh:
            head = fh.read(7)
    except OSError:
        head = b""
    # A .blend file, compressed with zstd (Blender 5 does by default) or not.
    check("save out/scene.blend: exit 0, prints nothing, the .blend file is there",
          answer.code == 0 and not answer.text and
          (head == b"BLENDER" or head[:4] == b"\x28\xb5\x2f\xfd"),
          "{:s}; starts with {!r}".format(answer.short(), head))

    agent("run", "-c", NEW_SCENE)
    answer = agent("scene")
    check("opening it again, step 1: after read_homefile the film is gone",
          answer.code == 0 and "Ball" not in answer.out and "Sun" not in answer.out,
          answer.short(300))
    answer = agent("run", "-c", "bpy.ops.wm.open_mainfile(filepath='out/scene.blend')")
    check("opening it again, step 2: open_mainfile of out/scene.blend, exit 0",
          answer.code == 0 and one_line(answer.err) and answer.err.startswith("+ Ball, Box"),
          answer.short())
    answer = agent("scene")
    # Also says that look, preview and render put back what they changed for a while.
    check("the saved file has the scene as the agent built it: same scene summary",
          answer.code == 0 and sorted(answer.out.splitlines()) == sorted(scene.splitlines()),
          answer.short(400))
    answer = agent("inspect", "Ball")
    check("and Ball as it was, with its keys", answer.code == 0 and answer.out == ball,
          answer.short(300))


STATS = re.compile(r"(\d+) commands, (\d+) characters written, (\d+) characters read, "
                   r"(\d+) pictures with (\d+) pixels.*?(\d+) requests")


def stats(agent):
    answer = agent("stats")
    match = STATS.search(answer.out)
    got = dict(zip(("commands", "written", "read", "pictures", "pixels", "requests"),
                   (int(n) for n in match.groups()))) if match else {}
    check("stats: the cost of the session in one line, exit 0",
          answer.code == 0 and one_line(answer.text) and match is not None, answer.short(300))
    if not got:
        return {}
    ledger = agent.ledger()
    for key, what in (("commands", "every command the agent ran with a Blender up"),
                      ("written", "every character the agent typed, the step file too"),
                      ("read", "every character the agent read"),
                      ("pictures", "every picture"), ("pixels", "their pixels")):
        check("stats counts {:s}: {:d}".format(what, ledger[key]), got[key] == ledger[key],
              "stats says {:d}".format(got[key]))
    longest = max(agent.counted(), key=lambda a: len(a.text))
    check("every answer is short: at most {:d} characters".format(ANSWER_LIMIT),
          len(longest.text) <= ANSWER_LIMIT,
          "the longest, {:s}: {:d}".format(longest.argv[0], len(longest.text)))
    for key, limit, why in (
            ("read", READ_LIMIT, "about 750 tokens for the session"),
            ("written", WRITTEN_LIMIT, "commands and the step file"),
            ("pixels", PIXEL_LIMIT, "about 1275 tokens for 4 pictures")):
        check("cost: {:s} at most {:d} ({:s})".format(key, limit, why), got[key] <= limit,
              str(got[key]))
    # A command is one request; the helpers are loaded once per Blender: from the compiled ones
    # kept (wave 26), else sent, compiled and kept, one request more.
    check("cost: one request to Blender per command, and two to load the helpers",
          got["requests"] <= got["commands"] + 2,
          "{:d} requests for {:d} commands".format(got["requests"], got["commands"]))
    return got


def runaway(agent, pid, scene):
    answer = agent("run", "--timeout", "2", "-c", RUNAWAY, timeout=120)
    check("a runaway loop with --timeout 2 is stopped: exit 1, a short message, ~2 s",
          answer.code == 1 and not answer.out and len(answer.err) < 300 and
          ("TimeoutError" in answer.err or "stopped" in answer.err) and
          1.9 <= answer.seconds <= RUNAWAY_LIMIT,
          "{:.1f} s, {:s}".format(answer.seconds, answer.short()))
    answer = agent("ping")
    try:
        state = json.loads(answer.out)
    except ValueError:
        state = {}
    check("Blender still answers after it: ping, the same Blender",
          answer.code == 0 and isinstance(state, dict) and state.get("pid") == pid,
          answer.short())
    answer = agent("scene")
    check("and the scene is still there", answer.code == 0 and
          sorted(answer.out.splitlines()) == sorted(scene.splitlines()), answer.short(400))


def end(agent, pid):
    session = agent.env["BLENDER_AI_FIRST_DIR"]
    answer = agent("stop")
    agent.up = False
    check("stop: exit 0, prints nothing", answer.code == 0 and not answer.text, answer.short())
    check("the Blender process is gone", not pid_alive(pid), str(pid))
    running = processes_of(session)
    check("nothing of this session is left running", not running, str(running))
    # The compiled helpers stay for the next Blender (wave 26).
    # Kept on purpose: the compiled helpers and what renders took (render --estimate learns).
    left = sorted(set(os.listdir(session)) - {"kit-cache", "renders.jsonl"}) \
        if os.path.isdir(session) else []
    check("no session, output, checkpoint or usage file is left behind", not left, " ".join(left))
    answer = agent("ping")
    check("ping after stop: no Blender, exit 2, one line",
          answer.code == 2 and one_line(answer.text) and "client.py start" in answer.text,
          answer.short())


def summary(agent, got, seconds):
    ledger = agent.ledger()
    slow = sorted(agent.log, key=lambda a: a.seconds, reverse=True)[:3]
    print("summary: {:d} commands ({:d} counted by stats), {:d} characters written, {:d} read, "
          "{:d} pictures with {:d} pixels (~{:d} tokens), help {:d} characters once; "
          "{:.1f} s in all, slowest {:s}".format(
              len(agent.log), got.get("commands", ledger["commands"]),
              got.get("written", ledger["written"]), got.get("read", ledger["read"]),
              got.get("pictures", ledger["pictures"]), got.get("pixels", ledger["pixels"]),
              round(got.get("pixels", ledger["pixels"]) / 784), agent.help_size,
              seconds, ", ".join("{:s} {:.1f} s".format(a.argv[0], a.seconds) for a in slow)),
          flush=True)


def main():
    blender = blender_path()
    keep = "--keep" in sys.argv[1:]
    time_start = time.monotonic()
    work = tempfile.mkdtemp(prefix="aif-e2e-work-")
    session = tempfile.mkdtemp(prefix="aif-e2e-session-")
    os.chmod(session, 0o700)
    env = dict(os.environ, BLENDER_AI_FIRST_DIR=session)
    env.pop("BLENDER_AI_FIRST_BLENDER", None)
    # The channel as an agent gets it: a Unix socket in the session directory, where there is
    # one; Windows has none, 0 takes any free port there, not the one of another Blender.
    if os.name == "nt":
        env["BLENDER_AI_FIRST_PORT"] = "0"
    else:
        env.pop("BLENDER_AI_FIRST_PORT", None)
    agent = Agent(work, env)
    pid, got = 0, {}
    try:
        pid = begin(agent, blender)
        if pid:
            new_scene(agent)
            before, ball = build(agent)
            bad_step(agent, before)
            scene = light_step(agent)
            look(agent)
            render(agent)
            save(agent, scene, ball)
            got = stats(agent)
            runaway(agent, pid, scene)
            end(agent, pid)
    finally:
        # Never leave a Blender of this test behind, whatever failed.
        for number in [pid] + (processes_of(session) or []):
            if pid_alive(number):
                try:
                    os.kill(number, KILL)
                except OSError:
                    pass
        if keep:
            print("work folder kept: " + work)
        else:
            shutil.rmtree(work, ignore_errors=True)
        shutil.rmtree(session, ignore_errors=True)
    summary(agent, got, time.monotonic() - time_start)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
