"""Route the missing-art cache outside a mounted language pack without game data."""
import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile


root = Path(__file__).resolve().parents[1]
name = (root / "source/src/game/name.c").read_text()
tig = (root / "source/first_party/tig/src/file.c").read_text()
tig_header = (root / "source/first_party/tig/include/tig/file.h").read_text()


def function(source, name):
    start = re.search(rf"^(?:static )?\w+ {name}\([^;\n]*\)\n\{{", source, re.M).start()
    return source[start:source.index("\n}", start) + 2]


def c_type(source, kind, name):
    return re.search(rf"^typedef {kind} {name} \{{.*?^\}} {name};", source, re.M | re.S).group()


# Exercise the real path routing and cache I/O with plain-directory repository
# fixtures. Database lookup, platform path normalization and SDL are stubs.
harness = r"""
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#define TIG_MAX_PATH 512
#define TIG_FILE_DATABASE 0x1
#define TIG_FILE_PLAIN 0x2
#define TIG_FILE_REPOSITORY_DATABASE 0x1
#define TIG_FILE_REPOSITORY_DIRECTORY 0x2
#define TIG_FILE_IGNORE_DATABASE 0x1
#define TIG_DATABASE_ENTRY_0x100 0x100
#define TIG_DATABASE_ENTRY_0x200 0x200
#define PATH_SEPARATOR '/'

typedef struct TigDatabase TigDatabase;
typedef struct TigDatabaseFileHandle TigDatabaseFileHandle;
typedef struct { unsigned flags; } TigDatabaseEntry;
""" + "\n".join((
    c_type(tig_header, "enum", "TigFileSourceKind"),
    c_type(tig_header, "struct", "TigFileSource"),
    c_type(tig, "struct", "TigFile"),
    c_type(tig, "struct", "TigFileRepository"),
)) + r"""

static TigFileRepository* tig_file_repositories_head;

static void compat_join_path(char* out, size_t size, const char* dir, const char* name)
{
    assert(snprintf(out, size, "%s/%s", dir, name) < (int)size);
}

static void compat_append_path(char* out, size_t size, const char* path)
{
    size_t off = strlen(out);
    assert(snprintf(out + off, size - off, "%s%s", off ? "/" : "", path) < (int)(size - off));
}

static bool SDL_CreateDirectory(const char* path)
{
    struct stat status;
    return mkdir(path, 0700) == 0 || (stat(path, &status) == 0 && S_ISDIR(status.st_mode));
}

#define compat_fopen fopen
#define compat_resolve_path(path) ((void)(path))
#define tig_file_ignored(path) ((void)(path), 0u)
#define tig_database_get_entry(database, path, entry) ((void)(database), (void)(path), (void)(entry), false)
#define tig_database_fopen_entry(database, entry, mode) ((void)(database), (void)(entry), (void)(mode), NULL)
""" + "\n".join(function(tig, name) for name in (
    "tig_file_mkdir_ex_native", "tig_file_from_marked_root", "tig_file_open_internal_native",
)) + r"""

static bool tig_file_mkdir(const char* path)
{
    return tig_file_mkdir_ex_native(path) == 0;
}

static TigFile* tig_file_fopen(const char* path, const char* mode)
{
    static TigFile stream;
    char native_path[TIG_MAX_PATH];
    assert(strlen(path) < sizeof(native_path));
    strcpy(native_path, path);
    for (char* p = native_path; *p; ++p) {
        if (*p == '\\') *p = '/';
    }
    return tig_file_open_internal_native(native_path, mode, &stream) ? &stream : NULL;
}

static int tig_file_fclose(TigFile* stream) { return fclose(stream->impl.plain_file_stream); }
#define tig_file_fread(data, size, count, stream) fread(data, size, count, (stream)->impl.plain_file_stream)
#define tig_file_fwrite(data, size, count, stream) fwrite(data, size, count, (stream)->impl.plain_file_stream)

static unsigned int missing_critter_art[] = {41};
static unsigned int missing_monster_art[] = {42};
static unsigned int missing_unique_npc_art[] = {43};
static unsigned int num_critter_art = 1, num_monster_art = 1, num_unique_npc_art = 1;
static int sub_41D390(void) { return 7; }
""" + "\n".join(
    line for line in name.splitlines()
    if (line.startswith("static const char* ") and "missing.dat" in line)
    or re.fullmatch(r'static const char\* \w+ = "(?:\./)?art";', line)
) + "\n" + function(name, "name_missing_art_load") + "\n" + function(name, "name_missing_art_save") + r"""

int main(int argc, char** argv)
{
    assert(argc == 2);
    TigFileRepository base = {.type = TIG_FILE_REPOSITORY_DIRECTORY, .path = "."};
    TigFileRepository pack = {.type = TIG_FILE_REPOSITORY_DIRECTORY, .path = "language/global", .next = &base};
    TigFileRepository older = {.type = TIG_FILE_REPOSITORY_DIRECTORY, .path = "older", .next = &base};
    const char* scenario = argv[1];
    if (strcmp(scenario, "legacy") == 0) {
        tig_file_repositories_head = &older;
        missing_critter_art[0] = 0;
        missing_monster_art[0] = 0;
        missing_unique_npc_art[0] = 0;
        assert(name_missing_art_load());
        assert(missing_critter_art[0] == 41);
        assert(missing_monster_art[0] == 42);
        assert(missing_unique_npc_art[0] == 43);
        assert(access("art", F_OK) != 0);
        return 0;
    }
    tig_file_repositories_head = strcmp(scenario, "plain") == 0 ? &base : &pack;
    assert(!name_missing_art_load());
    if (strcmp(scenario, "blocked") == 0) {
        assert(!name_missing_art_save());
        assert(!name_missing_art_load());
    } else {
        assert(name_missing_art_save());
        assert(access("art/missing.dat", F_OK) == 0);
        missing_critter_art[0] = 0;
        missing_monster_art[0] = 0;
        missing_unique_npc_art[0] = 0;
        assert(name_missing_art_load());
        assert(missing_critter_art[0] == 41);
        assert(missing_monster_art[0] == 42);
        assert(missing_unique_npc_art[0] == 43);
    }
    assert(access("language/global/art", F_OK) != 0);
    return 0;
}
"""

with tempfile.TemporaryDirectory() as temp:
    temp = Path(temp)
    source = temp / "cache.c"
    source.write_text(harness)
    binary = temp / "cache"
    subprocess.run(
        [*shlex.split(os.environ.get("CC", "cc")), "-std=c11", "-Wall", "-Wextra",
         "-Werror", str(source), "-o", str(binary)],
        check=True,
    )
    for scenario in ("mounted", "plain", "blocked", "legacy"):
        fixture = temp / scenario
        fixture.mkdir()
        if scenario != "plain":
            payload = fixture / "language/global/mes/fixture.mes"
            payload.parent.mkdir(parents=True)
            payload.write_text("{1}{Synthetic pack string}\n")
        if scenario == "blocked":
            (fixture / "art").write_text("The cache directory is unavailable.")
        if scenario == "legacy":
            old = fixture / "older/art/missing.dat"
            old.parent.mkdir(parents=True)
            old.write_bytes((temp / "plain/art/missing.dat").read_bytes())
        subprocess.run([binary, scenario], cwd=fixture, check=True)
        if scenario != "plain":
            assert payload.read_text() == "{1}{Synthetic pack string}\n"
print("Missing-art cache: mounted pack, plain, unavailable, legacy passed")
