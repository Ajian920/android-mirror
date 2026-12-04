"""Modal dialogs kept in the same visual language as the main window."""

from __future__ import annotations

import os
import tkinter as tk
from typing import Callable

from ..config import (
    BITRATE_OPTIONS,
    CODEC_OPTIONS,
    FPS_OPTIONS,
    RESOLUTION_OPTIONS,
)
from ..paths import DOWNLOAD_LINKS
from .theme import COLORS, FONT_BODY, FONT_H2, FONT_H3, FONT_MONO_SMALL, FONT_SMALL, FONT_TINY, rgb_to_colorref
from .widgets import CheckField, Divider, EntryBox, RoundedButton, SelectBox


def _apply_dark_titlebar(window: tk.Toplevel) -> None:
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
        hwnd = user32.GetParent(window.winfo_id()) or window.winfo_id()
        enabled = ctypes.c_int(1)
        for attribute in (20, 19):
            if dwmapi.DwmSetWindowAttribute(
                hwnd, attribute, ctypes.byref(enabled), ctypes.sizeof(enabled)
            ) == 0:
                break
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


def center_on_parent(window: tk.Toplevel, parent: tk.Misc, width: int, height: int) -> None:
    window.update_idletasks()
    try:
        px, py = parent.winfo_rootx(), parent.winfo_rooty()
        pw, ph = parent.winfo_width(), parent.winfo_height()
        x = px + max(0, (pw - width) // 2)
        y = py + max(0, (ph - height) // 2)
        # Keep the dialog on screen when parent is near the edge.
        screen_w = window.winfo_screenwidth()
        screen_h = window.winfo_screenheight()
        x = max(12, min(x, screen_w - width - 12))
        y = max(12, min(y, screen_h - height - 60))
        window.geometry(f"{width}x{height}+{x}+{y}")
    except tk.TclError:
        window.geometry(f"{width}x{height}")


class BaseDialog(tk.Toplevel):
    def __init__(
        self,
        parent: tk.Misc,
        title: str,
        subtitle: str = "",
        *,
        width: int = 600,
        height: int = 460,
    ) -> None:
        super().__init__(parent)
        self.parent = parent
        self.withdraw()
        self.title(title)
        self.configure(bg=COLORS["bg"])
        self.resizable(True, True)
        self.minsize(min(520, width), min(360, height))
        self.transient(parent)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Escape>", lambda _e: self.close())
        self._width = width
        self._height = height
        try:
            parent_icon = parent.winfo_toplevel().iconphoto()
            if parent_icon:
                self.iconphoto(False, *parent_icon)
        except (tk.TclError, AttributeError):
            pass

        self.shell = tk.Frame(self, bg=COLORS["bg"])
        self.shell.pack(fill="both", expand=True, padx=20, pady=18)

        header = tk.Frame(self.shell, bg=COLORS["bg"])
        header.pack(fill="x")
        text_box = tk.Frame(header, bg=COLORS["bg"])
        text_box.pack(side="left", fill="x", expand=True)
        tk.Label(
            text_box, text=title, bg=COLORS["bg"], fg=COLORS["text"], font=FONT_H2,
        ).pack(anchor="w")
        if subtitle:
            tk.Label(
                text_box,
                text=subtitle,
                bg=COLORS["bg"],
                fg=COLORS["muted"],
                font=FONT_SMALL,
                justify="left",
            ).pack(anchor="w", pady=(3, 0))
        close_button = tk.Label(
            header,
            text="✕",
            bg=COLORS["bg"],
            fg=COLORS["muted"],
            font=("Segoe UI Symbol", 12),
            cursor="hand2",
            padx=6,
            pady=2,
        )
        close_button.pack(side="right", anchor="n")
        close_button.bind("<Button-1>", lambda _e: self.close())
        close_button.bind("<Enter>", lambda _e: close_button.configure(fg=COLORS["danger"]))
        close_button.bind("<Leave>", lambda _e: close_button.configure(fg=COLORS["muted"]))

        self.body = tk.Frame(self.shell, bg=COLORS["bg"])
        self.body.pack(fill="both", expand=True, pady=(16, 0))

        center_on_parent(self, parent, width, height)

    def show(self) -> None:
        self.deiconify()
        self.lift()
        self.focus_force()
        _apply_dark_titlebar(self)
        try:
            self.grab_set()
        except tk.TclError:
            pass

    def close(self) -> None:
        try:
            self.grab_release()
        except tk.TclError:
            pass
        self.destroy()


class TextInputDialog(BaseDialog):
    def __init__(
        self,
        parent: tk.Misc,
        device_names: list[str],
        on_send: Callable[[str, Callable[[bool, str], None]], None],
    ) -> None:
        count = len(device_names)
        subtitle = f"发送到已选的 {count} 台在线设备"
        super().__init__(parent, "文字输入", subtitle, width=620, height=500)
        self._on_send = on_send

        tip = tk.Label(
            self.body,
            text=(
                "纯英文/数字会直接输入到手机。中文需要设备安装 ADBKeyboard；"
                "更简单的方法是点“复制内容”，再聚焦投屏窗口按 Ctrl+V 粘贴。"
            ),
            bg=COLORS["bg_soft"],
            fg=COLORS["muted"],
            font=FONT_TINY,
            justify="left",
            wraplength=540,
            padx=12,
            pady=9,
        )
        tip.pack(fill="x", pady=(0, 10))

        text_frame = tk.Frame(
            self.body,
            bg=COLORS["input"],
            highlightthickness=1,
            highlightbackground=COLORS["border"],
        )
        text_frame.pack(fill="both", expand=True)
        self.text = tk.Text(
            text_frame,
            height=8,
            bg=COLORS["input"],
            fg=COLORS["text"],
            insertbackground=COLORS["accent"],
            selectbackground=COLORS["accent_dim"],
            selectforeground=COLORS["text"],
            relief="flat",
            bd=0,
            padx=10,
            pady=8,
            wrap="word",
            font=FONT_BODY,
            undo=True,
        )
        self.text.pack(fill="both", expand=True, padx=1, pady=1)
        self.text.focus_set()

        self.status = tk.Label(
            self.body,
            text="可直接输入文字，支持多行。",
            bg=COLORS["bg"],
            fg=COLORS["muted_2"],
            font=FONT_SMALL,
            anchor="w",
        )
        self.status.pack(fill="x", pady=(8, 0))

        actions = tk.Frame(self.body, bg=COLORS["bg"])
        actions.pack(fill="x", pady=(10, 0))
        self.copy_button = RoundedButton(
            actions,
            "复制内容",
            self._copy,
            kind="secondary",
            width=106,
            height=36,
            parent_bg=COLORS["bg"],
        )
        self.copy_button.pack(side="left")
        self.close_button = RoundedButton(
            actions,
            "关闭",
            self.close,
            kind="ghost",
            width=78,
            height=36,
            parent_bg=COLORS["bg"],
        )
        self.close_button.pack(side="right")
        self.send_button = RoundedButton(
            actions,
            "发送到手机",
            self._send,
            kind="primary",
            width=132,
            height=36,
            parent_bg=COLORS["bg"],
        )
        self.send_button.pack(side="right", padx=(0, 8))

    def _set_status(self, text: str, *, color: str = COLORS["muted_2"]) -> None:
        self.status.configure(text=text, fg=color)

    def _copy(self) -> None:
        content = self.text.get("1.0", "end-1c")
        if not content:
            self._set_status("没有可复制的内容。", color=COLORS["warning"])
            return
        self.clipboard_clear()
        self.clipboard_append(content)
        self._set_status(
            "已复制到 Windows 剪贴板。聚焦投屏窗口后按 Ctrl+V 即可粘贴。",
            color=COLORS["success"],
        )

    def _send(self) -> None:
        content = self.text.get("1.0", "end-1c")
        if not content.strip():
            self._set_status("请先输入要发送的文字。", color=COLORS["warning"])
            return
        self.send_button.set_enabled(False)
        self.send_button.set_text("发送中…")
        self._set_status("正在发送，请稍候…")

        def done(ok: bool, message: str) -> None:
            try:
                self.send_button.set_enabled(True)
                self.send_button.set_text("发送到手机")
                self._set_status(message, color=COLORS["success"] if ok else COLORS["warning"])
            except tk.TclError:
                pass

        self._on_send(content, done)


class InfoDialog(BaseDialog):
    def __init__(
        self,
        parent: tk.Misc,
        title: str,
        subtitle: str,
        content: str,
    ) -> None:
        super().__init__(parent, title, subtitle, width=620, height=520)
        frame = tk.Frame(
            self.body,
            bg=COLORS["input"],
            highlightthickness=1,
            highlightbackground=COLORS["border"],
        )
        frame.pack(fill="both", expand=True)
        scrollbar = tk.Scrollbar(
            frame,
            orient="vertical",
            bg=COLORS["input"],
            troughcolor=COLORS["input"],
            activebackground=COLORS["accent_dim"],
            bd=0,
            highlightthickness=0,
        )
        scrollbar.pack(side="right", fill="y")
        text = tk.Text(
            frame,
            bg=COLORS["input"],
            fg=COLORS["text_soft"],
            insertbackground=COLORS["accent"],
            selectbackground=COLORS["accent_dim"],
            relief="flat",
            bd=0,
            padx=14,
            pady=12,
            wrap="word",
            font=FONT_MONO_SMALL,
            yscrollcommand=scrollbar.set,
        )
        text.pack(side="left", fill="both", expand=True)
        scrollbar.configure(command=text.yview)
        text.insert("1.0", content)
        text.configure(state="disabled")

        actions = tk.Frame(self.body, bg=COLORS["bg"])
        actions.pack(fill="x", pady=(10, 0))
        copy_button = RoundedButton(
            actions,
            "复制信息",
            lambda: self._copy(content),
            kind="secondary",
            width=104,
            height=36,
            parent_bg=COLORS["bg"],
        )
        copy_button.pack(side="left")
        close_button = RoundedButton(
            actions,
            "关闭",
            self.close,
            kind="primary",
            width=88,
            height=36,
            parent_bg=COLORS["bg"],
        )
        close_button.pack(side="right")

    def _copy(self, content: str) -> None:
        self.clipboard_clear()
        self.clipboard_append(content)


class ConfirmDialog(BaseDialog):
    def __init__(
        self,
        parent: tk.Misc,
        title: str,
        message: str,
        on_confirm: Callable[[], None],
        *,
        confirm_text: str = "确定",
        dangerous: bool = False,
    ) -> None:
        super().__init__(parent, title, "", width=500, height=260)
        self._on_confirm = on_confirm
        label = tk.Label(
            self.body,
            text=message,
            bg=COLORS["bg"],
            fg=COLORS["text_soft"],
            font=FONT_BODY,
            justify="left",
            wraplength=440,
        )
        label.pack(anchor="w", pady=(4, 0))
        actions = tk.Frame(self.body, bg=COLORS["bg"])
        actions.pack(side="bottom", fill="x", pady=(18, 0))
        cancel = RoundedButton(
            actions,
            "取消",
            self.close,
            kind="secondary",
            width=86,
            height=38,
            parent_bg=COLORS["bg"],
        )
        cancel.pack(side="right")
        confirm = RoundedButton(
            actions,
            confirm_text,
            self._confirm,
            kind="danger" if dangerous else "primary",
            width=112,
            height=38,
            parent_bg=COLORS["bg"],
        )
        confirm.pack(side="right", padx=(0, 8))

    def _confirm(self) -> None:
        self.close()
        self._on_confirm()


class EditDeviceDialog(BaseDialog):
    """Edit a remembered device's display name, IP and port."""

    def __init__(
        self,
        parent: tk.Misc,
        *,
        address: str,
        name: str,
        model: str,
        android: str,
        group: str = "",
        profile: dict | None = None,
        defaults: dict | None = None,
        on_save: Callable[[str, str, str, bool, str, dict], None],
    ) -> None:
        super().__init__(
            parent,
            "编辑记忆设备",
            "名称、分组、地址与设备专属参数",
            width=600,
            height=720,
        )
        self._on_save = on_save
        self._old_address = address
        self._profile = dict(profile or {})
        defaults = defaults or {}

        if ":" in address and not address.startswith("["):
            host, port = address.rsplit(":", 1)
        else:
            host, port = address, "5555"

        form = tk.Frame(self.body, bg=COLORS["bg"])
        form.pack(fill="both", expand=True)

        self.name_var = tk.StringVar(value=name)
        self.group_var = tk.StringVar(value=group)
        self.host_var = tk.StringVar(value=host)
        self.port_var = tk.StringVar(value=port)

        def labeled(label: str, variable: tk.StringVar, width: int = 20, suffix: str = "") -> None:
            tk.Label(
                form, text=label, bg=COLORS["bg"], fg=COLORS["muted"],
                font=FONT_TINY, anchor="w",
            ).pack(fill="x", pady=(10, 3))
            entry = EntryBox(form, variable, width=width, suffix=suffix, bg=COLORS["bg"], font=FONT_BODY)
            entry.pack(fill="x")
            return entry

        labeled("设备名称（可选，便于识别）", self.name_var)
        labeled("设备分组（可选，例如：办公 / 测试 / 游戏）", self.group_var)
        labeled("IP 地址 / 主机名（可直接带 :端口）", self.host_var)
        self.port_entry = labeled("端口（1-65535，地址已带端口时忽略）", self.port_var, width=8, suffix="")

        Divider(form, bg=COLORS["border_soft"]).pack(fill="x", pady=(12, 8))
        profile_header = tk.Frame(form, bg=COLORS["bg"])
        profile_header.pack(fill="x")
        tk.Label(
            profile_header,
            text="设备专属投屏参数",
            bg=COLORS["bg"],
            fg=COLORS["text"],
            font=FONT_H3,
        ).pack(side="left")
        self.profile_enabled_var = tk.BooleanVar(
            value=bool(self._profile.get("enabled"))
        )
        self.profile_toggle = CheckField(
            profile_header,
            "启用",
            self.profile_enabled_var,
            bg=COLORS["bg"],
            font=FONT_TINY,
        )
        self.profile_toggle.pack(side="right")
        tk.Label(
            form,
            text="启用后，这台设备启动投屏时使用以下专属参数；关闭则跟随启动参数。",
            bg=COLORS["bg"],
            fg=COLORS["muted_2"],
            font=FONT_TINY,
            anchor="w",
            justify="left",
        ).pack(fill="x", pady=(2, 5))

        profile_grid = tk.Frame(form, bg=COLORS["bg"])
        profile_grid.pack(fill="x")
        for column in range(2):
            profile_grid.grid_columnconfigure(column, weight=1, uniform="profile")
        self.profile_vars: dict[str, tk.StringVar] = {}
        self.profile_selects: list[SelectBox] = []
        profile_fields = (
            ("resolution", "分辨率", RESOLUTION_OPTIONS,
             lambda value: "原生" if value == "native" else f"{value}p"),
            ("bitrate", "码率", BITRATE_OPTIONS,
             lambda value: f"{value[:-1]} Mbps"),
            ("fps", "帧率", FPS_OPTIONS, lambda value: f"{value} fps"),
            ("codec", "编码", CODEC_OPTIONS,
             lambda value: {"h264": "H.264", "h265": "H.265"}.get(value, value)),
        )
        for index, (key, label, values, formatter) in enumerate(profile_fields):
            row, column = divmod(index, 2)
            cell = tk.Frame(profile_grid, bg=COLORS["bg"])
            cell.grid(
                row=row,
                column=column,
                padx=(0 if column == 0 else 8, 0),
                pady=(0 if row == 0 else 6, 0),
                sticky="ew",
            )
            tk.Label(
                cell, text=label, bg=COLORS["bg"], fg=COLORS["muted"],
                font=FONT_TINY, anchor="w",
            ).pack(fill="x")
            variable = tk.StringVar(
                value=str(
                    self._profile.get(key)
                    or defaults.get(key)
                    or values[0]
                )
            )
            self.profile_vars[key] = variable
            select = SelectBox(
                cell,
                [(value, formatter(value)) for value in values],
                variable,
                bg=COLORS["bg"],
                width=8,
            )
            select.pack(fill="x", pady=(2, 0))
            self.profile_selects.append(select)
        audio_row = tk.Frame(form, bg=COLORS["bg"])
        audio_row.pack(fill="x", pady=(6, 0))
        self.profile_audio_var = tk.BooleanVar(
            value=bool(self._profile.get("audio", defaults.get("audio", False)))
        )
        CheckField(
            audio_row,
            "专属参数转发音频",
            self.profile_audio_var,
            bg=COLORS["bg"],
            font=FONT_TINY,
        ).pack(side="left")
        self.profile_screen_var = tk.StringVar(
            value=str(self._profile.get("screen_mode", defaults.get("screen_mode", "on")))
        )
        SelectBox(
            audio_row,
            [("on", "亮屏启动"), ("off", "息屏启动")],
            self.profile_screen_var,
            bg=COLORS["bg"],
            width=8,
        ).pack(side="right", padx=(0, 4))
        self.profile_toggle.var.trace_add("write", lambda *_: self._toggle_profile())
        self._toggle_profile()
        if model or android:
            info = f"当前型号：{model or '未知'}   ·   Android {android}" if android else f"当前型号：{model}"
            tk.Label(
                form, text=info, bg=COLORS["bg"], fg=COLORS["muted_2"],
                font=FONT_TINY, anchor="w",
            ).pack(fill="x", pady=(10, 0))

        self.status = tk.Label(
            form, text="保存后 IP 会更新到记忆库；也可选择立即连接新地址。",
            bg=COLORS["bg"], fg=COLORS["muted_2"], font=FONT_TINY, anchor="w",
            justify="left", wraplength=500,
        )
        self.status.pack(fill="x", pady=(8, 0))

        actions = tk.Frame(self.body, bg=COLORS["bg"])
        actions.pack(fill="x", pady=(14, 0))
        cancel = RoundedButton(
            actions, "取消", self.close, kind="ghost", width=80, height=38,
            parent_bg=COLORS["bg"],
        )
        cancel.pack(side="right")
        self.save_connect = RoundedButton(
            actions, "保存并连接", self._submit_connect, kind="primary", width=128, height=38,
            parent_bg=COLORS["bg"],
        )
        self.save_connect.pack(side="right", padx=(0, 8))
        save = RoundedButton(
            actions, "仅保存", self._submit_save, kind="secondary", width=96, height=38,
            parent_bg=COLORS["bg"],
        )
        save.pack(side="right", padx=(0, 8))

    def _toggle_profile(self) -> None:
        enabled = bool(self.profile_enabled_var.get())
        for select in self.profile_selects:
            select.set_enabled(enabled)

    def _profile_payload(self) -> dict:
        if not self.profile_enabled_var.get():
            return {}
        return {
            "enabled": True,
            "resolution": self.profile_vars["resolution"].get(),
            "bitrate": self.profile_vars["bitrate"].get(),
            "fps": self.profile_vars["fps"].get(),
            "codec": self.profile_vars["codec"].get(),
            "audio": bool(self.profile_audio_var.get()),
            "screen_mode": self.profile_screen_var.get(),
        }

    def _validated(self) -> str | None:
        host = self.host_var.get().strip()
        if not host:
            self.status.configure(text="请输入 IP 地址或主机名。", fg=COLORS["danger"])
            return None
        # Allow pasting a full "host:port" address; otherwise use the port field.
        has_inline_port = (
            (":" in host and not host.startswith("["))
            or ("]:" in host)
        )
        if has_inline_port:
            raw = host
        else:
            try:
                port = int(self.port_var.get().strip())
            except ValueError:
                self.status.configure(text="端口必须是 1-65535 的数字。", fg=COLORS["danger"])
                return None
            if not 1 <= port <= 65535:
                self.status.configure(text="端口必须在 1-65535 之间。", fg=COLORS["danger"])
                return None
            raw = f"{host}:{port}"
        try:
            from ..devices import normalize_address

            return normalize_address(raw)
        except ValueError as exc:
            self.status.configure(text=str(exc), fg=COLORS["danger"])
            return None

    def _submit_save(self) -> None:
        address = self._validated()
        if not address:
            return
        self._on_save(
            self._old_address,
            address,
            self.name_var.get().strip(),
            False,
            self.group_var.get().strip(),
            self._profile_payload(),
        )
        self.close()

    def _submit_connect(self) -> None:
        address = self._validated()
        if not address:
            return
        self._on_save(
            self._old_address,
            address,
            self.name_var.get().strip(),
            True,
            self.group_var.get().strip(),
            self._profile_payload(),
        )
        self.close()


class WirelessPairDialog(BaseDialog):
    """Android 11+ wireless debugging pairing helper."""

    def __init__(
        self,
        parent: tk.Misc,
        *,
        on_discover: Callable[[], None],
        on_pair: Callable[[str, str, str, Callable[[bool, str], None]], None],
    ) -> None:
        super().__init__(parent, "无线调试配对", "Android 11+ · 输入手机显示的配对码", width=620, height=560)
        self._on_discover = on_discover
        self._on_pair = on_pair

        tip = tk.Label(
            self.body,
            text=(
                "手机打开：开发者选项 → 无线调试 → 使用配对码配对设备。\n"
                "先点“扫描无线调试设备”，选中配对服务；再输入手机显示的 6 位配对码。"
            ),
            bg=COLORS["bg_soft"],
            fg=COLORS["muted"],
            font=FONT_TINY,
            justify="left",
            wraplength=560,
            padx=12,
            pady=9,
        )
        tip.pack(fill="x", pady=(0, 9))

        scan_row = tk.Frame(self.body, bg=COLORS["bg"])
        scan_row.pack(fill="x")
        self.scan_button = RoundedButton(
            scan_row, "扫描无线调试设备", self._discover,
            kind="secondary", width=146, height=30, font=FONT_TINY,
            parent_bg=COLORS["bg"],
        )
        self.scan_button.pack(side="left")
        self.scan_status = tk.Label(
            scan_row,
            text="等待扫描…",
            bg=COLORS["bg"],
            fg=COLORS["muted_2"],
            font=FONT_TINY,
            anchor="w",
        )
        self.scan_status.pack(side="left", padx=(10, 0))

        list_frame = tk.Frame(
            self.body, bg=COLORS["input"], highlightthickness=1,
            highlightbackground=COLORS["border"],
        )
        list_frame.pack(fill="x", pady=(7, 0))
        self.service_list = tk.Listbox(
            list_frame,
            height=3,
            bg=COLORS["input"],
            fg=COLORS["text_soft"],
            selectbackground=COLORS["accent_soft"],
            selectforeground=COLORS["accent_2"],
            relief="flat",
            bd=0,
            highlightthickness=0,
            font=FONT_TINY,
            activestyle="none",
        )
        self.service_list.pack(fill="x", padx=8, pady=6)
        self.service_list.bind("<<ListboxSelect>>", self._select_service)
        self._services: list = []

        form = tk.Frame(self.body, bg=COLORS["bg"])
        form.pack(fill="x", pady=(9, 0))
        self.pair_address_var = tk.StringVar()
        self.code_var = tk.StringVar()
        self.connect_address_var = tk.StringVar()
        for label, variable, suffix in (
            ("配对地址（IP:端口）", self.pair_address_var, ""),
            ("配对码", self.code_var, ""),
            ("连接地址（可选，扫描后自动填入）", self.connect_address_var, ""),
        ):
            tk.Label(
                form, text=label, bg=COLORS["bg"], fg=COLORS["muted"],
                font=FONT_TINY, anchor="w",
            ).pack(fill="x", pady=(7, 3))
            EntryBox(form, variable, width=26, suffix=suffix, bg=COLORS["bg"], font=FONT_SMALL).pack(fill="x")

        self.status = tk.Label(
            form,
            text="提示：配对和连接是两步，扫描结果会同时列出两种服务。",
            bg=COLORS["bg"],
            fg=COLORS["muted_2"],
            font=FONT_TINY,
            anchor="w",
            justify="left",
            wraplength=560,
        )
        self.status.pack(fill="x", pady=(8, 0))

        actions = tk.Frame(self.body, bg=COLORS["bg"])
        actions.pack(fill="x", pady=(12, 0))
        RoundedButton(
            actions, "取消", self.close, kind="ghost", width=80, height=36,
            parent_bg=COLORS["bg"],
        ).pack(side="right")
        self.pair_button = RoundedButton(
            actions, "配对并连接", self._pair, kind="primary", width=126, height=36,
            parent_bg=COLORS["bg"],
        )
        self.pair_button.pack(side="right", padx=(0, 8))

    def _discover(self) -> None:
        self.scan_button.set_enabled(False)
        self.scan_status.configure(text="正在扫描 mDNS…", fg=COLORS["accent_2"])
        self._on_discover()

    def set_services(self, services: list, error: str) -> None:
        self.scan_button.set_enabled(True)
        self._services = services
        self.service_list.delete(0, "end")
        for service in services:
            kind = "配对" if service.is_pairing else "连接"
            self.service_list.insert("end", f"{kind}  ·  {service.address}  ·  {service.name}")
        if services:
            self.scan_status.configure(
                text=f"发现 {len(services)} 个无线调试服务", fg=COLORS["success"]
            )
            # Prefer a pairing service for the pairing field.
            pairing_index = next(
                (i for i, s in enumerate(services) if s.is_pairing), None
            )
            if pairing_index is not None:
                self.service_list.selection_clear(0, "end")
                self.service_list.selection_set(pairing_index)
                self._fill_from_service(services[pairing_index])
        else:
            self.scan_status.configure(
                text=error or "未发现无线调试服务，请确认手机和电脑在同一 Wi-Fi",
                fg=COLORS["warning"],
            )

    def _fill_from_service(self, service) -> None:
        if service.is_pairing:
            self.pair_address_var.set(service.address)
        if service.is_connect:
            self.connect_address_var.set(service.address)
        if service.is_pairing:
            # If a connecting service for the same host exists, use it.
            host = service.address.rsplit(":", 1)[0]
            for candidate in self._services:
                if candidate.is_connect and candidate.address.rsplit(":", 1)[0] == host:
                    self.connect_address_var.set(candidate.address)
                    break

    def _select_service(self, _event=None) -> None:
        selected = self.service_list.curselection()
        if not selected:
            return
        index = selected[0]
        if 0 <= index < len(self._services):
            self._fill_from_service(self._services[index])

    def _pair(self) -> None:
        pair_address = self.pair_address_var.get().strip()
        code = self.code_var.get().strip()
        connect_address = self.connect_address_var.get().strip()
        if not pair_address:
            self.status.configure(text="请先选择或填写配对地址。", fg=COLORS["danger"])
            return
        if not code:
            self.status.configure(text="请输入手机显示的无线调试配对码。", fg=COLORS["danger"])
            return
        self.pair_button.set_enabled(False)
        self.status.configure(text="正在配对，请稍候…", fg=COLORS["muted"])
        self._on_pair(pair_address, code, connect_address, self._pair_done)

    def _pair_done(self, ok: bool, message: str) -> None:
        try:
            self.pair_button.set_enabled(True)
            self.status.configure(
                text=message, fg=COLORS["success"] if ok else COLORS["danger"]
            )
            if ok:
                self.after(900, self.close)
        except tk.TclError:
            pass


class MirrorLinksDialog(BaseDialog):
    """Small window that only lists the domestic mirror downloads."""

    def __init__(
        self,
        parent: tk.Misc,
        *,
        open_link: Callable[[str, str], None],
    ) -> None:
        super().__init__(
            parent,
            "手动下载",
            "国内网盘入口 · 打开后自行下载并解压覆盖",
            width=560,
            height=380,
        )
        self._open_link = open_link
        tk.Label(
            self.body,
            text="如果自动更新无法使用，可以在这里打开网盘手动下载最新版本。",
            bg=COLORS["bg_soft"],
            fg=COLORS["text_soft"],
            font=FONT_SMALL,
            justify="left",
            wraplength=470,
            padx=12,
            pady=10,
            anchor="w",
        ).pack(fill="x")
        grid = tk.Frame(self.body, bg=COLORS["bg"])
        grid.pack(fill="x", pady=(10, 0))
        grid.grid_columnconfigure(0, weight=1)
        grid.grid_columnconfigure(1, weight=1)
        rows = [item for item in DOWNLOAD_LINKS if item[0] == "pan"]
        for index, (_kind, name, hint, url) in enumerate(rows):
            row, column = divmod(index, 2)
            tile = tk.Frame(
                grid,
                bg=COLORS["panel"],
                highlightthickness=1,
                highlightbackground=COLORS["border_soft"],
            )
            tile.grid(
                row=row,
                column=column,
                sticky="ew",
                padx=(0 if column == 0 else 6, 0),
                pady=(0, 6),
            )
            tk.Label(
                tile,
                text=name,
                bg=COLORS["panel"],
                fg=COLORS["text"],
                font=FONT_H3,
                anchor="w",
            ).pack(fill="x", padx=10, pady=(8, 0))
            tk.Label(
                tile,
                text=hint,
                bg=COLORS["panel"],
                fg=COLORS["muted_2"],
                font=FONT_TINY,
                anchor="w",
            ).pack(fill="x", padx=10)
            RoundedButton(
                tile,
                "打开链接",
                lambda u=url, n=name: self._open_link(u, n),
                kind="secondary" if index else "primary",
                width=92,
                height=28,
                font=FONT_TINY,
                parent_bg=COLORS["panel"],
            ).pack(anchor="w", padx=10, pady=(6, 9))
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
