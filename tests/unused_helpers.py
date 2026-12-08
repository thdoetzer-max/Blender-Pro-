"""Which helpers of kit and qc nothing uses, and what each costs in `help`. A tool, not a test.

    python3 tests/unused_helpers.py [--root DIR] [--markdown] [--extra FILE ...]

Reads the public names (functions and classes not starting with _) of kit.py, kit_*.py, the
package kit/ if there is one, and qc.py, without running them. For each name it looks who uses it:

    tests    a test file (tests/test_*.py, harness.py, test_helpers.py) calls it, in code or in
             the code it sends to Blender as a string
    recipe   the code of a `recipe` (RECIPES of clientlib.py)
    bench    the benchmark (tests/*bench*.py)
    help     REFERENCE has an entry for it, so `help NAME` shows it to the agent
    client   clientlib.py calls it, in the code a command sends
    kit      another helper of kit or qc calls or names it

"Calls it" means `name(` with no letter, digit, _ or . in front, or `_aif["name"]`; kit uses
the parsed code. Tokens are characters / 4, as in test_tokens.py: help is what `help NAME`
prints, core is the share of the core of `help` (printed in every session) that is its lines.

Sorted: the fewest users first, then the most help tokens. A name with no user at all is a
candidate to drop; Nick decides on the table, this tool deletes nothing.
"""
import argparse
import ast
import glob
import importlib.util
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# This tool and its test name helpers only as examples.
SKIP = {"unused_helpers.py", "test_unused.py"}
USERS = ("tests", "recipe", "bench", "help", "client", "kit")


def tokens(text):
    return round(len(text) / 4)


def kit_files(root):
    """The files of kit and qc, in the order they load: kit.py, kit_*.py, kit/**.py, qc.py."""
    found = []
    if os.path.isfile(os.path.join(root, "kit.py")):
        found.append(os.path.join(root, "kit.py"))
    found += sorted(glob.glob(os.path.join(root, "kit_*.py")))
    package = os.path.join(root, "kit")
    if os.path.isdir(package):
        found += sorted(glob.glob(os.path.join(package, "**", "*.py"), recursive=True))
    if os.path.isfile(os.path.join(root, "qc.py")):
        found.append(os.path.join(root, "qc.py"))
    return found


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def public_names(files):
    """{name: (file, top-level node)} of the public functions and classes, and
    {file: parsed tree}."""
    names, trees = {}, {}
    for path in files:
        tree = ast.parse(read(path), path)
        trees[path] = tree
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and \
                    not node.name.startswith("_"):
                names.setdefault(node.name, (path, node))
    return names, trees


def kit_users(names, trees):
    """The names some other top-level node of kit or qc refers to."""
    used = set()
    for tree in trees.values():
        for top in tree.body:
            own = getattr(top, "name", None)
            for node in ast.walk(top):
                if isinstance(node, ast.Name) and node.id in names and node.id != own:
                    used.add(node.id)
                elif isinstance(node, ast.Constant) and isinstance(node.value, str) and \
                        node.value in names and node.value != own:
                    # _aif["name"], getattr(..., "name"), a table of helpers by name.
                    used.add(node.value)
    return used


def calls(names, text):
    """The names that text calls: `name(` or _aif["name"]."""
    found = set(re.findall(r"(?<![\w.])([A-Za-z_]\w*)\s*\(", text))
    found |= set(re.findall(r"""_aif\[["'](\w+)["']\]""", text))
    return found & set(names)


def load_clientlib(root):
    path = os.path.join(root, "clientlib.py")
    if not os.path.isfile(path):
        return None
    spec = importlib.util.spec_from_file_location("aif_clientlib_scan", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def reference(root, files, clientlib):
    """The Reference of `help`, from REFERENCE in whichever kit file holds it; None without."""
    if clientlib is None:
        return None
    for path in files:
        tree = ast.parse(read(path))
        for node in tree.body:
            if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == \
                    "REFERENCE":
                return clientlib.Reference(node.value.value)
    return None


def core_share(ref, names):
    """{name: tokens of the core of help that are its lines}. A line that holds several
    helpers (flat() toon() pbr()) is split evenly; its indented continuation goes with it."""
    share = {}
    owners = []
    for line in ref.core().split("\n"):
        if line.startswith("Commands:") or line.startswith("  ") and owners == ["*commands"]:
            # The list of commands: each name costs itself and a space.
            for word in line.replace("Commands:", "").split():
                if word in names:
                    share[word] = share.get(word, 0) + (len(word) + 1) / 4
            owners = ["*commands"]
            continue
        found = [name for name in re.findall(r"(?<![\w.])([A-Za-z_]\w*)\(", line)
                 if name in names]
        if found and line.startswith("  ") and not line.startswith("      "):
            owners = list(dict.fromkeys(found))
        elif not line.startswith("      "):
            owners = []
        for name in owners:
            share[name] = share.get(name, 0) + len(line) / 4 / len(owners)
    return {name: round(value) for name, value in share.items()}


def scan(root=ROOT, extra=()):
    """[(name, file, [user, ...], help tokens, core tokens)], sorted."""
    files = kit_files(root) + [os.path.abspath(path) for path in extra]
    names, trees = public_names(files)
    users = {name: set() for name in names}
    for name in kit_users(names, trees):
        users[name].add("kit")
    tests = os.path.join(root, "tests")
    for path in sorted(glob.glob(os.path.join(tests, "*.py"))):
        base = os.path.basename(path)
        if base in SKIP:
            continue
        if "bench" in base:
            label = "bench"
        elif base.startswith("test_") or base in ("harness.py", "test_helpers.py"):
            label = "tests"
        else:
            continue
        for name in calls(names, read(path)):
            users[name].add(label)
    clientlib = load_clientlib(root)
    if clientlib is not None:
        for name in calls(names, read(os.path.join(root, "clientlib.py"))):
            users[name].add("client")
        for _what, code, _then in getattr(clientlib, "RECIPES", {}).values():
            for name in calls(names, code):
                users[name].add("recipe")
    ref = reference(root, files, clientlib)
    entries, core = {}, {}
    if ref is not None:
        core = core_share(ref, names)
        for name in names:
            if name in ref.entries:
                users[name].add("help")
                entries[name] = tokens(ref.entry(name))
    rows = []
    for name, (path, _node) in names.items():
        # Outside root (an --extra file, maybe on another drive on Windows): its name only.
        inside = os.path.normcase(path).startswith(os.path.normcase(root) + os.sep)
        where = os.path.relpath(path, root) if inside else os.path.basename(path)
        rows.append((name, where, [u for u in USERS if u in users[name]],
                     entries.get(name, 0), core.get(name, 0)))
    # Outside users first: kit alone keeps a helper alive but not for the agent.
    rows.sort(key=lambda row: (len([u for u in row[2] if u != "kit"]), len(row[2]),
                               -(row[3] + row[4]), row[0]))
    return rows


def table(rows, markdown=False):
    head = ("name", "file", "used by", "help NAME", "core")
    body = [(name, path, " ".join(used) or "-", str(entry) if entry else "-",
             str(core) if core else "-") for name, path, used, entry, core in rows]
    if markdown:
        lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
        lines += ["| " + " | ".join(row) + " |" for row in body]
        return "\n".join(lines)
    widths = [max(len(row[i]) for row in [head] + body) for i in range(len(head))]
    return "\n".join("  ".join(cell.ljust(width) for cell, width in zip(row, widths)).rstrip()
                     for row in [head] + body)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--root", default=ROOT, help="the folder of kit.py (this repository)")
    parser.add_argument("--extra", nargs="*", default=[], help="more files counted as kit")
    parser.add_argument("--markdown", action="store_true", help="a Markdown table")
    args = parser.parse_args(argv)
    rows = scan(os.path.abspath(args.root), args.extra)
    print(table(rows, args.markdown))
    unused = [row for row in rows if not row[2]]
    outside = [row for row in rows if row[2] in ([], ["kit"])]
    print("\n{:d} names; {:d} used by nothing, {:d} more only by other helpers".format(
        len(rows), len(unused), len(outside) - len(unused)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
