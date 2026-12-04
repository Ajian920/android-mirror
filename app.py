"""Entry point for Android Mirror Free."""

from __future__ import annotations

import ctypes
import logging
import os
import sys
import tkinter as tk
import traceback
from pathlib import Path

from src.paths import APP_ID, APP_NAME, data_root, ensure_runtime_dirs
from src.ui.main_window import MainWindow


def _set_app_id() -> None:
    if os.name != "nt":
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
    except Exception:
        pass


def _show_fatal(message: str) -> None:
    try:
        ctypes.windll.user32.MessageBoxW(
            0,
            message,
            "安卓投屏 Free - 启动失败",
            0x10,
        )
    except Exception:
        pass


def _write_crash(text: str) -> Path | None:
    try:
        ensure_runtime_dirs()
        path = data_root() / "crash.log"
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(text + "\n\n")
        return path
    except OSError:
        return None


def _configure_tk_error_reporting(root: tk.Tk) -> None:
    def report(exc_type, exc_value, exc_tb) -> None:
        text = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        path = _write_crash(text)
        logging.getLogger("android_mirror").error(
            "界面回调异常：%s（详情已写入 %s）", exc_value, path or "crash.log"
        )

    root.report_callback_exception = report


def main() -> int:
    _set_app_id()
    ensure_runtime_dirs()
    try:
        root = tk.Tk()
    except Exception as exc:  # pragma: no cover - only when Tk is unavailable
        _show_fatal(f"无法创建窗口：{exc}\n请确认已安装完整的 Python/Tk 运行环境。")
        return 1
    _configure_tk_error_reporting(root)
    try:
        MainWindow(root)
        root.mainloop()
        return 0
    except Exception as exc:  # pragma: no cover - defensive top level
        details = traceback.format_exc()
        path = _write_crash(details)
        logging.getLogger("android_mirror").exception("程序异常退出")
        _show_fatal(
            f"程序发生错误：{exc}\n\n详细信息已保存到：\n{path or data_root() / 'crash.log'}"
        )
        try:
            root.destroy()
        except Exception:
            pass
        return 1


if __name__ == "__main__":
    sys.exit(main())
