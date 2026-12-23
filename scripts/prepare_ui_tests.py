"""Run Playwright against a temporary RoboLens instance and synthetic fixtures."""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import uvicorn

from robolens.demo import create, generate
from robolens.web import create_app

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    samples = parser.add_mutually_exclusive_group()
    samples.add_argument("--synthetic-only", action="store_true",
                         help="Skip all tests requiring public datasets")
    samples.add_argument("--public-root", type=Path, default=ROOT / "work/public",
                         help="Folder of optional local snapshots (default: work/public)")
    args = parser.parse_args()
    node = shutil.which("node")
    playwright = ROOT / "web/node_modules/@playwright/test/cli.js"
    if not node or not playwright.is_file():
        parser.error("Install Node.js and run npm --prefix web ci first.")
    public_root = args.public_root.resolve()

    with tempfile.TemporaryDirectory(prefix="robolens-ui-") as temp:
        root = Path(temp).resolve()
        work = root / "work"
        generate(work / "good")
        generate(work / "broken", broken=True, video=True)
        generate(work / "phase2-demo", timing=True)
        create(work / "video-demo")
        os.environ["ROBOLENS_STATE_DIR"] = str(root / "state")

        # Bind once on a free loopback port, without touching any running dashboard.
        config = uvicorn.Config(create_app(), host="127.0.0.1", port=0, proxy_headers=False,
                                log_level="warning", access_log=False)
        server = uvicorn.Server(config)
        previous = Path.cwd()
        os.chdir(root)  # The UI resolves work/... from the server's current directory.
        try:
            with config.bind_socket() as sock:
                port = sock.getsockname()[1]
                thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]})
                thread.start()
                try:
                    deadline = time.monotonic() + 15
                    while not server.started:
                        if not thread.is_alive() or time.monotonic() >= deadline:
                            raise RuntimeError("RoboLens test server failed to start")
                        time.sleep(0.05)
                    env = dict(os.environ, ROBOLENS_URL=f"http://127.0.0.1:{port}",
                               ROBOLENS_TEST_WORK=str(work),
                               ROBOLENS_TEST_PUBLIC="" if args.synthetic_only else str(public_root))
                    return subprocess.run(
                        [node, str(playwright), "test", "--output", str(root / "results")],
                        cwd=ROOT / "web", env=env, check=False,
                    ).returncode
                finally:
                    server.should_exit = True
                    thread.join()
        finally:
            os.chdir(previous)


if __name__ == "__main__":
    raise SystemExit(main())
