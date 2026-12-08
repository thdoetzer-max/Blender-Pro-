"""Tests for wave 26, speed: the compiled helpers kept, a first picture while the agent thinks.

    python3 tests/test_perf.py /path/to/blender       # or a Python with the bpy module

Every step is `python3 client.py ...` as a process of its own, the way an agent types it, in a
session directory of its own; the warm-up is watched in the output of Blenders of its own.
"""
import os
import re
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
            "s.render.resolution_percentage, s.render.filepath, s.eevee.taa_render_samples]")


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
        if warm < cold:
            break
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
