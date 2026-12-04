# 安卓投屏 Free v1.5.5

一个面向 Windows 的 Android 多设备投屏工具：5 套可实时切换皮肤 + scrcpy 内核，支持无线配对、IP 记忆编辑、自定义端口、设备分组与专属参数、断线看门狗、全局热键、多设备并发投屏、截图/媒体中心和实用工具箱。

![界面预览](screenshots/ui-preview.png)

| 工具箱 | 皮肤设置 |
| --- | --- |
| ![工具箱](screenshots/ui-tools.png) | ![皮肤设置](screenshots/ui-skin.png) |

![设备分组与专属参数](screenshots/ui-device-edit.png)

## 功能

### 投屏
- USB 数据线投屏、无线 ADB 投屏。
- 一次选择多台设备，同时打开独立投屏窗口。
- 启动时亮屏 / 息屏（息屏后手机屏幕熄灭，投屏继续）。
- 置顶窗口、全屏启动、转发音频。
- 码率（1/2/3/4/6/8/10/12/16/20 Mbps）、分辨率（原生 / 2560 / 1920 / 1600 / 1280 / 1024 / 800 / 720）、帧率（10/15/24/30/45/60/90/120 fps）、编码（H.264 / H.265，H.265 需手机编码器支持）全部可选。
- “流畅 / 均衡 / 高清 / 原画”快捷预设；启动日志会记录本次实际参数。
- 投屏中修改参数会出现“应用并重启”提示，一键停止并使用新参数重启，立即生效。
- 启动时录屏，支持为每台设备输出独立 MP4，支持设置录制时长上限（0 = 不限制）。
- 文字输入到一台或多台已选在线设备。
- 摄像头模式（实验性）：把手机前置/后置摄像头画面投到电脑，适合临时演示；不是系统级虚拟摄像头。

### 批量选择
- 左侧“批量选择”菜单支持：
  - 全选在线设备
  - 全选不在线设备
  - 全选 USB 连接
  - 全选无线连接
  - 全选全部设备（不分在线/离线）
  - 清空选择
- 每类都显示实时数量，离线记忆设备可批量选中后自动重连。

### 分组与每设备参数
- 编辑记忆设备时可填写“设备分组”，支持按名称、IP、型号或分组搜索。
- 设备卡片会显示分组与“专属”标记。
- 每台设备可单独启用专属分辨率、码率、帧率、编码、音频和亮屏/息屏；启动时覆盖全局参数，其余设备继续使用全局设置。
- 专属参数保存在 devices.json，随记忆设备一起持久化。

### 设备记忆与无线
- 无线连接成功后自动记忆 IP 与端口（保存到本机，不上传）。
- 左侧支持“全部 / 在线 / 记忆”筛选，以及按名称、IP、型号搜索。
- 启动时自动尝试重连最近 6 台记忆设备；离线记忆设备仍可勾选，启动时会再尝试重连。
- 一键 USB 有线转无线：自动获取手机 Wi-Fi IP，按自定义端口开启 ADB TCP/IP 并连接。
- **Android 11+ 无线配对**：打开“无线配对”，扫描 mDNS，填写手机显示的配对码，自动完成 `adb pair` 和连接。
- IP 连接支持任意端口：`192.168.1.20:6666`，也可以只填 IP、在端口框中填写自定义端口。
- 记忆设备可编辑：点击设备卡片上的 ✎ 或右击选择“编辑设备信息”，修改显示名称、IP、端口，并可保存后立即连接。
- 支持断开当前无线连接；断开后设备仍保留在记忆中。
- 右击设备可查询信息、重新连接、复制地址或忘记设备。

### 媒体中心
- 设备信息卡“截图”或媒体中心“截图已选设备”，为多台设备批量保存 PNG。
- 截图默认保存到录制目录下的 `Screenshots` 文件夹。
- 媒体中心集中展示截图和 MP4，支持打开、目录定位、刷新和数量统计。

### 工具箱
- 同步按键到已选设备：主页、返回、最近任务、通知栏、电源、菜单、音量。
- 一键平铺所有投屏窗口。
- 低延迟预设（1280 / 8Mbps / 60fps / H.264）。
- APK 批量安装到已选设备。
- 文件批量推送到手机 `Download` 目录。
- 设备诊断、无线配对、刷新设备。
- 前置/后置摄像头投屏。

### 自动化
- 断线看门狗：开启后每 30 秒检查并尝试重连离线记忆设备，最多每次处理 3 台，避免阻塞界面。
- 全局热键：
  - `Ctrl+Alt+S` 开始 / 停止全部投屏
  - `Ctrl+Alt+P` 截图已选设备
  - `Ctrl+Alt+M` 显示 / 最小化主窗口
- 热键和看门狗开关位于“工具箱 → 自动化与全局热键”，设置会持久保存。

### 版本更新

**只有一个主程序**：`AndroidMirror.exe`，双击即可运行（scrcpy、adb、图标全部打包在里面）。

- 启动时会在后台检查 GitHub 最新版本，“启动参数”卡片底部显示状态：
  - 有新版本：`发现新版本 x.y.z`
  - 已是最新：`已是最新版本 v1.5.2`
  - 检查失败：`无法检查更新`（不影响使用）
- **直接更新**的流程：
  1. 下载新 exe 到 `%APPDATA%\AndroidMirror\updates`
  2. 校验文件大小与 SHA256
  3. 启动 `updater.exe`（和主程序同目录；缺失时会自动从程序内释放）
  4. 主程序退出 → 更新助手替换 `AndroidMirror.exe` → 自动重新打开
- 参数卡上的 **检查更新** 打开更新窗口，**网盘下载** 打开国内网盘入口。
- 更新助手是窗口程序，直接双击它只会提示“不需要手动打开”，不会报错。
- 无法自动更新时，可用三个国内网盘手动下载：**光鸭云盘 / 夸克网盘 / 迅雷网盘**。

![等待更新](screenshots/ui-download.png)

![网盘入口](screenshots/ui-mirrors.png)

### 皮肤
- 5 套深色皮肤：极光紫、深海蓝、翡翠绿、落日橙、石墨灰。
- 字体大小：小 / 标准 / 大 / 特大，立即生效并自动保存。
- 点击“应用皮肤”会立即重建界面；正在运行的投屏、选中设备和记忆不会丢失。
- 皮肤自动保存，下次启动恢复。

### 界面
- 深色标题栏、渐变点缀、现代化开关/分段控件/胶囊筛选。
- 内容不足时自动隐藏滚动条，窗口自适应；底部实时日志可收起。
- 设备状态、投屏数量、组件状态、当前参数摘要一屏可见。
- 实时运行日志（右击日志框可查询设备连接信息、复制日志）。
- 参数、筛选条件、窗口位置、皮肤自动保存。

## 运行环境

- Windows 10 / 11，64 位。
- Android 5.0 及以上（音频转发需要 Android 11+，且取决于机型/应用）。
- 手机开启“开发者选项 → USB 调试”。

发布包已内置：

- scrcpy 5.0.1（Windows 64 位）
- Android Platform Tools（adb）

## 快速开始

1. 解压发布包，确保 `AndroidMirror.exe`、`vendor`、`assets` 在同一个文件夹内。
2. 双击 `AndroidMirror.exe`。
3. 手机用 USB 连接电脑，解锁手机并在“允许 USB 调试”弹窗中点击允许。
4. 在左侧列表勾选手机（可多选）。
5. 选择码率、分辨率、帧率、编码或直接套用预设，点击“开启投屏”。

### 参数生效说明

- 参数选择后会立即保存并显示在“预设”右侧的参数摘要中。
- 开始投屏时，程序会把参数实际传给 scrcpy，并把本次参数写入实时日志。
- 投屏窗口运行期间修改参数，会显示橙色“参数已修改”提示；点击“应用并重启”，程序会自动停止并用新参数重新开启投屏。
- 已经停止投屏时修改参数，会在下一次点击“开启投屏”时生效。

### 无线投屏

- **一键有线转无线**：先用 USB 连接并授权，选中手机，设置端口后点击“一键有线转无线”。手机和电脑需在同一个 Wi-Fi 下。
- **手动 IP 连接**：填写 IP 和端口（默认 5555），或直接输入 `IP:端口`；确保手机已通过 USB 执行过 `adb tcpip 端口`，或已开启无线调试。自定义端口必须与手机 ADB 实际监听端口一致。
- 连接成功后 IP 与端口会自动加入记忆列表，下次启动会尝试自动重连。
- 需要修改旧 IP/端口时，点击设备卡片上的 ✎ 或右击“编辑设备信息”，修改后保存即可；不会影响手机上的任何数据。

### 多设备投屏

在左侧勾选多台设备，点击“开启多设备投屏”。每台设备会单独启动一个 scrcpy 窗口，并在列表中显示“投屏中”。右击已投屏的设备可单独停止；顶部“停止全部”可一次停止所有会话；修改参数后可点参数卡中的“应用并重启”一次应用。

### 文字输入

- 英文、数字和常见 ASCII 字符会通过 Android 的 `input text` 直接输入。
- 中文等 Unicode 字符无法通过 Android 原生 `input text` 注入，有两种方式：
  1. **推荐**：在文字输入窗口点击“复制内容”，然后聚焦 scrcpy 投屏窗口按 `Ctrl+V` 粘贴。
  2. 在手机安装并启用 [ADBKeyboard](https://github.com/senzhk/ADBKeyBoard) 后，可直接发送中文。
- 多选设备时，文字会发送到所有已选且在线的设备。

### 录屏

- 勾选“启动时录屏”，设置录制目录和“限制录制时间”。
- 每台设备生成一个 MP4 文件，默认目录为 `视频\AndroidMirror`。
- 录制时间为 0 时不限制，直到手动停止投屏。
- 停止投屏时会优雅关闭投屏窗口，等待 MP4 录制文件写入完成。

## 快捷键

| 快捷键 | 功能 |
| --- | --- |
| F5 | 刷新设备 |
| Ctrl+Enter | 开启投屏 |
| Ctrl+Shift+S | 停止全部投屏 |
| Ctrl+F | 聚焦搜索框 |

投屏窗口由 scrcpy 提供，常用按键：

| 快捷键 | 功能 |
| --- | --- |
| Ctrl+H | 主页 |
| Ctrl+B | 返回 |
| Ctrl+S | 最近任务 |
| Ctrl+P | 电源键 |
| Ctrl+V | 将电脑剪贴板粘贴到手机 |

## 数据位置

用户数据保存在：

```text
%APPDATA%\AndroidMirror\
  ├─ settings.json      # 界面参数
  ├─ devices.json       # 记忆设备
  └─ logs\              # 运行日志
```

可通过“关于和更新 → 打开数据目录”直接打开。记忆数据只保存在本机，不会上传。

## 从源码运行

要求 Python 3.10+（自带 tkinter）。项目无第三方运行时依赖，scrcpy/adb 已放在 `vendor/scrcpy`。

```powershell
cd android-mirror
python app.py
```

安装开发/构建依赖：

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
```

也可以双击 `run.bat`（使用 pythonw，无控制台窗口）或 `debug.bat`（保留控制台便于排查）。

隔离开发数据：

```powershell
$env:ANDROID_MIRROR_HOME = "$PWD\.runtime-dev"
```

运行核心测试：

```powershell
python -m compileall -q app.py src tests
python -m unittest discover -s tests -v
```

## 开发与二创

这是一个可 fork 的 MIT 项目，源码结构和常见改法都有独立文档：

| 文档 | 内容 |
| --- | --- |
| [AGENTS.md](AGENTS.md) | **给 AI 助手的项目约束与交接说明（换 AI 继续开发先读这个）** |
| [docs/AI_HANDOFF.md](docs/AI_HANDOFF.md) | 当前状态、已验证/未验证项、已知问题、下一步建议 |
| [CONTRIBUTING.md](CONTRIBUTING.md) | 环境、测试、提交规范、PR 清单 |
| [docs/README.md](docs/README.md) | 文档索引 |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | 进程/线程模型、模块职责、数据流、主题重建 |
| [docs/MODIFYING.md](docs/MODIFYING.md) | 新增设置/启动参数/ADB 命令/页面/主题/热键的配方 |
| [docs/UPDATES.md](docs/UPDATES.md) | 下载入口配置 |
| [CHANGELOG.md](CHANGELOG.md) | 版本变更记录 |
| [ROADMAP.md](ROADMAP.md) | 已完成与下一阶段功能 |
| [SECURITY.md](SECURITY.md) | 安全模型和漏洞报告 |
| [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) | scrcpy/adb/构建工具的许可证说明 |
| [vendor/README.md](vendor/README.md) | 内置二进制来源、升级方法 |
| [tools/README.md](tools/README.md) | 截图/图标开发脚本 |

CI 配置在 `.github/workflows/windows-ci.yml`，发布构建在 `.github/workflows/windows-release.yml`。
项目没有隐藏的代码生成步骤；修改 `src/` 后直接运行 `python app.py` 即可看到效果。

## 构建 Windows 发布包

```powershell
cd android-mirror
powershell -ExecutionPolicy Bypass -File .\build.ps1
```

脚本会调用 PyInstaller 生成 `dist\AndroidMirror\AndroidMirror.exe`，并复制 `assets`、`vendor`、说明与许可证，最后生成 `dist\AndroidMirror-Free-v1.5.2-win64.zip`。

发布包必须包含整个目录（`AndroidMirror.exe`、`_internal`、`vendor`、`assets`），不能只复制 exe。

生成开源源码包：

```powershell
python tools/package_source.py
```

输出 `dist\AndroidMirror-OpenSource-v1.5.2.zip`，包含源码、vendor、测试、文档、CI、截图，并自动排除构建产物和运行数据。源码包解压后可直接运行、测试和重新打包。

## 常见问题

**设备显示“未授权”？**  
解锁手机，重新插拔数据线，在“允许 USB 调试”弹窗点击允许。如果没有弹窗，可在开发者选项中撤销 USB 调试授权后重试。

**设备显示“离线”？**  
无线连接可能因为手机息屏、IP 变化或路由器隔离而断开。重新连接或缩短息屏时间；部分路由器开启了 AP 隔离，会阻止电脑访问手机。

**没有声音？**  
音频转发需要 Android 11 及以上，并且部分系统/应用禁止音频采集。关闭“转发音频”重新投屏，或在手机端检查声音输出。

**画面卡顿？**  
优先使用 5GHz Wi-Fi，降低分辨率/帧率（如 1280 + 15fps）或提高码率。多设备同时投屏会占用更多 USB 带宽和 CPU。

**杀毒软件提示风险？**  
程序调用开源的 scrcpy 和 Android 官方 adb，并会创建子进程；如被拦截，请将整个程序目录加入信任。请只从可信来源获取发布包。

**组件缺失？**  
确认解压完整，`vendor\scrcpy\scrcpy.exe` 和 `adb.exe` 存在。也可以把系统 PATH 中的 scrcpy/adb 配置给程序使用。

## 项目结构

```text
android-mirror/
  app.py                     # 入口
  src/
    adb.py                   # ADB 封装
    components.py            # scrcpy/adb 查找
    config.py                # 设置、参数常量、profile 校验
    devices.py               # 设备模型、记忆库、分组/profile
    hotkeys.py               # Win32 全局热键
    paths.py                 # 版本、资源/数据目录
    runner.py                # scrcpy 多会话管理
    ui/                      # Tkinter 界面、组件、对话框、页面
      main_window.py         # 主窗口编排
      theme.py               # 5 套主题
      widgets.py             # 自定义控件
      dialogs.py             # 对话框
      media.py               # 媒体中心
      toolbox.py             # 工具箱
      appearance.py          # 皮肤设置
      docs.py                # 使用说明/关于
  vendor/scrcpy/             # 内置 scrcpy 5.0.1 + adb 37.0.1（Windows 64 位）
  assets/                    # 图标
  screenshots/               # 预览图
  tests/                     # 核心单元测试
  tools/                     # 截图/图标开发脚本
  docs/                      # 架构和二次开发文档
  .github/workflows/         # Windows CI / Release
  build.ps1                  # 打包脚本
  requirements-dev.txt       # 仅构建/截图工具依赖
  CONTRIBUTING.md            # 贡献指南
  CHANGELOG.md               # 更新记录
  ROADMAP.md                 # 路线图
  THIRD_PARTY_NOTICES.md     # 第三方许可证
```

## 第三方组件与许可

- 本项目界面代码采用 MIT License，见 `LICENSE`。
- [scrcpy](https://github.com/Genymobile/scrcpy) 由 Genymobile 开发，采用 Apache-2.0；许可证见 `vendor/scrcpy/LICENSE.txt`。
- `adb` 来源于 Android SDK Platform Tools，版权归 Google/Android 开源项目所有。
- 其他构建工具与第三方组件见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
- 本项目与 Genymobile、Google 无隶属关系。

## 隐私

本工具不会上传屏幕、设备信息或日志。ADB 只与本机或局域网中的手机通信；记忆 IP 和日志仅保存在本机用户目录。
