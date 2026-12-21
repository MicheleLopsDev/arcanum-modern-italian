#!/usr/bin/env python3
"""Build a reproducible language pack from text and speech resources."""
import argparse
import hashlib
from itertools import islice
import json
from pathlib import Path
import re
import unicodedata
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo

SPEECH = re.compile(r'module/sound/speech/(?:[0-9]{5}/v[0-9]+_[mf]|slide/(?:v[0-9]+_[mf]|10second|deathsound))\.mp3')


def speech_header(data):
    offset = 0
    if data.startswith(b'ID3'):
        if len(data) < 10 or max(data[6:10]) >= 128:
            return False
        offset = 10 + sum(n << (7 * i) for i, n in enumerate(reversed(data[6:10])))
    header = data[offset:offset+4]
    return (len(header) == 4 and header[0] == 255 and header[1] & 0xe6 == 0xe2
            and header[1] & 0x18 != 8 and header[2] & 0xf0 != 0xf0 and header[2] & 12 != 12)

FORMAT = re.compile(r"%[-+ #0'123456789.*$hljztL]*[diuoxXfFeEgGaAcspn%]")
TOKEN = re.compile(r"@[sktpid]\d+@")
# Embedded by tools/generate-aid.py so copied build.py remains standalone.
AID_LITERAL_KEYS = frozenset((
    "(@i55@:+20%, OtherRes:-50%) @s4@:(+1) MC:80",
    "@i43@:1-12 @i44@:3-9 (5% Chance of Fear) @i46@:20 @i28@:10 MC:20",
    "@i43@:1-4(+2) @i44@:1-2 @s12@(-95%) maxFT(-50%) MC:40 @i28@ (free/occupied off hand):3/3",
    "@i43@:1-8 @i44@:3-12 @s0@:@s2@:(+1) @s12@:(+50%) @p62@ @i28@:5 MC:40",
    "@i43@:5-15 @i44@:1-9 @i54@:(-100%) Random @p33@ ROM:BoL only targets allies @i28@ (free/occupied off hand):8/10 MC:75 [Chop]",
    "@i50@:11 @i51@:20 AR:(+20%) @s0@:@s1@:@s5@:(-3) @k1@:(-3/20) @i56@:-25 MC:25",
    "@i50@:11(+20) @i51@:16 AR:(+30) @i51@(+20%)@i52@:@i55@(-100%) @i56@:-25 MC:100",
    "@i50@:12 @i51@:23 @i53@:5 @i51@:(+20%) @i52@:(-100%) DOT:@i44@,@i47@ @i54@:-10 @i56@:-25 MC:60 cannot be resisted",
    "@i50@:15 @i51@:36 @i53@:30 @i51@(+%20) DOT:@i44@ crit:Self-FTdmg @i54@:-10 @i56@:-80 MC:50",
    "@i50@:15 @i51@:5 @s5@:-1 @i51@:(+20%) Crit:@p51@ Visual Effect MC:80",
    "@i50@:20(5) @i51@:15(7) @i53@:10(10) @i54@:-20 @s12@:(+%40) @i56@:-80 MC:40",
    "@i50@:3 @i51@:2 (@i52@:-100%, OtherRes:+20%) DOT:@i44@,@i47@ @i53@:-15 @i55@:(10) MC:50",
    "@i50@:30 AR(+20%) @s0@:@s1@:@s6@(-3) MaxFT(-95%) MC:20",
    "@i50@:7 @i51@:20 (@i52@:-100%, OtherRes:+20%) DOT:@i44@,@i47@ @i53@:2 @i54@:-20 @i56@:-90 MC:50 cannot be resisted",
    "@i50@:9 @i51@:14 @i53@:5 @i51@:(-50%) @i55@(+20%) @i56@:-10 MC:25",
    "@i50@:9 @i51@:16 @i53@:5 @i51@:(+20%) @i52@:(-100%) DOT:@i44@,@i47@ @i56@:-10 MC:10 cannot be resisted",
    "@i51@:(-50%) @i55@:(+20%) MC:80",
    "@i51@:5 @i43@:+3 AR:(+100%) @i52@(-200%) DOT:@i44@,@i47@ MC:30 ROCH:Self-@i47@:1-10",
    "@i51@:@i55@:(-50%) @s5@:(+4) @k0@:(+2/20) maxHP:@i44@(-20%) @i50@:10 @i51@:5 MC:50",
    "@s0@:(+1) @s2@:(+1) @s12@:(+50%)",
    "Bonus to picklock skill +10%",
    "Bonus to picklock skill +5% [Crafting]",
    "Casts any random spell:30% chance you will be the target",
    "Invisibility on wear, @s12@:(-100%) DOT:HP,@i44@ MC:75",
))
LOCALE = re.compile(r"[a-z]{2,3}(?:-[a-z]{2,8})*")


def require_nfc(value, location):
    if not unicodedata.is_normalized('NFC', value):
        raise ValueError(f'{location}: text is not Unicode NFC; normalize this field to NFC and rebuild')


def resource_fields(text, dialogue):
    # The engine scans from an opening brace to the next closing brace, even
    # across lines. DLG (not MES) skips // comments between fields only.
    start_token = re.compile(r'\{|//') if dialogue else re.compile(r'\{')
    pos = 0
    line = 1
    while token := start_token.search(text, pos):
        start = token.start()
        line += text.count('\n', pos, start)
        if token[0] == '//':
            pos = text.find('\n', token.end())
            if pos < 0:
                return
            continue
        end = text.find('}', token.end())
        if end < 0:
            return
        yield text[token.end():end], line
        line += text.count('\n', token.end(), end)
        pos = end + 1


def check_resource_nfc(text, path):
    dialogue = path.endswith('.dlg')
    width = 7 if dialogue else 2
    fields = resource_fields(text, dialogue)
    # This is not a structural validator: check only complete records and do
    # not impose a new grammar, re-serialize records, or touch their controls.
    while len(record := tuple(islice(fields, width))) == width:
        record_id, record_line = record[0]
        record_id = record_id.strip()
        where = f'record {record_id}' if re.fullmatch(r'[+-]?[0-9]{1,10}', record_id) else f'record at line {record_line}'
        if dialogue:
            # The third field is alternate NPC text only when IQ is empty;
            # otherwise it is the player option's gender control. In the first
            # text slot the engine also accepts these command prefixes (dialog.c:
            # sub_416840 for NPC lines and sub_416C10 for player options).
            npc = not record[3][0]
            controls = ('g:', 'm:', 'r:') if npc else ('c:', 'd:', 'q:', 'r:', 't:', 'u:', 'x:', 'z:')
            checks = []
            if record[1][0][:2].lower() not in controls:
                checks.append((1, 'DLG text'))
            if npc:
                checks.append((2, 'DLG alternate text'))
        else:
            checks = [(1, 'MES text')]

        for index, field in checks:
            value, line = record[index]
            require_nfc(value, f'{path}:{line}: {where}, {field}')


def check_catalogue(raw, *, path=None):
    keys = set()
    if len(raw) > 1024 * 1024 or raw.startswith(b'\xef\xbb\xbf'):
        raise ValueError('Use UTF-8 without a BOM, up to 1 MiB')
    for n, line in enumerate(raw.decode('utf-8').split('\n'), 1):
        line = line.removesuffix('\r')
        if not line or line.startswith('#'):
            continue
        key, value = line.split('\t')
        if (not key or not value or key in keys or key.count('%') != value.count('%')
                or (key not in AID_LITERAL_KEYS and FORMAT.findall(key) != FORMAT.findall(value))
                or TOKEN.findall(key) != TOKEN.findall(value)
                or (key in AID_LITERAL_KEYS and '@' in TOKEN.sub('', value))
                or (key not in AID_LITERAL_KEYS and any(f.endswith('n') for f in FORMAT.findall(value)))):
            raise ValueError(f'Invalid or repeated translation on line {n}')
        if path is not None:
            require_nfc(value, f'{path}:{n}: TSV translation')
        keys.add(key)
    if not 0 < len(keys) <= 4096:
        raise ValueError('Expected 1 to 4096 entries')
    return len(keys)


def export_catalogue(ui, output):
    literal = r'"(?:[^"\\]|\\.)*"'
    # The French argument may also be a call, e.g. tr(game_text(modern_map_text(512)), "...").
    call = r'[A-Za-z_]\w*\((?:[^()"]|\([^()"]*\))*\)'
    pair = re.compile(
        rf'\b(?:tr|modern_ui_translate|portrait_editor_error)\(\s*(?:{literal}|{call})\s*,\s*({literal})\s*\)',
        re.S)
    keys = set()
    for path in ui.glob('modern*'):
        if path.suffix not in ('.inc', '.c'):
            continue
        source = path.read_text(encoding='utf-8')
        keys.update(map(json.loads, pair.findall(source)))
        # Key bindings and tactical labels pass parallel arrays to tr().
        for table in re.findall(r'\bconst char\s*\*\s*en\[\]\s*=\s*\{(.*?)\};', source, re.S):
            keys.update(map(json.loads, re.findall(literal, table)))
        if path.name == 'modern_background_rules.inc':
            # Controls end in {…, fr, en}. Errors store {English reason, fr}.
            for table in re.findall(r'\bbackground_rule_controls\[\]\s*=\s*\{(.*?)\};', source, re.S):
                keys.update(map(json.loads, re.findall(literal + r'\s*,\s*(' + literal + r')\s*\}', table)))
            for table in re.findall(r'\bmessages\[\]\s*=\s*\{(.*?)\};', source, re.S):
                keys.update(map(json.loads, re.findall(r'\{\s*(' + literal + r')\s*,\s*' + literal, table)))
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
    speech_size = text_size = 0
    for path in sorted(root.rglob('*'), key=lambda p: p.as_posix()):
        name = path.relative_to(root).as_posix()
        if path.is_symlink():
            raise ValueError(name)
        if path.is_dir() or name == 'pack.json':
            continue
        voice = SPEECH.fullmatch(name)
        if name.lower() in seen or '..' in name or len(name) > 170 or not voice and not re.fullmatch(
                r"interface\.tsv|(?:global|module)/(?:[a-z0-9_][a-z0-9 _'.-]*/)+[a-z0-9_][a-z0-9 _'.-]*\.(?:mes|dlg)|notices/[a-zA-Z0-9_-]+\.(?:txt|rtf)", name):
            raise ValueError(name)
        seen.add(name.lower())
        data = path.read_bytes()
        if not data or len(data) > 8 * 1024 * 1024:
            raise ValueError(name)
        if voice:
            if meta.get('modules') != ['Arcanum'] or not speech_header(data):
                raise ValueError(name)
            speech_size += len(data)
            if speech_size > 256 << 20:
                raise ValueError('Speech exceeds 256 MiB')
            files[name] = data
            continue
        text_size += len(data)
        if not name.startswith('notices/') and b'\0' in data:
            raise ValueError(name)
        if name == 'interface.tsv':
            print(check_catalogue(data, path=name), 'translated interface strings')
        elif meta['encoding'] == 'utf-8' and not name.startswith('notices/'):
            text = data.decode('utf-8')
            if path.suffix in ('.mes', '.dlg'):
                check_resource_nfc(text, name)
        files[name] = data
    if not any(not n.startswith('notices/') for n in files):
        raise ValueError('Missing translations')
    meta['files'] = {k: hashlib.sha256(v).hexdigest() for k, v in files.items()}
    files['pack.json'] = json.dumps(meta, ensure_ascii=False, sort_keys=True, indent=2).encode() + b'\n'
    if len(files) > 4097 or len(files['pack.json']) > 1 << 20 or text_size + len(files['pack.json']) > 64 << 20:
        raise ValueError('Pack exceeds launcher limits')
    destination.mkdir(parents=True, exist_ok=True)
    asset = destination / f"arcanum-{locale}-{meta['version']}.zip"
    with ZipFile(asset, 'w') as archive:
        for name, data in sorted(files.items()):
            info = ZipInfo(name)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            if SPEECH.fullmatch(name):
                archive.writestr(info, data, compress_type=ZIP_STORED)
            else:
                archive.writestr(info, data, compress_type=ZIP_DEFLATED, compresslevel=9)
    if asset.stat().st_size > 320 << 20:
        raise ValueError('ZIP exceeds 320 MiB')
    checksum = hashlib.sha256()
    with asset.open('rb') as stream:
        while chunk := stream.read(1024 * 1024):
            checksum.update(chunk)
    digest = checksum.hexdigest()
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
