"""Verify the progression sidecar and final-load/save lifecycle with synthetic data."""
import os
from pathlib import Path
import subprocess
import tempfile


root = Path(__file__).resolve().parents[1]
src = root / "source/src"
codec = (src / "game/modern_progression_file.inc").read_text()
progression = (src / "game/modern_progression.c").read_text()
adapter = progression[progression.index("ModernProgressionLoadResult modern_progression_load(void)\n"):]
gamelib = (src / "game/gamelib.c").read_text()
autosave = (src / "game/modern_autosave.c").read_text()
menu = (src / "ui/mainmenu_ui.c").read_text()
main_source = (src / "main.c").read_text()
start = gamelib.index('    save_diagnostic_phase = "finalize";')
finalize = gamelib[start:gamelib.index("    ui_progressbar_update(MODULE_COUNT + 2);", start)]
life = gamelib[gamelib.index("static bool progression_recovery_pending;"):gamelib.index("// 0x403410")]
wrapper = gamelib[gamelib.index("bool gamelib_load(const char* name)"):gamelib.index("// 0x403790")]
autosave_write = autosave[autosave.index("static bool autosave_write(void)\n"):autosave.index("void modern_autosave_reset(void)")]
menu_load = menu[menu.index("bool sub_5432B0(const char* name)\n"):menu.index("// 0x543380")]
quickload = menu[menu.index("bool sub_543220(void)\n"):menu.index("// 0x5432B0")]
f8 = main_source[main_source.index("case SDL_SCANCODE_F8:"):main_source.index("case SDL_SCANCODE_F11:")]
save_log = (src / "game/modern_save_log.inc").read_text()
begin = menu.index("            if (mainmenu_ui_start_new_game) {", menu.index("void sub_5412E0(bool a1)\n"))
new_campaign = menu[begin:menu.index("                fade_data.flags = 0;", begin)] + "            }\n"
begin = menu.index("    if (map_by_type(MAP_TYPE_SHOPPING_MAP) == 0) {", menu.index("void mainmenu_ui_shop_refresh(TigRect* rect)\n"))
new_campaign_without_shop = menu[begin:menu.index("\n\n    loc_rect.x1", begin)]

harness = r'''
#include <assert.h>
#include <errno.h>
#include <limits.h>
#include <stdio.h>
#include <sys/stat.h>
#include <time.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>

#include "game/modern_progression.h"

typedef FILE TigFile;
enum Fault { NO_FAULT, OPEN_FAULT, READ_FAULT, TELL_FAULT, LENGTH_FAULT, SHORT_LENGTH, EOF_FAULT, CLOSE_FAULT };
static enum Fault fault;
static int file_reads, tell_calls, expected_awards;
static const char* path = "synthetic-progression.dat";
#define tig_file_fwrite fwrite

static bool tig_file_exists(const char* name, void* unused)
{
    assert(unused == NULL && !strcmp(name, path));
    FILE* file = fopen(name, "rb");
    if (file == NULL) return false;
    assert(fclose(file) == 0);
    return true;
}

static FILE* tig_file_fopen(const char* name, const char* mode)
{
    if (fault == OPEN_FAULT) { errno = EACCES; return NULL; }
    return fopen(name, mode);
}

static int tig_file_fclose(FILE* file)
{
    int result = fclose(file);
    return fault == CLOSE_FAULT ? EOF : result;
}

static size_t tig_file_fread(void* out, size_t size, size_t count, FILE* file)
{
    if (++file_reads == 6 + expected_awards * 2 && fault == READ_FAULT) return 0;
    return fread(out, size, count, file);
}

static int tig_file_ftell(FILE* file)
{
    ++tell_calls;
    return tell_calls == 2 && fault == TELL_FAULT ? -1 : (int)ftell(file);
}

static int tig_file_filelength(TigFile* file)
{
    if (fault == LENGTH_FAULT) return -1;
    long position = ftell(file);
    assert(position >= 0 && fseek(file, 0, SEEK_END) == 0);
    long length = ftell(file);
    assert(length >= 0 && length < 8192 && fseek(file, position, SEEK_SET) == 0);
    return (int)length - (fault == SHORT_LENGTH ? 1 : 0);
}

#define tig_file_fgetc fgetc
#define tig_file_feof feof
static int tig_file_ferror(FILE* file) { return fault == EOF_FAULT || ferror(file); }
''' + codec + r'''

enum { ID_SIZE = 0x18, FILE_MAX = 8192 };
static const unsigned expected_grace = 345;
static unsigned char id[ID_SIZE];
static unsigned grace, remainder;
static ProgressionRules rules;
static int awards, decline_award;
static const int expected_award = 123456;

static int write_award(int index, void* opaque)
{
    memset(opaque, index + 1, ID_SIZE);
    return expected_award + index;
}

static bool read_award(const void* opaque, int amount)
{
    unsigned char expected[ID_SIZE];
    memset(expected, awards + 1, sizeof(expected));
    assert(awards < expected_awards && memcmp(opaque, expected, sizeof(expected)) == 0);
    assert(amount == expected_award + awards);
    return ++awards != decline_award;
}

static ProgressionFileResult load(void)
{
    grace = 400;
    rules = (ProgressionRules){50, 25};
    remainder = 25;
    awards = file_reads = tell_calls = 0;
    return progression_file_load(path, id, sizeof(id), read_award, &grace, &rules, &remainder);
}

static void fixture(const unsigned char* bytes, size_t count)
{
    FILE* file = fopen(path, "wb");
    assert(file != NULL && fwrite(bytes, 1, count, file) == count && fclose(file) == 0);
}

static size_t read_back(unsigned char* bytes)
{
    FILE* file = fopen(path, "rb");
    assert(file != NULL);
    size_t size = fread(bytes, 1, FILE_MAX, file);
    assert(feof(file) && !ferror(file) && fclose(file) == 0);
    return size;
}

static void check_bytes(const unsigned char* bytes, size_t size, ProgressionFileResult status)
{
    unsigned char output[FILE_MAX];
    fixture(bytes, size);
    assert(load() == status);
    assert(read_back(output) == size && memcmp(output, bytes, size) == 0);
}

static void append(unsigned char* bytes, size_t* length, const void* value, size_t size)
{
    assert(*length + size < FILE_MAX);
    memcpy(bytes + *length, value, size);
    *length += size;
}

static size_t prefix(unsigned char* bytes, unsigned version, unsigned saved_grace, int count)
{
    size_t len = 0;
    append(bytes, &len, &version, sizeof(version));
    append(bytes, &len, &saved_grace, sizeof(saved_grace));
    append(bytes, &len, &count, sizeof(count));
    for (int i = 0; i < count && i <= PROGRESSION_GROUPS; ++i) {
        unsigned char opaque[ID_SIZE];
        int amount = write_award(i, opaque);
        append(bytes, &len, opaque, sizeof(opaque));
        append(bytes, &len, &amount, sizeof(amount));
    }
    return len;
}

static size_t tail(unsigned char* bytes, size_t len, const char* tag, int cap, int rate, unsigned carry)
{
    append(bytes, &len, tag, 4);
    append(bytes, &len, &cap, sizeof(cap));
    append(bytes, &len, &rate, sizeof(rate));
    append(bytes, &len, &carry, sizeof(carry));
    return len;
}

static void test_progression(void)
{
    assert(load() == PROGRESSION_FILE_OK && awards == 0 && grace == 0);
    assert(rules.cap == 0 && rules.rate == 100 && remainder == 0);

    unsigned char bytes[FILE_MAX], output[FILE_MAX];
    const int counts[] = {0, 1, 128};
    const int caps[] = {0, 50, 100}, rates[] = {25, 50, 75, 100};
    const unsigned carries[] = {0, 25, 50, 75};
    const struct { int cap, rate; unsigned carry; } bad[] = {
        {1,75,50}, {25,75,50}, {75,75,50}, {-1,75,50}, {INT_MAX,75,50},
        {50,0,50}, {50,24,50}, {50,125,50}, {50,-25,50},
        {50,75,100}, {50,75,10}, {50,75,UINT_MAX},
        {0,0,0}, {-1,-1,UINT_MAX},
    };
    for (unsigned c = 0; c < sizeof(counts) / sizeof(*counts); ++c) {
        expected_awards = counts[c];
        size_t p = prefix(bytes, 1, expected_grace, expected_awards);
        check_bytes(bytes, p, PROGRESSION_FILE_OK);
        assert(grace == expected_grace && awards == expected_awards);
        assert(rules.cap == 0 && rules.rate == 100 && remainder == 0);
        for (unsigned i = 0; i < sizeof(caps) / sizeof(*caps); ++i)
            for (unsigned j = 0; j < sizeof(rates) / sizeof(*rates); ++j)
                for (unsigned k = 0; k < sizeof(carries) / sizeof(*carries); ++k) {
                    size_t n = tail(bytes, p, "XPR1", caps[i], rates[j], carries[k]);
                    check_bytes(bytes, n, PROGRESSION_FILE_OK);
                    assert(rules.cap == caps[i] && rules.rate == rates[j] && remainder == carries[k]);
                    assert(grace == expected_grace && awards == expected_awards);
                }
        for (unsigned i = 0; i < sizeof(bad) / sizeof(*bad); ++i) {
            size_t n = tail(bytes, p, "XPR1", bad[i].cap, bad[i].rate, bad[i].carry);
            check_bytes(bytes, n, PROGRESSION_FILE_RECOVERED_RULES);
            assert(rules.cap == 0 && rules.rate == 100 && remainder == 0);
            assert(grace == expected_grace && awards == expected_awards);
            assert(progression_file_save(path, grace, expected_awards, id, sizeof(id), write_award, rules, remainder));
            n = tail(bytes, p, "XPR1", 0, 100, 0);
            if (read_back(output) != n || memcmp(output, bytes, n) != 0) {
                fputs("FAIL: writer did not emit the exact XPR1 rules block\n", stderr);
                exit(1);
            }
            assert(load() == PROGRESSION_FILE_OK && awards == expected_awards);
            assert(rules.cap == 0 && rules.rate == 100 && remainder == 0 && grace == expected_grace);
        }
    }

    expected_awards = 1;
    size_t p = prefix(bytes, 1, expected_grace, expected_awards);
    size_t n = tail(bytes, p, "XPR1", 50, 75, 25);
    assert(progression_file_save(path, expected_grace, expected_awards, id, sizeof(id),
        write_award, (ProgressionRules){50, 75}, 25));
    if (read_back(output) != n || memcmp(output, bytes, n) != 0) {
        fputs("FAIL: writer did not preserve non-default XPR1 rules\n", stderr);
        exit(1);
    }
    assert(load() == PROGRESSION_FILE_OK && awards == expected_awards && grace == expected_grace);
    assert(rules.cap == 50 && rules.rate == 75 && remainder == 25);

    memset(bytes + p, 0, 32);
    n = tail(bytes, p, "XPR1", 50, 75, 50);
    for (size_t i = 1; i < 16; ++i) check_bytes(bytes, p + i, PROGRESSION_FILE_INVALID);
    check_bytes(bytes, p + 17, PROGRESSION_FILE_INVALID);
    check_bytes(bytes, p + 32, PROGRESSION_FILE_INVALID);
    const char* wrong[] = {"YPR1", "XPR2", "xpr1"};
    for (unsigned i = 0; i < sizeof(wrong) / sizeof(*wrong); ++i)
        check_bytes(bytes, tail(bytes, p, wrong[i], 50, 75, 50), PROGRESSION_FILE_INVALID);
    check_bytes(bytes, p - 1, PROGRESSION_FILE_INVALID);
    decline_award = 1;
    check_bytes(bytes, tail(bytes, p, "XPR1", 1, 75, 50), PROGRESSION_FILE_INVALID);
    decline_award = 0;
    int large = INT_MAX;
    memcpy(bytes + p - sizeof(large), &large, sizeof(large));
    check_bytes(bytes, n, PROGRESSION_FILE_INVALID);
    check_bytes(bytes, prefix(bytes, 1, 1, 129), PROGRESSION_FILE_INVALID);
    check_bytes(bytes, prefix(bytes, 1, 1, -1), PROGRESSION_FILE_INVALID);
    check_bytes(bytes, prefix(bytes, 2, 1, 1), PROGRESSION_FILE_INVALID);
    check_bytes(bytes, prefix(bytes, 1, 5001, 1), PROGRESSION_FILE_INVALID);

    p = prefix(bytes, 1, expected_grace, expected_awards);
    n = tail(bytes, p, "XPR1", 1, 75, 50);
    fault = OPEN_FAULT;
    check_bytes(bytes, n, PROGRESSION_FILE_OPEN_FAILED);
    for (fault = READ_FAULT; fault <= CLOSE_FAULT; ++fault)
        check_bytes(bytes, n + (fault == SHORT_LENGTH), PROGRESSION_FILE_INVALID);
    fault = NO_FAULT;
}

static bool sector_save_failed(void) { return false; }
''' + save_log + r'''

enum { UI_MSG_TYPE_EXCLAMATION, TIG_MAX_PATH = 260, AUTOSAVE_GENERATIONS = 36 * 36 * 36 };
typedef struct { int type; char* str; } UiMessage;
typedef struct { int num; char* str; } MesFileEntry;
typedef struct { unsigned count; const char** names; } GameSaveList;
typedef struct { unsigned count; } TigFileList;

static bool in_load, save_impl_ok, final_load_ok = true, autosave_running;
static int check, stop_at, aborted, warnings, feedback, failed_feedback, pruned, renamed, fail_rename;
static bool background_rules_saved_objects_valid(void) { assert(check == 0); return ++check != stop_at; }
static bool modern_world_updates_finish_load(void) { assert(check == 1); return ++check != stop_at; }
static void modern_world_updates_abort_load(void) { aborted++; }

typedef struct { unsigned char opaque[ID_SIZE]; } ObjectID;
static const char* progression_path = "synthetic-progression.dat";
static unsigned grace_remaining, xp_remainder;
static ProgressionRules current;

void modern_progression_reset(void)
{
    grace_remaining = xp_remainder = 0;
    current = (ProgressionRules){50,100};
    awards = file_reads = tell_calls = 0;
}

static bool progression_read_award(const void* opaque, int amount)
{
    return read_award(opaque, amount);
}

''' + adapter + r'''

static ModernProgressionLoadResult checked_progression_load(void)
{
    assert(check == 2);
    enum Fault previous_fault = fault;
    if (++check == stop_at) fault = OPEN_FAULT;
    ModernProgressionLoadResult result = modern_progression_load();
    fault = previous_fault;
    return result;
}

static bool gamelib_save_impl(const char* name, const char* description)
{
    assert(*name && *description);
    return save_impl_ok;
}

static const char* modern_ui_progression_recovered_notice(char* buffer, size_t capacity)
{
    snprintf(buffer, capacity, "%s",
        "Save loaded. Level cap reset to uncapped and XP gain to 100%. Change them in Options > Game.");
    return buffer;
}

static void ui_display_msg(UiMessage* message)
{
    assert(message->type == UI_MSG_TYPE_EXCLAMATION);
    if (!strcmp(message->str, "Game Loaded Successfully.")) {
        ++feedback;
    } else if (!strcmp(message->str, "Save Game Corrupt! Load Failed!")) {
        ++failed_feedback;
    } else {
        assert(!in_load && strstr(message->str, "uncapped") && strstr(message->str, "100%")
            && strstr(message->str, "Options > Game"));
        ++warnings;
    }
}

''' + life + r'''

static bool gamelib_load_internal(const char* name, bool* recovered_progression)
{
    assert(*name);
    in_load = true;
    check = 0;
#define modern_progression_load checked_progression_load
''' + finalize + r'''
#undef modern_progression_load
    in_load = false;
    return final_load_ok;
}

''' + wrapper + r'''

static const char autosave_stage[] = "MdrnAuto";
static const char* autosave_extensions[] = { ".tfaf", ".tfai", ".bmp" };
static void gamelib_savelist_create(GameSaveList* s) { s->count = 0; }
static void gamelib_savelist_destroy(GameSaveList* s) { (void)s; }
static int autosave_generation(const char* name) { (void)name; return -1; }
static bool autosave_newer(int a, int b) { return a > b; }
static void autosave_name(int n, char name[9]) { assert(n==0); memcpy(name,"SlotA000",9); }
static void tig_file_list_create(TigFileList* f,const char* s) { assert(*s); f->count = 0; }
static void tig_file_list_destroy(TigFileList* f) { (void)f; }
static int mainmenu_ui_mes_file(void) { return 1; }
static void mes_get_msg(int f, MesFileEntry* out)
{
    assert(f == 1);
    if (out->num == 5056) out->str = "Autosave";
    else if (out->num == 5000) out->str = "Game Loaded Successfully.";
    else { assert(out->num == 5001); out->str = "Save Game Corrupt! Load Failed!"; }
}
static void autosave_remove_stage(void) {}
static int tig_file_rename(const char* a, const char* b)
{
    assert(strstr(a, autosave_stage) && strstr(b, "SlotA000"));
    // Even at the final rename, an autosave not yet published must leave state pending.
    assert(gamelib_progression_recovery_pending());
    return ++renamed == fail_rename ? -1 : 0;
}
static int tig_file_remove(const char* name) { assert(*name); return 0; }
static void autosave_prune(int n) { assert(n==0); ++pruned; }
static void tig_debug_printf(const char* message) { assert(*message); }
static void mainmenu_ui_feedback_saving_failed(void) {}

''' + autosave_write + r'''

typedef struct { int version; const char* module_name; } GameSaveInfo;
static GameSaveInfo mainmenu_ui_gsi = {25, "Synthetic"};
static int mainmenu_ui_mainmenu_mes_file = 1;
static bool mainmenu_ui_start_new_game = true;
static void sub_542200(void) {}
static void mainmenu_ui_reset(void) {}
static void sub_40DAB0(void) {}
static void gamelib_current_mode_name_set(const char* name) { assert(*name); }
static void sub_5412D0(void) {}
static const char* modern_world_updates_error(void) { return ""; }

''' + menu_load + r'''

static bool mainmenu_ui_active, mainmenu_ui_gsi_loaded, quickinfo_available = true;
static int loading_feedback, completed_feedback, saveinfo_cleanup;
static const char* gamelib_last_save_name(void) { return "SlotAuto"; }
static bool gamelib_saveinfo_load(const char* path, GameSaveInfo* info)
{
    assert(!strcmp(path,"SlotAuto") && info==&mainmenu_ui_gsi);
    return quickinfo_available;
}
static void gamelib_saveinfo_exit(GameSaveInfo* info) { assert(info==&mainmenu_ui_gsi); ++saveinfo_cleanup; }
static void mainmenu_ui_feedback_loading(void) { ++loading_feedback; }
static void mainmenu_ui_feedback_loading_completed(void) { ++completed_feedback; }

''' + quickload + r'''

enum { MAP_TYPE_START_MAP = 1, MAP_TYPE_SHOPPING_MAP = 2 };
static int map_by_type(int type)
{
    assert(type == MAP_TYPE_START_MAP || type == MAP_TYPE_SHOPPING_MAP);
    return type == MAP_TYPE_START_MAP ? 2 : 0;
}
static bool map_get_starting_location(int map, int64_t* x, int64_t* y)
{
    assert(map == 2);
    *x = *y = 10;
    return true;
}

// Compile the production new-game branch through its validated start location,
// before fade/teleport. Cancellation and ordinary menu exits skip the branch.
static void dispatch_new_campaign(void)
{
    int map;
    int64_t x, y;
''' + new_campaign + r'''
}

static void dispatch_new_campaign_without_shop(void)
{
''' + new_campaign_without_shop + r'''
}

static void dispatch_quickload(void)
{
    enum { SDL_SCANCODE_F8 = 65 };
    switch (SDL_SCANCODE_F8) {
''' + f8 + r'''
    }
}

static int log_count(const char* event)
{
    FILE* file = fopen("ArcanumModern/save-events.log", "rb");
    assert(file != NULL);
    int count = 0;
    char line[512];
    while (fgets(line, sizeof(line), file))
        if (strstr(line, event)) ++count;
    assert(fclose(file) == 0);
    return count;
}

static void check_strict_load(const unsigned char* bytes, size_t size)
{
    unsigned char output[FILE_MAX];
    fixture(bytes, size);
    int diagnostics = log_count("event=load_finalize_failure detail=progression ");
    assert(!gamelib_load("Synthetic") && !gamelib_last_load_recovered_progression());
    assert(!gamelib_progression_recovery_pending());
    assert(log_count("event=load_finalize_failure detail=progression ") == diagnostics + 1);
    assert(read_back(output) == size && memcmp(output, bytes, size) == 0);
}

static void test_final_load(void)
{
    unsigned char bytes[FILE_MAX], output[FILE_MAX];
    expected_awards = 1;
    size_t p = prefix(bytes, 1, expected_grace, expected_awards);
    size_t n = tail(bytes, p, "XPR1", 1, 75, 50);
    assert(mkdir("ArcanumModern", 0700) == 0);
    fixture(bytes, n);

    final_load_ok = false;
    assert(!gamelib_load("Synthetic") && !gamelib_progression_recovery_pending() && !warnings);
    assert(log_count("event=load_finalize_recovery ") == 0);
    final_load_ok = true;
    assert(sub_5432B0("Synthetic") && gamelib_last_load_recovered_progression() && !feedback);
    assert(gamelib_progression_recovery_pending() && warnings == 1);
    assert(current.cap == 0 && current.rate == 100 && xp_remainder == 0
        && grace_remaining == expected_grace && awards == expected_awards);
    assert(log_count("event=load_finalize_recovery detail=progression_xpr1 phase=finalize ") == 1);
    assert(read_back(output) == n && memcmp(output, bytes, n) == 0);

    save_impl_ok = false;
    assert(!gamelib_save("Manual","Synthetic") && gamelib_progression_recovery_pending());
    assert(!autosave_write() && renamed == 0 && gamelib_progression_recovery_pending());
    save_impl_ok = true;
    fail_rename = 4; /* The staging save and archive members succeeded; metadata publish did not. */
    assert(!autosave_write() && renamed == 4 && !pruned && gamelib_progression_recovery_pending());
    fail_rename = renamed = 0;
    assert(autosave_write() && renamed == 4 && pruned == 1 && !gamelib_progression_recovery_pending());

    assert(gamelib_load("Synthetic") && gamelib_progression_recovery_pending() && warnings == 2);
    assert(gamelib_save("Manual","Synthetic") && !gamelib_progression_recovery_pending());

    fixture(bytes, tail(bytes, p, "XPR1", 50, 75, 50));
    assert(sub_5432B0("Synthetic") && !gamelib_last_load_recovered_progression() && feedback == 1 && warnings == 2);
    for (stop_at = 1; stop_at <= 3; ++stop_at)
        assert(!gamelib_load("Synthetic") && !gamelib_last_load_recovered_progression());
    assert(log_count("event=load_finalize_failure detail=background_rules ") == 1);
    assert(log_count("event=load_finalize_failure detail=world_updates ") == 1);
    assert(log_count("event=load_finalize_failure detail=progression ") == 1);

    stop_at = 0;
    memset(bytes + p + 16, 0, 16);
    for (size_t k = 1; k < 16; ++k) check_strict_load(bytes, p + k);
    check_strict_load(bytes, p + 17);
    check_strict_load(bytes, p + 32);
    const char* wrong[] = {"YPR1", "XPR2", "xpr1"};
    for (unsigned i = 0; i < sizeof(wrong) / sizeof(*wrong); ++i)
        check_strict_load(bytes, tail(bytes, p, wrong[i], 50, 75, 50));
    check_strict_load(bytes, p - 1);
    decline_award = 1;
    check_strict_load(bytes, tail(bytes, p, "XPR1", 1, 75, 50));
    decline_award = 0;
    int large = INT_MAX;
    memcpy(bytes + p - sizeof(large), &large, sizeof(large));
    check_strict_load(bytes, p + 16);
    check_strict_load(bytes, prefix(bytes, 1, 1, 129));
    check_strict_load(bytes, prefix(bytes, 1, 1, -1));
    check_strict_load(bytes, prefix(bytes, 2, 1, 1));
    check_strict_load(bytes, prefix(bytes, 1, 5001, 1));
    p = prefix(bytes, 1, expected_grace, expected_awards);
    n = tail(bytes, p, "XPR1", 1, 75, 50);
    for (fault = OPEN_FAULT; fault <= CLOSE_FAULT; ++fault)
        check_strict_load(bytes, n + (fault == SHORT_LENGTH));
    fault = NO_FAULT;
    assert(log_count("event=load_finalize_recovery detail=progression_xpr1 ") == 2);
    assert(warnings == 2 && aborted == 37);
}

static void test_quickload(void)
{
    unsigned char bytes[FILE_MAX];
    size_t p = prefix(bytes, 1, expected_grace, 1);
    fixture(bytes, tail(bytes, p, "XPR1", 1, 75, 50));
    int before = warnings, normal_feedback = feedback;
    dispatch_quickload();
    assert(warnings == before + 1 && feedback == normal_feedback && loading_feedback == 1);
    assert(completed_feedback == 0 && saveinfo_cleanup == 1 && gamelib_last_load_recovered_progression());
    assert(gamelib_progression_recovery_pending());

    // This attempt stops before gamelib_load(), leaving the previous getter true.
    quickinfo_available = false;
    dispatch_quickload();
    assert(gamelib_last_load_recovered_progression() && warnings == before + 1);
    assert(loading_feedback == 2 && completed_feedback == 0 && saveinfo_cleanup == 1);
    assert(gamelib_progression_recovery_pending());
    quickinfo_available = true;

    fixture(bytes, p + 1);
    dispatch_quickload();
    assert(!gamelib_last_load_recovered_progression() && warnings == before + 1 && failed_feedback == 1);
    assert(loading_feedback == 3 && completed_feedback == 0 && saveinfo_cleanup == 2);
    assert(gamelib_progression_recovery_pending());

    fixture(bytes, tail(bytes, p, "XPR1", 50, 75, 50));
    dispatch_quickload();
    assert(!gamelib_last_load_recovered_progression() && warnings == before + 1 && feedback == normal_feedback + 1);
    assert(loading_feedback == 4 && completed_feedback == 1 && saveinfo_cleanup == 3);
    assert(!gamelib_progression_recovery_pending());
}

static void test_new_campaign(void)
{
    unsigned char bytes[FILE_MAX];
    size_t p = prefix(bytes, 1, expected_grace, 1);
    fixture(bytes, tail(bytes, p, "XPR1", 1, 75, 50));
    assert(gamelib_load("Previous") && gamelib_progression_recovery_pending());
    assert(gamelib_last_load_recovered_progression());

    mainmenu_ui_start_new_game = false;
    dispatch_new_campaign();
    assert(gamelib_progression_recovery_pending() && gamelib_last_load_recovered_progression());

    mainmenu_ui_start_new_game = true;
    dispatch_new_campaign();
    assert(!mainmenu_ui_start_new_game);
    assert(!gamelib_progression_recovery_pending() && !gamelib_last_load_recovered_progression());

    assert(gamelib_load("Previous") && gamelib_progression_recovery_pending());
    dispatch_new_campaign_without_shop();
    assert(!gamelib_progression_recovery_pending() && !gamelib_last_load_recovered_progression());
}

int main(void)
{
    test_progression();
    test_final_load();
    test_quickload();
    test_new_campaign();
    puts("PASS: strict XPR1 boundary; 42 recovered / 144 valid combinations; exact non-default round trip; campaign, F8 and publication lifecycle");
    return 0;
}
'''

with tempfile.TemporaryDirectory(prefix="progression-file-") as folder:
    test = Path(folder) / "test"
    source = test.with_suffix(".c")

    def build_and_run(program):
        source.write_text(program)
        flags = os.environ.get("PROGRESSION_TEST_CFLAGS", "").split()
        subprocess.run([os.environ.get("CC", "cc"), "-std=c17", "-Wall", "-Wextra", "-Werror",
                        *flags, "-I", str(src), str(source), "-o", str(test)], check=True)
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

    # A writer that silently serializes defaults still produces a correctly sized XPR1 tail.
    forced_default = mutation.replace(
        "    if (ok) {",
        "    rules = (ProgressionRules){0, 100}; remainder = 0;\n    if (ok) {",
        1,
    )
    (Path(folder) / "synthetic-progression.dat").unlink()
    result = build_and_run(harness.replace(mutation, forced_default, 1))
    if result.returncode != 1 or "writer did not preserve non-default XPR1 rules" not in result.stderr:
        raise SystemExit(f"forced-default canary did not fail as expected: {result}")
    print("PASS: forcing default rules fails the non-default writer round trip")
