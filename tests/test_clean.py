"""Regression tests for decisions on copies, never modifying source datasets."""
import json
from hashlib import sha256

import pytest

from conftest import change, info_update, make_link
from robolens import Config, analyze, check, open_dataset
from robolens.demo import generate
from robolens.reviews import fingerprint


def snapshot(root):
    return {p.relative_to(root): sha256(p.read_bytes()).digest() if p.is_file() else None
            for p in root.rglob("*")}


def test_separate_tail_and_short_holds(tmp_path):
    root = tmp_path / "demo"
    generate(root, timing=True)
    ds = open_dataset(root)
    result = analyze(ds).episodes[1]
    assert result["trailing_hold"] == {"start": 47, "span_s": 1.2}
    assert [e["evidence"]["position"] for e in result["events"] if e["rule"] == "IDLE001"] == [
        "middle"]
    assert analyze(ds, Config(tail_idle_s=1)).episodes[1]["events"][-1]["evidence"]["position"] == "trailing"
    for key in ["head_idle_s", "idle_s", "tail_idle_s", "duration_pct"]:
        with pytest.raises(ValueError):
            Config(**{key: 0})
    path = ds.episodes[0].path
    change(path, lambda rows: [x.update(action=[0, 0]) for x in rows[29:60]])
    e = next(e for e in analyze(ds).episodes[0]["events"] if e["rule"] == "IDLE001")
    assert e["evidence"] == {"position": "trailing", "nominal_span_s": 3, "minimum_s": 2}


def test_compare_exact_task_median_and_threshold(make_v21):
    root = make_v21()
    assert not any("duration_compare" in e for e in analyze(open_dataset(root)).episodes)
    path = root / "meta/episodes.jsonl"
    eps = [json.loads(s) for s in path.read_text().splitlines()]
    for ep in eps:
        ep["tasks"] = ["拿起"]
    path.write_text("".join(json.dumps(ep)+"\n" for ep in eps))
    change(root/"data/chunk-000/episode_000001.parquet", lambda rows: [x.update(task_index=0) for x in rows])
    ds = open_dataset(root)
    r = analyze(ds, Config(duration_pct=8))
    assert [e["duration_compare"]["direction"] for e in r.episodes] == ["short", None, "long"]
    assert r.to_dict()["summary"]["event_counts"] == {"DUR001": 2}
    assert r.episodes[2]["events"][0]["evidence"]["median_s"] == 1.2
    assert not analyze(ds, Config(duration_pct=100/12)).to_dict()["summary"]["event_counts"]


@pytest.fixture
def export():
    pytest.importorskip("numpy")
    from robolens.editing import export_dataset
    return export_dataset


def test_deletion_crop_shared_files_and_video_integrity(tmp_path, export):
    pytest.importorskip("av")
    from robolens.demo import create
    from robolens.video import clip
    from robolens.quality import scan_video
    source, dest = tmp_path / "original", tmp_path / "result"
    create(source)
    before = snapshot(source)
    ds = open_dataset(source)
    out = export(ds, fingerprint(ds), str(dest), [
        dict(episode=0, delete=True), dict(episode=1, first=14, last=45)])
    assert out["frames"] == 34 and out["episodes"] == 2
    result = open_dataset(dest)
    assert not check(result).total
    assert result.info["splits"] == {"train": "0:2"}
    assert result.episodes[0].length == 32
    assert result.episodes[1].start == 32
    rows = list(result.frames(0))
    assert rows[0]["timestamp"] == 0
    assert rows[-1]["timestamp"] == pytest.approx(3.1)
    assert [r["action"] for r in rows] == [r["action"] for r in list(ds.frames(1))[14:46]]
    for j, start in [(0, 14), (31, 45)]:
        assert [x["images"][0] for x in clip(result, 0, j)] == [
            x["images"][0] for x in clip(ds, 1, start)]
    report = analyze(result).to_dict()
    scan_video(result, report)
    assert report["coverage"]["video"]["matched_frames"] == 68
    assert report["summary"]["total_errors"] == 0
    assert snapshot(source) == before
    assert json.loads((dest / "meta/stats.json").read_text())["action"]["count"] == [34]


def test_v21_custom_column_splits_and_one_frame(tmp_path, make_v21, export):
    root = make_v21(qpos=True)
    info_update(root, splits={"train": "0:2", "test": "2:3"})
    ds = open_dataset(root)
    dest = tmp_path / "edited"
    export(ds, fingerprint(ds), str(dest), [dict(episode=1, delete=True), dict(episode=2, first=7, last=7)])
    result = open_dataset(dest)
    assert result.info["splits"] == {"train":"0:1", "test":"1:2"}
    assert result.legacy and result.info["total_chunks"] == 1
    assert result.source_name("action") == "action.qpos"
    assert check(result).rows_read == 12
    row = next(result.frames(1))
    assert row["index"] == 11 and row["frame_index"] == 0 and row["timestamp"] == 0
    assert row["action"][0] == 7
    assert len((dest / "meta/episodes_stats.jsonl").read_text().splitlines()) == 2


def test_v21_single_video_crop(tmp_path, make_v21, export):
    pytest.importorskip("av")
    from robolens.video import clip
    ds = open_dataset(make_v21(video=True, qpos=True))
    dest = tmp_path/"edited"
    export(ds, fingerprint(ds), str(dest), [dict(episode=0, first=2,last=7)])
    copy = open_dataset(dest)
    assert copy.legacy and copy.episodes[0].length == 6
    assert clip(copy,0,0)[0]["images"] == clip(ds,0,2)[0]["images"][:6]


@pytest.mark.parametrize("changes", [
    [], [dict(episode=3,delete=True)], [dict(episode=0,first=-1,last=2)],
    [dict(episode=0,delete=True)]*2, [dict(episode=0,first=3,last=1)],
    [dict(episode=n,delete=True) for n in range(3)],
    [dict(episode=1,first=0,last=12)], [dict(episode=True,delete=True)]
])
def test_reject_invalid_plan(make_v21, tmp_path, changes, export):
    ds = open_dataset(make_v21())
    target = tmp_path/"output"
    with pytest.raises(ValueError):
        export(ds, fingerprint(ds), str(target), changes)
    assert not target.exists()


def test_no_overwrite_stale_or_source_output(make_v21, tmp_path, export):
    ds = open_dataset(make_v21())
    before = snapshot(ds.root)
    identity = fingerprint(ds)
    existing = tmp_path/"existing"
    existing.mkdir()
    alias = tmp_path/"alias"
    make_link(alias, ds.root, target_is_directory=True)
    edits = [dict(episode=1,delete=True)]
    for p in (existing, ds.root/"result", alias/"result", ds.root, ds.root/"meta/info.json"):
        with pytest.raises(ValueError):
            export(ds, identity, str(p), edits)
    assert snapshot(ds.root) == before
    with (ds.root/"meta/tasks.jsonl").open("a") as f:
        f.write("\n")
    with pytest.raises(ValueError, match="已变化"):
        export(ds, identity, str(tmp_path/"new"), edits)


def test_bad_retained_video_aborts_and_removes_temp(tmp_path, export):
    pytest.importorskip("av")
    from robolens.demo import create
    root = tmp_path / "video"
    create(root)
    ds = open_dataset(root)
    before = snapshot(root)
    with pytest.raises(ValueError, match="49"):
        export(ds, fingerprint(ds), str(tmp_path/"new"), [dict(episode=0,delete=True)])
    assert snapshot(root) == before and list(tmp_path.iterdir()) == [root]
