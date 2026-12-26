# R3 Fabric 单人客户端 · Stage 1.5

当前 [TAS 播放器](java/r3/Tas.java) 和 [使用说明](../../tas/README.md) 独立于下述历史技能路径。启用 `tas.enabled` 时，ClientHooks 不启动 Lab 控制器。

本目录是 Minecraft Java 1.16.1 的开发命名空间源码。运行步骤见 [构建与复跑](../runner/README.md)，实测结论见 [第二轮报告](../../R3-STAGE1.5.md)。

## 分层

1. Python 的 `run.plan_for` 将原始 R3 JSON 编译为本轮计划。脚位、朝向参考值、目标方块及操作顺序来自路线或本阶段测得的修订值。离线预读结果不写入实时状态。运行中不调用模型。
2. [ClientHooks](java/r3/mixin/ClientHooks.java) 接入客户端 tick、处理输入前、窗口失焦和交换缓冲前四处。[Lab](java/r3/Lab.java) 在主线程管理准备、观测、测量、释放和退出。每刻最多调用一个活动技能。开箱、背包换位和合成仅允许与当前意图匹配的界面。穿门时只接受预期的维度切换并等待真实门面。
3. [Observation](java/r3/Observation.java) 读取客户端世界、角色、背包、准星及实体。[Controls](java/r3/Controls.java) 调整玩家 yaw 与 pitch，用 KeyBinding 控制持键与一次性按键。交互取原版准星，单次使用通过按键队列进入原版输入循环。箱子与合成通过客户端 ScreenHandler 的点击、快速移动和关闭界面完成。没有在测量中写玩家坐标、速度、物品槽、方块或调用集成服务端交互。
4. [Skill](java/r3/Skill.java) 是技能入口。新技能实现 `step(Ring)`，从本刻客户端观测决定是否提交动作。动作完成后必须在有限刻内检查反馈。未确认时不得盲发第二次。技能仅调用 `Session.complete(success, reason)`。控制器记录结果并释放技能持键。只有最外层决定何时结束实验。
5. [Recording](java/r3/Recording.java) 在 OpenGL 窗口后缓冲上读取 BGR，每帧对应同一单调时钟的毫秒和刻号。Python 以帧时标采样到 20 fps H.264，必要时保留前一帧，MP4 的时间零点为 `video.firstMs`。录制含前后缓冲，测量时间由日志单独计算。

## 编排与扩展

[Controller](java/r3/Controller.java) 的 `Policy.choose(index, previous, observation)` 选择下一技能。每次调用构造独立 [Session](java/r3/Session.java)，在当刻抓取初始脚位、物资总数和起始刻。技能完成返回 `Result`，包含技能名、成功标志、原因和该刻观测。默认策略消费计划中的 `skills`，返回 null 时结束。外层对紧急停止或失败收束本轮，未启用失败后自动继续。相邻技能分刻调度。超时分为实验总上限、单技能上限和操作确认上限。技能可复用同一 `Plan` 和 `Controls`，持键与局部进度均不跨技能继承。

连续路线按 `pearl → build → travel → approach → craft → fill` 编排。B 路线的合成标记位于箱子之后，`lootEnd` 切分两段移动，独立合成后再继续走。C04 使用 `cast → approach → travel`。接新策略时保持启动检查、维度白名单、超时和失焦联锁在策略外部。技能工厂仍需显式注册允许的技能。局部走廊、投点和门框使用这颗种子的规划结果，未做陌生地形寻路。

`Session.equip` 优先用手中物品，再找快捷栏，最后在生存背包中通过数字键换位对应的 SWAP 点击切入。支持背包槽 9–35，装备位和副手不参与自动搬运。统计总量会包含副手。合成使用 PICKUP 及右键按需分料、原槽返还余量和 QUICK_MOVE 出料。库存或世界状态不一致时停止，不会写入库存槽。满背包没有输出空间、仅副手有物资和手持附魔工具的耐久变化尚无专项验证。

## 技能与约束

| 类 | 能力和边界 |
| --- | --- |
| [FillFrames](java/r3/FillFrames.java) | 由 plan.side 指定西排或北排。从实际眼位重新算角度。相对目标水平距离接近零时保持偏航，初始站位偏移超过 0.24 格或高度误差超过 0.035 格即停。实际掩码决定剩余目标，跳过已有眼，保持脚下最后的路线顺序。逐次观察选中堆和总量变化。确认等待期间仅观察，不重发。实际准星要连续两刻命中计划空框顶面且距瞄点不超过 0.035 格。每次只提交一个使用输入，等待框位掩码、手中数、库存和门面都一致。最后一眼后看向门中心，保持 8 刻确认 |
| [Motion](java/r3/Motion.java)、[Approach](java/r3/Approach.java) | 短走、制动、沿路点移动、跳跃、垫高、木门和单箱取珠。按当前速度提前松键，对持续阻挡和超时停止。适用范围是计划中的走廊和台阶 |
| [BuildGate](java/r3/BuildGate.java) | 执行 [施工计划](../runner/construction.py)，对每一目标查找有可见面的实心支承块，重算准星并等待真实射线命中。需要垫高时先跳至碰撞箱离开目标。每次放置等待方块和库存确认，脚位稳定后再切换步骤 |
| [PortalTravel](java/r3/PortalTravel.java) | 在建成的源框内用打火石点火，或接收 C04 的已点燃入门动作。验证实际目标门的六格坐标、最低门格及轴向。意外锚点停止等待复盘 |
| [CraftEyes](java/r3/CraftEyes.java) | 使用生存背包的 2×2 合成格，验证两组原料、输出、光标清空和 12 眼入包 |
| [CastPortal](java/r3/CastPortal.java) | C04 单桶五浇、三浇补顶，收水、破中心挡块、等排干、点火和首次入门。空桶用原版液源射线规则复查，满桶核对命中面，再经原版使用键操作 |
| [Bridge](java/r3/Bridge.java)、[EntitySkill](java/r3/EntitySkill.java)、[Pearl](java/r3/Pearl.java) | 短距离潜行搭桥、单体冷却攻击、单只成年猪灵交金、新实体归因与实际拾取、固定角度静止投珠。只承担局部试验 |

## 证据结构

- `events.jsonl` 逐行记录本轮单调客户端刻 `tick`、相对毫秒 `ms` 和事件。完整准备命令都在 `start` 之前。最后一次 `confirm` 和 `finish` 分隔了填眼完成与稳定检查。按键的 `tap` 是一次性入队，不会保持按下。
- `skill_start/skill_end` 记录调用索引、起止刻、结果、原因与 `stateTick`。外层停止时，状态引用最近一次可用快照。对应整轮结束的 `finish` 另有实际脚位、当前界面、焦点和按键释放状态。游戏失焦回调在客户端更新焦点字段前触发，故以回调参数作为失焦证据。
- `construction` 是按施工计划去掉 walk 后的方块 ID 数组。建造日志 `index` 使用包含 walk 的完整计划下标。`place_gate` 记录点击前的总量、准星和手中材料，`placed` 记录确认后的目标和数量。
- `states.jsonl` 含就绪后可采样的客户端刻。测量首刻的状态在事件前采集，故其 phase 可为 observe，以 `start.tick` 为计时边界。原版暂停、载入地形或没有可用输入循环时可能有刻号空隙。维度切换后不能假设 worldTime 连续。
- `inventory` 只列非空槽，每项依次为槽号、物品 ID、数量及耐久损耗。0–8 为快捷栏，36–39 为护甲，40 为副手。selected 为从 0 开始的快捷槽。hit 区分 BLOCK、ENTITY、MISS 和 NONE。nearbyBlocks 在脚位向下取整的方块周围记录 X/Z ±2、Y −1…2 的非空气相对坐标和 ID。实体范围为玩家碰撞箱向各轴扩 12 格。
- `frames` 为计划样本中确实是门框的数量。mask 的最低位对应本轮 sequence 的第一框，依次类推。centerMask 以中心 X/Z 各 ±1 遍历，先 X 后 Z。终态应分别为 4095 和 511。此状态由客户端实时读取，退出后的存档复核使用独立 Survey NBT 读取器。
- `result.json` 中 success 反映动作，`run.json` 中 accepted 反映实验预期与证据校验，两者在预期安全停止时不同。重测使用新的副本，不复用已有门或已开箱子。
