# AI Handoff / 交接说明

面向接手下一次开发的 AI 助手或人类开发者。`AGENTS.md` 讲**规则**，本文讲
**现状、已知问题和下一步**。

- 当前版本：**v1.5.5**
- 仓库：<https://github.com/Ajian920/android-mirror>
- 上次交接时间：2026-12

---

## 一、当前产品行为（不要改错）

| 功能 | 当前行为 |
| --- | --- |
| 程序形态 | 单文件 `AndroidMirror.exe`（PyInstaller onefile，内含 scrcpy + adb） |
| 启动弹窗 | 每次启动弹出“版本更新”窗口 |
| 版本检查 | 后台请求 GitHub Releases API，只显示状态，**不下载** |
| 更新方式 | 主按钮“打开发布页”→ 浏览器打开 `releases/latest`，用户手动下载覆盖 |
| 备用下载 | 光鸭云盘 / 夸克网盘 / 迅雷网盘 三个链接 |
| 关于和更新页 | 同样四个入口 + “打开下载窗口” |

**用户明确拒绝过“程序内自动下载并替换 exe”**，相关代码已在 v1.5.5 删除
（`start_self_update`、`_apply_self_update`、`updater.exe`、`update.json`）。
不要再加回来，除非用户明确要求。

---

## 二、代码地图（按改动频率）

| 想改什么 | 改哪里 |
| --- | --- |
| 版本号 | `src/paths.py::APP_VERSION` |
| 下载/网盘链接 | `src/paths.py::DOWNLOAD_LINKS` |
| 启动弹窗 UI | `src/ui/download.py` |
| 主界面布局、启动逻辑 | `src/ui/main_window.py`（最大文件，约 4500 行） |
| 参数与设置 | `src/config.py` + `main_window._collect_settings()` |
| 设备记忆、分组、专属参数 | `src/devices.py` |
| scrcpy 启动参数 | `src/runner.py::build_scrcpy_command` |
| ADB 操作 | `src/adb.py` |
| 主题配色、字号 | `src/ui/theme.py` |
| 通用控件 | `src/ui/widgets.py` |
| 对话框 | `src/ui/dialogs.py` |
| 媒体中心 / 工具箱 / 皮肤 / 关于 | `src/ui/media.py` / `toolbox.py` / `appearance.py` / `docs.py` |

---

## 三、已验证过的内容

- 38 项单元测试全部通过（`python -m unittest discover -s tests -v`）
- 单文件 exe 启动正常，能识别内置 scrcpy 5.0.1 + adb 37.0.1
- 多设备同时投屏（3 台真机）可正常并发
- 版本检查能正确识别 GitHub 上的新 Release
- 打包脚本 `build.ps1` 可用，输出 exe、运行包 zip、`build-info.json`

## 四、没有验证 / 需要真机确认的内容

这些改动过但没有充分验证，接手时请优先复测：

1. **单文件模式下的所有功能**：录屏、截图、APK 安装、文件推送、摄像头模式
   （只在文件夹模式下完整测过）。
2. **H.265 编码**：依赖手机编码器，部分机型会失败并回退。
3. **摄像头模式**：scrcpy 的 camera 源，部分机型不支持。
4. **无线配对（Android 11+ 配对码）**：只测过 mDNS 扫描，没测过真实配对流程。
5. **自定义端口**（非 5555）：UI 和参数传递正确，没在真实监听该端口的手机上测过。
6. **全局热键**：注册成功，但没有在真实使用中验证冲突处理。
7. **断线看门狗**：逻辑可跑，没做长时间断网测试。
8. **源码模式与打包模式的差异**：`_MEIPASS` 路径、临时目录释放等。

---

## 五、已知问题与限制

| 问题 | 说明 | 建议 |
| --- | --- | --- |
| 首次启动慢 | onefile 要解压到临时目录 | 可考虑 onefile + UPX 或改回 onedir |
| 杀软误报 | 单文件自解压容易被拦 | 需要代码签名证书 |
| GitHub 国内慢 | 版本检查和下载都可能超时 | 已用网盘兜底；可考虑改用 Gitee |
| 中文输入 | Android 无法直接注入 Unicode | 现有方案：复制 + scrcpy 粘贴 / ADBKeyboard |
| 音频转发 | 需要 Android 11+ 且应用允许 | 文档已说明 |
| `main_window.py` 过大 | 约 4500 行 | 新功能优先拆到 `src/ui/` 独立模块 |
| 主题重建约束 | 切皮肤/字号会重建整个 UI | 新页面必须可重建 |
| 发布脚本在仓库外 | 用 GitHub API 上传，未入库 | 如需自动化可补一个 `tools/publish.py` |

---

## 六、下一步建议（按优先级）

### 高价值、低风险
1. 给 `main_window.py` 拆分：把设备列表、参数卡、日志区拆成独立模块。
2. 补 UI 冒烟测试（能自动开窗、切换页面、截图对比）。
3. 打包产物加版本信息（exe 属性里的版本/公司名），减少误报。
4. 把“发布到 GitHub”写成脚本，避免每次手动操作。

### 中等
5. 设备分组筛选（侧栏按分组过滤）。
6. 会话面板：显示每台设备的延迟、在线时长、录制状态。
7. 截图缩略图预览 + 标注。
8. 设备记忆导入/导出（JSON/CSV）。

### 较大模块
9. 游戏手柄 / 键鼠映射。
10. 局域网网页观看（需显式开启 + 鉴权）。
11. 代码签名与自动更新（若用户重新需要）。

---

## 七、接手时的推荐动作

```powershell
# 1. 环境
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt

# 2. 只读体检：确认能跑
python -m compileall -q app.py src tests
$env:ANDROID_MIRROR_NO_DIALOG='1'
python -m unittest discover -s tests -v

# 3. 隔离数据启动
$env:ANDROID_MIRROR_HOME = "$PWD\.runtime-dev"
python app.py

# 4. 打包
powershell -ExecutionPolicy Bypass -File .\build.ps1
```

先跑通上面四步、确认测试全绿，再开始改代码。

---

## 八、沟通约定

- 用户偏好**直接、少折腾**：不要在他只问“能不能”的时候直接动手改代码。
- 每次交付给：**改了哪些文件 + 测试结果 + 打包结果 + 下载地址**。
- 涉及发布时，注意 `dist/` 是构建产物，不要提交进仓库。
- 发布用 GitHub 仓库 `Ajian920/android-mirror`，tag 格式 `vX.Y.Z`。
