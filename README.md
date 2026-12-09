# Tarkov Map Overlay

**© 2026 by MrBurns1337** · [Deutsch](#deutsch) · [English](#english)

<a id="deutsch"></a>

## Deutsch

Ein kleines, immer sichtbares Overlay mit Karten, Extracts und Quest-Tracker für Escape from Tarkov –
**PvE und PvP**, Oberfläche **Deutsch/Englisch**, Spieldaten in 16 Sprachen.

**Ohne Eingriff ins Spiel:** eigenständiges Fenster; kein Lesen des Spielspeichers, keine Änderung von
Spieldateien, nichts wird injiziert. Daten von [tarkov.dev](https://tarkov.dev)
(erzeugt vom [tarkov-data-manager](https://github.com/the-hideout/tarkov-data-manager)); der Quest-Fortschritt
wird optional aus den **Log-Dateien** des Spiels gelesen (nur lesen).

### Start

Es gibt zwei Formen:
- **Ordner / ZIP** (empfohlen): `TarkovMapOverlay-x.y.z.zip` **entpacken** (kompletter Ordner, nicht nur die
  Exe) und darin `TarkovMapOverlay.exe` starten.
- **Einzeldatei** (bequem): nur `TarkovMapOverlay.exe` – eine einzige Datei. Bequemer weiterzugeben, aber
  Virenscanner melden sie häufiger fälschlich (sie entpackt sich beim Start selbst). Siehe „Virenscanner-
  Fehlalarm“ unten. Gebaut mit `build.bat onefile`.

Keine Installation, kein Python nötig. Beim ersten Start öffnet sich eine kurze Einrichtung (Sprache, Spielmodus).

Voraussetzungen: Windows 10/11, die **Microsoft Edge WebView2-Laufzeit** (auf aktuellen Systemen vorhanden;
fehlt sie, zeigt das Overlay beim Start einen Hinweis mit Download-Link) und Tarkov im Modus
**Randloses Fenster**.

#### Weitergeben / auf anderen PCs nutzen

Immer die **ganze ZIP** bzw. den **ganzen Ordner** weitergeben, nicht nur die `.exe` – die Exe braucht den
`_internal`-Ordner daneben.

**Windows SmartScreen** (blauer Hinweis beim ersten Start): „Weitere Informationen“ → „Trotzdem ausführen“.

**Virenscanner-Fehlalarm:** Programme, die ohne Installation laufen, werden von manchen Scannern
fälschlich gemeldet (ein sogenannter „false positive“). Das Overlay enthält keine Schadsoftware. Falls der
Scanner die Exe blockiert oder löscht:
- **Windows Defender:** Windows-Sicherheit → „Viren- & Bedrohungsschutz“ → „Schutzverlauf“ → den Eintrag
  öffnen → „Aktionen“ → **Zulassen**. Dann die ZIP erneut entpacken. Dauerhaft freigeben über
  „Einstellungen für Viren- & Bedrohungsschutz verwalten“ → „Ausschlüsse“ → Ordner hinzufügen.
- Sauber umgehen lässt sich das nur mit einem gekauften Code-Signing-Zertifikat (siehe „Selbst bauen“).

### Bedienung

| Hotkey (änderbar unter ⚙) | Funktion |
|---|---|
| `F7` | Seitenleiste (Quests / Items / Loot / Einstellungen) |
| `F8` | Overlay ein/aus (ohne dem Spiel den Fokus zu nehmen) |
| `F9` | Durchklick-Modus: Maus geht durchs Overlay ins Spiel |
| `Strg+F8` / `Strg+F9` | Deckkraft − / + |

**Karte:** PMC / Scav / Beide / Transit / Questziele, Namen, Ebenen, Satellit. Verschieben am
Titel, Größe über den Griff unten rechts.

**Quests:**
- **☑ Häkchen** = erledigt. Abhaken setzt auch alle Vorgänger auf erledigt.
- **★ Stern** = angenommen / verfolgt. Nur diese Quests zeigen ihre Ziele lila auf der Karte;
  **⌖** neben einem Ziel springt zur Karte und Stelle.
- **Zwischenschritte abhaken:** Quest aufklappen, einzelne Ziele mit der Checkbox abhaken – abgehakte
  Schritte verschwinden von der Karte. Erneutes Klicken blendet sie wieder ein.
- Filter: Angenommen / Verfügbar / Alle offenen / Erledigt / Alle, Händler, Level, „Diese Karte“.
- **Items:** Summe der abzugebenden Items für angenommene bzw. alle offenen Quests (mit FiR).

#### Loot – Item-Fundorte

Im Tab **Loot** lässt sich **jedes Item des Spiels** suchen (voller Katalog). Items, die frei herumliegend
(„Loose Loot“) vorkommen, zeigen bei Auswahl ihre Spawn-Punkte als **goldene Punkte** auf der Karte; die
Auswahl nennt die Zahl der Fundorte auf der aktuellen Karte, und liegt das Item dort nicht, wechselt das
Overlay zur Karte mit den meisten Fundorten. Items ohne bekannten Fundort erscheinen trotzdem in der Liste
(mit dem Hinweis „kein Fundort“). Filter: „Nur diese Karte“ und „Nur mit Fundort“. Grundlage sind die
Loot-Daten von tarkov.dev; es sind mögliche Spawn-Punkte, nicht garantierte.

#### Eigene Position

Im Raid einen **Screenshot** machen (Standardtaste **Druck**). Tarkov speichert Position und Blickrichtung im
Dateinamen (`Dokumente\Escape From Tarkov\Screenshots`), das Overlay zeigt dich sofort als **blauen Pfeil** und
zentriert die Karte. Aus der Höhe im Screenshot erkennt das Overlay zudem die **Ebene (Stockwerk)** und
schaltet automatisch auf das passende Geschoss um (z. B. Untergeschoss, 2. Stock) – dort wo tarkov.dev
Ebenen liefert. Es wird nur der Dateiname gelesen. Unter ⚙ einstellbar: an/aus, Karte zentrieren,
Screenshot danach automatisch löschen, anderer Ordner. Eine echte Live-Position ohne Tastendruck gibt es
bewusst nicht – das ginge nur über den Spielspeicher (Cheat, Bann-Gefahr).

**Automatische Aktualisierung (optional, aus):** Unter ⚙ lässt sich „Standort automatisch aktualisieren“
einschalten – das Overlay drückt dann in festem Abstand (Standard 10 s) selbst deine Screenshot-Taste
(einstellbar, z. B. `pageup`), nur während Tarkov im Vordergrund ist. Mit **F10** lässt es sich schnell
an-/ausschalten, und **am Raid-Ende** (Rückkehr ins Hauptmenü) schaltet es sich **automatisch wieder aus**.
**Achtung:** Das ist ein Eingabe-Makro; BattlEye kann so etwas als unerlaubt werten – Nutzung auf eigenes
Risiko. Ein größeres Intervall ist unauffälliger.

#### Abgleich mit den Spiel-Logs

- **Ordner wird automatisch gefunden** – BSG-Launcher (Registry), alle Steam-Bibliotheken, übliche Pfade auf
  allen Laufwerken. Sonst unter ⚙ den Logs-Ordner oder einfach den Spielordner wählen.
- Jedes Quest-Ereignis wird dem Modus und Profil zugeordnet, die in dem Moment aktiv waren – auch wenn
  innerhalb einer Sitzung zwischen PvP und PvE gewechselt wurde. Es zählt nur das **aktuelle Profil** des
  gewählten Modus; bei einem neuen Profil (z. B. Reset) wird der Fortschritt neu aufgebaut.
- Abgeschlossen → ☑ (inkl. Vorgänger). Angenommen → ★. Fehlgeschlagen → ★ entfernt.
- **Live** während des Spielens, mit kurzer Einblendung; **Karte autom.** wechselt beim Raid-Start die Karte.
- Eigene Änderungen (☑/★ von Hand) bleiben auch nach „⟳ Abgleichen“ erhalten.
- Grenze: Das Spiel bewahrt nur einen Teil der Logs auf; ältere Abschlüsse werden nur über Nachfolger erkannt.

### Daten

`%LOCALAPPDATA%\TarkovMapOverlay\`: `settings.json`, `progress_pve.json` / `progress_regular.json`,
`cache\`, `error.log` (nur bei Startproblemen).

### Selbst bauen

`build.bat` (Python 3.10+) erzeugt:
- `dist\TarkovMapOverlay\` – den fertigen Programmordner (Exe + `_internal`),
- `dist\TarkovMapOverlay-x.y.z.zip` – die Datei zum Weitergeben.

Es ist ein **Ordner-Build** (`--onedir`), kein Einzeldatei-Build. Dadurch gibt es keinen Selbstentpacker,
und Virenscanner melden deutlich seltener einen Fehlalarm. Den Quellordner an einen kurzen Pfad legen.

**Signieren (optional):** Ohne Zertifikat wird **nicht** signiert – ein selbstsigniertes Zertifikat hilft auf
fremden PCs ohnehin nicht. Gegen SmartScreen und Fehlalarme hilft nur ein **gekauftes** Code-Signing-Zertifikat
(z. B. Certum Open Source, ca. 30–70 €/Jahr). Dann vor `build.bat`:
- `set CODESIGN_PFX=C:\pfad\zertifikat.pfx` (Passwort wird abgefragt oder aus `CODESIGN_PFX_PASSWORD` gelesen), oder
- Zertifikat im Windows-Speicher und `set CODESIGN_SUBJECT=CN=DeinName`.

Prüfen: Rechtsklick auf die Exe → Eigenschaften → Digitale Signaturen.

### Lizenz

MIT – siehe [LICENSE](LICENSE).

---

<a id="english"></a>

## English

A small always-on-top overlay with maps, extracts and a quest tracker for Escape from Tarkov –
**PvE and PvP**, interface in **English/German**, game data in 16 languages.

**No game interaction:** a separate window; it does not read game memory, modify game files or inject
anything. Data from [tarkov.dev](https://tarkov.dev)
(generated by the [tarkov-data-manager](https://github.com/the-hideout/tarkov-data-manager)); quest progress
is optionally read from the game's **log files** (read-only).

### Getting started

There are two variants:
- **Folder / ZIP** (recommended): **unzip** `TarkovMapOverlay-x.y.z.zip` (the whole folder, not just the
  exe) and run `TarkovMapOverlay.exe` inside it.
- **Single file** (convenient): just `TarkovMapOverlay.exe`. Easier to share, but antivirus tools flag it
  more often by mistake (it unpacks itself on start). See "Antivirus false positives" below. Built with
  `build.bat onefile`.

No installation, no Python needed. The first start opens a short setup (language, game mode).

Requirements: Windows 10/11, the **Microsoft Edge WebView2 runtime** (present on current systems; if it is
missing, the overlay shows a hint with a download link on start) and Tarkov in **Borderless** window mode.

#### Sharing / using it on other PCs

Always share the **whole ZIP** or the **whole folder**, not just the `.exe` – the exe needs the
`_internal` folder next to it.

**Windows SmartScreen** (blue warning on first start): "More info" → "Run anyway".

**Antivirus false positives:** some scanners wrongly flag programs that run without an installer. The
overlay contains no malware. If your scanner blocks or deletes the exe:
- **Windows Defender:** Windows Security → "Virus & threat protection" → "Protection history" → open the
  entry → "Actions" → **Allow**. Then unzip again. To allow it permanently: "Manage virus & threat
  protection settings" → "Exclusions" → add the folder.
- The only clean fix is a purchased code-signing certificate (see "Building it yourself").

### Usage

| Hotkey (change under ⚙) | Function |
|---|---|
| `F7` | Side panel (Quests / Items / Loot / Settings) |
| `F8` | Show/hide the overlay (without taking focus from the game) |
| `F9` | Click-through mode: the mouse passes through the overlay into the game |
| `Ctrl+F8` / `Ctrl+F9` | Opacity − / + |

**Map:** PMC / Scav / Both / Transit / quest objectives, labels, levels, satellite. Move it by the title
bar, resize it with the handle in the bottom-right corner.

**Quests:**
- **☑ Checkmark** = completed. Checking a quest also completes all of its prerequisites.
- **★ Star** = accepted / tracked. Only these quests show their objectives in purple on the map;
  **⌖** next to an objective jumps to that map and spot.
- **Checking off sub-steps:** expand a quest and tick individual objectives – ticked steps disappear from
  the map. Clicking again shows them again.
- Filters: Accepted / Available / All open / Completed / All, trader, level, "This map".
- **Items:** total of items to hand in for accepted or all open quests (with FiR).

#### Loot – item locations

The **Loot** tab lets you search **every item in the game** (full catalog). Items that appear as loose loot
show their spawn points as **gold dots** on the map when selected; the selection shows how many spots exist
on the current map, and if the item doesn't spawn there, the overlay switches to the map with the most
spots. Items without a known location still appear in the list (marked "no location"). Filters: "This map
only" and "Only with location". Based on tarkov.dev loot data; these are possible spawn points, not
guaranteed ones.

#### Your own position

Take a **screenshot** in raid (default key **Print Screen**). Tarkov stores your position and facing
direction in the file name (`Documents\Escape From Tarkov\Screenshots`); the overlay instantly shows you as
a **blue arrow** and centers the map. From the height in the screenshot it also detects the **level
(floor)** and switches to the matching floor automatically (e.g. basement, 2nd floor) – wherever tarkov.dev
provides levels. Only the file name is read. Configurable under ⚙: on/off, center map, delete the
screenshot afterwards, other folder. There is deliberately no true live position without a key press – that
would require reading game memory (cheating, ban risk).

**Automatic updates (optional, off by default):** under ⚙ you can enable "Update position automatically" –
the overlay then presses your screenshot key itself at a fixed interval (default 10 s; key configurable,
e.g. `pageup`), only while Tarkov is in the foreground. **F10** toggles it quickly, and it **turns itself
off automatically at the end of a raid** (back in the main menu).
**Warning:** this is an input macro; BattlEye may consider it disallowed – use at your own risk. A longer
interval is less conspicuous.

#### Syncing with the game logs

- **The folder is found automatically** – BSG launcher (registry), all Steam libraries, common paths on
  all drives. Otherwise pick the logs folder or simply the game folder under ⚙.
- Every quest event is attributed to the mode and profile that were active at that moment – even if you
  switched between PvP and PvE within one session. Only the **current profile** of the selected mode
  counts; with a new profile (e.g. after a wipe/reset) progress is rebuilt.
- Completed → ☑ (including prerequisites). Accepted → ★. Failed → ★ removed.
- **Live** while you play, with a short notification; **Auto map** switches the map when a raid starts.
- Your own changes (☑/★ by hand) are kept even after "⟳ Sync".
- Limitation: the game keeps only part of its logs; older completions are only detected through follow-up
  quests.

### Data

`%LOCALAPPDATA%\TarkovMapOverlay\`: `settings.json`, `progress_pve.json` / `progress_regular.json`,
`cache\`, `error.log` (only on startup problems).

### Building it yourself

`build.bat` (Python 3.10+) produces:
- `dist\TarkovMapOverlay\` – the finished program folder (exe + `_internal`),
- `dist\TarkovMapOverlay-x.y.z.zip` – the file to share.

It is a **folder build** (`--onedir`), not a single-file build. That means there is no self-extractor, and
antivirus tools raise false positives far less often. Keep the source folder at a short path.

**Signing (optional):** without a certificate nothing is signed – a self-signed certificate doesn't help on
other PCs anyway. Only a **purchased** code-signing certificate helps against SmartScreen and false positives
(e.g. Certum Open Source, about €30–70/year). Then, before `build.bat`:
- `set CODESIGN_PFX=C:\path\certificate.pfx` (the password is prompted for or read from `CODESIGN_PFX_PASSWORD`), or
- a certificate in the Windows store and `set CODESIGN_SUBJECT=CN=YourName`.

To check: right-click the exe → Properties → Digital Signatures.

### License

MIT – see [LICENSE](LICENSE).
