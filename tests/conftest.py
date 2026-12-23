import json

import pyarrow.parquet as pq
import pytest

from scripts.generate_sample import generate, write_rows


@pytest.fixture
def dataset(tmp_path):
    root = tmp_path / "本地 data"
    generate(root, video=True)
    return root


def info_update(root, **changes):
    path = root / "meta/info.json"
    data = json.loads(path.read_text())
    data.update(changes)
    path.write_text(json.dumps(data))


def change(path, operation):
    with pq.ParquetFile(path) as source:
        rows = source.read().to_pylist()
    operation(rows)
    write_rows(path, rows)


@pytest.fixture
def make_v21(tmp_path):
    """Independent single-episode files across a chunk boundary."""
    def create(*, qpos=False, video=False):
        from robolens.demo import CAMERA, encode

        root = tmp_path / "v21 原始"
        (root / "meta").mkdir(parents=True)
        action = "action.qpos" if qpos else "action"
        features = {k: dict(dtype="int64", shape=[1], names=None)
                    for k in ("index", "episode_index", "frame_index", "task_index")}
        features["timestamp"] = dict(dtype="float32", shape=[1], names=None)
        for k in (action, "observation.state"):
            features[k] = dict(dtype="float32", shape=[2], names=["joint", "gripper"])
        if video:
            features[CAMERA] = dict(dtype="video", shape=[96, 128, 3],
                                    names=["height", "width", "channels"])
        info = dict(codebase_version="v2.1", fps=10.0, robot_type="synthetic", chunks_size=2,
                    total_episodes=3, total_tasks=2, total_frames=36, total_chunks=2,
                    total_videos=3 if video else 0, features=features,
                    data_path="data/chunk-{episode_chunk:03d}/episode_{episode_index:06d}.parquet",
                    video_path="videos/chunk-{episode_chunk:03d}/{video_key}/episode_{episode_index:06d}.mp4"
                    if video else None)
        (root / "meta/info.json").write_text(json.dumps(info))
        tasks = ["拿起", "放下"]
        (root / "meta/tasks.jsonl").write_text("".join(
            json.dumps({"task_index": i, "task": label}, ensure_ascii=False) + "\n"
            for i, label in enumerate(tasks)), encoding="utf8")
        episodes = []
        start = 0
        for n, length in enumerate((11, 12, 13)):
            fields = dict(episode_index=n, episode_chunk=n // 2, video_key=CAMERA)
            episodes.append(dict(episode_index=n, length=length, tasks=[tasks[n % 2]]))
            rows = [dict(index=start + i, episode_index=n, frame_index=i, task_index=n % 2,
                         timestamp=i / 10, **{action: [float(i), 0.1], "observation.state": [0.2, 0.3]})
                    for i in range(length)]
            write_rows(root / info["data_path"].format(**fields), rows)
            if video:
                encode(root / info["video_path"].format(**fields), range(start, start + length))
            start += length
        (root / "meta/episodes.jsonl").write_text(
            "".join(json.dumps(row) + "\n" for row in reversed(episodes)))
        return root
    return create


def make_link(link, target, *, target_is_directory=False):
    """Skip only tests that need Windows' optional symlink privilege."""
    try:
        link.symlink_to(target, target_is_directory=target_is_directory)
    except OSError as exc:
        if getattr(exc, "winerror", None) == 1314:
            pytest.skip("Creating symlinks requires Windows Developer Mode or permission")
        raise
