# Changelog / 更新记录

All notable changes to Android Mirror Free are recorded here.
The format is inspired by Keep a Changelog; versions use `MAJOR.MINOR.PATCH`.

## [1.5.0] - 2026-12-04

### Changed

- 下载入口的 GitHub 地址已指向正式仓库
  `https://github.com/Ajian920/android-mirror/releases/latest`。
- 项目已开源至 <https://github.com/Ajian920/android-mirror>，Release 提供运行包与源码包。

## [1.4.4] - 2026-12-04

### Added

- “关于和更新”页新增“下载最新版本”卡片：四个下载入口（GitHub 直接更新、
  光鸭云盘、夸克网盘、迅雷网盘）与“打开下载窗口”按钮，随时可再次打开启动弹窗。

### Changed

- About page 的旧“版本与更新/检查更新”内容替换为下载入口，不再依赖 update.json。

## [1.4.3] - 2026-12-04

### Changed

- Replaced the mandatory update-check flow with a launch-time download dialog:
  every launch shows “下载最新版本” with four entries — GitHub direct update
  first, then 光鸭云盘 / 夸克网盘 / 迅雷网盘.
- No version checking, no network requests, no feature blocking; closing the
  dialog returns to the normal workflow.
- Download links live in `src/paths.py::DOWNLOAD_LINKS`.

### Removed

- `update.json` style manifest checking, blocking banner, locked tabs and the
  in-app zip downloader.

## [1.4.2] - 2026-12-04

### Added

- Mandatory update mechanism driven by a single `update.json` (GitHub Releases
  or any HTTPS host, no server required):
  - `min_supported` blocks older versions: casting, media center and toolbox are
    locked until the user updates;
  - blocking dialog with “打开发布页 / 下载更新包 / 打开下载目录 / 退出程序”;
  - optional in-app download with SHA256 verification and progress bar;
  - “版本与更新” card in the About page with manual check.
- Update checks fail open: offline machines, DNS failures or an unreachable host
  never block the app.
- `ANDROID_MIRROR_UPDATE_URL` overrides the manifest location;
  `ANDROID_MIRROR_UPDATE_OFFLINE=1` disables network checks.

### Changed

- `关于和更新` tab shows a warning badge when an update is required.

## [1.4.1] - 2026-12-04

### Added

- Font size setting on the skin page: 小 / 标准 / 大 / 特大, applied to the whole
  UI immediately and persisted in `settings.json`.

### Fixed

- Multi-device launch no longer stops after the first couple of devices:
  - re-verify each device still reports `device` right before launching scrcpy;
  - start devices sequentially and wait for the first scrcpy log line before
    launching the next one, so simultaneous `adb push/forward` calls do not
    break the ADB server;
  - keep launching the remaining devices even if one fails, and abort clearly if
    the app is closing.
- Unexpected early exits now log the last scrcpy output plus `adb devices` /
  `adb forward --list` diagnostics, and show a warning when a cast window closes
  right after start, so “Device disconnected” cases are actionable.

## [1.4.0] - 2026-12-04

### Added

- Device groups: edit a remembered device's group, show a group badge, include
  groups in search, and store groups in `devices.json`.
- Per-device launch profiles: resolution, bitrate, fps, codec, audio, and
  screen-on/off can override global settings for one device.
- Device-card “专属” badge and a dedicated section in the edit-device dialog.
- Disconnect watchdog: every 30 seconds, try to reconnect up to three offline
  remembered wireless devices.
- Global hotkeys: `Ctrl+Alt+S` start/stop all casting, `Ctrl+Alt+P` screenshot,
  `Ctrl+Alt+M` show/minimize the main window.
- Automation card in the toolbox with persisted watchdog/hotkey switches.
- Developer documentation, contribution guide, third-party notices, CI
  workflows, and an open-source source package.

### Changed

- Device edit dialog is taller and now includes group and per-device parameters.
- README and in-app help updated for the new workflow.

### Fixed

- Preserve groups/profiles when reconnecting a remembered device.
- Clear a profile when the user disables per-device parameters.

## [1.3.0] - 2026-12-04

### Added

- Batch selection menu: online, offline, USB, wireless, all devices, clear.
- Five live-switchable dark skins: Aurora, Ocean, Emerald, Sunset, Graphite.
- Android 11+ wireless debugging pairing via mDNS discovery and `adb pair`.
- Screenshot capture and a media center for PNG/MP4 files.
- Toolbox: synchronized navigation keys, window tiling, low-latency preset,
  APK installation, file push to `Download`, camera mode, diagnostics.
- Wireless pairing entry in the wireless card.

### Changed

- Theme rebuild preserves active casting sessions and the current selection.
- Settings now persist the selected theme.

## [1.1.0] - 2026-12

### Added

- Bitrate/resolution/fps/codec selectors that are actually passed to scrcpy.
- Quick presets and “apply and restart” for active sessions.
- Editable remembered device name/IP/port, custom ADB ports.
- H.265 option, per-device recording, modern UI, custom widgets.

## [1.0.0] - 2026-12

### Added

- Initial Windows Tkinter front-end for scrcpy.
- Multi-device casting, wireless ADB connection, recording, logging,
  remembered devices, dark custom UI.

[1.4.0]: #140-2026-12-04
[1.3.0]: #130-2026-12-04
[1.1.0]: #110-2026-12
[1.0.0]: #100-2026-12
