"""Read presentation timestamps in the file clock, never in a neighbouring episode."""
from __future__ import annotations

import base64
import io
from contextlib import contextmanager
from pathlib import Path

from .models import Video
from .reader import Dataset

BATCH = 24
# Allow for rounding of metadata timestamps and MP4 time bases.
EPS_FRAMES = 0.025
DECODE_ERRORS = (ValueError, RuntimeError, OSError, OverflowError, EOFError, NotImplementedError)


def dependencies():
    try:
        import av
        import numpy
        from PIL import Image
    except ImportError as exc:
        raise RuntimeError("请安装 robolens[video] 以启用视频解码") from exc
    return av, numpy, Image


def depth_camera(ds, name):
    spec = ds.info["features"][name]
    info = spec.get("info") if isinstance(spec.get("info"), dict) else {}
    return bool(info.get("is_depth_map") or info.get("video.is_depth_map") or "depth" in name.lower())


@contextmanager
def movie(root: Path, path: Path):
    av, _, _ = dependencies()
    if path.resolve() != path or not path.is_relative_to(root) or not path.is_file():
        raise ValueError("视频路径失效")
    with path.open("rb") as source, av.open(source, format="mp4", options={"enable_drefs": "0"}) as video:
        if not video.streams.video:
            raise ValueError("未找到视频流")
        stream = video.streams.video[0]
        stream.codec_context.thread_count = 2
        yield video, stream


def position(ref: Video, seconds: float, fps: float):
    """Map PTS to nearest nominal slot in a half-open window."""
    return round((seconds - ref.start) * fps)


def preview(frame, depth):
    _, _, Image = dependencies()
    scale = min(1, 480 / frame.width, 360 / frame.height)
    width, height = max(1, int(frame.width * scale)), max(1, int(frame.height * scale))
    small = frame.reformat(width=width, height=height, format="gray" if depth else "rgb24")
    image = Image.fromarray(small.to_ndarray())
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=80)
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def clip(ds: Dataset, number: int, start: int):
    ep = ds.episodes.get(number)
    if ep is None or not 0 <= start < ep.length:
        raise ValueError("示教或帧号越界")
    fps = ds.info["fps"]
    stop = min(start + BATCH, ep.length)
    cameras = []
    for name in ds.cameras:
        ref = ep.videos.get(name)
        depth = depth_camera(ds, name)
        images = [None] * (stop - start)
        item = {"name": name, "images": images, "depth": depth, "error": None,
                "offset": ref.start if ref else None}
        cameras.append(item)
        if not ref or not ref.path.is_file():
            item["error"] = "无有效视频引用或文件缺失"
            continue
        try:
            with movie(ds.root, ref.path) as (video, stream):
                tick = float(stream.time_base)
                target = ref.start + (start - 0.51) / fps
                if target > 0:
                    video.seek(int(target / tick), stream=stream, backward=True)
                for frame in video.decode(stream):
                    if frame.pts is None:
                        continue
                    seconds = frame.pts * tick
                    slot = position(ref, seconds, fps)
                    if slot >= stop or seconds >= ref.stop - EPS_FRAMES / fps:
                        break
                    if slot < start or seconds < ref.start - EPS_FRAMES / fps or frame.is_corrupt:
                        continue
                    if images[slot - start] is None:
                        images[slot - start] = preview(frame, depth)
        except DECODE_ERRORS as exc:
            item["error"] = f"无法解码 · {exc}"
    return cameras
