# Gallery

The five scene briefs of `tests/test_bench.py`, made with `python3 client.py` only, the way an
agent types them, and rendered at 1280x720 with Cycles on the CPU (bpy 5.3.1, 4 cores, no GPU).
The step code is the benchmark's, with the size and samples raised; where a brief needed more,
it says so below.

Steps: the `python3 client.py ...` commands typed for the brief, from the new scene to the saved
file, looks and checks included. Render time: wall clock of `still` (or of the whole `render`),
measured while the turntable rendered in a second Blender on the same 4 cores, so about half of
what a free machine takes.

| | Brief | Steps | Render |
|---|---|---|---|
| ![turntable](gallery/turntable.jpg) | **turntable**: "A glazed vase on a round table, the camera circles it once, 24 frames." Video: [turntable.mp4](gallery/turntable.mp4) (24 frames, 0.2 MB) | 13 | 6.3 min for 24 frames, 32 samples |
| ![drop](gallery/drop.jpg) | **drop**: "A ball falls on a stack of three boxes, they tumble; 30 frames." Frame 30 of the baked rigid body simulation. | 8 | 27 s, 32 samples |
| ![wave](gallery/wave.jpg) | **wave**: "A bent arm on a rig waves from the elbow, 24 frames." Frame 12, the top of the wave. | 7 | 27 s, 32 samples |
| ![night](gallery/night.jpg) | **night**: "A street lamp at night that glows, a still at 640x360 with a soft vignette." Rendered at 1280x720 for the gallery; bloom and vignette in the compositor. | 8 | 38 s, 48 samples |
| ![chair](gallery/chair.jpg) | **import**: "Take the chair model, put it on the floor at 1 m high, and deliver the .blend." Built, exported as .glb, imported into a new scene at 1 m, measured on the floor, delivered. | 24 | 36 s, 32 samples |

## What differs from the benchmark

- All: 1280x720 instead of 320x180 (night: 640x360), 32 or 48 samples instead of 8 or 16.
- import: the benchmark's chair is a test object: its cubes are scaled as if they were 1 m, so the
  legs go through the seat. Here they are half as big, and the picture got
  `lights("product", "Chair", strength=3)`, `world("#b8c4d0", 0.5)` and `frame(margin=0.2)`;
  with the benchmark's lights the chair was almost black (brightness 0.18).
- import: `frame(["Chair"], margin=0.12)` still cut the front leg at the bottom of the picture;
  0.2 fits. `critique` had called the first framing "cut at the bottom" too.
- turntable: `check` warns that the studio HDRI makes frames 5 to 9 and 17 to 21 dark (the
  camera looks at its dark side); left as the brief makes it.
- night: the "night" HDRI reads as dusk with trees, the vignette is faint at 0.4.

## Making them again

Each brief's step code is in `tests/test_bench.py` (`BRIEFS`). Raise `render_setup` to
`(1280, 720, samples=32)`, then `still out/NAME.png` (drop: `--frame 30`, wave: `--frame 12`),
or for the turntable `render out/frames` and `video out/frames out/turntable.mp4 --quality medium`.
