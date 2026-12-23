"""Generate a synthetic dual-camera video demo."""
import argparse
from pathlib import Path

from robolens.demo import OTHER, create, encode, new_demo_path

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--clean-video", action="store_true")
    args = parser.parse_args()
    try:
        create(new_demo_path(args.directory), not args.clean_video)
    except (ValueError, OSError, RuntimeError, ImportError) as exc:
        parser.error(str(exc))
