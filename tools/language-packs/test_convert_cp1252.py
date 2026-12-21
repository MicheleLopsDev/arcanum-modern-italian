#!/usr/bin/env python3
"""Authored synthetic parity tests; run with python3 -B test_convert_cp1252.py."""
import contextlib
import errno
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import convert_cp1252 as converter


class ConversionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.source = root / "in"
        self.output = root / "out"
        self.source.mkdir()
        self.output.mkdir()

    def cli(self, source, output):
        return subprocess.run([sys.executable, "-B", str(Path(converter.__file__)),
                               "--input", str(source), "--output", str(output)],
                              capture_output=True, text=True, check=False)

    def rejected(self, result, code, rc=1):
        self.assertEqual(result.returncode, rc, result.stderr)
        self.assertEqual(result.stdout, "")
        report = json.loads(result.stderr)
        self.assertEqual(report["status"], "error")
        self.assertEqual(report["code"], code)
        return report

    def test_exact_dialogue_and_message_parity(self):
        for extension, text in (
            (".dlg", "{003}{«¡Café!»}{«À bientôt !»}{4}{@p2@}{go}{0}{}\r\n"
                     "{007}{Œuvre — £5}{It’s 50%}{3}{}{hold}{2}{}\n"
                     "{008}{Niño}{ça va ?}{1}{%d}{@s6@}{0}{}\r"),
            (".mes", "{0004}{Español: café €5}\r\n\r\n{0002}{Français œ, «été»}\n"
                     "{0001}{%d%%\t@p2@…}"),
        ):
            with self.subTest(extension=extension):
                raw = text.encode("cp1252")
                source = self.source / ("sample" + extension)
                first = self.output / ("first" + extension)
                second = self.output / ("second" + extension)
                source.write_bytes(raw)
                a, b = self.cli(source, first), self.cli(source, second)
                self.assertEqual(a.returncode, 0, a.stderr)
                self.assertEqual((a.returncode, a.stdout, a.stderr),
                                 (b.returncode, b.stdout, b.stderr))
                self.assertEqual(a.stderr, "")
                expected = text.encode("utf-8")
                self.assertEqual(first.read_bytes(), expected)
                self.assertEqual(second.read_bytes(), expected)
                self.assertFalse(expected.startswith(b"\xef\xbb\xbf"))
                self.assertEqual(first.read_bytes().decode("utf-8").encode("cp1252"), raw)
                self.assertEqual(source.read_bytes(), raw)
                self.assertEqual(json.loads(a.stdout), {
                    "status": "ok",
                    "source": {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()},
                    "output": {"bytes": len(expected), "sha256": hashlib.sha256(expected).hexdigest()},
                })

    def test_official_pack_builder_preserves_converted_bytes(self):
        pack = self.output / "pack"
        for section in ("global/mes", "module/dlg"):
            (pack / section).mkdir(parents=True)
        meta = {"format": 1, "locale": "zz", "version": "0.0.1",
                "minimum": "2.6.3", "maximum": "2.6.3", "encoding": "utf-8"}
        (pack / "pack.json").write_text(json.dumps(meta), encoding="utf-8")
        fixtures = {
            "global/mes/cafe.mes": b"{2}{caf\xe9 \x80}\r\n{1}{gar\xe7on}",
            "module/dlg/cafe.dlg": b"{001}{\xa1Ol\xe9!}{\xabNon\xbb}{4}{@p2@}{test}{}\r\n",
        }
        for name, raw in fixtures.items():
            source = self.source / Path(name).name
            source.write_bytes(raw)
            result = self.cli(source, pack / name)
            self.assertEqual(result.returncode, 0, result.stderr)
        dist = self.output / "dist"
        result = subprocess.run([sys.executable, "-B", str(Path(converter.__file__).with_name("pack.py")),
                                 str(pack), "--output", str(dist)],
                                capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        with ZipFile(dist / "arcanum-zz-0.0.1.zip") as archive:
            packaged = json.loads(archive.read("pack.json"))
            for name, raw in fixtures.items():
                member = archive.read(name)
                self.assertEqual(member.decode("utf-8").encode("cp1252"), raw)
                self.assertEqual(packaged["files"][name], hashlib.sha256(member).hexdigest())

    def test_windows_1252_repertoire(self):
        undefined = {0x81, 0x8d, 0x8f, 0x90, 0x9d}
        raw = bytes(i for i in range(1, 256) if i not in undefined)
        self.assertEqual(converter.convert_bytes(raw).decode("utf-8").encode("cp1252"), raw)

    def test_non_nfc_is_not_rewritten(self):
        # The strict CP1252 repertoire can't express this combining mark.
        # Directly exercise the converter's post-decoding invariant as well.
        with self.assertRaises(converter.ConversionError) as raised:
            converter.utf8_nfc("e\u0301")
        self.assertEqual(raised.exception.code, "not_nfc")

    def test_undefined_bytes_and_bom_nul_leave_no_output(self):
        cases = [(b"a\x81z", "invalid_cp1252"), (b"a\x8dz", "invalid_cp1252"),
                 (b"a\x8fz", "invalid_cp1252"), (b"a\x90z", "invalid_cp1252"),
                 (b"a\x9dz", "invalid_cp1252"), (b"a\0z", "nul_byte"),
                 (b"\xef\xbb\xbftext", "unexpected_bom"), (b"\xff\xfetext", "unexpected_bom")]
        for raw, code in cases:
            with self.subTest(code=code, byte=raw[1]):
                source = self.source / "bad.mes"
                target = self.output / "bad.mes"
                source.write_bytes(raw)
                status = self.rejected(self.cli(source, target), code)
                if code == "invalid_cp1252":
                    self.assertEqual((status["offset"], status["byte"]), (1, raw[1]))
                if code == "nul_byte":
                    self.assertEqual(status["offset"], 1)
                self.assertEqual(source.read_bytes(), raw)
                self.assertEqual(list(self.output.iterdir()), [])

    def test_existing_output_fails_without_overwrite(self):
        source = self.source / "original.mes"
        source.write_bytes(b"{1}{test}")
        target = self.output / "result.mes"
        target.write_bytes(b"keep")
        self.rejected(self.cli(source, target), "output_exists")
        self.assertEqual(target.read_bytes(), b"keep")

    def test_optional_symlink_capability(self):
        source = self.source / "original.mes"
        source.write_bytes(b"{1}{test}")
        link = self.source / "alias.mes"
        try:
            link.symlink_to(source)
        except (NotImplementedError, OSError) as error:
            if sys.platform == "win32" and (
                isinstance(error, NotImplementedError)
                or getattr(error, "winerror", None) in {1, 50, 1314}
            ):
                self.skipTest("Windows test host cannot create a file symlink")
            raise
        target = self.output / "result.mes"
        self.rejected(self.cli(link, target), "input_not_regular")
        self.assertFalse(target.exists())
        absent = self.output / "missing.mes"
        target.symlink_to(absent)
        self.rejected(self.cli(source, target), "output_exists")
        self.assertTrue(target.is_symlink())
        self.assertFalse(absent.exists())

    def test_committed_output_reports_cleanup_warning_and_digest(self):
        source = self.source / "original.mes"
        source.write_bytes(b"{1}{caf\xe9}")
        target = self.output / "result.mes"
        stdout, stderr = io.StringIO(), io.StringIO()
        with patch.object(converter.Path, "unlink",
                          side_effect=PermissionError(errno.EACCES, "fixture cleanup refusal")):
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                status = converter.main(["--input", str(source), "--output", str(target)])
        self.assertEqual(status, 0)
        self.assertEqual(stderr.getvalue(), "")
        data = "{1}{café}".encode("utf-8")
        self.assertEqual(target.read_bytes(), data)
        receipt = json.loads(stdout.getvalue())
        self.assertEqual(receipt["status"], "ok")
        self.assertEqual(receipt["output"],
                         {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()})
        warning, = receipt["warnings"]
        self.assertEqual(warning["code"], "temporary_cleanup_failed")
        self.assertEqual(warning["reason"], "EACCES")
        remaining = Path(warning["path"])
        self.assertEqual(remaining.parent, self.output.resolve())
        self.assertTrue(remaining.samefile(target))
        self.rejected(self.cli(source, target), "output_exists")
        self.assertEqual(target.read_bytes(), data)

    def test_publish_race_leaves_winner_and_no_temporary_file(self):
        target = self.output / "same.mes"
        link = os.link

        def create_rival(temporary, destination):
            destination.write_bytes(b"winner")
            link(temporary, destination)

        with patch.object(converter.os, "link", side_effect=create_rival):
            with self.assertRaises(converter.ConversionError) as raised:
                converter.write_new_file(target, b"ours")
        self.assertEqual(raised.exception.code, "output_exists")
        self.assertEqual(list(self.output.iterdir()), [target])
        self.assertEqual(target.read_bytes(), b"winner")

    def test_publish_error_leaves_directory_clean(self):
        with patch.object(converter.os, "link", side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                converter.write_new_file(self.output / "none.mes", b"ours")
        self.assertEqual(list(self.output.iterdir()), [])

    def test_wrong_extension_and_input_directory_fail_closed(self):
        source = self.source / "original.dlg"
        source.write_bytes(b"{1}{test}")
        self.rejected(self.cli(source, self.output / "result.mes"), "file_type")
        self.rejected(self.cli(source, self.source / "other.dlg"), "output_directory")
        directory = self.source / "dir.dlg"
        directory.mkdir()
        self.rejected(self.cli(directory, self.output / "dir.dlg"), "input_not_regular")
        self.assertEqual(list(self.output.iterdir()), [])

    def test_missing_arguments_report_json(self):
        result = subprocess.run([sys.executable, "-B", str(Path(converter.__file__))],
                                capture_output=True, text=True, check=False)
        self.rejected(result, "arguments", rc=2)


if __name__ == "__main__":
    unittest.main()
