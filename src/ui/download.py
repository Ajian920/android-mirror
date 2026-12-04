"""Launch-time download hub.

The app never replaces itself: the primary button opens the GitHub release page
in the default browser and the user installs the new build manually. The three
domestic mirrors stay available for users who cannot reach GitHub.

The dialog still shows whether a newer version exists (read-only check), so the
user knows why they are being asked to update.
"""

from __future__ import annotations

import tkinter as tk
from typing import Callable

from ..paths import APP_VERSION, DOWNLOAD_LINKS
from ..selfupdate import UpdateCheck
from .dialogs import BaseDialog
from .theme import COLORS, FONT_H3, FONT_SMALL, FONT_TINY
from .widgets import Divider, RoundedButton

GITHUB_PAGE = DOWNLOAD_LINKS[0][3]


class DownloadDialog(BaseDialog):
    def __init__(
        self,
        parent: tk.Misc,
        *,
        open_link: Callable[[str, str], None],
        on_recheck: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(
            parent,
            "版本更新",
            f"当前版本 v{APP_VERSION} · 更新后体验更完整的功能",
            width=640,
            height=520,
        )
        self._open_link = open_link
        self._on_recheck = on_recheck
        self._check: UpdateCheck | None = None
        self._checking = True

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
            text="点击后会在浏览器打开 GitHub 下载页，下载后手动解压覆盖即可。",
            bg=COLORS["bg"],
            fg=COLORS["muted"],
            font=FONT_TINY,
            anchor="w",
            justify="left",
            wraplength=400,
        )
        self.primary_btn = RoundedButton(
            self.primary_row,
            "打开发布页",
            self._primary,
            kind="primary",
            width=118,
            height=32,
            font=FONT_TINY,
            parent_bg=COLORS["bg"],
        )
        self.primary_btn.pack(side="right")
        self.primary_label.pack(side="left", fill="x", expand=True)

        self.recheck_btn = RoundedButton(
            self.body,
            "重新检查版本",
            self._recheck,
            kind="ghost",
            width=110,
            height=28,
            font=FONT_TINY,
            parent_bg=COLORS["bg"],
        )

        tk.Label(
            self.body,
            text="国内网盘下载（GitHub 打不开时使用）",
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
            text="本程序不会自动替换文件，请自行解压覆盖",
            bg=COLORS["bg"],
            fg=COLORS["muted_2"],
            font=FONT_TINY,
        ).pack(side="left")
        Divider(self.body, bg=COLORS["border_soft"]).pack(
            side="bottom", fill="x", pady=(6, 0)
        )

    # ------------------------------------------------------------------- state
    def set_checking(self) -> None:
        self._checking = True
        self._apply(lambda: self.hero.configure(
            text="正在检查新版本…", fg=COLORS["text_soft"]
        ))
        self._apply(lambda: self.primary_btn.set_enabled(True))
        self._apply(lambda: self.primary_btn.set_text("打开发布页"))
        self._apply(lambda: self.recheck_btn.pack_forget())

    def set_check(self, check: UpdateCheck) -> None:
        self._check = check
        self._checking = False
        if check.has_update and check.release is not None:
            notes = check.release.notes.strip().splitlines() if check.release.notes else []
            summary = notes[0][:80] if notes else "更新后体验更完整的功能与更稳定的投屏。"
            text = f"发现新版本 {check.release.tag}。\n{summary}"
            color = COLORS["accent_2"]
            page = check.release.page_url or GITHUB_PAGE
            label = "打开发布页"
        elif check.state == "up_to_date":
            version = check.release.tag if check.release else APP_VERSION
            text = f"当前已是最新版本（{version}）。如需重新下载，可以打开发布页。"
            color = COLORS["success"]
            page = GITHUB_PAGE
            label = "打开发布页"
        else:
            self.set_offline(check.error)
            return
        self._page_url = page
        self._apply(lambda: self.hero.configure(text=text, fg=color))
        self._apply(lambda: self.primary_btn.set_text(label))
        self._apply(lambda: self.primary_btn.set_enabled(True))
        self._apply(lambda: self.recheck_btn.pack_forget())

    def set_offline(self, error: str = "") -> None:
        reason = (error or "").strip()
        text = "暂时无法检查更新"
        if reason:
            text += f"（{reason[:60]}）"
        text += "。可以直接打开发布页，或使用下面的国内网盘。"
        self._checking = False
        self._page_url = GITHUB_PAGE
        self._apply(lambda: self.hero.configure(text=text, fg=COLORS["muted"]))
        self._apply(lambda: self.primary_btn.set_text("打开发布页"))
        self._apply(lambda: self.primary_btn.set_enabled(True))
        self._apply(lambda: self.recheck_btn.pack(fill="x", pady=(6, 0)))

    def _recheck(self) -> None:
        if self._on_recheck is None:
            return
        self.set_checking()
        self._on_recheck()

    def _apply(self, callback: Callable[[], None]) -> None:
        try:
            callback()
        except tk.TclError:
            pass

    def _primary(self) -> None:
        url = getattr(self, "_page_url", "") or GITHUB_PAGE
        self._open_link(url, "GitHub 发布页")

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
