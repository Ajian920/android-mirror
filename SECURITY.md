# Security Policy / 安全说明

## Supported versions / 支持版本

Security fixes are applied to the latest release line. At the time of writing
this is **v1.4.x**.

## Reporting a vulnerability / 报告安全问题

Please **do not** open a public issue for a security problem. Instead, contact
the maintainer privately (for example through the security contact configured on
the repository hosting page). Include:

- affected version;
- reproduction steps;
- impact;
- a minimal proof of concept, if safe to share.

Please allow reasonable time for a fix before public disclosure.

## Security model / 安全模型

- The app is a local Windows GUI that launches the bundled `adb` and `scrcpy`
  processes.
- It does not upload screenshots, device information, logs, or clipboard data.
- Remembered IP addresses, device groups, settings, and logs are stored under
  `%APPDATA%\AndroidMirror` on the local machine.
- ADB and wireless debugging are powerful interfaces. Only connect devices on a
  trusted network, and disable wireless debugging when it is not needed.
- A pairing code is sensitive. The app does not log or persist pairing codes.
- Global hotkeys are local `RegisterHotKey` registrations; they do not listen to
  or record keyboard input.
- The watchdog periodically tries to reconnect remembered devices. Disable it if
  you do not want automatic network connections.

## Distribution notes / 分发注意

If you distribute a modified build:

- keep `LICENSE` and `THIRD_PARTY_NOTICES.md`;
- do not imply that your fork is an official scrcpy/Google release;
- do not ship credentials, signing keys, or personal ADB keys in the repository;
- review the Android SDK platform-tools redistribution terms;
- sign your executables if you distribute them publicly.
