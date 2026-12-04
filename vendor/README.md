# Bundled vendor / 内置第三方组件

`vendor/scrcpy/` 内的文件是 Windows 64 位二进制，提交到源码仓库是为了让克隆后
无需额外下载即可运行和构建。

## 内容

| 组件 | 版本 | 说明 |
| --- | --- | --- |
| scrcpy | 5.0.1 | `scrcpy.exe`、`scrcpy-server`、SDL3/FFmpeg 等 DLL |
| adb | 37.0.1-15733141 | `adb.exe`、`AdbWinApi.dll`、`AdbWinUsbApi.dll`、`libusb-1.0.dll` |

`scrcpy-server` 没有扩展名，但必须在投屏时存在。

## 许可证

- scrcpy: Apache License 2.0，完整文本见 `vendor/scrcpy/LICENSE.txt`。
- adb: Android SDK Platform Tools，版权归 Android Open Source Project / Google。
- 其他 DLL 的许可证随上游 scrcpy Windows 发布包提供。

更多说明见仓库根目录的 `THIRD_PARTY_NOTICES.md`。

## 升级 scrcpy / adb

1. 从上游下载对应的 Windows 64 位发布包：
   - <https://github.com/Genymobile/scrcpy/releases>
   - <https://developer.android.com/tools/releases/platform-tools>
2. 关闭正在运行的 Android Mirror。
3. 替换 `vendor/scrcpy` 中的 exe、server、DLL 和许可证文件；保留目录结构。
4. 运行：
   ```powershell
   python -m unittest discover -s tests -v
   python app.py
   ```
5. 启动投屏，检查日志中的 scrcpy 版本和实际参数。
6. 更新本文件和 `THIRD_PARTY_NOTICES.md` 中的版本号。

## 不要把个人数据放进 vendor

不要提交：

- `%APPDATA%` 里的 `devices.json` / `settings.json`；
- ADB 私钥（通常位于用户目录 `.android`）；
- 录屏、截图、日志；
- 签名证书或密码。
