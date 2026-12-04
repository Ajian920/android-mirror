"""Launch-time download hub with one-click self update.

On every launch the dialog reports the current version and offers:

1. **直接更新** – downloads the new single-file executable, swaps it in and
   restarts the app (falls back to the release page when unavailable);
2. **光鸭云盘 / 夸克网盘 / 迅雷网盘** – manual mirrors that never depend on GitHub.
"""

from __future__ import annotations

import tkinter as tk
from typing import Callable

from ..paths import APP_VERSION, DOWNLOAD_LINKS
from ..selfupdate import UpdateCheck, is_frozen
from .dialogs import BaseDialog
from .theme import COLORS, FONT_H3, FONT_SMALL, FONT_TINY
from .widgets import Divider, RoundedButton


class DownloadDialog(BaseDialog):
    def __init__(
        self,
        parent: tk.Misc,
        *,
        open_link: Callable[[str, str], None],
        on_update: Callable[[], None] | None = None,
        on_recheck: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(
            parent,
            "版本更新",
            f"当前版本 v{APP_VERSION} · 可以一键更新到最新版",
            width=640,
            height=560,
        )
        self._open_link = open_link
        self._on_update = on_update
        self._on_recheck = on_recheck
        self._check: UpdateCheck | None = None
        self._busy = False
        self._primary_mode = "update"
        self.progress = tk.Canvas(
            self.body, height=8, bg=COLORS["bg"], highlightthickness=0, bd=0
        )

        self.hero = tk.Label(
            self.body,
            text="正在检查新版本…",
            bg=COLORS["bg_soft"],
            fg=COLORS["text_soft"],
            font=FONT_SMALL,
            justify="left",
            wraplength=540,
            padx=12,
            pady=10,
            anchor="w",
        )
        self.hero.pack(fill="x")

        self.primary_row = tk.Frame(self.body, bg=COLORS["bg"])
        self.primary_row.pack(fill="x", pady=(10, 0))
        self.primary_label = tk.Label(
            self.primary_row,
            text="",
            bg=COLORS["bg"],
            fg=COLORS["muted"],
            font=FONT_TINY,
            anchor="w",
            justify="left",
            wraplength=420,
        )
        self.primary_btn = RoundedButton(
            self.primary_row,
            "直接更新",
            self._primary,
            kind="primary",
            width=104,
            height=32,
            font=FONT_TINY,
            parent_bg=COLORS["bg"],
        )
        self.primary_btn.pack(side="right")
        self.primary_label.pack(side="left", fill="x", expand=True)

        tk.Label(
            self.body,
            text="国内网盘下载（打不开直接更新时使用）",
            bg=COLORS["bg"],
            fg=COLORS["text"],
            font=FONT_H3,
            anchor="w",
        ).pack(fill="x", pady=(12, 6))

        for kind, name, hint, url in DOWNLOAD_LINKS[1:]:
            self._build_row(kind, name, hint, url)

        actions = tk.Frame(self.body, bg=COLORS["bg"])
        actions.pack(side="bottom", fill="x", pady=(10, 4))
        RoundedButton(
            actions,
            "以后再说",
            self.close,
            kind="secondary",
            width=96,
            height=34,
            parent_bg=COLORS["bg"],
        ).pack(side="right")
        tk.Label(
            actions,
            text="更新会自动替换旧版本并重新打开程序",
            bg=COLORS["bg"],
            fg=COLORS["muted_2"],
            font=FONT_TINY,
        ).pack(side="left")
        Divider(self.body, bg=COLORS["border_soft"]).pack(
            side="bottom", fill="x", pady=(6, 0)
        )

    # ------------------------------------------------------------------- state
    def set_checking(self) -> None:
        self._apply(lambda: self.hero.configure(
            text="正在检查新版本…", fg=COLORS["text_soft"]
        ))
        self._apply(lambda: self._set_primary_mode("update"))

    def _set_primary_mode(self, mode: str) -> None:
        """mode: update (self update) | retry (re-check) | page (browser)."""
        self._primary_mode = mode
        if mode == "update":
            self.primary_btn.set_text("立即更新")
            self.primary_btn.set_enabled(True)
        elif mode == "retry":
            self.primary_btn.set_text("重新检查")
            self.primary_btn.set_enabled(True)
        else:
            self.primary_btn.set_text("打开发布页")
            self.primary_btn.set_enabled(True)

    def set_offline(self, error: str = "") -> None:
        """Checking failed: never jump to GitHub, offer a retry instead."""
        reason = (error or "").strip()
        text = "暂时无法检查更新"
        if reason:
            text += f"（{reason[:60]}）"
        text += "。可以先继续使用，稍后点“重新检查”。"
        self._apply(lambda: self.hero.configure(text=text, fg=COLORS["muted"]))
        self._apply(lambda: self._set_primary_mode("retry"))
        self._apply(lambda: self.primary_label.configure(
            text="检查失败不会打开网页，也不会影响正常使用。"
        ))
        self._apply(self._close_progress)

    def set_check(self, check: UpdateCheck) -> None:
        self._check = check
        if check.has_update and check.release is not None:
            notes = check.release.notes.strip().splitlines() if check.release.notes else []
            summary = notes[0][:80] if notes else "更新后体验更完整的功能与更稳定的投屏。"
            text = f"发现新版本 {check.release.tag}，可以直接更新并自动重启。\n{summary}"
            self._apply(lambda: self.hero.configure(text=text, fg=COLORS["accent_2"]))
            self._apply(lambda: self._set_primary_mode("update"))
            self._apply(lambda: self.primary_label.configure(
                text="下载完成后会替换当前程序，并自动重新打开新版本。"
            ))
        elif check.state == "up_to_date":
            version = check.release.tag if check.release else APP_VERSION
            self._apply(lambda: self.hero.configure(
                text=f"当前已是最新版本（{version}）。如需手动下载，可以使用下面的国内网盘。",
                fg=COLORS["success"],
            ))
            self._apply(lambda: self.primary_btn.set_enabled(False))
            self._apply(lambda: self.primary_btn.set_text("已是最新"))
            self._apply(lambda: self.primary_label.configure(text="没有可用的自动更新。"))
        else:
            self._apply(lambda: self.set_offline(check.error))
        self._apply(self._close_progress)

    def begin_progress(self, label: str) -> None:
        self._busy = True

        def update() -> None:
            self.progress.pack(fill="x", pady=(8, 0))
            self.progress.delete("all")
            self.primary_btn.set_enabled(False)
            self.primary_label.configure(text=label)

        self._apply(update)

    def update_progress(self, received: int, total: int) -> None:
        def draw() -> None:
            self.progress.delete("all")
            width = max(1, self.progress.winfo_width())
            percent = (received / total) if total else 0.0
            self.progress.create_rectangle(
                0, 0, int(width * min(1.0, percent)), 8,
                fill=COLORS["accent"], outline="",
            )
            text = f"正在下载新版本 {received / 1024 / 1024:.1f} MB"
            if total:
                text += f" / {total / 1024 / 1024:.1f} MB（{percent * 100:.0f}%）"
            self.primary_label.configure(text=text)

        self._apply(draw)

    def finish_progress(self, ok: bool, message: str) -> None:
        self._busy = False

        def done() -> None:
            self.primary_label.configure(
                text=message, fg=COLORS["success"] if ok else COLORS["danger"]
            )
            self.progress.delete("all")
            self.progress.create_rectangle(
                0, 0, self.progress.winfo_width(), 8,
                fill=COLORS["success"] if ok else COLORS["danger"], outline="",
            )
            self.primary_btn.set_enabled(True)

        self._apply(done)

    def _close_progress(self) -> None:
        self.progress.delete("all")
        self.progress.pack_forget()

    def _apply(self, callback: Callable[[], None]) -> None:
        try:
            callback()
        except tk.TclError:
            pass

    def _primary(self) -> None:
        if self._busy:
            return
        mode = getattr(self, "_primary_mode", "update")
        if mode == "retry":
            if self._on_recheck is not None:
                self._on_recheck()
            return
        check = self._check
        if (
            check is not None
            and check.has_update
            and self._on_update is not None
        ):
            self._on_update()
            return
        if self._on_update is not None and is_frozen():
            # Bundled build without a resolved release: explain instead of jumping out.
            self.primary_label.configure(
                text="暂时没有可用的更新信息，请点“重新检查”或使用下面的网盘。"
            )
            return
        self._open_link(DOWNLOAD_LINKS[0][3], DOWNLOAD_LINKS[0][1])

    def _build_row(self, kind: str, name: str, hint: str, url: str) -> None:
        row = tk.Frame(
            self.body,
            bg=COLORS["panel"],
            highlightthickness=1,
            highlightbackground=COLORS["border_soft"],
        )
        row.pack(fill="x", pady=(0, 6))
        body = tk.Frame(row, bg=COLORS["panel"])
        body.pack(fill="x", padx=10, pady=7)
        body.grid_columnconfigure(0, weight=1)

        text = tk.Frame(body, bg=COLORS["panel"])
        text.grid(row=0, column=0, sticky="w")
        tk.Label(
            text,
            text=name,
            bg=COLORS["panel"],
            fg=COLORS["text"],
            font=FONT_H3,
            anchor="w",
        ).pack(anchor="w")
        tk.Label(
            text,
            text=hint,
            bg=COLORS["panel"],
            fg=COLORS["muted_2"],
            font=FONT_TINY,
            anchor="w",
        ).pack(anchor="w", pady=(1, 0))

        RoundedButton(
            body,
            "打开链接",
            lambda u=url, n=name: self._open_link(u, n),
            kind="secondary",
            width=94,
            height=30,
            font=FONT_TINY,
            parent_bg=COLORS["panel"],
        ).grid(row=0, column=1, padx=(10, 0))
