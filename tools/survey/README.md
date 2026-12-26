# Survey 复核工具

本目录记录 2026-12-23 的实机勘测。项目根目录为 `D:\1_MC_Spdrun`。原始报告在 [本轮报告](../../runs/survey/20261223-164854-468453/summary.md)，原档为 `game\1.16.1\saves\Survey`。同一轮的实验数据保存在 `runs\survey-work\20261223-1639`。

## 只读核验

在项目根目录运行以下命令。第一条核对交付物和存档，并检查报告中各项引用。第二条按委托书附录重新读取已保存、已退出的原档，会创建一个新的时间戳目录，输出基础 HTML 和 JSON，保留原报告。

```powershell
python.exe -B -X utf8 .\tools\survey\check_delivery.py
& .\tools\survey\accept.ps1
```

原生附录由 `TABLE\MC-Survey-Codex.md` 最后一段 PowerShell 原样提取。验收基于 ZIP 的实际坐标、每个区块的 DataVersion、区块坐标和 Status。用 `incomplete` 检查未完成区块。复查历史交付时需保持原存档与归档副本不变。

## 复建本轮补充报告

以下命令针对本轮固定的存档和目录。会更新本轮报告、检查输出和截图，不会进入游戏。第一个脚本要求本轮归档的三份副本和证据文件仍在。浏览器检查调用本机 Node、Playwright 和 Chrome，开箱数据脚本使用 Pillow 校对截图，中文物品名取自本机 1.16 语言文件。原解析器和验收脚本只依赖 Python 标准库。

```powershell
python.exe -B -X utf8 .\tools\survey\verify.py
python.exe -B -X utf8 .\tools\survey\loot.py
python.exe -B -X utf8 .\tools\survey\interactive.py
node.exe .\tools\survey\check-map.cjs .\runs\survey\20261223-164854-468453
```

- `source.py` 指向本次项目、输入与归档目录，并提供单坐标方块读取。
- `verify.py` 复查原档哈希、18 批进度、强加载、区块、方块、结构范围、门框朝向和副本点火状态。
- `loot.py` 从副本 A 采纳 C01–C20，从副本 B 采纳 C21–C38，从副本 C 采纳 M01–M06。C37 与 C38 是同一双箱的两个半箱，共用一张截图。原地牢及村屋箱按坐标匹配，矿车按实体编号及坐标匹配。A 中 C21 箱体损坏的结果不采用。
- `interactive.py` 从保存的原 HTML 重建互动页面，保留原档计数，附加可滚动的全量区块详情、刷怪笼种类、开箱编号和跳转链接。
- `check-map.cjs` 打开磁盘文件，核对所有坐标、切换并点击三个典型区块、验证清单筛选、截图及窄屏布局。

## 本轮桌面操作记录

`window.py` 和 `lab_window.py` 用于受限的 Win32 窗口操作，依赖 Pillow。窗口通过类别、进程、游戏版本及焦点识别。启动器和游戏界面操作按屏幕状态逐步选择，本轮游戏客户区为 1920 × 1080，英文界面，界面缩放为 4。坐标依赖界面和尺寸。只读复核无需启动这些工具。

`create_lab.py` 只从已关闭的专用存档复制出新的 Survey-Lab-20261223，并给复制品单独命名、放入测试函数。脚本核对原档、空手状态和复制前后主要文件哈希。测试函数仅存在于实验副本，允许定点传送、在部分低顶箱上方腾出视线、验证门框。开箱由游戏中的实际右键触发。三个实验批次保存退出后分别归档为 lab-A、lab-B、lab-C，各自的 datapacks 保留了当次实际函数。脚本是最后一次的版本，包含追加的矿车功能。

原始证据包含 `created.json`、`primary-sha256.json`、副本目标表、游戏界面截图和已保存的副本。报告中的 `evidence/sessions.log` 为原生游戏日志按 GB18030 解码、仅选取本任务相关行后转存的 UTF-8 文件。
