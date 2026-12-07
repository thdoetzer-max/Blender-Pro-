"""Runs every test that works without a person, one after the other, and sums them up.

    python3 tests/run_all.py [BLENDER]      # BLENDER as for the single tests, or $AIF_BLENDER

A test file is one line in the summary: its checks, how many failed, how long it took.
The exit code is 1 when anything failed. In GitHub Actions a failed file is an annotation of the
run too, with its failed checks or the end of its output: readable without the log.
"""
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TESTS = ["test_static.py", "test_channel.py", "test_server.py", "test_session.py",
         "test_recovery.py", "test_agent_bench.py", "test_animation.py", "test_api.py",
         "test_assets.py", "test_bench.py", "test_build.py", "test_commands.py",
         "test_compositing.py", "test_critique.py", "test_doctor.py", "test_gpu.py",
         "test_headless.py", "test_help.py", "test_helpers.py", "test_hints.py", "test_jobs.py",
         "test_kit.py", "test_kit_fixes.py", "test_light_camera.py", "test_modelling.py",
         "test_nogpu.py", "test_output.py", "test_package.py", "test_parallel.py",
         "test_physics.py", "test_qc.py", "test_qc_fixes.py", "test_qc_more.py",
         "test_recipes.py", "test_rigging.py", "test_roadmap.py", "test_shapes.py",
         "test_speed.py", "test_textures.py", "test_tokens.py", "test_undo.py", "test_verify.py",
         "test_visual.py", "test_watch.py", "test_history.py",
         "test_sandbox.py", "test_e2e.py"]


def annotate(name, lines):
    """A GitHub Actions error annotation: one per file, its lines as the message."""
    text = "\n".join(line[:300] for line in lines[:15])[:3000]
    for plain, escaped in (("%", "%25"), ("\r", "%0D"), ("\n", "%0A")):
        text = text.replace(plain, escaped)
    print("::error title={:s}::{:s}".format(name, text), flush=True)


def main():
    args = sys.argv[1:]
    rows = []
    failed = False
    for name in TESTS:
        path = os.path.join(HERE, name)
        if not os.path.exists(path):
            continue
        start = time.monotonic()
        # UTF-8 both ways, also where the locale is another (Windows: cp1252).
        process = subprocess.run([sys.executable, path, *args], capture_output=True,
                                 encoding="utf-8", errors="replace",
                                 env=dict(os.environ, PYTHONIOENCODING="utf-8"))
        seconds = time.monotonic() - start
        out = process.stdout + process.stderr
        passed = len(re.findall(r"^ok    ", out, re.M))
        fails = re.findall(r"^FAIL  (.*)$", out, re.M)
        skipped = re.search(r"^skipped: (.*)$", out, re.M)
        if skipped:
            status = "skipped (" + skipped.group(1) + ")"
        elif process.returncode == 0 and not fails and "all passed" in out:
            status = "all passed"
        else:
            failed = True
            status = "FAILED, exit {:d}".format(process.returncode)
            print(out[-3000:])
            if os.environ.get("GITHUB_ACTIONS") == "true":
                annotate(name, fails or out.strip().splitlines()[-12:])
        rows.append((name, passed, len(fails), seconds, status))
        print("{:<18s} {:3d} ok {:2d} failed {:6.1f} s  {:s}".format(
            name, passed, len(fails), seconds, status), flush=True)
    total = sum(row[1] for row in rows)
    print("{:d} checks passed in {:d} files, {:s}".format(
        total, len(rows), "something FAILED" if failed else "nothing failed"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
