#!/usr/bin/env python3
"""Check that translatable interface labels reach the exported English catalogue."""
from pathlib import Path
import json, re, subprocess, sys, tempfile

root=Path(__file__).resolve().parents[1]
literal=r'"(?:[^"\\]|\\.)*"'
with tempfile.TemporaryDirectory(prefix='arcanum-export-') as directory:
    output=Path(directory)/'english.tsv'
    subprocess.run([sys.executable,str(root/'tools/language-packs/pack.py'),'--export',str(output)],check=True)
    keys={line.split('\t',1)[0] for line in output.read_text(encoding='utf-8').splitlines()}

# Labels that were previously untranslatable: launcher pack menu, map route button, journal south.
for key in ('Unavailable','Changes unavailable','List changed. Please select again.','Follow the plotted route','S','W'):
    assert key in keys,key

# Every single-line launcher label passed to localized() or tr() must be exported.
call=re.compile(r'(?:\btr\(|\blocalized\(\s*[\w.]+\s*,)\s*('+literal+r')\s*,\s*('+literal+r')\s*\)',re.S)
launcher=0
for path in sorted((root/'tools/launcher').glob('*.go')):
    if path.name.endswith('_test.go'):continue
    for _,en in call.findall(path.read_text(encoding='utf-8')):
        en=json.loads(en)
        if not any(c in en for c in '\r\n\t'):
            assert en in keys,(path.name,en)
            launcher+=1
assert launcher
print(f'PASS: {len(keys)} exported keys, {launcher} launcher labels')
