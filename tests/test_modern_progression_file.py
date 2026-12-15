"""Verify the progression sidecar and final-load diagnostics without game data."""
import os
from pathlib import Path
import subprocess
import tempfile


root = Path(__file__).resolve().parents[1]
src = root / "source/src"
codec = (src / "game/modern_progression_file.inc").read_text()
gamelib = (src / "game/gamelib.c").read_text()
start = gamelib.index('    save_diagnostic_phase = "finalize";')
finalize = gamelib[start:gamelib.index("    ui_progressbar_update(MODULE_COUNT + 2);", start)]
save_log = (src / "game/modern_save_log.inc").read_text()

harness = r'''
#include <assert.h>
#include <errno.h>
#include <stdio.h>
#include <sys/stat.h>
#include <time.h>
#include <stdlib.h>
#include <string.h>

#include "game/modern_progression.h"

typedef FILE TigFile;
#define tig_file_fopen fopen
#define tig_file_fclose fclose
#define tig_file_fread fread
#define tig_file_fwrite fwrite
#define tig_file_ftell ftell

static bool tig_file_exists(const char* path, void* unused)
{
    assert(unused == NULL);
    FILE* file = fopen(path, "rb");
    if (file == NULL) return false;
    assert(fclose(file) == 0);
    return true;
}

static int tig_file_filelength(TigFile* file)
{
    long position = ftell(file);
    assert(position >= 0);
    assert(fseek(file, 0, SEEK_END) == 0);
    long length = ftell(file);
    assert(length >= 0 && length < 256);
    assert(fseek(file, position, SEEK_SET) == 0);
    return (int)length;
}
''' + codec + r'''

static const char* path = "synthetic-progression.dat";
/* Same width as the native v1 ObjectID; no object lookup is needed. */
static const unsigned char expected_id[0x18] = {2, [8] = 42, [23] = 91};
static unsigned char id[sizeof(expected_id)];
static unsigned grace, remainder;
static ProgressionRules rules;
static int awards;
static const int expected_award = 123456;

static int write_award(int index, void* opaque)
{
    assert(index == 0);
    memcpy(opaque, expected_id, sizeof(expected_id));
    return expected_award;
}

static bool read_award(const void* opaque, int amount)
{
    assert(memcmp(opaque, expected_id, sizeof(expected_id)) == 0);
    assert(amount == expected_award);
    ++awards;
    return true;
}

static ProgressionFileResult load(void)
{
    grace = 400;
    rules = (ProgressionRules){50, 25};
    remainder = 25;
    awards = 0;
    return progression_file_load(path, id, sizeof(id), read_award, &grace, &rules, &remainder);
}

static void fixture(const unsigned char* bytes, size_t count)
{
    FILE* file = fopen(path, "wb");
    assert(file != NULL);
    assert(fwrite(bytes, 1, count, file) == count);
    assert(fclose(file) == 0);
}

static void append(unsigned char* bytes, size_t* length, const void* value, size_t size)
{
    memcpy(bytes + *length, value, size);
    *length += size;
}

static void test_progression(void)
{
    assert(load() == PROGRESSION_FILE_OK && awards == 0 && grace == 0);
    assert(rules.cap == 0 && rules.rate == 100 && remainder == 0);

    unsigned char old[128], current_fixture[128], output[128];
    size_t old_len = 0;
    const unsigned version = 1, expected_grace = 345;
    const int count = 1, cap = 100, rate = 75;
    const unsigned carry = 50;
    append(old, &old_len, &version, sizeof(version));
    append(old, &old_len, &expected_grace, sizeof(expected_grace));
    append(old, &old_len, &count, sizeof(count));
    append(old, &old_len, expected_id, sizeof(expected_id));
    append(old, &old_len, &expected_award, sizeof(expected_award));

    fixture(old, old_len);
    assert(load() == PROGRESSION_FILE_OK && awards == 1 && grace == expected_grace);
    assert(rules.cap == 0 && rules.rate == 100 && remainder == 0);

    memcpy(current_fixture, old, old_len);
    size_t current_len = old_len;
    append(current_fixture, &current_len, "XPR1", 4);
    append(current_fixture, &current_len, &cap, sizeof(cap));
    append(current_fixture, &current_len, &rate, sizeof(rate));
    append(current_fixture, &current_len, &carry, sizeof(carry));
    fixture(current_fixture, current_len);
    assert(load() == PROGRESSION_FILE_OK && awards == 1 && grace == expected_grace);
    assert(rules.cap == cap && rules.rate == rate && remainder == carry);

    assert(progression_file_save(path, grace, count, id, sizeof(id), write_award, rules, remainder));
    FILE* file = fopen(path, "rb");
    assert(file != NULL);
    size_t written = fread(output, 1, sizeof(output), file);
    assert(fclose(file) == 0);
    assert(written >= old_len && memcmp(output, old, old_len) == 0);
    /* A reader alone would accept a writer that silently fell back to old v1. */
    if (written != current_len || memcmp(output, current_fixture, current_len) != 0) {
        fputs("FAIL: writer did not emit the exact XPR1 rules block\n", stderr);
        exit(1);
    }
    assert(load() == PROGRESSION_FILE_OK && awards == 1 && grace == expected_grace);
    assert(rules.cap == cap && rules.rate == rate && remainder == carry);

    for (size_t length = old_len + 1; length < current_len; length++) {
        fixture(current_fixture, length);
        assert(load() == PROGRESSION_FILE_INVALID);
    }
    memcpy(output, current_fixture, current_len);
    output[old_len] = 'Y';
    fixture(output, current_len);
    assert(load() == PROGRESSION_FILE_INVALID);
    current_fixture[current_len] = 0;
    fixture(current_fixture, current_len + 1);
    assert(load() == PROGRESSION_FILE_INVALID);

    const struct { int cap, rate; unsigned carry; } bad[] = {
        {-25, 75, 50}, {101, 75, 50}, {100, 0, 50}, {100, 125, 50},
        {100, 26, 50}, {100, 75, 100}, {100, 75, 26},
    };
    for (size_t i = 0; i < sizeof(bad) / sizeof(*bad); i++) {
        size_t length = old_len + 4; /* Leave the native prefix and XPR1 intact. */
        memcpy(output, current_fixture, length);
        append(output, &length, &bad[i].cap, sizeof(bad[i].cap));
        append(output, &length, &bad[i].rate, sizeof(bad[i].rate));
        append(output, &length, &bad[i].carry, sizeof(bad[i].carry));
        fixture(output, length);
        assert(load() == PROGRESSION_FILE_INVALID);
    }
}

static bool sector_save_failed(void) { return false; }
''' + save_log + r'''

static bool in_load;
static int check, stop_at, aborted;
static bool background_rules_saved_objects_valid(void) { assert(check == 0); return ++check != stop_at; }
static bool modern_world_updates_finish_load(void) { assert(check == 1); return ++check != stop_at; }
bool modern_progression_load(void) { assert(check == 2); return ++check != stop_at; }
static void modern_world_updates_abort_load(void) { aborted++; }

static bool test_step(void)
{
''' + finalize + r'''
    return true;
}

static void test_final_load(void)
{
    static const char* expected[] = {"background_rules", "world_updates", "progression"};
    assert(mkdir("ArcanumModern", 0700) == 0);
    for (stop_at = 0; stop_at <= 3; stop_at++) {
        check = aborted = 0;
        in_load = true;
        assert(test_step() == (stop_at == 0));
        FILE* file = fopen("ArcanumModern/save-events.log", "rb");
        char line[512];
        assert(file != NULL && fgets(line, sizeof(line), file));
        assert(strstr(line, "event=load_phase detail= phase=finalize "));
        if (stop_at == 0) {
            assert(aborted == 0 && check == 3 && in_load);
        } else {
            assert(aborted == 1 && check == stop_at && !in_load);
            assert(fgets(line, sizeof(line), file));
            char event[128];
            snprintf(event, sizeof(event), "event=load_finalize_failure detail=%s phase=finalize ",
                expected[stop_at - 1]);
            assert(strstr(line, event));
        }
        assert(fgetc(file) == EOF);
        assert(fclose(file) == 0);
        assert(remove("ArcanumModern/save-events.log") == 0);
    }
}

int main(void)
{
    test_progression();
    test_final_load();
    puts("PASS: optional progression sidecar, exact v1 prefix and XPR1 rules, strict tails, final load phases");
    return 0;
}
'''

with tempfile.TemporaryDirectory(prefix="progression-file-") as folder:
    test = Path(folder) / "test"
    source = test.with_suffix(".c")

    def build_and_run(program):
        source.write_text(program)
        subprocess.run([os.environ.get("CC", "cc"), "-std=c17", "-Wall", "-Wextra", "-Werror",
                        "-I", str(src), str(source), "-o", str(test)], check=True)
        return subprocess.run([str(test)], cwd=folder, text=True, capture_output=True)

    result = build_and_run(harness)
    if result.returncode:
        raise SystemExit(result.stderr or f"progression test exited {result.returncode}")
    print(result.stdout.strip())

    # Negative control: the read path and legacy prefix remain exactly the same.
    begin = codec.index("    if (ok) {", codec.index("static bool progression_file_save("))
    end = codec.index("    if (tig_file_fclose(", begin)
    mutation = codec[begin:end]
    if "tig_file_fwrite(rules_tag," not in mutation or harness.count(mutation) != 1:
        raise SystemExit("writer omission mutation did not match")
    mutant = harness.replace(mutation, "    (void)rules; (void)remainder;\n", 1)
    (Path(folder) / "synthetic-progression.dat").unlink()
    result = build_and_run(mutant)
    if result.returncode != 1 or "writer did not emit the exact XPR1 rules block" not in result.stderr:
        raise SystemExit(f"writer omission canary did not fail as expected: {result}")
    print("PASS: omitting the rules block fails the writer check")
