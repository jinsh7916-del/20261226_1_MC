# 第二版同局 TAS 复核指南

从项目根目录 `D:\1_MC_Spdrun` 运行以下 PowerShell 命令。复核脚本只读取已保存的节点、原片和日志，报告写在 `tas/continuity`。不需要启动游戏。运行环境使用项目已有的 Python 3.11 以上版本、NumPy、Pillow、本地 FFmpeg 和 Windows 微软雅黑字体。视频工具要求相关录制进程已经正常关闭，避免把还没落盘的尾部当成丢帧。

## 选定同一条父链

第二版指针是 [selected.json](selected.json)，首通指针仍在 [../line/selected.json](../line/selected.json)。`head` 会解析到首通指针。复核第二版请始终传节点名。先读出当前选定的名称，后续都用同一个值。

```powershell
Set-Location -LiteralPath D:\1_MC_Spdrun
$dir = 'tas/continuity'
$selected = Get-Content "$dir/selected.json" -Raw -Encoding utf8 | ConvertFrom-Json
$node = $selected.name
$cp = "runs/tas-step1/line-store/$node/checkpoint.json"
if ((Get-FileHash $cp -Algorithm SHA256).Hash -ne $selected.sha256) { throw 'Checkpoint changed' }
python.exe -B -X utf8 src/tas/line.py history $node
python.exe -B -X utf8 src/tas/line.py verify $node
python.exe -B -X utf8 src/tas/line_audit.py $node --out "$dir/$node.check.json"
```

`line_audit.py` 逐档校验世界文件、父档摘要、请求和实际输入、服务端背包、存活状态与时钟。报告文件名必须是新名字。进行中的路线应显示 `chainVerified=true` 和 `complete=false`。完成后的正式验收可加 `--require-clear`，并继续核验诗文收据。独立校验旧资料时，下面的脚本按 [original.json](original.json) 中冻结的 110 个 SHA-256 摘要逐一读取原文件。

```powershell
$original = Get-Content "$dir/original.json" -Raw -Encoding utf8 | ConvertFrom-Json
foreach ($entry in $original.hashes.PSObject.Properties) {
    if ((Get-FileHash -LiteralPath $entry.Name -Algorithm SHA256).Hash -ne $entry.Value) {
        throw "Changed original $($entry.Name)"
    }
}
```

## 移动、等待与实时监控

```powershell
python.exe -B -X utf8 src/tas/v2_metrics.py clear $node
python.exe -B -X utf8 tests/test_monitor.py
```

[首通指标](clear.metrics.json) 和 `<节点>.metrics.json` 使用相同规则。首通会自动断言 26,614 刻抵达诗文、40 段受阻共 165 刻、59 段静止共 7,904 刻、持金静止 35 段共 4,527 刻。Java 历史回放测试另需已有客户端构建、JDK、历史实验输入及相关库。检查测试输出里的跳过项。

| 字段 | 怎样读 |
| --- | --- |
| `collisions`、`blocked` | 持方向键的移动排除界面、水中、挖掘与持续攻击或使用。前者要求水平碰撞，后者还要求该刻水平位移小于 0.055 格。观察水平路径、净位移及高度变化，区分爬坡和原地硬顶。 |
| `rolling8of10`、`alarms` | 前者是最近 10 刻中至少 8 刻受阻的离线统计，后者是录制时记录的实际报警。首通统计会列出 t21799 的玄武岩对位。实时规则放宽主动对位，持续硬顶在报警后继续则可再次触发。 |
| `stationary` | 至少 40 刻无新指令、持键、界面、水中或挖掘，三维位移低于 0.001 格，转角绝对值之和低于 0.01°。检查前后生命、金锭、猪灵持金、烈焰人、水流和龙阶段。等待时长本身无法判断是否可省。 |
| `requests`、`waypoints` | `inclusive` 包含截止刻发出的请求，`accepted` 只计实际执行区间。模式和路点的刻数以选入的输入为准。 |
| `largeSteps` | 检查水平位移超过 0.72 格、三维位移超过 1.5 格或换维度的情况。沿用首通口径，终点刻可看到按 Esc 后的主世界状态，画面仍须以同刻的诗文收据为准。 |

实际暂停、现场诊断与改走法见 [监控实验](monitor-experiment.md)。保留分支本身没有报警，不能代替失败尝试里的暂停证据。

## 镜头与接点原片

```powershell
python.exe -B -X utf8 src/tas/v2_camera_check.py --experiments
python.exe -B -X utf8 src/tas/v2_camera_check.py clear $node
python.exe -B -X utf8 src/tas/v2_join_review.py $node
```

[同档原生与修复实验](camera-experiments.json) 包括门框、地表及新镜头存档的对照。[相机短片](Camera-AB.mp4) 的原速段为 20 fps，逐帧段每帧停留 10 帧，仅供对照。`<节点>.camera.json` 核对每个实际录制帧的相机、输入、服务端时钟和滤波状态。旧日志缺少的镜头字段保持未知。`steps` 中的投珠还要有使用输入及背包珍珠减少。维度变化、进出水和姿势变化应与普通画面跳变分开复核。

`<节点>.review/review.json` 记录每条转向指令和实际角度的检查结果、首个使用键、攻击键和跳键附近状态，以及各接点原存档的燃烧和传送门冷却值。原片图表按解码帧序号取图。每排先列父段末帧，再列续段重叠帧 0 和真实展示帧 +1 到 +8。父段末帧保留，续段 0 仅用于对照。输入 t 产生画面 t+1。画面亮度和粒子差异须结合场景判断。

### 已复核的前段 v2-open2

这次检查止于 t15241，即 12:42.05，仍在猪灵交易中。[父链审计](v2-open2.audit.json) 包含 47 个节点、23 段原片。[镜头记录](v2-open2.camera.json) 覆盖 15,242 帧和 22 处跨进程接点。已对照 [接点 1–6](v2-open2.review/joins-01.jpg)、[7–12](v2-open2.review/joins-02.jpg)、[13–18](v2-open2.review/joins-03.jpg)、[19–22](v2-open2.review/joins-04.jpg) 及 [各段首次动作](v2-open2.review/review.json)。

- 22 处恢复重叠帧的相机位置、朝向、视场角及滤波连续。展示帧未见近墙突然放大又退回或明显区块空洞。续段 0 偶尔比父段亮，t13938 重叠帧左侧远景未齐，+1 已可见。各处速度、客户端着地标志仍与父段有差异。t7253、8529 的首个输入均向前，随后的实际位移约 0.0196 格。
- t7253、8529、8663、10650 后立即转向均有输入依据。全段 496 次转向，角度差超过 0.05° 的帧为零。各段首次使用键 16 次、首次攻击键 22 次，均无角度偏差。8 段发出过跳键，其首次按下后脚下高度均升高。t13180 接点后的视场角缩小约 0.041°，倍率由 1.0011718 收敛至 1.0005859。
- **06:02.65，t7253** 的父帧处在门内，玩家存档传送门冷却 10 刻。+1 紫色蒙层消退，+2 再现，+8 离开。下界火堆与地面保持连续。今后可在出门后再选跨进程接点。
- **09:48.80，t11776** 存档燃烧仅余 1 刻，+1 火焰消失符合倒计时。t12412、12467 仍余 90、34 刻，续段 +1 仍有火焰。**10:14.20、10:23.35** 附近烈焰人与烟雾粒子、**12:36.40** 近身猪灵姿态、若干接点手持物重新举起仍能看出重登痕迹。
- [水流画面](v2-open2.review/events-01.jpg) 中 t6540 头部相机格先进入水，视场角由 70° 降到 60°，玩家水中标志迟 1 刻。t6579 相机离水后恢复至 70°。
- [行动与等待](v2-open2.metrics.json) 中 24 段受阻共 61 刻，最长 6 刻。t13813、13833 各段水平位移为零，高度均增加约 0.501 格。10 刻内 8 刻受阻和实录报警均为零。7 段静止共 33 秒，包括排水 7.5 秒、进门 3.75 秒、等烈焰人 3.55 秒、4 次持金共 18.2 秒。最后一段在此次检查终点仍未结束。

### 追加检查至 v2-roof

这段观察止于 t19136。27 处接点都有镜头记录，均未标记恢复失配。t15241、15523、15944、16084 附近仍能看到猪灵姿态和举手动作重置，墙面连续。**15:29.35，t18587**，末地门房的续段以明确的水平角 14°、俯仰角 37° 和前行键起步。随后 6 帧都能看到门框，t18594 才切换到末地。该刻没有转头指令，角度差合计 113°，与实际跨维度同刻。参看 [交易接点](v2-roof.review/joins-04.jpg)、[门框与入末](v2-roof.review/joins-05.jpg) 及 [首次操作](v2-roof.review/review.json)。

## 终末之诗与整片原速复核

以下导出使用新的文件名。若已有成片，把 `$movie` 改成该片路径并略过 export 那一行。验片工具直接读取同名的 `.inputs.json` 和 `.index.json`。

```powershell
python.exe -B -X utf8 src/tas/line_credits.py verify --node $node
$movie = "$dir/R3-Continuity-check.mp4"
python.exe -B -X utf8 src/tas/line_credits.py export $movie --node $node
python.exe -B -X utf8 src/tas/v2_video_review.py $movie
Start-Process "$dir/video-review/watch.html"
```

本地复核页使用原 MP4。选择“从头原速播放”观看全片，点击右侧接点或异常窗口，从标记前一秒回放，可逐帧暂停核对。帧号以 CSV 和对应原片为准。整片播放、自动逐帧比对和具体现场复核三者分别记录。

1. `video-review.json` 重新计算父链各区间，核对源录像摘要、原始日记、所有实际输入和诗文收据。每个输出帧要有连续的时间戳、50 毫秒时长和正确分辨率。画面 0 至首次诗文刻包含首尾两帧，之后另有 600 帧诗文，只推进界面。按 Esc 后的生存档仍可编辑。
2. `video-review/frames.csv` 给出每个输出槽位、对应原片局部帧号、灰度误差和与前后槽位的误差。按帧序号分别解码成片及选定原片，采用 96×54 面积缩放灰度，误差以 255 为满量程。任一帧平均绝对误差大于 1，或相邻槽位好 0.25 以上，会标记并使脚本返回失败。相同静止帧无法仅凭像素区分，故另核对输入、帧号与时钟。
3. `review` 保留逐帧候选。`windows` 将相隔至多 4 帧的同类候选合并，图表标出峰值和含首尾帧的窗口范围。筛查视角平稳时画面上部灰度差超过 14、单帧往返变色、近黑或近白帧、静止画面超过或等于 40 帧时仍有移动或转向的情况。游戏内光照、爆炸、交互及诗文淡入均有可能被列出。核对原片和转向、投珠、换维度输入后再判定问题。
4. [首通整片回归](R3-First-Clear.video-review.json) 重跑命令为 `python.exe -B -X utf8 src/tas/v2_video_review.py tas/line/R3-First-Clear.mp4`。27,215 帧全部核对，时长 22:40.75，误差均值 0.109467，最大 0.445409 出现在 t23723。原验收报告公布的最大值为 0.446，缩放实现和舍入可能影响末位。旧片自身的镜头异常仍可见。

复核脚本对正式第二版更新 `video-review.json` 和同名证据目录。其他局部导出使用文件名前缀。重跑对照短片可从现成的 `Continuity-AB.index.json` 取出五个对应任务的第二版时码，分别对应首通 t5228、5502、9634、13938、24225。低顶段并排展示 120 帧，原速 6 秒。其余移动段各 80 帧，原速 4 秒。

```powershell
$ab = Get-Content "$dir/Continuity-AB.index.json" -Raw -Encoding utf8 | ConvertFrom-Json
$centers = @($ab.chapters | Where-Object { $_.newFrames } | ForEach-Object { ($_.newFrames[0] + $_.newFrames[1]) / 2 })
python.exe -B -X utf8 src/tas/v2_compare.py --node $node --video $movie --ticks @centers --out "$dir/Continuity-AB-check.mp4"
```

## 归档与独立校验

先完成正式成片验片，再对同一节点和文件执行归档。工具写入新的 ZIP，复核所有成员的 SHA-256 后才移至目标名。内置选定指针来自明确指定的节点。成片、原片、输入、父档、工具、已有审阅报告和图表随档保存，运行依赖仍使用原项目环境。请在独立目录查看归档，保留首通与当前项目的原件。

```powershell
$archive = "$dir/R3-Continuity-check.zip"
python.exe -B -X utf8 src/tas/line_archive.py $node $movie $archive
@'
import hashlib, sys, zipfile
with zipfile.ZipFile(sys.argv[1]) as z:
    pairs = [s.split("  ",1) for s in z.read("SHA256SUMS").decode().splitlines()]
    names = [name for _,name in pairs]
    assert len(z.namelist()) == len(set(names))+1 == len(names)+1
    assert set(z.namelist()) == set(names) | {"SHA256SUMS"}
    for digest,name in pairs:
        with z.open(name) as f:
            assert hashlib.file_digest(f,"sha256").hexdigest() == digest, name
    print(len(names),"verified")
'@ | python.exe -B -X utf8 - $archive
```
