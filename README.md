# blender-ai-first

[English](README.en.md) · Deutsch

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
`.claude/settings.json` erlaubt ihr `python3 client.py` ohne Rückfrage. Der Client braucht
Python 3.8 oder neuer (ein älteres sagt das in einer Zeile); Blender bringt sein eigenes mit.

Als Paket, Blender als bpy-Modul samt FFmpeg dabei, und ein Arbeitsordner für die KI:

```sh
pip install "blender-ai-first[bpy] @ git+https://github.com/TheNickCoolst/blender-ai-first"
blender-ai-first init arbeit          # client.py, CLAUDE.md, .claude/settings.json
cd arbeit && python3 client.py start
```

Oder als Container (Python 3.13, bpy, die Bibliotheken, die Blender ohne Bildschirm braucht):

```sh
docker build -t blender-ai-first .
docker run --rm blender-ai-first                         # doctor
docker run --rm -it -v "$PWD/arbeit:/work" blender-ai-first bash
```

Im Container rendert Cycles auf der CPU, Bilder, Video und `.blend` landen im eingehängten
Ordner (dem Benutzer root gehörend). `--build-arg BASE=...` baut auf einem anderen Debian- oder
Ubuntu-Image mit Python 3.13 auf, etwa einem mit dem Zertifikat einer Firma.

## Tempo

- `kit.py` und `qc.py` werden je Version einmal übersetzt und in `kit-cache/` im
  Sitzungsordner aufbewahrt; Blender und Render-Jobs laden sie von dort.
- Nach dem Start rendert der Kanal in der ersten Pause ein winziges Bild, damit das erste
  `look` schnell ist (ab Blender 5; `BLENDER_AI_FIRST_WARM=0` schaltet das ab, unter Windows
  nur mit `1`, unter Linux nicht ohne libEGL).
- `render DIR --draft` rendert halb so groß mit weniger Samples, `render DIR --changed` nur
  die Bilder, deren Szene sich geändert hat; `render --estimate` lernt aus früheren Renders
  (`renders.jsonl` im Sitzungsordner).
- `render DIR --detach A,B` rendert auf anderen Rechnern: Szene, Job und Hilfsdateien gehen
  per `scp` hin, Blender läuft dort per `ssh`, die Bilder kommen zurück; `here` ist dieser
  Rechner. Dort braucht es eine POSIX-Shell mit `mktemp` und Blender im `PATH`, hier ein
  `ssh` ohne Passwortfrage (Schlüssel). Anders einstellbar mit `BLENDER_AI_FIRST_SSH`,
  `BLENDER_AI_FIRST_SCP` (Programm mit Optionen) und `BLENDER_AI_FIRST_REMOTE_BLENDER`.

## Dateien

| Datei | Wofür |
|---|---|
| `client.py` | das Werkzeug der KI, ein Aufruf ist ein Schritt; nur ein Starter, damit Python den Code nicht bei jedem Aufruf neu übersetzt |
| `clientlib.py` | der Code des Clients |
| `server.py` | der Kanal in Blender (`blender -b --python server.py` oder `python3 server.py` mit `bpy`) |
| `kit.py` | Hilfsfunktionen, die der Client einmal in Blender lädt |
| `qc.py` | Qualitätsprüfung für Szene, Bilder und Video |
| `ROADMAP.md` | was in welcher Welle dazukam |
| `CHANGELOG.md`, `CONTRIBUTING.md` | Änderungen je Welle; wie man an diesem Ordner mitarbeitet |
| `pyproject.toml`, `Dockerfile` | Paket und Container |
| `CLAUDE.md`, `.claude/settings.json` | Anweisungen und Rechte für Claude Code |
| `tests/` | alle Tests, headless |
| `source-build/` | wahlweise: Patch, Build-Einstellung und Skripte für ein eigens gebautes Blender 5.2.5 |

## Prüfen

```sh
python3 tests/run_all.py /pfad/zu/blender     # oder ein Python mit dem bpy-Modul
```

Getestet mit dem bpy-Modul von Blender 5.3, 5.2, 4.5, 4.4 und 4.2. `tests/test_visual.py` vergleicht
gerenderte Szenen mit den Bildern in `tests/refs` (`--update` nach einer gewollten Änderung).
`tests/test_bench.py` lässt einen geskripteten Agenten fünf Szenen-Aufträge erledigen und misst
Erfolg, Tokens und Zeit.

`tests/agent_bench.py` gibt dieselben Aufträge echten Agenten (Claude Code, `claude -p`) in einem
leeren Ordner mit nur den ausgelieferten Dateien und prüft danach selbst, was sie abgeliefert
haben (Film da, Ball fällt, Arm bewegt sich, ...). Gemessen:

| Modell | Aufträge | geschafft | Tokens je Auftrag (Median) | davon neu | Kosten gesamt |
|---|---|---|---|---|---|
| Haiku | 5 × 2 | 10 von 10 | 423 000 | 19 000 | 0,09 USD |
| Sonnet | 8 × 1 | 8 von 8 | 264 000 | 15 000 | 1,00 USD |

```sh
python3 tests/agent_bench.py --model haiku --runs 2 --json out/bench.json
```

## Grenzen

- Der Kanal ist keine Sicherheitsgrenze. Er ist ein Unix-Socket im Sitzungsordner (nur für den
  eigenen Benutzer, unter Windows `127.0.0.1`), jede Anfrage braucht das Token aus
  `~/.blender-ai-first/session-<PID>.json` (ebenso nur für ihn lesbar). Wer das Token hat,
  führt beliebigen Code als dieser Benutzer aus. `start --sandbox` sperrt dem Code der KI
  Programme, Netz, Signale und `ctypes` (ein Audit-Hook): ein Riegel gegen Versehen, keine
  Grenze gegen Absicht.
- Lange C-Aufrufe (Rendern, Backen) lassen sich vom Timeout nicht unterbrechen.
- Die Qualitätsprüfung findet kaputte Bilder, keine hässlichen.
- Windows und macOS laufen in der CI (`.github/workflows/tests.yml`, GitHub Actions, bpy 5.3),
  jede Nacht auch die Daily Builds von Blender (nächste Version, neueste stabile) und Windows
  auf ARM (`.github/workflows/nightly.yml`). Für Linux auf ARM gibt es kein Blender. Ein Windows-Rechner ohne GPU hat kein OpenGL
  4.3; Mesa (`opengl32.dll`, `libgallium_wgl.dll`, `dxil.dll` neben `python.exe` bzw.
  `blender.exe`, `GALLIUM_DRIVER=d3d12`) zeichnet dort auf der CPU. Mesas llvmpipe (LLVM 22)
  lässt Blender dort bei EEVEE und Workbench abstürzen: `doctor` meldet das als `E gpu`,
  `doctor --fix` merkt es sich, dann rendert Cycles an ihrer Stelle (ebenso `start --no-gpu`
  und jedes Blender ohne GPU-Kontext). SIGTERM, SIGPIPE und Ordnerrechte gibt es
  unter Windows nicht, ihre Tests laufen dort nicht. Nicht getestet: Blender 4.x als Programm
  statt als bpy-Modul. `doctor` warnt bei einer ungetesteten Version.
- Blender 4.2 bis 4.5 stürzen ab, wenn ein zweiter Python-Thread läuft, während Operatoren
  arbeiten (Datei laden, Undo). Dort schlafen die Threads des Kanals deshalb, solange ein
  Schritt läuft, und ein SIGALRM alle 0,25 s übernimmt Zeitlimit, Abbruch und Fortschritt.
  Unter Windows gibt es kein SIGALRM: Dort hält ein eigener Thread das Zeitlimit (er wacht nur
  auf, wenn die Zeit um ist); einen Aufruf in C (`time.sleep`, Rendern) beendet er erst, wenn
  der zurückkehrt, und einen Client, der aufgelegt hat, bemerkt er nicht. Das
  bpy-Modul 4.4 braucht `numpy<2`, das von 4.2 hat keinen Ton (`video --audio` sagt es). Einmal
  in vielen Läufen stürzte 4.5 beim Rendern ab (Segfault in Python 3.11), nicht reproduzierbar.
- Ohne GPU rendert `engine="AUTO"` (Standard) mit Cycles; EEVEE braucht auf der CPU (llvmpipe)
  rund 24 s je Bild.

GPL-2.0-or-later.
