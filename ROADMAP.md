# Roadmap (for agents that develop this folder)

Waves run one after another, in the order of the table: a wave starts only when the one
before is merged, pushed and `tests/run_all.py` is green. Inside a wave several agents may work
at once, each on files no other agent of the wave touches. Each improvement has a check in
`tests/` that fails without it; the lead merges, reviews and pushes. Nothing for people at a screen: only what
an agent needs to do Blender work alone, with few tokens.

Done: 1 AI only (patch, window, overlay, labels, demo gone) · 2 headless server, start/stop,
sessions, checkpoints, timeout, frame, inspect, look --fast, server/client/kit/qc rounds ·
4 Blender's own GUI layer stripped at startup.

| Wave | Area | Items (each with a failing-without check) | Files |
|---|---|---|---|
| 3 | Review | independent bug hunt over all files, fixes, end-to-end scene built only through `client.py` | all |
| 5 | Gaps | top items of the gap analysis: API lookup (`doc`, `ops`), full-size `still`, import/export | client, kit |
| 6 | Modelling | `mod()` for bevel/array/mirror/solidify/subsurf/boolean, curves and tubes, bmesh extrude/inset, `drop()` onto the ground, `place(on=, side=)` | kit |
| 7 | Materials | image textures, procedural noise/voronoi/brick, UV unwrap, HDRI world, bake to image | kit |
| 8 | Light and camera | three-point light for a target, sun and sky, depth of field, orbit/dolly/path moves, framing over the whole animation | kit |
| 9 | Animation | follow path, cyclic and noisy F-curves, easing presets, shape keys; qc: pops, too fast, keys outside the range | kit, qc |
| 10 | Rigging | armature from a bone list, automatic weights, pose and keyframe bones, simple cycles | kit |
| 11 | Physics | rigid body, cloth, particles, bake inside the timeout; qc: unbaked or stale caches | kit, qc |
| 12 | Output | transparent background, EXR/WebP/JPEG, presets, render time estimate, Cycles denoise, audio in the video, WebM | client, kit |
| 13 | Compositing | glare, colour grading, vignette, depth fog with the 5.x compositor API | kit |
| 14 | Assets | glTF/FBX/OBJ/USD/STL export, import with scale and centre normalised, link from .blend libraries, pack files | client, kit |
| 15 | Verification | `expect` for numeric scene facts, compare a frame with a reference, occupancy and silhouette numbers; qc: floating, sunk, intersecting objects | qc, client |
| 16 | Tokens | measure every command's output, shorter REFERENCE, batch several commands in one call, per-command stats | client, kit |
| 17 | Recovery | automatic checkpoint before risky steps, restart a crashed Blender and restore, hard timeout for C calls by process restart, memory limit | client, server |
| 18 | Parallel | several headless Blenders, split frames across them, merge, keep order | client |
| 19 | Compatibility | Blender 4.4/4.5 LTS to 5.x, Windows and macOS paths, `doctor` command, test matrix over bpy versions | all |
| 20 | Evaluation | scene briefs as benchmark, scripted agent runs measuring success, tokens and time; independent final verification | tests |
