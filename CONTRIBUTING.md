# Contributing

This folder is developed in waves, mostly by agents. [ROADMAP.md](ROADMAP.md) lists every wave
and what it brought; [CHANGELOG.md](CHANGELOG.md) is the short version. What the tool does is in
[README.en.md](README.en.md) ([Deutsch](README.md)).

## Goal

Nothing for people at a screen: only what an agent needs to do Blender work alone, with few
tokens. A new feature is judged by that.

## How a wave runs

1. Waves run one after another, in the order of the table in `ROADMAP.md`. A wave starts only
   when the one before is merged, pushed and `tests/run_all.py` is green.
2. A wave is a group of items (since wave 24, about ten items from the list of ideas), with an
   area and the files it touches, as in the `Files` column of the roadmap table.
3. Inside a wave several agents may work at once, each on files no other agent of the wave
   touches.
4. Each improvement has a check in `tests/` that fails without it.
5. The lead merges, reviews and pushes. The wave's row in `ROADMAP.md` says what came in and
   what was found on the way.

## Who touches which files

| File | What it holds | Typical waves |
|---|---|---|
| `client.py`, `clientlib.py` | the commands the agent calls (`client.py` is only a launcher) | Discovery, Tokens, Recovery, Parallel, Output |
| `server.py` | the channel inside Blender: requests, timeouts, threads, sessions | Channel, Recovery, Compatibility |
| `kit.py` | the helper functions loaded into Blender (`add`, `camera`, `bevel`, `shot`, ...) | Modelling, Materials, Light and camera, Animation, ... |
| `qc.py` | `check`: the quality checks for scene, pictures and video | Verification and most waves that add a `W` or `E` |
| `tests/` | one test file per area, `run_all.py` runs them all | every wave |
| `.github/workflows/` | CI: `tests.yml` (Linux, Windows, macOS), `nightly.yml` (daily builds, Windows on ARM) | Compatibility |
| `README.md`, `README.en.md`, `ROADMAP.md`, `CHANGELOG.md` | documentation | any |

Two agents of the same wave never edit the same file.

## Running the tests locally

```sh
python3 tests/run_all.py /path/to/blender
```

runs every test headless. A Python with the `bpy` module from PyPI works in place of the
Blender executable:

```sh
pip install "bpy==5.3.*"
python3 tests/run_all.py "$(which python3)"
```

On Linux without a display Blender needs the system libraries the CI installs (`libegl1` and
the others listed in `.github/workflows/tests.yml`). Tested with the bpy module of Blender 5.3,
5.2, 4.5, 4.4 and 4.2. `tests/test_visual.py` compares renders with `tests/refs`
(`--update` after an intended change). CI skips changes that touch only `.md` files.

## Operating Blender while you develop

Drive Blender only through `python3 client.py`, as an agent would: `python3 client.py help`,
`start`, `run`, `look`, `check`. The rules for that are in [CLAUDE.md](CLAUDE.md). A feature
that is only reachable another way is not reachable for the agent.

## License

GPL-2.0-or-later, see [LICENSE](LICENSE). Contributions are under the same license.
