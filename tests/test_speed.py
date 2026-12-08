"""How fast a command starts. The agent starts python3 client.py for every command, and a
daemon would not change that: the answer of a running Blender takes 0.2 ms, the start of the
process the rest. So the start is kept short: client.py is a few lines (Python compiles the file
it runs on every start, but keeps an imported module compiled), what only a few commands need
is imported there, and `help` reads REFERENCE out of kit.py without parsing all of it.

    python3 tests/test_speed.py /path/to/blender       # or a Python with the bpy module
"""
import ast
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import ROOT, blender_path, check, finish, start, stop  # noqa: E402

CLIENT = os.path.join(ROOT, "client.py")
LAZY = ("ast", "subprocess", "shutil", "tempfile", "hashlib", "difflib", "textwrap", "glob")


def timed(*argv, runs=7):
    """The median milliseconds of client.py with these arguments, and the last answer."""
    times = []
    for _ in range(runs):
        began = time.perf_counter()
        done = subprocess.run([sys.executable, CLIENT] + list(argv), capture_output=True,
                              text=True, timeout=60)
        times.append(1000 * (time.perf_counter() - began))
    return sorted(times)[runs // 2], done


def test_structure():
    with open(CLIENT, encoding="utf-8") as fh:
        source = fh.read()
    code = [line for line in source.splitlines() if line.strip()]
    check("client.py is a launcher of a few lines: the code is in clientlib.py, kept compiled",
          len(source.splitlines()) <= 20 and "import clientlib" in source and
          "clientlib.main()" in source, "{:d} lines".format(len(code)))
    found = subprocess.run([sys.executable, "-c",
                            "import sys; sys.path.insert(0, {!r}); import client, clientlib; "
                            "client.ANSWER_TIMEOUT = 7; print(client is clientlib, "
                            "clientlib.ANSWER_TIMEOUT, sorted(m for m in {!r} "
                            "if m in sys.modules))".format(ROOT, LAZY)],
                           capture_output=True, text=True, timeout=60)
    check("import client gives clientlib itself: a value set as client.NAME is set there",
          found.stdout.startswith("True 7 "), found.stdout + found.stderr)
    check("what only a few commands need is not imported at the start: " + " ".join(LAZY),
          found.stdout.strip().endswith(" []"), found.stdout + found.stderr)
    sys.path.insert(0, ROOT)
    import clientlib  # noqa: E402
    began = time.perf_counter()
    quick = clientlib.reference()
    seconds = time.perf_counter() - began
    with open(os.path.join(ROOT, "kit.py"), encoding="utf-8") as fh:
        full = next(node.value.value for node in ast.parse(fh.read()).body
                    if isinstance(node, ast.Assign) and
                    getattr(node.targets[0], "id", "") == "REFERENCE")
    full = clientlib.Reference(full)
    check("help reads REFERENCE out of kit.py without parsing all of it, the same text",
          quick.text == full.text and quick.topics == full.topics and
          quick.entries == full.entries and seconds < 0.02, "{:.1f} ms".format(1000 * seconds))


def test_times():
    python = sorted(1000 * t for t in [
        (lambda b: (subprocess.run([sys.executable, "-c", "pass"]), time.perf_counter() - b)[1])(
            time.perf_counter()) for _ in range(7)])[3]
    rows = {}
    for argv in (["ping"], ["scene"], ["run", "-c", "1"], ["help"], ["recipe"]):
        ms, done = timed(*argv)
        rows[" ".join(argv)] = (round(ms), done.returncode)
    # Loose bounds: the machine may be busy. Before the change ping took 74 ms and help 161 ms
    # here, with Python itself starting in 15 ms.
    check("each command answers, in at most Python's start + 150 ms (ping took 39 ms here, "
          "help 52)", all(code == 0 and ms <= python + 150 for ms, code in rows.values()),
          "python {:.0f} ms; {}".format(python, rows))


def main():
    test_structure()
    blender = blender_path()
    with tempfile.TemporaryDirectory() as directory:
        os.chmod(directory, 0o700)
        os.environ.update(BLENDER_AI_FIRST_DIR=directory, BLENDER_AI_FIRST_PORT="0")
        process, _session = start(blender, directory)
        try:
            test_times()
        finally:
            stop(process)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
