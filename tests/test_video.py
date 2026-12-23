import base64
import io

import pytest

pytest.importorskip("av")
from PIL import Image

from robolens import open_dataset
from robolens.video import clip, movie, preview
from scripts.generate_video import create, OTHER


def test_shared_boundaries_and_offsets(tmp_path):
    root = tmp_path / "video"
    create(root, faults=False)
    ds = open_dataset(root)
    assert [c["offset"] for c in clip(ds, 1, 0)] == [0, 6]
    for camera, name in enumerate(ds.cameras):
        expected = []
        paths = dict.fromkeys(ep.videos[name].path for ep in ds.episodes.values())
        for path in paths:
            with movie(ds.root, path) as (video, stream):
                expected.extend(preview(f, False) for f in video.decode(stream))
        assert len(expected) == 122 and expected[59] != expected[60]
        for ep in ds.episodes.values():
            for start in (0, ep.length - 1):
                frames = clip(ds, ep.number, start)[camera]["images"]
                assert frames == expected[ep.start + start:min(ep.stop, ep.start + start + 24)]
    for ep, start in [(1, -1), (2, 2), (3, 0)]:
        with pytest.raises(ValueError):
            clip(ds, ep, start)


def test_missing_slot_does_not_shift_other_camera(tmp_path):
    root = tmp_path / "faults"
    create(root)
    ds = open_dataset(root)
    a, b = clip(ds, 1, 48)
    assert b["name"] == OTHER and not b["error"]
    assert all(a["images"]) and b["images"][1] is None and b["images"][2]
    assert Image.open(io.BytesIO(base64.b64decode(b["images"][0]))).size == (128, 96)
    path = ds.episodes[1].videos[OTHER].path
    path.write_bytes(b"damaged")
    assert clip(ds, 1, 0)[1]["error"]
    path.unlink()
    assert clip(ds, 1, 0)[1]["error"]


def deep(root):
    from robolens import analyze
    from robolens.quality import scan_video
    ds = open_dataset(root)
    report = analyze(ds).to_dict()
    scan_video(ds, report)
    return report


def test_video_quality_positive_and_control(tmp_path):
    create(tmp_path / "control", faults=False)
    normal = deep(tmp_path / "control")
    assert normal["coverage"]["video"]["matched_frames"] == 244
    assert not any(k.startswith("VID") for k in normal["summary"]["event_counts"])
    create(tmp_path / "bad")
    report = deep(tmp_path / "bad")
    assert report["summary"]["total_errors"] == 3
    assert report["summary"]["video_errors"] == 1
    assert report["coverage"]["hardware_drop_rate"] is None
    events = {e["rule"]: (ep["episode_index"], e) for ep in report["episodes"]
              for e in ep["events"] if e.get("camera")}
    assert set(events) == {"VID004", "VID006", "VID007", "VID008", "VID009"}
    assert all(e["camera"] == OTHER and e["suggestion"] for _, e in events.values())
    assert events["VID004"][1]["start_frame"] == events["VID004"][1]["end_frame"] == 49
    n, freeze = events["VID006"]
    assert n == 1 and 24 <= freeze["start_frame"] < freeze["end_frame"] <= 36
    assert freeze["severity"] == "REVIEW"


def test_bad_mp4_missing_and_read_only_cli(tmp_path, dataset, capsys):
    from robolens.cli import main
    import json
    (next(dataset.glob("videos/*/chunk-000/*.mp4"))).unlink()
    assert main(["analyze", str(dataset), "--video", "-o", "-"]) == 1
    report = json.loads(capsys.readouterr().out)
    assert not report["coverage"]["video_decoded"]
    assert report["coverage"]["video"]["checked"] == 0
    assert report["summary"]["event_counts"]["VID003"] == 2
    assert report["integrity"]["counts"]["VID002"] == 1
    for fmt in ("csv", "selection", "html", "md"):
        assert main(["analyze", str(dataset), "--format", fmt, "-o", str(dataset / fmt)]) == 2
        assert not (dataset / fmt).exists()


def test_window_duration_drift_and_depth(tmp_path):
    from conftest import change, info_update
    root = tmp_path / "depth"
    create(root)
    features = open_dataset(root).info["features"]
    features[OTHER]["info"] = {"is_depth_map": True}
    info_update(root, features=features)
    path = next(root.glob("meta/episodes/chunk-000/*.parquet"))
    change(path, lambda rows: rows[0].update({f"videos/{OTHER}/from_timestamp": 0.03}))
    report = deep(root)
    assert report["coverage"]["video"]["depth_windows"] == 3
    counts = report["summary"]["event_counts"]
    assert counts["VID004"] >= 2 and counts["VID005"] == 1
    assert "VID007" not in counts and "VID006" not in counts


def test_peer_motion_same_slots_and_exports(tmp_path):
    from robolens.reports import render
    create(tmp_path / "video")
    report = deep(tmp_path / "video")
    freeze = next(e for e in report["episodes"][1]["events"] if e["rule"] == "VID006")
    assert freeze["peer_motion"] == [{"camera": "observation.images.wrist",
                                     "changed": 6, "pairs": 6, "expected": 6}]
    report.update(name="<script>\n[click](x)", robolens_version="test")
    for fmt in ("json", "html", "csv", "md"):
        assert "wrist 同期 6/6" in render(report, fmt)
    md = render(report, "md")
    assert "<script>" not in md and "[click]" not in md and "视频检查完成 6/6" in md
    assert md.index("VID004") < md.index("VID006")


@pytest.mark.parametrize("why", ["depth", "missing", "damaged"])
def test_peer_exclusions(tmp_path, why):
    from conftest import info_update
    root = tmp_path / "video"
    create(root)
    ds = open_dataset(root)
    wrist = "observation.images.wrist"
    path = ds.episodes[1].videos[wrist].path
    if why == "depth":
        features = ds.info["features"]
        features[wrist]["info"] = {"is_depth_map": True}
        info_update(root, features=features)
    elif why == "missing":
        path.unlink()
    else:
        path.write_bytes(b"truncated")
    freeze = next(e for e in deep(root)["episodes"][1]["events"] if e["rule"] == "VID006")
    assert freeze["peer_motion"] == []
    assert "无可比" in freeze["evidence"]["peer_summary"]


def test_peer_gaps_never_bridge_or_count_outside_event():
    from types import SimpleNamespace
    from robolens.quality import _compare_views
    event = dict(rule="VID006", camera="a", start_frame=3, end_frame=8, evidence={})
    # Valid pairs end at 3, 4, 7, 8, 9. Frames across a missing slot have no entry.
    view = SimpleNamespace(name="b", depth=False, stats={"status": "checked"},
                           pairs=[7, 8, 15, 17, 19])
    _compare_views({"events": [event]}, [view])
    assert event["peer_motion"] == [dict(camera="b", changed=2, pairs=3, expected=5)]
    assert "可比 3/5" in event["evidence"]["peer_summary"]


def test_stream_resolution_and_fps(tmp_path):
    from conftest import info_update
    root = tmp_path / "video"
    create(root, faults=False)
    features = open_dataset(root).info["features"]
    features[OTHER].update(names=["channel", "width", "height"], shape=[3, 128, 80])
    features["observation.images.wrist"].update(names=None, shape=[1, 2, 3])
    info_update(root, features=features, fps=9)
    report = deep(root)
    counts = report["summary"]["event_counts"]
    assert counts["VID011"] == 3 and counts["VID012"] == 6
    events = {e["rule"]: e for e in report["episodes"][0]["events"]}
    assert events["VID011"]["evidence"]["height"] == 96
    assert events["VID012"]["evidence"]["file_fps"] == 10
    assert events["VID011"]["severity"] == events["VID012"]["severity"] == "REVIEW"
