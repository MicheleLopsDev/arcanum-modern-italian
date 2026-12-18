"""Run the actual released updater code against this build, offline after checkout."""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

GO_LAUNCHERS = {
    "2.3.3": "6306170c3bf586ea97c5e45cd8575349294812e4",
    "2.4.0": "d7ad08099ce94d117a976effe3b87f817e115d8a",
    "2.5.0": "19b25d0d7ae0c1919eb8b930ec125b4d30fd876d",
}
RUST_LAUNCHER = "a2d363803e95891079cd5162c860ee8d053f4213"


def check_go(dist, tag, work):
    shutil.copyfile("tests/legacy_update_test.go", work / "legacy_update_test.go")
    for version, revision in GO_LAUNCHERS.items():
        print(f"Testing launcher {version}", flush=True)
        for file in ("target.go", "install.go", "update.go"):
            source = subprocess.check_output(["git", "show", f"{revision}:tools/launcher/{file}"])
            if file == "target.go":
                source = source.replace(b'import "runtime"', b'import "os"')
                source = source.replace(b"runtime.GOOS", b'os.Getenv("TEST_PLATFORM")')
            (work / file).write_bytes(source)
        env = dict(os.environ, GO111MODULE="off", DIST=str(dist), RELEASE_TAG=tag, OLD_VERSION=version)
        subprocess.run(["go", "test", "-count=1", "-v"], cwd=work, env=env, check=True)


def check_rust(dist, work):
    subprocess.run(["git", "archive", "--format=tar", "-o", str(work / "launcher.tar"),
                    RUST_LAUNCHER, "Cargo.toml", "Cargo.lock", "source/Cargo.toml",
                    "source/src/ui/modern_version.h", "source/src/ui/map_tiles.rs",
                    "shared", "tools/launcher", "tools/uap"], check=True)
    subprocess.run(["tar", "xf", "launcher.tar"], cwd=work, check=True)
    # Both launchers use the same Cargo package version. Never reuse the candidate's binary.
    env = dict(os.environ, CARGO_TARGET_DIR=str(work / "target"),
               RENAISSANCE_LAUNCHER_PACKAGE=str(dist / "ArcanumModern-linux-x64.zip"))
    subprocess.run(["cargo", "test", "--locked", "--release", "-p", "renaissance-launcher",
                    "distributed_package"], cwd=work, env=env, check=True)


if __name__ == "__main__":
    if sys.argv[1] == "--revisions":
        print(*GO_LAUNCHERS.values(), RUST_LAUNCHER)
    else:
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(sys.argv[1]).resolve()
            check_go(directory, sys.argv[2], Path(tmp))
            check_rust(directory, Path(tmp))
