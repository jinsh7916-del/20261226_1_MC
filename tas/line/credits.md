# 从中央返回门录到终末之诗

这部分仅在新版同局客户端中生效。已启动的客户端不会自动加载后来构建的 jar。若游戏早于这次构建启动，请先在可靠落点存档，再停止并从该档重开。下文的 `before-exit` 和 `first-clear` 为示例名称。

## 进门前

等龙死亡动画结束、中央返回门实际激活后，在门边安全落地，松键、关闭界面并确认已拾取要保留的掉落。留一档供以后修改进门动作。

```powershell
.\line.cmd status
.\line.cmd save before-exit --pick --note '龙已击杀，中央返回门旁'
```

继续通过正常移动进入中央返回门。收到原版胜利画面时，同局控制器自动停止当前播放、清空待发按键并冻结世界。此时仍须保持窗口可渲染、尺寸不变。F8 和实例内的 STOP 仍可中止录制。

## 收录并返回

主录像保留出现终末之诗界面的第一帧。随后客户端只推进原版界面的滚动时钟，按每帧 50 毫秒从本实例的 OpenGL 后缓冲继续录制 600 帧。此段长 30 秒，覆盖标题和诗文开头。它没有世界输入、额外服务端刻或桌面采集。独立原片位于当前实例的 `credits/window.mp4`，另有 `credits/frames.csv` 和实例根目录的 `credits.json`。

看到 `CreditsScreen` 后运行下列命令。脚本等待独立原片完成，核对世界时钟、背包、帧号及画面是否滚动，通过后才把一次 Esc 交给原版界面。按键记录在同实例的 `events.jsonl` 中。原版客户端正常回到主世界。

```powershell
python.exe -B -X utf8 src/tas/line_credits.py close
.\line.cmd step 20
.\line.cmd status
```

确认主世界已加载、玩家已落地、未持键且背包同步。若还在加载或下落，继续短步观察。保留下一份可编辑的通关存档，然后退出以封口主录像。

```powershell
.\line.cmd save first-clear --pick --note '已录终末之诗，主世界安全落地'
.\line.cmd stop
```

## 验收与导出

```powershell
python.exe -B -X utf8 src/tas/line_credits.py verify --node first-clear
python.exe -B -X utf8 src/tas/line_credits.py export tas/line/First-clear.mp4 --node first-clear
```

片尾导出调用原有 `line_audit` 核对存档继承、逐刻输入、击龙和返回记录，再检查所选分支确实包含这一段界面录制、按 Esc 和主世界重生。导出复用 `line_video` 的逐帧拼接和解码验证，保留 `.inputs.json` 和 `.index.json`。验收不搜索其他尝试补齐素材。

假设全局第 T 刻出现诗文界面，主片只取从出生到 T 的 T+1 帧，对应 [0,T) 的实际输入。T+1 至 T+600 是同一世界刻上的独立界面帧。Esc 及回到主世界后的动作保留在原始事件和通关存档中。导出的电影到诗文开头为止。普通 `line.cmd export` 仍按世界时钟剪辑，可以用来单独查看通关后动作。

导出完成后，建议查看最后约 10 秒，确认文字可见且滚动自然。程序检查尾段有不同画面、时钟无跳号与完整解码，无法替代人工确认文字内容。再做分支时使用新的存档名和输出文件名，保留首通版以及原片、原存档链。
