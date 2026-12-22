#!/usr/bin/env python3
"""Build the standalone desktop launcher and native regression tests."""
from pathlib import Path
import runpy
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def build(destination, target="windows", *, macos_arch="arm64"):
    cargo_binary = runpy.run_path(str(ROOT/'tools/build-rust.py'))['cargo_binary']
    test_name = ('launcher-tests.exe' if target == 'windows' else 'launcher-tests-'+target)
    if target == 'macos' and macos_arch == 'x86_64':
        test_name += '-x86_64'
    test_binary = ROOT/'build/launcher'/test_name
    return cargo_binary("renaissance-launcher", destination, target, macos_arch, test_binary)


def files(target="windows", build_dir=None, *, macos_arch="arm64"):
    with tempfile.TemporaryDirectory(prefix='renaissance-launcher-') as directory:
        name = 'renaissance-launcher.exe' if target == 'windows' else 'renaissance-launcher'
        binary = build(Path(directory)/name, target, macos_arch=macos_arch)
        result = {name: binary.read_bytes()}
        renderer = 'renaissance-launcher-ui.exe' if target == 'windows' else 'renaissance-launcher-ui'
        ui = build_dir/renderer
        if not ui.is_file():
            ui = build_dir/'Release'/renderer
        # Go launchers 2.3.3–2.5.0 accept only this renderer path on every platform.
        result['ArcanumModern/launcher/renaissance-launcher-ui'] = ui.read_bytes()
        result['ArcanumModern/launcher/background.png'] = (ROOT/'tools/launcher/assets/background.png').read_bytes()
        return result


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--target', choices=('windows', 'linux', 'macos'), default='windows')
    args = parser.parse_args()
    name = 'renaissance-launcher.exe' if args.target == 'windows' else 'renaissance-launcher'
    build((args.output or ROOT/'build/launcher'/name).resolve(), args.target)
