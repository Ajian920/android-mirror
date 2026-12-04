# Development tools / 开发辅助脚本

这些脚本不属于应用运行时依赖，不会被打进 `AndroidMirror.exe` 的 import 图。

## capture_preview.py

生成干净的主窗口截图（使用 Win32 `PrintWindow`，而不是屏幕抓取）。

需要 Pillow：

```powershell
pip install Pillow
```

用法：

```powershell
python tools/capture_preview.py start
python tools/capture_preview.py tools
python tools/capture_preview.py media
python tools/capture_preview.py help
python tools/capture_preview.py about
python tools/capture_preview.py skin
```

脚本会使用独立的 `.runtime-preview` 数据目录，并写入 `screenshots/ui-*.png`。
运行时会短暂启动真实 Tk 窗口，要求 Windows 图形环境。

## make_icon.py

重新生成 `assets/icon.ico` / `assets/icon.png`。需要 Pillow。修改品牌色或图形时使用。

## package_source.py

生成干净的开源源码包（包含源码、vendor、文档、测试、CI 和截图）：

```powershell
python tools/package_source.py
```

输出：`dist/AndroidMirror-OpenSource-v1.4.0.zip`。脚本会排除 `dist/`、`build/`、
`.runtime*`、`__pycache__`、日志和本地配置，并打印 SHA256。

## 注意

- 这些工具只支持 Windows。
- 不要把 `.runtime-preview` 或生成的大图提交进仓库。
- 截图可能包含示例局域网 IP；公开发布前请检查是否需要脱敏。
