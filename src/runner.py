"""scrcpy process management, including concurrent multi-device sessions."""

from __future__ import annotations

import logging
import os
import re
import subprocess
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable, Iterable

CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0
WM_CLOSE = 0x0010
logger = logging.getLogger("android_mirror")

_UNSAFE_FILENAME = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


@dataclass
class LaunchConfig:
    serial: str
    label: str
    resolution: str = "1280"
    bitrate: str = "4M"
    fps: int = 15
    codec: str = "h264"
    video_source: str = "display"
    camera_facing: str = "back"
    audio: bool = False
    always_on_top: bool = False
    fullscreen: bool = False
    screen_off: bool = False
    record: bool = False
    record_dir: str = ""
    record_limit: int = 0
    window_title: str = ""
    window_position: tuple[int, int] | None = None
    record_path: Path | None = None
    adb_path: str = ""


@dataclass
class Session:
    serial: str
    label: str
    process: subprocess.Popen
    record_path: Path | None = None
    window_title: str = ""
    started_at: float = field(default_factory=time.time)
    stopping: bool = False
    command: list[str] = field(default_factory=list)
    log_tail: list[str] = field(default_factory=list)
    _finished: bool = False

    @property
    def pid(self) -> int:
        return int(self.process.pid)


def _request_window_close(title: str) -> bool:
    """Ask a scrcpy window to close so MP4 recordings are finalized."""
    if os.name != "nt" or not title:
        return False
    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
        user32.FindWindowW.restype = wintypes.HWND
        user32.PostMessageW.argtypes = [
            wintypes.HWND,
            wintypes.UINT,
            wintypes.WPARAM,
            wintypes.LPARAM,
        ]
        user32.PostMessageW.restype = wintypes.BOOL
        hwnd = user32.FindWindowW(None, title)
        if not hwnd:
            return False
        return bool(user32.PostMessageW(hwnd, WM_CLOSE, 0, 0))
    except Exception:  # noqa: BLE001 - fall back to terminate
        return False


def safe_filename(name: str, fallback: str = "device") -> str:
    cleaned = _UNSAFE_FILENAME.sub("_", (name or "").strip())
    cleaned = re.sub(r"\s+", "_", cleaned).strip("._ ")
    return (cleaned or fallback)[:48]


def make_record_path(directory: str | Path, label: str, serial: str) -> Path:
    folder = Path(directory).expanduser().resolve()
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    if serial.startswith("emulator-"):
        tag = "emu" + safe_filename(serial.split("-", 1)[-1], "dev")
    elif ":" in serial:
        tag = safe_filename(serial.rsplit(":", 1)[0].replace(".", "_"), "net")
    else:
        tag = safe_filename(serial, "dev")[-8:]
    filename = f"{safe_filename(label)}_{stamp}_{tag}.mp4"
    candidate = folder / filename
    counter = 2
    while candidate.exists():
        candidate = folder / f"{safe_filename(label)}_{stamp}_{tag}_{counter}.mp4"
        counter += 1
    return candidate


def build_scrcpy_command(scrcpy_path: str | Path, config: LaunchConfig) -> list[str]:
    """Build an argument vector (no shell involved)."""
    command = [
        str(scrcpy_path),
        "-s",
        config.serial,
        f"--window-title={config.window_title or f'安卓投屏 · {config.label}'}",
    ]
    resolution = str(config.resolution or "").strip()
    if resolution and resolution.lower() != "native":
        try:
            max_size = int(resolution)
        except ValueError:
            max_size = 0
        if max_size > 0:
            command.append(f"--max-size={max_size}")

    if config.bitrate:
        command.append(f"--video-bit-rate={config.bitrate}")
    if config.fps and int(config.fps) > 0:
        if config.video_source == "camera":
            command.append(f"--camera-fps={int(config.fps)}")
        else:
            command.append(f"--max-fps={int(config.fps)}")
    if config.video_source == "camera":
        command.extend(
            [
                "--video-source=camera",
                f"--camera-facing={config.camera_facing}",
            ]
        )
    if str(config.codec).lower() in {"h265", "hevc"}:
        command.append("--video-codec=h265")
    if config.audio:
        command.extend(["--audio-source=output"])
    else:
        command.append("--no-audio")
    if config.always_on_top:
        command.append("--always-on-top")
    if config.fullscreen:
        command.append("--fullscreen")
    if config.screen_off:
        command.append("--turn-screen-off")
    if config.window_position:
        x, y = config.window_position
        command.extend([f"--window-x={int(x)}", f"--window-y={int(y)}"])
    if config.record and config.record_path:
        command.extend(
            [
                f"--record={config.record_path}",
                "--record-format=mp4",
            ]
        )
        if config.record_limit and int(config.record_limit) > 0:
            command.append(f"--time-limit={int(config.record_limit)}")
    return command


class ScrcpyRunner:
    """Owns all scrcpy child processes and their log readers."""

    def __init__(
        self,
        scrcpy_path: str | Path,
        *,
        on_session_end: Callable[[Session, int, bool], None] | None = None,
        logger_: logging.Logger | None = None,
    ) -> None:
        self.scrcpy_path = Path(scrcpy_path)
        self.on_session_end = on_session_end
        self.log = logger_ or logger
        self._sessions: dict[str, Session] = {}
        self._lock = threading.RLock()
        self._closing = False

    def active(self) -> list[Session]:
        with self._lock:
            return list(self._sessions.values())

    def active_serials(self) -> set[str]:
        with self._lock:
            return set(self._sessions.keys())

    def get(self, serial: str) -> Session | None:
        with self._lock:
            return self._sessions.get(serial)

    def wait_ready(self, serial: str, timeout: float = 8.0) -> bool:
        """Wait until scrcpy reports that the device stream is available.

        Watching for the first log line avoids the burst of simultaneous
        ``adb push/forward`` calls and server launches that makes the ADB
        server flaky when many devices start at once.
        """
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            session = self.get(serial)
            if session is None or session._finished:
                return False
            if any(
                "device:" in line
                or "window" in line.lower()
                or "renderer" in line.lower()
                or "texture" in line.lower()
                for line in list(session.log_tail)
            ):
                return True
            if session.process.poll() is not None:
                return False
            time.sleep(0.08)
        return self.get(serial) is not None

    def diagnose_session(self, session: Session) -> list[str]:
        """Return adb state details for a session that exited early."""
        if not session.adb_path:
            return []
        lines: list[str] = []
        for args in (["devices", "-l"], ["forward", "--list"]):
            try:
                completed = subprocess.run(
                    [session.adb_path, *args],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=6,
                    creationflags=CREATE_NO_WINDOW,
                )
                output = (completed.stdout or completed.stderr or "").strip()
                if args[0] == "devices":
                    relevant = [
                        line
                        for line in output.splitlines()
                        if session.serial in line
                    ]
                    output = "\n".join(relevant) or "该地址不在 adb 设备列表中"
                lines.append(f"adb {' '.join(args)}:\n{output}")
            except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
                lines.append(f"adb {' '.join(args)}: {exc}")
        return lines

    def start(self, config: LaunchConfig) -> Session:
        with self._lock:
            if self._closing:
                raise RuntimeError("程序正在退出")
            existing = self._sessions.get(config.serial)
            if existing and existing.process.poll() is None:
                raise RuntimeError("该设备已经在投屏中")
            if config.record and not config.record_path:
                config.record_path = make_record_path(
                    config.record_dir, config.label, config.serial
                )
            elif config.record_path:
                config.record_path = Path(config.record_path).expanduser().resolve()
            window_title = config.window_title or f"安卓投屏 · {config.label}"
            active_titles = {item.window_title for item in self._sessions.values()}
            if window_title in active_titles:
                suffix = 2
                while f"{window_title} ({suffix})" in active_titles:
                    suffix += 1
                window_title = f"{window_title} ({suffix})"
            config.window_title = window_title
            command = build_scrcpy_command(self.scrcpy_path, config)
            try:
                process = subprocess.Popen(
                    command,
                    cwd=str(self.scrcpy_path.parent),
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    stdin=subprocess.DEVNULL,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    bufsize=1,
                    creationflags=CREATE_NO_WINDOW,
                )
            except (OSError, ValueError) as exc:
                raise RuntimeError(f"无法启动 scrcpy：{exc}") from exc
            session = Session(
                serial=config.serial,
                label=config.label,
                process=process,
                record_path=config.record_path,
                window_title=window_title,
                command=command,
            )
            session.adb_path = config.adb_path
            self._sessions[config.serial] = session
            self.log.info(
                "▶ 正在打开投屏窗口：%s（PID %s）%s",
                config.label,
                process.pid,
                f" · 录制到 {config.record_path.name}" if config.record_path else "",
            )
            self.log.debug("scrcpy 命令：%s", subprocess.list2cmdline(command))
            threading.Thread(
                target=self._reader_loop,
                args=(session,),
                name=f"scrcpy-log-{safe_filename(config.serial)}",
                daemon=True,
            ).start()
            return session

    def _reader_loop(self, session: Session) -> None:
        process = session.process
        stream = process.stdout
        if stream:
            try:
                for raw_line in iter(stream.readline, ""):
                    line = raw_line.strip()
                    if not line:
                        continue
                    session.log_tail.append(line)
                    if len(session.log_tail) > 40:
                        del session.log_tail[:20]
                    lowered = line.lower()
                    if any(word in lowered for word in ("error", "failed", "exception")):
                        self.log.warning("[%s] %s", session.label, line)
                    elif line.startswith(("INFO:", "DEBUG:")):
                        self.log.info("[%s] %s", session.label, line)
                    else:
                        self.log.info("[%s] %s", session.label, line)
            except (OSError, ValueError):
                pass
            finally:
                try:
                    stream.close()
                except OSError:
                    pass
        try:
            code = process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            code = -1
        self._finish(session, code)

    def _finish(self, session: Session, code: int) -> None:
        with self._lock:
            if session._finished:
                return
            session._finished = True
            current = self._sessions.get(session.serial)
            if current is session:
                self._sessions.pop(session.serial, None)
        intentional = session.stopping or code == 0
        if intentional:
            self.log.info("已结束投屏：%s", session.label)
        else:
            self.log.warning("投屏进程退出：%s（退出码 %s）", session.label, code)
            tail = [line for line in session.log_tail[-8:] if line.strip()]
            for line in tail:
                self.log.warning("  [%s] %s", session.label, line)
            for detail in self.diagnose_session(session):
                for line in detail.splitlines():
                    self.log.warning("  [诊断] %s", line)
        if session.record_path and session.record_path.exists():
            self.log.info("录像已保存：%s", session.record_path)
        if self.on_session_end:
            try:
                self.on_session_end(session, code, session.stopping)
            except Exception:  # noqa: BLE001 - callbacks must not kill the reader
                self.log.exception("处理投屏结束回调时出错")

    def stop(self, serial: str) -> bool:
        with self._lock:
            session = self._sessions.get(serial)
        if not session:
            return False
        session.stopping = True
        if session.process.poll() is not None:
            return True
        self.log.info("正在停止投屏：%s", session.label)
        graceful = _request_window_close(session.window_title)
        if graceful:
            self.log.info("已请求关闭投屏窗口，等待录制文件写入完成...")
        else:
            try:
                session.process.terminate()
            except OSError:
                pass
        threading.Thread(
            target=self._force_kill_after,
            args=(session,),
            name=f"scrcpy-stop-{safe_filename(serial)}",
            daemon=True,
        ).start()
        return True

    def _force_kill_after(self, session: Session) -> None:
        try:
            session.process.wait(timeout=6)
        except subprocess.TimeoutExpired:
            try:
                session.process.kill()
            except OSError:
                pass

    def stop_all(self) -> int:
        with self._lock:
            serials = list(self._sessions.keys())
        for serial in serials:
            self.stop(serial)
        return len(serials)

    def tile_windows(self) -> int:
        """Arrange active scrcpy windows in a grid on the primary work area."""
        if os.name != "nt":
            return 0
        with self._lock:
            sessions = list(self._sessions.values())
        if not sessions:
            return 0
        try:
            import ctypes
            from ctypes import wintypes
            import math

            user32 = ctypes.windll.user32
            user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
            user32.FindWindowW.restype = wintypes.HWND
            user32.MoveWindow.argtypes = [
                wintypes.HWND,
                ctypes.c_int,
                ctypes.c_int,
                ctypes.c_int,
                ctypes.c_int,
                wintypes.BOOL,
            ]
            user32.SystemParametersInfoW.argtypes = [
                wintypes.UINT,
                wintypes.UINT,
                ctypes.c_void_p,
                wintypes.UINT,
            ]
            work = wintypes.RECT()
            user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(work), 0)
            left, top = work.left, work.top
            width = max(320, work.right - work.left)
            height = max(240, work.bottom - work.top)
            columns = max(1, math.ceil(math.sqrt(len(sessions))))
            rows = max(1, math.ceil(len(sessions) / columns))
            cell_w = width // columns
            cell_h = height // rows
            moved = 0
            for index, session in enumerate(sessions):
                hwnd = user32.FindWindowW(None, session.window_title)
                if not hwnd:
                    continue
                column = index % columns
                row = index // columns
                user32.MoveWindow(
                    hwnd,
                    left + column * cell_w,
                    top + row * cell_h,
                    cell_w,
                    cell_h,
                    True,
                )
                moved += 1
            self.log.info("已平铺 %d 个投屏窗口", moved)
            return moved
        except Exception as exc:  # noqa: BLE001
            self.log.warning("平铺投屏窗口失败：%s", exc)
            return 0

    def shutdown(self) -> None:
        self._closing = True
        with self._lock:
            sessions = list(self._sessions.values())
        for session in sessions:
            session.stopping = True
            if session.process.poll() is not None:
                continue
            if not _request_window_close(session.window_title):
                try:
                    session.process.terminate()
                except OSError:
                    pass
        deadline = time.time() + 4.0
        for session in sessions:
            remaining = max(0.0, deadline - time.time())
            try:
                session.process.wait(timeout=remaining)
            except (subprocess.TimeoutExpired, OSError):
                try:
                    session.process.terminate()
                except OSError:
                    pass
        time.sleep(0.2)
        for session in sessions:
            try:
                if session.process.poll() is None:
                    session.process.kill()
            except OSError:
                pass
