#!/usr/bin/env python3
"""Check that pregen names from cached prototypes follow the current language."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
engine = (root / 'source/src/game/proto.c').read_text(encoding='utf-8')
start = engine.index('static void proto_refresh_pregen_names(void)\n{')
implementation = engine[start:engine.index('\n}\n', start) + 3]
init = engine[engine.index('bool proto_init('):]
init = init[:init.index('\n}\n')]
assert init.index('obj_read(stream, &obj);') < init.index('proto_refresh_pregen_names();'), \
    'names must be refreshed after cached prototypes are read'

code = r'''
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define OBJ_HANDLE_NULL 0
#define FREE(ptr) free(ptr)
enum { OBJ_TYPE_PC = 0, OBJ_TYPE_COUNT = 1 };
enum { OBJ_F_CRITTER_AUTO_LEVEL_SCHEME, OBJ_F_PC_PLAYER_NAME };
typedef struct { int id; } ObjectID;
static int dword_5B37FC[OBJ_TYPE_COUNT] = { 0 };
static int dword_5B384C[OBJ_TYPE_COUNT] = { 4 };
static int schemes[4] = { 0, 76, 77, 78 };
static char* names[4];
static int logged;
static ObjectID sub_468860(int description) { return (ObjectID){ description }; }
static int64_t obj_pool_perm_lookup(ObjectID oid) { return oid.id == 3 ? OBJ_HANDLE_NULL : oid.id + 1; }
static int obj_field_int32_get(int64_t obj, int field) { assert(field == OBJ_F_CRITTER_AUTO_LEVEL_SCHEME); return schemes[obj - 1]; }
static void obj_field_string_get(int64_t obj, int field, char** value)
{
    assert(field == OBJ_F_PC_PLAYER_NAME);
    *value = names[obj - 1] ? strdup(names[obj - 1]) : NULL;
}
static void obj_field_string_set(int64_t obj, int field, const char* value)
{
    assert(field == OBJ_F_PC_PLAYER_NAME);
    free(names[obj - 1]);
    names[obj - 1] = strdup(value);
}
static const char* auto_level_scheme_name(int scheme)
{
    return scheme == 76 ? "Merwin Tumblebrook" : scheme == 77 ? "Godfrey Castleburger" : NULL;
}
static void tig_debug_printf(const char* format, ...) { (void)format; logged++; }
IMPLEMENTATION
int main(void)
{
    names[0] = strdup("none");
    names[1] = strdup("\xd0\x9c\xd1\x8d\xd1\x80\xd0\xb2\xd0\xb8\xd0\xbd");
    names[2] = NULL;
    proto_refresh_pregen_names();
    assert(!strcmp(names[0], "none"));
    assert(!strcmp(names[1], "Merwin Tumblebrook"));
    assert(!strcmp(names[2], "Godfrey Castleburger"));
    assert(logged == 1);
    proto_refresh_pregen_names();
    assert(logged == 1);
    puts("PASS: cached pregen names follow the current language");
    return 0;
}
'''.replace('IMPLEMENTATION', implementation)

with tempfile.TemporaryDirectory(prefix='renaissance-pregen-names-') as tmp:
    source = Path(tmp) / 'test.c'
    binary = Path(tmp) / 'test'
    source.write_text(code, encoding='utf-8')
    cc = shlex.split(os.environ.get('CC', 'cc -fsanitize=address,undefined -fno-sanitize-recover=all'))
    subprocess.run(cc + ['-std=gnu11', '-Wall', '-Wextra', '-Werror', '-Wno-unused-parameter',
                         str(source), '-o', str(binary)], check=True)
    subprocess.run([str(binary)], check=True)
