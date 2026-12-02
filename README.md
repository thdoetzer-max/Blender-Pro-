# blender-ai-first

Blender als AI-First-Werkzeug: Eine KI bedient Blender, Menschen geben nichts ein und sehen
nur zu. Wer selbst eingreifen will, muss das von Hand einschalten.

Das hier ist ein Modus und ein Befehlskanal. Blender wird dadurch nicht von selbst zum
Anime-Studio: Die Bilder macht die KI, die den Kanal benutzt, und sie hat dafür alles, was
Blender kann.

![Blender-Fenster am Ende der Demo: gesperrt, das Protokoll der KI im Viewport](demo/window.png)

## Was sich ändert

| | AI-First-Blender |
|---|---|
| Start | Eingabe gesperrt, Befehlskanal offen, kein Startbild |
| Gesperrt | Tastatur, Maus, Mausrad, Trackpad-Gesten, Tablet, 3D-Maus, Texteingabe (IME), VR-Controller, Dateien auf das Fenster ziehen, Datei über das System öffnen |
| Bleibt | Zusehen. Fenster verschieben und in der Größe ändern. |
| Anzeige | Fenstertitel „AI-FIRST: input locked, Ctrl-Alt-Shift-U to take control“. In jedem 3D-Viewport die letzten 10 Schritte der KI und der Schritt, der gerade läuft. |
| Kontrolle übernehmen | Ctrl-Alt-Shift-U (am Mac: Control-Option-Shift-U), Blender beenden oder ein Fenster schließen, oder Start mit `--human-input` |
| Kontrolle zurückgeben | dieselbe Tastenkombination noch einmal |
| Skripte | `bpy.app.ai_first_input_lock = True` sperrt. Entsperren kann ein Skript nicht. Hat ein Mensch die Kontrolle, kann ein Skript auch nicht mehr sperren. |
| Start mit `--human-input` | Eingabe frei, der Befehlskanal ist trotzdem offen |
| Hintergrundmodus (`-b`) | unverändert: keine Sperre, kein Kanal |

Die Sperre ist streng: Auch die Ansicht drehen oder zoomen geht nicht. Die KI arbeitet
weiter, wenn ein Mensch die Kontrolle übernimmt. Beide können dann gleichzeitig arbeiten.

## Der Befehlskanal

Blender öffnet beim Start einen Server auf `127.0.0.1` (Port 9977, sonst ein freier Port).
Er ist von anderen Rechnern aus nicht erreichbar. Jede Anfrage braucht ein Token. Es steht
in `~/.blender-ai-first/session-<PID>.json`, und diese Datei kann nur der eigene Benutzer
lesen.

Eine Anfrage ist eine Zeile JSON mit Python-Code und einer Beschriftung. Der Code läuft im
Haupt-Thread von Blender mit einem 3D-Viewport als Kontext. Variablen bleiben zwischen den
Anfragen erhalten. Der Wert von `result`, die Ausgabe und Fehler kommen zurück.

```sh
python3 client.py --ping
python3 client.py -l "Würfel anlegen" -c "bpy.ops.mesh.primitive_cube_add()"
```

## Was Menschen sehen

- Die Beschriftung jedes Schritts erscheint im Viewport, während er läuft und danach.
- Jeder Schritt steht mit Uhrzeit, Dauer und vollständigem Code in einer Logdatei
  (`~/.blender-ai-first/log-….jsonl`).
- Dieselbe Liste liegt als Text „AI First Log“ in der Blend-Datei.
- Jeder Schritt ist ein Undo-Schritt. Wer die Kontrolle übernimmt, kann die Schritte der KI
  einzeln zurücknehmen.

## Getestet

`test_ai_first.py` startet das gebaute Blender mehrfach und prüft 41 Punkte. Zwei
davon bündeln 12 Einzelprüfungen der Eingabe-Ereignisse. Alle bestehen im Voll-Build.

| Was | Wie geprüft |
|---|---|
| Gesperrt: Taste, Mausrad und Klick ändern nichts. Nach Ctrl-Alt-Shift-U ändern dieselben Ereignisse die Szene. Nach erneutem Drücken wieder nichts. | simulierte Ereignisse (`--enable-event-simulate`), auch in einem zweiten Fenster |
| Dieselben Ereignisse wirken bei Start mit `--human-input` | simulierte Ereignisse |
| Die Tastenkombination wirkt mit echten Tastendrücken. Cmd-Komma öffnet gesperrt nichts und nach dem Entsperren die Einstellungen. | echte macOS-Tastenereignisse, an die Prozess-ID des Test-Blender geschickt |
| Beenden bei gesperrter Eingabe: ohne Änderungen endet Blender, mit ungespeicherten Änderungen fragt Blender nach und der Mensch hat die Kontrolle | echte Beenden-Anfrage von macOS an die Prozess-ID |
| Esc bricht ein laufendes Rendern der KI nicht ab (20 von 20 Bildern). Ohne Sperre bricht dieselbe Taste es ab (3 von 20). | echte Tastenereignisse |
| Die KI kann das gesperrte Blender beenden (0,1 s), die Sitzungsdatei ist danach weg | Anfrage über den Kanal |
| Echte Mausbewegung erreicht gesperrt kein wartendes Werkzeug (0 Ereignisse). Ohne Sperre kommen alle 300 an. | echte macOS-Mausereignisse an die Prozess-ID |
| Die KI kann beenden, während jemand die Maus bewegt (6 von 6 Läufen) | echte Mausereignisse in dichter Folge |
| Fenstertitel zeigt die Sperre, verliert den Hinweis nach dem Entsperren und zeigt ihn nach dem Zurückgeben wieder | Titel über macOS ausgelesen |
| Skript kann nicht entsperren und nach der Übernahme nicht sperren | `bpy.app` im Test und über den Kanal |
| Kanal: falsches oder fehlendes Token wird abgelehnt, nur `127.0.0.1`, Sitzungsdatei nur für den Benutzer lesbar | Verbindungen ohne Token, `lsof`, Dateirechte |
| Kanal: Code läuft bei gesperrter Eingabe, Ausgabe und Fehler kommen zurück, `sys.exit` beendet Blender nicht, Datei laden behält Sperre und Kanal | Anfragen über den Kanal |
| Protokoll: Schritte stehen in Logdatei und Text, jeder Schritt ist ein Undo-Schritt | Anfragen über den Kanal |
| Kanal lässt sich nicht öffnen: Eingabe bleibt frei, Blender bleibt bedienbar | Start mit unbrauchbarem Verzeichnis |

Simulierte und echte Ereignisse landen in derselben Warteschlange, und dort sitzt der Filter.
Drei Dinge passieren davor oder daneben und sind eigens behandelt. Alle drei hat erst die
Prüfung nach dem ersten Durchlauf gefunden:

- **Esc.** Blender wertet Esc schon aus, bevor das Ereignis in die Warteschlange kommt, um
  Rendern und Backen abzubrechen. Bei gesperrter Eingabe ist das jetzt aus. Der Test dazu
  schlägt im Stand davor fehl (3 von 20 Bildern statt 20).
- **Beenden durch die KI.** Blender schickt sich selbst Mausbewegungen ohne Weg, damit seine
  eigenen Abläufe weiterlaufen. Das Beenden hängt davon ab. Diese Ereignisse gehen jetzt
  durch den Filter. Im Stand davor blieb Blender nach dem Beenden-Befehl offen.
- **Mausbewegung während des Beendens.** Eine echte Mausbewegung verwandelt Blenders eigenes
  Ereignis in eines, das verworfen wurde. Im Stand davor blieb Blender deshalb in 3 von 20
  Läufen offen, wenn dabei die Maus bewegt wurde. Jetzt merkt sich Blender bei gesperrter
  Eingabe nur die Zeigerposition und reiht die Bewegung nicht ein: 20 von 20 Läufen enden.

Mit echten Ereignissen getestet sind Tasten, Mausbewegung und die Beenden-Anfrage. Nur
simuliert getestet sind Mausklick und Mausrad. Nur aus dem Quelltext gelesen und nicht
getestet sind: Trackpad-Gesten, Tablet, 3D-Maus, IME, VR-Controller, Ziehen von Dateien auf
das Fenster und Öffnen einer Datei über das System.

## Demo

`demo_anime.py` ist die „KI“ in klein: ein Skript, das über den Kanal eine Szene im
Toon-Stil baut (harte Schattenstufen, Tuschelinien), 72 Bilder rendert und sie in Blender zu
einem Video schneidet. Die Eingabe war dabei die ganze Zeit gesperrt.

![Bild 36 der Demo](demo/frame36.jpg)

- Ergebnis: [`demo/demo.mp4`](demo/demo.mp4), 3 s, 1280 × 720, 24 Bilder
  pro Sekunde, H.264, von Blender selbst geschrieben.
- 91 Schritte in 26 s: 14 zum Bauen, 72 zum Rendern, 5 für Bildschirmfoto, Speichern, Schnitt
  und Abspielen. Die Liste steht in [`demo/actions.txt`](demo/actions.txt).
- Das ist eine Vorführung des Kanals mit einfachen Formen. Figuren, Mimik oder eine ganze
  Folge sind damit nicht gezeigt.

## Der Umbau

- Patch: `patches/ai-first.patch`, 9 Dateien, 903 neue Zeilen, für den Blender-Stand
  `60ca0525` (5.4 Alpha).
- Die Sperre sitzt im Fenster-Manager (C++, `WM_ai_first.hh`): Ereignisse von Eingabegeräten
  werden verworfen, bevor irgendein Werkzeug sie sieht. Kanal, Protokoll und Anzeige sind ein
  Python-Startmodul (`scripts/startup/bl_ai_first.py`). Es sperrt erst, wenn der Kanal läuft.
- Lokal gebaut (941 MB, nicht im Repo), Blender-Commit `d2a52039`. Das ist der
  volle Funktionsumfang der Entwicklerversion 5.4 Alpha mit Cycles, FFmpeg und Freestyle,
  gebaut auf einem Mac mit Apple-Chip. Windows und Linux sind nicht gebaut und nicht getestet.
- Die getestete App enthält zusätzlich einen Sculpt-Patch aus dem Repo `blenderlean4`
  (schnellere „Fake Neighbors“-Suche). Er hat mit AI-First nichts zu tun, der Patch hier lässt
  sich auch ohne ihn anwenden. Die App ersetzt nicht das installierte Blender.
- Der Patch ist nicht bei Blender eingereicht und von keinem Blender-Entwickler geprüft.

## Grenzen

- **Die Eingabesperre ist keine Sicherheitsgrenze.** Sie hält Menschen an Tastatur und Maus
  fern. Der Code der KI läuft mit allen Rechten im Blender-Prozess und könnte die Sperre
  umgehen. Wer das Token lesen kann, kann über den Kanal beliebigen Code als dieser Benutzer
  ausführen.
- **Öffnet die KI einen Dialog, kann ihn bei gesperrter Eingabe niemand anklicken.** Sie muss
  Befehle ohne Rückfrage aufrufen. Das ist bei Aufrufen aus Python der Normalfall.
- **Der Mauszeiger kann noch Schaltflächen hervorheben.** Blenders eigene Mausbewegungen
  tragen die Position des Zeigers. Auslösen lässt sich damit nichts, Klicks und Tasten
  bleiben gesperrt.
- **Kontrolle mitten in einem Werkzeug zurückgeben.** Wer ein Werkzeug gestartet hat, das auf
  Maus oder Tasten wartet, und dann die Kontrolle zurückgibt, lässt es ohne Eingabe hängen,
  bis wieder jemand die Kontrolle übernimmt.
- **Kein formaler Beweis.** Die Aussagen hier sind getestet, nicht bewiesen.

## Nachbauen

```sh
# Im Blender-Quelltext (Stand 60ca0525):
git apply patches/ai-first.patch
# bauen (hier: build_files/cmake/config/blender_release.cmake, WITH_ASSERT_RELEASE=OFF), dann:
B=/pfad/zu/Blender.app/Contents/MacOS/Blender
python3 test_ai_first.py "$B"            # alle Tests, öffnet mehrmals ein Fenster

"$B" &                                   # startet gesperrt
python3 client.py --ping                 # Zustand abfragen
python3 demo_anime.py /pfad/zur/ausgabe  # Demo bauen und rendern
"$B" --human-input                       # normales Blender mit offenem Kanal
```

## Lizenz

GPL-2.0-or-later, wie Blender. Der Patch ist eine Änderung an Blender.
