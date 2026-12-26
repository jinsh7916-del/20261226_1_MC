# R3 Stage 1.5 客户端实验指南

本页适用于历史实验。新主线请使用 [TAS 操作手册](../../tas/README.md)。其单人启动器复用运行库校验，独立管理时间、录像和退出。

所有命令在项目根目录的 PowerShell 或命令提示符中执行。使用本人已安装的 Java 版 1.16.1 和单人测试副本。运行时会出现独立的游戏窗口，默认 960 × 540。请让窗口保持前台，不要在测量期间移动鼠标或按键。每轮会保存副本并退出。**按 F8 或在当前轮目录创建空文件 `STOP` 可急停。** 也可以切走窗口终止已就绪的实验。若要中止整个多轮复跑，可在启动脚本的终端使用 Ctrl+C。

```powershell
Set-Location D:\1_MC_Spdrun
.\r3.cmd build
.\r3.cmd low prime
.\r3.cmd surplus low-normal
.\r3.cmd suite routes
.\r3.cmd suite core
.\r3.cmd observe walk wall stop
.\r3.cmd
.\r3.cmd west-drift west-normal west-walk north-walk
.\r3.cmd A_prime A_low B B-craft
.\r3.cmd C04 C04-three
.\r3.cmd bridge combat barter pearl pearl-control
.\r3.cmd test
.\r3.cmd review
```

双击 `r3.cmd` 或不加参数会按顺序执行 `west west-deflect north north-deflect`。单项示例为 `.\r3.cmd north --confirm 20`。多项遇到意外失败即停，退出码 1。预期停止用例 `stop` 和 `west-drift` 在动作结果为失败且原因、释放状态和复核符合预期时，实验通过。传入 `--confirm` 可将每眼等待上限设置为 1 至 60 刻。正常建议保留 20 刻。每轮启动含资源加载，测量从事件 `start` 起算。

### 批量复跑

单项和自选组合写入 `series=dev`。执行 `.\r3.cmd suite routes` 顺序交替五对连续路线，随后是余量、普通难度各一轮。`.\r3.cmd suite core` 运行 [suite.py](suite.py) 列出的核心回归。`.\r3.cmd suite all` 在一次构建中执行两组实验。批次标为 `series=final`，按实际 SHA-256 分组统计。建议提前预留磁盘空间，等待全部窗口自然关闭。运行中不要同时启动另一批次。

批次保留失败并继续普通的技能失败项。意外急停、失焦、菜单、客户端异常退出和未进入测量会打断批次。创建 `runs\r3-stage15\STOP` 可阻止批次启动下一轮。若需要停止当前窗口，另按 F8 或在本轮目录内创建 `STOP`。恢复运行前自行移走自己创建的批次停止文件，已结束轮次的停止文件保留。

## 环境与重建

- 本机验证环境为 Windows x64、Python 3.14.3、Microsoft OpenJDK 11.0.16.1、Minecraft Java 1.16.1 数据版本 2567。使用 Python 3.11+ 标准库实现启动和离线复核。本机无需重装依赖。JDK 通过 PATH 寻址，也可在启动终端临时设置 `$env:R3_JDK` 指向 JDK 11 根目录。默认读取 `%APPDATA%\.minecraft`，可用当前终端的 `$env:R3_MINECRAFT` 指向已有的官方游戏目录。
- 仅需已安装的原版客户端 JAR、同名版本 JSON、公共库、Windows natives 和 1.16 资源。启动器的账户及登录令牌不会被读取。启动参数使用合成名称 R3Local 和占位值，运行范围仅为新建的本地单人实例。没有对外开放端口的步骤。旧轮次的原版皮肤查询出现过 TLS 失败，最终版本对该测试名字使用内置皮肤。测试未审计全部进程网络流量。
- `build.py` 读取 [依赖锁](deps.lock.json)。使用 Fabric Loader 0.16.14、Yarn 1.16.1+build.21 mergedv2、Tiny Remapper 0.10.4、ASM 9.8、Sponge Mixin 0.15.5+mixin.0.8.7、Log4j 2.25.2。首次缺缓存时从锁文件指定的 Fabric Maven 和 Maven Central 下载并验证 SHA-256。原版客户端、资源索引和依赖依据本机 1.16.1 清单校验 SHA-1。
- 在 `cache\r3` 生成开发命名的游戏 JAR，使用 `javac --release 11 -proc:none` 编译客户端模组，Fabric Knot 以开发模式启动。每轮用本轮复制的 `r3-client-dev.jar`。这是开发命名空间产物，直接放进普通启动器的 mods 目录无法复用这套映射。无需 Gradle、Loom、Fabric API 或系统安装器。原版 JAR 与项目生成的游戏 JAR 都留在本机。
- 录制使用 `imageio-ffmpeg==0.6.0` 的 Windows x64 二进制 FFmpeg 7.1，缺失时由 pip 用纯 wheel 安装到 `cache\r3\python` 并检查二进制哈希。没有全局 pip 安装或系统 PATH 修改。存档和视频长期在本地保留。录制中临时 BGR 约 31 MB/s，长实验需预留约 3 GB 可用空间。视频校验成功后只清除本轮可再生的 BGR 临时文件。
- 迁移时保留本项目的 `tools\survey`、`TABLE\MC-Survey-Report.py`、`runs\survey`、`game\1.16.1\saves\Survey`、`tools\r3-engine` 和 `src`。若尚未解压交接包，可在空目标目录使用 `Expand-Archive -LiteralPath .\TABLE\MC-R3-Engine-Lab.zip -DestinationPath .\tools\r3-engine`。请勿覆盖既有证据。目录中的 `probe.py` 与两份 Java 引擎源码仅供阅读，客户端脚本不会运行它们。
- 每次从 30 项 SHA-256 清单复制区域、地标、数据包、世界信息等，忽略原世界登录信息文件与锁文件，验证副本后只改副本名称并放置一次性标记。准备前请关闭正在使用 Survey 的游戏。单人版本、world、路径、种子、连接类型、模式及维度均有运行门控。仅限单轮顺序运行，多个窗口会相互争夺焦点。

## 实验与复核

| 命令参数 | 预置与验收 |
| --- | --- |
| `low prime` | 低 A 与 A′ 从 13 珠原定投点出发，穿越、搭框、点火、进要塞、合成并开门。只在投点下方预置脚垫 |
| `surplus low-normal` | 低 A 的 14 珠和分堆对照，以及保留原地形的普通难度 13 珠对照 |
| `west-resume west-split` | 第五眼后启动第二次技能调用。另一次携带两堆共 15 眼，预期剩 3 眼 |
| `west-shift west-delay west-missing` | 按键造成真实偏移，延后读取第五眼，或屏蔽该次确认。后两项是受控注入，逐刻观测保留真实变化 |
| `west-hit west-hit-row` | 只在准备时移除刷怪笼并生成一支水平箭。横向击出框架应中止，沿框架击退后尝试恢复。复核要求箭实体、生命下降和受伤计时 |
| `west-menu west-stop west-f8 west-focus` | 第五眼后意外打开背包、写 STOP、给仅属于本轮子进程的前台 GLFW 窗口发送 F8 或最小化自身窗口触发失焦。F8 测试使用窗口消息，不发送系统全局按键 |
| `observe` | 西排生存角色，预热与测量只读，核对 12 空框 |
| `walk wall stop` | 西廊短走、碰墙制动、前进期间写 STOP |
| `west north` | 依据两套 frame_fill 从初始错误视角分别填眼 |
| `west-deflect north-deflect` | 第 5 眼前偏航额外转 63°，必须观察落空后重瞄 |
| `west-drift west-normal` | 一项起点偏 0.30 格，另一项普通难度供蠹虫观察 |
| `west-walk north-walk` | 西廊跳垫、北侧登楼再填眼 |
| `A_prime A_low B B-craft` | 预搭未点火下界源框，实机点火、入门、核对门面、回程与填眼。B 保留 12 眼取珠，B-craft 用分堆的 11 珠和 14 粉起步，取一珠后合成并剩 2 粉 |
| `C04 C04-three` | 预置九块施工辅助块、单水桶、铁镐、4 枚火焰弹与分堆的 5 块普通黑曜石。五浇或三浇补顶，穿门到下界 |
| `bridge combat barter` | 高架短桥、围栏内僵尸和猪灵。独立练习场，用例不能当作堡垒实战 |
| `pearl pearl-control` | 同种子南岸预置脚垫，静止单次掷珠，等待落点稳定 |

`runs\r3-stage15\日期-时间-微秒-用例\` 中的 `run.json` 是摘要，`plan.json` 是实际脚位、准备命令与控制参数，原始 R3 JSON 另存。该目录还保留 `client.log`、`instance`、模组 JAR、`events.jsonl`、`states.jsonl`、`result.json`、`frames.csv`、`window.mp4`、关键帧 PNG 和 `video.json`。验收通过的轮次另有 `audit.json`。日志只属于合成测试实例。

`r3.cmd review` 离线逐轮核对录像哈希、全帧解码、照片、测量区间、路线及模组副本，复读成功副本中的门框、门面和相关库存，并检查四份原引擎记录。生成 [回放索引](../../runs/r3-stage15/index.html) 和 [复核数据](../../runs/r3-stage15/checks.json)。同时生成 [计时 CSV](../../runs/r3-stage15/timings.csv) 和 [分组统计](../../runs/r3-stage15/timings.json)。有缺件时查看 errors，未进入测量的启动记入 unstarted。复核采用当前代码，只写阶段汇总，不覆写单轮记录。单轮 `run.json` 反映运行时判定，新复核在 `checks.json` 并列记录 originalAccepted、accepted 和 issue。执行 `python -B src/runner/audit.py <单轮目录>` 可只读检查单轮原始证据。`runs\r3-lab` 是第一阶段历史目录。添加实验后重新运行 review 即可刷新。浏览器可选验证命令为 `node.exe src\runner\check-review.cjs`，使用本机 Playwright 与 Chrome。`R3_CHROME` 可指向本机 Chrome 可执行文件。浏览器工具与游戏启动互相独立。

若启动中断，先查本轮 `client.log` 与 `events.jsonl` 最后几行。进入世界前首次自动暂停只会在准备命令发送之前、窗口有焦点时自动关闭一次。其余意外暂停、中断、菜单或失焦按保护逻辑处理。启动或准备阶段未完成时可能没有测量录像。不要在同一副本上补跑，重新启动会创建新目录。
