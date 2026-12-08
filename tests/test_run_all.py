"""Checks without Blender: run_all.py writes the time of each test file to the GitHub step
summary (a Markdown table) and with --times FILE as JSON.

    python3 tests/test_run_all.py
"""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import check, finish  # noqa: E402

PASSING = '''import time
time.sleep(0.3)
print("ok    one")
print("ok    two")
print("all passed")
'''
FAILING = '''print("ok    one")
print("FAIL  two")
print("1 failed: two")
raise SystemExit(1)
'''


def short(text):
    """Detail of a check on one line: the outer run_all counts lines that start with ok/FAIL."""
    return repr(text[-800:])


def main():
    with tempfile.TemporaryDirectory() as directory:
        for name, source in (("test_fast_a.py", PASSING), ("test_mini_b.py", FAILING)):
            with open(os.path.join(directory, name), "w", encoding="utf-8") as fh:
                fh.write(source)
        summary = os.path.join(directory, "summary.md")
        with open(summary, "w", encoding="utf-8") as fh:
            fh.write("earlier step\n")
        times = os.path.join(directory, "times.json")
        # Two mini files in place of the real list, run as run_all.py runs them.
        code = ("import sys; sys.path.insert(0, {here!r}); import run_all; "
                "run_all.HERE = {dir!r}; run_all.TESTS = ['test_fast_a.py', 'test_mini_b.py']; "
                "sys.exit(run_all.main(['--times', {times!r}]))").format(
            here=HERE, dir=directory, times=times)
        env = {key: value for key, value in os.environ.items() if key != "GITHUB_ACTIONS"}
        env["GITHUB_STEP_SUMMARY"] = summary
        result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                                env=env, timeout=120)
        check("run_all with a failed mini file exits 1", result.returncode == 1,
              short(result.stdout + result.stderr))
        with open(summary, encoding="utf-8") as fh:
            text = fh.read()
        check("the step summary keeps what was there", text.startswith("earlier step\n"),
              short(text))
        lines = [line for line in text.splitlines() if line.startswith("| test_")]
        check("the summary table has both files", len(lines) == 2 and
              "test_fast_a.py" in lines[0] and "test_mini_b.py" in lines[1], short(text))
        check("slowest first, with checks and failures", lines[:1] and
              lines[0].startswith("| test_fast_a.py | 2 | 0 |") and
              lines[1].startswith("| test_mini_b.py | 1 | 1 |"), short(text))
        check("the sum is the last row", "| **sum of 2 files** | **3** | **1** |" in
              text.splitlines()[-2] if len(text.splitlines()) > 1 else False, short(text))
        try:
            with open(times, encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError) as ex:
            data = {}
            print(repr(ex))
        files = data.get("files", [])
        check("--times writes the same numbers as JSON",
              [item.get("file") for item in files] == ["test_fast_a.py", "test_mini_b.py"] and
              files[0]["checks"] == 2 and files[1]["failed"] == 1 and data.get("checks") == 3 and
              files[0]["seconds"] >= 0.3, json.dumps(data))
        result = subprocess.run([sys.executable, "-c", code.replace(
            "['--times', {!r}]".format(times), "['--times']")], capture_output=True, text=True,
            env=env, timeout=60)
        check("--times without FILE is an error, nothing runs", result.returncode == 2 and
              "--times needs a FILE" in result.stdout, short(result.stdout + result.stderr))
    finish()


if __name__ == "__main__":
    main()
