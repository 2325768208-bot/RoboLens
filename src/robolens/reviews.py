"""Local review decisions, separate from source data and automatic findings."""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path

from . import v21
from .reader import Dataset


def fingerprint(ds: Dataset):
    digest = hashlib.sha256(str(ds.root).encode())
    digest.update(json.dumps(ds.info, sort_keys=True).encode())
    if ds.sources:
        for source in ds.sources:
            digest.update(fingerprint(source).encode())
        return digest.hexdigest()
    paths = set(ds.shards)
    paths.add(ds.root / "meta/info.json")
    if ds.legacy:
        paths.add(ds.root / v21.EPISODES)
    else:
        paths.update((ds.root / "meta/episodes").rglob("*.parquet"))
    paths.add(ds.root / ds.task_file)
    paths.update(v.path for ep in ds.episodes.values() for v in ep.videos.values())
    for path in sorted(paths):
        digest.update(str(path).encode())
        if path.is_file() and path.resolve().is_relative_to(ds.root):
            st = path.stat()
            digest.update(f"{st.st_size}:{st.st_mtime_ns}".encode())
    return digest.hexdigest()


def _state_directory(*, windows: bool):
    override = os.getenv("ROBOLENS_STATE_DIR")
    if override:
        return Path(override)
    previous = Path(os.getenv("XDG_STATE_HOME") or Path.home() / ".local/state") / "robolens"
    local = os.getenv("LOCALAPPDATA") if windows else None
    if local and not (previous / "reviews.sqlite3").exists():
        return Path(local) / "RoboLens"
    return previous


def state_path(ds):
    directory = _state_directory(windows=os.name == "nt").expanduser().resolve()
    path = directory / "reviews.sqlite3"
    if path.is_symlink() or path.resolve().is_relative_to(ds.root):
        raise ValueError("复核目录必须位于源数据集外，请设置 ROBOLENS_STATE_DIR")
    return path


def reviews(ds, key, edit=None):
    path = state_path(ds)
    if edit is None and not path.exists():
        return []
    if edit is not None:
        ep = ds.episodes.get(edit["episode"])
        start, end = edit["start"], edit["end"]
        if ep is None or (start, end) != (None, None) and not (
            type(start) is int and type(end) is int and 0 <= start <= end < ep.length
        ):
            raise ValueError("复核范围越界")
        if edit["decision"] not in ("keep", "review", "exclude", "remove"):
            raise ValueError("无效的复核决定")
        if key != fingerprint(ds):
            raise ValueError("数据集已变化，请重新打开后再保存")
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        uri = path.as_uri() + ("?mode=ro" if edit is None else "?mode=rwc")
        with closing(sqlite3.connect(uri, uri=True)) as db, db:
            if edit is not None:
                db.execute("""CREATE TABLE IF NOT EXISTS reviews(
                    dataset TEXT, episode INTEGER, start INTEGER, end INTEGER,
                    decision TEXT, note TEXT, updated TEXT,
                    PRIMARY KEY(dataset, episode, start, end))""")
                ids = key, ep.number, -1 if start is None else start, -1 if end is None else end
                if edit["decision"] == "remove":
                    db.execute("DELETE FROM reviews WHERE dataset=? AND episode=? AND start=? AND end=?", ids)
                else:
                    db.execute("INSERT OR REPLACE INTO reviews VALUES(?,?,?,?,?,?,CURRENT_TIMESTAMP)",
                               (*ids, edit["decision"], edit["note"].strip()))
            db.row_factory = sqlite3.Row
            rows = db.execute("""SELECT episode, nullif(start,-1) AS start, nullif(end,-1) AS end,
                decision, note, updated FROM reviews WHERE dataset=? ORDER BY episode, start, end""", (key,))
            return [dict(row) for row in rows]
    except sqlite3.Error as exc:
        raise ValueError(f"无法访问本地复核记录 · {exc}") from exc
