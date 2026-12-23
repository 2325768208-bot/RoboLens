# Contributing to RoboLens

Bug reports and reproducible examples are welcome in English or Chinese. Read the [project license](LICENSE.en.md) and [attribution notice](NOTICE.md) before sharing code. The [Chinese text](LICENSE) controls. Please discuss substantial changes before implementing them. Do not submit changes that depend on privately owned recordings, lab code or model weights.

## Local checks

From the project root with Python 3.10 or newer and Node.js 22.12+ (Bash):

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[web,test]"
python -m pip check
python -m pytest -q
npm --prefix web ci
npm --prefix web run build
```

The dashboard is included in the Python package. After editing `web/src/`, commit the generated `src/robolens/static/` files and the dependency notice alongside the source. Do not edit the bundle manually. Run `robolens ui` and refresh after rebuilding.

### Windows development

In PowerShell, use `py -3.12 -m venv .venv`, then `.\.venv\Scripts\python.exe -m pip install -e ".[web,test]"` and `.\.venv\Scripts\python.exe -X utf8 -m pytest -q -rs`. Tests requiring symbolic links report a skip if Windows denies link creation. Runtime use does not require enabling Developer Mode. The Windows CI job also builds and installs the wheel and runs synthetic browser checks.

### Browser tests

```bash
(cd web && npx playwright install chromium)
python scripts/prepare_ui_tests.py --synthetic-only
```

If you already have a Chromium-based browser, set `ROBOLENS_BROWSER` to the absolute executable path and skip the browser download. On a clean Linux runner, use `npx playwright install --with-deps chromium` in `web/` to install system dependencies as well.

The runner creates synthetic fixtures, a private review database and a temporary loopback server. It shuts them down when the tests finish. No second terminal is required. For additional coverage, supply the [pinned snapshots](docs/public-samples.md) under `work/public/` and run:

```bash
python scripts/verify_public.py work/public
python scripts/prepare_ui_tests.py --public-root work/public
```

The verifier fails on missing or changed files. Playwright reports missing optional snapshot cases as skipped. Neither script downloads datasets.

## What to include

- Give the smallest reproducible command or UI steps, expected result and observed result. Include the dataset format, RoboLens version and operating system.
- Use synthetic input. For a new rule, add a positive case, a boundary case and a normal case. Keep confirmed inconsistencies separate from prompts for human review.
- Exercise both dataset layouts when changing readers or exporters. Verify that inputs remain unchanged and that existing output paths are rejected.
- Keep UI labels in both languages. Check keyboard focus, a narrow viewport, video loading and incomplete states when applicable.
- Review the staged diff for personal names, paths, notes, media, reports and credentials. Only contribute material you have permission to distribute. See [Security](SECURITY.md) for private reporting.

## 项目结构

| 路径 | 职责 |
| --- | --- |
| `src/robolens/reader.py`、`v21.py`、`batch.py` | 解析本地数据集和兼容批次 |
| `checks.py`、`analysis.py`、`quality.py` | 完整性检查、时序与动作分析、视频规则 |
| `web.py`、`scan.py`、`video.py` | 本机服务、检查进度和按帧回放 |
| `reviews.py`、`reports.py`、`editing.py`、`edit_video.py` | 人工决定、报告、清理副本 |
| `web/src/`、`web/tests/` | React 界面与 Playwright 用例 |
| `tests/`、`examples/`、`scripts/` | Python 测试、合成示例与维护工具 |

[本地打包与发布检查](docs/release.md) · [界面设计记录](docs/ui-review.md)
