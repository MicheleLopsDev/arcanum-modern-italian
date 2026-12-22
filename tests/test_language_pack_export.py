#!/usr/bin/env python3
"""Check that translatable interface labels reach the exported English catalogue."""
import json
import runpy
import shutil
from pathlib import Path
import re
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory(prefix='arcanum-export-') as directory:
    output = Path(directory)/'english.tsv'
    subprocess.run([sys.executable, root/'tools/language-packs/pack.py', '--export', output], check=True)
    keys = {line.split('\t', 1)[0] for line in output.read_text(encoding='utf-8').splitlines()}

for key in ('Follow the plotted route', 'S', 'W',
            'Show / hide HUD', 'End turn', 'Move up', 'Move down', 'Move left', 'Move right',
            'Combat log', 'After approach', 'Maintained spells',
            'Maximum health', 'Critical failure severity', 'unknown attribute',
            'Could not open the file picker.', 'Could not prepare the portrait.',
            'Save loaded. Level cap reset to uncapped and XP gain to 100%. Change them in Options > Game.'):
    assert key in keys, key
assert keys.isdisjoint({'maxhps', 'resistmagic', 'Déplacement à gauche', 'Attribut inconnu.'})

# Scan Rust call sites independently of the Spanish fallback table used by the exporter.
# localized() takes a language first, often by reference. rustfmt may add a trailing comma.
literal = r'"(?:[^"\\]|\\.)*"'
call = re.compile(
    rf'(?:\btr\(|\blocalized\(\s*&?[\w.]+\s*,)\s*{literal}\s*,\s*({literal})\s*,?\s*\)'
)
launcher = set()
for path in sorted((root/'tools/launcher/src').rglob('*.rs')):
    if path.name.endswith('_tests.rs'):
        continue
    source = path.read_text(encoding='utf-8').split('\nmod tests {', 1)[0]
    for label in call.findall(source):
        en = json.loads(label)
        if not any(c in en for c in '\r\n\t'):
            assert en in keys, (path.name, en)
            launcher.add(en)
assert {'Unavailable', 'Changes unavailable', 'List changed. Please select again.',
        'Already installed', 'Selected', 'Original edition', 'Download',
        'The installed pack is invalid or incompatible. See Manage languages.'} <= launcher
# SDL-only static captions are looked up as a group rather than via tr().
unix = (root/'tools/launcher/src/ui_unix.rs').read_text(encoding='utf-8')
chrome = re.search(r'const CHROME_LABELS: \[&str; 8\] = \[(.*?)\];', unix, re.S)
assert chrome is not None
chrome_keys = {json.loads(label) for label in re.findall(literal, chrome.group(1))}
assert len(chrome_keys) == 8 and chrome_keys <= keys
print(f'PASS: {len(keys)} exported keys, {len(launcher)} distinct launcher labels')

# This AID key is rendered as prose; its percent is not a conversion.
builder = runpy.run_path(str(root/'tools/language-packs/pack.py'))
check_catalogue = builder['check_catalogue']
aid_key = "Casts any random spell:30% chance you will be the target"
aid_6100 = "@i43@:1-12 @i44@:3-9 (5% Chance of Fear) @i46@:20 @i28@:10 MC:20"
aid_6100_translation = "@i43@:1-12 @i44@:3-9 (5% chance of fear) @i46@:20 @i28@:10 MC:20"
assert check_catalogue(f"{aid_key}\tChance to target you: 30%\n".encode()) == 1
for prose in ("30% no chance", "30% ne risque rien", "30% немає шансу"):
    assert check_catalogue(f"{aid_key}\t{prose}\n".encode()) == 1
assert check_catalogue(f"{aid_6100}\t{aid_6100_translation}\n".encode()) == 1
for key, value in ((aid_6100, aid_6100_translation.replace("5%", "5")),
                   (aid_6100, aid_6100_translation.replace("@i43@", "@i44@")),
                   ("30% Chance", "30% chance"),
                   ("Score %d%%", "Score %s%%")):
    try:
        check_catalogue(f"{key}\t{value}\n".encode())
    except ValueError:
        pass
    else:
        raise AssertionError((key, value))

subprocess.run([sys.executable, root/'tools/generate-aid.py', '--check'], check=True)
aid_entries = json.loads((root/'resources/aid/descriptions.json').read_text())['entries']
prose = {e['en'] for e in aid_entries if '%' in e['en']}
assert len(prose) == 24 and prose == builder['AID_LITERAL_KEYS']
assert prose <= keys and not prose & launcher
# No authored generic C or Rust literal may share a delegated AID key.
for base, suffixes in ((root/'source/src', {'.c', '.h', '.inc'}),
                       (root/'tools/launcher/src', {'.rs'})):
    for path in base.rglob('*'):
        if (path.suffix not in suffixes or path.name.endswith('_tests.rs')
                or path.name in {'modern_aid_data.inc', 'modern_aid_literal_keys.inc'}):
            continue
        source = path.read_text(encoding='utf-8')
        for key in prose:
            assert json.dumps(key, ensure_ascii=False) not in source, (path, key)

# Authors copy the builder into independent pack repositories.
with tempfile.TemporaryDirectory(prefix='arcanum-standalone-pack-') as directory:
    work = Path(directory)
    shutil.copyfile(root/'tools/language-packs/pack.py', work/'build.py')
    shutil.copytree(root/'tools/language-packs/sample', work/'pack')
    (work/'pack/interface.tsv').write_text(f"{aid_6100}\t{aid_6100_translation}\n")
    subprocess.run([sys.executable, work/'build.py', 'pack'], cwd=work, check=True)
    pack = work/'pack'
    meta = json.loads((pack/'pack.json').read_text(encoding='utf-8'))
    meta.update(modules=['Arcanum'], minimum='2.6.1')
    (pack/'pack.json').write_text(json.dumps(meta), encoding='utf-8')
    frame = b'\xff\xfb\x50\xc4\x00'
    voice = 'module/sound/speech/01324/v1_m.mp3'
    for path, data in [(voice, b'ID3'), (voice, b'MZ\0\0'),
                       ('global/sound/speech/01324/v1_m.mp3', frame),
                       ('module/sound/music/v1_m.mp3', frame),
                       ('global/mes/invalid.mes', frame)]:
        target = pack/path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        try:
            builder['build'](pack, work/'dist')
        except ValueError as error:
            assert str(error) == path
        else:
            raise AssertionError(path)
        target.unlink()
    (pack/voice).write_bytes(frame)
    with builder['ZipFile'](builder['build'](pack, work/'dist')) as archive:
        assert archive.read(voice) == frame

# Exercise the real ZIP build with authored Czech/Polish text, not donor data.
with tempfile.TemporaryDirectory(prefix='arcanum-pack-nfc-') as directory:
    work = Path(directory)
    mes = 'global/mes/nfc_probe.mes'
    dlg = 'module/dlg/49000_nfc_probe.dlg'
    for locale, good, bad in [('cs', 'Č', 'C\u030c'), ('pl', 'ą', 'a\u0328')]:
        pack = work/locale/'pack'
        (pack/mes).parent.mkdir(parents=True)
        (pack/dlg).parent.mkdir(parents=True)
        (pack/'notices').mkdir()
        meta = json.loads((root/'tools/language-packs/sample/pack.json').read_text(encoding='utf-8'))
        meta.update(locale=locale, encoding='utf-8', modules=['Arcanum'])
        (pack/'pack.json').write_text(json.dumps(meta), encoding='utf-8')
        interface = f'# {bad} is a comment\r\nKey {bad} %s\t  {good} %s  \r\n'
        mes_text = f'Note {bad}\r\n{{17{bad}}}\r\n{{  {good}\r\n  more }}\r\n'
        dlg_text = (
            f'// Ignore {{99}}{{{bad}}} and the rest of this comment.\r\n'
            '{21}\r\n'
            f'{{  {good} // ordinary text }}\r\n{{ {good} alternate }}\r\n'
            f'{{}}{{condition {bad}}}{{0}}{{effect {bad}}}\r\n'
            f'{{22}}{{c:{bad}}}{{1{bad}}}{{10}}{{condition {bad}}}{{0}}{{effect {bad}}}\r\n'
        )
        sources = {'interface.tsv': interface, mes: mes_text, dlg: dlg_text,
                   'notices/credits.txt': f'Synthetic notice with {bad}\n'}
        for name, value in sources.items():
            (pack/name).write_bytes(value.encode('utf-8'))
        with builder['ZipFile'](builder['build'](pack, work/locale/'good')) as archive:
            for name, value in sources.items():
                assert archive.read(name) == value.encode('utf-8'), name

        cases = [
            ('interface.tsv', interface.replace(f'{good} %s', f'{bad} %s'),
             'interface.tsv:2: TSV translation'),
            (mes, mes_text.replace(f'  {good}', f'  {bad}'),
             f'{mes}:3: record at line 2, MES text'),
            (dlg, dlg_text.replace(f'{good} // ordinary text', f'// {bad} inside the field'),
             f'{dlg}:3: record 21, DLG text'),
            (dlg, dlg_text.replace(f'{good} alternate', f'{bad} alternate'),
             f'{dlg}:4: record 21, DLG alternate text'),
            (dlg, dlg_text + f'{{23}}{{{bad}}}{{1}}{{10}}{{}}{{0}}{{}}\r\n',
             f'{dlg}:7: record 23, DLG text'),
        ]
        for number, (name, value, location) in enumerate(cases):
            # Leave every other field as accepted above. Error must name the
            # offending field, make no edits and create no release artifact.
            dest = work/locale/f'rejected-{number}'
            data = value.encode('utf-8')
            (pack/name).write_bytes(data)
            try:
                builder['build'](pack, dest)
            except ValueError as error:
                assert str(error).startswith(location + ':'), error
                assert 'normalize this field to NFC' in str(error), error
            else:
                raise AssertionError((locale, location, 'NFD accepted'))
            assert (pack/name).read_bytes() == data and not dest.exists()
            (pack/name).write_bytes(sources[name].encode('utf-8'))

        # ZIP v1 allows legacy campaign encodings. Their bytes remain exactly as
        # before; interface values are UTF-8/NFC regardless of campaign encoding.
        legacy = b'{17}{Caf\xe9}\r\n'
        meta.update(encoding='windows-1252')
        (pack/'pack.json').write_text(json.dumps(meta), encoding='utf-8')
        (pack/mes).write_bytes(legacy)
        (pack/dlg).unlink()
        with builder['ZipFile'](builder['build'](pack, work/locale/'legacy')) as archive:
            assert archive.read(mes) == legacy
        (pack/'interface.tsv').write_bytes(cases[0][1].encode('utf-8'))
        try:
            builder['build'](pack, work/locale/'legacy-rejected')
        except ValueError as error:
            assert str(error).startswith('interface.tsv:2: TSV translation:'), error
        else:
            raise AssertionError((locale, 'legacy campaign mode accepted an NFD interface'))

    print('PASS: Czech/Polish NFC build checks, field diagnostics, unchanged bytes and legacy campaign data')
