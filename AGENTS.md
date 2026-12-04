# AGENTS.md — 给 AI 助手的项目说明

本文件面向接手本项目的 AI 编码助手。请先读完本文件，再读 `docs/AI_HANDOFF.md`
（当前状态与已知问题）、`README.md`、`docs/ARCHITECTURE.md`、
`docs/MODIFYING.md`、`CONTRIBUTING.md`。

## 项目定位

- 名称：安卓投屏 Free（Android Mirror Free）
- 平台：**仅 Windows 10 / 11 64 位**
- 形态：单文件 `AndroidMirror.exe`（PyInstaller onefile）
- 界面：Tkinter 自绘控件，中文界面
- 投屏内核：随包携带的 scrcpy 5.0.1 + adb 37.0.1（`vendor/scrcpy`）
- 语言与版本：Python 3.10+，**运行时只用标准库**

## 硬性约束（不要违反）

1. **不要给运行时新增第三方依赖**。构建/截图工具可以用 PyInstaller、Pillow。
2. **不要修改或删除 `vendor/scrcpy/` 里的二进制**，除非明确要求升级内核。
3. **不要在 UI 主线程里做网络、ADB、文件大操作**。后台线程 + `MainWindow._post()`
   回到主线程。
4. **每个新设置都必须**：写进 `src/config.py` 的 `Settings` → 在 `normalized()`
   校验 → UI 有入口 → 在 `_collect_settings()` 采集 → 补测试。
5. **设备级字段必须走 `src/devices.py` 的序列化**，不要手改 `devices.json`。
6. **主题重建**：切换皮肤/字号会销毁并重建整个 UI。新页面必须能在重建时重新构造，
   不要依赖只创建一次的控件。
7. **不要重新引入“程序内自动替换 exe”**。当前版本 v1.5.5 的更新方式是：
   检查版本 → 按钮在浏览器打开 GitHub 发布页 → 用户手动下载覆盖。
   这是用户明确要求的行为，回归会被视为 bug。
8. 中文文案优先；报错信息要能指导用户下一步操作。
9. PowerShell 脚本（`build.ps1` 等）保持 **ASCII 安全**：Windows PowerShell 5.1
   按系统代码页读取无 BOM 脚本，中文会破坏解析。

## 目录速查

| 路径 | 说明 |
| --- | --- |
| `app.py` | 入口：DPI、异常日志、创建 Tk root |
| `src/paths.py` | 版本号、数据目录、**`DOWNLOAD_LINKS`（更新入口）**、`bundle_root()` |
| `src/config.py` | 设置、参数合法值、设备专用参数校验 |
| `src/devices.py` | 地址规范化、记忆库、分组/profile |
| `src/adb.py` | ADB 子进程封装 |
| `src/components.py` | 查找 scrcpy / adb（支持 onefile 的 `_MEIPASS`） |
| `src/runner.py` | `LaunchConfig`、scrcpy 命令、多会话管理 |
| `src/hotkeys.py` | Win32 全局热键（独立消息线程） |
| `src/selfupdate.py` | GitHub Release 版本检查（**只读检查，不下载替换**） |
| `src/ui/main_window.py` | 主窗口编排，最大文件 |
| `src/ui/download.py` | 启动弹窗：版本状态 + 打开发布页 + 三个网盘 |
| `src/ui/theme.py` | 5 套主题、字号缩放、ttk 样式 |
| `src/ui/widgets.py` | 圆角按钮、开关、SelectBox、ScrollFrame 等 |
| `src/ui/dialogs.py` | 对话框（编辑设备、文字输入、网盘入口等） |
| `src/ui/media.py` / `toolbox.py` / `appearance.py` / `docs.py` | 各页面 |
| `tools/` | 截图、图标、打包源码等开发脚本 |
| `docs/` | 架构、二次开发、更新说明 |

## 改完必做（交付前自检）

```powershell
python -m compileall -q app.py src tests
$env:ANDROID_MIRROR_NO_DIALOG='1'
python -m unittest discover -s tests -v
powershell -ExecutionPolicy Bypass -File .\build.ps1
```

- 涉及 UI 的改动：跑 `python tools/capture_preview.py start`（可选 tools/media/help/about/skin）
  检查截图是否错位。
- 涉及投屏参数：确认日志中记录的实际 scrcpy 参数正确。

## 数据与测试隔离

```powershell
$env:ANDROID_MIRROR_HOME = "$PWD\.runtime-dev"
```

- 默认数据目录：`%APPDATA%\AndroidMirror`
- 测试时不要污染真实用户数据。

## 版本与发布

- 版本号在 `src/paths.py` 的 `APP_VERSION`，同时更新 `CHANGELOG.md`。
- `build.ps1` 输出：
  - `dist\AndroidMirror.exe`
  - `dist\AndroidMirror-Free-v<版本>-win64.zip`
  - `dist\build-info.json`（版本、大小、SHA256）
- 源码包：`python tools/package_source.py` → `dist\AndroidMirror-OpenSource-v<版本>.zip`
- 发布：在 GitHub 仓库 `Ajian920/android-mirror` 上传一个 Release，
  附件为上面三个文件（exe、运行包 zip、源码包 zip）。

## Git 身份

- 仓库用户：`Ajian920`
- 提交信息建议：`feat: ...` / `fix: ...` / `docs: ...` / `test: ...`

## 常见坑

- onefile 打包后资源在 `sys._MEIPASS`，用 `src/paths.py::bundle_root()`，不要直接 `app_root()`。
- Tk 控件属性名不要覆盖 Tk 内部属性（`_w`、`_h`、`_options` 等）。
- 忘记写 `_collect_settings()` → 设置重启后丢失。
- 在 `show_tab()` 里忘了处理新页面 → 主题重建后空白。
- 直接改 `dist/` 里的文件 → 下次打包会被覆盖。
- 不要把 `.runtime*`、`dist/`、`build/`、`*.spec`、日志提交进仓库。

## 给 AI 的沟通建议

- 先做只读体检：列出结构、运行方式、测试方式，确认理解后再动手。
- 一次只改一个功能，改完给：改动文件清单、测试结果、打包结果。
- 不确定的交互设计，先写方案再改代码。
