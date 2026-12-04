# Roadmap / 二创路线图

This roadmap separates what is already shipped from larger modules that are good
candidates for forks and pull requests. It is not a promise of dates.

## Shipped in v1.4

- [x] Multi-device scrcpy sessions
- [x] USB / wireless ADB, custom ports, remembered devices
- [x] Android 11+ mDNS discovery and pairing-code flow
- [x] Bitrate / resolution / fps / codec controls and presets
- [x] Per-device groups and launch profiles
- [x] Recording, screenshots, and media center
- [x] Five live themes
- [x] Batch selection (online/offline/USB/wireless/all)
- [x] Toolbox: keys, window tiling, APK install, file push, camera, diagnostics
- [x] Disconnect watchdog and global hotkeys
- [x] Windows CI and source packaging

## Next candidates

### High value, medium effort

- [ ] Group filter and drag-free bulk grouping in the sidebar.
- [ ] Session dashboard with real ADB round-trip latency, uptime, and recording
      status per device.
- [ ] Screenshot thumbnail preview and image annotation.
- [ ] Instant replay: keep a rolling scrcpy recording and save the last N seconds.
- [ ] Clipboard send/receive workflow built around the existing text-input path.
- [ ] Import/export device memory as JSON/CSV for teams.

### Larger modules

- [x] Mandatory update check with `update.json` (v1.4.2).
- [ ] Independent updater process: download, replace files, restart, rollback.
- [ ] Code signing for distributed executables.
- [ ] Gamepad and keyboard-to-touch mapping overlay.
- [ ] Web viewer over LAN with an explicit opt-in and authentication.
- [ ] Remote access via a user-supplied VPN/relay (never enabled by default).
- [ ] System-level virtual camera output (requires a separate driver module).
- [ ] Notification mirroring and quick replies.
- [ ] Multi-device synchronized touch/control, not only navigation keys.
- [ ] Plugin API for custom ADB actions.
- [ ] Auto-update and code-signing pipeline.
- [ ] English/Japanese UI localization.

## Architecture constraints to keep

- Runtime dependencies must stay in the Python standard library unless a feature
  explicitly justifies a new dependency.
- Do not run blocking ADB operations on the Tk UI thread.
- All launch-affecting settings must be validated in `src/config.py`.
- Every new device-level state must be serialized through `devices.py`.
- New user-visible strings should be Chinese-first and easy to extract for
  localization later.
- Keep `scrcpy`/`adb` as external processes; do not reimplement their protocol.

## Good first issues

- Add a new theme palette in `src/ui/theme.py`.
- Add a new remote key in `src/ui/toolbox.py`.
- Add a unit test for an address/profile edge case.
- Improve an error message in `src/adb.py`.
- Add a screenshot or a troubleshooting entry to the docs.
