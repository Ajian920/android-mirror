"""In-app help and about pages."""

from __future__ import annotations

import tkinter as tk
import webbrowser
from pathlib import Path

from ..paths import (
    APP_BUILD,
    APP_DISPLAY_NAME,
    APP_VERSION,
    DOWNLOAD_LINKS,
    app_root,
    data_root,
    logs_dir,
    vendor_dir,
)
from .theme import COLORS, FONT_BODY, FONT_BOLD, FONT_H2, FONT_H3, FONT_SMALL, FONT_TINY
from .widgets import Card, LinkLabel, RoundedButton, ScrollFrame


def _paragraph(parent: tk.Misc, text: str, *, wraplength: int = 610, color: str = COLORS["muted"]) -> tk.Label:
    label = tk.Label(
        parent,
        text=text,
        bg=parent.cget("bg"),
        fg=color,
        font=FONT_SMALL,
        justify="left",
        anchor="w",
        wraplength=wraplength,
    )
    label.pack(fill="x", anchor="w", pady=(4, 0))
    return label


def _step(parent: tk.Misc, number: str, title: str, detail: str) -> None:
    row = tk.Frame(parent, bg=COLORS["panel"])
    row.pack(fill="x", pady=5)
    badge = tk.Label(
        row,
        text=number,
        bg=COLORS["accent"],
        fg=COLORS["accent_ink"],
        font=FONT_BOLD,
        width=3,
        pady=4,
    )
    badge.pack(side="left", anchor="n")
    text = tk.Frame(row, bg=COLORS["panel"])
    text.pack(side="left", fill="x", expand=True, padx=(10, 0))
    tk.Label(text, text=title, bg=COLORS["panel"], fg=COLORS["text"], font=FONT_H3).pack(anchor="w")
    tk.Label(
        text,
        text=detail,
        bg=COLORS["panel"],
        fg=COLORS["muted"],
        font=FONT_SMALL,
        justify="left",
        wraplength=540,
        anchor="w",
    ).pack(anchor="w", pady=(3, 0))


def _kv(parent: tk.Misc, key: str, value: str, *, mono: bool = False) -> tk.Frame:
    row = tk.Frame(parent, bg=COLORS["panel"])
    row.pack(fill="x", pady=3)
    tk.Label(
        row, text=key, bg=COLORS["panel"], fg=COLORS["muted_2"],
        font=FONT_TINY, width=12, anchor="w",
    ).pack(side="left")
    value_label = tk.Label(
        row,
        text=value,
        bg=COLORS["panel"],
        fg=COLORS["text_soft"],
        font=FONT_TINY if mono else FONT_SMALL,
        anchor="w",
        justify="left",
        wraplength=620,
    )
    value_label.pack(side="left", fill="x", expand=True)
    return row


class HelpPage(tk.Frame):
    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent, bg=COLORS["bg"])
        self.scroll = ScrollFrame(self, bg=COLORS["bg"], scrollbar=True)
        self.scroll.pack(fill="both", expand=True)
        page = tk.Frame(self.scroll.inner, bg=COLORS["bg"])
        page.pack(fill="both", expand=True, padx=(0, 8), pady=(0, 8))

        quick = Card(page, padx=18, pady=16)
        quick.pack(fill="x")
        tk.Label(
            quick.body,
            text="软件使用说明",
            bg=COLORS["panel"],
            fg=COLORS["text"],
            font=FONT_H2,
        ).pack(anchor="w")
        tk.Label(
            quick.body,
            text="无需安装客户端，手机开启 USB 调试即可投屏。所有已选设备会同时打开独立窗口。",
            bg=COLORS["panel"],
            fg=COLORS["muted"],
            font=FONT_SMALL,
            justify="left",
            wraplength=620,
        ).pack(anchor="w", pady=(4, 8))
        _step(quick.body, "1", "连接手机", "USB 数据线连接电脑，手机弹出“允许 USB 调试”时点击允许；也可在下方用 IP 无线连接。")
        _step(quick.body, "2", "勾选设备", "左侧支持单选或“批量选择”：全选在线、不在线、USB、无线或全部设备。记忆设备离线时也会保留；点 ✎ 可编辑名称/IP/端口/分组和设备专属参数。")
        _step(quick.body, "3", "调整并开启投屏", "码率、分辨率、帧率、编码可选择或一键套用“流畅/均衡/高清/原画”预设。点击“开启投屏”后，多台设备会分别打开 scrcpy 窗口。")

        wireless = Card(page, padx=18, pady=16)
        wireless.pack(fill="x", pady=(12, 0))
        tk.Label(
            wireless.body, text="无线连接与记忆", bg=COLORS["panel"],
            fg=COLORS["text"], font=FONT_H2,
        ).pack(anchor="w")
        _paragraph(
            wireless.body,
            "• 一键有线转无线：先用 USB 连接手机并保持同一 Wi-Fi，选择该设备后点击按钮，程序会自动获取手机 Wi-Fi IP、按“端口”输入框开启 TCP/IP 并建立无线连接。\n"
            "• 无线配对：Android 11+ 可点击无线连接卡片右上角的“无线配对”，扫描 mDNS 服务并输入手机显示的配对码，程序会自动完成 adb pair 和连接。\n"
            "• 自定义端口：IP 地址栏右侧可填写 1-65535 的任意端口（例如 5566）；也可直接输入 192.168.1.20:6666。连接成功后会连同端口一起写入记忆。\n"
            "• 编辑记忆：右击设备选择“编辑设备信息”或点击卡片上的 ✎，可修改显示名称、IP、端口、分组，并为该设备启用专属分辨率/码率/帧率/编码。专属参数会在启动这台设备时覆盖全局参数。\n"
            "• 记忆筛选：左侧“记忆”筛选只显示曾经成功连接过的 IP 设备；搜索框可按名称、IP 或型号快速筛选。启动时默认自动重连最近 6 台记忆设备。\n"
            "• 忘记设备：在设备卡片上右击可“忘记此设备”，不会删除手机上的任何数据。",
            wraplength=620,
        )
        _paragraph(
            wireless.body,
            "提示：端口输入框同时用于“一键有线转无线”和 IP 连接。Android 11+ 的无线调试既可以用配对码，也可以继续使用 USB 一键转无线。",
            color=COLORS["warning"],
        )

        multi = Card(page, padx=18, pady=16)
        multi.pack(fill="x", pady=(12, 0))
        tk.Label(
            multi.body, text="多设备投屏与录屏", bg=COLORS["panel"],
            fg=COLORS["text"], font=FONT_H2,
        ).pack(anchor="w")
        _paragraph(
            multi.body,
            "• 在左侧勾选多台设备，点击一次“开启投屏”即可同时投屏。每台设备拥有独立的视频、音频和录屏会话。\n"
            "• 每台设备的窗口标题包含设备名称，便于在多任务栏中区分。右击日志框或使用“查询信息”可查看设备连接详情。\n"
            "• 码率、分辨率、帧率、编码等参数会在启动时真正传给 scrcpy，并写入日志。投屏中修改参数会出现提示条，点击“应用并重启”即可立即生效。\n"
            "• 勾选“启动时录屏”后，每台设备会保存一个 MP4 文件到指定目录；“限制录制时间”为 0 表示不限制。\n"
            "• 投屏运行中可以随时勾选新设备再启动，已经投屏的设备会自动跳过。",
            wraplength=620,
        )

        media = Card(page, padx=18, pady=16)
        media.pack(fill="x", pady=(12, 0))
        tk.Label(
            media.body, text="媒体中心与工具箱", bg=COLORS["panel"],
            fg=COLORS["text"], font=FONT_H2,
        ).pack(anchor="w")
        _paragraph(
            media.body,
            "• 截图：设备信息卡上的“截图”或媒体中心的“截图已选设备”，会为每台已选在线设备保存 PNG 到录制目录/Screenshots。\n"
            "• 媒体中心：集中查看截图和 MP4，支持打开文件、打开所在目录和刷新列表。\n"
            "• 工具箱：同步按键（主页/返回/最近任务/电源/音量）、平铺所有投屏窗口、低延迟预设、APK 批量安装、文件推送到 Download、设备诊断、无线配对和摄像头模式。\n"
            "• 自动化：断线看门狗每 30 秒尝试重连离线记忆设备；启用全局热键后，Ctrl+Alt+S 开始/停止全部投屏，Ctrl+Alt+P 截图，Ctrl+Alt+M 显示/最小化主窗口。\n"
            "• 摄像头模式需要手机相机可用；当前为摄像头画面投屏，不是系统级虚拟摄像头。",
            wraplength=620,
        )

        skin = Card(page, padx=18, pady=16)
        skin.pack(fill="x", pady=(12, 0))
        tk.Label(
            skin.body, text="皮肤设置", bg=COLORS["panel"],
            fg=COLORS["text"], font=FONT_H2,
        ).pack(anchor="w")
        _paragraph(
            skin.body,
            "• 顶部“皮肤设置”提供极光紫、深海蓝、翡翠绿、落日橙、石墨灰 5 套皮肤。\n"
            "• 应用皮肤会立即重建主界面，但不会停止正在运行的投屏，也不会丢失已记忆设备；皮肤选择会持久保存。\n"
            "• 截图、媒体中心、工具箱也支持批量选择：左侧“批量选择”菜单可选择全部在线、不在线、USB、无线或全部设备。",
            wraplength=620,
        )

        shortcuts = Card(page, padx=18, pady=16)
        shortcuts.pack(fill="x", pady=(12, 0))
        tk.Label(
            shortcuts.body, text="操作与快捷键", bg=COLORS["panel"],
            fg=COLORS["text"], font=FONT_H2,
        ).pack(anchor="w")
        _paragraph(
            shortcuts.body,
            "• 主界面：F5 刷新设备，Ctrl+Enter 开启投屏，Ctrl+Shift+S 停止全部投屏。\n"
            "• 可选全局热键（工具箱开启）：Ctrl+Alt+S 开始/停止全部投屏，Ctrl+Alt+P 截图已选设备，Ctrl+Alt+M 显示/最小化主窗口。\n"
            "• 投屏窗口：Ctrl+H 主页，Ctrl+B 返回，Ctrl+S 最近任务，Ctrl+P 电源键，Ctrl+V 把电脑剪贴板粘贴到手机。\n"
            "• 中文输入：在“文字输入”里点“复制内容”，然后聚焦投屏窗口按 Ctrl+V；也可在手机上安装并启用 ADBKeyboard 后直接发送中文。\n"
            "• 日志框右击：查询选中设备连接信息、复制全部日志、打开日志目录。",
            wraplength=620,
        )

        faq = Card(page, padx=18, pady=16)
        faq.pack(fill="x", pady=(12, 0))
        tk.Label(
            faq.body, text="常见问题", bg=COLORS["panel"],
            fg=COLORS["text"], font=FONT_H2,
        ).pack(anchor="w")
        for question, answer in (
            ("设备显示“未授权”？", "解锁手机，重新插拔数据线，在“允许 USB 调试”弹窗中点允许。若没有弹窗，请撤销 USB 调试授权后重试。"),
            ("设备显示“离线”？", "无线连接可能因息屏或 IP 变化断开。点击刷新或右击设备重新连接；建议在开发者选项中开启“无线调试”保持连接。"),
            ("没有声音？", "转发音频需要 Android 11 及以上，并且部分机型/应用限制音频采集。可关闭“转发音频”后重新投屏。"),
            ("画面卡顿？", "降低分辨率或帧率，例如 1280 + 15fps；码率建议 4Mbps 起步。无线投屏优先使用 5GHz Wi-Fi。"),
            ("录屏文件在哪里？", "默认在“视频\\AndroidMirror”，也可以在启动参数中修改录制目录。录制文件为 MP4。"),
            ("杀毒软件提示？", "本程序调用开源 scrcpy 与 Android 官方 adb。若被拦截，请将整个程序目录加入信任区。"),
        ):
            tk.Label(
                faq.body,
                text=question,
                bg=COLORS["panel"],
                fg=COLORS["text_soft"],
                font=FONT_BOLD,
                anchor="w",
                justify="left",
            ).pack(fill="x", pady=(8, 0))
            _paragraph(faq.body, answer, wraplength=620, color=COLORS["muted"])

        tips = tk.Frame(page, bg=COLORS["bg"])
        tips.pack(fill="x", pady=(12, 0))
        tk.Label(
            tips,
            text="本项目仅为 scrcpy 的 Windows 图形前端，不会上传设备画面或日志。",
            bg=COLORS["bg"],
            fg=COLORS["muted_2"],
            font=FONT_TINY,
        ).pack(anchor="w")


class AboutPage(tk.Frame):
    def __init__(self, parent: tk.Misc, app, on_check_update=None) -> None:
        super().__init__(parent, bg=COLORS["bg"])
        self.app = app
        self.scroll = ScrollFrame(self, bg=COLORS["bg"], scrollbar=True)
        self.scroll.pack(fill="both", expand=True)
        page = tk.Frame(self.scroll.inner, bg=COLORS["bg"])
        page.pack(fill="both", expand=True, padx=(0, 8), pady=(0, 8))

        hero = Card(page, padx=18, pady=18)
        hero.pack(fill="x")
        top = tk.Frame(hero.body, bg=COLORS["panel"])
        top.pack(fill="x")
        mark = tk.Label(
            top,
            text="投",
            bg=COLORS["accent"],
            fg=COLORS["accent_ink"],
            font=(FONT_H2[0], 18, "bold"),
            width=3,
            height=1,
            padx=5,
            pady=8,
        )
        mark.pack(side="left", anchor="n")
        info = tk.Frame(top, bg=COLORS["panel"])
        info.pack(side="left", fill="x", expand=True, padx=(14, 0))
        tk.Label(
            info, text=f"{APP_DISPLAY_NAME} · 全能版",
            bg=COLORS["panel"], fg=COLORS["text"], font=FONT_H2,
        ).pack(anchor="w")
        tk.Label(
            info,
            text="免费、开源前端 · 基于 scrcpy · Windows 10/11 64 位",
            bg=COLORS["panel"], fg=COLORS["muted"], font=FONT_SMALL,
        ).pack(anchor="w", pady=(3, 0))
        tk.Label(
            info,
            text=f"界面版本 v{APP_VERSION}   ·   构建 {APP_BUILD}",
            bg=COLORS["panel"], fg=COLORS["muted_2"], font=FONT_TINY,
        ).pack(anchor="w", pady=(5, 0))

        env = Card(page, padx=18, pady=14)
        env.pack(fill="x", pady=(12, 0))
        tk.Label(
            env.body, text="运行环境", bg=COLORS["panel"],
            fg=COLORS["text"], font=FONT_H3,
        ).pack(anchor="w", pady=(0, 3))
        self.components_frame = tk.Frame(env.body, bg=COLORS["panel"])
        self.components_frame.pack(fill="x")
        _kv(env.body, "数据目录", str(data_root()), mono=True)
        _kv(env.body, "组件目录", str(vendor_dir()), mono=True)
        self.refresh()

        actions = tk.Frame(env.body, bg=COLORS["panel"])
        actions.pack(fill="x", pady=(10, 0))
        RoundedButton(
            actions, "重新检测组件", self.app.recheck_components,
            kind="secondary", width=132, height=34, parent_bg=COLORS["panel"],
        ).pack(side="left")
        RoundedButton(
            actions, "打开数据目录", self.app.open_data_dir,
            kind="ghost", width=122, height=34, parent_bg=COLORS["panel"],
        ).pack(side="left", padx=8)
        RoundedButton(
            actions, "复制诊断信息", self.app.copy_diagnostics,
            kind="ghost", width=122, height=34, parent_bg=COLORS["panel"],
        ).pack(side="left")

        version_card = Card(page, padx=18, pady=14)
        version_card.pack(fill="x", pady=(12, 0))
        version_head = tk.Frame(version_card.body, bg=COLORS["panel"])
        version_head.pack(fill="x")
        tk.Label(
            version_head, text="下载最新版本", bg=COLORS["panel"],
            fg=COLORS["text"], font=FONT_H3,
        ).pack(side="left")
        tk.Label(
            version_head,
            text=f"当前版本 v{APP_VERSION}",
            bg=COLORS["panel"],
            fg=COLORS["accent_2"],
            font=FONT_TINY,
        ).pack(side="right")
        tk.Label(
            version_card.body,
            text="当前版本可能偏低。更新后可以体验更完整的功能，任选下面一种方式下载新版本。",
            bg=COLORS["panel"],
            fg=COLORS["muted"],
            font=FONT_SMALL,
            anchor="w",
            justify="left",
            wraplength=620,
        ).pack(fill="x", pady=(3, 8))

        link_grid = tk.Frame(version_card.body, bg=COLORS["panel"])
        link_grid.pack(fill="x")
        link_grid.grid_columnconfigure(0, weight=1)
        link_grid.grid_columnconfigure(1, weight=1)
        for index, (kind, name, hint, url) in enumerate(DOWNLOAD_LINKS):
            row, column = divmod(index, 2)
            self._build_download_tile(
                link_grid,
                name=name,
                hint=hint,
                url=url,
                primary=(index == 0),
                row=row,
                column=column,
            )

        update_actions = tk.Frame(version_card.body, bg=COLORS["panel"])
        update_actions.pack(fill="x", pady=(10, 0))
        RoundedButton(
            update_actions,
            "打开下载窗口",
            self.app.show_download_hub,
            kind="secondary",
            width=124,
            height=32,
            parent_bg=COLORS["panel"],
        ).pack(side="left")
        tk.Label(
            update_actions,
            text="打开下载窗口会重新弹出启动时的四个下载入口",
            bg=COLORS["panel"],
            fg=COLORS["muted_2"],
            font=FONT_TINY,
        ).pack(side="left", padx=(10, 0))

        update = Card(page, padx=18, pady=14)
        update.pack(fill="x", pady=(12, 0))
        tk.Label(
            update.body, text="关于和更新", bg=COLORS["panel"],
            fg=COLORS["text"], font=FONT_H3,
        ).pack(anchor="w")
        _paragraph(
            update.body,
            "本程序内置经过校验的 scrcpy 5.0.1 与 Android Platform Tools，不需要另外安装。"
            "如果要升级组件，可关闭本程序，将新版 scrcpy 的 Windows 64 位文件替换到 vendor/scrcpy 目录，"
            "然后重新打开程序即可；程序也会自动识别系统 PATH 中的 scrcpy 和 adb。",
            wraplength=620,
        )
        links = tk.Frame(update.body, bg=COLORS["panel"])
        links.pack(fill="x", pady=(9, 0))
        LinkLabel(
            links, "scrcpy 项目主页 ↗",
            lambda: webbrowser.open("https://github.com/Genymobile/scrcpy"),
            fg=COLORS["accent"], bg=COLORS["panel"], font=FONT_SMALL,
        ).pack(side="left")
        LinkLabel(
            links, "Android Platform Tools ↗",
            lambda: webbrowser.open("https://developer.android.com/tools/releases/platform-tools"),
            fg=COLORS["muted"], bg=COLORS["panel"], font=FONT_SMALL,
        ).pack(side="left", padx=16)
        tk.Label(
            update.body,
            text="更新记录  v1.4.4：启动时弹出下载窗口（GitHub 直接更新 + 光鸭/夸克/迅雷三个网盘）；“关于和更新”页也可随时打开下载入口。",
            bg=COLORS["panel"],
            fg=COLORS["muted_2"],
            font=FONT_TINY,
            justify="left",
            wraplength=620,
        ).pack(anchor="w", pady=(12, 0))

        license_card = Card(page, padx=18, pady=14)
        license_card.pack(fill="x", pady=(12, 0))
        tk.Label(
            license_card.body, text="许可与致谢", bg=COLORS["panel"],
            fg=COLORS["text"], font=FONT_H3,
        ).pack(anchor="w")
        _paragraph(
            license_card.body,
            "界面程序由本项目提供；投屏核心 scrcpy 采用 Apache-2.0 许可证，ADB 属于 Android SDK Platform Tools。"
            "本工具不会收集、上传任何设备信息，记忆数据仅保存在当前电脑的用户目录。",
            wraplength=620,
        )
        tk.Label(
            page,
            text=f"© 2026 {APP_DISPLAY_NAME} · 仅供个人学习与设备调试使用",
            bg=COLORS["bg"],
            fg=COLORS["muted_2"],
            font=FONT_TINY,
        ).pack(anchor="w", pady=(14, 0))

    def refresh(self, update: bool = True) -> None:
        components = self.app.components

        def short_path(path) -> str:
            if not path:
                return "未找到"
            try:
                return str(Path(path).relative_to(app_root()))
            except (ValueError, TypeError):
                return str(path)

        scrcpy_text = (
            f"scrcpy {components.scrcpy_version or '版本未知'}\n{short_path(components.scrcpy)}"
            if components.scrcpy else "未找到（请检查 vendor/scrcpy）"
        )
        adb_text = (
            f"ADB {components.adb_version or '版本未知'}\n{short_path(components.adb)}"
            if components.adb else "未找到（请检查 vendor/scrcpy 或 PATH）"
        )
        for child in self.components_frame.winfo_children():
            child.destroy()
        _kv(self.components_frame, "投屏内核", scrcpy_text)
        _kv(self.components_frame, "ADB", adb_text)

    def _build_download_tile(
        self,
        parent: tk.Misc,
        *,
        name: str,
        hint: str,
        url: str,
        primary: bool,
        row: int,
        column: int,
    ) -> None:
        tile = tk.Frame(
            parent,
            bg=COLORS["panel_alt"],
            highlightthickness=1,
            highlightbackground=COLORS["accent"] if primary else COLORS["border_soft"],
        )
        tile.grid(
            row=row,
            column=column,
            sticky="ew",
            padx=(0 if column == 0 else 6, 0),
            pady=(0, 6),
        )
        body = tk.Frame(tile, bg=COLORS["panel_alt"])
        body.pack(fill="x", padx=8, pady=5)
        body.grid_columnconfigure(0, weight=1)
        tk.Label(
            body,
            text=name,
            bg=COLORS["panel_alt"],
            fg=COLORS["text"],
            font=FONT_H3,
            anchor="w",
        ).grid(row=0, column=0, sticky="w")
        tk.Label(
            body,
            text=hint,
            bg=COLORS["panel_alt"],
            fg=COLORS["muted_2"],
            font=FONT_TINY,
            anchor="w",
        ).grid(row=0, column=1, sticky="e", padx=(6, 8))
        RoundedButton(
            body,
            "前往更新" if primary else "打开链接",
            lambda u=url, n=name: self.app.open_download_link(u, n),
            kind="primary" if primary else "secondary",
            width=86,
            height=26,
            font=FONT_TINY,
            parent_bg=COLORS["panel_alt"],
        ).grid(row=0, column=2)
