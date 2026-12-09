"""Eigene Position aus Tarkov-Screenshots.

Macht man im Raid einen Screenshot (Standardtaste: Druck), speichert Tarkov ihn unter
  Dokumente\\Escape From Tarkov\\Screenshots
und schreibt Position und Blickrichtung in den Dateinamen, z. B.
  2026-11-20[14-05]_123.4, 5.6, -78.9_0.0, 0.7, 0.0, 0.7_12.34 (0).png
  = Datum[Uhrzeit]_x, y, z_Quaternion x, y, z, w_...

Es werden nur Dateinamen gelesen – kein Zugriff auf das Spiel.
"""
from __future__ import annotations

import ctypes
import math
import os
import pathlib
import re
import threading
import time
from typing import Callable

NUM = r"(-?\d+(?:\.\d+)?)"
RE_NAME = re.compile(rf"_{NUM}, {NUM}, {NUM}_{NUM}, {NUM}, {NUM}, {NUM}_")
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".bmp"}


def _known_folder(csidl: int, fallback: str) -> pathlib.Path:
    """Echter Benutzerordner (berücksichtigt Umleitung z. B. nach OneDrive)."""
    try:
        buf = ctypes.create_unicode_buffer(260)
        if ctypes.windll.shell32.SHGetFolderPathW(None, csidl, None, 0, buf) == 0 and buf.value:
            return pathlib.Path(buf.value)
    except Exception:  # noqa: BLE001
        pass
    return pathlib.Path.home() / fallback


def documents_dir() -> pathlib.Path:
    return _known_folder(0x05, "Documents")       # CSIDL_PERSONAL


def windows_screenshot_dir() -> pathlib.Path:
    """Hierhin speichert das Windows-Snipping-Tool, wenn es die Druck-Taste abfängt."""
    return _known_folder(0x27, "Pictures") / "Screenshots"   # CSIDL_MYPICTURES


def default_dir() -> pathlib.Path:
    return documents_dir() / "Escape From Tarkov" / "Screenshots"


def yaw_from_quaternion(qx: float, qy: float, qz: float, qw: float) -> float:
    """Blickrichtung (Drehung um die Hochachse Y) in Grad; 0 = +Z, 90 = +X."""
    return math.degrees(math.atan2(2 * (qw * qy + qx * qz), 1 - 2 * (qx * qx + qy * qy))) % 360


def parse_name(name: str) -> dict | None:
    m = RE_NAME.search(name)
    if not m:
        return None
    x, y, z, qx, qy, qz, qw = (float(v) for v in m.groups())
    return {"x": x, "y": y, "z": z, "yaw": round(yaw_from_quaternion(qx, qy, qz, qw), 1)}


class ScreenshotWatcher(threading.Thread):
    """Meldet neue Screenshots mit Positionsangabe. Vorhandene Dateien beim Start werden ignoriert."""

    def __init__(self, get_dir: Callable[[], pathlib.Path], on_position: Callable[[dict], None],
                 should_delete: Callable[[], bool] = lambda: False, interval: float = 1.0,
                 on_windows_shot: Callable[[str], None] | None = None):
        super().__init__(daemon=True, name="screenshots")
        self.get_dir = get_dir
        self.on_position = on_position
        self.should_delete = should_delete
        self.on_windows_shot = on_windows_shot
        self.interval = interval
        self._halt = threading.Event()
        self._seen: set[str] | None = None
        self._dir: pathlib.Path | None = None
        self._win_dir = windows_screenshot_dir()
        self._win_seen: set[str] | None = None
        self._last_tarkov = 0.0

    def _list(self, d: pathlib.Path) -> set[str]:
        try:
            return {e.name for e in os.scandir(d) if e.is_file() and os.path.splitext(e.name)[1].lower() in IMAGE_EXT}
        except OSError:
            return set()

    def run(self) -> None:
        while not self._halt.wait(self.interval):
            try:
                self.poll()
            except Exception as e:  # noqa: BLE001
                print("ScreenshotWatcher:", e)

    def poll(self) -> None:
        self._poll_windows()
        d = self.get_dir()
        if d != self._dir:                 # Ordner geändert → Bestand neu merken
            self._dir, self._seen = d, None
        names = self._list(d) if d.is_dir() else set()
        if self._seen is None:
            self._seen = names
            return
        new = sorted(names - self._seen)
        self._seen = names
        for name in new:
            pos = parse_name(name)
            if not pos:
                continue
            pos["file"] = name
            pos["time"] = int(time.time())
            self._last_tarkov = time.time()
            self.on_position(pos)
            if self.should_delete():
                path = d / name
                for _ in range(10):        # Spiel schreibt evtl. noch – kurz warten
                    try:
                        path.unlink()
                        break
                    except PermissionError:
                        time.sleep(0.3)
                    except FileNotFoundError:
                        break

    def _poll_windows(self) -> None:
        """Neuer Windows-Screenshot, aber kein Tarkov-Screenshot → Druck-Taste wurde von Windows abgefangen."""
        if not self.on_windows_shot:
            return
        names = self._list(self._win_dir) if self._win_dir.is_dir() else set()
        if self._win_seen is None:
            self._win_seen = names
            return
        new = names - self._win_seen
        self._win_seen = names
        if new and time.time() - self._last_tarkov > 10 and _tarkov_running():
            self.on_windows_shot(str(self._win_dir / sorted(new)[-1]))

    def stop(self) -> None:
        self._halt.set()


def _tarkov_running() -> bool:
    """Ist ein Tarkov-Fenster offen? Nur eine einzelne Win32-Fensterabfrage (FindWindow),
    keine Prozessliste und kein Zugriff auf einen fremden Prozess."""
    try:
        find = ctypes.windll.user32.FindWindowW
        # Fensterklasse bzw. -titel von Escape from Tarkov
        for cls, title in ((None, "EscapeFromTarkov"), ("UnityWndClass", "EscapeFromTarkov")):
            if find(cls, title):
                return True
        return False
    except Exception:  # noqa: BLE001
        return True


# ----------------------------------------------------------------------------- Auto-Screenshot
# Sendet die Screenshot-Taste automatisch ins Spiel, damit die Position regelmaessig aktualisiert wird.
# HINWEIS: Das ist Eingabe-Automation (Makro). BattlEye kann so etwas als unerlaubt werten -> auf
# eigenes Risiko. Es wird NUR gesendet, wenn das Tarkov-Fenster im Vordergrund ist.
import ctypes.wintypes as _wt  # noqa: E402

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_user32.FindWindowW.restype = _wt.HWND
_user32.GetForegroundWindow.restype = _wt.HWND
_user32.GetAsyncKeyState.restype = _wt.SHORT


def key_is_down(vk: int) -> bool:
    """Ist die Taste gerade gedrueckt? Passive Abfrage (kein Hook, keine Eingabe)."""
    try:
        return bool(_user32.GetAsyncKeyState(int(vk)) & 0x8000)
    except Exception:  # noqa: BLE001
        return False

# Tasten, die als "extended" gesendet werden muessen (Nav-Block)
_EXTENDED = {0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2D, 0x2E, 0x2C, 0x90, 0x91}


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", _wt.WORD), ("wScan", _wt.WORD), ("dwFlags", _wt.DWORD),
                ("time", _wt.DWORD), ("dwExtraInfo", ctypes.c_void_p)]


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", _wt.LONG), ("dy", _wt.LONG), ("mouseData", _wt.DWORD),
                ("dwFlags", _wt.DWORD), ("time", _wt.DWORD), ("dwExtraInfo", ctypes.c_void_p)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("ki", _KEYBDINPUT), ("mi", _MOUSEINPUT)]


class _INPUT(ctypes.Structure):
    _fields_ = [("type", _wt.DWORD), ("u", _INPUTUNION)]


_INPUT_KEYBOARD = 1
_KEYEVENTF_EXTENDEDKEY = 0x0001
_KEYEVENTF_KEYUP = 0x0002
_KEYEVENTF_SCANCODE = 0x0008


def _tarkov_hwnd():
    for cls, title in ((None, "EscapeFromTarkov"), ("UnityWndClass", "EscapeFromTarkov")):
        h = _user32.FindWindowW(cls, title)
        if h:
            return h
    return None


def foreground_is_tarkov() -> bool:
    try:
        h = _tarkov_hwnd()
        return bool(h) and _user32.GetForegroundWindow() == h
    except Exception:  # noqa: BLE001
        return False


def send_key(vk: int) -> None:
    """Drueckt und loest eine Taste per Scancode (SendInput) – so, wie es ein Spiel erwartet."""
    scan = _user32.MapVirtualKeyW(vk, 0)  # MAPVK_VK_TO_VSC
    flags = _KEYEVENTF_SCANCODE | (_KEYEVENTF_EXTENDEDKEY if vk in _EXTENDED else 0)
    down = _INPUT(type=_INPUT_KEYBOARD, u=_INPUTUNION(ki=_KEYBDINPUT(0, scan, flags, 0, None)))
    up = _INPUT(type=_INPUT_KEYBOARD,
                u=_INPUTUNION(ki=_KEYBDINPUT(0, scan, flags | _KEYEVENTF_KEYUP, 0, None)))
    n = ctypes.c_int(2)
    arr = (_INPUT * 2)(down, up)
    _user32.SendInput(n, arr, ctypes.sizeof(_INPUT))


class AutoShooter(threading.Thread):
    """Loest in festem Abstand die Screenshot-Taste aus – nur wenn aktiviert UND Tarkov im Vordergrund."""

    def __init__(self, get_state: Callable[[], dict]):
        super().__init__(daemon=True, name="autoshooter")
        self.get_state = get_state          # -> {"on": bool, "sec": int, "vk": int|None}
        self._halt = threading.Event()
        self._next = 0.0

    def run(self) -> None:
        while not self._halt.wait(0.5):
            try:
                st = self.get_state() or {}
                if not st.get("on") or not st.get("vk"):
                    self._next = 0.0
                    continue
                now = time.time()
                if self._next == 0.0:
                    self._next = now + max(2, int(st.get("sec") or 10))
                    continue
                if now >= self._next:
                    holdvk = st.get("holdvk")
                    # Nicht ausloesen, wenn Tarkov nicht im Vordergrund ODER die Halte-Taste (z. B. F zum
                    # Platzieren) gerade gedrueckt ist -> sonst bricht der Screenshot-Tastendruck das Platzieren ab.
                    if foreground_is_tarkov() and not (holdvk and key_is_down(int(holdvk))):
                        send_key(int(st["vk"]))
                        self._next = now + max(2, int(st.get("sec") or 10))
                    else:
                        self._next = now + 1   # kurz spaeter erneut versuchen (z. B. bis F losgelassen wird)
            except Exception as e:  # noqa: BLE001
                print("AutoShooter:", e)

    def stop(self) -> None:
        self._halt.set()
