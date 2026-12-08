"""Tests for Cycles on a GPU (wave 24): render_setup(..., device="GPU"), doctor's test render.

    python3 tests/test_gpu.py /path/to/blender       # or a Python with the bpy module

Starts one headless Blender and drives it through client.py, the way an agent does. Where this
Blender has a GPU for Cycles (OptiX, CUDA, HIP, Metal, oneAPI), a frame is rendered on it and
compared with the CPU's; where it has none, device="GPU" must say so in one line. The CI
runners have none (macOS: only the virtual machine's, Apple Paravirtual device, which Cycles
lists but does not finish a frame on): the GPU part runs on a machine that has one.
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import blender_path, check, finish, start, stop  # noqa: E402
from test_helpers import get, new_scene  # noqa: E402
from test_qc import cli  # noqa: E402

SCENE = '''
add("plane", pbr("Ground", "#808080"), "Ground", size=20)
add("sphere", pbr("Ball", "#3070d0"), "Ball", loc=(0, 0, 1))
camera((0, -8, 3), (0, 0, 1))
light("SUN", "Sun", 3, rot=(40, 0, 30))
'''

SAME = '''
import numpy as np
a = aif_pixels(os.path.abspath("out/cpu.png"))[:, :, :3]
b = aif_pixels(os.path.abspath("out/gpu.png"))[:, :, :3]
result = round(float(np.abs(a.mean(axis=(0, 1)) - b.mean(axis=(0, 1))).max()), 4)
'''


def test_device():
    new_scene()
    get(SCENE)
    found = get('render_setup(64, 36, engine="CYCLES", samples=16, device="cpu")\n'
                'result = bpy.context.scene.cycles.device')
    check("device CPU, in any case of letters: Cycles on the CPU", found == "CPU", str(found))
    found = get('render_setup(64, 36, engine="CYCLES", device="TPU")')
    check("another device: a ValueError that names the two",
          isinstance(found, str) and "ValueError: no device 'TPU', use CPU or GPU" in found,
          str(found))
    devices = get('result = use_gpu()\nbpy.context.scene.cycles.device = "CPU"')
    if devices == "CPU":
        found = get('render_setup(64, 36, engine="CYCLES", device="GPU")')
        check("device GPU where Cycles has none: one line that says what to do",
              isinstance(found, str) and "no GPU for Cycles in this Blender (doctor lists its "
              "devices): render_setup(..., device=\"CPU\")" in found, str(found))
        print("test_device: no GPU for Cycles here ({:s}), none rendered on".format(
            sys.platform))
        return
    names = get('result = [d.name for d in bpy.context.preferences.addons["cycles"]'
                '.preferences.devices if d.use and d.type != "CPU"]')
    if isinstance(names, list) and names and all("Paravirtual" in n for n in names):
        # The macOS runner of GitHub: Cycles lists the virtual machine's Metal device, but a
        # frame on it did not end within 400 s. Not a GPU to test Cycles on.
        check("device GPU: Cycles finds the virtual machine's Metal device",
              devices == "METAL", "{!r}: {!r}".format(devices, names))
        print("test_device: only a virtual machine's GPU ({:s}), none rendered on".format(
            ", ".join(names)))
        return
    cli("render", "out/c", "--start", "1", "--end", "1")
    os.replace("out/c/0001.png", "out/cpu.png")
    found = get('render_setup(64, 36, engine="CYCLES", samples=16, device="GPU")\n'
                'result = bpy.context.scene.cycles.device')
    code, text = cli("render", "out/g", "--start", "1", "--end", "1")
    os.replace("out/g/0001.png", "out/gpu.png")
    check("device GPU: Cycles renders on " + str(devices), found == "GPU" and code == 0, text)
    difference = get(SAME)
    check("and the frame is the CPU's, but for noise", isinstance(difference, float) and
          difference < 0.03, str(difference))
    code, text = cli("doctor")
    check("doctor: the GPU renders", code == 0 and "(renders, " in text, text)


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
            test_device()
        finally:
            os.chdir(HERE)
            stop(process)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
