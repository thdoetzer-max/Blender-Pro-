# Blender, AI only

You operate a headless Blender through `python3 client.py`. There is no window and nobody
else uses it. You see the scene only through the commands below.

- Use only `python3 client.py ...` from this folder. Never the `mcp__blender__*` tools: they
  drive another Blender. No other shell command (`mkdir`, `ls`, `cat`): it may be denied, and
  you need none. The commands make the folders they write to; write `out/step.py` with your
  file tool.
- `python3 client.py help` once per session; `help TOPIC` or `help NAME` when you need more. Do
  not read the `.py` files of this folder, that only costs tokens.
- `python3 client.py ping` finds no Blender: `python3 client.py start`.

## Working

1. New scene: `run -c "bpy.ops.wm.read_homefile(use_factory_startup=True)"` as a step of its
   own, then `clear(N)` in the next step (N = number of frames). A common kind of scene
   (turntable, falling bodies, rig, product shot, title, cloth, path): `recipe` lists tested
   code to start from. A scene described in YAML or JSON: `build FILE` (`help recipes`).
2. Build in small steps. More than a few lines of code: write them to `out/step.py` and
   `run out/step.py`. A step that may fail half way: `run --atomic out/step.py` (the scene
   goes back if it fails). Before a risky series of steps: `checkpoint NAME`, back with
   `restore NAME`; one step back: `undo`.
3. Look before you render: `scene`, `inspect NAME`, `look out/look.jpg --fast` for the layout,
   `look out/look.jpg` for the real picture; then read the picture. Subject cut off or out
   of view: `frame()`. `critique` judges the composition by rules of thumb.
4. `check` before rendering. Then `render out/frames`, `video out/frames out/film.mp4`,
   `check out/frames --video out/film.mp4`. Fix every `E`, read every `W` and decide.
   The motion first, cheaply: `render out/draft --draft` (half size). After a fix:
   `render out/frames --changed` renders only the frames that changed.
5. `sheet out/frames out/sheet.jpg` and read it: the check finds broken output, not ugly
   output. Judge the motion from the sheet.
6. `save out/NAME.blend`.

## Rules

- Everything you make goes into `out/`.
- Several commands at once: `do "scene; check; look out/a.jpg --fast"` (one call, stops at
  the first that fails). Numbers before pictures: `visible`, `imgstats`, `measure`, `track`.
- `run` stops code after 100 s (`--timeout S`, 0 = no limit), before your tool gives up at
  120 s. A stopped step leaves Blender usable, the scene as far as the code got.
- A render longer than your tool waits: `render` renders the first frames and hands the rest
  to the background by itself (or `render out/frames --detach` at once); then `wait` (100 s at
  most, says how far it is) until done; `jobs` shows them. Meanwhile Blender stays free.
- A command your tool killed stops its step (a render between frames); the next command says
  `previous step stopped: ...`. Continue a render with `render DIR --missing`.
- Blender crashed: `start` names the checkpoints to `restore NAME` and its output file.
  `restart` brings a fresh one with the newest checkpoint (`auto`, kept every 10 steps that
  change the scene); `start --watch` does that by itself after a crash or a stuck step.
- `history --save out/session.py` keeps your steps that worked; `replay` runs them again.
- Blender does not start, crashes on render, or EEVEE is very slow: `python3 client.py doctor`;
  `doctor --fix` repairs what it can (a Blender that crashes when it draws renders with Cycles).
- Do not call operators that open a dialog or wait for mouse or keys. There is no window.
- An operator fails with "poll() failed, context is incorrect": run it with
  `op("mesh.bevel", ob, offset=0.1)` (selection, active object and mode set for it).
- Do not `stop` Blender unless the user asks.
- After `run` one line on stderr says what changed: `+` added, `-` removed, `~ N moved`;
  `Name.001 (copy: step ran twice?)` means you ran a step again.
- Stale variables after a long session: `reset` (keeps the helpers). `ping` shows `rss_mb`;
  growing step after step means data piles up.
- Warnings about your code come on stderr: fix them, they mean deprecated or wrong API.
- Unsure of a bpy name (5.x renamed much: Emission Color, channelbags, compositor nodes):
  `api TYPE.PROP`, `api NodeType`, `api op ID` or `api find TEXT` before you guess.

## Developing this folder (not for operating Blender)

`python3 tests/run_all.py /path/to/blender` runs every test headless; a Python with the `bpy`
module from PyPI works in place of the Blender executable.
