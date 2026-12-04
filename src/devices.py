"""Device models, address validation and the remembered-device book."""

from __future__ import annotations

import json
import os
import re
import threading
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

from .config import normalize_profile
from .paths import devices_file

_HOST_PORT_RE = re.compile(
    r"^(?P<host>(?:\[[0-9a-fA-F:]+\]|[A-Za-z0-9](?:[A-Za-z0-9._-]{0,252}[A-Za-z0-9])?))"
    r"(?::(?P<port>\d{1,5}))?$"
)
_EMULATOR_RE = re.compile(r"^emulator-\d+$", re.IGNORECASE)


def normalize_address(raw: str, default_port: int = 5555) -> str:
    """Validate a user supplied network address and append the default port.

    Raises ``ValueError`` with a friendly Chinese reason for invalid input.
    """
    text = (raw or "").strip()
    if not text:
        raise ValueError("请输入设备的 IP 地址")
    if text.lower().startswith("adb://"):
        text = text[6:]
    text = text.rstrip("/")
    if any(ch.isspace() for ch in text):
        raise ValueError("IP 地址不能包含空格")
    if text.startswith("-"):
        raise ValueError("IP 地址格式不正确")

    match = _HOST_PORT_RE.match(text)
    if not match:
        raise ValueError("IP 地址格式不正确，例如 192.168.1.20 或 192.168.1.20:5555")

    host = match.group("host")
    port_text = match.group("port")
    port = default_port if port_text is None else int(port_text)
    if not 1 <= port <= 65535:
        raise ValueError("端口必须在 1-65535 之间")
    if host.startswith("[") and host.endswith("]"):
        return f"{host}:{port}"
    return f"{host}:{port}"


def looks_like_network_address(address: str) -> bool:
    if not address or _EMULATOR_RE.match(address):
        return False
    if address.startswith("emulator-") or address.startswith("127.0.0.1"):
        return False
    # USB serials do not normally contain a colon. Wireless ADB addresses do
    # (IPv4:port or an mDNS host:port).
    return ":" in address


def _now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _parse_iso(value: str) -> datetime | None:
    try:
        return datetime.fromisoformat(value)
    except (ValueError, TypeError):
        return None


def human_time_ago(value: str) -> str:
    moment = _parse_iso(value)
    if not moment:
        return ""
    now = datetime.now().astimezone()
    if moment.tzinfo is None:
        moment = moment.astimezone()
    seconds = max(0, int((now - moment).total_seconds()))
    if seconds < 60:
        return "刚刚"
    if seconds < 3600:
        return f"{seconds // 60} 分钟前"
    if seconds < 86400:
        return f"{seconds // 3600} 小时前"
    if seconds < 86400 * 30:
        return f"{seconds // 86400} 天前"
    return moment.strftime("%Y-%m-%d")


@dataclass
class RememberedDevice:
    address: str
    name: str = ""
    model: str = ""
    android: str = ""
    last_seen: str = ""
    connect_count: int = 1
    created_at: str = ""
    group: str = ""
    profile: dict[str, Any] = field(default_factory=dict)

    @property
    def title(self) -> str:
        return self.name or self.model or self.address

    @property
    def profile_enabled(self) -> bool:
        return bool(self.profile) and bool(self.profile.get("enabled"))

    def to_dict(self) -> dict[str, Any]:
        return {
            "address": self.address,
            "name": self.name,
            "model": self.model,
            "android": self.android,
            "last_seen": self.last_seen,
            "connect_count": self.connect_count,
            "created_at": self.created_at,
            "group": self.group,
            "profile": normalize_profile(self.profile),
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "RememberedDevice | None":
        address = str(raw.get("address", "")).strip()
        if not address or ":" not in address:
            return None
        try:
            address = normalize_address(address)
        except ValueError:
            return None
        return cls(
            address=address,
            name=str(raw.get("name", "") or "")[:80],
            model=str(raw.get("model", "") or "")[:80],
            android=str(raw.get("android", "") or "")[:32],
            last_seen=str(raw.get("last_seen", "") or "")[:40],
            connect_count=max(0, int(raw.get("connect_count", 1) or 0)),
            created_at=str(raw.get("created_at", "") or "")[:40],
            group=str(raw.get("group", "") or "")[:40].strip(),
            profile=normalize_profile(raw.get("profile", {})),
        )


@dataclass
class DeviceView:
    """A unified online/remembered device shown in the sidebar."""

    address: str
    state: str = "offline"
    name: str = ""
    model: str = ""
    android: str = ""
    product: str = ""
    transport_id: str = ""
    wireless: bool = False
    remembered: bool = False
    last_seen: str = ""
    connect_count: int = 0
    casting: bool = False
    group: str = ""
    profile: dict = field(default_factory=dict)

    @property
    def online(self) -> bool:
        return self.state == "device"

    @property
    def unauthorized(self) -> bool:
        return self.state == "unauthorized"

    @property
    def usable(self) -> bool:
        return self.online

    @property
    def profile_enabled(self) -> bool:
        return bool(self.profile) and bool(self.profile.get("enabled"))

    @property
    def title(self) -> str:
        if self.name:
            return self.name
        if self.model:
            return self.model
        if self.remembered and self.state == "offline":
            # No live model: avoid showing just an IP as the big title.
            return "记忆设备"
        return self.address

    @property
    def connection_label(self) -> str:
        if self.wireless:
            return "无线"
        if self.address.startswith("emulator-"):
            return "模拟器"
        return "USB"

    @property
    def status_label(self) -> str:
        if self.casting:
            return "投屏中"
        if self.online:
            return self.connection_label
        if self.unauthorized:
            return "未授权"
        if self.state in {"offline", ""}:
            return "离线" if self.remembered else "未连接"
        return self.state

    @property
    def sort_key(self) -> tuple:
        return (
            0 if self.casting else 1,
            0 if self.online else 1,
            0 if self.remembered else 1,
            self.title.lower(),
            self.address.lower(),
        )


def build_views(
    adb_devices: Iterable[Any],
    remembered: Iterable[RememberedDevice],
    casting: set[str] | None = None,
) -> list[DeviceView]:
    """Merge live adb devices and remembered addresses into display rows."""
    casting = casting or set()
    mem_by_addr = {item.address.lower(): item for item in remembered}
    views: dict[str, DeviceView] = {}

    for device in adb_devices:
        serial = str(getattr(device, "serial", "") or "")
        if not serial:
            continue
        memory = mem_by_addr.get(serial.lower())
        fields = getattr(device, "fields", {}) or {}
        model = str(fields.get("model") or getattr(device, "model", "") or "")
        view = DeviceView(
            address=serial,
            state=str(getattr(device, "state", "offline") or "offline"),
            name=(memory.name if memory else ""),
            model=model or (memory.model if memory else ""),
            android=(memory.android if memory else ""),
            product=str(fields.get("product", "") or ""),
            transport_id=str(fields.get("transport_id", "") or ""),
            wireless=looks_like_network_address(serial),
            remembered=memory is not None,
            last_seen=(memory.last_seen if memory else ""),
            connect_count=(memory.connect_count if memory else 0),
            casting=serial in casting,
            group=(memory.group if memory else ""),
            profile=(dict(memory.profile) if memory else {}),
        )
        views[serial.lower()] = view

    for memory in remembered:
        key = memory.address.lower()
        if key in views:
            continue
        views[key] = DeviceView(
            address=memory.address,
            state="offline",
            name=memory.name,
            model=memory.model,
            android=memory.android,
            wireless=True,
            remembered=True,
            last_seen=memory.last_seen,
            connect_count=memory.connect_count,
            group=memory.group,
            profile=dict(memory.profile),
        )

    return sorted(views.values(), key=lambda view: view.sort_key)


class DeviceBook:
    """Thread-safe JSON storage for remembered wireless devices."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or devices_file()
        self._lock = threading.RLock()
        self._items: dict[str, RememberedDevice] = {}
        self.last_error = ""
        self.load()

    def load(self) -> None:
        with self._lock:
            self._items.clear()
            try:
                with open(self.path, "r", encoding="utf-8") as handle:
                    payload = json.load(handle)
            except FileNotFoundError:
                return
            except (OSError, ValueError, TypeError) as exc:
                self.last_error = str(exc)
                return
            items = payload.get("devices", []) if isinstance(payload, dict) else payload
            if not isinstance(items, list):
                return
            for raw in items:
                if not isinstance(raw, dict):
                    continue
                item = RememberedDevice.from_dict(raw)
                if item:
                    self._items[item.address.lower()] = item

    def _save_locked(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_suffix(self.path.suffix + ".tmp")
        payload = {
            "version": 1,
            "devices": [item.to_dict() for item in self.all_locked()],
        }
        with open(temp, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
        os.replace(temp, self.path)

    def all(self) -> list[RememberedDevice]:
        with self._lock:
            return list(self.all_locked())

    def all_locked(self) -> list[RememberedDevice]:
        return sorted(
            self._items.values(),
            key=lambda item: item.last_seen or item.created_at,
            reverse=True,
        )

    def get(self, address: str) -> RememberedDevice | None:
        with self._lock:
            return self._items.get(address.lower())

    def upsert(
        self,
        address: str,
        *,
        name: str = "",
        model: str = "",
        android: str = "",
        count_connection: bool = False,
        group: str | None = None,
        profile: dict | None = None,
    ) -> RememberedDevice:
        with self._lock:
            key = address.lower()
            now = _now_iso()
            item = self._items.get(key)
            if item is None:
                item = RememberedDevice(
                    address=address,
                    name=name,
                    model=model,
                    android=android,
                    last_seen=now,
                    connect_count=1,
                    created_at=now,
                    group=(group or "").strip()[:40],
                    profile=normalize_profile(profile or {}),
                )
                self._items[key] = item
            else:
                if name:
                    item.name = name[:80]
                if model:
                    item.model = model[:80]
                if android:
                    item.android = android[:32]
                if group is not None:
                    item.group = group.strip()[:40]
                if profile is not None:
                    item.profile = normalize_profile(profile)
                item.last_seen = now
                if count_connection:
                    item.connect_count += 1
            try:
                self._save_locked()
                self.last_error = ""
            except OSError as exc:
                self.last_error = str(exc)
            return item

    def touch(
        self,
        address: str,
        *,
        name: str = "",
        model: str = "",
        android: str = "",
    ) -> None:
        with self._lock:
            key = address.lower()
            item = self._items.get(key)
            if not item:
                self.upsert(
                    address, name=name, model=model, android=android,
                    count_connection=False,
                )
                return
            if name:
                item.name = name[:80]
            if model:
                item.model = model[:80]
            if android:
                item.android = android[:32]
            item.last_seen = _now_iso()
            try:
                self._save_locked()
                self.last_error = ""
            except OSError as exc:
                self.last_error = str(exc)

    def forget(self, address: str) -> bool:
        with self._lock:
            removed = self._items.pop(address.lower(), None)
            if removed is None:
                return False
            try:
                self._save_locked()
                self.last_error = ""
            except OSError as exc:
                self.last_error = str(exc)
            return True

    def rename(
        self,
        old_address: str,
        new_address: str,
        *,
        name: str = "",
        model: str = "",
        android: str = "",
        group: str | None = None,
        profile: dict | None = None,
    ) -> RememberedDevice | None:
        """Update a remembered device's address/port and optional display name.

        Returns the updated entry, or ``None`` when the old address was not
        stored.  A merge into an existing entry keeps the newest metadata.
        """
        old_key = old_address.lower()
        new_key = new_address.lower()
        with self._lock:
            item = self._items.get(old_key)
            if item is None:
                return None
            merged_name = name.strip()
            merged_model = model.strip() or item.model
            merged_android = android.strip() or item.android
            merged_group = item.group if group is None else group.strip()[:40]
            merged_profile = (
                dict(item.profile) if profile is None else normalize_profile(profile)
            )
            if old_key != new_key:
                existing = self._items.pop(new_key, None)
                if existing:
                    if existing.model and not merged_model:
                        merged_model = existing.model
                    if existing.android and not merged_android:
                        merged_android = existing.android
                    if not merged_group and existing.group and group is None:
                        merged_group = existing.group
                    if not merged_profile and existing.profile and profile is None:
                        merged_profile = dict(existing.profile)
                item = self._items.pop(old_key, None)
                assert item is not None
                item.address = new_address
                item.name = merged_name[:80]
                item.model = merged_model[:80]
                item.android = merged_android[:32]
                item.group = merged_group[:40]
                item.profile = merged_profile
                item.last_seen = _now_iso()
                self._items[new_key] = item
            else:
                item.name = merged_name[:80]
                item.model = merged_model[:80]
                item.android = merged_android[:32]
                item.group = merged_group[:40]
                item.profile = merged_profile
            try:
                self._save_locked()
                self.last_error = ""
            except OSError as exc:
                self.last_error = str(exc)
            return item
