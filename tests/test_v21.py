"""Native v2.1 catalogs, projected signals and file-per-episode video."""
from hashlib import sha256
import json

import pytest

from conftest import change, info_update, make_link
from robolens import InputError, analyze, check, open_dataset
from robolens.cli import main
from robolens.demo import CAMERA, encode
from robolens.quality import scan_video
from robolens.reviews import fingerprint
from robolens.video import clip

EPISODES = "meta/episodes.jsonl"
TASKS = "meta/tasks.jsonl"


def snapshot(root):
    return {p.relative_to(root): sha256(p.read_bytes()).digest() if p.is_file() else None
            for p in root.rglob("*")}


@pytest.mark.parametrize("qpos", [False, True])
def test_native_metadata_and_projection(make_v21, qpos, capsys):
    root = make_v21(qpos=qpos)
    before = snapshot(root)
    ds = open_dataset(root)
    assert ds.tasks == {0: "拿起", 1: "放下"}
    assert ds.cameras == () and len(ds.shards) == 3
    assert [(e.start, e.stop) for e in ds.episodes.values()] == [(0, 11), (11, 23), (23, 36)]
    assert ds.episodes[2].path == root / "data/chunk-001/episode_000002.parquet"
    assert [r["index"] for r in ds.frames(2, 2)] == list(range(23, 36))
    assert list(ds.frames(1))[3]["action"] == pytest.approx([3, 0.1])
    assert check(ds, batch_size=1).total == 0
    assert ("action" in ds.info["features"]) != qpos
    assert main(["inspect", str(root)]) == 0
    text = capsys.readouterr().out
    assert "LeRobot v2.1" in text and ("action.qpos" in text) == qpos
    assert main(["check", str(root)]) == 0
    capsys.readouterr()
    assert main(["analyze", str(root), "-o", "-", "--strict"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["dataset"]["signal_sources"]["action"] == ("action.qpos" if qpos else "action")
    assert len(data["episodes"][2]["channels"]) == 2
    assert data["coverage"]["rows_read"] == 36
    assert main(["analyze", str(root), "-o", str(root / "report.json")]) == 2
    assert snapshot(root) == before


def test_qpos_validation_and_priority(make_v21):
    root = make_v21(qpos=True)
    ds = open_dataset(root)
    path = ds.episodes[1].path
    change(path, lambda rows: rows[2].update({"action.qpos": [float("nan"), 2]}))
    assert check(ds).counts["NUM001"] == 1
    change(path, lambda rows: rows[2].update({"action.qpos": [1]}))
    assert check(ds).counts["DIM001"] == 1
    change(path, lambda rows: [r.update(action=[8, 9]) for r in rows])
    features = ds.info["features"]
    features["action"] = features["action.qpos"]
    info_update(root, features=features)
    ds = open_dataset(root)
    assert ds.source_name("action") == "action"
    assert list(ds.frames(1))[0]["action"] == [8, 9]
    assert check(ds).counts["COL001"] == 2  # Other episodes still only have action.qpos.


def test_qpos_spike_detected(make_v21):
    root = make_v21(qpos=True)
    ds = open_dataset(root)
    change(ds.episodes[1].path, lambda rows: rows[6].update({"action.qpos": [500, 0]}))
    assert any(e["rule"] == "MOVE001" and e["channel"] == 0
               for e in analyze(ds).episodes[1]["events"])


@pytest.mark.parametrize("file,content,scope,rule", [
    (TASKS, b"{broken}\n", "tasks", "FILE001"),
    (TASKS, b'{"task_index":0,"task":"again"}\n', "tasks", "TASK001"),
    (EPISODES, b"\xff\xff\n", "episodes", "FILE001"),
    (EPISODES, b"[]\n", "episodes", "FILE001"),
    (EPISODES, b'{"episode_index":0,"length":9}\n', "episodes", "EP001"),
    (EPISODES, b'{"episode_index":4,"length":false}\n', "episodes", "EP002"),
])
def test_malformed_record_stays_partial(make_v21, file, content, scope, rule):
    root = make_v21()
    with (root / file).open("ab") as f:
        f.write(content)
    ds = open_dataset(root)
    assert rule in ds.metadata.counts and scope in ds.metadata.skipped
    assert check(ds).rows_read == 36


@pytest.mark.parametrize("file", [TASKS, EPISODES])
def test_missing_catalog_and_review_identity(make_v21, file):
    root = make_v21()
    ds = open_dataset(root)
    initial = fingerprint(ds)
    path = root / file
    path.write_bytes(path.read_bytes() + b"\n")
    assert initial != fingerprint(ds)
    path.unlink()
    assert "FILE001" in check(open_dataset(root)).counts


def test_missing_episode_does_not_shift_later_frames(make_v21):
    root = make_v21()
    path = root / EPISODES
    rows = path.read_text().splitlines()
    path.write_text(rows[0] + "\n" + rows[2])
    ds = open_dataset(root)
    assert "EP003" in ds.metadata.counts and "episodes" in ds.metadata.skipped
    assert list(ds.episodes) == [0]


@pytest.mark.parametrize("settings", [
    dict(chunks_size=0), dict(chunks_size=True), dict(chunks_size=None),
    dict(data_path="../{episode_index}.parquet"),
    dict(data_path="{episode_index.__class__}.parquet"),
    dict(data_path="{episode_index:999999d}.parquet"),
    dict(data_path="{file_index}.parquet"),
])
def test_bad_template_or_chunk_size(make_v21, settings):
    root = make_v21()
    info_update(root, **settings)
    with pytest.raises(InputError):
        open_dataset(root)


@pytest.mark.parametrize("target", [TASKS, EPISODES, "data/chunk-001/episode_000002.parquet"])
def test_v21_rejects_external_symlinks(make_v21, target, tmp_path):
    root = make_v21()
    path = root / target
    outside = path.rename(tmp_path / "outside")
    make_link(path, outside)
    with pytest.raises(InputError, match="PATH001"):
        open_dataset(root)


def test_v21_video_paths_tail_and_short_file(make_v21):
    pytest.importorskip("av")
    root = make_v21(qpos=True, video=True)
    before = snapshot(root)
    ds = open_dataset(root)
    ref = ds.episodes[2].videos[CAMERA]
    assert ref.path == root / f"videos/chunk-001/{CAMERA}/episode_000002.mp4"
    assert (ref.start, ref.stop) == (0, 1.3)
    report = analyze(ds).to_dict()
    scan_video(ds, report)
    assert report["coverage"]["video"]["matched_frames"] == 36
    assert report["summary"]["total_errors"] == 0
    assert all(clip(ds, 2, 0)[0]["images"])
    assert snapshot(root) == before
    encode(ref.path, range(15))
    encode(ds.episodes[0].videos[CAMERA].path, range(10))
    report = analyze(ds).to_dict()
    scan_video(ds, report)
    assert report["summary"]["event_counts"]["VID004"] == 2
    assert report["episodes"][2]["events"][-1]["evidence"]["extra_frames"] == 2
    ref.path.unlink()
    assert open_dataset(root).metadata.counts["VID002"] == 1


def test_optional_totals_and_custom_v21_path(make_v21):
    root = make_v21()
    ds = open_dataset(root)
    for ep in ds.episodes.values():
        ep.path.rename(root / f"sample-{ep.number:04d}.parquet")
    info_update(root, total_chunks=3, total_videos=1, data_path="sample-{episode_index:04d}.parquet")
    report = check(open_dataset(root))
    assert report.rows_read == 36 and report.counts == {"META001": 2}


def test_changed_data_link_after_open(make_v21, tmp_path):
    root = make_v21()
    ds = open_dataset(root)
    path = ds.episodes[0].path
    outside = path.rename(tmp_path / "moved")
    make_link(path, outside)
    assert "FILE003" in check(ds).counts
    with pytest.raises(InputError):
        list(ds.frames(0))
