"""Generate the two-view schematic dataset used in the RoboLens screenshots.

The signals illustrate test cases. They are not a robot dynamics model or
commands for real hardware. No input files or network access are needed.
"""

import argparse
import json
from math import cos, pi, sin
from pathlib import Path

import av
from PIL import Image, ImageDraw

from robolens.demo import DATA, VIDEO, new_demo_path, write_rows

lengths = [
    74,
    82,
    78,
    85,
    59,
    76,
    84,
    81,
    106,
    88,
    79,
    75,
    81,
    72,
    82,
    84,
    81,
    55,
    72,
    89,
    83,
    78,
    86,
    109,
    96,
    80,
    75,
    72,
    77,
    82,
    79,
    72,
    84,
    62,
    78,
    85,
]
fps = 10
names = ["base", "shoulder", "elbow", "wrist_pitch", "wrist_roll", "gripper"]
cameras = ["observation.images.front", "observation.images.overhead"]
task = "Move the orange block to the target"


def write_tables(base):
    features = {
        k: dict(dtype="int64", shape=[1], names=None)
        for k in ["index", "frame_index", "task_index", "episode_index"]
    }
    features["timestamp"] = dict(dtype="float32", shape=[1], names=None)
    for k in ["action", "observation.state"]:
        features[k] = dict(dtype="float32", shape=[6], names=names)
    for k in cameras:
        features[k] = dict(dtype="video", shape=[240, 480, 3], names=["height", "width", "channel"])
    episodes = []
    rows = []
    for e, n in enumerate(lengths):
        start = len(rows)
        ep = {
            "episode_index": e,
            "length": n,
            "tasks": [task],
            "dataset_from_index": start,
            "dataset_to_index": start + n,
            "data/chunk_index": 0,
            "data/file_index": 0,
            "meta/episodes/chunk_index": 0,
            "meta/episodes/file_index": 0,
        }
        for k in cameras:
            ep.update(
                {
                    "videos/" + k + "/" + name: value
                    for name, value in dict(
                        chunk_index=0,
                        file_index=0,
                        from_timestamp=start / fps,
                        to_timestamp=(start + n) / fps,
                    ).items()
                }
            )
        episodes.append(ep)
        for i in range(n):
            t = i / (n - 1) * pi * 2
            pos = [
                0.64 * cos(t + 0.4),
                0.60 * sin(t * 1.4 - 0.5),
                -0.72 + 0.28 * cos(t * 2),
                0.32 * sin(t * 2.4) + 0.19,
                0.23 * cos(1.7 * t - 1),
                0.35 + 0.22 * cos(t),
            ]
            command = pos.copy()
            if e in (2, 15, 30) and i == round(n * 0.52):
                command[1] += 1.12
            rows.append(
                dict(
                    episode_index=e,
                    frame_index=i,
                    index=len(rows),
                    timestamp=(i - 1 if i == 26 and e == 11 else i) / fps,
                    task_index=0,
                    action=command,
                    **{"observation.state": pos},
                )
            )
    write_rows(base / "meta/tasks.parquet", [dict(task_index=0, task=task)])
    write_rows(base / "meta/episodes/chunk-000/file-000.parquet", episodes)
    write_rows(base / "data/chunk-000/file-000.parquet", rows)
    info = dict(
        codebase_version="v3.0",
        robot_type="sim_arm",
        fps=fps,
        chunks_size=1000,
        total_tasks=1,
        total_episodes=len(episodes),
        total_frames=len(rows),
        features=features,
        data_path=DATA,
        video_path=VIDEO,
        splits={"train": f"0:{len(lengths)}"},
    )
    (base / "meta/info.json").write_text(json.dumps(info), encoding="utf-8")
    return rows


def scene(k, t):
    im = Image.new("RGB", (480, 240), "#dde4ec")
    draw = ImageDraw.Draw(im)
    box = draw.rounded_rectangle
    line = draw.line

    def circle(x, y, r, color):
        draw.ellipse((x - r, y - r, x + r, y + r), fill=color)

    ink = "#293545"
    blue = "#4a61db"
    shadow = "#afbaca"
    if not k:
        for y in range(160):
            c = int(209 + 25 * y / 160)
            line((0, y, 479, y), fill=(c, c + 5, c + 12))
        box((0, 159, 480, 239), 0, "#c8d2df")
        for a in range(-9, 10):
            line((240 + a * 31, 159, 240 + a * 59, 240), "#b7c3d3")
        for y in [162, 171, 184, 201, 223]:
            line((0, y, 480, y), "#b7c3d3")
        draw.ellipse((37, 184, 170, 203), fill=shadow)
        box((58, 174, 136, 195), 4, ink)
        box((66, 153, 128, 182), 4, "#f9fbff", shadow)
        box((69, 156, 125, 162), 2, blue)
        draw.ellipse((336, 179, 429, 200), fill="#979fbe")
        draw.ellipse((338, 178, 427, 196), fill="#e0e3fb", outline=blue, width=2)
    else:
        for a in range(0, 480, 24):
            line((a, 0, a, 240), "#cfd9e6")
        for a in range(0, 240, 24):
            line((0, a, 480, a), "#cfd9e6")
        box((51, 73, 139, 159), 12, ink)
        for x in [61, 129]:
            for y in [83, 149]:
                circle(x, y, 4, "#97a1af")
        circle(382, 122, 40, "#e3e7ff")
        draw.ellipse((342, 82, 422, 162), outline=blue, width=2)
        for x in [175, 448]:
            for y in [19, 221]:
                line((x - 4, y, x + 4, y), ink)
                line((x, y - 4, x, y + 4), ink)
        box((289, 20, 324, 55), 4, "#4261ad")
        box((287, 18, 322, 53), 4, "#5c7bd8")
    v = (1 - cos(pi * t)) / 2
    h = sin(t * pi) ** 2
    x = 201 + 181 * v
    z = 120 + 24 * sin(t * 2 * pi)
    y = 125 - 48 * h if not k else z
    a = (97, 148 if not k else 117)
    b = (128 + 114 * v, 35 + 9 * cos(6 * t) if not k else 53 + 22 * sin(5 * t))
    c = (x, y - 14 if not k else y)
    for p, q, w in [(a, b, 39), (b, c, 33)]:
        for off, dc, dw in [
            (6, "#93a1b5", w + 1),
            (3, ink, w + 1),
            (0, "#b9c4d4", w),
            (-3, "#f8faff", w - 6),
        ]:
            line((p[0], p[1] + off, q[0], q[1] + off), dc, dw)
    for j, (xx, yy) in enumerate([a, b, c]):
        radius = [30, 26, 19][j]
        for rr, fill in [
            (radius, ink),
            (radius - 3, "#f9fbfd"),
            (radius - 7, blue),
            (radius - 12, "#304068"),
            (4, "#ebedff"),
        ]:
            circle(xx, yy, rr, fill)
    if not k:
        draw.ellipse((x - 33, 179, x + 38, 190), fill=shadow)
        box((x - 12, y + 2, x + 12, y + 15), 2, ink)
        box((x - 25, y + 10, x + 25, y + 25), 3, "#424f62")
        y += 43
    else:
        box((x - 24, y - 25, x + 24, y + 25), 7, "#4a576d")
    box((x - 18, y - 18, x + 18, y + 18), 3, "#c55316")
    box((x - 18, y - 18, x + 16, y + 15), 2, "#ff8739")
    box((x - 18, y - 18, x + 16, y - 13), 1, "#ffb969")
    for d in [-1, 1]:
        xx = x + 23 * d
        box((xx - 5, y - 21, xx + 5, y + 14), 2, ink)
        box((xx - 4, y - 17, xx + 4, y + 4), 1, "#667489")
    return im


def write_cameras(base, rows):
    for k, name in enumerate(cameras):
        path = base / VIDEO.format(video_key=name, chunk_index=0, file_index=0)
        path.parent.mkdir(parents=True, exist_ok=True)
        bank = [scene(k, i / 120) for i in range(121)]
        with path.open("xb") as sink, av.open(sink, "w", format="mp4") as out:
            stream = out.add_stream("libx264", rate=fps)
            codec = stream.codec_context
            codec.width, codec.height, codec.pix_fmt = 480, 240, "yuv420p"
            codec.options = {"preset": "veryfast", "crf": "15"}
            for r in rows:
                i = r["frame_index"]
                e = r["episode_index"]
                # Freeze the overhead camera while the front view keeps moving.
                if k and e == 2 and 37 <= i <= 47:
                    i = 37
                frame = av.VideoFrame.from_image(bank[round(120 * i / (lengths[e] - 1))])
                frame.pts = r["index"]
                for packet in stream.encode(frame):
                    out.mux(packet)
            for packet in stream.encode():
                out.mux(packet)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="New directory outside any source dataset")
    args = parser.parse_args()
    try:
        base = new_demo_path(args.directory)
    except (ValueError, OSError, RuntimeError) as exc:
        parser.error(str(exc))
    if "libx264" not in av.codecs_available:
        parser.error("This example needs libx264. Use robolens demo for the MPEG-4 fixture.")
    base.mkdir(parents=True, exist_ok=False)
    rows = write_tables(base)
    write_cameras(base, rows)
    print(f"Generated {len(lengths)} synthetic episodes in {base}")


if __name__ == "__main__":
    main()
