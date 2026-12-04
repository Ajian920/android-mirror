"""Quick tools: remote keys, window layout, APK/file transfer, camera and diagnostics."""

from __future__ import annotations

import tkinter as tk

from .theme import COLORS, FONT_H2, FONT_H3, FONT_SMALL, FONT_TINY
from .widgets import Card, CheckField, RoundedButton, ScrollFrame
from ..hotkeys import HOTKEY_SPECS


class ToolboxPage(tk.Frame):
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
            text="工具箱",
            bg=COLORS["panel"],
            fg=COLORS["text"],
            font=FONT_H2,
            anchor="w",
        ).pack(fill="x")
        tk.Label(
            hero.body,
            text="快捷按键会同步发送到所有已选在线设备；文件、窗口和诊断工具见下方。",
            bg=COLORS["panel"],
            fg=COLORS["muted"],
            font=FONT_SMALL,
            anchor="w",
            justify="left",
            wraplength=660,
        ).pack(fill="x", pady=(3, 0))

        columns = tk.Frame(page, bg=COLORS["bg"])
        columns.pack(fill="both", expand=True, pady=(12, 0))
        columns.grid_columnconfigure(0, weight=1, uniform="tool")
        columns.grid_columnconfigure(1, weight=1, uniform="tool")
        left = tk.Frame(columns, bg=COLORS["bg"])
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        right = tk.Frame(columns, bg=COLORS["bg"])
        right.grid(row=0, column=1, sticky="nsew", padx=(6, 0))

        self._build_keys_card(left)
        self._build_window_card(left)
        self._build_files_card(right)
        self._build_diagnostic_card(right)
        self._build_automation_card(right)

    def _build_keys_card(self, parent: tk.Misc) -> None:
        card = Card(parent, padx=14, pady=12)
        card.pack(fill="x")
        tk.Label(
            card.body,
            text="快捷按键",
            bg=COLORS["panel"],
            fg=COLORS["text"],
            font=FONT_H3,
            anchor="w",
        ).pack(fill="x")
        tk.Label(
            card.body,
            text="同步发送到已选在线设备",
            bg=COLORS["panel"],
            fg=COLORS["muted_2"],
            font=FONT_TINY,
            anchor="w",
        ).pack(fill="x", pady=(2, 7))
        keys = (
            ("主页", "3"),
            ("返回", "4"),
            ("最近任务", "187"),
            ("通知栏", "83"),
            ("电源", "26"),
            ("菜单", "82"),
            ("音量 +", "24"),
            ("音量 -", "25"),
        )
        grid = tk.Frame(card.body, bg=COLORS["panel"])
        grid.pack(fill="x")
        for index, (label, code) in enumerate(keys):
            row, column = divmod(index, 4)
            button = RoundedButton(
                grid,
                label,
                lambda label=label, code=code: self.app.send_key_to_selected(code, label),
                kind="secondary",
                width=76,
                height=30,
                font=FONT_TINY,
                parent_bg=COLORS["panel"],
            )
            button.grid(
                row=row,
                column=column,
                padx=(0 if column == 0 else 4, 0),
                pady=(0 if row == 0 else 5, 0),
                sticky="ew",
            )
            grid.grid_columnconfigure(column, weight=1, uniform="tool-key")

    def _build_window_card(self, parent: tk.Misc) -> None:
        card = Card(parent, padx=14, pady=12)
        card.pack(fill="x", pady=(12, 0))
        tk.Label(
            card.body,
            text="窗口与显示",
            bg=COLORS["panel"],
            fg=COLORS["text"],
            font=FONT_H3,
            anchor="w",
        ).pack(fill="x")
        tk.Label(
            card.body,
            text="多台投屏窗口自动平铺；或使用低延迟参数预设",
            bg=COLORS["panel"],
            fg=COLORS["muted_2"],
            font=FONT_TINY,
            anchor="w",
        ).pack(fill="x", pady=(2, 7))
        actions = tk.Frame(card.body, bg=COLORS["panel"])
        actions.pack(fill="x")
        RoundedButton(
            actions, "平铺投屏窗口", self.app.tile_casting_windows,
            kind="secondary", width=118, height=30, font=FONT_TINY,
            parent_bg=COLORS["panel"],
        ).pack(side="left")
        RoundedButton(
            actions, "低延迟预设", self.app.apply_low_latency,
            kind="ghost", width=104, height=30, font=FONT_TINY,
            parent_bg=COLORS["panel"],
        ).pack(side="left", padx=(6, 0))
        tk.Label(
            card.body,
            text="摄像头模式（实验功能）",
            bg=COLORS["panel"],
            fg=COLORS["muted"],
            font=FONT_TINY,
            anchor="w",
        ).pack(fill="x", pady=(9, 4))
        camera_actions = tk.Frame(card.body, bg=COLORS["panel"])
        camera_actions.pack(fill="x")
        RoundedButton(
            camera_actions, "后置摄像头", lambda: self.app.open_camera_mode("back"),
            kind="ghost", width=102, height=28, font=FONT_TINY,
            parent_bg=COLORS["panel"],
        ).pack(side="left")
        RoundedButton(
            camera_actions, "前置摄像头", lambda: self.app.open_camera_mode("front"),
            kind="ghost", width=102, height=28, font=FONT_TINY,
            parent_bg=COLORS["panel"],
        ).pack(side="left", padx=(6, 0))

    def _build_files_card(self, parent: tk.Misc) -> None:
        card = Card(parent, padx=14, pady=12)
        card.pack(fill="x")
        tk.Label(
            card.body,
            text="文件与 APK",
            bg=COLORS["panel"],
            fg=COLORS["text"],
            font=FONT_H3,
            anchor="w",
        ).pack(fill="x")
        tk.Label(
            card.body,
            text="选择本地文件后批量发送到已选在线设备",
            bg=COLORS["panel"],
            fg=COLORS["muted_2"],
            font=FONT_TINY,
            anchor="w",
        ).pack(fill="x", pady=(2, 7))
        RoundedButton(
            card.body, "安装 APK 到已选设备", self.app.install_apk_to_selected,
            kind="secondary", width=176, height=32, font=FONT_TINY,
            parent_bg=COLORS["panel"],
        ).pack(anchor="w")
        RoundedButton(
            card.body, "推送文件到 Download", self.app.push_file_to_selected,
            kind="ghost", width=176, height=32, font=FONT_TINY,
            parent_bg=COLORS["panel"],
        ).pack(anchor="w", pady=(6, 0))

    def _build_diagnostic_card(self, parent: tk.Misc) -> None:
        card = Card(parent, padx=14, pady=12)
        card.pack(fill="x", pady=(12, 0))
        tk.Label(
            card.body,
            text="连接与诊断",
            bg=COLORS["panel"],
            fg=COLORS["text"],
            font=FONT_H3,
            anchor="w",
        ).pack(fill="x")
        tk.Label(
            card.body,
            text="查看设备详情、无线配对或重新扫描",
            bg=COLORS["panel"],
            fg=COLORS["muted_2"],
            font=FONT_TINY,
            anchor="w",
        ).pack(fill="x", pady=(2, 7))
        RoundedButton(
            card.body, "查询设备诊断信息", self.app.query_selected_info,
            kind="secondary", width=164, height=32, font=FONT_TINY,
            parent_bg=COLORS["panel"],
        ).pack(anchor="w")
        actions = tk.Frame(card.body, bg=COLORS["panel"])
        actions.pack(fill="x", pady=(6, 0))
        RoundedButton(
            actions, "无线调试配对", self.app.open_wireless_pairing,
            kind="ghost", width=118, height=30, font=FONT_TINY,
            parent_bg=COLORS["panel"],
        ).pack(side="left")
        RoundedButton(
            actions, "刷新设备", self.app.refresh_devices,
            kind="ghost", width=82, height=30, font=FONT_TINY,
            parent_bg=COLORS["panel"],
        ).pack(side="left", padx=(6, 0))

    def _build_automation_card(self, parent: tk.Misc) -> None:
        card = Card(parent, padx=14, pady=12)
        card.pack(fill="x", pady=(12, 0))
        tk.Label(
            card.body,
            text="自动化与全局热键",
            bg=COLORS["panel"],
            fg=COLORS["text"],
            font=FONT_H3,
            anchor="w",
        ).pack(fill="x")
        self.watchdog_var = tk.BooleanVar(value=self.app.settings.watchdog_enabled)
        CheckField(
            card.body,
            "断线看门狗（每 30 秒重连离线记忆设备）",
            self.watchdog_var,
            command=lambda: self.app.set_watchdog(self.watchdog_var.get()),
            bg=COLORS["panel"],
            font=FONT_TINY,
        ).pack(anchor="w", pady=(7, 0))
        self.hotkeys_var = tk.BooleanVar(value=self.app.settings.hotkeys_enabled)
        CheckField(
            card.body,
            "启用全局热键",
            self.hotkeys_var,
            command=lambda: self.app.set_hotkeys(self.hotkeys_var.get()),
            bg=COLORS["panel"],
            font=FONT_TINY,
        ).pack(anchor="w", pady=(5, 0))
        for _action, (vk, label, description) in HOTKEY_SPECS.items():
            tk.Label(
                card.body,
                text=f"{label}  ·  {description}",
                bg=COLORS["panel"],
                fg=COLORS["muted_2"],
                font=FONT_TINY,
                anchor="w",
            ).pack(fill="x", padx=(46, 0), pady=(2, 0))
