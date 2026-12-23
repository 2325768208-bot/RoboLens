"""Generate synthetic fixtures with an installed RoboLens."""
import argparse
from pathlib import Path

from robolens.demo import CAMERA, DATA, VIDEO, generate, new_demo_path, write_rows

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--broken", action="store_true", help="Inject deterministic structural errors")
    mode.add_argument("--timing", action="store_true", help="Inject timing, action and pause events")
    parser.add_argument("--video", action="store_true", help="Include non-playable MP4 placeholders")
    args = parser.parse_args()
    try:
        root = new_demo_path(args.directory)
        generate(root, broken=args.broken, video=args.video, timing=args.timing)
    except (ValueError, OSError, RuntimeError) as exc:
        parser.error(str(exc))
    print(f"Created synthetic sample at {root}")
