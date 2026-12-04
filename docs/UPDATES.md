# Download Links / 下载入口说明

启动窗口里的更新入口集中配置在 `src/paths.py` 的 `DOWNLOAD_LINKS`。
当前顺序：

| 顺序 | 名称 | 说明 | 链接 |
| --- | --- | --- | --- |
| 1 | 直接更新 | GitHub 最新 Release（占位，需替换） | `https://github.com/AndroidMirrorFree/android-mirror/releases/latest` |
| 2 | 光鸭云盘 | 国内高速下载 | `https://www.guangyapan.com/s/1975939898027974709_ashJsuTWuGq_UT-F` |
| 3 | 夸克网盘 | 国内备用下载 | `https://pan.quark.cn/s/6aa3161d4b88` |
| 4 | 迅雷网盘 | 国内备用下载 | `https://pan.xunlei.com/s/VP80Bg1zTMf_iLg1oHXOJ8CEA1?pwd=gigi` |

## 修改链接

编辑 `src/paths.py`：

```python
DOWNLOAD_LINKS = (
    ("direct", "直接更新", "GitHub 最新版本", "https://github.com/<user>/<repo>/releases/latest"),
    ("pan", "光鸭云盘", "国内高速下载", "https://..."),
    ("pan", "夸克网盘", "国内备用下载", "https://..."),
    ("pan", "迅雷网盘", "国内备用下载", "https://..."),
)
```

- 第一个固定是 `direct`，会显示为高亮主按钮“前往更新”。
- 其余用 `pan`，显示为“打开链接”。
- 换网盘时只改这里，重新打包即可，不需要改界面代码。

## 行为

- 每次启动都会弹出下载窗口，不做版本判断。
- 关闭窗口后正常使用软件，不阻断任何功能。
- 点击按钮使用系统默认浏览器打开链接。
- 链接带去的推广参数会原样打开，不会被改写。

## 手动验证

```powershell
python app.py
# 启动后应出现“下载最新版本”窗口，共四条入口
```

或运行截图脚本：

```powershell
python tools/capture_preview.py start
```
