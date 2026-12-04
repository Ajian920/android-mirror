"""Modal window shown when the running version must be updated."""

from __future__ import annotations

import os
import tkinter as tk

from .dialogs import BaseDialog
from .theme import COLORS, FONT_BODY, FONT_H2, FONT_SMALL, FONT_TINY
from .widgets import Divider, LinkLabel, RoundedButton


class UpdateRequiredDialog(BaseDialog):
    """Blocking dialog used when the version is below ``min_supported``."""

    def __init__(self, parent: tk.Misc, app, status) -> None:
        title = status.title or "需要更新后才能继续使用"
        super().__init__(
            parent,
            "必须更新",
            f"当前版本 {status.current} 已停止支持，最低可用版本为 {status.min_supported}",
            width=660,
            height=430,
        )
        self.app = app
        self.status = status
        self._save_job = None
        self._cancel = False
        self.protocol("WM_DELETE_WINDOW", self._quit)

        banner = tk.Frame(self.body, bg=COLORS["danger_dim"])
        banner.pack(fill="x")
        tk.Label(
            banner,
            text="⚠ 旧版本已失效",
            bg=COLORS["danger_dim"],
            fg=COLORS["danger"],
            font=FONT_H2,
            padx=14,
            pady=8,
            anchor="w",
        ).pack(fill="x")

        box = tk.Frame(self.body, bg=COLORS["panel"])
        box.pack(fill="x", pady=(12, 0))
        tk.Label(
            box,
            text=title,
            bg=COLORS["panel"],
            fg=COLORS["text"],
            font=FONT_H2,
            anchor="w",
            wraplength=590,
            justify="left",
        ).pack(fill="x", padx=14, pady=(12, 0))
        tk.Label(
            box,
            text=f"新版本：{status.latest}",
            bg=COLORS["panel"],
            fg=COLORS["accent_2"],
            font=FONT_SMALL,
            anchor="w",
        ).pack(fill="x", padx=14, pady=(4, 0))
        if status.notes:
            tk.Label(
                box,
                text=status.notes,
                bg=COLORS["panel"],
                fg=COLORS["muted"],
                font=FONT_SMALL,
                anchor="w",
                justify="left",
                wraplength=590,
            ).pack(fill="x", padx=14, pady=(8, 12))
        else:
            tk.Frame(box, bg=COLORS["panel"], height=8).pack(fill="x")

        self.status_label = tk.Label(
            self.body,
            text="下载并解压新版本覆盖原文件夹，然后重新打开程序即可继续使用。",
            bg=COLORS["bg"],
            fg=COLORS["muted_2"],
            font=FONT_TINY,
            anchor="w",
            justify="left",
            wraplength=590,
        )
        self.status_label.pack(fill="x", pady=(10, 0))

        self.progress = tk.Canvas(
            self.body, height=8, bg=COLORS["input"], highlightthickness=0, bd=0
        )
        links = tk.Frame(self.body, bg=COLORS["bg"])
        link_left = []
        link_right = []
        self._link_left = link_left
        self._link_right = link_right
        if status.download_url:
            LinkLabel(
                links,
                "打开发布页 ↗",
                lambda: self.app.open_update_page(status.download_url),
                fg=COLORS["accent_2"],
                bg=COLORS["bg"],
                font=FONT_TINY,
            ).pack(side="left")
        if status.release_url and status.release_url != status.download_url:
            LinkLabel(
                links,
                "查看更新说明 ↗",
                lambda: self.app.open_update_page(status.release_url),
                fg=COLORS["muted"],
                bg=COLORS["bg"],
                font=FONT_TINY,
            ).pack(side="left", padx=14)
        LinkLabel(
            links,
            "打开发布页失败？点这里复制地址",
            lambda: self._copy_link(),
            fg=COLORS["muted_2"],
            bg=COLORS["bg"],
            font=FONT_TINY,
        ).pack(side="right")

        actions = tk.Frame(self.body, bg=COLORS["bg"])
        actions.pack(side="bottom", fill="x", pady=(12, 4))
        self.quit_button = RoundedButton(
            actions,
            "退出程序",
            self._quit,
            kind="ghost",
            width=96,
            height=36,
            parent_bg=COLORS["bg"],
        )
        self.quit_button.pack(side="left")
        self.download_button = RoundedButton(
            actions,
            "下载更新包",
            self._download,
            kind="primary",
            width=136,
            height=36,
            parent_bg=COLORS["bg"],
        )
        self.download_button.pack(side="right")
        self._use_page = not status.zip_url
        if self._use_page:
            self.download_button.set_text("打开发布页")
        self.folder_button = RoundedButton(
            actions,
            "打开下载目录",
            self._open_downloads,
            kind="secondary",
            width=118,
            height=36,
            parent_bg=COLORS["bg"],
        )
        self.folder_button.pack(side="right", padx=(0, 8))
        self.progress.pack(fill="x", pady=(12, 0))
        Divider(self.body, bg=COLORS["border_soft"]).pack(fill="x", pady=(10, 0))
        links.pack(fill="x", pady=(8, 0))

    # ------------------------------------------------------------------ actions
    def _copy_link(self) -> None:
        link = self.status.download_url or self.status.release_url
        if not link:
            return
        self.clipboard_clear()
        self.clipboard_append(link)
        self.status_label.configure(text=f"已复制更新地址：{link}", fg=COLORS["success"])

    def _open_page(self) -> None:
        link = self.status.download_url or self.status.release_url
        if link:
            self.app.open_update_page(link)

    def _open_downloads(self) -> None:
        path = self.app.update_download_dir()
        path.mkdir(parents=True, exist_ok=True)
        try:
            os.startfile(str(path))  # type: ignore[attr-defined]
        except OSError:
            pass

    def _download(self) -> None:
        if self._use_page:
            self._open_page()
            return
        self.download_button.set_enabled(False)
        self.status_label.configure(text="正在下载更新包…", fg=COLORS["accent_2"])
        self.app.download_update(self.status, self._on_progress, self._on_done)

    def _on_progress(self, received: int, total: int) -> None:
        try:
            self.progress.delete("all")
            width = max(1, self.progress.winfo_width())
            percent = (received / total) if total else 0.0
            self.progress.create_rectangle(
                0, 0, int(width * min(1.0, percent)), 8, fill=COLORS["accent"], outline=""
            )
            text = f"已下载 {received / 1024 / 1024:.1f} MB"
            if total:
                text += f" / {total / 1024 / 1024:.1f} MB（{percent * 100:.0f}%）"
            self.status_label.configure(text=text, fg=COLORS["muted"])
        except tk.TclError:
            pass

    def _on_done(self, ok: bool, message: str) -> None:
        try:
            self.progress.delete("all")
            self.progress.create_rectangle(
                0, 0, self.progress.winfo_width(), 8,
                fill=COLORS["success"] if ok else COLORS["danger"], outline="",
            )
            self.status_label.configure(
                text=message, fg=COLORS["success"] if ok else COLORS["danger"]
            )
            if not ok:
                self.download_button.set_enabled(True)
            else:
                self.folder_button.set_text("打开文件夹")
        except tk.TclError:
            pass

    def _quit(self) -> None:
        self._cancel = True
        self.close()
        self.app.quit_for_update()


class UpdateAvailableDialog(BaseDialog):
    """Non-blocking notification for ordinary new versions."""

    def __init__(self, parent: tk.Misc, app, status) -> None:
        super().__init__(
            parent,
            status.title or f"发现新版本 {status.latest}",
            f"当前版本 {status.current} · 最新版本 {status.latest}",
            width=620,
            height=380,
        )
        self.app = app
        self.status = status
        if status.notes:
            tk.Label(
                self.body,
                text=status.notes,
                bg=COLORS["bg_soft"],
                fg=COLORS["muted"],
                font=FONT_SMALL,
                anchor="w",
                justify="left",
                wraplength=550,
                padx=12,
                pady=10,
            ).pack(fill="x")
        tk.Label(
            self.body,
            text="这个版本仍可继续使用，建议有空时下载新版本。",
            bg=COLORS["bg"],
            fg=COLORS["muted_2"],
            font=FONT_TINY,
            anchor="w",
        ).pack(fill="x", pady=(10, 0))
        actions = tk.Frame(self.body, bg=COLORS["bg"])
        actions.pack(side="bottom", fill="x", pady=(14, 0))
        RoundedButton(
            actions, "稍后提醒", self.close, kind="ghost", width=96, height=36,
            parent_bg=COLORS["bg"],
        ).pack(side="left")
        RoundedButton(
            actions, "关闭", self.close, kind="secondary", width=82, height=36,
            parent_bg=COLORS["bg"],
        ).pack(side="right")
        RoundedButton(
            actions,
            "下载新版本",
            lambda: (self.app.open_update_page(
                status.download_url or status.release_url
            ), self.close()),
            kind="primary",
            width=118,
            height=36,
            parent_bg=COLORS["bg"],
        ).pack(side="right", padx=(0, 8))
