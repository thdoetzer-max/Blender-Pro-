"""Tests for wave 26, speed: the compiled helpers kept, a first picture while the agent thinks.

    python3 tests/test_perf.py /path/to/blender       # or a Python with the bpy module

Every step is `python3 client.py ...` as a process of its own, the way an agent types it, in a
session directory of its own; the warm-up is watched in the output of Blenders of its own.
"""
import contextlib
import json
import os
import re
import shlex
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import blender_path, check, finish, output, start, stop  # noqa: E402
from test_watch import Agent  # noqa: E402
import client  # noqa: E402

WARMED = re.compile(r"^AI-first: warmed up, Workbench in \d+ ms", re.M)

SETTINGS = ("s = bpy.context.scene\n"
            "result = [s.render.engine, s.render.resolution_x, s.render.resolution_y, "
            "s.render.resolution_percentage, s.render.filepath, s.eevee.taa_render_samples, "
            "bpy.app.version[0]]")


def cache_files(session):
    folder = os.path.join(session, client.KIT_CACHE)
    return sorted(name for name in os.listdir(folder) if name.endswith(".marshal")) \
        if os.path.isdir(folder) else []


def test_cache(agent, session):
    code, out, err = agent("run", "-c", "result = len([n for n in _aif if n.startswith('add')])")
    files = cache_files(session)
    version = client.kit_version()
    check("the first command keeps the compiled helpers: kit-VERSION-PYTHON.marshal",
          code == 0 and len(files) == 1 and files[0].startswith("kit-" + version + "-"),
          "{} {}".format(files, out + err))
    path = os.path.join(session, client.KIT_CACHE, files[0]) if files else ""
    # Written by Blender's own Python: the marshal format of code is that of its version.
    agent("run", "-c", "import marshal\nwith open({!r}, 'wb') as fh:\n"
          "    marshal.dump([compile('aif_from_cache = 1', '<kit.py>', 'exec')], fh)"
          .format(path))
    agent("restart")
    code, out, err = agent("run", "-c", "result = [_aif.get('aif_from_cache'), 'add' in _aif]")
    check("a Blender started later takes them from there, compiles nothing",
          out.strip() == "[1,false]", out + err)
    with open(path, "wb") as fh:
        fh.write(b"\xe3 not compiled code")
    agent("restart")
    code, out, err = agent("run", "-c", "result = 'add' in _aif")
    check("a broken file: compiled again, and kept right", out.strip() == "true" and
          os.path.getsize(path) > 100000, "{} {}".format(out + err, os.path.getsize(path)))
    folder = os.path.join(session, client.KIT_CACHE)
    for number in range(10):
        old = os.path.join(folder, "kit-old{:d}-0000.marshal".format(number))
        with open(old, "wb") as fh:
            fh.write(b"old")
        os.utime(old, (time.time() - 3600 - number, time.time() - 3600 - number))
    os.remove(path)
    agent("restart")
    agent("run", "-c", "result = 1")
    files = cache_files(session)
    check("the newest {:d} are kept, this version's among them".format(client.KIT_CACHE_KEEP),
          len(files) == client.KIT_CACHE_KEEP and os.path.basename(path) in files, str(files))
    code, out, err = agent("run", "-c", "add('cube', 'not a color', 'X')")
    check("an error in a helper still names its line of kit.py", code == 1 and
          "kit.py" in err, err)
    agent("run", "-c", "bpy.ops.wm.read_homefile(use_factory_startup=True)\nclear(2)\n"
          "add('cube', flat('Red', '#e8463a'), 'Box')\ncamera((0, -6, 2), (0, 0, 0))\n"
          "render_setup(32, 18, engine='WORKBENCH')")
    agent("render", "out/job", "--detach")
    code, out, err = agent("wait", "--timeout", "100")
    frames = sorted(os.listdir(os.path.join(agent.work, "out", "job"))) \
        if os.path.isdir(os.path.join(agent.work, "out", "job")) else []
    check("a render job loads them from there too", code == 0 and
          frames == ["0001.png", "0002.png"], "{} {}".format(frames, out + err))


QUALITY = ("s = bpy.context.scene\nr = s.render\n"
           "result = [r.resolution_x, r.resolution_y, r.resolution_percentage, "
           "s.eevee.taa_render_samples, r.use_simplify, r.simplify_subdivision_render, "
           "s.cycles.samples]")


def sizes(agent, folder):
    code, out, err = agent("run", "-c", "result = sorted(set(tuple(aif_pixels(os.path.join("
                           "{!r}, n)).shape[1::-1]) for n in os.listdir({!r}) if "
                           "n.endswith('.png')))".format(folder, folder))
    return out.strip()


def test_quality(agent):
    agent("run", "-c", "bpy.ops.wm.read_homefile(use_factory_startup=True)")
    code, out, err = agent("run", "-c", "render_setup(1366, 768, engine='CYCLES', samples=64, "
                           "quality='draft')\n" + QUALITY)
    check("render_setup quality draft: half the size, even (684x384), 8 samples, Cycles 16, "
          "subdivision 1", out.strip() == "[1368,768,50,8,true,1,16]", out + err)
    code, out, err = agent("run", "-c", "render_setup(1366, 768, engine='CYCLES', samples=64)\n"
                           + QUALITY)
    check("quality final, the default: all back", out.strip() == "[1366,768,100,64,false,6,64]",
          out + err)
    code, out, err = agent("run", "-c", "render_setup(64, 36, quality='best')")
    check("another quality: an error that names the two", code == 1 and
          'quality is "final" or "draft"' in err, err)

    agent("run", "-c", "clear(4)\nball = add('sphere', flat('Ball', '#3070d0'), 'Ball')\n"
          "key(ball, 1, location=(-1, 0, 0))\nkey(ball, 4, location=(1, 0, 0))\n"
          "camera((0, -6, 1), (0, 0, 0))\nrender_setup(96, 54, engine='WORKBENCH')")
    code, out, err = agent("render", "out/d", "--draft")
    folder = os.path.join(agent.work, "out", "d")
    check("render --draft: the frames at half the size", code == 0 and
          sizes(agent, folder) == "[[48,28]]", out + err + sizes(agent, folder))
    code, out, err = agent("run", "-c", QUALITY)
    check("the scene stays as it was", out.strip().startswith("[96,54,100,"), out + err)
    code, out, err = agent("check", "out/d")
    check("check: no wrong size, one line that they are drafts", "wrong-size" not in out and
          "W draft: frames 1-4 are drafts" in out, out + err)
    agent("render", "out/d", "--start", "1", "--end", "2")
    code, out, err = agent("check", "out/d")
    check("rendered again without --draft: those are not drafts anymore",
          "wrong-size" not in out and "W draft: frames 3-4 are drafts" in out, out + err)
    os.remove(os.path.join(folder, ".aif-render.json"))
    code, out, err = agent("check", "out/d")
    check("without the folder's record they are of the wrong size",
          "E wrong-size: frames 3-4 are 48x28" in out, out + err)
    agent("render", "out/j", "--draft", "--detach")
    agent("wait", "--timeout", "100")
    check("render --detach --draft: the jobs render drafts",
          sizes(agent, os.path.join(agent.work, "out", "j")) == "[[48,28]]",
          sizes(agent, os.path.join(agent.work, "out", "j")))

    agent("run", "-c", "render_setup(320, 180, engine='CYCLES', samples=64)")
    times = {}
    for draft in (False, True):
        began = time.monotonic()
        agent("render", "out/t{:d}".format(draft), *(["--draft"] if draft else []))
        times[draft] = time.monotonic() - began
    print("Cycles, 4 frames 320x180, 64 samples: {:.1f} s, as drafts {:.1f} s".format(
        times[False], times[True]))
    check("a draft takes less time", times[True] < times[False],
          "{:.1f} s against {:.1f} s".format(times[True], times[False]))


CHANGED_SCENE = """bpy.ops.wm.read_homefile(use_factory_startup=True)
clear(4)
ball = add('sphere', flat('Ball', '#3070d0'), 'Ball')
key(ball, 1, location=(-1, 0, 0))
key(ball, 4, location=(1, 0, 0))
box = add('cube', flat('Box', '#d04030'), 'Box', loc=(0, 2, 0))
key(box, 3, location=(0, 2, 0), interp='CONSTANT')
key(box, 4, location=(0, 2, 1), interp='CONSTANT')
camera((0, -8, 2), (0, 0, 0))
render_setup(64, 36, engine='WORKBENCH')"""


def rendered(agent, *argv):
    """(frames rendered, kept) as render --changed says them."""
    code, out, err = agent("render", "out/c", "--changed", *argv)
    found = re.match(r"(\d+) frames in out/c, (\d+) unchanged kept", out)
    return (int(found.group(1)), int(found.group(2))) if found else out + err


def test_changed(agent):
    agent("run", "-c", CHANGED_SCENE)
    first = rendered(agent)
    check("render --changed the first time: all frames", first == (4, 0), str(first))
    found = rendered(agent)
    check("again, nothing changed: none, all four kept", found == (0, 4), str(found))
    agent("run", "-c", "key(box, 4, location=(0, 2, 1.5), interp='CONSTANT')")
    found = rendered(agent)
    check("a key of the box in frame 4 moved: frame 4 only", found == (1, 3), str(found))
    os.remove(os.path.join(agent.work, "out", "c", "0002.png"))
    found = rendered(agent)
    check("a file gone: that frame", found == (1, 3), str(found))
    agent("run", "-c", "flat('Ball', '#20c040')")
    found = rendered(agent)
    check("a material changed: every frame it is in", found == (4, 0), str(found))
    agent("run", "-c", "bpy.context.scene.render.resolution_x = 80")
    found = rendered(agent)
    check("a setting of the render changed: all", found == (4, 0), str(found))
    agent("run", "-c", "post(vignette=0.5)")
    found = rendered(agent)
    check("an effect of the compositor: all", found == (4, 0), str(found))
    agent("run", "-c", "post(vignette=0.8)")
    found = rendered(agent)
    check("its strength: all again", found == (4, 0), str(found))
    found = rendered(agent, "--draft")
    check("as drafts: all, they differ from the full ones", found == (4, 0), str(found))
    agent("render", "out/c")
    found = rendered(agent)
    check("a render without --changed in between: all again", found == (4, 0), str(found))
    agent("run", "-c", "key(box, 4, location=(0, 2, 2), interp='CONSTANT')")
    code, out, err = agent("render", "out/c", "--changed", "--detach")
    agent("wait", "--timeout", "100")
    check("render --changed --detach: a job for frame 4 only",
          code == 0 and out.startswith("render-") and ": 1 frames to out/c" in out, out + err)
    code, out, err = agent("render", "out/c", "--changed", "--detach")
    check("and none when nothing changed", code == 0 and
          out.strip() == "nothing to render: the frames in out/c are there, unchanged",
          out + err)
    # Blender warns once in a process about what it is removing: a fresh one, the file opened.
    agent("save", "out/c.blend")
    agent("restart")
    code, out, err = agent("run", "-c", "bpy.ops.wm.open_mainfile(filepath='out/c.blend')\n"
                           "import warnings\nwith warnings.catch_warnings():\n"
                           "    warnings.simplefilter('error')\n"
                           "    result = len(_aif['_frame_print'](bpy.context.scene, 1))")
    check("the fingerprint uses no API that Blender is removing (Material.use_nodes in 5.x)",
          code == 0 and out.strip() == "16", out + err)


def estimate(agent, folder="out/e", *argv):
    """(seconds a frame, renders learned from) as render --estimate says them."""
    code, out, err = agent("render", folder, "--estimate", *argv)
    found = re.match(r"about ([\d.]+) (ms|s) a frame, .*? for \d+ frames(?:; learned from "
                     r"(\d+) renders? after an estimate)?$", out.strip())
    if not found:
        return out + err
    seconds = float(found.group(1)) / (1000 if found.group(2) == "ms" else 1)
    return seconds, int(found.group(3) or 0)


def test_estimate(agent, session):
    import json
    log = os.path.join(session, "renders.jsonl")
    with contextlib.suppress(OSError):
        os.remove(log)
    agent("run", "-c", "bpy.ops.wm.read_homefile(use_factory_startup=True)\nclear(4)\n"
          "add('plane', pbr('Ground', '#808080'), 'Ground', size=20)\n"
          "add('sphere', pbr('Ball', '#3070d0'), 'Ball', loc=(0, 0, 1))\n"
          "camera((0, -8, 3), (0, 0, 1))\nlight('SUN', 'Sun', 3, rot=(40, 0, 30))\n"
          "render_setup(160, 90, engine='CYCLES', samples=32)")
    first = estimate(agent)
    check("render --estimate the first time: nothing learned yet",
          isinstance(first, tuple) and first[1] == 0, str(first))
    agent("render", "out/e")
    with open(log, encoding="utf-8") as fh:
        entries = [json.loads(line) for line in fh]
    real = [entry for entry in entries if entry["kind"] == "render"][-1]
    check("a render notes its seconds a frame for this machine, by engine, size and samples",
          real["key"] == ["CYCLES", 160, 90, 32] and real["seconds"] > 0, str(entries))
    second = estimate(agent)
    print("estimate {:.3f} s a frame, learned {:.3f} s, real {:.3f} s".format(
        first[0], second[0] if isinstance(second, tuple) else -1, real["seconds"]))
    check("the next estimate has learned from it, and is nearer to the real time",
          isinstance(second, tuple) and second[1] == 1 and
          abs(second[0] - real["seconds"]) < abs(first[0] - real["seconds"]),
          "{} {} {}".format(first, second, real["seconds"]))
    agent("run", "-c", "render_setup(160, 90, engine='WORKBENCH')")
    other = estimate(agent)
    check("another engine learns on its own", isinstance(other, tuple) and other[1] == 0,
          str(other))
    with open(log, "a", encoding="utf-8") as fh:
        for number in range(250):
            fh.write(json.dumps({"kind": "render", "key": ["EEVEE", 1, 1, 1], "seconds": 1,
                                 "at": number}) + "\n")
    estimate(agent)
    with open(log, encoding="utf-8") as fh:
        count = len(fh.read().splitlines())
    check("the newest 200 are kept", count == 200, str(count))


# _warm_wanted of the server, found through the kit, with libEGL loading or not.
NO_EGL = """import ctypes, os
server = _aif['_undo'].__globals__
loads = ctypes.CDLL

def missing(name, *args, **kwargs):
    if name.startswith('libEGL'):
        raise OSError(name + ': cannot open shared object file')
    return loads(name, *args, **kwargs)

saved = os.environ.pop('BLENDER_AI_FIRST_WARM', None)
ctypes.CDLL = missing
try:
    without = [server['_egl_loadable'](), server['_warm_wanted']()]
finally:
    ctypes.CDLL = loads
    if saved is not None:
        os.environ['BLENDER_AI_FIRST_WARM'] = saved
result = without + [server['_egl_loadable']()]
"""


def test_no_egl(agent):
    import ctypes

    code, out, err = agent("run", "-c", NO_EGL)
    found = json.loads(out) if code == 0 else None
    if sys.platform.startswith("linux"):
        check("Linux without libEGL: no warm-up, its picture would end Blender in gpu.init",
              found is not None and found[:2] == [False, False], out + err)
    loads = ctypes.CDLL

    def missing(name, *args, **kwargs):
        if name.startswith("libEGL"):
            raise OSError(name)
        return loads(name, *args, **kwargs)
    ctypes.CDLL = missing
    try:
        gone = client.egl_missing()
    finally:
        ctypes.CDLL = loads
    check("start warns of it: look and renders of EEVEE and Workbench would end Blender too",
          gone == sys.platform.startswith("linux"), str(gone))


def first_look(blender, directory, warm):
    """(seconds of the first look --fast, whether it warmed up, the scene's render settings) of
    a Blender started with or without the warm-up."""
    saved = os.environ.get("BLENDER_AI_FIRST_WARM")
    os.environ["BLENDER_AI_FIRST_WARM"] = "1" if warm else "0"
    # client.Blender finds it there.
    os.environ["BLENDER_AI_FIRST_DIR"] = directory
    try:
        process, _session = start(blender, directory)
    finally:
        if saved is None:
            os.environ.pop("BLENDER_AI_FIRST_WARM")
        else:
            os.environ["BLENDER_AI_FIRST_WARM"] = saved
    try:
        end = time.monotonic() + 15
        while warm and not WARMED.search(output(process)) and time.monotonic() < end:
            time.sleep(0.1)
        connection = client.Blender(pid=process.pid)
        settings = connection.run(SETTINGS, kit=True)
        connection.close()
        began = time.monotonic()
        connection = client.Blender(pid=process.pid)
        connection.run("result = aif_look({!r}, 160, fast=True)".format(
            os.path.join(directory, "look.jpg")), kit=True)
        connection.close()
        return time.monotonic() - began, bool(WARMED.search(output(process))), settings
    finally:
        stop(process)


def test_warm(blender, base):
    for attempt in range(2):
        cold, cold_warmed, cold_settings = first_look(blender, os.path.join(base, "c%d" % attempt),
                                                      False)
        warm, warmed, settings = first_look(blender, os.path.join(base, "w%d" % attempt), True)
        if warm < cold or settings[-1] < 5:
            break
    if settings[-1] < 5:
        check("not in Blender 4.x, even with BLENDER_AI_FIRST_WARM=1: a request that comes while "
              "it renders would run Python on another thread, which 4.x may not survive",
              not warmed and not cold_warmed, "{} {}".format(warmed, cold_warmed))
    else:
        print("first look --fast: {:.0f} ms cold, {:.0f} ms after the warm-up".format(
            1000 * cold, 1000 * warm))
        check("after start, before the agent's first code: a first picture, said in its output",
              warmed and not cold_warmed, "{} {}".format(warmed, cold_warmed))
        check("the scene's engine, size, output path and samples are as they were",
              settings == cold_settings, "{} {}".format(settings, cold_settings))
        check("the first look --fast is faster then", warm < cold,
              "{:.3f} s against {:.3f} s".format(warm, cold))
    saved = os.environ.get("BLENDER_AI_FIRST_GPU")
    os.environ["BLENDER_AI_FIRST_GPU"] = "off"
    try:
        directory = os.path.join(base, "off")
        os.makedirs(directory, mode=0o700)
        os.environ["BLENDER_AI_FIRST_DIR"] = directory
        process, _session = start(blender, directory)
        time.sleep(1.5)
        text = output(process)
        stop(process)
    finally:
        if saved is None:
            os.environ.pop("BLENDER_AI_FIRST_GPU")
        else:
            os.environ["BLENDER_AI_FIRST_GPU"] = saved
    check("not in a Blender that must not draw (BLENDER_AI_FIRST_GPU=off)",
          not WARMED.search(text), text[-300:])


# Stand-ins for ssh and scp: each "host" is this machine, its temporary folders in REMOTE; the
# host "down" cannot be reached.
FAKE_SSH = r'''
import os, subprocess, sys
host, command = sys.argv[1], sys.argv[2]
if host == "down":
    sys.stderr.write("ssh: connect to host down port 22: Connection refused\n")
    sys.exit(255)
with open(os.environ["AIF_FAKE_LOG"], "a") as fh:
    fh.write(host + " " + command + "\n")
remote = dict(os.environ, TMPDIR=os.environ["AIF_FAKE_REMOTE"])
sys.exit(subprocess.run(command, shell=True, env=remote).returncode)
'''
FAKE_SCP = r'''
import glob, os, re, shutil, sys
*sources, target = [re.sub(r"^[a-z]+:", "", arg) for arg in sys.argv[1:] if arg != "-q"]
paths = [path for source in sources for path in sorted(glob.glob(source))]
if not paths:
    sys.exit("scp: " + sources[0] + ": No such file or directory")
for path in paths:
    shutil.copy(path, target)
'''
SLOW_SCENE = ("bpy.ops.wm.read_homefile(use_factory_startup=True)\nclear(100)\n"
              "add('sphere', flat('Ball', '#e8463a'), 'Ball')\ncamera((0, -6, 2), (0, 0, 0))\n"
              "render_setup(96, 54, samples=8, engine='CYCLES')")


def remote_left(remote):
    """The temporary folders still on the hosts, once they had 10 s to go."""
    end = time.monotonic() + 10
    while os.listdir(remote) and time.monotonic() < end:
        time.sleep(0.2)
    return os.listdir(remote)


def test_hosts(agent, base, blender):
    shims, remote = os.path.join(base, "shims"), os.path.join(base, "remote")
    os.makedirs(shims)
    os.makedirs(remote)
    for name, text in (("ssh.py", FAKE_SSH), ("scp.py", FAKE_SCP)):
        with open(os.path.join(shims, name), "w", encoding="utf-8") as fh:
            fh.write(text)
    log = os.path.join(shims, "log")
    agent.env.update(
        BLENDER_AI_FIRST_SSH=" ".join(shlex.quote(part) for part in (
            sys.executable, os.path.join(shims, "ssh.py"))),
        BLENDER_AI_FIRST_SCP=" ".join(shlex.quote(part) for part in (
            sys.executable, os.path.join(shims, "scp.py"))),
        BLENDER_AI_FIRST_REMOTE_BLENDER=blender, AIF_FAKE_LOG=log, AIF_FAKE_REMOTE=remote)
    agent("run", "-c", CHANGED_SCENE)
    code, out, err = agent("render", "out/h", "--detach", "alpha,beta")
    check("render --detach A,B: a job on each machine, every second frame", code == 0 and re.match(
        r"render-\d+ to render-\d+: 4 frames in 2 parts to out/h in the background on alpha, "
        r"beta; jobs, wait", out), out + err)
    code, out, err = agent("wait", "--timeout", "100")
    frames = sorted(os.listdir(os.path.join(agent.work, "out", "h")))
    check("the frames come back from there", code == 0 and [name for name in frames
          if name.endswith(".png")] == ["0001.png", "0002.png", "0003.png", "0004.png"],
          "{} {}".format(frames, out + err))
    check("jobs says where each ran", re.search(r"render-\d+ on alpha: done, 2 frames", out) and
          re.search(r"render-\d+ on beta: done, 2 frames", out), out)
    with open(log, encoding="utf-8") as fh:
        commands = fh.read()
    check("it ran Blender there, in a folder of its own", "alpha mktemp -d" in commands and
          "job.py" in commands, commands)
    check("and removed that folder", remote_left(remote) == [], str(os.listdir(remote)))
    code, out, err = agent("check", "out/h")
    check("check finds the frames whole", code == 0 and " E " not in out, out + err)
    code, out, err = agent("render", "out/h2", "--detach", "here,alpha")
    agent("wait", "--timeout", "100")
    frames = sorted(os.listdir(os.path.join(agent.work, "out", "h2")))
    check("here is this machine", code == 0 and
          "on here, alpha" in out and [name for name in frames if name.endswith(".png")] ==
          ["0001.png", "0002.png", "0003.png", "0004.png"], "{} {}".format(frames, out + err))
    code, out, err = agent("render", "out/h3", "--detach", "alpha,-oProxyCommand=x")
    check("a host that would be an option of ssh: refused", code == 2 and
          "a number, or machines as ssh names them" in err, out + err)
    code, out, err = agent("render", "out/h3", "--detach", "down")
    code, out, err = agent("wait", "--timeout", "100")
    check("a host that cannot be reached: the job failed, with what ssh said", code == 1 and
          re.search(r"render-\d+ on down: failed at 0/4: ssh on down: ssh: connect to host down "
                    r"port 22: Connection refused", out), out + err)
    agent.env["BLENDER_AI_FIRST_REMOTE_BLENDER"] = "/no/blender"
    agent("render", "out/h3", "--detach", "alpha")
    code, out, err = agent("wait", "--timeout", "100")
    check("no Blender there: failed, with what the shell there said", code == 1 and
          re.search(r"on alpha: failed at 0/4: Blender on alpha ended: .*/no/blender.*"
                    r"(not found|No such file or directory)",  # dash, bash (macOS sh)
                    out), out + err)
    agent.env["BLENDER_AI_FIRST_REMOTE_BLENDER"] = blender
    agent("run", "-c", SLOW_SCENE)
    code, out, err = agent("render", "out/h4", "--detach", "alpha")
    job = out.split(":")[0]
    end, done = time.monotonic() + 60, 0
    while time.monotonic() < end and not done:
        _code, out, _err = agent("jobs")
        found = re.search(re.escape(job) + r" on alpha: (\d+)/100", out)
        done = int(found.group(1)) if found else 0
        time.sleep(0.2)
    code, out, err = agent("jobs", "--cancel", job)
    time.sleep(1)
    _code, out, _err = agent("jobs")
    fetched = [name for name in os.listdir(os.path.join(agent.work, "out", "h4"))
               if name.endswith(".png")] if os.path.isdir(os.path.join(agent.work, "out", "h4")) \
        else []
    found = re.search(re.escape(job) + r" on alpha: cancelled at (\d+)/100", out)
    check("jobs --cancel: the job there stops, the frames done come back", done and found and
          0 < int(found.group(1)) < 100 and len(fetched) >= int(found.group(1)),
          "{} {} {}".format(done, fetched, out))
    check("and its folder there is removed", remote_left(remote) == [], str(os.listdir(remote)))
    if os.path.isdir("/proc"):
        left = []
        here = os.path.realpath(remote) + os.sep
        for pid in os.listdir("/proc"):
            with contextlib.suppress(OSError):
                with open("/proc/{:s}/cmdline".format(pid), "rb") as fh:
                    # The job of this test: it runs in a folder of REMOTE (suites run side by side).
                    if b"job.py" in fh.read() and os.path.realpath(
                            "/proc/{:s}/cwd".format(pid)).startswith(here):
                        left.append(pid)
        check("and no Blender renders on there", left == [], str(left))
    for name in ("BLENDER_AI_FIRST_SSH", "BLENDER_AI_FIRST_SCP",
                 "BLENDER_AI_FIRST_REMOTE_BLENDER"):
        agent.env.pop(name)


def main():
    blender = blender_path()
    with tempfile.TemporaryDirectory() as base:
        session = os.path.join(base, "session")
        work = os.path.join(base, "work")
        os.makedirs(session, mode=0o700)
        os.makedirs(work)
        env = dict(os.environ, BLENDER_AI_FIRST_DIR=session, BLENDER_AI_FIRST_AUTOSAVE="0")
        env.pop("BLENDER_AI_FIRST_PORT", None)
        if os.name == "nt":
            env["BLENDER_AI_FIRST_PORT"] = "0"
        agent = Agent(work, env)
        try:
            code, out, err = agent("start", "--blender", blender)
            check("start", code == 0, out + err)
            test_cache(agent, session)
            test_quality(agent)
            test_changed(agent)
            test_estimate(agent, session)
            test_no_egl(agent)
            if os.name != "nt":
                # The stand-in for ssh runs its commands in a POSIX shell.
                test_hosts(agent, base, blender)
        finally:
            agent("stop")
        warm = os.path.join(base, "warm")
        for name in ("c0", "w0", "c1", "w1"):
            os.makedirs(os.path.join(warm, name), mode=0o700)
        saved = os.environ.get("BLENDER_AI_FIRST_DIR")
        try:
            test_warm(blender, warm)
        finally:
            if saved is not None:
                os.environ["BLENDER_AI_FIRST_DIR"] = saved
    return finish()


if __name__ == "__main__":
    sys.exit(main())
