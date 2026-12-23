"""Resolve v2.1 or v3.0 metadata once, then stream each referenced data file once."""

from __future__ import annotations

import json
import math
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path, PureWindowsPath

import pyarrow as pa
import pyarrow.parquet as pq

from . import v21
from .models import Episode, Report, Video

INDEX_FIELDS = ("index", "episode_index", "frame_index", "task_index", "timestamp")
SIGNALS = ("action", "observation.state")
EP_FIELDS = ("episode_index", "length", "dataset_from_index", "dataset_to_index",
             "data/chunk_index", "data/file_index", "tasks")
VIDEO_FIELDS = ("chunk_index", "file_index", "from_timestamp", "to_timestamp")
READ_ERRORS = (OSError, pa.ArrowException, ValueError, TypeError, OverflowError)
INFO = "meta/info.json"
TASKS = "meta/tasks.parquet"
EPISODES = "meta/episodes"


class InputError(ValueError):
    """No safe, supported dataset can be opened at the supplied location."""


def _local(root: Path, name: str) -> Path:
    # A drive-relative path (D:file) or rooted path (\file) can reset the base
    # directory on Windows without satisfying Path.is_absolute().
    win = PureWindowsPath(name)
    if (not name or "\0" in name or win.anchor or name.startswith("/") or ".." in win.parts
            or (isinstance(root, PureWindowsPath) and ":" in name)):
        raise InputError(f"PATH001: unsafe dataset path {name!r}")
    try:
        path = (root / name).resolve()
    except (OSError, RuntimeError, ValueError) as exc:
        raise InputError(f"PATH001: invalid dataset path {name!r}") from exc
    if not path.is_relative_to(root):
        raise InputError(f"PATH001: reference outside dataset: {name!r}")
    return path


def _template(root: Path, value: object, video: bool, legacy: bool) -> str:
    # No arbitrary field traversal, conversion flags or unbounded format widths.
    if not isinstance(value, str):
        raise InputError(f"{INFO}: missing {'video_path' if video else 'data_path'}")
    fields = "episode_chunk|episode_index" if legacy else "chunk_index|file_index"
    literal = re.sub(r"\{(?:" + fields + r")(?::(?:0?[1-9]\d?)?d)?\}", "0", value)
    if legacy and "{episode_index" not in value:
        raise InputError(f"{INFO}: v2.1 requires an episode_index path template")
    if video:
        literal = literal.replace("{video_key}", "camera")
    if "{" in literal or "}" in literal or not literal.endswith(".mp4" if video else ".parquet"):
        raise InputError(f"{INFO}: unsupported path template {value!r}")
    _local(root, literal)
    return value


def is_index(value: object) -> bool:
    return type(value) is int and value >= 0


def finite(value: object) -> bool:
    return type(value) is int or (type(value) is float and math.isfinite(value))


def _read_info(root: Path) -> dict:
    try:
        info = json.loads(_local(root, INFO).read_text(encoding="utf-8"))
    except InputError:
        raise
    except (OSError, ValueError, RecursionError) as exc:
        raise InputError(f"{INFO}: {exc}") from exc
    if not isinstance(info, dict) or info.get("codebase_version") not in ("v2.1", "v3.0"):
        raise InputError(f"{INFO}: expected LeRobot v2.1 or v3.0")
    legacy = info["codebase_version"] == "v2.1"
    if legacy and (not is_index(info.get("chunks_size")) or not info["chunks_size"]):
        raise InputError(f"{INFO}: v2.1 requires a positive chunks_size")
    if info.get("storage_format") not in (None, "parquet"):
        raise InputError(f"{INFO}: only local Parquet/MP4 storage is supported")
    for key in ("total_episodes", "total_frames", "total_tasks"):
        if not is_index(info.get(key)):
            raise InputError(f"{INFO}: invalid {key}")
    fps = info.get("fps")
    if not finite(fps) or fps <= 0 or (type(fps) is int and fps.bit_length() > 63):
        raise InputError(f"{INFO}: invalid fps")
    features = info.get("features")
    if not isinstance(features, dict) or not features:
        raise InputError(f"{INFO}: missing features")
    for key, spec in features.items():
        if not isinstance(spec, dict) or not isinstance(spec.get("dtype"), str):
            raise InputError(f"{INFO}: invalid feature {key}")
        if key in SIGNALS or (key == "action.qpos" and "action" not in features):
            shape = spec.get("shape")
            if not isinstance(shape, list) or not shape or not all(is_index(n) and n for n in shape):
                raise InputError(f"{INFO}: invalid shape for {key}")
    if info["total_frames"] > 2**63 - 1 or not math.isfinite(info["total_frames"] / fps):
        raise InputError(f"{INFO}: invalid total_frames or duration")
    _template(root, info.get("data_path"), False, legacy)
    if any(f["dtype"] == "video" for f in features.values()):
        _template(root, info.get("video_path"), True, legacy)
    return info


@dataclass
class Dataset:
    root: Path
    info: dict
    cameras: tuple[str, ...]
    tasks: dict[int, str] = field(default_factory=dict)
    episodes: dict[int, Episode] = field(default_factory=dict)
    shards: dict[Path, list[Episode]] = field(default_factory=dict)
    row_counts: dict[Path, int] = field(default_factory=dict)
    metadata: Report = field(default_factory=Report)

    # Only populated for an in-memory batch. Physical indices stay source-local.
    sources: tuple[Dataset, ...] = ()
    origins: dict[int, tuple[Dataset, int]] = field(default_factory=dict)

    @property
    def legacy(self) -> bool:
        return self.info["codebase_version"] == "v2.1"

    @property
    def task_file(self) -> str:
        return v21.TASKS if self.legacy else TASKS

    def source_name(self, key: str) -> str:
        features = self.info["features"]
        if key == "action" and "action" not in features and "action.qpos" in features:
            return "action.qpos"
        return key

    @property
    def signals(self) -> tuple[str, ...]:
        return tuple(key for key in SIGNALS if self.source_name(key) in self.info["features"])

    @property
    def columns(self) -> tuple[str, ...]:
        return INDEX_FIELDS + tuple(self.source_name(key) for key in self.signals)

    def resolve_file(self, chunk: int, part: int, camera: str | None = None) -> Path:
        template = self.info["video_path" if camera is not None else "data_path"]
        name = template.format(chunk_index=chunk, file_index=part, video_key=camera,
                               episode_chunk=chunk, episode_index=part)
        return _local(self.root, name)

    def frames(self, episode_index: int, batch_size: int = 4096) -> Iterator[dict]:
        """Read the base columns and signals for one episode without decoding video."""
        if self.sources:
            source, local = self.origins[episode_index]
            yield from source.frames(local, batch_size)
            return
        ep = self.episodes[episode_index]
        action = self.source_name("action")
        if ep.path.resolve() != ep.path:
            raise InputError("Data path changed after indexing")
        with pq.ParquetFile(ep.path) as source:
            for batch in source.iter_batches(batch_size=batch_size, columns=self.columns):
                for row in batch.to_pylist():
                    if row["episode_index"] == episode_index and ep.start <= row["index"] < ep.stop:
                        if action != "action":
                            row["action"] = row.get(action)
                        yield row


def _rows(ds: Dataset, path: Path, fields: tuple[str, ...], scope: str) -> Iterator[dict]:
    try:
        with pq.ParquetFile(path) as source:
            columns = [name for name in fields if name in source.schema_arrow.names]
            for batch in source.iter_batches(batch_size=1024, columns=columns):
                yield from batch.to_pylist()
    except READ_ERRORS as exc:
        ds.metadata.error("FILE001", path.relative_to(ds.root).as_posix(), str(exc), "Restore metadata shard")
        ds.metadata.skipped.add(scope)


def _tasks(ds: Dataset) -> None:
    path = _local(ds.root, ds.task_file)
    fields = ("task_index", "task", "__index_level_0__")
    labels = set()
    records = (v21.rows(path, "tasks", ds.metadata) if ds.legacy
               else enumerate(_rows(ds, path, fields, "tasks")))
    for i, row in records:
        number = row.get("task_index")
        name = row.get("task", row.get("__index_level_0__"))
        if (not is_index(number) or number in ds.tasks or not isinstance(name, str)
                or not name.strip() or name in labels):
            ds.metadata.error("TASK001", f"{ds.task_file} row={i}", f"invalid or duplicate task, ID={number!r}",
                              "Check task_index and task label columns")
            ds.metadata.skipped.add("tasks")
        else:
            ds.tasks[number] = name
            labels.add(name)
    if "tasks" not in ds.metadata.skipped:
        _compare(ds, "total_tasks", len(ds.tasks))
        if sorted(ds.tasks) != list(range(len(ds.tasks))):
            ds.metadata.error("TASK001", ds.task_file, "task IDs must be contiguous from 0", "Check task IDs")


def _videos(ds: Dataset, row: dict, where: str) -> dict[str, Video]:
    videos = {}
    for key in ds.cameras:
        chunk, file, start, stop = (row.get(f"videos/{key}/{f}") for f in VIDEO_FIELDS)
        location = f"{where} camera={key}"
        if not (is_index(chunk) and is_index(file) and finite(start) and finite(stop) and 0 <= start < stop):
            ds.metadata.error("VID001", location, f"invalid reference {(chunk, file, start, stop)}",
                              "Check video indices and [from_timestamp, to_timestamp)")
            ds.metadata.skipped.add("invalid video references")
            continue
        path = ds.resolve_file(chunk, file, key)
        videos[key] = Video(path, start, stop)
        if not path.is_file():
            ds.metadata.error("VID002", location, f"missing {path.relative_to(ds.root).as_posix()}", "Restore the referenced MP4")
    return videos


def _episode(ds: Dataset, row: dict, file: Path, i: int) -> None:
    num, length, start, stop, chunk, part, tasks = (row.get(f) for f in EP_FIELDS)
    where = f"{file.relative_to(ds.root).as_posix()} row={i} episode={num}"
    if not all(map(is_index, (num, length, start, stop, chunk, part))) or num in ds.episodes:
        ds.metadata.error("EP001", where, "invalid indices, missing fields or duplicate episode",
                          "Check episode IDs, length, row interval and shard indices")
        ds.metadata.skipped.add("episodes")
        return
    if not length or stop - start != length:
        ds.metadata.error("EP002", where, f"length={length}, interval=[{start},{stop})",
                          "Check length and global row bounds")
    if not isinstance(tasks, list) or not tasks or not all(isinstance(t, str) for t in tasks):
        ds.metadata.error("TASK002", where, f"invalid tasks={tasks!r}", "Check episode task list")
        tasks = []
    path = ds.resolve_file(chunk, part)
    ep = Episode(num, start, stop, length, path, tuple(tasks), _videos(ds, row, where))
    ds.episodes[num] = ep
    ds.shards.setdefault(path, []).append(ep)


def _check_shared_windows(ds: Dataset) -> None:
    # A shared file is normal. Reusing time from the same camera needs attention.
    grouped = {}
    for ep in ds.episodes.values():
        for camera, ref in ep.videos.items():
            grouped.setdefault((camera, ref.path), []).append((ref.start, ref.stop, ep.number))
    tolerance = 0.025 / ds.info["fps"]
    for (camera, path), windows in grouped.items():
        furthest = -1
        owner = None
        for start, stop, number in sorted(windows):
            if start < furthest - tolerance:
                ds.metadata.error("VID010", f"{path.relative_to(ds.root).as_posix()} episode={number} camera={camera}",
                                  f"overlap with episode {owner}: [{start}, {min(stop, furthest)}) s",
                                  "Verify shared file offsets before using these episodes")
            if stop > furthest:
                furthest, owner = stop, number


def _compare(ds: Dataset, field: str, actual: int, origin: str = "metadata rows") -> None:
    expected = ds.info[field]
    if not is_index(expected) or expected != actual:
        ds.metadata.error("META001", INFO, f"{field}={expected}, {origin}={actual}",
                          "Reconcile totals with referenced files")


def _load_v3(ds: Dataset) -> None:
    directory = _local(ds.root, EPISODES)
    paths = sorted(directory.rglob("*.parquet"))
    if not paths:
        ds.metadata.error("FILE001", EPISODES, "no episode metadata shards", "Restore episode metadata")
        ds.metadata.skipped.add("episodes")
        return
    fields = EP_FIELDS + tuple(f"videos/{key}/{f}" for key in ds.cameras for f in VIDEO_FIELDS)
    for path in paths:
        path = _local(ds.root, path.relative_to(ds.root).as_posix())
        for i, row in enumerate(_rows(ds, path, fields, "episodes")):
            _episode(ds, row, path, i)


def _load_episodes(ds: Dataset) -> None:
    if ds.legacy:
        path = _local(ds.root, v21.EPISODES)
        for line, row in v21.episodes(path, ds.info, ds.cameras, ds.metadata):
            _episode(ds, row, path, line)
    else:
        _load_v3(ds)
    if "episodes" not in ds.metadata.skipped:
        _compare(ds, "total_episodes", len(ds.episodes))
        if ds.legacy:
            size = ds.info["chunks_size"]
            counts = {"total_chunks": (len(ds.episodes) + size - 1) // size,
                      "total_videos": len(ds.cameras) * len(ds.episodes)}
            for field, count in counts.items():
                if field in ds.info:
                    _compare(ds, field, count, "episode catalog")
        # A missing metadata shard need not leave a named reference behind.
        # Stay explicit about coverage without inventing a missing file path.
        if len(ds.episodes) < ds.info["total_episodes"]:
            ds.metadata.skipped.add("episodes")
        offset = 0
        expected_id = 0
        for number in sorted(ds.episodes):
            ep = ds.episodes[number]
            if number != expected_id or ep.start != offset:
                ds.metadata.error("EP003", f"episode={number}", f"start={ep.start}, expected "
                                  f"episode={expected_id} start={offset}", "Check global episode sequence")
            offset = ep.stop
            expected_id = number + 1
        if ds.episodes and "episodes" not in ds.metadata.skipped:
            _compare(ds, "total_frames", offset,
                     "sum of episode lengths" if ds.legacy else "last dataset_to_index")


def open_dataset(root: str | Path) -> Dataset:
    """Load the catalog and referenced Parquet footers, never the whole frame table."""
    root = Path(root).expanduser().resolve()
    if not root.is_dir():
        raise InputError(f"Not a local dataset directory: {root}")
    info = _read_info(root)
    cameras = tuple(k for k, v in info["features"].items() if v["dtype"] == "video")
    ds = Dataset(root, info, cameras)
    _tasks(ds)
    _load_episodes(ds)
    _check_shared_windows(ds)
    labels = set(ds.tasks.values())
    for ep in ds.episodes.values():
        if "tasks" not in ds.metadata.skipped and not labels.issuperset(ep.tasks):
            ds.metadata.error("TASK002", f"episode={ep.number}", f"unknown tasks in {ep.tasks!r}",
                              f"Compare with {ds.task_file}")
    for path, episodes in ds.shards.items():
        episodes.sort(key=lambda ep: ep.start)
        where = path.relative_to(root).as_posix()
        try:
            with pq.ParquetFile(path) as source:
                ds.row_counts[path] = source.metadata.num_rows
        except READ_ERRORS as exc:
            ds.metadata.error("FILE002", where, f"first episode={episodes[0].number}, "
                              f"affected episodes={len(episodes)}: {exc}",
                              "Restore data shard or check data_path")
            ds.metadata.skipped.add("unreadable data shards")
    if "episodes" not in ds.metadata.skipped and len(ds.row_counts) == len(ds.shards):
        _compare(ds, "total_frames", sum(ds.row_counts.values()), "referenced Parquet rows")
    return ds
