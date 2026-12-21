#!/usr/bin/env python3
"""Exercise companion targeting and direct item use with synthetic scrolls."""
import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1] / "source/src"


def extract(path, name):
    source = (root / path).read_text()
    matches = re.findall(rf"(?ms)^(?:void|bool|static bool) {name}\([^\n]*\)\n\{{\n.*?^\}}", source)
    if len(matches) != 1:
        raise ValueError(f"Expected one definition of {name}")
    return matches[0]


setup = r"""
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

enum { OWNER = 1, SCROLL, OTHER, TILE = 44, SPELL = 7 };
enum { OBJ_HANDLE_NULL, INTGAME_MODE_MAIN, INTGAME_MODE_ITEM };
enum { OBJ_F_FLAGS, OBJ_F_LOCATION, OBJ_F_TYPE, OBJ_F_GENERIC_FLAGS,
       OBJ_F_ITEM_SPELL_MANA_STORE, OBJ_F_ITEM_FLAGS, OBJ_F_ITEM_SPELL_1,
       OBJ_F_ITEM_MAGIC_TECH_COMPLEXITY };
enum { OBJ_TYPE_GENERIC, OBJ_TYPE_SCROLL, OBJ_TYPE_FOOD, OBJ_TYPE_WRITTEN, OBJ_TYPE_PC, OBJ_TYPE_NPC };
enum { STAT_INTELLIGENCE, ITEM_CANNOT_DUMB, MIN_INT = 8, AGDATA_SPELL_DATA = 0 };
enum { OF_OFF = 1, OIF_IS_MAGICAL = 1, OIF_NO_RANGED_USE = 2,
       OIF_NEEDS_TARGET = 4, OGF_IS_LOCKPICK = 1 };
enum { TGT_NONE, TGT_SELF = 1, TGT_TILE = 2, TGT_OBJ_RADIUS = 4,
       TGT_OBJECT = 8, TGT_OBJ_INVEN = 16 };
enum { SDL_KMOD_SHIFT, SDL_KMOD_LSHIFT, SDL_KMOD_LCTRL, SDL_KMOD_NUM,
       SKILL_PICK_LOCKS };

typedef struct { bool is_loc; int64_t obj, loc; } TargetDescriptor;
typedef struct { int64_t obj; } SkillObject;
typedef struct { SkillObject source, target, item; int skill; } SkillInvocation;
typedef union { int64_t obj; int data; } AnimParam;
typedef struct { AnimParam params[1]; } GoalData;
typedef struct { AnimParam params[1]; GoalData* cur_stack_data; } AnimRunInfo;
#define ASSERT assert

static uint64_t flags;
static int mode, closed, item_casts, stale_spell_casts, consumed, checks;
static int intelligence, owner_type, warnings, charged, releases;
static int64_t qword_6810D8, active_actor, item_owner;
static void item_ui_activate(int64_t owner, int64_t item);
static bool ready, ap_available, transition_allowed;
static void item_ui_apply(TargetDescriptor* td);
static void item_ui_deactivate(void);
static bool combat_input_ready(int64_t actor) { return actor == active_actor && ready; }
static int64_t combat_input_actor(void) { return active_actor; }
static bool combat_turn_based_is_active(void) { return true; }
static bool critter_is_dead(int64_t actor) { assert(actor == OWNER); return false; }
static bool critter_is_unconscious(int64_t actor) { assert(actor == OWNER); return false; }
static int obj_field_int32_get(int64_t obj, int field)
{
    if (field == OBJ_F_FLAGS) { assert(obj == OWNER); return 0; }
    if (obj == OWNER && field == OBJ_F_TYPE) return owner_type;
    assert(obj == SCROLL);
    switch (field) {
    case OBJ_F_TYPE: return OBJ_TYPE_SCROLL;
    case OBJ_F_ITEM_SPELL_MANA_STORE: return 1;
    case OBJ_F_ITEM_FLAGS: return OIF_IS_MAGICAL | (flags == TGT_OBJECT ? OIF_NEEDS_TARGET : 0);
    case OBJ_F_ITEM_SPELL_1: return SPELL;
    default: return 0;
    }
}
static int64_t obj_field_int64_get(int64_t obj, int field)
{ assert(obj == OWNER && field == OBJ_F_LOCATION); return TILE; }
static int intgame_mode_get(void) { return mode; }
static bool intgame_mode_set(int new_mode)
{ if (!transition_allowed) return false; mode = new_mode; return true; }
static void inven_ui_destroy(void) { closed++; }
static void sub_5719F0(int64_t obj, uint64_t** ptr) { assert(obj == SCROLL); *ptr = &flags; }
static void target_descriptor_set_loc(TargetDescriptor* td, int64_t loc)
{ td->is_loc = true; td->loc = loc; }
static void target_descriptor_set_obj(TargetDescriptor* td, int64_t obj)
{ td->is_loc = false; td->obj = obj; }
void spell_ui_apply(TargetDescriptor* td) { assert(td->is_loc); stale_spell_casts++; }
static bool combat_check_action_points(int64_t actor, int ap)
{ assert(actor == OWNER && ap == 4); checks++; return ap_available; }
static void target_flags_set(uint64_t tgt) { assert(tgt == flags); }
static void intgame_item_mode_cursor_set(int art) { (void)art; }
static void intgame_refresh_cursor(void) {}
static bool tig_kb_get_modifier(int key) { (void)key; return false; }
static void skill_invocation_init(SkillInvocation* skill) { memset(skill, 0, sizeof(*skill)); }
static void sub_4440E0(int64_t obj, SkillObject* dest) { dest->obj = obj; }
static int64_t item_find_first_generic(int64_t actor, int fl) { (void)actor; (void)fl; return 0; }
static void skill_pick_best_follower(SkillInvocation* skill) { (void)skill; }
static void dialog_copy_npc_let_me_handle_msg(int64_t a, int64_t b, char* s)
{ (void)a; (void)b; (void)s; assert(false); }
static void dialog_ui_float_line(int64_t a, int64_t b, char* s, int f)
{ (void)a; (void)b; (void)s; (void)f; assert(false); }
static void anim_goal_use_item_on_obj_with_skill(int64_t a, int64_t b, int64_t c, int d, int e)
{ (void)a; (void)b; (void)c; (void)d; (void)e; assert(false); }
static bool trap_is_trap_device(int64_t obj) { assert(obj == SCROLL); return false; }
static void anim_goal_use_item_on_loc(int64_t a, int64_t b, int64_t c, int d)
{ (void)a; (void)b; (void)c; (void)d; assert(false); }
static void anim_goal_throw_item(int64_t a, int64_t b, int64_t c)
{ (void)a; (void)b; (void)c; assert(false); }
static int magictech_get_range(int spell) { assert(spell == SPELL); return 10; }
static int object_dist(int64_t a, int64_t b) { (void)a; (void)b; return 1; }
static void item_use_on_obj(int64_t a, int64_t b, int64_t c)
{ (void)a; (void)b; (void)c; assert(false); }
static void anim_goal_use_item_on_obj(int64_t a, int64_t b, int64_t c, int d)
{ (void)a; (void)b; (void)c; (void)d; assert(false); }
static void sub_436C80(void) { assert(false); }
static void sub_436C20(void) { assert(false); }
static bool get_always_run(int64_t actor) { (void)actor; return false; }

static bool item_parent(int64_t item, int64_t* owner)
{ assert(item == SCROLL); *owner = item_owner; return true; }
static bool network, host;
static int packets;
static const char* route;
typedef struct {
    int type, subtype;
    struct { struct { int64_t field_8, field_20; } s; } d;
} Packet100;
static bool player_is_local_pc_obj(int64_t obj) { return obj == OWNER && owner_type == OBJ_TYPE_PC; }
static bool tig_net_is_active(void) { return network; }
static bool tig_net_is_host(void) { return host; }
static void sub_4F0640(int64_t obj, int64_t* id) { *id = obj; }
static void tig_net_send_app_all(Packet100* pkt, size_t size)
{
    assert(size == sizeof(*pkt) && pkt->type == 100 && pkt->subtype == 5);
    assert(pkt->d.s.field_8 == OWNER && pkt->d.s.field_20 == SCROLL);
    packets++;
}
static void combat_log_control(int64_t owner, int64_t actor, const char* reason)
{ assert(owner == OWNER && actor == active_actor); route = reason; }
static void ui_item_activate(int64_t owner, int64_t item) { item_ui_activate(owner, item); }
static void trap_use_at_loc(int64_t a, int64_t b, int64_t c)
{ (void)a; (void)b; (void)c; assert(false); }
static int mt_item_spell(int64_t item, int slot) { assert(item == SCROLL); return slot == 0 ? SPELL : -1; }
enum { MT_SPELL_COUNT = 100 };
static bool obj_handle_is_valid(int64_t obj) { return obj == SCROLL; }
static bool item_is_identified(int64_t obj) { return obj == SCROLL; }
static int item_magic_tech_complexity(int64_t obj) { assert(obj == SCROLL); return 1; }
static bool magictech_is_tech(int spell) { assert(spell == SPELL); return false; }
static bool sub_45A030(int spell) { assert(spell == SPELL); return false; }
static void spell_ui_activate(int64_t item, int spell)
{ (void)item; (void)spell; assert(false); }
static void sub_4605E0(int64_t item, void* target, int spell)
{
    TargetDescriptor* td = target;
    assert(item == SCROLL && spell == SPELL && td->is_loc && td->loc == TILE);
    item_casts++;
}
static void mt_item_notify_used(int64_t item, int64_t target)
{ assert(item == SCROLL && target == OBJ_HANDLE_NULL); }
int spell_min_intelligence(int spell) { assert(spell == SPELL); return MIN_INT; }
int stat_level_get(int64_t actor, int stat)
{ assert(actor == OWNER && stat == STAT_INTELLIGENCE); return intelligence; }
void item_error_msg(int64_t actor, int reason)
{ assert(actor == OWNER && reason == ITEM_CANNOT_DUMB); warnings++; }
static bool combat_consume_action_points(int64_t actor, int cost)
{ assert(actor == OWNER && cost == 4); charged += cost; return true; }
static bool sub_450940(int goal) { assert(goal == SPELL); releases++; return true; }
static void ui_written_start_obj(int64_t a, int64_t b) { (void)a; (void)b; assert(false); }
static void sub_4574D0(int64_t item) { assert(item == SCROLL); }
static void object_destroy(int64_t item) { assert(item == SCROLL); consumed++; }
"""

checks = r"""
static void reset(uint64_t target)
{
    flags = target;
    mode = INTGAME_MODE_MAIN;
    active_actor = item_owner = OWNER;
    qword_6810D8 = OBJ_HANDLE_NULL;
    ready = ap_available = transition_allowed = true;
    closed = item_casts = stale_spell_casts = consumed = checks = 0;
    warnings = charged = releases = 0;
    intelligence = MIN_INT;
    owner_type = OBJ_TYPE_PC;
}

int main(void)
{
    reset(TGT_OBJECT);
    owner_type = OBJ_TYPE_NPC;
    item_use_on_loc(OWNER, SCROLL, 0);
    assert(mode == INTGAME_MODE_ITEM && qword_6810D8 == SCROLL && !consumed);
    assert(route && !strcmp(route, "item_target_dispatched"));
    item_ui_deactivate();
    assert(!consumed && !charged);

    active_actor = OTHER;
    mp_item_activate(OWNER, SCROLL);
    assert(mode == INTGAME_MODE_MAIN && !strcmp(route, "item_target_inactive"));
    active_actor = OWNER;
    item_owner = OTHER;
    mp_item_activate(OWNER, SCROLL);
    assert(mode == INTGAME_MODE_MAIN && !strcmp(route, "item_target_wrong_owner"));

    item_owner = OWNER;
    network = true;
    mp_item_activate(OWNER, SCROLL);
    assert(mode == INTGAME_MODE_MAIN && !packets);
    host = true;
    mp_item_activate(OWNER, SCROLL);
    assert(mode == INTGAME_MODE_MAIN && packets == 1);
    owner_type = OBJ_TYPE_PC;
    mp_item_activate(OWNER, SCROLL);
    assert(mode == INTGAME_MODE_ITEM && packets == 1);
    item_ui_deactivate();
    network = host = false;

    GoalData goal = { .params = { { .data = SPELL } } };
    AnimRunInfo animation = { .params = { { .obj = OWNER } }, .cur_stack_data = &goal };
    const uint64_t direct[] = { TGT_NONE, TGT_SELF, TGT_OBJ_RADIUS };
    for (size_t i = 0; i < sizeof(direct) / sizeof(*direct); ++i) {
        reset(direct[i]);
        modern_item_spell_activate(OWNER, SCROLL, SPELL);
        fprintf(stderr, "direct %llu: item=%d spell=%d consumed=%d\n",
            (unsigned long long)direct[i], item_casts, stale_spell_casts, consumed);
        assert(closed == 1 && item_casts == 1 && stale_spell_casts == 0 && consumed == 1);
        assert(mode == INTGAME_MODE_MAIN && qword_6810D8 == OBJ_HANDLE_NULL);
        assert(checks == 1 && charged == 0 && releases == 0 && warnings == 0);
        // Drive the existing animation charge step after the item is accepted.
        assert(sub_429B50(&animation));
        assert(charged == 4 && releases == 1);

        reset(direct[i]);
        ap_available = false;
        modern_item_spell_activate(OWNER, SCROLL, SPELL);
        fprintf(stderr, "refused AP %llu: item=%d consumed=%d\n",
            (unsigned long long)direct[i], item_casts, consumed);
        assert(checks == 1 && !item_casts && !stale_spell_casts && !consumed && !charged);

        reset(direct[i]);
        transition_allowed = false;
        modern_item_spell_activate(OWNER, SCROLL, SPELL);
        assert(closed == 1 && !checks && !item_casts && !stale_spell_casts && !consumed && !charged);

        reset(direct[i]);
        intelligence = MIN_INT - 1;
        modern_item_spell_activate(OWNER, SCROLL, SPELL);
        fprintf(stderr, "refused INT %llu: item=%d consumed=%d warnings=%d\n",
            (unsigned long long)direct[i], item_casts, consumed, warnings);
        assert(warnings == 1 && !item_casts && !stale_spell_casts && !consumed && !charged);

        reset(direct[i]);
        owner_type = OBJ_TYPE_NPC;
        intelligence = MIN_INT - 1;
        modern_item_spell_activate(OWNER, SCROLL, SPELL);
        assert(!warnings && !item_casts && !stale_spell_casts && !consumed && !charged);
    }

    reset(TGT_SELF);
    ready = false;
    item_ui_activate(OWNER, SCROLL);
    assert(stale_spell_casts == 0 && item_casts == 0 && consumed == 0);

    reset(TGT_SELF);
    item_owner = OTHER;
    modern_item_spell_activate(OWNER, SCROLL, SPELL);
    assert(!closed && !item_casts && !stale_spell_casts && !consumed);

    reset(TGT_SELF);
    ready = false;
    modern_item_spell_activate(OWNER, SCROLL, SPELL);
    assert(!closed && !item_casts && !stale_spell_casts && !consumed);

    reset(TGT_OBJ_RADIUS);
    transition_allowed = false;
    item_ui_activate(OWNER, SCROLL);
    assert(closed == 1 && stale_spell_casts == 0 && item_casts == 0 && consumed == 0);

    reset(TGT_SELF | TGT_TILE);
    item_ui_activate(OWNER, SCROLL);
    assert(mode == INTGAME_MODE_ITEM && checks == 1 && !item_casts && !consumed);
    item_ui_deactivate();
    assert(mode == INTGAME_MODE_MAIN && qword_6810D8 == OBJ_HANDLE_NULL && !consumed);

    reset(TGT_OBJECT);
    ap_available = false;
    item_ui_activate(OWNER, SCROLL);
    assert(mode == INTGAME_MODE_MAIN && checks == 1 && !item_casts && !consumed);

    reset(TGT_NONE);
    item_ui_activate(OWNER, OBJ_HANDLE_NULL);
    assert(!closed && !item_casts && !stale_spell_casts && !consumed);
    puts("Item self/area routing, scroll consumption, targeted AP and cancellation: OK");
}
"""

with tempfile.TemporaryDirectory() as directory:
    path = Path(directory)
    source = [setup, extract("game/mp_utils.c", "mp_item_activate"),
              extract("game/item.c", "item_scroll_meets_intelligence"),
              extract("game/item.c", "item_use_on_loc")]
    source += [extract("ui/item_ui.c", name) for name in
               ("item_ui_activate", "item_ui_deactivate", "item_ui_apply")]
    source += [extract("ui/modern_hotkeys.inc", name) for name in
               ("hotkey_item_spell_valid", "modern_item_spell_activate")]
    source += [extract("game/anim.c", "sub_429B50")]
    (path / "test.c").write_text("\n".join([*source, checks]))
    subprocess.run([*shlex.split(os.environ.get("CC", "cc")), "-std=c11",
                    "-Wall", "-Wextra", "-Werror", str(path / "test.c"),
                    "-o", str(path / "test")], check=True)
    subprocess.run([str(path / "test")], check=True)
