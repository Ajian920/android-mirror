# Third-Party Notices / 第三方组件说明

Android Mirror Free (安卓投屏 Free) is an independent open-source Tkinter front-end.
It is not affiliated with Genymobile, Google, or the Android Open Source Project.

安卓投屏 Free 是独立的开源 Tkinter 前端，与 Genymobile、Google、Android Open Source Project 无隶属关系。

## Bundled binaries / 随源码附带的二进制

The `vendor/scrcpy` directory contains third-party Windows binaries so that a
fresh clone can run without extra downloads. If you redistribute this project,
keep the corresponding licenses and notices.

### scrcpy

- Project: <https://github.com/Genymobile/scrcpy>
- Version: 5.0.1
- Copyright: 2017-2026 Genymobile and contributors
- License: Apache License 2.0
- Full text: [`vendor/scrcpy/LICENSE.txt`](vendor/scrcpy/LICENSE.txt)
- Modified by this project? No. The binaries are redistributed unmodified.

### Android Debug Bridge (adb) / Android SDK Platform Tools

- Project: <https://developer.android.com/tools/releases/platform-tools>
- Bundled adb version: 37.0.1-15733141
- Copyright: The Android Open Source Project / Google
- License: Android SDK Platform Tools terms; see the upstream distribution.
- This project invokes adb as a separate process. It does not claim ownership of
  adb or grant any additional rights to it.

If you publish a fork, consult the upstream Android SDK terms for redistribution
requirements and consider asking users to download platform-tools themselves
instead of committing the binaries.

### Microsoft Visual C++ runtime / SDL / FFmpeg components

The scrcpy Windows distribution includes SDL3, FFmpeg, libusb, and runtime DLLs.
Their licenses are included in the upstream scrcpy distribution and remain with
the bundled binaries. See `vendor/scrcpy/` and the scrcpy project for details.

## Development tools / 开发工具

- Python 3.10+ — Python Software Foundation License.
- Tcl/Tk — Tcl/Tk license.
- PyInstaller — GPL-2.0-or-later with the PyInstaller exception that allows
  distributing bundled applications under other licenses. PyInstaller is only a
  build-time tool and is not part of the source license.
- Pillow — used only by development tools (`tools/capture_preview.py`,
  `tools/make_icon.py`); Pillow License (HPND).
- Ruff — optional linting tool; MIT.

## Project artwork

The application icon and UI screenshots in this repository were generated for
this project. They may be reused under the project's MIT license, except for any
third-party trademarks or device names that may appear in screenshots.

## No warranty

All third-party components are provided "AS IS", without warranty of any kind.
See the upstream licenses for the full disclaimers.
