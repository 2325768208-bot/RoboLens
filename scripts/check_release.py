"""Inspect local distributions in place. Print sha256sum-compatible lines on success."""

import argparse
import hashlib
import tarfile
import zipfile
from email.parser import BytesHeaderParser
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
LICENSE_EXPRESSION = "LicenseRef-RoboLens-Attribution-1.0"
ASSETS = {
    "robolens/static/index.html",
    "robolens/static/assets/app.js",
    "robolens/static/assets/index.css",
    "robolens/static/assets/licenses.txt",
    "robolens/static/assets/mark.svg",
}
REQUIRED = ASSETS | {
    "robolens/__init__.py",
    "robolens/cli.py",
    "robolens/demo.py",
    "robolens/scan.py",
    "robolens/v21.py",
    "robolens/editing.py",
    "robolens/web.py",
}
NOTICES = {"LICENSE", "LICENSE.en.md", "NOTICE.md", "THIRD_PARTY.md"}
IMAGES = {
    f"docs/images/{view}-{lang}.png" for view in ("overview", "review") for lang in ("zh", "en")
}
JSON = {
    "docs/public_samples.json",
    "docs/analysis.example.json",
    "web/package.json",
    "web/package-lock.json",
    "web/tsconfig.json",
    "web/.prettierrc.json",
}
SOURCE = (
    NOTICES
    | JSON
    | IMAGES
    | {
        "CITATION.cff",
        "PKG-INFO",
        "MANIFEST.in",
        "web/index.html",
        "web/vite.config.ts",
        "web/playwright.config.ts",
        "docs/analysis.md",
        "docs/public-samples.md",
        "docs/comparison.md",
        "docs/ui-review.md",
        "docs/video.md",
        "docs/release.md",
        "scripts/check_release.py",
        "tests/test_release.py",
        "pyproject.toml",
        "README.md",
        "README.en.md",
        "CHANGELOG.md",
        "SECURITY.md",
        "CONTRIBUTING.md",
        "docs/guide.md",
        "web/src/main.tsx",
        "tests/conftest.py",
        "scripts/generate_sample.py",
        "scripts/prepare_ui_tests.py",
        "examples/pick_and_place.py",
    }
)


METADATA = {"METADATA", "RECORD", "WHEEL", "entry_points.txt", "top_level.txt"}
SDIST_EXTRA = {"setup.cfg"} | {
    "src/robolens.egg-info/" + name
    for name in (
        "PKG-INFO",
        "SOURCES.txt",
        "requires.txt",
        "top_level.txt",
        "entry_points.txt",
        "dependency_links.txt",
    )
}


def validate(names, prefix, wheel):
    """Allow only project files, package metadata and reviewed assets."""
    if len(names) != len(set(names)):
        raise ValueError("Duplicate archive entries")
    runtime = "" if wheel else "src/"
    required = {runtime + name for name in REQUIRED}
    allowed = set()
    extensions = {runtime + "robolens": {".py"}}
    if wheel:
        info = prefix + ".dist-info/"
        required.update(info + name for name in METADATA - {"top_level.txt"})
        required.update(info + "licenses/" + name for name in NOTICES)
        allowed.add(info + "top_level.txt")
    else:
        required.update(SOURCE)
        allowed.update(SDIST_EXTRA)
        extensions.update(
            {
                "scripts": {".py"},
                "tests": {".py"},
                "web/src": {".tsx", ".ts", ".css", ".svg"},
                "web/tests": {".ts"},
            }
        )
    allowed.update(required)
    for name in names:
        entry = PurePosixPath(name)
        if name in allowed:
            continue
        if (
            entry.is_absolute()
            or ".." in entry.parts
            or "\\" in name
            or str(entry) != name
            or entry.name.startswith(".")
            or entry.suffix not in extensions.get(str(entry.parent), set())
        ):
            raise ValueError(f"Unexpected file: {name}")
    missing = required.difference(names)
    if missing:
        raise ValueError(f"Missing files: {sorted(missing)}")


def check_license(metadata, read_notice):
    """Require the approved license in the package headers and the delivered texts."""
    headers = BytesHeaderParser().parsebytes(metadata)
    if headers.get_all("License-Expression") != [LICENSE_EXPRESSION] or "License" in headers:
        raise ValueError("Unexpected License-Expression or legacy License field")
    if sorted(headers.get_all("License-File", [])) != sorted(NOTICES):
        raise ValueError("Unexpected License-File headers")
    for name in NOTICES:
        content = read_notice(name)
        if not content.strip() or content != (ROOT / name).read_bytes():
            raise ValueError(f"Empty or outdated license file: {name}")


def check(path):
    if path.suffix == ".whl":
        with zipfile.ZipFile(path) as archive:
            if archive.testzip() or any(
                (item.external_attr >> 16) & 0o170000 == 0o120000 for item in archive.infolist()
            ):
                raise ValueError("Invalid wheel checksum or link")
            prefix = path.name.rsplit("-", 3)[0]
            validate(archive.namelist(), prefix, True)
            info = prefix + ".dist-info/"
            check_license(
                archive.read(info + "METADATA"),
                lambda name: archive.read(info + "licenses/" + name),
            )
            html = archive.read("robolens/static/index.html")
    elif path.name.endswith(".tar.gz"):
        with tarfile.open(path, "r:gz") as archive:
            root = path.name.removesuffix(".tar.gz")
            names = []
            for member in archive:
                if member.isdir():
                    if member.name != root and not member.name.startswith(root + "/"):
                        raise ValueError("Unexpected source archive root")
                    if ".." in PurePosixPath(member.name).parts:
                        raise ValueError("Unexpected source archive directory")
                    continue
                if not member.isfile() or not member.name.startswith(root + "/"):
                    raise ValueError("Unexpected archive root, link or device")
                names.append(member.name[len(root) + 1 :])
            validate(names, root, False)

            def read(name):
                with archive.extractfile(root + "/" + name) as file:
                    return file.read()

            check_license(read("PKG-INFO"), read)
            html = read("src/robolens/static/index.html")
    else:
        raise ValueError("Expected .whl or .tar.gz")
    if b'name="robolens" content="__LOCAL_TOKEN__"' not in html:
        raise ValueError("Expected an unbound local session template")
    print(hashlib.sha256(path.read_bytes()).hexdigest(), " " + path.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+", type=Path)
    for file in parser.parse_args().paths:
        check(file)
