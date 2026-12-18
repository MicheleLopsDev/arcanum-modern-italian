"""Generate the launcher reference from the finished runtime archives."""
import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGETS = {"windows-x86_64", "linux-x86_64", "macos-arm64", "macos-x86_64"}
MANIFEST = "ArcanumModern/manifest.json"


def entry(path, version, revision):
    with zipfile.ZipFile(path) as archive:
        if MANIFEST not in archive.namelist():
            return None  # WorldEd and dependency sources are separate downloads.
        raw = archive.read(MANIFEST)
        meta = json.loads(raw)
        if (meta["version"] != version or meta["revision"] != revision
                or meta["launcher_format"] != 1 or meta["includes_game_data"] is not False
                or meta["working_tree_modified"] is not False
                or not re.fullmatch(r"[a-zA-Z0-9_-][a-zA-Z0-9_.-]*\.zip", path.name)):
            raise ValueError(f"Incompatible package: {path}")
        files = meta["sha256"]
        if (len(files) + 1 != len(archive.infolist())
                or set(archive.namelist()) != set(files) | {MANIFEST}):
            raise ValueError(f"Incomplete manifest: {path}")
        for name, digest in files.items():
            with archive.open(name) as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                    raise ValueError(f"Checksum mismatch: {path} / {name}")
        engine = next(n for n in files if n in ("arcanum-modern", "arcanum-modern.exe")
                      or n.endswith("/MacOS/Arcanum Community Edition"))
        binary = archive.read(engine)
        for image in ("modern-ui/confirmation.png", "modern-ui/gamepad-wheel.png"):
            if image in files or (ROOT / "game" / image).read_bytes() not in binary:
                raise ValueError(f"Expected embedded artwork: {path} / {image}")
    with path.open("rb") as stream:
        return dict(target=meta["target"], archive=path.name, size=path.stat().st_size,
                    sha256=hashlib.file_digest(stream, "sha256").hexdigest(),
                    manifest_sha256=hashlib.sha256(raw).hexdigest())


def make_index(paths, revision):
    header = (ROOT / "source/src/ui/modern_version.h").read_text()
    version = re.search(r'ARCANUM_RENAISSANCE_VERSION "([0-9.]+)"', header)[1]
    packages = [item for path in sorted(paths) if (item := entry(path, version, revision))]
    if len(packages) != len(TARGETS) or {p["target"] for p in packages} != TARGETS:
        raise ValueError("Expected exactly one runtime per platform")
    return dict(format=1, tag="v" + version, packages=packages)


if __name__ == "__main__":
    dist = Path(sys.argv[1])
    index = make_index(dist.glob("*.zip"), sys.argv[2])
    if len(sys.argv) > 3 and sys.argv[3] != index["tag"]:
        raise ValueError("Release tag differs from package version")
    (dist / "renaissance-update.json").write_text(json.dumps(index, indent=2) + "\n", encoding="ascii")
