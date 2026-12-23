"""Optional, sequential MP4 scan. Each file is decoded once, not once per episode."""
from __future__ import annotations

import math
from array import array
from bisect import bisect_right
from collections import Counter, defaultdict

from .video import DECODE_ERRORS, EPS_FRAMES, dependencies, depth_camera, movie, position

RULES = {
    "VID003": "检查 MP4 文件与本机解码器，重新获取完整分片。",
    "VID004": "核对相机时间窗、帧数与标称帧率，检查缺失或重复的画面。",
    "VID005": "检查视频 PTS 和标称时间网格的偏差，核对可变帧率或编码延迟。",
    "VID006": "对照其他相机与动作，区分画面冻结和有意静止。",
    "VID007": "检查遮挡、镜头盖或照明。",
    "VID008": "检查照明及曝光设置。",
    "VID009": "查看原始清晰度，排除低纹理背景或运动模糊。",
    "VID011": "请核对视频分辨率与相机特征声明，检查是否进行了缩放或裁剪。",
    "VID012": "检查文件平均帧率与标称帧率的差异，注意可变帧率和分片边界。",
}
LIMITS = {"fps_tolerance": 0.02, "peer_change_mad": 1.0, "freeze_mad": 0.45,
          "freeze_run_mean": 0.04, "freeze_s": 0.6, "quality_s": 0.3,
          "dark_max": 12, "bright_min": 243, "fraction": 0.95,
          "laplacian_variance": 12, "pts_tolerance_frames": 0.25}


def metrics(frame, previous):
    # Convert before subtraction to avoid wrap-around on uint8 inputs.
    gray = frame.reformat(width=128, height=96, format="gray").to_ndarray().astype("float32")
    delta = None
    values = {}
    if previous is not None:
        delta = float(abs(gray - previous).mean())
        if delta <= LIMITS["freeze_mad"]:
            values["VID006"] = ("mean_absolute_delta", delta)
    dark = float((gray <= LIMITS["dark_max"]).mean())
    bright = float((gray >= LIMITS["bright_min"]).mean())
    if dark >= LIMITS["fraction"]:
        values["VID007"] = ("dark_fraction", dark)
        values.pop("VID006", None)
    elif bright >= LIMITS["fraction"]:
        values["VID008"] = ("bright_fraction", bright)
        values.pop("VID006", None)
    else:
        lap = (gray[:-2, 1:-1] + gray[2:, 1:-1] + gray[1:-1, :-2]
               + gray[1:-1, 2:] - 4 * gray[1:-1, 1:-1])
        variance = float(lap.var())
        if variance < LIMITS["laplacian_variance"]:
            values["VID009"] = ("laplacian_variance", variance)
    return gray, values, delta


class Window:
    def __init__(self, ds, result, name, ref, compare):
        self.result, self.name, self.ref = result, name, ref
        self.fps = ds.info["fps"]
        self.length = ds.episodes[result["episode_index"]].length
        self.depth = depth_camera(ds, name)
        feature = ds.info["features"][name]
        axes, shape = feature.get("names"), feature.get("shape")
        self.expected_size = None
        if (isinstance(axes, list) and isinstance(shape, list) and len(axes) == len(shape)
                and axes.count("width") == axes.count("height") == 1):
            self.expected_size = (shape[axes.index("width")], shape[axes.index("height")])
        self.stats = {"expected": self.length, "decoded": 0, "matched": 0,
                      "from_s": ref.start, "to_s": ref.stop, "depth": self.depth,
                      "file": ref.path.relative_to(ds.root).as_posix(), "status": "pending"}
        result["videos"][name] = self.stats
        self.previous = None
        # Ordered (slot << 1 | changed) for valid pairs. No allocation from declared length.
        self.pairs = array("Q")
        self.compare = compare
        self.comparable = False
        self.last = -1
        self.runs = {}
        self.timing = []
        self.duplicates = 0

    def event(self, rule, start, end, **evidence):
        evidence["file"] = self.stats["file"]
        evidence["window_start_s"] = self.ref.start
        evidence["window_stop_s"] = self.ref.stop
        self.result["events"].append({
            "rule": rule, "severity": "ERROR" if rule in ("VID003", "VID004") else "REVIEW",
            "start_frame": start, "end_frame": end, "channel": None, "camera": self.name,
            "start_time_s": None, "end_time_s": None,
            "evidence": evidence, "suggestion": RULES[rule],
        })

    def flush(self, rule):
        start, end, key, total, count = self.runs.pop(rule)
        freeze = rule == "VID006"
        if freeze and total / count > LIMITS["freeze_run_mean"]:
            return
        minimum = LIMITS["freeze_s" if freeze else "quality_s"]
        if count >= max(2, math.ceil(minimum * self.fps)):
            limit = {"VID006": LIMITS["freeze_run_mean"], "VID007": LIMITS["fraction"],
                     "VID008": LIMITS["fraction"], "VID009": LIMITS["laplacian_variance"]}[rule]
            self.event(rule, start - int(freeze), end, metric=key, mean=round(total/count, 5),
                       threshold=limit, minimum_s=minimum,
                       frames=count + int(freeze))

    def gap(self, stop):
        if stop > self.last + 1:
            self.event("VID004", self.last + 1, stop - 1, missing_slots=stop - self.last - 1,
                       expected=self.length)
            self.previous = None
            for rule in list(self.runs):
                self.flush(rule)

    def check_stream(self, rate):
        if rate is None or rate <= 0:
            return
        self.stats["file_fps"] = float(rate)
        if abs(float(rate) - self.fps) > self.fps * LIMITS["fps_tolerance"]:
            self.event("VID012", 0, self.length - 1, file_fps=float(rate), expected_fps=self.fps,
                       threshold=LIMITS["fps_tolerance"])

    def add(self, frame, seconds):
        self.stats["decoded"] += 1
        slot = position(self.ref, seconds, self.fps)
        if slot <= self.last or slot >= self.length:
            self.duplicates += 1
            return
        self.gap(slot)
        self.last = slot
        if frame.is_corrupt:
            self.event("VID003", slot, slot, reason="corrupt frame")
            self.previous = None
            for rule in list(self.runs):
                self.flush(rule)
            return
        if not self.stats["matched"]:
            self.stats.update(width=frame.width, height=frame.height)
            if self.expected_size and self.expected_size != (frame.width, frame.height):
                self.event("VID011", slot, slot, width=frame.width, height=frame.height,
                           expected_width=self.expected_size[0], expected_height=self.expected_size[1])
        self.stats["matched"] += 1
        drift = abs((seconds - self.ref.start) * self.fps - slot)
        if drift > LIMITS["pts_tolerance_frames"]:
            self.timing.append((slot, drift))
        if self.depth:
            return
        self.previous, values, delta = metrics(frame, self.previous)
        comparable = (drift <= LIMITS["pts_tolerance_frames"]
                      and "VID007" not in values and "VID008" not in values)
        if self.compare and delta is not None and comparable and self.comparable:
            self.pairs.append(2 * slot + int(delta >= LIMITS["peer_change_mad"]))
        self.comparable = comparable
        for rule in self.runs.keys() - values.keys():
            self.flush(rule)
        for rule, (key, value) in values.items():
            start, _, _, total, count = self.runs.get(rule, (slot, slot, key, 0, 0))
            self.runs[rule] = start, slot, key, total + value, count + 1

    def finish(self, error=None):
        self.previous = None
        for rule in list(self.runs):
            self.flush(rule)
        end = self.length - 1
        if error:
            self.stats["status"] = "failed"
            self.event("VID003", min(self.last + 1, end), end, reason=str(error)[:300])
            self.result["unchecked"].append(self.name + " · 解码未完成")
            return
        self.gap(self.length)
        self.stats["status"] = "checked"
        if self.timing:
            self.event("VID005", self.timing[0][0], self.timing[-1][0],
                       drift_frames=round(max(v for _, v in self.timing), 4), count=len(self.timing),
                       threshold=LIMITS["pts_tolerance_frames"])
        duration = self.ref.stop - self.ref.start
        if abs(duration*self.fps-self.length) > EPS_FRAMES or self.duplicates:
            self.event("VID004", 0, end, duration_s=duration, expected_s=self.length/self.fps,
                       extra_frames=self.duplicates, decoded=self.stats["decoded"])


def _scan_file(ds, path, windows, advance):
    # Keep only overlapping windows active. Comparisons never cross an episode boundary.
    pending = sorted(windows, key=lambda w: w.ref.start, reverse=True)
    active = []
    tolerance = EPS_FRAMES / ds.info["fps"]
    try:
        with movie(ds.root, path) as (video, stream):
            tick = float(stream.time_base)
            for window in windows:
                window.check_stream(stream.average_rate)
            for frame in video.decode(stream):
                if advance:
                    advance(0)  # Also notice cancellation outside referenced windows.
                if frame.pts is None:
                    raise ValueError("视频帧缺少 PTS")
                seconds = frame.pts * tick + tolerance
                while pending and pending[-1].ref.start <= seconds:
                    active.append(pending.pop())
                for window in active.copy():
                    # A v2.1 file belongs entirely to this episode. Count any extra tail.
                    if not ds.legacy and seconds >= window.ref.stop:
                        window.finish()
                        active.remove(window)
                    else:
                        previous = window.last
                        window.add(frame, frame.pts * tick)
                        if advance:
                            advance(window.last - previous)
                if not pending and not active:
                    break
        for window in active + pending:
            window.finish()
    except DECODE_ERRORS as exc:
        for window in active + pending:
            window.finish(exc)


def _compare_views(result, windows):
    """Compare only adjacent pairs fully inside the same episode and inclusive event."""
    for event in result["events"]:
        if event["rule"] != "VID006":
            continue
        start, end = event["start_frame"], event["end_frame"]
        peers, notes = [], []
        for w in windows:
            if w.name == event["camera"] or w.depth or w.stats["status"] != "checked":
                continue
            lo = bisect_right(w.pairs, 2 * start + 1)
            hi = bisect_right(w.pairs, 2 * end + 1)
            if hi == lo:
                continue
            changed = sum(w.pairs[i] & 1 for i in range(lo, hi))
            peers.append({"camera": w.name, "changed": changed, "pairs": hi - lo,
                          "expected": end - start})
            name = w.name.removeprefix("observation.images.")
            note = f"{name} 同期 {changed}/{hi-lo} 对相邻帧变化明显"
            if hi - lo < end - start:
                note += f"（可比 {hi-lo}/{end-start}）"
            notes.append(note)
        event["peer_motion"] = peers
        event["evidence"].update(peer_change_mad=LIMITS["peer_change_mad"],
                                 peer_summary="，".join(notes) or "无可比的同期彩色画面")


def scan_video(ds, report, *, advance=None):
    """Enrich a fresh analysis dictionary in place. No write to the dataset."""
    if ds.cameras:
        dependencies()
    compare = sum(not depth_camera(ds, c) for c in ds.cameras) > 1
    groups = defaultdict(list)
    views = defaultdict(list)
    for result in report["episodes"]:
        ep = ds.episodes[result["episode_index"]]
        result["videos"] = {}
        for camera in ds.cameras:
            ref = ep.videos.get(camera)
            if not ref or not ref.path.is_file() or ep.length <= 0:
                result["unchecked"].append(camera + " · 视频引用不可用")
                result["videos"][camera] = {"status": "skipped"}
                continue
            window = Window(ds, result, camera, ref, compare)
            groups[ref.path].append(window)
            views[ep.number].append(window)
    for path, windows in groups.items():
        if advance:
            advance(0)
        _scan_file(ds, path, windows, advance)
        if advance:
            # A short stream still resolves the trailing slots as missing.
            advance(sum(w.length - w.last - 1 for w in windows if w.stats["status"] == "checked"))
    stats = [v for ep in report["episodes"] for v in ep["videos"].values()]
    checked = sum(v["status"] == "checked" for v in stats)
    matched = sum(v.get("matched", 0) for v in stats)
    coverage = report["coverage"]
    coverage["video_decoded"] = matched > 0
    coverage["video"] = {"windows": len(stats), "checked": checked, "matched_frames": matched,
                         "depth_windows": sum(bool(v.get("depth")) for v in stats),
                         "thresholds": LIMITS}
    if checked < len(stats):
        coverage["unchecked"].append("部分相机时间窗未完成解码")
    for ep in report["episodes"]:
        _compare_views(ep, views[ep["episode_index"]])
        ep["events"].sort(key=lambda e: (e["start_frame"], e["rule"]))
    events = [e for ep in report["episodes"] for e in ep["events"]]
    summary = report["summary"]
    errors = sum(e["severity"] == "ERROR" and "camera" in e for e in events)
    summary.update(video_errors=errors, total_errors=summary["total_errors"] + errors,
                   review_events=sum(e["severity"] == "REVIEW" for e in events),
                   event_counts=dict(Counter(e["rule"] for e in events)),
                   episodes_with_events=sum(bool(ep["events"]) for ep in report["episodes"]))
