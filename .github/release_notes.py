"""Release notes for a tag, from ROADMAP.md: the row of the wave the version names.

    python3 .github/release_notes.py v0.36.0      # notes of wave 36 on stdout
    python3 .github/release_notes.py --wave       # the highest wave in ROADMAP.md

The version is 0.WAVE.PATCH: 0.36.0 is the state after wave 36. A tag that is not the version of
pyproject.toml, or a wave ROADMAP.md does not have, ends with an error (exit 1), so a release
cannot go out with notes of another wave. Used by .github/workflows/release.yml and tests.
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def waves(root=ROOT):
    """{wave number: (area, items)} of the table in ROADMAP.md."""
    rows = {}
    with open(os.path.join(root, "ROADMAP.md"), encoding="utf-8") as fh:
        for line in fh:
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if line.startswith("|") and len(cells) >= 3 and cells[0].isdigit():
                rows[int(cells[0])] = (cells[1], cells[2])
    return rows


def version(root=ROOT):
    """The version in pyproject.toml."""
    with open(os.path.join(root, "pyproject.toml"), encoding="utf-8") as fh:
        found = re.search(r'^version\s*=\s*"([^"]+)"', fh.read(), re.M)
    return found.group(1) if found else None


def notes(tag, root=ROOT):
    """The notes for tag (v0.36.0), or raise ValueError with what is wrong."""
    have = version(root)
    if tag.lstrip("v") != have:
        raise ValueError("tag %s is not the version of pyproject.toml (%s)" % (tag, have))
    found = re.match(r"^0\.(\d+)\.\d+$", have)
    if not found:
        raise ValueError("version %s is not 0.WAVE.PATCH" % have)
    wave = int(found.group(1))
    rows = waves(root)
    if wave not in rows:
        raise ValueError("ROADMAP.md has no wave %d" % wave)
    area, items = rows[wave]
    return ("Wave %d: %s\n\n%s\n\n"
            "Install: `pip install \"blender-ai-first[bpy]\"`, then `blender-ai-first init DIR` "
            "and in DIR `python3 client.py start`. All waves: ROADMAP.md.\n" % (wave, area, items))


def main(argv):
    if argv[1:] == ["--wave"]:
        print(max(waves()))
        return 0
    if len(argv) != 2:
        sys.stderr.write(__doc__)
        return 2
    try:
        sys.stdout.write(notes(argv[1]))
    except ValueError as error:
        sys.stderr.write("release_notes: %s\n" % error)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
