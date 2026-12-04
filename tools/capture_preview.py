"""Capture a clean screenshot of the app window (development helper)."""

from __future__ import annotations

import ctypes
import os
import sys
import traceback
from ctypes import wintypes
from pathlib import Path

ROOT = Path.cwd()
os.environ.setdefault("ANDROID_MIRROR_HOME", str(ROOT / ".runtime-preview"))
sys.path.insert(0, str(ROOT))

import tkinter as tk

from PIL import Image

from src.ui.main_window import MainWindow


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wintypes.DWORD * 3)]


def capture_hwnd(root: tk.Tk, path: Path) -> None:
    user32 = ctypes.windll.user32
    gdi32 = ctypes.windll.gdi32

    user32.GetParent.argtypes = [wintypes.HWND]
    user32.GetParent.restype = wintypes.HWND
    user32.GetWindowDC.argtypes = [wintypes.HWND]
    user32.GetWindowDC.restype = wintypes.HDC
    user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user32.GetWindowRect.restype = wintypes.BOOL
    user32.PrintWindow.argtypes = [wintypes.HWND, wintypes.HDC, wintypes.UINT]
    user32.PrintWindow.restype = wintypes.BOOL
    user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
    gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
    gdi32.CreateCompatibleDC.restype = wintypes.HDC
    gdi32.CreateCompatibleBitmap.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int]
    gdi32.CreateCompatibleBitmap.restype = wintypes.HBITMAP
    gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
    gdi32.SelectObject.restype = wintypes.HGDIOBJ
    gdi32.GetDIBits.argtypes = [
        wintypes.HDC,
        wintypes.HBITMAP,
        wintypes.UINT,
        wintypes.UINT,
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.UINT,
    ]
    gdi32.GetDIBits.restype = ctypes.c_int
    gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
    gdi32.DeleteObject.restype = wintypes.BOOL
    gdi32.DeleteDC.argtypes = [wintypes.HDC]
    gdi32.DeleteDC.restype = wintypes.BOOL

    child = root.winfo_id()
    hwnd = user32.GetParent(child) or child
    rect = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    width, height = rect.right - rect.left, rect.bottom - rect.top
    hdc = user32.GetWindowDC(hwnd)
    mem = gdi32.CreateCompatibleDC(hdc)
    bitmap = gdi32.CreateCompatibleBitmap(hdc, width, height)
    old = gdi32.SelectObject(mem, bitmap)
    user32.PrintWindow(hwnd, mem, 2)
    bmi = BITMAPINFO()
    bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bmi.bmiHeader.biWidth = width
    bmi.bmiHeader.biHeight = -height
    bmi.bmiHeader.biPlanes = 1
    bmi.bmiHeader.biBitCount = 32
    bmi.bmiHeader.biCompression = 0
    buffer = ctypes.create_string_buffer(width * height * 4)
    gdi32.GetDIBits(mem, bitmap, 0, height, buffer, ctypes.byref(bmi), 0)
    image = Image.frombuffer("RGB", (width, height), buffer, "raw", "BGRX", 0, 1)
    image.save(path)
    gdi32.SelectObject(mem, old)
    gdi32.DeleteObject(bitmap)
    gdi32.DeleteDC(mem)
    user32.ReleaseDC(hwnd, hdc)
    print("saved", path, image.size)


def main() -> None:
    root = tk.Tk()
    app = MainWindow(root)
    mode = sys.argv[1] if len(sys.argv) > 1 else "start"

    def prepare():
        if mode == "start":
            keys = [key for key, view in app.views.items() if view.online]
            app.selected.clear()
            if "emulator-5554" in app.views:
                app.selected.add("emulator-5554")
            for key in keys:
                if key != "emulator-5554" and ":" in key:
                    app.selected.add(key)
                    break
            if not app.selected:
                for key in keys[:2]:
                    app.selected.add(key)
            # Demonstrate the remembered-device badge/edit affordance.
            for key in list(app.selected):
                view = app.views.get(key)
                if view and ":" in view.address and not view.remembered:
                    app.book.upsert(
                        view.address,
                        name="我的手机",
                        model=view.model,
                        android=view.android,
                    )
                    view.remembered = True
                    view.name = "我的手机"
                    break
            app.bitrate_var.set("4M")
            app.fps_var.set("30")
            app.resolution_var.set("1280")
            app.codec_var.set("h264")
            app.record_var.set(False)
            app._render_all()
            root.update_idletasks()
            print("content/workspace", app.start_content.winfo_reqheight(), app.start_scroll.winfo_height())
        elif mode == "help":
            app.show_tab("help")
        elif mode == "about":
            app.show_tab("about")
        elif mode == "tools":
            app.show_tab("tools")
        elif mode == "media":
            app.show_tab("media")
        elif mode == "skin":
            app.show_tab("skin")
        root.update_idletasks()
        root.update()
        root.after(500, capture)

    def capture():
        root.update_idletasks()
        root.update()
        (ROOT / "screenshots").mkdir(exist_ok=True)
        name = f"ui-{mode}.png"
        try:
            capture_hwnd(root, ROOT / "screenshots" / name)
        except Exception:
            traceback.print_exc()
        root.after(300, finish)

    def finish():
        app._finish_close()

    def fail(exc, val, tb):
        traceback.print_exception(exc, val, tb)
        root.after(200, finish)

    root.report_callback_exception = fail
    root.after(3000, prepare)
    root.mainloop()


if __name__ == "__main__":
    main()
