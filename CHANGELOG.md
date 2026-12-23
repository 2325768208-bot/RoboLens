# Changelog

## 0.0.9 · 本地候选版本 / Release candidate

- 新增 Windows x64 实验性适配，支持盘符浏览、资源管理器路径粘贴和 UTF-8 命令行输出。新增 Windows 自动化验证任务，尚待实机验证。
- 原生读取 LeRobot v2.1 与 v3.0。网页可递归预览采集目录，按兼容性、日期和来源筛选批次。
- 按同一任务的中位时长定位过长、过短的示教。偏差阈值和起始、中间、末尾的低变化时长可调。
- 在同一时间轴上查看相机和动作曲线，循环复核疑似冻结区间。小数据集导入时深检，大数据集显示后台进度。
- 分开保存人工决定与清理清单。支持片段裁剪、整条剔除、导出经校验的新副本。
- 提供简体中文和英文界面，记住检测设置、缩放比例和侧栏状态。
- 采用 [RoboLens 署名许可 1.0](LICENSE)。提供[英文译文](LICENSE.en.md)、商业署名示例与[学术引用信息](CITATION.cff)。
- 新增可复现的 36 条合成示教、独立浏览器测试入口和分发包校验。

See [Quick start](README.en.md#quick-start) for the reproducible example. This entry describes a local candidate and does not imply publication to a package registry.
