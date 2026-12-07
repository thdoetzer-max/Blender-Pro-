"""Client for the command channel of the AI-first Blender (scripts/startup/bl_ai_first.py).

From the shell, one command per step of the agent:

    python3 client.py ping
    python3 client.py help                      # the helpers that `run` code can use
    python3 client.py run -l "Add a cube" -c "add('cube', flat('Red', '#e8463a'), 'Box')"
    python3 client.py run -l "Build the scene" scene.py
    python3 client.py run --timeout 30 scene.py  # stopped after 30 s (600 by default, 0: never)
    python3 client.py scene                     # short summary of the scene
    python3 client.py look look.jpg             # small picture of the current frame
    python3 client.py inspect "Ball*"           # facts about objects, defaults left out
    python3 client.py render frames/            # all frames, one visible step per frame
    python3 client.py video frames/ film.mp4
    python3 client.py sheet frames/ sheet.jpg   # several frames in one small picture
    python3 client.py check frames/ --video film.mp4   # quality gate, prints only problems
    python3 client.py shot window.png           # the Blender window, as people see it
    python3 client.py save film.blend
    python3 client.py log actions.txt           # all actions so far, into a file
    python3 client.py stats                     # what this session cost the agent so far

As a module:

    from client import Blender
    blender = Blender()                       # newest running session of this user
    blender.run("bpy.ops.mesh.primitive_cube_add()", label="Add a cube")

The code runs inside Blender on the main thread. The value of the variable `result` comes back.

Everything here is made to cost an agent few tokens: helpers live in kit.py and are loaded into
Blender once, loops over frames run here, answers are short, error traces are cut down to the
lines of the agent. `stats` counts what the agent wrote and read, so savings can be measured.
"""
import argparse
import ast
import hashlib
import json
import os
import re
import shlex
import socket
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
BLENDER_SIDE = ("kit.py", "qc.py")
# What an agent types in front of every command, counted as written by it.
COMMAND_PREFIX = "python3 client.py "
OUTPUT_LIMIT = 1500


def session_dir():
    return os.environ.get("BLENDER_AI_FIRST_DIR") or os.path.join(
        os.path.expanduser("~"), ".blender-ai-first")


def pid_alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def find_session(pid=None):
    """The session file of the given process, or of the newest running Blender."""
    directory = session_dir()
    sessions = []
    for name in os.listdir(directory) if os.path.isdir(directory) else []:
        if not (name.startswith("session-") and name.endswith(".json")):
            continue
        path = os.path.join(directory, name)
        try:
            with open(path, encoding="utf-8") as fh:
                session = json.load(fh)
        except (OSError, ValueError):
            continue
        if pid is not None and session.get("pid") != pid:
            continue
        if not pid_alive(session.get("pid", -1)):
            continue
        sessions.append((os.path.getmtime(path), session))
    if not sessions:
        raise RuntimeError("No running AI-first Blender found in " + directory)
    return max(sessions, key=lambda item: item[0])[1]


def blender_side():
    """(code that loads kit.py and qc.py into Blender, version of that code).

    Both files run in one namespace of their own, `_aif`. Their public names are then copied
    into the namespace of the agent's code. A variable of the agent with the name of a helper
    can so never break the helpers, they do not look their names up in the agent's namespace.
    """
    sources = []
    for name in BLENDER_SIDE:
        with open(os.path.join(HERE, name), encoding="utf-8") as fh:
            sources.append((name, fh.read()))
    version = hashlib.sha1("".join(s for _n, s in sources).encode("utf-8")).hexdigest()[:12]
    code = '_aif = {"__name__": "aif_kit"}\n' + "".join(
        'exec(compile({!r}, "<{:s}>", "exec"), _aif)\n'.format(source, name)
        for name, source in sources)
    code += ('globals().update((name, value) for name, value in _aif.items() '
             'if not name.startswith("_"))\n')
    return code + "_aif_kit = {!r}\n".format(version), version


def reference():
    """The text an agent reads to use the helpers, taken from kit.py without running it."""
    with open(os.path.join(HERE, "kit.py"), encoding="utf-8") as fh:
        for node in ast.parse(fh.read()).body:
            if isinstance(node, ast.Assign) and node.targets[0].id == "REFERENCE":
                return node.value.value
    raise RuntimeError("kit.py has no REFERENCE")


def trim_error(error, shift=0):
    """Cut a traceback from Blender down to the frames of the agent's code and the message."""
    files = {"<ai-first>": "your code", "<kit.py>": "kit.py", "<qc.py>": "qc.py"}
    lines = []
    keep = True
    for line in error.rstrip().split("\n"):
        if line.startswith("Traceback (most recent call last)"):
            continue
        match = re.match(r'  File "(.*?)", line (\d+)(?:, in (.*))?$', line)
        if match:
            name, number, function = match.groups()
            keep = name in files
            if keep:
                number = int(number) - (shift if name == "<ai-first>" else 0)
                where = "" if function in (None, "<module>") else " in " + function
                lines.append("line {:d} of {:s}{:s}".format(number, files[name], where))
        elif keep or not line.startswith("    "):
            lines.append(line)
    return "\n".join(lines)


def cap(text, limit=OUTPUT_LIMIT):
    """Long output would cost the agent more than it is worth, keep the start and the end."""
    if len(text) <= limit:
        return text
    head, tail = limit * 2 // 3, limit // 3
    return "{:s}\n... {:d} characters left out, --full shows all ...\n{:s}".format(
        text[:head].rstrip(), len(text) - head - tail, text[-tail:].lstrip())


class BlenderError(RuntimeError):
    pass


class Blender:
    def __init__(self, session=None, pid=None, timeout=3600.0):
        self.session = session or find_session(pid)
        self.timeout = timeout
        self.sock = socket.create_connection(("127.0.0.1", self.session["port"]), timeout=timeout)
        self.stream = self.sock.makefile("rwb")
        self.requests = 0

    def close(self):
        self.stream.close()
        self.sock.close()

    def wait(self, limit):
        """Seconds to wait for an answer when the code may run `limit` seconds.

        Never less than the code may run, plus some time for the queue, the undo step and the log.
        0 is no limit, so no end of the wait either. None: the wait this client was made with.
        """
        if limit == 0 or self.timeout is None:
            return None
        return max(self.timeout, (limit or 0.0) + 60.0)

    def request(self, **request):
        request.setdefault("token", self.session["token"])
        self.sock.settimeout(self.wait(request.get("timeout")))
        self.requests += 1
        self.stream.write(json.dumps(request).encode("utf-8") + b"\n")
        self.stream.flush()
        line = self.stream.readline()
        if not line:
            raise BlenderError("Blender closed the connection")
        return json.loads(line)

    def ping(self):
        return self.request(type="ping")

    def _kit_file(self):
        return os.path.join(session_dir(), "kit-{:d}".format(self.session["pid"]))

    def key(self):
        """Names this session in the files next to it. A process ID alone can come back."""
        return hashlib.sha1(self.session["token"].encode("utf-8")).hexdigest()[:12]

    def load_kit(self):
        code, version = blender_side()
        response = self.request(type="exec", code=code, label="Load the helper kit", undo=False)
        if not response.get("ok"):
            raise BlenderError(response.get("error", "unknown error"))
        with open(self._kit_file(), "w", encoding="utf-8") as fh:
            fh.write(version + self.key())

    def run(self, code, label="", undo=True, kit=False, timeout=None):
        """Run code in Blender. Returns the value of `result`, raises BlenderError on failure.

        With `kit` the helpers of kit.py and qc.py can be used. They are sent once per Blender
        and again when they changed, never with every request.

        Code that runs longer than `timeout` seconds is stopped (None or 0: no limit).
        """
        if kit:
            version = blender_side()[1]
            try:
                with open(self._kit_file(), encoding="utf-8") as fh:
                    loaded = fh.read() == version + self.key()
            except OSError:
                loaded = False
            if not loaded:
                self.load_kit()
            # One line in front of the code, trim_error() takes it out of the line numbers again.
            guard = 'if globals().get("_aif_kit") != {!r}: raise NameError("aif-kit-missing")\n'
            response = self.request(type="exec", code=guard.format(version) + code, label=label,
                                    undo=undo, timeout=timeout)
            if not response.get("ok") and "aif-kit-missing" in response.get("error", ""):
                # Blender lost the helpers, for example because another client replaced them.
                self.load_kit()
                response = self.request(type="exec", code=guard.format(version) + code,
                                        label=label, undo=undo, timeout=timeout)
        else:
            response = self.request(type="exec", code=code, label=label, undo=undo,
                                    timeout=timeout)
        if not response.get("ok"):
            raise BlenderError(response.get("error", "unknown error"))
        if response.get("stdout"):
            self.output(response["stdout"])
        return response.get("result")

    def output(self, text):
        sys.stdout.write(text)


# -----------------------------------------------------------------------------
# What a session costs the agent

class Usage:
    """Counts per Blender what the agent wrote and read, in usage-<pid>.json next to the session."""
    KEYS = ("commands", "written", "read", "pictures", "pixels", "requests")

    def __init__(self, blender):
        self.session = blender.key()
        self.path = os.path.join(session_dir(), "usage-{:d}.json".format(blender.session["pid"]))

    def read(self):
        try:
            with open(self.path, encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            data = {}
        if data.get("session") != self.session:
            data = {}
        return {key: int(data.get(key, 0)) for key in self.KEYS}

    def add(self, **counts):
        data = self.read()
        for key, value in counts.items():
            data[key] += value
        with open(self.path, "w", encoding="utf-8") as fh:
            json.dump(dict(data, session=self.session), fh)
        # Files of Blenders that are gone.
        directory = os.path.dirname(self.path)
        for name in os.listdir(directory):
            match = re.match(r"(?:usage-(\d+)\.json|kit-(\d+))$", name)
            if match and not pid_alive(int(match.group(1) or match.group(2))):
                os.remove(os.path.join(directory, name))

    def text(self):
        data = self.read()
        return ("{commands:d} commands, {written:d} characters written, {read:d} characters read, "
                "{pictures:d} pictures with {pixels:d} pixels (about {tokens:d} tokens at one per "
                "28x28 pixels), {requests:d} requests to Blender").format(
                    tokens=round(data["pixels"] / 784), **data)


class Output:
    """Prints and counts what the agent gets to read."""

    def __init__(self):
        self.read = 0
        self.pictures = 0
        self.pixels = 0

    def __call__(self, text, stream=None):
        if text and not text.endswith("\n"):
            text += "\n"
        self.read += len(text)
        (stream or sys.stdout).write(text)

    def picture(self, path, size):
        self.pictures += 1
        self.pixels += size[0] * size[1]
        self("{:s} {:d}x{:d}".format(path, *size))


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--pid", type=int, help="process ID of the Blender to talk to")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("ping", help="state of Blender")
    commands.add_parser("help", help="the helpers that `run` code can use")
    commands.add_parser("scene", help="short summary of the scene")
    commands.add_parser("stats", help="what the session cost the agent so far")

    run = commands.add_parser("run", help="run Python code in Blender")
    run.add_argument("-l", "--label", default="", help="what this step does, shown in Blender")
    run.add_argument("-c", "--code", help="Python code to run")
    run.add_argument("--no-undo", action="store_true", help="do not make an undo step")
    run.add_argument("--timeout", type=float, default=600.0, metavar="S",
                     help="stop the code after S seconds, 0 for no limit (600)")
    run.add_argument("--full", action="store_true", help="do not shorten long output")
    run.add_argument("file", nargs="?", help="file with Python code, '-' or nothing for stdin")

    look = commands.add_parser("look", help="small picture of one frame")
    look.add_argument("file")
    look.add_argument("--frame", type=int)
    look.add_argument("--width", type=int, default=480)
    look.add_argument("--fast", action="store_true", help="Workbench, solid colors: the layout")

    inspect = commands.add_parser("inspect", help="facts about objects, defaults left out")
    inspect.add_argument("name", help="object name, * and ? work")

    render = commands.add_parser("render", help="render the frames as PNG files")
    render.add_argument("directory")
    render.add_argument("--start", type=int)
    render.add_argument("--end", type=int)

    video = commands.add_parser("video", help="cut rendered frames into an H.264 video")
    video.add_argument("directory")
    video.add_argument("file")

    sheet = commands.add_parser("sheet", help="several frames in one small picture")
    sheet.add_argument("directory")
    sheet.add_argument("file")
    sheet.add_argument("--count", type=int, default=8)
    sheet.add_argument("--columns", type=int, default=4)
    sheet.add_argument("--width", type=int, default=320)

    for name, text in (("shot", "screenshot of the Blender window, what people see"),
                       ("save", "save the .blend file"),
                       ("log", "write the list of all actions to a text file")):
        commands.add_parser(name, help=text).add_argument("file")

    check = commands.add_parser("check", help="quality gate, prints only problems")
    check.add_argument("directory", nargs="?", help="rendered frames")
    check.add_argument("--video", help="video made from the frames")
    check.add_argument("--frames", type=int, help="number of frames there should be")
    return parser


def command(args, blender, out, stdin):
    """Run one command. Returns (exit code, characters of code read from a file or stdin)."""
    name = args.command
    # What Blender prints by itself ("Info: Saved ...") is of no use to the agent.
    blender.output = lambda text: None
    if name == "help":
        pass
    elif name == "ping":
        out(json.dumps(blender.ping()["result"], separators=(",", ":")))
    elif name == "run":
        if args.code is not None:
            code, extra = args.code, 0
        else:
            if args.file in (None, "-"):
                code = sys.stdin.read() if stdin is None else stdin
            else:
                with open(args.file, encoding="utf-8") as fh:
                    code = fh.read()
            extra = len(code)
        printed = []
        blender.output = printed.append
        try:
            result = blender.run(code, label=args.label, undo=not args.no_undo, kit=True,
                                 timeout=args.timeout)
        except BlenderError as ex:
            out(cap("".join(printed)) if not args.full else "".join(printed))
            out(trim_error(str(ex), shift=1), sys.stderr)
            return 1, extra
        text = "".join(printed)
        if result is not None:
            text += json.dumps(result, separators=(",", ":"))
        out(text if args.full else cap(text))
        return 0, extra
    elif name == "scene":
        out(blender.run("result = _aif['aif_scene']()", label="Summarize the scene", undo=False, kit=True))
    elif name == "look":
        path = os.path.abspath(args.file)
        label = "Look at the picture" if args.frame is None else "Look at frame {:d}".format(
            args.frame)
        out.picture(args.file, blender.run(
            "result = _aif['aif_look']({!r}, {:d}, {!r}, {!r})".format(
                path, args.width, args.frame, args.fast),
            label=label, undo=False, kit=True))
    elif name == "inspect":
        found, text = blender.run("result = _aif['aif_inspect']({!r})".format(args.name),
                                  label="Inspect " + args.name, undo=False, kit=True)
        out(text, None if found else sys.stderr)
        return (0 if found else 1), 0
    elif name == "render":
        directory = os.path.abspath(args.directory)
        os.makedirs(directory, exist_ok=True)
        start, end = blender.run(
            "result = [bpy.context.scene.frame_start, bpy.context.scene.frame_end]",
            label="Start the render", undo=False, kit=True)
        start = start if args.start is None else args.start
        end = end if args.end is None else args.end
        time_start = time.monotonic()
        for frame in range(start, end + 1):
            # One request per frame, so people see every frame as a step in the log.
            blender.run("_aif['aif_render_frame']({:d}, {!r})".format(
                frame, os.path.join(directory, "{:04d}.png".format(frame))),
                label="Render frame {:d} of {:d}".format(frame - start + 1, end - start + 1),
                undo=False, kit=True)
        out("{:d} frames in {:s}, {:.0f} s".format(end - start + 1, args.directory,
                                                   time.monotonic() - time_start))
    elif name == "video":
        frames = blender.run("result = _aif['aif_encode']({!r}, {!r})".format(
            os.path.abspath(args.directory), os.path.abspath(args.file)),
            label="Cut the frames into a video", undo=False, kit=True)
        out("{:s}, {:d} frames".format(args.file, frames))
    elif name == "sheet":
        out.picture(args.file, blender.run("result = _aif['aif_sheet']({!r}, {!r}, {:d}, {:d}, {:d})".format(
            os.path.abspath(args.directory), os.path.abspath(args.file), args.count, args.columns,
            args.width), label="Make a contact sheet", undo=False, kit=True))
    elif name == "shot":
        blender.run("bpy.ops.screen.screenshot(filepath={!r})".format(os.path.abspath(args.file)),
                    label="Take a screenshot of the window", undo=False)
    elif name == "save":
        blender.run("bpy.ops.wm.save_as_mainfile(filepath={!r})".format(
            os.path.abspath(args.file)), label="Save the file", undo=False)
    elif name == "log":
        # Straight into the file. Read through the agent, the log would only cost tokens.
        text = blender.run("result = bpy.data.texts['AI First Log'].as_string()",
                           label="Write down the action log", undo=False)
        with open(args.file, "w", encoding="utf-8") as fh:
            fh.write(text)
    elif name == "check":
        found = blender.run("result = _aif['qc_run']({!r}, {!r}, {!r})".format(
            args.directory and os.path.abspath(args.directory),
            args.video and os.path.abspath(args.video), args.frames),
            label="Check the quality", undo=False, kit=True)
        # Nothing to say when all is well. Errors first.
        for level, code, text in sorted(found, key=lambda finding: finding[0]):
            out("{:s} {:s}: {:s}".format(level, code, text))
        return (1 if any(level == "E" for level, _code, _text in found) else 0), 0
    return 0, 0


def main(argv=None, stdin=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    args = build_parser().parse_args(argv)
    out = Output()
    if args.command == "help":
        out(reference())
    try:
        blender = Blender(pid=args.pid)
    except (RuntimeError, OSError) as ex:
        if args.command == "help":
            return 0
        print(ex, file=sys.stderr)
        return 2
    usage = Usage(blender)
    if args.command == "stats":
        print(usage.text())
        return 0

    extra = 0
    try:
        code, extra = command(args, blender, out, stdin)
    except BlenderError as ex:
        out(trim_error(str(ex)), sys.stderr)
        code = 1
    counts = dict(commands=1, written=len(COMMAND_PREFIX + shlex.join(argv)) + extra,
                  read=out.read, pictures=out.pictures, pixels=out.pixels,
                  requests=blender.requests)
    usage.add(**counts)
    blender.close()
    return code


if __name__ == "__main__":
    sys.exit(main())
