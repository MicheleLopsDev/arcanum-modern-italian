"""Exercise the release names shared by the updater and the download page."""
import hashlib
import json
from pathlib import Path
import runpy
import tempfile
import unittest

root = Path(__file__).resolve().parents[1]
index = runpy.run_path(str(root / 'tools/update-index.py'))
resolve = runpy.run_path(str(root / 'tools/website-downloads.py'))['resolve']
names = json.loads((root / 'tools/launcher/release-packages.json').read_text())


class UpdateIndexTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dist = Path(tmp.name)
        self.output = self.dist / 'public'
        self.index = dict(format=1, tag='v2.7.0', packages=[])
        for target in index['TARGETS']:
            path = self.dist / f'build-{target}.zip'
            data = target.encode()
            path.write_bytes(data)
            self.index['packages'].append(dict(target=target, archive=path.name,
                                               sha256=hashlib.sha256(data).hexdigest()))

    def stage(self, public):
        index['stage_packages'](self.dist, self.output, self.index, public)
        page = resolve((root / 'website/index.html').read_text(), self.index)
        for package in self.index['packages']:
            target = package['target']
            self.assertEqual(package['archive'], public[target])
            self.assertEqual((self.output / public[target]).read_bytes(), target.encode())
            self.assertIn(f"/download/v2.7.0/{public[target]}", page)
        self.assertEqual(len(self.index['packages']), 4)

    def test_current(self):
        self.stage(names)
        self.assertEqual({p.name for p in self.output.iterdir()}, set(names.values()) | set(index["LEGACY"].values()))
        self.assertNotIn('macos-x86_64', index['LEGACY'])

    def test_future_renames(self):
        self.stage({target: f'New-2.7-{target}.zip' for target in names})
        for target, name in index['LEGACY'].items():
            self.assertEqual((self.output / name).read_bytes(), target.encode())

    def test_invalid_names(self):
        for bad in ['../bad.zip', '-flag.zip', 'a.zip#label', names['macos-arm64'].upper().replace('.ZIP', '.zip')]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.stage({**names, 'macos-x86_64': bad})


if __name__ == '__main__':
    unittest.main()
