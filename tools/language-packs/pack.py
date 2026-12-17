#!/usr/bin/env python3
"""Build a reproducible language pack from the checked-in text resources."""
import argparse
import hashlib
import json
from pathlib import Path
import re
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

FORMAT = re.compile(r"%[-+ #0'123456789.*$hljztL]*[diuoxXfFeEgGaAcspn%]")
TOKEN = re.compile(r"@[sktpid]\d+@")
LOCALE = re.compile(r"[a-z]{2,3}(?:-[a-z]{2,8})*")


def check_catalogue(raw):
    keys = set()
    if len(raw) > 1024 * 1024 or raw.startswith(b'\xef\xbb\xbf'):
        raise ValueError('Use UTF-8 without a BOM, up to 1 MiB')
    for n, line in enumerate(raw.decode('utf-8').split('\n'), 1):
        line = line.removesuffix('\r')
        if not line or line.startswith('#'):
            continue
        key, value = line.split('\t')
        if (not key or not value or key in keys or key.count('%') != value.count('%')
                or FORMAT.findall(key) != FORMAT.findall(value)
                or TOKEN.findall(key) != TOKEN.findall(value)
                or any(f.endswith('n') for f in FORMAT.findall(value))):
            raise ValueError(f'Invalid or repeated translation on line {n}')
        keys.add(key)
    if not 0 < len(keys) <= 4096:
        raise ValueError('Expected 1 to 4096 entries')
    return len(keys)


def export_catalogue(ui, output):
    literal = r'"(?:[^"\\]|\\.)*"'
    # The French argument may also be a call, e.g. tr(game_text(modern_map_text(512)), "...").
    call = r'[A-Za-z_]\w*\((?:[^()"]|\([^()"]*\))*\)'
    pair = re.compile(r'\b(?:tr|modern_ui_translate)\(\s*('+literal+'|'+call+r')\s*,\s*('+literal+r')\s*\)', re.S)
    keys = set()
    for path in ui.glob('modern*'):
        if path.suffix in ('.inc', '.c'):
            for _, en in pair.findall(path.read_text(encoding='utf-8')):
                keys.add(json.loads(en))
    launcher = ui.parents[2] / 'tools/launcher'
    labels = (launcher / 'src/text.rs').read_text(encoding='utf-8')
    spanish = labels.split('fn spanish(', 1)[1].split('fn status_text(', 1)[0]
    for key in re.findall(r'('+literal+r')\s*=>', spanish):
        name = json.loads(key)
        if not any(c in name for c in '\r\n\t'):
            keys.add(name)
    aid = ui.parents[2] / 'resources/aid/descriptions.json'
    keys.update(item['en'] for item in json.loads(aid.read_text(encoding='utf-8'))['entries'])
    output.write_bytes(''.join(f'{key}\t{key}\n' for key in sorted(keys)).encode())
    print(check_catalogue(output.read_bytes()), 'keys exported')


def build(root, destination):
    meta = json.loads((root / 'pack.json').read_text(encoding='utf-8'))
    locale = meta['locale']
    if meta['format'] != 1 or not LOCALE.fullmatch(locale) or len(locale) > 15:
        raise ValueError('Unsupported pack format or locale')
    for key in ('version', 'minimum', 'maximum'):
        if not re.fullmatch(r'(?:0|[1-9]\d*)(?:\.(?:0|[1-9]\d*)){2}', meta[key]):
            raise ValueError(key)
    files = {}
    seen = set()
    for path in sorted(root.rglob('*'), key=lambda p: p.as_posix()):
        name = path.relative_to(root).as_posix()
        if path.is_symlink():
            raise ValueError(name)
        if path.is_dir() or name == 'pack.json':
            continue
        if name.lower() in seen or '..' in name or not re.fullmatch(
                r"interface\.tsv|(?:global|module)/(?:[a-z0-9_][a-z0-9 _'.-]*/)+[a-z0-9_][a-z0-9 _'.-]*\.(?:mes|dlg)|notices/[a-zA-Z0-9_-]+\.(?:txt|rtf)", name):
            raise ValueError(name)
        seen.add(name.lower())
        data = path.read_bytes()
        if not data or len(data) > 8 * 1024 * 1024 or (not name.startswith('notices/') and b'\0' in data):
            raise ValueError(name)
        if name == 'interface.tsv':
            print(check_catalogue(data), 'translated interface strings')
        elif meta['encoding'] == 'utf-8' and not name.startswith('notices/'):
            data.decode('utf-8')
        files[name] = data
    if not any(not n.startswith('notices/') for n in files):
        raise ValueError('Missing translations')
    meta['files'] = {k: hashlib.sha256(v).hexdigest() for k, v in files.items()}
    files['pack.json'] = json.dumps(meta, ensure_ascii=False, sort_keys=True, indent=2).encode() + b'\n'
    destination.mkdir(parents=True, exist_ok=True)
    asset = destination / f"arcanum-{locale}-{meta['version']}.zip"
    with ZipFile(asset, 'w') as archive:
        for name, data in sorted(files.items()):
            info = ZipInfo(name)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, data, compress_type=ZIP_DEFLATED, compresslevel=9)
    digest = hashlib.sha256(asset.read_bytes()).hexdigest()
    (destination / 'SHA256SUMS.txt').write_bytes(f'{digest}  {asset.name}\n'.encode())
    print(asset, len(files), digest)
    return asset


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', nargs='?', type=Path, default=Path('pack'))
    parser.add_argument('--output', type=Path, default=Path('dist'))
    parser.add_argument('--export', type=Path, help='Write English interface.tsv template')
    args = parser.parse_args()
    if args.export:
        export_catalogue(Path(__file__).resolve().parents[2] / 'source/src/ui', args.export)
    else:
        build(args.source, args.output)
