"""Reusable dark-theme Tk widgets.

Everything is built from standard tk primitives so the app has no third-party
runtime dependency beyond the bundled scrcpy binaries.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable, Sequence

from .theme import (
    COLORS,
    FONT_BODY,
    FONT_BOLD_SMALL,
    FONT_H3,
    FONT_MONO_SMALL,
    FONT_SMALL,
    FONT_TINY,
    paint_horizontal_gradient,
)


def _parent_bg(master: tk.Misc) -> str:
    try:
        return str(master.cget("bg"))
    except tk.TclError:
        return COLORS["bg"]


def rounded_points(x1: float, y1: float, x2: float, y2: float, r: float) -> list[float]:
    r = max(0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    return [
        x1 + r, y1, x2 - r, y1, x2, y1,
        x2, y1 + r, x2, y2 - r, x2, y2,
        x2 - r, y2, x1 + r, y2, x1, y2,
        x1, y2 - r, x1, y1 + r, x1, y1,
    ]


def draw_round_rect(canvas: tk.Canvas, x1, y1, x2, y2, r, **kwargs):
    return canvas.create_polygon(
        rounded_points(x1, y1, x2, y2, r),
        smooth=True,
        splinesteps=24,
        **kwargs,
    )


def bind_tree(widget: tk.Misc, sequence: str, callback, add: str | bool = "+") -> None:
    widget.bind(sequence, callback, add=add)
    for child in widget.winfo_children():
        bind_tree(child, sequence, callback, add=add)


class RoundedButton(tk.Canvas):
    """Small canvas button with rounded corners and hover/disabled states."""

    _PALETTES = {
        "primary": {
            "fill": COLORS["accent"],
            "hover": COLORS["accent_hover"],
            "fg": COLORS["accent_ink"],
            "border": COLORS["accent"],
            "disabled_fill": COLORS["accent_dim"],
            "disabled_fg": COLORS["muted_2"],
        },
        "secondary": {
            "fill": COLORS["card_alt"],
            "hover": COLORS["panel_hover"],
            "fg": COLORS["text"],
            "border": COLORS["border"],
            "disabled_fill": COLORS["bg_soft"],
            "disabled_fg": COLORS["muted_2"],
        },
        "ghost": {
            "fill": COLORS["panel"],
            "hover": COLORS["card"],
            "fg": COLORS["muted"],
            "border": "",
            "disabled_fill": COLORS["panel"],
            "disabled_fg": COLORS["muted_2"],
        },
        "danger": {
            "fill": COLORS["danger_dim"],
            "hover": "#5B2A3A",
            "fg": COLORS["danger"],
            "border": "#6E3445",
            "disabled_fill": "#281720",
            "disabled_fg": "#80606C",
        },
        "record": {
            "fill": "#3A1D30",
            "hover": "#522A42",
            "fg": COLORS["record"],
            "border": "#5C2F48",
            "disabled_fill": "#251722",
            "disabled_fg": "#7F6072",
        },
    }

    def __init__(
        self,
        master: tk.Misc,
        text: str,
        command: Callable[[], None] | None = None,
        *,
        kind: str = "primary",
        width: int = 120,
        height: int = 36,
        font=FONT_BODY,
        radius: int = 8,
        icon: str = "",
        parent_bg: str | None = None,
    ) -> None:
        self._parent_bg = parent_bg or _parent_bg(master)
        super().__init__(
            master,
            width=width,
            height=height,
            bg=self._parent_bg,
            highlightthickness=0,
            bd=0,
            cursor="hand2",
            takefocus=1,
        )
        self._text = text
        self._icon = icon
        self._command = command
        self._kind = kind if kind in self._PALETTES else "primary"
        self._btn_w = width
        self._btn_h = height
        self._radius = radius
        self._font = font
        self._enabled = True
        self._hover = False
        self._draw()
        self.bind("<Button-1>", self._on_click)
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Return>", self._on_click)
        self.bind("<space>", self._on_click)
        self.bind("<FocusIn>", lambda _e: self._draw(focus=True))
        self.bind("<FocusOut>", lambda _e: self._draw())

    def _palette(self) -> dict:
        return self._PALETTES[self._kind]

    def _draw(self, focus: bool = False) -> None:
        self.delete("all")
        palette = self._palette()
        if not self._enabled:
            fill = palette["disabled_fill"]
            fg = palette["disabled_fg"]
            border = palette.get("border", "")
        elif self._hover:
            fill = palette["hover"]
            fg = palette["fg"]
            border = palette.get("border", "")
        else:
            fill = palette["fill"]
            fg = palette["fg"]
            border = palette.get("border", "")
        inset = 1
        if border:
            draw_round_rect(
                self, inset, inset, self._btn_w - inset, self._btn_h - inset,
                self._radius, fill=fill, outline=border, width=1,
            )
        else:
            draw_round_rect(
                self, inset, inset, self._btn_w - inset, self._btn_h - inset,
                self._radius, fill=fill, outline="",
            )
        if focus and self._enabled:
            draw_round_rect(
                self, 2, 2, self._btn_w - 2, self._btn_h - 2,
                max(3, self._radius - 2), fill="", outline=COLORS["accent"], width=1,
            )
        label = f"{self._icon}  {self._text}" if self._icon else self._text
        self.create_text(
            self._btn_w / 2,
            self._btn_h / 2 + 0.5,
            text=label,
            fill=fg,
            font=self._font,
            anchor="center",
        )

    def _on_click(self, _event=None) -> None:
        if self._enabled and self._command:
            self._command()

    def _on_enter(self, _event=None) -> None:
        if self._enabled:
            self._hover = True
            self._draw()

    def _on_leave(self, _event=None) -> None:
        self._hover = False
        self._draw()

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = bool(enabled)
        try:
            self.configure(cursor="hand2" if enabled else "arrow")
        except tk.TclError:
            pass
        self._draw()

    def set_text(self, text: str) -> None:
        self._text = text
        self._draw()

    def set_kind(self, kind: str) -> None:
        if kind in self._PALETTES:
            self._kind = kind
            self._draw()


class Badge(tk.Label):
    def __init__(
        self,
        master: tk.Misc,
        text: str,
        *,
        fg: str = COLORS["muted"],
        bg: str = COLORS["card"],
        font=FONT_BOLD_SMALL,
        padx: int = 8,
        pady: int = 2,
    ) -> None:
        super().__init__(
            master,
            text=text,
            fg=fg,
            bg=bg,
            font=font,
            padx=padx,
            pady=pady,
            bd=0,
            highlightthickness=0,
        )

    def set_style(self, text: str | None = None, fg: str | None = None, bg: str | None = None) -> None:
        if text is not None:
            self.configure(text=text)
        if fg is not None:
            self.configure(fg=fg)
        if bg is not None:
            self.configure(bg=bg)


class CheckField(tk.Frame):
    def __init__(
        self,
        master: tk.Misc,
        text: str,
        variable: tk.BooleanVar,
        command: Callable[[], None] | None = None,
        *,
        bg: str = COLORS["panel"],
        font=FONT_BODY,
    ) -> None:
        super().__init__(master, bg=bg, cursor="hand2")
        self.var = variable
        self._command = command
        self._enabled = True
        self._font = font
        self._bg = bg
        self._knob_x = None
        self._anim_job = None
        self.box = tk.Canvas(
            self, width=38, height=20, bg=bg, highlightthickness=0, bd=0,
            cursor="hand2",
        )
        self.box.pack(side="left", padx=(0, 8))
        self.label = tk.Label(
            self, text=text, bg=bg, fg=COLORS["text_soft"], font=font,
            cursor="hand2", anchor="w",
        )
        self.label.pack(side="left")
        for widget in (self, self.box, self.label):
            widget.bind("<Button-1>", self._toggle)
        self.var.trace_add("write", lambda *_args: self._draw())
        self._draw()

    def _draw(self) -> None:
        checked = bool(self.var.get())
        if not self._enabled:
            track = COLORS["bg_soft"]
            track_outline = COLORS["border_soft"]
            knob = COLORS["muted_2"]
            self.label.configure(fg=COLORS["muted_2"], cursor="arrow")
            self.configure(cursor="arrow")
            self.box.configure(cursor="arrow")
        else:
            track = COLORS["accent"] if checked else COLORS["card_alt"]
            track_outline = COLORS["accent"] if checked else COLORS["border"]
            knob = "#FFFFFF" if checked else COLORS["muted"]
            self.label.configure(
                fg=COLORS["text"] if checked else COLORS["text_soft"],
                cursor="hand2",
            )
            self.configure(cursor="hand2")
            self.box.configure(cursor="hand2")
        target_x = 30 if checked else 8
        self._animate_to(target_x, track, track_outline, knob)

    def _animate_to(self, target_x: float, track: str, outline: str, knob: str) -> None:
        if self._anim_job:
            try:
                self.box.after_cancel(self._anim_job)
            except tk.TclError:
                pass
            self._anim_job = None
        if self._knob_x is None:
            self._knob_x = target_x
        start_x = self._knob_x
        steps = 5

        def step(index: int) -> None:
            self._knob_x = start_x + (target_x - start_x) * (index / steps)
            self._render_switch(track, outline, knob, self._knob_x)
            if index < steps:
                self._anim_job = self.box.after(12, step, index + 1)
            else:
                self._anim_job = None

        step(0)

    def _render_switch(self, track: str, outline: str, knob: str, knob_x: float) -> None:
        self.box.delete("all")
        draw_round_rect(self.box, 1, 2, 37, 18, 8, fill=track, outline=outline, width=1)
        self.box.create_oval(knob_x - 6, 4, knob_x + 6, 16, fill=knob, outline="")

    def _toggle(self, _event=None) -> None:
        if not self._enabled:
            return
        self.var.set(not self.var.get())
        if self._command:
            self._command()

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = bool(enabled)
        self._draw()


class SegmentedControl(tk.Frame):
    def __init__(
        self,
        master: tk.Misc,
        options: Sequence[tuple[str, str]],
        variable: tk.StringVar,
        command: Callable[[str], None] | None = None,
        *,
        height: int = 34,
        bg: str = COLORS["input"],
    ) -> None:
        super().__init__(
            master,
            bg=bg,
            highlightthickness=1,
            highlightbackground=COLORS["border"],
            bd=0,
            height=height,
        )
        self.var = variable
        self._command = command
        self._choice_options = list(options)
        self._enabled = True
        self._labels: dict[str, tk.Label] = {}
        self._bg = bg
        for column, (value, text) in enumerate(self._choice_options):
            label = tk.Label(
                self,
                text=text,
                bg=bg,
                fg=COLORS["muted"],
                font=FONT_SMALL,
                padx=10,
                pady=6,
                cursor="hand2",
            )
            label.grid(row=0, column=column, sticky="nsew")
            self.grid_columnconfigure(column, weight=1, uniform="segment")
            label.bind("<Button-1>", lambda _e, val=value: self._select(val))
            self._labels[value] = label
        self.bind("<Configure>", lambda _e: self._refresh())
        self._refresh()

    def _refresh(self) -> None:
        current = self.var.get()
        for value, label in self._labels.items():
            active = value == current
            if not self._enabled:
                label.configure(
                    bg=COLORS["bg_soft"] if active else self._bg,
                    fg=COLORS["muted_2"],
                    cursor="arrow",
                )
            elif active:
                label.configure(bg=COLORS["accent"], fg=COLORS["accent_ink"], cursor="hand2")
            else:
                label.configure(bg=self._bg, fg=COLORS["muted"], cursor="hand2")

    def _select(self, value: str) -> None:
        if not self._enabled:
            return
        self.var.set(value)
        self._refresh()
        if self._command:
            self._command(value)

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = bool(enabled)
        self._refresh()

    def refresh(self) -> None:
        self._refresh()


class SelectBox(tk.Frame):
    """A compact menu-backed select field."""

    def __init__(
        self,
        master: tk.Misc,
        options: Sequence[tuple[str, str]],
        variable: tk.StringVar,
        *,
        bg: str = COLORS["panel"],
        width: int = 10,
        command: Callable[[str], None] | None = None,
    ) -> None:
        super().__init__(master, bg=bg)
        self.var = variable
        self._choice_options = list(options)
        self._lookup = dict(self._choice_options)
        self._reverse = {value: label for value, label in self._choice_options}
        self._command = command
        self._enabled = True
        self._bg = bg

        self.menu = tk.Menu(
            self,
            tearoff=0,
            bg=COLORS["card"],
            fg=COLORS["text_soft"],
            activebackground=COLORS["accent"],
            activeforeground=COLORS["accent_ink"],
            bd=0,
            relief="flat",
            font=FONT_SMALL,
            activeborderwidth=0,
        )
        for value, label in self._choice_options:
            self.menu.add_command(label=label, command=lambda val=value: self._select(val))

        self.button = tk.Menubutton(
            self,
            text="",
            menu=self.menu,
            bg=COLORS["input"],
            fg=COLORS["text"],
            activebackground=COLORS["card_alt"],
            activeforeground=COLORS["text"],
            font=FONT_BODY,
            anchor="w",
            relief="flat",
            bd=0,
            highlightthickness=1,
            highlightbackground=COLORS["border"],
            highlightcolor=COLORS["accent"],
            padx=10,
            pady=5,
            width=width,
            cursor="hand2",
        )
        self.button.pack(fill="x")
        self.bind("<Enter>", lambda _e: self._hover(True))
        self.bind("<Leave>", lambda _e: self._hover(False))
        self.var.trace_add("write", lambda *_args: self.refresh())
        self.refresh()

    def _hover(self, active: bool) -> None:
        if not self._enabled:
            return
        self.button.configure(
            bg=COLORS["card_alt"] if active else COLORS["input"],
            highlightbackground=COLORS["accent_dim"] if active else COLORS["border"],
        )

    def _select(self, value: str) -> None:
        if not self._enabled:
            return
        self.var.set(value)
        self.refresh()
        if self._command:
            self._command(value)

    def refresh(self) -> None:
        value = self.var.get()
        label = self._reverse.get(value, str(value))
        self.button.configure(text=f"{label}    ▾")

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = bool(enabled)
        self.button.configure(
            state="normal" if enabled else "disabled",
            fg=COLORS["text"] if enabled else COLORS["muted_2"],
            cursor="hand2" if enabled else "arrow",
        )


class EntryBox(tk.Frame):
    def __init__(
        self,
        master: tk.Misc,
        variable: tk.StringVar,
        *,
        width: int = 12,
        suffix: str = "",
        bg: str = COLORS["panel"],
        font=FONT_BODY,
        justify: str = "left",
    ) -> None:
        super().__init__(
            master,
            bg=COLORS["input"],
            highlightthickness=1,
            highlightbackground=COLORS["border"],
            bd=0,
        )
        self.var = variable
        self._bg = bg
        self.entry = tk.Entry(
            self,
            textvariable=variable,
            bg=COLORS["input"],
            fg=COLORS["text"],
            insertbackground=COLORS["accent"],
            disabledbackground=COLORS["bg_soft"],
            disabledforeground=COLORS["muted_2"],
            selectbackground=COLORS["accent_dim"],
            selectforeground=COLORS["text"],
            relief="flat",
            bd=0,
            font=font,
            width=width,
            justify=justify,
        )
        self.entry.pack(side="left", fill="both", expand=True, padx=(9, 4), pady=6)
        if suffix:
            self.suffix = tk.Label(
                self, text=suffix, bg=COLORS["input"], fg=COLORS["muted_2"],
                font=FONT_SMALL,
            )
            self.suffix.pack(side="right", padx=(0, 9))
        else:
            self.suffix = None
        self.entry.bind("<FocusIn>", self._focus_in)
        self.entry.bind("<FocusOut>", self._focus_out)
        self.bind("<Button-1>", lambda _e: self.entry.focus_set())

    def _focus_in(self, _event=None) -> None:
        self.configure(highlightbackground=COLORS["accent"])

    def _focus_out(self, _event=None) -> None:
        self.configure(highlightbackground=COLORS["border"])

    def set_enabled(self, enabled: bool) -> None:
        self.entry.configure(state="normal" if enabled else "disabled")


class SearchBox(tk.Frame):
    def __init__(self, master: tk.Misc, variable: tk.StringVar, placeholder: str) -> None:
        super().__init__(
            master,
            bg=COLORS["input"],
            highlightthickness=1,
            highlightbackground=COLORS["border"],
            bd=0,
        )
        self.var = variable
        self._placeholder = placeholder
        self.icon = tk.Canvas(self, width=18, height=18, bg=COLORS["input"], highlightthickness=0, bd=0)
        self.icon.pack(side="left", padx=(9, 0))
        self.icon.create_oval(2, 2, 11, 11, outline=COLORS["muted_2"], width=1.5)
        self.icon.create_line(10, 10, 15, 15, fill=COLORS["muted_2"], width=1.5, capstyle="round")
        self.entry = tk.Entry(
            self,
            textvariable=variable,
            bg=COLORS["input"],
            fg=COLORS["text"],
            insertbackground=COLORS["accent"],
            selectbackground=COLORS["accent_dim"],
            selectforeground=COLORS["text"],
            relief="flat",
            bd=0,
            font=FONT_BODY,
        )
        self.entry.pack(side="left", fill="both", expand=True, padx=(7, 9), pady=7)
        self.hint = tk.Label(
            self.entry,
            text=placeholder,
            bg=COLORS["input"],
            fg=COLORS["muted_2"],
            font=FONT_SMALL,
            cursor="xterm",
        )
        self.hint.bind("<Button-1>", lambda _e: self.entry.focus_set())
        self.entry.bind("<FocusIn>", self._focus_in)
        self.entry.bind("<FocusOut>", self._focus_out)
        self.var.trace_add("write", lambda *_args: self._update_hint())
        self._update_hint()
        self.configure(cursor="xterm")

    def _focus_in(self, _event=None) -> None:
        self.configure(highlightbackground=COLORS["accent"])
        self._update_hint()

    def _focus_out(self, _event=None) -> None:
        self.configure(highlightbackground=COLORS["border"])
        self._update_hint()

    def _update_hint(self) -> None:
        if self.var.get() or self.entry.focus_get() is self.entry:
            self.hint.place_forget()
        else:
            self.hint.place(in_=self.entry, x=1, rely=0.5, anchor="w")


class LinkLabel(tk.Label):
    def __init__(
        self,
        master: tk.Misc,
        text: str,
        command: Callable[[], None],
        *,
        fg: str = COLORS["muted"],
        hover: str = COLORS["accent"],
        bg: str | None = None,
        font=FONT_SMALL,
    ) -> None:
        super().__init__(
            master,
            text=text,
            fg=fg,
            bg=bg or _parent_bg(master),
            font=font,
            cursor="hand2",
        )
        self._fg = fg
        self._hover = hover
        self._command = command
        self.bind("<Button-1>", lambda _e: self._command())
        self.bind("<Enter>", lambda _e: self.configure(fg=self._hover))
        self.bind("<Leave>", lambda _e: self.configure(fg=self._fg))

    def set_enabled(self, enabled: bool) -> None:
        self.configure(
            cursor="hand2" if enabled else "arrow",
            fg=self._fg if enabled else COLORS["muted_2"],
        )


class Pill(tk.Label):
    """Clickable pill chip used for filters and parameter presets."""

    def __init__(
        self,
        master: tk.Misc,
        text: str,
        command: Callable[[], None],
        *,
        bg: str = COLORS["panel"],
        active: bool = False,
        accent: str = COLORS["accent"],
        font=FONT_BOLD_SMALL,
        padx: int = 12,
        pady: int = 4,
    ) -> None:
        super().__init__(
            master,
            text=text,
            bg=bg,
            fg=COLORS["muted"],
            font=font,
            padx=padx,
            pady=pady,
            bd=0,
            highlightthickness=1,
            highlightbackground=COLORS["border_soft"],
            cursor="hand2",
        )
        self._bg = bg
        self._accent = accent
        self._active = False
        self._command = command
        self._hover = False
        self.bind("<Button-1>", lambda _e: self._command())
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.set_active(active)

    def _on_enter(self, _event=None) -> None:
        self._hover = True
        if not self._active:
            self.configure(bg=COLORS["card_alt"], fg=COLORS["text_soft"])

    def _on_leave(self, _event=None) -> None:
        self._hover = False
        if not self._active:
            self.configure(bg=self._bg, fg=COLORS["muted"])

    def set_active(self, active: bool) -> None:
        self._active = bool(active)
        if self._active:
            self.configure(
                bg=COLORS["accent_soft"],
                fg=self._accent,
                highlightbackground=COLORS["accent_dim"],
            )
        else:
            self.configure(
                bg=self._bg,
                fg=COLORS["text_soft"] if self._hover else COLORS["muted"],
                highlightbackground=COLORS["border_soft"],
            )


class GradientLine(tk.Canvas):
    """A thin horizontal accent gradient, redrawn on resize."""

    def __init__(
        self,
        master: tk.Misc,
        *,
        height: int = 2,
        start: str = COLORS["accent"],
        end: str = COLORS["accent_2"],
    ) -> None:
        super().__init__(
            master, height=height, highlightthickness=0, bd=0, bg=_parent_bg(master)
        )
        self._start = start
        self._end = end
        self.bind("<Configure>", self._repaint)

    def _repaint(self, event=None) -> None:
        width = max(2, event.width if event else self.winfo_width())
        height = max(2, self.winfo_height())
        self.delete("all")
        paint_horizontal_gradient(self, 0, 0, width, height, self._start, self._end)


class Card(tk.Frame):
    def __init__(
        self,
        master: tk.Misc,
        *,
        padx: int = 14,
        pady: int = 12,
        bg: str = COLORS["panel"],
        border: str = COLORS["border"],
    ) -> None:
        super().__init__(
            master,
            bg=bg,
            highlightthickness=1,
            highlightbackground=border,
            bd=0,
        )
        self.body = tk.Frame(self, bg=bg)
        self.body.pack(fill="both", expand=True, padx=padx, pady=pady)
        self._bg = bg


class ScrollFrame(tk.Frame):
    """Vertical scroller that handles wheel events from all nested widgets."""

    def __init__(
        self,
        master: tk.Misc,
        *,
        bg: str = COLORS["bg"],
        scrollbar: bool = True,
        padx: int = 0,
    ) -> None:
        super().__init__(master, bg=bg)
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)
        self.canvas = tk.Canvas(
            self,
            bg=bg,
            width=1,
            height=1,
            highlightthickness=0,
            bd=0,
            yscrollincrement=18,
        )
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.scrollbar = None
        self._sb_visible = False
        self._sb_job = None
        if scrollbar:
            self.scrollbar = ttk.Scrollbar(
                self,
                orient="vertical",
                command=self.canvas.yview,
                style="Mirror.Vertical.TScrollbar",
            )
            self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.inner = tk.Frame(self.canvas, bg=bg)
        self._window = self.canvas.create_window(
            (0, 0), window=self.inner, anchor="nw"
        )
        self._padx = padx
        self.inner.bind("<Configure>", self._on_inner_configure)
        self.canvas.bind("<Configure>", self._on_canvas_configure)
        try:
            self.winfo_toplevel().bind_all("<MouseWheel>", self._on_mousewheel, add="+")
        except tk.TclError:
            pass

    def _on_inner_configure(self, _event=None) -> None:
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        self._schedule_scrollbar_update()

    def _on_canvas_configure(self, event) -> None:
        self.canvas.itemconfigure(self._window, width=event.width)
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        self._schedule_scrollbar_update()

    def _schedule_scrollbar_update(self) -> None:
        if self.scrollbar is None or self._sb_job:
            return
        try:
            self._sb_job = self.after_idle(self._sync_scrollbar)
        except tk.TclError:
            self._sb_job = None

    def _sync_scrollbar(self) -> None:
        self._sb_job = None
        if self.scrollbar is None:
            return
        try:
            content_h = self.inner.winfo_reqheight()
            view_h = self.canvas.winfo_height()
        except tk.TclError:
            return
        if view_h <= 1:
            return
        should_show = content_h > view_h + 4
        if not should_show and content_h > view_h - 10:
            should_show = self._sb_visible
        if should_show and not self._sb_visible:
            self.scrollbar.grid(row=0, column=1, sticky="ns", padx=(4, 0))
            self._sb_visible = True
        elif not should_show and self._sb_visible:
            self.scrollbar.grid_remove()
            self._sb_visible = False
            self.canvas.yview_moveto(0.0)

    def _pointer_inside(self) -> bool:
        try:
            px, py = self.winfo_pointerxy()
            target = self.winfo_containing(px, py)
        except (tk.TclError, KeyError):
            return False
        widget = target
        while widget is not None:
            if widget is self.canvas or widget is self.inner:
                return True
            try:
                widget = widget.master
            except (AttributeError, tk.TclError):
                return False
        return False

    def _on_mousewheel(self, event) -> str | None:
        try:
            if not self.winfo_exists() or not self._pointer_inside():
                return None
            if self.inner.winfo_height() <= self.canvas.winfo_height():
                return None
            delta = int(-event.delta / 120) if event.delta else 0
            if delta == 0:
                delta = -1 if event.delta > 0 else 1
            self.canvas.yview_scroll(delta * 2, "units")
            return "break"
        except tk.TclError:
            return None

    def to_top(self) -> None:
        self.canvas.yview_moveto(0.0)

    def fraction(self) -> tuple[float, float]:
        return self.canvas.yview()

    def set_fraction(self, fraction: tuple[float, float]) -> None:
        try:
            self.canvas.yview_moveto(fraction[0])
        except (tk.TclError, IndexError):
            pass

    def scroll_to_widget(self, widget: tk.Misc) -> None:
        try:
            self.canvas.yview_moveto(0)
            self.update_idletasks()
            y = widget.winfo_rooty() - self.inner.winfo_rooty()
            total = max(1, self.inner.winfo_height())
            self.canvas.yview_moveto(max(0.0, min(1.0, y / total)))
            widget.focus_set()
        except tk.TclError:
            pass


class Divider(tk.Frame):
    def __init__(self, master: tk.Misc, *, bg: str = COLORS["border"], pady: int = 0) -> None:
        super().__init__(master, bg=bg, height=1)
        self.pack_propagate(False)


def make_menu(master: tk.Misc) -> tk.Menu:
    return tk.Menu(
        master,
        tearoff=0,
        bg=COLORS["card"],
        fg=COLORS["text_soft"],
        activebackground=COLORS["accent"],
        activeforeground=COLORS["accent_ink"],
        bd=0,
        relief="flat",
        font=FONT_SMALL,
        activeborderwidth=0,
    )


def add_menu_item(menu: tk.Menu, label: str, command, *, enabled: bool = True, separator: bool = False) -> None:
    if separator:
        menu.add_separator()
    menu.add_command(label=label, command=command, state="normal" if enabled else "disabled")


def status_color(status: str) -> tuple[str, str]:
    """Return (fg, bg) for a device status badge."""
    if status == "投屏中":
        return COLORS["accent"], COLORS["accent_soft"]
    if status == "USB":
        return COLORS["blue"], "#12253F"
    if status == "无线":
        return COLORS["success"], "#0F2E22"
    if status == "模拟器":
        return COLORS["muted"], COLORS["card_alt"]
    if status == "未授权":
        return COLORS["warning"], "#3A2B12"
    return COLORS["muted"], COLORS["card_alt"]


def section_header(
    parent: tk.Misc,
    title: str,
    *,
    subtitle: str = "",
    trailing: tk.Widget | None = None,
    bg: str = COLORS["panel"],
) -> tk.Frame:
    row = tk.Frame(parent, bg=bg)
    left = tk.Frame(row, bg=bg)
    left.pack(side="left", fill="x", expand=True)
    tk.Label(left, text=title, bg=bg, fg=COLORS["text"], font=FONT_H3).pack(anchor="w")
    if subtitle:
        tk.Label(
            left,
            text=subtitle,
            bg=bg,
            fg=COLORS["muted_2"],
            font=FONT_TINY,
            justify="left",
        ).pack(anchor="w", pady=(2, 0))
    if trailing is not None:
        trailing.pack(side="right", anchor="e")
    return row
