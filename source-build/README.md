# source-build

Ein eigens gebautes Blender 5.2.5 nur für die KI. Dieser Ordner ist wahlweise: nichts im Rest
des Repos braucht ihn, `client.py` läuft weiter mit jedem Blender 5.2/5.3 oder `pip install bpy`.

## Was drin ist

| Datei | Wofür |
|---|---|
| `blender-5.2.5.patch` | sechs geänderte C++-Dateien, Basis Blender `v5.2.5` (`5f2fd03c`) |
| `blender/build_files/cmake/config/blender_ai.cmake` | Build-Einstellung: headless, alles nur für Menschen aus, FFmpeg bleibt |
| `blender/scripts/modules/bl_ai/` | Sitzung, MCP-Server und Hilfsfunktionen in Python |
| `blender/scripts/startup/bl_ai_command.py` | meldet den Befehl `blender --command ai` an |

Die Pfade unter `blender/` sind die Pfade im Blender-Quellcode.

Der Patch ändert zwei Dinge:

- **GPU ohne Fenster auf macOS.** Das headless Blender bekommt einen Metal-Kontext, der nichts
  anzeigt. Damit laufen EEVEE und andere GPU-Renderer ohne Fenstersystem.
- **Schnellere Schleifen mit Operatoren.** Nach einem Operator, der ein Objekt hinzufügt,
  rechnet Blender die Szene nicht sofort neu, sondern erst, wenn etwas den Unterschied sehen
  könnte. Eine Schleife mit vielen `bpy.ops.mesh.primitive_..._add()` wird so nicht mehr mit
  jedem Objekt langsamer. Die Umgebungsvariable `BLENDER_OPS_EAGER_UPDATE` stellt das alte
  Verhalten her. Die Grenzen stehen im Kommentar in `bpy_operator_function.cc`.

## Bauen

Neben diesem Repo, mit CMake und Ninja:

```sh
git clone --branch v5.2.5 https://github.com/blender/blender.git
cd blender
make update                                     # Blenders fertige Bibliotheken
git apply ../blender-ai-first/source-build/blender-5.2.5.patch
cp -R ../blender-ai-first/source-build/blender/. .
cmake -G Ninja -DCMAKE_BUILD_TYPE=Release \
      -C build_files/cmake/config/blender_ai.cmake -S . -B ../build_ai
ninja -C ../build_ai install
```

Auf macOS liegt das Programm danach in `../build_ai/bin/Blender.app/Contents/MacOS/Blender`.
Es hat kein Fenster.

## Benutzen

```sh
BLENDER=../build_ai/bin/Blender.app/Contents/MacOS/Blender
$BLENDER --factory-startup --command ai help          # Befehle, Hilfsfunktionen, MCP-Eintrag
$BLENDER --factory-startup --command ai install ~/bin # schreibt den Starter `blender-ai`
blender-ai 'add("cube"); scene()'                     # Sitzung bleibt zwischen Aufrufen offen
blender-ai --stop
```

`ai mcp` bedient das Model Context Protocol mit einem Werkzeug, `py(code)`. In einer Sitzung
stehen bereit: `scene look doc add select material aim fcurves load sky animate render`.
`render()` rendert im Hintergrund und nennt bei Cycles danach, wie viele Sekunden ein Bild
für Vorbereiten, Rechnen und Entrauschen brauchte.

Das ist ein zweiter, eigener Weg neben `client.py`. Einige Hilfsfunktionen heißen gleich wie
in `kit.py` (`load`, `sky`, `look`, `material`, `add`), verhalten sich aber anders. Beide
laufen in getrennten Blender-Prozessen und kommen sich nicht in die Quere.

## Mit `client.py` dieses Repos

Das gebaute Programm geht auch als `--blender` für `client.py`. Auf einem Mac mit Apple
Silicon liefen damit: `doctor`, `start`, `run`, `scene`, `look` (auch `--fast` und mit Cycles
auf Metal), `check`, `imgstats`, `stop`. `tests/run_all.py` lief damit nicht.

## Grenzen

- Gebaut und benutzt nur auf macOS mit Apple Silicon. Linux und Windows: nicht versucht.
- Der Bauweg oben ist so aufgeschrieben, wie der Build entstand. Als Ganzes von null lief er
  kein zweites Mal durch. Geprüft ist, dass der Patch zu `5f2fd03c` passt.
- Für dieses Blender gibt es hier keine Tests in `tests/`, die es starten.
  `tests/test_source_build_parity.py` liest `bl_ai/` und `server.py` ohne Blender und prüft,
  dass beide Kanäle gleich bleiben, wo sie dasselbe meinen; gewollte Unterschiede stehen dort
  mit Begründung.
- `doctor` meldet auf dem Mac `no GPU device` für Cycles, obwohl `use_gpu()` danach `METAL`
  einstellt und Cycles auf der Grafikkarte rendert.

GPL-2.0-or-later, wie Blender.
