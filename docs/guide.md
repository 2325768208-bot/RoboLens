# RoboLens 使用指南

[快速开始](../README.md#快速开始) · [批量导入](#打开自己的数据集) · [编辑和导出](#编辑和导出) · [命令行](#命令行) · [支持范围](#支持范围) · [Python 接口](#python-接口)

## Windows 使用

先按 [PowerShell 安装步骤](../README.md#windows-powershell)在本机创建虚拟环境。请勿复制 Linux 的 `.venv`。Windows x64 的适配仍待实机验证，性能基准脚本 `scripts/benchmark.py` 仅支持 Linux。

- Python 3.12 及以上的 Windows 目录选择器可切换盘符。若未显示驱动器列表，直接粘贴绝对路径。资源管理器「复制文件地址」带的双引号可保留。批量导入选择各数据集的上级目录。
- 报告和清理副本应输出到数据集外的新路径。视频裁剪仍需相应的 PyAV 编码器。缺少 libx264 时，可使用 `.\.venv\Scripts\robolens.exe demo work\demo` 生成较小的示例。
- 以下命令将 JSON 直接写入 UTF-8 文件。分析包含确认错误时仍会返回 1。请替换示例路径。

```powershell
$dataset = "D:\示教数据\sample"
.\.venv\Scripts\robolens.exe inspect "$dataset"
.\.venv\Scripts\robolens.exe check "$dataset"
.\.venv\Scripts\robolens.exe analyze "$dataset" --video -o .\work\report.json
```

## 安装选项

在源码根目录激活虚拟环境。首次安装需要访问包源或提供本地依赖。核心版只依赖 PyArrow。使用 `python -m pip install .` 安装核心版，`python -m pip install ".[video]"` 增加视频检查，`python -m pip install ".[web]"` 同时安装视频与网页功能。前端资源已随包提供。找不到命令时可使用 `python -m robolens --version` 确认当前环境。

如果手里只有 Wheel，在文件所在目录将安装命令换成 `python -m pip install './robolens-0.0.9-py3-none-any.whl[web]'`。生成器拒绝覆盖现有目录。仅安装基础版时可用 `robolens demo work/core-demo --no-video`。

## 打开自己的数据集

网页和命令行都会根据 `meta/info.json` 中的 `codebase_version` 自动识别 v2.1 和 v3.0。直接选择含 `meta/` 的根目录。若每次采集各有一份 `meta/info.json`，可在网页批量打开，无需转换、合并或修改源文件。

**批量导入**　将上级目录粘贴到「打开数据集」，点击「打开并分析」。当前目录没有 `meta/info.json` 时，先递归查找子数据集并预览元信息。选择目录日期、勾选需要的记录，核对示教数后点击「开始分析」。也可以用 `robolens ui /path/to/runs` 直接打开预览。

- 按版本、机器人、FPS 和特征定义分组，每次分析一个兼容组。日期来自目录名，默认选择示教数最多的组和日期，可切换「全部日期」。切换时重新全选当前范围。隐藏目录和符号链接不参与递归，找到数据集即停止向下查找。空数据集（含元信息但没有示教）或无效元信息可在跳过列表核对。扫描最多遍历 20,000 个目录，最多选 1,000 份数据集。
- 按相对路径和原编号排序，批次内从 EP 000 连续编号。示教列表可搜目录名，轨迹页可查看来源。JSON、CSV 与 HTML 保留来源映射。复核标记与当前批次绑定，重新检测沿用相同选择。
- 清理副本写入上级目录之外的新目录。批量导出要求源数据集无划分或全部属于 train。其他划分请单独打开导出。

激活环境后运行 `robolens ui`。前端资源已内置，使用界面无需安装 Node.js。

打开 [http://127.0.0.1:8765](http://127.0.0.1:8765)，点击「打开数据集」浏览目录，或粘贴包含 `meta/info.json` 的本机文件夹路径。也可以运行 `robolens ui "/path/to/dataset" --port 8765` 让页面启动时自动分析指定数据集。相对路径以启动服务的目录为准。按 Ctrl+C 停止服务。

## 回放与复核

1. 在「数据概览」点击时长柱查看对应的示教，或点击检查结果图例筛选示教。状态只反映已执行的检查，百分比不能用作训练质量评分。
2. 在「异常中心」按规则或级别过滤。点击「定位」打开示教并高亮异常帧区间。回到原列表可保留筛选和页码。输入数字或 EP 编号可精确定位示教。数据集级错误可展开详情。结构规则每种最多保留 8 个定位示例。
3. 在「轨迹分析」切换动作与观测状态。点击相机名旁的按钮放大或还原，窄屏可横向切换相机。悬停查看数值，点击或拖动滑块选帧，使用加减号缩放，点击通道名显隐曲线。无效数值会断线。帧边界不可靠时不绘制曲线。当前仅绘制一维信号向量。相机预览与曲线共用选定帧，悬停只临时读取曲线。
4. 导入前即可从侧栏「数据概览」下方打开「检测设置」。在批量导入预览中可先点「取消」返回，再调整参数。「检测设置」、概览和示教列表中的参数会自动保存在当前浏览器的本地存储中。同一浏览器配置和地址（含端口）下，切换数据集、刷新或重启后继续使用上次的设置。无效输入不覆盖上次的有效值。点击「恢复默认值」立即清除已保存的参数。当前报告仍使用分析时的参数，可点「应用并重新分析」更新。导入带视频的数据集时自动深度检查，完成后从「异常中心」按 VID 规则定位。「数据概览」可手动重新检查。
5. 在「轨迹分析」下方展开「人工复核」，为整条示教或指定片段标记保留、待复核或排除，填写备注并保存。「示教列表」可按整条决定筛选。顶部格式菜单支持方向键选择、Enter 确认和 Esc 关闭。选好格式后点击「导出报告」，文件由浏览器下载，请保存到数据集之外。

概览优先列出仍需处理的确认错误。「保留」和「排除」可完成复核，自动结果始终保留。选择片段时需覆盖完整事件，部分覆盖或决定互相冲突时仍需复核。片段决定优先于整条决定。切换页面前请保存草稿。数据集级问题和结构错误示例可在异常中心展开查看。

**界面设置** 在顶栏右侧，打开后可在「关于 RoboLens」查看作者署名。命令行可运行 `robolens --help` 查看署名和许可名称。窄屏下入口显示为语言图标。可随时切换简体中文或 English，调整整个工作区的缩放比例（80%、90%、100%、110%、125%）。点回转箭头恢复 100%，按 Esc 关闭。设置即时生效，不触发重新分析。语言、缩放和桌面侧栏的折叠状态按浏览器和站点地址（含端口）自动保存，独立于检测设置。数据集内容、复核备注和导出文件保留原文，部分底层错误也会以原文显示。

浏览器在本地保存检测参数和界面偏好，不保存数据集路径或示教内容。清除网站数据会移除参数，无痕窗口关闭后也可能不保留。命令行仍使用默认值或指定的配置文件。

**视频检查进度**　所有相机合计不超过 5,000 帧，且去重后的视频文件总量不超过 128 MiB 时，网页在导入时直接完成深检。超过任一限制时先显示基础结果，在后台逐帧检查。进度条显示已处理的相机帧数及百分比。检查期间可切换页面、播放和标记，结果自动更新，报告导出暂时停用。无相机数据集跳过视频检查。

后台处理期间，示教检查结果显示「检查中」，已发现的问题仍可定位。若部分视频缺失或不能解码，显示「检查未完成」，仍可导出包含覆盖范围的 JSON、HTML 及异常明细，修复后点击「重试视频检查」。切换数据集会结束旧会话。检查进度保存在内存中。启动时指定了数据集路径，刷新会重新打开该路径。未指定路径时需手动重开。重新打开后检查从头开始，已保存的人工复核记录保留。

服务仅监听本机回环地址，面向单用户可信电脑。目录选择器会列出当前进程可读的非隐藏子目录。请勿转发到公网或其他用户可访问的网络。应用只在内存中保留最近 6 个数据集索引及报告，曲线按需读取。不要在数据集正在写入时进行检查。

## 编辑和导出

1. 导入数据集。「数据概览」按任务分别比较标称时长（帧数 / FPS）。同一数据集或所选批次内，任务名完全相同的单任务示教至少有 3 条可比较时，偏离组内中位数超过 20% 的示教会标为待复核。即使没有超出阈值的示教，也可点击「按偏差查看」从大到小查看绝对偏差。概览和示教列表中的「偏差阈值」会同步更新时长提示及导出报告，无需重新检查视频。点击超出时长范围的条数可筛选过长或过短的示教。独立采集目录可通过上级目录批量导入。
2. 在列表点击「删除」，或点击「编辑」，在播放控制旁展开「裁剪」，选择**保留**的起止帧（从 0 开始，含首尾），点「加入裁剪」。可用「定位末尾低变化」将结束帧设在保持动作的第一帧。起始和末尾动作持续低变化满 2 秒、中段满 1 秒时提示复核。整条示教都没有明显动作时使用中段阈值。三个时长和同任务时长偏差可在「检测设置」独立调整，支持小数。输入有效值后自动保存。点击「应用并重新分析」更新当前报告。
3. 导出前可撤销。点击「导出清理副本」核对清单，指定数据集之外、父目录已存在的新目录，确认后查看进度。至少保留一条示教，每条仅支持一个连续区间。待导出操作只在当前页面暂存，人工复核标记不自动参与编辑。**原始数据保持不变**，不会覆盖已有目录。

副本保留 v2.1 或 v3.0 格式，重建帧索引、示教编号、划分和基本统计，截去开头时将时间戳平移至零。视频按示教独立重编码并核对解码像素、帧数和时序，需要额外时间与磁盘空间。支持无视频数据和常见单流 8 位 YUV 420/422/444（H.264）、灰度 8/10/12 位（HEVC），需本机有对应编码器。内嵌图片或保留区间缺视频帧时会停止导出。仅重建标准示教元数据，图像统计使用抽样，不重算分位数。自定义示教注释不会迁移，保留帧上的奖励、终止等自定义字段也不会自动改写，训练前请核对。

## 棋盘格演示与报告格式

在项目根目录激活已安装 Web 依赖的环境。生成器只接受新目录。下面的合成数据含有意注入的时间戳错误和视频缺帧，分析命令预期返回 1，仍会写出完整报告。若只用命令行检查视频，可单独安装 `python -m pip install -e '.[video]'`。

```bash
robolens demo work/video-demo
robolens ui work/video-demo
# 另一个终端激活同一环境后执行
robolens analyze work/video-demo --video --reviews -o work/video.json
robolens analyze work/video-demo --video --reviews --format html -o work/video.html
robolens analyze work/video-demo --video --strict --format md -o work/summary.md
robolens analyze work/video-demo --video --format csv -o work/issues.csv
robolens analyze work/video-demo --video --reviews --format selection -o work/selection.csv
```

打开 [本地页面](http://127.0.0.1:8765/)，先看「确认错误」和「待复核事件」。当前验证环境下演示样本有 3 条示教、122 个数据帧、243 个匹配相机帧，预期产生 3 项确认错误和 8 项待复核提示。点击「开始复核」定位第一个错误。在「人工复核」中确认片段范围并保存决定，再点击「下一项未复核」。若要验证缺帧，可直接定位 EP 001 第 49 帧，对照 top 与 wrist 两路画面。

- 双相机示例为 10 FPS。EP 001 的腕部视频从 0 秒开始，顶部视频从 6 秒开始。检查 VID006 疑似冻结和第 49 帧 VID004 缺口。EP 000 含黑屏、过曝及低纹理片段。另用 `python scripts/generate_video.py work/control --clean-video` 可生成画面对照组，时间与动作注入仍保留。
- 「轨迹分析」可播放、暂停、调速（0.25–2×）、首尾跳转、前后逐帧和拖动定位。页面焦点离开输入控件后，空格切换播放，方向键逐帧。相机按各自的 MP4 时间窗与标称 FPS 对齐。仅显示本地 JPEG 预览，深度图为灰度示意。播放性能受机器与编码影响，连续播放可能跳过显示帧，精查请暂停逐帧查看。
- CLI 默认不读取人工记录，`--reviews` 让 JSON、HTML 和筛选 CSV 包含本机标注。HTML 可离线打开。异常 CSV 包含结构错误示例和逐条分析事件。筛选 CSV 的 recommendation 只建议复核或记录无提示，decision 列保留人工决定。片段为独立行，起止帧均包含，允许重叠，人工标记不改变自动检查或原数据。分析不会剪辑、删除或重写示教。CLI 拒绝写入源目录或覆盖文件。
- 本机 SQLite 在首次保存时创建，Windows 默认位于 `%LOCALAPPDATA%\RoboLens\reviews.sqlite3`。Linux 默认使用 `$XDG_STATE_HOME/robolens/reviews.sqlite3`，未配置时用 `~/.local/state/robolens/reviews.sqlite3`。若 Windows 已有旧位置的记录，会继续读取和写入原数据库。可通过 `ROBOLENS_STATE_DIR` 指定数据集外的目录。记录按绝对路径、元数据及相关文件大小和修改时间区分，移动或更新数据集后可能不会自动匹配。它是本地标识，不保证识别保留大小和时间戳的修改。网页和 CLI 应使用相同账户和状态目录。
- [视频规则、检查边界与验证结果](video.md) 中列有判据与限制。不要用标称时间或视频文件推算硬件丢帧率。

## 命令行

传入包含 `meta/info.json` 的本地根目录，路径中有空格时加引号。

```bash
robolens inspect "/path/to/my dataset"
robolens check "/path/to/my dataset"
robolens analyze "/path/to/my dataset" --output work/report.json
```

- `inspect` 读取元数据、引用及 Parquet 文件尾部的行数，不扫描数据页。Declared 是声明值，Observed 是读到的有效元数据记录数和可读分片行数。时长按声明帧数 / FPS 计算。未知维度标为 unknown。
- `check` 在以上步骤后按需投影列，每批默认 4096 行。每个引用的数据分片扫描一次。输出中的 row 是分片内从 0 开始的行号，episode 和 frame 是文件中的原始值。遇到不可读文件会尝试继续检查其他分片，出现 PARTIAL 时请查看未覆盖项目。
- `analyze` 同时执行结构检查和时间、动作分析，区分确认错误与待复核提示。使用 `-o 新文件.json` 保存报告，或 `-o -` 只输出 JSON。详见 [检测依据、默认阈值和完整演示](analysis.md)。
- 三个命令都可能返回非零值。定位依据是当前执行的检查。默认仅查视频引用。使用 `analyze --video` 才会逐帧解码检查。

可选的 `analyze --strict` 适合自动验收。只要本次范围内有待复核事件或未完成的检查（例如样本过短），也会返回 1，报告仍会写出。按配置跳过具名夹爪不计，未指定 `--video` 时不会要求解码。人工标记不改变退出码。`--format md` 生成最多 20 条的复核摘要，优先展示确认错误，不含人工备注。分享前检查数据集名、相机名及其他敏感信息。

| 默认退出码 | 含义 |
| --- | --- |
| 0 | 本次执行的检查未发现确认错误 |
| 1 | 检测到确认错误，至少能执行部分检查 |
| 2 | 参数或目录无效、格式不支持、路径越界，或缺少可扫描的分片等导致扫描无法开展 |

### 用合成数据复现

```bash
# mktemp 保证每次使用新目录，生成器拒绝写入已有目录
mkdir -p work
demo=$(mktemp -d work/demo.XXXXXX)
python scripts/generate_sample.py "$demo/good" --video
python scripts/generate_sample.py "$demo/broken" --broken --video

robolens inspect "$demo/good"
robolens check "$demo/good"
echo "exit=$?"                 # 0
robolens check "$demo/broken"
echo "exit=$?"                 # 1
robolens check "$demo/absent"
echo "exit=$?"                 # 2
```

正常样本有 2 个任务、3 条示教、2 个数据分片、12 帧，标称 10 FPS，总时长 1.2 秒。去掉 `--video` 可生成不含相机的样本。带 `--video` 的 MP4 仅为路径测试占位文件，**不能播放**。样本只模拟本工具所读字段，未生成训练统计量，不能充当可训练数据集。

异常样本含重复帧号、NaN、Inf、动作维度错误、无效任务 ID、错误的示教长度和缺失的视频引用。可先找 `NUM001`，定位 `episode=1 frame=0` 的 `action[1]=nan`。一个故障可能触发多个规则，例如错误长度可同时与行区间和实际行数矛盾。错误总数按触发次数计算，每条规则最多展示 8 个示例。

## 支持范围

依据 [LeRobot v3.0 文档](https://huggingface.co/docs/lerobot/lerobot-dataset-v3)、[元数据实现](https://github.com/huggingface/lerobot/blob/main/src/lerobot/datasets/dataset_metadata.py)、[分片写入实现](https://github.com/huggingface/lerobot/blob/main/src/lerobot/datasets/dataset_writer.py) 和 [官方示例字段](https://huggingface.co/datasets/lerobot/pusht/blob/main/meta/info.json)。

- **v2.1** 支持 [官方按条分文件的布局](https://github.com/huggingface/lerobot/blob/v0.3.3/src/lerobot/datasets/lerobot_dataset.py)。按行读取 UTF-8 的 `meta/tasks.jsonl` 和 `meta/episodes.jsonl`。按示教编号排序、累加长度计算全局行区间，以编号整除正整数 `chunks_size` 获得分块编号。支持路径字段 `{episode_chunk}`、`{episode_index}` 和视频中的 `{video_key}`。按每条示教一个 Parquet、每路相机一条示教一个 MP4 读取。视频从 0 秒对齐，按声明帧数与 FPS 检查缺帧和多余尾帧。若缺少先前示教编号或长度，后续行区间不可靠，会标为未完整检查。训练统计文件 `meta/episodes_stats.jsonl` 不参与读取或校验。
- **v3.0** 支持本地标准 Parquet 存储。读取 `meta/info.json` 的总数、特征、FPS、机器人及路径模板。允许 `{chunk_index}`、`{file_index}` 和常见十进制补零格式（如 `{chunk_index:03d}`），视频还支持 `{video_key}`。拒绝绝对路径、父目录穿越和解析后指向根目录外的符号链接。
- v3.0 的 `meta/tasks.parquet` 读取整数 task_index 和字符串 task，也兼容 pandas 写出的 `__index_level_0__` 标签列。读取 `meta/episodes/**/*.parquet` 中的 tasks、length、全局半开区间 [dataset_from_index, dataset_to_index)、数据分片及各相机独立分片和时间窗。每条示教指向一个数据分片，每个分片可以包含多条示教。
- 数据列包括 index、episode_index、frame_index、task_index、timestamp，以及声明的 action 和 observation.state。`check` 仅验证时间戳数值有效性，`analyze` 还会判断单调性和间隔。动作和状态按原始数值读取，维度由 features 声明，不假设角度、关节或控制语义。
- 两种版本均优先使用元数据声明的 `action`。只在未声明该列时使用已声明的 `action.qpos`，在内存中映射为 `action`。不自动混用 `action.eef`。缺失已声明的标准动作列会报告 COL001。JSON 的 `dataset.signal_sources` 记录实际字段。

| 规则 | 检查依据 |
| --- | --- |
| PATH001 | 非法路径或越界引用，立即停止 |
| FILE001–003 | 元数据分片、数据文件尾部、选定列的数据页无法读取 |
| META001 | 声明总数与可核实的记录、区间终点或分片行数不符 |
| EP001–004 | Episode 字段和唯一性、长度、全局区间连续性、实际行数 |
| TASK001–003 | 任务表 ID 与名称、示教任务列表、帧任务引用 |
| VID001–002 | 相机分片编号和正向时间区间、视频文件是否存在 |
| VID010 | 同相机、同文件的示教时间窗重叠，容差 0.025 帧。请核对是否有意复用 |
| VID011–012 | 声明分辨率与解码尺寸、标称 FPS 与文件平均帧率的差异 |
| VID003–009 | 可选 MP4 检查，覆盖解码、帧数、时间、冻结、暗场、过曝及模糊 |
| COL001–002 | 必需列缺失或重复，信号列与声明不符 |
| IDX001–002、FRAME001 | 示教归属及顺序、全局索引、分条归零的帧序列 |
| DIM001、NUM001 | 信号形状，信号及 timestamp 的空值或非有限数值 |

不检查未被引用的额外文件、训练统计量、任意自定义列或完整二进制内容。不检查嵌入式图像或测量真实采集时间。仅在选定列提供页校验和时才可用该校验和进一步识别损坏。数据扫描按批进行，元数据常驻内存。已使用合成样本和 [8 套公开 v3.0 数据](public-samples.md) 自查。v2.1 覆盖独立视频文件与纯数值数据。未验证其他版本、Lance 或远程存储。

## Python 接口

```python
from robolens import open_dataset, check

dataset = open_dataset("/path/to/my dataset")
print(dataset.tasks)
print(dataset.episodes[0].videos)
report = check(dataset, batch_size=4096)
print(report.counts, report.skipped)
if not report.total and not report.skipped:
    for frame in dataset.frames(0):
        print(frame["frame_index"], frame.get("action"))
```

`open_dataset` 的元数据问题可在 `dataset.metadata` 查看。无法打开时可能抛出 `robolens.InputError`。`frames(i)` 适合在通过校验后按需读取一条示教，会流式过滤对应分片。批量检查请直接调用 `check(dataset)`。
