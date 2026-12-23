"""Measure each dataset in a fresh Linux process. Emit machine-readable JSON."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path


def measure(root: Path):
    import resource
    from time import perf_counter
    from robolens import analyze, open_dataset
    from robolens.quality import scan_video

    start = perf_counter()
    ds = open_dataset(root)
    report = analyze(ds).to_dict()
    base = perf_counter()
    scan_video(ds, report)
    end = perf_counter()
    video = report["coverage"]["video"]
    return dict(name=root.name, episodes=len(ds.episodes), rows=report["coverage"]["rows_read"],
                matched=video["matched_frames"], windows=video["windows"], checked=video["checked"],
                errors=report["summary"]["total_errors"], reviews=report["summary"]["review_events"],
                base_s=round(base-start, 3), video_s=round(end-base, 3),
                peak_mib=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="A dataset or parent directory of datasets")
    parser.add_argument("--single", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if not sys.platform.startswith("linux"):
        parser.error("Peak RSS measurement requires Linux")
    if args.single:
        print(json.dumps(measure(args.root)))
        return
    roots = ([args.root] if (args.root / "meta/info.json").is_file()
             else sorted(p.parents[1] for p in args.root.glob("*/meta/info.json")))
    if not roots:
        parser.error("No local datasets found")
    results = []
    for root in roots:
        row = subprocess.check_output([sys.executable, __file__, str(root), "--single"], text=True)
        print(row.strip(), file=sys.stderr, flush=True)
        results.append(json.loads(row))
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
