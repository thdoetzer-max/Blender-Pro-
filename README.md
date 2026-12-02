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
python3 client.py ping
python3 client.py run -l "Würfel anlegen" -c "add('cube', flat('Rot', '#e8463a'), 'Kiste')"
```

`client.py` ist das Werkzeug der KI. Ein Aufruf ist ein Schritt:

| Befehl | Was er tut |
|---|---|
| `ping` | Zustand von Blender |
| `help` | Kurzreferenz der Hilfsfunktionen für `run` |
| `run -l TEXT -c CODE` | Python-Code in Blender ausführen, auch aus Datei oder Standardeingabe |
| `scene` | kurze Zusammenfassung der Szene |
| `look DATEI` | kleines Bild eines Einzelbilds, für die KI zum Ansehen |
| `shot DATEI` | Foto des Blender-Fensters, so wie Menschen es sehen |
| `render ORDNER` | alle Bilder rendern |
| `video ORDNER DATEI` | Bilder in Blender zu einem H.264-Video schneiden |
| `sheet ORDNER DATEI` | acht Bilder der Animation in einem kleinen Bild |
| `check [ORDNER] [--video DATEI]` | Qualitätsprüfung, siehe unten |
| `save DATEI`, `log DATEI` | Blend-Datei speichern, Protokoll in eine Datei schreiben |
| `stats` | was die Sitzung die KI bisher gekostet hat |

## Was Menschen sehen

- Die Beschriftung jedes Schritts erscheint im Viewport, während er läuft und danach.
- Jeder Schritt steht mit Uhrzeit, Dauer und vollständigem Code in einer Logdatei
  (`~/.blender-ai-first/log-….jsonl`).
- Dieselbe Liste liegt als Text „AI First Log“ in der Blend-Datei.
- Jeder Schritt ist ein Undo-Schritt. Wer die Kontrolle übernimmt, kann die Schritte der KI
  einzeln zurücknehmen.

## Wenig Tokens

Eine KI zahlt für jedes Zeichen, das sie schreibt oder liest, und für jedes Bild, das sie
ansieht. Der Client ist so gebaut, dass davon wenig anfällt:

| Maßnahme | Wirkung |
|---|---|
| Hilfsfunktionen in `kit.py` (Toon-Material, Tuschelinie, Formen, Licht, Kamera, Keyframes). Der Client lädt sie einmal in Blender. | Die KI schreibt sie nicht in jeder Sitzung neu. Preis: die Kurzreferenz, 1.670 Zeichen, einmal pro Sitzung zu lesen. |
| Schleifen laufen im Client (`render`) | ein Befehl statt einer Anfrage pro Bild. In Blender bleibt jedes Bild ein eigener, sichtbarer Schritt. |
| Der Client löst Dateinamen auf | kurze Namen statt langer Pfade im Code |
| Kurze Antworten | kein Text bei Erfolg, Ergebnis als kompaktes JSON, lange Ausgabe auf 1.500 Zeichen gekürzt, Fehlermeldungen nur mit den Zeilen der KI |
| `scene` | gleichnamige Objekte stehen in einer Zeile: 952 Zeichen für die 195 Objekte der Demo |
| `look` und `sheet` | ein Bild mit 480 × 270 Pixeln statt 1280 × 720, acht Bilder der Animation in einem |
| `log` | das Protokoll geht direkt in eine Datei und nicht durch die KI |
| `stats` | zählt Befehle, Zeichen und Pixel der Sitzung mit |

Gemessen an der Demo mit derselben Szene: Alle 72 Bilder waren Bit für Bit gleich wie
vorher. Erst danach kam die Korrektur der Tuschelinie dazu (siehe Demo). Sie ändert die
Bilder, an den Befehlen der KI und an den Zahlen hier ändert sie nichts.

| | vorher | nachher |
|---|---|---|
| Befehle der KI | 94 | 28 |
| Zeichen geschrieben | 32.614 | 6.299 |
| Zeichen gelesen | 3.552 | 2.804 |
| davon Bauen der Szene (14 Schritte) | 11.422 | 5.735 |
| davon Rendern der 72 Bilder | 18.990 in 72 Befehlen | 31 in einem Befehl |
| Bilder angesehen | keines | 2 (590.400 Pixel) |
| Qualitätsprüfung | keine | läuft mit und besteht |

Was diese Zahlen nicht sagen:

- Gezählt sind Zeichen und nicht Tokens. Wie viele Tokens daraus werden, hängt vom Modell ab
  und ist hier nicht gemessen.
- Die „KI“ der Demo ist ein Skript. Ein Sprachmodell braucht zusätzlich Tokens zum Nachdenken
  und für Fehlversuche. Das ist hier nicht gemessen.
- „Vorher“ zählt Code und Beschriftung jeder Anfrage, „nachher“ die ganze Befehlszeile. Etwa
  die Hälfte der 18.990 Zeichen beim Rendern war der lange Ausgabepfad, der in jeder der 72
  Anfragen stand. Mit einem kurzen Pfad wäre der Abstand kleiner.
- Vorher sah das Skript kein einziges Bild an. Nachher sind es zwei kleine. Nach Anthropics
  Faustregel (etwa ein Token je 28 × 28 Pixel) sind das rund 750 Tokens. Ein Einzelbild und
  acht Bilder der Animation in voller Größe wären nach derselben Rechnung rund 10.600.
- Die Hilfsfunktionen sparen nur dort, wo sie passen. Für einen anderen Stil schreibt die KI
  eigenen Code, so wie im Test die Studio-Szene.

## Qualitätsprüfung

`client.py check` prüft die Szene, die gerenderten Bilder und das Video. Ist alles in Ordnung,
kommt kein Text zurück. Fehler (E) sind Mängel in jedem Stil und geben Exit-Code 1. Hinweise
(W) hängen vom Stil ab und geben Exit-Code 0: Eine Nachtszene ist dunkel, ein Schnitt ist ein
Sprung.

| | Name | Was gefunden wird |
|---|---|---|
| E | `no-camera` | keine Kamera in der Szene |
| E | `nothing-in-view` | die Kamera sieht im ersten, mittleren und letzten Bild kein Objekt |
| E | `no-material` | ein Objekt im Bild hat kein Material (rendert grau) |
| E | `missing-image` | eine Bilddatei einer Textur fehlt |
| E | `missing-frames` | Bilder fehlen, in der Mitte oder am Ende |
| E | `wrong-size` | Bilder haben nicht die eingestellte Größe |
| E | `black-frame` | schwarze Bilder |
| E | `single-color` | Bilder aus einer einzigen Farbe |
| E | `video-missing`, `video-unreadable` | kein Video oder keine lesbare Videodatei |
| E | `video-frames`, `video-rate`, `video-size` | Video hat andere Bildzahl, Bildrate oder Größe als die Bilder |
| E | `video-content` | Video zeigt am Anfang, in der Mitte oder am Ende etwas anderes als die Bilder |
| W | `default-names` | drei oder mehr Objekte heißen noch „Cube.001“ |
| W | `tone-mapped` | die Farbumsetzung verändert die gewählten Farben flacher Materialien |
| W | `dark`, `blown-out`, `low-contrast` | sehr dunkel, große rein weiße Flächen, kaum Kontrast |
| W | `jump` | das Bild springt von einem Bild zum nächsten |
| W | `no-motion` | alle Bilder zeigen dasselbe (kann auch ein Standbild mit Absicht sein) |
| W | `missing-texture` | das Pink einer fehlenden Textur oder eines kaputten Shaders im Bild (kann auch eine gewollte Farbe sein) |

**Die Prüfung findet kaputte Ergebnisse und keine hässlichen.** Ob ein Bild gut aussieht, ob
eine Bewegung stimmt und ob eine Szene langweilt, erkennt sie nicht. Dafür ist `sheet` da:
ein Bild mit acht Bildern der Animation, zum Ansehen für einen Menschen.

Weitere Grenzen: Die Schwellen sind feste Werte, an zwei Stilen und der Demo erprobt. Bei
anderen Stilen können Hinweise falsch anschlagen. `nothing-in-view` rechnet mit dem Quader um
jedes Objekt, ein verdecktes Objekt gilt als sichtbar. `video-content` vergleicht drei Bilder
grob. Es findet ein falsches Video und keine kleinen Fehler der Kodierung.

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

`test_qc.py` prüft die Qualitätsprüfung und die sparsamen Befehle, 40 Punkte, alle bestehen:

- Zwei saubere Szenen in verschiedenem Stil bestehen ohne einen einzigen Fehler oder Hinweis:
  eine Toon-Szene und eine beleuchtete Studio-Szene mit Blenders üblicher Farbumsetzung.
- 22 absichtlich eingebaute Mängel werden gefunden, jeder unter seinem Namen, und jeder Name
  aus der Tabelle oben kommt dabei mindestens einmal vor. Sonst wird nichts gemeldet, außer
  wenn es zum Mangel gehört: Ein schwarzes Bild ist auch ein Sprung.
- Ein Objekt ohne Material hinter der Kamera ist kein Fehler.
- Die fehlende Textur ist echt gerendert, die Videos sind echte, von Blender geschnittene
  Videos. Die übrigen Bildmängel sind veränderte Kopien sauberer Bilder.
- Fehlermeldungen kommen gekürzt an, lange Ausgabe wird gekürzt, `scene`, `look`, `sheet` und
  `stats` liefern, was sie sollen.
- Ein Objekt mit Tuschelinie zeigt seine helle Farbe und seine Schattenfarbe. Im Stand vor
  der Korrektur schlägt dieser Punkt fehl (helle Farbe: 0 % des Bilds).
- Nennt die KI eigene Variablen wie Hilfsfunktionen (`col`, `key`, `camera`), laufen die
  übrigen Hilfsfunktionen und die Befehle des Clients weiter. Sie verliert nur die eine,
  die sie überschrieben hat, und kann sie zurückholen.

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

`demo_anime.py` ist die „KI“ in klein: ein Skript, das `client.py` so aufruft, wie eine KI es
täte. Es baut eine Szene im Toon-Stil (harte Schattenstufen, Tuschelinien), rendert 72 Bilder
und schneidet sie in Blender zu einem Video. Die Eingabe war dabei die ganze Zeit gesperrt.
Die Qualitätsprüfung läuft zweimal: vor dem Rendern für die Szene und am Ende für Bilder und
Video. Findet sie einen Fehler, bricht die Demo mit Exit-Code 1 ab.

![Bild 36 der Demo](demo/frame36.jpg)

- Ergebnis: [`demo/demo.mp4`](demo/demo.mp4), 3 s, 1280 × 720, 24 Bilder
  pro Sekunde, H.264, von Blender selbst geschrieben.
- 28 Befehle der KI, daraus 97 Schritte in Blender in 28 s. Die Liste steht in
  [`demo/actions.txt`](demo/actions.txt).
- Das ist eine Vorführung des Kanals mit einfachen Formen. Figuren, Mimik oder eine ganze
  Folge sind damit nicht gezeigt.
- Korrigiert: Die Tuschelinie ist eine zweite Hülle um das Objekt, und sie warf ihren
  Schatten auf das Objekt selbst. Alles mit Linie zeigte deshalb nur seine Schattenfarbe,
  die harten Schattenstufen fehlten. Die Qualitätsprüfung hat das nicht gemeldet, denn es
  war hässlich und nicht kaputt. Aufgefallen ist es an einem einzelnen Würfel.

Acht Bilder der Animation in einem (`client.py sheet`), zum Beurteilen durch einen Menschen:

![Übersicht über die Animation](demo/sheet.jpg)

## Mit Claude Code starten

`desktop/install.sh /pfad/zu/Blender.app` legt einen fertigen Ordner „Blender AI-First“ auf
den Schreibtisch: die App, den Client, die Anweisungen für Claude Code (`CLAUDE.md`) und
`Start.command`.

- Doppelklick auf `Start.command` startet das gesperrte Blender, fragt nach dem Modell
  (Fable, Opus, Sonnet, Haiku oder die Voreinstellung) und öffnet Claude Code in diesem
  Ordner. Danach sagt man Claude, was es bauen soll.
- In dem Ordner darf Claude Code `python3 client.py ...` und `./blender.sh` ohne Rückfrage
  ausführen und Dateien in `out/` schreiben (`.claude/settings.json`). Das ist Absicht und heißt: beliebiger Python-Code in
  diesem Blender ohne Nachfrage. Die Werkzeuge `mcp__blender__*`, die ein anderes, eigenes
  Blender steuern würden, sind dort gesperrt.
- Blender startet mit Werkseinstellungen. Die Einstellungen eines installierten Blender
  bleiben unberührt.
- Getestet ist der Starter bis zum Aufruf von `claude` und das Blender aus dem Ordner über
  den Client. Ein echtes Sprachmodell hat das Werkzeug noch nicht gesteuert.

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
python3 test_ai_first.py "$B"            # Tests der Sperre, öffnet mehrmals ein Fenster
python3 test_qc.py "$B"                  # Tests der Qualitätsprüfung und der Befehle

"$B" &                                   # startet gesperrt
python3 client.py ping                   # Zustand abfragen
python3 client.py help                   # Hilfsfunktionen für `run`
python3 demo_anime.py /pfad/zur/ausgabe  # Demo bauen, rendern und prüfen
"$B" --human-input                       # normales Blender mit offenem Kanal
```

## Lizenz

GPL-2.0-or-later, wie Blender. Der Patch ist eine Änderung an Blender.
