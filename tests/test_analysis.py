import json
from hashlib import sha256

import pytest

from conftest import change, info_update, make_link
from robolens import Config, analyze, open_dataset
from robolens.cli import main
from scripts.generate_sample import generate


@pytest.fixture
def sample(tmp_path):
    root = tmp_path / "运动 测试"
    generate(root, timing=True)
    return root


def rewrite(sample, modify):
    change(sample / "data/chunk-000/file-000.parquet", modify)


def test_known_locations_and_nominal_metrics(sample):
    ds = open_dataset(sample)
    result = analyze(ds, batch_size=1)
    assert result.integrity.total == 0
    normal, injected, short = result.episodes
    assert normal["clock"] == "matches_nominal_grid" and normal["events"] == []
    assert normal["channels"][0]["nominal_abs_speed_p95"] == pytest.approx(1, abs=1e-5)
    assert normal["channels"][0]["nominal_abs_acceleration_p95"] < 0.0001
    assert normal["channels"][0]["nominal_abs_jerk_p95"] < 0.002
    assert injected["clock"] == "off_nominal_grid"
    assert [(e["rule"], e["start_frame"], e["end_frame"]) for e in injected["events"]] == [
        ("TIME001", 9, 10), ("TIME002", 10, 11),
        ("TIME003", 11, 12), ("MOVE001", 27, 29), ("IDLE001", 32, 43)]
    assert [e["evidence"]["position"] for e in injected["events"] if e["rule"] == "IDLE001"] == [
        "middle"]
    jump = injected["events"][3]
    assert jump["channel"] == 1 and jump["start_time_s"] == pytest.approx(2.7)
    assert jump["evidence"]["peak_abs_delta"] > jump["evidence"]["limit"]
    assert short["events"][0]["rule"] == "SHORT001" and "spikes: too few steps" in short["unchecked"]
    assert result.to_dict()["summary"]["timing_errors"] == 2
    assert result.to_dict() == analyze(ds, batch_size=4096).to_dict()


def test_noisy_quantized_and_constant_channel(sample):
    def alter(rows):
        for i, row in enumerate(rows[:60]):
            row["action"] = [0.001 if i % 4 == 0 else 0, 0]
    rewrite(sample, alter)
    assert analyze(open_dataset(sample)).episodes[0]["events"] == []
    rewrite(sample, lambda rows: [r.update(action=[1.0, 0.0]) for r in rows[:60]])
    events = analyze(open_dataset(sample)).episodes[0]["events"]
    assert len(events) == 1 and events[0]["evidence"]["position"] == "whole"


def test_slow_drift_not_repeatedly_idle(sample):
    result = analyze(open_dataset(sample), Config(idle_abs=0.11))
    assert not result.episodes[0]["events"]


def test_single_spike_on_constant_channel(sample):
    def alter(rows):
        for i, row in enumerate(rows[:60]):
            row["action"] = [0.0, 1.0 if i == 19 else 0.0]
    rewrite(sample, alter)
    events = analyze(open_dataset(sample)).episodes[0]["events"]
    jumps = [e for e in events if e["rule"] == "MOVE001"]
    assert len(jumps) == 1 and jumps[0]["start_frame"] == 18 and jumps[0]["end_frame"] == 20


@pytest.mark.parametrize("names", [["joint", "gripper.pos"], {"motors": ["j0", "left_gripper"]}])
def test_gripper_opt_in(sample, names):
    features = open_dataset(sample).info["features"]
    features["action"]["names"] = names
    info_update(sample, features=features)
    ds = open_dataset(sample)
    assert "MOVE001" not in analyze(ds).to_dict()["summary"]["event_counts"]
    assert analyze(ds, Config(include_gripper_spikes=True)).to_dict()["summary"]["event_counts"]["MOVE001"] == 1


def test_config_file_and_read_only_output(sample, tmp_path, capsys):
    before = {p: sha256(p.read_bytes()).digest() for p in sample.rglob("*") if p.is_file()}
    output = tmp_path / "reports/test.json"
    config = tmp_path / "custom.json"
    config.write_text('{"short_s": 0, "idle_s": 5, "spike_abs": 100}')
    args = ["analyze", str(sample), "--config", str(config), "-o", str(output)]
    assert main(args) == 1
    assert "Confirmed errors: 2" in capsys.readouterr().out
    payload = output.read_bytes()
    data = json.loads(payload)
    assert data["summary"]["event_counts"] == {"TIME001": 1, "TIME002": 1, "TIME003": 1}
    assert data["config"]["short_s"] == 0
    assert main(args) == 2 and output.read_bytes() == payload
    link = tmp_path / "alias"
    make_link(link, sample, target_is_directory=True)
    for target in [sample / "subdir/new.json", link / "leak.json", sample / "meta/info.json"]:
        assert main(["analyze", str(sample), "-o", str(target)]) == 2
    assert before == {p: sha256(p.read_bytes()).digest() for p in sample.rglob("*") if p.is_file()}
    assert not (sample / "subdir").exists()


@pytest.mark.parametrize("value", ["[]", "invalid", '{"spike_mad": null}', '{"idle_abs": -1}',
                                   '{"idle_s": NaN}', '{"short_s": true}', '{"min_steps": 2}',
                                   '{"include_gripper_spikes": 1}', '{"wrong": 1}', '{"idle_fraction": 5}'])
def test_bad_config(dataset, tmp_path, value):
    f = tmp_path / "bad.json"
    f.write_text(value)
    assert main(["analyze", str(dataset), "--config", str(f)]) == 2


def test_unreliable_rows_no_wrong_frame_claims(sample):
    rewrite(sample, lambda rows: rows[64].update(frame_index=20))
    result = analyze(open_dataset(sample))
    assert result.integrity.counts["FRAME001"]
    assert not result.episodes[1]["events"]
    assert "boundaries" in result.episodes[1]["unchecked"][0]


def test_review_alone_returns_zero_and_strict_stdout(sample, capsys):
    def fix(rows):
        for row in rows:
            row["timestamp"] = row["frame_index"] / 10
    rewrite(sample, fix)
    assert main(["analyze", str(sample), "-o", "-"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["summary"]["review_events"] == 3
    assert data["coverage"]["hardware_drop_rate"] is None
    assert data["summary"]["timing_errors"] == 0


def test_partial_nonfinite_data_strict_json(sample, capsys):
    rewrite(sample, lambda rows: rows[0].update(action=[None, 1.0], timestamp=float("inf")))
    assert main(["analyze", str(sample), "-o", "-"]) == 1
    data = json.loads(capsys.readouterr().out)
    assert data["integrity"]["counts"]["NUM001"] == 2
    assert data["episodes"][0]["clock"] == "unknown"
    assert not data["episodes"][0]["channels"]
    assert data["episodes"][1]["events"]


def test_damaged_shard_no_fake_short_or_idle(sample):
    (sample / "data/chunk-000/file-000.parquet").write_bytes(b"damaged")
    result = analyze(open_dataset(sample))
    assert result.integrity.skipped
    assert result.episodes[0]["unchecked"] and not result.episodes[1]["events"]
    assert result.episodes[2]["events"][0]["rule"] == "SHORT001"


def test_default_config_matches_docs():
    from pathlib import Path
    config = Path(__file__).parents[1] / "docs/analysis.example.json"
    assert Config(**json.loads(config.read_text())) == Config()


def test_event_thresholds_and_batch_independence(sample):
    def jitter(rows):
        for i in range(2, 60):
            rows[i]["timestamp"] += 0.012
    rewrite(sample, jitter)
    ds = open_dataset(sample)
    assert not analyze(ds).episodes[0]["events"]
    ep = analyze(ds, Config(interval_tolerance=0.05), batch_size=2).episodes[0]
    assert ep["events"][0]["rule"] == "TIME003"
    assert ep["clock"] == "off_nominal_grid"


def test_one_dimensional_action_with_different_state_shape(sample):
    features = open_dataset(sample).info["features"]
    features["action"]["shape"] = [1]
    info_update(sample, features=features)

    def alter(rows):
        for row in rows:
            row["action"] = [row["action"][1]]
    for path in (sample / "data").rglob("*.parquet"):
        change(path, alter)
    result = analyze(open_dataset(sample))
    assert result.integrity.total == 0
    assert len(result.episodes[1]["channels"]) == 1
    assert result.to_dict()["summary"]["event_counts"]["MOVE001"] == 1


def test_selection_respects_configured_gripper_skip(sample):
    from robolens.reports import selection
    report = analyze(open_dataset(sample)).to_dict()
    ep = report["episodes"][0]
    ep["events"] = []
    ep["unchecked"] = ["spikes: action[1] named gripper"]
    assert list(selection(report))[1][4] == "no_flags"
    ep["unchecked"].append("incomplete timestamps")
    assert list(selection(report))[1][4] == "review"


def test_strict_exit_only_for_review_or_skips(tmp_path, capsys):
    root = tmp_path / "short"
    generate(root)
    args = ["analyze", str(root), "-o", "-"]
    assert main(args) == 0
    capsys.readouterr()
    assert main(args + ["--strict"]) == 1
    result = capsys.readouterr()
    assert "Strict check failed" in result.err
    assert json.loads(result.out)["summary"]["review_events"] == 0
    config = tmp_path / "settings.json"
    config.write_text('{"min_steps": 3, "short_s": 0}')
    # Use three or more steps per episode in a clean, long control.
    control = tmp_path / "long"
    generate(control, timing=True)
    ep = control / "meta/episodes/chunk-000/file-000.parquet"
    change(ep, lambda rows: rows.pop())
    rewrite(control, lambda rows: rows.__delitem__(slice(60, None)))
    (control / "meta/episodes/chunk-001/file-000.parquet").unlink()
    (control / "data/chunk-001/file-000.parquet").unlink()
    info_update(control, total_frames=60, total_episodes=1, splits={"train": "0:1"})
    args = ["analyze", str(control), "--config", str(config), "--format", "md", "-o", "-"]
    assert main(args + ["--strict"]) == 0
    assert "未发现提示" in capsys.readouterr().out
    rewrite(control, lambda rows: rows[20].update(action=[50.0, 0.0]))
    assert main(args) == 0
    assert main(args + ["--strict"]) == 1
    assert "MOVE001" in capsys.readouterr().out


@pytest.mark.parametrize("extra,expected", [
    (0, [("leading", 2.0), ("middle", 1.0), ("trailing", 2.0)]),
    (-1, []),
])
def test_idle_boundary_by_position(sample, extra, expected):
    # At 10 FPS a 2-second hold spans 20 intervals, i.e. 21 frames.
    def holds(rows):
        for start, intervals in ((0, 20), (23, 10), (39 - extra, 20)):
            for row in rows[start:start + intervals + extra + 1]:
                row["action"] = [float(start), 0.0]
    rewrite(sample, holds)
    ep = analyze(open_dataset(sample), batch_size=3).episodes[0]
    assert [(e["evidence"]["position"], e["evidence"]["minimum_s"])
            for e in ep["events"] if e["rule"] == "IDLE001"] == expected


def test_idle_settings_are_independent(sample):
    ds = open_dataset(sample)
    def positions(**settings):
        ep = analyze(ds, Config(**settings)).episodes[1]
        return [(e["evidence"]["position"], e["evidence"]["minimum_s"])
                for e in ep["events"] if e["rule"] == "IDLE001"]
    assert positions() == [("middle", 1)]
    assert positions(head_idle_s=1.3, idle_s=4, tail_idle_s=1.2) == [
        ("leading", 1.3), ("trailing", 1.2)]
    assert positions(head_idle_s=1.3, idle_s=4) == [("leading", 1.3)]
    assert positions(tail_idle_s=1.2, idle_s=4) == [("trailing", 1.2)]
    assert positions(head_idle_s=2, idle_s=2, tail_idle_s=2) == []
