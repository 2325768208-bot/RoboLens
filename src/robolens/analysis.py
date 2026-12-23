"""Per-episode review signals. Units are raw feature units and nominal seconds."""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from statistics import median

from .checks import check
from .models import Episode, Report
from .reader import Dataset, finite, is_index


@dataclass(frozen=True)
class Config:
    interval_tolerance: float = 0.20
    grid_tolerance_s: float = 0.0001
    short_s: float = 0.25
    idle_s: float = 1.0
    tail_idle_s: float = 2.0
    duration_pct: float = 20.0
    idle_abs: float = 1e-6
    idle_fraction: float = 0.005
    spike_mad: float = 8.0
    spike_fraction: float = 0.25
    spike_abs: float = 1e-6
    active_step_factor: float = 4.0
    include_gripper_spikes: bool = False
    min_steps: int = 8
    head_idle_s: float = 2.0

    def __post_init__(self):
        for key, value in asdict(self).items():
            if key == "include_gripper_spikes":
                if type(value) is not bool:
                    raise ValueError(f"{key} must be true or false")
                continue
            if not finite(value) or not 0 <= value <= 1e30:
                raise ValueError(f"{key} must be a finite nonnegative number <= 1e30")
        for key in ("interval_tolerance", "idle_fraction", "spike_fraction"):
            if getattr(self, key) > 1:
                raise ValueError(f"{key} must be between 0 and 1")
        if type(self.min_steps) is not int or self.min_steps < 3:
            raise ValueError("min_steps must be an integer >= 3")
        for key in ("head_idle_s", "idle_s", "tail_idle_s", "duration_pct", "spike_mad"):
            if not getattr(self, key):
                raise ValueError(f"{key} must be positive")



@dataclass
class Analysis:
    integrity: Report
    config: Config
    dataset: dict
    episodes: list[dict]

    def to_dict(self) -> dict:
        r = self.integrity
        events = [event for ep in self.episodes for event in ep["events"]]
        return {
            "schema_version": 1, "dataset": self.dataset, "config": asdict(self.config),
            "coverage": {"shards_read": r.shards_read, "rows_read": r.rows_read,
                         "unchecked": sorted(r.skipped), "video_decoded": False,
                         "hardware_drop_rate": None, "episode_results": len(self.episodes)},
            "integrity": {"errors": r.total, "counts": dict(r.counts),
                          "examples": [asdict(item) for item in r.examples],
                          "examples_per_rule_limit": 8},
            "summary": {
                "total_errors": r.total + sum(e["severity"] == "ERROR" for e in events),
                "timing_errors": sum(e["severity"] == "ERROR" for e in events),
                "review_events": sum(e["severity"] == "REVIEW" for e in events),
                "episodes_with_events": sum(bool(ep["events"]) for ep in self.episodes),
                "event_counts": dict(Counter(e["rule"] for e in events)),
                "clock_patterns": dict(Counter(ep["clock"] for ep in self.episodes)),
            },
            "episodes": self.episodes,
        }


def _event(result, rule, start, end, evidence, advice, *, channel=None, severity="REVIEW"):
    # All frame endpoints are inclusive. Never substitute nominal time for missing timestamps.
    times = result["_times"]
    result["events"].append({
        "rule": rule, "severity": severity, "start_frame": start, "end_frame": end,
        "start_time_s": times[start], "end_time_s": times[end], "channel": channel,
        "evidence": evidence, "suggestion": advice,
    })


def _timing(result, fps, cfg):
    times = result["_times"]
    step = 1 / fps
    if None in times:
        result["unchecked"].append("incomplete timestamps")
    elif len(times) >= 2:
        grid = all(abs(t - i / fps) <= cfg.grid_tolerance_s for i, t in enumerate(times))
        result["clock"] = "matches_nominal_grid" if grid else "off_nominal_grid"
    else:
        result["unchecked"].append("too few timestamps for interval checks")
    for i, (left, right) in enumerate(zip(times, times[1:])):
        if left is None or right is None:
            continue
        dt = right - left
        evidence = {"interval_s": dt, "expected_s": step}
        if dt <= 0:
            _event(result, "TIME001" if dt == 0 else "TIME002", i, i + 1, evidence,
                   "Verify duplicate or reversed timestamps in the source table", severity="ERROR")
        elif abs(dt - step) > step * cfg.interval_tolerance + cfg.grid_tolerance_s:
            _event(result, "TIME003", i, i + 1, evidence,
                   "Review interval and declared FPS; capture timing is unknown")


def _q(sorted_values, fraction):
    return sorted_values[round(fraction * (len(sorted_values) - 1))]


def _channel(result, values, fps, cfg, channel, name):
    ordered = sorted(values)
    span = _q(ordered, 0.95) - _q(ordered, 0.05)
    metrics = {"channel": channel, "name": name, "span_p90": span,
               "idle_limit": max(cfg.idle_abs, cfg.idle_fraction * span)}
    diff = values
    for order, metric in enumerate(("speed", "acceleration", "jerk"), 1):
        diff = [b - a for a, b in zip(diff, diff[1:])]
        absolute = sorted(map(abs, diff))
        metrics[f"nominal_abs_{metric}_p95"] = _q(absolute, 0.95) * fps**order if diff else None
        if order != 1 or len(diff) < cfg.min_steps:
            continue
        if name and "gripper" in name.lower() and not cfg.include_gripper_spikes:
            result["unchecked"].append(f"spikes: action[{channel}] named gripper")
            continue
        center = median(absolute)
        mad = median(abs(x - center) for x in absolute)
        active = [d for d in absolute if d > cfg.spike_abs]
        # A quantized channel can have both median and MAD equal to zero.
        # Require enough active steps to avoid learning a threshold from one spike.
        floor = cfg.active_step_factor * median(active) if len(active) >= cfg.min_steps else 0
        limit = max(cfg.spike_abs, cfg.spike_fraction * span, 3 * center,
                    center + cfg.spike_mad * 1.4826 * mad, floor)
        metrics["spike_limit"] = limit
        # Merge consecutive crossings on the same channel into one review span.
        start = None
        peak = 0.0
        for i, delta in enumerate(diff + [0.0]):
            if abs(delta) > limit:
                if start is None:
                    start = i
                peak = max(peak, abs(delta))
            elif start is not None:
                _event(result, "MOVE001", start, i, {"peak_abs_delta": peak, "limit": limit},
                       "Check the raw command and task context",
                       channel=channel)
                start, peak = None, 0.0
    return metrics


def _pauses(result, vectors, fps, cfg):
    # Require the entire run to stay in a narrow band. Small steps alone can be slow motion.
    limits = [m["idle_limit"] for m in result["channels"]]
    start = 0
    low, high = list(vectors[0]), list(vectors[0])
    for i in range(1, len(vectors) + 1):
        if i < len(vectors):
            for k, x in enumerate(vectors[i]):
                low[k], high[k] = min(low[k], x), max(high[k], x)
            if all(hi - lo <= tol for lo, hi, tol in zip(low, high, limits)):
                continue
        duration = (i - 1 - start) / fps
        if start == 0 and i == len(vectors):
            position, minimum = "whole", cfg.idle_s
        elif start == 0:
            position, minimum = "leading", cfg.head_idle_s
        elif i == len(vectors):
            position, minimum = "trailing", cfg.tail_idle_s
            # Keep the manual trim shortcut for shorter holds, independent of mid-task settings.
            if duration >= min(1.0, minimum):
                result["trailing_hold"] = {"start": start, "span_s": duration}
        else:
            position, minimum = "middle", cfg.idle_s
        if duration >= minimum:
            _event(result, "IDLE001", start, i - 1,
                   {"position": position, "nominal_span_s": duration, "minimum_s": minimum},
                   "Check whether near-constant commands are intentional for this task")
        if i < len(vectors):
            start = i
            low, high = list(vectors[i]), list(vectors[i])


def analyze_episode(ds: Dataset, ep: Episode, rows: list[dict], cfg: Config) -> dict:
    """Analyze one complete ordered episode in memory, without modifying its rows."""
    fps = ds.info["fps"]
    result = {"episode_index": ep.number, "file": ep.path.relative_to(ds.root).as_posix(),
              "frames": len(rows), "nominal_duration_s": len(rows) / fps, "clock": "unknown",
              "events": [], "channels": [], "unchecked": []}
    if (len(rows) != ep.length or ep.stop - ep.start != ep.length or not rows or
            any(not is_index(row.get("frame_index")) or row["frame_index"] != i
                or not is_index(row.get("index")) or row["index"] != ep.start + i
                for i, row in enumerate(rows))):
        result["unchecked"].append("unreliable row boundaries; episode analysis skipped")
        return result

    result["_times"] = [t if finite(t) and abs(t) <= 1e100 else None
                        for t in (row.get("timestamp") for row in rows)]
    _timing(result, fps, cfg)
    if len(rows) / fps < cfg.short_s:
        _event(result, "SHORT001", 0, len(rows) - 1,
               {"nominal_duration_s": len(rows) / fps, "minimum_s": cfg.short_s},
               "Review the short recording and task duration")

    action_spec = ds.info["features"].get(ds.source_name("action"), {})
    shape = action_spec.get("shape", [])
    vectors = []
    if len(shape) == 1:
        for row in rows:
            v = row.get("action")
            if shape == [1] and finite(v):
                v = [v]
            if not isinstance(v, list) or len(v) != shape[0] or not all(
                    finite(x) and abs(x) <= 1e100 for x in v):
                break
            vectors.append(v)
    if len(vectors) != len(rows):
        result["unchecked"].append("motion: missing, non-vector or invalid action")
    else:
        if len(rows) - 1 < cfg.min_steps:
            result["unchecked"].append("spikes: too few steps")
        names = action_spec.get("names")
        if isinstance(names, dict):
            names = names.get("motors")
        if not isinstance(names, list) or len(names) != shape[0] or not all(isinstance(n, str) for n in names):
            names = [None] * shape[0]
        result["channels"] = [_channel(result, values, fps, cfg, k, names[k])
                              for k, values in enumerate(zip(*vectors))]
        _pauses(result, vectors, fps, cfg)
    times = result.pop("_times")
    result["time_bounds_s"] = [times[0], times[-1]]
    result["events"].sort(key=lambda e: (e["start_frame"], e["rule"]))
    return result


def _compare_durations(ds, results, cfg):
    """Compare only intact, single-task episodes with the exact same task label."""
    groups = defaultdict(list)
    for n, result in results.items():
        tasks = ds.episodes[n].tasks
        if len(tasks) == 1 and tasks[0] and "time_bounds_s" in result:
            groups[tasks[0]].append(result)
    for group in groups.values():
        if len(group) < 3:
            continue
        middle = median(ep["frames"] for ep in group)
        for ep in group:
            pct = (ep["frames"] - middle) * 100 / middle
            ep["duration_compare"] = {"median_s": middle / ds.info["fps"], "count": len(group),
                                      "pct": pct}
            _classify_duration(ep, cfg.duration_pct)


def _classify_duration(ep, threshold):
    comparison = ep["duration_compare"]
    pct = comparison["pct"]
    direction = "long" if pct > threshold else "short" if pct < -threshold else None
    comparison["direction"] = direction
    if direction is None:
        return
    ep["events"].insert(0, {
        "rule": "DUR001", "severity": "REVIEW", "channel": None,
        "start_frame": 0, "end_frame": ep["frames"] - 1,
        "start_time_s": ep["time_bounds_s"][0], "end_time_s": ep["time_bounds_s"][1],
        "evidence": {**ep["duration_compare"], "duration_s": ep["nominal_duration_s"],
                     "threshold_pct": threshold},
        "suggestion": "核对同任务时长和操作过程，确认是否有等待、漏录或多余片段。",
    })


def with_duration_threshold(report, threshold):
    """Reclassify only previously eligible episodes. Published snapshots are immutable."""
    if threshold == report["config"]["duration_pct"]:
        return report
    config = {**report["config"], "duration_pct": threshold}
    Config(**config)
    episodes = []
    for original in report["episodes"]:
        if "duration_compare" not in original:
            episodes.append(original)
            continue
        ep = {**original, "duration_compare": dict(original["duration_compare"]),
              "events": [e for e in original["events"] if e["rule"] != "DUR001"]}
        _classify_duration(ep, threshold)
        episodes.append(ep)
    counts = Counter(e["rule"] for ep in episodes for e in ep["events"])
    summary = {**report["summary"], "event_counts": dict(counts),
               "episodes_with_events": sum(bool(ep["events"]) for ep in episodes),
               "review_events": sum(e["severity"] == "REVIEW" for ep in episodes for e in ep["events"])}
    return {**report, "config": config, "episodes": episodes, "summary": summary}


def analyze(ds: Dataset, config: Config | None = None, batch_size: int = 4096) -> Analysis:
    """Use the integrity scanner's projected batches. Retain at most one episode of frames."""
    cfg = config or Config()
    results = {}
    current = None
    rows = []

    def flush():
        if current is None:
            return
        if current.number in results:
            results[current.number] = analyze_episode(ds, current, [], cfg)
        else:
            results[current.number] = analyze_episode(ds, current, rows, cfg)
        rows.clear()

    def visit(ep, row):
        nonlocal current
        if ep is not current:
            flush()
            current = ep
        rows.append(row)

    report = check(ds, batch_size, on_frame=visit)
    flush()
    for number, ep in ds.episodes.items():
        if number not in results:
            results[number] = analyze_episode(ds, ep, [], cfg)
    if not ({"episodes", "tasks"} & report.skipped) and not any(
        rule.startswith("TASK") or rule == "EP003" for rule in report.counts
    ):
        _compare_durations(ds, results, cfg)
    metadata = {k: ds.info.get(k) for k in ("codebase_version", "robot_type", "fps",
                                            "total_frames", "total_episodes", "total_tasks")}
    metadata["cameras"] = list(ds.cameras)
    metadata["shards"] = len(ds.shards)
    sources = {key: ds.source_name(key) for key in ds.signals}
    metadata["signal_sources"] = sources
    metadata["shapes"] = {key: ds.info["features"][col]["shape"] for key, col in sources.items()}
    for number, (source, local) in ds.origins.items():
        results[number]["source"] = source.root.relative_to(ds.root).as_posix()
        results[number]["source_episode"] = local
    return Analysis(report, cfg, metadata, [results[i] for i in sorted(results)])
