"""Keep the public walkthrough and the contents of both archives reproducible."""

import io
import re
import tarfile
import zipfile
from pathlib import Path

import pytest

from conftest import make_link
from scripts import check_release as release

ROOT = Path(__file__).resolve().parents[1]


def test_documentation_files_and_readme_anchors():
    for source in [*ROOT.glob("*.md"), *(ROOT / "docs").glob("*.md")]:
        text = source.read_text(encoding="utf-8")
        paths = re.findall(r'\]\(([^)]+)\)|<img src="([^"]+)"', text)
        for markdown, image in paths:
            href = markdown or image
            if href.startswith(("https://", "http://")):
                continue
            path, _, anchor = href.partition("#")
            target = (source.parent / path).resolve() if path else source
            assert ROOT in target.parents and target.is_file(), (source, href)
            if anchor:
                headings = re.findall(r"^#+ (.+)$", target.read_text(encoding="utf-8"), re.M)
                assert anchor in [s.lower().replace(" ", "-") for s in headings], (source, href)


def test_source_distribution_allowlist():
    files = list(release.SOURCE) + ["src/" + name for name in release.REQUIRED]
    release.validate(files, "robolens-1", False)
    for path in (
        "work/reviews.sqlite3",
        "docs/images/private.png",
        "src/robolens/.env",
        "docs/report.json",
        "scripts/key.pem",
        "web/src/../extra.ts",
        "/tmp/model.py",
        "src/robolens/static/assets/debug.js",
        "tests/camera.mp4",
        "src/private.py",
    ):
        with pytest.raises(ValueError, match="Unexpected file"):
            release.validate([*files, path], "robolens-1", False)
    with pytest.raises(ValueError, match="Duplicate"):
        release.validate([*files, "README.md"], "robolens-1", False)
    for missing in ("CITATION.cff", "web/package-lock.json", "docs/images/review-en.png"):
        with pytest.raises(ValueError, match="Missing files"):
            release.validate([p for p in files if p != missing], "robolens-1", False)


@pytest.mark.parametrize("wheel", [True, False], ids=["wheel", "sdist"])
def test_distribution_metadata_and_notices(tmp_path, wheel):
    path = tmp_path / ("robolens-1-py3-none-any.whl" if wheel else "robolens-1.tar.gz")
    info = "robolens-1.dist-info/"
    notices = info + "licenses/" if wheel else ""
    metadata = info + "METADATA" if wheel else "PKG-INFO"
    runtime = "" if wheel else "src/"
    files = {runtime + name: b"" for name in release.REQUIRED}
    extras = [info + name for name in release.METADATA] if wheel else release.SOURCE
    files.update({name: b"" for name in extras})
    files[metadata] = (
        b"License-Expression: LicenseRef-RoboLens-Attribution-1.0\n"
        b"License-File: LICENSE\nLicense-File: LICENSE.en.md\n"
        b"License-File: NOTICE.md\nLicense-File: THIRD_PARTY.md\n"
    )
    for name in release.NOTICES:
        files[notices + name] = (ROOT / name).read_bytes()
    html = runtime + "robolens/static/index.html"
    files[html] = b'<meta name="robolens" content="__LOCAL_TOKEN__">'

    def check():
        if wheel:
            with zipfile.ZipFile(path, "w") as archive:
                for name, content in files.items():
                    archive.writestr(name, content)
        else:
            with tarfile.open(path, "w:gz") as archive:
                for name, content in files.items():
                    member = tarfile.TarInfo("robolens-1/" + name)
                    member.size = len(content)
                    archive.addfile(member, io.BytesIO(content))
        release.check(path)

    check()
    required = [notices + name for name in release.NOTICES]
    for missing in [runtime + "robolens/static/assets/licenses.txt", *required]:
        with pytest.raises(ValueError, match="Missing files"):
            release.validate([n for n in files if n != missing], "robolens-1", wheel)
    for name, replacement, error in (
        (html, b"bound-session", "unbound"),
        (metadata, b"License-Expression: MIT\n", "License-Expression"),
        (metadata, files[metadata].replace(b"License-File: LICENSE\n", b""), "License-File"),
        (notices + "LICENSE", b" ", "Empty"),
        (notices + "NOTICE.md", b"License pending", "outdated"),
    ):
        original, files[name] = files[name], replacement
        with pytest.raises(ValueError, match=error):
            check()
        files[name] = original


def test_readme_walkthrough(tmp_path, monkeypatch):
    av = pytest.importorskip("av")
    pytest.importorskip("PIL")
    if "libx264" not in av.codecs_available:
        pytest.skip("The screenshot example needs libx264")
    from examples import pick_and_place
    from robolens import analyze, open_dataset
    from robolens.quality import scan_video

    target = tmp_path / "Pick-and-Place"
    monkeypatch.setattr("sys.argv", ["pick_and_place.py", str(target)])
    pick_and_place.main()
    for path in (target, target / "nested"):
        monkeypatch.setattr("sys.argv", ["pick_and_place.py", str(path)])
        with pytest.raises(SystemExit) as err:
            pick_and_place.main()
        assert err.value.code == 2
    assert not (target / "nested").exists()
    ds = open_dataset(target)
    report = analyze(ds).to_dict()
    scan_video(ds, report)
    assert len(report["episodes"]) == 36
    assert report["coverage"]["video"]["matched_frames"] == 5762
    assert report["summary"]["timing_errors"] == 1
    assert report["summary"]["event_counts"]["DUR001"] == 5
    events = {e["rule"]: e for e in report["episodes"][2]["events"]}
    freeze = events["VID006"]
    assert (freeze["start_frame"], freeze["end_frame"]) == (37, 47)
    assert freeze["peer_motion"][0]["changed"] == 10
    assert events["MOVE001"]["channel"] == 1


@pytest.mark.parametrize("script", ["generate_sample.py", "generate_video.py"])
def test_sample_scripts_reject_output_in_dataset(tmp_path, monkeypatch, capsys, script):
    import runpy

    source = tmp_path / "data"
    (source / "meta").mkdir(parents=True)
    (source / "meta/info.json").write_text("{}")
    alias = tmp_path / "link"
    make_link(alias, source, target_is_directory=True)
    monkeypatch.setattr("sys.argv", [script, str(alias / "nested")])
    with pytest.raises(SystemExit) as err:
        runpy.run_path(str(ROOT / "scripts" / script), run_name="__main__")
    assert err.value.code == 2
    assert "outside the source dataset" in capsys.readouterr().err
    assert not (source / "nested").exists()
