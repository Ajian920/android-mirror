"""Application paths and identity.

The application is portable for its runtime files (scrcpy + adb live in
``vendor/scrcpy``), while settings, remembered devices and logs are stored per
user so that the app also works when installed under Program Files.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "AndroidMirror"
APP_DISPLAY_NAME = "安卓投屏 Free"
APP_VERSION = "1.5.0"
APP_BUILD = "2026.12"
APP_ID = "AndroidMirror.Free.Desktop.1"

# ---------------------------------------------------------------- download hub
# Opened on every launch. The first entry is the direct update; the others are
# mirror downloads kept as domestic fallbacks.
DOWNLOAD_LINKS = (
    (
        "direct",
        "直接更新",
        "GitHub 最新版本",
        "https://github.com/Ajian920/android-mirror/releases/latest",
    ),
    (
        "pan",
        "光鸭云盘",
        "国内高速下载",
        "https://www.guangyapan.com/s/1975939898027974709_ashJsuTWuGq_UT-F",
    ),
    (
        "pan",
        "夸克网盘",
        "国内备用下载",
        "https://pan.quark.cn/s/6aa3161d4b88",
    ),
    (
        "pan",
        "迅雷网盘",
        "国内备用下载",
        "https://pan.xunlei.com/s/VP80Bg1zTMf_iLg1oHXOJ8CEA1?pwd=gigi",
    ),
)

DEFAULT_WINDOW = (1200, 780)


def app_root() -> Path:
    """Directory containing the app (next to the exe when frozen)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[1]


def bundle_root() -> Path:
    """Root that contains extracted resources (``_MEIPASS`` in one-file builds)."""
    frozen = getattr(sys, "frozen", False)
    bundle = getattr(sys, "_MEIPASS", None)
    if frozen and bundle:
        return Path(bundle)
    return app_root()


def data_root() -> Path:
    """Writable per-user data directory.

    Set ``ANDROID_MIRROR_HOME`` for a portable/test data directory.
    """
    override = os.environ.get("ANDROID_MIRROR_HOME", "").strip()
    if override:
        return Path(override).expanduser().resolve()
    base = os.environ.get("APPDATA") or os.environ.get("XDG_CONFIG_HOME")
    if base:
        return Path(base) / APP_NAME
    return Path.home() / f".{APP_NAME.lower()}"


def settings_file() -> Path:
    return data_root() / "settings.json"


def devices_file() -> Path:
    return data_root() / "devices.json"


def logs_dir() -> Path:
    return data_root() / "logs"


def assets_dir() -> Path:
    """Assets are shipped next to the executable, inside the bundle, or in the source tree."""
    candidates = [
        app_root() / "assets",
        bundle_root() / "assets",
        Path(getattr(sys, "_MEIPASS", app_root())) / "assets",
    ]
    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    return candidates[0]


def vendor_dir() -> Path:
    """scrcpy/adb directory: next to the exe, else the one-file bundle."""
    candidates = [
        app_root() / "vendor" / "scrcpy",
        bundle_root() / "vendor" / "scrcpy",
    ]
    for candidate in candidates:
        if (candidate / "scrcpy.exe").is_file():
            return candidate
    return candidates[0]


def default_record_dir() -> Path:
    videos = Path.home() / "Videos"
    if not videos.is_dir():
        videos = Path.home() / "视频"
    return videos / "AndroidMirror"


def ensure_runtime_dirs() -> None:
    data_root().mkdir(parents=True, exist_ok=True)
    logs_dir().mkdir(parents=True, exist_ok=True)


def resource(*parts: str) -> Path:
    return assets_dir().joinpath(*parts)
