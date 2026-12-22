#!/usr/bin/env python3
"""Check that ordinary random encounter counts round-trip independently."""

import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile


root = Path(__file__).resolve().parents[1]
source = (root / "source/src/ui/wmap_rnd.c").read_text(encoding="utf-8")


def extract(pattern):
    match = re.search(pattern, source, flags=re.MULTILINE | re.DOTALL)
    if match is None:
        raise RuntimeError(f"Missing encounter declaration: {pattern}")
    return match.group()


code = r'''
#include <assert.h>
#include <limits.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
'''
for name in ("WmapRndEncounterTableEntry", "WmapRndEncounterTable", "WmapRndSaveInfo"):
    code += "\n" + extract(rf"^typedef struct {name} \{{.*?^\}} {name};$")
code += r'''
typedef struct {
    unsigned char data[64];
    size_t written;
    size_t read;
} TigFile;

typedef struct {
    TigFile* stream;
} GameLoadInfo;

static bool wmap_rnd_disabled;
static bool wmap_rnd_initialized = true;
static int wmap_rnd_num_encounter_tables;
static WmapRndEncounterTable* wmap_rnd_encounter_tables;

/* Initialize temporary test storage so only functional results are compared. */
#define MALLOC(size) calloc(1, (size))
#define FREE(ptr) free(ptr)

static size_t tig_file_fwrite(const void* ptr, size_t size, size_t count, TigFile* stream)
{
    size_t length = size * count;
    assert(length <= sizeof(stream->data) - stream->written);
    memcpy(stream->data + stream->written, ptr, length);
    stream->written += length;
    return count;
}

static size_t tig_file_fread(void* ptr, size_t size, size_t count, TigFile* stream)
{
    size_t length = size * count;
    assert(length <= stream->written - stream->read);
    memcpy(ptr, stream->data + stream->read, length);
    stream->read += length;
    return count;
}

static void tig_debug_println(const char* message)
{
    (void)message;
}
'''
for name in ("wmap_rnd_save", "wmap_rnd_load"):
    code += "\n" + extract(rf"^bool {name}\([^\n]+\)\n\{{.*?^\}}$")
code += r'''
static void round_trip(int count)
{
    WmapRndEncounterTableEntry entries[] = {
        { .message_num = 101, .trigger_cnt = 2 },
        { .message_num = 202, .trigger_cnt = 5 },
    };
    WmapRndEncounterTable tables[] = {
        { .num_entries = count > 0, .entries = &entries[0] },
        { .num_entries = count > 1, .entries = &entries[1] },
    };
    wmap_rnd_num_encounter_tables = 2;
    wmap_rnd_encounter_tables = tables;

    TigFile stream = { 0 };
    assert(wmap_rnd_save(&stream));
    assert(stream.written == sizeof(int) + (size_t)count * sizeof(WmapRndSaveInfo));
    for (int i = 0; i < count; ++i) {
        entries[i].trigger_cnt = 0;
    }
    GameLoadInfo load = { .stream = &stream };
    assert(wmap_rnd_load(&load));
    assert(stream.read == stream.written);
    if ((count > 0 && entries[0].trigger_cnt != 2)
        || (count > 1 && entries[1].trigger_cnt != 5)) {
        fprintf(stderr, "%d-entry round trip: got %d,%d, expected 2,5\n",
            count, entries[0].trigger_cnt, entries[1].trigger_cnt);
        exit(EXIT_FAILURE);
    }
    printf("%d-entry round trip passed\n", count);
}

static void legacy_duplicate_keys(void)
{
    WmapRndEncounterTableEntry entries[] = {
        { .message_num = 50000, .trigger_cnt = 2 },
        { .message_num = 50000, .trigger_cnt = 3 },
        { .message_num = 50000, .trigger_cnt = 0 },
    };
    WmapRndEncounterTable table = { .num_entries = 3, .entries = entries };
    wmap_rnd_num_encounter_tables = 1;
    wmap_rnd_encounter_tables = &table;
    TigFile stream = { 0 };
    assert(wmap_rnd_save(&stream));

    // Reload into the corrected table, with a stale count from a previous game.
    entries[1].message_num = 50001;
    entries[2].message_num = 50002;
    entries[2].trigger_cnt = 9;
    GameLoadInfo load = { .stream = &stream };
    assert(wmap_rnd_load(&load));
    assert(stream.read == stream.written);
    assert(entries[0].trigger_cnt == 5);
    assert(entries[1].trigger_cnt == 0 && entries[2].trigger_cnt == 0);
}

int main(void)
{
    legacy_duplicate_keys();
    round_trip(0);
    round_trip(1);
    round_trip(2);
    return EXIT_SUCCESS;
}
'''

with tempfile.TemporaryDirectory() as work:
    src = Path(work) / "encounter-save.c"
    binary = Path(work) / "encounter-save"
    src.write_text(code, encoding="utf-8")
    cc = shlex.split(os.environ.get("CC", "cc"))
    subprocess.run(
        [*cc, "-std=c11", "-Wall", "-Wextra", "-Werror", str(src), "-o", str(binary)],
        check=True,
    )
    subprocess.run([str(binary)], check=True)
