"""Checks without Blender: things that break only when files come together.

    python3 tests/test_static.py
"""
import ast
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import ROOT, check, finish  # noqa: E402


def top_level_names(name):
    """Names a file defines at its top level."""
    with open(os.path.join(ROOT, name), encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    names = set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, ast.Assign):
            names.update(target.id for target in node.targets if isinstance(target, ast.Name))
    return names


def main():
    # kit.py and qc.py run in one namespace inside Blender, the second one would replace a
    # function of the first with the same name. Imports are left out: they are the same module.
    both = sorted(top_level_names("kit.py") & top_level_names("qc.py"))
    check("kit.py and qc.py define no name twice, qc.py would replace the one of kit.py",
          not both, ", ".join(both))
    tests = sorted("tests/" + name for name in os.listdir(os.path.join(ROOT, "tests"))
                   if name.endswith(".py"))
    for name in ["client.py", "server.py", "kit.py", "qc.py", "noui.py"] + tests:
        with open(os.path.join(ROOT, name), encoding="utf-8") as fh:
            source = fh.read()
        try:
            compile(source, name, "exec")
            ok = True
        except SyntaxError as ex:
            ok = False
            print(ex)
        check("{:s} compiles".format(name), ok)
    # Every test file is run by run_all.py, so a test nobody runs is a test that proves nothing.
    import run_all
    files = set(name for name in os.listdir(HERE) if name.startswith("test_") and name.endswith(".py"))
    check("run_all.py runs every test file", files == set(run_all.TESTS),
          "not run: %s, missing: %s" % (sorted(files - set(run_all.TESTS)),
                                        sorted(set(run_all.TESTS) - files)))
    return finish()


if __name__ == "__main__":
    sys.exit(main())
