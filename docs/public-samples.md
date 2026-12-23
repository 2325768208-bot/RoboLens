# 公开数据自查记录 · RoboLens v0.0.2

8 套本地 LeRobot v3.0 样本合计 1,984 条示教、127,431 帧。核验各仓库的许可证字段和实际 meta/info.json 后，按固定版本取用数据、元信息与视频，共 58 个文件、1,013,159,736 字节。文件下载后对照 Hub 提供的 Git blob 或 LFS 哈希校验。修订号、许可和逐文件 SHA-256 见 [样本清单](public_samples.json)。项目仓库不分发这些数据。请按各数据卡和许可条件使用。

下表是 v0.0.2 的历史基线，当时尚未引入视频深检与同任务时长比较。当前版本的复核数量会变化。[视频规则](video.md) · [复现环境](release.md)。动作与状态维度相同。复核列统计至少触发一次时间或动作提示的 Episode 数。突变和低变化列按事件计数，一条示教可触发多次。

| 来源 | 数据卡许可 | 维度 | FPS | 示教 | 帧 | 复核 | 突变 | 低变化 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [PushT](https://huggingface.co/datasets/lerobot/pusht) | MIT | 2 | 10 | 206 | 25,650 | 40 | 46 | 0 |
| [xArm medium](https://huggingface.co/datasets/lerobot/xarm_lift_medium) | MIT | 4 | 15 | 800 | 20,000 | 0 | 0 | 0 |
| [xArm medium replay](https://huggingface.co/datasets/lerobot/xarm_lift_medium_replay) | MIT | 4 | 15 | 800 | 20,000 | 10 | 10 | 0 |
| [SO-101 抓放](https://huggingface.co/datasets/lerobot/svla_so101_pickplace) | Apache-2.0 | 6 | 30 | 50 | 11,939 | 12 | 1 | 11 |
| [SO-101 转盘成功组](https://huggingface.co/datasets/ewinchell07/so101-spinning-table-success-head-wrist) | Apache-2.0 | 6 | 30 | 25 | 8,830 | 3 | 0 | 3 |
| [SO-101 转盘失败组](https://huggingface.co/datasets/ewinchell07/so101-spinning-table-failures) | Apache-2.0 | 6 | 30 | 3 | 1,012 | 0 | 0 | 0 |
| [ALOHA 仿真人工示教](https://huggingface.co/datasets/lerobot/aloha_sim_transfer_cube_human) | MIT | 14 | 50 | 50 | 20,000 | 3 | 4 | 0 |
| [ALOHA 仿真脚本示教](https://huggingface.co/datasets/lerobot/aloha_sim_transfer_cube_scripted) | Apache-2.0 | 14 | 50 | 50 | 20,000 | 50 | 100 | 0 |

## 如何复测

按清单中的仓库名和 revision 从 Hugging Face 获取指定文件，保留各文件的相对路径，存放于 `work/public/<仓库短名>/`。例如 PushT 的元数据位置为 `work/public/pusht/meta/info.json`。下列脚本只读取本地文件，不联网。缺少数据或哈希不匹配会退出并提示。

```bash
source .venv/bin/activate
python scripts/verify_public.py work/public
robolens analyze work/public/svla_so101_pickplace
robolens analyze work/public/aloha_sim_transfer_cube_scripted -o work/aloha-new.json
```

自查脚本先核验文件，然后分析原始样本，对每套数据第一条示教的内存副本分别设置中间帧时间重复、通道 0 出现大幅尖峰。默认配置下命中 16/16 个受控事件。该测试检查规则能否定位明显扰动。阈值开发用过这些样本，扰动很强，不能据此估计实际召回率和误报率。

## 结果边界

- 所有记录通过本版结构和时间检查，时间戳均与 frame_index / FPS 网格相符。无法由此确定硬件丢帧率。视频文件只核对引用和存在性，未解码或验证画面质量。
- ALOHA 脚本组 50 条均在相同位置触发两次提示。建议优先对照控制脚本中的动作切换点，不能按提示数量给数据集排好坏。
- 转盘任务成败来自发布者标签。3 条失败记录均未触发默认时间或动作规则，25 条成功记录有 3 条提示动作变化较小。任务成败、记录完整性和动作统计各自回答不同问题。
- 可用 `python scripts/generate_sample.py work/new-broken --broken --video` 和 `python scripts/generate_sample.py work/new-timing --timing` 补充确认损坏与时间异常的正例。生成器拒绝写入已存在目录。
