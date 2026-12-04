# Contributing / 贡献指南

感谢你愿意改进 Android Mirror Free。这个项目的目标是保持 **Windows 原生、无需运行时第三方依赖、容易二创**。

## 环境

- Windows 10 / 11 64 位
- Python 3.10+（开发时使用 3.10.11）
- PowerShell 5.1+ 或 PowerShell 7
- 可选：Git、VS Code

运行时代码只使用 Python 标准库。构建和截图工具额外需要：

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
```

## 第一次运行

```powershell
python app.py
```

也可以双击 `run.bat`（`pythonw`，无控制台）或 `debug.bat`（保留控制台和异常输出）。

开发数据默认写入 `%APPDATA%\AndroidMirror`。如果要隔离测试数据：

```powershell
$env:ANDROID_MIRROR_HOME = "$PWD\.runtime-dev"
python app.py
```

## 测试

```powershell
python -m compileall -q app.py src tests
python -m unittest discover -s tests -v
```

测试不要求连接手机，主要覆盖地址解析、记忆库、参数校验、启动命令、主题和自定义 profile。

## 构建发布包

```powershell
powershell -ExecutionPolicy Bypass -File .\build.ps1
```

产物在 `dist\AndroidMirror-Free-v1.4.0-win64.zip`。发布包必须包含整个目录（`AndroidMirror.exe`、`_internal`、`vendor`、`assets`），不能只复制 exe。

## 代码约定

- 目标 Python 3.10；避免仅 3.11+ 可用的语法。
- 运行时不要引入新的第三方包；如果确实需要，请先在 issue 中说明理由。
- 4 空格缩进，行宽尽量 ≤ 100。
- UI 文案中文优先；错误信息要能指导用户下一步操作。
- 所有阻塞的 ADB/scrcpy 调用放在后台线程，通过 `MainWindow._post()` 回到 UI 线程。
- 新设置必须：
  1. 写入 `src/config.py`；
  2. 在 `normalized()` 中校验；
  3. 在 UI 中提供入口；
  4. 在 `_collect_settings()` 中采集；
  5. 添加测试。
- 新设备字段必须经过 `src/devices.py` 的序列化/反序列化，不要直接改 JSON。
- 不要提交 `dist/`、`build/`、`*.spec`、`.runtime*`、`__pycache__`、日志或用户数据。

## 分支与提交

建议：

```text
feat: add group filter
fix: preserve profile after reconnect
docs: clarify wireless pairing
test: cover custom port validation
```

一个 PR 尽量只做一件事。涉及 UI 的改动请附上截图；涉及启动参数的改动请附上日志中的实际 scrcpy 命令行或参数记录。

## 目录导览

- `src/ui/main_window.py`：主窗口编排，最大的文件；新增功能先判断是否应放到独立页面/对话框。
- `src/adb.py`：ADB 命令封装。
- `src/runner.py`：LaunchConfig 与 scrcpy 子进程管理。
- `src/devices.py`：地址、记忆设备、分组/profile。
- `src/config.py`：设置和合法值。
- `src/ui/theme.py`：主题与颜色。
- `docs/ARCHITECTURE.md`：数据流和模块边界。
- `docs/MODIFYING.md`：常见二次开发配方。

## 第三方二进制

`vendor/scrcpy` 包含 Windows 版 scrcpy 5.0.1 和 adb，便于克隆后直接运行。不要把个人 ADB key、设备数据、签名证书或日志提交到仓库。升级 vendor 时同步更新 `THIRD_PARTY_NOTICES.md` 和 `vendor/README.md`。

## 创建你的仓库

在源码目录中：

```powershell
git init
git add .
git commit -m "chore: initial Android Mirror Free source"
git branch -M main
git remote add origin <你的仓库地址>
git push -u origin main
```

`vendor/**` 是二进制文件，推送前请确认你的托管平台允许该体积，或改用 Git LFS/发布附件。

## 行为准则

- 尊重不同设备、系统和语言环境。
- 不提交侵犯隐私的截图或真实用户数据。
- 不把第三方项目说成本项目的官方作品。
- 讨论功能时优先给出可复现步骤和日志。
