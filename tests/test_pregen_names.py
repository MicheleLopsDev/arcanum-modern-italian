#!/usr/bin/env python3
"""Check that built-in pregen names follow the current language without
overwriting names set by mods."""
import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
engine = (root / 'source/src/game/proto.c').read_text(encoding='utf-8')


def function(signature):
    start = engine.index(signature + '\n{')
    return engine[start:engine.index('\n}\n', start) + 3]


init = function('bool proto_init(GameInitInfo* init_info)')
assert init.index('obj_read(stream, &obj);') < init.index('proto_refresh_pregen_names();'), \
    'names must be set after cached prototypes are read'

# New cache files: the generator stores no translated name for built-in pregens.
generator = function('void sub_468930(int64_t obj, int description)')
pc = generator[generator.index('    case OBJ_TYPE_PC:'):]
pc = pc[:pc.index('\n        break;\n    case ')]
assert re.findall(r'OBJ_F_PC_PLAYER_NAME, ([^)]*)\)', pc) == ['"none"'], \
    'only the generic PC may get a stored name'
assert 'auto_level_scheme_name' not in pc

# The default setup check compares the fields the generator sets per pregen.
setup = function('static bool pregen_has_default_setup(int64_t obj, int description)')
for field in ('OBJ_F_CRITTER_AUTO_LEVEL_SCHEME', 'OBJ_F_CRITTER_PORTRAIT', 'OBJ_F_CRITTER_INVENTORY_SOURCE',
              'OBJ_F_PC_BACKGROUND', 'OBJ_F_PC_BACKGROUND_TEXT', 'STAT_RACE', 'STAT_GENDER',
              'sub_468930(reference, description);', 'obj_deallocate(reference);'):
    assert field in setup, field

sources_type = engine[engine.index('typedef struct PregenNameSources'):]
sources_type = sources_type[:sources_type.index('} PregenNameSources;') + len('} PregenNameSources;')]

code = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define OBJ_HANDLE_NULL 0
#define FREE(ptr) free(ptr)
#define PREGEN_NAME_PACKS 32
#define MES_FILE_HANDLE_INVALID (-1)
typedef int mes_file_handle_t;
typedef struct { int num; const char* str; } MesFileEntry;
enum { OBJ_TYPE_PC = 0, OBJ_TYPE_COUNT = 1 };
enum { OBJ_F_CRITTER_AUTO_LEVEL_SCHEME, OBJ_F_PC_PLAYER_NAME };
typedef struct { int id; } ObjectID;
@@SOURCES_TYPE@@

#define COUNT 9
static int dword_5B37FC[OBJ_TYPE_COUNT] = { 0 };
static int dword_5B384C[OBJ_TYPE_COUNT] = { COUNT };
static int schemes[COUNT] = { 0, 76, 76, 76, 76, 76, 76, 76, 77 };
static bool modified[COUNT];
static char* names[COUNT];
static bool russian;
static int logged, loaded, unloaded;

/* Russian language pack, and a second installed pack. */
static const char ru_pack[] =
    "// you can name 50 advancement schemes\r\n{0}{\xd0\x9d\xd0\xb5\xd1\x82}\r\n"
    "{76}{\xd0\x9c\xd1\x8d\xd1\x80\xd0\xb2\xd0\xb8\xd0\xbd}\r\n{77}{\xd0\x93\xd0\xbe\xd0\xb4\xd1\x84\xd1\x80\xd0\xb8}\r\n";
static const char de_pack[] = "{76}{Merwin Taumelbach}\n{77}{Gottfried}\n";
#define RU_MERWIN "\xd0\x9c\xd1\x8d\xd1\x80\xd0\xb2\xd0\xb8\xd0\xbd"
#define RU_GODFREY "\xd0\x93\xd0\xbe\xd0\xb4\xd1\x84\xd1\x80\xd0\xb8"

static ObjectID sub_468860(int description) { return (ObjectID){ description }; }
static int64_t obj_pool_perm_lookup(ObjectID oid) { return oid.id + 1; }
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
    if (scheme == 76) return russian ? RU_MERWIN : "Merwin Tumblebrook";
    if (scheme == 77) return russian ? RU_GODFREY : "Godfrey Castleburger";
    return NULL;
}
/* The base game's `gamelevelname.mes` from arcanum3.dat. */
static bool mes_search(mes_file_handle_t file, MesFileEntry* entry)
{
    assert(file == 7);
    entry->str = entry->num == 76 ? "Merwin Tumblebrook" : entry->num == 77 ? "Godfrey Castleburger" : NULL;
    return entry->str != NULL;
}
static bool pregen_has_default_setup(int64_t obj, int description)
{
    assert(obj == description + 1);
    return !modified[description];
}
static void pregen_name_sources_load(PregenNameSources* sources)
{
    sources->base = 7;
    sources->packs[0] = strdup(ru_pack);
    sources->packs[1] = strdup(de_pack);
    sources->num_packs = 2;
    loaded++;
}
static void pregen_name_sources_unload(PregenNameSources* sources)
{
    for (int index = 0; index < sources->num_packs; index++) free(sources->packs[index]);
    unloaded++;
}
static void tig_debug_printf(const char* format, ...) { (void)format; logged++; }
@@MES_TEXT@@
@@OFFICIAL@@
@@REFRESH@@
static void set(int index, const char* name) { free(names[index]); names[index] = name ? strdup(name) : NULL; }
int main(void)
{
    /* Mes text parsing. */
    assert(pregen_name_in_mes_text(ru_pack, 76, RU_MERWIN));
    assert(!pregen_name_in_mes_text(ru_pack, 77, RU_MERWIN));
    assert(!pregen_name_in_mes_text(ru_pack, 76, "\xd0\x9c\xd1\x8d\xd1\x80"));   /* prefix only */
    assert(!pregen_name_in_mes_text("// {76}{Merwin}\n", 76, "Merwin"));         /* comment */
    assert(!pregen_name_in_mes_text("{76}{Merwin", 76, "Merwin"));                /* unterminated */

    set(0, "none");                  /* generic PC, no scheme */
    set(1, RU_MERWIN);               /* cache made in Russian */
    set(2, NULL);                    /* new cache: no stored name */
    set(3, "");                      /* blank */
    set(4, "Merwin the Bold");       /* name set by a mod */
    set(5, RU_MERWIN);               /* official name, but a mod changed the pregen */
    modified[5] = true;
    set(6, "Merwin Taumelbach");     /* another installed pack */
    set(7, RU_GODFREY);              /* official, but for another pregen */
    set(8, "Godfrey Castleburger");  /* already current */

    proto_refresh_pregen_names();
    assert(!strcmp(names[0], "none"));
    assert(!strcmp(names[1], "Merwin Tumblebrook"));
    assert(!strcmp(names[2], "Merwin Tumblebrook"));
    assert(!strcmp(names[3], "Merwin Tumblebrook"));
    assert(!strcmp(names[4], "Merwin the Bold"));
    assert(!strcmp(names[5], RU_MERWIN));
    assert(!strcmp(names[6], "Merwin Tumblebrook"));
    assert(!strcmp(names[7], RU_GODFREY));
    assert(!strcmp(names[8], "Godfrey Castleburger"));
    assert(logged == 1 && loaded == 1 && unloaded == 1);

    /* Switching to Russian: base-game English names are official too. */
    russian = true;
    proto_refresh_pregen_names();
    assert(!strcmp(names[1], RU_MERWIN));
    assert(!strcmp(names[3], RU_MERWIN));
    assert(!strcmp(names[4], "Merwin the Bold"));
    assert(!strcmp(names[8], RU_GODFREY));
    assert(loaded == 2 && unloaded == 2);

    for (int index = 0; index < COUNT; index++) free(names[index]);
    puts("PASS: pregen names follow the current language and keep custom names");
    return 0;
}
'''
code = (code.replace('@@SOURCES_TYPE@@', sources_type)
        .replace('@@MES_TEXT@@', function('static bool pregen_name_in_mes_text(const char* text, int num, const char* name)'))
        .replace('@@OFFICIAL@@', function('static bool pregen_name_is_official(PregenNameSources* sources, int scheme, const char* name)'))
        .replace('@@REFRESH@@', function('static void proto_refresh_pregen_names(void)')))

with tempfile.TemporaryDirectory(prefix='renaissance-pregen-names-') as tmp:
    source = Path(tmp) / 'test.c'
    binary = Path(tmp) / 'test'
    source.write_text(code, encoding='utf-8')
    cc = shlex.split(os.environ.get('CC', 'cc -fsanitize=address,undefined -fno-sanitize-recover=all'))
    subprocess.run(cc + ['-std=gnu11', '-Wall', '-Wextra', '-Werror', '-Wno-unused-parameter',
                         str(source), '-o', str(binary)], check=True)
    subprocess.run([str(binary)], check=True)
