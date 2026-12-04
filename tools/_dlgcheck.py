import os
import sys
from pathlib import Path

ROOT = Path.cwd()
os.environ["ANDROID_MIRROR_HOME"] = str(ROOT / ".runtime-dlg")
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import tkinter as tk

from capture_preview import capture_hwnd
from src.ui.main_window import MainWindow

root = tk.Tk()
app = MainWindow(root)


def step():
    dialog = app._download_dialog
    print("dialog exists:", bool(dialog))
    if dialog:
        print("primary text:", dialog.primary_btn._text, "mode:", dialog._primary_mode)
        print("hero:", dialog.hero.cget("text")[:40])
        root.update_idletasks()
        root.update()
        capture_hwnd(dialog, ROOT / "screenshots" / "ui-download.png")
        dialog.close()
    root.after(300, finish)


def finish():
    app._finish_close()


def fail(exc, val, tb):
    import traceback
    traceback.print_exception(exc, val, tb)
    root.after(300, app._finish_close)


root.report_callback_exception = fail
root.after(7000, step)
root.mainloop()
