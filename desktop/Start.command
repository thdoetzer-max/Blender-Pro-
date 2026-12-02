#!/bin/zsh
# Doppelklick: startet das AI-First-Blender und Claude Code mit dem gewählten Modell.
cd "$(dirname "$0")" || exit 1
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"

CLAUDE="$(command -v claude)"
if [ -z "$CLAUDE" ]; then
  echo "Claude Code (der Befehl 'claude') wurde nicht gefunden."
  echo "Installieren: https://claude.com/claude-code"
  exit 1
fi

echo "Starte Blender. Die Eingabe ist dort gesperrt, du siehst nur zu."
echo "Selbst eingreifen: Control-Option-Shift-U im Blender-Fenster."
if ! ./blender.sh >/dev/null; then
  echo "Blender ließ sich nicht starten."
  exit 1
fi

echo
echo "Welches Modell soll Blender steuern?"
echo "  1) Fable    das stärkste"
echo "  2) Opus"
echo "  3) Sonnet"
echo "  4) Haiku    das kleinste und schnellste"
echo "  5) Standard wie in Claude Code eingestellt"
read "choice?Zahl und Enter [5]: "
case "$choice" in
  1) MODEL=(--model fable) ;;
  2) MODEL=(--model opus) ;;
  3) MODEL=(--model sonnet) ;;
  4) MODEL=(--model haiku) ;;
  *) MODEL=() ;;
esac

echo
echo "Sag Claude jetzt, was es in Blender bauen soll. /model wechselt das Modell später."
if [ -n "$AIFIRST_DRY_RUN" ]; then
  echo "DRY RUN: $CLAUDE ${MODEL[*]}"
  exit 0
fi
exec "$CLAUDE" "${MODEL[@]}"
