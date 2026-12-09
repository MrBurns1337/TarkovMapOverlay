"""Einstellungen und Quest-Fortschritt in %LOCALAPPDATA%\\TarkovMapOverlay\\."""
from __future__ import annotations

import copy
import ctypes
import json

from .data import APP_DIR

SETTINGS_FILE = APP_DIR / "settings.json"

# Sprachen, in denen tarkov.dev Spieldaten anbietet
DATA_LANGS = ["en", "de", "ru", "fr", "es", "it", "pl", "cs", "hu", "tr", "sk", "ro", "pt", "ja", "ko", "zh"]
UI_LANGS = ["de", "en"]
GAME_MODES = ["pve", "regular"]

DEFAULTS = {
    "firstRun": True,
    "uiLang": None,          # None → aus der Windows-Sprache ermitteln
    "mode": "pve",
    "lang": None,            # Sprache der Spieldaten; None → wie uiLang
    "map": "customs",
    "opacity": 0.9,
    "filters": {"pmc": True, "scav": False, "shared": True, "transit": True, "labels": True, "quests": True,
                "floorSep": False},
    "showList": False,
    "satellite": False,
    "autoShow": False,       # Overlay bei Raid-Start automatisch einblenden, im Menü ausblenden
    "logs": {"path": "", "sync": True, "autoMap": True},
    "position": {"enabled": True, "delete": False, "path": "", "follow": True,
                 "autoShot": False, "autoStart": False, "autoShotSec": 10, "key": "pageup",
                 "holdKey": "f"},
    "panel": {"open": False, "width": 340, "tab": "quests", "filter": "active",
              "trader": "", "onlyMap": False, "questMarkers": True},
    "window": {"x": None, "y": None, "width": 560, "height": 620},
    "hotkeys": {
        "toggle_visible": "F8",
        "click_through": "F9",
        "opacity_down": "ctrl+F8",
        "opacity_up": "ctrl+F9",
        "toggle_panel": "F7",
        "toggle_autoshot": "F10",
    },
}


def windows_lang() -> str:
    """'de' bei deutscher Windows-Oberfläche, sonst 'en'."""
    try:
        lid = ctypes.windll.kernel32.GetUserDefaultUILanguage()
        return "de" if (lid & 0x3FF) == 0x07 else "en"
    except Exception:  # noqa: BLE001
        return "en"


def _merge(base: dict, extra: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (extra or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def load() -> dict:
    try:
        s = _merge(DEFAULTS, json.loads(SETTINGS_FILE.read_text("utf-8-sig")))
        s.setdefault("firstRun", False)
        if SETTINGS_FILE.exists() and "firstRun" not in json.loads(SETTINGS_FILE.read_text("utf-8-sig")):
            s["firstRun"] = False     # Einstellungen aus älterer Version → kein Willkommensbildschirm
    except (OSError, ValueError):
        s = copy.deepcopy(DEFAULTS)
    if s.get("uiLang") not in UI_LANGS:
        s["uiLang"] = windows_lang()
    if s.get("lang") not in DATA_LANGS:
        s["lang"] = s["uiLang"]
    if s.get("mode") not in GAME_MODES:
        s["mode"] = "pve"
    return s


def save(settings: dict) -> None:
    APP_DIR.mkdir(parents=True, exist_ok=True)
    tmp = SETTINGS_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(settings, indent=2, ensure_ascii=False), "utf-8")
    tmp.replace(SETTINGS_FILE)


def progress_file(mode: str):
    return APP_DIR / f"progress_{mode}.json"


def load_progress(mode: str = "pve") -> dict:
    """Quest-Fortschritt je Spielmodus (PvE und PvP getrennt):
    {"status": {taskId: "active"|"done"}, "manual": {taskId: status|None}, "level": int, "faction": str}"""
    path = progress_file(mode)
    old = APP_DIR / "progress.json"          # Datei aus älterer Version übernehmen
    if mode == "pve" and not path.exists() and old.exists():
        try:
            old.replace(path)
        except OSError:
            pass
    try:
        p = json.loads(path.read_text("utf-8-sig"))
    except (OSError, ValueError):
        p = {}
    p.setdefault("status", {})
    p.setdefault("manual", {})
    p.setdefault("obj", {})
    p.setdefault("level", 1)
    p.setdefault("faction", "Any")
    return p


def save_progress(progress: dict, mode: str = "pve") -> None:
    APP_DIR.mkdir(parents=True, exist_ok=True)
    path = progress_file(mode)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(progress, indent=1, ensure_ascii=False), "utf-8")
    tmp.replace(path)


def hideout_file(mode: str):
    return APP_DIR / f"hideout_{mode}.json"


def load_hideout(mode: str = "pve") -> dict:
    """Hideout-Fortschritt je Modus: {"built": {stationId: ausgebaute Stufe}}."""
    try:
        p = json.loads(hideout_file(mode).read_text("utf-8-sig"))
    except (OSError, ValueError):
        p = {}
    p.setdefault("built", {})
    return p


def save_hideout(progress: dict, mode: str = "pve") -> None:
    APP_DIR.mkdir(parents=True, exist_ok=True)
    path = hideout_file(mode)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(progress, indent=1, ensure_ascii=False), "utf-8")
    tmp.replace(path)


def update(settings: dict, partial: dict) -> dict:
    merged = _merge(settings, partial)
    settings.clear()
    settings.update(merged)
    return settings
