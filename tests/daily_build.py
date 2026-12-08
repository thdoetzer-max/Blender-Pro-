"""The newest daily build of Blender for Linux, downloaded and unpacked (the nightly CI).

    python3 tests/daily_build.py --arch x86_64 --dir DIR [--cycle alpha|stable|any]

Asks builder.blender.org which builds there are, takes the newest for the architecture (the
highest version; of the same version the newest file) and unpacks it into DIR. Prints, for
$GITHUB_OUTPUT, "blender=PATH" of its executable and "version=X.Y.Z", or "blender=" and a line
on stderr when there is none for that architecture.
"""
import argparse
import json
import os
import re
import sys
import tarfile
import urllib.request

LISTING = "https://builder.blender.org/download/daily/?format=json&v=1"
ARCHES = {"x86_64": ("x86_64", "amd64", "x64"), "arm64": ("arm64", "aarch64")}


def version_of(build):
    numbers = re.findall(r"\d+", str(build.get("version", "")))[:3]
    return tuple(int(n) for n in numbers) + (0,) * (3 - len(numbers))


def pick(builds, arch, cycle="any"):
    """The build to test of the listing: Linux, this architecture, a .tar.xz, of the release
    cycle (alpha, beta, candidate, stable; any), the highest version and then the newest."""
    names = ARCHES.get(arch, (arch,))
    fitting = [build for build in builds
               if str(build.get("platform", "")).lower() == "linux"
               and str(build.get("architecture", "")).lower() in names
               and str(build.get("file_name", build.get("url", ""))).endswith(".tar.xz")
               and (cycle == "any" or str(build.get("release_cycle", "")).lower() == cycle)]
    if not fitting:
        return None
    return max(fitting, key=lambda build: (version_of(build), build.get("file_mtime", 0)))


def unpack(url, directory):
    """Download the archive and unpack it. Returns the path of the blender executable in it."""
    os.makedirs(directory, exist_ok=True)
    archive = os.path.join(directory, "blender.tar.xz")
    request = urllib.request.Request(url, headers={"User-Agent": "blender-ai-first-ci"})
    with urllib.request.urlopen(request, timeout=600) as answer, open(archive, "wb") as fh:
        while True:
            part = answer.read(1 << 20)
            if not part:
                break
            fh.write(part)
    with tarfile.open(archive) as tar:
        if hasattr(tarfile, "data_filter"):
            tar.extractall(directory, filter="data")
        else:
            tar.extractall(directory)
    os.remove(archive)
    for root, _dirs, files in os.walk(directory):
        if "blender" in files and os.access(os.path.join(root, "blender"), os.X_OK):
            return os.path.join(root, "blender")
    raise RuntimeError("no blender executable in " + url)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--arch", default="x86_64")
    parser.add_argument("--dir", required=True)
    parser.add_argument("--cycle", default="any")
    args = parser.parse_args(argv)
    request = urllib.request.Request(LISTING, headers={"User-Agent": "blender-ai-first-ci"})
    with urllib.request.urlopen(request, timeout=60) as answer:
        builds = json.load(answer)
    build = pick(builds, args.arch, args.cycle)
    if build is None:
        found = sorted({"{}/{}".format(b.get("platform"), b.get("architecture")) for b in builds})
        print("No daily build of Blender for Linux {:s} ({:s}); there are: {:s}".format(
            args.arch, args.cycle, ", ".join(found)), file=sys.stderr)
        print("blender=")
        return 0
    print("taking {:s}".format(build.get("file_name") or build["url"]), file=sys.stderr)
    path = unpack(build["url"], args.dir)
    print("blender=" + path)
    print("version={:d}.{:d}.{:d}".format(*version_of(build)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
