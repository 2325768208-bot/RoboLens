"""Create deterministic, synthetic LeRobot v3.0 fixtures in a new directory."""

from __future__ import annotations

import json
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

DATA = "data/chunk-{chunk_index:03d}/file-{file_index:03d}.parquet"
VIDEO = "videos/{video_key}/chunk-{chunk_index:03d}/file-{file_index:03d}.mp4"
CAMERA = "observation.images.wrist"


def new_demo_path(directory: Path) -> Path:
    """Validate user-selected paths before writing synthetic fixtures."""
    target = directory.expanduser()
    if target.exists() or target.is_symlink():
        raise ValueError("Choose a new directory. Existing files are never replaced.")
    root = target.resolve()
    if any((parent / "meta/info.json").is_file() for parent in root.parents):
        raise ValueError("Choose a directory outside the source dataset.")
    return root


def write_rows(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    table = pa.Table.from_pylist(rows)
    for name in ("action", "observation.state", "timestamp"):
        if name in table.column_names:
            dtype = pa.float32() if name == "timestamp" else pa.list_(pa.float32())
            table = table.set_column(table.schema.get_field_index(name), name, table[name].cast(dtype))
    pq.write_table(table, path, compression="zstd", write_page_checksum=True)


def generate(root: Path, *, broken: bool = False, video: bool = False,
             data_path: str = DATA, video_path: str = VIDEO, timing: bool = False) -> None:
    root.mkdir(parents=True, exist_ok=False)
    tasks = ["move cube", "return cube"]
    features = {
        name: {"dtype": "int64", "shape": [1], "names": None}
        for name in ("index", "episode_index", "frame_index", "task_index")
    }
    features["timestamp"] = {"dtype": "float32", "shape": [1], "names": None}
    for key in ("action", "observation.state"):
        features[key] = {"dtype": "float32", "shape": [2], "names": ["joint_0", "joint_1"]}
    if video:
        features[CAMERA] = {"dtype": "video", "shape": [32, 32, 3],
                            "names": ["height", "width", "channel"]}
    lengths = [60, 60, 2] if timing else [4, 3, 5]
    fps = 10
    info = dict(codebase_version="v3.0", robot_type="synthetic", fps=fps, chunks_size=1,
                total_tasks=len(tasks), total_episodes=len(lengths), total_frames=sum(lengths),
                splits={"train": "0:3"}, features=features, data_path=data_path,
                video_path=video_path if video else None)
    write_rows(root / "meta/tasks.parquet", [
        {"task_index": idx, "task": label} for idx, label in enumerate(tasks)
    ])
    (root / "meta/info.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
    episodes = []
    shards = [[], []]
    start = 0
    for number, length in enumerate(lengths):
        chunk = number // 2
        task = number % 2
        ep = {"episode_index": number, "length": length, "tasks": [tasks[task]],
              "dataset_from_index": start, "dataset_to_index": start + length,
              "data/chunk_index": chunk, "data/file_index": 0,
              "meta/episodes/chunk_index": chunk, "meta/episodes/file_index": 0}
        if video:
            # Video files need not share their boundaries with the data files.
            video_chunk = 0 if number == 0 else 1
            offset = 0 if number == 0 else start - lengths[0]
            prefix = f"videos/{CAMERA}/"
            ep.update({prefix + "chunk_index": video_chunk, prefix + "file_index": 0,
                       prefix + "from_timestamp": offset / fps,
                       prefix + "to_timestamp": (offset + length) / fps})
            if not broken or video_chunk == 1:
                path = root / video_path.format(video_key=CAMERA, chunk_index=video_chunk, file_index=0)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"synthetic reference placeholder - not a playable video")
        episodes.append(ep)
        for frame in range(length):
            value = (start + frame) / 10
            shards[chunk].append(dict(index=start + frame, timestamp=frame / fps, task_index=task,
                                      episode_index=number, frame_index=frame, action=[value, -value],
                                      **{"observation.state": [value, 0.1]}))
        start += length

    if timing:
        # One smooth control, one recording with labelled events, one very short recording.
        demo = shards[0][60:]
        demo[10]["timestamp"] = demo[9]["timestamp"]
        demo[11]["timestamp"] = 0.8
        ticks = 0
        for i, row in enumerate(demo):
            if 14 <= i <= 32 or 44 <= i <= 47:
                ticks += 1
            row["action"] = [ticks / 10, -ticks / 10]
        demo[28]["action"][1] += 40
    if broken:
        shards[0][2]["frame_index"] = 1
        shards[0][4]["action"][1] = float("nan")
        shards[1][0]["task_index"] = 99
        shards[1][1]["observation.state"] = [float("inf"), 0.0]
        shards[1][3]["action"] = [0.5]
        episodes[2]["length"] += 1

    for chunk, rows in enumerate(shards):
        write_rows(root / data_path.format(chunk_index=chunk, file_index=0), rows)
        write_rows(root / f"meta/episodes/chunk-{chunk:03d}/file-000.parquet",
                   [ep for ep in episodes if ep["data/chunk_index"] == chunk])


OTHER = "observation.images.top"


def encode(path, indices, faults=False):
    from .video import dependencies
    av, np, _ = dependencies()
    path.parent.mkdir(parents=True, exist_ok=True)
    y, x = np.indices((96, 128))
    with path.open("wb") as sink, av.open(sink, "w", format="mp4") as out:
        stream = out.add_stream("mpeg4", rate=10)
        context = stream.codec_context
        context.width, context.height, context.pix_fmt = 128, 96, "yuv420p"
        for i in indices:
            if faults and i == 109:
                continue  # A real presentation-time gap
            j = 84 if faults and 84 <= i <= 96 else i
            pixels = ((x + 4*j) // 10 + y // 10) % 2 * 140 + 45
            pixels[:15] = 30 + j
            if faults:
                if 10 <= i < 16:
                    pixels[:] = 0
                elif 25 <= i < 32:
                    pixels[:] = 255
                elif 40 <= i < 53:
                    pixels = x + i
            frame = av.VideoFrame.from_ndarray(pixels.astype(np.uint8), format="gray")
            frame.pts = i - indices.start
            for packet in stream.encode(frame):
                out.mux(packet)
        for packet in stream.encode():
            out.mux(packet)


def create(root, faults=True):
    from .video import dependencies
    dependencies()
    generate(root, video=True, timing=True)
    info_path = root / "meta/info.json"
    info = json.loads(info_path.read_text(encoding="utf-8"))
    info["features"][CAMERA]["shape"] = [96, 128, 3]
    info["features"][OTHER] = info["features"][CAMERA]
    info_path.write_text(json.dumps(info, indent=2), encoding="utf-8")
    for path in (root / "meta/episodes").rglob("*.parquet"):
        with pq.ParquetFile(path) as shard:
            rows = shard.read().to_pylist()
        for row in rows:
            prefix = f"videos/{OTHER}/"
            row.update({prefix + "chunk_index": 0, prefix + "file_index": 0,
                        prefix + "from_timestamp": row["dataset_from_index"] / 10,
                        prefix + "to_timestamp": row["dataset_to_index"] / 10})
        write_rows(path, rows)
    for camera, chunk, numbers in [(CAMERA, 0, range(60)), (CAMERA, 1, range(60, 122)),
                                    (OTHER, 0, range(122))]:
        path = root / VIDEO.format(video_key=camera, chunk_index=chunk, file_index=0)
        encode(path, numbers, faults and camera == OTHER)
