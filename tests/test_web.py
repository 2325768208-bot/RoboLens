"""Optional Web tests, run with the web and test extras installed."""

import json
import re
from hashlib import sha256

import pytest

httpx = pytest.importorskip("httpx")
pytest.importorskip("fastapi")
from robolens import analyze, open_dataset
from robolens.web import create_app
from scripts.generate_sample import generate

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def client():
    transport = httpx.ASGITransport(app=create_app())
    async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1:8765") as api:
        html = (await api.get("/")).text
        token = re.search('name="robolens" content="([0-9a-f]+)"', html)
        api.headers["x-robolens"] = token[1]
        yield api


async def test_assets_local_and_read_only(client):
    html = await client.get("/")
    assert "frame-ancestors 'none'" in html.headers["content-security-policy"]
    assets = re.findall(r'(?:href|src)="(/assets/[^"]+)"', html.text)
    assert len(assets) >= 2
    for url in assets:
        assert (await client.get(url)).status_code == 200
    assert (await client.get("/api/start")).json()["initial"] is None
    assert (await client.get("/meta/info.json")).status_code == 404
    assert (await client.get("/docs")).status_code == 404


@pytest.mark.parametrize("headers", [
    {"host": "example.org:8765"}, {"origin": "https://example.org"},
    {"x-robolens": ""}, {"sec-fetch-site": "cross-site"},
])
async def test_deny_unrelated_origin_or_missing_header(client, headers):
    assert (await client.post("/api/folders", json={}, headers=headers)).status_code == 403


async def test_open_and_curve_use_same_indices_as_cli(client, tmp_path):
    folder = tmp_path / "轨迹 示例"
    generate(folder, timing=True)

    def snapshot():
        return {p: sha256(p.read_bytes()).hexdigest() for p in folder.rglob("*") if p.is_file()}

    before = snapshot()
    listing = (await client.post("/api/folders", json={"path": str(tmp_path)})).json()
    assert listing["items"] == [{"name": folder.name, "path": str(folder), "dataset": True}]
    data = (await client.post("/api/open", json={"path": str(folder)})).json()
    expected = analyze(open_dataset(folder)).to_dict()
    assert data["report"]["summary"] == expected["summary"]
    assert data["episodeTasks"]["1"] == ["return cube"]
    endpoint = "/api/frames/" + data["id"]
    frames = (await client.get(endpoint + "/1")).json()
    assert len(frames["times"]) == 60 and frames["times"][9] == frames["times"][10]
    assert frames["values"]["action"][28][1] > 30
    assert len(frames["values"]["observation.state"]) == 60
    assert (await client.get(endpoint + "/999")).status_code == 404
    assert snapshot() == before


async def test_config_and_bad_input(client, dataset):
    args = {"path": str(dataset)}
    assert (await client.post("/api/open", json={"path": " " })).status_code == 400
    for config in [{"min_steps": 1}, {"unrecognized": 5}]:
        assert (await client.post("/api/open", json={**args, "config": config})).status_code == 400
    response = await client.post("/api/open", json={**args, "config": {"short_s": 10}})
    assert response.json()["report"]["summary"]["event_counts"]["SHORT001"] == 3
    assert (await client.get("/api/frames/expired/0")).status_code == 404


async def test_invalid_indices_and_nonfinite_gaps(client, tmp_path):
    folder = tmp_path / "broken"
    generate(folder, broken=True)
    obj = (await client.post("/api/open", json={"path": str(folder)})).json()
    uri = "/api/frames/" + obj["id"]
    assert (await client.get(uri + "/0")).status_code == 400
    assert (await client.get(uri + "/1")).json()["values"]["action"][0][1] is None
    assert (await client.get(uri + "/2")).status_code == 400


async def test_empty_catalog(client, dataset):
    path = dataset / "meta/info.json"
    info = json.loads(path.read_text())
    info.update(total_episodes=0, total_frames=0)
    path.write_text(json.dumps(info))
    (dataset / "meta/episodes").rename(dataset / "archived")
    response = await client.post("/api/open", json={"path": str(dataset)})
    data = response.json()["report"]
    assert data["episodes"] == []
    assert "episodes" in data["coverage"]["unchecked"]


async def test_deep_review_reopen_exports_and_source_hashes(client, tmp_path, monkeypatch):
    pytest.importorskip("av")
    from scripts.generate_video import create
    from robolens.cli import main
    monkeypatch.setenv("ROBOLENS_STATE_DIR", str(tmp_path / "state"))
    root = tmp_path / "film"
    create(root)
    def snapshot():
        return {p: sha256(p.read_bytes()).digest() for p in root.rglob("*") if p.is_file()}
    before = snapshot()
    args = {"path": str(root)}
    w = (await client.post("/api/open", json=args)).json()
    assert w["report"]["coverage"]["video"]["matched_frames"] == 243
    assert not (tmp_path / "state").exists()
    key = w["id"]
    assert len((await client.get(f"/api/clip/{key}/1/48")).json()) == 2
    assert (await client.get(f"/api/clip/{key}/1/60")).status_code == 400
    uri = "/api/review/" + key
    edit = {"episode": 1, "decision": "exclude", "note": "=1+1"}
    for bad in [dict(start=1), dict(start=40, end=2), dict(start=2, end=60),
                dict(episode=5), dict(decision="delete")]:
        assert (await client.post(uri, json={**edit, **bad})).status_code == 400
    assert len((await client.post(uri, json=edit)).json()) == 1
    edit.update(start=24, end=36, decision="review", note="<script>oops</script>")
    assert len((await client.post(uri, json=edit)).json()) == 2
    edit.update(decision="keep")
    assert len((await client.post(uri, json=edit)).json()) == 2
    restored = (await client.post("/api/open", json=args)).json()
    assert restored["report"]["reviews"][1]["decision"] == "keep"
    async def export(fmt):
        return (await client.get(f"/api/export/{key}/{fmt}")).json()["text"]
    html = await export("html")
    assert "<script>" not in html and "&lt;script&gt;" in html
    assert "'=1+1" in await export("selection")
    assert "VID006" in await export("csv")
    assert len(json.loads(await export("json"))["reviews"]) == 2
    target = tmp_path / "out.csv"
    assert main(["analyze", str(root), "--reviews", "--format", "selection", "-o", str(target)]) == 1
    assert "segment,24,36,,keep" in target.read_text()
    assert len((await client.post(uri, json={**edit, "decision": "remove"})).json()) == 1
    assert snapshot() == before
    monkeypatch.setenv("ROBOLENS_STATE_DIR", str(root / "hidden"))
    assert (await client.post(uri, json=edit)).status_code == 400
    assert not (root / "hidden").exists()


async def test_automatic_small_and_partial(client, tmp_path):
    pytest.importorskip("av")
    from scripts.generate_video import create, OTHER
    root = tmp_path / "auto"
    create(root)
    w = (await client.post("/api/open", json={"path": str(root)})).json()
    assert w["scan"] == {"state": "complete", "done": 244, "total": 244, "error": None}
    assert w["report"]["summary"]["event_counts"]["VID006"] == 1
    open_dataset(root).episodes[0].videos[OTHER].path.write_bytes(b"invalid")
    partial = (await client.post("/api/open", json={"path": str(root)})).json()
    assert partial["scan"]["state"] == "partial"
    assert partial["scan"]["done"] == 122
    assert partial["report"]["summary"]["video_errors"] == 3
    assert partial["report"]["coverage"]["unchecked"]


async def test_background_snapshot_and_export(client, tmp_path, monkeypatch):
    import asyncio
    import threading
    from robolens import scan
    pytest.importorskip("av")
    from scripts.generate_video import create
    root = tmp_path / "async"
    create(root)
    monkeypatch.setattr(scan, "INLINE_FRAMES", 243)
    started, release = threading.Event(), threading.Event()
    real = scan.scan_video

    def wait_for_reader(ds, report, advance):
        def step(delta):
            advance(delta)
            if delta and not started.is_set():
                started.set()
                assert release.wait(5)
        real(ds, report, advance=step)

    monkeypatch.setattr(scan, "scan_video", wait_for_reader)
    try:
        w = (await client.post("/api/open", json={"path": str(root)})).json()
        assert w["scan"]["state"] == "queued"
        key = w["id"]
        assert await asyncio.to_thread(started.wait, 3)
        uri = "/api/scan/" + key
        pending = (await client.get(uri)).json()
        assert pending["scan"]["state"] == "running" and pending["scan"]["done"] == 1
        assert "report" not in pending and "video" not in w["report"]["coverage"]
        update = (await client.post(f"/api/duration/{key}", json={"threshold": 15})).json()
        assert update["scan"] == pending["scan"] and update["report"]["config"]["duration_pct"] == 15
        assert (await client.get(f"/api/frames/{key}/1")).status_code == 200
        assert (await client.get(f"/api/export/{key}/json")).status_code == 409
    finally:
        release.set()
    last = 0
    for _ in range(200):
        reply = (await client.get(uri)).json()
        assert last <= reply["scan"]["done"] <= 244
        last = reply["scan"]["done"]
        if reply["scan"]["state"] == "complete":
            break
        await asyncio.sleep(.02)
    assert last == 244
    assert reply["report"]["config"]["duration_pct"] == 15
    assert reply["report"]["summary"]["event_counts"]["VID006"] == 1
    assert (await client.get(f"/api/export/{key}/html")).status_code == 200


async def test_cancel_job_and_allow_retry(client, dataset, monkeypatch):
    import asyncio
    import threading
    from robolens import scan
    from concurrent.futures import CancelledError
    monkeypatch.setattr(scan, "INLINE_BYTES", 1)
    started, stopped, release = (threading.Event() for _ in range(3))

    def blocked(ds, report, advance):
        started.set()
        assert release.wait(5)
        try:
            advance(0)
        except CancelledError:
            stopped.set()
            raise

    monkeypatch.setattr(scan, "scan_video", blocked)
    args = {"path": str(dataset)}
    key = (await client.post("/api/open", json=args)).json()["id"]
    try:
        assert await asyncio.to_thread(started.wait, 3)
        assert (await client.post("/api/close/" + key)).status_code == 200
    finally:
        release.set()
    assert await asyncio.to_thread(stopped.wait, 2)
    assert (await client.get("/api/scan/" + key)).status_code == 404
    def failed(ds, report, advance):
        raise RuntimeError("decoder unavailable")
    monkeypatch.setattr(scan, "scan_video", failed)
    monkeypatch.setattr(scan, "INLINE_BYTES", 10000)
    retry = (await client.post("/api/open", json=args)).json()
    assert retry["scan"]["state"] == "failed"
    assert retry["scan"]["error"] == "decoder unavailable"
    assert (await client.get("/api/export/" + retry["id"] + "/csv")).status_code == 409


async def test_no_camera_never_starts_video_job(client, tmp_path):
    root = tmp_path / "no-camera"
    generate(root)
    w = (await client.post("/api/open", json={"path": str(root)})).json()
    assert w["scan"]["state"] == "none"
    assert "video" not in w["report"]["coverage"]


async def test_export_refuses_a_stale_result(client, tmp_path):
    root = tmp_path / "stale"
    generate(root)
    key = (await client.post("/api/open", json={"path": str(root)})).json()["id"]
    info = root / "meta/info.json"
    info.write_bytes(info.read_bytes() + b" ")
    response = await client.get(f"/api/export/{key}/html")
    assert response.status_code == 400 and "已变化" in response.json()["detail"]


async def test_native_v21_open_and_stale_export(client, make_v21):
    pytest.importorskip("av")
    root = make_v21(qpos=True, video=True)
    w = (await client.post("/api/open", json={"path": str(root)})).json()
    key = w["id"]
    assert w["scan"]["state"] == "complete"
    assert w["report"]["dataset"]["codebase_version"] == "v2.1"
    assert w["report"]["dataset"]["signal_sources"]["action"] == "action.qpos"
    frames = (await client.get(f"/api/frames/{key}/2")).json()
    assert len(frames["values"]["action"]) == 13 and frames["labels"]["action"][0] == "joint"
    assert (await client.get(f"/api/clip/{key}/2/12")).json()[0]["images"][0]
    for fmt in ("html", "md"):
        text = (await client.get(f"/api/export/{key}/{fmt}")).json()["text"]
        assert "v2.1" in text and "action.qpos" in text
    with (root / "meta/episodes.jsonl").open("a") as f:
        f.write("\n")
    response = await client.get(f"/api/export/{key}/json")
    assert response.status_code == 400 and "数据集已变化" in response.json()["detail"]


async def test_clean_copy_progress_and_no_overwrite(client,tmp_path,make_v21):
    import asyncio
    pytest.importorskip("numpy")
    root = make_v21()
    key = (await client.post("/api/open", json={"path":str(root)})).json()["id"]
    target = tmp_path/"裁剪 副本"

    async def submit(path):
        r=await client.post(f"/api/clean/{key}",json={
            "output":str(path), "changes":[{"episode":0,"delete":True},{"episode":1,"first":2,"last":6}]})
        job = r.json()["job"]
        for _ in range(100):
            data = (await client.get(f"/api/clean/{job}")).json()
            if data["state"]!="running":
                return data
            await asyncio.sleep(0.02)
        pytest.fail("clean job did not finish")
    assert (await submit(root/"dest"))["state"]=="failed"
    result=await submit(f'"{target}"')
    assert result["state"]=="complete" and result["frames"]==18 and result["done"]==2
    assert (await submit(target))["state"]=="failed"
    assert (await client.get("/api/clean/missing")).status_code==404


async def test_batch_preview_analysis_clip_report_and_review(client, tmp_path, make_v21, monkeypatch):
    import shutil
    pytest.importorskip("av")
    monkeypatch.setenv("ROBOLENS_STATE_DIR", str(tmp_path / "state"))
    template = make_v21(video=True)
    root = tmp_path / "runs"
    for name in ("a", "b"):
        shutil.copytree(template, root / name / "dataset")
    args = {"path": str(root), "discover": True}
    preview = (await client.post("/api/open", json=args)).json()
    assert "id" not in preview and len(preview["candidates"]) == 2
    args["sources"] = [c["path"] for c in preview["candidates"]]
    w = (await client.post("/api/open", json=args)).json()
    assert len(w["report"]["episodes"]) == 6 and w["scan"]["state"] == "complete"
    assert w["report"]["coverage"]["video"]["checked"] == 6
    key = w["id"]
    assert len((await client.get(f"/api/frames/{key}/4")).json()["times"]) == 12
    clip = (await client.get(f"/api/clip/{key}/4/0")).json()
    assert clip[0]["images"][0] and not clip[0]["error"]
    mark = {"episode": 4, "decision": "keep"}
    assert (await client.post(f"/api/review/{key}", json=mark)).json()[0]["episode"] == 4
    report = json.loads((await client.get(f"/api/export/{key}/json")).json()["text"])
    assert report["episodes"][4]["source"] == "b/dataset"
    assert report["episodes"][4]["source_episode"] == 1
    selection = (await client.get(f"/api/export/{key}/selection")).json()["text"]
    assert selection.splitlines()[5].endswith(",b/dataset,1")
    assert report["reviews"][0]["episode"] == 4
    assert (await client.post("/api/open", json={**args, "sources": ["../state"]})).status_code == 400


async def test_batch_duration_threshold_updates_without_reopening(client, tmp_path, make_v21, monkeypatch):
    import shutil
    from robolens import Config
    from robolens.batch import open_batch

    root = tmp_path / "runs"
    template = make_v21()
    for name in ("a", "b", "c"):
        shutil.copytree(template, root / name)
    paths = ["a", "b", "c"]
    w = (await client.post("/api/open", json={"path": str(root), "sources": paths})).json()
    key = w["id"]
    original = w["report"]
    assert all(e["duration_compare"]["direction"] is None for e in original["episodes"])
    expected = analyze(open_batch(root, paths), Config(duration_pct=5)).to_dict()
    monkeypatch.setattr("robolens.web.analyze", lambda *_: pytest.fail("unexpected reanalysis"))
    uri = f"/api/duration/{key}"
    for invalid in [0, -1, True, "10"]:
        assert (await client.post(uri, json={"threshold": invalid})).status_code == 422
    for pct in [5, 5, 20, 5]:
        update = (await client.post(uri, json={"threshold": pct})).json()
        assert update["scan"] == w["scan"]
        for field in ("summary", "episodes", "config"):
            assert update["report"][field] == (expected if pct == 5 else original)[field]
    exported = json.loads((await client.get(f"/api/export/{key}/json")).json()["text"])
    assert exported["config"]["duration_pct"] == 5
    assert exported["summary"]["event_counts"]["DUR001"] == 6
    assert exported["episodes"][3]["duration_compare"]["direction"] == "short"
    assert exported["episodes"][5]["duration_compare"]["direction"] == "long"


async def test_quoted_path_and_drive_listing(client, tmp_path, monkeypatch):
    import os

    drives = ["C:\\", "D:\\"]
    monkeypatch.setattr(os, "listdrives", lambda: drives, raising=False)
    root = tmp_path / "示教 样本"
    generate(root)
    listing = (await client.post("/api/folders", json={"path": f'"{tmp_path}"'})).json()
    assert listing["drives"] == drives
    assert listing["items"][0]["path"] == str(root)
    response = await client.post("/api/open", json={"path": f' "{root}" '})
    assert response.status_code == 200
    report = response.json()["report"]
    assert report["episodes"][0]["file"] == "data/chunk-000/file-000.parquet"
    assert (await client.post("/api/open", json={"path": '""'})).status_code == 400
