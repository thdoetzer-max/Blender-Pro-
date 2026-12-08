"""Tests for output (wave 12): still, render --estimate, video --fps --quality --audio, film(),
use_gpu() and the quality checks slow-render and transparent.

    python3 tests/test_output.py /path/to/blender       # or a Python with the bpy module

Starts one headless Blender and drives it through client.py, the way an agent does. Files are
checked by their first bytes, sizes and, for videos, by ffprobe when the machine has it.
"""
import json
import math
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import blender_path, check, finish, start, stop  # noqa: E402
from test_helpers import get, new_scene  # noqa: E402
from test_qc import cli  # noqa: E402

SCENE = '''
add("plane", pbr("Ground", "#808080"), "Ground", size=20)
ball = add("sphere", pbr("Ball", "#d03030"), "Ball", loc=(0, 0, 1))
key(ball, 1, location=(-2, 0, 1))
key(ball, 8, location=(2, 0, 1))
camera((0, -9, 3), (0, 0, 1))
light("SUN", "Sun", 3, rot=(40, 0, 30))
render_setup(160, 90, samples=4, engine="CYCLES")
'''
MAGIC = {"png": b"\x89PNG", "jpg": b"\xff\xd8\xff", "exr": b"\x76\x2f\x31\x01",
         "webp": b"RIFF", "tif": (b"II*\x00", b"MM\x00*")}


def gate():
    code, text = cli("check")
    return code, sorted(line.split(":")[0] for line in text.splitlines() if line.strip())


def probe(path):
    """(frames per second, has audio) of a video, by ffprobe; None without it."""
    if not shutil.which("ffprobe"):
        return None
    out = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", path],
                         capture_output=True, text=True).stdout
    streams = json.loads(out or "{}").get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), {})
    num, _slash, den = video.get("r_frame_rate", "0/1").partition("/")
    return float(num) / float(den or 1), any(s.get("codec_type") == "audio" for s in streams)


def test_still():
    new_scene(8)
    get(SCENE)
    for ending, magic in MAGIC.items():
        code, text = cli("still", "out/still." + ending)
        path = os.path.join("out", "still." + ending)
        head = open(path, "rb").read(4) if os.path.isfile(path) else b""
        check("still out/still.{:s}: the full size, a real {:s} file".format(ending, ending),
              code == 0 and text.strip() == "out/still.{:s} 160x90".format(ending) and
              head.startswith(magic if isinstance(magic, bytes) else tuple(magic)),
              "{} {!r} {!r}".format(code, text.strip(), head))
    found = get('image = bpy.data.images.load(os.path.abspath("out/still.png"))\n'
                'result = [image.size[0], image.size[1], image.channels]\n'
                'bpy.data.images.remove(image)')
    code, text = cli("still", "out/alpha.png", "--transparent")
    alpha = get('import numpy as np\npx = aif_pixels(os.path.abspath("out/alpha.png"))\n'
                'result = [round(float(px[0, 0, 3]), 2), round(float(px[45, 80, 3]), 2)]')
    check("--transparent: no background, the ball stays",
          code == 0 and alpha == [0.0, 1.0], str(alpha))
    found = get('scene = bpy.context.scene\nresult = [scene.render.film_transparent, '
                'scene.render.image_settings.file_format, scene.frame_current]')
    check("still puts the film, the file format and the frame back",
          found == [False, "PNG", 1], str(found))
    code, text = cli("stats")
    check("a still is to deliver: not counted as a picture the agent reads",
          code == 0 and " 0 pictures" in text, text.strip())
    code, text = cli("still", "out/still.gif")
    check("a format there is none of: one line with those there are",
          code == 1 and "a still is .exr .jpeg .jpg .png .tif .tiff .webp" in text, text.strip()[-90:])


def test_estimate():
    code, text = cli("render", "out/frames", "--estimate")
    check("render --estimate: how long a frame and all would take, in one line",
          code == 0 and text.startswith("about ") and " a frame, " in text and
          text.strip().endswith("for 8 frames"), text.strip())
    check("and it renders nothing", not os.path.isdir("out/frames") or not os.listdir("out/frames"),
          str(os.listdir("out/frames") if os.path.isdir("out/frames") else []))
    found = get('scene = bpy.context.scene\nresult = [scene.render.resolution_percentage, '
                'scene.frame_current]')
    check("render --estimate puts the size and the frame back", found == [100, 1], str(found))


def test_video():
    cli("render", "out/frames")
    rate = 44100
    with wave.open("tone.wav", "wb") as sound:
        sound.setnchannels(1)
        sound.setsampwidth(2)
        sound.setframerate(rate)
        sound.writeframes(b"".join(struct.pack("<h", int(8000 * math.sin(2 * math.pi * 440 * i / rate)))
                                   for i in range(rate)))
    code, text = cli("video", "out/frames", "out/slow.mp4", "--fps", "12")
    info = probe("out/slow.mp4")
    check("video --fps 12: the video runs at 12 frames a second",
          code == 0 and (info is None or abs(info[0] - 12) < 0.01), "{} {}".format(text.strip(), info))
    cli("video", "out/frames", "out/low.mp4", "--quality", "low")
    cli("video", "out/frames", "out/best.mp4", "--quality", "lossless")
    sizes = [os.path.getsize(p) if os.path.isfile(p) else 0 for p in ("out/low.mp4", "out/best.mp4")]
    check("--quality lossless makes a bigger file than low", 0 < sizes[0] < sizes[1], str(sizes))
    code, text = cli("video", "out/frames", "out/sound.mp4", "--audio", "tone.wav")
    info = probe("out/sound.mp4")
    if get("result = bpy.app.build_options.audaspace"):
        check("--audio FILE: the video has a sound track",
              code == 0 and (info is None or info[1]), "{} {}".format(text.strip(), info))
    else:
        check("--audio in a Blender without sound (bpy 4.2): one line with the way out",
              code == 1 and "this Blender has no sound" in text and "ffmpeg" in text,
              text.strip()[-200:])
    code, text = cli("video", "out/frames", "out/none.mp4", "--audio", "nothing.wav")
    check("a sound file that is not there: one line", code == 1 and "no sound file" in text,
          text.strip()[-80:])


def test_film_and_gpu():
    found = get('result = film(transparent=True, motion_blur=True, time_limit=5, denoise=False)')
    check("film(): transparent, motion blur, a time limit and denoising in one call",
          found == {"transparent": True, "motion_blur": True, "time_limit": 5.0, "denoise": False},
          str(found))
    found = get('result = film()')
    check("film() with nothing given changes nothing", found.get("motion_blur") is True if
          isinstance(found, dict) else False, str(found))
    check("a transparent film: W transparent (the video would be black behind)",
          "W transparent" in gate()[1], str(gate()))
    get("film(transparent=False, motion_blur=False, time_limit=0)")
    found = get('result = [use_gpu(), bpy.context.scene.cycles.device]')
    check("use_gpu(): the GPU when there is one, here the CPU, said so",
          isinstance(found, list) and found[1] in ("CPU", "GPU") and
          (found[0] == "CPU") == (found[1] == "CPU"), str(found))


def test_slow():
    get('bpy.context.scene.cycles.samples = 4096')
    check("Cycles at 4096 samples without a time limit: W slow-render",
          "W slow-render" in gate()[1], str(gate()))
    get('film(time_limit=10)')
    check("with a time limit: nothing", "W slow-render" not in gate()[1], str(gate()))


def test_help():
    code, text = cli("help", "render")
    check("help render: still, film, gpu, and the new options of render and video",
          code == 0 and all(word in text for word in (
              "\n  still FILE", "\n  film(", "\n  use_gpu(", "--estimate", "--fps N", "--audio FILE")),
          text[:200])


def main():
    blender = blender_path()
    with tempfile.TemporaryDirectory() as directory:
        os.chmod(directory, 0o700)
        os.environ.update(BLENDER_AI_FIRST_DIR=directory, BLENDER_AI_FIRST_PORT="0")
        process, _session = start(blender, directory)
        work = os.path.join(directory, "work")
        os.makedirs(work)
        os.chdir(work)
        try:
            for test in (test_still, test_estimate, test_video, test_film_and_gpu, test_slow,
                         test_help):
                test()
        finally:
            os.chdir(HERE)
            stop(process)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
