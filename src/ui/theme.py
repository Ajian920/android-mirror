"""Visual themes for the app: five dark skins with live palette switching."""

from __future__ import annotations

from tkinter import ttk

_BASE = {
    "bg": "#070B14",
    "bg_soft": "#0A101D",
    "panel": "#0E1626",
    "panel_alt": "#121C30",
    "panel_hover": "#21365B",
    "card": "#131D31",
    "card_alt": "#182A44",
    "input": "#0A1220",
    "border": "#223450",
    "border_soft": "#1A2A42",
    "text": "#EEF3FC",
    "text_soft": "#C7D4EA",
    "muted": "#8FA4C4",
    "muted_2": "#647A9C",
    "accent": "#7C5CFC",
    "accent_2": "#2BD9E8",
    "accent_hover": "#9A7BFF",
    "accent_dim": "#352A5E",
    "accent_ink": "#F6F2FF",
    "accent_soft": "#251E4E",
    "hero_bg": "#12102A",
    "hero_border": "#3A2C66",
    "tab_active_bg": "#17132E",
    "chip_bg": "#13243A",
    "free_bg": "#2A2147",
    "banner_bg": "#1B1433",
    "blue": "#4DA3FF",
    "success": "#3DDC97",
    "warning": "#FFC24B",
    "danger": "#FF7A8C",
    "danger_dim": "#43202C",
    "record": "#F472B6",
    "shadow": "#04070D",
}


def _palette(**changes) -> dict:
    colors = dict(_BASE)
    colors.update(changes)
    return colors


THEME_ORDER = ["aurora", "ocean", "emerald", "sunset", "graphite"]

THEMES = {
    "aurora": {
        "name": "极光紫",
        "desc": "霓虹紫 + 青色，默认主题",
        "colors": _palette(),
    },
    "ocean": {
        "name": "深海蓝",
        "desc": "冰川蓝 + 湖水青，冷静克制",
        "colors": _palette(
            bg="#06121F",
            bg_soft="#081827",
            panel="#0A1A2B",
            panel_alt="#0E2237",
            panel_hover="#173B56",
            card="#10243A",
            card_alt="#14304A",
            border="#1D405C",
            border_soft="#17354C",
            accent="#38BDF8",
            accent_2="#2DD4BF",
            accent_hover="#67CFFF",
            accent_dim="#175170",
            accent_ink="#F2FCFF",
            accent_soft="#123A4F",
            hero_bg="#082436",
            hero_border="#1B5A73",
            tab_active_bg="#0D3445",
            chip_bg="#0F3146",
            free_bg="#123B50",
            banner_bg="#0C2B3A",
            blue="#60A5FA",
            success="#2DD4BF",
        ),
    },
    "emerald": {
        "name": "翡翠绿",
        "desc": "翡翠绿 + 青柠色，清爽自然",
        "colors": _palette(
            bg="#07130F",
            bg_soft="#0A1A14",
            panel="#0B1E18",
            panel_alt="#0F2820",
            panel_hover="#1B4436",
            card="#102A22",
            card_alt="#15352A",
            border="#255440",
            border_soft="#1C4435",
            accent="#34D399",
            accent_2="#A3E635",
            accent_hover="#6EE7B7",
            accent_dim="#1D5C47",
            accent_ink="#F2FFF9",
            accent_soft="#1C3D31",
            hero_bg="#0C2B21",
            hero_border="#2C604B",
            tab_active_bg="#12382B",
            chip_bg="#143B2E",
            free_bg="#1B4938",
            banner_bg="#143327",
            blue="#5EEAD4",
            success="#34D399",
        ),
    },
    "sunset": {
        "name": "落日橙",
        "desc": "珊瑚粉 + 琥珀金，温暖醒目",
        "colors": _palette(
            bg="#140B0A",
            bg_soft="#1A100E",
            panel="#211311",
            panel_alt="#2B1916",
            panel_hover="#4A2A24",
            card="#2A1917",
            card_alt="#3A211D",
            border="#5A332B",
            border_soft="#45261F",
            accent="#FB7185",
            accent_2="#FBBF24",
            accent_hover="#FDA4AF",
            accent_dim="#6A3340",
            accent_ink="#FFF8F2",
            accent_soft="#4A2228",
            hero_bg="#301716",
            hero_border="#6E3340",
            tab_active_bg="#3A1C22",
            chip_bg="#3D2320",
            free_bg="#4A282A",
            banner_bg="#3A1D20",
            blue="#FBBF24",
            success="#34D399",
            warning="#FCD34D",
        ),
    },
    "graphite": {
        "name": "石墨灰",
        "desc": "银灰 + 薄荷青，极简专业",
        "colors": _palette(
            bg="#090A0D",
            bg_soft="#0D0F14",
            panel="#12141A",
            panel_alt="#181B23",
            panel_hover="#262B36",
            card="#1A1E27",
            card_alt="#222833",
            border="#343B47",
            border_soft="#2A303A",
            accent="#AAB6C8",
            accent_2="#5EEAD4",
            accent_hover="#C7D2E0",
            accent_dim="#3A4250",
            accent_ink="#0B0D12",
            accent_soft="#2A303C",
            hero_bg="#1A1F28",
            hero_border="#3B4655",
            tab_active_bg="#262C36",
            chip_bg="#242B36",
            free_bg="#303743",
            banner_bg="#242A35",
            blue="#93C5FD",
            success="#5EEAD4",
        ),
    },
}

CURRENT_THEME = "aurora"
COLORS = dict(THEMES[CURRENT_THEME]["colors"])

FONT_FAMILY = "Microsoft YaHei UI"
FONT_MONO = "Cascadia Mono"

# Base sizes are the "standard" (100%) scale used across the app. ``apply_font_scale``
# rewrites these module-level tuples, so any widget created afterwards picks up the
# new size. Existing widgets are rebuilt by the appearance settings page.
_FONT_BASE = {
    "FONT_BODY": 10,
    "FONT_SMALL": 9,
    "FONT_TINY": 8,
    "FONT_MEDIUM": 11,
    "FONT_BOLD": 10,
    "FONT_BOLD_SMALL": 9,
    "FONT_TITLE": 19,
    "FONT_H2": 12,
    "FONT_H3": 10,
    "FONT_MONO_SMALL": 9,
}
FONT_SCALE = 1.0
FONT_SCALE_CHOICES = (
    ("small", "小", 0.9),
    ("standard", "标准", 1.0),
    ("large", "大", 1.15),
    ("xlarge", "特大", 1.3),
)

FONT_BODY = (FONT_FAMILY, 10)
FONT_SMALL = (FONT_FAMILY, 9)
FONT_TINY = (FONT_FAMILY, 8)
FONT_MEDIUM = (FONT_FAMILY, 11)
FONT_BOLD = (FONT_FAMILY, 10, "bold")
FONT_BOLD_SMALL = (FONT_FAMILY, 9, "bold")
FONT_TITLE = (FONT_FAMILY, 19, "bold")
FONT_H2 = (FONT_FAMILY, 12, "bold")
FONT_H3 = (FONT_FAMILY, 10, "bold")
FONT_MONO_SMALL = (FONT_MONO, 9)


def _build_fonts(scale: float) -> dict[str, tuple]:
    def size(key: str) -> int:
        return max(7, round(_FONT_BASE[key] * scale))

    return {
        "FONT_BODY": (FONT_FAMILY, size("FONT_BODY")),
        "FONT_SMALL": (FONT_FAMILY, size("FONT_SMALL")),
        "FONT_TINY": (FONT_FAMILY, size("FONT_TINY")),
        "FONT_MEDIUM": (FONT_FAMILY, size("FONT_MEDIUM")),
        "FONT_BOLD": (FONT_FAMILY, size("FONT_BOLD"), "bold"),
        "FONT_BOLD_SMALL": (FONT_FAMILY, size("FONT_BOLD_SMALL"), "bold"),
        "FONT_TITLE": (FONT_FAMILY, size("FONT_TITLE"), "bold"),
        "FONT_H2": (FONT_FAMILY, size("FONT_H2"), "bold"),
        "FONT_H3": (FONT_FAMILY, size("FONT_H3"), "bold"),
        "FONT_MONO_SMALL": (FONT_MONO, size("FONT_MONO_SMALL")),
    }


def font_scale_key(value: str) -> str:
    for key, _label, _factor in FONT_SCALE_CHOICES:
        if key == value:
            return key
    return "standard"


def font_scale_factor(value: str) -> float:
    key = font_scale_key(value)
    for candidate, _label, factor in FONT_SCALE_CHOICES:
        if candidate == key:
            return factor
    return 1.0


def font_scale_label(value: str) -> str:
    key = font_scale_key(value)
    for candidate, label, _factor in FONT_SCALE_CHOICES:
        if candidate == key:
            return label
    return "标准"


def apply_font_scale(value: str) -> str:
    """Resize every module-level font tuple and return the scale key.

    Other UI modules use ``from .theme import FONT_BODY`` which binds the old
    tuple at import time, so we must patch every loaded ``src.ui.*`` module too.
    """
    global FONT_SCALE
    global FONT_BODY, FONT_SMALL, FONT_TINY, FONT_MEDIUM, FONT_BOLD
    global FONT_BOLD_SMALL, FONT_TITLE, FONT_H2, FONT_H3, FONT_MONO_SMALL
    key = font_scale_key(value)
    FONT_SCALE = font_scale_factor(key)
    fonts = _build_fonts(FONT_SCALE)
    FONT_BODY = fonts["FONT_BODY"]
    FONT_SMALL = fonts["FONT_SMALL"]
    FONT_TINY = fonts["FONT_TINY"]
    FONT_MEDIUM = fonts["FONT_MEDIUM"]
    FONT_BOLD = fonts["FONT_BOLD"]
    FONT_BOLD_SMALL = fonts["FONT_BOLD_SMALL"]
    FONT_TITLE = fonts["FONT_TITLE"]
    FONT_H2 = fonts["FONT_H2"]
    FONT_H3 = fonts["FONT_H3"]
    FONT_MONO_SMALL = fonts["FONT_MONO_SMALL"]
    # Patch every loaded UI module that captured the old font references.
    import sys

    this_mod = sys.modules[__name__]
    for mod_name, mod in list(sys.modules.items()):
        if mod is None or mod is this_mod:
            continue
        if not mod_name.startswith("src."):
            continue
        for name, font in fonts.items():
            if name in vars(mod):
                setattr(mod, name, font)
    return key


def theme_choices() -> list[tuple[str, str, str]]:
    """Return (key, display name, description) for the appearance page."""
    return [
        (key, THEMES[key]["name"], THEMES[key]["desc"]) for key in THEME_ORDER
    ]


def apply_theme(key: str) -> str:
    global CURRENT_THEME
    if key not in THEMES:
        key = "aurora"
    CURRENT_THEME = key
    COLORS.clear()
    COLORS.update(THEMES[key]["colors"])
    return THEMES[key]["name"]


def hex_to_rgb(color: str) -> tuple[int, int, int]:
    color = color.lstrip("#")
    return tuple(int(color[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def rgb_to_colorref(color: str) -> int:
    r, g, b = hex_to_rgb(color)
    return r | (g << 8) | (b << 16)


def interpolate_color(start: str, end: str, t: float) -> str:
    a = hex_to_rgb(start)
    b = hex_to_rgb(end)
    t = max(0.0, min(1.0, t))
    return "#%02X%02X%02X" % tuple(
        round(a[i] + (b[i] - a[i]) * t) for i in range(3)
    )  # type: ignore[return-value]


def paint_horizontal_gradient(
    canvas,
    x1: int,
    y1: int,
    x2: int,
    y2: int,
    start: str,
    end: str,
) -> None:
    """Fill a rectangle with a horizontal gradient (thin vertical slices)."""
    width = max(1, x2 - x1)
    for step in range(width):
        color = interpolate_color(start, end, step / max(1, width - 1))
        canvas.create_line(x1 + step, y1, x1 + step, y2, fill=color)


def apply_ttk_styles(root) -> None:
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except Exception:
        pass
    style.configure(
        "Mirror.Vertical.TScrollbar",
        gripcount=0,
        background=COLORS["border"],
        darkcolor=COLORS["border"],
        lightcolor=COLORS["border"],
        troughcolor=COLORS["panel"],
        bordercolor=COLORS["panel"],
        arrowcolor=COLORS["muted_2"],
        arrowsize=9,
        width=7,
        relief="flat",
    )
    style.map(
        "Mirror.Vertical.TScrollbar",
        background=[("active", COLORS["accent_dim"]), ("pressed", COLORS["accent_dim"])],
        arrowcolor=[("active", COLORS["accent"])],
    )
    style.configure(
        "Log.Vertical.TScrollbar",
        gripcount=0,
        background=COLORS["border"],
        darkcolor=COLORS["border"],
        lightcolor=COLORS["border"],
        troughcolor=COLORS["input"],
        bordercolor=COLORS["input"],
        arrowcolor=COLORS["muted_2"],
        arrowsize=9,
        width=7,
        relief="flat",
    )
    root.option_add("*Menu.font", FONT_BODY)
    root.option_add("*Menu.borderWidth", 0)
