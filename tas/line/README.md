# R3 同局回档 TAS

**首通版本叫 `clear`。** [完整 MP4](R3-First-Clear.mp4) · [实测与接点](REPORT.md) · [完整输入](R3-First-Clear.inputs.json) · [原片索引](R3-First-Clear.index.json) · [链核验](clear-audit.json) · [独立归档](R3-First-Clear.zip)

主线保留 52 个命名存档。`head` 随选择改变，`clear` 始终指向本次首通。接着做通关后的动作，用 `.\line.cmd open clear`。重做最后进门动作用 `open victory`，重打龙可从 `open six-ready` 或 `open hide` 开始，改入末前的准备用 `open portal`。每次只开一个实例。

在 D:\1_MC_Spdrun 打开两个 PowerShell 窗口。第一个保持运行，负责串行启动与回收本地游戏进程。第二个操作当前实例。游戏窗口保持原尺寸，键鼠输入由本项目接管，F8 急停。每次重开都新建实例，既不覆盖原世界，也不修改已选档。游戏正常关闭请用 stop，切档用 switch。

## 启动与续写

窗口一（若已构建，可略过第一行）

~~~powershell
.\tas.cmd build
.\line.cmd open head
~~~

等待 READY。head 指向 selected.json 的已选版本。也可以写具体名字如 logs、window、iron、approach。仅从原始副本重新开局用 open birth。窗口二常用命令如下，各行按需单独执行。

~~~powershell
.\line.cmd history
.\line.cmd status
.\line.cmd scan 5
.\line.cmd step 1
.\line.cmd step 2 --period 50
.\line.cmd pause
.\line.cmd clear
.\line.cmd save take01 --note '自定义说明'
.\line.cmd select take01
.\line.cmd switch head
.\line.cmd stop
~~~

step 是追加无新操作的输入，已经按下的键会延续。clear 只清当前持键及排队按键，不推进时间。save 要求存活、落地、已松键、无界面、光标空、双端落点和背包一致。原版位置包在静止后可能要等到下一次定期同步。检查安全后可逐刻等待，或使用 line_route.rest_save，最多追加 22 个有录像的空输入。保存前主动确认关键掉落已入包。save 不会自动选中，除非加 --pick。已命名档不可覆盖。退出前若无需保留试跑，可直接 stop。要紧急停机也可在窗口二执行

~~~powershell
$run = (Get-Content .\tas\line\active.json -Raw | ConvertFrom-Json).run
New-Item -ItemType File -Path ".\runs\tas-step1\$run\STOP"
~~~

可给 step、play 或 draft 添加 `--pause-health 6`，生命降至 6 或以下时暂停，默认阈值为 0。重登后客户端可能还没更新落地标志，若第一条动作需要跳跃，建议先用 `step 2` 让原版状态同步。两刻会照实记录，复用片段里已有等待时无需重复添加。

## 找到要重写的一刻

以下查询不用启动游戏。以村口 t4043 为例，定位结果包括可用存档 `surface`、本段已执行的输入文件、原片的第 176 帧和截图。保存点恰好落在接缝时，保留上段画面，输入从下段取。

~~~powershell
.\line.cmd history clear --to 4043
.\line.cmd locate 4043 --node clear
.\line.cmd locate 26109 --node clear
~~~

在第一个窗口运行 `.\line.cmd open surface`，等 READY 后在第二个窗口运行以下命令。这里先到 t4018，提前 25 刻留出改起跳的空间。原输入只是草稿。遇到警报或随机变化，先看实况再继续。

~~~powershell
.\line.cmd play .\runs\tas-step1\line-store\window\inputs.json --to 151 --mode travel
.\line.cmd status
~~~

持键会跨片段延续。通过 `step`、`play` 或新的 Tape 改走位，落地、松键并核对进度后再另存。要沿用后面一段时，从 [完整输入](R3-First-Clear.inputs.json) 中选源区间，实际运行后才算新进度。如果想回到原来的结果，运行 `.\line.cmd switch clear`。如已另选主线，还可用 `.\line.cmd select clear` 恢复指针。

## 退出后重开旧档，保留当前主线

窗口一启动 .\line.cmd open logs。该档的下一条输入为全局 t676，6 个云杉原木已入包。窗口二先查看原先的两条分支，再开第三条。下面给出一次可独立运行的改写示例。每次再做请使用新的存档名。

~~~powershell
.\line.cmd show east
.\line.cmd show bench
python.exe -B -X utf8 -c "import sys;sys.path.insert(0,'src/tas');from line import run;run(530,583,patch={530:dict(look=[70,8])})"
.\line.cmd status
.\line.cmd save test70 --note '试朝西抛，未选中'
.\line.cmd switch head
.\line.cmd status
.\line.cmd stop
~~~

原版主线指针保持不变。要改用 test70 继续则先 select test70，再 switch head。恢复不自动预热。某些位置重登后客户端首帧未判着地，此时方向键加速度较低。可先 step 2，算作实发输入和画面。落点、背包、血量、食物以集成服实值和存档为准，客户端血量和地面标记可能首刻才刷新。请看 restore-check.json。若重开校验失败，主机终止且原档及已选版本保留，不会自动尝试其他分支。

## 按全局刻改写、定位和导出

~~~powershell
.\line.cmd history --to 700
.\line.cmd switch logs
.\line.cmd play .\tas\line\R3-approach.inputs.json --start 676 --to 729
.\line.cmd status
.\line.cmd stop
.\line.cmd verify head
python.exe -B -X utf8 src/tas/line_audit.py head --out tas/line/verify-copy.json
.\line.cmd export .\tas\line\my-cut.mp4 --node pit --start 620 --to 915
.\line.cmd export .\tas\line\my-run.mp4 --node head
~~~

history --to 按所选继承链列出不晚于指定刻的档。导出的 .inputs.json 可作为下一版草稿。区间为左闭右开，--start 和 --to 以该输入文件起点为 0。要改其中几刻，可以用 .\tas.cmd edit 输入.json 旧起点 旧终点 新文件.json --insert 替换片段.json，再用 play 试跑。插入片段的 t 从 0 算起。没有替换片段时区间将被删除。导出后每段均有实际的输入、原片路径、校验值和帧范围。整段视频第 i 帧显示全局 t=i，接点只保留父段画面，子段从局部第 1 帧接入。先停服以封口原片，另取未用过的输出名。不要把下游存档当作新分支的续接点。

draft 取自未修改的 smooth.json，截在开发交接之前。它和当前全局刻有偏移。比如刚恢复 bench 后，先 step 2 再 .\line.cmd draft 642 753 可复试竖井。普通播放默认加速。赶路可指定 --mode travel，挖掘 mine，贴墙定位 align，交易 trade，战斗 combat。监控说明见 [实时监控](../monitor/README.md)。触发后命令返回码为 2，按键冻结，现场写入本实例的 monitor-*.json。新 play 只执行新指令，旧请求的剩余行不会自动续播。

## 复核与另存首通录像

~~~powershell
.\line.cmd verify clear
python.exe -B -X utf8 src/tas/line_audit.py clear --require-clear --out tas/line/recheck.json
python.exe -B -X utf8 src/tas/line_credits.py verify --node clear
python.exe -B -X utf8 src/tas/line_credits.py export tas/line/clear-copy.mp4 --node clear
python.exe -B -X utf8 src/tas/line_archive.py clear tas/line/clear-copy.mp4 tas/line/clear-copy.zip
~~~

写入文件时选一个未占用的新名字。带 30 秒原版片尾用上面的 `line_credits.py export`。普通 `line.cmd export` 取世界刻画面，适合剪某一段或检查通关后继续玩的动作。如何在新的分支录入片尾见[片尾手册](credits.md)。

归档是本项目的独立备份，含原始出生档、入选存档、对应输入、配置、选中进程的原始录像及实发日志、首通成片、相关源码和逐文件 SHA-256 清单。原片可能含某一父档之后的未采用尝试，成片只使用索引列出的区间。压缩包不包含 Minecraft 本体、依赖缓存、其他分支世界或所有试验资料。日常编辑直接使用现有工程。需要比对备份时解压到单独目录，原始记录含本机绝对路径。

## 同局边界

仅 birth 副本在世界年龄 36、集成服首次逻辑刻前切为普通难度，预热 34 刻。控制从年龄 70 开始，每条输入对应一个服务端刻、一个客户端刻和一帧 20 fps 无声画面。中途恢复只运行登录、加载和网络任务，许可逻辑刻为 0。新模式沿用固定接管、双向本地通道屏障和固定渲染插值，随机流、AI 和区块线程采用原版。F8、STOP、单人、本地、生存及种子限制保留。新时间轴在 Python 和 Java 都禁止 handoff。旧 A/B/C、回归和旧的交接实验入口独立。

每档在 runs/tas-step1/line-store/档名，含 world、checkpoint.json 与 inputs.json。暂存目录 .pending-* 不会被选作节点。每个 JVM 在 runs/tas-step1/日期-line-父档 留下计划、版本、恢复核对、逐刻前态、实发输入、事件、帧索引和 window.mp4。同一 JVM 可以连续留多个档。切分支只取它实际贡献的前缀。旧尝试保留在原片中供复盘，主片不计入放弃的尾段。
