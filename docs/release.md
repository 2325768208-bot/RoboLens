# 本地构建与发布检查

## 复现检查

在全新源码目录中按[贡献指南](../CONTRIBUTING.md)安装开发依赖。网页构建需要 Node.js 22.12+，运行已构建的网页只需要 Python 环境。

```bash
npm --prefix web ci
npm --prefix web run build
python -m pip check
python -m pytest -q
python scripts/prepare_ui_tests.py --synthetic-only
```

需要对照真实数据时，可另外按[快照清单](public_samples.json)准备八套公开数据。在工作区内执行以下只读检查。它们不会自动下载数据。请区分 Playwright 的跳过和通过。

```bash
python scripts/verify_public.py work/public
python scripts/prepare_ui_tests.py
python -m scripts.verify_playback
python scripts/benchmark.py work/public
```

## 构建安装包

从干净检出构建，避免复用历史版本的 build 目录。下列 Bash 命令用新的输出目录隔离每次构建。校验程序将拒绝已知私有文件类型、路径越界、非预期的静态资源及缺失令牌占位符的网页模板。

```bash
python -m pip install build
mkdir -p dist
out=$(mktemp -d dist/candidate.XXXXXX)
python -m build --outdir "$out"
python scripts/check_release.py "$out"/*.whl "$out"/*.tar.gz > "$out/SHA256SUMS"
(cd "$out" && sha256sum -c SHA256SUMS)
```

在仓库外用一个新环境安装刚生成的 wheel。以下命令接续上一步，在同一个 Bash 会话执行。演示刻意包含错误，分析应当返回 1，并生成可读的 JSON。

```bash
wheel=$(realpath "$out"/*.whl)
sandbox=$(mktemp -d)
(
  cd "$sandbox" || exit 1
  python3 -m venv .venv
  source .venv/bin/activate
  python -m pip install "${wheel}[web]"
  python -m pip check
  robolens --version
  robolens demo sample
  robolens analyze sample --video -o report.json
  echo "$?"
  robolens ui sample
)
```

确认 EP 001 的第 49 帧在顶部相机缺失，腕部画面仍可读。测试完成后按 Ctrl+C。另在新环境安装源码归档的基础版，运行 `robolens demo demo --no-video` 和 `robolens check demo`，确认核心命令不需要 Web 或视频依赖。

## 发布前核对

- 确认代码、名称、图标、截图和样本的分发权。核对[中文许可](../LICENSE)、[英文译文](../LICENSE.en.md)、[署名声明](../NOTICE.md)和[第三方声明](../THIRD_PARTY.md)。两个归档的许可标识应为 `LicenseRef-RoboLens-Attribution-1.0`，校验脚本会将归档内四份文件与当前源码逐一比对。
- 从干净检出检查 `git status --short`、拟提交清单与文件差异。只纳入审核过的文件。原始数据、模型、未脱敏报告、复核数据库、日志、密钥和本地工作记录不进入 Git 或安装包。
- 对照 `pyproject.toml`、`web/package.json`、`web/package-lock.json`、[CITATION.cff](../CITATION.cff)、双语 README 引用示例和 [CHANGELOG.md](../CHANGELOG.md) 的版本。从打包目录中仅选择本次校验的两个归档及摘要。
- 检查截图在 GitHub 上的相对路径、首屏安装命令、首次运行、错误退出码及回环访问。CI 配置只做检查，不发布包，不推送提交。
- 公开前核对 Git 作者信息、仓库可见性与私密漏洞反馈渠道。涉及专利或第三方权益时先确认公开范围。

## v0.0.6 历史性能基线

2026-12-15 · Linux x86-64 · Intel Core Ultra 9 275HX · Python 3.13.13 · PyArrow 26.0.1 · PyAV 19.1.0 · Node.js 22.23.2 · Microsoft Edge

### 测量条件

每套快照使用单独的 Python 进程，按顺序测一次。基础时间从读取元信息到生成结构、时间和动作结果，视频时间包括加载可选解码模块与逐帧检查。两项均不含 Python 启动、网页绘制和文件导出。峰值内存取 Linux 进程 ru_maxrss，包含 Python 和原生库。未清空文件系统缓存。测试机器上的结果只用于估算，未对高并发、长时间运行或超大数据集做压力测试。

One fresh process per local snapshot, one pass on the machine above. Base analysis excludes video. Video time includes decoder loading. Peak RSS includes the Python process and native libraries. File cache was not controlled. Results are observations, not performance guarantees.

| Dataset | Episodes | Rows | Camera frames | Base s | Video s | Peak MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| aloha_sim_transfer_cube_human | 50 | 20000 | 20000 | 0.236 | 9.657 | 169.6 |
| aloha_sim_transfer_cube_scripted | 50 | 20000 | 20000 | 0.225 | 9.386 | 172.0 |
| pusht | 206 | 25650 | 25650 | 0.130 | 3.167 | 125.8 |
| so101-spinning-table-failures | 3 | 1012 | 3036 | 0.026 | 2.804 | 107.5 |
| so101-spinning-table-success-head-wrist | 25 | 8830 | 26490 | 0.079 | 24.384 | 144.8 |
| svla_so101_pickplace | 50 | 11939 | 23878 | 0.114 | 10.815 | 144.7 |
| xarm_lift_medium | 800 | 20000 | 20000 | 0.190 | 2.770 | 143.7 |
| xarm_lift_medium_replay | 800 | 20000 | 20000 | 0.191 | 2.745 | 143.6 |

合计 1,984 条示教，127,431 个数据帧，2,090 个相机时间窗，159,054 个匹配相机帧。确认错误 0 项，待复核 179 项，其中 4 项为疑似冻结。样本参与阈值调整，未独立测量检出率、误报率或实际硬件丢帧率。详见[样本和来源](public-samples.md)及[视频边界](video.md)。
