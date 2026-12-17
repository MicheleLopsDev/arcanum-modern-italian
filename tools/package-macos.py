#!/usr/bin/env python3
"""Create a standalone native macOS ZIP without game data or personal settings."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import plistlib
import re
import shutil
import struct
import subprocess
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]


MACH_ARCH = {'arm64': (0x100000c, 0), 'x86_64': (0x1000007, 3)}


def default_archive(arch):
    suffix = '-experimental' if arch == 'x86_64' else ''
    return ROOT/'dist'/f'ArcanumModern-macos-{arch}{suffix}.zip'


def validate_macho(data, dylib=False, *, arch='arm64'):
    # Thin Mach-O only; generic x86_64, not x86_64h (Haswell).
    if len(data) < 32 or struct.unpack_from('<III', data) != (0xfeedfacf, *MACH_ARCH[arch]):
        raise ValueError(f'Expected a thin {arch} Mach-O binary')
    if struct.unpack_from('<I', data, 12)[0] != (6 if dylib else 2):
        raise ValueError('Expected a Mach-O executable')


def verify_vendor_slice(path, arch):
    # -verify_arch consumes trailing architecture names, so input comes first.
    subprocess.run(['lipo', str(path), '-verify_arch', arch], check=True)


def validate_intel_deployment(data, *, dylib=False, maximum=(13, 0, 0)):
    """Reject missing, ambiguous or too-new deployment metadata on an Intel payload."""
    validate_macho(data, dylib=dylib, arch='x86_64')
    ncmds, sizeofcmds = struct.unpack_from('<II', data, 16)
    offset, end = 32, 32 + sizeofcmds
    if end > len(data) or ncmds > sizeofcmds // 8:
        raise ValueError('Malformed Intel Mach-O load commands')
    minimums = []
    for _ in range(ncmds):
        if offset + 8 > end:
            raise ValueError('Truncated Intel Mach-O load command')
        command, size = struct.unpack_from('<II', data, offset)
        if size < 8 or size % 8 or offset + size > end:
            raise ValueError('Invalid Intel Mach-O load command size')
        if command == 0x32:  # LC_BUILD_VERSION
            if size < 24:
                raise ValueError('Truncated Intel LC_BUILD_VERSION')
            platform, minimum, _, ntools = struct.unpack_from('<IIII', data, offset + 8)
            if platform != 1 or size != 24 + ntools * 8:
                raise ValueError('Invalid Intel macOS LC_BUILD_VERSION')
            minimums.append(minimum)
        elif command == 0x24:  # LC_VERSION_MIN_MACOSX
            if size != 16:
                raise ValueError('Invalid Intel LC_VERSION_MIN_MACOSX')
            minimums.append(struct.unpack_from('<I', data, offset + 8)[0])
        offset += size
    if offset != end or len(minimums) != 1 or minimums[0] == 0:
        raise ValueError('Expected one Intel macOS deployment minimum')
    v = minimums[0]
    required = (v >> 16, (v >> 8) & 255, v & 255)
    if required > maximum:
        raise ValueError(f'Intel Mach-O requires macOS {required}; target is {maximum}')
    return required


def validate_dependencies(output):
    dependencies = []
    for line in output.splitlines()[1:]:
        name = line.strip().split(' (compatibility version', 1)[0]
        if not name:
            continue
        if not name.startswith(('/System/Library/', '/usr/lib/')) and name not in {
                '@rpath/libavformat.62.dylib', '@rpath/libavcodec.62.dylib', '@rpath/libavutil.60.dylib'}:
            raise ValueError('Non-system library required; rebuild statically: '+name)
        dependencies.append(name)
    return dependencies


def copy_install_notice(destination, arch):
    name = {'arm64': 'INSTALL.txt', 'x86_64': 'INSTALL-INTEL.txt'}[arch]
    shutil.copyfile(ROOT/'tools/macos'/name, destination)


def package(app, build_dir, output, *, arch='arm64'):
    info = plistlib.loads((app/'Contents/Info.plist').read_bytes())
    executable = info['CFBundleExecutable']
    if Path(executable).name != executable:
        raise ValueError('Invalid bundle executable name')
    binary = app/'Contents/MacOS'/executable
    validate_macho(binary.read_bytes(), arch=arch)
    target = f'macos-{arch}'
    minimum = '11.0' if arch == 'arm64' else '13.0'
    if arch == 'x86_64':
        if info.get('LSMinimumSystemVersion') != minimum:
            raise ValueError('Intel bundle deployment target does not match package metadata')
        validate_intel_deployment(binary.read_bytes())
    imports = validate_dependencies(subprocess.check_output(['otool', '-L', str(binary)], text=True))
    # Reuse the release asset allowlist, never copy the installed modern-ui folder.
    spec = importlib.util.spec_from_file_location('windows_package', ROOT/'tools/package-windows.py')
    resources = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(resources)
    output = output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='arcanum-macos-', dir=output.parent) as temporary:
        stage = Path(temporary)/'release'
        stage.mkdir()
        bundle = stage/'Arcanum Modern.app'
        shutil.copytree(app, bundle)
        movies = resources.movie_files(build_dir, 'macos')
        frameworks = bundle/'Contents/Frameworks'
        frameworks.mkdir(exist_ok=True)
        for name in resources.MOVIE_LIBRARIES['macos']:
            data = movies.pop('ArcanumModern/lib/'+name)
            validate_macho(data, dylib=True, arch=arch)
            if arch == 'x86_64':
                validate_intel_deployment(data, dylib=True)
            library = frameworks/name
            library.write_bytes(data)
            validate_dependencies(subprocess.check_output(['otool', '-L', str(library)], text=True))
            subprocess.run(['codesign', '--force', '--sign', '-', str(library)], check=True)
        if {p.name for p in frameworks.iterdir()} != set(resources.MOVIE_LIBRARIES['macos']):
            raise ValueError('Unexpected framework in app bundle')
        movies.update(resources.uap_files('macos', macos_arch=arch))
        movies.update(resources.launcher_files('macos', build_dir, macos_arch=arch))
        movies['Play Arcanum Renaissance.command'] = (ROOT/'tools/macos/Play Arcanum Renaissance.command').read_bytes()
        movies.update(resources.house_files())
        movies.update(resources.tutorial_files())
        movies.update(resources.cinematic_files())
        resources.separate_dependency_sources(movies, output, target)
        for name, data in movies.items():
            destination = stage/name
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(data)
            if name in ('renaissance-launcher', 'Play Arcanum Renaissance.command', 'ArcanumModern/launcher/renaissance-launcher-ui', 'ArcanumModern/uap/uap-helper', 'ArcanumModern/uap/7zz'):
                destination.chmod(0o755)
        if arch == 'x86_64':
            for name in ('renaissance-launcher', 'ArcanumModern/launcher/renaissance-launcher-ui',
                         'ArcanumModern/uap/uap-helper'):
                validate_intel_deployment((stage/name).read_bytes())
                validate_dependencies(subprocess.check_output(['otool', '-L', str(stage/name)], text=True))
            vendor = stage/'ArcanumModern/uap/7zz'
            verify_vendor_slice(vendor, arch)
            validate_intel_deployment(vendor.read_bytes())
            validate_dependencies(subprocess.check_output(['otool', '-L', str(vendor)], text=True))
        for name in ('renaissance-launcher', 'ArcanumModern/launcher/renaissance-launcher-ui'):
            subprocess.run(['codesign', '--force', '--sign', '-', str(stage/name)], check=True)
        shutil.copyfile(stage/'renaissance-launcher', bundle/'Contents/MacOS/renaissance-launcher')
        (bundle/'Contents/MacOS/renaissance-launcher').chmod(0o755)
        version = re.search(r'ARCANUM_RENAISSANCE_VERSION "([^"]+)"', (ROOT/'source/src/ui/modern_version.h').read_text()).group(1)
        info['CFBundleShortVersionString'] = version
        info['CFBundleVersion'] = version
        info['CFBundleExecutable'] = 'renaissance-launcher'
        info['CFBundleName'] = 'Arcanum Renaissance'
        info['CFBundleDisplayName'] = 'Arcanum Renaissance'
        info['CFBundleIdentifier'] = 'org.arcanummodern.game'
        # SDL_GetBasePath must resolve beside the .app, where the game data lives.
        info['SDL_FILESYSTEM_BASE_DIR_TYPE'] = 'parent'
        (bundle/'Contents/Info.plist').write_bytes(plistlib.dumps(info))
        (bundle/'Contents/MacOS'/executable).chmod(0o755)
        # Sign the engine only after it stops being the bundle's main executable.
        # Otherwise its signature seals the old Info.plist and fails verification.
        subprocess.run(['codesign', '--force', '--sign', '-', str(bundle/'Contents/MacOS'/executable)], check=True)
        # Apple Silicon requires signed code. This is an ad-hoc signature,
        # not Developer ID signing or notarization.
        subprocess.run(['codesign', '--force', '--sign', '-', str(bundle)], check=True)
        subprocess.run(['codesign', '--verify', '--strict', '--deep', str(bundle)], check=True)
        for name in resources.ASSETS:
            destination = stage/'modern-ui'/name
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT/'game/modern-ui'/name, destination)
        notices = stage/'ArcanumModern'
        licenses = notices/'licenses'
        licenses.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT/'source/LICENSE.md', licenses/'arcanum-ce.md')
        shutil.copyfile(ROOT/'resources/aid/LICENSE.txt', licenses/'aid.txt')
        cache = (build_dir/'CMakeCache.txt').read_text()
        for name, license_file in [('SDL3', 'LICENSE.txt'), ('SDL3_mixer', 'LICENSE.txt'),
                                   ('fpattern', 'LICENSE'), ('zlib', 'LICENSE')]:
            match = re.search(r'^'+name+r'_SOURCE_DIR:[^=]+=(.+)$', cache, re.M)
            if not match:
                raise ValueError('Missing dependency source for license: '+name)
            directory = Path(match[1].strip())
            shutil.copyfile(directory/license_file, licenses/(name+'.txt'))
            extras = {'SDL3': ['src/hidapi/LICENSE-bsd.txt'],
                      'SDL3_mixer': ['src/dr_libs/LICENSE']}
            for extra in extras.get(name, []):
                shutil.copyfile(directory/extra, licenses/(name+'-'+Path(extra).parent.name+'.txt'))
        stb = (ROOT/'source/third_party/stb/stb_truetype.h').read_text()
        (licenses/'stb.txt').write_text(stb[stb.rindex('/*\n---'):])
        copy_install_notice(notices/'INSTALL.txt', arch)
        (notices/'README.md').write_text((ROOT/'README.md').read_text().replace('(resources/aid/LICENSE.txt)', '(licenses/aid.txt)').replace('(source/LICENSE.md)', '(licenses/arcanum-ce.md)').replace('(source/README.md)', '(https://github.com/adraenor/arcanum-modern/blob/main/source/README.md)').replace('(docs/repository.md)', '(https://github.com/adraenor/arcanum-modern/blob/main/docs/repository.md)').replace('(game/modern-ui/', '(../modern-ui/').replace('(docs/development.md', '(https://github.com/adraenor/arcanum-modern/blob/main/docs/development.md').replace('(docs/screenshots/', '(https://raw.githubusercontent.com/adraenor/arcanum-modern/main/docs/screenshots/'))
        git = ['git', '-c', f'safe.directory={ROOT}', '-C', str(ROOT)]
        manifest = {
            'target': target, 'includes_game_data': False, 'launcher_format': 1,
            'version': version, 'minimum_macos': minimum, 'signature': 'ad-hoc',
            'revision': subprocess.check_output(git+['rev-parse', 'HEAD'], text=True).strip(),
            'working_tree_modified': bool(subprocess.check_output(git+['status', '--porcelain'], text=True).strip()),
            'imports': imports,
            'sha256': {p.relative_to(stage).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                       for p in sorted(stage.rglob('*')) if p.is_file()},
        }
        (notices/'manifest.json').write_text(json.dumps(manifest, indent=2)+'\n')
        archive = Path(temporary)/'release.zip'
        with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as package_zip:
            for path in sorted(stage.rglob('*')):
                if path.is_symlink(): raise ValueError('Unexpected bundle symlink: '+str(path))
                if path.is_file(): package_zip.write(path, path.relative_to(stage).as_posix())
        archive.replace(output)
    print(f'Created {output} ({output.stat().st_size/1024/1024:.1f} MiB)')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--app', type=Path, required=True)
    parser.add_argument('--build-dir', type=Path, required=True)
    parser.add_argument('--arch', choices=MACH_ARCH, default='arm64')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    try:
        output = args.output or default_archive(args.arch)
        package(args.app, args.build_dir, output, arch=args.arch)
    except (ValueError, OSError, KeyError, struct.error, subprocess.CalledProcessError) as error:
        parser.exit(1, f'Packaging failed: {error}\n')
