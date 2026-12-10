# 小小公孙灵 · 键鼠互动桌宠

[查看动作预览](preview/directions.jpg) · [下载 Windows 成品](https://github.com/sfgdfgd/xiaoxiaogongsunling/releases/latest) · [查看 Python 源码](main.py)

![鼠标移动时的五个动作方向](preview/directions.jpg)

把角色拖到桌角，移动鼠标可观察右臂位置随之变化。按 Q、W、E、R 等支持的按键，左手切换到对应动作，键位也会高亮。滚轮可调整角色大小。

**实现**　Python、Tkinter 和 Pillow 负责透明置顶窗口与分层动画。程序通过 Windows API 读取光标位置及指定按键状态，从 7 × 7 组右臂姿态中选择画面。

**从源码运行**　在 Windows 上安装含 Tk 的 Python 3.10 或更新版本。在仓库根目录依次执行：

```powershell
python -m pip install -r requirements.txt
python main.py
```

**English**　A layered Windows desktop pet that reacts to keyboard input and mouse position. Open the pose preview, run the Python source, or download the packaged app from Releases.

原创程序代码采用 [MIT 许可](LICENSE)。角色形象、图像、视频与其他美术素材的权利归各自权利方所有，请另行取得复用授权。

Original program code is MIT licensed. Character designs and media are separately licensed.
