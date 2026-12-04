"""Main application window and orchestration."""

from __future__ import annotations

import logging
import logging.handlers
import os
import queue
import re
import threading
import time
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog
from typing import Callable

from ..adb import AdbClient
from ..components import Components, discover_components
from ..config import Settings
from ..devices import (
    DeviceBook,
    DeviceView,
    build_views,
    human_time_ago,
    normalize_address,
)
from ..hotkeys import HOTKEY_SPECS, GlobalHotkeys
from ..paths import (
    APP_BUILD,
    APP_DISPLAY_NAME,
    APP_VERSION,
    app_root,
    data_root,
    ensure_runtime_dirs,
    logs_dir,
    resource,
)
from ..runner import LaunchConfig, ScrcpyRunner, Session, safe_filename
from ..updater import (
    UpdateStatus,
    check_for_updates_async,
    download_release,
    manifest_url,
    offline_mode_requested,
    sha256_file,
)
from .dialogs import ConfirmDialog, EditDeviceDialog, InfoDialog, TextInputDialog, WirelessPairDialog
from .docs import AboutPage, HelpPage
from .download import DownloadDialog
from .media import MediaPage
from .toolbox import ToolboxPage
from .updates import UpdateAvailableDialog, UpdateRequiredDialog
from .appearance import AppearancePage
from .theme import (
    COLORS,
    FONT_BODY,
    FONT_BOLD,
    FONT_BOLD_SMALL,
    FONT_H2,
    FONT_H3,
    FONT_MONO_SMALL,
    FONT_SMALL,
    FONT_TINY,
    FONT_TITLE,
    apply_theme,
    apply_font_scale,
    apply_ttk_styles,
    rgb_to_colorref,
    theme_choices,
    font_scale_label,
)
from .widgets import (
    Badge,
    Card,
    CheckField,
    Divider,
    EntryBox,
    GradientLine,
    LinkLabel,
    Pill,
    RoundedButton,
    ScrollFrame,
    SearchBox,
    SelectBox,
    SegmentedControl,
    add_menu_item,
    bind_tree,
    make_menu,
    status_color,
)

logger = logging.getLogger("android_mirror")
CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0


class _UiLogHandler(logging.Handler):
    def __init__(self, target_queue: queue.Queue) -> None:
        super().__init__()
        self.target_queue = target_queue

    def emit(self, record: logging.LogRecord) -> None:
        try:
            message = self.format(record)
        except Exception:  # pragma: no cover - defensive logging
            return
        self.target_queue.put(("log", record.levelno, message))


def _truncate(text: str, limit: int) -> str:
    text = (text or "").strip()
    if len(text) <= limit:
        return text
    return text[: max(1, limit - 1)] + "…"


def _parse_int(text: str, default: int, low: int = 0, high: int = 65535) -> int:
    try:
        number = int(str(text).strip())
    except (TypeError, ValueError):
        return default
    return max(low, min(high, number))


class MainWindow:
    def __init__(self, root: tk.Tk) -> None:
        ensure_runtime_dirs()
        self.root = root
        self._closing = False
        self._started = False
        self.settings = Settings.load()
        apply_theme(self.settings.theme)
        apply_font_scale(self.settings.font_scale)
        self.book = DeviceBook()
        self.components = discover_components()
        self.adb: AdbClient | None = None
        self.runner: ScrcpyRunner | None = None
        self.views: dict[str, DeviceView] = {}
        self.selected: set[str] = set()
        self.filter_mode = self.settings.filter_mode
        self.active_tab = "start"
        self.scanning = False
        self.starting = False
        self._auto_connect_started = False
        self._wireless_busy = False
        self._operations_busy = False
        self._enriching: set[str] = set()
        self._last_scan_had_error = False
        self._applied_snapshot: dict | None = None
        self._restart_pending: set[str] = set()
        self._screenshot_busy = False
        self._watchdog_job = None
        self._watchdog_busy = False
        self._hotkeys: GlobalHotkeys | None = None
        self._update_status: UpdateStatus | None = None
        self._update_source_label = "未检查"
        self._update_dialog = None
        self._update_blocked = False
        self._update_lock_label = None
        self._update_dialog = None
        self._update_auto_shown = False
        self._download_dialog = None
        self._release_check = None
        self._ui_ready = False
        self._ui_queue: queue.Queue = queue.Queue()
        self._log_queue: queue.Queue = queue.Queue()
        self._poll_job = None
        self._settings_job = None
        self._search_job = None
        self._toast_job = None
        self._toast_widget: tk.Label | None = None
        self._log_handler: logging.Handler | None = None
        self._file_handler: logging.Handler | None = None
        self._frames: dict[str, tk.Frame] = {}
        self._tab_widgets: dict[str, dict] = {}
        self._filter_widgets: dict[str, tk.Label] = {}
        self._icon_image = None

        self._configure_root()
        self._build_ui()
        self._setup_logging()
        self._bind_shortcuts()
        self._attach_setting_traces()
        self._load_remembered_into_views()
        self._render_all()
        self._poll_job = self.root.after(60, self._poll)
        self.root.protocol("WM_DELETE_WINDOW", self.request_close)
        self.root.after(180, self._startup)

    # ------------------------------------------------------------------ setup
    def _configure_root(self) -> None:
        root = self.root
        root.title(f"{APP_DISPLAY_NAME} · 多设备投屏工具")
        root.configure(bg=COLORS["bg"])
        screen_w = root.winfo_screenwidth()
        screen_h = root.winfo_screenheight()
        root.minsize(min(1060, max(880, screen_w - 16)), min(680, max(560, screen_h - 100)))
        apply_ttk_styles(root)
        try:
            icon_png = resource("icon-64.png")
            if icon_png.is_file():
                self._icon_image = tk.PhotoImage(file=str(icon_png))
                root.iconphoto(True, self._icon_image)
            icon_ico = resource("icon.ico")
            if icon_ico.is_file():
                root.iconbitmap(default=str(icon_ico))
        except tk.TclError:
            pass
        try:
            root.attributes("-alpha", 0.0)
        except tk.TclError:
            pass
        geometry = self.settings.geometry
        placed = False
        if geometry:
            match = re.match(r"^(\d{3,5})x(\d{3,5})([+-]\d{1,5})([+-]\d{1,5})$", geometry)
            if match:
                width, height, x, y = (int(match.group(i)) for i in range(1, 5))
                if width >= 1000 and height >= 600:
                    width = min(width, screen_w - 16)
                    height = min(height, screen_h - 80)
                    x = max(0, min(x, screen_w - width))
                    y = max(0, min(y, screen_h - height - 72))
                    root.geometry(f"{width}x{height}{x:+d}{y:+d}")
                    placed = True
        if not placed:
            width, height = 1180, 790
            width = min(width, screen_w - 24)
            height = min(height, screen_h - 80)
            x = max(12, (screen_w - width) // 2)
            if screen_h <= 920:
                y = 0
            else:
                y = max(12, (screen_h - height) // 2 - 8)
            root.geometry(f"{width}x{height}+{x}+{y}")
        root.after(80, self._reveal_window)

    def _reveal_window(self) -> None:
        if self._closing:
            return
        try:
            self.root.attributes("-alpha", 1.0)
            self.root.lift()
            self._apply_dark_titlebar()
        except tk.TclError:
            pass

    def _apply_dark_titlebar(self) -> None:
        """Match the Windows title bar to the dark UI (Win10/11)."""
        if os.name != "nt":
            return
        try:
            import ctypes

            user32 = ctypes.windll.user32
            dwmapi = ctypes.windll.dwmapi
            user32.GetParent.argtypes = [ctypes.c_void_p]
            user32.GetParent.restype = ctypes.c_void_p
            dwmapi.DwmSetWindowAttribute.argtypes = [
                ctypes.c_void_p,
                ctypes.c_uint,
                ctypes.c_void_p,
                ctypes.c_uint,
            ]
            dwmapi.DwmSetWindowAttribute.restype = ctypes.c_long
            hwnd = user32.GetParent(self.root.winfo_id()) or self.root.winfo_id()
            enabled = ctypes.c_int(1)
            for attribute in (20, 19):
                result = dwmapi.DwmSetWindowAttribute(
                    hwnd, attribute, ctypes.byref(enabled), ctypes.sizeof(enabled)
                )
                if result == 0:
                    break
            # Windows 11 also supports explicitly colored non-client areas.
            for attribute, bgr in (
                (35, rgb_to_colorref(COLORS["bg"])),
                (34, rgb_to_colorref(COLORS["border"])),
                (36, rgb_to_colorref(COLORS["text"])),
            ):
                dwmapi.DwmSetWindowAttribute(
                    hwnd, attribute, ctypes.byref(ctypes.c_int(bgr)), ctypes.sizeof(ctypes.c_int)
                )
        except Exception:
            pass

    def _setup_logging(self) -> None:
        ensure_runtime_dirs()
        logger.setLevel(logging.INFO)
        logger.propagate = False
        for handler in list(logger.handlers):
            logger.removeHandler(handler)
            try:
                handler.close()
            except Exception:
                pass
        formatter = logging.Formatter("%(asctime)s  %(message)s", datefmt="%H:%M:%S")
        queue_handler = _UiLogHandler(self._log_queue)
        queue_handler.setFormatter(formatter)
        logger.addHandler(queue_handler)
        self._log_handler = queue_handler
        try:
            log_file = logs_dir() / "android-mirror.log"
            file_handler = logging.handlers.RotatingFileHandler(
                log_file, maxBytes=1_500_000, backupCount=3, encoding="utf-8"
            )
            file_handler.setFormatter(
                logging.Formatter(
                    "%(asctime)s  %(levelname)-7s  %(message)s",
                    datefmt="%Y-%m-%d %H:%M:%S",
                )
            )
            logger.addHandler(file_handler)
            self._file_handler = file_handler
        except OSError:
            self._file_handler = None

    def _bind_shortcuts(self) -> None:
        self.root.bind("<F5>", lambda _e: self.refresh_devices())
        self.root.bind("<Control-Return>", lambda _e: self.start_casting())
        self.root.bind("<Control-Shift-S>", lambda _e: self.stop_all())
        self.root.bind("<Control-f>", lambda _e: self._focus_search())

    def _focus_search(self) -> None:
        try:
            self.search_box.entry.focus_set()
        except (AttributeError, tk.TclError):
            pass

    def _startup(self) -> None:
        if self._closing:
            return
        self._started = True
        self._ui_ready = True
        logger.info("当前版本：%s，开始扫描设备...", APP_VERSION)
        logger.info("程序目录：%s", app_root())
        if self.book.last_error:
            logger.warning("读取记忆设备失败：%s", self.book.last_error)
        self._update_component_ui()
        self._update_log_actions()
        if not self.components.ready:
            for error in self.components.errors:
                logger.error(error)
            self._notify("运行组件缺失，无法扫描设备", kind="error")
            self._update_actions()
            return
        self._init_tools()
        if self.settings.hotkeys_enabled:
            self._start_hotkeys(notify=False)
        self._schedule_watchdog()
        self._refresh_versions_async()
        threading.Thread(target=self._start_server_and_scan, name="adb-startup", daemon=True).start()
        self.root.after(900, self.show_download_hub)

    # -------------------------------------------------------------- download hub
    def show_download_hub(self) -> None:
        """Show version status plus one-click update and the domestic mirrors."""
        if self._closing:
            return
        if self._download_dialog is not None:
            try:
                if self._download_dialog.winfo_exists():
                    self._download_dialog.lift()
                    return
            except tk.TclError:
                pass
        self._download_dialog = DownloadDialog(
            self.root,
            open_link=self.open_download_link,
            on_update=self.start_self_update,
            on_recheck=lambda: self.check_release_update(self._download_dialog),
        )
        self._download_dialog.show()
        self.check_release_update(self._download_dialog)

    def check_release_update(self, dialog=None) -> None:
        import threading

        from ..selfupdate import check_for_release

        target = dialog or self._download_dialog
        if target is None:
            return
        try:
            target.set_checking()
        except (AttributeError, tk.TclError):
            pass

        def work() -> None:
            try:
                result = check_for_release()
            except Exception as exc:  # noqa: BLE001
                from ..selfupdate import UpdateCheck

                result = UpdateCheck(state="offline", error=str(exc))
            self._post(self._on_release_check, result, target)

        threading.Thread(target=work, name="release-check", daemon=True).start()

    def _on_release_check(self, result, dialog) -> None:
        self._release_check = result
        if self._closing:
            return
        if result.has_update and result.release is not None:
            logger.info("发现新版本：%s（当前 %s）", result.release.tag, result.version)
        elif result.state == "up_to_date":
            logger.info("版本检查：已是最新版本")
        else:
            logger.info("版本检查未完成（不影响使用）：%s", result.error or "-")
        try:
            if hasattr(self, "update_hint"):
                if result.has_update and result.release is not None:
                    self.update_hint.configure(
                        text=f"发现新版本 {result.release.tag}", fg=COLORS["accent_2"]
                    )
                elif result.state == "up_to_date":
                    self.update_hint.configure(
                        text=f"已是最新版本 v{result.current}", fg=COLORS["success"]
                    )
                else:
                    self.update_hint.configure(text="无法检查更新", fg=COLORS["muted_2"])
        except tk.TclError:
            pass
        try:
            if dialog is not None and dialog.winfo_exists():
                if result.has_update or result.state == "up_to_date":
                    dialog.set_check(result)
                else:
                    dialog.set_offline(result.error)
        except tk.TclError:
            pass

    def open_update_center(self) -> None:
        if self._download_dialog is not None:
            try:
                if self._download_dialog.winfo_exists():
                    self._download_dialog.lift()
                    self.check_release_update(self._download_dialog)
                    return
            except tk.TclError:
                pass
        self.show_download_hub()

    def open_mirrors_dialog(self) -> None:
        from .dialogs import MirrorLinksDialog

        dialog = MirrorLinksDialog(self.root, open_link=self.open_download_link)
        dialog.show()

    def start_self_update(self) -> None:
        import threading

        from ..selfupdate import download_exe, is_frozen, launch_updater

        result = getattr(self, "_release_check", None)
        dialog = self._download_dialog
        if not (result and result.has_update and result.release):
            if dialog is not None:
                try:
                    dialog.finish_progress(False, "没有可用的自动更新，请使用网盘下载。")
                except (AttributeError, tk.TclError):
                    pass
            return
        if not is_frozen():
            self._notify("源码运行时无法自动替换，请使用打包后的 exe", kind="warning")
            return
        download_dir = data_root() / "updates"
        dialog_ref = dialog

        def progress(received: int, total: int) -> None:
            if dialog_ref is not None:
                dialog_ref.update_progress(received, total)

        def work() -> None:
            try:
                if dialog_ref is not None:
                    dialog_ref.begin_progress("正在下载新版本…")
                path = download_exe(
                    result.release,
                    download_dir,
                    on_progress=lambda r, t: self._post(progress, r, t),
                )
            except Exception as exc:  # noqa: BLE001
                logger.error("自动更新下载失败：%s", exc)
                if dialog_ref is not None:
                    self._post(
                        dialog_ref.finish_progress,
                        False,
                        f"下载失败：{exc}，请试试国内网盘。",
                    )
                return
            self._post(self._apply_self_update, path, result.release.tag)

        threading.Thread(target=work, name="update-download", daemon=True).start()

    def _apply_self_update(self, new_exe, tag: str) -> None:
        from ..selfupdate import current_executable, launch_updater

        dialog = self._download_dialog
        current = current_executable()
        helper = current.with_name("updater.exe")
        try:
            if dialog is not None:
                dialog.finish_progress(True, "下载完成，正在替换并重新打开新版本…")
            if not helper.is_file():
                # One release shipped without the helper: drop it next to the exe
                # so the download still ends in a working update.
                helper = self._extract_updater_helper(current)
            logger.info("启动更新器替换程序：%s", tag)
            launch_updater(helper, current, new_exe)
            self.root.after(500, self._finish_close)
        except Exception as exc:  # noqa: BLE001
            logger.error("自动更新启动失败：%s", exc)
            self._notify(f"自动更新失败：{exc}，请使用网盘手动下载", kind="error")
            try:
                if dialog is not None:
                    dialog.finish_progress(False, f"自动更新失败：{exc}")
            except tk.TclError:
                pass

    def _extract_updater_helper(self, current) -> Path:
        import sys

        from ..runner import safe_filename

        bundle = getattr(sys, "_MEIPASS", None)
        if not bundle:
            raise RuntimeError("缺少 updater.exe")
        source = Path(bundle) / "updater.exe"
        target = current.with_name("updater.exe")
        if not source.is_file():
            raise RuntimeError("缺少 updater.exe，请使用网盘手动下载")
        import uuid

        temporary = current.with_name(f"updater_{uuid.uuid4().hex}.exe")
        temporary.write_bytes(source.read_bytes())
        try:
            temporary.replace(target)
        except OSError:
            temporary.unlink(missing_ok=True)
            raise
        logger.info("已从程序内释放 updater.exe（%s）", safe_filename(target.name))
        return target

    def open_download_link(self, url: str, name: str = "") -> None:
        if not url:
            return
        logger.info("打开下载入口：%s（%s）", name or "下载", url)
        try:
            os.startfile(url)  # type: ignore[attr-defined]
        except OSError:
            webbrowser.open(url)

    def _init_tools(self) -> None:
        if not self.components.ready:
            self.adb = None
            self.runner = None
            return
        self.adb = AdbClient(self.components.adb, log=self.log)
        active = self.runner.active_serials() if self.runner else set()
        if self.runner is None or not active:
            self.runner = ScrcpyRunner(
                self.components.scrcpy,
                on_session_end=self._on_session_end,
            )
        self._update_actions()

    # ------------------------------------------------------ automation / hotkeys
    def _start_hotkeys(self, notify: bool = True) -> bool:
        if self._hotkeys and self._hotkeys.running:
            return True
        self._hotkeys = GlobalHotkeys(
            {
                "start_stop": lambda: self._post(self._hotkey_toggle_casting),
                "screenshot": lambda: self._post(self.capture_selected_screenshots),
                "toggle_window": lambda: self._post(self._hotkey_toggle_window),
            }
        )
        ok = self._hotkeys.start()
        if ok:
            logger.info(
                "全局热键已启用：%s 开始/停止 · %s 截图 · %s 显示/最小化",
                "Ctrl+Alt+S",
                "Ctrl+Alt+P",
                "Ctrl+Alt+M",
            )
            if self._hotkeys.failed:
                logger.warning("部分热键被占用：%s", "、".join(self._hotkeys.failed))
            if notify:
                self._notify("全局热键已启用", kind="success")
        else:
            logger.warning("全局热键注册失败，可能已被其他程序占用")
            if notify:
                self._notify("全局热键注册失败，可能已被其他程序占用", kind="warning")
        return ok

    def _stop_hotkeys(self) -> None:
        if self._hotkeys:
            self._hotkeys.stop()
            self._hotkeys = None
            logger.info("全局热键已停用")

    def _hotkey_toggle_casting(self) -> None:
        if self._update_auto_shown:
            return
        if self.runner and self.runner.active_serials():
            self.stop_all()
        else:
            self.start_casting()

    def _hotkey_toggle_window(self) -> None:
        try:
            if self.root.state() == "iconic":
                self.root.deiconify()
                self.root.lift()
                self.root.focus_force()
            else:
                self.root.iconify()
        except tk.TclError:
            pass

    def set_hotkeys(self, enabled: bool) -> None:
        self.settings.hotkeys_enabled = bool(enabled)
        try:
            self.settings.save()
        except OSError as exc:
            logger.warning("保存热键设置失败：%s", exc)
        if enabled:
            self._start_hotkeys(notify=True)
        else:
            self._stop_hotkeys()
            self._notify("全局热键已关闭", kind="info")

    def _schedule_watchdog(self) -> None:
        if self._closing:
            return
        if self._watchdog_job:
            try:
                self.root.after_cancel(self._watchdog_job)
            except tk.TclError:
                pass
        self._watchdog_job = self.root.after(30_000, self._watchdog_tick)

    def _watchdog_tick(self) -> None:
        self._watchdog_job = None
        if self._closing:
            return
        if (
            self.settings.watchdog_enabled
            and self.adb is not None
            and not self.scanning
            and not self.starting
            and not self._watchdog_busy
        ):
            offline = [
                view
                for view in self.views.values()
                if view.remembered
                and view.wireless
                and view.state in {"offline", ""}
            ]
            offline.sort(key=lambda item: item.last_seen or "", reverse=True)
            targets = offline[:3]
            if targets:
                adb = self.adb
                self._watchdog_busy = True

                def work() -> None:
                    connected = 0
                    for view in targets:
                        try:
                            ok, message = adb.connect(view.address, timeout=8)
                        except Exception as exc:  # noqa: BLE001
                            ok, message = False, str(exc)
                        if ok:
                            connected += 1
                            logger.info("看门狗自动重连成功：%s", view.address)
                            try:
                                props = adb.get_properties_summary(view.address)
                                self._post(self._remember_connection, view.address, props)
                            except Exception:  # noqa: BLE001
                                pass
                        else:
                            logger.debug(
                                "看门狗重连失败：%s（%s）",
                                view.address,
                                _truncate(message, 80),
                            )
                    self._post(self._watchdog_finish, connected)

                threading.Thread(target=work, name="watchdog", daemon=True).start()
        self._schedule_watchdog()

    def _watchdog_finish(self, connected: int) -> None:
        self._watchdog_busy = False
        if self._closing:
            return
        if connected:
            self._notify(f"看门狗已自动重连 {connected} 台设备", kind="info")
            self.refresh_devices()

    def set_watchdog(self, enabled: bool) -> None:
        self.settings.watchdog_enabled = bool(enabled)
        try:
            self.settings.save()
        except OSError as exc:
            logger.warning("保存看门狗设置失败：%s", exc)
        if enabled:
            self._notify("断线看门狗已开启，每 30 秒检查一次", kind="success")
            self._schedule_watchdog()
        else:
            if self._watchdog_job:
                try:
                    self.root.after_cancel(self._watchdog_job)
                except tk.TclError:
                    pass
                self._watchdog_job = None
            self._notify("断线看门狗已关闭", kind="info")

    def _start_server_and_scan(self) -> None:
        adb = self.adb
        if not adb:
            return
        if not adb.start_server():
            self._post(self._notify, "ADB 服务启动失败，请检查组件或端口占用", "error")
            return
        if self.components.scrcpy_version:
            logger.info(
                "组件就绪：scrcpy %s · ADB %s",
                self.components.scrcpy_version or "?",
                self.components.adb_version or "就绪",
            )
        self._post(self.refresh_devices, True)

    def _refresh_versions_async(self) -> None:
        if not self.components.ready:
            return

        def work() -> None:
            self.components.refresh_versions()
            self._post(self._on_versions_refreshed)

        threading.Thread(target=work, name="component-versions", daemon=True).start()

    def _on_versions_refreshed(self) -> None:
        if self._closing:
            return
        self._update_component_ui()
        try:
            self.about_page.refresh()
        except tk.TclError:
            pass

    # -------------------------------------------------------------------- UI
    def _build_ui(self) -> None:
        GradientLine(self.root, height=2).pack(fill="x")
        self._build_header()
        self._body = tk.Frame(self.root, bg=COLORS["bg"])
        self._body.pack(fill="both", expand=True)
        self._body.grid_rowconfigure(0, weight=1)
        self._body.grid_columnconfigure(0, minsize=340, weight=0)
        self._body.grid_columnconfigure(1, weight=1)
        self._build_sidebar()
        self._build_right()
        self._build_toast()

    def _build_header(self) -> None:
        header = tk.Frame(self.root, bg=COLORS["bg"], height=76)
        header.pack(fill="x")
        header.pack_propagate(False)
        inner = tk.Frame(header, bg=COLORS["bg"])
        inner.pack(fill="both", expand=True, padx=20, pady=12)

        icon_path = resource("icon-44.png")
        if icon_path.is_file():
            try:
                self._header_icon = tk.PhotoImage(file=str(icon_path))
                logo = tk.Label(inner, image=self._header_icon, bg=COLORS["bg"], bd=0)
            except tk.TclError:
                logo = self._fallback_logo(inner)
        else:
            logo = self._fallback_logo(inner)
        logo.pack(side="left", padx=(0, 12))

        brand = tk.Frame(inner, bg=COLORS["bg"])
        brand.pack(side="left", fill="y")
        name_row = tk.Frame(brand, bg=COLORS["bg"])
        name_row.pack(anchor="w", pady=(1, 0))
        tk.Label(
            name_row,
            text="安卓投屏",
            bg=COLORS["bg"],
            fg=COLORS["text"],
            font=(FONT_TITLE[0], 15, "bold"),
        ).pack(side="left")
        tk.Label(
            name_row,
            text="FREE",
            bg=COLORS["free_bg"],
            fg=COLORS["accent_2"],
            font=(FONT_BOLD_SMALL[0], 7, "bold"),
            padx=6,
            pady=2,
        ).pack(side="left", padx=(8, 0))
        tk.Label(
            brand,
            text="多设备投屏 · 无线连接 · 设备记忆",
            bg=COLORS["bg"],
            fg=COLORS["muted_2"],
            font=FONT_TINY,
        ).pack(anchor="w", pady=(1, 0))

        right = tk.Frame(inner, bg=COLORS["bg"])
        right.pack(side="right", fill="y")

        # Live casting status chip.
        self.cast_chip = tk.Frame(
            right,
            bg=COLORS["card"],
            highlightthickness=1,
            highlightbackground=COLORS["border_soft"],
        )
        self.cast_chip.pack(side="right", padx=(8, 0), pady=(2, 0))
        self.cast_chip_dot = tk.Label(
            self.cast_chip,
            text="●",
            bg=COLORS["card"],
            fg=COLORS["muted_2"],
            font=(FONT_SMALL[0], 8),
        )
        self.cast_chip_dot.pack(side="left", padx=(9, 5), pady=5)
        self.cast_chip_label = tk.Label(
            self.cast_chip,
            text="空闲",
            bg=COLORS["card"],
            fg=COLORS["muted"],
            font=FONT_BOLD_SMALL,
        )
        self.cast_chip_label.pack(side="left", padx=(0, 10), pady=5)

        self.component_chip = tk.Frame(
            right,
            bg=COLORS["card"],
            highlightthickness=1,
            highlightbackground=COLORS["border"],
            cursor="hand2",
        )
        self.component_chip.pack(side="right", padx=(0, 8), pady=(2, 0))
        self.component_dot = tk.Label(
            self.component_chip,
            text="●",
            bg=COLORS["card"],
            fg=COLORS["muted"],
            font=(FONT_SMALL[0], 8),
        )
        self.component_dot.pack(side="left", padx=(9, 4), pady=5)
        self.component_label = tk.Label(
            self.component_chip,
            text="正在检测组件…",
            bg=COLORS["card"],
            fg=COLORS["muted"],
            font=FONT_BOLD_SMALL,
        )
        self.component_label.pack(side="left", padx=(0, 10), pady=5)
        self.component_chip.bind("<Button-1>", lambda _e: self.recheck_components())
        self.component_label.bind("<Button-1>", lambda _e: self.recheck_components())
        self.component_dot.bind("<Button-1>", lambda _e: self.recheck_components())

        tk.Label(
            right,
            text=f"v{APP_VERSION}",
            bg=COLORS["bg"],
            fg=COLORS["muted_2"],
            font=FONT_TINY,
        ).pack(side="right", padx=(0, 12), pady=(3, 0))

    def _fallback_logo(self, parent: tk.Misc) -> tk.Label:
        return tk.Label(
            parent,
            text="投",
            bg=COLORS["accent"],
            fg=COLORS["accent_ink"],
            font=(FONT_H2[0], 17, "bold"),
            width=2,
            height=1,
            padx=4,
            pady=5,
        )

    def _build_sidebar(self) -> None:
        panel = tk.Frame(
            self._body,
            bg=COLORS["panel"],
            highlightthickness=1,
            highlightbackground=COLORS["border"],
        )
        panel.grid(row=0, column=0, sticky="nsew", padx=(18, 0), pady=(0, 16))
        self.sidebar = panel

        head = tk.Frame(panel, bg=COLORS["panel"])
        head.pack(fill="x", padx=14, pady=(14, 0))
        title_row = tk.Frame(head, bg=COLORS["panel"])
        title_row.pack(fill="x")
        tk.Label(
            title_row,
            text="设备列表",
            bg=COLORS["panel"],
            fg=COLORS["text"],
            font=FONT_H2,
        ).pack(side="left")
        self.device_count_badge = Badge(
            title_row, "0", fg=COLORS["accent_2"], bg=COLORS["accent_soft"], padx=7, pady=1
        )
        self.device_count_badge.pack(side="left", padx=(8, 0))
        self.refresh_button = RoundedButton(
            title_row,
            "刷新",
            self.refresh_devices,
            kind="ghost",
            width=64,
            height=28,
            font=FONT_SMALL,
            parent_bg=COLORS["panel"],
        )
        self.refresh_button.pack(side="right")
        tk.Label(
            head,
            text="USB 调试设备与记忆 IP 会同时显示",
            bg=COLORS["panel"],
            fg=COLORS["muted_2"],
            font=FONT_TINY,
        ).pack(anchor="w", pady=(2, 0))

        self.search_var = tk.StringVar()
        self.search_box = SearchBox(head, self.search_var, "搜索名称 / IP / 型号")
        self.search_box.pack(fill="x", pady=(11, 7))
        self.search_var.trace_add("write", lambda *_args: self._on_search_changed())

        filters = tk.Frame(head, bg=COLORS["panel"])
        filters.pack(fill="x", pady=(0, 3))
        for mode, text in (("all", "全部"), ("online", "在线"), ("memory", "记忆")):
            pill = Pill(
                filters,
                text,
                lambda m=mode: self._set_filter(m),
                bg=COLORS["panel"],
                accent=COLORS["accent_2"] if mode != "memory" else COLORS["warning"],
                font=FONT_BOLD_SMALL,
                padx=12,
                pady=3,
            )
            pill.pack(side="left", padx=(0, 4))
            self._filter_widgets[mode] = pill
        self.memory_hint = tk.Label(
            filters,
            text="★ 已记忆",
            bg=COLORS["panel"],
            fg=COLORS["muted_2"],
            font=FONT_TINY,
        )
        self.memory_hint.pack(side="right", padx=(2, 0))
        self._refresh_filter_widgets()

        Divider(panel, bg=COLORS["border_soft"]).pack(fill="x", padx=14, pady=(8, 0))

        footer = tk.Frame(panel, bg=COLORS["panel"])
        footer.pack(side="bottom", fill="x", padx=14, pady=(0, 12))
        Divider(footer, bg=COLORS["border_soft"]).pack(fill="x", pady=(0, 8))
        row = tk.Frame(footer, bg=COLORS["panel"])
        row.pack(fill="x")
        self.selected_count_label = tk.Label(
            row,
            text="已选 0 台",
            bg=COLORS["panel"],
            fg=COLORS["text_soft"],
            font=FONT_BOLD_SMALL,
        )
        self.selected_count_label.pack(side="left")
        LinkLabel(
            row,
            "清空",
            self._clear_selection,
            fg=COLORS["muted"],
            bg=COLORS["panel"],
            font=FONT_TINY,
        ).pack(side="right")
        self.batch_btn = RoundedButton(
            row,
            "批量选择",
            self._show_batch_menu,
            kind="ghost",
            width=82,
            height=24,
            font=FONT_TINY,
            parent_bg=COLORS["panel"],
        )
        self.batch_btn.pack(side="right", padx=(0, 8))
        self.auto_connect_var = tk.BooleanVar(value=self.settings.auto_connect_memory)
        self.auto_connect_check = CheckField(
            footer,
            "启动时自动连接记忆设备",
            self.auto_connect_var,
            bg=COLORS["panel"],
            font=FONT_TINY,
        )
        self.auto_connect_check.pack(anchor="w", pady=(6, 0))
        tk.Label(
            footer,
            text="离线记忆设备也可勾选，启动时会自动尝试重连",
            bg=COLORS["panel"],
            fg=COLORS["muted_2"],
            font=FONT_TINY,
            justify="left",
        ).pack(anchor="w", pady=(3, 0))

        self.device_scroll = ScrollFrame(panel, bg=COLORS["panel"], scrollbar=True)
        self.device_scroll.pack(fill="both", expand=True, padx=(9, 5), pady=(3, 5))
        self.device_list = self.device_scroll.inner

    def _build_right(self) -> None:
        right = tk.Frame(self._body, bg=COLORS["bg"])
        right.grid(row=0, column=1, sticky="nsew", padx=(14, 18), pady=(0, 16))
        right.grid_columnconfigure(0, weight=1)
        right.grid_rowconfigure(1, weight=1)
        self.right = right

        tabs = tk.Frame(right, bg=COLORS["bg"], height=45)
        tabs.pack(fill="x")
        tabs.pack_propagate(False)
        nav = tk.Frame(tabs, bg=COLORS["bg"])
        nav.pack(side="left", fill="y")
        for key, text in (
            ("start", "启动投屏"),
            ("media", "媒体中心"),
            ("tools", "工具箱"),
            ("help", "软件使用说明"),
            ("about", "关于和更新"),
            ("skin", "皮肤设置"),
        ):
            holder = tk.Frame(nav, bg=COLORS["bg"])
            holder.pack(side="left", padx=(0, 6), fill="y")
            label = tk.Label(
                holder,
                text=text,
                bg=COLORS["bg"],
                fg=COLORS["muted"],
                font=FONT_BOLD,
                cursor="hand2",
                padx=14,
                pady=11,
            )
            label.pack(fill="x")
            underline = tk.Frame(holder, bg=COLORS["bg"], height=2)
            underline.pack(fill="x")
            label.bind("<Button-1>", lambda _e, k=key: self.show_tab(k))
            self._tab_widgets[key] = {
                "holder": holder,
                "label": label,
                "underline": underline,
                "base_text": text,
                "parent": nav,
            }

        self.workspace = tk.Frame(right, bg=COLORS["bg"])
        self.log_host = tk.Frame(right, bg=COLORS["bg"])
        self.log_host.pack(side="bottom", fill="x", pady=(12, 0))
        self.workspace.pack(fill="both", expand=True)

        self.start_page = tk.Frame(self.workspace, bg=COLORS["bg"])
        self._build_start_page()
        self.media_page = MediaPage(self.workspace, self)
        self.help_page = HelpPage(self.workspace)
        self.about_page = AboutPage(self.workspace, self)
        self.appearance_page = AppearancePage(self.workspace, self)
        self.toolbox_page = ToolboxPage(self.workspace, self)
        self._frames = {
            "start": self.start_page,
            "media": self.media_page,
            "tools": self.toolbox_page,
            "help": self.help_page,
            "about": self.about_page,
            "skin": self.appearance_page,
        }
        self._show_tab_no_event("start")

        self._build_log_panel(self.log_host)
        self.show_tab(self.active_tab, log_event=False)

    def _build_start_page(self) -> None:
        scroll = ScrollFrame(self.start_page, bg=COLORS["bg"], scrollbar=True)
        scroll.pack(fill="both", expand=True)
        self.start_scroll = scroll
        page = tk.Frame(scroll.inner, bg=COLORS["bg"])
        page.pack(fill="both", expand=True, padx=(0, 8), pady=(0, 6))
        self.start_content = page
        self._build_hero(page)
        columns = tk.Frame(page, bg=COLORS["bg"])
        columns.pack(fill="both", expand=True, pady=(8, 0))
        columns.grid_columnconfigure(0, weight=1, uniform="start-col")
        columns.grid_columnconfigure(1, weight=1, uniform="start-col")
        left = tk.Frame(columns, bg=COLORS["bg"])
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        right = tk.Frame(columns, bg=COLORS["bg"])
        right.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        self._build_device_info_card(left)
        self._build_wireless_card(left)
        self._build_launch_card(right)

    def _build_hero(self, parent: tk.Misc) -> None:
        hero = tk.Frame(
            parent,
            bg=COLORS["hero_bg"],
            highlightthickness=1,
            highlightbackground=COLORS["hero_border"],
        )
        hero.pack(fill="x")
        inner = tk.Frame(hero, bg=COLORS["hero_bg"])
        inner.pack(fill="both", expand=True, padx=16, pady=9)

        actions = tk.Frame(inner, bg=COLORS["hero_bg"])
        actions.pack(side="right", fill="y")
        self.start_btn = RoundedButton(
            actions,
            "开启投屏",
            self.start_casting,
            kind="primary",
            width=170,
            height=42,
            icon="▶",
            parent_bg=COLORS["hero_bg"],
        )
        self.start_btn.pack(side="left", padx=(0, 8))
        self.stop_btn = RoundedButton(
            actions,
            "停止全部",
            self.stop_all,
            kind="secondary",
            width=94,
            height=42,
            parent_bg=COLORS["hero_bg"],
        )
        self.stop_btn.pack(side="left")
        self.stop_btn.set_enabled(False)

        left = tk.Frame(inner, bg=COLORS["hero_bg"])
        left.pack(side="left", fill="both", expand=True)
        eyebrow = tk.Frame(left, bg=COLORS["hero_bg"])
        eyebrow.pack(anchor="w")
        tk.Label(
            eyebrow,
            text="启动投屏区",
            bg=COLORS["hero_bg"],
            fg=COLORS["accent_2"],
            font=FONT_BOLD_SMALL,
        ).pack(side="left")
        tk.Label(
            eyebrow,
            text="  /  MULTI DEVICE",
            bg=COLORS["hero_bg"],
            fg=COLORS["accent_dim"],
            font=(FONT_TINY[0], 7),
        ).pack(side="left", pady=(1, 0))
        self.hero_state = tk.Label(
            eyebrow,
            text="是否开启投屏：否",
            bg=COLORS["hero_bg"],
            fg=COLORS["muted_2"],
            font=FONT_TINY,
            anchor="w",
        )
        self.hero_state.pack(side="left", padx=(14, 0), pady=(1, 0))
        self.hero_title = tk.Label(
            left,
            text="选择设备，开始多设备投屏",
            bg=COLORS["hero_bg"],
            fg=COLORS["text"],
            font=FONT_H2,
            anchor="w",
        )
        self.hero_title.pack(anchor="w", pady=(3, 0))
        self.hero_detail = tk.Label(
            left,
            text="从左侧勾选一台或多台设备，投屏窗口会独立打开。",
            bg=COLORS["hero_bg"],
            fg=COLORS["muted"],
            font=FONT_TINY,
            anchor="w",
            justify="left",
        )
        self.hero_detail.pack(anchor="w", pady=(2, 0))

    def _build_device_info_card(self, parent: tk.Misc) -> None:
        card = Card(parent, padx=14, pady=10)
        card.pack(fill="x")
        self.device_card = card
        header = tk.Frame(card.body, bg=COLORS["panel"])
        header.pack(fill="x")
        tk.Frame(header, bg=COLORS["accent_2"], width=3, height=14).pack(side="left", padx=(0, 7))
        tk.Label(
            header,
            text="设备信息",
            bg=COLORS["panel"],
            fg=COLORS["text"],
            font=FONT_H3,
        ).pack(side="left")
        self.device_card_subtitle = tk.StringVar(value="未选择")
        self.device_card_subtitle_label = tk.Label(
            header,
            textvariable=self.device_card_subtitle,
            bg=COLORS["panel"],
            fg=COLORS["muted_2"],
            font=FONT_TINY,
        )
        self.device_card_subtitle_label.pack(side="right", padx=(0, 9))
        LinkLabel(
            header,
            "查询详情",
            self.query_selected_info,
            fg=COLORS["accent"],
            bg=COLORS["panel"],
            font=FONT_TINY,
        ).pack(side="right", padx=(0, 10))

        info = tk.Frame(card.body, bg=COLORS["panel"])
        info.pack(fill="x", pady=(7, 0))
        self.info_model_value = tk.StringVar(value="—")
        self.info_android_value = tk.StringVar(value="—")
        self.info_conn_value = tk.StringVar(value="—")
        for column in range(3):
            info.grid_columnconfigure(column, weight=1, uniform="device-info")
        for column, (label, variable) in enumerate(
            (
                ("设备型号", self.info_model_value),
                ("安卓版本", self.info_android_value),
                ("连接方式", self.info_conn_value),
            )
        ):
            cell = tk.Frame(info, bg=COLORS["panel"])
            cell.grid(row=0, column=column, sticky="nsew", padx=(0 if column == 0 else 8, 0))
            tk.Label(
                cell,
                text=label,
                bg=COLORS["panel"],
                fg=COLORS["muted_2"],
                font=FONT_TINY,
                anchor="w",
            ).pack(fill="x")
            tk.Label(
                cell,
                textvariable=variable,
                bg=COLORS["panel"],
                fg=COLORS["text_soft"],
                font=FONT_SMALL,
                anchor="w",
                justify="left",
                wraplength=105,
            ).pack(fill="x", pady=(1, 0))
        actions = tk.Frame(card.body, bg=COLORS["panel"])
        actions.pack(fill="x", pady=(7, 0))
        self.text_input_btn = RoundedButton(
            actions,
            "文字输入",
            self.open_text_input,
            kind="secondary",
            width=92,
            height=30,
            font=FONT_SMALL,
            parent_bg=COLORS["panel"],
        )
        self.text_input_btn.pack(side="left")
        self.query_btn = RoundedButton(
            actions,
            "查询信息",
            self.query_selected_info,
            kind="ghost",
            width=84,
            height=30,
            font=FONT_SMALL,
            parent_bg=COLORS["panel"],
        )
        self.query_btn.pack(side="left", padx=(6, 0))
        self.screenshot_btn = RoundedButton(
            actions,
            "截图",
            self.capture_selected_screenshots,
            kind="ghost",
            width=62,
            height=30,
            font=FONT_SMALL,
            parent_bg=COLORS["panel"],
        )
        self.screenshot_btn.pack(side="left", padx=(6, 0))

    def _build_wireless_card(self, parent: tk.Misc) -> None:
        card = Card(parent, padx=14, pady=10)
        card.pack(fill="x", pady=(12, 0))
        self.wireless_card = card
        header = tk.Frame(card.body, bg=COLORS["panel"])
        header.pack(fill="x")
        tk.Frame(header, bg=COLORS["accent"], width=3, height=14).pack(side="left", padx=(0, 7))
        tk.Label(
            header,
            text="无线连接",
            bg=COLORS["panel"],
            fg=COLORS["text"],
            font=FONT_H3,
        ).pack(side="left")
        header_actions = tk.Frame(header, bg=COLORS["panel"])
        header_actions.pack(side="right")
        LinkLabel(
            header_actions,
            "无线配对",
            self.open_wireless_pairing,
            fg=COLORS["accent_2"],
            bg=COLORS["panel"],
            font=FONT_TINY,
        ).pack(side="left", padx=(0, 8))
        Badge(
            header_actions,
            "ADB TCP",
            fg=COLORS["blue"],
            bg=COLORS["chip_bg"],
            font=FONT_TINY,
            padx=7,
            pady=1,
        ).pack(side="left")

        button_row = tk.Frame(card.body, bg=COLORS["panel"])
        button_row.pack(fill="x", pady=(7, 0))
        self.usb_wifi_btn = RoundedButton(
            button_row,
            "一键有线转无线",
            self.usb_to_wireless,
            kind="secondary",
            width=148,
            height=30,
            font=FONT_SMALL,
            parent_bg=COLORS["panel"],
        )
        self.usb_wifi_btn.pack(side="left")
        self.disconnect_btn = RoundedButton(
            button_row,
            "断开当前无线连接",
            self.disconnect_wireless,
            kind="ghost",
            width=136,
            height=30,
            font=FONT_SMALL,
            parent_bg=COLORS["panel"],
        )
        self.disconnect_btn.pack(side="left", padx=(6, 0))

        Divider(card.body, bg=COLORS["border_soft"]).pack(fill="x", pady=(8, 6))
        ip_label_row = tk.Frame(card.body, bg=COLORS["panel"])
        ip_label_row.pack(fill="x")
        tk.Label(
            ip_label_row,
            text="输入 IP 连接设备 · 自定义端口",
            bg=COLORS["panel"],
            fg=COLORS["muted"],
            font=FONT_TINY,
        ).pack(side="left")
        tk.Label(
            ip_label_row,
            text="端口同时用于一键有线转无线",
            bg=COLORS["panel"],
            fg=COLORS["muted_2"],
            font=(FONT_TINY[0], 7),
        ).pack(side="right")
        ip_row = tk.Frame(card.body, bg=COLORS["panel"])
        ip_row.pack(fill="x", pady=(3, 0))
        self.ip_var = tk.StringVar()
        self.port_var = tk.StringVar(value=self.settings.port)
        self.ip_entry = EntryBox(
            ip_row,
            self.ip_var,
            width=12,
            suffix="",
            bg=COLORS["panel"],
            font=FONT_SMALL,
        )
        self.ip_entry.pack(side="left", fill="x", expand=True)
        tk.Label(
            ip_row,
            text=":",
            bg=COLORS["panel"],
            fg=COLORS["muted_2"],
            font=FONT_SMALL,
        ).pack(side="left", padx=(6, 6))
        self.port_entry = EntryBox(
            ip_row,
            self.port_var,
            width=6,
            suffix="",
            bg=COLORS["panel"],
            font=FONT_SMALL,
            justify="center",
        )
        self.port_entry.pack(side="left", ipady=0)
        self.connect_btn = RoundedButton(
            ip_row,
            "连接",
            self.connect_from_entry,
            kind="primary",
            width=64,
            height=30,
            font=FONT_SMALL,
            parent_bg=COLORS["panel"],
        )
        self.connect_btn.pack(side="left", padx=(6, 0))

        self.wireless_status = tk.Label(
            card.body,
            text="同一 Wi-Fi 下可用；连接成功会自动记忆 IP 与端口。",
            bg=COLORS["panel"],
            fg=COLORS["muted_2"],
            font=FONT_TINY,
            justify="left",
            anchor="w",
            wraplength=340,
        )
        self.wireless_status.pack(fill="x", pady=(5, 0))

    def _build_launch_card(self, parent: tk.Misc) -> None:
        card = Card(parent, padx=14, pady=11)
        card.pack(fill="x")
        self.launch_card = card
        header = tk.Frame(card.body, bg=COLORS["panel"])
        header.pack(fill="x")
        tk.Frame(header, bg=COLORS["accent_2"], width=3, height=14).pack(side="left", padx=(0, 7))
        header_text = tk.Frame(header, bg=COLORS["panel"])
        header_text.pack(side="left", fill="x", expand=True)
        tk.Label(
            header_text,
            text="启动参数",
            bg=COLORS["panel"],
            fg=COLORS["text"],
            font=FONT_H3,
            anchor="w",
        ).pack(anchor="w")
        tk.Label(
            header_text,
            text="参数在选择后立即保存，下次启动生效；投屏中可点“应用并重启”",
            bg=COLORS["panel"],
            fg=COLORS["muted_2"],
            font=FONT_TINY,
            anchor="w",
        ).pack(anchor="w", pady=(2, 0))

        # Shown while casting: current params vs. pending changes + re-apply.
        self.apply_banner = tk.Frame(
            card.body,
            bg=COLORS["banner_bg"],
            highlightthickness=1,
            highlightbackground=COLORS["accent_dim"],
        )
        self.apply_hint_label = tk.Label(
            self.apply_banner,
            text="",
            bg=COLORS["banner_bg"],
            fg=COLORS["warning"],
            font=FONT_TINY,
            anchor="w",
        )
        self.restart_btn = RoundedButton(
            self.apply_banner,
            "应用并重启",
            self.restart_casting,
            kind="primary",
            width=104,
            height=26,
            font=FONT_TINY,
            parent_bg=COLORS["banner_bg"],
        )
        self.restart_btn.pack(side="right", padx=6, pady=4)
        self.apply_hint_label.pack(side="left", fill="x", expand=True, padx=(10, 0), pady=6)

        # Shown when the running version is below the manifest's min_supported.
        self.update_banner = tk.Frame(
            card.body,
            bg=COLORS["danger_dim"],
            highlightthickness=1,
            highlightbackground=COLORS["danger"],
        )
        self.update_banner_label = tk.Label(
            self.update_banner,
            text="当前版本已停止支持，更新后才能继续投屏",
            bg=COLORS["danger_dim"],
            fg=COLORS["danger"],
            font=FONT_TINY,
            anchor="w",
            justify="left",
        )
        self.update_banner_btn = RoundedButton(
            self.update_banner,
            "去更新",
            self.show_update_required,
            kind="danger",
            width=76,
            height=26,
            font=FONT_TINY,
            parent_bg=COLORS["danger_dim"],
        )
        self.update_banner_btn.pack(side="right", padx=6, pady=4)
        self.update_banner_label.pack(side="left", fill="x", expand=True, padx=(10, 0), pady=6)

        presets = tk.Frame(card.body, bg=COLORS["panel"])
        presets.pack(fill="x", pady=(9, 0))
        self.presets_frame = presets
        self.launch_summary_badge = Badge(
            presets,
            "",
            fg=COLORS["accent_2"],
            bg=COLORS["chip_bg"],
            font=FONT_TINY,
            padx=5,
            pady=1,
        )
        self.launch_summary_badge.pack(side="right", padx=(4, 0))
        tk.Label(
            presets,
            text="预设",
            bg=COLORS["panel"],
            fg=COLORS["muted"],
            font=FONT_TINY,
        ).pack(side="left", padx=(0, 6))
        preset_specs = (
            ("流畅", {"bitrate": "2M", "fps": "15", "resolution": "1280"}),
            ("均衡", {"bitrate": "4M", "fps": "30", "resolution": "1280"}),
            ("高清", {"bitrate": "8M", "fps": "60", "resolution": "1600"}),
            ("原画", {"bitrate": "16M", "fps": "60", "resolution": "native"}),
        )
        for label, values in preset_specs:
            pill = Pill(
                presets,
                label,
                lambda values=values, label=label: self._apply_preset(label, values),
                bg=COLORS["panel"],
                accent=COLORS["accent"],
                font=FONT_TINY,
                padx=10,
                pady=3,
            )
            pill.pack(side="left", padx=(0, 5))

        mode_label = tk.Frame(card.body, bg=COLORS["panel"])
        mode_label.pack(fill="x", pady=(8, 4))
        tk.Label(
            mode_label,
            text="启动时屏幕",
            bg=COLORS["panel"],
            fg=COLORS["muted"],
            font=FONT_TINY,
        ).pack(side="left")
        tk.Label(
            mode_label,
            text="息屏启动会让手机屏幕熄灭，但投屏继续",
            bg=COLORS["panel"],
            fg=COLORS["muted_2"],
            font=(FONT_TINY[0], 7),
        ).pack(side="right")
        self.screen_mode_var = tk.StringVar(value=self.settings.screen_mode)
        self.screen_segment = SegmentedControl(
            card.body,
            [("on", "亮屏启动"), ("off", "息屏启动")],
            self.screen_mode_var,
            bg=COLORS["input"],
        )
        self.screen_segment.pack(fill="x")

        checks = tk.Frame(card.body, bg=COLORS["panel"])
        checks.pack(fill="x", pady=(9, 0))
        checks.grid_columnconfigure(0, weight=1)
        checks.grid_columnconfigure(1, weight=1)
        self.always_on_top_var = tk.BooleanVar(value=self.settings.always_on_top)
        self.fullscreen_var = tk.BooleanVar(value=self.settings.fullscreen)
        self.audio_var = tk.BooleanVar(value=self.settings.audio)
        self.record_var = tk.BooleanVar(value=self.settings.record_enabled)
        self.always_check = CheckField(
            checks, "置顶窗口", self.always_on_top_var, bg=COLORS["panel"], font=FONT_SMALL
        )
        self.always_check.grid(row=0, column=0, sticky="w", pady=2)
        self.fullscreen_check = CheckField(
            checks, "全屏启动", self.fullscreen_var, bg=COLORS["panel"], font=FONT_SMALL
        )
        self.fullscreen_check.grid(row=0, column=1, sticky="w", pady=2)
        self.audio_check = CheckField(
            checks, "转发音频", self.audio_var, bg=COLORS["panel"], font=FONT_SMALL
        )
        self.audio_check.grid(row=1, column=0, sticky="w", pady=2)
        self.record_check = CheckField(
            checks,
            "启动时录屏",
            self.record_var,
            self._toggle_record_controls,
            bg=COLORS["panel"],
            font=FONT_SMALL,
        )
        self.record_check.grid(row=1, column=1, sticky="w", pady=2)

        selects = tk.Frame(card.body, bg=COLORS["panel"])
        selects.pack(fill="x", pady=(8, 0))
        for column in range(4):
            selects.grid_columnconfigure(column, weight=1, uniform="launch-select")
        self.bitrate_var = tk.StringVar(value=self.settings.bitrate)
        self.fps_var = tk.StringVar(value=self.settings.fps)
        self.resolution_var = tk.StringVar(value=self.settings.resolution)
        self.codec_var = tk.StringVar(value=self.settings.codec)
        selector_specs = (
            ("码率", self.bitrate_var, [("1M", "1 Mbps"), ("2M", "2 Mbps"), ("3M", "3 Mbps"), ("4M", "4 Mbps"), ("6M", "6 Mbps"), ("8M", "8 Mbps"), ("10M", "10 Mbps"), ("12M", "12 Mbps"), ("16M", "16 Mbps"), ("20M", "20 Mbps")]),
            ("分辨率", self.resolution_var, [("native", "原生"), ("2560", "2560"), ("1920", "1920"), ("1600", "1600"), ("1280", "1280"), ("1024", "1024"), ("800", "800"), ("720", "720")]),
            ("帧率", self.fps_var, [("10", "10 fps"), ("15", "15 fps"), ("24", "24 fps"), ("30", "30 fps"), ("45", "45 fps"), ("60", "60 fps"), ("90", "90 fps"), ("120", "120 fps")]),
            ("编码", self.codec_var, [("h264", "H.264"), ("h265", "H.265")]),
        )
        for index, (label, variable, options) in enumerate(selector_specs):
            row, column = divmod(index, 4)
            cell = tk.Frame(selects, bg=COLORS["panel"])
            cell.grid(
                row=row,
                column=column,
                sticky="nsew",
                padx=(0 if column == 0 else 4, 0),
                pady=(0 if row == 0 else 6, 0),
            )
            tk.Label(
                cell,
                text=label,
                bg=COLORS["panel"],
                fg=COLORS["muted_2"],
                font=FONT_TINY,
                anchor="w",
            ).pack(fill="x")
            select = SelectBox(
                cell,
                options,
                variable,
                bg=COLORS["panel"],
                width=5,
            )
            select.pack(fill="x", pady=(2, 0))

        Divider(card.body, bg=COLORS["border_soft"]).pack(fill="x", pady=(9, 7))
        update_row = tk.Frame(card.body, bg=COLORS["panel"])
        update_row.pack(fill="x")
        self.update_hint = tk.Label(
            update_row,
            text="版本更新",
            bg=COLORS["panel"],
            fg=COLORS["muted"],
            font=FONT_TINY,
            anchor="w",
        )
        self.update_hint.pack(side="left")
        RoundedButton(
            update_row,
            "检查更新",
            self.open_update_center,
            kind="secondary",
            width=92,
            height=26,
            font=FONT_TINY,
            parent_bg=COLORS["panel"],
        ).pack(side="right")
        RoundedButton(
            update_row,
            "网盘下载",
            self.open_mirrors_dialog,
            kind="ghost",
            width=86,
            height=26,
            font=FONT_TINY,
            parent_bg=COLORS["panel"],
        ).pack(side="right", padx=(0, 6))

        Divider(card.body, bg=COLORS["border_soft"]).pack(fill="x", pady=(9, 7))
        self.record_dir_var = tk.StringVar(value=self.settings.record_dir)
        self.record_limit_var = tk.StringVar(value=str(self.settings.record_limit))
        self.record_controls = tk.Frame(card.body, bg=COLORS["panel"])
        self.record_controls.pack(fill="x")
        dir_row = tk.Frame(self.record_controls, bg=COLORS["panel"])
        dir_row.pack(fill="x")
        tk.Label(
            dir_row,
            text="录制目录",
            bg=COLORS["panel"],
            fg=COLORS["muted"],
            font=FONT_TINY,
        ).pack(side="left", padx=(0, 6))
        self.record_dir_entry = EntryBox(
            dir_row,
            self.record_dir_var,
            width=12,
            suffix="",
            bg=COLORS["panel"],
            font=FONT_TINY,
        )
        self.record_dir_entry.pack(side="left", fill="x", expand=True)
        self.browse_btn = RoundedButton(
            dir_row,
            "浏览",
            self.browse_record_dir,
            kind="ghost",
            width=52,
            height=30,
            font=FONT_TINY,
            parent_bg=COLORS["panel"],
        )
        self.browse_btn.pack(side="left", padx=(5, 0))

        limit_row = tk.Frame(self.record_controls, bg=COLORS["panel"])
        limit_row.pack(fill="x", pady=(5, 0))
        tk.Label(
            limit_row,
            text="限制录制时间",
            bg=COLORS["panel"],
            fg=COLORS["muted"],
            font=FONT_TINY,
        ).pack(side="left")
        self.record_limit_entry = EntryBox(
            limit_row,
            self.record_limit_var,
            width=6,
            suffix="秒",
            bg=COLORS["panel"],
            font=FONT_TINY,
            justify="center",
        )
        self.record_limit_entry.pack(side="left", padx=(8, 0), ipady=0)
        self.record_limit_entry.configure(width=96)
        self.record_limit_hint = tk.Label(
            limit_row,
            text="0 = 不限制",
            bg=COLORS["panel"],
            fg=COLORS["muted_2"],
            font=FONT_TINY,
        )
        self.record_limit_hint.pack(side="right")
        self._toggle_record_controls()

    def _build_log_panel(self, parent: tk.Misc) -> None:
        panel = tk.Frame(
            parent,
            bg=COLORS["panel"],
            highlightthickness=1,
            highlightbackground=COLORS["border"],
        )
        panel.pack(fill="x")
        self.log_panel = panel
        self.log_collapsed = False
        head = tk.Frame(panel, bg=COLORS["panel"])
        head.pack(fill="x", padx=12, pady=(7, 5))
        live = tk.Label(
            head,
            text="●",
            bg=COLORS["panel"],
            fg=COLORS["success"],
            font=(FONT_SMALL[0], 8),
        )
        live.pack(side="left", padx=(0, 5))
        tk.Label(
            head,
            text="实时日志",
            bg=COLORS["panel"],
            fg=COLORS["text_soft"],
            font=FONT_BOLD_SMALL,
        ).pack(side="left")
        tk.Label(
            head,
            text="右击日志框可查询设备连接信息",
            bg=COLORS["panel"],
            fg=COLORS["muted_2"],
            font=(FONT_TINY[0], 7),
        ).pack(side="left", padx=(10, 0), pady=(1, 0))
        self.log_toggle = LinkLabel(
            head,
            "收起",
            self._toggle_log_collapse,
            fg=COLORS["muted"],
            bg=COLORS["panel"],
            font=FONT_TINY,
        )
        self.log_toggle.pack(side="right")
        LinkLabel(
            head,
            "清空",
            self.clear_log,
            fg=COLORS["muted_2"],
            bg=COLORS["panel"],
            font=FONT_TINY,
        ).pack(side="right", padx=(0, 12))

        self.log_body = tk.Frame(panel, bg=COLORS["panel"])
        self.log_body.pack(fill="both", expand=True, padx=12, pady=(0, 10))
        text_frame = tk.Frame(self.log_body, bg=COLORS["input"], highlightthickness=0)
        text_frame.pack(fill="both", expand=True)
        scrollbar = tk.Scrollbar(
            text_frame,
            orient="vertical",
            bg=COLORS["input"],
            troughcolor=COLORS["input"],
            activebackground=COLORS["accent_dim"],
            bd=0,
            highlightthickness=0,
            width=8,
        )
        scrollbar.pack(side="right", fill="y")
        self.log_text = tk.Text(
            text_frame,
            height=4,
            bg=COLORS["input"],
            fg=COLORS["muted"],
            insertbackground=COLORS["accent"],
            selectbackground=COLORS["accent_dim"],
            selectforeground=COLORS["text"],
            relief="flat",
            bd=0,
            padx=8,
            pady=5,
            wrap="word",
            font=FONT_MONO_SMALL,
            yscrollcommand=scrollbar.set,
            state="disabled",
        )
        self.log_text.pack(side="left", fill="both", expand=True)
        scrollbar.configure(command=self.log_text.yview)
        self.log_text.tag_configure("info", foreground=COLORS["muted"])
        self.log_text.tag_configure("success", foreground=COLORS["success"])
        self.log_text.tag_configure("warning", foreground=COLORS["warning"])
        self.log_text.tag_configure("error", foreground=COLORS["danger"])
        self.log_text.tag_configure("time", foreground=COLORS["muted_2"])
        self.log_text.bind("<Button-3>", self._show_log_menu)
        self._log_menu = make_menu(self.root)
        add_menu_item(self._log_menu, "查询选中设备连接信息", self.query_selected_info)
        add_menu_item(self._log_menu, "复制全部日志", self.copy_log)
        add_menu_item(self._log_menu, "清空日志", self.clear_log)
        add_menu_item(self._log_menu, "打开日志目录", self.open_logs_dir, separator=True)

    def _build_toast(self) -> None:
        self._toast_widget = tk.Label(
            self.root,
            text="",
            bg=COLORS["accent_soft"],
            fg=COLORS["accent_2"],
            font=FONT_BOLD_SMALL,
            padx=14,
            pady=9,
            bd=0,
            highlightthickness=1,
            highlightbackground=COLORS["accent_dim"],
            justify="left",
        )

    def _attach_setting_traces(self) -> None:
        variables = [
            self.screen_mode_var,
            self.bitrate_var,
            self.fps_var,
            self.resolution_var,
            self.codec_var,
            self.always_on_top_var,
            self.fullscreen_var,
            self.audio_var,
            self.record_var,
            self.record_dir_var,
            self.record_limit_var,
            self.port_var,
            self.auto_connect_var,
        ]
        for variable in variables:
            variable.trace_add("write", lambda *_args: self._on_param_changed())
        self.record_var.trace_add("write", lambda *_args: self._toggle_record_controls())
        self._ui_ready = True

    def _on_param_changed(self) -> None:
        self._schedule_settings_save()
        try:
            self._update_param_summary()
        except (AttributeError, tk.TclError):
            pass

    def _apply_preset(self, label: str, values: dict) -> None:
        self.bitrate_var.set(values["bitrate"])
        self.fps_var.set(values["fps"])
        self.resolution_var.set(values["resolution"])
        self._notify(
            f"已应用预设「{label}」：{values['resolution']} · {values['bitrate']} · {values['fps']} fps，下次启动生效",
            kind="info",
        )

    def apply_skin(self, key: str) -> None:
        """Switch the palette and rebuild the window while keeping sessions."""
        if key == self.settings.theme:
            return
        try:
            self._collect_settings().save()
        except OSError as exc:
            logger.warning("保存设置失败：%s", exc)
        self.settings.theme = key
        try:
            self.settings.save()
        except OSError as exc:
            logger.warning("保存皮肤设置失败：%s", exc)
        label = apply_theme(key)
        logger.info("切换软件皮肤：%s", label)
        self._rebuild_ui_after_theme()
        self._notify(f"已切换到皮肤「{label}」", kind="success")

    def apply_font_scale(self, key: str) -> None:
        """Change the global font scale and rebuild the UI in place."""
        if key == self.settings.font_scale:
            return
        try:
            self._collect_settings().save()
        except OSError as exc:
            logger.warning("保存设置失败：%s", exc)
        self.settings.font_scale = key
        try:
            self.settings.save()
        except OSError as exc:
            logger.warning("保存字体设置失败：%s", exc)
        apply_font_scale(key)
        logger.info("切换字体大小：%s", font_scale_label(key))
        self._rebuild_ui_after_theme(tab="skin")
        self._notify(f"字体大小已切换为「{font_scale_label(key)}」", kind="success")

    def _rebuild_ui_after_theme(self, tab: str | None = None) -> None:
        if self._closing:
            return
        selected = set(self.selected)
        log_content = ""
        try:
            if hasattr(self, "log_text"):
                log_content = self.log_text.get("1.0", "end-1c")
                log_content = "\n".join(log_content.splitlines()[-180:])
        except tk.TclError:
            pass

        for job in (self._poll_job, self._settings_job, self._search_job, self._toast_job):
            if job:
                try:
                    self.root.after_cancel(job)
                except tk.TclError:
                    pass
        self._poll_job = None
        self._settings_job = None
        self._search_job = None
        self._toast_job = None
        self._ui_ready = False
        self.active_tab = tab or "skin"

        for child in list(self.root.winfo_children()):
            child.destroy()
        self._frames = {}
        self._tab_widgets = {}
        self._filter_widgets = {}
        self._toast_widget = None
        self.root.configure(bg=COLORS["bg"])
        apply_ttk_styles(self.root)
        self._build_ui()
        self._attach_setting_traces()
        self.selected = {key for key in selected if key in self.views}
        self._render_all()
        self._update_component_ui()
        self.show_tab(self.active_tab, log_event=False)
        if log_content:
            try:
                self.log_text.configure(state="normal")
                self.log_text.insert("end", log_content + "\n", "info")
                self.log_text.configure(state="disabled")
                self.log_text.see("end")
            except tk.TclError:
                pass
        self._apply_dark_titlebar()
        self._poll_job = self.root.after(60, self._poll)

    # ------------------------------------------------------------- remembered
    def _load_remembered_into_views(self) -> None:
        for memory in self.book.all():
            self.views[memory.address.lower()] = DeviceView(
                address=memory.address,
                state="offline",
                name=memory.name,
                model=memory.model,
                android=memory.android,
                wireless=True,
                remembered=True,
                last_seen=memory.last_seen,
                connect_count=memory.connect_count,
            )

    # ---------------------------------------------------------------- startup
    def _update_component_ui(self) -> None:
        components = self.components
        if not hasattr(self, "component_label"):
            return
        if components.ready:
            text = f"组件就绪 · scrcpy {components.scrcpy_version or '?'}"
            self.component_dot.configure(fg=COLORS["success"])
            self.component_label.configure(text=text, fg=COLORS["text_soft"])
            self.component_chip.configure(highlightbackground=COLORS["border"])
        else:
            self.component_dot.configure(fg=COLORS["danger"])
            self.component_label.configure(text="组件缺失 · 点击修复", fg=COLORS["danger"])
            self.component_chip.configure(highlightbackground="#5A2B37")
        self._update_actions()

    def _update_log_actions(self) -> None:
        pass

    def recheck_components(self) -> None:
        if self._closing:
            return
        logger.info("正在重新检测 scrcpy / adb 组件...")
        self.component_label.configure(text="正在检测组件…", fg=COLORS["muted"])
        self.component_dot.configure(fg=COLORS["muted"])

        def work() -> None:
            components = discover_components()
            components.refresh_versions()
            self._post(self._apply_components, components)

        threading.Thread(target=work, name="components-recheck", daemon=True).start()

    def _apply_components(self, components: Components) -> None:
        if self._closing:
            return
        had_active = bool(self.runner.active_serials()) if self.runner else False
        self.components = components
        if components.ready:
            logger.info(
                "组件检测完成：scrcpy %s · ADB %s",
                components.scrcpy_version or "?",
                components.adb_version or "?",
            )
            if not had_active or self.adb is None:
                self.adb = AdbClient(components.adb, log=self.log)
                self.runner = ScrcpyRunner(components.scrcpy, on_session_end=self._on_session_end)
            else:
                self.adb = AdbClient(components.adb, log=self.log)
                logger.info("当前有投屏进行中，新内核将在全部停止后使用。")
        else:
            for error in components.errors:
                logger.error(error)
            self.adb = None
            if not had_active:
                self.runner = None
            self._notify("仍未找到运行组件", kind="error")
        self._update_component_ui()
        try:
            self.about_page.refresh()
        except tk.TclError:
            pass
        if components.ready and not had_active:
            self.refresh_devices()
        self._update_actions()

    # ------------------------------------------------------------------- scan
    def refresh_devices(self, auto_connect: bool = False, *_args) -> None:
        if self._closing:
            return
        if self.scanning:
            return
        if not self.adb or not self.components.ready:
            if self._started:
                self._notify("ADB 组件未就绪，无法扫描设备", kind="warning")
            return
        self.scanning = True
        self.refresh_button.set_enabled(False)
        self.refresh_button.set_text("扫描中…")
        self._last_scan_had_error = False
        if not self.views:
            self._render_devices()
        logger.info("开始扫描设备...")

        def work() -> None:
            try:
                devices, error = self.adb.devices()
            except Exception as exc:  # noqa: BLE001
                devices, error = [], str(exc)
            self._post(self._apply_scan, devices, error, auto_connect)

        threading.Thread(target=work, name="adb-scan", daemon=True).start()

    def _apply_scan(self, devices, error: str, auto_connect: bool) -> None:
        if self._closing:
            return
        self.scanning = False
        self.refresh_button.set_enabled(True)
        self.refresh_button.set_text("刷新")
        active = set(self.runner.active_serials()) if self.runner else set()
        views = build_views(devices, self.book.all(), active)
        for view in views:
            previous = self.views.get(view.address.lower())
            if previous:
                if not view.model:
                    view.model = previous.model
                elif (
                    previous.model
                    and len(previous.model) > len(view.model)
                    and view.model.casefold() in previous.model.casefold()
                ):
                    view.model = previous.model
                if not view.android:
                    view.android = previous.android
        self.selected = {address for address in self.selected if address in {v.address.lower() for v in views}}
        self.views = {view.address.lower(): view for view in views}
        self._last_scan_had_error = bool(error)
        if error:
            logger.error("扫描设备失败：%s", error)
        online = sum(1 for view in views if view.online)
        unauthorized = sum(1 for view in views if view.unauthorized)
        if views:
            if online or unauthorized:
                logger.info(
                    "扫描完成：%d 台在线%s，%d 台记忆设备",
                    online,
                    f"，{unauthorized} 台待授权" if unauthorized else "",
                    sum(1 for view in views if view.remembered),
                )
            else:
                logger.info("扫描完成：未检测到在线设备，显示 %d 台记忆设备", len(views))
        else:
            logger.info("未检测到任何设备")
        self._render_all()
        for view in views:
            if view.online and not view.android:
                self._enrich_async(view.address)
        if auto_connect and not self._auto_connect_started:
            self._auto_connect_started = True
            if self.auto_connect_var.get():
                self._auto_connect_memories()

    def _enrich_async(self, address: str) -> None:
        key = address.lower()
        if key in self._enriching or not self.adb:
            return
        self._enriching.add(key)

        def work() -> None:
            try:
                props = self.adb.get_properties_summary(address) if self.adb else {}
            except Exception as exc:  # noqa: BLE001
                logger.debug("读取设备信息失败 %s：%s", address, exc)
                props = {}
            self._post(self._apply_metadata, address, props)

        threading.Thread(target=work, name="device-meta", daemon=True).start()

    def _apply_metadata(self, address: str, props: dict) -> None:
        key = address.lower()
        self._enriching.discard(key)
        if self._closing:
            return
        view = self.views.get(key)
        if not view or not props:
            return
        changed = False
        model = props.get("model", "")
        android = props.get("android", "")
        if model and model != view.model:
            view.model = model
            changed = True
        if android and android != view.android:
            view.android = android
            changed = True
        if view.remembered:
            existing = self.book.get(view.address)
            remembered_name = existing.name if existing and existing.name else model
            self.book.touch(
                view.address,
                name=remembered_name,
                model=model,
                android=android,
            )
        if changed:
            self._render_devices(preserve=True)
            self._update_device_info()
            self._update_actions()

    def _auto_connect_memories(self) -> None:
        if not self.adb:
            return
        memories = [item for item in self.book.all() if item.address][:6]
        if not memories:
            return
        pending = []
        for memory in memories:
            view = self.views.get(memory.address.lower())
            if view and view.online:
                continue
            pending.append(memory)
        if not pending:
            return
        logger.info("正在自动连接最近 %d 台记忆设备...", len(pending))

        def work() -> None:
            successes = 0
            last_ok = ""
            for memory in pending:
                if self._closing:
                    return
                ok, message = self.adb.connect(memory.address, timeout=5.0) if self.adb else (False, "")
                if ok:
                    successes += 1
                    last_ok = memory.address
                    logger.info("✓ 已自动重连：%s", memory.address)
                    self._post(self._mark_connected, memory.address)
                else:
                    logger.info("自动重连失败：%s（%s）", memory.address, _truncate(message, 80))
            self._post(self._after_auto_connect, successes, last_ok)

        threading.Thread(target=work, name="auto-connect", daemon=True).start()

    def _mark_connected(self, address: str) -> None:
        if self._closing:
            return
        view = self.views.get(address.lower())
        if view:
            view.state = "device"
            view.wireless = True
            self.book.touch(address)
            self._render_devices(preserve=True)
            self._update_actions()

    def _after_auto_connect(self, successes: int, last_address: str) -> None:
        if self._closing:
            return
        if successes:
            self._set_wireless_status(
                f"已自动重连 {successes} 台记忆设备。", "success"
            )
            self.refresh_devices()
        elif last_address:
            self._set_wireless_status("记忆设备自动重连失败，可手动重试。", "warning")

    # ------------------------------------------------------------ filter/view
    def _filtered_views(self) -> list[DeviceView]:
        query = self.search_var.get().strip().casefold()
        result = []
        for view in self.views.values():
            if self.filter_mode == "online" and not (view.online or view.unauthorized):
                continue
            if self.filter_mode == "memory" and not view.remembered:
                continue
            if query:
                haystack = " ".join(
                    [
                        view.title,
                        view.address,
                        view.model,
                        view.android,
                        view.product,
                        view.last_seen,
                        view.group,
                    ]
                ).casefold()
                if query not in haystack:
                    continue
            result.append(view)
        return sorted(result, key=lambda item: item.sort_key)

    def _set_filter(self, mode: str) -> None:
        if mode == self.filter_mode:
            return
        self.filter_mode = mode
        self.settings.filter_mode = mode
        self._refresh_filter_widgets()
        self._render_devices(preserve=False)
        self._schedule_settings_save()

    def _refresh_filter_widgets(self) -> None:
        for mode, pill in self._filter_widgets.items():
            pill.set_active(mode == self.filter_mode)

    def _on_search_changed(self) -> None:
        if self._search_job:
            try:
                self.root.after_cancel(self._search_job)
            except tk.TclError:
                pass
        self._search_job = self.root.after(120, self._apply_search)

    def _apply_search(self) -> None:
        self._search_job = None
        self._render_devices(preserve=False)

    def _render_all(self) -> None:
        self._render_devices(preserve=True)
        self._update_device_info()
        self._update_actions()

    def _render_devices(self, preserve: bool = True) -> None:
        if not hasattr(self, "device_list"):
            return
        active = set(self.runner.active_serials()) if self.runner else set()
        for view in self.views.values():
            view.casting = view.address in active
        visible = self._filtered_views()
        self.device_count_badge.set_style(
            text=str(len(self.views)) if self.views else "0",
            fg=COLORS["accent"] if visible else COLORS["muted"],
            bg=COLORS["accent_soft"] if visible else COLORS["card_alt"],
        )
        fraction = self.device_scroll.fraction() if preserve else (0.0, 1.0)
        for child in self.device_list.winfo_children():
            child.destroy()
        if not visible:
            self._render_empty_state()
        else:
            for view in visible:
                self._build_device_card(self.device_list, view)
        self.device_scroll.update_idletasks()
        if preserve:
            self.device_scroll.set_fraction(fraction)
        self._update_selection_summary()

    def _render_empty_state(self) -> None:
        holder = tk.Frame(self.device_list, bg=COLORS["panel"])
        holder.pack(fill="both", expand=True, padx=12, pady=(28, 12))
        if self.scanning:
            title = "正在扫描设备…"
            detail = "正在通过 ADB 查找已连接设备与记忆地址。"
            action = None
        elif self.search_var.get().strip():
            title = "没有匹配的设备"
            detail = "换一个名称、IP 或型号关键词试试。"
            action = None
        elif self.filter_mode == "memory":
            title = "还没有记忆设备"
            detail = "无线连接成功并记住 IP 后，会显示在这里。"
            action = None
        elif self.filter_mode == "online":
            title = "暂无在线设备"
            detail = "请检查数据线、USB 调试授权，或切换“记忆”查看历史设备。"
            action = ("重新扫描", self.refresh_devices)
        else:
            title = "未检测到任何设备"
            detail = "用 USB 连接手机并允许调试，或在右侧输入 IP 无线连接。"
            action = ("重新扫描", self.refresh_devices)
        canvas = tk.Canvas(
            holder, width=58, height=58, bg=COLORS["panel"], highlightthickness=0, bd=0
        )
        canvas.pack(pady=(8, 12))
        canvas.create_oval(7, 7, 51, 51, outline=COLORS["border"], width=1)
        canvas.create_rectangle(21, 15, 37, 43, outline=COLORS["muted_2"], width=1.5)
        canvas.create_line(27, 20, 31, 20, fill=COLORS["muted_2"], width=1)
        canvas.create_oval(27, 38, 31, 42, outline=COLORS["muted_2"], width=1)
        tk.Label(
            holder,
            text=title,
            bg=COLORS["panel"],
            fg=COLORS["text_soft"],
            font=FONT_BOLD,
        ).pack()
        tk.Label(
            holder,
            text=detail,
            bg=COLORS["panel"],
            fg=COLORS["muted_2"],
            font=FONT_TINY,
            justify="center",
            wraplength=260,
        ).pack(pady=(5, 10))
        if action:
            RoundedButton(
                holder,
                action[0],
                action[1],
                kind="secondary",
                width=102,
                height=30,
                font=FONT_TINY,
                parent_bg=COLORS["panel"],
            ).pack()

    def _build_device_card(self, parent: tk.Misc, view: DeviceView) -> None:
        key = view.address.lower()
        selected = key in self.selected
        if view.casting:
            border = COLORS["accent_dim"]
        elif selected:
            border = COLORS["accent"]
        else:
            border = COLORS["border_soft"]
        bg = COLORS["card"] if selected else COLORS["panel_alt"]
        card = tk.Frame(
            parent,
            bg=bg,
            highlightthickness=1,
            highlightbackground=border,
            bd=0,
        )
        card.pack(fill="x", pady=(0, 7), padx=1)
        content = tk.Frame(card, bg=bg)
        content.pack(fill="x", padx=9, pady=7)
        content.grid_columnconfigure(1, weight=1)

        check = tk.Canvas(content, width=18, height=18, bg=bg, highlightthickness=0, bd=0)
        check.grid(row=0, column=0, rowspan=2, sticky="n", padx=(0, 7), pady=(1, 0))
        if selected:
            check.create_rectangle(1, 1, 17, 17, fill=COLORS["accent"], outline=COLORS["accent"])
            check.create_line(5, 9, 8, 12, 13, 5, fill=COLORS["accent_ink"], width=2)
        else:
            check.create_rectangle(1, 1, 17, 17, fill=bg, outline=COLORS["muted_2"])

        text_box = tk.Frame(content, bg=bg)
        text_box.grid(row=0, column=1, sticky="nsew")
        top_row = tk.Frame(text_box, bg=bg)
        top_row.pack(fill="x")
        title = view.title
        title_color = COLORS["text"] if (view.online or view.remembered) else COLORS["muted_2"]
        title_label = tk.Label(
            top_row,
            text=_truncate(title, 19),
            bg=bg,
            fg=title_color,
            font=FONT_BOLD_SMALL,
            anchor="w",
        )
        title_label.pack(side="left", fill="x", expand=True)

        icons = tk.Frame(top_row, bg=bg)
        icons.pack(side="right", anchor="n")
        fg, badge_bg = status_color(view.status_label)
        badge = Badge(icons, view.status_label, fg=fg, bg=badge_bg, font=FONT_TINY, padx=6, pady=1)
        badge.pack(side="right", anchor="n")
        if view.profile_enabled:
            Badge(
                icons,
                "专属",
                fg=COLORS["warning"],
                bg=COLORS["accent_soft"],
                font=FONT_TINY,
                padx=5,
                pady=1,
            ).pack(side="right", padx=(0, 3), anchor="n")
        if view.group:
            Badge(
                icons,
                _truncate(view.group, 6),
                fg=COLORS["accent_2"],
                bg=COLORS["chip_bg"],
                font=FONT_TINY,
                padx=5,
                pady=1,
            ).pack(side="right", padx=(0, 3), anchor="n")
        if view.remembered:
            edit = tk.Label(
                icons,
                text="✎",
                bg=bg,
                fg=COLORS["muted"],
                font=(FONT_SMALL[0], 9),
                cursor="hand2",
                padx=3,
            )
            edit.pack(side="right", padx=(0, 3), pady=(0, 0))
            edit.bind(
                "<Button-1>",
                lambda _e, address=view.address: (
                    self.open_edit_device(address),
                    "break",
                )[1],
            )
            edit.bind(
                "<Enter>",
                lambda _e, label=edit: label.configure(fg=COLORS["accent_2"]),
            )
            edit.bind(
                "<Leave>",
                lambda _e, label=edit: label.configure(fg=COLORS["muted"]),
            )
            star = tk.Label(
                icons,
                text="★",
                bg=bg,
                fg=COLORS["warning"] if view.online else COLORS["muted_2"],
                font=(FONT_SMALL[0], 9),
            )
            star.pack(side="right", padx=(0, 4), pady=(0, 0))

        detail = view.address
        if view.android:
            detail += f"  ·  Android {view.android}"
        elif view.remembered and not view.online:
            ago = human_time_ago(view.last_seen)
            detail += f"  ·  {ago}" if ago else "  ·  记忆设备"
        elif view.state == "unauthorized":
            detail += "  ·  请在手机上允许调试"
        elif view.state == "no permissions":
            detail += "  ·  无 USB 权限"
        detail_label = tk.Label(
            text_box,
            text=_truncate(detail, 38),
            bg=bg,
            fg=COLORS["muted_2"] if not view.online else COLORS["muted"],
            font=(FONT_MONO_SMALL[0], 8),
            anchor="w",
        )
        detail_label.pack(fill="x", pady=(1, 0), anchor="w")
        if view.casting:
            live = tk.Frame(text_box, bg=bg)
            live.pack(anchor="w", pady=(1, 0))
            tk.Label(
                live,
                text="● 正在投屏",
                bg=bg,
                fg=COLORS["accent"],
                font=(FONT_TINY[0], 7),
            ).pack(side="left")

        selectable = view.state != "no permissions"
        cursor = "hand2" if selectable else "arrow"
        for widget in (card, content, check, text_box, top_row, icons, badge, title_label, detail_label):
            try:
                widget.configure(cursor=cursor)
            except tk.TclError:
                pass
        if selectable:
            bind_tree(card, "<Button-1>", lambda _e, k=key: self._on_device_click(k))
        bind_tree(card, "<Button-3>", lambda e, v=view: self._show_device_menu(e, v))

    def _on_device_click(self, key: str) -> None:
        view = self.views.get(key)
        if not view:
            return
        if view.unauthorized:
            logger.warning("设备 %s 尚未授权，请解锁手机并允许 USB 调试", view.address)
            self._notify("请先在手机上允许 USB 调试", kind="warning")
            return
        if view.state == "no permissions":
            self._notify("当前账户没有 USB 设备权限", kind="warning")
            return
        if key in self.selected:
            self.selected.discard(key)
        else:
            self.selected.add(key)
        self._render_devices(preserve=True)
        self._update_device_info()
        self._update_actions()

    def _show_device_menu(self, event, view: DeviceView) -> None:
        menu = make_menu(self.root)
        if view.remembered and not view.online:
            add_menu_item(menu, "重新连接", lambda: self._connect_address(view.address, source="menu"))
        add_menu_item(menu, "查询连接信息", lambda: self.query_info([view.address]))
        if self.runner and view.address in self.runner.active_serials():
            add_menu_item(menu, "停止此设备投屏", lambda: self.stop_device(view.address))
        if view.remembered:
            add_menu_item(
                menu,
                "编辑设备信息（名称 / IP / 端口）",
                lambda: self.open_edit_device(view.address),
                separator=True,
            )
            add_menu_item(
                menu,
                "忘记此设备",
                lambda: self._forget_device(view.address),
            )
        add_menu_item(menu, "复制地址", lambda: self._copy_text(view.address, "地址已复制"))
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def open_edit_device(self, address: str) -> None:
        memory = self.book.get(address)
        if not memory:
            self._notify("该设备不在记忆中", kind="warning")
            return
        dialog = EditDeviceDialog(
            self.root,
            address=memory.address,
            name=memory.name,
            model=memory.model,
            android=memory.android,
            group=memory.group,
            profile=memory.profile,
            defaults={
                "resolution": self.resolution_var.get(),
                "bitrate": self.bitrate_var.get(),
                "fps": self.fps_var.get(),
                "codec": self.codec_var.get(),
                "audio": self.audio_var.get(),
                "screen_mode": self.screen_mode_var.get(),
            },
            on_save=self._save_device_edit,
        )
        dialog.show()

    def _save_device_edit(
        self,
        old_address: str,
        new_address: str,
        name: str,
        connect: bool,
        group: str = "",
        profile: dict | None = None,
    ) -> None:
        memory = self.book.get(old_address)
        if not memory:
            self._notify("该设备已不在记忆中", kind="warning")
            return
        updated = self.book.rename(
            old_address,
            new_address,
            name=name,
            model=memory.model,
            android=memory.android,
            group=group,
            profile=profile,
        )
        if updated is None:
            self._notify("保存失败：未找到记忆记录", kind="error")
            return
        if old_address.lower() in self.selected:
            self.selected.discard(old_address.lower())
            self.selected.add(new_address.lower())
        old_view = self.views.pop(old_address.lower(), None)
        same_address = new_address.lower() == old_address.lower()
        view = DeviceView(
            address=new_address,
            state=(old_view.state if same_address and old_view else "offline"),
            name=updated.name,
            model=updated.model or (old_view.model if old_view else ""),
            android=updated.android or (old_view.android if old_view else ""),
            product=(old_view.product if same_address and old_view else ""),
            transport_id=(old_view.transport_id if same_address and old_view else ""),
            wireless=True,
            remembered=True,
            last_seen=updated.last_seen,
            connect_count=updated.connect_count,
            casting=(old_view.casting if same_address and old_view else False),
            group=updated.group,
            profile=dict(updated.profile),
        )
        self.views[new_address.lower()] = view
        if not same_address and ":" in new_address:
            try:
                self.port_var.set(new_address.rsplit(":", 1)[-1])
            except tk.TclError:
                pass
        logger.info(
            "已更新记忆设备：%s → %s（名称：%s，分组：%s，专属参数：%s）",
            old_address,
            new_address,
            updated.name or "-",
            updated.group or "-",
            "开" if updated.profile_enabled else "关",
        )
        self._render_all()
        if not same_address:
            self._notify("已保存新地址，正在按新地址刷新…", kind="info")
            self.refresh_devices()
            if connect:
                self._connect_address(new_address, source="edit")
        else:
            self._notify("设备信息已更新", kind="success")
            if connect:
                if view.online:
                    self._notify("设备已在线，无需重新连接", kind="info")
                else:
                    self._connect_address(new_address, source="edit")

    def _forget_device(self, address: str) -> None:
        if self.book.forget(address):
            logger.info("已从记忆设备中移除：%s", address)
            self.selected.discard(address.lower())
            self.views.pop(address.lower(), None)
            self._render_all()
            self._notify("已忘记该设备", kind="info")
        else:
            self._notify("没有找到该记忆设备", kind="warning")

    def _batch_select(self, label: str, predicate) -> None:
        matched = {
            key for key, view in self.views.items() if predicate(view)
        }
        if not matched:
            self._notify(f"没有符合“{label}”的设备", kind="warning")
            return
        self.selected = matched
        self._render_all()
        logger.info("批量选择「%s」：%d 台设备", label, len(matched))

    def _show_batch_menu(self) -> None:
        menu = make_menu(self.root)
        counts = {
            "online": sum(1 for view in self.views.values() if view.online),
            "offline": sum(
                1 for view in self.views.values()
                if view.state in {"offline", ""}
            ),
            "usb": sum(
                1 for view in self.views.values()
                if view.online and view.connection_label == "USB"
            ),
            "wireless": sum(1 for view in self.views.values() if view.wireless),
            "all": len(self.views),
        }
        add_menu_item(
            menu,
            f"全选在线设备（{counts['online']}）",
            lambda: self._batch_select("全选在线设备", lambda view: view.online),
            enabled=counts["online"] > 0,
        )
        add_menu_item(
            menu,
            f"全选不在线设备（{counts['offline']}）",
            lambda: self._batch_select(
                "全选不在线设备", lambda view: view.state in {"offline", ""}
            ),
            enabled=counts["offline"] > 0,
        )
        menu.add_separator()
        add_menu_item(
            menu,
            f"全选 USB 连接（{counts['usb']}）",
            lambda: self._batch_select(
                "全选 USB 连接",
                lambda view: view.online and view.connection_label == "USB",
            ),
            enabled=counts["usb"] > 0,
        )
        add_menu_item(
            menu,
            f"全选无线连接（{counts['wireless']}）",
            lambda: self._batch_select(
                "全选无线连接", lambda view: view.wireless
            ),
            enabled=counts["wireless"] > 0,
        )
        menu.add_separator()
        add_menu_item(
            menu,
            f"全选全部设备（{counts['all']}）",
            lambda: self._batch_select("全选全部设备", lambda view: True),
            enabled=counts["all"] > 0,
        )
        add_menu_item(
            menu,
            "清空选择",
            self._clear_selection,
            enabled=bool(self.selected),
        )
        try:
            x = self.batch_btn.winfo_rootx()
            y = self.batch_btn.winfo_rooty() + self.batch_btn.winfo_height()
            menu.tk_popup(x, y)
        finally:
            menu.grab_release()

    def _select_all_online(self) -> None:
        self._batch_select("全选在线设备", lambda view: view.online)

    def _clear_selection(self) -> None:
        if not self.selected:
            return
        self.selected.clear()
        self._render_all()

    def _update_selection_summary(self) -> None:
        count = len(self.selected)
        self.selected_count_label.configure(text=f"已选 {count} 台")
        if count == 0:
            self.hero_title.configure(text="选择设备，开始多设备投屏")
            self.hero_detail.configure(text="从左侧勾选一台或多台设备，投屏窗口会独立打开。")
        else:
            views = sorted(
                (self.views[key] for key in self.selected if key in self.views),
                key=lambda item: item.sort_key,
            )
            names = [view.title for view in views[:2]]
            if len(views) > 2:
                names.append(f"等 {len(views)} 台")
            self.hero_title.configure(
                text=f"已选择 {count} 台设备" + ("，将同时投屏" if count > 1 else "")
            )
            self.hero_detail.configure(text=" · ".join(names))

    def _update_device_info(self) -> None:
        views = sorted(
            (self.views[key] for key in self.selected if key in self.views),
            key=lambda item: item.sort_key,
        )
        try:
            if not views:
                self.info_model_value.set("未选择")
                self.info_android_value.set("—")
                self.info_conn_value.set("—")
                self.device_card_subtitle.set("已选 0 台")
            elif len(views) == 1:
                view = views[0]
                self.info_model_value.set(view.title)
                self.info_android_value.set(
                    f"Android {view.android}"
                    if view.android
                    else ("正在读取…" if view.online else "待读取（设备离线）")
                )
                self.info_conn_value.set(
                    f"{view.connection_label} · {view.address}"
                )
                self.device_card_subtitle.set("已选 1 台")
            else:
                self.info_model_value.set(f"{len(views)} 台设备")
                versions = sorted({v.android for v in views if v.android})
                self.info_android_value.set(
                    " / ".join(f"Android {v}" for v in versions) if versions else "多个版本"
                )
                online = sum(1 for v in views if v.online)
                self.info_conn_value.set(f"{online} 在线 · {len(views)} 已选")
                self.device_card_subtitle.set(f"已选 {len(views)} 台")
            self.device_card_subtitle_label.configure(text=self.device_card_subtitle.get())
        except tk.TclError:
            pass
    # ----------------------------------------------------------------- actions
    def _update_actions(self) -> None:
        if not hasattr(self, "start_btn"):
            return
        ready = self.components.ready and self.adb is not None and self.runner is not None
        selected_count = len(self.selected)
        active = self.runner.active_serials() if self.runner else set()
        active_count = len(active)
        can_start = (
            ready
            and selected_count > 0
            and not self.starting
            and not self._restart_pending
            and not self._closing
            and not self._update_blocked
        )
        self.start_btn.set_enabled(can_start)
        if self.starting:
            label = "正在启动…"
        elif selected_count > 1:
            label = f"开启多设备投屏 ({selected_count})"
        else:
            label = "开启投屏"
        self.start_btn.set_text(label)
        self.stop_btn.set_enabled(active_count > 0 and not self._closing)
        if active_count:
            self.cast_chip_label.configure(
                text=f"{active_count} 台投屏中", fg=COLORS["text_soft"]
            )
            self.cast_chip_dot.configure(fg=COLORS["success"])
            self.hero_state.configure(
                text=f"是否开启投屏：是  ·  {active_count} 台正在投屏",
                fg=COLORS["accent"],
            )
        else:
            self.cast_chip_label.configure(text="空闲", fg=COLORS["muted"])
            self.cast_chip_dot.configure(fg=COLORS["muted_2"])
            self.hero_state.configure(text="是否开启投屏：否", fg=COLORS["muted_2"])
        if hasattr(self, "text_input_btn"):
            has_online_selection = any(
                self.views[key].online for key in self.selected if key in self.views
            )
            self.text_input_btn.set_enabled(has_online_selection)
            if hasattr(self, "screenshot_btn"):
                self.screenshot_btn.set_enabled(
                    has_online_selection and not self._screenshot_busy
                )
            self.query_btn.set_enabled(any(v.online for v in self.views.values()))
        if hasattr(self, "connect_btn"):
            busy = self._wireless_busy or self._operations_busy
            for widget in (
                self.connect_btn,
                self.usb_wifi_btn,
                self.disconnect_btn,
            ):
                widget.set_enabled(ready and not busy)
        if hasattr(self, "refresh_button") and not self.scanning:
            self.refresh_button.set_enabled(True)
        self._update_param_summary()

    def _param_snapshot(self) -> dict:
        return {
            "screen_mode": self.screen_mode_var.get(),
            "bitrate": self.bitrate_var.get(),
            "fps": self.fps_var.get(),
            "resolution": self.resolution_var.get(),
            "codec": self.codec_var.get(),
            "audio": bool(self.audio_var.get()),
            "always_on_top": bool(self.always_on_top_var.get()),
            "fullscreen": bool(self.fullscreen_var.get()),
            "record": bool(self.record_var.get()),
            "record_limit": str(self.record_limit_var.get()).strip(),
        }

    def _param_diff(self) -> list[str]:
        if not self._applied_snapshot:
            return []
        current = self._param_snapshot()
        names = {
            "screen_mode": "启动时屏幕",
            "bitrate": "码率",
            "fps": "帧率",
            "resolution": "分辨率",
            "codec": "编码",
            "audio": "转发音频",
            "always_on_top": "置顶窗口",
            "fullscreen": "全屏启动",
            "record": "启动时录屏",
            "record_limit": "限制录制时间",
        }
        return [
            names[key]
            for key in names
            if key in self._applied_snapshot
            and str(self._applied_snapshot.get(key)) != str(current.get(key))
            and not (
                key == "record_limit"
                and not (current.get("record") or self._applied_snapshot.get("record"))
            )
        ]

    def _update_param_summary(self) -> None:
        if not hasattr(self, "launch_summary_badge"):
            return
        resolution = self.resolution_var.get()
        resolution_label = "原生" if resolution == "native" else resolution
        self.launch_summary_badge.set_style(
            text=f"{resolution_label} · {self.bitrate_var.get()} · {self.fps_var.get()}f · {'H.265' if self.codec_var.get() == 'h265' else 'H.264'}",
            fg=COLORS["accent_2"],
            bg=COLORS["chip_bg"],
        )
        active = bool(self.runner and self.runner.active_serials())
        changed = self._param_diff()
        if not hasattr(self, "apply_banner"):
            return
        try:
            if active and not self._restart_pending and changed:
                self.restart_btn.set_enabled(not self.starting)
                suffix = "等" if len(changed) > 2 else ""
                self.apply_hint_label.configure(
                    text=f"参数已修改：{'、'.join(changed[:2])}{suffix}",
                    fg=COLORS["warning"],
                )
                self.restart_btn.set_kind("primary")
                if not self.apply_banner.winfo_manager():
                    self.apply_banner.pack(
                        fill="x", pady=(8, 0), before=self.presets_frame
                    )
            elif self._restart_pending:
                self.apply_hint_label.configure(
                    text="正在停止并应用新参数…", fg=COLORS["accent"]
                )
                self.restart_btn.set_enabled(False)
                if not self.apply_banner.winfo_manager():
                    self.apply_banner.pack(
                        fill="x", pady=(8, 0), before=self.presets_frame
                    )
            else:
                if self.apply_banner.winfo_manager():
                    self.apply_banner.pack_forget()
        except tk.TclError:
            pass

    def start_casting(self) -> None:
        if self._closing or self.starting:
            return
        if self._update_blocked:
            self._notify("当前版本已失效，请先完成更新", kind="error")
            self.show_update_required()
            return
        if not self.components.ready or not self.adb or not self.runner:
            self._notify("投屏组件未就绪，无法启动", kind="error")
            return
        views = sorted(
            (self.views[key] for key in self.selected if key in self.views),
            key=lambda item: item.sort_key,
        )
        if not views:
            self._notify("请先在左侧勾选一台设备", kind="warning")
            return
        record_limit = _parse_int(self.record_limit_var.get(), 0, 0, 86400)
        if self.record_var.get() and str(self.record_limit_var.get()).strip() not in {"", "0"}:
            try:
                int(str(self.record_limit_var.get()).strip())
            except ValueError:
                self._notify("限制录制时间必须是整数秒", kind="warning")
                return
        record_dir = self.record_dir_var.get().strip() or str(self.settings.record_dir)
        self.record_limit_var.set(str(record_limit))
        config_snapshot = {
            "screen_mode": self.screen_mode_var.get(),
            "bitrate": self.bitrate_var.get(),
            "fps": _parse_int(self.fps_var.get(), 15, 1, 120),
            "resolution": self.resolution_var.get(),
            "codec": self.codec_var.get(),
            "audio": self.audio_var.get(),
            "always_on_top": self.always_on_top_var.get(),
            "fullscreen": self.fullscreen_var.get(),
            "record": self.record_var.get(),
            "record_dir": record_dir,
            "record_limit": record_limit,
        }
        self._applied_snapshot = self._param_snapshot()
        logger.info(
            "本次投屏参数：分辨率 %s · 码率 %s · 帧率 %d fps · 编码 %s · 音频 %s · 录屏 %s",
            config_snapshot["resolution"],
            config_snapshot["bitrate"],
            config_snapshot["fps"],
            "H.265" if config_snapshot["codec"] == "h265" else "H.264",
            "开" if config_snapshot["audio"] else "关",
            "开" if config_snapshot["record"] else "关",
        )
        self.starting = True
        self._update_actions()
        targets = [(view.address, view.title) for view in views]
        logger.info("准备启动 %d 台设备投屏...", len(targets))

        def work() -> None:
            success = 0
            failed: list[str] = []
            skipped: list[str] = []
            serials: list[str] = []
            aborted = False
            try:
                for index, (address, label) in enumerate(targets):
                    if self._closing:
                        aborted = True
                        break
                    view = self.views.get(address.lower())
                    if not view:
                        failed.append(address)
                        continue
                    if self.runner and address in self.runner.active_serials():
                        skipped.append(label)
                        continue
                    try:
                        if not view.online:
                            if view.wireless and view.remembered:
                                ok, message = self.adb.connect(address)
                                if not ok:
                                    logger.error("✕ 重连失败：%s（%s）", address, _truncate(message, 100))
                                    failed.append(label)
                                    continue
                                logger.info("✓ 已重连：%s", address)
                                try:
                                    props = self.adb.get_properties_summary(address)
                                    self._post(self._remember_connection, address, props)
                                except Exception:  # noqa: BLE001
                                    pass
                            else:
                                logger.warning("跳过离线设备：%s", label)
                                failed.append(label)
                                continue
                        verify_ok, verify_message = self._verify_ready(self.adb, address)
                        if not verify_ok:
                            logger.error("✕ 设备不在线，跳过：%s（%s）", label, verify_message)
                            failed.append(label)
                            continue
                        launch = dict(config_snapshot)
                        if view.profile_enabled:
                            for key in (
                                "resolution", "bitrate", "fps", "codec",
                                "audio", "screen_mode",
                            ):
                                if key in view.profile:
                                    launch[key] = view.profile[key]
                            logger.info(
                                "设备专属参数生效：%s → %s · %s · %s fps · %s",
                                label,
                                launch["resolution"],
                                launch["bitrate"],
                                launch["fps"],
                                "H.265" if launch["codec"] == "h265" else "H.264",
                            )
                        if launch["screen_mode"] == "on":
                            self.adb.wake(address)
                        config = LaunchConfig(
                            serial=address,
                            label=label if label and label != "记忆设备" else address,
                            resolution=launch["resolution"],
                            bitrate=launch["bitrate"],
                            fps=launch["fps"],
                            codec=launch["codec"],
                            audio=launch["audio"],
                            always_on_top=config_snapshot["always_on_top"],
                            fullscreen=config_snapshot["fullscreen"],
                            screen_off=launch["screen_mode"] == "off",
                            record=config_snapshot["record"],
                            record_dir=config_snapshot["record_dir"],
                            record_limit=config_snapshot["record_limit"],
                            window_position=self._window_position(index),
                            adb_path=str(self.components.adb),
                        )
                        self.runner.start(config)
                        serials.append(address)
                        self.runner.wait_ready(address, timeout=12.0)
                        success += 1
                    except Exception as exc:  # noqa: BLE001
                        logger.error("✕ 启动失败：%s（%s）", label, exc)
                        failed.append(label)
            except Exception as exc:  # noqa: BLE001
                logger.exception("启动投屏时发生异常：%s", exc)
            finally:
                self._post(self._finish_start, success, failed, skipped, serials, aborted)

        threading.Thread(target=work, name="start-casting", daemon=True).start()

    @staticmethod
    def _verify_ready(adb, address: str) -> tuple[bool, str]:
        """Confirm the device still reports ``device`` before launching scrcpy."""
        for attempt in range(2):
            try:
                devices, error = adb.devices()
            except Exception as exc:  # noqa: BLE001
                return False, str(exc)
            for device in devices:
                if device.serial == address:
                    if device.online:
                        return True, ""
                    return False, f"状态 {device.state}"
            if attempt == 0:
                time.sleep(0.6)
        return False, error or "adb 设备列表中没有该地址"

    def _window_position(self, index: int) -> tuple[int, int]:
        try:
            screen_w = self.root.winfo_screenwidth()
            screen_h = self.root.winfo_screenheight()
        except tk.TclError:
            return (80 + index * 48, 60 + index * 36)
        x = 74 + (index % 5) * 48
        y = 58 + (index % 5) * 36
        return (min(x, max(20, screen_w - 420)), min(y, max(20, screen_h - 320)))

    def _finish_start(
        self,
        success: int,
        failed: list[str],
        skipped: list[str],
        serials: list[str] | None = None,
        aborted: bool = False,
    ) -> None:
        if self._closing:
            return
        self.starting = False
        self._update_actions()
        self.refresh_devices()
        tracked = serials or []
        if aborted:
            logger.warning("启动流程被中断，已启动 %d 台", len(tracked))
        if tracked:
            self.root.after(1500, lambda items=tuple(tracked): self._verify_started(items))
        if success:
            message = f"已启动 {success} 台设备投屏"
            if failed:
                message += f"，{len(failed)} 台失败"
            self._notify(message, kind="success" if not failed else "warning")
        else:
            if failed:
                logger.error("没有设备成功启动投屏")
                self._notify("启动失败，请查看日志", kind="error")
            elif skipped:
                self._notify("选中的设备已经在投屏中", kind="info")
            else:
                self._notify("没有可投屏的设备", kind="warning")

    def _verify_started(self, serials: tuple[str, ...]) -> None:
        """Warn explicitly when a device window disappeared right after launch."""
        if self._closing or not self.runner:
            return
        alive = self.runner.active_serials()
        missing = [serial for serial in serials if serial not in alive]
        if not missing:
            return
        names = []
        for serial in missing:
            view = self.views.get(serial.lower())
            names.append(view.title if view else serial)
        logger.warning(
            "有 %d 台设备投屏窗口已意外关闭：%s（可查看上方诊断信息）",
            len(missing),
            "、".join(names),
        )
        self._notify(
            f"{len(missing)} 台设备投屏窗口意外关闭，请查看日志中的诊断信息",
            kind="warning",
        )

    def _update_banner_state(self) -> None:
        if not hasattr(self, "update_banner"):
            return
        status = self._update_status
        if self._update_blocked and status is not None:
            text = f"版本 {status.current} 已失效，请更新到 {status.latest}"
            self.update_banner_label.configure(text=text)
            if not self.update_banner.winfo_manager():
                self.update_banner.pack(fill="x", pady=(8, 0), before=self.presets_frame)
        elif self.update_banner.winfo_manager():
            self.update_banner.pack_forget()

    def _refresh_update_tab_badge(self) -> None:
        widgets = self._tab_widgets.get("about")
        if not widgets:
            return
        text = widgets.get("base_text", "关于和更新")
        base = text
        status = self._update_status
        try:
            if status is not None and status.blocked:
                widgets["label"].configure(text=f"{base} ⚠", fg=COLORS["danger"])
            elif status is not None and status.state == "available":
                widgets["label"].configure(text=f"{base} ·新")
            else:
                widgets["label"].configure(text=base)
        except tk.TclError:
            pass

    def _hide_update_tabs(self) -> None:
        for key in ("media", "tools"):
            widgets = self._tab_widgets.get(key)
            if not widgets:
                continue
            try:
                widgets["holder"].pack_forget()
            except tk.TclError:
                pass
        nav = None
        if getattr(self, "_update_lock_label", None) is None:
            try:
                nav = self._tab_widgets["media"]["parent"]
            except (KeyError, tk.TclError):
                nav = None
            self._update_lock_label = (
                tk.Label(
                    nav,
                    text="⚠ 更新后解锁媒体中心 / 工具箱",
                    bg=COLORS["bg"],
                    fg=COLORS["danger"],
                    font=FONT_TINY,
                    padx=8,
                )
                if nav is not None
                else None
            )
        if self._update_lock_label is not None:
            if nav is None:
                try:
                    nav = self._tab_widgets["media"]["parent"]
                except (KeyError, tk.TclError):
                    nav = None
            if nav is not None:
                try:
                    self._update_lock_label.pack(side="left", in_=nav, padx=(4, 0))
                except tk.TclError:
                    pass

    def _show_update_tabs(self) -> None:
        if getattr(self, "_update_lock_label", None) is not None:
            try:
                self._update_lock_label.pack_forget()
            except tk.TclError:
                pass
        for key in ("media", "tools"):
            widgets = self._tab_widgets.get(key)
            if not widgets:
                continue
            parent = widgets.get("parent")
            if parent is None:
                continue
            try:
                widgets["holder"].pack(side="left", in_=parent)
            except tk.TclError:
                pass

    def _refresh_update_lock(self) -> None:
        if self._update_blocked:
            self._hide_update_tabs()
            if self.active_tab in {"media", "tools"}:
                self.show_tab("start", log_event=False)
        else:
            self._show_update_tabs()

    # ---------------------------------------------------------------- updates
    def check_updates(self, manual: bool = False) -> None:
        if self._closing:
            return
        self._update_source_label = (
            "已关闭（环境变量）" if offline_mode_requested() else manifest_url()
        )
        if manual:
            self._notify("正在检查更新…", kind="info")

        def done(status: UpdateStatus) -> None:
            self._post(self._on_update_result, status, manual)

        check_for_updates_async(done)

    def _on_update_result(self, status: UpdateStatus, manual: bool) -> None:
        if self._closing:
            return
        self._update_status = status
        self._update_blocked = status.blocked
        if status.state == "blocked":
            logger.warning(
                "版本检查：当前 %s，最低可用 %s —— 必须更新后才能继续使用",
                status.current,
                status.min_supported,
            )
        elif status.state == "available":
            logger.info("版本检查：发现新版本 %s", status.latest)
        elif status.state == "up_to_date":
            logger.info("版本检查：已是最新版本 %s", status.current)
        else:
            logger.info("版本检查未完成（不影响使用）：%s", status.error or "未知原因")
        try:
            self.about_page.refresh()
        except tk.TclError:
            pass
        self._refresh_update_tab_badge()
        self._refresh_update_lock()
        self._update_actions()
        self._update_banner_state()
        if status.blocked:
            self.show_update_required()
            return
        if status.state == "available" and manual:
            self._open_update_dialog(UpdateAvailableDialog(self.root, self, status))
        elif status.state == "available":
            self._notify(
                f"发现新版本 {status.latest}，可到“关于和更新”下载",
                kind="info",
            )
        elif manual:
            if status.state == "up_to_date":
                self._notify("当前已是最新版本", kind="success")
            else:
                self._notify(
                    f"检查更新失败：{_truncate(status.error or '网络不可用', 60)}",
                    kind="warning",
                )

    def _open_update_dialog(self, dialog) -> None:
        if self._update_dialog is not None:
            try:
                if self._update_dialog.winfo_exists():
                    self._update_dialog.lift()
                    return
            except tk.TclError:
                pass
        self._update_dialog = dialog
        dialog.show()

    def _reassert_update_banner(self) -> None:
        """Keep the blocked banner visible after blocking modal overlays."""
        if self._update_blocked:
            self._update_banner_state()

    def show_update_required(self) -> None:
        status = self._update_status
        if status is None or not status.blocked or self._closing:
            return
        self._update_auto_shown = True
        self._open_update_dialog(UpdateRequiredDialog(self.root, self, status))

    @property
    def update_blocked(self) -> bool:
        return self._update_blocked

    def open_update_page(self, url: str) -> None:
        if not url:
            self._notify("没有配置更新地址", kind="warning")
            return
        logger.info("打开更新地址：%s", url)
        try:
            os.startfile(url)  # type: ignore[attr-defined]
        except OSError:
            webbrowser.open(url)

    def update_download_dir(self) -> Path:
        return data_root() / "updates"

    def download_update(self, status: UpdateStatus, on_progress, on_done) -> None:
        def work() -> None:
            try:
                path = download_release(
                    status,
                    self.update_download_dir(),
                    on_progress=lambda received, total: self._post(on_progress, received, total),
                )
                message = (
                    f"已下载：{path.name}\n请解压后覆盖原程序文件夹，再重新打开。\n"
                    f"SHA256：{sha256_file(path)}"
                )
                self._post(on_done, True, message)
            except Exception as exc:  # noqa: BLE001
                logger.error("下载更新失败：%s", exc)
                self._post(on_done, False, f"下载失败：{exc}")

        threading.Thread(target=work, name="update-download", daemon=True).start()

    def quit_for_update(self) -> None:
        logger.info("用户选择退出程序以安装更新")
        self.root.after(60, self._finish_close)

    def _selected_online_views(self) -> list[DeviceView]:
        return sorted(
            (
                self.views[key]
                for key in self.selected
                if key in self.views and self.views[key].online
            ),
            key=lambda item: item.sort_key,
        )

    def send_key_to_selected(self, code: str, label: str) -> None:
        if not self.adb:
            self._notify("ADB 组件未就绪", kind="warning")
            return
        targets = self._selected_online_views()
        if not targets:
            self._notify("请先选择在线设备", kind="warning")
            return
        logger.info("同步按键「%s」→ %d 台设备", label, len(targets))

        def work() -> None:
            success = 0
            for view in targets:
                try:
                    if self.adb.keyevent(view.address, code):
                        success += 1
                except Exception as exc:  # noqa: BLE001
                    logger.warning("按键发送失败 %s：%s", view.address, exc)
            self._post(
                self._notify,
                f"已发送「{label}」到 {success}/{len(targets)} 台设备",
                "success" if success == len(targets) else "warning",
            )

        threading.Thread(target=work, name="remote-key", daemon=True).start()

    def tile_casting_windows(self) -> None:
        if not self.runner:
            return
        count = self.runner.tile_windows()
        if count:
            self._notify(f"已平铺 {count} 个投屏窗口", kind="success")
        else:
            self._notify("当前没有可平铺的投屏窗口", kind="warning")

    def apply_low_latency(self) -> None:
        self.resolution_var.set("1280")
        self.bitrate_var.set("8M")
        self.fps_var.set("60")
        self.codec_var.set("h264")
        self.audio_var.set(False)
        self.screen_mode_var.set("on")
        self._notify(
            "已应用低延迟预设：1280 · 8Mbps · 60fps · H.264"
            + ("，投屏中可点“应用并重启”" if self.runner and self.runner.active_serials() else ""),
            kind="info",
        )

    def open_camera_mode(self, facing: str = "back") -> None:
        if self._update_blocked:
            self._notify("当前版本已失效，请先完成更新", kind="error")
            self.show_update_required()
            return
        if not self.adb or not self.runner:
            self._notify("投屏组件未就绪", kind="warning")
            return
        targets = self._selected_online_views()
        if not targets:
            targets = sorted(
                (view for view in self.views.values() if view.online),
                key=lambda item: item.sort_key,
            )
        if not targets:
            self._notify("没有在线设备可打开摄像头", kind="warning")
            return
        target = targets[0]
        if target.address in self.runner.active_serials():
            self._notify("该设备已在投屏，请先停止再打开摄像头模式", kind="warning")
            return
        resolution = self.resolution_var.get()
        config = LaunchConfig(
            serial=target.address,
            label=f"{target.title} 摄像头",
            resolution=resolution,
            bitrate=self.bitrate_var.get(),
            fps=30,
            codec="h264",
            audio=False,
            video_source="camera",
            camera_facing=facing,
            screen_off=False,
            window_title=f"安卓投屏 · {target.title} · 摄像头",
            window_position=self._window_position(len(self.runner.active_serials())),
            adb_path=str(self.components.adb),
        )
        try:
            self.runner.start(config)
        except Exception as exc:  # noqa: BLE001
            logger.error("打开摄像头模式失败：%s", exc)
            self._notify("摄像头模式启动失败，请查看日志", kind="error")
            return
        facing_label = "前置" if facing == "front" else "后置"
        logger.info("✓ 已打开摄像头模式：%s（%s）", target.title, facing_label)
        self._notify(f"已打开 {target.title} 的{facing_label}摄像头", kind="success")
        self.refresh_devices()

    def _pick_apk(self) -> None:
        path = filedialog.askopenfilename(
            parent=self.root,
            title="选择要安装的 APK",
            filetypes=[("Android APK", "*.apk"), ("所有文件", "*.*")],
        )
        if path:
            self._install_apk(Path(path))

    def install_apk_to_selected(self) -> None:
        self._pick_apk()

    def _install_apk(self, path: Path) -> None:
        if not self.adb:
            self._notify("ADB 组件未就绪", kind="warning")
            return
        targets = self._selected_online_views()
        if not targets:
            self._notify("请先选择在线设备", kind="warning")
            return
        self._notify(f"正在安装 APK 到 {len(targets)} 台设备…", kind="info")
        logger.info("批量安装 APK：%s → %d 台设备", path.name, len(targets))

        def work() -> None:
            success = 0
            for view in targets:
                try:
                    ok, message = self.adb.install_apk(view.address, path)
                except Exception as exc:  # noqa: BLE001
                    ok, message = False, str(exc)
                if ok:
                    success += 1
                    logger.info("✓ APK 安装成功：%s · %s", view.title, path.name)
                else:
                    logger.error("✕ APK 安装失败：%s（%s）", view.title, message)
            self._post(
                self._notify,
                f"APK 安装完成：{success}/{len(targets)} 台成功",
                "success" if success == len(targets) else "warning",
            )

        threading.Thread(target=work, name="install-apk", daemon=True).start()

    def push_file_to_selected(self) -> None:
        if not self.adb:
            self._notify("ADB 组件未就绪", kind="warning")
            return
        targets = self._selected_online_views()
        if not targets:
            self._notify("请先选择在线设备", kind="warning")
            return
        path = filedialog.askopenfilename(
            parent=self.root,
            title="选择要推送到手机的文件",
            filetypes=[("所有文件", "*.*")],
        )
        if not path:
            return
        local = Path(path)
        logger.info("推送文件：%s → %d 台设备", local.name, len(targets))
        self._notify(f"正在推送 {local.name}…", kind="info")

        def work() -> None:
            success = 0
            for view in targets:
                try:
                    ok, message = self.adb.push_file(
                        view.address, local, "/sdcard/Download/"
                    )
                except Exception as exc:  # noqa: BLE001
                    ok, message = False, str(exc)
                if ok:
                    success += 1
                    logger.info("✓ 文件已推送：%s · %s", view.title, local.name)
                else:
                    logger.error("✕ 文件推送失败：%s（%s）", view.title, message)
            self._post(
                self._notify,
                f"文件推送完成：{success}/{len(targets)} 台成功（Download 目录）",
                "success" if success == len(targets) else "warning",
            )

        threading.Thread(target=work, name="push-file", daemon=True).start()

    def stop_all(self) -> None:
        if not self.runner:
            return
        if self._restart_pending:
            self._restart_pending = set()
            logger.info("已取消“应用参数并重启”")
            self._notify("已取消参数重启", kind="info")
            self._update_actions()
        count = len(self.runner.active_serials())
        if not count:
            return
        logger.info("正在停止全部投屏（%d 台）...", count)
        self.runner.stop_all()

    def restart_casting(self) -> None:
        """Stop the running sessions and relaunch them with current parameters."""
        if not self.runner or self._restart_pending or self.starting:
            return
        active = list(self.runner.active_serials())
        if not active:
            self._notify("当前没有正在投屏的设备", kind="info")
            return
        self._restart_pending = set(active)
        for serial in active:
            self.selected.add(serial.lower())
        logger.info("为应用新参数，正在停止 %d 台投屏...", len(active))
        self._update_actions()
        self.runner.stop_all()
        self._poll_restart()

    def _poll_restart(self) -> None:
        if self._closing:
            return
        if self.runner and self.runner.active_serials():
            self.root.after(300, self._poll_restart)
            return
        if self._restart_pending:
            logger.info("已停止完毕，使用新参数重新投屏...")
            self._restart_pending = set()
            self.start_casting()
        else:
            self._update_actions()

    def stop_device(self, address: str) -> None:
        if not self.runner:
            return
        if self.runner.stop(address):
            logger.info("已请求停止：%s", address)
        self._update_actions()

    def _on_session_end(self, session: Session, code: int, intentional: bool) -> None:
        if self._closing:
            return
        self._post(self._handle_session_end, session.serial, session.label, code, intentional)

    def _handle_session_end(self, serial: str, label: str, code: int, intentional: bool) -> None:
        if self._closing:
            return
        self._render_devices(preserve=True)
        self._update_actions()
        if not intentional and code not in (0,):
            self._notify(f"{label} 的投屏意外结束", kind="warning")

    # --------------------------------------------------------------- wireless
    def open_wireless_pairing(self) -> None:
        if not self.adb:
            self._notify("ADB 组件未就绪", kind="warning")
            return
        dialog = WirelessPairDialog(
            self.root,
            on_discover=lambda: self._discover_wireless(dialog),
            on_pair=lambda pair_addr, code, connect_addr, done: self._pair_wireless(
                dialog, pair_addr, code, connect_addr, done
            ),
        )
        self._pair_dialog = dialog
        dialog.show()
        self._discover_wireless(dialog)

    def _discover_wireless(self, dialog) -> None:
        adb = self.adb
        if not adb:
            return

        def work() -> None:
            services, error = adb.mdns_services()
            self._post(dialog.set_services, services, error)

        threading.Thread(target=work, name="adb-mdns", daemon=True).start()

    def _pair_wireless(
        self,
        dialog,
        pair_address: str,
        code: str,
        connect_address: str,
        done: Callable[[bool, str], None],
    ) -> None:
        adb = self.adb
        if not adb:
            self._post(done, False, "ADB 组件未就绪")
            return

        def work() -> None:
            try:
                ok, message = adb.pair(pair_address, code)
                if not ok:
                    self._post(done, False, message or "配对失败")
                    return
                target = connect_address.strip()
                host = pair_address.rsplit(":", 1)[0]
                if not target:
                    services, _error = adb.mdns_services()
                    for service in services:
                        if service.is_connect and service.address.rsplit(":", 1)[0] == host:
                            target = service.address
                            break
                if not target:
                    target = f"{host}:5555"
                connected, connect_message = adb.connect(target)
                if not connected:
                    self._post(
                        done,
                        False,
                        f"配对成功，但连接失败：{_truncate(connect_message, 90)}",
                    )
                    return
                props: dict = {}
                try:
                    props = adb.get_properties_summary(target)
                except Exception:  # noqa: BLE001
                    props = {}
                self._post(self._paired_success, target, props)
                self._post(done, True, f"配对并连接成功：{target}")
            except Exception as exc:  # noqa: BLE001
                logger.exception("无线配对异常：%s", exc)
                self._post(done, False, f"配对异常：{exc}")

        threading.Thread(target=work, name="adb-pair", daemon=True).start()

    def _paired_success(self, address: str, props: dict) -> None:
        if self._closing:
            return
        model = props.get("model", "") or address
        android = props.get("android", "")
        existing = self.book.get(address)
        display_name = existing.name if existing and existing.name else model
        self.book.upsert(
            address,
            name=display_name,
            model=model,
            android=android,
            count_connection=True,
        )
        self.selected.add(address.lower())
        logger.info("✓ Android 无线调试配对并连接成功：%s", address)
        self._set_wireless_status(f"无线配对成功：{address}", "success")
        self._notify(f"配对成功：{display_name}", kind="success", log=False)
        try:
            self.port_var.set(address.rsplit(":", 1)[-1])
        except tk.TclError:
            pass
        self._render_all()
        self.refresh_devices()

    def _validate_port(self) -> int | None:
        raw = self.port_var.get().strip()
        if not raw:
            self.port_var.set("5555")
            return 5555
        try:
            port = int(raw)
        except ValueError:
            self._notify("网络端口必须是 1-65535 的数字", kind="warning")
            return None
        if not 1 <= port <= 65535:
            self._notify("网络端口必须在 1-65535 之间", kind="warning")
            return None
        self.port_var.set(str(port))
        return port

    @staticmethod
    def _has_inline_port(raw: str) -> bool:
        raw = (raw or "").strip()
        return (":" in raw and not raw.startswith("[")) or ("]:" in raw)

    def connect_from_entry(self) -> None:
        raw = self.ip_var.get().strip()
        if not raw:
            self._notify("请输入设备 IP 地址或 IP:端口", kind="warning")
            return
        if self._has_inline_port(raw):
            port = 5555
        else:
            port = self._validate_port()
            if port is None:
                return
        try:
            address = normalize_address(raw, port)
        except ValueError as exc:
            self._notify(str(exc), kind="warning")
            return
        self._connect_address(address, source="entry")

    def _connect_address(self, address: str, *, source: str = "manual") -> None:
        if self._wireless_busy or not self.adb:
            return
        self._wireless_busy = True
        self._set_wireless_status(f"正在连接 {address} …", "info")
        self._update_actions()
        logger.info("正在连接无线设备：%s", address)

        def work() -> None:
            try:
                ok, message = self.adb.connect(address)
            except Exception as exc:  # noqa: BLE001
                ok, message = False, str(exc)
            props: dict = {}
            if ok:
                try:
                    props = self.adb.get_properties_summary(address)
                except Exception:  # noqa: BLE001
                    props = {}
            self._post(self._finish_connect, address, ok, message, props, source)

        threading.Thread(target=work, name="adb-connect", daemon=True).start()

    def _finish_connect(self, address: str, ok: bool, message: str, props: dict, source: str) -> None:
        if self._closing:
            return
        self._wireless_busy = False
        if ok:
            model = props.get("model", "") or address
            android = props.get("android", "")
            existing = self.book.get(address)
            display_name = existing.name if existing and existing.name else model
            self.book.upsert(
                address,
                name=display_name,
                model=model,
                android=android,
                count_connection=True,
            )
            self.selected.add(address.lower())
            try:
                self.port_var.set(address.rsplit(":", 1)[-1])
            except tk.TclError:
                pass
            logger.info("✓ 无线连接成功：%s · %s", address, model)
            self._set_wireless_status(f"已连接并记忆：{address}", "success")
            self._notify(f"已连接 {model}", kind="success", log=False)
            self.ip_var.set("")
            self._render_all()
            self.refresh_devices()
        else:
            logger.error("✕ 无线连接失败：%s（%s）", address, _truncate(message, 140))
            self._set_wireless_status(f"连接失败：{_truncate(message, 74)}", "error")
            self._notify("连接失败，请查看日志", kind="error")
            self._update_actions()

    def _remember_connection(self, address: str, props: dict) -> None:
        if self._closing:
            return
        existing = self.book.get(address)
        model = props.get("model", "") or (existing.model if existing else "")
        display_name = existing.name if existing and existing.name else model
        self.book.upsert(
            address,
            name=display_name,
            model=model,
            android=props.get("android", ""),
            count_connection=True,
        )
        self._render_devices(preserve=True)

    def usb_to_wireless(self) -> None:
        if self._wireless_busy or not self.adb:
            return
        port = self._validate_port()
        if port is None:
            return
        candidates = [
            self.views[key]
            for key in self.selected
            if key in self.views and self.views[key].online and not self.views[key].wireless
        ]
        if not candidates:
            candidates = [
                view
                for view in self.views.values()
                if view.online and not view.wireless
            ]
        candidates = [v for v in candidates if not v.address.startswith("emulator-")]
        if not candidates:
            self._notify("请先用 USB 连接手机并允许调试（模拟器无需转换）", kind="warning")
            return
        target = candidates[0]
        self._wireless_busy = True
        self._update_actions()
        self._set_wireless_status(f"正在将 {target.title} 切换为无线…", "info")
        logger.info("一键有线转无线：%s，端口 %d", target.address, port)

        def work() -> None:
            wireless_address = ""
            ok = False
            message = ""
            props: dict = {}
            try:
                ip = self.adb.get_wlan_ip(target.address)
                if not ip:
                    message = "未获取到手机 Wi-Fi IP，请确认手机已连接同一 Wi-Fi。"
                else:
                    logger.info("手机 Wi-Fi IP：%s", ip)
                    tcp_ok, tcp_message = self.adb.tcpip(target.address, port)
                    if not tcp_ok:
                        message = tcp_message or "开启 TCP/IP 模式失败"
                    else:
                        logger.info("已开启 TCP/IP 模式，等待 ADB 重启...")
                        time.sleep(1.7)
                        wireless_address = f"{ip}:{port}"
                        for attempt in range(3):
                            if self._closing:
                                return
                            ok, message = self.adb.connect(wireless_address)
                            if ok:
                                break
                            logger.info(
                                "无线连接重试 %d/3：%s",
                                attempt + 1,
                                _truncate(message, 100),
                            )
                            time.sleep(1.2)
                        if ok:
                            try:
                                props = self.adb.get_properties_summary(wireless_address)
                            except Exception:  # noqa: BLE001
                                props = {}
            except Exception as exc:  # noqa: BLE001
                logger.exception("一键有线转无线时发生异常：%s", exc)
                ok = False
                message = f"操作异常：{exc}"
            finally:
                self._post(
                    self._finish_usb_to_wireless,
                    target.address,
                    wireless_address,
                    ok,
                    message,
                    props,
                )

        threading.Thread(target=work, name="usb-to-wireless", daemon=True).start()

    def _finish_usb_to_wireless(
        self,
        usb_serial: str,
        wireless_address: str,
        ok: bool,
        message: str,
        props: dict | None = None,
    ) -> None:
        if self._closing:
            return
        self._wireless_busy = False
        if ok and wireless_address:
            props = props or {}
            model = props.get("model", "") or wireless_address
            existing = self.book.get(wireless_address)
            display_name = existing.name if existing and existing.name else model
            self.book.upsert(
                wireless_address,
                name=display_name,
                model=model,
                android=props.get("android", ""),
                count_connection=True,
            )
            if usb_serial.lower() in self.selected:
                self.selected.discard(usb_serial.lower())
            self.selected.add(wireless_address.lower())
            logger.info("✓ 已切换为无线连接：%s", wireless_address)
            self._set_wireless_status(f"已切换无线：{wireless_address}", "success")
            self._notify(f"已切换为无线连接：{wireless_address}", kind="success", log=False)
            self.port_var.set(wireless_address.rsplit(":", 1)[-1])
            self.refresh_devices()
        else:
            logger.error("✕ 一键有线转无线失败：%s", message)
            self._set_wireless_status(f"切换失败：{_truncate(message, 70)}", "error")
            self._notify("切换无线失败，请查看日志", kind="error")
        self._render_all()
        self._update_actions()

    def disconnect_wireless(self) -> None:
        if not self.adb or self._wireless_busy:
            return
        targets = [
            view
            for view in self.views.values()
            if view.online and view.wireless and view.address.lower() in self.selected
        ]
        if not targets:
            targets = [view for view in self.views.values() if view.online and view.wireless][:1]
        if not targets:
            self._notify("当前没有可断开的无线设备", kind="warning")
            return
        addresses = [view.address for view in targets]
        if self.runner:
            for address in addresses:
                self.runner.stop(address)
        self._wireless_busy = True
        self._update_actions()
        self._set_wireless_status(f"正在断开 {addresses[0]} …", "info")

        def work() -> None:
            try:
                for address in addresses:
                    if self._closing:
                        return
                    ok, message = self.adb.disconnect(address)
                    if ok:
                        logger.info("已断开无线连接：%s", address)
                    else:
                        logger.warning("断开无线连接失败：%s（%s）", address, message)
            except Exception as exc:  # noqa: BLE001
                logger.exception("断开无线连接时发生异常：%s", exc)
            finally:
                self._post(self._finish_disconnect, addresses)

        threading.Thread(target=work, name="adb-disconnect", daemon=True).start()

    def _finish_disconnect(self, addresses: list[str]) -> None:
        if self._closing:
            return
        self._wireless_busy = False
        self._set_wireless_status("已断开无线连接，设备仍保留在记忆中。", "info")
        self._notify("已断开无线连接", kind="info", log=False)
        for address in addresses:
            view = self.views.get(address.lower())
            if view:
                view.state = "offline"
                view.casting = False
        self.refresh_devices()
        self._render_all()
        self._update_actions()

    def _set_wireless_status(self, text: str, kind: str = "info") -> None:
        colors = {
            "info": COLORS["muted_2"],
            "success": COLORS["success"],
            "warning": COLORS["warning"],
            "error": COLORS["danger"],
        }
        try:
            self.wireless_status.configure(
                text=text, fg=colors.get(kind, COLORS["muted_2"])
            )
        except tk.TclError:
            pass

    # ----------------------------------------------------------------- dialogs
    def open_text_input(self) -> None:
        targets = [self.views[key] for key in self.selected if key in self.views and self.views[key].online]
        if not targets:
            self._notify("请先选择在线设备", kind="warning")
            return
        dialog = TextInputDialog(
            self.root,
            [view.title for view in targets],
            lambda text, done: self._send_text_async(targets, text, done),
        )
        dialog.show()

    def _send_text_async(self, targets: list[DeviceView], text: str, done: Callable[[bool, str], None]) -> None:
        def work() -> None:
            ok_count = 0
            failures: list[tuple[str, str]] = []
            try:
                for view in targets:
                    if self._closing or not self.adb:
                        break
                    ok, message = self.adb.send_text(view.address, text)
                    if ok:
                        ok_count += 1
                    else:
                        failures.append((view.title, message))
            except Exception as exc:  # noqa: BLE001
                logger.exception("发送文字时发生异常：%s", exc)
                failures.append(("设备", str(exc)))
            if failures:
                reason = failures[0][1]
                if "ADBKeyboard" in reason:
                    message = (
                        f"已发送 {ok_count}/{len(targets)} 台。中文输入需要 ADBKeyboard；"
                        "请点“复制内容”，在投屏窗口按 Ctrl+V 粘贴。"
                    )
                else:
                    message = f"已发送 {ok_count}/{len(targets)} 台，失败原因：{reason}"
                logger.warning("文字输入：%s", message)
                self._post(done, False, message)
            else:
                logger.info("✓ 文字已发送到 %d 台设备", ok_count)
                self._post(done, True, f"已发送到 {ok_count} 台设备")

        threading.Thread(target=work, name="send-text", daemon=True).start()

    def query_selected_info(self) -> None:
        selected_views = [
            self.views[key]
            for key in self.selected
            if key in self.views and self.views[key].online
        ]
        if not selected_views:
            if self.runner:
                active = self.runner.active_serials()
                selected_views = [
                    view for view in self.views.values() if view.address in active
                ]
            if not selected_views:
                selected_views = [view for view in self.views.values() if view.online][:4]
        if not selected_views:
            self._notify("没有可查询的在线设备", kind="warning")
            return
        self.query_info([view.address for view in selected_views[:4]])

    def query_info(self, addresses: list[str]) -> None:
        if not self.adb:
            self._notify("ADB 组件未就绪", kind="warning")
            return
        logger.info("正在查询 %d 台设备连接信息...", len(addresses))
        self._notify("正在查询设备信息…", kind="info")

        def work() -> None:
            sections: list[str] = []
            try:
                for index, address in enumerate(addresses, start=1):
                    view = self.views.get(address.lower())
                    lines = [
                        f"设备 {index} / {len(addresses)}",
                        "────────────────────────────────────────",
                        f"显示名称   : {view.title if view else address}",
                        f"连接地址   : {address}",
                        f"连接方式   : {view.connection_label if view else '未知'}",
                        f"记忆设备   : {'是' if view and view.remembered else '否'}",
                    ]
                    try:
                        info = self.adb.get_full_info(address)
                        lines.extend(
                            [
                                f"型号       : {info.get('model') or '未知'}",
                                f"安卓版本   : {info.get('android') or '未知'} (SDK {info.get('sdk') or '?'})",
                                f"屏幕分辨率 : {info.get('resolution') or '未知'}",
                                f"电池电量   : {info.get('battery') or '未知'}",
                                f"Wi-Fi IP   : {info.get('wlan_ip') or '未连接 Wi-Fi'}",
                                f"设备序列号 : {info.get('serialno') or '未知'}",
                            ]
                        )
                    except Exception as exc:  # noqa: BLE001
                        lines.append(f"查询失败   : {exc}")
                    sections.append("\n".join(lines))
            except Exception as exc:  # noqa: BLE001
                logger.exception("查询设备信息时发生异常：%s", exc)
                sections.append(f"查询失败：{exc}")
            content = "\n\n".join(sections) or "没有获取到设备信息。"
            self._post(self._show_info_dialog, content, len(addresses))

        threading.Thread(target=work, name="query-info", daemon=True).start()

    def _show_info_dialog(self, content: str, count: int) -> None:
        if self._closing:
            return
        logger.info("✓ 已获取 %d 台设备连接信息", count)
        dialog = InfoDialog(
            self.root,
            "设备连接信息",
            f"{count} 台设备 · 查询结果",
            content,
        )
        dialog.show()

    # ------------------------------------------------------------------- logs
    def _poll(self) -> None:
        if self._closing:
            return
        processed_calls = 0
        try:
            while processed_calls < 28:
                item = self._ui_queue.get_nowait()
                processed_calls += 1
                try:
                    item()
                except Exception:  # noqa: BLE001
                    logger.exception("处理界面回调时出错")
        except queue.Empty:
            pass
        processed_logs = 0
        try:
            while processed_logs < 120:
                kind, levelno, message = self._log_queue.get_nowait()
                processed_logs += 1
                if kind == "log":
                    self._append_log(levelno, message)
        except queue.Empty:
            pass
        try:
            self._poll_job = self.root.after(60, self._poll)
        except tk.TclError:
            self._poll_job = None

    def _append_log(self, levelno: int, message: str) -> None:
        if not hasattr(self, "log_text"):
            return
        try:
            at_bottom = self.log_text.yview()[1] >= 0.985
        except tk.TclError:
            return
        tag = "info"
        if levelno >= logging.ERROR or message.lstrip().startswith("✕"):
            tag = "error"
        elif "✓" in message:
            tag = "success"
        elif levelno >= logging.WARNING or "⚠" in message:
            tag = "warning"
        try:
            self.log_text.configure(state="normal")
            self.log_text.insert("end", message + "\n", tag)
            line_count = int(self.log_text.index("end-1c").split(".")[0])
            if line_count > 900:
                self.log_text.delete("1.0", "120.0")
            self.log_text.configure(state="disabled")
            if at_bottom:
                self.log_text.see("end")
        except tk.TclError:
            pass

    def _append_raw_lines(self, text: str, tag: str = "info") -> None:
        self.log_text.configure(state="normal")
        self.log_text.insert("end", text, tag)
        self.log_text.configure(state="disabled")
        self.log_text.see("end")

    def _toggle_log_collapse(self) -> None:
        self.log_collapsed = not self.log_collapsed
        if self.log_collapsed:
            self.log_body.pack_forget()
            self.log_toggle.configure(text="展开")
        else:
            self.log_body.pack(fill="both", expand=True, padx=12, pady=(0, 10))
            self.log_toggle.configure(text="收起")

    def _show_log_menu(self, event) -> None:
        try:
            self._log_menu.tk_popup(event.x_root, event.y_root)
        finally:
            self._log_menu.grab_release()

    def copy_log(self) -> None:
        content = self.log_text.get("1.0", "end-1c")
        self._copy_text(content, "日志已复制")

    def clear_log(self) -> None:
        try:
            self.log_text.configure(state="normal")
            self.log_text.delete("1.0", "end")
            self.log_text.configure(state="disabled")
            logger.info("日志已清空")
        except tk.TclError:
            pass

    def _copy_text(self, content: str, message: str = "已复制") -> None:
        if not content:
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(content)
        self._notify(message, kind="info", log=False)

    def _notify(self, message: str, kind: str = "info", *, log: bool = True) -> None:
        if self._closing:
            return
        if log:
            if kind == "success":
                logger.info("✓ %s", message)
            elif kind == "warning":
                logger.warning("⚠ %s", message)
            elif kind == "error":
                logger.error("✕ %s", message)
            else:
                logger.info("%s", message)
        if not self._toast_widget:
            return
        colors = {
            "success": (COLORS["accent_2"], COLORS["accent_soft"], COLORS["accent_dim"]),
            "warning": (COLORS["warning"], "#33230F", "#5C4A26"),
            "error": (COLORS["danger"], "#33141E", "#5A2B37"),
            "info": (COLORS["text_soft"], COLORS["panel_alt"], COLORS["border"]),
        }
        fg, bg, border = colors.get(kind, colors["info"])
        try:
            self._toast_widget.configure(
                text=_truncate(message, 70),
                fg=fg,
                bg=bg,
                highlightbackground=border,
            )
            self._toast_widget.place(relx=1.0, x=-22, y=88, anchor="ne")
            self._toast_widget.lift()
            if self._toast_job:
                self.root.after_cancel(self._toast_job)
            self._toast_job = self.root.after(3200, self._hide_toast)
        except tk.TclError:
            pass

    def _hide_toast(self) -> None:
        self._toast_job = None
        try:
            if self._toast_widget:
                self._toast_widget.place_forget()
        except tk.TclError:
            pass

    def log(self, message: str, level: str = "info") -> None:
        getattr(logger, level if level in {"debug", "info", "warning", "error"} else "info")(message)

    # ------------------------------------------------------------------ misc
    def show_tab(self, key: str, *, log_event: bool = True) -> None:
        if key not in self._frames:
            key = "start"
        self.active_tab = key
        for page in self._frames.values():
            page.pack_forget()
        self._frames[key].pack(fill="both", expand=True)
        for name, widgets in self._tab_widgets.items():
            base = widgets.get("base_text", "")
            if name == key:
                widgets["label"].configure(fg=COLORS["accent_2"], bg=COLORS["tab_active_bg"])
                widgets["holder"].configure(bg=COLORS["tab_active_bg"])
                widgets["underline"].configure(bg=COLORS["accent"], height=2)
            else:
                widgets["label"].configure(fg=COLORS["muted"], bg=COLORS["bg"])
                widgets["holder"].configure(bg=COLORS["bg"])
                widgets["underline"].configure(bg=COLORS["bg"])
        self._refresh_update_tab_badge()
        self._refresh_update_lock()
        self._update_banner_state()
        if key == "start":
            try:
                self.start_scroll.to_top()
            except tk.TclError:
                pass
        elif key == "media":
            try:
                self.media_page.refresh()
                self.media_page.scroll.to_top()
            except tk.TclError:
                pass
        elif key == "tools":
            try:
                self.toolbox_page.scroll.to_top()
            except tk.TclError:
                pass
        elif key == "help":
            try:
                self.help_page.scroll.to_top()
            except tk.TclError:
                pass
        elif key == "about":
            try:
                self.about_page.refresh()
                self.about_page.scroll.to_top()
            except tk.TclError:
                pass
        elif key == "skin":
            try:
                self.appearance_page.scroll.to_top()
            except tk.TclError:
                pass

    def _show_tab_no_event(self, key: str) -> None:
        self.active_tab = key
        for page in self._frames.values():
            page.pack_forget()
        self._frames[key].pack(fill="both", expand=True)
        for name, widgets in self._tab_widgets.items():
            active = name == key
            widgets["label"].configure(
                fg=COLORS["accent_2"] if active else COLORS["muted"],
                bg=COLORS["tab_active_bg"] if active else COLORS["bg"],
            )
            widgets["holder"].configure(bg=COLORS["tab_active_bg"] if active else COLORS["bg"])
            widgets["underline"].configure(bg=COLORS["accent"] if active else COLORS["bg"])

    def browse_record_dir(self) -> None:
        initial = self.record_dir_var.get().strip() or str(self.settings.record_dir)
        path = filedialog.askdirectory(
            parent=self.root,
            title="选择录屏保存目录",
            initialdir=initial if Path(initial).exists() else str(Path.home()),
        )
        if path:
            self.record_dir_var.set(str(Path(path)))

    def media_record_dir(self) -> Path:
        raw = self.record_dir_var.get().strip() or str(self.settings.record_dir)
        return Path(raw).expanduser()

    def screenshot_dir(self) -> Path:
        return self.media_record_dir() / "Screenshots"

    def open_media_dir(self) -> None:
        self._open_path(self.media_record_dir())

    def capture_selected_screenshots(self) -> None:
        if not self.adb:
            self._notify("ADB 组件未就绪", kind="warning")
            return
        if self._screenshot_busy:
            self._notify("正在截图，请稍候…", kind="info")
            return
        views = sorted(
            (
                self.views[key]
                for key in self.selected
                if key in self.views and self.views[key].online
            ),
            key=lambda item: item.sort_key,
        )
        if not views:
            self._notify("请先选择在线设备", kind="warning")
            return
        folder = self.screenshot_dir()
        stamp = time.strftime("%Y%m%d_%H%M%S")
        self._screenshot_busy = True
        self._update_actions()
        logger.info("正在为 %d 台设备截图...", len(views))
        self._notify(f"正在截图 {len(views)} 台设备…", kind="info")

        def work() -> None:
            results: list[tuple[str, bool, str]] = []
            for index, view in enumerate(views, start=1):
                tag = safe_filename(view.address.replace(":", "_"), "dev")[-10:]
                filename = f"{safe_filename(view.title)}_{stamp}_{tag}_{index}.png"
                ok, message = self.adb.capture_screenshot(view.address, folder / filename)
                results.append((view.title, ok, message))
            self._post(self._finish_screenshots, results, folder)

        threading.Thread(target=work, name="screenshots", daemon=True).start()

    def _finish_screenshots(
        self, results: list[tuple[str, bool, str]], folder: Path
    ) -> None:
        if self._closing:
            return
        self._screenshot_busy = False
        successes = [item for item in results if item[1]]
        failures = [item for item in results if not item[1]]
        for title, _ok, message in successes:
            logger.info("✓ 截图已保存：%s", title)
        for title, _ok, message in failures:
            logger.warning("✕ 截图失败：%s（%s）", title, message)
        try:
            self.media_page.refresh()
        except (AttributeError, tk.TclError):
            pass
        if successes:
            self._notify(
                f"已保存 {len(successes)} 张截图到 {folder}",
                kind="success" if not failures else "warning",
            )
        else:
            self._notify("截图失败，请查看日志", kind="error")
        self._update_actions()

    def _toggle_record_controls(self) -> None:
        enabled = bool(self.record_var.get())
        try:
            # Recording options remain editable while the feature is off, so
            # the directory and time limit can be prepared ahead of a cast.
            self.record_dir_entry.set_enabled(True)
            self.record_limit_entry.set_enabled(True)
            self.browse_btn.set_enabled(True)
            self.record_limit_hint.configure(fg=COLORS["muted_2"])
        except (AttributeError, tk.TclError):
            pass
        self._schedule_settings_save()

    def _schedule_settings_save(self) -> None:
        if not self._ui_ready or self._closing:
            return
        if self._settings_job:
            try:
                self.root.after_cancel(self._settings_job)
            except tk.TclError:
                pass
        self._settings_job = self.root.after(600, self._save_settings)

    def _collect_settings(self) -> Settings:
        settings = self.settings
        settings.screen_mode = self.screen_mode_var.get()
        settings.bitrate = self.bitrate_var.get()
        settings.fps = self.fps_var.get()
        settings.resolution = self.resolution_var.get()
        settings.codec = self.codec_var.get()
        settings.always_on_top = bool(self.always_on_top_var.get())
        settings.fullscreen = bool(self.fullscreen_var.get())
        settings.audio = bool(self.audio_var.get())
        settings.record_enabled = bool(self.record_var.get())
        settings.record_limit = _parse_int(self.record_limit_var.get(), 0, 0, 86400)
        settings.record_dir = self.record_dir_var.get().strip() or settings.record_dir
        raw_port = self.port_var.get().strip()
        settings.port = str(_parse_int(raw_port, int(settings.port), 1, 65535))
        settings.auto_connect_memory = bool(self.auto_connect_var.get())
        settings.filter_mode = self.filter_mode
        try:
            geometry = self.root.geometry()
            if re.match(r"^\d{3,5}x\d{3,5}[+-]\d{1,5}[+-]\d{1,5}$", geometry):
                settings.geometry = geometry
        except tk.TclError:
            pass
        return settings.normalized()

    def _save_settings(self) -> None:
        self._settings_job = None
        if self._closing:
            return
        try:
            self._collect_settings().save()
        except OSError as exc:
            logger.warning("保存设置失败：%s", exc)

    def _post(self, callback: Callable, *args, **kwargs) -> None:
        if self._closing:
            return
        self._ui_queue.put(lambda: callback(*args, **kwargs))

    def _open_path(self, path: Path) -> None:
        path.mkdir(parents=True, exist_ok=True)
        try:
            os.startfile(str(path))  # type: ignore[attr-defined]
        except OSError as exc:
            logger.warning("无法打开目录：%s", exc)

    def open_data_dir(self) -> None:
        self._open_path(data_root())

    def open_logs_dir(self) -> None:
        self._open_path(logs_dir())

    def copy_diagnostics(self) -> None:
        lines = [
            f"{APP_DISPLAY_NAME} v{APP_VERSION} ({APP_BUILD})",
            self.components.diagnostics(),
            f"记忆设备: {len(self.book.all())} 台",
            f"当前设备: {len(self.views)} 台，在线 {sum(1 for v in self.views.values() if v.online)} 台",
            f"投屏中: {len(self.runner.active_serials()) if self.runner else 0} 台",
            f"数据目录: {data_root()}",
            f"日志目录: {logs_dir()}",
        ]
        self._copy_text("\n".join(lines), "诊断信息已复制")

    # ------------------------------------------------------------------- close
    def request_close(self) -> None:
        if self._closing:
            return
        active = self.runner.active_serials() if self.runner else set()
        if active:
            ConfirmDialog(
                self.root,
                "退出程序",
                f"当前有 {len(active)} 台设备正在投屏。\n退出会停止所有投屏窗口，是否继续？",
                self._finish_close,
                confirm_text="停止并退出",
                dangerous=True,
            ).show()
        else:
            self._finish_close()

    def _finish_close(self) -> None:
        if self._closing:
            return
        self._closing = True
        try:
            self._collect_settings().save()
        except OSError:
            pass
        if self.runner:
            self.runner.shutdown()
        self._stop_hotkeys()
        if self._watchdog_job:
            try:
                self.root.after_cancel(self._watchdog_job)
            except tk.TclError:
                pass
            self._watchdog_job = None
        logger.info("应用退出")
        for handler in list(logger.handlers):
            try:
                handler.flush()
            except Exception:
                pass
        for job in (self._poll_job, self._settings_job, self._search_job, self._toast_job):
            if job:
                try:
                    self.root.after_cancel(job)
                except tk.TclError:
                    pass
        try:
            self.root.destroy()
        except tk.TclError:
            pass
