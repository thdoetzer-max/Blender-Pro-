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
    # The agent's code imports Blender's modules by these names: a helper of the same name
    # would be taken by `import gpu`, and the helper's name by the module.
    modules = {"bpy", "bmesh", "mathutils", "gpu", "gpu_extras", "blf", "aud", "bl_math",
               "idprop", "imbuf", "freestyle", "bpy_extras", "bl_ui", "addon_utils"}
    public = {name for name in top_level_names("kit.py") | top_level_names("qc.py")
              if not name.startswith("_")}
    check("no helper has the name of a module of Blender the agent imports",
          not public & modules, ", ".join(sorted(public & modules)))
    tests = sorted("tests/" + name for name in os.listdir(os.path.join(ROOT, "tests"))
                   if name.endswith(".py"))
    for name in ["client.py", "clientlib.py", "server.py", "kit.py", "qc.py"] + tests:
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
    test_python()
    test_daily_build()
    return finish()


def test_daily_build():
    """The nightly CI takes the newest daily build for Linux and the architecture."""
    import daily_build

    def build(version, arch="x86_64", cycle="alpha", mtime=1, platform="linux", end=".tar.xz"):
        return dict(version=version, architecture=arch, release_cycle=cycle, file_mtime=mtime,
                    platform=platform, file_name="blender-{}-{}{}".format(version, arch, end))

    builds = [build("5.3.1", cycle="stable"), build("5.4.0", mtime=1), build("5.4.0", mtime=5),
              build("5.10.0", platform="windows"), build("5.4.0", end=".tar.xz.sha256", mtime=9),
              build("5.3.2", arch="aarch64", cycle="candidate")]
    newest = daily_build.pick(builds, "x86_64")
    check("daily_build: the highest version for Linux x86_64, of it the newest file",
          newest is builds[2], str(newest))
    check("--cycle stable: the newest stable one; arm64 finds aarch64; none: None",
          daily_build.pick(builds, "x86_64", "stable") is builds[0] and
          daily_build.pick(builds, "arm64") is builds[5] and
          daily_build.pick(builds, "arm64", "stable") is None)
    check("5.10 is newer than 5.4", daily_build.version_of(dict(version="5.10.0")) >
          daily_build.version_of(dict(version="5.4.0")))


def test_python():
    """The client runs on Python 3.8 and newer; an older one says so in one line."""
    import glob
    import subprocess
    import clientlib
    minimum = clientlib.MINIMUM_PYTHON
    for name in ("client.py", "clientlib.py"):
        with open(os.path.join(ROOT, name), encoding="utf-8") as fh:
            source = fh.read()
        try:
            ast.parse(source, feature_version=minimum)
            ok = ""
        except SyntaxError as ex:
            ok = "line {}: {}".format(ex.lineno, ex.msg)
        check("{:s} has no syntax newer than Python {:d}.{:d}".format(name, *minimum), not ok, ok)
    launcher = clientlib.INIT_LAUNCHER.format(where="here", importing="import clientlib")
    for name, source in (("client.py", None), ("the launcher of init", launcher)):
        if source is None:
            with open(os.path.join(ROOT, name), encoding="utf-8") as fh:
                source = fh.read()
        code = ("import sys\nsys.path.insert(0, {!r})\nsys.version_info = (3, 7, 1)\n"
                "sys.argv = ['client.py', 'help']\nexec(compile({!r}, 'client.py', 'exec'), "
                "{{'__name__': '__main__'}})".format(ROOT, source))
        done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                              timeout=60)
        check(name + " on Python 3.7: one line that says which Python it needs, exit 1",
              done.returncode == 1 and done.stdout == "" and done.stderr ==
              "client.py needs Python 3.8 or newer, this is Python 3.7: run it with python3 "
              "3.8 or newer\n", repr(done.stderr))
    # The oldest Python there is here (uv installs them to ~/.local/bin), if any.
    found = [path for version in ("3.8", "3.9") for path in
             glob.glob(os.path.expanduser("~/.local/bin/python" + version)) +
             [p for p in [__import__("shutil").which("python" + version)] if p]]
    if not found:
        print("test_python: no Python 3.8 or 3.9 here, the client is not run on one")
        return
    done = subprocess.run([found[0], os.path.join(ROOT, "client.py"), "recipe"],
                          capture_output=True, text=True, timeout=60)
    check("the client runs on " + os.path.basename(found[0]),
          done.returncode == 0 and done.stdout.startswith("Recipes"), done.stderr[-300:])


if __name__ == "__main__":
    sys.exit(main())
