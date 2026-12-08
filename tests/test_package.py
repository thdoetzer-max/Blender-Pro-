"""The package: pip install blender-ai-first[bpy] gives the tool and Blender as the bpy module
(FFmpeg inside). Builds the wheel, installs it into a new venv (without bpy: the Blender of the
tests drives), and works the way an agent does: init a folder, help, start, run, look, stop.
init from this folder works too, and start finds a bpy in its own Python.

    python3 tests/test_package.py /path/to/blender       # or a Python with the bpy module

The version is 0.WAVE.N of the highest wave in ROADMAP.md (.github/release_notes.py gives a tag its
notes). The Docker image is built and tried by .github/workflows/docker.yml, the release by release.yml.
"""
import ast
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import ROOT, blender_path, check, finish  # noqa: E402

CLIENT = os.path.join(ROOT, "client.py")


def run(argv, cwd=None, environ=None, timeout=300):
    done = subprocess.run(argv, cwd=cwd, env=environ, capture_output=True, text=True,
                          timeout=timeout)
    return done.returncode, done.stdout + done.stderr


def test_wheel(base, blender):
    wheels = os.path.join(base, "wheels")
    # Built from a copy: setuptools leaves build/ and an .egg-info in the folder it builds.
    source = os.path.join(base, "source")
    shutil.copytree(ROOT, source, ignore=shutil.ignore_patterns(
        ".git", "out", "tests", "build", "*.egg-info", "__pycache__", "worktrees"))
    # pip gets setuptools for the build; without a package index, the one installed is tried.
    for isolation in ([], ["--no-build-isolation"]):
        code, text = run([sys.executable, "-m", "pip", "wheel", source, "--no-deps", "-w",
                          wheels, "-q"] + isolation, timeout=600)
        if code == 0:
            break
    built = [name for name in os.listdir(wheels)] if os.path.isdir(wheels) else []
    if not check("the wheel builds", code == 0 and len(built) == 1, text[-500:]):
        return
    wheel = os.path.join(wheels, built[0])
    with zipfile.ZipFile(wheel) as archive:
        names = set(archive.namelist())
        entry = [archive.read(n).decode() for n in names if n.endswith("entry_points.txt")]
    package = {"blender_ai_first/" + n for n in ("clientlib.py", "server.py", "kit.py", "qc.py",
                                                 "CLAUDE.md",
                                                 ".claude/settings.json")}
    check("it holds the code side by side, CLAUDE.md and the settings, no tests",
          package <= names and not any("/tests/" in n or n.startswith("tests/") for n in names),
          " ".join(sorted(names))[:600])
    check("and the command blender-ai-first", entry and
          "blender-ai-first = blender_ai_first.clientlib:main" in entry[0], str(entry))
    venv = os.path.join(base, "venv")
    code, text = run([sys.executable, "-m", "venv", venv])
    # Scripts\python.exe and Scripts\blender-ai-first.exe on Windows.
    scripts = os.path.join(venv, "Scripts" if os.name == "nt" else "bin")
    python = os.path.join(scripts, "python")
    code, text = run([python, "-m", "pip", "install", "-q", "--no-deps", wheel])
    if not check("it installs into a new venv", code == 0, text[-400:]):
        return
    work = os.path.join(base, "agent")
    command = os.path.join(scripts, "blender-ai-first")
    code, text = run([command, "init", work])
    with open(os.path.join(work, "client.py"), encoding="utf-8") as fh:
        launcher = fh.read()
    check("blender-ai-first init DIR: client.py of the package, CLAUDE.md, the settings",
          code == 0 and "from blender_ai_first import clientlib" in launcher and
          os.path.isfile(os.path.join(work, "CLAUDE.md")) and
          os.path.isfile(os.path.join(work, ".claude", "settings.json")), text)
    session = os.path.join(base, "session")
    os.makedirs(session, mode=0o700)
    environ = dict(os.environ, BLENDER_AI_FIRST_DIR=session, BLENDER_AI_FIRST_PORT="0")
    steps = [["help"], ["start", "--blender", blender],
             ["run", "-c", "clear(1); add('cube', '#c0392b', 'Box'); "
                           "camera((4, -6, 3), (0, 0, 0)); light('SUN', 'Sun', 3)"],
             ["look", "out/a.jpg", "--fast"], ["check"], ["stop"]]
    answers = [run([python, "client.py"] + step, cwd=work, environ=environ) for step in steps]
    check("in it, the installed client works as the agent uses it: help, start, run, look, "
          "check, stop", all(code == 0 for code, _t in answers) and
          answers[3][1].startswith("out/a.jpg 480x270"), str(answers)[-700:])


def test_here(base):
    work = os.path.join(base, "here")
    environ = dict(os.environ, BLENDER_AI_FIRST_DIR=os.path.join(base, "nowhere"))
    code, text = run([sys.executable, CLIENT, "init", work], environ=environ)
    with open(os.path.join(work, "client.py"), encoding="utf-8") as fh:
        launcher = fh.read()
    check("init from this folder: a client.py that loads the code from here",
          code == 0 and "sys.path.insert(0, {!r})".format(ROOT) in launcher, text)
    code, text = run([sys.executable, "client.py", "recipe"], cwd=work, environ=environ)
    check("and it runs: recipe, without a Blender", code == 0 and text.startswith("Recipes"),
          text[:200])
    code, text = run([sys.executable, CLIENT, "init", work], environ=environ)
    check("init does not replace what is there, --force does",
          code == 1 and text == "There already: client.py CLAUDE.md .claude/settings.json; "
          "init --force replaces them\n" and
          run([sys.executable, CLIENT, "init", work, "--force"], environ=environ)[0] == 0, text)
    code, text = run([sys.executable, CLIENT, "init", ROOT], environ=environ)
    check("init of the folder of the code says it has them", code == 1 and
          "is the folder of the code" in text, text)


def test_find(blender):
    code, text = run([blender, "-c", "import sys; sys.path.insert(0, {!r}); import clientlib; "
                      "import os; os.environ.pop('BLENDER_AI_FIRST_BLENDER', None); "
                      "clientlib.install_patterns = lambda *a: []; "
                      "os.environ['PATH'] = ''; print(clientlib.find_blender())".format(ROOT)])
    if os.path.basename(blender).startswith("python"):
        try:
            found, hint = ast.literal_eval(text.strip().splitlines()[-1])
        except (ValueError, SyntaxError, IndexError, TypeError):
            found = hint = None
        # samefile: macOS names a Python of the tool cache by its framework path.
        check("start without --blender takes the bpy module of its own Python",
              code == 0 and hint is None and isinstance(found, str) and os.path.exists(found)
              and os.path.samefile(found, blender), text)


def test_version():
    # The version is 0.WAVE.0: the release of a tag takes its notes from that wave's row.
    sys.path.insert(0, os.path.join(ROOT, ".github"))
    import release_notes
    highest = max(release_notes.waves())
    have = release_notes.version()
    check("the version of pyproject.toml is 0.<highest wave of ROADMAP.md>.N",
          have is not None and have.startswith("0.%d." % highest), "%s, wave %d" % (have, highest))
    text = release_notes.notes("v" + have) if have else ""
    check("the release notes of its tag are the row of that wave",
          text.startswith("Wave %d: " % highest) and release_notes.waves()[highest][1] in text,
          text[:200])
    for tag in ("v0.1.0", "v%s.1" % have, "v0.999.0"):
        try:
            release_notes.notes(tag)
            refused = False
        except ValueError:
            refused = True
        check("a tag that is not the version is refused: " + tag, refused)


def main():
    blender = os.path.abspath(blender_path())
    test_version()
    with tempfile.TemporaryDirectory() as base:
        test_here(base)
        test_find(blender)
        test_wheel(base, blender)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
