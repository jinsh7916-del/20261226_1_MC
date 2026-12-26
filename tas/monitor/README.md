# 同局实跑监控

同局入口默认在每次发输入前检查当前画面、按键和背包。触发后，本刻操作尚未执行。暂停会松开物理按键，时间轴的持键仍在 `held` 中，必要时用 `["hold","key.forward",false]` 等操作松开。先读取当前状态，再改输入续走。暂停后重新提交仍有问题的操作会再次触发检查。

## 查看现场

在项目根目录打开 PowerShell。若当前实例有异常，以下命令读取最近一次的原因、未执行的输入、前后位置和障碍。

```powershell
$run = (Get-Content tas/line/active.json -Raw | ConvertFrom-Json).run
$dir = Join-Path runs/tas-step1 $run
$event = Get-Content (Join-Path $dir monitor.jsonl) -Tail 1 | ConvertFrom-Json
$incident = Get-Content (Join-Path $dir $event.file) -Raw | ConvertFrom-Json
$incident | Select-Object global,local,frame,reason,safeCheckpoint,mode,feet,velocity,held,waypoint
$incident.clearance | ConvertTo-Json -Depth 4
$incident.history[-1].proposed | ConvertTo-Json -Depth 8
$incident.history[-1].state.nearbyBlocks | ConvertTo-Json -Depth 4
$incident.history | Select-Object global,@{n='feet';e={$_.state.feet}},@{n='held';e={$_.state.held}}
```

每条故障记录最多 61 帧。实例内 `window.mp4` 从第 0 帧起算，`local` 对应原片中 `local / 20` 秒。状态帧 t 反映输入 t−1 的结果。实际执行的输入见同目录的 `inputs.jsonl`，故障末行的 `proposed` 尚未执行。编码器正常退出后再看末尾。

`clearance.current` 显示玩家所在列，`clearance.front` 根据当前朝向和方向键取相邻一列。`pos` 为脚部方块的绝对坐标，`support`、`feet`、`head` 和 `jump` 依次列出下方、脚部、头部和再上方一格的实际方块名。未按方向键时两列相同。窄角、门、台阶等位置还要结合 `nearbyBlocks` 与实录看碰撞范围，不能仅凭名字判断可通行性。`nearbyBlocks` 的前三列是相对脚下方块的偏移。

## 调整检测

除显式关闭监控的 `off` 外，`auto`、`travel`、`mine`、`align`、`wait`、`trade`、`combat` 都按实际动作检查移动。只切换模式或把行走拆成多个短播放请求，不会清除已经发生的碰撞。为方便复核，应按用途选择模式，尤其是明确的短时贴墙定位。

| 现场 | 处理 |
| --- | --- |
| 持方向键赶路 | 最近 10 刻中至少 8 刻水平碰撞、每刻水平位移不足 0.055 格，当前仍受阻即停。四次慢碰撞先写 `monitor-notes.jsonl`。 |
| `align` 或潜行定位 | 先提示，连续 14 刻慢碰撞才停。`travel` 下潜行使用普通门槛。 |
| 挖掘、持攻击或使用、受击 | 放宽移动检查，避免把掘进时等待方块破坏、举盾等误判为赶路。连续慢碰撞达 40 刻且当前未在破坏方块时仍会拦截持续交互。 |
| 单纯等待、开界面或水中 | 没有持方向键、打开界面、涉水时重置本段移动检查。 |
| 沿墙移动 | 连续 10 刻碰撞先记一条提示。连续 16 刻朝按键方向的累计位移投影小于 0.45 格，且高度变化不足 0.4 格时暂停。 |
| 跳不起来或反复折返 | 最近最多 30 刻两次顶头且净水平位移小于 1.1 格，或 30 刻中明显反向至少 4 次、路程超过 1.5 格却仅移动不到 0.7 格时暂停。 |

有明确目的地时，可在播放 JSON 顶层加 `"waypoint":[x,z]`，用 `.\line.cmd play 路段.json --mode travel` 执行。也可在 Python 里直接把路点交给播放函数。下例要求玩家站稳且路径平坦通畅，`x`、`z` 为这段目标坐标。

```python
from line import play, status
from line_motion import walk_to

def walk_checked(x, z):
    return play(walk_to(status(), x, z), mode='travel', waypoint=[x, z])
```

连续移动 30 刻后，若仍在目标 1 格外、这段期间靠近不足 0.15 格，监控将暂停。绕路时可分段设中间路点。调用 `line_fight.action` 的默认模式为 `combat`，也可传入 `mode='travel', waypoint=[x, z]`。非战斗操作如等交易无需硬性指定掉落结果，可在拾取后检查。

无界面点击、在界面内发送普通按键、手持木棍攻击圆石等会自动中断。其他动作可以在 `commands` 的任意一行加 `expect`。先前一刻的输入已生效，本行的转头、选槽、点击尚未执行。检查开箱结果时，给打开后的行加检查。检查目标时，给对准后的行加检查。`items` 按背包合计最少数量，`slot` 按当前界面槽号和物品名，`target` 和 `targetPos` 读取准星命中的方块和坐标。其余字段按同名状态精确匹配。

## 村庄的铁镐

[可选检查行](smooth-guards.json) 的刻号按原始 `tas/smooth.json` 的节次，目标参考旧记录 `20261223-235335-630037-full-1` 的同名路段。只包含期望，没有操作，不能作为输入独立播放。可把所需行的 `expect` 加到草稿的对应动作上。剪掉或加长路段时随动作一起移动这些检查。箱子里的物资、位置或路段已变时按当局情况修改预期。

下面的 PowerShell 命令在项目根目录生成一份独立草稿，保留原始操作，截到进入下界之后。可重复使用生成的 `checked.json`。若该文件已经存在，脚本会拒绝覆盖。

```powershell
@'
import json
from pathlib import Path
p = Path('tas/monitor')
clip = json.loads(Path('tas/smooth.json').read_bytes())
rows = {r['t']:r for r in clip['commands'] if r['t'] < 7779}
for guard in json.loads((p/'smooth-guards.json').read_bytes()):
    rows.setdefault(guard['t'], {'t':guard['t']})['expect'] = guard['expect']
with (p/'checked.json').open('x',encoding='utf8') as out:
    json.dump(dict(length=7779,commands=[rows[t] for t in sorted(rows)]),out)
'@ | python -B -X utf8 -
```

例如当前已到原草稿对应的 t3532，工作台打开、准备合成铁镐，可用 `./line.cmd play tas/monitor/checked.json --start 3532 --to 3565`。它从本局当前状态开始发原草稿区间 [3532,3565) 的输入。出现报警时记录中的 `global` 是实跑刻号，输入草稿的索引可能与它不同。刻意贴墙可在命令末尾加 `--mode align`。核对现场用 `./line.cmd status` 和 `./line.cmd scan 4`。

原草稿 t3546 处先看工作台和背包。若工作台槽 43 已是铁镐，保持原输入。若槽 36 是铁镐、槽 43 是木棍，且光标空，下面两行可替代原来的两个等待刻。第二行只检查结果。已经关闭工作台时槽位编号会变，不能沿用这次交换。

```json
[
  {"t":3546,"expect":{"screen":"CraftingScreen","slot":[36,"iron_pickaxe"],"cursor":["air",0,0]},"ops":[["click_slot",36,6,"SWAP"]]},
  {"t":3547,"expect":{"screen":"CraftingScreen","slot":[43,"iron_pickaxe"]}}
]
```

工作台关闭后，玩家界面槽 42 对应快捷栏索引 6。开村庄第一间房前可用 `"expect":{"hand":"iron_pickaxe","target":"cobblestone"}` 复查。普通背包快捷栏索引、界面槽号、按键名分别是 `6`、`42`、`key.hotbar.7`。

## 离线回归

`python -B -X utf8 tests/test_monitor.py` 在已构建的客户端 jar 上调用实际监控器，无需打开游戏。原始记录只读，诊断输出写入临时目录。测试覆盖旧版 smooth 的木棍误挖、碰撞、缺少容器、缺少物资及同刻重提。碰撞用例只在测试进程中忽略后续错误攻击，避免同一错误掩盖位移检测。

第二组回归按首通 `R3-First-Clear.index.json` 的 17 段原片读取实发输入、状态和请求模式。共有 26,614 个入选输入刻，其中 16,182 刻标记为 `combat`。按半开区间只计入贡献输入的 975 个请求。另有 15 个从某段截止刻才开始的请求，均没有贡献入选输入。

| 原版状态刻 | 用新版监控离线检查的结果 |
| --- | --- |
| t5237、t5511 | 爬坡和沿墙仍有进展，记碰撞提示，允许继续。 |
| t9634、t13899 | 检出下界通道里继续顶墙。 |
| t13938 | 前方 (37,50,71) 是下界砖，头部一格空气，跳跃位仍是下界砖。先处理脚边再试前进。 |
| t21799 | 玄武岩短时定位仅提示，接着转向离墙。 |
| t23749、t24225 | 检出要塞顶墙。后者前方脚部是裂纹石砖。 |

离线回归为检查整条旧路线，在每次暂停后强制继续读取历史原输入，因此 t13946 会对同一处 20 刻的受阻再次报警。实跑中应先看现场、改变动作或退回安全档。测试还单独覆盖切换模式、定位超时、连续挖掘、短时举盾、低顶、沿墙磨蹭、往返抖动和路点进度。上述原版时码仅用于回归断言，不参与运行时判断。
