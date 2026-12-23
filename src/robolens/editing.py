"""Apply explicit deletions and inclusive keep ranges to a new local directory."""
from __future__ import annotations

import json
from bisect import bisect_left
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from .checks import check
from .edit_video import write_clip
from .reader import is_index, open_dataset
from .reviews import fingerprint

DATA = "data/chunk-{chunk_index:03d}/file-{file_index:03d}.parquet"
VIDEO = "videos/{video_key}/chunk-{chunk_index:03d}/file-{file_index:03d}.mp4"
DATA21 = "data/chunk-{episode_chunk:03d}/episode_{episode_index:06d}.parquet"
VIDEO21 = "videos/chunk-{episode_chunk:03d}/{video_key}/episode_{episode_index:06d}.mp4"


def _plan(ds, changes):
    if not changes or len(changes) > len(ds.episodes):
        raise ValueError("请先选择要删除或裁剪的示教")
    edits = {}
    for item in changes:
        n = item.get("episode")
        if not is_index(n) or n not in ds.episodes or n in edits:
            raise ValueError("示教编号不存在或重复")
        if item.get("delete") is True and item.get("first") is None and item.get("last") is None:
            edits[n] = None
            continue
        a, b = item.get("first"), item.get("last")
        if item.get("delete", False) is not False or not (
                is_index(a) and is_index(b) and a <= b < ds.episodes[n].length):
            raise ValueError(f"EP {n} 保留范围无效，起止帧均包含")
        if a == 0 and b == ds.episodes[n].length - 1:
            raise ValueError(f"EP {n} 未裁剪任何帧")
        edits[n] = (a, b)
    plan = [(ep, *edits.get(n, (0, ep.length - 1))) for n, ep in sorted(ds.episodes.items())
            if edits.get(n, ()) is not None]
    if not plan:
        raise ValueError("至少保留一条示教")
    return plan


def _tables(ds, plan):
    # Scan ordered rows once per physical shard, retaining only the current slice.
    selected = {ep.number: (i, a, b) for i, (ep, a, b) in enumerate(plan)}
    for path, episodes in ds.shards.items():
        if not any(e.number in selected for e in episodes):
            continue
        if path.resolve() != path:
            raise ValueError("数据文件路径有变动，请重新载入")
        with pq.ParquetFile(path, page_checksum_verification=True) as src:
            batches = iter(src.iter_batches(batch_size=4096))
            batch = None
            consumed = 0
            for ep in episodes:
                pieces = []
                if ep.number in selected:
                    i, a, b = selected[ep.number]
                else:
                    a, b = 0, -1
                pos = 0
                while pos < ep.length:
                    if batch is None or consumed == len(batch):
                        batch = next(batches, None)
                        consumed = 0
                        if batch is None:
                            raise ValueError(f"EP {ep.number} 数据行不足")
                    amount = min(len(batch) - consumed, ep.length - pos)
                    start, stop = max(pos, a), min(pos + amount, b + 1)
                    if stop > start:
                        pieces.append(batch.slice(consumed + start - pos, stop - start))
                    pos += amount
                    consumed += amount
                if pieces:
                    yield i, pa.Table.from_batches(pieces)


def _replace(table, key, values):
    index = table.schema.get_field_index(key)
    field = table.schema.field(index)
    return table.set_column(index, field, pa.array(values, type=field.type))


def _reindex(table, ep, first, number, offset):
    size = len(table)
    for key, values in (("index", range(ep.start + first, ep.start + first + size)),
                        ("episode_index", [ep.number] * size),
                        ("frame_index", range(first, first + size))):
        if key not in table.column_names or table[key].to_pylist() != list(values):
            raise ValueError(f"EP {ep.number} 的 {key} 不连续，无法可靠裁剪")
    table = _replace(table, "index", range(offset, offset + size))
    table = _replace(table, "episode_index", [number] * size)
    table = _replace(table, "frame_index", range(size))
    if first:
        times = table["timestamp"].to_pylist()
        if any(v is None for v in times):
            raise ValueError(f"EP {ep.number} 保留段缺少时间戳")
        table = _replace(table, "timestamp", [t - times[0] for t in times])
    return table


def _stats(table, features):
    result = {}
    for name in table.column_names:
        if name not in features or features[name]["dtype"] in ("string", "image", "video"):
            continue
        arr = np.asarray(table[name].to_pylist(), dtype="float64")
        if not np.isfinite(arr).all():
            raise ValueError(f"{name} 含非有限值，无法生成有效统计")
        if arr.ndim == 1:
            arr = arr[:, None]
        result[name] = {m: getattr(arr, m)(axis=0).tolist() for m in ("min", "max", "mean", "std")}
        result[name]["count"] = [len(arr)]
    return result


def _aggregate(stats):
    result = {}
    for k in stats[0]:
        columns = [s[k] for s in stats]
        weights = [c["count"][0] for c in columns]
        means = np.asarray([c["mean"] for c in columns])
        mean = np.average(means, axis=0, weights=weights)
        var = np.asarray([c["std"] for c in columns]) ** 2 + (means - mean) ** 2
        result[k] = {"min": np.min([c["min"] for c in columns], axis=0).tolist(),
                     "max": np.max([c["max"] for c in columns], axis=0).tolist(),
                     "mean": mean.tolist(), "std": np.sqrt(np.average(var, axis=0, weights=weights)).tolist(),
                     "count": [sum(weights)]}
    return result


def _splits(ds, kept):
    result = {}
    for name, interval in ds.info.get("splits", {}).items():
        if not isinstance(interval, str) or interval.count(":") != 1:
            raise ValueError("无法安全保留非标准数据划分")
        a, b = map(int, interval.split(":"))
        if not 0 <= a <= b <= len(ds.episodes):
            raise ValueError("数据划分超出示教范围")
        result[name] = f"{bisect_left(kept,a)}:{bisect_left(kept,b)}"
    return result or {"train": f"0:{len(kept)}"}


def _lines(path, rows):
    with path.open("x", encoding="utf8") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")


def _catalog(ds, root, info, episodes, stats):
    meta = root / "meta"
    meta.mkdir()
    if ds.legacy:
        _lines(meta / "tasks.jsonl", (dict(task_index=i, task=t) for i,t in sorted(ds.tasks.items())))
        _lines(meta / "episodes.jsonl", episodes)
        _lines(meta / "episodes_stats.jsonl", (dict(episode_index=i, stats=s) for i,s in enumerate(stats)))
    else:
        # Rebuild a pandas-compatible task index without adding a pandas dependency.
        tasks = pa.table({"task_index": sorted(ds.tasks), "task": [ds.tasks[k] for k in sorted(ds.tasks)]})
        index = {"index_columns": ["task"], "column_indexes": [], "columns": [
            {"name": k, "field_name": k, "pandas_type": pt, "numpy_type": nt, "metadata": None}
            for k, pt, nt in (("task_index","int64","int64"),("task","unicode","object"))],
            "creator": {"library": "pyarrow", "version": pa.__version__}}
        pq.write_table(tasks.replace_schema_metadata({"pandas": json.dumps(index)}), meta / "tasks.parquet")
        for row, s in zip(episodes, stats):
            row.update({f"stats/{k}/{m}": v for k, metrics in s.items() for m, v in metrics.items()})
        folder = meta / "episodes/chunk-000"
        folder.mkdir(parents=True)
        pq.write_table(pa.Table.from_pylist(episodes), folder / "file-000.parquet")
        (meta / "stats.json").write_text(json.dumps(_aggregate(stats), allow_nan=False), encoding="utf8")
    (meta / "info.json").write_text(json.dumps(info, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf8")


def _write(ds, plan, root, progress):
    for source in ds.sources:
        splits = source.info.get("splits")
        if splits and splits != {"train": f"0:{len(source.episodes)}"}:
            raise ValueError("批量副本仅支持无划分或全量 train 的数据集，请分别导出")
    task_by_name = {name: n for n, name in ds.tasks.items()}
    info = deepcopy(ds.info)
    size = info.get("chunks_size", 1000)
    if not is_index(size) or not size:
        raise ValueError("无效的 chunks_size")
    if any(not k or "/" in k or "\\" in k or k in (".", "..") for k in ds.cameras):
        raise ValueError("不能将该相机名用作输出路径")
    if any(spec["dtype"] == "image" for spec in info["features"].values()):
        raise ValueError("暂不支持裁剪内嵌图像，未生成副本")
    info.update(total_episodes=len(plan), chunks_size=size, splits=_splits(ds, [ep.number for ep,_,_ in plan]),
                data_path=DATA21 if ds.legacy else DATA, video_path=(VIDEO21 if ds.legacy else VIDEO)
                if ds.cameras else None)
    if ds.legacy:
        info.update(total_videos=len(plan)*len(ds.cameras), total_chunks=(len(plan)+size-1)//size)
    else:
        info.setdefault("data_files_size_in_mb", 100)
        info.setdefault("video_files_size_in_mb", 200)
    lengths = [b-a+1 for _,a,b in plan]
    offsets = np.cumsum([0]+lengths).tolist()
    info["total_frames"] = offsets[-1]
    episodes, stats = [None]*len(plan), [None]*len(plan)
    for done, (i, raw) in enumerate(_tables(ds, plan)):
        ep, first, last = plan[i]
        chunk, part = divmod(i, size)
        path = dict(episode_chunk=chunk, episode_index=i, chunk_index=chunk, file_index=part)
        if ds.sources:
            source, local = ds.origins[ep.number]
            table = _reindex(raw, source.episodes[local], first, i, offsets[i])
            original = table["task_index"].to_pylist()
            if not all(is_index(t) and t in source.tasks for t in original):
                raise ValueError(f"EP {ep.number} 任务索引不匹配")
            table = _replace(table, "task_index", [task_by_name[source.tasks[t]] for t in original])
        else:
            table = _reindex(raw, ep, first, i, offsets[i])
        target = root / info["data_path"].format(**path)
        target.parent.mkdir(parents=True, exist_ok=True)
        pq.write_table(table, target, compression="zstd", write_page_checksum=True)
        task_ids = list(dict.fromkeys(table["task_index"].to_pylist()))
        if not all(is_index(t) and t in ds.tasks and ds.tasks[t] in ep.tasks for t in task_ids):
            raise ValueError(f"EP {ep.number} 任务索引不匹配")
        labels = [ds.tasks[t] for t in task_ids]
        row = dict(episode_index=i, tasks=labels, length=len(table))
        if not ds.legacy:
            row.update({"data/chunk_index":chunk, "data/file_index":part,
                        "dataset_from_index":offsets[i], "dataset_to_index":offsets[i+1],
                        "meta/episodes/chunk_index":0, "meta/episodes/file_index":0})
        metrics = _stats(table, info["features"])
        for camera in ds.cameras:
            target = root / info["video_path"].format(video_key=camera, **path)
            metrics[camera] = write_clip(ds, ep, camera, first, last, target, info["features"][camera])
            if not ds.legacy:
                prefix = f"videos/{camera}/"
                row.update({prefix+"chunk_index":chunk, prefix+"file_index":part,
                            prefix+"from_timestamp":0., prefix+"to_timestamp":len(table)/info["fps"]})
        episodes[i], stats[i] = row, metrics
        progress(done+1, len(plan))
    _catalog(ds, root, info, episodes, stats)
    return offsets[-1]


def export_dataset(ds, identity, output, changes, progress=lambda done, total: None):
    if fingerprint(ds) != identity:
        raise ValueError("数据集已变化，请重新打开后再编辑")
    if ds.metadata.skipped - {"unreadable data shards"} or any(
        k not in ("VID002", "FILE002") for k in ds.metadata.counts
    ):
        raise ValueError("元数据不完整，请先检查源数据")
    plan = _plan(ds, changes)
    dest = Path(output).expanduser()
    if not str(output).strip() or dest.is_symlink() or dest.exists():
        raise ValueError("请选择尚不存在的新目录，不会覆盖已有文件")
    dest = dest.resolve()
    if dest.is_relative_to(ds.root) or any((p/"meta/info.json").exists() for p in dest.parents):
        raise ValueError("请将副本保存在所有数据集之外")
    if not dest.parent.is_dir():
        raise ValueError("请先选择已存在的父目录")
    with TemporaryDirectory(dir=dest.parent, prefix=".robolens-") as tmp:
        root = Path(tmp) / "dataset"
        root.mkdir(mode=0o700)
        count = _write(ds, plan, root, progress)
        result = check(open_dataset(root))
        if result.total or result.skipped or result.rows_read != count:
            raise ValueError("副本结构或索引校验失败，已取消导出")
        if fingerprint(ds) != identity:
            raise ValueError("处理期间源数据发生变化，已取消导出")
        if dest.exists() or dest.is_symlink():
            raise ValueError("目标已存在，已取消导出")
        root.rename(dest)
    return {"path": str(dest), "episodes": len(plan), "frames": count}
