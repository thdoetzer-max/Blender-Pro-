"""Tests for what this machine can do (wave 19): doctor, Blenders found where they are
installed, a crash that ends with GPU errors.

    python3 tests/test_doctor.py /path/to/blender       # or a Python with the bpy module

Starts one headless Blender and drives it through client.py, the way an agent does. Blenders
that cannot start, have no GPU or do not answer are shell scripts that act so.
"""
import contextlib
import json
import os
import stat
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import client  # noqa: E402
from harness import blender_path, check, finish, start, stop  # noqa: E402
from test_qc import cli  # noqa: E402

GB = 1024 ** 3
INFO = dict(version="5.3.0", numbers=[5, 3], module=True, python="3.13.5", ffmpeg=True,
            oidn=True, devices=[], kit=22)
HARDWARE = dict(backend="OPENGL", renderer="NVIDIA GeForce RTX 4070", device="NVIDIA")


def facts(**changes):
    """What doctor_facts() gathers on a machine where all is well, with the changes."""
    probe = dict(code=0, tail=[], blender=dict(INFO), gpu=dict(HARDWARE))
    given = changes.pop("probe", {})
    probe = None if given is None else dict(probe, **given)
    if probe and probe["blender"]:
        probe["blender"].update(changes.pop("info", {}))
    found = dict(cores=8, memory=16 * GB, cwd="/work", disk=100 * GB, executable="/b/blender",
                 session=dict(path="/s", exists=True, mode=0o700, writable=True),
                 running=dict(blender="5.3.0", pid=42, rss_mb=300), jobs=0, probe=probe)
    found.update(changes)
    return found


def levels(found):
    """{name: (level, text)} of the lines doctor prints for these facts."""
    return {name: (level, text) for level, name, text in client.doctor_lines(found)}


def test_lines():
    lines = levels(facts())
    check("all well: a line each, all ok",
          sorted(lines) == ["blender", "cycles", "disk", "gpu", "kit", "memory", "running",
                            "session", "video"] and all(v[0] == "ok" for v in lines.values()),
          str(lines))
    check("ok blender: version, kind, Python, path, tested",
          lines["blender"][1] == "5.3.0, bpy module, Python 3.13.5, /b/blender (tested)",
          lines["blender"][1])
    check("ok running: version, pid, memory, jobs",
          lines["running"][1] == "Blender 5.3.0, pid 42, 300 MB, 0 render jobs", lines["running"][1])
    older = levels(facts(info=dict(version="4.1.1", numbers=[4, 1])))["blender"]
    newer = levels(facts(info=dict(version="5.9.0", numbers=[5, 9])))["blender"]
    between = levels(facts(info=dict(version="5.0.1", numbers=[5, 0])))["blender"]
    check("an untested Blender: W, older, newer or between, what to do",
          older[0] == "W" and "older than the tested 4.2, 4.4, 4.5, 5.2, 5.3" in older[1] and
          "Blender 4.2 or newer" in older[1] and
          newer[0] == "W" and "newer than the tested" in newer[1] and "api NAME" in newer[1] and
          between[0] == "W" and "not tested itself" in between[1],
          "{} | {} | {}".format(older, newer, between))
    video = levels(facts(info=dict(ffmpeg=False)))["video"]
    check("no FFmpeg: E video", video[0] == "E" and "no FFmpeg" in video[1], str(video))
    video = levels(facts(info=dict(sound=False)))["video"]
    check("no sound (the bpy module of 4.2): ok video, but --audio fails, what to do",
          video[0] == "ok" and "no sound" in video[1] and "ffmpeg -i FILM -i SOUND" in video[1],
          str(video))
    notes = {version: levels(facts(info=dict(version=version, numbers=numbers))).get("versions")
             for version, numbers in (("4.2.9", [4, 2]), ("4.4.3", [4, 4]), ("5.0.1", [5, 0]),
                                      ("5.3.0", [5, 3]))}
    old = notes["4.2.9"] or ("", "")
    check("Blender 4.2: W versions, what the agent's own code meets",
          old[0] == "W" and old[1].startswith("for your code in Blender 4.2.9: ") and
          all(word in old[1] for word in ("BLENDER_EEVEE_NEXT", "use_nodes", "scene.node_tree",
                                          "sequences, not strips", "Python 3.11")) and
          "numpy" not in old[1], str(old))
    check("4.4: numpy below 2, no sequences note; 5.0: Python 3.11 alone; 5.3: no line",
          "numpy below 2" in (notes["4.4.3"] or ("", ""))[1] and
          "sequences" not in notes["4.4.3"][1] and
          notes["5.0.1"] == ("W", "for your code in Blender 5.0.1: Python 3.11: no syntax of "
                                  "3.12 (type statements, the same quotes inside an f-string)") and
          notes["5.3.0"] is None, str(notes))
    kit = levels(facts(info=dict(kit_error="AttributeError: 'Scene' object has no attribute "
                                           "'compositor_effects'")))["kit"]
    check("helpers that do not load: E kit with the error",
          kit[0] == "E" and "compositor_effects" in kit[1], str(kit))
    cycles = levels(facts(info=dict(devices=["OPTIX NVIDIA GeForce RTX 4070"], oidn=False)))
    check("cycles: its GPU devices, no denoiser",
          cycles["cycles"] == ("ok", "CPU with 8 cores, no denoiser; GPU: OPTIX NVIDIA GeForce "
                                     "RTX 4070"), str(cycles["cycles"]))
    rendered = levels(facts(info=dict(devices=["OPTIX NVIDIA GeForce RTX 4070"]),
                            probe=dict(cycles_gpu=dict(kind="OPTIX NVIDIA GeForce RTX 4070",
                                                       seconds=0.41))))["cycles"]
    broken = levels(facts(info=dict(devices=["CUDA NVIDIA GeForce GTX 680"]),
                          probe=dict(cycles_gpu=dict(kind="CUDA NVIDIA GeForce GTX 680",
                                                     error="RuntimeError: CUDA error: no kernel "
                                                           "image is available"))))["cycles"]
    check("a GPU of Cycles that renders its test frame: ok, the time, device GPU",
          rendered[0] == "ok" and rendered[1].endswith('(renders, 0.41 s: render_setup(..., '
                                                       'device="GPU"))'), str(rendered))
    check("one that does not: W cycles with the error, device CPU",
          broken[0] == "W" and "no kernel image" in broken[1] and 'device="CPU"' in broken[1],
          str(broken))
    soft = levels(facts(probe=dict(gpu=dict(backend="OPENGL", renderer="llvmpipe (LLVM 20)",
                                            device="SOFTWARE"))))["gpu"]
    check("a software GPU: W, EEVEE slow, what renders faster",
          soft[0] == "W" and "llvmpipe" in soft[1] and "EEVEE is slow" in soft[1] and
          "Cycles" in soft[1], str(soft))
    crashed = levels(facts(probe=dict(gpu=None, code=-11, tail=["EGL Error (0x3001): "
                                                                "EGL_NOT_INITIALIZED"])))
    check("Blender ends while it starts a GPU context: E gpu, why, doctor --fix",
          crashed["gpu"][0] == "E" and "opening one ends Blender" in crashed["gpu"][1] and
          "code -11" in crashed["gpu"][1] and "EGL_NOT_INITIALIZED" in crashed["gpu"][1] and
          "doctor --fix" in crashed["gpu"][1] and crashed["blender"][0] == "ok",
          str(crashed["gpu"]))
    drawn = levels(facts(probe=dict(gpu=dict(backend="OPENGL", renderer="llvmpipe (LLVM 22)",
                                             device="SOFTWARE"), code=3221226505,
                                    tail=["In function: cs_variant"])))["gpu"]
    check("a GPU context that opens, but Blender ends when it draws (Mesa 26 on Windows): E gpu",
          drawn[0] == "E" and "drawing fails" in drawn[1] and "cs_variant" in drawn[1] and
          "doctor --fix has start keep it from drawing" in drawn[1] and
          "start --no-gpu" in drawn[1], str(drawn))
    kept = levels(facts(gpu_off="Blender ended with code 3221226505: cs_variant",
                        probe=dict(gpu=dict(HARDWARE), code=3221226505,
                                   tail=["In function: cs_variant"])))["gpu"]
    check("once doctor --fix remembered it: W gpu, start keeps it from drawing",
          kept[0] == "W" and "start keeps it from drawing (doctor --fix)" in kept[1], str(kept))
    failed = levels(facts(probe=dict(gpu=dict(error="SystemError: GPU context failed"))))["gpu"]
    check("a GPU context that fails: W gpu with the error, Cycles stands in by itself",
          failed[0] == "W" and "SystemError: GPU context failed" in failed[1] and
          "Cycles on the CPU renders in place of EEVEE and Workbench" in failed[1], str(failed))
    for code, tail, words in ((127, ["libGL.so.1: cannot open shared object file"],
                               "ended with code 127: libGL.so.1"),
                              (None, [], "did not answer within")):
        lines = levels(facts(probe=dict(code=code, tail=tail, blender=None, gpu=None)))
        check("a Blender that does not start: E blender, " + words,
              lines["blender"][0] == "E" and words in lines["blender"][1] and
              "gpu" not in lines and "kit" not in lines, str(lines["blender"]))
    lines = levels(facts(probe=dict(error="Permission denied")))
    check("a Blender that cannot be run: E blender",
          lines["blender"] == ("E", "/b/blender could not be started: Permission denied"),
          str(lines["blender"]))
    lines = levels(facts(probe=None, missing="No Blender on the PATH. Give its path: ...",
                         executable=None, running=None))
    check("no Blender at all: E blender, how to give one; running says start",
          lines["blender"][0] == "E" and "Give its path" in lines["blender"][1] and
          "start" in lines["running"][1], str(lines))
    session = levels(facts(session=dict(path="/s", exists=True, mode=0o755, writable=True)))
    check("a session folder others can open: W, chmod 700",
          session["session"][0] == "W" and "chmod 700 /s" in session["session"][1],
          str(session["session"]))
    session = levels(facts(session=dict(path="/s", exists=True, mode=0o700, writable=False)))
    check("a session folder that cannot be written: E, BLENDER_AI_FIRST_DIR",
          session["session"][0] == "E" and "BLENDER_AI_FIRST_DIR" in session["session"][1],
          str(session["session"]))
    small = levels(facts(disk=GB, memory=GB // 2))
    full = levels(facts(disk=GB // 10))
    check("little disk: W with what a film takes; none: E; little memory: W",
          small["disk"][0] == "W" and "a 1080p frame is about 3 MB" in small["disk"][1] and
          full["disk"][0] == "E" and small["memory"][0] == "W", "{} {} {}".format(
              small["disk"], full["disk"], small["memory"]))


def test_real():
    code, text = cli("doctor")
    lines = {line.split(":")[0]: line for line in text.strip().split("\n")
             if not line.startswith("probing ")}
    version = client.Blender().session.get("blender") or ""
    # Blender 5.0 and older: the differences of their versions for the agent's code.
    notes = ["W versions"] if version < "5.1" else []
    # A version the tests did not run on, as a daily build (nightly.yml): W, not ok.
    numbers = tuple(int(n) for n in version.split(" ")[0].split(".")[:2])
    tested = numbers in client.TESTED
    blender = "ok blender" if tested else "W blender"
    check("doctor with the running Blender: what it probes on stderr, a line each",
          "probing " in text and sorted(lines) == sorted([
              blender, "ok cycles", "ok disk", "ok kit", "ok memory", "ok running",
              "ok session", "ok video", "W gpu" if "W gpu" in lines else "ok gpu"] + notes),
          text.strip())
    code, text = cli("doctor", "--fix")
    check("doctor --fix where all is well: the same lines, nothing fixed",
          code == 0 and "fixed" not in text and "ok session" in text, text.strip())
    check("it probes the Blender that runs; a version the tests ran on, or W",
          ("(tested)" in lines.get(blender, "")) == tested and
          client.Blender().session["executable"] in lines.get(blender, ""),
          lines.get(blender, ""))
    check("no E: exit 0", code == 0, str(code))
    check("the running Blender: its pid", "pid {:d},".format(client.Blender().session["pid"])
          in lines.get("ok running", ""), lines.get("ok running", "") + version)


def fake(directory, name, body):
    """A shell script that acts as a Blender; named python-* it is run as a bpy module."""
    path = os.path.join(directory, name)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("#!/bin/sh\n" + body)
    os.chmod(path, 0o755)
    return path


def test_fake_blenders():
    if os.name == "nt":
        # The fakes are shell scripts; what doctor makes of their ends is the same there.
        print("test_fake_blenders: Windows runs no shell script as a program, not checked")
        return
    with tempfile.TemporaryDirectory() as directory:
        broken = fake(directory, "python-broken", 'echo "error while loading shared libraries: '
                      'libGL.so.1: cannot open shared object file" >&2\nexit 127\n')
        code, text = cli("doctor", "--blender", broken)
        check("a Blender that does not start: E blender with its words, exit 1",
              code == 1 and "E blender: {:s} ended with code 127: error while loading shared "
              "libraries: libGL.so.1".format(broken) in text, text.strip())
        nogpu = fake(directory, "python-nogpu", "echo 'AIF-DOCTOR {:s}'\n".format(
            json.dumps(INFO)) + 'echo "EGL Error (0x3001): EGL_NOT_INITIALIZED" >&2\n'
            "kill -SEGV $$\n")
        code, text = cli("doctor", "--blender", nogpu)
        check("a Blender that crashes on its GPU: E gpu, the rest of it is told, exit 1",
              code == 1 and "E gpu: no GPU context, opening one ends Blender (Blender ended with "
              "code -11: EGL Error (0x3001): EGL_NOT_INITIALIZED)" in text and "ok video" in text and
              "ok blender: 5.3.0" in text, text.strip())
        sessions = os.path.join(directory, "sessions")
        with changed(environ=dict(BLENDER_AI_FIRST_DIR=sessions)):
            code, text = cli("doctor", "--fix", "--blender", nogpu)
            check("doctor --fix: start keeps it from drawing from now on, W gpu, exit 0",
                  code == 0 and "W gpu: no GPU context, opening one ends Blender" in text and
                  "fixed gpu: start keeps this Blender from drawing" in text and
                  client.gpu_remembered(nogpu).startswith("Blender ended with code -11"),
                  text.strip())
            drawing = fake(directory, "python-drawing", "".join(
                "echo '{:s} {:s}'\n".format(tag, json.dumps(value)) for tag, value in (
                    ("AIF-DOCTOR", INFO), ("AIF-GPU", HARDWARE), ("AIF-DRAW", {"seconds": 0.1}))))
            os.replace(drawing, nogpu)
            code, text = cli("doctor", "--fix", "--blender", nogpu)
            check("once it draws, doctor --fix forgets it: ok gpu, the file is gone",
                  code == 0 and "ok gpu: NVIDIA" in text and "fixed gpu: it draws again" in text
                  and client.gpu_remembered(nogpu) is None and
                  not os.path.exists(os.path.join(sessions, "gpu.json")), text.strip())
        slow = fake(directory, "python-slow", "sleep 30\n")
        before = client.DOCTOR_TIMEOUT
        client.DOCTOR_TIMEOUT = 1.0
        try:
            code, text = cli("doctor", "--blender", slow)
        finally:
            client.DOCTOR_TIMEOUT = before
        check("a Blender that does not answer: E blender after the timeout",
              code == 1 and "did not answer within 1 s" in text, text.strip())


@contextlib.contextmanager
def changed(**values):
    """client's names (and os.environ with environ=) as given, for the time of the block."""
    environ = values.pop("environ", {})
    old = {name: getattr(client, name) for name in values}
    old_environ = {name: os.environ.get(name) for name in environ}
    for name, value in values.items():
        setattr(client, name, value)
    for name, value in environ.items():
        if value is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = value
    try:
        yield
    finally:
        for name, value in old.items():
            setattr(client, name, value)
        for name, value in old_environ.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


def test_fix(directory):
    """doctor --fix on made-up facts: the session folder made or closed to others."""
    path = os.path.join(directory, "fix", "sessions")
    found = facts(session=dict(path=path, exists=False), probe=None)
    done = client.doctor_fix(found)
    mode = stat.S_IMODE(os.stat(path).st_mode) if os.path.isdir(path) else None
    check("a session folder that is not there: made, yours alone, the line says ok",
          done == ["session: made {:s}, yours alone".format(path)] and
          (mode == 0o700 or os.name == "nt") and
          levels(found)["session"] == ("ok", path + ", yours alone"), str(done) + str(mode))
    if os.name == "nt":
        print("test_fix: Windows has no modes of folders, chmod not checked")
        return
    os.chmod(path, 0o755)
    found = facts(session=dict(path=path, exists=True, mode=0o755, writable=True), probe=None)
    done = client.doctor_fix(found)
    check("one that others can open: chmod 700",
          done == ["session: chmod 700 " + path] and
          stat.S_IMODE(os.stat(path).st_mode) == 0o700 and
          levels(found)["session"][0] == "ok", str(done))


def test_no_blender():
    with tempfile.TemporaryDirectory() as directory:
        empty = os.path.join(directory, "none")
        # module_python: the Python of the tests can have bpy (CI), that would be found.
        with changed(install_patterns=lambda: [], module_python=lambda: None, environ=dict(
                BLENDER_AI_FIRST_DIR=empty, PATH=directory, BLENDER_AI_FIRST_BLENDER=None)):
            code, text = cli("doctor")
        check("doctor without a Blender running or found: says so, what to do, exit 1",
              code == 1 and "ok running: no Blender: python3 client.py start" in text and
              "E blender: No Blender on the PATH" in text and
              "ok session: {:s} (made by start)".format(empty) in text, text.strip())


def test_session_mode(directory):
    if os.name == "nt":
        print("test_session_mode: Windows has no mode bits for folders, not checked")
        return
    probe = dict(code=0, tail=[], blender=dict(INFO), gpu=dict(HARDWARE))
    os.chmod(directory, 0o755)
    try:
        with changed(probe_blender=lambda executable, module: probe):
            code, text = cli("doctor")
    finally:
        os.chmod(directory, 0o700)
    check("a session folder others can open: W, how to close it, exit 0",
          code == 0 and "W session: others can open {0:s}, it holds the key of the channel: "
          "chmod 700 {0:s}".format(directory) in text, text.strip())


def test_install_places():
    with tempfile.TemporaryDirectory() as directory:
        def make(*parts, run=True):
            path = os.path.join(directory, *parts)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("#!/bin/sh\n")
            os.chmod(path, 0o755 if run else 0o644)
            return path
        make("pf", "Blender Foundation", "Blender 4.5", "blender.exe")
        newest = make("pf", "Blender Foundation", "Blender 5.3", "blender.exe")
        make("pf", "Blender Foundation", "Blender 5.2", "blender.exe")
        found = client.installed_blenders(client.install_patterns(
            "win32", {"ProgramFiles": os.path.join(directory, "pf")}, directory))
        check("Windows: under Program Files, the newest first",
              found and found[0] == newest and len(found) == 3, str(found))
        mac = make("Applications", "Blender.app", "Contents", "MacOS", "Blender")
        found = client.installed_blenders(client.install_patterns("darwin", {}, directory))
        check("macOS: Blender.app in Applications", found == [mac], str(found))
        if os.name == "nt":
            # Which of them runs is told by the mode bits, Windows has none.
            print("test_install_places: Linux paths are not checked on Windows")
            return
        make("blender-4.5.3-linux-x64", "blender")
        linux = make("blender-5.3.0-linux-x64", "blender")
        make("blender-9.9.9-linux-x64", "blender", run=False)
        found = client.installed_blenders(client.install_patterns("linux", {}, directory))
        check("Linux: unpacked in the home, the newest that runs first",
              found and found[0] == linux and len(found) == 2, str(found))
        with changed(install_patterns=lambda: [os.path.join(directory, "blender-*", "blender")],
                     environ=dict(PATH=os.path.join(directory, "nothing"),
                                  BLENDER_AI_FIRST_BLENDER=None)):
            path, hint = client.find_blender()
            given = client.find_blender(os.path.join(directory, "no-blender"))
        check("start finds a Blender not on the PATH where it is installed",
              path == linux and hint is None, "{} {}".format(path, hint))
        check("a Blender given that is not there: not one found elsewhere",
              given[0] is None and "No Blender at " in given[1], str(given))


def test_crash_hint():
    with tempfile.TemporaryDirectory() as directory:
        with changed(environ=dict(BLENDER_AI_FIRST_DIR=directory)):
            hints = []
            for last in ("EGL Error (0x3009): EGL_BAD_MATCH: Arguments are inconsistent",
                         "Error: Python: Traceback (most recent call last):"):
                gone = subprocess.Popen(["true"])
                gone.wait()
                with open(os.path.join(directory, "blender-{:d}.out".format(gone.pid)), "w",
                          encoding="utf-8") as fh:
                    fh.write("AI-first: channel on 127.0.0.1:1234\n" + last + "\n")
                hints.append(client.crash_report() or "")
        check("a crash whose output ends with GPU errors: start points to doctor",
              hints[0].startswith("The last Blender crashed.") and
              hints[0].endswith("; it ends with GPU errors: python3 client.py doctor"), hints[0])
        check("one that ends otherwise: no such hint", "doctor" not in hints[1] and
              hints[1].startswith("The last Blender crashed."), hints[1])


def test_help():
    code, text = cli("help", "doctor")
    check("help doctor: the entry", code == 0 and text.startswith("doctor [--blender PATH] [--fix]   "),
          text[:120])
    code, text = cli("help")
    check("help: doctor among the commands", " doctor" in text.split("More:")[0], text[-400:])


def main():
    blender = blender_path()
    test_lines()
    test_install_places()
    test_crash_hint()
    with tempfile.TemporaryDirectory() as directory:
        test_fix(directory)
    with tempfile.TemporaryDirectory() as directory:
        os.chmod(directory, 0o700)
        os.environ.update(BLENDER_AI_FIRST_DIR=directory, BLENDER_AI_FIRST_PORT="0")
        process, _session = start(blender, directory)
        work = os.path.join(directory, "work")
        os.makedirs(work)
        os.chdir(work)
        try:
            test_real()
            test_fake_blenders()
            test_no_blender()
            test_session_mode(directory)
            test_help()
        finally:
            os.chdir(HERE)
            stop(process)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
