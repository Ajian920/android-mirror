"""Appearance / skin settings page."""

from __future__ import annotations

import tkinter as tk

from .theme import (
    COLORS,
    FONT_BODY,
    FONT_H2,
    FONT_H3,
    FONT_SMALL,
    FONT_TINY,
    THEMES,
    font_scale_key,
    font_scale_label,
    theme_choices,
)
from .widgets import Card, RoundedButton, ScrollFrame, SegmentedControl


class ThemePreview(tk.Canvas):
    def __init__(self, master: tk.Misc, key: str, width: int = 128, height: int = 74) -> None:
        palette = THEMES[key]["colors"]
        super().__init__(
            master,
            width=width,
            height=height,
            bg=palette["bg"],
            highlightthickness=1,
            highlightbackground=palette["border"],
            bd=0,
        )
        self._preview_w = width
        self._preview_h = height
        self._p = palette
        self._draw()

    def _draw(self) -> None:
        p = self._p
        self.create_rectangle(8, 8, 76, 28, fill=p["panel"], outline=p["border"])
        self.create_rectangle(8, 34, 76, 64, fill=p["panel_alt"], outline=p["border_soft"])
        self.create_rectangle(84, 8, 120, 20, fill=p["accent"], outline="")
        self.create_rectangle(84, 26, 120, 36, fill=p["accent_2"], outline="")
        self.create_rectangle(84, 42, 120, 48, fill=p["text"], outline="")
        self.create_rectangle(84, 54, 106, 60, fill=p["muted"], outline="")
        self.create_rectangle(0, 0, self._preview_w, 3, fill=p["accent"], outline="")
        self.create_rectangle(
            0, self._preview_h - 3, self._preview_w, self._preview_h,
            fill=p["accent_2"], outline="",
        )


class AppearancePage(tk.Frame):
    def __init__(self, parent: tk.Misc, app) -> None:
        super().__init__(parent, bg=COLORS["bg"])
        self.app = app
        self.scroll = ScrollFrame(self, bg=COLORS["bg"], scrollbar=True)
        self.scroll.pack(fill="both", expand=True)
        page = tk.Frame(self.scroll.inner, bg=COLORS["bg"])
        page.pack(fill="both", expand=True, padx=(0, 8), pady=(0, 8))

        hero = Card(page, padx=18, pady=16)
        hero.pack(fill="x")
        tk.Label(
            hero.body,
            text="软件皮肤",
            bg=COLORS["panel"],
            fg=COLORS["text"],
            font=FONT_H2,
            anchor="w",
        ).pack(fill="x")
        tk.Label(
            hero.body,
            text="选择一套界面配色。应用后主界面会立即重建，正在投屏的窗口和会话不会中断。",
            bg=COLORS["panel"],
            fg=COLORS["muted"],
            font=FONT_SMALL,
            justify="left",
            wraplength=660,
        ).pack(anchor="w", pady=(4, 0))
        current = THEMES.get(self.app.settings.theme, THEMES["aurora"])
        tk.Label(
            hero.body,
            text=f"当前皮肤：{current['name']}  ·  {current['desc']}",
            bg=COLORS["panel"],
            fg=COLORS["accent_2"],
            font=FONT_TINY,
        ).pack(anchor="w", pady=(8, 0))

        font_card = Card(page, padx=18, pady=16)
        font_card.pack(fill="x", pady=(12, 0))
        font_head = tk.Frame(font_card.body, bg=COLORS["panel"])
        font_head.pack(fill="x")
        tk.Label(
            font_head,
            text="字体大小",
            bg=COLORS["panel"],
            fg=COLORS["text"],
            font=FONT_H2,
        ).pack(side="left")
        tk.Label(
            font_head,
            text=f"当前：{font_scale_label(self.app.settings.font_scale)}",
            bg=COLORS["panel"],
            fg=COLORS["accent_2"],
            font=FONT_TINY,
        ).pack(side="right")
        tk.Label(
            font_card.body,
            text="调整整个界面（设备列表、参数、日志、对话框）的字体大小，立即生效并自动保存。",
            bg=COLORS["panel"],
            fg=COLORS["muted"],
            font=FONT_SMALL,
            justify="left",
            wraplength=660,
        ).pack(anchor="w", pady=(4, 8))
        self.font_scale_var = tk.StringVar(
            value=font_scale_key(self.app.settings.font_scale)
        )
        SegmentedControl(
            font_card.body,
            [("small", "小"), ("standard", "标准"), ("large", "大"), ("xlarge", "特大")],
            self.font_scale_var,
            command=self.app.apply_font_scale,
            bg=COLORS["panel"],
            height=34,
        ).pack(fill="x")
        preview = tk.Frame(
            font_card.body,
            bg=COLORS["input"],
            highlightthickness=1,
            highlightbackground=COLORS["border_soft"],
        )
        preview.pack(fill="x", pady=(10, 0))
        tk.Label(
            preview,
            text="预览：192.168.1.20:5555 · 在线 · 1280 · 4 Mbps · 30 fps",
            bg=COLORS["input"],
            fg=COLORS["text_soft"],
            font=FONT_BODY,
            anchor="w",
        ).pack(fill="x", padx=12, pady=(9, 2))
        tk.Label(
            preview,
            text="小号说明文字：记忆设备会在启动时自动尝试重连，日志会记录实际参数。",
            bg=COLORS["input"],
            fg=COLORS["muted"],
            font=FONT_TINY,
            anchor="w",
        ).pack(fill="x", padx=12, pady=(0, 9))

        grid = tk.Frame(page, bg=COLORS["bg"])
        grid.pack(fill="x", pady=(12, 0))
        grid.grid_columnconfigure(0, weight=1, uniform="skin")
        grid.grid_columnconfigure(1, weight=1, uniform="skin")
        for index, (key, name, desc) in enumerate(theme_choices()):
            row, column = divmod(index, 2)
            self._build_theme_card(grid, key, name, desc, row, column)

        tips = Card(page, padx=18, pady=14)
        tips.pack(fill="x", pady=(12, 0))
        tk.Label(
            tips.body,
            text="关于皮肤",
            bg=COLORS["panel"],
            fg=COLORS["text"],
            font=FONT_H3,
        ).pack(anchor="w")
        for text in (
            "• 皮肤会保存到 settings.json，下次启动自动恢复。",
            "• 切换皮肤不会停止正在运行的投屏，也不会丢失已选设备。",
            "• 字体大小与皮肤独立保存，适合高分屏或小屏笔记本。",
            "• 所有皮肤均为深色风格，适合长时间投屏和调试。",
        ):
            tk.Label(
                tips.body,
                text=text,
                bg=COLORS["panel"],
                fg=COLORS["muted"],
                font=FONT_SMALL,
                anchor="w",
                justify="left",
            ).pack(fill="x", pady=(3, 0))

    def _build_theme_card(
        self,
        parent: tk.Misc,
        key: str,
        name: str,
        desc: str,
        row: int,
        column: int,
    ) -> None:
        active = key == self.app.settings.theme
        palette = THEMES[key]["colors"]
        border = palette["accent"] if active else COLORS["border_soft"]
        card = tk.Frame(
            parent,
            bg=COLORS["panel"],
            highlightthickness=1,
            highlightbackground=border,
        )
        card.grid(
            row=row,
            column=column,
            sticky="nsew",
            padx=(0 if column == 0 else 6, 0),
            pady=(0, 6),
        )
        body = tk.Frame(card, bg=COLORS["panel"])
        body.pack(fill="both", expand=True, padx=12, pady=11)
        ThemePreview(body, key).pack(anchor="w")
        title_row = tk.Frame(body, bg=COLORS["panel"])
        title_row.pack(fill="x", pady=(8, 0))
        tk.Label(
            title_row,
            text=name,
            bg=COLORS["panel"],
            fg=COLORS["text"],
            font=FONT_H3,
        ).pack(side="left")
        if active:
            tk.Label(
                title_row,
                text="使用中",
                bg=COLORS["accent_soft"],
                fg=COLORS["accent"],
                font=FONT_TINY,
                padx=6,
                pady=1,
            ).pack(side="right")
        tk.Label(
            body,
            text=desc,
            bg=COLORS["panel"],
            fg=COLORS["muted_2"],
            font=FONT_TINY,
            anchor="w",
        ).pack(fill="x", pady=(2, 0))
        button = RoundedButton(
            body,
            "使用中" if active else "应用皮肤",
            lambda k=key: self.app.apply_skin(k),
            kind="secondary" if active else "primary",
            width=112,
            height=30,
            font=FONT_TINY,
            parent_bg=COLORS["panel"],
        )
        button.pack(anchor="w", pady=(9, 0))
        if active:
            button.set_enabled(False)
