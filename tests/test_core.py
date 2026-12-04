from __future__ import annotations

import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.adb import AdbClient, parse_devices, parse_mdns_services
from src.config import Settings, normalize_profile
from src.devices import (
    DeviceBook,
    build_views,
    looks_like_network_address,
    normalize_address,
)
from src.paths import DOWNLOAD_LINKS
from src.runner import LaunchConfig, build_scrcpy_command, make_record_path, safe_filename
from src.selfupdate import ReleaseInfo, parse_release, updater_main
from src.updater import Manifest, Version, evaluate_manifest, is_allowed_url
from src.ui.theme import (
    COLORS,
    THEMES,
    apply_font_scale,
    apply_theme,
    font_scale_factor,
    font_scale_key,
)


class AddressTests(unittest.TestCase):
    def test_normalize_ip(self) -> None:
        self.assertEqual(normalize_address("192.168.1.20"), "192.168.1.20:5555")
        self.assertEqual(normalize_address(" 192.168.1.20:47000 "), "192.168.1.20:47000")
        self.assertEqual(normalize_address("adb://10.0.0.8:5555/"), "10.0.0.8:5555")

    def test_rejects_bad_input(self) -> None:
        for value in ("", "hello world", "-s", "1.2.3.4:99999", "adb://", "a" * 300):
            with self.assertRaises(ValueError):
                normalize_address(value)

    def test_network_detection(self) -> None:
        self.assertTrue(looks_like_network_address("192.168.1.5:5555"))
        self.assertFalse(looks_like_network_address("emulator-5554"))
        self.assertFalse(looks_like_network_address("R58M123456"))
        self.assertTrue(looks_like_network_address("android.local:5555"))


class ParseTests(unittest.TestCase):
    def test_adb_devices(self) -> None:
        output = """* daemon not running; starting now at tcp:5037
List of devices attached
R58M123456             device product:beyond1 model:SM_G973F device:beyond1 transport_id:3
emulator-5554          device product:sdk model:Pixel_8 device:emu transport_id:1
192.168.1.42:5555      device product:redfin model:Pixel_5 device:redfin transport_id:4
BADDEVICE              unauthorized
OFFLINE1               offline
"""
        devices = parse_devices(output)
        self.assertEqual([d.serial for d in devices], ["R58M123456", "emulator-5554", "192.168.1.42:5555", "BADDEVICE", "OFFLINE1"])
        self.assertEqual(devices[0].fields["model"], "SM_G973F")
        self.assertEqual(devices[1].state, "device")
        self.assertTrue(devices[2].wireless)
        self.assertEqual(devices[3].state, "unauthorized")

    def test_mdns_services(self) -> None:
        output = """List of discovered mdns services
adb-abc123  _adb-tls-pairing._tcp  192.168.1.8:37121
adb-abc123  _adb-tls-connect._tcp  192.168.1.8:40111
adb-6b9f20c9  _adb._tcp  192.168.1.7:5555
"""
        services = parse_mdns_services(output)
        self.assertEqual(len(services), 3)
        self.assertTrue(services[0].is_pairing)
        self.assertTrue(services[1].is_connect)
        self.assertEqual(services[2].address, "192.168.1.7:5555")

    def test_views_merge_memory(self) -> None:
        with TemporaryDirectory() as tmp:
            book = DeviceBook(Path(tmp) / "devices.json")
            book.upsert("192.168.1.42:5555", model="Pixel 5", android="14")
            book.upsert("192.168.1.43:5555", model="Pixel 6", android="15")
            devices = parse_devices(
                "List of devices attached\n192.168.1.42:5555 device model:Pixel_5 transport_id:2\n"
            )
            views = build_views(devices, book.all(), {"192.168.1.42:5555"})
            by_addr = {view.address: view for view in views}
            self.assertTrue(by_addr["192.168.1.42:5555"].online)
            self.assertTrue(by_addr["192.168.1.42:5555"].remembered)
            self.assertTrue(by_addr["192.168.1.42:5555"].casting)
            self.assertFalse(by_addr["192.168.1.43:5555"].online)
            self.assertTrue(by_addr["192.168.1.43:5555"].remembered)

    def test_remembered_custom_name_is_title(self) -> None:
        with TemporaryDirectory() as tmp:
            book = DeviceBook(Path(tmp) / "devices.json")
            book.upsert("192.168.1.42:5555", name="客厅手机", model="Pixel 5", android="14")
            views = build_views([], book.all(), set())
            self.assertEqual(views[0].title, "客厅手机")


class BookTests(unittest.TestCase):
    def test_persist_upsert_forget(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "devices.json"
            book = DeviceBook(path)
            book.upsert("10.0.0.3:5555", model="Phone A", android="13", count_connection=True)
            book.upsert("10.0.0.3:5555", name="My Phone", count_connection=True)
            reloaded = DeviceBook(path)
            items = reloaded.all()
            self.assertEqual(len(items), 1)
            self.assertEqual(items[0].name, "My Phone")
            self.assertEqual(items[0].model, "Phone A")
            self.assertEqual(items[0].connect_count, 2)
            self.assertTrue(reloaded.forget("10.0.0.3:5555"))
            self.assertEqual(DeviceBook(path).all(), [])

    def test_rename_changes_address_port_and_name(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "devices.json"
            book = DeviceBook(path)
            book.upsert("10.0.0.3:5555", model="Phone A", android="13")
            updated = book.rename(
                "10.0.0.3:5555",
                "10.0.0.9:6666",
                name="书房手机",
                model="Phone A",
                android="13",
            )
            self.assertIsNotNone(updated)
            self.assertEqual(updated.address, "10.0.0.9:6666")
            self.assertEqual(updated.name, "书房手机")
            reloaded = DeviceBook(path)
            self.assertIsNone(reloaded.get("10.0.0.3:5555"))
            item = reloaded.get("10.0.0.9:6666")
            self.assertIsNotNone(item)
            self.assertEqual(item.name, "书房手机")

    def test_rename_can_clear_custom_name(self) -> None:
        with TemporaryDirectory() as tmp:
            book = DeviceBook(Path(tmp) / "devices.json")
            book.upsert("10.0.0.3:5555", name="客厅", model="Phone A")
            updated = book.rename("10.0.0.3:5555", "10.0.0.3:6666", name="")
            self.assertEqual(updated.name, "")
            self.assertEqual(updated.model, "Phone A")
            self.assertEqual(updated.address, "10.0.0.3:6666")

    def test_group_and_profile_storage(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "devices.json"
            book = DeviceBook(path)
            book.upsert(
                "10.0.0.31:5555",
                name="测试机",
                group="测试",
                profile={
                    "enabled": True,
                    "resolution": "1600",
                    "bitrate": "8M",
                    "fps": "30",
                    "codec": "h265",
                    "audio": True,
                    "screen_mode": "off",
                },
            )
            loaded = DeviceBook(path).get("10.0.0.31:5555")
            self.assertEqual(loaded.group, "测试")
            self.assertTrue(loaded.profile_enabled)
            self.assertEqual(loaded.profile["codec"], "h265")
            self.assertEqual(loaded.profile["screen_mode"], "off")
            views = build_views([], [loaded], set())
            self.assertEqual(views[0].group, "测试")
            self.assertTrue(views[0].profile_enabled)
            updated = book.rename(
                "10.0.0.31:5555",
                "10.0.0.31:6666",
                group="办公",
                profile={"enabled": False},
            )
            self.assertEqual(updated.group, "办公")
            self.assertFalse(updated.profile_enabled)

    def test_profile_validation(self) -> None:
        self.assertEqual(normalize_profile({"enabled": False, "fps": "999"}), {})
        profile = normalize_profile(
            {
                "enabled": True,
                "resolution": "bad",
                "bitrate": "7M",
                "fps": "999",
                "codec": "av1",
                "screen_mode": "wat",
            }
        )
        self.assertEqual(profile["resolution"], "1280")
        self.assertEqual(profile["bitrate"], "4M")
        self.assertEqual(profile["fps"], "15")
        self.assertEqual(profile["codec"], "h264")
        self.assertEqual(profile["screen_mode"], "on")

    def test_invalid_addresses_are_not_loaded(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "devices.json"
            path.write_text(
                '{"version":1,"devices":[{"address":"nonsense"},{"address":"1.2.3.4:5555"}]}',
                encoding="utf-8",
            )
            book = DeviceBook(path)
            self.assertEqual(len(book.all()), 1)


class CommandTests(unittest.TestCase):
    def test_build_command(self) -> None:
        config = LaunchConfig(
            serial="192.168.1.2:5555",
            label="Pixel 8",
            resolution="1280",
            bitrate="4M",
            fps=15,
            audio=False,
            always_on_top=True,
            fullscreen=True,
            screen_off=True,
            record=True,
            record_limit=30,
            window_position=(40, 50),
            record_path=Path("C:/videos/test.mp4"),
        )
        cmd = build_scrcpy_command("C:/scrcpy/scrcpy.exe", config)
        joined = " ".join(cmd)
        self.assertIn("-s 192.168.1.2:5555", joined)
        self.assertIn("--max-size=1280", joined)
        self.assertIn("--max-fps=15", joined)
        self.assertIn("--video-bit-rate=4M", joined)
        self.assertIn("--always-on-top", joined)
        self.assertIn("--fullscreen", joined)
        self.assertIn("--turn-screen-off", joined)
        self.assertIn("--no-audio", joined)
        self.assertIn("--time-limit=30", joined)
        self.assertIn("--window-x=40", joined)
        self.assertFalse(any("--audio-source" in part for part in cmd))
        self.assertTrue(any("--window-title=" in part for part in cmd))

    def test_build_command_native_and_audio(self) -> None:
        config = LaunchConfig(
            serial="abc",
            label="Test",
            resolution="native",
            bitrate="8M",
            fps=60,
            codec="h265",
            audio=True,
        )
        cmd = build_scrcpy_command("scrcpy.exe", config)
        self.assertFalse(any("--max-size" in part for part in cmd))
        self.assertIn("--audio-source=output", cmd)
        self.assertIn("--video-codec=h265", cmd)

    def test_build_camera_command(self) -> None:
        config = LaunchConfig(
            serial="abc",
            label="Camera",
            fps=30,
            video_source="camera",
            camera_facing="front",
        )
        cmd = build_scrcpy_command("scrcpy.exe", config)
        self.assertIn("--video-source=camera", cmd)
        self.assertIn("--camera-facing=front", cmd)
        self.assertIn("--camera-fps=30", cmd)
        self.assertFalse(any(part.startswith("--max-fps=") for part in cmd))
        self.assertIn("--no-audio", cmd)

    def test_filename_safety(self) -> None:
        self.assertEqual(safe_filename("a/b:c*?"), "a_b_c")
        self.assertTrue(safe_filename(""))

    def test_record_paths_are_absolute_and_unique(self) -> None:
        with TemporaryDirectory() as tmp:
            folder = Path(tmp) / "recordings"
            first = make_record_path(folder, "Pixel 8", "emulator-5554")
            second = make_record_path(folder, "Pixel 8", "192.168.1.20:5555")
            self.assertTrue(first.is_absolute())
            self.assertTrue(second.is_absolute())
            self.assertNotEqual(first, second)
            self.assertTrue(first.name.endswith(".mp4"))
            self.assertIn("emu5554", first.name)
            self.assertIn("192_168_1_20", second.name)


class SettingsTests(unittest.TestCase):
    def test_defaults_and_validation(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            settings = Settings(
                bitrate="huge",
                fps="999",
                resolution="42",
                codec="av1",
                record_limit=-8,
                port="99999",
                screen_mode="wat",
                theme="unknown",
                geometry="garbage",
            ).normalized()
            self.assertEqual(settings.bitrate, "4M")
            self.assertEqual(settings.fps, "15")
            self.assertEqual(settings.resolution, "1280")
            self.assertEqual(settings.codec, "h264")
            self.assertEqual(settings.theme, "aurora")
            self.assertFalse(settings.watchdog_enabled)
            self.assertFalse(settings.hotkeys_enabled)
            self.assertEqual(settings.record_limit, 0)
            self.assertEqual(settings.port, "65535")
            self.assertEqual(settings.screen_mode, "on")
            self.assertEqual(settings.geometry, "")
            settings.save(path)
            self.assertEqual(Settings.load(path).bitrate, "4M")
            self.assertEqual(Settings.load(path).codec, "h264")

    def test_bad_json_falls_back(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            path.write_text("{bad", encoding="utf-8")
            self.assertEqual(Settings.load(path).fps, "15")


class DownloadHubTests(unittest.TestCase):
    def test_links_are_ordered_and_valid(self) -> None:
        kinds = [item[0] for item in DOWNLOAD_LINKS]
        self.assertEqual(kinds[0], "direct", "GitHub 直接更新必须是第一个入口")
        self.assertTrue(all(kind == "pan" for kind in kinds[1:]))
        self.assertEqual(len(DOWNLOAD_LINKS), 4)
        for _kind, name, hint, url in DOWNLOAD_LINKS:
            self.assertTrue(name.strip())
            self.assertTrue(hint.strip())
            self.assertTrue(url.startswith("https://"))

    def test_pan_links_point_at_known_hosts(self) -> None:
        hosts = [item[3].split("/")[2] for item in DOWNLOAD_LINKS]
        self.assertIn("pan.quark.cn", hosts)
        self.assertIn("pan.xunlei.com", hosts)
        self.assertIn("www.guangyapan.com", hosts)
        self.assertIn("github.com", hosts[0])


class SelfUpdateTests(unittest.TestCase):
    PAYLOAD = {
        "tag_name": "v1.5.0",
        "name": "Android Mirror Free v1.5.0",
        "body": "notes\nSHA256 exe: " + "b" * 64,
        "html_url": "https://github.com/Ajian920/android-mirror/releases/tag/v1.5.0",
        "assets": [
            {"name": "AndroidMirror-OpenSource-v1.5.0.zip", "browser_download_url": "https://x/y.zip"},
            {
                "name": "AndroidMirror.exe",
                "browser_download_url": "https://github.com/Ajian920/android-mirror/releases/download/v1.5.0/AndroidMirror.exe",
                "size": 123456,
            },
        ],
    }

    def test_parse_release_assets(self) -> None:
        release = parse_release(self.PAYLOAD)
        self.assertIsNotNone(release)
        self.assertEqual(str(release.version), "1.5.0")
        self.assertTrue(release.exe_url.endswith("AndroidMirror.exe"))
        self.assertEqual(release.exe_size, 123456)
        self.assertEqual(release.exe_sha256, "b" * 64)

    def test_parse_release_uses_manifest_when_present(self) -> None:
        from src import selfupdate

        original = selfupdate.load_manifest
        selfupdate.load_manifest = lambda path=None: {
            "exe_url": "https://example.com/AndroidMirror.exe",
            "exe_size": 999,
            "exe_sha256": "c" * 64,
        }
        try:
            release = parse_release({"tag_name": "v1.6.0", "assets": []})
        finally:
            selfupdate.load_manifest = original
        self.assertEqual(release.exe_url, "https://example.com/AndroidMirror.exe")
        self.assertEqual(release.exe_size, 999)
        self.assertEqual(release.exe_sha256, "c" * 64)

    def test_parse_release_requires_tag(self) -> None:
        self.assertIsNone(parse_release({"name": "x"}))
        self.assertIsNone(parse_release("bad"))
        release = parse_release({"tag_name": "v1.0.0", "assets": []})
        self.assertIsNotNone(release)
        self.assertEqual(release.exe_url, "")

    def test_updater_arguments_and_replace(self) -> None:
        from src.selfupdate import updater_arguments

        args = updater_arguments(
            Path("updater.exe"), Path("C:/app/AndroidMirror.exe"), Path("C:/app/new.exe")
        )
        self.assertEqual(args[0], "updater.exe")
        self.assertIn("--pid", args)
        self.assertIn("--target", args)
        self.assertTrue(any(str(Path("C:/app/AndroidMirror.exe")) == arg for arg in args))
        self.assertIn("--restart", args)

    def test_updater_without_arguments_does_not_crash(self) -> None:
        # Windowed builds have no stdout: running updater.exe by hand must not raise.
        import os

        previous = os.environ.get("ANDROID_MIRROR_NO_DIALOG")
        os.environ["ANDROID_MIRROR_NO_DIALOG"] = "1"
        try:
            self.assertEqual(updater_main([]), 0)
        finally:
            if previous is None:
                os.environ.pop("ANDROID_MIRROR_NO_DIALOG", None)
            else:
                os.environ["ANDROID_MIRROR_NO_DIALOG"] = previous

    def test_updater_bad_arguments_exit_cleanly(self) -> None:
        self.assertEqual(updater_main(["--nope"]), 2)
        self.assertEqual(updater_main(["--pid", "1"]), 2)

    def test_replace_executable_swaps_files(self) -> None:
        from src.selfupdate import replace_executable

        with TemporaryDirectory() as tmp:
            target = Path(tmp) / "AndroidMirror.exe"
            incoming = Path(tmp) / "AndroidMirror-1.5.0.exe"
            target.write_bytes(b"old")
            incoming.write_bytes(b"new-content")
            replace_executable(target, incoming)
            self.assertEqual(target.read_bytes(), b"new-content")
            self.assertFalse(target.with_suffix(".old").exists())


class UpdateTests(unittest.TestCase):
    MANIFEST = {
        "latest": "1.5.0",
        "min_supported": "1.5.0",
        "severity": "mandatory",
        "title": "必须更新",
        "notes": "旧版本已失效",
        "download_url": "https://example.com/releases/latest",
        "release_url": "https://example.com/releases/latest",
        "zip_url": "https://example.com/AndroidMirror-Free-v1.5.0-win64.zip",
        "sha256": "a" * 64,
    }

    def test_version_parsing(self) -> None:
        self.assertEqual(str(Version.parse("v1.4.2")), "1.4.2")
        self.assertEqual(str(Version.parse("1.4")), "1.4.0")
        self.assertIsNone(Version.parse("abc"))
        self.assertTrue(Version.parse("1.4.1") < Version.parse("1.5.0"))
        self.assertTrue(Version.parse("1.10.0") >= Version.parse("1.9.9"))
        self.assertTrue(Version.parse("1.5.0-rc1") < Version.parse("1.5.0"))
        self.assertFalse(Version.parse("1.5.0") < Version.parse("1.5.0-rc1"))

    def test_manifest_validation(self) -> None:
        manifest = Manifest.from_json(self.MANIFEST)
        self.assertIsNotNone(manifest)
        self.assertEqual(str(manifest.latest), "1.5.0")
        self.assertEqual(manifest.severity, "mandatory")
        self.assertIsNone(Manifest.from_json({}))
        self.assertIsNone(Manifest.from_json("nope"))
        weird = Manifest.from_json(
            {"latest": "bad", "min_supported": "1.0.0"}
        )
        self.assertIsNone(weird)

    def test_evaluate_states(self) -> None:
        manifest = Manifest.from_json(self.MANIFEST)
        blocked = evaluate_manifest(manifest, "1.4.1")
        self.assertEqual(blocked.state, "blocked")
        self.assertTrue(blocked.blocked)
        current = evaluate_manifest(manifest, "1.5.0")
        self.assertEqual(current.state, "up_to_date")
        self.assertFalse(current.blocked)
        available_manifest = Manifest.from_json(
            {**self.MANIFEST, "min_supported": "1.4.0"}
        )
        available = evaluate_manifest(available_manifest, "1.4.1")
        self.assertEqual(available.state, "available")
        self.assertFalse(available.blocked)

    def test_bad_version_falls_back_to_offline(self) -> None:
        manifest = Manifest.from_json(self.MANIFEST)
        offline = evaluate_manifest(manifest, "not-a-version")
        self.assertEqual(offline.state, "offline")
        self.assertFalse(offline.blocked)

    def test_allowed_update_urls(self) -> None:
        self.assertTrue(is_allowed_url("https://example.com/update.json"))
        self.assertTrue(is_allowed_url("http://127.0.0.1:8000/update.json"))
        self.assertFalse(is_allowed_url("file:///C:/update.json"))
        self.assertFalse(is_allowed_url(""))
        self.assertFalse(is_allowed_url("javascript:alert(1)"))


class ThemeTests(unittest.TestCase):
    def test_apply_theme_palette(self) -> None:
        original = COLORS["accent"]
        try:
            apply_theme("ocean")
            self.assertEqual(COLORS["accent"], THEMES["ocean"]["colors"]["accent"])
            self.assertIn("accent_soft", COLORS)
        finally:
            apply_theme("aurora")
        self.assertEqual(COLORS["accent"], THEMES["aurora"]["colors"]["accent"])

    def test_font_scale(self) -> None:
        import src.ui.theme as theme

        try:
            apply_font_scale("standard")
            self.assertEqual(theme.FONT_BODY, ("Microsoft YaHei UI", 10))
            apply_font_scale("xlarge")
            self.assertEqual(theme.FONT_BODY, ("Microsoft YaHei UI", 13))
            self.assertEqual(theme.FONT_TITLE, ("Microsoft YaHei UI", 25, "bold"))
            apply_font_scale("small")
            self.assertLess(theme.FONT_BODY[1], 10)
        finally:
            apply_font_scale("standard")
        self.assertEqual(theme.FONT_BODY[1], 10)

    def test_font_scale_helpers(self) -> None:
        self.assertEqual(font_scale_key("bogus"), "standard")
        self.assertEqual(font_scale_factor("standard"), 1.0)
        self.assertAlmostEqual(font_scale_factor("large"), 1.15)


class AsciiInputTests(unittest.TestCase):
    def test_ascii_command(self) -> None:
        command = AdbClient._ascii_input_command("hello world's & test")
        self.assertTrue(command.startswith("input text "))
        self.assertIn("hello%sworld", command)
        self.assertNotIn(" input text hello", command)


if __name__ == "__main__":
    unittest.main()
