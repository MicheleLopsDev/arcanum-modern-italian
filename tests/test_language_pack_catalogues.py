#!/usr/bin/env python3
"""Prove the frozen legacy entries survive byte-for-byte in the modern catalogue."""
import json
from pathlib import Path
import re
import unittest


def entries(raw, format):
    # Decode bytes directly: universal-newline handling could hide byte drift.
    text = raw.decode("utf-8")
    wrapper = json.loads(text)
    if type(wrapper["format"]) is not int or wrapper["format"] != format:
        raise ValueError(f"expected catalogue format {format}")
    marker = re.search(r'^  "packs":\s*\[', text, re.MULTILINE)
    if marker is None:
        raise ValueError("expected the canonical packs array in the root object")
    decoder = json.JSONDecoder()
    pos = marker.end()
    records = []
    for expected in wrapper["packs"]:
        pos = re.compile(r"\s*").match(text, pos).end()
        record, end = decoder.raw_decode(text, pos)
        if record != expected:
            raise ValueError("packs array does not match the parsed entries")
        records.append(text[pos:end].encode("utf-8"))
        pos = re.compile(r"\s*").match(text, end).end()
        if text[pos] == ",":
            pos += 1
        elif text[pos] != "]":
            raise ValueError("invalid packs array")
    return records


def assert_legacy_entries(v1, v2):
    modern = set(entries(v2, 2))
    if not all(record in modern for record in entries(v1, 1)):
        raise ValueError("v2 omits or changes an exact v1 entry")


class CatalogueTests(unittest.TestCase):
    def test_checked_in_catalogues_preserve_legacy_records(self):
        launcher = Path(__file__).resolve().parents[1] / "tools/launcher"
        assert_legacy_entries((launcher / "language-packs.json").read_bytes(),
                              (launcher / "language-packs-2.json").read_bytes())

    def test_missing_or_changed_legacy_entry_fails(self):
        # The Rust crate independently validates the catalogue schemas; these
        # tiny records exercise the raw-byte rather than parsed-value proof.
        v1 = b'{\n  "format": 1,\n  "packs": [{"name": "old"}, {"name": "keep"}]\n}\n'
        v2 = v1.replace(b'"format": 1', b'"format": 2')
        assert_legacy_entries(v1, v2.replace(b'{"name": "keep"}', b'{"name": "keep"}, {"name": "new"}'))
        for invalid in [v2.replace(b', {"name": "keep"}', b''),
                        v2.replace(b'"name": "keep"', b'"name": "changed"'),
                        v2.replace(b'"name": "keep"', b'"name":"keep"')]:
            with self.assertRaisesRegex(ValueError, "omits or changes"):
                assert_legacy_entries(v1, invalid)


if __name__ == "__main__":
    unittest.main()
