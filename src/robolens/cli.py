"""Thin terminal interface shared by the console script and python -m robolens."""

from __future__ import annotations

import argparse
import json
import sys
from importlib.metadata import version
from pathlib import Path

from .analysis import Config, analyze
from .checks import check
from .models import Report
from .quality import scan_video
from .reports import FORMATS, render
from .reviews import fingerprint, reviews
from .reader import Dataset, InputError, SIGNALS, open_dataset


def _overview(ds: Dataset) -> None:
    info = ds.info
    partial = ds.metadata.skipped
    print(f"LeRobot {info['codebase_version']} | Robot: {info.get('robot_type') or 'unknown'}"
          f" | FPS: {info['fps']}")
    print(f"{'Counts':<12}{'Declared':>12}{'Observed':>16}")
    for key, count, incomplete in (
        ("tasks", len(ds.tasks), "tasks" in partial),
        ("episodes", len(ds.episodes), "episodes" in partial),
        ("frames", sum(ds.row_counts.values()), "episodes" in partial or len(ds.shards) != len(ds.row_counts)),
    ):
        observed = f"{count} (partial)" if incomplete else str(count)
        print(f"{key:<12}{info['total_' + key]:>12}{observed:>16}")
    print(f"Nominal duration (declared): {info['total_frames'] / info['fps']:.3f} s")
    print(f"Referenced data shards: {len(ds.shards)}")
    print(f"Video cameras ({len(ds.cameras)}): {', '.join(ds.cameras) or 'none'}")
    for key in SIGNALS:
        source = ds.source_name(key)
        label = key if key == source else f"{key} (from {source})"
        print(f"{label} shape: {info['features'].get(source, {}).get('shape', 'unknown')}")
    for i, (task_id, label) in enumerate(sorted(ds.tasks.items())):
        if i == 5:
            print(f"... {len(ds.tasks) - i} more tasks")
            break
        print(f"Task {task_id}: {label!r}")


def _summary(report: Report, additional: int = 0, video: bool = False) -> None:
    print(f"Confirmed errors: {report.total + additional}")
    for item in report.examples:
        print(f"[{item.severity} {item.rule}] {item.location} | {item.detail} | {item.suggestion}")
    if report.total > len(report.examples):
        print("Up to 8 examples per rule. Counts:", dict(report.counts))
    if report.skipped:
        print("PARTIAL | Unchecked:", ", ".join(sorted(report.skipped)))
    if not video:
        print("Video: references only, not decoded. No hardware drop-rate estimate.")


def _analysis(ds: Dataset, args) -> tuple[Report, int, bool]:
    settings = json.loads(Path(args.config).read_text(encoding="utf-8")) if args.config else {}
    if not isinstance(settings, dict):
        raise ValueError("Expected a JSON object for --config")
    try:
        config = Config(**settings)
    except TypeError as exc:
        raise ValueError(f"Invalid configuration: {exc}") from exc
    result = analyze(ds, config)
    data = result.to_dict()
    data["robolens_version"] = version("robolens")
    data["name"] = ds.root.name
    if args.video:
        scan_video(ds, data)
    if args.reviews:
        data["reviews"] = reviews(ds, fingerprint(ds))
    summary = data["summary"]
    if args.output:
        payload = render(data, args.format)
        if args.output == "-":
            print(payload.rstrip("\r\n"))
        else:
            target = Path(args.output).expanduser()
            if target.is_symlink() or target.resolve().is_relative_to(ds.root):
                raise ValueError("Choose a new non-symlink report outside the dataset")
            target = target.resolve()
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("x", encoding="utf-8", newline="") as stream:
                stream.write(payload.rstrip("\r\n") + "\n")
            print(f"{args.format.upper()} report: {target}")
    if args.output != "-":
        print(f"Read {result.integrity.rows_read} rows | {len(result.episodes)} episode results")
        print("Clock patterns:", summary["clock_patterns"])
        print(f"Timing errors: {summary['timing_errors']} | Review events: {summary['review_events']}"
              f" | Episodes with events: {summary['episodes_with_events']}")
        print("Event counts:", summary["event_counts"])
        if args.video:
            coverage = data["coverage"]["video"]
            print(f"Video: {coverage['checked']}/{coverage['windows']} windows checked, "
                  f"{coverage['matched_frames']} matched frames, {summary['video_errors']} errors. "
                  "No hardware drop-rate estimate.")
        shown = 0
        for item in result.episodes:
            for event in item["events"]:
                if shown >= 8:
                    break
                channel = "" if event["channel"] is None else f" action[{event['channel']}]"
                if "camera" in event:
                    channel = " " + event["camera"]
                print(f"[{event['severity']} {event['rule']}] episode={item['episode_index']}"
                      f" frames={event['start_frame']}..{event['end_frame']}{channel} {event['evidence']}")
                shown += 1
        if any(item["unchecked"] for item in result.episodes):
            print("Some episode checks skipped. See episodes[].unchecked in JSON.")
        print("Nominal time only. Use --output FILE for all events and per-channel metrics.")
    skipped = data["coverage"]["unchecked"] or any(
        not reason.endswith(" named gripper") for ep in result.episodes for reason in ep["unchecked"]
    )
    strict_failed = args.strict and bool(summary["review_events"] or skipped)
    if strict_failed:
        print("Strict check failed: review events or incomplete checks.", file=sys.stderr)
    return result.integrity, summary["timing_errors"] + summary.get("video_errors", 0), strict_failed


def main(argv: list[str] | None = None) -> int:
    # Windows pipes and redirected files otherwise use the legacy ANSI code page.
    if sys.platform == "win32":
        for stream in (sys.stdout, sys.stderr):
            if hasattr(stream, "reconfigure") and not stream.isatty():
                stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(
        prog="robolens",
        description="Local LeRobot v2.1 and v3.0 integrity tools",
        epilog="RoboLens, developed by 董昱棋. RoboLens Attribution License 1.0.",
    )
    parser.add_argument("--version", action="version", version=f"RoboLens {version('robolens')}")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, description in (("inspect", "Read metadata and Parquet footers"),
                              ("check", "Also scan frame indices and numeric signals")):
        commands.add_parser(name, help=description).add_argument("directory")
    analysis = commands.add_parser("analyze", help="Check structure, timing and raw action trajectories")
    analysis.add_argument("directory")
    analysis.add_argument("--config", help="JSON file with threshold overrides")
    analysis.add_argument("--video", action="store_true", help="Decode and check referenced MP4 windows")
    analysis.add_argument("--strict", action="store_true",
                          help="Also fail on REVIEW or incomplete checks within the selected scope")
    analysis.add_argument("--reviews", action="store_true", help="Include local manual decisions")
    analysis.add_argument("--format", choices=FORMATS, default="json", help="selection exports a review CSV")
    analysis.add_argument("-o", "--output", help="New report path outside dataset, or - for stdout")
    demo = commands.add_parser("demo", help="Generate a new synthetic dataset with labelled anomalies")
    demo.add_argument("directory", type=Path, help="New folder outside all source datasets")
    demo.add_argument("--no-video", action="store_true", help="Use only the core dependencies")
    ui = commands.add_parser("ui", help="Start the local Web dashboard on 127.0.0.1")
    ui.add_argument("directory", nargs="?", help="Optional dataset to open at startup")
    ui.add_argument("--port", type=int, default=8765)
    args = parser.parse_args(argv)
    if args.command == "analyze" and args.format != "json" and not args.output:
        parser.error("--format requires --output FILE or --output -")
    if args.command == "demo":
        from .demo import create, generate, new_demo_path
        try:
            root = new_demo_path(args.directory)
            if args.no_video:
                generate(root, timing=True)
            else:
                create(root)
            print(f"Synthetic demo created at {root}")
            print("Intentional errors are included. Expect exit code 1 from analyze.")
        except (ValueError, OSError, RuntimeError, ImportError) as exc:
            print(f"Demo error: {exc}", file=sys.stderr)
            return 2
        return 0
    if args.command == "ui":
        try:
            from .web import serve
            serve(args.directory, args.port)
        except ImportError as exc:
            print(f"{exc}. Install Web dependencies with: python -m pip install '.[web]'", file=sys.stderr)
            return 2
        except (ValueError, OSError) as exc:
            print(f"Web error: {exc}", file=sys.stderr)
            return 2
        return 0
    strict_failed = False
    timing_errors = 0
    try:
        ds = open_dataset(args.directory)
    except (InputError, OSError, RuntimeError, OverflowError) as exc:
        print(f"Input error: {exc}", file=sys.stderr)
        return 2
    if args.command == "inspect":
        _overview(ds)
        print("Scope: metadata, references and Parquet row counts only.")
        report = ds.metadata
    elif args.command == "analyze":
        try:
            report, timing_errors, strict_failed = _analysis(ds, args)
        except (OSError, ValueError, RuntimeError, OverflowError) as exc:
            print(f"Analysis error: {exc}", file=sys.stderr)
            return 2
    else:
        report = check(ds)
        print("Scope: metadata, references, frame indices, tasks, timestamp finiteness and declared signals.")
        print(f"Read {report.rows_read} rows, completed {report.shards_read}/{len(ds.shards)} data shards.")
        print("Signals:", ", ".join(ds.source_name(k) for k in ds.signals) or "none declared")
    if getattr(args, "output", None) != "-":
        _summary(report, timing_errors, getattr(args, "video", False))
    if report.skipped and not ds.row_counts and ("episodes" in report.skipped or ds.shards):
        return 2
    if args.command != "inspect" and ds.shards and not report.rows_read and report.skipped:
        return 2
    return int(bool(report.total or timing_errors or strict_failed))
