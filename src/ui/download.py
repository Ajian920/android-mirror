"""Launch-time download hub.

Every launch shows one dialog: the direct update first, then the domestic
mirror downloads. It never checks for the latest version and never blocks the
app; closing the dialog just returns to the main window.
"""

from __future__ import annotations

import tkinter as tk
from typing import Callable

from ..paths import APP_VERSION, DOWNLOAD_LINKS
from .dialogs import BaseDialog
from .theme import COLORS, FONT_H3, FONT_SMALL, FONT_TINY
from .widgets import Divider, RoundedButton


class DownloadDialog(BaseDialog):
    def __init__(
        self,
        parent: tk.Misc,
        *,
        open_link: Callable[[str, str], None],
    ) -> None:
        super().__init__(
            parent,
            "下载最新版本",
            f"当前版本 v{APP_VERSION} · 更新后体验更完整的功能",
            width=640,
            height=560,
        )
        self._open_link = open_link

        tk.Label(
            self.body,
            text="当前版本可能偏低，更新后可以体验更完整的功能。",
            bg=COLORS["bg_soft"],
            fg=COLORS["text_soft"],
            font=FONT_SMALL,
            justify="left",
            wraplength=540,
            padx=12,
            pady=8,
            anchor="w",
        ).pack(fill="x")

        tk.Label(
            self.body,
            text="选择下载方式",
            bg=COLORS["bg"],
            fg=COLORS["text"],
            font=FONT_H3,
            anchor="w",
        ).pack(fill="x", pady=(10, 6))

        for index, (kind, name, hint, url) in enumerate(DOWNLOAD_LINKS):
            self._build_row(kind, name, hint, url, primary=index == 0)

        actions = tk.Frame(self.body, bg=COLORS["bg"])
        actions.pack(side="bottom", fill="x", pady=(10, 4))
        RoundedButton(
            actions,
            "关闭",
            self.close,
            kind="secondary",
            width=96,
            height=34,
            parent_bg=COLORS["bg"],
        ).pack(side="right")
        tk.Label(
            actions,
            text="链接打不开时，可以换一个下载方式",
            bg=COLORS["bg"],
            fg=COLORS["muted_2"],
            font=FONT_TINY,
        ).pack(side="left")
        Divider(self.body, bg=COLORS["border_soft"]).pack(
            side="bottom", fill="x", pady=(6, 0)
        )

    def _build_row(
        self,
        kind: str,
        name: str,
        hint: str,
        url: str,
        *,
        primary: bool,
    ) -> None:
        row = tk.Frame(
            self.body,
            bg=COLORS["panel"],
            highlightthickness=1,
            highlightbackground=COLORS["accent"] if primary else COLORS["border_soft"],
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
            "前往更新" if kind == "direct" else "打开链接",
            lambda u=url, n=name: self._open_link(u, n),
            kind="primary" if primary else "secondary",
            width=98,
            height=30,
            font=FONT_TINY,
            parent_bg=COLORS["panel"],
        ).grid(row=0, column=1, padx=(10, 0))
