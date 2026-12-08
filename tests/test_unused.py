"""Checks without Blender of tests/unused_helpers.py, the tool that finds helpers nothing uses.

    python3 tests/test_unused.py
"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import ROOT, check, finish  # noqa: E402

TOOL = os.path.join(HERE, "unused_helpers.py")
PROBE = "def aif_probe_nobody_calls(x):\n    return x\n\n\ndef aif_probe_a_test_calls():\n" \
        "    return 1\n"


def tool(*argv):
    done = subprocess.run([sys.executable, TOOL, *argv], capture_output=True, text=True)
    return done.returncode, done.stdout + done.stderr


def row(text, name):
    """The cells of the row of name, or None."""
    for line in text.split("\n"):
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if cells and cells[0] == name:
            return cells
    return None


def layout(work, split):
    """A copy of the repository with the probe in the kit: as kit_probe.py beside kit.py
    (split) or as a module of a package kit/; a test calls one of the two names."""
    root = os.path.join(work, split)
    os.makedirs(os.path.join(root, "tests"))
    for name in ("clientlib.py", "qc.py"):
        shutil.copy(os.path.join(ROOT, name), root)
    if split == "files":
        shutil.copy(os.path.join(ROOT, "kit.py"), root)
        probe = os.path.join(root, "kit_probe.py")
    else:
        os.makedirs(os.path.join(root, "kit"))
        shutil.copy(os.path.join(ROOT, "kit.py"), os.path.join(root, "kit", "__init__.py"))
        probe = os.path.join(root, "kit", "probe.py")
    with open(probe, "w", encoding="utf-8") as fh:
        fh.write(PROBE)
    with open(os.path.join(root, "tests", "test_probe.py"), "w", encoding="utf-8") as fh:
        fh.write("get('aif_probe_a_test_calls()')\n")
    return root, os.path.relpath(probe, root)


def main():
    code, text = tool("--markdown")
    add = row(text, "add")
    check("the tool runs on this repository: a table, add used by tests, recipe, help, with "
          "the tokens of help add and its share of the core", code == 0 and add is not None and
          all(user in add[2].split() for user in ("tests", "recipe", "help")) and
          int(add[3]) > 20 and int(add[4]) > 5, repr(add or text[-300:]))
    work = tempfile.mkdtemp(prefix="aif-unused-")
    try:
        extra = os.path.join(work, "probe.py")
        with open(extra, "w", encoding="utf-8") as fh:
            fh.write(PROBE)
        code, text = tool("--markdown", "--extra", extra)
        probe = row(text, "aif_probe_nobody_calls")
        check("a helper nobody calls: used by -, no help tokens", code == 0 and probe is not None
              and probe[2:] == ["-", "-", "-"], repr(probe))
        lines = [line for line in text.split("\n") if line.startswith("| ")]
        first = sorted(line.split("|")[1].strip() for line in lines[1:3])
        check("names used by nothing come first: here the two of the probe",
              first == ["aif_probe_a_test_calls", "aif_probe_nobody_calls"], repr(first))
        check("the summary counts them", "2 used by nothing" in text, text[-120:])
        for split in ("files", "package"):
            root, where = layout(work, split)
            code, text = tool("--markdown", "--root", root)
            nobody = row(text, "aif_probe_nobody_calls")
            tested = row(text, "aif_probe_a_test_calls")
            add = row(text, "add")
            check("kit as {:s}: the probe is found in {:s}, unused; the other one used by "
                  "tests; add still has its help".format(
                      "kit.py + kit_*.py" if split == "files" else "a package kit/", where),
                  code == 0 and nobody is not None and nobody[1] == where and nobody[2] == "-" and tested is not None and
                  tested[2] == "tests" and add is not None and "help" in add[2],
                  repr((nobody, tested, add)))
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
