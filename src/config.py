"""Persistent user settings."""

from __future__ import annotations

import json
import os
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from .paths import default_record_dir, settings_file

_GEOMETRY_RE = re.compile(r"^\d{3,5}x\d{3,5}([+-]\d{1,5}){2}$")


def _bool(value: Any, default: bool) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in {"1", "true", "yes", "on"}:
            return True
        if lowered in {"0", "false", "no", "off"}:
            return False
    return default


def _int(value: Any, default: int, low: int, high: int) -> int:
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError):
        return default
    return max(low, min(high, number))


BITRATE_OPTIONS = ("1M", "2M", "3M", "4M", "6M", "8M", "10M", "12M", "16M", "20M")
FPS_OPTIONS = ("10", "15", "24", "30", "45", "60", "90", "120")
RESOLUTION_OPTIONS = ("native", "2560", "1920", "1600", "1280", "1024", "800", "720")
CODEC_OPTIONS = ("h264", "h265")

CHOICES = {
    "bitrate": set(BITRATE_OPTIONS),
    "fps": set(FPS_OPTIONS),
    "resolution": set(RESOLUTION_OPTIONS),
    "codec": set(CODEC_OPTIONS),
}


def _choice(value: Any, choices: set[str], default: str) -> str:
    text = str(value).strip() if value is not None else ""
    return text if text in choices else default


def normalize_profile(raw: Any) -> dict:
    """Validate a per-device launch profile stored in devices.json."""
    if not isinstance(raw, dict) or not raw.get("enabled"):
        return {}
    result: dict[str, Any] = {"enabled": True}
    bitrate = str(raw.get("bitrate", "4M")).strip().upper()
    if bitrate.isdigit():
        bitrate += "M"
    result["bitrate"] = bitrate if bitrate in CHOICES["bitrate"] else "4M"
    result["fps"] = _choice(str(raw.get("fps", "15")), CHOICES["fps"], "15")
    result["resolution"] = _choice(
        str(raw.get("resolution", "1280")), CHOICES["resolution"], "1280"
    )
    result["codec"] = _choice(str(raw.get("codec", "h264")), CHOICES["codec"], "h264")
    result["audio"] = _bool(raw.get("audio"), False)
    result["screen_mode"] = _choice(
        str(raw.get("screen_mode", "on")), {"on", "off"}, "on"
    )
    return result


def _text(value: Any, default: str, max_len: int = 300) -> str:
    text = str(value).strip() if value is not None else ""
    return text[:max_len] if text else default


@dataclass
class Settings:
    """Everything the UI remembers between runs."""

    version: int = 1
    screen_mode: str = "on"          # on | off
    bitrate: str = "4M"
    fps: str = "15"
    resolution: str = "1280"
    codec: str = "h264"              # h264 | h265
    always_on_top: bool = False
    fullscreen: bool = False
    audio: bool = False
    record_enabled: bool = False
    record_limit: int = 0
    record_dir: str = field(default_factory=lambda: str(default_record_dir()))
    port: str = "5555"
    auto_connect_memory: bool = True
    filter_mode: str = "all"         # all | online | memory
    theme: str = "aurora"
    font_scale: str = "standard"
    watchdog_enabled: bool = False
    hotkeys_enabled: bool = False
    geometry: str = ""
    source_preference: str = "auto"  # reserved for future source switching

    def normalized(self) -> "Settings":
        self.version = 1
        self.screen_mode = _choice(self.screen_mode, {"on", "off"}, "on")
        self.bitrate = _choice(
            self.bitrate,
            {"1M", "2M", "3M", "4M", "6M", "8M", "10M", "12M", "16M", "20M"},
            "4M",
        )
        self.fps = _choice(self.fps, {"10", "15", "24", "30", "45", "60", "90", "120"}, "15")
        self.resolution = _choice(
            self.resolution,
            {"native", "2560", "1920", "1600", "1280", "1024", "800", "720"},
            "1280",
        )
        self.codec = _choice(self.codec, {"h264", "h265"}, "h264")
        self.always_on_top = _bool(self.always_on_top, False)
        self.fullscreen = _bool(self.fullscreen, False)
        self.audio = _bool(self.audio, False)
        self.record_enabled = _bool(self.record_enabled, False)
        self.record_limit = _int(self.record_limit, 0, 0, 86400)
        self.record_dir = _text(self.record_dir, str(default_record_dir()), 260)
        self.port = str(_int(self.port, 5555, 1, 65535))
        self.auto_connect_memory = _bool(self.auto_connect_memory, True)
        self.filter_mode = _choice(self.filter_mode, {"all", "online", "memory"}, "all")
        self.theme = _choice(
            self.theme, {"aurora", "ocean", "emerald", "sunset", "graphite"}, "aurora"
        )
        self.font_scale = _choice(
            self.font_scale, {"small", "standard", "large", "xlarge"}, "standard"
        )
        self.watchdog_enabled = _bool(self.watchdog_enabled, False)
        self.hotkeys_enabled = _bool(self.hotkeys_enabled, False)
        self.geometry = self.geometry if _GEOMETRY_RE.match(self.geometry or "") else ""
        self.source_preference = _choice(self.source_preference, {"auto"}, "auto")
        return self

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def load(cls, path: Path | None = None) -> "Settings":
        target = path or settings_file()
        data: dict[str, Any] = {}
        try:
            with open(target, "r", encoding="utf-8") as handle:
                loaded = json.load(handle)
            if isinstance(loaded, dict):
                data = loaded
        except (OSError, ValueError, TypeError):
            pass

        known = {field_name for field_name in cls.__dataclass_fields__}
        clean = {key: value for key, value in data.items() if key in known}
        try:
            return cls(**clean).normalized()
        except TypeError:
            return cls().normalized()

    def save(self, path: Path | None = None) -> None:
        target = path or settings_file()
        target.parent.mkdir(parents=True, exist_ok=True)
        temp = target.with_suffix(target.suffix + ".tmp")
        payload = json.dumps(self.to_dict(), ensure_ascii=False, indent=2)
        with open(temp, "w", encoding="utf-8") as handle:
            handle.write(payload)
        os.replace(temp, target)
