# 时间与动作分析

`robolens analyze` 在完整性扫描的同一次分片读取中收集单条示教的帧。逐条分析并保留指标和事件。内存随最大单条示教、读取批次、元数据和输出结果增长。不解码视频时只依赖核心安装。

## 生成和阅读报告

```bash
mkdir -p work
demo=$(mktemp -d work/timing.XXXXXX)
python scripts/generate_sample.py "$demo/sample" --timing
robolens analyze "$demo/sample" -o "$demo/report.json"
echo "$?"  # 1，包含刻意设置的时间错误
```

命令默认只打印摘要。指定 `-o` 或 `--output` 后会创建新的 UTF-8 JSON，目标必须在数据集外，不会覆盖已有文件。用 `-o -` 将纯 JSON 输出到标准输出。建议优先使用文件选项，由工具检查路径。报告可能含文件名、通道名和原始数值，对外分享前请检查。

- `dataset` 包含声明信息。`coverage` 标明已读行数、分片数和未覆盖范围。`integrity` 包含结构问题的计数及每条规则最多 8 个例子。
- `summary.total_errors` 统计结构错误、时间错误以及启用视频检查后的解码与网格错误。`episodes_with_events` 包含触发分析或视频事件的示教，不含仅有结构错误的示教。仅出现 REVIEW 时默认退出码为 0，使用 `--strict` 则为 1。确认错误为 1，输入、报告写入或无法扫描为 2。
- `episodes` 按编号排序。先看 `unchecked` 了解跳过的项目，再看 `events` 的规则、证据和处理建议。帧区间两端均包含，原始时间单位为秒，重复或倒退时保留原始值。通道编号从 0 开始，名称见 `channels`。无可靠帧索引时跳过该条分析，缺少有效动作向量时保留时间检查。
- 合成样本中，Episode 0 是正常对照。Episode 1 的第 9–10 帧时间重复，10–11 帧时间倒退，11–12 帧间隔过大。第 27–29 帧的 action[1] 存在尖峰，另有首、中、尾三段低变化区间，起始 1.3 秒和末尾 1.2 秒默认不提示，中段 1.1 秒触发复核。Episode 2 只有两帧。

## 规则与阈值

配置文件必须是 JSON 对象，可只填写要改的项。示例见 [analysis.example.json](analysis.example.json)。

```bash
robolens analyze /path/to/dataset --config docs/analysis.example.json -o work/new-report.json
```

| 规则 | 默认判据 | 解释 |
| --- | --- | --- |
| TIME001 / TIME002 | 相邻时间差为 0 / 小于 0 | 记录时间重复或倒退，ERROR |
| TIME003 | 相邻正时间差与 1/FPS 的差值超过 20% 周期加 0.0001 秒 | 需复核的记录间隔，不能据此确认硬件丢帧 |
| MOVE001 | 单通道相邻动作差的绝对值超过下述阈值 | 合并同通道连续越界的边，保留峰值及阈值 |
| IDLE001 | 所有动作通道持续低变化，起始、末尾至少 2 秒，中段、全程至少 1 秒 | 首段、中段、尾段或整条，可能是任务所需的保持 |
| DUR001 | 同任务至少 3 条，标称时长与中位数偏差绝对值超过 20% | 整条待复核，证据含组内条数、中位数、方向、偏差和阈值 |
| SHORT001 | 帧数 / FPS 小于 0.25 秒 | 示教较短，建议检查任务上下文 |

`interval_tolerance` 为相对周期容差，`grid_tolerance_s` 为绝对容差。所有可用帧均落在 frame_index / FPS 容差内且至少有两帧时，clock 标为 matches_nominal_grid。偏离时为 off_nominal_grid。证据不足时为 unknown。匹配网格只描述数据形态。[LeRobot 标准写入器](https://github.com/huggingface/lerobot/blob/main/src/lerobot/datasets/dataset_writer.py) 可从帧号生成时间，真实采集时钟、相机丢帧率与传感器同步未测量。

对每条示教的每个原始 action 通道独立计算。令 R 为 P95 与 P05 之差，m 为绝对一阶差分的中位数，MAD 为这些差分对 m 的绝对偏差中位数。

- 至少 `min_steps`（默认 8）个差分后才检测突变。阈值取 `spike_abs`、`spike_fraction × R`、3m、`m + spike_mad × 1.4826 × MAD` 以及有效步长下限的最大值。超过 `spike_abs` 的步数达到 min_steps 时，后者为这些步长中位数乘 `active_step_factor`。这可抑制频繁重复的量化小步进，仍可能漏掉持续性异常。
- 通道名称含 gripper 时默认只跳过该通道的突变检测，防止把开合当成故障。可设 `include_gripper_spikes` 为 true。无名称则照常检测。完全未知的控制语义需要人工判断。
- 低变化区间从左到右累计通道最大值与最小值，任一通道的跨度超过 `max(idle_abs, idle_fraction × R)` 时重开一段。持续时间按首末帧编号差除以 FPS 计算。起始用 `head_idle_s`，中段用 `idle_s`，末尾用 `tail_idle_s`，达到阈值即提示。三个阈值独立，均可填正小数。整条示教都处于同一低变化区间时，按中段阈值仅提示一次。裁剪工具可定位持续至少 1 秒或已触发复核的末尾保持段（`trailing_hold`）。短示教以 `short_s` 判断。恒定的增量、速度或力命令未必对应机器人静止。
- 同任务比较在当前数据集或导入批次内按单个完全相同的任务名分组，跳过帧边界不可用的示教。计算 `100 × (帧数 − 组内帧数中位数) / 组内帧数中位数`，绝对值严格超过 `duration_pct` 才提示。多任务示教、任务索引不可信或样本不足时不推断。
- 另提供各通道一至三阶差分绝对值的第 95 百分位，分别乘 FPS 的一至三次方。它们是**基于标称周期的命令变化指标**。只有在命令确为位置且单位与采样间隔可信时，才可解释为对应单位的速度、加速度与加加速度。缺少足够帧时返回 null。没有计算实测关节导数或 action 与 state 跟踪误差。

```python
from robolens import Config, analyze, open_dataset

result = analyze(open_dataset("/path/to/dataset"), Config(idle_s=2.0))
print(result.to_dict()["summary"])
```

默认阈值仅作初筛。规则不判断任务成败、不预测模型训练效果，也不会删改任何帧。
