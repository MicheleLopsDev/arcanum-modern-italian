#!/usr/bin/env python3
"""Exercise original combat, targeting and healing rules with deterministic engine inputs."""

import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1] / "source/src/game"


def function(file, name):
    text = (root / file).read_text()
    match = re.search(rf"^(?:bool|int|void) {name}\([^;]+?\)\n\{{.*?^\}}", text, re.S | re.M)
    if not match:
        raise ValueError(name)
    return "\n" + match.group() + "\n"


def between(text, start, stop):
    pos = text.index(start)
    return text[pos:text.index(stop, pos)]


code = r"""
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#define ASSERT assert
#define OBJ_HANDLE_NULL 0
typedef struct Node { int obj; struct Node* next; } ObjectNode;
typedef struct { ObjectNode* head; } ObjectList;
typedef struct { int obj, data; } Param;
typedef struct { Param params[3]; } Stack;
typedef struct { Param params[2]; Stack* cur_stack_data; int flags;
                 struct {int milliseconds;} pause_time; } AnimRunInfo;
typedef struct { int flags, baseRot, curr, max; } AnimPath;
typedef struct { int target_obj, field_30, dam[2], dam_flags; } CombatContext;
enum { AGDATA_FLAGS_DATA, AGDATA_SCRATCH_VAL6, AGDATA_SCRATCH_OBJ, AGDATA_ANIM_ID=0 };
enum { DAMAGE_TYPE_NORMAL, DAMAGE_TYPE_FIRE };
static ObjectNode objects_on_tile[] = {{1, &objects_on_tile[1]}, {2, &objects_on_tile[2]}, {3, NULL}};
static ObjectNode* occupants = objects_on_tile;
static bool turn_based, blocked;
static int turn = 8, actor, ap, damage[4], attacks[4];
#define obj_field_int64_get(obj,key) 42
#define object_list_location(loc,mask,list) ((void)(loc),(list)->head=occupants)
#define object_list_destroy(list) ((void)0)
#define sub_4B2210(src,dst,c) (*(c)=(CombatContext){.target_obj=(dst)})
#define stat_level_get(obj,key) 0
#define critter_pc_leader_get(obj) ((obj)==2 ? 1 : 0)
#define ai_attack(src,dst,noise,flags) (++attacks[dst])
#define combat_turn_based_is_active() turn_based
#define combat_turn_based_turn_get() turn
#define combat_turn_based_whos_turn_get() actor
#define combat_dmg(c) (damage[(c)->target_obj]+=(c)->dam[0]+(c)->dam[1])
#define location_in_dir(from,rot,to) (*(to)=(from)+1,true)
#define critter_is_dead(obj) false
#define tile_is_blocking(loc,flags) blocked
#define object_traversal_is_blocked(...) false
#define critter_is_active(obj) true
typedef int tig_art_id_t;
typedef struct { int fps; } TigArtAnimData;
#define TIG_OK 0
#define tig_art_id_anim_set(id,anim) (id)
#define tig_art_id_frame_set(id,frame) (id)
#define tig_art_anim_data(id,p) ((p)->fps=10,TIG_OK)
#define tig_debug_printf(...) ((void)0)
#define object_set_current_aid(obj,id) ((void)0)
static int obj_field_int32_get(int obj, int key) { return 0; }
enum { OBJ_F_CURRENT_AID, OBJ_F_SPELL_FLAGS };
static bool combat_consume_action_points(int obj, int n) {
    if (ap < n) return false;
    ap -= n;
    return true;
}
"""
for name in ("AGapplyFireDmg", "AGbeginGetUpAnim", "sub_42FD70"):
    code += function("anim.c", name)

code += r"""
enum { OCF_BLINDED=1, OCF_CRIPPLED_LEGS_BOTH=2, CDF_CRIPPLE_LEG=4 };
#define obj_field_int32_set(obj,key,value) (result=(value))
static int heal_legs(int critter_flags) {
    int result = critter_flags;
    CombatContext state = {.dam_flags=CDF_CRIPPLE_LEG}, *combat = &state;
"""
combat = (root / "combat.c").read_text()
code += between(combat[combat.index("critter_flags &= ~(OCF_CRIPPLED_ARMS_ONE"):],
                "if ((combat->dam_flags & CDF_CRIPPLE_LEG)", "\n    }\n")
code += r"""
    return result;
}
enum { SKILL_HEAL, AI_USE_SKILL_BAD_SOURCE, AI_USE_SKILL_BAD_TARGET, AI_USE_SKILL_OK };
enum { OBJ_F_TYPE, OBJ_F_GENERIC_FLAGS, OBJ_F_CRITTER_FLAGS, OBJ_TYPE_GENERIC=10, OBJ_TYPE_PC };
enum { OGF_IS_HEALING_ITEM=1, OCF_UNDEAD=2, OCF_MECHANICAL=4 };
static int traits[4];
#define obj_type_is_critter(type) ((type)==OBJ_TYPE_PC)
#define obj_field_int32_get(obj,key) ((key)==OBJ_F_TYPE ? ((obj)==3 ? OBJ_TYPE_GENERIC : OBJ_TYPE_PC) : traits[obj])
static int heal(int source_obj, int target_obj, int item_obj) {
    switch (SKILL_HEAL) {
"""
code += between(function("ai.c", "ai_check_use_skill"), "case SKILL_HEAL:", "case SKILL_REPAIR:")
code += r"""
    }
    return -1;
}
typedef struct Record { int obj, field_8; struct Record* next; } MagicTechObjectNode;
typedef struct { MagicTechObjectNode source_obj, parent_obj, target_obj, *objlist, *summoned_obj; } MagicTechRunInfo;
static bool sub_444020(int* obj, int* id) {
    *obj = *id;
    return *id != -1;
}
"""
code += function("magictech.c", "sub_455820")
code += r"""
#define SDL_arraysize(a) (sizeof(a)/sizeof((a)[0]))
"""
header = (root / "target.h").read_text()
code += between(header, "typedef struct TargetListEntry {", "} TargetList;") + "} TargetList;\n"
code += function("target.c", "target_list_add_loc")
code += r"""
#define location_get_x(loc) 300
#define location_get_y(loc) 300
#define location_make(x,y) ((x)*1000+(y))
#define target_context_evaluate(ctx) true
static void wall(TargetList* targets, int rot, int radius) {
    struct { int radius, count; } tmp_target_params={radius,0}, *target_params=&tmp_target_params;
    struct { int64_t target_loc; } tmp_target_ctx;
    int sx, sy, dx1, dy1, dx2, dy2, range;
"""
wall = function("target.c", "target_context_build_list").split("if ((target_params->tgt & TGT_TILE_RADIUS_WALL)", 1)[1]
code += between(wall, "switch (rot)", "\n    }\n")
code += r"""
}
static int failures;
#define CHECK(test) do { if (!(test)) { fprintf(stderr, "Failed %s\n", #test); ++failures; } } while (0)
int main(void) {
    Stack stack = {0};
    AnimRunInfo run = {.params={{.obj=1},{.obj=1}}, .cur_stack_data=&stack};
    CHECK(AGapplyFireDmg(&run));
    CHECK(!damage[1] && !damage[2] && damage[3]==3);
    CHECK(!attacks[1] && !attacks[2] && attacks[3]==1);
    turn_based = true;
    CHECK(AGapplyFireDmg(&run) && AGapplyFireDmg(&run));
    CHECK(!damage[1] && !damage[2] && damage[3]==9);
    turn++;
    CHECK(AGapplyFireDmg(&run) && damage[3]==15);

    actor=2; ap=5;
    CHECK(!AGbeginGetUpAnim(&run) && ap==5);
    actor=1; ap=4;
    CHECK(!AGbeginGetUpAnim(&run) && ap==4);
    ap=5;
    CHECK(AGbeginGetUpAnim(&run) && !ap);
    turn_based=false;
    CHECK(AGbeginGetUpAnim(&run));

    AnimPath path = {.flags=1, .curr=1, .max=2};
    occupants=NULL;
    CHECK(sub_42FD70(&run, 3, &path, 4, 5));
    path.flags=0;
    CHECK(!sub_42FD70(&run, 3, &path, 4, 5));
    blocked=true;
    CHECK(sub_42FD70(&run, 3, &path, 4, 5));
    blocked=false;
    occupants=objects_on_tile;
    CHECK(sub_42FD70(&run, 3, &path, 4, 5) && stack.params[AGDATA_SCRATCH_OBJ].obj==1);

    CHECK(heal_legs(OCF_CRIPPLED_LEGS_BOTH | OCF_BLINDED)==OCF_BLINDED);
    traits[3]=OGF_IS_HEALING_ITEM;
    CHECK(heal(1,2,3)==AI_USE_SKILL_OK);
    CHECK(heal(1,0,3)==AI_USE_SKILL_BAD_TARGET);
    CHECK(heal(1,2,0)==AI_USE_SKILL_BAD_SOURCE);
    traits[1]=OCF_MECHANICAL;
    CHECK(heal(1,2,3)==AI_USE_SKILL_BAD_TARGET);
    traits[1]=OCF_UNDEAD;
    CHECK(heal(1,2,3)==AI_USE_SKILL_BAD_TARGET);
    CHECK(heal(2,1,3)==AI_USE_SKILL_OK);

    MagicTechObjectNode summoned = {.field_8=4};
    MagicTechRunInfo spell = {.target_obj.field_8=-1, .summoned_obj=&summoned};
    CHECK(!sub_455820(&spell));
    CHECK(summoned.obj==4);
    spell.target_obj.field_8=9;
    CHECK(sub_455820(&spell) && spell.target_obj.obj==9);
    TargetList targets = {0};
    wall(&targets, 2, 2);
    CHECK(targets.cnt==5);
    CHECK(targets.entries[0].loc==300300);
    CHECK(targets.entries[3].loc==298298 && targets.entries[4].loc==302302);
    targets.cnt=0;
    wall(&targets, 1, 0);
    CHECK(targets.cnt==1);
    targets.cnt=0;
    wall(&targets, 1, 128);
    CHECK(targets.cnt==256);
    return failures != 0;
}
"""
with tempfile.TemporaryDirectory() as work:
    c = Path(work) / "combat.c"
    exe = Path(work) / "combat"
    c.write_text(code)
    cc = shlex.split(os.environ.get("CC", "cc"))
    subprocess.run([*cc, "-std=c11", "-Wall", str(c), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True)
