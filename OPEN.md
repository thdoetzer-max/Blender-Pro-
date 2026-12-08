# Offene Punkte

Stand: 8. Dezember 2026. Auf `claude/wave22-179667258415320` liegen die Wellen 21 bis 36
(PR #3 nach `main`, das noch auf Welle 20 steht). Was jede Welle bringt, steht in
[ROADMAP.md](ROADMAP.md).
Alle 210 Ideen mit Nummer, Welle und Stand: [IDEAS.md](IDEAS.md).

Regel für jede Welle: Sie kommt erst auf den Branch, wenn die vorige gepusht ist und die volle
Suite (`tests/run_all.py`) auf Blender 5.3, 5.2, 4.5, 4.4 und 4.2 grün ist. Die Wellen laufen
streng nacheinander.

## Fertig, aber noch nicht gepusht

| Welle | Ideen | Inhalt | Stand |
|---|---|---|---|
| 37 | 136 bis 145 | Titel, Videoformate, Grafik | volle Suite läuft: 5.3 grün (1950 Prüfungen), 4.2 grün (1882); 5.2, 4.5 und 4.4 laufen noch |
| 38 | 146 bis 155 | Lieferformate und Looks | committet, wartet auf Welle 37 |
| 39 | 156 bis 160, 163 bis 167 | Compositing-Looks (`post(flare=, defocus=)`, `backdrop()`, `shadow_catcher()`, `shot_color()`); Austausch: `export --for unity/unreal/godot/print`, Roundtrip mit Rig, `printable()`, `library()` | committet, wartet |
| 40 | 168 bis 177 | Das Bild beurteilt: `relief()`, `reference()`, `silhouette()`, `match_camera()`; `critique` findet Clipping, eine Farbe, leeres Bild, Rauschen; `imgstats` misst Rauschen; `check` findet `W flicker-region`; `angle A B [C]`; Ziel einer Lampe oder Kamera auch als Name | committet; neue und berührte Tests grün auf 5.3 und 4.2 |
| 41 | 178 bis 187 | Zahlen, die vergleichen, und weniger Tokens: `imgstats --at`, `scene --diff`, `--terse`, Beispiele unter `help NAME`, `explain`, Fehler mit korrigierter Zeile (`fix:`), `vars`, `stats --budget`, `try`/`if`/`unless`/`\|\|` in `do` | committet; neue und berührte Tests grün auf 5.3 und 4.2 |

Die Wellen 37 bis 41 liegen bisher nur als lokale Commits im Cloud-Container (Branches
`wave37` bis `wave41`). Wird der Container abgeräumt, gehen sie verloren. Sie lassen sich zur
Sicherung auf einen eigenen Branch pushen. Das geschieht nur, wenn du es freigibst.

## Geplant

- **Welle 42 (Ideen 188 bis 197):**
  - Graustufenbilder für die reine Layoutprüfung
  - `run --dry`
  - Jobs: Prioritäten, alle auf einmal abbrechen, Fortschritt beim Baken, Meldung am Ende
  - abgestürzte Jobs von selbst mit `--missing` neu starten
  - `checkpoint --prune`
  - Benchmark mit 20 bis 50 Aufträgen nach Schwierigkeit, sein Verlauf über die Commits
- **Welle 43 (Ideen 198 bis 207):**
  - Fuzzing des Kanals
  - `run_all.py` parallel
  - Coverage
  - wackelige Tests finden (jeden dreimal laufen lassen)
  - Tests unter CPU-Drosselung
  - CLAUDE.md-Varianten für andere Agenten
  - kurzes englisches README
  - Changelog aus den Commits
  - MCP-Server mit denselben Befehlen
  - GitHub Action: Prompt rein, Video raus
- **Danach (Ideen 208 bis 210):**
  - 208: Cloud-Rendering auf Kaggle-T4 (siehe unten)
  - 209: Webhook für fertige Videos
  - 210: die Szene als git-freundliches Textformat

## Braucht deine Entscheidung

1. **Ideen 161 und 162 (Poly Haven, ambientCG: freie HDRIs und Texturen laden):**
   - Die Hosts `api.polyhaven.com`, `dl.polyhaven.org` und `ambientcg.com` sind in der
     Cloud-Umgebung „blender-ai-first“ freigegeben.
   - Der automatische Prüfer des Auto-Modus hat den ersten Download trotzdem blockiert.
   - Diese Ideen brauchen deine ausdrückliche Freigabe für Downloads von dort. Bis dahin
     sind sie zurückgestellt.
2. **Idee 208 (Cloud-Rendering mit Kaggle-T4):**
   - Der Kaggle-API-Schlüssel kommt nur über das sichere Formular der Umgebung, nie in den
     Chat oder eine Datei.
   - Die drei Kaggle-Tokens aus den Screenshots gelten als offengelegt. Bitte widerrufe sie
     bei Kaggle und erzeuge neue.
3. **GitHub Actions:**
   - Seit dem Zahlungs- bzw. Ausgabenlimit-Fehler startet kein Job mehr.
   - Bis das behoben ist, prüft nur die lokale Suite (Linux, bpy 4.2 bis 5.3).
   - Windows und macOS (Aufgabe P3) sind seitdem ungeprüft.
4. **PR #3 mergen:** `main` steht auf Welle 20, der Branch auf Welle 36.
5. **Sicherung der Wellen 37 bis 41:** auf einen eigenen Branch pushen, ja oder nein.

## Bekannte Grenzen der neuen Prüfungen

- **Rauschmessung (`imgstats`, `critique`):**
  - Sie misst das Korn dort, wo es am stärksten ist.
  - Sehr feine Texturen können als Rauschen zählen.
  - Der Wert ist ein Hinweis, kein Urteil.
- **`critique` und Leere:** Eine große leere Fläche ist nur ein Hinweis (`~`), kein Fehler.
  Freiraum kann gewollt sein.
- **`scene --diff`:** Es vergleicht nur mit Checkpoints, die mit dieser Version angelegt
  wurden. Ältere haben keinen Zahlenstand: dann `restore NAME` und neu `checkpoint NAME`.
- **`match_camera()`:**
  - Es dreht nur eine ruhende Kamera.
  - Die Brennweite bleibt.
  - Die Umrisse brauchen Alpha oder einen gleichmäßigen Hintergrund.
