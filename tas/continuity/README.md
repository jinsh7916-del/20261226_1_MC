# R3 第二版 · 同局 TAS

[成片](R3-Continuity.mp4) · [修前修后](Continuity-AB.mp4) · [实发输入](R3-Continuity.inputs.json) · [帧与原片索引](R3-Continuity.index.json) · [成功父链](clear-audit.json) · [实测报告](REPORT.md) · [复核指南](VERIFY.md) · [可编辑归档](R3-Continuity.zip)

Java 1.16.1，种子 1764513580，普通难度，生存模式。原版 [clear](../line/README.md) 和这里的 [选定分支](selected.json) 分别保留。默认 head 依旧指向首通。全片从出生起保留每个选中游戏刻，结尾再录原版诗文界面 30 秒。视频没有音轨。

## 从任一存档继续

在项目根目录打开两个 PowerShell 窗口。第一个负责串行运行本地游戏。如果调整过 Java 源码，先运行 `.\tas.cmd build`。若已有暂停实例，在第二个窗口先确认当前操作是否需要另存，再用 switch 切档。

```powershell
Set-Location -LiteralPath D:\1_MC_Spdrun
$node = (Get-Content .\tas\continuity\selected.json -Raw -Encoding utf8 | ConvertFrom-Json).name
.\line.cmd open $node
```

第二个窗口等到 READY 后再操作。以下命令分开按需执行。switch 放弃当前实例未保存的输入。save 请用全新名称，保留现有两个版本的选择。不要给实验性存档加 --pick。

```powershell
Set-Location -LiteralPath D:\1_MC_Spdrun
$node = (Get-Content .\tas\continuity\selected.json -Raw -Encoding utf8 | ConvertFrom-Json).name
.\line.cmd history $node
.\line.cmd status
.\line.cmd switch clear
.\line.cmd switch $node
.\line.cmd switch v2-six
.\line.cmd scan 5
.\line.cmd step 1
.\line.cmd save next-01 --note '下一轮测试'
.\line.cmd stop
```

存档要求存活、落地、松键、无界面、光标空，且双端位置与背包一致。重开后若地面或位置包未同步，先检查现场，必要时用 step 短步推进。每一步都录入日志和画面。F8 和实例内 STOP 保留。报警后先看 `monitor-*.json` 和 `.\line.cmd status`。用 `.\line.cmd clear` 清键，从合适位置改输入再走。

## 改一段输入

| 要改的环节 | 先打开 |
|---|---|
| 村庄、山坡与河岸 | v2-surface、v2-beds |
| 浇筑、排水和取金 | v2-c04 |
| 烈焰人入口与下界通道 | v2-approach、v2-rod6 |
| 交易与补金 | v2-pair、v2-bid6、v2-cash7 |
| 投珠与建门 | v2-lake |
| 要塞和图书馆 | v2-foyer、v2-portal |
| 重新入末击龙 | v2-six |
| 龙已死，改进返回门的动作 | v2-return |

例如重走下界通道，在窗口一开 `v2-rod6` 或在已有实例上切到它。先查 t13080 的父档、局部输入和原片帧，再把完整输入中的 [12614,13060) 当作草稿走一段。

```powershell
.\line.cmd locate 13080 --node $node
.\line.cmd switch v2-rod6
.\line.cmd play .\tas\continuity\R3-Continuity.inputs.json --start 12614 --to 13060 --mode auto --pause-health 5
.\line.cmd status
```

输入 t 产生画面 t+1。重登后原版怪物、交易、击退、投珠及首次落地状态可能有变化。每次都从实际结果续写，检查准星、手持物和入包，再存新名字。使用 `src/tas/v2_roof.py` 可从刚读入的 v2-six 尝试一次完整进末、搭台与爆床，脚本在击龙、超时或状态不符时交还控制，不会保存或切档。龙死后要等中央门实际出现。收录方法见[终末之诗](../line/credits.md)，保留本轮指针时用普通 save。

## 不开游戏重新导出

目标文件需为新名称。完整输入含诗文出现前所有世界输入。退出诗文后供续写的世界刻另存于末档及该段原日志。

```powershell
$node = (Get-Content .\tas\continuity\selected.json -Raw -Encoding utf8 | ConvertFrom-Json).name
python.exe -B -X utf8 src/tas/line_credits.py export tas/continuity/new-copy.mp4 --node $node
python.exe -B -X utf8 src/tas/line_credits.py export tas/continuity/old-copy.mp4 --node clear
```

归档包括选中存档的世界、实际录制段、日志、成片、工具、运行过的客户端模组和校验和。复用现有项目的 Java、游戏依赖、映射和 Python 环境。请在独立工作目录展开归档，保持当前两个成果目录原样。
