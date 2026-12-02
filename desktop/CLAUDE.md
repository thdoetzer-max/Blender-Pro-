# AI-first Blender

A Blender runs next to this session. People cannot type into it, they watch what you do in it.
You are its only operator.

- Use only `python3 client.py ...` from this folder. Never use the `mcp__blender__*` tools:
  they drive another Blender, the user's own.
- `python3 client.py help` once per session lists the helpers. Do not read `kit.py`, `qc.py` or
  `client.py`, that only costs tokens.
- If `python3 client.py ping` finds no Blender: `./blender.sh`.

## Working

1. New scene: `python3 client.py run -l "..." -c "bpy.ops.wm.read_homefile(use_factory_startup=True)"`
   as a step of its own, then `clear(N)` in the next step (N = number of frames).
2. Build in small steps. The label (`-l`) is shown on screen to the people watching: say what
   the step does, in the user's language. Code of more than a few lines: write it to a file in
   `out/` and run `python3 client.py run -l "..." out/step.py`.
3. `python3 client.py scene` shows the state. To see a frame: `python3 client.py look out/look.jpg`,
   then read that picture. Look before you render.
4. `python3 client.py check` before rendering. Then `render out/frames`,
   `video out/frames out/film.mp4`, `check out/frames --video out/film.mp4`. Fix every `E`.
   Read every `W` and decide.
5. `python3 client.py sheet out/frames out/sheet.jpg` and tell the user where it is. The check
   finds broken output, not ugly output. Whether it looks good is for the user to judge.
6. `python3 client.py save out/NAME.blend`.

## Rules

- Everything you make goes into `out/`.
- Never unlock the input. Do not quit Blender unless the user asks.
- Do not call operators that open a dialog or wait for mouse or keys. Nobody can answer them.
