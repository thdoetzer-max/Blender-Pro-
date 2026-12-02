"""Client for the command channel of the AI-first Blender (scripts/startup/bl_ai_first.py).

As a module:

    from client import Blender
    blender = Blender()                       # newest running session of this user
    blender.run("bpy.ops.mesh.primitive_cube_add()", label="Add a cube")

From the shell:

    python3 ai_first/client.py --ping
    python3 ai_first/client.py -l "Add a cube" -c "bpy.ops.mesh.primitive_cube_add()"
    python3 ai_first/client.py -l "Build the scene" scene.py

The code runs inside Blender on the main thread. The value of the variable `result` comes back.
"""
import argparse
import json
import os
import socket
import sys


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


class BlenderError(RuntimeError):
    pass


class Blender:
    def __init__(self, session=None, pid=None, timeout=3600.0):
        self.session = session or find_session(pid)
        self.sock = socket.create_connection(("127.0.0.1", self.session["port"]), timeout=timeout)
        self.stream = self.sock.makefile("rwb")

    def close(self):
        self.stream.close()
        self.sock.close()

    def request(self, **request):
        request.setdefault("token", self.session["token"])
        self.stream.write(json.dumps(request).encode("utf-8") + b"\n")
        self.stream.flush()
        line = self.stream.readline()
        if not line:
            raise BlenderError("Blender closed the connection")
        return json.loads(line)

    def ping(self):
        return self.request(type="ping")

    def run(self, code, label="", undo=True):
        """Run code in Blender. Returns the value of `result`, raises BlenderError on failure."""
        response = self.request(type="exec", code=code, label=label, undo=undo)
        if not response.get("ok"):
            raise BlenderError(response.get("error", "unknown error"))
        if response.get("stdout"):
            sys.stdout.write(response["stdout"])
        return response.get("result")


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--pid", type=int, help="process ID of the Blender to talk to")
    parser.add_argument("--ping", action="store_true", help="print the state and exit")
    parser.add_argument("-l", "--label", default="", help="what this step does, shown in Blender")
    parser.add_argument("-c", "--code", help="Python code to run")
    parser.add_argument("file", nargs="?", help="file with Python code, '-' for stdin")
    args = parser.parse_args()

    blender = Blender(pid=args.pid)
    if args.ping:
        print(json.dumps(blender.ping(), indent=2))
        return 0
    if args.code is not None:
        code = args.code
    elif args.file in (None, "-"):
        code = sys.stdin.read()
    else:
        with open(args.file, encoding="utf-8") as fh:
            code = fh.read()
    try:
        result = blender.run(code, label=args.label or (args.file or ""))
    except BlenderError as ex:
        print(ex, file=sys.stderr)
        return 1
    if result is not None:
        print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
