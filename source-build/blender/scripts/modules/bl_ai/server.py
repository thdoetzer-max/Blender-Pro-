# SPDX-License-Identifier: GPL-2.0-or-later

"""
The ``ai`` command: ways to reach a :class:`bl_ai.Session` from outside Blender.
"""

__all__ = (
    "main",
)

import base64
import json
import os
import socket
import stat
import sys

import bpy

from .session import Session

# Bytes of code in one call on the socket, as REQUEST_SIZE_MAX of the repo's server.py. A byte
# count beyond it is refused before anything is read: it would make Blender allocate it.
REQUEST_SIZE_MAX = 16 * 1024 * 1024
# Characters of the byte count line, newline included.
COUNT_SIZE_MAX = 16

USAGE = """\
usage: blender --factory-startup --command ai <mode>

  mcp              Serve the Model Context Protocol on stdin/stdout, as one tool: py(code).
                   The session lives as long as the client keeps the process.
  run [CODE]       Run CODE (or stdin) once and print the reply. No state is kept.
  serve SOCKET     Keep a session open on a Unix socket, for the `blender-ai` launcher.
  install DIR      Write the `blender-ai` launcher into DIR.

In a session these are ready to use: bpy, C, D, bmesh, Vector, Matrix, Euler, radians,
math, os, random, np, and the helpers scene(), look(), doc(), add(), select(), material(),
aim(), fcurves(), load(), sky(), animate(), render(). A call may run as long as it needs;
a reply to a slow one says how long it took.

MCP client entry for this build:
%s
"""

# Everything a model reads about the tool on every session, so every word counts.
TOOL = {
    "name": "py",
    "description": (
        "Python in a persistent headless Blender %d.%d; state stays between calls. "
        "Returns prints and the last expression's value. "
        "Ready: bpy, C=bpy.context, D=bpy.data, bmesh, Vector, Matrix, Euler, radians, math, os, random, np. "
        "Helpers (doc('name') explains): "
        "scene(filter='') lists objects; "
        "look(view='cam'|'persp'|'front'|'top'|..|'all', size=512, engine='EEVEE'|'WORKBENCH'|'CYCLES', "
        "target=None, frame=None, zoom=False) returns an image; 'all' = 4 views in one, frame=(1,24,48) = frames in one, "
        "zoom = real pixels around target; "
        "doc(x, filter='') shows operator arguments, type members with enum values, or searches the API; "
        "add(kind, name, at=, size=, mat=, parent=) makes an object fast, "
        "kind 'cube'|'cone'|'ico_sphere'|'empty'|'sun'|'lattice'|.. or a bmesh or mesh; "
        "select(*objs); material(name, color, on=obj, textures=folder, tile=metres, **principled_inputs); "
        "aim(obj, target) points a camera or light; fcurves(obj) replaces action.fcurves; "
        "load(blend, names=None) lists or appends from a file; sky(hdr=None, sun=(x,y)) lights with a sky; "
        "animate(x, path, {frame: value}) replaces a property's keys; "
        "render(mp4) renders the animation in the background, render() reports, stop=True ends it."
    ) % bpy.app.version[:2],
    "inputSchema": {
        "type": "object",
        "properties": {"code": {"type": "string"}},
        "required": ["code"],
    },
}

LAUNCHER = """\
#!/bin/sh
# blender-ai: run Python in a persistent headless Blender session.
#
#   blender-ai 'code'     run code; without an argument the code is read from stdin
#   blender-ai --stop     end the session
#
# BLENDER_AI_SESSION  session name, each name is its own Blender (default: default)
# BLENDER_AI_IDLE     seconds without a call before the session ends (default: 3600)
# BLENDER_AI_LOG      file that gets one JSON line per call (code, reply, seconds, failed)

bin=%s
sock="${TMPDIR:-/tmp}/blender-ai-$(id -u)-${BLENDER_AI_SESSION:-default}.sock"

if [ "$1" = --stop ]; then
  [ -S "$sock" ] || exit 0
  printf '16\\nraise SystemExit' | nc -U "$sock" >/dev/null 2>&1
  rm -f "$sock" "$sock.pid"
  exit 0
fi

if [ $# -gt 0 ]; then code=$1; else code=$(cat); fi

send() {
  { printf '%%s' "$code" | wc -c | tr -d ' '; printf '%%s' "$code"; } | nc -U "$sock" 2>/dev/null
}

alive() { kill -0 "$(cat "$sock.pid" 2>/dev/null)" 2>/dev/null; }

out=$(send)
sent=$?
# No answer on the socket, but the session lives: it is busy. Wait for it, starting a second
# one would split the state in two.
i=0
while [ $sent -ne 0 ] && [ $i -lt 600 ] && alive; do
  sleep 0.5
  i=$((i + 1))
  out=$(send)
  sent=$?
done
if [ $sent -ne 0 ]; then
  if alive; then
    echo "blender-ai: the session is busy and did not take the call" >&2
    exit 2
  fi
  # Nothing is listening: start a session.
  rm -f "$sock" "$sock.pid"
  nohup "$bin" --factory-startup --command ai serve "$sock" >/dev/null 2>&1 &
  i=0
  while [ ! -S "$sock" ] && [ $i -lt 150 ]; do sleep 0.1; i=$((i + 1)); done
  echo "(new session, Blender %s)"
  out=$(send) || { echo "blender-ai: could not start $bin" >&2; exit 2; }
fi

if [ -z "$out" ]; then
  # Connected, but Blender went away before replying.
  rm -f "$sock" "$sock.pid"
  echo "blender-ai: Blender crashed running this code, the session and its state are gone" >&2
  exit 2
fi

printf '%%s\\n' "$out" | sed 1d
[ "$(printf '%%s\\n' "$out" | head -n 1)" = 0 ]
"""


def _binary():
    # Absolute, the launcher and the MCP entry are used from other directories.
    return os.path.abspath(bpy.app.binary_path)


def _command_line(mode):
    return [_binary(), "--factory-startup", "--command", "ai", mode]


# -----------------------------------------------------------------------------
# Model Context Protocol, over stdio

def _mcp_handle(session, method, params):
    if method == "initialize":
        return {
            "protocolVersion": params.get("protocolVersion", "2025-06-18"),
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "blender-ai", "version": bpy.app.version_string},
        }
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": [TOOL]}
    if method == "tools/call":
        if params.get("name") != TOOL["name"]:
            raise LookupError("unknown tool %r" % params.get("name"))
        text, images, is_error = session.run(str(params.get("arguments", {}).get("code", "")))
        content = [{"type": "text", "text": text}] if text else []
        for path in images:
            with open(path, "rb") as fh:
                data = base64.b64encode(fh.read()).decode("ascii")
            content.append({"type": "image", "data": data, "mimeType": "image/jpeg"})
        return {"content": content, "isError": is_error}
    raise LookupError("method %r not found" % method)


def _mcp():
    # The protocol owns stdout. Blender and add-ons also print there, so move the real
    # stream to a private descriptor and point descriptor 1 at stderr before anything runs.
    sys.stdout.flush()
    # A lone surrogate the code printed (`print("\\ud800")`) can not be written as UTF-8; as
    # `\\ud800` it stays valid JSON, and the server does not end on it.
    out = os.fdopen(os.dup(1), "w", encoding="utf-8", errors="backslashreplace", newline="\n")
    os.dup2(2, 1)

    session = Session()
    while True:
        line = sys.stdin.buffer.readline()
        if not line:
            return 0
        if not line.strip():
            continue
        request_id = None
        try:
            message = json.loads(line)
            request_id = message.get("id")
            if "method" not in message:
                # A reply to a request of ours; we never send any.
                continue
            reply = {"result": _mcp_handle(session, message["method"], message.get("params") or {})}
        except SystemExit:
            return 0
        except LookupError as ex:
            reply = {"error": {"code": -32601, "message": str(ex)}}
        except Exception as ex:
            reply = {"error": {"code": -32603, "message": "%s: %s" % (type(ex).__name__, ex)}}
        if request_id is None:
            # Notifications get no reply.
            continue
        reply.update(jsonrpc="2.0", id=request_id)
        out.write(json.dumps(reply, ensure_ascii=False, separators=(",", ":")) + "\n")
        out.flush()


# -----------------------------------------------------------------------------
# Shell access

def _reply_text(text, images):
    return "\n".join(filter(None, (text, *("[image %s]" % path for path in images))))


def _run(args):
    code = args[0] if args else sys.stdin.read()
    text, images, is_error = Session().run(code)
    print(_reply_text(text, images))
    return 1 if is_error else 0


def _serve(args):
    if not args:
        print("ai serve: missing SOCKET", file=sys.stderr)
        return 2
    path = args[0]
    idle = float(os.environ.get("BLENDER_AI_IDLE", 3600))
    session = Session()
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    # Whatever arrives on this socket is executed, so only the owner may connect.
    umask = os.umask(0o177)
    try:
        server.bind(path)
    finally:
        os.umask(umask)
    # Calls that arrive during a long one wait in this queue.
    server.listen(socket.SOMAXCONN)
    server.settimeout(idle)
    # Lets the launcher tell a busy session from a dead one.
    pid_path = path + ".pid"
    with open(pid_path, "w", encoding="utf-8") as fh:
        fh.write("%d\n" % os.getpid())
    try:
        while True:
            try:
                connection, _ = server.accept()
            except socket.timeout:
                return 0
            stop = False
            with connection, connection.makefile("rb") as reader:
                connection.settimeout(None)
                try:
                    # Framed as: byte count, newline, that many bytes of code.
                    size = int(reader.readline(COUNT_SIZE_MAX))
                    if not 0 <= size <= REQUEST_SIZE_MAX:
                        reply = "1\nThe request is too large\n"
                    else:
                        data = reader.read(size)
                        if len(data) < size:
                            # The caller went away half way: run nothing of it.
                            continue
                        text, images, is_error = session.run(data.decode("utf-8"))
                        reply = "%d\n%s\n" % (is_error, _reply_text(text, images))
                except SystemExit:
                    reply, stop = "0\nsession ended\n", True
                except Exception as ex:
                    reply = "1\nai serve: bad request (%s)\n" % ex
                try:
                    connection.sendall(reply.encode("utf-8", "backslashreplace"))
                except OSError:
                    # The caller gave up waiting.
                    pass
            if stop:
                return 0
    finally:
        server.close()
        for leftover in (path, pid_path):
            try:
                os.unlink(leftover)
            except OSError:
                pass


def _install(args):
    if not args:
        print("ai install: missing DIR", file=sys.stderr)
        return 2
    path = os.path.join(args[0], "blender-ai")
    os.makedirs(args[0], exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(LAUNCHER % ("'%s'" % _binary().replace("'", "'\\''"), bpy.app.version_string))
    os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    print(path)
    return 0


def main(argv):
    """
    Entry point of ``blender --command ai``.

    :param argv: The arguments after ``ai``.
    :type argv: list[str]
    :return: The exit code.
    :rtype: int
    """
    mode, args = (argv[0], argv[1:]) if argv else ("help", [])
    if mode == "mcp":
        return _mcp()
    if mode == "run":
        return _run(args)
    if mode == "serve":
        return _serve(args)
    if mode == "install":
        return _install(args)
    line = _command_line("mcp")
    config = json.dumps({"mcpServers": {"blender-ai": {"command": line[0], "args": line[1:]}}}, indent=2)
    print(USAGE % config)
    return 0 if mode in {"help", "-h", "--help"} else 2
