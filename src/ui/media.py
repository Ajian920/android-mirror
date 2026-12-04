"""Screenshot / recording media center."""

from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path

import tkinter as tk

from .theme import COLORS, FONT_BODY, FONT_H2, FONT_H3, FONT_SMALL, FONT_TINY
from .widgets import Card, RoundedButton, ScrollFrame


def _human_size(size: int) -> str:
    if size >= 1024 * 1024:
        return f"{size / 1024 / 1024:.1f} MB"
    if size >= 1024:
        return f"{size / 1024:.0f} KB"
    return f"{size} B"


def _truncate(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"


class MediaPage(tk.Frame):
    def __init__(self, parent: tk.Misc, app) -> None:
        super().__init__(parent, bg=COLORS["bg"])
        self.app = app
        self.scroll = ScrollFrame(self, bg=COLORS["bg"], scrollbar=True)
        self.scroll.pack(fill="both", expand=True)
        page = tk.Frame(self.scroll.inner, bg=COLORS["bg"])
        page.pack(fill="both", expand=True, padx=(0, 8), pady=(0, 8))

        hero = Card(page, padx=18, pady=15)
        hero.pack(fill="x")
        tk.Label(
            hero.body,
            text="媒体中心",
            bg=COLORS["panel"],
            fg=COLORS["text"],
            font=FONT_H2,
            anchor="w",
        ).pack(fill="x")
        tk.Label(
            hero.body,
            text="截图与录屏集中管理。截图保存在录制目录下的 Screenshots 文件夹。",
            bg=COLORS["panel"],
            fg=COLORS["muted"],
            font=FONT_SMALL,
            anchor="w",
            justify="left",
            wraplength=660,
        ).pack(fill="x", pady=(3, 0))
        actions = tk.Frame(hero.body, bg=COLORS["panel"])
        actions.pack(fill="x", pady=(10, 0))
        RoundedButton(
            actions,
            "截图已选设备",
            self.app.capture_selected_screenshots,
            kind="primary",
            width=128,
            height=32,
            font=FONT_TINY,
            parent_bg=COLORS["panel"],
        ).pack(side="left")
        RoundedButton(
            actions,
            "刷新",
            self.refresh,
            kind="secondary",
            width=68,
            height=32,
            font=FONT_TINY,
            parent_bg=COLORS["panel"],
        ).pack(side="left", padx=(6, 0))
        RoundedButton(
            actions,
            "打开目录",
            self.app.open_media_dir,
            kind="ghost",
            width=86,
            height=32,
            font=FONT_TINY,
            parent_bg=COLORS["panel"],
        ).pack(side="left", padx=(6, 0))
        self.summary = tk.Label(
            actions,
            text="",
            bg=COLORS["panel"],
            fg=COLORS["muted_2"],
            font=FONT_TINY,
            anchor="e",
        )
        self.summary.pack(side="right")

        self.section = Card(page, padx=16, pady=13)
        self.section.pack(fill="x", pady=(12, 0))
        self.rows = tk.Frame(self.section.body, bg=COLORS["panel"])
        self.rows.pack(fill="x")
        self.empty_label = tk.Label(
            self.rows,
            text="还没有媒体文件。选中设备后点击“截图已选设备”，或在启动参数中开启录屏。",
            bg=COLORS["panel"],
            fg=COLORS["muted_2"],
            font=FONT_TINY,
            justify="left",
            anchor="w",
            wraplength=620,
        )
        self.refresh()

    def refresh(self) -> None:
        for child in self.rows.winfo_children():
            child.destroy()
        screenshot_dir = self.app.screenshot_dir()
        record_dir = self.app.media_record_dir()
        shots = sorted(
            screenshot_dir.glob("*.png"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )[:30] if screenshot_dir.exists() else []
        records = sorted(
            record_dir.glob("*.mp4"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )[:30] if record_dir.exists() else []
        self.summary.configure(text=f"截图 {len(shots)} · 录像 {len(records)}")
        if not shots and not records:
            self.empty_label = tk.Label(
                self.rows,
                text="还没有媒体文件。选中设备后点击“截图已选设备”，或在启动参数中开启录屏。",
                bg=COLORS["panel"],
                fg=COLORS["muted_2"],
                font=FONT_TINY,
                justify="left",
                anchor="w",
                wraplength=620,
            )
            self.empty_label.pack(fill="x", pady=(4, 0))
            return
        if shots:
            tk.Label(
                self.rows, text="截图", bg=COLORS["panel"], fg=COLORS["accent_2"],
                font=FONT_H3, anchor="w",
            ).pack(fill="x", pady=(2, 4))
            for path in shots:
                self._add_row(path, "PNG", COLORS["accent_2"])
        if records:
            tk.Label(
                self.rows, text="录像", bg=COLORS["panel"], fg=COLORS["record"],
                font=FONT_H3, anchor="w",
            ).pack(fill="x", pady=(10, 4))
            for path in records:
                self._add_row(path, "MP4", COLORS["record"])

    def _add_row(self, path: Path, kind: str, color: str) -> None:
        try:
            stat = path.stat()
            modified = datetime.fromtimestamp(stat.st_mtime).strftime("%m-%d %H:%M")
            size = _human_size(stat.st_size)
            exists = True
        except OSError:
            modified, size, exists = "-", "-", False
        row = tk.Frame(self.rows, bg=COLORS["panel_alt"])
        row.pack(fill="x", pady=(0, 4))
        inner = tk.Frame(row, bg=COLORS["panel_alt"])
        inner.pack(fill="x", padx=8, pady=5)
        tk.Label(
            inner, text=kind, bg=COLORS["panel_alt"], fg=color,
            font=FONT_TINY, width=4,
        ).pack(side="left")
        text = tk.Frame(inner, bg=COLORS["panel_alt"])
        text.pack(side="left", fill="x", expand=True, padx=(4, 0))
        tk.Label(
            text,
            text=_truncate(path.name, 62),
            bg=COLORS["panel_alt"],
            fg=COLORS["text_soft"],
            font=FONT_SMALL,
            anchor="w",
        ).pack(fill="x")
        tk.Label(
            text,
            text=f"{modified}   ·   {size}",
            bg=COLORS["panel_alt"],
            fg=COLORS["muted_2"],
            font=FONT_TINY,
            anchor="w",
        ).pack(fill="x")
        if exists:
            Link = tk.Label(
                inner, text="打开", bg=COLORS["panel_alt"], fg=COLORS["accent"],
                font=FONT_TINY, cursor="hand2", padx=6,
            )
            Link.pack(side="right")
            Link.bind("<Button-1>", lambda _e, p=path: self._open(p))
            folder = tk.Label(
                inner, text="目录", bg=COLORS["panel_alt"], fg=COLORS["muted"],
                font=FONT_TINY, cursor="hand2", padx=6,
            )
            folder.pack(side="right")
            folder.bind("<Button-1>", lambda _e, p=path: self.app._open_path(p.parent))

    def _open(self, path: Path) -> None:
        try:
            os.startfile(str(path))  # type: ignore[attr-defined]
        except OSError as exc:
            self.app._notify(f"打开文件失败：{exc}", kind="warning")
