"""Discover local catalogs and join compatible runs in memory, never on disk."""
from __future__ import annotations

import json
import os
import re
from dataclasses import replace
from pathlib import Path, PureWindowsPath

from .reader import INFO, READ_ERRORS, Dataset, InputError, _read_info, open_dataset

MAX_DATASETS = 1000
MAX_DIRECTORIES = 20000


def _schema(info):
    # The dashboard and video decoder share one clock and one feature layout.
    return (info["codebase_version"], info["fps"], info.get("robot_type"),
            json.dumps(info["features"], sort_keys=True))


def discover(root: Path) -> dict:
    """Read info.json only. Stop at dataset boundaries, including broken catalogs."""
    items, skipped, schemas = [], [], {}
    stack = [root]
    visited = 0
    while stack:
        directory = stack.pop()
        visited += 1
        if visited > MAX_DIRECTORIES or len(items) + len(skipped) >= MAX_DATASETS:
            raise InputError("扫描范围过大，请选择更具体的上级目录")
        relative = directory.relative_to(root).as_posix()
        try:
            if directory.resolve() != directory:
                continue
            meta = directory / "meta"
            info_path = directory / INFO
            if not meta.is_symlink() and (info_path.is_symlink() or info_path.is_file()):
                if info_path.is_symlink():
                    raise InputError("跳过元数据符号链接")
                info = _read_info(directory)
                if not info["total_episodes"]:
                    raise InputError("空数据集")
                schema = schemas.setdefault(_schema(info), len(schemas))
                match = re.search(r"(?:^|/)(\d{4})[-_]?(\d{2})[-_]?(\d{2})(?!\d)", relative)
                items.append({"path": relative, "episodes": info["total_episodes"],
                              "frames": info["total_frames"], "schema": schema,
                              "date": "-".join(match.groups()) if match else "",
                              "version": info["codebase_version"], "fps": info["fps"],
                              "robot": info.get("robot_type")})
                continue
            with os.scandir(directory) as children:
                for entry in children:
                    if not entry.name.startswith(".") and entry.is_dir(follow_symlinks=False):
                        stack.append(Path(entry.path))
        except (*READ_ERRORS, RuntimeError) as exc:
            skipped.append({"path": relative, "reason": str(exc)})
    if not items and not skipped:
        raise InputError("未找到 LeRobot 数据集，请确认目录中有 meta/info.json")
    return {"path": str(root), "candidates": sorted(items, key=lambda x: x["path"]),
            "skipped": sorted(skipped, key=lambda x: x["path"])}


def open_batch(root: Path, paths: list[str]) -> Dataset:
    """Give each episode a stable session ID, retaining local file offsets and IDs."""
    if not 1 <= len(paths) <= MAX_DATASETS or len(set(map(Path, paths))) != len(paths):
        raise InputError("请选择 1 到 1000 个不重复的数据集")
    sources = []
    for name in sorted(paths):
        sub = Path(name)
        path = root / sub
        if (not sub.parts or sub.anchor or PureWindowsPath(name).anchor or sub.as_posix() != name
                or any(part.startswith(".") for part in sub.parts)
                or not path.is_relative_to(root) or path.resolve() != path
                or (path / INFO).resolve() != path / INFO):
            raise InputError(f"无效的子目录 · {name}")
        try:
            source = open_dataset(path)
            if not source.episodes or len(source.episodes) != source.info["total_episodes"]:
                raise InputError("示教目录为空或数量不符，请单独检查该数据集")
            if sources and _schema(source.info) != _schema(sources[0].info):
                raise InputError("格式、帧率、机器人或特征不一致，请分批打开")
        except (*READ_ERRORS, RuntimeError) as exc:
            raise InputError(f"{name} · {exc}") from exc
        sources.append(source)

    first = sources[0]
    info = dict(first.info)
    ds = Dataset(root, info, first.cameras, sources=tuple(sources))
    task_ids = {}
    for source in sources:
        for label in source.tasks.values():
            task_ids.setdefault(label, len(task_ids))
        for local, episode in sorted(source.episodes.items()):
            number = len(ds.episodes)
            ds.origins[number] = (source, local)
            ds.episodes[number] = replace(episode, number=number)
        if ds.shards.keys() & source.shards.keys():
            raise InputError("多个数据集引用同一分片，请检查所选目录")
        ds.row_counts.update(source.row_counts)
        ds.metadata.counts.update(source.metadata.counts)
        ds.metadata.skipped.update(source.metadata.skipped)
    for ep in ds.episodes.values():
        ds.shards.setdefault(ep.path, []).append(ep)
    for episodes in ds.shards.values():
        episodes.sort(key=lambda ep: ep.start)
    ds.tasks = {i: label for label, i in task_ids.items()}
    info.update(total_tasks=len(ds.tasks), total_episodes=len(ds.episodes),
                total_frames=sum(s.info["total_frames"] for s in sources),
                splits={"train": f"0:{len(ds.episodes)}"})
    return ds
