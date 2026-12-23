"""Compare random access with sequential decoding at shared video boundaries."""
from collections import defaultdict
from pathlib import Path

from robolens import open_dataset
from robolens.video import clip, depth_camera, movie, preview


def verify(root):
    ds = open_dataset(root)
    samples = defaultdict(dict)
    for number in sorted({0, 1, max(ds.episodes)}):
        ep = ds.episodes[number]
        for slot in (0, ep.length - 1):
            for item in clip(ds, number, slot):
                ref = ep.videos[item["name"]]
                index = round(ref.start * ds.info["fps"]) + slot
                assert item["images"][0], (root.name, item["name"], number, slot, item["error"])
                samples[ref.path][index] = item["images"][0], depth_camera(ds, item["name"])
    checked = 0
    for path, pending in samples.items():
        with movie(ds.root, path) as (video, stream):
            for i, frame in enumerate(video.decode(stream)):
                if i in pending:
                    actual, depth = pending.pop(i)
                    assert actual == preview(frame, depth), (path, i)
                    checked += 1
                if not pending:
                    break
        assert not pending, path
    print(root.name, checked, flush=True)


if __name__ == "__main__":
    for file in sorted(Path("work/public").glob("*/meta/info.json")):
        verify(file.parents[1])
