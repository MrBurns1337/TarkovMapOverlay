"""Tarkov Map Overlay â€“ externes Karten-, Extract- und Quest-Overlay fÃ¼r Escape from Tarkov (PvE & PvP).

Â© 2026 by MrBurns1337

Das Programm ist ein eigenstÃ¤ndiges Fenster. Es liest weder Spielspeicher noch verÃ¤ndert es Spieldateien
und injiziert nichts. Angezeigt werden Ã¶ffentliche Daten von tarkov.dev; der Quest-Fortschritt wird
optional aus den Log-Dateien des Spiels gelesen (nur lesen).
"""
from __future__ import annotations

import json
import pathlib
import sys
import threading
import webbrowser

import webview

from overlay import data, gamelogs, screenshots, settings as cfg
from overlay.winutil import HotkeyListener, OverlayWindow, parse_hotkey

VERSION = "1.12.2"
COPYRIGHT = "Â© 2026 by MrBurns1337"
TITLE = "Tarkov Map Overlay"
# In der PyInstaller-Exe liegen die Dateien im Entpack-Ordner (sys._MEIPASS)
BASE = pathlib.Path(getattr(sys, "_MEIPASS", pathlib.Path(__file__).resolve().parent))
UI = BASE / "ui" / "index.html"

MSG = {
    "data_err": {"de": "Daten konnten nicht geladen werden: {e}", "en": "Could not load data: {e}"},
    "map_err": {"de": "Karte konnte nicht geladen werden: {e}", "en": "Could not load map: {e}"},
    "quest_err": {"de": "Quests konnten nicht geladen werden: {e}", "en": "Could not load quests: {e}"},
    "loot_err": {"de": "Fundorte konnten nicht geladen werden: {e}", "en": "Could not load item locations: {e}"},
    "hideout_err": {"de": "Hideout konnte nicht geladen werden: {e}", "en": "Could not load hideout: {e}"},
    "no_logs_here": {"de": "In diesem Ordner wurden keine Tarkov-Logs (log_â€¦-Ordner) gefunden.",
                     "en": "No Tarkov logs (log_â€¦ folders) found in this folder."},
    "no_logs": {"de": "Tarkov-Logs nicht gefunden. Bitte den Ordner wÃ¤hlen.",
                "en": "Tarkov logs not found. Please choose the folder."},
    "log_err": {"de": "Logs konnten nicht gelesen werden: {e}", "en": "Could not read logs: {e}"},
    "hk_invalid": {"de": "'{k}' ist kein gÃ¼ltiger Hotkey", "en": "'{k}' is not a valid hotkey"},
    "hk_taken": {"de": "'{k}' ist schon von einem anderen Programm belegt", "en": "'{k}' is already used by another program"},
}


class Api:
    """Wird im JavaScript als window.pywebview.api.* aufgerufen."""

    def __init__(self, settings: dict, overlay: OverlayWindow):
        self._settings = settings
        self._progress = cfg.load_progress(settings["mode"])
        self._hideout = cfg.load_hideout(settings["mode"])
        self._overlay = overlay
        self._window = None
        self._hotkeys: HotkeyListener | None = None
        self._hotkey_actions: dict = {}
        self._watcher = None
        self._save_timer: threading.Timer | None = None
        self._lock = threading.Lock()
        self._logs_cache = None
        self._req_cache = None
        self._loot_cache = None
        self._hideout_cache = None
        self._names = {}

    def _t(self, key: str, **kw) -> str:
        m = MSG[key]
        return m.get(self._settings.get("uiLang"), m["en"]).format(**kw)

    # ---- Allgemein -----------------------------------------------------------------
    def get_state(self) -> dict:
        return {
            "settings": self._settings,
            "version": VERSION,
            "copyright": COPYRIGHT,
            "clickThrough": self._overlay.click_through,
            "hotkeyErrors": self._hotkeys.failed if self._hotkeys else {},
            "dataLangs": cfg.DATA_LANGS,
            "appDir": str(data.APP_DIR),
        }

    def load_data(self, force: bool = False) -> dict:
        try:
            return data.build_dataset(self._settings["mode"], self._settings["lang"], bool(force))
        except Exception as e:  # noqa: BLE001
            return {"error": self._t("data_err", e=e)}

    def load_quests(self, force: bool = False) -> dict:
        try:
            q = data.build_quests(self._settings["mode"], self._settings["lang"], bool(force))
            self._req_cache = {t["id"]: t["requires"] for t in q["tasks"]}
            self._names = {t["id"]: t["name"] for t in q["tasks"]}
            return q
        except Exception as e:  # noqa: BLE001
            return {"error": self._t("quest_err", e=e)}

    def load_loot(self, force: bool = False) -> dict:
        if self._loot_cache is None or force:
            try:
                self._loot_cache = data.build_loot(self._settings["mode"], self._settings["lang"], bool(force))
            except Exception as e:  # noqa: BLE001
                return {"error": self._t("loot_err", e=e)}
        return self._loot_cache

    def load_hideout(self, force: bool = False) -> dict:
        if self._hideout_cache is None or force:
            try:
                self._hideout_cache = data.build_hideout(self._settings["mode"], self._settings["lang"], bool(force))
            except Exception as e:  # noqa: BLE001
                return {"error": self._t("hideout_err", e=e)}
        return self._hideout_cache

    def get_hideout_progress(self) -> dict:
        return self._hideout

    def save_hideout_progress(self, progress: dict) -> None:
        with self._lock:
            self._hideout = progress
        self._schedule_save()

    def get_svg(self, url: str) -> dict:
        try:
            return {"svg": data.get_svg(url)}
        except Exception as e:  # noqa: BLE001
            return {"error": self._t("map_err", e=e)}

    def save_settings(self, partial: dict) -> None:
        with self._lock:
            cfg.update(self._settings, partial)
        self._schedule_save()

    def set_general(self, partial: dict) -> dict:
        """Sprache, Datensprache, Spielmodus Ã¤ndern. Gibt zurÃ¼ck, was neu geladen werden muss."""
        partial = partial or {}
        reload = False
        if partial.get("uiLang") in cfg.UI_LANGS:
            self.save_settings({"uiLang": partial["uiLang"]})
        if partial.get("lang") in cfg.DATA_LANGS and partial["lang"] != self._settings["lang"]:
            self.save_settings({"lang": partial["lang"]})
            self._req_cache = None
            self._loot_cache = None
            self._hideout_cache = None
            reload = True
        if partial.get("mode") in cfg.GAME_MODES and partial["mode"] != self._settings["mode"]:
            with self._lock:
                cfg.save_progress(self._progress, self._settings["mode"])
                cfg.save_hideout(self._hideout, self._settings["mode"])
                cfg.update(self._settings, {"mode": partial["mode"]})
                self._progress = cfg.load_progress(partial["mode"])
                self._hideout = cfg.load_hideout(partial["mode"])
            self._req_cache = None
            self._loot_cache = None
            self._hideout_cache = None
            self._schedule_save()
            reload = True
        if "firstRun" in partial:
            self.save_settings({"firstRun": bool(partial["firstRun"])})
        return {"reload": reload, "settings": self._settings}

    # ---- Quest-Fortschritt ----------------------------------------------------------
    def get_progress(self) -> dict:
        return self._progress

    def save_progress(self, progress: dict) -> None:
        with self._lock:
            # Den Log-Abgleichstand verwaltet Python selbst â€“ nicht von einer Ã¤lteren JS-Kopie Ã¼berschreiben
            progress["logSync"] = self._progress.get("logSync", {})
            self._progress = progress
        self._schedule_save()

    def reset_progress(self) -> dict:
        with self._lock:
            self._progress = {"status": {}, "manual": {}, "level": self._progress.get("level", 1),
                              "faction": self._progress.get("faction", "Any")}
        self._schedule_save()
        return self._progress

    def open_url(self, url: str) -> None:
        if isinstance(url, str) and url.startswith("https://"):
            webbrowser.open(url)

    # ---- Fenster --------------------------------------------------------------------
    def set_opacity(self, value: float) -> float:
        v = self._overlay.set_opacity(value)
        self.save_settings({"opacity": v})
        return v

    def set_click_through(self, on: bool) -> bool:
        return self._overlay.set_click_through(on)

    def hide(self) -> None:
        self._overlay.set_visible(False)

    def close(self) -> None:
        self._window.destroy()

    def resize(self, width: int, height: int) -> None:
        self._window.resize(max(360, int(width)), max(300, int(height)))

    def get_size(self) -> dict:
        return {"width": self._window.width, "height": self._window.height}

    # ---- Hotkeys --------------------------------------------------------------------
    def set_hotkeys(self, hotkeys: dict) -> dict:
        errors = {}
        clean = {}
        for action, text in (hotkeys or {}).items():
            if action not in self._hotkey_actions:
                continue
            try:
                parse_hotkey(str(text))
                clean[action] = str(text).strip()
            except ValueError:
                errors[action] = self._t("hk_invalid", k=text)
        if errors:
            return {"errors": errors, "hotkeys": self._settings["hotkeys"]}
        self.save_settings({"hotkeys": clean})
        self._start_hotkeys()
        return {"errors": self._hotkeys.failed if self._hotkeys else {}, "hotkeys": self._settings["hotkeys"]}

    def _start_hotkeys(self) -> None:
        if self._hotkeys:
            self._hotkeys.stop()
            self._hotkeys.join(1.0)
        hk = self._settings["hotkeys"]
        self._hotkeys = HotkeyListener({a: (hk.get(a, ""), cb) for a, cb in self._hotkey_actions.items()})
        self._hotkeys.start_and_wait()
        for a, text in hk.items():
            if a in self._hotkeys.failed and "belegt" in self._hotkeys.failed[a]:
                self._hotkeys.failed[a] = self._t("hk_taken", k=text)

    # ---- Spiel-Logs -----------------------------------------------------------------
    def logs_status(self) -> dict:
        d = self._logs_dir()
        sync = self._progress.get("logSync", {})
        return {
            "path": str(d) if d else None,
            "custom": self._settings["logs"].get("path") or "",
            "sync": self._settings["logs"].get("sync", True),
            "autoMap": self._settings["logs"].get("autoMap", True),
            "lastSync": sync.get("at"),
            "profile": sync.get("profile"),
        }

    def logs_choose(self) -> dict:
        dialog = getattr(getattr(webview, "FileDialog", None), "FOLDER", None) or webview.FOLDER_DIALOG
        res = self._window.create_file_dialog(dialog)
        if not res:
            return {"cancelled": True, **self.logs_status()}
        chosen = res[0] if isinstance(res, (list, tuple)) else res
        found = gamelogs.normalize_logs_dir(chosen)
        if not found:
            return {"error": self._t("no_logs_here"), **self.logs_status()}
        self.save_settings({"logs": {"path": str(found)}})
        self._logs_cache = None
        return self.logs_sync(full=True)

    def logs_set(self, partial: dict) -> dict:
        allowed = {k: v for k, v in (partial or {}).items() if k in ("sync", "autoMap", "path")}
        self.save_settings({"logs": allowed})
        if "path" in allowed:
            self._logs_cache = None
        return self.logs_status()

    def logs_sync(self, full: bool = False) -> dict:
        d = self._logs_dir()
        if not d:
            return {"error": self._t("no_logs"), **self.logs_status()}
        try:
            sessions = gamelogs.scan(d)
            summary = self._apply(sessions, full=bool(full))
        except Exception as e:  # noqa: BLE001
            return {"error": self._t("log_err", e=e), **self.logs_status()}
        return {"summary": summary, "progress": self._progress, **self.logs_status()}

    def _logs_dir(self):
        if self._logs_cache is None:
            self._logs_cache = gamelogs.find_logs_dir(self._settings["logs"].get("path") or None) or False
        return self._logs_cache or None

    def _requires(self) -> dict:
        if self._req_cache is None:
            self.load_quests()
        return self._req_cache or {}

    def _apply(self, sessions, full=False) -> dict:
        req = self._requires()
        with self._lock:
            s = gamelogs.apply_events(self._progress, sessions, self._settings["mode"], req, full)
        self._schedule_save()
        return {k: ([self._names.get(q, q) for q in v] if isinstance(v, list) else v) for k, v in s.items()}

    def _on_log_change(self, sessions, info) -> None:
        if self._settings["logs"].get("sync", True):
            summary = self._apply(sessions)
            if summary["events"] or summary.get("reset"):
                self._notify("logSync", {"summary": summary, "progress": self._progress})
        modes = gamelogs.MODES.get(self._settings["mode"], set())
        if info.get("scene") and info.get("mode") in modes:
            if self._settings["logs"].get("autoMap", True):
                self._notify("raidMap", info["scene"].lower())
            # Raid-Start: Overlay automatisch einblenden (wenn gewünscht)
            if self._settings.get("autoShow"):
                self._overlay.set_visible(True)
            # Raid-Start: Auto-Standort automatisch einschalten (wenn gewünscht)
            p = self._settings["position"]
            if p.get("autoStart") and p.get("enabled", True) and not p.get("autoShot"):
                self.save_settings({"position": {"autoShot": True}})
                self._notify("autoShotEnabled", True)

    def _on_raid_end(self) -> None:
        # Am Raid-Ende (Rückkehr ins Hauptmenü) die Auto-Screenshot-Funktion automatisch abschalten
        if self._settings["position"].get("autoShot", False):
            self.save_settings({"position": {"autoShot": False}})
            self._notify("autoShotEnabled", False)
        # ... und das Overlay wieder ausblenden (im Menü nicht sichtbar), wenn gewünscht
        if self._settings.get("autoShow"):
            self._overlay.set_visible(False)

    # ---- Eigene Position (Screenshots) ----------------------------------------------
    def _shots_dir(self) -> pathlib.Path:
        custom = self._settings["position"].get("path")
        return pathlib.Path(custom) if custom else screenshots.default_dir()

    def position_status(self) -> dict:
        d = self._shots_dir()
        p = self._settings["position"]
        return {"path": str(d), "exists": d.is_dir(), "enabled": p.get("enabled", True),
                "delete": p.get("delete", False), "follow": p.get("follow", True),
                "autoShot": p.get("autoShot", False), "autoStart": p.get("autoStart", False),
                "autoShotSec": p.get("autoShotSec", 10),
                "key": p.get("key", "pageup"), "holdKey": p.get("holdKey", "f"),
                "custom": bool(p.get("path"))}

    def position_set(self, partial: dict) -> dict:
        allowed = {k: v for k, v in (partial or {}).items()
                   if k in ("enabled", "delete", "follow", "path", "autoShot", "autoStart",
                            "autoShotSec", "key", "holdKey")}
        if "autoShotSec" in allowed:
            try:
                allowed["autoShotSec"] = max(3, min(600, int(allowed["autoShotSec"])))
            except (TypeError, ValueError):
                allowed.pop("autoShotSec")
        for k in ("key", "holdKey"):
            if k in allowed and str(allowed[k]).strip():
                try:
                    parse_hotkey(str(allowed[k]))   # validieren
                except ValueError:
                    allowed.pop(k)
        self.save_settings({"position": allowed})
        return self.position_status()

    def _autoshot_state(self) -> dict:
        p = self._settings["position"]
        vk = None
        if p.get("enabled", True) and p.get("autoShot", False):
            try:
                _mods, vk = parse_hotkey(str(p.get("key", "pageup")))
            except ValueError:
                vk = None
        holdvk = None
        hk = str(p.get("holdKey", "f")).strip()
        if hk:
            try:
                _m, holdvk = parse_hotkey(hk)   # Screenshot wird unterdrückt, solange diese Taste gehalten wird
            except ValueError:
                holdvk = None
        return {"on": bool(vk), "sec": p.get("autoShotSec", 10), "vk": vk, "holdvk": holdvk}

    def position_choose(self) -> dict:
        dialog = getattr(getattr(webview, "FileDialog", None), "FOLDER", None) or webview.FOLDER_DIALOG
        res = self._window.create_file_dialog(dialog)
        if res:
            chosen = res[0] if isinstance(res, (list, tuple)) else res
            self.save_settings({"position": {"path": str(chosen)}})
        return self.position_status()

    def _on_position(self, pos: dict) -> None:
        if self._settings["position"].get("enabled", True):
            self._notify("position", pos)

    # ---- intern ---------------------------------------------------------------------
    def _schedule_save(self) -> None:
        if self._save_timer:
            self._save_timer.cancel()
        self._save_timer = threading.Timer(0.8, self._save_now)
        self._save_timer.daemon = True
        self._save_timer.start()

    def _save_now(self) -> None:
        with self._lock:
            cfg.save(self._settings)
            cfg.save_progress(self._progress, self._settings["mode"])
            cfg.save_hideout(self._hideout, self._settings["mode"])

    def _notify(self, event: str, payload) -> None:
        if self._window:
            self._window.evaluate_js(
                f"window.onOverlayEvent && window.onOverlayEvent({json.dumps(event)}, {json.dumps(payload)})")


def main() -> None:
    settings = cfg.load()
    overlay = OverlayWindow(TITLE)
    overlay.opacity = settings["opacity"]
    api = Api(settings, overlay)

    w = settings["window"]
    window = webview.create_window(
        TITLE, url=str(UI), js_api=api,
        width=w["width"], height=w["height"], x=w["x"], y=w["y"],
        min_size=(360, 300), on_top=True, frameless=True, easy_drag=False,
        background_color="#101316",
    )
    api._window = window

    def change_opacity(delta: float) -> None:
        v = api.set_opacity(overlay.opacity + delta)
        api._notify("opacity", v)

    def toggle_click_through() -> None:
        on = overlay.set_click_through(not overlay.click_through)
        if on and not overlay.is_visible():
            overlay.set_visible(True)
        api._notify("clickThrough", on)

    def toggle_autoshot() -> None:
        on = not settings["position"].get("autoShot", False)
        api.save_settings({"position": {"autoShot": on}})
        api._notify("autoShotEnabled", on)

    api._hotkey_actions = {
        "toggle_visible": overlay.toggle_visible,
        "click_through": toggle_click_through,
        "opacity_down": lambda: change_opacity(-0.1),
        "opacity_up": lambda: change_opacity(+0.1),
        "toggle_panel": lambda: api._notify("togglePanel", None),
        "toggle_autoshot": toggle_autoshot,
    }

    attached = threading.Event()
    start_size = (w["width"], w["height"])

    def on_shown() -> None:
        if attached.is_set():
            return
        # pywebview zieht bei rahmenlosen Fenstern beim Erstellen den (nicht vorhandenen) Rahmen ab â€“
        # resize() ist exakt, also die gespeicherte GrÃ¶ÃŸe hier noch einmal setzen.
        window.resize(*start_size)
        if overlay.attach():
            attached.set()
        api._start_hotkeys()
        threading.Thread(target=start_logs, daemon=True, name="logs-init").start()
        api._shots = screenshots.ScreenshotWatcher(
            api._shots_dir, api._on_position,
            should_delete=lambda: settings["position"].get("enabled", True) and settings["position"].get("delete", False),
            on_windows_shot=lambda path: settings["position"].get("enabled", True) and api._notify("posHint", path))
        api._shots.start()
        # Auto-Screenshot (Makro) â€“ nur aktiv, wenn vom Nutzer eingeschaltet und Tarkov im Vordergrund
        api._autoshot = screenshots.AutoShooter(api._autoshot_state)
        api._autoshot.start()

    def start_logs() -> None:
        # 1) gesamte Log-Historie abgleichen, 2) danach die laufende Sitzung live Ã¼berwachen
        if settings["logs"].get("sync", True):
            res = api.logs_sync()
            if "summary" in res:
                api._notify("logSync", {"summary": res["summary"], "progress": res["progress"], "initial": True})
        api._watcher = gamelogs.LogWatcher(api._logs_dir, api._on_log_change, on_raid_end=api._on_raid_end)
        api._watcher.start()

    def on_moved(x, y) -> None:
        api.save_settings({"window": {"x": x, "y": y}})

    def on_resized(width, height) -> None:
        api.save_settings({"window": {"width": width, "height": height}})

    def on_closed() -> None:
        if api._hotkeys:
            api._hotkeys.stop()
        if api._watcher:
            api._watcher.stop()
        if getattr(api, "_shots", None):
            api._shots.stop()
        if getattr(api, "_autoshot", None):
            api._autoshot.stop()
        if api._save_timer:
            api._save_timer.cancel()
        api._save_now()

    window.events.shown += on_shown
    window.events.moved += on_moved
    window.events.resized += on_resized
    window.events.closed += on_closed

    webview.start(debug=False)


def _fatal(exc: Exception) -> None:
    """Ohne Konsole (Exe / pythonw): Fehler protokollieren und dem Nutzer verstÃ¤ndlich zeigen."""
    import traceback
    tb = traceback.format_exc()
    try:
        data.APP_DIR.mkdir(parents=True, exist_ok=True)
        (data.APP_DIR / "error.log").write_text(tb, "utf-8")
    except Exception:  # noqa: BLE001
        pass
    de = cfg.windows_lang() == "de"
    text = str(exc)
    # HÃ¤ufigster Fall auf einem fremden PC: WebView2-Laufzeit fehlt.
    if "webview" in tb.lower() or "edge" in tb.lower() or "MSHTML" in tb or "create_window" in tb:
        text = ("Die Microsoft Edge WebView2-Laufzeit wird benÃ¶tigt, wurde aber nicht gefunden.\n"
                "Bitte installieren von:\nhttps://go.microsoft.com/fwlink/p/?LinkId=2124703"
                if de else
                "The Microsoft Edge WebView2 runtime is required but was not found.\n"
                "Please install it from:\nhttps://go.microsoft.com/fwlink/p/?LinkId=2124703")
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(
            None, f"{text}\n\n({exc.__class__.__name__})", "Tarkov Map Overlay", 0x10)
    except Exception:  # noqa: BLE001
        pass


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # noqa: BLE001
        _fatal(e)
        raise
