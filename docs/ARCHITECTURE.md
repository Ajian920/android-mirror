# Architecture / 架构说明

本文档面向二次开发，说明进程、数据流和模块边界。

## 总览

```text
Tkinter MainWindow (single UI thread)
  ├── Settings / DeviceBook          local JSON files
  ├── AdbClient                      subprocess adb.exe
  ├── ScrcpyRunner                   one scrcpy.exe child per device
  ├── GlobalHotkeys                  Win32 message thread (optional)
  ├── watchdog timer                 Tk after() + adb reconnect
  └── UI pages
        start / media / toolbox / help / about / skin
```

- 一个设备一个 `scrcpy.exe` 进程，窗口标题带设备名。
- 主程序不嵌入视频解码器，只负责发现设备、拼命令行、管理子进程、保存偏好。
- 所有网络/ADB 操作都在后台线程，UI 通过队列回到主线程。
- 运行时不依赖第三方 Python 包。

## 模块职责

| 模块 | 职责 | 常见修改 |
| --- | --- | --- |
| `app.py` | 入口、DPI、异常日志、创建 root | 启动行为、单实例策略 |
| `src/config.py` | 设置 dataclass、合法值、profile 校验 | 新设置、新参数 |
| `src/devices.py` | 地址规范化、记忆库、在线/离线视图合并 | 新设备字段、分组、排序 |
| `src/adb.py` | adb 子进程封装、解析、截图/安装/推送 | 新 ADB 命令 |
| `src/components.py` | 查找/校验 scrcpy、adb | vendor 升级、PATH 回退 |
| `src/runner.py` | `LaunchConfig`、命令行、会话、录屏、平铺 | 新 scrcpy 参数、会话生命周期 |
| `src/hotkeys.py` | Win32 `RegisterHotKey` 消息线程 | 新全局热键 |
| `src/paths.py` | 版本号、资源/数据目录 | 版本号、默认路径 |
| `src/ui/main_window.py` | 主窗口编排、启动/停止、扫描、设置采集 | 大多数 UI 交互 |
| `src/ui/theme.py` | 5 套主题、字体、ttk 样式 | 配色、主题 |
| `src/ui/widgets.py` | 圆角按钮、开关、SelectBox、ScrollFrame | 通用控件 |
| `src/ui/dialogs.py` | 编辑设备、文字输入、配对、确认 | 对话框 |
| `src/ui/media.py` | 截图/录像列表 | 媒体中心 |
| `src/ui/toolbox.py` | 快捷键、APK、文件、摄像头、自动化 | 工具箱 |
| `src/ui/appearance.py` | 皮肤选择 | 主题入口 |
| `src/ui/docs.py` | 使用说明和关于页 | 文档内容 |
| `tools/capture_preview.py` | PrintWindow 截图，开发辅助 | 截图流程 |
| `tools/make_icon.py` | 生成图标 | 品牌资源 |

## 启动流程

1. `app.py` 初始化 DPI、日志和 `Tk`。
2. `MainWindow.__init__` 加载 `Settings`、应用主题、加载 `DeviceBook`、发现组件。
3. 构建 UI、绑定设置变量、启动日志轮询。
4. `_startup()` 初始化 ADB、可选注册全局热键、启动看门狗计时器，并异步扫描设备。
5. 扫描结果合并为 `DeviceView`，离线记忆设备也会出现在列表。
6. 用户选择设备并点击开启：
   - 对离线记忆设备尝试 `adb connect`；
   - 读取每台设备的专属 profile；
   - 构造 `LaunchConfig`；
   - `ScrcpyRunner.start()` 启动一个 scrcpy 子进程。
7. scrcpy 退出时 runner 回调 `_on_session_end`，UI 更新状态并刷新。

## 设置与数据

默认目录：`%APPDATA%\AndroidMirror`

| 文件 | 内容 |
| --- | --- |
| `settings.json` | 全局参数、主题、看门狗/热键开关、窗口几何 |
| `devices.json` | 记忆设备：地址、名称、型号、分组、专属 profile |
| `logs/android-mirror.log` | 本地日志，不自动上传 |

`ANDROID_MIRROR_HOME` 可覆盖数据目录，测试/便携模式常用。

### 设备 profile

`devices.json` 中单台设备可包含：

```json
{
  "enabled": true,
  "resolution": "1600",
  "bitrate": "8M",
  "fps": "30",
  "codec": "h264",
  "audio": true,
  "screen_mode": "on"
}
```

启动时只有 `enabled=true` 的 profile 会覆盖全局参数；录制目录/录制开关仍是全局设置。

## 线程规则

- Tk 控件只能在主线程更新。
- 后台线程通过 `self._post(callback, *args)` 排队回主线程。
- `ScrcpyRunner` 内部有锁，管理 `session` 字典。
- 扫描、连接、配对、截图、安装 APK、文件推送都必须放在后台线程。
- 全局热键在独立 Win32 消息线程；回调只调用 `_post`。
- 看门狗是 `root.after(30000, ...)` 的 UI 计时器，网络操作再开后台线程。

## 主题重建

切换皮肤时会：

1. 保存当前设置和日志尾部；
2. 取消 UI 轮询任务；
3. 销毁 root 的所有子控件；
4. 用新 `COLORS` 重建整个 UI；
5. 恢复选中设备、日志和当前页面；
6. 不停止 scrcpy 会话。

因此 `MainWindow` 中不要依赖“控件只创建一次”的假设；新页面必须可重建。
`_frames`、`_tab_widgets`、`_filter_widgets` 等引用会在重建时重置。

## 启动下载窗口

```
MainWindow._startup
   -> root.after(900, show_download_hub)
        -> DownloadDialog(DOWNLOAD_LINKS)
             第一条：GitHub 直接更新
             其余三条：光鸭 / 夸克 / 迅雷
             点击 -> MainWindow.open_download_link -> 系统默认浏览器
```

- 不做版本检查、不请求网络、不阻断任何功能。
- 链接集中在 `src/paths.py::DOWNLOAD_LINKS`，改配置即可换链接，不需要重新发版逻辑。
- `src/updater.py` 与 `src/ui/updates.py` 保留为纯函数库，未接入启动流程。

## 测试策略

- `tests/test_core.py` 不依赖 Tk 或手机：
  - 地址解析；
  - 记忆库持久化；
  - profile 校验；
  - scrcpy 命令构造；
  - 主题切换；
  - 设置校验。
- UI 冒烟可用 `tools/capture_preview.py`（需要图形环境）。
- 与真机相关的路径（无线配对、截图、摄像头）需要手动验证，文档中应记录未覆盖项。

## 已知边界

- `main_window.py` 仍是最大的编排文件；新功能优先拆到 `src/ui/` 独立模块。
- Windows 平台专用：DWM 深色标题栏、Win32 热键、PrintWindow。
- scrcpy 的视频参数最终受设备编码器、Wi-Fi 质量和 Android 版本限制。
- H.265、音频转发、摄像头模式都需要设备支持。
