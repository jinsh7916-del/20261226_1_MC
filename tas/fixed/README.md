# R3 固定世界实验手册

[实测结论与逐局表](REPORT.md) · [随机源清单](random.md) · [主版历史回归](history.json) · [录像对照](review.html)

## 复跑

使用本项目原有 Minecraft Java 1.16.1、Fabric Loader 0.16.14、本机 Yarn build 21 映射、JDK 11、Python 3.11 以上和已校验的依赖。在 PowerShell 进入项目目录。先执行离线校验和构建。

```powershell
Set-Location -LiteralPath 'D:\1_MC_Spdrun'
Get-FileHash -LiteralPath .\tas\main.json -Algorithm SHA256
python.exe -B -X utf8 -m unittest discover -s tests -v
python.exe -B -X utf8 src/tas/fixed_compare.py --history --out .\cache\r3\history-check.json
.\tas.cmd build
```

下面的命令会打开独立游戏窗口。保留 800×450 尺寸，不要手动调整窗口。各组只允许本地集成服、和平生存、同一自然出生档。每次启动前先对原件和副本各自逐文件校验，另检查完整时间轴和交接行。每局只发一次 play，所有局按 `--order` 从左到右串行启动，前一 JVM 完成停机和核验后才会启动下一局。终端中的 Batch 行给出批次路径。

```powershell
python.exe -B -X utf8 src/tas/fixed_batch.py --tape main --order CCCCCAABB --label replicate
$main = Get-ChildItem .\runs\fixed-world -Directory -Filter '*-replicate' | Sort-Object Name | Select-Object -Last 1
python.exe -B -X utf8 src/tas/fixed_integrity.py --batch $main.FullName --out (Join-Path $main.FullName 'integrity.json')
python.exe -B -X utf8 src/tas/fixed_compare.py --batch $main.FullName --out (Join-Path $main.FullName 'compare.json')
python.exe -B -X utf8 src/tas/fixed_case.py $main.FullName --out (Join-Path $main.FullName 'case.json')
```

单独复核两局时用以下命令。输入参数为两个目录，比较工具不连接运行中的游戏。

```powershell
$trials = (Get-Content -Raw -Encoding UTF8 (Join-Path $main.FullName 'summary.json') | ConvertFrom-Json).trials
$ref = Join-Path '.\runs\tas-step1' $trials[0].run
$other = Join-Path '.\runs\tas-step1' $trials[1].run
python.exe -B -X utf8 src/tas/fixed_compare.py $ref $other --out (Join-Path $main.FullName 'pair.json')
```

确认主版 C 组的稳定范围后，保持 JAR 和环境不变，另开独立批次。

```powershell
python.exe -B -X utf8 src/tas/fixed_batch.py --tape smooth --order CC --label candidate
$smooth = Get-ChildItem .\runs\fixed-world -Directory -Filter '*-candidate' | Sort-Object Name | Select-Object -Last 1
python.exe -B -X utf8 src/tas/fixed_integrity.py --batch $smooth.FullName --out (Join-Path $smooth.FullName 'integrity.json')
python.exe -B -X utf8 src/tas/fixed_compare.py --batch $smooth.FullName --out (Join-Path $smooth.FullName 'compare.json')
```

- 调试可单独指定 `--order C --debug-ticks 680 --label debug`。这会截取前缀，批次标记 `formal=false`。不要将前缀计入正式样本。
- 不传实验开关时仍可执行 `.\tas.cmd replay`。保持原 `tas.cmd`、原回放入口、按键和容器操作、C37 双侧守卫、F8 与实例目录 STOP 急停。急停或超时会停止批次，保留目录。脚本的成功退出只表示实验完成，路线成败看每局 `verification.json` 与 `singleSubmission`。
- 原核验会写文件。复核历史原件请用上面的只读比较器，避免在旧目录运行会写入的脚本。

## 运行方式

| 组 | 接管与运行条件 |
|---|---|
| 无开关 | 常规播放器。额外采样与世界控制关闭 |
| A | 原版客户端就绪后申请接管。启用同一套服务端记录 |
| B | 只固定接管。首次集成服逻辑刻前拦住世界推进，允许本地登录、任务与区块准备。加载完成后推进固定的 34 对客户端和服务端逻辑刻。随机源保持原样 |
| C | B 的接管加随机流隔离、区块与实体顺序控制、逻辑寻路时钟、逐刻本地网络同步和固定渲染插值。包含多种控制，不能从 B/C 得分差单独推算某一个随机源的效果 |

所有实验组共用一个构建，渲染帧率上限参数 260，受控期间轮询许可周期 2 ms。默认播放器仍为 90 和 5 ms。轮询不签发逻辑刻，录像仍每逻辑刻一帧、20 fps、无声。只在本地 `restore` 试验副本、实例标记与批次登记存在时激活。默认回放不传 `-Dr3.fixed`。

选择 34 的依据是历史主 3 和 5 均从世界年龄 70 接管，原件出生年龄为 36。B/C 在连接阶段先设置等同原客户端视距的服务端半径，确认玩家同步和出生点周围 3×3 客户端区块到位、服务端允许玩家更新。预热结束检查实际年龄、逻辑刻、位置和界面。没有改写世界时间、出生位置和玩家速度。接管等待 120 秒、区块任务排空 60 秒、本地通道屏障 10 秒设有失败保护。启动器另限就绪 150 秒、完整 play 900 秒，超时保留日志。

C 的区块生成、光照与优先级任务使用串行执行器，在逻辑刻前后处理原版队列。按固定预算处理卸载，区块票据仍由游戏发放。实体更新在原版迭代器取得前按 UUID 排序，保留更新资格、载具与乘客、移除、碰撞等原有分支。网络屏障在本地两端事件队列和接收方逻辑线程排入标记，确保本拍已发本地包先处理。C 将受控渲染插值设为 1，避免界面打开时准星保留墙钟插值。完整调用点见[随机源清单](random.md)。

## 如何读证据

1. `runs/fixed-world/<批次>/freeze.json` 在首个 JVM 前写入，含原件、顺序、环境、JAR、脚本和启动参数。每局目录在 `runs/tas-step1` 下。`fixed-run.json` 提供路径、散列、实发前缀、退出和证据检查，`control.json` 记录实际接管条件。失败时 `result.json` 是退出状态，`states.jsonl` 可能额外保留一行被拒输入的前态。
2. 客户端 `states.jsonl` 的 t 为输入 t 作用前。原有投影范围是玩家包围盒外扩 12 格。暴露的实体运行编号仅供本局调试。跨局比较将附近生物和掉落作为多重集，剔除运行编号、焦点、墙钟和渲染计数。除完整准星 hit 外，另列无界面时的 gameplayHit 与忽略交点的 target。
3. `warmup.jsonl` 从 −34 到 −1，`server.jsonl` 的 0 为接管态，k>0 为输入 k−1 对应的集成服 tick 返回处。服务端取玩家包围盒外扩 24 格、同维度的现有实体，另记该维度全部投射物。读取已存在的实体、背包、界面、已完成区块 future，不请求新块，不抽样随机数。交互记录来自服务端处理的挖掘与方块使用包，准星以客户端为准。
4. `mobs` 每行依次为种类、UUID、脚位、速度、年龄、着地、血量。`behavior` 以 UUID 对应目标、导航目标、路径目标及进度、非核心活动、运行任务、实际感知调用、禁用 AI 标志、朝向。猫羊主要用普通目标 AI，不以大脑感知次数判断是否活动。`contacts` 是涉及玩家的 `pushAwayFrom` 调用，含玩家速度前后值，不代表所有几何接触。`lifecycle.jsonl` 按实际顺序记录载入、首次真实更新和卸载，主采样按 UUID 稳定排序。
5. `chunks.jsonl`、`order.jsonl` 仅在摘要变化时写明细。显示的 SHA-256 为无填充 Base64。区块用 `BlockPos.asLong(chunkX,level,chunkZ)` 打包，1/2/3 分别代表边界、方块更新、实体更新三级中已就绪的最高一级。更新顺序按实际进入 `Entity.tick` 或 `tickRiding` 的 UUID 记录。区块统计不含尚未就绪的临时生成块。可用 `fixed_compare.chunk` 解码。
6. 逐字段保留双精度数值，各自计算摘要并逐刻比较。首差为空只表示共同有效前缀内没有观察到差异。N 个实发输入对应 N 个客户端前态和 N+1 个服务端边界，拒绝行独立核对。若某物种覆盖刻数为零，空数组相等不能作复现证据。原 `verify_run.audit(...,full=True)` 仍检查录像解码、世界存档、输入和补给，截断局的整片验收必然失败。

## 调研依据

- [TASmod Alpha 9 发布说明](https://github.com/MinecraftTAS/TASmod/releases/tag/Alpha9) 提供登录期暂停、同步逻辑刻、初始种子与失步提示的设计。此处继续用本机 1.16.1 集成服，没有安装其 1.12.2 模组。
- [KillTheRNG](https://github.com/MinecraftTAS/KillTheRNG) 按调用点整理随机性并用 Mixin 分流。本实验按路线影响选取子集，保留后续正常消耗。
- [Java 11 Random](https://docs.oracle.com/en/java/javase/11/docs/api/java.base/java/util/Random.html) 解释了初值和调用序列共同决定输出。日志同时记录来源、消耗和顺序摘要。
- [Deterministic Lockstep](https://gafferongames.com/post/deterministic_lockstep/) 提供按相同步长检查状态的思路。本轮比较实测字段，没有覆盖完整世界状态。
