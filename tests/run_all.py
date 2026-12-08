"""Runs every test that works without a person, one after the other, and sums them up.

    python3 tests/run_all.py [BLENDER] [--times FILE]   # BLENDER: as for the single tests

BLENDER may also come from $AIF_BLENDER.

A test file is one line in the summary: its checks, how many failed, how long it took.
With $GITHUB_STEP_SUMMARY set (GitHub Actions) the same numbers go there as a table, slowest
file first, the sum below: which file eats the minutes. `--times FILE` writes them as JSON.
The exit code is 1 when anything failed. In GitHub Actions a failed file is an annotation of the
run too, with its failed checks or the end of its output: readable without the log.

A test file that runs longer than $AIF_TEST_TIMEOUT seconds (20 minutes) is interrupted, as by
Ctrl-C, so that it ends its Blenders, and fails with what it printed so far: the last check
before the one that hung. Without that a hang ended the CI job with no word of where.
"""
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TEST_TIMEOUT = 1200.0
TESTS = ["test_static.py", "test_channel.py", "test_server.py", "test_fuzz.py", "test_session.py",
         "test_recovery.py", "test_agent_bench.py", "test_animation.py", "test_api.py",
         "test_assets.py", "test_bench.py", "test_build.py", "test_commands.py",
         "test_compositing.py", "test_critique.py", "test_doctor.py", "test_gpu.py",
         "test_headless.py", "test_help.py", "test_helpers.py", "test_hints.py", "test_jobs.py",
         "test_kit.py", "test_kit_fixes.py", "test_light_camera.py", "test_modelling.py",
         "test_nogpu.py", "test_output.py", "test_package.py", "test_parallel.py", "test_parts.py", "test_arrange.py", "test_surfaces.py", "test_lookdev.py", "test_shots.py", "test_motion.py", "test_animate.py", "test_characters.py", "test_script.py", "test_sims.py",
         "test_physics.py", "test_qc.py", "test_qc_fixes.py", "test_qc_more.py",
         "test_recipes.py", "test_rigging.py", "test_roadmap.py", "test_shapes.py",
         "test_speed.py", "test_textures.py", "test_tokens.py", "test_undo.py", "test_verify.py",
         "test_visual.py", "test_watch.py", "test_history.py",
         "test_sandbox.py", "test_sandbox_escape.py", "test_perf.py", "test_e2e.py",
         "test_unused.py", "test_longrun.py",
         "test_run_all.py",
         "test_source_build_parity.py"]


def annotate(name, lines):
    """A GitHub Actions error annotation: one per file, its lines as the message."""
    text = "\n".join(line[:300] for line in lines[:15])[:3000]
    for plain, escaped in (("%", "%25"), ("\r", "%0D"), ("\n", "%0A")):
        text = text.replace(plain, escaped)
    print("::error title={:s}::{:s}".format(name, text), flush=True)


def interrupt(process):
    """Ctrl-C to the test and what it started, its finally blocks end its Blenders; killed when
    that takes longer than 30 s."""
    try:
        if os.name == "nt":
            process.send_signal(signal.CTRL_BREAK_EVENT)
        else:
            os.killpg(process.pid, signal.SIGINT)
        process.wait(30)
    except (OSError, subprocess.TimeoutExpired):
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)],
                           capture_output=True)
        else:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except OSError:
                pass
        process.wait()


def run_test(path, args, timeout):
    """(exit code, output, whether it ran out of time) of one test file. The output goes to a
    file: a pipe would wait for the Blenders the test left, which hold it open."""
    group = dict(creationflags=subprocess.CREATE_NEW_PROCESS_GROUP) if os.name == "nt" else \
        dict(start_new_session=True)
    with tempfile.TemporaryFile() as log:
        # UTF-8 both ways, also where the locale is another (Windows: cp1252).
        process = subprocess.Popen([sys.executable, path, *args], stdout=log,
                                   stderr=subprocess.STDOUT,
                                   env=dict(os.environ, PYTHONIOENCODING="utf-8",
                                            PYTHONUNBUFFERED="1"), **group)
        late = False
        try:
            process.wait(timeout)
        except subprocess.TimeoutExpired:
            late = True
            interrupt(process)
        except KeyboardInterrupt:
            interrupt(process)
            raise
        log.seek(0)
        return process.returncode, log.read().decode("utf-8", "replace"), late


def failure_text(out):
    """What to show of a test that failed: its first failed checks, the end of the output of a
    Blender that ended during it (a crash: where, by the faulthandler), then the end of all."""
    parts = [line[:600] for line in re.findall(r"^FAIL  .*$", out, re.M)[:3]]
    crash = out.find("Blender ended with code")
    if crash >= 0:
        parts.append(out[crash:crash + 4000])
    parts.append(out[-1500:] if parts else out[-3000:])
    return "\n".join(parts)


def times_table(rows):
    """Markdown table of the files, slowest first, the sum in the last line."""
    lines = ["| File | Checks | Failed | Seconds |", "|---|---:|---:|---:|"]
    for name, passed, fails, seconds, _status in sorted(rows, key=lambda row: -row[3]):
        lines.append("| {:s} | {:d} | {:d} | {:.1f} |".format(name, passed, fails, seconds))
    lines.append("| **sum of {:d} files** | **{:d}** | **{:d}** | **{:.1f}** |".format(
        len(rows), sum(row[1] for row in rows), sum(row[2] for row in rows),
        sum(row[3] for row in rows)))
    return "\n".join(lines) + "\n"


def write_times(rows, times_file):
    """The table to $GITHUB_STEP_SUMMARY (added to what is there), the JSON to times_file. A file
    that cannot be written is a line of output, not a failed run."""
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    targets = []
    if summary:
        targets.append((summary, "a", "### Time per test file\n\n" + times_table(rows) + "\n"))
    if times_file:
        files = [dict(file=name, checks=passed, failed=fails, seconds=round(seconds, 2),
                      status=status) for name, passed, fails, seconds, status in rows]
        targets.append((times_file, "w", json.dumps(dict(
            files=sorted(files, key=lambda item: -item["seconds"]),
            checks=sum(row[1] for row in rows), failed=sum(row[2] for row in rows),
            seconds=round(sum(row[3] for row in rows), 2)), indent=1) + "\n"))
    for path, mode, text in targets:
        try:
            with open(path, mode, encoding="utf-8") as fh:
                fh.write(text)
        except OSError as ex:
            print("could not write the times to {:s}: {:s}".format(path, str(ex)))


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    times_file = None
    if "--times" in args:
        at = args.index("--times")
        if at + 1 >= len(args):
            print("--times needs a FILE")
            return 2
        times_file = args[at + 1]
        del args[at:at + 2]
    try:
        timeout = float(os.environ.get("AIF_TEST_TIMEOUT", TEST_TIMEOUT))
    except ValueError:
        timeout = TEST_TIMEOUT
    rows = []
    failed = False
    for name in TESTS:
        path = os.path.join(HERE, name)
        if not os.path.exists(path):
            continue
        start = time.monotonic()
        code, out, late = run_test(path, args, timeout)
        # Blender 4.x crashes now and then inside its own code (a signal: code -11): a file that
        # failed with such a crash runs once more, the crash shown. A crash in every run still
        # fails; a test that crashes Blender on purpose and passes runs once.
        crashed = re.search(r"Blender ended with code (-\d+)", out)
        passed_first = code == 0 and "all passed" in out and not re.search(r"^FAIL  ", out, re.M)
        if crashed and not late and not passed_first and \
                os.environ.get("AIF_TEST_RETRY", "1") != "0":
            print(failure_text(out))
            print("{:s}: Blender crashed (code {:s}), the file runs once more".format(
                name, crashed.group(1)), flush=True)
            code, out, late = run_test(path, args, timeout)
        else:
            crashed = None
        seconds = time.monotonic() - start
        passed = len(re.findall(r"^ok    ", out, re.M))
        fails = re.findall(r"^FAIL  (.*)$", out, re.M)
        skipped = re.search(r"^skipped: (.*)$", out, re.M)
        if late:
            failed = True
            status = "FAILED, stopped after {:.0f} s: it hung after the last check above".format(
                timeout)
            fails.append("hung after: " + (re.findall(r"^ok    (.*)$", out, re.M) or
                                           ["its start"])[-1][:200])
            print(failure_text(out))
            if os.environ.get("GITHUB_ACTIONS") == "true":
                annotate(name, fails)
        elif skipped:
            status = "skipped (" + skipped.group(1) + ")"
        elif code == 0 and not fails and "all passed" in out:
            status = "all passed" + (" on a second run, the first crashed (code {:s})".format(
                crashed.group(1)) if crashed else "")
        else:
            failed = True
            status = "FAILED, exit {:d}".format(code)
            print(failure_text(out))
            if os.environ.get("GITHUB_ACTIONS") == "true":
                annotate(name, fails or out.strip().splitlines()[-12:])
        rows.append((name, passed, len(fails), seconds, status))
        print("{:<18s} {:3d} ok {:2d} failed {:6.1f} s  {:s}".format(
            name, passed, len(fails), seconds, status), flush=True)
    total = sum(row[1] for row in rows)
    write_times(rows, times_file)
    print("{:d} checks passed in {:d} files, {:s}".format(
        total, len(rows), "something FAILED" if failed else "nothing failed"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
