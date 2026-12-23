# <img src="src/robolens/static/assets/mark.svg" width="32" alt=""> RoboLens

**在本机检查 LeRobot 示教数据，从异常直接跳到对应的画面和动作曲线。**

[English](README.en.md) · [快速开始](#快速开始) · [使用指南](docs/guide.md) · [检测规则](docs/analysis.md) · [参与开发](CONTRIBUTING.md) · [许可与商用](#许可与商用) · [学术引用](#学术引用)

RoboLens 直接读取 LeRobot Dataset **v2.1 和 v3.0**。打开一个数据集，或一次导入多个采集目录，就能找出时间戳错误、动作突变、异常时长和视频缺帧。逐帧复核后，可以导出报告，也可以把裁剪结果保存为一份新数据集。**源数据保持只读。**

![RoboLens 轨迹分析，前视和俯视相机与六通道动作曲线共用时间轴，标出第 37 至 47 帧](docs/images/review-zh.png)

上图是可复现的合成示例。EP 002 的俯视画面在第 37–47 帧几乎不变，同期前视相机的 10 对相邻帧都在变化。第 41 帧还有一次明显的肩部指令突变。点「循环复核」，就能把这几件事放在同一段回放里看。

## 快速开始

需要 **Python 3.10+**。下载并解压仓库，进入含 `pyproject.toml` 的项目根目录。前端已打包，无需安装 Node.js、LeRobot 训练框架或 GPU 驱动。

**平台支持**　Ubuntu 已实测。Windows 10/11 x64 为实验性支持，建议用 64 位 Python 3.12。已核对主要依赖的 Windows 预编译包并模拟测试盘符切换，尚未在 Windows 上完成端到端验证。macOS 和 Windows ARM64 未验证。开发用的性能基准脚本 `scripts/benchmark.py` 仅支持 Linux，日常分析无需运行。

### Windows PowerShell

在项目目录打开 PowerShell。下面直接使用虚拟环境中的程序，无需修改脚本执行策略。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install ".[web]"
.\.venv\Scripts\python.exe .\examples\pick_and_place.py .\work\Pick-and-Place
.\.venv\Scripts\robolens.exe ui .\work\Pick-and-Place
```

如果找不到 `py`，已安装 Python 3.12 且 `python --version` 显示正确版本时，第一条可改为 `python -m venv .venv`。已有数据时跳过最后两行，改用 `.\.venv\Scripts\robolens.exe ui "D:\示教数据\runs"`，将路径换成你的目录。也可以省略路径，在网页中直接粘贴资源管理器复制的路径。

### Ubuntu（Bash）

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install ".[web]"
python examples/pick_and_place.py work/Pick-and-Place
robolens ui work/Pick-and-Place
```

### 打开网页

打开 **[http://127.0.0.1:8765](http://127.0.0.1:8765/)**，保持终端运行。等概览显示「视频检查完成」，进入「异常中心」，筛选 `VID006`，点击 EP 002 的「定位」。焦点离开输入控件后，按空格播放或暂停，用 ← / → 逐帧查看。按 `Ctrl+C` 停止服务。

下文命令以 Bash 为例。Windows PowerShell 中，将 `robolens` 换为 `.\.venv\Scripts\robolens.exe`，将 `python` 换为 `.\.venv\Scripts\python.exe`。

- **已有数据**　跳过生成示例的命令，运行 `robolens ui`，点击「打开数据集」。选择含 `meta/info.json` 的目录，或选择上级目录预览并勾选多份采集记录。
- **重启后打不开网页**　回到项目根目录，Windows 运行 `.\.venv\Scripts\robolens.exe ui`，Ubuntu 运行 `.venv/bin/robolens ui`。端口占用时可用 `--port 8767`，按终端显示的地址访问。
- **缺少 libx264 或仅安装了 wheel**　改用 `robolens demo work/demo` 和 `robolens ui work/demo`。在这份棋盘格示例中，定位 EP 001 第 49 帧的 `VID004` 可对照两路相机的缺帧情况。两种生成器都要求使用新目录，已有示例可直接重新打开。

## 哪些示教值得先看

![合成数据概览，36 条示教中有两条过长、三条过短，异常表给出对应帧和检测依据](docs/images/overview-zh.png)

这 36 条示教属于同一任务，中位时长为 8.05 秒。按默认的 20% 偏差阈值，2 条超过 9.66 秒，3 条短于 6.44 秒。点击图下的数量即可筛选。跨目录也能比较时长。每组至少需要 3 条任务名相同的有效单任务示教。

| 想核对什么 | 在哪里看 |
| --- | --- |
| 元数据、Parquet 分片、索引、维度、NaN 或 Inf | 数据集详情和异常中心，查看规则编号、文件及帧位置 |
| 时间戳重复、倒退、间隔异常 | 定位到相邻帧，对照原始时间戳和标称帧率 |
| 动作突变、长时间保持 | 切换动作指令与观测状态，逐通道检查。低变化默认起始和末尾 2 秒、中间 1 秒 |
| 视频缺帧、时间偏移、疑似冻结、黑屏、过曝或模糊 | 在同一时间轴比较多路视频。小数据集自动解码，大数据集显示后台进度 |
| 需要剔除或裁剪的记录 | 在示教列表删除整条，或在回放中指定**保留**区间，最后「导出清理副本」 |

「确认错误」表示发现了可核实的不一致或读取失败。「待复核」需要结合任务判断，例如夹爪保持不动可能符合预期。**无提示只覆盖已执行的检查**，不能据此推断任务成功、训练效果或硬件丢帧率。

## 从复核到导出

- **复核记录**　对整条示教或片段标记保留、待复核或排除，保存到本机 SQLite。标记「排除」不会自动删除数据。
- **报告**　导出 JSON、离线 HTML、Markdown 摘要、异常 CSV 或筛选 CSV。分享前检查目录名、任务、相机名和复核备注。
- **清理副本**　显式加入的编辑才会写入新目录，保持原有 v2.1 或 v3.0 格式。视频会重新编码。自定义示教标注不会迁移，裁剪后需核对奖励和终止标记。[导出限制与存储位置](docs/guide.md#编辑和导出)

## 命令行

只检查结构、时间和动作可用 `python -m pip install .`，核心依赖为 PyArrow。要逐帧检查视频，安装 `".[video]"` 或上面的 `".[web]"`。

```bash
dataset=work/Pick-and-Place
robolens inspect "$dataset"
robolens check "$dataset"
robolens analyze "$dataset" --video --format html -o work/report.html
```

示例故意写入了重复时间戳，最后一条命令会生成报告并返回 **1**。报告路径必须在数据集外且尚不存在。命令行默认只核对视频引用，`--video` 开启解码。

| 退出码 | 含义 |
| --- | --- |
| `0` | 已执行的检查未发现确认错误 |
| `1` | 有确认错误。使用 `analyze --strict` 时，待复核或检查不完整也会返回 1 |
| `2` | 参数、路径或格式无效，扫描无法开展，或报告写入失败 |

## 使用边界与文档

服务仅监听本机回环地址，适用于可信的单用户电脑。数据集在本地读取，应用不上传数据、不发送遥测、不自动下载样本。界面支持简体中文、English 和 80%–125% 缩放。设置按浏览器和站点地址保存。

- [操作指南、批量导入、Python API 与格式边界](docs/guide.md)
- [时间与动作判据](docs/analysis.md) · [阈值配置示例](docs/analysis.example.json) · [视频检查与多相机对照](docs/video.md)
- [公开样本与复测方法](docs/public-samples.md) · [版本记录](CHANGELOG.md)
- [贡献指南](CONTRIBUTING.md) · [安全与隐私](SECURITY.md) · [第三方声明](THIRD_PARTY.md)

## 许可与商用

© 2026 董昱棋。RoboLens 采用自定义的 [RoboLens 署名许可 1.0](LICENSE)，[英文译文](LICENSE.en.md)供参考，中文正文优先。

**允许免费商用和闭源集成。** 销售原版或修改版，或用于商业产品、商业托管服务、收费数据检查和企业内部正式生产工具时，须向用户显著展示项目名与作者姓名。

> 本产品使用 RoboLens，由董昱棋开发。

有界面时放在主界面，或一步可达的「关于」「致谢」区域。纯命令行工具可放在帮助或版本输出中。无界面服务可放在主要用户文档或交付说明中。再分发时随附[许可中文正文](LICENSE)和 [NOTICE.md](NOTICE.md)，保留版权声明并标明修改。

个人学习、非商业科研、毕业设计、企业内部研发测试免显著署名。仅用 RoboLens 检查训练数据，独立训练并销售的模型无需因此署名。

**免署名授权**　可联系项目维护者洽谈，另行签订的付费书面协议生效后，按约定范围豁免。

## 学术引用

如果 RoboLens 帮助了你的研究，欢迎引用[软件条目](CITATION.cff)。引用自愿。请按实际使用的版本调整版本号。

```bibtex
@misc{robolens2026,
  author = {{董昱棋}},
  title  = {{RoboLens}},
  year   = {2026},
  note   = {Software, version 0.0.9}
}
```
