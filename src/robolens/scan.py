"""Web video scans. Publish only complete snapshots to readers."""
from __future__ import annotations

from concurrent.futures import CancelledError
from threading import Event, Lock

from .analysis import with_duration_threshold
from .quality import scan_video

INLINE_FRAMES = 5_000
INLINE_BYTES = 128 * 1024 * 1024


def _small(ds, total):
    if total > INLINE_FRAMES:
        return False
    paths = {v.path for ep in ds.episodes.values() for v in ep.videos.values()}
    try:
        return sum(path.stat().st_size for path in paths if path.is_file()) <= INLINE_BYTES
    except OSError:
        return False


def _working_copy(report):
    """Copy only the fields modified by scan_video, sharing channel statistics."""
    return {
        **report,
        "summary": dict(report["summary"]),
        "coverage": {**report["coverage"], "unchecked": list(report["coverage"]["unchecked"])},
        "episodes": [
            {**ep, "events": list(ep["events"]), "unchecked": list(ep["unchecked"])}
            for ep in report["episodes"]
        ],
    }


class VideoScan:
    def __init__(self, ds, report, identity):
        self.ds = ds
        self.identity = identity
        self._report = report
        self._lock = Lock()
        self.cancel = Event()
        self.total = sum(ep.length for ep in ds.episodes.values()) * len(ds.cameras)
        self.background = bool(ds.cameras) and not _small(ds, self.total)
        self._done = 0
        self._state = "queued" if ds.cameras else "none"
        self._error = None

    def snapshot(self):
        with self._lock:
            return ({"state": self._state, "done": self._done, "total": self.total,
                     "error": self._error}, self._report)

    def set_duration(self, threshold):
        with self._lock:
            self._report = with_duration_threshold(self._report, threshold)

    def _advance(self, count):
        if self.cancel.is_set():
            raise CancelledError()
        if count:
            with self._lock:
                self._done += count

    def run(self):
        if self.cancel.is_set() or not self.ds.cameras:
            return
        with self._lock:
            self._state = "running"
        try:
            result = _working_copy(self._report)
            scan_video(self.ds, result, advance=self._advance)
            coverage = result["coverage"]["video"]
            complete = coverage["checked"] == coverage["windows"] and (
                coverage["windows"] > 0 or self.ds.info["total_episodes"] == 0
            )
            with self._lock:
                # A threshold may have changed while the decoder processed its private snapshot.
                self._report = with_duration_threshold(result, self._report["config"]["duration_pct"])
                self._state = "complete" if complete else "partial"
        except CancelledError:
            return  # Session already discarded.
        except Exception as exc:
            # Preserve the usable base results even when a decoder fails unexpectedly.
            with self._lock:
                self._error = str(exc)[:300] or type(exc).__name__
                self._state = "failed"
