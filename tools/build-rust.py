"""Build the two desktop tools with the same target and dependency lockfile."""
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def target_triple(target, macos_arch):
    return {
        "linux": "x86_64-unknown-linux-gnu",
        "macos": {"arm64": "aarch64-apple-darwin", "x86_64": "x86_64-apple-darwin"}[macos_arch],
        "windows": "x86_64-pc-windows-msvc" if os.name == "nt" else "x86_64-pc-windows-gnu",
    }[target]


def cargo_binary(package, destination, target, macos_arch, test_destination=None):
    triple = target_triple(target, macos_arch)
    env = os.environ.copy()
    if triple.endswith("-windows-gnu"):
        env.setdefault("CARGO_TARGET_X86_64_PC_WINDOWS_GNU_LINKER", "x86_64-w64-mingw32-gcc")
    elif triple.endswith("-windows-msvc"):
        env["CARGO_TARGET_X86_64_PC_WINDOWS_MSVC_RUSTFLAGS"] = "-C target-feature=+crt-static"
    elif target == "macos":
        env["MACOSX_DEPLOYMENT_TARGET"] = "13.0" if macos_arch == "x86_64" else "11.0"

    def compile_binary(test):
        args = ["cargo", "test" if test else "build", "--release", "--locked", "-p", package,
                "--target", triple, "--message-format=json-render-diagnostics"]
        if test:
            args.append("--no-run")
        messages = subprocess.check_output(args, cwd=ROOT, env=env)
        for line in messages.splitlines():
            item = json.loads(line)
            if (item.get("reason") == "compiler-artifact" and item["target"]["name"] == package
                    and item["profile"]["test"] == test and item.get("executable")):
                return Path(item["executable"])
        raise RuntimeError(f"No Cargo executable for {package} on {triple}")

    native = platform.system() == {"linux": "Linux", "macos": "Darwin", "windows": "Windows"}[target]
    if native or test_destination:
        tests = compile_binary(True)
        if native:
            subprocess.run([tests], cwd=ROOT, check=True)
        if test_destination:
            test_destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(tests, test_destination)
    if not native:
        subprocess.run(["cargo", "test", "--locked", "--release", "-p", package], cwd=ROOT, check=True)
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(compile_binary(False), destination)
    return destination


def rust_notices(output, target, macos_arch):
    """Include the license texts for Rust and the locked crates for this target."""
    metadata = json.loads(subprocess.check_output(
        ["cargo", "metadata", "--locked", "--format-version=1", "--filter-platform",
         target_triple(target, macos_arch)], cwd=ROOT))
    # Minimal rustup installations may omit the license files in share/doc/rust.
    # Use the upstream rust-lang/rust LICENSE-MIT and LICENSE-APACHE on every host.
    rust = ROOT / "resources/rust"
    sections = {(rust / filename).read_text(encoding="utf-8").strip(): ["Rust standard library"]
                for filename in ("LICENSE-MIT", "LICENSE-APACHE")}
    packages = []
    for item in sorted(metadata["packages"], key=lambda p: p["id"]):
        if item["source"]:
            packages.append((f'{item["name"]} {item["version"]} ({item["license"]})',
                             Path(item["manifest_path"]).parent))
    for name, folder in packages:
        paths = [p for p in sorted(folder.iterdir()) if p.is_file()
                 and p.name.upper().startswith(("LICENSE", "LICENCE", "COPYING", "NOTICE"))]
        if not paths:
            raise RuntimeError(f"Missing license for {name} in {folder}")
        for path in paths:
            sections.setdefault(path.read_text(encoding="utf-8").strip(), []).append(name)
    output.write_text("\n\n".join("\n".join(names) + "\n\n" + text
                                 for text, names in sections.items()) + "\n", encoding="utf-8")
