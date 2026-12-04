"""Locate the bundled or system scrcpy/ADB toolchain."""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from .paths import app_root, bundle_root, vendor_dir

CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0


def _existing_file(path: str | Path | None) -> Path | None:
    if not path:
        return None
    candidate = Path(path).expanduser()
    if candidate.is_file():
        return candidate.resolve()
    return None


def _search_scrcpy() -> Path | None:
    env = os.environ.get("SCRCPY_PATH", "").strip().strip('"')
    if env:
        candidate = Path(env).expanduser()
        if candidate.is_dir():
            candidate = candidate / "scrcpy.exe"
        resolved = _existing_file(candidate)
        if resolved:
            return resolved

    candidates = [
        vendor_dir() / "scrcpy.exe",
        bundle_root() / "vendor" / "scrcpy" / "scrcpy.exe",
        app_root() / "scrcpy" / "scrcpy.exe",
        app_root() / "scrcpy.exe",
        Path.home() / "scrcpy" / "scrcpy.exe",
        Path(r"C:\scrcpy\scrcpy.exe"),
    ]
    for candidate in candidates:
        resolved = _existing_file(candidate)
        if resolved:
            return resolved

    on_path = shutil.which("scrcpy")
    return _existing_file(on_path)


def _search_adb(scrcpy: Path | None) -> Path | None:
    env = os.environ.get("ADB_PATH", "").strip().strip('"')
    if env:
        candidate = Path(env).expanduser()
        if candidate.is_dir():
            candidate = candidate / "adb.exe"
        resolved = _existing_file(candidate)
        if resolved:
            return resolved

    candidates = []
    if scrcpy:
        candidates.append(scrcpy.parent / "adb.exe")
    candidates.extend(
        [
            vendor_dir() / "adb.exe",
            bundle_root() / "vendor" / "scrcpy" / "adb.exe",
            app_root() / "vendor" / "platform-tools" / "adb.exe",
            Path(os.environ.get("LOCALAPPDATA", "")) / "Android" / "Sdk" / "platform-tools" / "adb.exe",
            Path(os.environ.get("USERPROFILE", "")) / "AppData" / "Local" / "Android" / "Sdk" / "platform-tools" / "adb.exe",
        ]
    )
    for candidate in candidates:
        resolved = _existing_file(candidate)
        if resolved:
            return resolved
    on_path = shutil.which("adb")
    return _existing_file(on_path)


def _version_from_folder(path: Path | None) -> str:
    if not path:
        return ""
    version_file = path.parent / "VERSION.txt"
    try:
        return version_file.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


@dataclass
class Components:
    scrcpy: Path | None = None
    adb: Path | None = None
    scrcpy_version: str = ""
    adb_version: str = ""
    errors: list[str] = field(default_factory=list)

    @property
    def ready(self) -> bool:
        return bool(self.scrcpy and self.adb)

    @property
    def missing(self) -> list[str]:
        items = []
        if not self.scrcpy:
            items.append("scrcpy")
        if not self.adb:
            items.append("adb")
        return items

    @property
    def summary(self) -> str:
        if not self.ready:
            return "运行组件缺失"
        version = f"scrcpy {self.scrcpy_version}" if self.scrcpy_version else "scrcpy"
        return f"组件就绪 · {version}"

    def refresh_versions(self) -> None:
        if self.scrcpy and not self.scrcpy_version:
            self.scrcpy_version = _version_from_folder(self.scrcpy)
        if self.scrcpy and not self.scrcpy_version:
            try:
                completed = subprocess.run(
                    [str(self.scrcpy), "--version"],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=8,
                    creationflags=CREATE_NO_WINDOW,
                )
                first = (completed.stdout or completed.stderr or "").splitlines()
                if first:
                    self.scrcpy_version = first[0].replace("scrcpy ", "").strip()
            except (OSError, subprocess.SubprocessError):
                pass
        if self.adb and not self.adb_version:
            try:
                completed = subprocess.run(
                    [str(self.adb), "version"],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=8,
                    creationflags=CREATE_NO_WINDOW,
                )
                lines = (completed.stdout or "").splitlines()
                if len(lines) >= 2:
                    self.adb_version = lines[1].replace("Version", "").strip()
            except (OSError, subprocess.SubprocessError):
                pass

    def diagnostics(self) -> str:
        return "\n".join(
            [
                f"scrcpy: {self.scrcpy or '未找到'} ({self.scrcpy_version or '版本未知'})",
                f"adb:    {self.adb or '未找到'} ({self.adb_version or '版本未知'})",
                f"程序目录: {app_root()}",
                f"组件目录: {vendor_dir()}",
            ]
        )


def discover_components() -> Components:
    components = Components()
    components.scrcpy = _search_scrcpy()
    components.adb = _search_adb(components.scrcpy)
    components.scrcpy_version = _version_from_folder(components.scrcpy)
    if not components.scrcpy:
        components.errors.append(
            "未找到 scrcpy.exe。请确认 vendor/scrcpy 目录完整，或设置 SCRCPY_PATH。"
        )
    if not components.adb:
        components.errors.append(
            "未找到 adb.exe。请确认组件目录完整，或设置 ADB_PATH。"
        )
    return components
