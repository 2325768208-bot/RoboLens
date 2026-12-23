"""Offline, opt-in regression check for the pinned public snapshots. No downloads."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from robolens import Config, analyze, open_dataset
from robolens.analysis import analyze_episode

CATALOG = Path(__file__).resolve().parents[1] / "docs/public_samples.json"


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def inject(ds):
    """Mutate a fresh list of Python values only. Never open an input file for writing."""
    rows = list(ds.frames(0))
    i = len(rows) // 2
    peak = 100 * max(1.0, max(abs(r["action"][0]) for r in rows))
    rows[i]["timestamp"] = rows[i - 1]["timestamp"]
    rows[i]["action"][0] += peak
    result = analyze_episode(ds, ds.episodes[0], rows, Config())
    detections = {(e["rule"], e["channel"]) for e in result["events"]
                  if e["start_frame"] <= i <= e["end_frame"]}
    if not {("TIME001", None), ("MOVE001", 0)} <= detections:
        raise ValueError(f"missed controlled anomaly in episode 0 at {i}")


def verify(folder: Path, entry: dict):
    for name, expected in entry["sha256"].items():
        if digest(folder / name) != expected:
            raise ValueError(f"snapshot mismatch: {name}")
    ds = open_dataset(folder)
    report = analyze(ds).to_dict()
    d = report["dataset"]
    if (report["integrity"]["errors"] or report["summary"]["timing_errors"]
            or report["coverage"]["unchecked"]
            or len(report["episodes"]) != entry["episodes"]
            or report["coverage"]["rows_read"] != entry["frames"]
            or d["fps"] != entry["fps"] or d["shapes"].get("action") != entry["action"]
            or d["shapes"].get("observation.state") != entry["state"]
            or any(not ep["channels"] for ep in report["episodes"])):
        raise ValueError("coverage or structural baseline changed")
    inject(ds)
    return report["summary"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, nargs="?", default=Path("work/public"))
    args = parser.parse_args()
    failures = 0
    for repo, entry in json.loads(CATALOG.read_text()).items():
        folder = args.root / repo.split("/")[1]
        try:
            summary = verify(folder, entry)
        except (ValueError, OSError) as exc:
            failures += 1
            print(f"FAIL {repo}: {exc}")
        else:
            print(f"PASS {repo} | {entry['frames']} frames | injected 2/2 | "
                  f"original review events {summary['review_events']}")
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
