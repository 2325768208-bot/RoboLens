import json

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from robolens import InputError, check, open_dataset
from scripts.generate_sample import CAMERA, generate
from conftest import change, info_update, make_link


def test_shared_shards_and_independent_video_offsets(dataset):
    ds = open_dataset(dataset)
    assert ds.tasks == {0: "move cube", 1: "return cube"}
    a, b, c = ds.episodes.values()
    assert a.path == b.path != c.path
    assert a.videos[CAMERA].path != b.videos[CAMERA].path == c.videos[CAMERA].path
    assert (c.videos[CAMERA].start, c.videos[CAMERA].stop) == (0.3, 0.8)
    assert [r["index"] for r in ds.frames(1, batch_size=2)] == [4, 5, 6]
    rows = list(ds.frames(2))
    assert [r["frame_index"] for r in rows] == list(range(5))
    assert rows[0]["action"] == pytest.approx([0.7, -0.7])
    assert rows[0]["observation.state"] == pytest.approx([0.7, 0.1])
    assert check(ds, batch_size=1).total == 0


def test_custom_paths_and_pandas_index(tmp_path):
    root = tmp_path / "custom"
    generate(root, video=True, data_path="records/{file_index}/a-{chunk_index:05d}.parquet",
             video_path="rgb/{chunk_index:02d}-{video_key}-{file_index}.mp4")
    def unnamed(rows):
        for row in rows:
            row["__index_level_0__"] = row.pop("task")
    change(root / "meta/tasks.parquet", unnamed)
    ds = open_dataset(root)
    assert ds.episodes[2].path.name == "a-00001.parquet"
    assert ds.episodes[2].videos[CAMERA].path.name == f"01-{CAMERA}-0.mp4"
    assert check(ds).total == 0


def test_no_video(tmp_path):
    root = tmp_path / "vector"
    generate(root)
    ds = open_dataset(root)
    assert ds.cameras == ()
    assert check(ds).total == 0


@pytest.mark.parametrize("key,value", [
    ("codebase_version", "v2.0"), ("codebase_version", "v2.1"), ("storage_format", "lance"), ("fps", 0),
    ("data_path", r"D:outside.parquet"), ("data_path", r"\outside.parquet"),
    ("data_path", r"D:\data\outside.parquet"), ("video_path", r"..\outside.mp4"),
    ("video_path", r"\\host\share\outside.mp4"),
    ("data_path", "../elsewhere.parquet"), ("video_path", "/tmp/elsewhere.mp4"),
    ("data_path", "{chunk_index.__class__}.parquet"), ("features", []),
    ("total_tasks", True), ("video_path", "{file_index:999999999d}.mp4"),
    ("data_path", None), ("fps", float("nan")),
])
def test_invalid_info(dataset, key, value):
    info_update(dataset, **{key: value})
    with pytest.raises(InputError):
        open_dataset(dataset)


@pytest.mark.parametrize("file", [
    "meta/info.json", "meta/tasks.parquet", "meta/episodes/chunk-001/file-000.parquet",
    "data/chunk-000/file-000.parquet", f"videos/{CAMERA}/chunk-000/file-000.mp4",
])
def test_outside_symlink(dataset, file):
    path = dataset / file
    outside = dataset.parent / "outside"
    path.rename(outside)
    make_link(path, outside)
    with pytest.raises(InputError, match="PATH001"):
        open_dataset(dataset)


def test_scalar_shape_one(dataset):
    info = json.loads((dataset / "meta/info.json").read_text())
    info["features"]["action"]["shape"] = [1]
    info_update(dataset, features=info["features"])
    def scalar(rows):
        for r in rows:
            r["action"] = r["action"][0]
    for path in (dataset / "data").rglob("*.parquet"):
        rows = pq.ParquetFile(path).read().to_pylist()
        scalar(rows)
        pq.write_table(pa.Table.from_pylist(rows), path)
    assert check(open_dataset(dataset)).total == 0


def test_overlapping_windows_on_the_same_camera(dataset):
    path = next(dataset.glob("meta/episodes/chunk-001/*.parquet"))
    change(path, lambda rows: rows[0].update({
        f"videos/{CAMERA}/from_timestamp": .2, f"videos/{CAMERA}/to_timestamp": .7
    }))
    report = open_dataset(dataset).metadata
    assert report.counts["VID010"] == 1
    assert any("episode=2" in e.location and CAMERA in e.location for e in report.examples)
