#!/usr/bin/env python3
"""Check that translatable interface labels reach the exported English catalogue."""
import json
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

for key in ('Follow the plotted route', 'S', 'W'):
    assert key in keys, key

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
assert {'Unavailable', 'Changes unavailable', 'List changed. Please select again.'} <= launcher
print(f'PASS: {len(keys)} exported keys, {len(launcher)} distinct launcher labels')
