#!/usr/bin/env python3
"""Losslessly convert one Windows-1252 MES/DLG file in a staging tree.

Requires a separate, existing staging directory on a local filesystem that
supports hard links (for example NTFS or APFS). There is no unsafe fallback.
Never overwrites the destination or edits the source. A successful result is
UTF-8/NFC without BOM and round-trips exactly. Explicitly choose this tool only
for known Windows-1252 input; it does not guess encoding or validate syntax.
If output is committed but temporary cleanup fails, the JSON success receipt
still includes the output digest and reports a cleanup warning.
"""
import argparse
import errno
import hashlib
import json
import os
from pathlib import Path
import stat
import sys
import tempfile
import unicodedata


class ConversionError(Exception):
    def __init__(self, code, message, **details):
        super().__init__(message)
        self.code = code
        self.details = details


def utf8_nfc(text):
    if unicodedata.normalize("NFC", text) != text:
        raise ConversionError("not_nfc", "NFC would change the decoded text; no output written")
    return text.encode("utf-8")


def convert_bytes(raw):
    for bom in (b"\xef\xbb\xbf", b"\xff\xfe", b"\xfe\xff", b"\x00\x00\xfe\xff"):
        if raw.startswith(bom):
            raise ConversionError("unexpected_bom", "Expected BOM-free Windows-1252 input")
    if b"\x00" in raw:
        raise ConversionError("nul_byte", "NUL bytes are not supported in these text resources",
                              offset=raw.index(b"\x00"))
    try:
        text = raw.decode("cp1252")
    except UnicodeDecodeError as error:
        raise ConversionError("invalid_cp1252", "Undefined Windows-1252 byte",
                              offset=error.start, byte=raw[error.start]) from error
    encoded = utf8_nfc(text)
    if encoded.decode("utf-8").encode("cp1252") != raw:
        raise ConversionError("round_trip_mismatch", "UTF-8 would not round-trip to the input bytes")
    return encoded


def read_regular(path):
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode):
        raise ConversionError("input_not_regular", "Input must be a regular file, not a symlink")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(path, flags), "rb") as stream:
        after = os.fstat(stream.fileno())
        if not stat.S_ISREG(after.st_mode) or not os.path.samestat(before, after):
            raise ConversionError("input_changed", "Input changed before it could be read")
        raw = stream.read()
        final = os.fstat(stream.fileno())
        if after.st_size != final.st_size or after.st_mtime_ns != final.st_mtime_ns:
            raise ConversionError("input_changed", "Input changed while it was read")
        return raw


def write_new_file(path, data):
    temporary = None
    published = False
    warning = None
    try:
        # Publish only a complete file and do not replace even a dangling
        # symlink or an output created by another process during conversion.
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".convert-cp1252-",
                                         delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        try:
            os.link(temporary, path)
            published = True
        except FileExistsError as error:
            raise ConversionError("output_exists", "Choose a new output file") from error
    finally:
        if temporary is not None:
            try:
                temporary.unlink(missing_ok=True)
            except OSError as error:
                if published:
                    warning = {
                        "code": "temporary_cleanup_failed",
                        "reason": errno.errorcode.get(error.errno, "UNKNOWN"),
                        "path": str(temporary),
                        "message": "Output was committed; remove the remaining temporary link",
                    }
                # If publication failed, retain the original exception.
    return warning


class JsonArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        raise ConversionError("arguments", message)


def main(argv=None):
    parser = JsonArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="known Windows-1252 .mes/.dlg file")
    parser.add_argument("--output", type=Path, required=True, help="new file in separate existing directory")
    try:
        args = parser.parse_args(argv)
        source, target = args.input, args.output
        if source.suffix.lower() not in {".mes", ".dlg"} or target.suffix.lower() != source.suffix.lower():
            raise ConversionError("file_type", "Input and output must use the same .mes or .dlg extension")
        source_parent = source.parent.resolve(strict=True)
        target_parent = target.parent.resolve(strict=True)
        if not target_parent.is_dir():
            raise ConversionError("output_directory", "Output parent must be an existing directory")
        if os.path.samefile(source_parent, target_parent):
            raise ConversionError("output_directory", "Choose an output directory separate from the input")
        source, target = source_parent / source.name, target_parent / target.name
        if os.path.lexists(target):
            raise ConversionError("output_exists", "Choose a new output file")
        raw = read_regular(source)
        converted = convert_bytes(raw)
        warning = write_new_file(target, converted)
        receipt = {
            "status": "ok",
            "source": {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()},
            "output": {"bytes": len(converted), "sha256": hashlib.sha256(converted).hexdigest()},
        }
        if warning is not None:
            receipt["warnings"] = [warning]
        print(json.dumps(receipt, sort_keys=True))
    except ConversionError as error:
        print(json.dumps({"status": "error", "code": error.code, "message": str(error),
                          **error.details}, sort_keys=True), file=sys.stderr)
        return 2 if error.code == "arguments" else 1
    except (OSError, RuntimeError) as error:
        kind = (errno.errorcode.get(error.errno, "UNKNOWN") if isinstance(error, OSError)
                else "RESOLUTION")
        print(json.dumps({"status": "error", "code": "filesystem", "reason": kind,
                          "message": "Check the input file, output directory and filesystem permissions"},
                         sort_keys=True), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
