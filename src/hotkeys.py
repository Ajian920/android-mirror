"""Win32 global hotkeys (no third-party dependency)."""

from __future__ import annotations

import ctypes
import threading
from ctypes import wintypes
from typing import Callable

WM_HOTKEY = 0x0312
WM_QUIT = 0x0012
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_NOREPEAT = 0x4000

HOTKEY_SPECS = {
    "start_stop": (0x53, "Ctrl+Alt+S", "开始 / 停止全部投屏"),
    "screenshot": (0x50, "Ctrl+Alt+P", "截图已选设备"),
    "toggle_window": (0x4D, "Ctrl+Alt+M", "显示 / 最小化主窗口"),
}


class GlobalHotkeys:
    """Register three system-wide hotkeys on a dedicated message thread."""

    def __init__(self, actions: dict[str, Callable[[], None]]) -> None:
        self._actions = actions
        self._thread: threading.Thread | None = None
        self._thread_id: int | None = None
        self._ready = threading.Event()
        self.failed: list[str] = []

    @property
    def running(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    def start(self) -> bool:
        if self.running:
            return True
        self._thread = threading.Thread(target=self._run, name="global-hotkeys", daemon=True)
        self._thread.start()
        self._ready.wait(timeout=2.0)
        return self.running

    def stop(self) -> None:
        thread_id = self._thread_id
        if thread_id:
            try:
                ctypes.windll.user32.PostThreadMessageW(thread_id, WM_QUIT, 0, 0)
            except Exception:
                pass
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.5)
        self._thread = None
        self._thread_id = None

    def _run(self) -> None:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        self._thread_id = kernel32.GetCurrentThreadId()
        registered: dict[int, str] = {}
        self.failed = []
        for index, (action, (vk, label, _description)) in enumerate(HOTKEY_SPECS.items(), start=1):
            hotkey_id = 0xB000 + index
            modifiers = MOD_CONTROL | MOD_ALT | MOD_NOREPEAT
            if not user32.RegisterHotKey(None, hotkey_id, modifiers, vk):
                # Older Windows builds may not support MOD_NOREPEAT.
                registered_ok = user32.RegisterHotKey(
                    None, hotkey_id, MOD_CONTROL | MOD_ALT, vk
                )
            else:
                registered_ok = True
            if registered_ok:
                registered[hotkey_id] = action
            else:
                self.failed.append(label)
        self._ready.set()
        if not registered:
            return
        message = wintypes.MSG()
        try:
            while True:
                result = user32.GetMessageW(ctypes.byref(message), None, 0, 0)
                if result <= 0:
                    break
                if message.message == WM_HOTKEY:
                    action = registered.get(int(message.wParam))
                    if action:
                        callback = self._actions.get(action)
                        if callback:
                            try:
                                callback()
                            except Exception:
                                pass
        finally:
            for hotkey_id in registered:
                try:
                    user32.UnregisterHotKey(None, hotkey_id)
                except Exception:
                    pass
