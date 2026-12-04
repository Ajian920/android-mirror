"""Thin, defensive wrapper around the Android Debug Bridge executable."""

from __future__ import annotations

import base64
import os
import re
import shlex
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Sequence

from .devices import normalize_address

CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0
_IP_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
_INET_RE = re.compile(r"\binet\s+(?:addr:)?((?:\d{1,3}\.){3}\d{1,3})")
_PROP_RE = re.compile(r"^\[([^\]]+)\]:\s*\[(.*)\]\s*$")


@dataclass
class CommandResult:
    ok: bool
    output: str = ""
    error: str = ""
    code: int = 0
    timed_out: bool = False

    @property
    def text(self) -> str:
        return (self.output + ("\n" if self.output and self.error else "") + self.error).strip()


@dataclass
class AdbDevice:
    serial: str
    state: str
    fields: dict[str, str] = field(default_factory=dict)

    @property
    def online(self) -> bool:
        return self.state == "device"

    @property
    def model(self) -> str:
        return self.fields.get("model", "") or self.serial

    @property
    def wireless(self) -> bool:
        return ":" in self.serial and not self.serial.startswith("emulator-")


@dataclass
class MdnsService:
    name: str
    service_type: str
    address: str

    @property
    def is_pairing(self) -> bool:
        return "pairing" in self.service_type.lower()

    @property
    def is_connect(self) -> bool:
        return "connect" in self.service_type.lower()


def parse_mdns_services(output: str) -> list[MdnsService]:
    """Parse ``adb mdns services`` output."""
    services: list[MdnsService] = []
    for raw_line in (output or "").splitlines():
        line = raw_line.strip()
        if not line or line.lower().startswith(("list of", "error", "adb ")):
            continue
        parts = line.split()
        if len(parts) < 3:
            continue
        name, service_type, address = parts[0], parts[1], parts[-1]
        if ":" not in address:
            continue
        if "_adb-tls" not in service_type and "adb" not in name.lower():
            continue
        services.append(MdnsService(name=name, service_type=service_type, address=address))
    return services


def parse_devices(output: str) -> list[AdbDevice]:
    """Parse ``adb devices -l`` output across adb versions."""
    devices: list[AdbDevice] = []
    for raw_line in (output or "").splitlines():
        line = raw_line.strip().replace("\t", " ")
        if not line:
            continue
        lowered = line.lower()
        if (
            lowered.startswith("list of devices")
            or lowered.startswith("adb server")
            or lowered.startswith("* daemon")
            or lowered.startswith("daemon ")
            or lowered.startswith("cannot connect")
            or lowered.startswith("error:")
        ):
            continue
        parts = line.split()
        if len(parts) < 2:
            continue
        serial, state = parts[0], parts[1]
        fields: dict[str, str] = {}
        if lowered[line.find(serial) :].startswith(serial.lower() + " no permissions") or (
            state == "no" and "permissions" in lowered
        ):
            state = "no permissions"
        else:
            for token in parts[2:]:
                if ":" in token:
                    key, value = token.split(":", 1)
                    if key:
                        fields[key] = value
        devices.append(AdbDevice(serial=serial, state=state, fields=fields))
    return devices


def _first_line(text: str) -> str:
    for line in (text or "").splitlines():
        cleaned = line.strip()
        if cleaned:
            return cleaned
    return ""


class AdbClient:
    def __init__(self, adb_path: Path | str, log=None) -> None:
        self.adb_path = Path(adb_path)
        self._log = log or (lambda *args, **kwargs: None)

    # ---------------------------------------------------------------- process
    def _run(
        self,
        args: Sequence[str],
        *,
        timeout: float = 15.0,
        serial: str | None = None,
    ) -> CommandResult:
        command = [str(self.adb_path)]
        if serial:
            command.extend(["-s", serial])
        command.extend(str(arg) for arg in args)
        try:
            completed = subprocess.run(
                command,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                creationflags=CREATE_NO_WINDOW,
            )
        except subprocess.TimeoutExpired:
            return CommandResult(False, error="ADB 命令超时", timed_out=True)
        except (OSError, ValueError) as exc:
            return CommandResult(False, error=f"无法运行 ADB：{exc}")
        return CommandResult(
            ok=completed.returncode == 0,
            output=(completed.stdout or "").strip(),
            error=(completed.stderr or "").strip(),
            code=completed.returncode,
        )

    def version(self) -> str:
        result = self._run(["version"], timeout=8)
        lines = [line.strip() for line in result.text.splitlines() if line.strip()]
        if len(lines) >= 2 and lines[1].lower().startswith("version"):
            return lines[1]
        return _first_line(result.text) or "未知"

    def start_server(self) -> bool:
        result = self._run(["start-server"], timeout=20)
        if not result.ok:
            self._log(f"ADB 服务启动失败：{result.text}", level="error")
            return False
        return True

    def devices(self) -> tuple[list[AdbDevice], str]:
        result = self._run(["devices", "-l"], timeout=18)
        text = result.text
        if not result.ok and not text:
            return [], result.error or "adb devices 失败"
        devices = parse_devices(text)
        # In the rare case where adb wrote a transient daemon message only,
        # retry once after the server has had a moment to settle.
        if not devices and any(
            marker in text.lower()
            for marker in ("* daemon", "starting", "adb server version")
        ):
            time.sleep(0.7)
            retry = self._run(["devices", "-l"], timeout=18)
            devices = parse_devices(retry.text)
            text = retry.text
        return devices, "" if devices or result.ok else result.error

    # ------------------------------------------------------------- connection
    def connect(
        self, raw_address: str, default_port: int = 5555, *, timeout: float = 15.0
    ) -> tuple[bool, str]:
        try:
            address = normalize_address(raw_address, default_port)
        except ValueError as exc:
            return False, str(exc)
        result = self._run(["connect", address], timeout=timeout)
        text = " ".join(result.text.split())
        lowered = text.lower()
        if "connected to" in lowered and "failed" not in lowered:
            return True, text or f"已连接 {address}"
        if "already connected" in lowered:
            return True, text or f"已连接 {address}"
        if not text:
            return bool(result.ok), f"adb connect 返回码 {result.code}"
        return False, text

    def disconnect(self, address: str | None = None) -> tuple[bool, str]:
        args = ["disconnect"]
        if address:
            args.append(address)
        result = self._run(args, timeout=12)
        text = " ".join(result.text.split())
        lowered = text.lower()
        if "disconnected" in lowered or "no devices" in lowered:
            return True, text or "已断开"
        return bool(result.ok), text or "断开命令已发送"

    def mdns_services(self) -> tuple[list[MdnsService], str]:
        result = self._run(["mdns", "services"], timeout=8)
        services = parse_mdns_services(result.text)
        if result.ok:
            return services, ""
        return services, result.error or result.text

    def pair(self, address: str, code: str) -> tuple[bool, str]:
        try:
            normalized = normalize_address(address)
        except ValueError as exc:
            return False, str(exc)
        code = (code or "").strip()
        if not code:
            return False, "请输入手机上的无线调试配对码"
        result = self._run(["pair", normalized, code], timeout=25)
        text = " ".join(result.text.split())
        lowered = text.lower()
        if "successfully paired" in lowered:
            return True, text or "配对成功"
        if "failed" in lowered or "wrong" in lowered or "error" in lowered:
            return False, text or "配对失败"
        return bool(result.ok), text or f"adb pair 返回码 {result.code}"

    def tcpip(self, serial: str, port: int) -> tuple[bool, str]:
        result = self._run(["tcpip", str(port)], serial=serial, timeout=15)
        text = " ".join(result.text.split())
        lowered = text.lower()
        if "restarting in tcp mode" in lowered:
            return True, text
        if "error" in lowered or "not found" in lowered or "more than one" in lowered:
            return False, text
        return bool(result.ok), text or "已切换 TCP/IP 模式"

    # ------------------------------------------------------------- device info
    def shell(self, serial: str, command: str, timeout: float = 10.0) -> CommandResult:
        return self._run(["shell", command], serial=serial, timeout=timeout)

    def get_properties(self, serial: str) -> dict[str, str]:
        result = self.shell(serial, "getprop", timeout=10)
        props: dict[str, str] = {}
        for line in result.output.splitlines():
            match = _PROP_RE.match(line.strip())
            if match:
                props[match.group(1)] = match.group(2)
        return props

    def get_properties_summary(self, serial: str) -> dict[str, str]:
        props = self.get_properties(serial)
        manufacturer = props.get("ro.product.manufacturer", "").strip()
        model = props.get("ro.product.model", "").strip()
        if manufacturer and model and not model.lower().startswith(manufacturer.lower()):
            display_model = f"{manufacturer} {model}"
        else:
            display_model = model or manufacturer
        return {
            "model": display_model,
            "raw_model": model,
            "manufacturer": manufacturer,
            "android": props.get("ro.build.version.release", "").strip(),
            "sdk": props.get("ro.build.version.sdk", "").strip(),
            "serialno": props.get("ro.serialno", "").strip(),
        }

    def get_wlan_ip(self, serial: str) -> str:
        """Best-effort local Wi-Fi IPv4 of the phone."""
        route = self.shell(serial, "ip route", timeout=8)
        candidates: list[str] = []
        for line in route.output.splitlines():
            for match in re.finditer(r"\bsrc\s+((?:\d{1,3}\.){3}\d{1,3})", line):
                ip = match.group(1)
                if "wlan" in line.lower():
                    return ip
                candidates.append(ip)
        if candidates:
            for ip in candidates:
                if not ip.startswith(("127.", "0.")):
                    return ip

        for command in (
            "ip -f inet addr show wlan0",
            "ip addr show wlan0",
            "ifconfig wlan0",
        ):
            result = self.shell(serial, command, timeout=8)
            match = _INET_RE.search(result.output)
            if match:
                ip = match.group(1)
                if not ip.startswith(("127.", "0.")):
                    return ip

        result = self.shell(serial, "getprop dhcp.wlan0.ipaddress", timeout=6)
        ip = result.output.strip()
        if _IP_RE.fullmatch(ip) and not ip.startswith(("127.", "0.")):
            return ip
        return ""

    def get_full_info(self, serial: str) -> dict[str, str]:
        info: dict[str, str] = {"serial": serial}
        info.update(self.get_properties_summary(serial))
        size = self.shell(serial, "wm size", timeout=8)
        info["resolution"] = ""
        for line in size.output.splitlines():
            if ":" in line:
                info["resolution"] = line.split(":", 1)[1].strip()
                break
        battery = self.shell(serial, "dumpsys battery", timeout=8)
        match = re.search(r"^\s*level:\s*(\d+)", battery.output, re.MULTILINE)
        info["battery"] = f"{match.group(1)}%" if match else ""
        info["wlan_ip"] = self.get_wlan_ip(serial)
        return info

    def capture_screenshot(self, serial: str, path: Path) -> tuple[bool, str]:
        """Capture the current device screen into a PNG file."""
        command = [
            str(self.adb_path),
            "-s",
            serial,
            "exec-out",
            "screencap",
            "-p",
        ]
        try:
            completed = subprocess.run(
                command,
                capture_output=True,
                timeout=25,
                creationflags=CREATE_NO_WINDOW,
            )
        except subprocess.TimeoutExpired:
            return False, "截图超时"
        except (OSError, ValueError) as exc:
            return False, f"无法运行 ADB：{exc}"
        data = completed.stdout or b""
        if completed.returncode != 0 or not data.startswith(b"\x89PNG"):
            message = (completed.stderr or b"").decode("utf-8", errors="replace").strip()
            return False, message or "截图失败（设备未返回 PNG 数据）"
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        except OSError as exc:
            return False, f"保存截图失败：{exc}"
        return True, str(path)

    # ----------------------------------------------------------------- actions
    def wake(self, serial: str) -> bool:
        result = self.shell(
            serial,
            "input keyevent KEYCODE_WAKEUP; wm dismiss-keyguard",
            timeout=8,
        )
        return result.ok

    def keyevent(self, serial: str, code: int | str) -> bool:
        return self.shell(serial, f"input keyevent {code}", timeout=6).ok

    def install_apk(self, serial: str, path: Path) -> tuple[bool, str]:
        if not Path(path).is_file():
            return False, "APK 文件不存在"
        result = self._run(["install", "-r", str(path)], serial=serial, timeout=240)
        text = " ".join(result.text.split())
        if "success" in text.lower():
            return True, text or "安装成功"
        return False, text or "安装失败"

    def push_file(
        self, serial: str, local: Path, remote_dir: str = "/sdcard/Download/"
    ) -> tuple[bool, str]:
        if not Path(local).is_file():
            return False, "本地文件不存在"
        result = self._run(
            ["push", str(local), remote_dir], serial=serial, timeout=180
        )
        text = " ".join(result.text.split())
        if result.ok:
            return True, text or "推送完成"
        return False, text or "推送失败"

    def has_adb_keyboard(self, serial: str) -> bool:
        result = self.shell(serial, "pm list packages com.android.adbkeyboard", timeout=8)
        return "package:com.android.adbkeyboard" in result.output.lower()

    def _send_adb_keyboard(self, serial: str, text: str) -> tuple[bool, str]:
        payload = base64.b64encode(text.encode("utf-8")).decode("ascii")
        result = self.shell(
            serial,
            f"am broadcast -a ADB_INPUT_TEXT --es msg {payload}",
            timeout=10,
        )
        combined = result.text.lower()
        if result.ok and ("broadcast completed" in combined or "result=0" in combined):
            return True, "已通过 ADBKeyboard 发送"
        return False, "ADBKeyboard 广播发送失败"

    @staticmethod
    def _ascii_input_command(text: str) -> str:
        encoded = text.replace(" ", "%s")
        # The remote shell sees a single safely quoted argument.
        escaped = shlex.quote(encoded)
        return f"input text {escaped}"

    def send_text(self, serial: str, text: str) -> tuple[bool, str]:
        """Send text to the device.

        ASCII text works through Android's built-in ``input text``. Unicode
        requires the optional ADBKeyboard IME, otherwise the caller should use
        scrcpy's clipboard paste (Ctrl+V) instead.
        """
        if not text:
            return False, "没有可发送的内容"
        if len(text) > 5000:
            return False, "文字过长，请控制在 5000 个字符以内"

        has_unicode = any(ord(char) > 127 for char in text)
        if has_unicode:
            if not self.has_adb_keyboard(serial):
                return False, "设备未安装 ADBKeyboard，中文请使用 Ctrl+V 粘贴"
            return self._send_adb_keyboard(serial, text)

        lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
        for index, line in enumerate(lines):
            if line:
                result = self.shell(serial, self._ascii_input_command(line), timeout=10)
                if not result.ok:
                    return False, result.text or "文字输入失败"
            if index < len(lines) - 1:
                self.keyevent(serial, 66)
        return True, "已发送"

    # ---------------------------------------------------------------- misc
    def pairing_hint(self, serial: str) -> str:
        return (
            f"设备 {serial} 还未授权。请解锁手机并在“允许 USB 调试”弹窗中点击允许。"
        )
