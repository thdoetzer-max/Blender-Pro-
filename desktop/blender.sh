#!/bin/zsh
# Starts the AI-first Blender of this folder, unless one already answers. Prints its state.
# The Blender keeps running when this shell or the terminal window is closed.
cd "$(dirname "$0")" || exit 1

PY=""
for candidate in "$(command -v python3)" /Library/Frameworks/Python.framework/Versions/Current/bin/python3 \
                 /opt/homebrew/bin/python3 /usr/local/bin/python3 /usr/bin/python3; do
  if [ -n "$candidate" ] && [ -x "$candidate" ]; then PY="$candidate"; break; fi
done
if [ -z "$PY" ]; then echo "python3 not found" >&2; exit 1; fi

if "$PY" client.py ping 2>/dev/null; then exit 0; fi

APP="./Blender AI-First.app/Contents/MacOS/Blender"
if [ ! -x "$APP" ]; then echo "Blender AI-First.app is missing in $(pwd)" >&2; exit 1; fi
# Factory settings: the state everything here was tested in, and the settings of the Blender
# that is installed on this computer stay untouched.
nohup "$APP" --factory-startup -- -ApplePersistenceIgnoreState YES >/dev/null 2>&1 &
disown
for i in {1..120}; do
  sleep 0.5
  if "$PY" client.py ping 2>/dev/null; then exit 0; fi
done
echo "Blender did not open its command channel" >&2
exit 1
