# Minecraft 自动速通 · P1 地图生成与勘测委托书

**执行对象**　具备本机项目读写和游戏操作能力的 Codex  
**项目根目录**　`D:\1_MC_Spdrun`  
**本轮目标**　用 Java 版 1.16.1 创建勘测专用世界，自动加载六处目标区域，取得真实区块数据，交付可复核的资源清单、交互地图及补测记录。

> 收到本文件后直接执行。建图、安装数据包、运行勘测、退出存档、导出和验收均由你负责。用户无需手动跑图。先读取项目现状，复用已有成果。涉及账号登录、操作系统授权或当前环境无法控制的界面时，只申请必要的那一步，并继续能独立完成的工作。

## 一　范围与输入

本次只操作专用勘测世界。保留已有游戏配置和其他世界，尤其是练习与正式速通存档。不要在正式世界启用勘测数据包。暂不做自动战斗、完整路线执行和录像。

| 项目 | 约定 |
|---|---|
| 版本与种子 | Minecraft Java Edition 1.16.1，数据版本 2567，种子填 `1764513580` |
| 安装配置 | `Speedrun 1.16.1`，游戏目录 `D:\1_MC_Spdrun\game\1.16.1` |
| 勘测世界 | `Survey`，创造模式，允许作弊，默认地形，开启生成结构，原版世界生成 |
| 计划存档 | `D:\1_MC_Spdrun\game\1.16.1\saves\Survey`，若实际目录不同，记录并全程使用实际目录 |
| 勘测数据包 | `D:\1_MC_Spdrun\TABLE\MC-Survey-1764513580.zip`，24,080 字节，保持 ZIP 格式 |
| 解析器 | `D:\1_MC_Spdrun\TABLE\MC-Survey-Report.py`，17,745 字节，Python 3.11+ 标准库 |
| 输出 | `D:\1_MC_Spdrun\runs\survey\<本次时间戳>\`，每次独立保存 |

交接时已核对两个输入文件，根目录的 `check.cmd --no-pause` 通过，独立游戏目录下尚无存档。数据包命令做过 1.16.1 语法检查，报告程序和附录做过模拟存档测试。**真实世界的建图、强加载、落盘和资源结果均待本轮验证。** 执行时以本机最新状态为准。

## 二　勘测范围

下表的 X、Z 是定位搜索窗口的预测值。实际出生点以 `level.dat` 为准，各资源需从已生成区块取得 X、Y、Z。

| 批次 | 维度 | 目标 | 中心 X, Z | 区块窗口 | 重点产物 |
|---|---|---|---|---|---|
| 01 | 主世界 | 出生点周围 | 176, −144 | 7 × 7 | 实际出生点、附近熔岩源与可利用物资 |
| 02–05 | 主世界 | 平原村庄 | 272, −224 | 11 × 11 | 床、干草捆、箱子及已结算物品 |
| 06 | 主世界 | 废弃传送门 | 160, −336 | 7 × 7 | 黑曜石与哭泣的黑曜石分布、熔岩源、箱子 |
| 07–10 | 下界 | 下界要塞 | 48, 80 | 13 × 13 | 烈焰人刷怪笼的实测坐标，区分其他刷怪笼 |
| 11–14 | 下界 | 猪灵堡垒 | −160, 32 | 11 × 11 | 金块分布与容器，核实是否适合交易 |
| 15–18 | 主世界 | 主世界要塞 | −1340, 692 | 15 × 15 | 末地门框、已填眼数、空位与传送门方块 |

窗口有重叠。以维度、区块 X、区块 Z 为联合键，去重后主世界 **428** 个、下界 **290** 个，共 **718** 个目标区块。资源按维度、方块坐标及类型去重。此口径只覆盖上述窗口。

## 三　执行步骤

### 1. 确认环境并创建世界

1. 将项目根目录设为当前工作目录。读项目内适用的说明、配置和两个输入文件。执行下列预检，确认目标路径可写及启动器选中的实例正确。
2. 使用当前已登录的官方启动器，通过可用的桌面控制或本地自动化启动指定版本。操作前确认窗口和焦点，核对主菜单版本。不要读取、复制或输出登录令牌。
3. 若没有目标存档，按上表创建 `Survey`，首次进入后保存并退出至标题界面。确认生成的目录中有 `level.dat`。若已有同名世界，先核对版本、完整种子、模式及用途。无法确认该世界专用于勘测时保留原存档，另建唯一名称的勘测世界，更新下文的 `$SaveName`。
4. 若当前环境仅能操作终端，先检查是否有已获准使用的本机桌面控制方式。确实无法操作时，报告卡在哪个界面及所需的最小协助。数据包入口检查创造模式玩家 `@s`，无玩家的服务器控制台无法直接通过该检查。

```powershell
Set-Location -LiteralPath 'D:\1_MC_Spdrun'
& '.\check.cmd' --no-pause
Get-Item -LiteralPath '.\TABLE\MC-Survey-1764513580.zip', '.\TABLE\MC-Survey-Report.py'
python.exe --version
```

### 2. 安装数据包并启动

- 在目标世界关闭时，将 ZIP 原样复制到该存档的 `datapacks` 子目录。保留 `TABLE` 中的原件。同名且内容相同可直接复用，若内容不同，先保留副本并查明差异，避免同时启用两份同名函数。
- 重新进入勘测世界。由创造模式玩家依次执行下列命令。先核对 `/seed` 输出和数据包启用状态。只在确认种子与世界无误后执行最后一行。

```text
/seed
/datapack list enabled
/function mcsurvey:start
```

### 3. 等待、释放与保存

- 观察聊天提示或该实例的 `logs\latest.log`，记录各批次进度。任务依靠游戏刻推进，每批最多请求 64 个目标区块。让游戏持续运行，避免切出导致单人世界暂停。正常 20 TPS 下预设调度时长约 81 秒，卡顿会延长实际耗时。
- 看到“加载批次已完成”后，在主世界、下界分别核对本任务的强加载是否释放。可执行 `/execute in minecraft:overworld run forceload query` 和 `/execute in minecraft:the_nether run forceload query`。没有强加载区块时，命令也可能显示空结果提示。
- 保存并退出至标题界面，等存档写入完成。分析时只读存档，报告写在存档外。不要对仍在写入的世界出具最终结果。
- 如要中止，由玩家执行 `/function mcsurvey:stop`。保留日志和当前进度，检查残留。禁止用 `/forceload remove all` 清除其他任务的区块。

## 四　验收与补测

先运行附录中的一体化命令。它调用已有解析器，再从数据包独立重建目标区块集合，逐项核对报告。解析器退出码为零只说明生成了文件。

| 遇到的情况 | 执行动作 |
|---|---|
| 找不到函数 | 核对实际存档目录、ZIP 根层的 `pack.mcmeta` 与数据包启用状态。必要时重新加载并查阅日志。 |
| 数据包报已有强加载，或批次停滞 | 先排除游戏暂停。核对当前批次、已有任务和两个维度的强加载。确认本任务状态后按需停止、修复并重启。 |
| `unknown` 或 `partial` | 用 `audit.json` 的缺失坐标定位原批次。优先按维度补载缺失区块。若缺失广泛，可延长批次驻留时间后重跑。补测后保存退出，再生成一份新报告。 |
| `error` 或数据版本不符 | 排查写盘是否结束、目录、压缩格式、区块版本及解析器。可在项目工作副本上修复，保留 `TABLE` 原件和复现记录。 |
| 覆盖完整但没找到关键物资 | 区分地形预测偏差、搜索窗口不足、解析器未覆盖和确实未发现。必要时做局部扩展扫描，单列结果，保留原 718 区块的统计口径。 |

补载时，区块 `(cx, cz)` 占用的方块范围是 X 从 `16*cx` 到 `16*cx+15`、Z 同理。使用正确维度与方块坐标，记录并仅释放自己新增的强加载。扩展区域要同步调整采集和读取范围。

**数据解读边界**

- 床只统计床尾。容器按方块统计，双箱可能占两格。未结算的战利品写明“未知”，不当成空箱。如需开箱验证，使用关闭后复制的独立测试世界，标注结果来源。
- 原解析器只统计主世界 Y≥45 的熔岩源。黑曜石总量和附近熔岩不能单独证明传送门可修。区块完整也不能证明路径可走。
- 只有确认属于同一座末地门且 12 个框架完整时，才报告确定的缺眼数。树木、实体、物资可达性和最优路线均需另行验证。

## 五　交付与结束条件

在本次报告目录中保留以下文件，并向用户返回可直接打开的绝对路径。

| 文件 | 用途 |
|---|---|
| `survey.html` | 交互地图。实际打开并检查主世界、下界各一个区块的详情。 |
| `survey.json` | 机器可读的区块状态与资源坐标。 |
| `audit.json` | 维度覆盖率、去重资源数量、缺失区块和原因。 |
| `summary.md` | 由执行者撰写，列明世界路径与配置、实际出生点、六区发现、关键坐标、未确认项和修复记录。 |

完成应满足真实存档匹配、718 个目标全部为 `full`、无本任务残留强加载，且报告可读。抽查村庄、下界要塞、主世界要塞各一项关键资源。若未发现，说明证据和调查结果。最后回答三个问题。

1. 出生后绕行村庄，能换来哪些已确认物资？
2. 废弃门还缺哪些验证，是否值得优先测试？
3. 下界交易、烈焰棒获取与末地门补眼，还缺哪些关键信息？

若确有阻碍，交付已经取得的真实数据、未覆盖清单、失败原因和恢复入口。禁止以模拟数据、Cubiomes 预测或单纯命令成功代替实测结果。

---

## 附录　保存退出后运行的 PowerShell 验收程序

整段执行。若采用其他勘测存档，修改第二行的文件夹名。程序只读取世界，报告输出到本次新建的时间戳目录。退出码 `0` 表示区块覆盖通过，`2` 表示报告中仍有待核实区块，其他非零值请查看错误信息。覆盖通过后继续做第五节的资源抽查与总结。

```powershell
$ErrorActionPreference = 'Stop'
$Root = 'D:\1_MC_Spdrun'
$SaveName = 'Survey'
Set-Location -LiteralPath $Root
@'
import json, re, subprocess, sys, zipfile
from collections import Counter
from pathlib import Path

root = Path.cwd()
table = root / "TABLE"
world = root / "game" / "1.16.1" / "saves" / sys.argv[1]
out = root / "runs" / "survey"
pack = table / "MC-Survey-1764513580.zip"
reader = table / "MC-Survey-Report.py"

def require(ok, why):
    if not ok:
        raise SystemExit(why)

require((world / "level.dat").is_file(), "Missing level.dat")
require(not out.resolve().is_relative_to(world.resolve()), "Unsafe output")
targets = set()
with zipfile.ZipFile(pack) as z:
    require(z.testzip() is None, "Damaged pack")
    for i in range(1, 19):
        path = f"data/mcsurvey/functions/claim/b{i:02}.mcfunction"
        text = z.read(path).decode("utf-8")
        matches = re.findall(r"in minecraft:(overworld|the_nether) [^\n]*?run forceload add (-?\d+) (-?\d+) (-?\d+) (-?\d+)", text)
        require(len(matches) == 1, f"Check pack batch {i}")
        name, *coords = matches[0]
        dim = 0 if name == "overworld" else -1
        x, z0, u, v = map(int, coords)
        area = {(dim,cx,cz) for cx in range(x//16,u//16+1)
                            for cz in range(z0//16,v//16+1)}
        require(0 < len(area) <= 64, "Unexpected batch size")
        targets.update(area)
require(Counter(t[0] for t in targets) == {0:428, -1:290}, "Unexpected plan")

out.mkdir(parents=True, exist_ok=True)
before = set(out.glob("*/survey.json"))
subprocess.run([sys.executable, "-B", "-X", "utf8", str(reader),
                "--world", str(world), "--out", str(out), "--no-open"], check=True)
fresh = set(out.glob("*/survey.json")) - before
require(len(fresh) == 1, "Check output folders for concurrent runs")
file = fresh.pop()
print("REPORT", file.parent)
data = json.loads(file.read_text(encoding="utf-8"))
require(str(data["seed"]) == "1764513580" and data["version"] == "1.16.1", "Wrong world")
require(file.with_suffix(".html").stat().st_size > 0, "Empty HTML")
cells = data["chunks"]
expect = {f"{d}/{x}/{z}" for d,x,z in targets}
require(set(cells) == expect, "Report grid differs from datapack targets")
zones = data["zones"]
require(len(zones) == 6 and {k for area in zones for k in area["cells"]} == expect,
        "Unexpected survey zones")
issues, resources, seen = [], Counter(), set()
for key, c in cells.items():
    d,x,z = map(int,key.split("/"))
    require((d,x,z) == (c["dim"],c["cx"],c["cz"]), "Cell mismatch: " + key)
    if c["state"] != "full":
        issues.append({"chunk":key, "state":c["state"],
                       "detail":c.get("reason",c.get("status",""))})
        continue
    for hit in c["hits"]:
        a,b,e = hit["pos"]
        require(a//16 == x and e//16 == z and 0 <= b < 256, "Invalid hit: "+key)
        marker = (d,a,b,e,hit["kind"])
        if marker not in seen:
            seen.add(marker)
            resources[hit["kind"]] += 1
stats = {"states":dict(Counter(c["state"] for c in cells.values())),
         "full_by_dimension":{str(d):sum(c["dim"]==d and c["state"]=="full"
                                      for c in cells.values()) for d in (0,-1)},
         "resources":dict(resources), "incomplete":issues}
(file.parent/"audit.json").write_text(json.dumps(stats,ensure_ascii=False,indent=2),encoding="utf-8")
print(stats["states"], stats["full_by_dimension"], stats["resources"])
sys.exit(2 if issues else 0)
'@ | python.exe -B -X utf8 - $SaveName
$AuditExit = $LASTEXITCODE
Write-Output "Audit exit = $AuditExit"
```
