# MC Speedrun · Java 1.16.1

**Step 1 TAS 已从自然出生检查点连续回放到末地。** 主版五次实测三次成功，首次进入用时 10,862 tick，约 9 分 03 秒。固定种子 1764513580，和平生存，C37 有明确开发补给，未战斗、交易或打龙。[实机录像索引](tas/review.html) · [验收与证据](tas/REPORT.md) · [操作手册](tas/README.md) · [主时间轴](tas/main.json)。项目根目录执行 `.\tas.cmd build` 和 `.\tas.cmd replay`。历史控制器和实验入口仍可独立复核。

**Stage 1.5 已从下界原投点连续跑到末地传送门激活。** 先看 [阶段报告](R3-STAGE1.5.md)、[实机回放](runs/r3-stage15/index.html) 和 [路线计时](runs/r3-stage15/timings.csv)。执行 `.\r3.cmd low` 复跑低 A，执行 `.\r3.cmd suite routes` 交替验证低 A 与 A′。全程使用新单人副本。

**R3 第一阶段已完成客户端分段验收。** 先读 [验收报告](R3-STAGE1.md)，也可以直接打开 [本地实机回放](runs/r3-lab/index.html)。[开发环境与复跑指南](src/runner/README.md) 说明如何用 `r3.cmd` 启动测试，[客户端源码说明](src/fabric-client/README.md) 说明状态、输入与安全边界。下文保留第 0 阶段的原版环境基线和最初目录规划。

## 第 0 阶段原版基线

目标是在 Java 版 1.16.1 的正常单人生存流程中完成自动速通，允许离线读取地图。选图排除天然激活的末地传送门。初期固定一张有代表性的地图做分段测试，之后再加入筛选和多种子评估。

## 首次启动

1. 将压缩包的内容直接解压到 D:\1_MC_Spdrun。打开 START.html 查看本机路径。
2. 在官方启动器选择 Minecraft: Java Edition，进入安装配置并新建一项。名称填 Speedrun 1.16.1，版本选 release 1.16.1，游戏目录指向 D:\1_MC_Spdrun\game\1.16.1。保留默认 Java 选项。
3. 保存，选中该配置并启动。核对主菜单版本，打开选项，点完成后退出。不要加载已有的高版本存档。
4. 双击 check.cmd。也可以在项目根目录执行 python.exe -B -X utf8 src/check.py。需要 Python 3.11 或更新版本，只用标准库。检查会读取官方启动器默认位置的客户端与本目录的选项版本。无需管理员权限或账户凭据。
5. 在项目根目录执行 python.exe -B -m unittest discover -s tests -v 可运行离线测试。安装状态测试使用模拟文件并自动清理临时目录。

检查程序退出码 0 表示客户端与选项版本相符，1 表示尚未发现目标版本或独立目录尚待确认，2 表示环境或文件解析异常。检查结果无法证明已进入世界、模组可用或账号可登录。程序不修改游戏文件，不联网或安装软件。

## 结构与职责

| 相对目录 | 用途 | 当前进度 |
| --- | --- | --- |
| config | 版本、项目内路径 | 已有 project.toml |
| knowledge | 版本化游戏机制、策略的前置条件与失败分支 | 有猪灵交易数据样例 |
| src/world | 解析客户端数据和离线地图，输出带坐标的资源与可通行区域 | 已能核对原版版本与交易表 |
| src/planner | 根据目标和资源比较路线，输出有失败分支的任务 | 已有珍珠缺口概率计算 |
| src/fabric-client | Java 客户端模组，按游戏刻感知、执行、中断 | 设计说明 |
| src/runner | 记录每局事件、启动与停止录制、复盘 | 设计说明 |
| tests | 离线单元测试及后续场景测试 | 8 项离线测试 |
| game/1.16.1 | 原版独立游戏目录，后续使用匹配的模组 | 留空 |
| tools、cache | 工具本体与项目级缓存 | 留空 |
| data/seeds、data/maps | 种子清单与地图解析数据 | 留空 |
| runs | 一局一个文件夹，保存计划、事件、录像 | 留空 |

项目以根目录为基准，可以连同数据整体迁移。移动后要在官方启动器重新选择实际游戏目录。官方启动器的账户、客户端版本、公共库与资源仍由启动器管理。项目不会复制它们。根目录的 .gitignore 默认仅允许源代码、配置、知识库、文档和测试进入版本控制。若要保留录像或存档，请另行备份。

## 工具启用顺序

1. 先用官方启动器跑通原版。游戏运行使用启动器自动选择的 Java。保留系统的 Java 和 Python。开发使用的 JDK 后续按构建工具需求单独选择。
2. 确认原版可用后，再按 [Fabric 安装说明](https://wiki.fabricmc.net/player:tutorials:install_mcl:windows) 建立单独的 1.16.1 Fabric 配置，工具安装器放 tools/fabric，模组放到该实例的 mods。原版基线与模组试验可使用不同游戏目录。初期只实现本地单人客户端，先读状态再控制移动。
3. 分段练习使用 [PeepoPractice](https://github.com/faluhub/peepoPractice) 或 [专项练习地图](https://github.com/Dibedy/The-MCSR-Practice-Map)。测试世界与正式录制分开，按说明检查依赖和版本。
4. 批量筛种再引入 [GoATS-filter](https://github.com/AeroAstroid/GoATS-filter)，置于 tools/goats。候选图在真实 1.16.1 中复核。种子全程按带符号整数或文本保存。
5. 需要录制时使用 [OBS 便携模式](https://obsproject.com/kb/portable-mode)，置于 tools/obs。只捕获游戏窗口，先进行一次短录制，确认画面、声音与文件可播放，再开始整局。

后续如使用 Gradle，启动脚本只在当前进程设置 GRADLE_USER_HOME 到 cache/gradle。Python 虚拟环境可放 tools/venv。无须为此改系统 PATH。当前压缩包没有绑定具体 Fabric 构建版本，也没有安装或捆绑这些第三方软件。

## 数据依据

- [官方版本切换说明](https://help.minecraft.net/hc/en-us/articles/360034754852-Changing-game-versions-)
- [原版 1.16.1 猪灵交易表](https://github.com/misode/mcmeta/blob/1.16.1-data/data/minecraft/loot_tables/gameplay/piglin_bartering.json)
- [1.16.1 速通攻略](https://github.com/Metacor/Minecraft-Speedrun-Guide)

交易计算假设每个金锭都被成年猪灵完成一次独立交易并拾取全部产物。它只给出珍珠数量达标的概率。绕路成本、交易所耗时间、存活风险及通关成功率仍需实测。
