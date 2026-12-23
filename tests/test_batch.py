"""Virtual batches use source-local indices. Only synthetic fixtures are accessed."""
import json
import shutil
from hashlib import sha256

import pytest

from conftest import change, info_update, make_link
from robolens import InputError, analyze, check, open_dataset
from robolens.batch import discover, open_batch
from robolens.demo import generate
from robolens.reviews import fingerprint


def snapshot(root):
    return {p.relative_to(root): sha256(p.read_bytes()).digest()
            for p in root.rglob("*") if p.is_file()}


def test_one_episode_per_run_53(make_v21, tmp_path):
    template = make_v21(qpos=True)
    info_update(template, total_episodes=1, total_frames=11, total_chunks=1, splits={"train": "0:1"})
    catalog = template / "meta/episodes.jsonl"
    catalog.write_text(catalog.read_text().splitlines()[-1] + "\n")
    for file in (template / "data").rglob("*.parquet"):
        if not file.name.endswith("000000.parquet"):
            file.unlink()
    root = tmp_path / "runs"
    for i in range(53):
        shutil.copytree(template, root / f"20260102-{i:02}" / "deep" / "robot")
    shutil.copytree(template, root / "20260101-other")
    before = snapshot(root)
    found = discover(root)
    selected = [c["path"] for c in found["candidates"] if c["date"] == "2026-01-02"]
    assert len(selected) == 53 and not found["skipped"]
    ds = open_batch(root, selected[::-1])
    report = analyze(ds, batch_size=2).to_dict()
    assert report["integrity"]["errors"] == 0
    assert report["coverage"]["rows_read"] == 53 * 11
    assert report["dataset"]["total_episodes"] == 53
    assert [e["episode_index"] for e in report["episodes"]] == list(range(53))
    assert all(e["duration_compare"]["count"] == 53 for e in report["episodes"])
    assert report["episodes"][-1]["source"] == selected[-1]
    assert report["episodes"][-1]["source_episode"] == 0
    assert len(list(ds.frames(52))) == 11
    assert snapshot(root) == before


def test_discovery_ignores_symlinks_empty_and_invalid(tmp_path, make_v21):
    outside = make_v21()
    root = tmp_path / "parent"
    generate(root / "good")
    generate(root / "good" / "nested")
    generate(root / ".hidden")
    generate(root / "empty")
    info_update(root / "empty", total_episodes=0)
    (root / "invalid/meta").mkdir(parents=True)
    (root / "invalid/meta/info.json").write_text("{")
    make_link(root / "alias", outside, target_is_directory=True)
    make_link(root / "loop", root, target_is_directory=True)
    preview = discover(root)
    assert [d["path"] for d in preview["candidates"]] == ["good"]
    assert {d["path"] for d in preview["skipped"]} == {"empty", "invalid"}
    for paths in ([], ["good", "good"], ["alias"], ["../" + outside.name], [str(outside)], ["."]):
        with pytest.raises(InputError):
            open_batch(root, paths)
    generate(root / "other")
    info_update(root / "other", fps=99)
    assert len({d["schema"] for d in discover(root)["candidates"]}) == 2
    with pytest.raises(InputError, match="分批"):
        open_batch(root, ["good", "other"])


def test_bad_local_frame_mapped_to_global_episode(tmp_path):
    generate(tmp_path / "a")
    generate(tmp_path / "b")
    change(open_dataset(tmp_path / "b").episodes[0].path,
           lambda rows: rows[0].update(frame_index=4))
    ds = open_batch(tmp_path, ["b", "a"])
    result = analyze(ds)
    assert result.integrity.counts == {"FRAME001": 2}
    assert all("episode=3 " in f.location and f.location.startswith("b ")
               for f in result.integrity.examples)
    assert "time_bounds_s" in result.episodes[0] and "time_bounds_s" not in result.episodes[3]


def test_copy_keeps_source_ids_tasks_and_review_identity(tmp_path, make_v21):
    pytest.importorskip("numpy")
    from robolens.editing import export_dataset

    root = tmp_path / "parent"
    first = make_v21()
    shutil.copytree(first, root / "a")
    b = root / "b"
    shutil.copytree(first, b)
    for name in ("episodes", "tasks"):
        path = b / f"meta/{name}.jsonl"
        path.write_text(path.read_text(encoding="utf-8").replace(json.dumps("拿起")[1:-1], "different")
                        .replace("拿起", "different"), encoding="utf-8")
    before = snapshot(root)
    ds = open_batch(root, ["a", "b"])
    key = fingerprint(ds)
    assert key == fingerprint(open_batch(root, ["b", "a"]))
    assert key != fingerprint(open_batch(root, ["a"]))
    dest = tmp_path / "clean"
    export_dataset(ds, key, str(dest), [dict(episode=0, delete=True), dict(episode=3, first=1, last=7)])
    copy = open_dataset(dest)
    assert not check(copy).total and len(copy.episodes) == 5
    assert copy.episodes[2].tasks == ("different",) and copy.episodes[2].length == 7
    assert snapshot(root) == before
    with (b / "meta/tasks.jsonl").open("a") as f:
        f.write("\n")
    assert key != fingerprint(ds)


@pytest.mark.parametrize("name", ["D:child", "C:/other", r"\other", "//host/share/x"])
def test_batch_rejects_drive_and_root_relative_inputs(tmp_path, name):
    with pytest.raises(InputError, match="无效的子目录"):
        open_batch(tmp_path, [name])
