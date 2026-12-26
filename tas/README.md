# 1.16.1 TAS 操作手册

[验收与阶段表](REPORT.md) · [本地录像索引](review.html) · [主时间轴](main.json) · [修订时间轴](shore.json) · [清理与恢复](baseline/CLEANUP.md)

## 直接复跑

在 Windows 64 位 PowerShell 的项目根目录执行。需要 Python 3.11+、JDK 11、已由官方启动器安装的 Java 1.16.1 客户端、公共库和资源。可用 `R3_JDK` 和 `R3_MINECRAFT` 指定 JDK 根目录和官方游戏目录。沿用 [R3 的构建与依赖说明](../src/runner/README.md)。缺失的固定版本依赖由构建器或录像工具获取并核对摘要。保留本机的 `cache/r3`、`TABLE`、`tools`、`data` 及出生检查点。

```powershell
Set-Location D:\1_MC_Spdrun
.\tas.cmd build
.\tas.cmd replay
```

`replay` 从[自然出生检查点](../runs/tas-step1/20261223-233055-996345-spawn/checkpoints/birth/checkpoint.json)复制世界，校验全部文件后启动独立的 800×450 游戏窗口。出生位置、种子和原始背包来自那次新建的生存世界。启动时印出的 `TAS` 路径是本次证据目录。整份输入一次提交。播放结束后保存退出并自动核验。`.\tas.cmd shore` 可另跑增加 53 刻的版本。两者都包含 C37 开发补给，均有实测失败记录。请勿改动游戏窗口尺寸。

- 核验成功要同时查看 `verification.json` 中的 `passed`、`singleSubmission`、`milestones.end` 和 `video.complete`。`result.json` 的 `stop` 仅代表正常停机。读档后的绝对时间会变，工具按相对 tick 驱动。
- 输入被拒绝时进程会打印原因，保留失败时刻的日志。等 `client.log` 的三个维度都完成保存，再用下方命令核验。失败会返回非零退出码。`verify` 默认配主版。核验程序重写衍生报告，保留原始日志、世界和录像。
- [源码与出生存档包](source.zip)包含代码、测试、输入资料、路线、核验所需的勘探 JSON 和 `runs/tas-step1/20261223-233055-996345-spawn/checkpoints/birth`。按相对路径解压到空目录可用于主版和修订版的构建与回放。游戏本体和依赖另需本机环境。录像索引、重编制作稿、旧实验和全套历史测试使用原项目的 runs、Survey 等数据，未重复打包。[文件摘要](SHA256SUMS.txt)供迁移时核验。

```powershell
.\tas.cmd verify 20261223-235335-630037-full-1
python -B -X utf8 src/tas/verify_run.py 20261224-000856-832700-shore-3 --file tas/shore.json --full
python -B -X utf8 src/tas/summarize.py
python -B -X utf8 -m unittest discover -s tests -v
```

## 在同一个游戏里制作

`launch natural` 以种子 1764513580 新建和平生存世界。原版可能选到不同出生点。要对照主时间轴，请用 `restore` 复制 birth。两种入口在初始帧就绪后都保持暂停。下面示例在同一终端使用标签找到刚开的实例。一次只向该实例发一条编辑或播放命令。

```powershell
.\tas.cmd restore .\runs\tas-step1\20261223-233055-996345-spawn\checkpoints\birth --label demo
$id = (Get-ChildItem .\runs\tas-step1\*-demo -Directory | Sort-Object Name | Select-Object -Last 1).Name
.\tas.cmd status $id
.\tas.cmd step $id 1
.\tas.cmd step $id 7
.\tas.cmd save $id before_tree
.\tas.cmd edit tas\main.json 8 539 tree.json --cut
.\tas.cmd play $id tree.json --period 50
.\tas.cmd status $id
.\tas.cmd stop $id
```

首 8 刻没有操作，故示例中从 t8 接入。剪辑工具拒绝覆盖现有输出，重复试验请另起文件名。没有执行 `stop` 时可以离线思考、读状态和修改后续 JSON。暂停期间仍在渲染和处理控制请求，不增加逻辑录像帧。窗口截取游戏后缓冲区，不录桌面。

| 命令 | 含义 |
|---|---|
| `.\tas.cmd launch natural --label newworld` | 另开自然出生实例。可加 `--focus` 在失焦时请求暂停。默认失焦只释放实际按键，下刻按时间轴重建 |
| `status ID`、`step ID 1`、`step ID 120` | 读状态或空走相应逻辑刻。已持有的键会延续 |
| `to ID 400` | 走到未来的绝对 t400。不会自动读取主时间轴 |
| `play ID clip.json` | 以当前 t 作为片段零点，阻塞至片段结束、暂停或命中事件。默认按机器允许的速度播放 |
| `run ID`、`pause ID` | 按 50 ms 目标间隔持续运行，或请求暂停。`run` 立即返回。堵塞的 `play` 可在另一终端暂停。再次 `status` 确认稳定刻号 |
| `--period 100`、`--period 0` | 附在运行、单步或播放命令后，目标约 10 刻每秒或尽快执行。实际受渲染、编码和服务端等待限制 |
| `step ID 500 --until "@target.json"` | 最多推进 500 刻，每刻完成时检查顶层字段是否全部相等。也可用于 `play`。若起点已满足，会在首个检查处停止 |
| `scan ID "167,51,-320,6"` | 以给定坐标和半径读取客户端已有的非空气方块、朝向和流体级别。半径 0 至 32，未载入区域不能据此判作空气 |
| `watch ID "@points.json"` | 此后每个状态附加指定坐标的方块。跨维度后坐标按当前世界解释 |
| `clear ID` | 暂停时清空逻辑持键及实际键。会改变后续运行条件 |
| `save ID label`、`restore PATH --label branch` | 暂停时强制保存并复制到新检查点，再由该目录新开试验分支 |
| `stop ID` | 松键、结束视频、记录结果、关闭单人实例。紧急停止使用窗口 F8 或在本次实例根目录新建空文件 `STOP` |

表中省略了命令前缀 `.\tas.cmd`。`ID` 可用目录名或完整目录路径。事件和方块列表均为 UTF-8 JSON。下列 PowerShell 示例可直接生成两个参数文件。

```powershell
'{"dimension":"minecraft:the_nether","screen":""}' | Set-Content -Encoding ascii target.json
'{"points":[[165,51,-321],[167,51,-320],[168,52,-320]]}' | Set-Content -Encoding ascii points.json
```

需要手工紧急停止时执行 `New-Item -ItemType File -Path ".\runs\tas-step1\$id\STOP"`。实机已测 STOP。F8 由键盘钩子处理，未另做物理按键复测。控制模式屏蔽键鼠对游戏的其他操作。长暂停没有整局超时，普通非播放请求仍有 60 秒应答超时。退出时会核对原版保存日志。

## 时间轴、剪辑和重放

`length` 是实际要执行的刻数。`commands` 中的 `t` 从零开始，按升序排列，同刻只写一行。没有新动作的刻可省略。`sections` 是章节索引，`split` 是流程 A 的结束刻，二者只供查看。下面的片段转向后前进 5 刻，在第二刻跳跃。

```json
{
  "length": 8,
  "commands": [
    {"t": 0, "look": [90.0, 12.0], "ops": [["hold", "key.forward", true]]},
    {"t": 1, "ops": [["tap", "key.jump"]]},
    {"t": 5, "ops": [["hold", "key.forward", false]]}
  ]
}
```

每刻先恢复上一刻仍持有的键，再设置绝对 `look`，最后按 `ops` 数组顺序提交。按键由原版输入循环消费。准星射线在提交点前已计算，精确放块、挖掘和开箱至少提前一刻转向。同刻改变多个移动键的结果由最终键位决定。不要把点击后的服务端反馈当成同刻可见。

- `["tap","key.use"]` 发送一次使用。`["hold","key.attack",true]` 开始挖掘，传 `false` 松开。另有 `key.forward/back/left/right`、`key.jump`、`key.sprint`、`key.sneak`、`key.hotbar.1` 至 `key.hotbar.9`、`key.inventory`、`key.swapOffhand`、`key.drop`。拾物靠真实移动与等待。
- `["click_slot",36,0,"PICKUP"]` 按当前实际容器的槽号、按钮、原版动作点击。可用 `QUICK_MOVE`、`PICKUP_ALL`、`THROW` 和 `SWAP`。SWAP 的按钮为零基快捷栏 0 至 8 或副手 40。`["close_screen"]` 关闭真实背包、工作台、熔炉或箱子。先查 `screen/slots/syncId/cursor`，背包索引和界面槽号不是同一编号。无实际界面时操作会被拒绝。
- `{"t":10149,"handoff":"C37"}` 是主版唯一开发补给，必须独占该刻。代码限制为本地单人生存、C37 两格内、箱仍存在、落地和库存合规，单局仅一次。该行不是普通玩家按键。它不能用来执行任意命令。

```powershell
.\tas.cmd edit tas\main.json 10682 10852 west.json --cut
.\tas.cmd edit tas\main.json 5496 5496 with-extra.json --insert extra.json
.\tas.cmd edit tas\main.json 5496 5528 replaced.json --insert extra.json
.\tas.cmd edit tas\main.json 5496 5528 deleted.json
```

范围按左闭右开解释。插入、删除和替换会重排后续刻号，输出播放必需字段并使旧章节和观测失效。先剪出要移动的区间，删除原段，再在调整后的刻号插入。被暂停打断的请求不会自动接着播放剩余命令。用 `status.t` 减去原请求开始刻，剪出余段重新提交。剪辑不重建起点的持键、视角和世界，必须保有原现场或从更早的存档重放到切点。读档保留世界 NBT，网络队列、按键、随机过程、载入推进和瞬时碰撞并不精确复原。建议从静止、空手光标、已松键且界面关闭的位置存档。做分支时请保留原实例。

## 复核样本与代码入口

```powershell
python -B -X utf8 src/tas/cast_case.py check-c04
python -B -X utf8 src/tas/cast_case.py check-no-jump negative
python -B -X utf8 src/tas/cast_case.py check-both neutral
python -B -X utf8 src/tas/return_natural.py --aligned --play
```

首条从历史 C04 预置副本起步，完成比对后继续过门并暂停，需用 `stop` 退出。第二条删去起跳，第三条在 C04 开发副本一次提交两个样本所在的连续路线。末条只跑自然世界 C37 检查点后的 B 段。已有匹配起点时可直接 `play ID c04` 或 `play ID west`，读取 TABLE 中的命令。不要在出生点直接套用局部片段。

[desk.py](../src/tas/desk.py) 提供 `launch/ask/save`。Python 可以直接调用 `ask(folder,'play',length=8,commands=[])`。文件接口通过实例内的 `request.json` 和独立应答文件工作。[edit.py](../src/tas/edit.py) 剪辑，[author.py](../src/tas/author.py) 在暂停时生成草稿，[main.py](../src/tas/main.py) 从制作日志重建候选并启动回放，[shore.py](../src/tas/shore.py) 生成修订版。`python -B -X utf8 src/tas/main.py compile` 会重写 `authored-A.json` 和 `main-A.json`，另写 `candidate.json`。正式回放直接读已冻结的 JSON，不需要重新编排。

[时钟和单人边界](../src/fabric-client/java/r3/Tas.java) · [原版操作](../src/fabric-client/java/r3/TasIO.java) · [客户端钩子](../src/fabric-client/java/r3/mixin/ClientHooks.java) · [集成服钩子](../src/fabric-client/java/r3/mixin/TasServer.java) · [录像](../src/fabric-client/java/r3/Recording.java) · [存档、时钟与录像核验](../src/tas/verify_run.py)
