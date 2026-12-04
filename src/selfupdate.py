"""Single-file self update.

The published build is a PyInstaller one-file executable. Updating therefore
only has to replace one file, which is done by a tiny helper process:

1. download the new exe next to the running one (``.new`` suffix);
2. verify size and SHA256 when the release provides them;
3. start ``updater.exe --pid <old> --target <exe> --new <new.exe> --restart``;
4. exit immediately;
5. the helper waits for the old process, swaps the files, restarts the app and
   removes itself.

When the download does not arrive from the official repository, the app falls
back to opening the release page in a browser.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from .paths import APP_VERSION
from .updater import Version

logger = logging.getLogger("android_mirror")

CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0
CREATE_NEW_PROCESS_GROUP = 0x00000200 if os.name == "nt" else 0
USER_AGENT = f"AndroidMirrorFree/{APP_VERSION}"

UPDATE_URL_ENV = "ANDROID_MIRROR_UPDATE_URL"
REPOSITORY_URL = "https://github.com/Ajian920/android-mirror"
API_LATEST_URL = "https://api.github.com/repos/Ajian920/android-mirror/releases/latest"
CHECK_TIMEOUT = 8.0
DOWNLOAD_TIMEOUT = 60.0
MAX_DOWNLOAD_BYTES = 512 * 1024 * 1024
EXE_SUFFIXES = (".exe", ".zip")


@dataclass
class ReleaseInfo:
    tag: str
    version: Version
    name: str
    notes: str
    page_url: str
    exe_url: str = ""
    exe_size: int = 0
    exe_sha256: str = ""


@dataclass
class UpdateCheck:
    state: str              # up_to_date | available | offline
    current: str = APP_VERSION
    release: ReleaseInfo | None = None
    error: str = ""

    @property
    def has_update(self) -> bool:
        return self.state == "available" and self.release is not None


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def current_executable() -> Path:
    return Path(sys.executable).resolve()


def parse_release(payload: object) -> ReleaseInfo | None:
    if not isinstance(payload, dict):
        return None
    tag = str(payload.get("tag_name", "") or "").strip()
    version = Version.parse(tag)
    if version is None:
        return None
    assets = payload.get("assets") if isinstance(payload.get("assets"), list) else []
    body = str(payload.get("body", "") or "")
    manifest = load_manifest()
    if manifest:
        exe_url = str(manifest.get("exe_url", "") or "")
        try:
            exe_size = int(manifest.get("exe_size") or 0)
        except (TypeError, ValueError):
            exe_size = 0
        digest = str(manifest.get("exe_sha256", "") or "").strip().lower()
        page_url = str(manifest.get("page_url", "") or payload.get("html_url", "") or REPOSITORY_URL)
        return ReleaseInfo(
            tag=tag,
            version=version,
            name=str(payload.get("name", "") or tag)[:120],
            notes=body[:2000],
            page_url=page_url[:500],
            exe_url=exe_url[:500],
            exe_size=exe_size,
            exe_sha256=digest[:64] if len(digest) == 64 else "",
        )
    exe_url = ""
    exe_size = 0
    for asset in assets:
        if not isinstance(asset, dict):
            continue
        name = str(asset.get("name", "") or "").lower()
        if not name.endswith(".exe"):
            continue
        url = str(asset.get("browser_download_url", "") or "")
        if not url.startswith("https://"):
            continue
        exe_url = url
        try:
            exe_size = int(asset.get("size") or 0)
        except (TypeError, ValueError):
            exe_size = 0
        break
    digest = ""
    for line in body.splitlines():
        lowered = line.lower()
        if "sha256" in lowered and "exe" in lowered:
            candidate = line.rsplit(":", 1)[-1].strip().strip("`").strip()
            if len(candidate) == 64 and all(ch in "0123456789abcdefABCDEF" for ch in candidate):
                digest = candidate.lower()
                break
    return ReleaseInfo(
        tag=tag,
        version=version,
        name=str(payload.get("name", "") or tag)[:120],
        notes=body[:2000],
        page_url=str(payload.get("html_url", "") or REPOSITORY_URL)[:500],
        exe_url=exe_url[:500],
        exe_size=exe_size,
        exe_sha256=digest,
    )


def release_api_url() -> str:
    override = os.environ.get(UPDATE_URL_ENV, "").strip()
    if not override:
        return API_LATEST_URL
    if override.endswith(".json"):
        return override
    parsed = urllib.parse.urlparse(override)
    parts = [part for part in parsed.path.split("/") if part]
    if len(parts) >= 2 and "github.com" in parsed.netloc:
        return f"https://api.github.com/repos/{parts[0]}/{parts[1]}/releases/latest"
    return override


def _request(url: str, timeout: float) -> urllib.request.Request:
    return urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/vnd.github+json, application/octet-stream;q=0.9",
        },
    )


def check_for_release(url: str | None = None, timeout: float = CHECK_TIMEOUT) -> UpdateCheck:
    target = url or release_api_url()
    if urllib.parse.urlparse(target).scheme not in {"http", "https"}:
        return UpdateCheck(state="offline", error="更新地址无效")
    try:
        with urllib.request.urlopen(_request(target, timeout), timeout=timeout) as response:  # noqa: S310
            data = response.read(256 * 1024)
        payload = json.loads(data.decode("utf-8", errors="replace"))
    except (urllib.error.URLError, OSError, ValueError, json.JSONDecodeError) as exc:
        logger.info("检查更新失败（不影响使用）：%s", exc)
        return UpdateCheck(state="offline", error=str(exc))
    release = parse_release(payload)
    if release is None:
        return UpdateCheck(state="offline", error="无法解析版本信息")
    current = Version.parse(APP_VERSION)
    if current is not None and current < release.version:
        return UpdateCheck(state="available", release=release)
    return UpdateCheck(state="up_to_date", release=release)


def check_async(callback, url: str | None = None) -> None:
    import threading

    def work() -> None:
        try:
            callback(check_for_release(url))
        except Exception as exc:  # noqa: BLE001
            logger.debug("更新检查线程异常：%s", exc)

    threading.Thread(target=work, name="update-check", daemon=True).start()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download_exe(
    release: ReleaseInfo,
    target_dir: Path,
    on_progress=None,
    timeout: float = DOWNLOAD_TIMEOUT,
) -> Path:
    if not release.exe_url:
        raise ValueError("该版本没有提供 exe 下载")
    target_dir.mkdir(parents=True, exist_ok=True)
    destination = target_dir / f"AndroidMirror-{release.version}.exe"
    temporary = destination.with_suffix(".part")
    digest = hashlib.sha256()
    received = 0
    with urllib.request.urlopen(_request(release.exe_url, timeout), timeout=timeout) as response, open(  # noqa: S310
        temporary, "wb"
    ) as handle:
        total = release.exe_size or int(response.headers.get("Content-Length") or 0)
        while True:
            chunk = response.read(256 * 1024)
            if not chunk:
                break
            received += len(chunk)
            if received > MAX_DOWNLOAD_BYTES:
                temporary.unlink(missing_ok=True)
                raise ValueError("下载内容过大")
            digest.update(chunk)
            handle.write(chunk)
            if on_progress:
                on_progress(received, total)
    if received == 0:
        temporary.unlink(missing_ok=True)
        raise ValueError("下载内容为空")
    if release.exe_sha256 and digest.hexdigest().lower() != release.exe_sha256:
        temporary.unlink(missing_ok=True)
        raise ValueError("文件校验失败，已删除下载内容")
    temporary.replace(destination)
    logger.info("新版本已下载：%s（%d 字节）", destination, received)
    return destination


def updater_arguments(updater: Path, target: Path, new_file: Path) -> list[str]:
    return [
        str(updater),
        "--pid",
        str(os.getpid()),
        "--target",
        str(target),
        "--new",
        str(new_file),
        "--restart",
    ]


def launch_updater(updater: Path, target: Path, new_file: Path) -> subprocess.Popen:
    return subprocess.Popen(
        updater_arguments(updater, target, new_file),
        cwd=str(updater.parent),
        close_fds=True,
        creationflags=CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP,
    )


def wait_for_exit(pid: int, timeout: float = 30.0) -> bool:
    """Wait until the process is gone (``os.kill(pid, 0)`` is not a probe on Windows)."""
    if pid <= 0:
        return True
    started = time.time()
    if os.name == "nt":
        import ctypes

        synchronize = 0x00100000
        query_limited = 0x1000
        kernel32 = ctypes.windll.kernel32
        kernel32.OpenProcess.argtypes = [ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
        kernel32.OpenProcess.restype = ctypes.c_void_p
        kernel32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        kernel32.WaitForSingleObject.restype = ctypes.c_ulong
        kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
        handle = kernel32.OpenProcess(synchronize | query_limited, False, int(pid))
        if not handle:
            return True
        try:
            result = kernel32.WaitForSingleObject(handle, int(max(0.0, timeout) * 1000))
            if result == 0:
                return True
        finally:
            kernel32.CloseHandle(handle)
            try:
                _write_status(f"wait_for_exit: pid {pid} still running after {time.time() - started:.1f}s")
            except Exception:  # noqa: BLE001
                pass
    deadline = time.time() + max(0.0, timeout - (time.time() - started))
    while time.time() < deadline:
        try:
            os.kill(pid, 0)
        except OSError:
            return True
        except PermissionError:
            pass
        time.sleep(0.25)
    return False


def replace_executable(
    target: Path, new_file: Path, retries: int = 90, delay: float = 0.34
) -> None:
    """Swap the running executable. Retries while the old file is still locked."""
    backup = target.with_suffix(".old")
    last_error: Exception | None = None
    try:
        if backup.exists():
            backup.unlink()
    except OSError:
        pass
    for _attempt in range(max(1, retries)):
        try:
            if target.exists():
                target.rename(backup)
            shutil.copy2(new_file, target)
            try:
                backup.unlink(missing_ok=True)
            except OSError:
                _schedule_delete_on_reboot([backup])
            return
        except OSError as exc:
            last_error = exc
            time.sleep(delay)
    raise RuntimeError(f"更新失败：{last_error}")


def _schedule_delete_on_reboot(paths: list[Path]) -> None:
    """Ask Windows to remove leftovers on the next boot (MOVEFILE_DELAY_UNTIL_REBOOT)."""
    if os.name != "nt":
        return
    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32
        for path in paths:
            kernel32.MoveFileExW(str(path), None, 0x4)
    except Exception:  # noqa: BLE001
        pass


def load_manifest(path: Path | None = None) -> dict:
    """Read the ``update.json`` manifest placed next to the executable."""
    if path is None:
        path = current_executable().with_name("update.json")
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return payload if isinstance(payload, dict) else {}


def _write_status(line: str) -> None:
    """Log to the update log file (the helper has no console when frozen)."""
    try:
        log_path = Path(os.environ.get("APPDATA", str(Path.home()))) / "AndroidMirror" / "logs"
        log_path.mkdir(parents=True, exist_ok=True)
        with open(log_path / "updater.log", "a", encoding="utf-8") as handle:
            handle.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {line}\n")
    except OSError:
        pass


def _is_interactive() -> bool:
    """True when the helper may show dialogs (skipped during tests/automation)."""
    return os.environ.get("ANDROID_MIRROR_NO_DIALOG") != "1"


def _show_message(text: str) -> None:
    """Show a small MessageBox when running as a windowed executable."""
    if not _is_interactive():
        _write_status(text.replace("\n", " | "))
        return
    if os.name != "nt":
        return
    try:
        import ctypes

        ctypes.windll.user32.MessageBoxW(0, text, "安卓投屏 Free 更新工具", 0x40)
    except Exception:  # noqa: BLE001
        pass


def updater_main(argv: list[str]) -> int:
    """Entry point used by the bundled ``updater.exe`` helper.

    The helper is a windowed executable, so it must never touch ``sys.stdout``:
    when started without arguments it shows a short explanation instead.
    """
    if not argv:
        _show_message(
            "这是自动更新助手，不需要手动打开。\n\n"
            "请双击 AndroidMirror.exe 运行主程序；\n"
            "程序检查到新版本后会自动调用本文件完成替换。"
        )
        return 0

    parser = _build_updater_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit:
        return 2

    target = Path(args.target)
    new_file = Path(args.new)
    _write_status(f"updater start: pid={args.pid} target={target} new={new_file}")
    if args.pid:
        wait_for_exit(args.pid, timeout=60)
    try:
        replace_executable(target, new_file)
    except Exception as exc:  # noqa: BLE001
        _write_status(f"replace failed: {exc}")
        _show_message(f"更新失败：{exc}\n\n请从网盘手动下载最新版本。")
        return 1
    _write_status("replace ok")
    try:
        new_file.unlink(missing_ok=True)
    except OSError:
        pass
    if args.restart and target.exists():
        try:
            subprocess.Popen(
                [str(target)],
                cwd=str(target.parent),
                close_fds=True,
                creationflags=CREATE_NEW_PROCESS_GROUP,
            )
            _write_status("restarted app")
        except OSError as exc:
            _write_status(f"restart failed: {exc}")
    return 0


def _build_updater_parser():
    import argparse

    parser = argparse.ArgumentParser(
        prog="updater.exe",
        description="Android Mirror Free updater helper (called automatically)",
        add_help=False,
    )
    parser.add_argument("--pid", type=int, default=0)
    parser.add_argument("--target", required=True)
    parser.add_argument("--new", required=True)
    parser.add_argument("--restart", action="store_true")
    return parser


def is_supported_executable(path: Path) -> bool:
    return path.name.lower().endswith(".exe")
