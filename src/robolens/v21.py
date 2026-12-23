"""Read per-episode v2.1 catalogs. Never create converted files or scan unrelated runs."""
from __future__ import annotations

import json
import math
from collections.abc import Iterator
from pathlib import Path

from .models import Report

TASKS = "meta/tasks.jsonl"
EPISODES = "meta/episodes.jsonl"


def rows(path: Path, scope: str, report: Report) -> Iterator[tuple[int, dict]]:
    """Return source line numbers and valid objects, flagging incomplete catalogs."""
    try:
        with path.open("rb") as stream:
            for line, raw in enumerate(stream, 1):
                if not raw.strip():
                    continue
                try:
                    row = json.loads(raw.decode("utf-8-sig"))
                    if not isinstance(row, dict):
                        raise ValueError("expected a JSON object")
                except (ValueError, RecursionError) as exc:
                    report.error("FILE001", f"meta/{path.name} line={line}", str(exc),
                                 "Restore the JSONL metadata record")
                    report.skipped.add(scope)
                    continue
                yield line, row
    except OSError as exc:
        report.error("FILE001", f"meta/{path.name}", str(exc), "Restore the JSONL metadata file")
        report.skipped.add(scope)


def episodes(path: Path, info: dict, cameras: tuple[str, ...], report: Report):
    # Keep only the small catalog. Physical file order need not match episode order.
    catalog = {}
    for line, row in rows(path, "episodes", report):
        n, length = row.get("episode_index"), row.get("length")
        where = f"{EPISODES} line={line}"
        if type(n) is not int or not 0 <= n < 2**63 or n in catalog:
            report.error("EP001", where, f"invalid or duplicate episode_index={n!r}",
                         "Check episode IDs")
            report.skipped.add("episodes")
            continue
        if type(length) is not int or not 0 < length < 2**63 or not math.isfinite(length / info["fps"]):
            report.error("EP002", f"{where} episode={n}", f"invalid length={length!r}",
                         "Check episode length")
            report.skipped.add("episodes")
            continue
        catalog[n] = line, length, row.get("tasks")

    offset = 0
    for expected, n in enumerate(sorted(catalog)):
        if n != expected:
            # No dataset_from_index in v2.1. Don't invent offsets after a missing row.
            report.error("EP003", EPISODES, f"missing episode={expected} before episode={n}",
                         "Restore earlier episode lengths to recover global indices")
            report.skipped.add("episodes")
            break
        line, length, tasks = catalog[n]
        chunk = n // info["chunks_size"]
        row = {"episode_index": n, "length": length, "tasks": tasks,
               "dataset_from_index": offset, "dataset_to_index": offset + length,
               "data/chunk_index": chunk, "data/file_index": n}
        for camera in cameras:
            prefix = f"videos/{camera}/"
            row.update({prefix + "chunk_index": chunk, prefix + "file_index": n,
                        prefix + "from_timestamp": 0.0, prefix + "to_timestamp": length / info["fps"]})
        yield line, row
        offset += length
