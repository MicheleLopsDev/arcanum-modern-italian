"""Compile the shared diagnostic writer; use only temporary synthetic logs."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
HEADER = ROOT / "source/src/game/modern_diagnostic_log.h"
LIMIT = 1024 * 1024


def compile_probe(work, *defines):
    sdl = work / "SDL3"
    sdl.mkdir()
    # Stand-ins for SDL's metadata, replacement, and thread-local error APIs.
    (sdl / "SDL_filesystem.h").write_text(r'''
#ifndef TEST_SDL_FILESYSTEM_H_
#define TEST_SDL_FILESYSTEM_H_
#include <stdbool.h>
#include <stdint.h>
typedef enum { SDL_PATHTYPE_NONE, SDL_PATHTYPE_FILE, SDL_PATHTYPE_DIRECTORY, SDL_PATHTYPE_OTHER } SDL_PathType;
typedef struct { SDL_PathType type; uint64_t size; } SDL_PathInfo;
bool SDL_GetPathInfo(const char* path, SDL_PathInfo* info);
bool SDL_RenamePath(const char* from, const char* to);
#endif
''')
    (sdl / "SDL_error.h").write_text(r'''
#ifndef TEST_SDL_ERROR_H_
#define TEST_SDL_ERROR_H_
#include <stdbool.h>
const char* SDL_GetError(void);
bool SDL_SetError(const char* format, ...);
bool SDL_ClearError(void);
#endif
''')
    source = work / "test.c"
    source.write_text(r'''
#include <errno.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <SDL3/SDL_error.h>
#include <SDL3/SDL_filesystem.h>

static char sdl_error[128];

const char* SDL_GetError(void)
{
    return sdl_error;
}

bool SDL_SetError(const char* format, ...)
{
    va_list ap;
    va_start(ap, format);
    vsnprintf(sdl_error, sizeof(sdl_error), format, ap);
    va_end(ap);
    return false;
}

bool SDL_ClearError(void)
{
    sdl_error[0] = '\0';
    return true;
}

static FILE* checked_fopen(const char* path, const char* mode)
{
    if (getenv("TEST_APPEND_ONLY") && strcmp(mode, "ab") != 0) {
        errno = EACCES;
        return NULL;
    }
    return fopen(path, mode);
}

static int checked_rename(const char* from, const char* to)
{
    if (getenv("TEST_RENAME_REFUSED")) {
        errno = EACCES;
        return -1;
    }
    return rename(from, to);
}

static const char* preferred(const char* path, char* buffer, size_t length)
{
    const char* root = getenv("TEST_SDL_PREFERENCES");
    if (root == NULL || path[0] == '/') {
        return path;
    }
    int written = snprintf(buffer, length, "%s/%s", root, path);
    return written >= 0 && (size_t)written < length ? buffer : NULL;
}

bool SDL_GetPathInfo(const char* path, SDL_PathInfo* info)
{
    if (getenv("TEST_METADATA_REFUSED")) {
        return SDL_SetError("stat refused");
    }
    char buffer[2048];
    const char* resolved = preferred(path, buffer, sizeof(buffer));
    struct stat attr;
    // On iOS SDL first tries App Support, then the current directory.
    if (resolved == NULL || (stat(resolved, &attr) != 0
            && (resolved == path || stat(path, &attr) != 0))) {
        return SDL_SetError("stat refused");
    }
    info->type = S_ISREG(attr.st_mode) ? SDL_PATHTYPE_FILE : SDL_PATHTYPE_OTHER;
    info->size = (uint64_t)attr.st_size;
    return true;
}

bool SDL_RenamePath(const char* from, const char* to)
{
    char source[2048];
    char target[2048];
    // Unlike metadata lookup, SDL's iOS rename has no cwd fallback.
    from = preferred(from, source, sizeof(source));
    to = preferred(to, target, sizeof(target));
    return (from != NULL && to != NULL && checked_rename(from, to) == 0)
        || SDL_SetError("rotation refused");
}

#define fopen checked_fopen
#define rename checked_rename
#include "modern_diagnostic_log.h"
#undef rename
#undef fopen

int main(int argc, char** argv)
{
    if (argc != 3) return 1;
    const char* original_error = getenv("TEST_SDL_ERROR");
    if (original_error == NULL) original_error = "";
    SDL_SetError("%s", original_error);
    errno = EDOM;
    modern_diagnostic_log_append(argv[1], argv[2], "event");
    if (errno != EDOM) return 2;
    return strcmp(SDL_GetError(), original_error) != 0 ? 3 : 0;
}
''')
    binary = work / "test"
    subprocess.run(
        shlex.split(os.environ.get("CC", "cc")) +
        ["-std=c11", "-Wall", "-Wextra", "-Werror", *defines,
         "-I", str(work), "-I", str(HEADER.parent), str(source), "-o", str(binary)], check=True)
    return binary


def run_probe(binary, active, previous, cwd=None, **controls):
    subprocess.run([binary, active, previous], env={**os.environ, **controls},
                   check=True, cwd=cwd)


class Rotation(unittest.TestCase):
    def test_native_writer(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder)
            binary = compile_probe(p)
            active, previous = p / "active.log", p / "previous.log"

            def run(**controls):
                run_probe(binary, active, previous, **controls)

            run()
            self.assertEqual(active.read_bytes(), b"event\n")
            self.assertFalse(previous.exists())
            with self.subTest("write-only active log"):
                active.chmod(0o200)
                try:
                    run(TEST_APPEND_ONLY="1")
                finally:
                    active.chmod(0o600)
                self.assertEqual(active.read_bytes(), b"event\nevent\n")
                self.assertFalse(previous.exists())

            active.write_bytes(b"a" * (LIMIT - 6))
            run()
            self.assertEqual(active.stat().st_size, LIMIT)
            self.assertFalse(previous.exists())
            run()
            self.assertEqual(previous.stat().st_size, LIMIT)
            self.assertEqual(active.read_bytes(), b"event\n")
            active.write_bytes(b"b" * (LIMIT - 1))
            run()
            self.assertEqual(previous.read_bytes(), b"b" * (LIMIT - 1))
            self.assertEqual(active.read_bytes(), b"event\n")

            for error in ("", "existing SDL error: 25%"):
                with self.subTest("refused replacement preserves both segments and error", error=error):
                    previous.write_bytes(b"previous event\n")
                    active.write_bytes(b"c" * LIMIT)
                    run(TEST_RENAME_REFUSED="1", TEST_SDL_ERROR=error)
                    self.assertEqual(previous.read_bytes(), b"previous event\n")
                    self.assertEqual(active.read_bytes(), b"c" * LIMIT)

            with self.subTest("refused metadata preserves existing error"):
                previous.write_bytes(b"previous event\n")
                active.write_bytes(b"event\n")
                run(TEST_METADATA_REFUSED="1", TEST_SDL_ERROR="existing SDL error: 25%")
                self.assertEqual(active.read_bytes(), b"event\n")
                self.assertEqual(previous.read_bytes(), b"previous event\n")

            if os.name == "posix":
                with self.subTest("rotate legacy log beyond a 32-bit file size"):
                    size = (1 << 32) + 32
                    with active.open("wb") as stream:
                        stream.truncate(LIMIT)
                        if os.fstat(stream.fileno()).st_blocks * 512 >= LIMIT:
                            self.skipTest("fixture filesystem does not support sparse files")
                        stream.truncate(size - 4)
                        stream.seek(size - 4)
                        stream.write(b"end\n")
                    run()
                    self.assertEqual(active.stat().st_size, len(b"event\n"))
                    self.assertEqual(active.read_bytes(), b"event\n")
                    self.assertEqual(previous.stat().st_size, size)
                    with previous.open("rb") as stream:
                        stream.seek(size - 4)
                        self.assertEqual(stream.read(), b"end\n")

            previous.unlink()
            previous.mkdir()
            (previous / "occupied").touch()
            active.write_bytes(b"c" * LIMIT)
            run()
            self.assertEqual(active.stat().st_size, LIMIT)
            self.assertTrue((previous / "occupied").exists())
            active.unlink()
            active.mkdir()
            run()
            self.assertTrue(active.is_dir())

    def test_ios_working_directory(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder)
            binary = compile_probe(p, "-DSDL_PLATFORM_IOS=1")
            documents, preferences = p / "Documents", p / "Application Support"
            documents.mkdir()
            preferences.mkdir()
            active, previous = "active.log", "previous.log"

            def run(**controls):
                run_probe(binary, active, previous, cwd=documents,
                          TEST_SDL_PREFERENCES=str(preferences), **controls)

            for duplicate in (False, True):
                with self.subTest(preferences_copy=duplicate):
                    cwd_segment = b"d" * LIMIT
                    (documents / active).write_bytes(cwd_segment)
                    (documents / previous).write_bytes(b"old Documents event\n")
                    if duplicate:
                        (preferences / active).write_bytes(b"p" * LIMIT)
                        (preferences / previous).write_bytes(b"old App Support event\n")

                    run(TEST_RENAME_REFUSED="1", TEST_SDL_ERROR="existing SDL error")
                    self.assertEqual((documents / active).read_bytes(), cwd_segment)
                    self.assertEqual((documents / previous).read_bytes(), b"old Documents event\n")
                    run(TEST_SDL_ERROR="existing SDL error")
                    self.assertEqual((documents / active).read_bytes(), b"event\n")
                    self.assertEqual((documents / previous).read_bytes(), cwd_segment)
                    if duplicate:
                        self.assertEqual((preferences / active).read_bytes(), b"p" * LIMIT)
                        self.assertEqual((preferences / previous).read_bytes(), b"old App Support event\n")
                    else:
                        self.assertEqual(list(preferences.iterdir()), [])

    def test_scope(self):
        for name, active, previous in (
            ("sector.c", "sector-save-errors.log", "sector-save-errors.previous.log"),
            ("modern_world_updates.c", "world-updates/errors.log", "world-updates/errors.previous.log"),
        ):
            s = (HEADER.parent / name).read_text()
            self.assertIn(f'modern_diagnostic_log_append("ArcanumModern/{active}",', s)
            self.assertIn(f'"ArcanumModern/{previous}"', s)


if __name__ == "__main__":
    unittest.main()
