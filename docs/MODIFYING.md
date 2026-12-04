# Modifying Guide / 二次开发配方

本文给出最常见的修改路径。所有示例都以 v1.4.0 为准。

## 0. 先跑起来

```powershell
cd android-mirror
python -m unittest discover -s tests -v
$env:ANDROID_MIRROR_HOME = "$PWD\.runtime-dev"
python app.py
```

## 1. 新增一个全局设置

以“显示会话启动时间”为例：

1. `src/config.py` 的 `Settings` 增加字段：
   ```python
   show_session_time: bool = True
   ```
2. 在 `normalized()` 中校验布尔值。
3. 在 `src/ui/main_window.py` 中创建 `tk.BooleanVar`，在设置面板放入 `CheckField`。
4. 在 `_collect_settings()` 中同步：
   ```python
   settings.show_session_time = bool(self.show_session_time_var.get())
   ```
5. 在真正使用它的地方读取 `self.settings.show_session_time`。
6. 添加 `SettingsTests` 断言默认值和非法值回退。

注意：设置必须在“下次启动”也能恢复；只改 UI 变量不写 `_collect_settings` 是最常见的 bug。

## 2. 新增一个 scrcpy 启动参数

1. `src/runner.py` 的 `LaunchConfig` 增加字段。
2. 在 `build_scrcpy_command()` 中拼接参数。
3. 在 `src/ui/main_window.py::start_casting()` 中填充该字段。
4. 在 `tests/test_core.py::CommandTests` 中验证命令里出现该参数。
5. 更新使用说明。

示例：

```python
# LaunchConfig
keep_active: bool = False

# build_scrcpy_command
if config.keep_active:
    command.append("--keep-active")
```

参数名以 `scrcpy --help` 为准。不要假设所有 Android 版本都支持某个参数；必要时检测版本并回退。

## 3. 新增一个设备级字段

设备级字段必须经过 `DeviceBook`，否则不会持久化。

1. `src/devices.py::RememberedDevice` 增加字段。
2. `to_dict()` / `from_dict()` 增加序列化和校验。
3. `DeviceView` 增加展示字段。
4. `build_views()` 从记忆对象复制到视图。
5. 编辑对话框收集字段。
6. `DeviceBook.upsert()` / `rename()` 更新字段。
7. 添加“保存后重新加载”的单元测试。

v1.4 的 `group` 和 `profile` 就是完整例子。

## 4. 新增一个设备操作按钮

1. 在 `src/ui/main_window.py` 的设备信息卡或 `src/ui/toolbox.py` 添加 `RoundedButton`。
2. 编写后台操作函数，使用 `self._post` 回到 UI：
   ```python
   def my_action(self):
       targets = self._selected_online_views()
       if not targets:
           self._notify("请先选择在线设备", kind="warning")
           return

       def work():
           for view in targets:
               ...
           self._post(self._notify, "完成", "success")

       threading.Thread(target=work, daemon=True).start()
   ```
3. 在 `_update_actions()` 中控制按钮可用状态。
4. 在日志中记录成功/失败，不要只弹 toast。

## 5. 新增一个 ADB 命令

在 `src/adb.py::AdbClient` 添加方法，统一走 `_run()`，它已经处理：

- `CREATE_NO_WINDOW`；
- UTF-8；
- 超时；
- 错误文本。

示例：

```python
def reboot(self, serial: str) -> tuple[bool, str]:
    result = self._run(["reboot"], serial=serial, timeout=10)
    return result.ok, result.text or "重启命令已发送"
```

长任务（安装 APK、推送大文件）必须设置合理超时，并在 UI 后台线程调用。

## 6. 新增一个主题

1. 在 `src/ui/theme.py` 的 `THEMES` 中增加 key 和完整 palette。
2. 把 key 加入 `THEME_ORDER`。
3. 设置白名单 `settings.theme` 也要接受该 key（`src/config.py`）。
4. 确保所有新 UI 使用 `COLORS[...]`，不要硬编码紫色/蓝色。
5. 用 `tools/capture_preview.py skin` 截图检查。

主题页会自动从 `theme_choices()` 生成卡片，不需要改页面代码。

## 7. 新增全局热键

1. 在 `src/hotkeys.py::HOTKEY_SPECS` 增加 `(vk, label, description)`。
2. 在 `src/ui/main_window.py::_start_hotkeys()` 增加回调。
3. 回调只做 `self._post(...)`，不要在热键线程操作 Tk。
4. 处理快捷键冲突失败提示。
5. 更新 `docs/ARCHITECTURE.md` 和 README。

## 8. 新增页面

1. 在 `src/ui/` 新建 `xxx.py`，实现 `tk.Frame` 子类。
2. 在 `_build_right()` 的 tab 列表增加 `(key, 标题)`。
3. 创建页面对象并加入 `_frames`。
4. 在 `show_tab()` 中处理刷新/滚动。
5. 确保页面可以在主题重建时重新构造，不依赖旧控件。

## 9. 调试技巧

- 使用 `debug.bat` 启动，保留控制台和 traceback。
- 日志文件：`%APPDATA%\AndroidMirror\logs\android-mirror.log`。
- 隔离数据：`$env:ANDROID_MIRROR_HOME = "$PWD\.runtime-dev"`。
- 查看实际 scrcpy 参数：启动投屏后看日志中的命令行/参数记录。
- 仅测试核心逻辑：
  ```powershell
  python -m unittest tests.test_core.CommandTests -v
  ```
- 截取主窗口：
  ```powershell
  python tools/capture_preview.py start
  ```

## 10. 常见坑

- 在 Tk 线程里直接 `adb.connect` 会卡死界面。
- 只给 `tk.StringVar` 赋值但忘了写回 `Settings`，重启后丢失。
- 在 `_build_ui()` 之外创建控件，主题重建后引用失效。
- 把生成的 `dist/`、`.runtime*`、日志、用户 `devices.json` 提交进仓库。
- 直接改 `devices.json` 而不经过 `DeviceBook`，字段会被下一次保存覆盖。
- UI 控件属性名覆盖 Tk 内部属性（例如 `_w`、`_h`、`_options`），会触发奇怪的 Tcl 错误；使用 `_btn_w` 这类前缀。
