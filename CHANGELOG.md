# Changelog

One entry per wave, newest first, condensed from [ROADMAP.md](ROADMAP.md) (the full lists and
what was measured are there). Waves 1, 2 and 4 have no row in the roadmap table; their entries
come from its summary. Item numbers refer to the list of ideas.

## Wave 36: Simulations and Geometry Nodes (ideas 126 to 135)
- `grass()`, `hair()`, `soft()` (soft bodies), `shatter()` (Voronoi pieces as rigid bodies, breakable joints).
- `simulate` command (bake; `--detach` in a second Blender, `--apply`); check `E sim-explodes`, `E fell-through`.
- `nodes_text()` and `geonodes()` (node trees as text and back), `along()` (copies along a curve).
- Recipes fence, chain and lamps; help topic effects.

## Wave 35: Script to scene (ideas 116 to 125)
- `shot()` and `shot_list()`: cameras by side, framing and move, shots in a row in seconds or frames.
- `accept()` and `criteria`: acceptance criteria kept in the scene, tested by every `check` (`E accept`).
- Commands `shotlist`, `storyboard`, `sheet --shots`; `build` reads `shots:` and `accept:`, `build --plan`.
- `recipe brief`: a scene file with a shot list and criteria to fill in.

## Wave 34: Characters and effects (ideas 106 to 115)
- `figure()` (a rigged person with a face), `expression()`, `lipsync()`, `ik()`, `auto_rig()`.
- BVH `load()` and `retarget()`; `rig()` weights vertices bone heat misses.
- Effects: `emit()` (particles), `smoke()` (smoke and fire), `water()` (Ocean modifier).
- Check `W volume-loss`; the drop recipe in finer steps.

## Wave 33: Animation tools (ideas 96 to 105)
- `walk_cycle()`, `retime()`, `layer()` (NLA), `morph()` (shape keys).
- `beats()` and `on_beat()` from audio onsets, `camera_shake()` presets, `track --csv`.
- Checks `W fast-motion`, `W camera-jerk`, `W intersect` on every frame for what moves.

## Wave 32: Cuts and motion (ideas 86 to 95)
- `lens_for()`, `focus(fstop="auto")`, `ease()`, `bounce()`, `pop()`, `fade()`; help topic motion.
- Checks `W short-shot`, `W cut-jump`, `W tilted`, `W camera-through`, `W title-safe`.

## Wave 31: Shots (ideas 76 to 85)
- `light_link()`, `exposure(every=)`, `hdri(sun=)`.
- Camera moves `dolly()`, `orbit()`, `crane()`, `handheld()` that add up; `compose()` puts the subject on a thirds, golden or center point.
- Help topic shots; check `W no-shadow`, dark and blown-out frames name the stops to fix.

## Wave 30: Look development (ideas 66 to 75)
- `texture_set()` (downloaded map sets into a material), `palette()`, `nodes()` (node trees from text, parsed, never run).
- `kelvin()` and `col("3200K")`, `lights(ratio=)`, `time_of_day()`, `fog()`.
- Checks `W albedo`, `W uv-stretch`, `W no-bloom`; `run_all` reruns a file whose Blender crashed once.

## Wave 29: Shape fixes and materials (ideas 56 to 65)
- `symmetrize()`, `lowpoly()`; `boolean()` says when nothing is left or the surface tears.
- Materials `glass()`, `metal()`, `plastic()`, `fabric()`, `skin()`, `cel()`.
- Surfaces `wood()`, `marble()`, `rust()`, `decal()`, `bake_textures()`.

## Wave 28: Build and arrange (ideas 46 to 55)
- `scatter()` (Geometry Nodes past 300 copies), `align()`, `distribute()`, `fit_inside()`, `bisect()`.
- Parts `pipe()` and `furniture()`; nature `plant()`, `from_heightmap()`; `from_svg()`.

## Wave 27: Modelling helpers (ideas 36 to 45)
- `bevel()`, `subdivide()`, `solidify()`, `decimate()`, `remesh()`: modifiers in world meters, safe to run again.
- `text(bevel=, font=, mesh=True)`; parts `room()`, `stairs()`, `terrain()`, `rock()`.
- Fixed: checkpoint and restore could read freed data and end Blender; a 4.x step waits until every channel thread sleeps; `jobs --cancel` on another machine.

## Wave 26: Speed (ideas 29 to 35)
- `kit.py` and `qc.py` compiled once and cached (`kit-cache/`): first command after `start` 125 to 55 ms.
- Warm-up at the first idle moment: first `look --fast` 609 to 101 ms (5.3).
- `render --draft`, `render --changed`, `render --estimate` learning from `renders.jsonl`, `render --detach A,B` over ssh.
- Fixed: rare segfaults of Blender 4.x in the suites.

## Wave 25: Channel, security, robustness (ideas 19 to 28)
- The channel is a Unix socket (mode 600) where there are such, else 127.0.0.1; oversized requests, too many connections and wrong tokens are refused.
- `start --watch`, `restart`, checkpoint `auto` every 10 steps, memory warnings, `gc`, `history`, `replay`, `--name NAME`.
- `start --sandbox` (audit hook); `render` hands frames past about 80 s to the background.

## Wave 24: Compatibility and platform (ideas 11 to 18)
- Nightly CI against Blender's daily builds and on Windows on ARM.
- `doctor` names what older versions lack; `doctor --fix`; Cycles stands in where Blender cannot draw (`start --no-gpu`).
- `render_setup(device="GPU")`; client.py needs Python 3.8 and says so; `noui.py` measured and removed.

## Wave 23: Blender 4.2 to 4.5, Windows, macOS
- Blender 4.x: channel threads sleep while a step runs, SIGALRM every 0.25 s keeps time limit, stop and progress.
- Many API differences of 4.x and Python 3.11 handled.
- CI on Linux, Windows and macOS (bpy 5.3) and Linux with 4.5 and 4.2; Mesa llvmpipe on Windows.

## Wave 22: First ten of the 200
- Real-agent benchmark `tests/agent_bench.py` (`claude -p`); visual regression `tests/test_visual.py`.
- `recipe NAME`, `critique`, `build scene.yaml`; client start halved (`clientlib.py`).
- pip package, Dockerfile and `init`; `engine="AUTO"` as the default, qc `toon-cycles`.

## Wave 21: Roadmap gaps
- `pick X Y`, `look --views`, `look --shading`, `engine='auto'`, `append()`, `progress()` of long steps.
- qc `z-fight`, `intersect` (moving only), `mesh-health`, `tiny-subject`.

## Wave 20: Evaluation
- Scene briefs as a benchmark, scripted agent runs measuring success, tokens and time.
- A hint when a helper is called through a variable; independent final verification.

## Wave 19: Compatibility
- Missing GPU context reported; Blender 5.2 and 5.3 (undo history, compositor node group, Glare bloom).
- Windows and macOS install paths, `doctor`, a crash hint on GPU errors.

## Wave 18: Parallel
- Frames split across several headless Blenders, merged in order.

## Wave 17: Recovery
- Crash recovery at `start`, detached renders with `jobs` and `wait`, live progress of long steps.

## Wave 16: Tokens
- `do "cmd; cmd"` batches; every command's output measured and cut.
- `look --crop`, `look --shading`.

## Wave 15: Verification
- `visible`, `imgstats`, `diff A B`, `pick X Y`, `measure A B`, `look --views`.
- qc `duplicate`, `floating`, `sunk`, `intersect`, `z-fight`, `mesh-health`, `light-inside`, `size-outlier`, `clip`, `cut-off`, `leaves-view`, `tiny-subject`.

## Wave 14: Assets
- `import FILE --size --ground`, `export FILE` with a round trip, `append`.
- `deliver` (pack, relative paths, manifest); qc `external-file`.

## Wave 13: Compositing
- `post(bloom, vignette, grain, contrast)` with the 5.x compositor.

## Wave 12: Output
- `still FILE`; transparency, motion blur, denoise, time limit; `video --fps --crf --audio`.
- `render --estimate`, engine benchmark and `engine='auto'`, `gpu()`; qc `slow-render`, `transparent-video`.

## Wave 11: Physics
- `rigid()`, `cloth()`, `collider()`, `bake()`; frame jumps show the baked state.
- qc `sim-unbaked`, `sim-range`.

## Wave 10: Rigging
- `rig(ob, bones)` with automatic weights, `pose()`; qc `unweighted`.

## Wave 9: Animation
- `fcurves()`, `loop()`, `shake()` on 5.x channelbags; `track NAME` numbers per frame.
- qc `motion-ends`, `keys-outside`.

## Wave 8: Light and camera
- `lights(style, target)` sized to the subject, `aim()`, `focus()`, `turntable()`, `follow()`.
- `frame(frames='all')`, `exposure()`.

## Wave 7: Materials
- `nodes NAME` as text, `link("A.out -> B.in")`, image textures.
- `hdri(name)` from Blender's studio lights, `sky()`; qc `no-uv`.

## Wave 6: Modelling
- `op()`/`ctx()` context-safe operators, `apply()`, `uv()`, `edit(ob)` with bmesh, `mesh(verts, faces)`.
- `boolean()`, `lathe`/`extrude`/`tube`, bundled node-group assets, linked `dup()`, `place_on()`.

## Wave 5: Discovery
- `api` (properties, defaults, enums, node sockets, operator parameters, find, deprecated).
- Rename hints and did-you-mean for keys; `help TOPIC` with a core-only reference.
- `undo [N]`, `run --atomic`, scene diff after `run`.

## Wave 4: GUI layer
- Blender's own GUI layer stripped at startup (removed again in wave 24: measured, it gave nothing).

## Wave 3: Bugs
- Output format forced to PNG; video size from the frames, even sizes; only frames of the range in video and sheet (qc `extra-frames`).
- A killed client cancels its step; `run`'s default timeout under the agent's 120 s; restore finds checkpoints of a crashed Blender.
- Fixes to `world()`, `frame()`, `key()`, linked images, look scaling, world positions; an end-to-end scene only through `client.py`.

## Wave 2: Headless server
- Headless server, `start`/`stop`, sessions, checkpoints, timeout.
- `frame`, `inspect`, `look --fast`; rounds on server, client, kit and qc.

## Wave 1: AI only
- Patch, window, overlay, labels and demo removed: Blender for an AI only.
