from hashlib import sha256
import shutil
import subprocess
import sys

import pytest

from robolens.cli import main
from scripts.generate_sample import generate
from conftest import info_update


def test_help_identifies_author_and_license(capsys):
    with pytest.raises(SystemExit) as exit_info:
        main(["--help"])
    assert exit_info.value.code == 0
    help_text = " ".join(capsys.readouterr().out.split())
    assert "RoboLens, developed by 董昱棋." in help_text
    assert "RoboLens Attribution License 1.0" in help_text


def snapshot(root):
    return {path.relative_to(root): sha256(path.read_bytes()).hexdigest() if path.is_file() else None
            for path in root.rglob("*")}


def run(*args):
    return subprocess.run([sys.executable, "-m", "robolens", *args], capture_output=True,
                          text=True, encoding="utf-8", timeout=30)


@pytest.mark.parametrize("broken", [False, True])
def test_read_only_cli(tmp_path, broken):
    root = tmp_path / "示例 data"
    generate(root, video=True, broken=broken)
    before = snapshot(root)
    overview = run("inspect", root)
    assert "LeRobot v3.0" in overview.stdout
    assert "1.200 s" in overview.stdout and "observation.state shape: [2]" in overview.stdout
    assert "observation.images.wrist" in overview.stdout and "return cube" in overview.stdout
    assert overview.returncode == int(broken)
    result = run("check", root)
    assert result.returncode == int(broken) and not result.stderr
    assert "not decoded" in result.stdout and "12 rows" in result.stdout
    if broken:
        for rule in ["NUM001", "FRAME001", "VID002", "DIM001", "TASK003", "EP004"]:
            assert rule in result.stdout
        assert "episode=1 frame=0" in result.stdout
        assert "action[1]=nan" in result.stdout
    else:
        assert "Confirmed errors: 0" in result.stdout
    assert snapshot(root) == before


@pytest.mark.parametrize("case", ["missing", "malformed", "unsupported", "outside", "no-episodes", "no-data"])
def test_invalid_input(dataset, case):
    if case == "missing":
        dataset = dataset / "no-such-directory"
    elif case == "malformed":
        (dataset / "meta/info.json").write_text("[")
    elif case == "unsupported":
        info_update(dataset, codebase_version="v2.0")
    elif case == "outside":
        info_update(dataset, data_path="../x.parquet")
    elif case == "no-episodes":
        shutil.rmtree(dataset / "meta/episodes")
    else:
        shutil.rmtree(dataset / "data")
    result = run("check", dataset)
    assert result.returncode == 2 and "Traceback" not in result.stderr
    assert "Input error" in result.stderr or "PARTIAL" in result.stdout


def test_partial_cli(dataset, capsys):
    (dataset / "data/chunk-000/file-000.parquet").unlink()
    assert main(["check", str(dataset)]) == 1
    out = capsys.readouterr().out
    assert "1/2 data shards" in out and "PARTIAL" in out
    assert main(["inspect", str(dataset)]) == 1
    assert "5 (partial)" in capsys.readouterr().out


def test_generator_refuses_overwrite(dataset):
    before = snapshot(dataset)
    with pytest.raises(FileExistsError):
        generate(dataset, broken=True)
    assert snapshot(dataset) == before


def test_installed_demo_guard(tmp_path):
    root = tmp_path / "demo"
    assert main(["demo", str(root), "--no-video"]) == 0
    before = snapshot(root)
    assert main(["demo", str(root), "--no-video"]) == 2
    assert main(["demo", str(root / "new"), "--no-video"]) == 2
    assert snapshot(root) == before
    assert main(["analyze", str(root)]) == 1


def test_video_demo_command(tmp_path, capsys):
    pytest.importorskip("av")
    import json
    root = tmp_path / "demo"
    assert main(["demo", str(root)]) == 0
    capsys.readouterr()
    assert main(["analyze", str(root), "--video", "-o", "-"]) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["summary"]["total_errors"] == 3
    assert report["summary"]["event_counts"]["VID006"] == 1
    assert report["coverage"]["video"]["matched_frames"] == 243


def test_unicode_pipe_and_report(make_v21, tmp_path):
    root = make_v21()
    result = run("inspect", root)
    assert result.returncode == 0 and "拿起" in result.stdout
    report = tmp_path / "分析 报告.json"
    result = run("analyze", root, "-o", report)
    assert result.returncode in (0, 1) and report.name in result.stdout
    assert "v2.1" in report.read_text(encoding="utf-8")


def test_windows_review_storage_respects_existing_records_and_override(tmp_path, monkeypatch):
    from robolens.reviews import _state_directory

    local = tmp_path / "AppData" / "Local"
    old = tmp_path / "state"
    monkeypatch.delenv("ROBOLENS_STATE_DIR", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(local))
    monkeypatch.setenv("XDG_STATE_HOME", str(old))
    assert _state_directory(windows=True) == local / "RoboLens"
    assert _state_directory(windows=False) == old / "robolens"
    (old / "robolens").mkdir(parents=True)
    (old / "robolens" / "reviews.sqlite3").touch()
    assert _state_directory(windows=True) == old / "robolens"
    monkeypatch.setenv("ROBOLENS_STATE_DIR", str(tmp_path / "custom"))
    assert _state_directory(windows=True) == tmp_path / "custom"
