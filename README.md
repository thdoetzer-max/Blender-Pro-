# blender-ai-first

Blender nur für KI. Ein headless Blender öffnet einen Befehlskanal, eine KI steuert es mit
`python3 client.py`. Kein Fenster, keine Oberfläche, kein Mensch an Tastatur und Maus.

```sh
pip install bpy                       # oder ein Blender 5.2/5.3, siehe --blender
python3 client.py doctor --blender "$(which python3)"   # was hier geht: GPU, FFmpeg, Platz
python3 client.py start --blender "$(which python3)"
python3 client.py help                # was die KI wissen muss, einmal pro Sitzung
python3 client.py run -c "add('cube', flat('Rot', '#e8463a'), 'Kiste')"
python3 client.py look out/look.jpg --fast
python3 client.py stop
```

Mit Claude Code: in diesem Ordner `claude` starten. `CLAUDE.md` sagt der KI, wie sie arbeitet,
`.claude/settings.json` erlaubt ihr `python3 client.py` ohne Rückfrage.

## Dateien

| Datei | Wofür |
|---|---|
| `client.py` | das Werkzeug der KI, ein Aufruf ist ein Schritt; nur ein Starter, damit Python den Code nicht bei jedem Aufruf neu übersetzt |
| `clientlib.py` | der Code des Clients |
| `server.py` | der Kanal in Blender (`blender -b --python server.py` oder `python3 server.py` mit `bpy`) |
| `kit.py` | Hilfsfunktionen, die der Client einmal in Blender lädt |
| `qc.py` | Qualitätsprüfung für Szene, Bilder und Video |
| `noui.py` | entfernt beim Start Blenders Oberfläche, die headless niemand sieht |
| `ROADMAP.md` | was in welcher Welle dazukam |
| `CLAUDE.md`, `.claude/settings.json` | Anweisungen und Rechte für Claude Code |
| `tests/` | alle Tests, headless |
| `source-build/` | wahlweise: Patch, Build-Einstellung und Skripte für ein eigens gebautes Blender 5.2.5 |

## Prüfen

```sh
python3 tests/run_all.py /pfad/zu/blender     # oder ein Python mit dem bpy-Modul
```

Getestet mit dem bpy-Modul von Blender 5.3 und 5.2. `tests/test_bench.py` lässt einen
geskripteten Agenten fünf Szenen-Aufträge erledigen und misst Erfolg, Tokens und Zeit.

## Grenzen

- Der Kanal ist keine Sicherheitsgrenze. Er hört nur auf `127.0.0.1`, jede Anfrage braucht das
  Token aus `~/.blender-ai-first/session-<PID>.json` (nur für den eigenen Benutzer lesbar).
  Wer das Token hat, führt beliebigen Code als dieser Benutzer aus.
- Lange C-Aufrufe (Rendern, Backen) lassen sich vom Timeout nicht unterbrechen.
- Die Qualitätsprüfung findet kaputte Bilder, keine hässlichen.
- Nicht getestet: Blender 4.x, Windows, macOS. `doctor` warnt bei einer ungetesteten Version.

GPL-2.0-or-later.
