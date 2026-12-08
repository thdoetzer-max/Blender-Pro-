# blender-ai-first

English · [Deutsch](README.md)

Blender for AI only. A headless Blender opens a command channel, an AI drives it with
`python3 client.py`. No window, no interface, no human at keyboard and mouse.

```sh
pip install bpy                       # or a Blender 5.2/5.3, see --blender
python3 client.py doctor --blender "$(which python3)"   # what works here: GPU, FFmpeg, disk space
python3 client.py start --blender "$(which python3)"
python3 client.py help                # what the AI needs to know, once per session
python3 client.py run -c "add('cube', flat('Red', '#e8463a'), 'Box')"
python3 client.py look out/look.jpg --fast
python3 client.py stop
```

With Claude Code: start `claude` in this folder. `CLAUDE.md` tells the AI how to work,
`.claude/settings.json` allows it `python3 client.py` without asking. The client needs
Python 3.8 or newer (an older one says so in one line); Blender brings its own.

As a package, with Blender as the bpy module including FFmpeg, and a working folder for the AI:

```sh
pip install "blender-ai-first[bpy] @ git+https://github.com/TheNickCoolst/blender-ai-first"
blender-ai-first init work            # client.py, CLAUDE.md, .claude/settings.json
cd work && python3 client.py start
```

Or as a container (Python 3.13, bpy, the libraries Blender needs without a display):

```sh
docker build -t blender-ai-first .
docker run --rm blender-ai-first                         # doctor
docker run --rm -it -v "$PWD/work:/work" blender-ai-first bash
```

In the container Cycles renders on the CPU; pictures, video and `.blend` files land in the
mounted folder (owned by the user root). `--build-arg BASE=...` builds on another Debian or
Ubuntu image with Python 3.13, for example one with a company's certificate.

## Speed

- `kit.py` and `qc.py` are compiled once per version and kept in `kit-cache/` in the
  session folder; Blender and render jobs load them from there.
- After the start, the channel renders a tiny picture at its first idle moment, so that the
  first `look` is fast (from Blender 5 on; `BLENDER_AI_FIRST_WARM=0` turns this off, on Windows
  it runs only with `1`).
- `render DIR --draft` renders at half size with fewer samples, `render DIR --changed` only
  the frames whose scene changed; `render --estimate` learns from earlier renders
  (`renders.jsonl` in the session folder).
- `render DIR --detach A,B` renders on other machines: scene, job and helper files go there
  by `scp`, Blender runs there by `ssh`, the frames come back; `here` is this machine. There
  it needs a POSIX shell with `mktemp` and Blender in the `PATH`, here an `ssh` that asks for
  no password (keys). Configurable with `BLENDER_AI_FIRST_SSH`, `BLENDER_AI_FIRST_SCP`
  (program with options) and `BLENDER_AI_FIRST_REMOTE_BLENDER`.

## Files

| File | Purpose |
|---|---|
| `client.py` | the AI's tool, one call is one step; only a launcher, so that Python does not compile the code again on every call |
| `clientlib.py` | the client's code |
| `server.py` | the channel inside Blender (`blender -b --python server.py` or `python3 server.py` with `bpy`) |
| `kit.py` | helper functions the client loads into Blender once |
| `qc.py` | quality check for scene, pictures and video |
| `ROADMAP.md` | what came in which wave |
| `CHANGELOG.md`, `CONTRIBUTING.md` | changes per wave; how to work on this folder |
| `pyproject.toml`, `Dockerfile` | package and container |
| `CLAUDE.md`, `.claude/settings.json` | instructions and permissions for Claude Code |
| `tests/` | all tests, headless |
| `source-build/` | optional: patch, build configuration and scripts for a self-built Blender 5.2.5 |

## Testing

```sh
python3 tests/run_all.py /path/to/blender     # or a Python with the bpy module
```

Tested with the bpy module of Blender 5.3, 5.2, 4.5, 4.4 and 4.2. `tests/test_visual.py` compares
rendered scenes with the pictures in `tests/refs` (`--update` after an intended change).
`tests/test_bench.py` has a scripted agent carry out five scene briefs and measures success,
tokens and time.

`tests/agent_bench.py` gives the same briefs to real agents (Claude Code, `claude -p`) in an
empty folder with only the shipped files, and afterwards checks by itself what they delivered
(film there, ball falls, arm moves, ...). Measured:

| Model | Briefs | done | Tokens per brief (median) | of which fresh | Total cost |
|---|---|---|---|---|---|
| Haiku | 5 × 2 | 10 of 10 | 423,000 | 19,000 | 0.09 USD |
| Sonnet | 8 × 1 | 8 of 8 | 264,000 | 15,000 | 1.00 USD |

```sh
python3 tests/agent_bench.py --model haiku --runs 2 --json out/bench.json
```

## Limits

- The channel is not a security boundary. It is a Unix socket in the session folder (only for
  the own user, on Windows `127.0.0.1`), every request needs the token from
  `~/.blender-ai-first/session-<PID>.json` (likewise readable only by that user). Whoever has
  the token runs any code as that user. `start --sandbox` bars the AI's code from programs,
  network, signals and `ctypes` (an audit hook): a latch against accidents, no boundary
  against intent.
- Long C calls (rendering, baking) cannot be interrupted by the timeout.
- The quality check finds broken pictures, not ugly ones.
- Windows and macOS run in CI (`.github/workflows/tests.yml`, GitHub Actions, bpy 5.3),
  and every night also Blender's daily builds (next version, newest stable) and Windows
  on ARM (`.github/workflows/nightly.yml`). There is no Blender for Linux on ARM. A Windows
  machine without a GPU has no OpenGL 4.3; Mesa (`opengl32.dll`, `libgallium_wgl.dll`,
  `dxil.dll` next to `python.exe` or `blender.exe`, `GALLIUM_DRIVER=d3d12`) draws there on the
  CPU. Mesa's llvmpipe (LLVM 22) makes Blender crash there in EEVEE and Workbench: `doctor`
  reports this as `E gpu`, `doctor --fix` remembers it, then Cycles renders in their place
  (as with `start --no-gpu` and any Blender without a GPU context). SIGTERM, SIGPIPE and
  folder permissions do not exist on Windows, their tests do not run there. Not tested:
  Blender 4.x as a program instead of as the bpy module. `doctor` warns about an untested
  version.
- Blender 4.2 to 4.5 crash when a second Python thread runs while operators work (loading a
  file, undo). There the channel's threads therefore sleep while a step runs, and a SIGALRM
  every 0.25 s takes over time limit, cancel and progress. Windows has no SIGALRM: there a
  step with 4.x has no time limit. The bpy module 4.4 needs `numpy<2`, the one of 4.2 has no
  sound (`video --audio` says so). Once in many runs 4.5 crashed while rendering (segfault in
  Python 3.11), not reproducible.
- Without a GPU, `engine="AUTO"` (the default) renders with Cycles; EEVEE on the CPU
  (llvmpipe) takes about 24 s per frame.

GPL-2.0-or-later.
