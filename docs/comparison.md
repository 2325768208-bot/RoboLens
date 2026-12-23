# RoboLens v0.0.7 · 同类工具与改进取舍

2026-12-15 按公开项目说明核对功能。仅比较公开描述，未对这些工具做速度、检出率或误报率排名。没有复用对方的实现。

| 参考项目 | 值得借鉴的能力 | RoboLens 的取舍 |
| --- | --- | --- |
| [LeRobot Dataset Visualizer](https://github.com/huggingface/lerobot-dataset-visualizer) | 同步回放、动作分析、按低运动量或突变等筛选、导出示教编号、3D 回放 | 优先让用户从一条异常跳到目标相机和对应帧，循环复核后直接保存片段决定。暂不引入 3D 模型 |
| [lerobot-doctor](https://github.com/jashshah999/lerobot-doctor) | 视频参数、重复轨迹、数据划分重叠、Markdown 报告 | 加入分辨率与帧率检查，提供可粘贴到问题单的摘要。尚未做重复轨迹和跨划分重叠检测 |
| [lerobot-dataset-lint](https://github.com/easyrider11/lerobot-dataset-lint) | 轻量元数据与统计检查，提供严格退出码 | 保持基础安装只依赖 PyArrow。按需用 --video 加入解码，用 --strict 将待复核和未完成项纳入自动验收。v0.0.7 仅直接读取 v3.0，v0.0.8 起也支持 v2.1 |
| [score_lerobot_episodes](https://github.com/RoboticsData/score_lerobot_episodes) | 按条评分筛选，可选视觉语言模型 | 保留证据、规则和人工判定，避免把场景静止直接视为任务失败。暂不引入模型推理 |

## 本版重点

相机画面冻结时，优先回答同一时段另一视角是否在变化。通过 [视频检查](video.md) 获得可比帧数，点选高亮相机循环查看，再按帧段标记与导出。仅使用本地文件，无需上传示教。此组合是产品侧重点，未做独家功能声明。

公开快照 so101-spinning-table-failures 有 3 条示教、1,012 帧，3 路相机全部完成解码。共有 4 段腕部相机疑似冻结、0 项确认错误。对照头部相机得到下表。深度相机跳过画质比较。

| EP | 腕部疑似冻结区间（含首尾） | 头部相机变化对数 / 可比对数 |
| --- | --- | --- |
| 001 | 86–115 | 12 / 29 |
| 001 | 116–140 | 12 / 24 |
| 002 | 98–147 | 25 / 49 |
| 002 | 148–225 | 50 / 77 |

用 `python scripts/benchmark.py work/public` 在同一台 Linux 机器重跑 [8 套公开快照](public-samples.md)，共 1,984 条示教、127,431 条数据行。完成 2,090 / 2,090 个视频窗口，匹配 159,054 帧，0 项确认错误、179 项待复核。该结果用于与 [v0.0.6 基线](release.md) 做回归比较。样本参与过调参，无法据此推断准确率或训练效果。

## 使用建议

```bash
robolens analyze work/public/so101-spinning-table-failures --video --format md -o -
robolens analyze work/public/so101-spinning-table-failures --video --strict --format md -o -
```

第一条在本机返回 0。第二条因存在待复核事件返回 1，仍在标准输出生成报告。无法执行时返回 2。需要完整的帧对证据和覆盖范围时导出 JSON。发布报告前先检查数据集名称、相机名称与人工备注的授权范围。

下一项可独立验证的改进是检测跨训练集和验证集的重复轨迹。应先定义重复范围，再用完全相同、仅动作相同、状态相同但任务不同的样本测试，避免自动排除合法示教。
