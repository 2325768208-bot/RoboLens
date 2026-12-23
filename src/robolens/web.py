"""Local-only UI. No dataset files are served as static assets."""

from __future__ import annotations

import os
import re
import secrets
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from dataclasses import asdict
from importlib.metadata import version
from pathlib import Path
from threading import Lock

import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StrictBool, StrictInt

from .batch import discover, open_batch
from .scan import VideoScan
from .reports import render
from .reviews import fingerprint, reviews

from .video import clip
from .analysis import Config, analyze
from .reader import INFO, READ_ERRORS, Dataset, finite, open_dataset

STATIC = Path(__file__).with_name("static")


class OpenRequest(BaseModel):
    path: str
    config: dict | None = None
    discover: StrictBool = False
    sources: list[str] | None = None


class DurationRequest(BaseModel):
    threshold: float = Field(strict=True, gt=0, le=1e30)


class ReviewRequest(BaseModel):
    episode: StrictInt
    start: StrictInt | None = None
    end: StrictInt | None = None
    decision: str
    note: str = Field("", max_length=2000)


class Edit(BaseModel):
    episode: StrictInt
    delete: StrictBool = False
    first: StrictInt | None = None
    last: StrictInt | None = None


class CleanRequest(BaseModel):
    output: str = Field(min_length=1)
    changes: list[Edit] = Field(min_length=1)


class FolderRequest(BaseModel):
    path: str = "."


def _pasted_path(value: str) -> str:
    # Explorer's “Copy as path” includes the double quotes.
    text = value.strip()
    if len(text) >= 2 and text[0] == text[-1] == '"':
        return text[1:-1]
    return value


def _drives() -> list[str]:
    # Python 3.12+ on Windows. Older versions still accept typed paths.
    try:
        return os.listdrives() if hasattr(os, "listdrives") else []
    except OSError:
        return []


def _directory(value: str) -> Path:
    value = _pasted_path(value)
    if not value.strip():
        raise ValueError("请选择数据集目录")
    path = Path(value).expanduser().resolve()
    if not path.is_dir():
        raise ValueError("目录不存在或无法读取")
    return path


def _labels(ds: Dataset) -> dict:
    labels = {}
    for key in ds.signals:
        spec = ds.info["features"][ds.source_name(key)]
        names = spec.get("names")
        if isinstance(names, dict):
            names = names.get("motors")
        if len(spec["shape"]) != 1:
            continue
        n = spec["shape"][0]
        if n > 1024:
            continue
        if not isinstance(names, list) or len(names) != n or not all(isinstance(x, str) for x in names):
            names = [f"{key}[{i}]" for i in range(n)]
        labels[key] = names
    return labels


def _points(ds: Dataset, number: int) -> dict:
    ep = ds.episodes.get(number)
    if ep is None:
        raise HTTPException(404, "示教编号不存在")
    if ep.path not in ds.row_counts or ep.path.resolve() != ep.path:
        raise ValueError("数据分片不可用，请重新检查数据集")
    labels = _labels(ds)
    if not labels:
        raise ValueError("该示教没有可绘制的一维动作或状态向量")
    values = {key: [] for key in labels}
    times = []
    for row in ds.frames(number):
        if row.get("frame_index") != len(times) or row["index"] != ep.start + len(times):
            raise ValueError("行号或帧号不连续，无法可靠定位曲线")
        t = row.get("timestamp")
        times.append(t if finite(t) else None)
        for key, names in labels.items():
            raw = row.get(key)
            if not isinstance(raw, list):
                raw = [raw]
            if len(raw) != len(names):
                raw = [None] * len(names)
            values[key].append([v if finite(v) else None for v in raw])
    if not times or len(times) != ep.length or len(times) != ep.stop - ep.start:
        raise ValueError("没有可读取的帧，或帧数与元数据不符")
    return {"times": times, "values": values, "labels": labels}


def create_app(initial: str | None = None) -> FastAPI:
    worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="robolens-video")
    cleaner = ThreadPoolExecutor(max_workers=1, thread_name_prefix="robolens-export")
    jobs = OrderedDict()
    sessions: OrderedDict[str, VideoScan] = OrderedDict()
    lock = Lock()

    @asynccontextmanager
    async def lifespan(app):
        try:
            yield
        finally:
            with lock:
                for session in sessions.values():
                    session.cancel.set()
            worker.shutdown(wait=False, cancel_futures=True)
            cleaner.shutdown(wait=False, cancel_futures=True)

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    token = secrets.token_hex(24)

    @app.middleware("http")
    async def local_only(request: Request, call_next):
        host = request.headers.get("host", "")
        origin = request.headers.get("origin")
        if (not re.fullmatch(r"(127\.0\.0\.1|localhost)(:\d{1,5})?", host)
                or origin and origin != "http://" + host
                or (request.url.path.startswith("/api/") and request.headers.get("sec-fetch-site") == "cross-site")
                or request.url.path.startswith("/api/") and request.headers.get("x-robolens") != token):
            return JSONResponse({"detail": "请从本机 RoboLens 页面访问"}, status_code=403)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:;"
            " frame-ancestors 'none'; base-uri 'none'; object-src 'none'"
        )
        return response

    @app.get("/", response_class=HTMLResponse)
    def shell():
        return (STATIC / "index.html").read_text(encoding="utf8").replace("__LOCAL_TOKEN__", token)

    @app.get("/api/start")
    def start():
        return {"version": version("robolens"), "initial": initial, "cwd": str(Path.cwd()),
                "defaults": asdict(Config()), "durationUpdates": True}

    @app.post("/api/folders")
    def folders(body: FolderRequest):
        try:
            folder = _directory(body.path)
            items = []
            for child in folder.iterdir():
                try:
                    if not child.name.startswith(".") and child.is_dir():
                        items.append({"name": child.name, "path": str(child),
                                      "dataset": (child / INFO).is_file()})
                except PermissionError:
                    # A protected system folder must not block browsing a drive root.
                    continue
            return {"path": str(folder), "parent": str(folder.parent),
                    "drives": _drives(), "drive": folder.anchor,
                    "dataset": (folder / INFO).is_file(),
                    "items": sorted(items, key=lambda item: item["name"].casefold())}
        except (ValueError, OSError, RuntimeError) as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.post("/api/open")
    def load(body: OpenRequest):
        try:
            config = Config(**(body.config or {}))
            folder = _directory(body.path)
            if body.sources is not None:
                ds = open_batch(folder, body.sources)
            elif body.discover and not (folder / INFO).is_file():
                return discover(folder)
            else:
                ds = open_dataset(folder)
            result = analyze(ds, config)
            report = result.to_dict()
            report["robolens_version"] = version("robolens")
            report["name"] = folder.name
            identity = fingerprint(ds)
            report["reviews"] = reviews(ds, identity)
            session = VideoScan(ds, report, identity)
            if not session.background:
                session.run()
            scan, report = session.snapshot()
            key = secrets.token_hex(12)
            data = {"id": key, "name": folder.name, "path": str(folder),
                    "report": report, "scan": scan, "tasks": ds.tasks,
                    "episodeTasks": {i: ep.tasks for i, ep in ds.episodes.items()},
                    "episodeLengths": {i: ep.length for i, ep in ds.episodes.items()},
                    "labels": _labels(ds)}
            if ds.sources:
                data["sources"] = [s.root.relative_to(folder).as_posix() for s in ds.sources]
            response = JSONResponse(data)
        except (*READ_ERRORS, RuntimeError) as exc:
            raise HTTPException(400, f"无法分析数据集 · {exc}") from exc
        with lock:
            sessions[key] = session
            if len(sessions) > 6:
                _, old = sessions.popitem(last=False)
                old.cancel.set()
            if session.background:
                worker.submit(session.run)
        return response

    def lookup(key: str):
        with lock:
            session = sessions.get(key)
            if session is None:
                raise HTTPException(404, "分析会话已过期，请重新打开数据集")
            sessions.move_to_end(key)
            return session

    @app.post("/api/duration/{key}")
    def duration(key: str, body: DurationRequest):
        session = lookup(key)
        session.set_duration(body.threshold)
        scan, report = session.snapshot()
        return JSONResponse({"scan": scan, "report": report})

    @app.get("/api/scan/{key}")
    def progress(key: str):
        session = lookup(key)
        scan, report = session.snapshot()
        if scan["state"] in ("complete", "partial"):
            return JSONResponse({"scan": scan, "report": report})
        return {"scan": scan}

    @app.post("/api/close/{key}")
    def close_session(key: str):
        with lock:
            session = sessions.pop(key, None)
            if session is not None:
                session.cancel.set()
        return {"closed": True}

    @app.get("/api/clip/{key}/{number}/{start}")
    def playback(key: str, number: int, start: int):
        try:
            return JSONResponse(clip(lookup(key).ds, number, start))
        except (*READ_ERRORS, RuntimeError) as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.get("/api/frames/{key}/{number}")
    def frames(key: str, number: int):
        ds = lookup(key).ds
        try:
            return JSONResponse(_points(ds, number))
        except (*READ_ERRORS, KeyError, RuntimeError) as exc:
            raise HTTPException(400, f"曲线不可用 · {exc}") from exc

    @app.post("/api/review/{key}")
    def review(key: str, body: ReviewRequest):
        session = lookup(key)
        try:
            return reviews(session.ds, session.identity, body.model_dump())
        except (OSError, ValueError, RuntimeError) as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.post("/api/clean/{key}")
    def clean(key: str, body: CleanRequest):
        from .editing import export_dataset
        session = lookup(key)
        changes = [item.model_dump() for item in body.changes]
        job = secrets.token_hex(12)
        with lock:
            if any(j["state"] == "running" for j in jobs.values()):
                raise HTTPException(409, "已有副本正在导出，请稍后重试")
            if len(jobs) >= 12:
                jobs.popitem(last=False)
            jobs[job] = {"state": "running", "done": 0,
                         "total": len(session.ds.episodes) - sum(c["delete"] for c in changes)}

        def progress(done, total):
            with lock:
                jobs[job].update(done=done, total=total)

        def run():
            try:
                result = export_dataset(session.ds, session.identity, _pasted_path(body.output),
                                        changes, progress)
            except Exception as exc:
                with lock:
                    jobs[job].update(state="failed", error=str(exc)[:500] or "导出失败")
            else:
                with lock:
                    jobs[job].update(state="complete", **result)
        cleaner.submit(run)
        return {"job": job}

    @app.get("/api/clean/{job}")
    def clean_progress(job: str):
        with lock:
            if job not in jobs:
                raise HTTPException(404, "未找到该导出任务")
            return dict(jobs[job])

    @app.get("/api/export/{key}/{fmt}")
    def export(key: str, fmt: str):
        session = lookup(key)
        scan, report = session.snapshot()
        if scan["state"] in ("queued", "running", "failed"):
            raise HTTPException(409, "视频检查未完成，暂时无法导出报告")
        ds, identity = session.ds, session.identity
        try:
            if fingerprint(ds) != identity:
                raise ValueError("数据集已变化，请重新打开后再导出")
            return {"text": render({**report, "reviews": reviews(ds, identity)}, fmt)}
        except (OSError, ValueError, RuntimeError) as exc:
            raise HTTPException(400, str(exc)) from exc

    app.mount("/assets", StaticFiles(directory=STATIC / "assets"), name="assets")
    return app


def serve(initial: str | None, port: int):
    if not 1 <= port <= 65535:
        raise ValueError("端口应在 1–65535 之间")
    if not (STATIC / "index.html").is_file():
        raise ValueError("缺少前端资源，请在 web 目录运行 npm ci 和 npm run build")
    print(f"RoboLens  http://127.0.0.1:{port}   Ctrl+C 停止服务", flush=True)
    uvicorn.run(create_app(initial), host="127.0.0.1", port=port, proxy_headers=False,
                log_level="warning", access_log=False)
