#!/usr/bin/env python3
"""Asset-free dialog shutdown regression using selected production C functions."""

import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "source" / "src"


def function(source, name):
    """Extract a top-level, conventionally formatted C definition, not a prototype."""
    matches = re.findall(rf"(?ms)^[^;{{}}\n]*\b{re.escape(name)}\([^\n]*\)\n\{{\n.*?^\}}", source)
    if len(matches) != 1:
        raise ValueError(f"Expected one definition of {name}, got {len(matches)}")
    return matches[0]


def functions(source, *names):
    return "\n\n".join(function(source, name) for name in names)


def exit_table(source, names, suffix):
    """Use the relative order of the actual production module table."""
    rows = re.findall(r'(?m)^\s*\{\s*"([^"]+)",[^}\n]*\},', source)
    if any(rows.count(name) != 1 for name in names):
        raise ValueError(f"Cannot resolve production module order for {tuple(names)}")
    return "\n".join(f"    {{ {names[row]} }},"
                     for row in rows if row in names) + suffix


PREAMBLE = r"""
#include <assert.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define OBJ_HANDLE_NULL INT64_C(0)
#define PC INT64_C(11)
#define NPC INT64_C(22)
#define TIG_MAX_PATH 260
#define TIG_SOUND_HANDLE_INVALID (-1)
#define TB_EXPIRE_DEFAULT 0
#define TB_TYPE_WHITE 0
#define AI_SPEAK_OK 0
#define INTGAME_MODE_MAIN 0
#define INTGAME_MODE_DIALOG 7
#define INTGAME_MODE_BARTER 8
#define TIG_MOUSE_BUTTON_LEFT 1
#define GD_COUNT 2
#define MES_FILE_HANDLE_INVALID (-1)
#define CALLOC calloc
#define FREE free
#define DIALOG_CLASSIC_TEXT_CAPACITY 1000
#define DIALOG_MODERN_TEXT_CAPACITY 8192

typedef struct { int placeholder; } GameInitInfo;
typedef struct { int placeholder; } TigMessage;
typedef struct { int placeholder; } TigIdxTable;
typedef struct { int placeholder; } UiMessage;
typedef struct TigRectListNode { struct TigRectListNode* next; } TigRectListNode;
typedef bool (*MessageFilter)(TigMessage*);
typedef struct {
    int dlg;
    int64_t pc_obj;
    int64_t npc_obj;
    int num;
    int script_num;
    int field_17E8, field_17EC;
    char reply[DIALOG_CLASSIC_TEXT_CAPACITY];
    char options[5][DIALOG_CLASSIC_TEXT_CAPACITY];
    int speech_id;
} DialogState;
typedef struct { void (*field_4)(int64_t); } UiCallbacks;
typedef struct { char path[16]; int refcount; } DialogFile;
typedef struct { void (*exit_func)(void); } ExitModule;
typedef int mes_file_handle_t;
typedef int tig_sound_handle_t;
static size_t SDL_strlcpy(char* dst,const char* src,size_t cap)
{size_t n=strlen(src);if(cap){size_t copy=n<cap-1?n:cap-1;memcpy(dst,src,copy);dst[copy]=0;}return n;}

static int invalid_releases;
static int released;
static int released_at_table_exit;
static bool late_notify;
static bool notify_npc;
static bool duplicate_notify;
static int notifications;
static int order[4];
static int order_count;
static int mode_stack[3];
static int mode_depth;
static bool mode_transition;
static bool dword_64C6D8;
static MessageFilter intgame_dialog_process_event_func;
static bool gameuilib_initialized;
static mes_file_handle_t* dialog_mes_files;
static DialogFile* dialog_files;
static int dialog_files_capacity;
static UiCallbacks ui_callbacks;
static TigIdxTable stru_5E87C8;
static int settings;
static TigRectListNode* gamelib_dirty_rects_head;
static void* gamelib_scratch_video_buffer;

void dialog_ui_start_dialog(int64_t, int64_t, int, int, int);
void dialog_ui_end_dialog(int64_t, int);
void dialog_ui_notify_dialog_ended(int64_t);
void dialog_ui_notify_dialog_started(int64_t);
void dialog_ui_notify_object_destroyed(int64_t);
void dialog_unload(int);
static void sub_412F60(int);
static void mes_unload(int handle) { assert(handle != MES_FILE_HANDLE_INVALID); }
static void mes_stats(void) {}
static void gamelib_splash_clear(void) {}
static void settings_save(int* p) {}
static void settings_exit(int* p) {}
static void tig_rect_node_destroy(TigRectListNode* node) {}
static void tig_video_buffer_destroy(void* buffer) {}
static bool tig_file_is_directory(const char* path) { return false; }
static bool tig_file_empty_directory(const char* path) { assert(false); return false; }
static void tig_debug_printf(const char* fmt, ...) {}
static void tig_idxtable_init(TigIdxTable* table, size_t size) {}
static void tig_idxtable_exit(TigIdxTable* table) {}
static void tig_sound_destroy(tig_sound_handle_t handle) {}
#define COMPANION INT64_C(33)
static int64_t speaker;
static void dialog_speaker_set(int64_t obj, int64_t npc) { speaker = obj; }
static int64_t dialog_speaker_get(int64_t obj) { return speaker ? speaker : obj; }
static bool player_is_local_pc_obj(int64_t obj) { return obj == PC; }
static int64_t player_get_local_pc_obj(void) { return PC; }
static int intgame_mode_get(void) { return mode_stack[mode_depth]; }
static void tig_mouse_cancel_button(int button) {}
static void tc_show(void) {}
static void tc_hide(void) {}

/* Model only the stack and dialog notification branches of intgame_mode_set. */
static bool intgame_mode_set(int mode)
{
    if (mode_transition) {
        return true;
    }

    mode_transition = true;
    int prev = intgame_mode_get();
    bool push = mode != INTGAME_MODE_MAIN;
    bool pop = !push && mode_depth > 0;
    if (push) {
        assert(mode_depth < 2);
        mode_depth++;
    } else if (pop) {
        mode = mode_stack[--mode_depth];
    }

    if (prev == INTGAME_MODE_DIALOG) {
        if (pop) {
            dialog_ui_end_dialog(PC, 0);
        } else {
            dialog_ui_notify_dialog_ended(PC);
        }
    }
    if (mode == INTGAME_MODE_DIALOG && !push) {
        dialog_ui_notify_dialog_started(PC);
    }

    mode_stack[mode_depth] = mode;
    mode_transition = false;
    return true;
}
static bool intgame_is_compact_interface(void) { return true; }
static void script_set_callbacks(void (*start)(int64_t, int64_t, int, int, int),
                                 void (*line)(void)) {}
static void ai_set_callbacks(void (*end)(int64_t, int), void (*line)(void)) {}
static void broadcast_set_float_line_func(void (*line)(void)) {}
static bool critter_is_dead(int64_t obj) { return false; }
static bool critter_is_unconscious(int64_t obj) { return false; }
static bool critter_is_concealed(int64_t obj) { return false; }
static void critter_set_concealed(int64_t obj, bool concealed) {}
static int ai_can_speak(int64_t npc, int64_t pc, bool param) { return AI_SPEAK_OK; }
static bool combat_critter_is_combat_mode_active(int64_t obj) { return false; }
static bool combat_can_exit_combat_mode(int64_t obj) { return true; }
static void combat_critter_deactivate_combat_mode(int64_t obj) {}
static bool script_name_build_dlg_name(int script, char* path, size_t size)
{
    return script == 1 && snprintf(path, size, "test-only") > 0;
}
static bool dialog_load(const char* path, int* slot)
{
    assert(strcmp(path, "test-only") == 0);
    assert(dialog_files != NULL);
    dialog_files[0].refcount++;
    *slot = 0;
    return true;
}
static bool sub_412FD0(DialogState* state) { return true; }
static void sub_413280(DialogState* state) {}
static void sub_5681C0(int64_t pc, int64_t npc) { assert(false); }
static void sub_57CD60(int64_t pc, int64_t npc, char* str) {}
static void intgame_examine_object(int64_t pc, int64_t npc, const char* str) {}
static void object_hover_obj_set(int64_t obj) {}
static void sub_424070(int64_t obj, int a, int b, bool c) {}
static void anim_goal_rotate(int64_t obj, int rot) {}
static int object_rot(int64_t a, int64_t b) { return 0; }
static void tb_expire_in(int64_t obj, int dt) {}
static void inven_ui_notify_object_destroyed(int64_t obj) { notifications++; }
"""

UI_STUBS = r"""
static bool dialog_ui_message_filter(TigMessage* msg) { return false; }
static void dialog_ui_display(DialogUiEntry* entry) {}
#define dialog_ui_pc_say(...) ((void)0)
#define tb_remove(...) ((void)0)
#define sub_413130(state, option) ((state)->field_17E8 = (option))
#define intgame_dialog_clear() ((void)0)
#define charedit_open(...) ((void)0)
#define wmap_ui_open() ((void)0)
#define schematic_ui_toggle(...) ((void)0)
#define ui_show_inven_npc_identify(...) ((void)0)
#define INVEN_UI_MODE_BARTER 1
#define INVEN_UI_MODE_NPC_REPAIR 2
static void inven_ui_open(int64_t trader, int64_t npc, int mode) {
    assert(trader == COMPANION && npc == NPC && mode == INVEN_UI_MODE_BARTER);
    assert(intgame_mode_set(INTGAME_MODE_BARTER));
}
static void dialog_ui_execute_script(DialogUiEntry* entry, int line) {
    assert(speaker == COMPANION);
}
static void dialog_ui_float_line(void) {}
static void dialog_ui_npc_say(int64_t npc, int64_t pc, int type, int expiry,
                              const char* words, int speech) {}
static DialogUiEntry* sub_567420(int64_t obj);
static bool dialog_ui_release_file(DialogUiEntry* entry);
static void sub_5679C0(DialogUiEntry* entry);
static void dialog_ui_speech_stop(void);
"""

INTERCEPT = r"""
/* The old invalid call is observable without invoking any invalid memory write. */
void dialog_unload(int slot)
{
    if (dialog_files == NULL || slot < 0 || slot >= dialog_files_capacity
        || dialog_files[slot].refcount <= 0) {
        invalid_releases++;
        return;
    }
    dialog_files[slot].refcount--;
    released++;
}
"""

MODULES = r"""
static void test_ui_exit(void) { order[order_count++] = 1; dialog_ui_exit(); }
static void test_tb_exit(void) { order[order_count++] = 2; ui_exit(); }
static void test_dialog_exit(void)
{
    order[order_count++] = 3;
    released_at_table_exit = released;
    dialog_exit();
}
static void test_map_exit(void)
{
    order[order_count++] = 4;
    int64_t obj = notify_npc ? NPC : PC;
    sub_4601D0(obj);
    if (duplicate_notify) {
        sub_4601D0(obj);
    }
    if (late_notify) {
        dialog_ui_notify_dialog_started(PC);
    }
}
static void sub_412F60(int slot) { assert(slot == 0); }
"""

MAIN = r"""
int main(int argc, char** argv)
{
    assert(argc == 2);
    UiCallbacks callbacks = { .field_4 = sub_57CAF0 };
    assert(dialog_init(NULL));
    ui_init(&callbacks);
    assert(dialog_ui_init(NULL));
    late_notify = strcmp(argv[1], "late-notify") == 0;
    notify_npc = strcmp(argv[1], "live-npc") == 0;
    duplicate_notify = strcmp(argv[1], "duplicate-player") == 0;
    if (strcmp(argv[1], "none") != 0 && strcmp(argv[1], "notify-only") != 0 && !late_notify) {
        dialog_files = calloc(1, sizeof(*dialog_files));
        assert(dialog_files != NULL);
        dialog_files_capacity = 1;
        dialog_speaker_set(COMPANION, NPC);
        dialog_ui_start_dialog(PC, NPC, 1, 0, 0);
        assert(dialog_files[0].refcount == 1);
        DialogUiEntry* entry = sub_567420(PC);
        DialogState* state = &entry->state;
        strcpy(state->reply, "same Classic");
        strcpy(state->options[1], "same option");
        dialog_ui_text_written(state, 0);
        dialog_ui_text_written(state, 2);
        dialog_ui_publish_text(state, 0, "old reply tail");
        dialog_ui_publish_text(state, 2, "old option tail");
        uint64_t saved_reply = dialog_text_writes[entry->slot][0];
        uint64_t saved_option = dialog_text_writes[entry->slot][2];
        int old_dlg = state->dlg;
        assert(!strcmp(dialog_ui_full_text(state, 0), "old reply tail"));
        assert(!strcmp(dialog_ui_full_text(state, 2), "old option tail"));
        bool replace = strcmp(argv[1], "replace-suspended") == 0;
        bool resume = strcmp(argv[1], "pause-resume-close") == 0;
        if (resume || replace || strcmp(argv[1], "suspended") == 0) {
            assert(dialog_ui_process_option(entry, 3));
            assert(speaker == COMPANION);
            assert(!dialog_ui_is_in_dialog(PC));
            assert(!dialog_ui_is_local_pc_in_dialog());
            assert(released == 0 && dialog_files[0].refcount == 1);
            assert(!strcmp(dialog_ui_full_text(state, 0), "old reply tail"));
            assert(!strcmp(dialog_ui_full_text(state, 2), "old option tail"));
            if (replace) {
                dialog_ui_start_dialog(PC, NPC, 1, 0, 0);
                assert(released == 1 && dialog_files[0].refcount == 1);
            }
            if (resume) {
                assert(intgame_mode_set(INTGAME_MODE_MAIN));
                assert(intgame_mode_get() == INTGAME_MODE_DIALOG);
                assert(speaker == COMPANION);
                assert(dialog_ui_is_in_dialog(PC));
                assert(dialog_ui_is_local_pc_in_dialog());
                assert(released == 0 && dialog_files[0].refcount == 1);
                assert(!strcmp(dialog_ui_full_text(state, 0), "old reply tail"));
                assert(!strcmp(dialog_ui_full_text(state, 2), "old option tail"));
            }
        }
        bool script = strcmp(argv[1], "script") == 0;
        if (script) {
            assert(dialog_ui_process_option(entry, 1));
            assert(!speaker);
        }
        if (resume || strcmp(argv[1], "normal") == 0) {
            intgame_dialog_end();
            assert(intgame_mode_get() == INTGAME_MODE_MAIN);
            assert(!speaker);
            assert(!dialog_ui_is_in_dialog(PC));
            assert(!dialog_ui_is_local_pc_in_dialog());
            assert(released == 1 && dialog_files[0].refcount == 0);
        }
        bool slot_close = strcmp(argv[1], "slot-close") == 0;
        if (slot_close) {
            sub_5679C0(entry);
            assert(released == 1 && dialog_files[0].refcount == 0);
        }
        if (replace || slot_close || resume || script || strcmp(argv[1], "normal") == 0) {
            assert(state->dlg == old_dlg);
            assert(!strcmp(state->reply, "same Classic"));
            assert(!strcmp(state->options[1], "same option"));
            assert(dialog_ui_full_text(state, 0) == NULL && dialog_ui_full_text(state, 2) == NULL);
            assert(dialog_text_writes[entry->slot][0] == saved_reply);
            assert(dialog_text_writes[entry->slot][2] == saved_option);
        }
    } else if (strcmp(argv[1], "notify-only") == 0) {
        dialog_ui_notify_dialog_started(PC);
        assert(dialog_ui_is_in_dialog(PC));
    }

    int expected = (strcmp(argv[1], "none") == 0 || strcmp(argv[1], "notify-only") == 0
                    || late_notify) ? 0 : strcmp(argv[1], "replace-suspended") == 0 ? 2 : 1;
    gameuilib_exit();
    gamelib_exit();

    assert(order_count == 4);
    assert(order[0] == 1 && order[1] == 2 && order[2] == 3 && order[3] == 4);
    assert(notifications == (duplicate_notify ? 2 : 1));
    printf("released=%d at_table_exit=%d invalid=%d active=%d local_active=%d\n",
           released, released_at_table_exit, invalid_releases,
           dialog_ui_is_in_dialog(PC), dialog_ui_is_local_pc_in_dialog());
    if (released != expected || released_at_table_exit != expected || invalid_releases != 0
        || dialog_ui_is_in_dialog(PC) || dialog_ui_is_local_pc_in_dialog()) {
        return 1;
    }
    return 0;
}
"""


def lifecycle_source(sources):
    ui = sources["ui/dialog_ui.c"]
    data = ui[ui.index("#define MAX_ENTRIES"):ui.index("// 0x567330")]
    data = re.sub(r"(?m)^static [^\n]*;\n", lambda m: (
        "" if "(" in m[0] else m[0]), data)
    intgame = sources["ui/intgame.c"]
    mode_set = function(intgame, "intgame_mode_set")
    for pattern in (
        r"if \(mode != INTGAME_MODE_MAIN\) \{\s*intgame_mode_stack_size\+\+;\s*v18 = true;",
        r"mode = intgame_mode_stack\[--intgame_mode_stack_size\];\s*v2 = true;",
        r"if \(v2\) \{\s*dialog_ui_end_dialog\(player_get_local_pc_obj\(\), 0\);\s*\} else \{"
        r"\s*dialog_ui_notify_dialog_ended\(player_get_local_pc_obj\(\)\);",
        r"if \(!v18\) \{\s*dialog_ui_notify_dialog_started\(player_get_local_pc_obj\(\)\);",
    ):
        if not re.search(pattern, mode_set):
            raise ValueError("The production dialog mode-stack transitions changed; update the fixture")
    game_ui = sources["ui/gameuilib.c"]
    game = sources["game/gamelib.c"]
    app = sources["main.c"]
    if not re.search(r"\bgameuilib_exit\(\);\s+gamelib_exit\(\);", app):
        raise ValueError("Expected UI shutdown before game shutdown in main.c")
    ui_exits = exit_table(game_ui, {"TB-UI": "test_tb_exit", "Dialog-UI": "test_ui_exit"}, "\n};")
    game_exits = exit_table(game, {"Map": "test_map_exit", "Dialog": "test_dialog_exit"}, "\n};")
    return "\n".join([
        PREAMBLE, data, UI_STUBS, INTERCEPT,
        functions(intgame, "intgame_dialog_begin", "intgame_dialog_end"),
        functions(ui, "dialog_ui_init", "dialog_ui_exit", "dialog_ui_is_in_dialog",
                  "sub_567420", "dialog_ui_start_dialog", "dialog_ui_close", "dialog_ui_end_dialog", "sub_5679C0",
                  "dialog_ui_is_local_pc_in_dialog", "dialog_ui_notify_dialog_ended",
                  "dialog_ui_notify_dialog_started", "dialog_ui_notify_object_destroyed",
                  "dialog_ui_speech_stop", "dialog_ui_release_file", "dialog_ui_process_option"),
        functions(sources["game/dialog.c"], "dialog_init", "dialog_exit"),
        functions(sources["game/ui.c"], "ui_init", "ui_exit", "sub_4601D0"),
        function(sources["ui/tb_ui.c"], "sub_57CAF0"),
        MODULES,
        "static ExitModule gameuilib_modules[] = {", ui_exits,
        "#define MODULE_COUNT ((int)(sizeof(gameuilib_modules) / sizeof(gameuilib_modules[0])))",
        function(game_ui, "gameuilib_exit"),
        "#undef MODULE_COUNT",
        "static ExitModule gamelib_modules[] = {", game_exits,
        "#define MODULE_COUNT ((int)(sizeof(gamelib_modules) / sizeof(gamelib_modules[0])))",
        function(game, "gamelib_exit"),
        MAIN,
    ])


def compile_native(output, source):
    compiler = shlex.split(os.environ.get("CC", "cc"))
    if os.name == "nt" and not os.environ.get("CC"):
        compiler = ["clang"]
    subprocess.run(
        compiler + ["-std=c17", "-Wall", "-Wextra", "-Wno-unused-parameter",
                    "-Wno-unused-function", "-x", "c", "-o", str(output), "-"],
        input=source, text=True, check=True, timeout=30,
    )


def guard_source(dialog):
    return r"""
#include <assert.h>
#include <stddef.h>
#include <string.h>

typedef struct { int refcount; } DialogFile;
static DialogFile* dialog_files;
static int dialog_files_capacity;
static int invalid_diagnostics;
static int unreferenced_diagnostics;

static void tig_debug_printf(const char* format, int slot)
{
    (void)slot;
    if (strstr(format, "unreferenced") != NULL) {
        unreferenced_diagnostics++;
    } else if (strstr(format, "invalid") != NULL) {
        invalid_diagnostics++;
    } else {
        assert(0);
    }
}

""" + function(dialog, "dialog_unload") + r"""

int main(void)
{
    DialogFile files[] = { { 1 }, { 0 }, { -1 } };
    dialog_unload(0);
    assert(invalid_diagnostics == 1);
    dialog_files = files;
    dialog_files_capacity = 3;
    dialog_unload(-1);
    dialog_unload(dialog_files_capacity);
    assert(invalid_diagnostics == 3);
    assert(files[0].refcount == 1);
    dialog_unload(0);
    assert(files[0].refcount == 0);
    dialog_unload(0);
    dialog_unload(1);
    dialog_unload(2);
    assert(unreferenced_diagnostics == 3);
    assert(files[0].refcount == 0 && files[1].refcount == 0 && files[2].refcount == -1);
    return 0;
}
"""


class DialogShutdown(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sources = {name: (SOURCE / name).read_text(encoding="utf-8") for name in (
            "ui/dialog_ui.c", "ui/tb_ui.c", "ui/gameuilib.c", "game/dialog.c",
            "game/ui.c", "game/gamelib.c", "ui/intgame.c", "main.c",
        )}
        scratch = tempfile.TemporaryDirectory(prefix="arcanum-dialog-shutdown-")
        cls.addClassCleanup(scratch.cleanup)
        suffix = ".exe" if os.name == "nt" else ""
        cls.binary = Path(scratch.name) / ("dialog_shutdown" + suffix)
        cls.guard_binary = Path(scratch.name) / ("dialog_unload_guards" + suffix)
        compile_native(cls.binary, lifecycle_source(sources))
        compile_native(cls.guard_binary, guard_source(sources["game/dialog.c"]))

    def check_case(self, case, releases):
        run = subprocess.run([str(self.binary), case], text=True, capture_output=True,
                             timeout=5, check=False)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertIn(
            f"released={releases} at_table_exit={releases} invalid=0 active=0 local_active=0",
            run.stdout,
        )

    def test_no_dialog(self):
        self.check_case("none", 0)

    def test_dialog_ended_normally(self):
        self.check_case("normal", 1)

    def test_live_dialog_then_player_destroyed_after_table_exit(self):
        self.check_case("live-player", 1)

    def test_live_dialog_then_npc_destroyed_after_table_exit(self):
        self.check_case("live-npc", 1)

    def test_duplicate_player_destruction_notifies_twice_but_releases_once(self):
        self.check_case("duplicate-player", 1)

    def test_active_ui_notification_without_loaded_dialog(self):
        self.check_case("notify-only", 0)

    def test_suspended_ui_still_owns_the_loaded_file(self):
        self.check_case("suspended", 1)

    def test_pause_resume_then_normal_close_releases_once(self):
        self.check_case("pause-resume-close", 1)

    def test_hard_slot_close_clears_full_text_without_resetting_counters(self):
        self.check_case("slot-close", 1)

    def test_new_dialog_same_handle_replaces_suspended_records(self):
        self.check_case("replace-suspended", 2)

    def test_script_continuation_keeps_speaker_until_script_returns(self):
        self.check_case("script", 1)

    def test_notification_after_shutdown_is_ignored(self):
        self.check_case("late-notify", 0)

    def test_dialog_unload_refusals_preserve_reference_counts(self):
        subprocess.run([str(self.guard_binary)], timeout=5, check=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
