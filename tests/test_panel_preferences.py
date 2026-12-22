#!/usr/bin/env python3
"""Check the inventory, map and journal toggles and the production settings file across launches."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile

src = Path(__file__).resolve().parents[1] / "source/src"
ui = (src / "ui/modern_ui.c").read_text()
panels = (src / "ui/modern_panels.inc").read_text()
notebook = (src / "ui/modern_notebook.inc").read_text()
journal_open = ui[ui.index("void modern_ui_journal_open(void)"):ui.index("void modern_ui_journal_close(void)")]
journal_actions = notebook[notebook.index("static void notebook_action("):notebook.index("    int index=(action-2000)")]
map_toggle = panels[panels.index("    if(action==2191)"):panels.index("    if(action>=2200")]
# Compile only the two functions under test, not unrelated APIs between them.
def settings_function(name):
    start = ui.index(f"static void {name}(void)\n{{")
    return ui[start:ui.index("\n}", start) + 2]


settings = "\n".join(settings_function(name) for name in ("save_settings", "load_settings"))
toggle = panels[panels.index("    if(p==2 && action>=2400"):panels.index("    if(p==2 && (action==776")]

code = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <strings.h>
#include <string.h>
#define SDL_strcasecmp strcasecmp
#define SDL_getenv getenv
static bool SDL_RenamePath(const char* from, const char* to) { return rename(from, to) == 0; }
#include "game/text_encoding_selection.h"

typedef struct { int cap, rate; } ProgressionRules;
static ProgressionRules rules;
#define modern_progression_rules(defaults) rules
#define modern_progression_set_rules(value,defaults) (rules=(value))
static int text_scale, button_scale, game_encoding, inventory_compare_scroll, inventory_filter;
static bool follow_camera, skip_map_generation, settings_loaded;
static bool inventory_searching, inventory_compare=true, memos_visible=true;
static bool journal, dirty, journal_favorites, journal_favorites_default;
static int spread, chapter, quest_filter, journal_jump=-1, tracked_quest=42;
static char search[64];
#define tig_mouse_set_button(button,down) ((void)0)
#define modern_intgame_action(action) modern_ui_journal_open()
static char configured_encoding[GAME_TEXT_ENCODING_NAME_CAPACITY];
static const char* encoding_source;
#define GAME_TEXT_CP1252 0
#define parse_game_encoding(name) game_text_encoding_is_utf8(name)
#define inventory_search_focus(on) (inventory_searching=(on))
''' + settings + r'''
static bool inventory_action(int action) {
    int p=2;
''' + toggle + r'''
    return false;
}

static bool map_action(int action) {
''' + map_toggle + r'''
    return false;
}
''' + journal_open + journal_actions + r'''
}

int main(int argc, char** argv) {
    assert(argc==5);
    load_settings();
    modern_ui_journal_open();
    assert(inventory_compare==atoi(argv[1]));
    assert(memos_visible==atoi(argv[2]));
    assert(journal_favorites==atoi(argv[3]));
    const char* action=argv[4];
    if (!strcmp(action,"compare")) {
        assert(text_scale==125 && button_scale==150 && follow_camera && skip_map_generation);
        assert(rules.cap==100 && rules.rate==75 && game_encoding);
        inventory_compare_scroll=4;
        assert(inventory_action(2406));
        assert(inventory_compare!=atoi(argv[1]) && inventory_compare_scroll==0);
    } else if (!strcmp(action,"notes")) {
        assert(map_action(2191));
        assert(memos_visible!=atoi(argv[2]));
    } else if (!strcmp(action,"favorites")) {
        spread=3;
        dirty=false;
        notebook_action(2300);
        assert(journal_favorites!=atoi(argv[3]) && dirty && spread==0);
    } else if (!strcmp(action,"tracked")) {
        notebook_action(2301);
        assert(!journal_favorites && journal_jump==42 && chapter==1);
        save_settings();
        modern_ui_journal_open();
        assert(journal_favorites);
    } else {
        assert(!strcmp(action,"check"));
    }
    return 0;
}
'''

with tempfile.TemporaryDirectory() as work:
    folder = Path(work)
    ini = folder / "modern-ui/settings.ini"
    ini.parent.mkdir()
    exe = folder / "panels"
    subprocess.run([*shlex.split(os.environ.get("CC", "cc")), "-std=c17", "-Wall", "-Wextra",
                    "-Werror", "-I", str(src), "-x", "c", "-", "-o", str(exe)],
                   input=code, text=True, check=True)

    def launch(compare=True, notes=True, favorites=False, action="check"):
        env = os.environ.copy()
        env.pop("ARCANUM_GAME_ENCODING", None)
        flags = [str(int(value)) for value in (compare, notes, favorites)]
        subprocess.run([exe, *flags, action], cwd=folder, env=env, check=True)

    launch()
    ini.write_text("TextScale=125\nButtonTextScale=150\nFollowCamera=1\nSkipMapGeneration=1\n"
                   "LevelCap=100\nXPGain=75\nGameEncoding=utf-8\n")
    launch(action="compare")
    launch(False, True, False, "notes")
    launch(False, False, False, "favorites")
    launch(False, False, True, "tracked")
    launch(False, False, True, "compare")
    launch(True, False, True, "notes")
    launch(True, True, True, "favorites")
    launch()
    for invalid in ("2", "0invalid", "1invalid", ""):
        ini.write_text(f"CompareEquipment={invalid}\nShowMapNotes={invalid}\nJournalFavoritesOnly={invalid}\n")
        launch()
