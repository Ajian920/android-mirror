# Update Entry / 下载入口说明

当前版本 v1.5.5 的更新方式是 **打开网页手动下载**：程序不会替换自己的 exe。

## 启动弹窗

每次启动会弹出“版本更新”窗口：

1. 后台检查 GitHub 最新 Release，只用来显示状态：
   - 有新版：`发现新版本 vX.Y.Z`
   - 最新：`已是最新版本（vX.Y.Z）`
   - 失败：`暂时无法检查更新`（不影响使用）
2. 主按钮 **打开发布页** → 用默认浏览器打开
   `https://github.com/Ajian920/android-mirror/releases/latest`
3. 下面三个国内网盘作为备用下载。
4. 关闭窗口即可正常使用，不阻断任何功能。

![更新窗口](../screenshots/ui-download.png)

## 链接配置

所有入口集中在 `src/paths.py` 的 `DOWNLOAD_LINKS`：

```python
DOWNLOAD_LINKS = (
    ("direct", "直接更新", "GitHub 最新版本", "https://github.com/Ajian920/android-mirror/releases/latest"),
    ("pan", "光鸭云盘", "国内高速下载", "https://..."),
    ("pan", "夸克网盘", "国内备用下载", "https://..."),
    ("pan", "迅雷网盘", "国内备用下载", "https://..."),
)
```

- 第一项是 GitHub 发布页，对应主按钮“打开发布页”。
- 其余三项显示为“打开链接”。
- 换链接只改这里，重新打包即可，不需要改界面代码。

## 版本检查

- 实现在 `src/selfupdate.py::check_for_release()`。
- 通过 GitHub Releases API 读取最新 tag，与本程序 `APP_VERSION` 比较。
- 只读检查，**不下载、不替换文件**。
- 网络失败一律放行，不弹错误、不阻断。

## 发布新版本

1. 修改 `src/paths.py` 的 `APP_VERSION`，同步更新 `CHANGELOG.md`。
2. 打包：

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\build.ps1
   ```

   产物：`dist\AndroidMirror.exe`、`dist\AndroidMirror-Free-v<版本>-win64.zip`、
   `dist\build-info.json`。

3. 生成源码包：

   ```powershell
   python tools\package_source.py
   ```

   产物：`dist\AndroidMirror-OpenSource-v<版本>.zip`。

4. 在 https://github.com/Ajian920/android-mirror/releases/new 创建 Release：
   - tag 用 `v<版本>`（例如 `v1.6.0`）
   - 上传 `AndroidMirror.exe`、运行包 zip、源码包 zip
   - 在说明里写上 exe 的大小和 SHA256（来自 `dist\build-info.json`）

用户下次打开软件时就会看到“发现新版本”。

## 手动验证

```powershell
python app.py
# 启动后应出现“版本更新”窗口
```

或截图：

```powershell
python tools/capture_preview.py start
```
