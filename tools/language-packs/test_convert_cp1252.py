#!/usr/bin/env python3
"""Authored synthetic parity tests; run with python3 -B test_convert_cp1252.py."""
import contextlib
import errno
import hashlib
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
from types import SimpleNamespace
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

    def test_pack_resource_limit_is_inclusive_for_both_encodings(self):
        limit = 8 * 1024 * 1024
        self.assertEqual(converter.MAX_RESOURCE_BYTES, limit)
        source = self.source / "large.mes"
        target = self.output / "result.mes"
        for tail in (b"", b"\x80"):  # Exact raw limit; exact UTF-8 limit after three-byte expansion.
            with self.subTest(tail=tail):
                tail_size = len(tail.decode("cp1252").encode("utf-8"))
                raw = b"{1}{" + b"x" * (limit - 5 - tail_size) + tail + b"}"
                source.write_bytes(raw)
                result = self.cli(source, target)
                self.assertEqual(result.returncode, 0, result.stderr)
                receipt = json.loads(result.stdout)
                self.assertEqual(receipt["source"]["bytes"], len(raw))
                self.assertEqual(receipt["output"]["bytes"], limit)
                self.assertEqual(target.read_bytes().decode("utf-8").encode("cp1252"), raw)
                self.assertEqual(source.read_bytes(), raw)
                target.unlink()

    def test_empty_and_oversized_input_are_refused_before_open(self):
        source, target = self.source / "large.mes", self.output / "result.mes"
        keep = self.output / "keep.mes"
        keep.write_bytes(b"untouched")
        for size, code in ((0, "empty_input"), (converter.MAX_RESOURCE_BYTES + 1, "input_too_large")):
            with self.subTest(size=size):
                with source.open("wb") as stream:
                    stream.truncate(size)
                before = source.stat()
                with patch.object(converter.os, "open", side_effect=AssertionError("resource was opened")):
                    with self.assertRaises(converter.ConversionError) as raised:
                        converter.read_regular(source)
                self.assertEqual(raised.exception.code, code)
                self.rejected(self.cli(source, target), code)
                after = source.stat()
                self.assertEqual((after.st_size, after.st_mtime_ns),
                                 (before.st_size, before.st_mtime_ns))
                self.assertEqual(list(self.output.iterdir()), [keep])
                self.assertEqual(keep.read_bytes(), b"untouched")

    def test_cp1252_expansion_over_limit_never_publishes(self):
        source, target = self.source / "large.mes", self.output / "result.mes"
        raw = b"{1}{" + b"x" * (converter.MAX_RESOURCE_BYTES - 6) + b"\xe9}"
        self.assertEqual(len(raw), converter.MAX_RESOURCE_BYTES)
        source.write_bytes(raw)
        with patch.object(converter, "utf8_nfc", side_effect=AssertionError("output was allocated")):
            with self.assertRaises(converter.ConversionError) as raised:
                converter.convert_bytes(raw)
        self.assertEqual(raised.exception.code, "output_too_large")
        status = self.rejected(self.cli(source, target), "output_too_large")
        self.assertEqual(status["limit_bytes"], converter.MAX_RESOURCE_BYTES)
        self.assertEqual(source.read_bytes(), raw)
        self.assertEqual(list(self.output.iterdir()), [])

    def test_windows_path_ctime_can_differ_from_handle_ctime(self):
        source = self.source / "rewritten.mes"
        raw = b"{1}{test}"
        source.write_bytes(raw)
        common = dict(st_mode=stat.S_IFREG | 0o600, st_ino=13, st_dev=42,
                      st_size=len(raw), st_mtime_ns=300)
        for stamps in ({}, {"st_birthtime_ns": 100}):
            with self.subTest(birthtime_available=bool(stamps)):
                named = SimpleNamespace(**common, **stamps, st_ctime_ns=100)
                opened = SimpleNamespace(**common, **stamps, st_ctime_ns=300)
                with patch.object(converter, "WINDOWS", True), \
                     patch.object(converter.Path, "lstat", side_effect=[named, named]), \
                     patch.object(converter.os, "fstat", side_effect=[opened, opened]):
                    self.assertEqual(converter.read_regular(source), raw)

    def test_metadata_comparison_still_refuses_observed_input_changes(self):
        source = self.source / "changed.mes"
        raw = b"{1}{test}"
        source.write_bytes(raw)
        common = dict(st_mode=stat.S_IFREG | 0o600, st_ino=13, st_dev=42,
                      st_size=len(raw), st_mtime_ns=300, st_birthtime_ns=100)
        named = SimpleNamespace(**common, st_ctime_ns=100)
        opened = SimpleNamespace(**common, st_ctime_ns=300)

        def changed(snapshot, **changes):
            return SimpleNamespace(**{**vars(snapshot), **changes})

        for case, windows, start, end, final_path in (
            ("new descriptor inode", True, changed(opened, st_ino=14), opened, named),
            ("non-regular input descriptor", True, changed(opened, st_mode=stat.S_IFIFO), opened, named),
            ("larger opened descriptor", True, changed(opened, st_size=converter.MAX_RESOURCE_BYTES + 1),
             opened, named),
            ("different path/handle mtime", True, changed(opened, st_mtime_ns=400), opened, named),
            ("same handle now has different ctime", True, opened, changed(opened, st_ctime_ns=400), named),
            ("same handle now has different mtime", True, opened, changed(opened, st_mtime_ns=400), named),
            ("path was replaced", True, opened, opened, changed(named, st_ino=14)),
            ("path has different explicit creation time", True, opened, opened,
             changed(named, st_birthtime_ns=400)),
            ("POSIX path/descriptor ctime differs", False, opened, opened, named),
        ):
            with self.subTest(case=case):
                with patch.object(converter, "WINDOWS", windows), \
                     patch.object(converter.Path, "lstat", side_effect=[named, final_path]), \
                     patch.object(converter.os, "fstat", side_effect=[start, end]):
                    with self.assertRaises(converter.ConversionError) as error:
                        converter.read_regular(source)
                self.assertEqual(error.exception.code, "input_changed")
                self.assertEqual(source.read_bytes(), raw)

    def test_source_growth_attempt_is_read_with_original_size_bound(self):
        source = self.source / "growth.mes"
        raw = b"{1}{test}"
        source.write_bytes(raw)
        requests = []
        open_fd = converter.os.fdopen

        class GrowingInput:
            def __init__(self, fd, mode):
                self.stream = open_fd(fd, mode)

            def __enter__(self):
                return self

            def __exit__(self, *_):
                self.stream.close()

            def fileno(self):
                return self.stream.fileno()

            def read(self, size):
                requests.append(size)
                with source.open("ab") as stream:
                    stream.write(b"x" * 4096)
                return self.stream.read(size)

        stdout, stderr = io.StringIO(), io.StringIO()
        with patch.object(converter.os, "fdopen", GrowingInput):
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                status = converter.main(["--input", str(source), "--output", str(self.output/"result.mes")])
        self.assertEqual(status, 1)
        self.assertEqual(stdout.getvalue(), "")
        self.assertEqual(json.loads(stderr.getvalue())["code"], "input_changed")
        self.assertEqual(requests, [len(raw) + 1])
        self.assertEqual(source.read_bytes(), raw + b"x" * 4096)
        self.assertEqual(list(self.output.iterdir()), [])

    def test_pack_marker_protects_sibling_paths_but_allows_independent_staging(self):
        pack, staging = self.source / "original", self.source / "staging"
        source = pack / "global/mes/original.mes"
        forbidden = pack / "module/mes/result.mes"
        permitted = staging / "module/mes/result.mes"
        for path in (source, forbidden, permitted):
            path.parent.mkdir(parents=True, exist_ok=True)
        marker = pack / "pack.json"
        marker_bytes = b'{"encoding":"windows-1252"}'
        marker.write_bytes(marker_bytes)
        (staging / "pack.json").write_bytes(b'{"encoding":"utf-8"}')
        raw = b"{1}{caf\xe9}"
        source.write_bytes(raw)
        self.rejected(self.cli(source, forbidden), "output_inside_source_pack")
        self.assertEqual(list(forbidden.parent.iterdir()), [])
        self.assertEqual(source.read_bytes(), raw)
        self.assertEqual(marker.read_bytes(), marker_bytes)
        result = self.cli(source, permitted)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(permitted.read_bytes().decode("utf-8").encode("cp1252"), raw)

        with self.subTest("aliased staging directory"):
            alias = self.output / "pack-view"
            try:
                alias.symlink_to(forbidden.parent, target_is_directory=True)
            except (NotImplementedError, OSError) as error:
                if sys.platform == "win32" and (
                    isinstance(error, NotImplementedError)
                    or getattr(error, "winerror", None) in {1, 50, 1314}
                ):
                    self.skipTest("Windows test host cannot create a directory symlink")
                raise
            self.rejected(self.cli(source, alias / forbidden.name), "output_inside_source_pack")
            self.assertEqual(list(forbidden.parent.iterdir()), [])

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
