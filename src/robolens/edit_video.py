"""Write an independent, frame-accurate episode clip. Never remux neighbouring footage."""
from __future__ import annotations

import hashlib
from fractions import Fraction

from .video import dependencies, movie, position


def _encoding(fmt):
    if fmt in ("gray", "gray10le", "gray12le"):
        return "libx265", "hevc", {"x265-params": "lossless=1:pools=none:frame-threads=1:log-level=error"}
    if fmt in ("yuv420p", "yuv422p", "yuv444p"):
        return "libx264", "h264", {"crf": "0", "preset": "veryfast"}
    raise ValueError(f"无法无损裁剪像素格式 {fmt}，已停止导出")


def write_clip(ds, ep, camera, first, last, target, spec):
    av, np, _ = dependencies()
    ref = ep.videos.get(camera)
    where = f"EP {ep.number} · {camera}"
    if not ref:
        raise ValueError(f"{where} 缺少视频引用")
    fps = ds.info["fps"]
    rate = Fraction(str(fps)).limit_denominator(1_000_000)
    target.parent.mkdir(parents=True, exist_ok=True)
    expected = first
    digest = hashlib.sha256()
    stream = None
    samples = []
    with (
        movie(ds.root, ref.path) as (src, video),
        target.open("xb") as sink,
        av.open(sink, "w", format="mp4") as out,
    ):
        if len(src.streams) != 1:
            raise ValueError(f"{where} 含多条流，无法保证同步保留")
        tick = float(video.time_base)
        start_s = ref.start + (first - 0.51) / fps
        if start_s > 0:
            src.seek(int(start_s / tick), stream=video, backward=True)
        for frame in src.decode(video):
            if frame.pts is None:
                raise ValueError(f"{where} 无视频时间戳")
            seconds = frame.pts * tick
            slot = position(ref, seconds, fps)
            if slot < first:
                continue
            if slot > last or seconds >= ref.stop:
                break
            if frame.is_corrupt or slot != expected:
                raise ValueError(f"{where} 第 {expected} 帧缺失、重复或损坏，请调整保留范围")
            fmt = frame.format.name
            if stream is None:
                encoder, codec, options = _encoding(fmt)
                stream = out.add_stream(encoder, rate=rate, options=options)
                ctx = stream.codec_context
                ctx.width, ctx.height, ctx.pix_fmt = frame.width, frame.height, fmt
                ctx.thread_count = 2
                spec.setdefault("info", {}).update({"video.codec": codec, "video.pix_fmt": fmt,
                                                      "video.fps": fps, "has_audio": False})
            if (frame.width, frame.height, fmt) != (ctx.width, ctx.height, ctx.pix_fmt):
                raise ValueError(f"{where} 画面格式发生变化")
            digest.update(frame.to_ndarray().tobytes())
            if (slot - first) % max(1, (last - first + 1) // 100) == 0 and len(samples) < 200:
                if fmt.startswith("gray"):
                    sample = frame.to_ndarray()[::8, ::8, None].astype("float64")
                else:
                    sample = frame.reformat(width=64, height=48, format="rgb24").to_ndarray() / 255.0
                samples.append(sample.reshape(-1, sample.shape[-1]))
            frame.pts = slot - first
            frame.time_base = 1 / rate
            frame.pict_type = 0
            for packet in stream.encode(frame):
                out.mux(packet)
            expected += 1
        if stream is None or expected != last + 1:
            raise ValueError(f"{where} 缺少第 {expected} 帧，无法完整导出")
        for packet in stream.encode():
            out.mux(packet)

    # Verify both decoded pixels and the new time grid before publishing the folder.
    actual = hashlib.sha256()
    count = 0
    with movie(target.parent, target) as (container, video):
        for frame in container.decode(video):
            if frame.pts is None or abs(float(frame.pts * video.time_base) * fps - count) > 0.025:
                raise ValueError(f"{where} 输出视频帧时间异常")
            actual.update(frame.to_ndarray().tobytes())
            count += 1
    if count != last - first + 1 or actual.digest() != digest.digest():
        raise ValueError(f"{where} 输出视频像素或帧数校验失败")
    values = np.concatenate(samples)
    return {**{m: getattr(values, m)(axis=0).reshape(-1, 1, 1).tolist()
               for m in ("min", "max", "mean", "std")}, "count": [len(samples)]}
