# <img src="src/robolens/static/assets/mark.svg" width="32" alt=""> RoboLens

**Inspect LeRobot demonstrations locally. Jump from a finding to the video frames and action traces that triggered it.**

[简体中文](README.md) · [Quick start](#quick-start) · [Contributing](CONTRIBUTING.md) · [Changelog](CHANGELOG.md) · [License](#license-and-commercial-use) · [Citation](#citation)

Open a LeRobot Dataset **v2.1 or v3.0** folder, or compare compatible recording sessions in one batch. Find timing errors, unusual durations, action spikes and missing video frames. Review the evidence, export a report or write trimmed episodes to a new dataset. **The source stays read-only.**

![Two synchronized camera views and six action channels with frames 37–47 highlighted](docs/images/review-en.png)

In this synthetic example, the overhead view barely changes during frames 37–47 of EP 002. The front view changes in all ten adjacent frame pairs. A shoulder command also spikes at frame 41. Loop the interval to check what happened across both cameras and the action trace.

## Quick start

Use **Python 3.10+** in the directory containing `pyproject.toml` after cloning or extracting the source. The dashboard is bundled. You do not need Node.js, a GPU or a training framework.

**Platform status** · Tested on Ubuntu. Windows 10/11 x64 support is experimental. We checked native wheels for key dependencies and simulated drive navigation. End-to-end verification on Windows is still pending. macOS and Windows ARM64 are untested. Only the optional developer benchmark (`scripts/benchmark.py`) requires Linux.

### Windows (PowerShell)

Use 64-bit Python 3.12. These commands run the virtual environment directly without changing PowerShell execution policy.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install ".[web]"
.\.venv\Scripts\python.exe .\examples\pick_and_place.py .\work\Pick-and-Place
.\.venv\Scripts\robolens.exe ui .\work\Pick-and-Place
```

If `py` is unavailable and `python --version` reports Python 3.12, use `python -m venv .venv` for the first line. To use existing data, replace the last two lines with `.\.venv\Scripts\robolens.exe ui "D:\Robot Data\runs"` using your own path, or omit the path and paste it from Explorer into the dashboard.

### Ubuntu (Bash)

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install ".[web]"
python examples/pick_and_place.py work/Pick-and-Place
robolens ui work/Pick-and-Place
```

### Open the dashboard

Visit **[http://127.0.0.1:8765](http://127.0.0.1:8765/)** and keep the terminal open. Choose **界面设置 → English** at the top right. Wait for **Video checks complete**. In **Issues**, filter by `VID006` and select **Locate** on EP 002. When focus is outside the controls, Space toggles playback and ← / → step through frames. Stop the server with `Ctrl+C`.

Examples below use Bash. In PowerShell use `.\.venv\Scripts\robolens.exe` for `robolens` and `.\.venv\Scripts\python.exe` for `python`.

- **Already have data?** Skip the example generator and run `robolens ui`. Open the folder containing `meta/info.json`, or choose its parent to preview and select multiple recordings.
- **Connection refused?** From the project root, run `.\.venv\Scripts\robolens.exe ui` on Windows or `.venv/bin/robolens ui` on Ubuntu. If the port is busy, append `--port 8767` and open the printed address.
- **Missing libx264 or using a wheel?** Run `robolens demo work/demo` and `robolens ui work/demo` for the smaller two-camera checkerboard example. Locate `VID004` on EP 001, frame 49 to see a missing frame. Both generators require a new folder. Reopen an existing example directly.

## Decide what to review first

![Duration chart for 36 synthetic demonstrations with two long and three short episodes](docs/images/overview-en.png)

The 36 episodes share one task. With a median of 8.05 seconds and a 20% threshold, two exceed 9.66 seconds and three fall below 6.44 seconds. Click a count to filter the list. Duration comparisons require at least three valid single-task episodes with the same task name, including across compatible sessions.

| Check | What to look for |
| --- | --- |
| Structure | Metadata, unreadable Parquet shards, missing frames, index errors, wrong dimensions, NaN and Inf |
| Timing | Duplicate or reversed timestamps, gaps relative to nominal FPS |
| Motion | Per-channel spikes and low motion. Default minimum holds are 2 s at the start and end, 1 s in the middle |
| Video | Decode failures, missing frames, timing drift, possible freezes, dark frames, overexposure and blur |
| Review | Save decisions on episodes or inclusive frame ranges. A decision never triggers a deletion |

The dashboard scans video automatically. Above 5,000 expected camera frames or 128 MiB of referenced video, scanning continues in the background. **Clear** only covers completed checks. Timing and image heuristics cannot establish task success, training quality or a hardware drop rate.

## Export and edit

- **Reports.** Export JSON, offline HTML, a Markdown summary, an issues CSV or a selection CSV. Check paths, task labels, camera names and review notes before sharing. Reports and some diagnostic messages keep their original language.
- **Clean copy.** Choose **Delete** or **Edit → Trim** and stage one inclusive range to keep. **Export clean copy** writes a new folder in the original dataset format. Videos are re-encoded. Check rewards and terminal flags afterward. Custom episode annotations may not transfer. Batch export requires training-only or unspecified splits.
- **Storage.** Review decisions live in a local SQLite file under `ROBOLENS_STATE_DIR`, defaulting to `%LOCALAPPDATA%\RoboLens` on Windows and `$XDG_STATE_HOME/robolens` or `~/.local/state/robolens` on Linux. Existing review databases at the old location are still used. Moving or changing files can change their identity. Pending edits are page-local. The browser saves detection settings, language, zoom and sidebar state per origin.

## CLI

For structure, timing and action checks only, install with `python -m pip install .` (PyArrow). For video decoding, install `".[video]"` or `".[web]"`.

```bash
dataset=work/Pick-and-Place
robolens inspect "$dataset"
robolens check "$dataset"
robolens analyze "$dataset" --video --format html -o work/report.html
```

The example includes an intentional duplicate timestamp. The last command writes a report and exits with **1**. Choose a new report path outside the dataset. CLI checks verify video references by default. Add `--video` for decoding, `--reviews` to include saved decisions in supported formats, or `--config docs/analysis.example.json` to adjust thresholds.

| Exit | Meaning |
| --- | --- |
| `0` | No confirmed errors within the selected scope |
| `1` | Confirmed errors. With `analyze --strict`, review events or incomplete checks also trigger this code |
| `2` | Invalid input, unsupported layout, analysis unavailable or report write failed |

## Scope

The server binds to loopback for a trusted single-user workstation. No dataset uploads, telemetry or automatic dataset downloads. Local Parquet and referenced MP4 files are supported. Embedded images, remote storage, training statistics and arbitrary custom features are outside the checks.

[User guide (Chinese)](docs/guide.md) · [Rule thresholds](docs/analysis.example.json) · [Public snapshot manifest](docs/public_samples.json) · [Security](SECURITY.md) · [Third-party notices](THIRD_PARTY.md)

## License and commercial use

© 2026 董昱棋. RoboLens uses the custom [RoboLens Attribution License 1.0](LICENSE.en.md). The [Chinese text](LICENSE) controls.

**Commercial use and closed-source integration are royalty-free.** If you sell original or modified copies, integrate RoboLens into a commercial product, provide commercial hosting or paid data inspection, or deploy it as an internal enterprise production tool, prominently credit the project and its author.

> Powered by RoboLens, developed by 董昱棋.

Place the credit on the main screen or in an About or Credits area one action away. CLI-only tools can use help or version output. Headless services can use primary user documentation or delivery instructions. When redistributing, include the [Chinese license](LICENSE) and [NOTICE.md](NOTICE.md), retain copyright notices and identify modifications.

Personal learning, noncommercial research, student graduation projects and internal enterprise R&D testing are exempt from prominent attribution. A model trained and sold independently does not need a credit solely because RoboLens checked its training data.

**Attribution waivers** can be negotiated with the maintainer. A waiver applies only within the scope of a separate paid written agreement in effect with the rights holder.

## Citation

If RoboLens helped your research, consider citing [the software](CITATION.cff). Citation is optional. Use the version you actually ran.

```bibtex
@misc{robolens2026,
  author = {{董昱棋}},
  title  = {{RoboLens}},
  year   = {2026},
  note   = {Software, version 0.0.9}
}
```
