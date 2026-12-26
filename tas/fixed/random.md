# R3 随机源与观测说明

以下注入点按本机 `cache/r3/minecraft-1.16.1-yarn21.jar` 的字节码核对。仅在本地试验副本的 C 组启用固定流，A、B 组使用原随机源。三组都旁录投珠样本。相同种子需要配合相同的调用顺序，才会得到相同的序列。实现保留 JDK 11 的 `Random`，观察方法不再抽样。

## 流的来源

[FixedRandom.java](../../src/fabric-client/java/r3/FixedRandom.java) 将 `1764513580` 与来源字符串通过 64 位 FNV 异或乘法和两步混合得到初始种子。来源串固定，未按路线结果选种。各流在创建时初始化，保留鱿鱼构造时原有的二次设种逻辑。实体按维度、注册类型、来源、该来源第几次构造分开，计数从 1 开始，生命周期为本局 JVM。子流按父流的十六进制种子及用途再派生。原有区块生成器提供的显式地形种子保持不变。

| 注入点及实现 | 控制与保留行为 |
| --- | --- |
| [World 构造、ChunkRegion 和 ServerChunkManager](../../src/fabric-client/java/r3/mixin/RngWorld.java) | 区分 `World` 构造中用于 `lcgBlockSeed` 的第一个 Random 和用于 `World.random` 的第二个 Random，按维度初始化。生成区域按中心区块和宽度单独取流，隔离原本对服务端世界随机源的共享。对 `tickChunks` 的临时列表按区块键排序，再用单独的 `chunks` 流执行原版洗牌。保留加载资格、距离、自然生成和方块更新检查。 |
| [EntityType、SpawnHelper 和 Entity](../../src/fabric-client/java/r3/mixin/RngEntity.java) | 读档时在 `loadEntityFromTag` 进入工厂前取得已有 NBT UUID。区域生物生成按 `populateEntities` 的区块坐标分开。其余按服务器主线程或其他线程分类后在相同种类内计数。在基类构造时替换无参 Random，早于 UUID 生成、子类 AI 和掉落实体初速。保留原始读档 UUID 写回。重载同一个 UUID 会分配新的构造序号。 |
| [LivingEntity、Sensor、Brain 和 VillagerEntity](../../src/fabric-client/java/r3/mixin/RngBrain.java) | 生物构造的三个 `Math.random` 走 `init`。构造、反序列化、村民重建大脑时，按所属实体把 `Sensor(int)` 的静态首次倒计时分配给 `sensor`。每次 `Brain.tick` 内部经 `World.random` 抽取的任务时长等使用该生物的 `brain` 子流。无参 `WeightedList.shuffle` 及 `WanderIndoorsTask` 分别使用 `weights` 和 `indoors`。保留候选项、权重、感知间隔、选目标、寻路与推挤。 |
| [Block、LootContext.Builder 和 ItemScatterer](../../src/fabric-client/java/r3/mixin/RngBlock.java) | 两个 `getDroppedStacks` 入口的随机流为 `blockLoot`。原 `dropStack` 三次 `nextFloat` 改用 `drop`，位置公式保留。容器散落使用 `scatter`，仅未指定随机源的战利品上下文走 `lootFallback`。原 `ItemEntity` 用自身流抽取偏航角及两次水平初速度，纯渲染自转相位仍用原 `Math.random`。 |
| [熔炉经验、掉落物、经验球和鱿鱼](../../src/fabric-client/java/r3/mixin/FixedPhases.java) | `AbstractFurnaceBlockEntity.dropExperience` 对小数部分的概率进位走 `furnace`。经验球初速由实体流控制。低速掉落物移动和经验球吸附目标刷新原本分别依赖运行时 ID 对 4、100 取模，现仅在这两处使用 `UUID.hashCode() & 0x7fffffff`。鱿鱼构造时原有的 `setSeed` 同样改用已固定的构造期 UUID，早于从存档写回最终 UUID。真实网络 ID 保持原值。 |
| [路径超时](../../src/fabric-client/java/r3/mixin/FixedNavigation.java) | 服务端一般导航和游泳导航的 `checkTimeouts` 以世界年龄乘 50 毫秒计时，保留路径选择与超时检查。 |
| [跨区块计划更新](../../src/fabric-client/java/r3/mixin/FixedSchedule.java) | 读档完成顺序可能改变远处流体更新的先后，继而交换两处掉落物用到的随机样本。对相同时间、相同优先级的计划更新，先按区块 X、Z 排序，区块内沿用原序。 |
| [ProjectileEntity](../../src/fabric-client/java/r3/mixin/RngProjectile.java) | `setVelocity(DDDFF)` 三次 `nextGaussian` 使用投射物本身的流，保留高斯缓存。每次只读一次原返回值。记录 `setProperties` 返回时的位置和速度，包含投掷者的运动分量。 |

村民和猪灵使用上述大脑、任务和感知控制。猫和羊的目标选择及移动主要使用自身的 `Entity.random`，也会受到区块状态、世界随机流和其他生物的影响。代码覆盖范围与实际见到的个体分开统计。

## 逐刻读取

- `server.jsonl` 和 `warmup.jsonl` 的 `rng` 按维度、玩家、附近 UUID 记录。`streams` 汇集独立的维度级流。维度的 `/lcg=` 后为当前方块坐标发生器的整数状态。A、B 无接管的流留空。
- `种子十六进制:next调用数:高斯调用数:顺序摘要` 记录一次流的观测。计数对应底层 `next(bits)`，一次 `nextDouble` 消耗两次，命中缓存的高斯调用可以不消耗它。摘要按顺序混合位数、抽取值和高斯返回值，不保证无碰撞。它无法区分所有等价的上层方法调用。子流以 `/名称=` 追加。
- `streams.pearl` 自投出后保留末次投珠的 `worldTime`、`source`、`gaussian`、`pos` 和 `velocity`。未投出时无此字段。对照 `projectiles` 跟踪飞行，再查玩家位置、着地与滑落刻。
- 例如出生副本中的村民 `1aa8e694-4888-4917-a9c8-64a4c666e6c7` 首次加载时，流名为 `minecraft:overworld/minecraft:villager/nbt/1aa8e694-4888-4917-a9c8-64a4c666e6c7/1`，起始标识应为 `2f15cbfdcd2f91d4`，感知子流为 `b40991d6976748eb`。可在 `lifecycle.jsonl` 中查看其 `load` 和 `first` 两个事件，区分构造期消耗与首次正常活动。

## 边界

新生成实体的标识依赖同类、同来源内的构造次序。缺少 UUID 的非标准读档、来源内并发构造、活动区块集合变化及不同的额外抽样都可能改变结果。区域生成流和未进入观测范围的实体流没有逐一导出。未接管所有静态随机对象、所有模组外线程、客户端视觉效果或大脑作用域外的独立洗牌。出生存档的 `WanderingTraderSpawnDelay` 为 24000，超出本轮时间轴，未接管流浪商人管理器的独立随机源。没有按历史事件回填结果，没有更改掉落概率、库存、AI 开关、碰撞或投珠落点。应结合实际轨迹、更新顺序和区块记录评估差异。
