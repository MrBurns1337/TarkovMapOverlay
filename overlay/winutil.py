"""Windows-Fensterfunktionen: Transparenz, Durchklick-Modus, Ein/Ausblenden, globale Hotkeys.

Alles läuft über die normale Win32-API auf das *eigene* Fenster.
Das Spiel wird weder gelesen noch verändert.
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import threading
from typing import Callable

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.GetWindowLongPtrW.argtypes = [wt.HWND, ctypes.c_int]
user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.SetWindowLongPtrW.argtypes = [wt.HWND, ctypes.c_int, ctypes.c_ssize_t]
user32.FindWindowW.restype = wt.HWND
user32.SetLayeredWindowAttributes.argtypes = [wt.HWND, wt.COLORREF, wt.BYTE, wt.DWORD]
user32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
user32.IsWindowVisible.argtypes = [wt.HWND]
user32.RegisterHotKey.argtypes = [wt.HWND, ctypes.c_int, wt.UINT, wt.UINT]
user32.UnregisterHotKey.argtypes = [wt.HWND, ctypes.c_int]
user32.PostThreadMessageW.argtypes = [wt.DWORD, wt.UINT, wt.WPARAM, wt.LPARAM]

GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
LWA_ALPHA = 0x2
SW_HIDE = 0
SW_SHOWNOACTIVATE = 4
WM_HOTKEY = 0x0312
WM_QUIT = 0x0012

MODIFIERS = {"alt": 0x1, "ctrl": 0x2, "control": 0x2, "shift": 0x4, "win": 0x8}
MOD_NOREPEAT = 0x4000

_VK = {f"f{i}": 0x6F + i for i in range(1, 25)}
_VK.update({chr(c).lower(): c for c in range(ord("A"), ord("Z") + 1)})
_VK.update({str(d): 0x30 + d for d in range(10)})
_VK.update({f"num{d}": 0x60 + d for d in range(10)})
_VK.update({
    "num*": 0x6A, "num+": 0x6B, "num-": 0x6D, "num.": 0x6E, "num/": 0x6F,
    "pageup": 0x21, "pagedown": 0x22, "end": 0x23, "home": 0x24,
    "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28,
    "insert": 0x2D, "delete": 0x2E, "pause": 0x13, "scrolllock": 0x91,
})


def parse_hotkey(text: str) -> tuple[int, int]:
    """'ctrl+F8' -> (modifiers, virtual key)."""
    mods = 0
    vk = None
    for part in text.lower().replace(" ", "").split("+"):
        if not part:
            continue
        if part in MODIFIERS:
            mods |= MODIFIERS[part]
        elif part in _VK:
            vk = _VK[part]
        else:
            raise ValueError(f"Unbekannte Taste: {part}")
    if vk is None:
        raise ValueError(f"Keine Taste in '{text}'")
    return mods, vk


class OverlayWindow:
    def __init__(self, title: str):
        self.title = title
        self.hwnd = None
        self.opacity = 1.0
        self.click_through = False

    def attach(self) -> bool:
        self.hwnd = user32.FindWindowW(None, self.title)
        if not self.hwnd:
            return False
        ex = user32.GetWindowLongPtrW(self.hwnd, GWL_EXSTYLE)
        user32.SetWindowLongPtrW(self.hwnd, GWL_EXSTYLE, ex | WS_EX_LAYERED)
        self.set_opacity(self.opacity)
        return True

    def set_opacity(self, value: float) -> float:
        self.opacity = max(0.15, min(1.0, float(value)))
        if self.hwnd:
            user32.SetLayeredWindowAttributes(self.hwnd, 0, int(round(self.opacity * 255)), LWA_ALPHA)
        return self.opacity

    def set_click_through(self, on: bool) -> bool:
        self.click_through = bool(on)
        if self.hwnd:
            ex = user32.GetWindowLongPtrW(self.hwnd, GWL_EXSTYLE) | WS_EX_LAYERED
            ex = ex | WS_EX_TRANSPARENT if self.click_through else ex & ~WS_EX_TRANSPARENT
            user32.SetWindowLongPtrW(self.hwnd, GWL_EXSTYLE, ex)
        return self.click_through

    def is_visible(self) -> bool:
        return bool(self.hwnd and user32.IsWindowVisible(self.hwnd))

    def set_visible(self, visible: bool) -> None:
        # SW_SHOWNOACTIVATE: wieder einblenden, ohne dem Spiel den Fokus zu stehlen
        if self.hwnd:
            user32.ShowWindow(self.hwnd, SW_SHOWNOACTIVATE if visible else SW_HIDE)

    def toggle_visible(self) -> bool:
        vis = not self.is_visible()
        self.set_visible(vis)
        return vis


class HotkeyListener(threading.Thread):
    """Registriert globale Hotkeys (RegisterHotKey) und ruft Callbacks auf."""

    def __init__(self, bindings: dict[str, tuple[str, Callable[[], None]]]):
        super().__init__(daemon=True, name="hotkeys")
        self.bindings = bindings          # action -> (hotkey-text, callback)
        self.failed: dict[str, str] = {}  # action -> Fehlermeldung
        self._ready = threading.Event()
        self._tid = 0

    def start_and_wait(self, timeout: float = 2.0) -> None:
        self.start()
        self._ready.wait(timeout)

    def run(self) -> None:
        self._tid = kernel32.GetCurrentThreadId()
        callbacks: dict[int, Callable[[], None]] = {}
        for i, (action, (text, cb)) in enumerate(self.bindings.items(), start=1):
            try:
                mods, vk = parse_hotkey(text)
            except ValueError as e:
                self.failed[action] = str(e)
                continue
            if user32.RegisterHotKey(None, i, mods | MOD_NOREPEAT, vk):
                callbacks[i] = cb
            else:
                self.failed[action] = f"'{text}' ist schon von einem anderen Programm belegt"
        self._ready.set()

        msg = wt.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == WM_HOTKEY and msg.wParam in callbacks:
                try:
                    callbacks[msg.wParam]()
                except Exception as e:  # noqa: BLE001
                    print("Hotkey-Fehler:", e)
        for i in callbacks:
            user32.UnregisterHotKey(None, i)

    def stop(self) -> None:
        if self._tid:
            user32.PostThreadMessageW(self._tid, WM_QUIT, 0, 0)
