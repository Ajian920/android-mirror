"""Mandatory update support.

The application is a local Windows tool, so checks are best effort:

* A single JSON file (``update.json``) published on an HTTPS host (GitHub
  Releases works and is free) declares the newest version and the oldest
  version that may still be used.
* Versions older than ``min_supported`` are blocked: the user must download the
  new release before casting again.
* Any network / parsing problem fails **open**: the app keeps working so that
  offline users or an unreachable host can never brick the software.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

from .paths import APP_VERSION

logger = logging.getLogger("android_mirror")

# Main switch. Points at the copy published with the latest GitHub Release.
# A fork only has to edit this one line, or set ``ANDROID_MIRROR_UPDATE_URL``.
UPDATE_MANIFEST_URL = (
    "https://github.com/Ajian920/android-mirror/releases/latest/download/update.json"
)
UPDATE_URL_ENV = "ANDROID_MIRROR_UPDATE_URL"
UPDATE_OFFLINE_ENV = "ANDROID_MIRROR_UPDATE_OFFLINE"

USER_AGENT = f"AndroidMirrorFree/{APP_VERSION} (+Windows)"
MAX_MANIFEST_BYTES = 256 * 1024
MAX_DOWNLOAD_BYTES = 512 * 1024 * 1024
SEVERITIES = ("normal", "important", "mandatory")


def manifest_url() -> str:
    import os

    override = os.environ.get(UPDATE_URL_ENV, "").strip()
    return override or UPDATE_MANIFEST_URL


def offline_mode_requested() -> bool:
    """Escape hatch for air-gapped machines: ``ANDROID_MIRROR_UPDATE_OFFLINE=1``."""
    import os

    return os.environ.get(UPDATE_OFFLINE_ENV, "").strip().lower() in {"1", "true", "yes", "on"}


_VERSION_RE = re.compile(r"^v?(\d+(?:\.\d+){0,3})(?:-([0-9A-Za-z.-]+))?$")


@dataclass(frozen=True)
class Version:
    numbers: tuple[int, ...]
    prerelease: str = ""

    @classmethod
    def parse(cls, raw: str) -> "Version | None":
        text = str(raw or "").strip()
        match = _VERSION_RE.match(text)
        if not match:
            return None
        parts = [int(part) for part in match.group(1).split(".")]
        while len(parts) < 3:
            parts.append(0)
        return cls(tuple(parts[:4]), (match.group(2) or "").lower())

    def __str__(self) -> str:
        return ".".join(str(part) for part in self.numbers[:3])

    def __lt__(self, other: "Version") -> bool:
        if self.numbers != other.numbers:
            return self.numbers < other.numbers
        # A release ranks above its release candidates.
        if self.prerelease == other.prerelease:
            return False
        if not self.prerelease:
            return False
        if not other.prerelease:
            return True
        return self.prerelease < other.prerelease

    def __ge__(self, other: "Version") -> bool:
        return not self < other


@dataclass
class Manifest:
    latest: Version
    min_supported: Version
    title: str
    notes: str
    severity: str
    download_url: str
    release_url: str
    zip_url: str
    sha256: str

    @classmethod
    def from_json(cls, payload: object) -> "Manifest | None":
        if not isinstance(payload, dict):
            return None
        latest = Version.parse(str(payload.get("latest", "")))
        if latest is None:
            return None
        min_supported = Version.parse(str(payload.get("min_supported", ""))) or latest
        if latest < min_supported:
            latest = min_supported
        severity = str(payload.get("severity", "normal")).strip().lower()
        if severity not in SEVERITIES:
            severity = "normal"
        return cls(
            latest=latest,
            min_supported=min_supported,
            title=str(payload.get("title", "") or "")[:120],
            notes=str(payload.get("notes", "") or "")[:2000],
            severity=severity,
            download_url=str(payload.get("download_url", "") or "")[:500],
            release_url=str(payload.get("release_url", "") or "")[:500],
            zip_url=str(payload.get("zip_url", "") or "")[:500],
            sha256=str(payload.get("sha256", "") or "").strip().lower()[:64],
        )


@dataclass
class UpdateStatus:
    """Result of one update check.

    ``state`` is one of:

    * ``up_to_date``  – running the newest version
    * ``available``   – newer version exists but this one still works
    * ``blocked``     – below ``min_supported``: must update to keep using the app
    * ``offline``     – check skipped or failed; the app keeps working
    """

    state: str
    current: str
    latest: str = ""
    min_supported: str = ""
    title: str = ""
    notes: str = ""
    severity: str = "normal"
    download_url: str = ""
    release_url: str = ""
    zip_url: str = ""
    sha256: str = ""
    error: str = ""
    checked_at: float = field(default_factory=time.time)

    @property
    def blocked(self) -> bool:
        return self.state == "blocked"

    @property
    def has_update(self) -> bool:
        return self.state in {"available", "blocked"}


def evaluate_manifest(
    manifest: Manifest, current_version: str = APP_VERSION
) -> UpdateStatus:
    current = Version.parse(current_version)
    if current is None:
        return UpdateStatus(state="offline", current=current_version, error="当前版本号无法解析")
    if current < manifest.min_supported:
        state = "blocked"
    elif current < manifest.latest:
        state = "available"
    else:
        state = "up_to_date"
    return UpdateStatus(
        state=state,
        current=str(current),
        latest=str(manifest.latest),
        min_supported=str(manifest.min_supported),
        title=manifest.title,
        notes=manifest.notes,
        severity=manifest.severity,
        download_url=manifest.download_url,
        release_url=manifest.release_url,
        zip_url=manifest.zip_url,
        sha256=manifest.sha256,
    )


def is_allowed_url(url: str) -> bool:
    parsed = urllib.parse.urlparse(url or "")
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def _open_url(url: str, timeout: float):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    return urllib.request.urlopen(request, timeout=timeout)  # noqa: S310 - scheme checked by caller


def fetch_manifest(url: str | None = None, timeout: float = 6.0) -> Manifest:
    target = url or manifest_url()
    if not is_allowed_url(target):
        raise ValueError("更新地址未配置或不是 http(s) 链接")
    with _open_url(target, timeout) as response:
        data = response.read(MAX_MANIFEST_BYTES + 1)
    if len(data) > MAX_MANIFEST_BYTES:
        raise ValueError("更新文件过大")
    payload = json.loads(data.decode("utf-8", errors="replace"))
    manifest = Manifest.from_json(payload)
    if manifest is None:
        raise ValueError("更新文件格式不正确（缺少 latest 字段）")
    return manifest


def check_for_updates(url: str | None = None, timeout: float = 6.0) -> UpdateStatus:
    if offline_mode_requested():
        return UpdateStatus(state="offline", current=APP_VERSION, error="已通过环境变量关闭联网检查")
    try:
        manifest = fetch_manifest(url, timeout=timeout)
    except (urllib.error.URLError, OSError, ValueError, json.JSONDecodeError) as exc:
        logger.info("检查更新失败（不影响使用）：%s", exc)
        return UpdateStatus(state="offline", current=APP_VERSION, error=str(exc))
    status = evaluate_manifest(manifest)
    if status.blocked:
        logger.warning(
            "当前版本 %s 低于最低可用版本 %s，必须更新后才能继续投屏",
            status.current,
            status.min_supported,
        )
    elif status.state == "available":
        logger.info("发现新版本 %s（当前 %s）", status.latest, status.current)
    return status


def check_for_updates_async(callback, url: str | None = None, timeout: float = 6.0) -> None:
    def work() -> None:
        try:
            callback(check_for_updates(url, timeout))
        except Exception as exc:  # noqa: BLE001 - never let a check crash the app
            logger.debug("更新检查线程异常：%s", exc)

    threading.Thread(target=work, name="update-check", daemon=True).start()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download_release(
    status: UpdateStatus,
    target_dir: Path,
    on_progress=None,
    timeout: float = 30.0,
) -> Path:
    """Download the release zip and verify its SHA256 when the manifest has one."""
    url = status.zip_url or status.download_url
    if not is_allowed_url(url):
        raise ValueError("没有可下载的更新地址")
    target_dir.mkdir(parents=True, exist_ok=True)
    name = Path(urllib.parse.urlparse(url).path).name or f"AndroidMirror-{status.latest}.zip"
    destination = target_dir / name
    temporary = destination.with_suffix(destination.suffix + ".part")
    received = 0
    digest = hashlib.sha256()
    with _open_url(url, timeout) as response, open(temporary, "wb") as handle:
        total = int(response.headers.get("Content-Length") or 0)
        while True:
            chunk = response.read(256 * 1024)
            if not chunk:
                break
            received += len(chunk)
            if received > MAX_DOWNLOAD_BYTES:
                handle.close()
                temporary.unlink(missing_ok=True)
                raise ValueError("更新包超过大小限制")
            digest.update(chunk)
            handle.write(chunk)
            if on_progress:
                on_progress(received, total)
    if status.sha256 and digest.hexdigest().lower() != status.sha256:
        temporary.unlink(missing_ok=True)
        raise ValueError("SHA256 校验失败，下载文件可能不完整")
    temporary.replace(destination)
    logger.info("更新包已下载：%s（%d 字节）", destination, received)
    return destination
