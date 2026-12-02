#!/bin/zsh
# Puts a ready-to-use folder on the Desktop: the built AI-first Blender, the client, a launcher
# for Claude Code with a choice of model, and the instructions Claude Code reads there.
#
#     desktop/install.sh /path/to/Blender.app [target folder]
#
# Run it again to refresh the files. The app is only copied when it is missing, `out/` is kept.
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
APP="${1:?path to the built Blender.app}"
TARGET="${2:-$HOME/Desktop/Blender AI-First}"

mkdir -p "$TARGET/.claude" "$TARGET/out"
if [ ! -d "$TARGET/Blender AI-First.app" ]; then
  # -c: a clone on APFS, it takes no extra space.
  cp -Rc "$APP" "$TARGET/Blender AI-First.app"
fi
cp "$HERE/../client.py" "$HERE/../kit.py" "$HERE/../qc.py" "$TARGET/"
cp "$HERE/CLAUDE.md" "$HERE/Start.command" "$HERE/blender.sh" "$TARGET/"
cp "$HERE/settings.json" "$TARGET/.claude/settings.json"
chmod +x "$TARGET/Start.command" "$TARGET/blender.sh"
echo "$TARGET"
