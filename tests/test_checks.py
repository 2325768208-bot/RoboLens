import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from robolens import check, open_dataset
from conftest import change, info_update

DATA = "data/chunk-000/file-000.parquet"
EPS = "meta/episodes/chunk-000/file-000.parquet"
TASKS = "meta/tasks.parquet"


@pytest.mark.parametrize("key,value,rule,text", [
    ("index", 30, "IDX002", "expected=2"),
    ("frame_index", 1, "FRAME001", "expected frame=2"),
    ("frame_index", 3, "FRAME001", "expected frame=2"),
    ("episode_index", 2, "IDX001", "not assigned"),
    ("episode_index", None, "IDX001", "not assigned"),
    ("task_index", 1, "TASK003", "task_index=1"),
    ("task_index", 99, "TASK003", "task_index=99"),
    ("timestamp", float("inf"), "NUM001", "timestamp=inf"),
    ("action", [float("nan"), 1.0], "NUM001", "action[0]=nan"),
    ("observation.state", [0.0, -float("inf")], "NUM001", "state[1]=-inf"),
    ("action", None, "DIM001", "expected=2"),
    ("action", [0.0], "DIM001", "expected=2"),
    ("observation.state", [0.0, 0.0, 0.0], "DIM001", "expected=2"),
])
def test_frame_errors_across_batch_boundary(dataset, key, value, rule, text):
    change(dataset / DATA, lambda rows: rows[2].update({key: value}))
    report = check(open_dataset(dataset), batch_size=2)
    assert any(err.rule == rule and "row=2" in err.location and text in err.detail
               for err in report.examples)


@pytest.mark.parametrize("file,modify,rule", [
    (EPS, lambda r: r[0].update(length=3), "EP002"),
    (EPS, lambda r: r[1].update(dataset_from_index=3, dataset_to_index=6), "EP003"),
    (EPS, lambda r: r[1].update(episode_index=0), "EP001"),
    (EPS, lambda r: r[1].update(tasks=["not defined"]), "TASK002"),
    (EPS, lambda r: r[1].update({"videos/observation.images.wrist/to_timestamp": -1}), "VID001"),
    (DATA, lambda r: r.pop(2), "EP004"),
    (DATA, lambda r: r.reverse(), "IDX001"),
    (TASKS, lambda r: r[0].update(task_index=1), "TASK001"),
])
def test_bad_references(dataset, file, modify, rule):
    change(dataset / file, modify)
    assert check(open_dataset(dataset)).counts[rule] > 0


@pytest.mark.parametrize("field", ["total_frames", "total_tasks", "total_episodes"])
def test_totals(dataset, field):
    info_update(dataset, **{field: 199})
    report = check(open_dataset(dataset))
    assert any(e.rule == "META001" and field in e.detail for e in report.examples)


@pytest.mark.parametrize("file,rule", [(DATA, "FILE002"), (TASKS, "FILE001"), (EPS, "FILE001")])
@pytest.mark.parametrize("corrupt", [True, False])
def test_partial_scan(dataset, file, rule, corrupt):
    path = dataset / file
    if corrupt:
        path.write_bytes(b"broken")
    else:
        path.unlink()
    report = check(open_dataset(dataset))
    if file == EPS and not corrupt:
        # There is no manifest naming this file. Only ID and count gaps are provable.
        assert "episodes" in report.skipped
        assert report.counts == {"META001": 1, "EP003": 1}
    else:
        assert report.skipped and report.counts == {rule: 1}
    assert report.rows_read == (12 if file == TASKS else 5)


def test_corrupt_page_keeps_valid_footer(dataset):
    path = dataset / DATA
    with pq.ParquetFile(path) as source:
        column = source.metadata.row_group(0).column(0)
        offset = column.dictionary_page_offset or column.data_page_offset
    data = bytearray(path.read_bytes())
    data[offset:offset+4] = bytes(4)
    path.write_bytes(data)
    ds = open_dataset(dataset)
    assert ds.metadata.total == 0
    report = check(ds)
    assert report.counts["FILE003"] == 1 and report.rows_read == 5
    assert report.skipped


def test_columns_and_example_limit(dataset):
    for path in (dataset / "data").rglob("*.parquet"):
        table = pq.ParquetFile(path).read().drop(["frame_index", "task_index"])
        table = table.set_column(table.schema.get_field_index("timestamp"), "timestamp",
                                 pa.array([float("nan")] * len(table)))
        pq.write_table(table, path)
    ds = open_dataset(dataset)
    report = check(ds)
    assert report.counts == {"COL001": 4, "NUM001": 12}
    assert len(report.examples) == 12
    assert ds.metadata.total == 0
    with pytest.raises(ValueError):
        check(ds, batch_size=0)


def test_missing_row_does_not_cascade(dataset):
    change(dataset / DATA, lambda rows: rows.pop(0))
    report = check(open_dataset(dataset), batch_size=1)
    assert report.counts == {"META001": 1, "IDX002": 1, "EP004": 1, "FRAME001": 1}


def test_undeclared_signal(dataset):
    features = open_dataset(dataset).info["features"]
    del features["observation.state"]
    info_update(dataset, features=features)
    report = check(open_dataset(dataset))
    assert report.counts == {"COL002": 2}
    assert "undeclared signal observation.state" in report.skipped


def test_unreadable_columns_and_valid_shard(dataset):
    pq.write_table(pa.table({"other": list(range(7))}), dataset / DATA)
    report = check(open_dataset(dataset))
    assert report.rows_read == 5
    assert report.counts == {"COL001": 7}
    assert report.skipped


def test_missing_video_reference(dataset):
    ds = open_dataset(dataset)
    video = ds.episodes[1].videos["observation.images.wrist"]
    video.path.unlink()
    report = check(open_dataset(dataset))
    assert report.counts == {"VID002": 2}
    assert "camera=observation.images.wrist" in report.examples[0].location


def test_invalid_frame_id_keeps_scanning(dataset):
    change(dataset / DATA, lambda rows: rows[1].update(frame_index=None))
    report = check(open_dataset(dataset), batch_size=2)
    assert report.counts == {"FRAME001": 1}
    assert report.rows_read == 12
