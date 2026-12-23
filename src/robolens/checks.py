"""Streaming integrity checks. No timestamps are interpreted as capture clocks."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import replace
from collections.abc import Callable
from copy import deepcopy
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from .models import Episode, Report
from .reader import READ_ERRORS, SIGNALS, Dataset, finite, is_index


def _signal(report: Report, where: str, value: object, shape: list[int], channel: str) -> None:
    # LeRobot also stores a feature with shape [1] as a scalar.
    if shape == [1] and channel in SIGNALS and not isinstance(value, list):
        value = [value]
    if not isinstance(value, list) or len(value) != shape[0]:
        actual = len(value) if isinstance(value, list) else type(value).__name__
        report.error("DIM001", where, f"{channel} size={actual}, expected={shape[0]}",
                     "Check feature shape in meta/info.json")
        return
    for i, item in enumerate(value):
        if len(shape) > 1:
            _signal(report, where, item, shape[1:], f"{channel}[{i}]")
        elif not finite(item):
            report.error("NUM001", where, f"{channel}[{i}]={item!r}, expected finite number",
                         "Review the original signal")


FrameVisitor = Callable[[Episode, dict], None]


def _batches(source, columns, batch_size):
    # Translate reader failures only. A visitor error must not be reported as file corruption.
    try:
        for batch in source.iter_batches(batch_size=batch_size, columns=columns):
            yield batch.to_pylist()
    except READ_ERRORS as exc:
        raise OSError(str(exc)) from exc


def _scan(ds: Dataset, report: Report, path: Path, source: pq.ParquetFile,
          batch_size: int, on_frame: FrameVisitor | None) -> None:
    name = path.relative_to(ds.root).as_posix()
    required = ds.columns
    action = ds.source_name("action")
    names = source.schema_arrow.names
    signals = [(key, ds.source_name(key)) for key in ds.signals]
    for key in SIGNALS:
        if key in names and key not in required:
            report.error("COL002", name, f"{key} present but not declared in meta/info.json",
                         "Check feature declarations")
            report.skipped.add(f"undeclared signal {key}")
    columns = [key for key in required if names.count(key) == 1]
    for key in required:
        if key not in columns:
            report.error("COL001", name, f"{key}: found {names.count(key)} columns, expected 1",
                         "Check the Parquet schema")
            report.skipped.add(f"missing or ambiguous column {key}")
    if not columns:
        return

    counts: Counter[int] = Counter()
    previous: dict[int, int] = {}
    next_index: dict[int, int] = {}
    row_number = 0
    last_ep = -1
    for batch in _batches(source, columns, batch_size):
        for row in batch:
            number = row.get("episode_index")
            frame = row.get("frame_index")
            where = f"{name} row={row_number} episode={number} frame={frame}"
            row_number += 1
            report.rows_read += 1

            ep = ds.episodes.get(number) if is_index(number) else None
            if ep is None or ep.path != path:
                if "episode_index" in row and "episodes" not in ds.metadata.skipped:
                    report.error("IDX001", where, "episode not assigned to this shard",
                                 "Check episode_index and data shard references")
            else:
                if number < last_ep:
                    report.error("IDX001", where, f"out of order after episode={last_ep}",
                                 "Check episode row order")
                last_ep = number
                # Re-anchor after a gap to avoid flagging every later row.
                expected = next_index.get(number, ep.start)
                counts[number] += 1
                if "index" in row:
                    index = row["index"]
                    if not is_index(index) or index != expected:
                        report.error("IDX002", where, f"index={index}, expected={expected}",
                                     "Check global index against episode bounds")
                    next_index[number] = index + 1 if is_index(index) else expected + 1
                if "frame_index" in row:
                    next_frame = previous.get(number, -1) + 1
                    if not is_index(frame) or frame != next_frame:
                        report.error("FRAME001", where, f"expected frame={next_frame}",
                                     "Check for missing, duplicate or reordered frames")
                    previous[number] = frame if is_index(frame) else next_frame
                if on_frame is not None:
                    if action != "action":
                        row["action"] = row.get(action)
                    on_frame(ep, row)

            if "task_index" in row and "tasks" not in ds.metadata.skipped:
                task = row["task_index"]
                if not is_index(task) or task not in ds.tasks or (
                    ep and ep.tasks and ds.tasks[task] not in ep.tasks
                ):
                    report.error("TASK003", where, f"invalid task_index={task}",
                                 "Check task table and episode task list")
            if "timestamp" in row and not finite(row["timestamp"]):
                report.error("NUM001", where, f"timestamp={row['timestamp']!r}, expected finite number",
                             "Check recorded timestamp")
            for key, column in signals:
                if column in row:
                    _signal(report, where, row[column], ds.info["features"][column]["shape"], key)

    if "episode_index" in columns:
        for ep in ds.shards[path]:
            if counts[ep.number] != ep.length:
                report.error("EP004", f"{name} episode={ep.number}",
                             f"observed rows={counts[ep.number]}, expected={ep.length}",
                             "Check episode length and row membership")
    report.shards_read += 1


def _check_batch(ds, batch_size, on_frame):
    # Validate local indices before routing frames to the shared duration analysis.
    report = Report()
    examples = Counter()
    ids = {source.root: {} for source in ds.sources}
    for number, (source, local) in ds.origins.items():
        ids[source.root][local] = number
    for source in ds.sources:
        mapping = ids[source.root]
        prefix = source.root.relative_to(ds.root).as_posix()

        def visit(ep, row):
            on_frame(ds.episodes[mapping[ep.number]], row)

        def translate(match):
            local = int(match[1])
            return f"episode={mapping[local]}" if local in mapping else f"source_episode={local}"

        part = check(source, batch_size, on_frame=visit if on_frame else None)
        for example in part.examples:
            if examples[example.rule] >= 8:
                continue
            location = re.sub(r"(?<!\S)episode=(\d+)\b", translate, example.location)
            report.examples.append(replace(example, location=f"{prefix} · {location}"))
            examples[example.rule] += 1
        report.counts.update(part.counts)
        report.skipped.update(part.skipped)
        report.rows_read += part.rows_read
        report.shards_read += part.shards_read
    return report


def check(ds: Dataset, batch_size: int = 4096, *, on_frame: FrameVisitor | None = None) -> Report:
    """Apply per-row checks in addition to metadata checks made by open_dataset."""
    if batch_size < 1:
        raise ValueError("batch_size must be positive")
    if ds.sources:
        return _check_batch(ds, batch_size, on_frame)
    report = deepcopy(ds.metadata)
    for path in ds.row_counts:
        try:
            if path.resolve() != path:
                raise OSError("Data path changed after indexing")
            with pq.ParquetFile(path, page_checksum_verification=True) as source:
                _scan(ds, report, path, source, batch_size, on_frame)
        except (pa.ArrowException, OSError) as exc:
            report.error("FILE003", path.relative_to(ds.root).as_posix(), f"cannot read columns: {exc}",
                         "Restore the damaged shard")
            report.skipped.add("unreadable frame data")
    return report
