# Roadmap (for agents that develop this folder)

Waves run one after another, in the order of the table: a wave starts only when the one
before is merged, pushed and `tests/run_all.py` is green. Inside a wave several agents may work
at once, each on files no other agent of the wave touches. Each improvement has a check in
`tests/` that fails without it; the lead merges, reviews and pushes. Nothing for people at a screen: only what
an agent needs to do Blender work alone, with few tokens.

Done: all waves, 1 to 25. 1 AI only (patch, window, overlay, labels, demo gone) · 2 headless
server, start/stop, sessions, checkpoints, timeout, frame, inspect, look --fast,
server/client/kit/qc rounds · 4 Blender's own GUI layer stripped at startup (removed again in
24: measured, it gave nothing) · 3 and 5 to 20 as in the table. Tested with the bpy module of Blender 5.3, 5.2, 4.5, 4.4 and 4.2: `tests/run_all.py`
green on each (`doctor` warns for a version the tests did not run on). Windows and macOS run in
CI (`.github/workflows/tests.yml`, GitHub Actions, bpy 5.3; Windows with Mesa's Direct3D 12
driver on WARP for OpenGL); every night the Blender program of the daily builds (next version
and newest stable) and Windows on ARM run them too (`.github/workflows/nightly.yml`). Wave 20 measured: five scene
briefs (`tests/test_bench.py`) done by a scripted agent at 500 to 1100 tokens and 1 to 20 s each.
Wave 22 measured with real agents (`tests/agent_bench.py`, Claude Code `claude -p`, proofs on
what they delivered): Haiku 10 of 10 runs of five briefs (median 19k fresh tokens, 0.09 USD
all), Sonnet 8 of 8 briefs, three of them without a recipe (median 15k fresh, 1.00 USD all).
Still open: items 29 to 200 of the list of ideas (11 to 18 are wave 24, 19 to 28 wave 25).

| Wave | Area | Items (each with a failing-without check) | Files |
|---|---|---|---|
| 3 | Bugs | output format forced to PNG for look/render; video size from the frames; even sizes; only frames of the range in video/sheet, qc `extra-frames`; a killed client cancels its step, `run` default timeout under the agent's 120 s; restore finds checkpoints of a crashed Blender; `world()`/`frame()` edge cases; engine list not from the dynamic enum; `key()` nested paths and one index; linked images; no upsampling in look; world positions in scene/inspect; harness reads Blender's output; end-to-end scene only through `client.py` | all |
| 5 | Discovery | `api` (properties, defaults, enums, node sockets, operator parameters, find, deprecated), rename hints and did-you-mean for keys, `help TOPIC` with a core-only reference, `undo [N]`, `run --atomic`, scene diff after `run` | client, kit, server |
| 6 | Modelling | `op()`/`ctx()` context-safe operators, `apply()`, `uv()`, `edit(ob)` bmesh, `mesh(verts, faces)`, `boolean()`, `lathe`/`extrude`/`tube`, bundled node-group assets, linked `dup()`, `place_on()` | kit |
| 7 | Materials | `nodes NAME` as text, `link("A.out -> B.in")`, image textures, `hdri(name)` from Blender's own studio lights, `sky()`; qc `no-uv` | kit, qc |
| 8 | Light and camera | `lights(style, target)` sized to the subject, `aim()`, `focus()`, `turntable()`, `follow()`, `frame(frames='all')`, `exposure()` | kit |
| 9 | Animation | `fcurves()`/`loop()`/`shake()` on 5.x channelbags, `track NAME` numbers per frame; qc `motion-ends`, `keys-outside` | kit, qc, client |
| 10 | Rigging | `rig(ob, bones)` with automatic weights, `pose()`; qc `unweighted` | kit, qc |
| 11 | Physics | `rigid()`, `cloth()`, `collider()`, `bake()`; frame jumps show baked state; qc `sim-unbaked`, `sim-range` | kit, qc |
| 12 | Output | `still FILE`, transparent/motion blur/denoise/time limit, `video --fps --crf --audio`, `render --estimate`, engine benchmark and `engine='auto'`, `gpu()`; qc `slow-render`, `transparent-video` | client, kit, qc |
| 13 | Compositing | `post(bloom, vignette, grain, contrast)` with the 5.x compositor | kit |
| 14 | Assets | `import FILE --size --ground`, `export FILE` with a round trip, `append`, `deliver` (pack, relative paths, manifest); qc `external-file` | client, kit, qc |
| 15 | Verification | `visible` (coverage and occlusion per object), `imgstats`, `diff A B`, `pick X Y`, `measure A B`, `look --views`; qc `duplicate`, `floating`, `sunk`, `intersect`, `z-fight`, `mesh-health`, `light-inside`, `size-outlier`, `clip`, `cut-off`, `leaves-view`, `tiny-subject` | qc, kit, client |
| 16 | Tokens | `do "cmd; cmd"` batch, every command's output measured and cut, `look --crop`, `look --shading` | client, kit |
| 17 | Recovery | crash recovery at `start`, detached renders with `jobs`/`wait`, live progress of long steps | client, server |
| 18 | Parallel | frames split across several headless Blenders, merged in order | client |
| 19 | Compatibility | missing GPU context reported, Blender 5.2 and 5.3 (undo history mirrored, compositor node group, Glare bloom), Windows/macOS install paths, `doctor`, crash hint on GPU errors | all |
| 20 | Evaluation | scene briefs as benchmark, scripted agent runs (success, tokens, time), a call to a helper taken by a variable gets a hint, independent final verification | tests, server, kit |
| 21 | Roadmap gaps | `pick X Y`, `look --views`, `look --shading`, qc `z-fight`, `intersect` (moving only), `mesh-health`, `tiny-subject`, `engine='auto'`, `append()`, `progress()` of long steps | kit, qc, client, server |
| 22 | First ten of the 200 | real-agent benchmark `tests/agent_bench.py` (`claude -p`); `recipe NAME`; `critique`; `build scene.yaml`; visual regression `tests/test_visual.py` with `tests/refs`; client start halved (`clientlib.py`); pip package and Dockerfile, `init`; found by them: `mat` as a name or color, ink outlines in Cycles, `engine="AUTO"` as the default, qc `toon-cycles` | all |
| 23 | Blender 4.2 to 4.5, Windows, macOS | 4.x crashes when a second Python thread runs while operators work and hangs at exit with Python handlers: there the channel's threads sleep while a step runs, SIGALRM every 0.25 s keeps time limit, stop and progress; `$PWD` follows the working directory; `post()` with scene compositor nodes; strips/sequences, F-curves without slots, the brushes' Dots Stroke, EEVEE_NEXT, no `media_type`, essentials without `recursive`; close names and operator keywords under Python 3.11; CI on Linux, Windows and macOS (bpy 5.3) and Linux with 4.5 and 4.2, Mesa llvmpipe on Windows; found by it: ps of MSYS on Windows, memory of `ping` and `doctor` on Windows and macOS, export paths from the drive's root | server, kit, qc, client, tests, CI |
| 24 | Compatibility and platform (ideas 11 to 18) | nightly CI against the daily builds (5.4 alpha, newest stable) as the Blender program (`tests/daily_build.py`), and on ARM: Windows on ARM with bpy (macOS on ARM runs with every push); Linux on ARM has no Blender build (the daily listing: darwin, linux x86_64, windows amd64 and arm64), there only the tests that need none run; `doctor` names what the agent's code meets in older versions (EEVEE_NEXT, use_nodes, scene.node_tree, sequences, Python 3.11, numpy<2) and a missing sound; `doctor --fix` makes or closes the session folder and keeps a Blender whose drawing crashes from drawing; Cycles stands in for EEVEE and Workbench where Blender cannot draw (no GPU context, `start --no-gpu`, `BLENDER_AI_FIRST_GPU=off`): `look`, `visible`, `render`, `render --detach` work, `visible` gives the same shares; `render_setup(device="GPU")` and `doctor` test-renders on each Cycles GPU (the CI has none); client.py needs Python 3.8 and says so on an older one; `noui.py` measured (bpy.types 4113 to 2074 names, the same memory, +12 ms, not one line less in what `api` shows) and removed | kit, client, server, tests, CI |
| 25 | Channel, security, robustness (ideas 19 to 28) | the channel is a Unix socket in the session folder (mode 600) where there are such, else 127.0.0.1; requests over 16 MB, more than 32 connections and wrong tokens (0.25 s each, said once a minute) are refused; `start --watch`: a watchdog restarts a Blender that crashed or is stuck in a step, with its newest checkpoint, commands wait meanwhile and the next one says so; `restart`; checkpoint `auto` every 10 steps that change the scene (`BLENDER_AI_FIRST_AUTOSAVE`); a step past 50, 75, 90 % of the memory Blender may use (cgroup, RAM, `BLENDER_AI_FIRST_MEMORY_MB`) says so once; `gc`; `history`, `history --save FILE`, `replay FILE [--from N]` (undo and restore take steps out); `--name NAME` for several Blenders at once; `start --sandbox`: an audit hook refuses programs, network, signals and ctypes to the agent's code, the channel itself keeps them; `render` hands the frames past about 80 s to the background (`--wait`: all in the step); `render --detach N`: each part takes every core (a fixed share made Cycles of 4.x slower than one part) | server, client, kit, tests |
