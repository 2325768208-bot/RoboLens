"""Shared JSON, standalone HTML, issue CSV and non-destructive selection manifest."""
from __future__ import annotations

import csv
import io
import json
import re
from collections import defaultdict
from html import escape
from itertools import islice

FORMATS = ("json", "html", "md", "csv", "selection")
VIDEO_LABELS = {"VID011": "分辨率与声明不符", "VID012": "文件帧率偏差",
                "VID003": "解码失败", "VID004": "帧数或时长异常", "VID005": "时间偏移",
                "VID006": "疑似冻结", "VID007": "疑似黑屏", "VID008": "疑似过曝", "VID009": "疑似模糊"}


def issues(report, readable=False, severity=None):
    yield ("episode", "start", "end", "severity", "rule", "camera", "channel", "evidence", "suggestion")
    for e in report["integrity"]["examples"]:
        if severity and e["severity"] != severity:
            continue
        match = None if e["rule"] == "FILE002" else re.search(r"(?:^| )episode=(\d+)", e["location"])
        frame = re.search(r" frame=(\d+)", e["location"])
        slot = frame[1] if frame else ""
        yield (match[1] if match else "", slot, slot, e["severity"], e["rule"], "", "",
               e["location"] + " " + e["detail"], e["suggestion"])
    for ep in report["episodes"]:
        for e in ep["events"]:
            if severity and e["severity"] != severity:
                continue
            yield (ep["episode_index"], e["start_frame"], e["end_frame"], e["severity"],
                   (e["rule"] + " " + VIDEO_LABELS[e["rule"]] if readable and e["rule"] in VIDEO_LABELS
                    else e["rule"]),
                   e.get("camera", ""), e["channel"], json.dumps(e["evidence"], ensure_ascii=False),
                   e["suggestion"])


def selection(report):
    yield ("episode", "scope", "start", "end", "recommendation", "decision", "note", "updated_utc")
    marks = defaultdict(list)
    for mark in report.get("reviews", []):
        marks[mark["episode"]].append(mark)
    integrity = report["integrity"]
    examples = integrity["examples"]
    partial = bool(report["coverage"]["unchecked"] or integrity["errors"] > len(examples))
    affected = set()
    for fault in examples:
        match = re.search(r"(?:^| )episode=(\d+)", fault["location"])
        if not match or fault["rule"] == "FILE002":
            partial = True
        else:
            affected.add(int(match[1]))
    for ep in report["episodes"]:
        n = ep["episode_index"]
        whole = next((m for m in marks[n] if m["start"] is None), {})
        skipped = any(not reason.endswith(" named gripper") for reason in ep["unchecked"])
        advice = "review" if ep["events"] or partial or n in affected or skipped else "no_flags"
        yield (n, "episode", None, None, advice, whole.get("decision", ""), whole.get("note", ""),
               whole.get("updated", ""))
        for m in marks[n]:
            if m["start"] is not None:
                yield (n, "segment", m["start"], m["end"], "", m["decision"], m["note"], m["updated"])


def cell(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def table(rows):
    def row(values, tag):
        return "<tr>" + "".join(f"<{tag}>{escape(str(v if v is not None else ''))}</{tag}>"
                                for v in values) + "</tr>"
    header = row(next(rows), "th")
    return "<table>" + header + "".join(row(r, "td") for r in rows) + "</table>"


def with_origins(report, rows):
    """Only batch tables need a translation from dashboard ID to the source catalog."""
    sources = {str(e["episode_index"]): (e["source"], e["source_episode"])
               for e in report["episodes"] if "source" in e}
    if not sources:
        yield from rows
        return
    yield (*next(rows), "source", "source_episode")
    for row in rows:
        yield (*row, *sources.get(str(row[0]), ("", "")))


def html(report):
    d, s, c = report["dataset"], report["summary"], report["coverage"]
    v = c.get("video")
    scope = (f"完成 {v['checked']} / {v['windows']} 个相机时间窗，匹配 {v['matched_frames']} 帧，"
             f"深度窗口 {v['depth_windows']} 个（不检测画质）" if v else "仅核对视频引用")
    name = escape(report.get("name", ""))
    skipped = escape("、".join(c["unchecked"]) or "无")
    settings = escape(json.dumps({"analysis": report["config"], "video": v and v["thresholds"]},
                                 ensure_ascii=False, indent=2))
    counts = escape(json.dumps(report["integrity"]["counts"], ensure_ascii=False))
    return f"""<!doctype html><html lang="zh"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>RoboLens · {name}</title><style>
body{{font:15px/1.6 system-ui;color:#203344;margin:4%;overflow-wrap:anywhere}}
table{{border-collapse:collapse;width:100%;font-size:13px}}
th,td{{text-align:left;vertical-align:top;border-bottom:1px solid #ccdadd;padding:6px;max-width:25em}}
th{{background:#e7f4f0}}pre{{white-space:pre-wrap}}h2{{margin-top:2em}}</style>
<h1>{name} · 数据质量报告</h1><p>RoboLens {escape(report["robolens_version"])} ·
LeRobot {escape(d["codebase_version"])} · 动作列 {escape(d["signal_sources"].get("action","未声明"))} ·
{escape(str(d["robot_type"]))} · {d["fps"]} FPS · {len(report["episodes"])} 条示教 · {c["rows_read"]} 帧</p>
<p>确认错误 {s["total_errors"]} 项，待复核 {s["review_events"]} 项。{scope}。
时间网格和视频缺帧均不能证明硬件丢帧率。</p>
<p>未完成检查（数据集） · {skipped}。结构错误计数 {counts}，每种结构错误最多列出 8 个示例。</p>
<h2>异常明细</h2>{table(issues(report, readable=True))}
<h2>筛选建议与人工复核</h2><p>review 待复核，no_flags 表示已运行的检查未产生提示。
人工决定 keep 保留，exclude 排除，空白为未标记。片段含起止帧，单独列出。原数据未更改。</p>
{table(selection(report))}
<h2>示教检查范围</h2>{table(with_origins(report, coverage_rows(report)))}
<details><summary>检测参数</summary><pre>{settings}</pre></details></html>"""


def coverage_rows(report):
    yield ("示教", "帧数", "时间模式", "相机 · 匹配/期望", "未检查")
    for ep in report["episodes"]:
        cameras = " / ".join(f"{k} · {v.get('matched', '-')}/{v.get('expected', '-')} ({v['status']})"
                             for k, v in ep.get("videos", {}).items())
        yield (ep["episode_index"], ep["frames"], ep["clock"], cameras, "、".join(ep["unchecked"]))


def _md(value):
    # Keep dataset-provided strings on one line and inert in Markdown and HTML.
    return "".join(c if c.isalnum() or c in " .-/，、。（）" else f"&#{ord(c)};"
                   for c in " ".join(str(value).split()))


def markdown(report):
    s, c = report["summary"], report["coverage"]
    video = c.get("video")
    scope = (f"视频检查完成 {video['checked']}/{video['windows']} 个时间窗"
             if video else "视频仅核对引用")
    skipped = sum(any(not x.endswith(" named gripper") for x in ep["unchecked"])
                  for ep in report["episodes"])
    dataset = report["dataset"]
    lines = [f"# RoboLens · {_md(report.get('name', ''))}", "",
             f"LeRobot {_md(dataset['codebase_version'])} · 动作列 {_md(dataset['signal_sources'].get('action','未声明'))}",
             "", f"{len(report['episodes'])} 条示教 · {c['rows_read']} 帧 · {scope}",
             "", f"**确认错误 {s['total_errors']} 项 · 待复核 {s['review_events']} 项**",
             "", f"部分检查未完成的示教 {skipped} 条。数据集未检查项 {_md('、'.join(c['unchecked']) or '无')}。",
             "", "## 复核清单", "", "优先列出确认错误，最多展示 20 项。结构错误每种最多采集 8 例。", ""]
    shown = 0
    for level in ("ERROR", "REVIEW"):
        rows = issues(report, readable=True, severity=level)
        for ep, a, b, _, rule, camera, channel, evidence, suggestion in islice(rows, 1, None):
            location = f"EP {ep}" if ep != "" else "数据集"
            if a != "":
                location += f" 帧 {a}–{b}"
            if camera:
                location += f" · {_md(camera)}"
            elif channel is not None and channel != "":
                location += f" · action[{channel}]"
            lines.append(f"- **{level} · {rule}** · {location} · {_md(suggestion)}")
            if rule.startswith("VID006 "):
                lines.append("  - " + _md(json.loads(evidence).get("peer_summary", "")))
            shown += 1
            if shown == 20:
                break
        if shown == 20:
            break
    if not shown:
        lines.append("已执行的检查未发现提示。")
    lines.extend(["", "完整事件及检查范围见 JSON 报告。视频提示不能证明硬件丢帧或任务失败。"])
    return "\n".join(lines) + "\n"


def render(report, fmt):
    if fmt == "json":
        return json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2)
    if fmt == "md":
        return markdown(report)
    if fmt == "html":
        return html(report)
    if fmt not in ("csv", "selection"):
        raise ValueError("未知报告格式")
    out = io.StringIO(newline="")
    writer = csv.writer(out)
    rows = issues(report) if fmt == "csv" else selection(report)
    for row in with_origins(report, rows):
        writer.writerow([cell(v) for v in row])
    return out.getvalue()
