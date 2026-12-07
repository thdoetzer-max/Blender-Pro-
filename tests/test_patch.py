"""The channel module is kept twice: as bl_ai_first.py and inside patches/ai-first.patch.

    python3 tests/test_patch.py          # checks that both are the same
    python3 tests/test_patch.py --write  # copies bl_ai_first.py into the patch

Runs without Blender.
"""
import hashlib
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATCH = os.path.join(ROOT, "patches", "ai-first.patch")
MODULE = os.path.join(ROOT, "bl_ai_first.py")
HEADER = "diff --git a/scripts/startup/bl_ai_first.py b/scripts/startup/bl_ai_first.py\n"
NEXT = "diff --git "


def hunk(source):
    """The part of the patch that adds the module as a new file."""
    data = source.encode("utf-8")
    blob = hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()
    lines = source.split("\n")[:-1]
    return (HEADER + "new file mode 100644\nindex 00000000..{:s}\n--- /dev/null\n"
            "+++ b/scripts/startup/bl_ai_first.py\n@@ -0,0 +1,{:d} @@\n".format(
                blob[:8], len(lines)) +
            "".join("+" + line + "\n" for line in lines))


def split(patch):
    start = patch.index(HEADER)
    end = patch.index(NEXT, start + len(HEADER))
    return patch[:start], patch[start:end], patch[end:]


def main():
    with open(PATCH, encoding="utf-8") as fh:
        patch = fh.read()
    with open(MODULE, encoding="utf-8") as fh:
        source = fh.read()
    before, current, after = split(patch)
    wanted = hunk(source)
    if "--write" in sys.argv:
        with open(PATCH, "w", encoding="utf-8") as fh:
            fh.write(before + wanted + after)
        print("written")
        return 0
    files = re.findall(r"^diff --git a/(\S+)", patch, re.M)
    ok = current == wanted
    print(("ok    " if ok else "FAIL  ") + "the patch carries bl_ai_first.py unchanged")
    ok2 = len(files) == len(set(files)) and "scripts/startup/bl_ai_first.py" in files
    print(("ok    " if ok2 else "FAIL  ") + "the patch adds the module once, %d files" % len(files))
    print("all passed" if ok and ok2 else "failed")
    return 0 if ok and ok2 else 1


if __name__ == "__main__":
    sys.exit(main())
