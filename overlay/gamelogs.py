"""Liest die Log-Dateien von Escape from Tarkov (nur lesen, von der Festplatte).

- Findet den Logs-Ordner automatisch (eigene Einstellung, BSG-Launcher-Registry, Steam-Bibliotheken,
  übliche Standardpfade auf allen Laufwerken).
- Wertet Quest-Ereignisse aus push-notifications_*.log aus:
    message.type 10 = angenommen, 11 = fehlgeschlagen, 12 = abgeschlossen,
    message.templateId = "<questId> <text>"
- Erkennt den Modus jeder Sitzung ("Session mode: Pve") und die geladene Karte
  ("scene preset path:maps/<karte>.bundle") aus application_*.log.
"""
from __future__ import annotations

import json
import os
import pathlib
import re
import string
import threading
import time
from typing import Callable

try:
    import winreg
except ImportError:  # pragma: no cover
    winreg = None

from .data import CACHE_DIR

MODES = {"pve": {"Pve"}, "regular": {"Regular", "PvpSeason"}}

RE_HEADER = re.compile(r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\.\d+\|")
RE_CHAT = re.compile(r"\|push-notifications\|Got notification \| ChatMessageReceived")
RE_MODE = re.compile(r"\|application\|Session mode: (\w+)")
RE_SCENE = re.compile(r"^(\S+ \S+)\|.*\|application\|scene preset path:(maps/\S+?\.bundle)")
RE_PROFILE = re.compile(r"\|application\|CompleteSelectedProfile ProfileId:([0-9a-f]{24})")

INDEX_FILE = CACHE_DIR / "logindex.json"
INDEX_VERSION = 2   # bei Änderungen am Parser erhöhen → alle Sitzungen werden neu gelesen


# ------------------------------------------------------------------ Ordner finden
def normalize_logs_dir(path: str | os.PathLike | None) -> pathlib.Path | None:
    """Akzeptiert Logs-Ordner, Spielordner oder einen einzelnen log_*-Ordner."""
    if not path:
        return None
    p = pathlib.Path(path)
    for cand in (p, p / "Logs", p / "build" / "Logs", p.parent):
        try:
            if cand.is_dir() and any(c.is_dir() and c.name.startswith("log_") for c in cand.iterdir()):
                return cand
        except OSError:
            continue
    return None


def _registry_install_dirs() -> list[str]:
    out = []
    if not winreg:
        return out
    roots = [
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
    ]
    for hive, key in roots:
        try:
            with winreg.OpenKey(hive, key) as k:
                for i in range(winreg.QueryInfoKey(k)[0]):
                    try:
                        with winreg.OpenKey(k, winreg.EnumKey(k, i)) as sub:
                            name = str(winreg.QueryValueEx(sub, "DisplayName")[0])
                            if "tarkov" not in name.lower():
                                continue
                            out.append(str(winreg.QueryValueEx(sub, "InstallLocation")[0]))
                    except OSError:
                        continue
        except OSError:
            continue
    return out


def _steam_libraries() -> list[str]:
    libs = []
    steam = None
    if winreg:
        for hive, key, val in [(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
                               (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath")]:
            try:
                with winreg.OpenKey(hive, key) as k:
                    steam = str(winreg.QueryValueEx(k, val)[0])
                    break
            except OSError:
                continue
    if steam:
        libs.append(steam)
        vdf = pathlib.Path(steam) / "steamapps" / "libraryfolders.vdf"
        try:
            for m in re.finditer(r'"path"\s+"([^"]+)"', vdf.read_text("utf-8", errors="replace")):
                libs.append(m.group(1).replace("\\\\", "\\"))
        except OSError:
            pass
    return libs


def candidate_dirs(custom: str | None = None) -> list[str]:
    cands: list[str] = []
    if custom:
        cands.append(custom)
    cands += _registry_install_dirs()
    for lib in _steam_libraries():
        cands.append(os.path.join(lib, "steamapps", "common", "Escape from Tarkov"))
    drives = [f"{d}:\\" for d in string.ascii_uppercase if os.path.exists(f"{d}:\\")]
    for d in drives:
        cands += [
            os.path.join(d, "Battlestate Games", "EFT"),
            os.path.join(d, "Battlestate Games", "Escape from Tarkov"),
            os.path.join(d, "SteamLibrary", "steamapps", "common", "Escape from Tarkov"),
            os.path.join(d, "Program Files (x86)", "Steam", "steamapps", "common", "Escape from Tarkov"),
            os.path.join(d, "Games", "Escape from Tarkov"),
        ]
    return list(dict.fromkeys(cands))


def find_logs_dir(custom: str | None = None) -> pathlib.Path | None:
    """Eigener Pfad hat Vorrang; sonst der gefundene Ordner mit den neuesten Logs."""
    if custom:
        p = normalize_logs_dir(custom)
        if p:
            return p
    best, best_t = None, 0.0
    for c in candidate_dirs():
        p = normalize_logs_dir(c)
        if not p:
            continue
        try:
            t = max(d.stat().st_mtime for d in p.iterdir() if d.name.startswith("log_"))
        except (OSError, ValueError):
            continue
        if t > best_t:
            best, best_t = p, t
    return best


# ------------------------------------------------------------------ Parsen
def _read(path: pathlib.Path) -> str:
    try:
        return path.read_text("utf-8", errors="replace")
    except OSError:
        return ""


def _in_raid(folder: pathlib.Path) -> bool:
    """Steckt die Sitzung dieses Ordners gerade in einem laufenden Raid?
    Reihenfolge im Output-Log (eine Datei, Position = Zeitfolge): liegt das letzte 'GameStarted'
    HINTER dem letzten 'ComebackToMainMenu' (= Rückkehr ins Menü), läuft der Raid noch."""
    gs = cb = -1
    try:
        for out in folder.glob("*output*.log"):
            txt = _read(out)
            gs = max(gs, txt.rfind("GameStarted"))
            cb = max(cb, txt.rfind("ComebackToMainMenu"))
    except OSError:
        return False
    return gs >= 0 and gs > cb


def parse_session(folder: pathlib.Path) -> dict:
    """Wertet eine Sitzung aus.

    Innerhalb einer Sitzung kann zwischen PvP und PvE (und damit zwischen Profilen) gewechselt werden.
    Deshalb wird eine Zeitleiste aus "Session mode: X" und "CompleteSelectedProfile ProfileId:Y" gebaut
    und jedem Ereignis der Modus/das Profil zugeordnet, das zu diesem Zeitpunkt aktiv war.

    Ergebnis: {mode (zuletzt aktiver Modus), selections:[[zeit, modus, profil]],
               events:[[dt, typ, questId, msgId, modus, profil]], scenes:[[zeit, scenePath, modus]]}
    """
    timeline = []   # (zeit, "mode"|"profile", wert)
    scenes_raw = []
    for f in sorted(folder.glob("*application*.log")):
        for line in _read(f).splitlines():
            m = RE_MODE.search(line)
            if m:
                timeline.append((line[:23], "mode", m.group(1)))
                continue
            m = RE_PROFILE.search(line)
            if m:
                timeline.append((line[:23], "profile", m.group(1)))
                continue
            m = RE_SCENE.match(line)
            if m:
                scenes_raw.append(line[:23])
                scenes_raw.append(m.group(2))
    timeline.sort()
    first_mode = next((v for _, k, v in timeline if k == "mode"), None)
    first_prof = next((v for _, k, v in timeline if k == "profile"), None)

    def state_at(ts: str) -> tuple[str | None, str | None]:
        mode, prof = first_mode, first_prof
        for t, k, v in timeline:
            if t > ts:
                break
            if k == "mode":
                mode = v
            else:
                prof = v
        return mode, prof

    selections = []
    cur_mode = first_mode
    for t, k, v in timeline:
        if k == "mode":
            cur_mode = v
        elif not selections or selections[-1][2] != v:
            selections.append([t, cur_mode, v])
    scenes = [[scenes_raw[i], scenes_raw[i + 1], state_at(scenes_raw[i])[0]] for i in range(0, len(scenes_raw), 2)]
    events = []
    for f in sorted(folder.glob("*push-notifications*.log")):
        lines = _read(f).splitlines()
        i = 0
        while i < len(lines):
            if RE_CHAT.search(lines[i]):
                j = i + 1
                while j < len(lines) and not RE_HEADER.match(lines[j]):
                    j += 1
                try:
                    msg = json.loads("\n".join(lines[i + 1:j])).get("message") or {}
                except ValueError:
                    msg = {}
                t = msg.get("type")
                tpl = str(msg.get("templateId") or "")
                qid = tpl.split(" ")[0]
                if t in (10, 11, 12) and re.fullmatch(r"[0-9a-f]{24}", qid):
                    mode, prof = state_at(lines[i][:23])
                    events.append([int(msg.get("dt") or 0), t, qid, msg.get("_id"), mode, prof])
                i = j
            else:
                i += 1
    last_mode = next((v for _, k, v in reversed(timeline) if k == "mode"), None)
    return {"mode": last_mode, "selections": selections, "events": events, "scenes": scenes}


def _folder_sig(folder: pathlib.Path) -> str:
    parts = []
    for pat in ("*application*.log", "*push-notifications*.log"):
        for f in sorted(folder.glob(pat)):
            try:
                st = f.stat()
                parts.append(f"{f.name}:{st.st_size}:{int(st.st_mtime)}")
            except OSError:
                pass
    return "|".join(parts)


def scan(logs_dir: pathlib.Path) -> list[dict]:
    """Alle Sitzungen parsen; unveränderte Ordner kommen aus dem Index-Cache."""
    try:
        index = json.loads(INDEX_FILE.read_text("utf-8"))
    except (OSError, ValueError):
        index = {}
    if index.get("_dir") != str(logs_dir) or index.get("_v") != INDEX_VERSION:
        index = {"_dir": str(logs_dir), "_v": INDEX_VERSION}
    sessions = []
    changed = False
    for folder in sorted((p for p in logs_dir.iterdir() if p.is_dir() and p.name.startswith("log_")),
                         key=lambda p: p.stat().st_mtime):
        sig = _folder_sig(folder)
        entry = index.get(folder.name)
        if not entry or entry.get("sig") != sig:
            entry = {"sig": sig, **parse_session(folder)}
            index[folder.name] = entry
            changed = True
        sessions.append({"name": folder.name, **entry})
    if changed:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        INDEX_FILE.write_text(json.dumps(index), "utf-8")
    return sessions


# ------------------------------------------------------------------ Abgleich
SYNC_VERSION = 2


def current_profile(sessions: list[dict], game_mode: str) -> str | None:
    """Das zuletzt im gewählten Modus ausgewählte Profil (= aktueller Charakter)."""
    modes = MODES.get(game_mode, {"Pve"})
    for s in reversed(sessions):
        for _t, mode, prof in reversed(s.get("selections") or []):
            if mode in modes:
                return prof
    return None


def apply_events(progress: dict, sessions: list[dict], game_mode: str, requires: dict[str, list[str]],
                 full: bool = False, profile: str | None = None) -> dict:
    """Überträgt Quest-Ereignisse in progress["status"]. Gibt eine Zusammenfassung zurück.

    full=True: Status komplett neu aus den Logs ableiten; manuelle Änderungen (progress["manual"])
    werden danach wieder darübergelegt.
    """
    modes = MODES.get(game_mode, {"Pve"})
    sync = progress.setdefault("logSync", {})
    manual = progress.setdefault("manual", {})
    summary = {"done": [], "started": [], "failed": [], "events": 0, "reset": False}

    profile = profile or current_profile(sessions, game_mode) or sync.get("profile")
    if sync.get("v") != SYNC_VERSION:
        full = True                       # älteres Abgleichverfahren → einmal komplett neu
    if profile and sync.get("profile") and sync["profile"] != profile:
        full = True                       # neuer Charakter (z. B. Profil-Reset) → alter Fortschritt gilt nicht
        manual.clear()
        summary["reset"] = True
    if full:
        progress["status"] = {}
    last = 0 if full else int(sync.get("lastDt") or 0)
    events = sorted((e for s in sessions for e in s["events"]
                     if len(e) >= 6 and e[4] in modes and (not profile or e[5] in (profile, None))),
                    key=lambda e: e[0])
    status = progress.setdefault("status", {})

    def mark_done(qid: str) -> None:
        stack = [qid]
        while stack:
            q = stack.pop()
            if q in requires and status.get(q) != "done":
                status[q] = "done"
                stack.extend(requires.get(q, []))

    newest = last
    for dt, typ, qid, *_rest in events:
        if dt <= last or qid not in requires:
            continue
        summary["events"] += 1
        newest = max(newest, dt)
        if typ == 12:
            if status.get(qid) != "done":
                summary["done"].append(qid)
            mark_done(qid)
        elif typ == 10:
            for r in requires.get(qid, []):   # angenommen ⇒ Vorgänger sind erledigt
                mark_done(r)
            if status.get(qid) != "done":
                status[qid] = "active"
                summary["started"].append(qid)
        elif typ == 11:
            if status.get(qid) == "active":
                del status[qid]
                summary["failed"].append(qid)
    if full:
        # Manuelle Änderungen des Nutzers wieder darüberlegen
        for qid, val in manual.items():
            if val == "done":
                mark_done(qid)
            elif val == "active":
                if status.get(qid) != "done":
                    status[qid] = "active"
            else:
                status.pop(qid, None)
    sync.update(lastDt=newest, at=int(time.time()), v=SYNC_VERSION, profile=profile)
    return summary


# ------------------------------------------------------------------ Live-Überwachung
class LogWatcher(threading.Thread):
    """Prüft alle paar Sekunden, ob sich die neueste Log-Sitzung geändert hat."""

    def __init__(self, get_dir: Callable[[], pathlib.Path | None],
                 on_change: Callable[[list[dict], dict], None], interval: float = 3.0,
                 on_raid_end: Callable[[], None] | None = None):
        super().__init__(daemon=True, name="logwatcher")
        self.get_dir = get_dir
        self.on_change = on_change
        self.on_raid_end = on_raid_end
        self.interval = interval
        self._halt = threading.Event()
        self._sig = None
        self._last_scene = None
        self._out_path = None
        self._out_pos = 0

    def run(self) -> None:
        while not self._halt.wait(self.interval):
            try:
                self.poll()
            except Exception as e:  # noqa: BLE001
                print("LogWatcher:", e)

    def poll(self) -> None:
        d = self.get_dir()
        if not d:
            return
        # Nach Änderungszeit sortieren, NICHT nach Name: Tarkov füllt die Stunde nicht mit 0 auf
        # ("9-04-07" vs "20-39-02"), d. h. eine Namenssortierung wählt sonst den falschen (älteren) Ordner.
        folders = sorted((p for p in d.iterdir() if p.is_dir() and p.name.startswith("log_")),
                         key=lambda p: p.stat().st_mtime)
        if not folders:
            return
        newest = folders[-1]
        self._check_raid_end(newest)   # jeden Takt (leichtgewichtig, nur neue Bytes des Output-Logs)
        sig = newest.name + _folder_sig(newest)
        if sig == self._sig:
            return
        first = self._sig is None
        self._sig = sig
        session = {"name": newest.name, **parse_session(newest)}
        scene = session["scenes"][-1] if session["scenes"] else None
        info = {"mode": scene[2] if scene and len(scene) > 2 else session["mode"], "scene": None}
        if scene and scene != self._last_scene:
            # Beim Start normalerweise NICHT auf eine (evtl. alte) Karte springen – AUSSER man steckt
            # gerade in einem laufenden Raid (Overlay wurde erst im Raid gestartet).
            if not first or _in_raid(newest):
                info["scene"] = scene[1]
            self._last_scene = scene
        self.on_change([session], info)

    def _check_raid_end(self, folder: pathlib.Path) -> None:
        """Erkennt die Rückkehr ins Hauptmenü (= Raid-Ende) anhand von 'ComebackToMainMenu'
        im Unity-Output-Log – inkrementell, es werden nur die neu angehängten Bytes gelesen."""
        if not self.on_raid_end:
            return
        try:
            outs = sorted(folder.glob("*output*.log"), key=lambda p: p.stat().st_mtime)
            if not outs:
                return
            f = outs[-1]
            size = f.stat().st_size
            if str(f) != self._out_path:          # neue Sitzung/Datei → ab jetzt beobachten (Historie ignorieren)
                self._out_path = str(f)
                self._out_pos = size
                return
            if size <= self._out_pos:
                self._out_pos = min(self._out_pos, size)   # Datei gekürzt/rotiert
                return
            with open(f, "r", encoding="utf-8", errors="replace") as fh:
                fh.seek(self._out_pos)
                chunk = fh.read()
            self._out_pos = size
            if "ComebackToMainMenu" in chunk:
                self.on_raid_end()
        except OSError:
            pass

    def stop(self) -> None:
        self._halt.set()
