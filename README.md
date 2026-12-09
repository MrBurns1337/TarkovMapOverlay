# Tarkov Map Overlay

**© 2026 by Bil0X** · *[English below](#english)*

Ein kleines, immer sichtbares Overlay mit Karten, Extracts und Quest-Tracker für Escape from Tarkov –
**PvE und PvP**, Oberfläche **Deutsch/Englisch**, Spieldaten in 16 Sprachen.

**Ohne Eingriff ins Spiel:** eigenständiges Fenster; kein Lesen des Spielspeichers, keine Änderung von
Spieldateien, nichts wird injiziert. Daten von [tarkov.dev](https://tarkov.dev)
(erzeugt vom [tarkov-data-manager](https://github.com/the-hideout/tarkov-data-manager)); der Quest-Fortschritt
wird optional aus den **Log-Dateien** des Spiels gelesen (nur lesen).

## Start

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

### Weitergeben / auf anderen PCs nutzen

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

## Bedienung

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

### Loot – Item-Fundorte

Im Tab **Loot** lässt sich **jedes Item des Spiels** suchen (voller Katalog). Items, die frei herumliegend
(„Loose Loot“) vorkommen, zeigen bei Auswahl ihre Spawn-Punkte als **goldene Punkte** auf der Karte; die
Auswahl nennt die Zahl der Fundorte auf der aktuellen Karte, und liegt das Item dort nicht, wechselt das
Overlay zur Karte mit den meisten Fundorten. Items ohne bekannten Fundort erscheinen trotzdem in der Liste
(mit dem Hinweis „kein Fundort“). Filter: „Nur diese Karte“ und „Nur mit Fundort“. Grundlage sind die
Loot-Daten von tarkov.dev; es sind mögliche Spawn-Punkte, nicht garantierte.

### Eigene Position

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

### Abgleich mit den Spiel-Logs

- **Ordner wird automatisch gefunden** – BSG-Launcher (Registry), alle Steam-Bibliotheken, übliche Pfade auf
  allen Laufwerken. Sonst unter ⚙ den Logs-Ordner oder einfach den Spielordner wählen.
- Jedes Quest-Ereignis wird dem Modus und Profil zugeordnet, die in dem Moment aktiv waren – auch wenn
  innerhalb einer Sitzung zwischen PvP und PvE gewechselt wurde. Es zählt nur das **aktuelle Profil** des
  gewählten Modus; bei einem neuen Profil (z. B. Reset) wird der Fortschritt neu aufgebaut.
- Abgeschlossen → ☑ (inkl. Vorgänger). Angenommen → ★. Fehlgeschlagen → ★ entfernt.
- **Live** während des Spielens, mit kurzer Einblendung; **Karte autom.** wechselt beim Raid-Start die Karte.
- Eigene Änderungen (☑/★ von Hand) bleiben auch nach „⟳ Abgleichen“ erhalten.
- Grenze: Das Spiel bewahrt nur einen Teil der Logs auf; ältere Abschlüsse werden nur über Nachfolger erkannt.

## Daten

`%LOCALAPPDATA%\TarkovMapOverlay\`: `settings.json`, `progress_pve.json` / `progress_regular.json`,
`cache\`, `error.log` (nur bei Startproblemen).

## Selbst bauen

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

---

## English

**© 2026 by Bil0X**

A small always-on-top overlay with maps, extracts and a quest tracker for Escape from Tarkov – **PvE and PvP**,
interface in **English/German**, game data in 16 languages.

**No game interaction:** a separate window; it does not read game memory, modify game files or inject anything.
Data from [tarkov.dev](https://tarkov.dev); quest progress is optionally read from the game's **log files** (read-only).

**Start:** unzip `TarkovMapOverlay-x.y.z.zip` (the whole folder, not just the exe – the exe needs the
`_internal` folder next to it) and run `TarkovMapOverlay.exe`. No install, no Python. The first start shows a
short setup (language, game mode). Requires Windows 10/11, the **Microsoft Edge WebView2 runtime** (present on
current systems; if missing, the app shows a hint with a download link) and Tarkov in **Borderless** window mode.

**Sharing / other PCs:** the exe is unsigned, so SmartScreen may warn ("More info → Run anyway"), and some
antivirus tools false-positive on installer-free apps. It contains no malware. In Windows Defender, allow it via
Security → Virus & threat protection → Protection history → the entry → Actions → **Allow**, then unzip again.
A clean fix needs a purchased code-signing certificate.

**Hotkeys** (change them under ⚙): `F7` side panel, `F8` show/hide, `F9` click-through, `Ctrl+F8`/`Ctrl+F9` opacity.

**Quests:** ☑ = completed (also completes prerequisites), ★ = accepted/tracked – only these show objectives on the
map. The **logs folder is detected automatically** (BSG launcher, all Steam libraries, common paths); otherwise pick
the logs folder or the game folder under ⚙. Events are attributed to the mode and profile active at that moment,
only the current profile counts, updates happen live while you play, and the map switches automatically when a raid
loads. Manual changes survive a full "⟳ Sync".
