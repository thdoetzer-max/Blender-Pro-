"""The two channels into a Blender for the AI stay alike where they mean the same thing.

    python3 tests/test_source_build_parity.py        # no Blender needed, a Blender argument is ignored

`server.py` is the channel of client.py. `source-build/blender/scripts/modules/bl_ai/` is the one of
the self-built Blender (`blender --command ai`, source-build/README.md): an MCP server with one
tool and a Unix socket for the `blender-ai` launcher. A fix to one that the other misses breaks
the self-built Blender silently, nothing in tests/ runs it. So both are read with `ast`, never run,
and each aspect of their protocols is compared:

- SAME: must be equal. A difference is a fix that went into one channel only.
- DIFFERENT: differ on purpose, why is written beside it. The values of both are pinned: when
  either changes, the test fails and the entry is looked at again (and removed when both agree).
- PENDING: an open pull request changes server.py so that it agrees with bl_ai. Either value of
  server.py passes until it is merged; then the entry can go.
"""
import ast
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import ROOT, check, finish  # noqa: E402

SERVER = "server.py"
BL_AI = "source-build/blender/scripts/modules/bl_ai/"

SAME = {
    "ping": "both answer a ping",
    "request_max": "the largest request in bytes (16 MiB)",
    "too_large_text": 'a larger one is refused with "The request is too large"',
    "socket_mode": "the Unix socket is made with umask 0o177: only its owner may connect",
    "stderr_in_reply": "what the code writes to stderr, its warnings too, reaches the agent",
    "finished_hidden": "the {'FINISHED'} of an operator as the last line is not shown",
    "poll_hint": 'a "poll() failed" error gets a hint',
    "surrogate_safe": "a lone surrogate the code prints does not break the reply",
}

DIFFERENT = {
    "requests": (
        ["exec", "ping", "quit", "reset"],
        ["initialize", "ping", "tools/call", "tools/list"],
        "bl_ai speaks MCP: exec is tools/call of the one tool py(code), quit is `raise SystemExit` "
        "on the socket or the end of stdin, initialize and tools/list are MCP's handshake. "
        "No reset: a fresh namespace is a new session (blender-ai --stop)."),
    "reply_fields": (
        ["changes", "error", "memory", "ms", "note", "ok", "result", "rollback", "stderr",
         "stdout"],
        ["content", "isError"],
        "server.py answers client.py with JSON fields; bl_ai answers the model itself with one "
        "text (stdout, value, error, changes) and the images of look()."),
    "result_max": (
        100000, 4000,
        "server.py's limit is for JSON that client.py shortens again; bl_ai's text goes straight "
        "into the model's context."),
    "float_format": (
        "{:.6g}", "%.4f",
        "server.py keeps 6 significant digits in JSON data; bl_ai writes text for a model, "
        "4 decimals are what it reads."),
    "token": (
        True, False,
        "server.py can listen on TCP, where anyone on the machine may connect, so it needs a "
        "token. bl_ai listens only on a Unix socket of mode 0600 (socket_mode, tcp)."),
    "tcp": (
        True, False,
        "server.py needs TCP on Windows and with BLENDER_AI_FIRST_PORT; the self-built Blender "
        "is macOS only (source-build/README.md)."),
    "timeout": (
        True, False,
        "bl_ai: a call runs as long as it needs, the reply of a slow one says how long it took "
        "(session.py SLOW); the MCP client decides when to give up."),
    "code_name": (
        "<ai-first>", "<ai-%d>",
        "bl_ai compiles each call under its own name to quote the code of an earlier call when "
        "a function it defined fails later."),
    "connection_max": (
        32, None,
        "bl_ai serves one connection at a time, later ones wait in the listen backlog."),
}

PENDING = {
    "listen_backlog": (
        ["8", "socket.SOMAXCONN"], "PR 13 (fuzz test) sets server.py to socket.SOMAXCONN"),
    "bom": ([False, True], "PR 13 (fuzz test) strips a byte order mark in server.py"),
}


def parse(path):
    with open(os.path.join(ROOT, path), encoding="utf-8") as fh:
        return ast.parse(fh.read(), path)


def constant(node):
    """The value of a literal, also of arithmetic on literals (16 * 1024 * 1024); else None."""
    try:
        return ast.literal_eval(node)
    except ValueError:
        pass
    if isinstance(node, ast.BinOp):
        left, right = constant(node.left), constant(node.right)
        if isinstance(left, int) and isinstance(right, int):
            if isinstance(node.op, ast.Mult):
                return left * right
            if isinstance(node.op, ast.Add):
                return left + right
    return None


def constants(tree):
    """The names a module sets at its top level to a constant value."""
    found = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and \
                isinstance(node.targets[0], ast.Name):
            found[node.targets[0].id] = constant(node.value)
    return found


def strings(tree):
    return {node.value for node in ast.walk(tree)
            if isinstance(node, ast.Constant) and isinstance(node.value, str)}


def function(tree, name):
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return node
    raise LookupError("no function {:s}".format(name))


def calls(tree, name):
    """Calls of `anything.name(...)` and of `name(...)`."""
    return [node for node in ast.walk(tree) if isinstance(node, ast.Call) and (
        isinstance(node.func, ast.Attribute) and node.func.attr == name or
        isinstance(node.func, ast.Name) and node.func.id == name)]


def compared_to(tree, variable):
    """The strings a variable is compared with: `kind == "exec"`."""
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Compare) and isinstance(node.left, ast.Name) and \
                node.left.id == variable and isinstance(node.ops[0], ast.Eq):
            value = constant(node.comparators[0])
            if isinstance(value, str):
                found.add(value)
    return found


def dict_keys(tree, having):
    """The string keys of the dict literals that have the key `having`."""
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Dict):
            keys = {key.value for key in node.keys if isinstance(key, ast.Constant)}
            if having in keys:
                found |= {key for key in keys if isinstance(key, str)}
    return found


def keyword(call, name):
    return next((item.value for item in call.keywords if item.arg == name), None)


def umask(tree):
    # os.umask(0o177), then os.umask(umask) to put it back.
    values = [constant(call.args[0]) for call in calls(tree, "umask") if call.args]
    values = [value for value in values if value is not None]
    return values[0] if len(set(values)) == 1 else values


def listen(tree):
    values = [ast.unparse(call.args[0]) for call in calls(tree, "listen") if call.args]
    return values[0] if len(set(values)) == 1 else values


def poll_hint(texts):
    """An error text or the pattern that finds one: "poll() failed", r"...\\.poll\\(\\)"."""
    return any("poll() failed" in text or "\\.poll\\(\\)" in text for text in texts)


def float_format(tree):
    found = [text for text in strings(function(tree, "_float")) if "." in text and
             ("{" in text or "%" in text)]
    return found[0] if len(found) == 1 else found


def surrogate_safe(tree):
    """
    Whether no reply can raise UnicodeEncodeError on a lone surrogate (`print("\\ud800")`): JSON
    is ASCII (json.dumps' default), or written to a stream with an `errors` handler; a text reply
    is encoded with an error handler.
    """
    for func in ast.walk(tree):
        if not isinstance(func, ast.FunctionDef):
            continue
        handled = any(keyword(call, "errors") is not None
                      for call in calls(func, "fdopen") + calls(func, "open"))
        for call in calls(func, "dumps"):
            ascii_value = keyword(call, "ensure_ascii")
            if ascii_value is not None and constant(ascii_value) is False and not handled:
                return False
        for call in calls(func, "encode"):
            owner = call.func.value
            if isinstance(owner, ast.Name) and owner.id.startswith("reply") and \
                    len(call.args) < 2 and keyword(call, "errors") is None:
                return False
    return True


def server_profile():
    tree = parse(SERVER)
    names = constants(tree)
    texts = strings(tree)
    requests = compared_to(function(tree, "_request_execute"), "kind")
    fields = dict_keys(tree, "ok")
    for node in ast.walk(tree):
        # response["changes"] = ...
        if isinstance(node, ast.Subscript) and isinstance(node.ctx, ast.Store) and \
                isinstance(node.value, ast.Name) and node.value.id == "response":
            key = constant(node.slice)
            if isinstance(key, str):
                fields.add(key)
    request_reads = {constant(call.args[0]) for call in calls(function(tree, "_code_run"), "get")}
    return {
        "ping": "ping" in requests,
        "request_max": names.get("REQUEST_SIZE_MAX"),
        "too_large_text": any("The request is too large" in text for text in texts),
        "socket_mode": umask(tree),
        "stderr_in_reply": "stderr" in fields,
        "finished_hidden": "FINISHED" in texts,
        "poll_hint": poll_hint(texts),
        "surrogate_safe": surrogate_safe(tree),
        "requests": sorted(requests),
        "reply_fields": sorted(fields),
        "result_max": names.get("RESULT_SIZE_MAX"),
        "float_format": float_format(tree),
        "token": "token" in texts and bool(calls(tree, "compare_digest")),
        "tcp": any(isinstance(node, ast.Attribute) and node.attr == "AF_INET"
                   for node in ast.walk(tree)),
        "timeout": "timeout" in request_reads,
        "code_name": names.get("CODE_NAME"),
        "connection_max": names.get("CONNECTION_MAX"),
        "listen_backlog": listen(tree),
        "bom": "﻿" in texts,
    }


def bl_ai_profile():
    tree = parse(BL_AI + "server.py")
    session = parse(BL_AI + "session.py")
    names = constants(tree)
    texts = strings(tree) | strings(session)
    handle = function(tree, "_mcp_handle")
    return {
        "ping": "ping" in compared_to(handle, "method"),
        "request_max": names.get("REQUEST_SIZE_MAX"),
        "too_large_text": any("The request is too large" in text for text in texts),
        "socket_mode": umask(tree),
        "stderr_in_reply": bool(calls(function(session, "_run"), "redirect_stderr")),
        "finished_hidden": "FINISHED" in texts,
        "poll_hint": poll_hint(texts),
        "surrogate_safe": surrogate_safe(tree) and surrogate_safe(session),
        "requests": sorted(compared_to(handle, "method")),
        "reply_fields": sorted(dict_keys(handle, "isError")),
        "result_max": constants(session).get("LIMIT"),
        "float_format": float_format(session),
        "token": "token" in texts,
        "tcp": any(isinstance(node, ast.Attribute) and node.attr == "AF_INET"
                   for node in ast.walk(tree)),
        "timeout": "timeout" in compared_to(tree, "mode") or "TimeoutError" in texts,
        "code_name": next((text for text in strings(session) if text.startswith("<ai-")), None),
        "connection_max": names.get("CONNECTION_MAX"),
        "listen_backlog": listen(tree),
        "bom": "﻿" in texts,
    }


def main():
    server, bl_ai = server_profile(), bl_ai_profile()
    listed = set(SAME) | set(DIFFERENT) | set(PENDING)
    check("every aspect is in exactly one list", len(listed) == len(SAME) + len(DIFFERENT) +
          len(PENDING) and listed == set(server) == set(bl_ai),
          sorted(listed.symmetric_difference(server)))
    for name, what in SAME.items():
        check("same in both channels: " + what, server[name] == bl_ai[name] and
              server[name] not in (None, False, []),
              "server.py {!r}, bl_ai {!r}".format(server[name], bl_ai[name]))
    for name, (server_value, bl_ai_value, why) in DIFFERENT.items():
        check("different on purpose: {:s}".format(name),
              (server[name], bl_ai[name]) == (server_value, bl_ai_value),
              "now server.py {!r}, bl_ai {!r}; listed {!r}, {!r}: look at it again ({:s})".format(
                  server[name], bl_ai[name], server_value, bl_ai_value, why))
        check("still different: {:s} (else remove it from DIFFERENT)".format(name),
              server[name] != bl_ai[name], repr(server[name]))
    for name, (server_values, why) in PENDING.items():
        check("pending in server.py, {:s}: {:s}".format(name, why),
              server[name] in server_values and bl_ai[name] == server_values[-1],
              "server.py {!r}, bl_ai {!r}".format(server[name], bl_ai[name]))
    return finish()


if __name__ == "__main__":
    sys.exit(main())
