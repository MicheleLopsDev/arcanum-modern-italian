#!/usr/bin/env python3
"""Exercise the actual dialogue handoff, reaction table, checks and price adjustment."""

from pathlib import Path
import os
import re
import shlex
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1] / "source/src"


def section(path, start, end):
    text = (root / path).read_text()
    pos = text.index(start)
    return text[pos:text.index(end, pos)] + "\n"


def function(path, name):
    text = (root / path).read_text()
    match = re.search(rf"^(?:static )?(?:int|void|bool) {name}\([^;\n]*\)\n\{{.*?^\}}", text, re.M | re.S)
    assert match, name
    return match.group() + "\n"


code = r"""
#include <assert.h>
#include <limits.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#define OBJ_HANDLE_NULL 0
enum { HERO=1, COMPANION, MERCHANT, OTHER, REMOTE, SECOND };
enum { OBJ_TYPE_PC, OBJ_TYPE_NPC, OBJ_F_TYPE, OBJ_F_NPC_FLAGS, ONF_ALOOF };
enum { STAT_RACE, STAT_REACTION_MODIFIER, OSF_MIND_CONTROLLED, SAP_DIALOG };
static int selected, active=1, member=1, valid=1, dialog_open=1, hostile, controlled;
static int aloof, monstrous;
static int beauty[7], race[7];
static int64_t last_pc;
static int64_t modern_party_selected(void) { return active && member && valid ? selected : 0; }
#define player_get_local_pc_obj() HERO
#define player_is_local_pc_obj(o) ((o)==HERO)
#define critter_is_active(o) active
#define obj_handle_is_valid(o) valid
#define critter_pc_leader_get(o) (member ? HERO : 0)
#define obj_field_int32_get(o,k) ((k)==OBJ_F_TYPE ? ((o)==HERO || (o)==REMOTE ? OBJ_TYPE_PC : OBJ_TYPE_NPC) : (aloof ? ONF_ALOOF : 0))
#define critter_is_monstrous(o) monstrous
#define ai_shitlist_has(n,p) (hostile && (p)==HERO)
#define sub_459040(n,f,out) (*(out)=HERO,controlled)
#define reputation_reaction_adj(p,n) ((p)==HERO ? 4 : 0)
#define sub_4C1290(n,p) ((p)==HERO ? 35 : 10)
#define object_script_execute(pc,n,t,e,i) (last_pc=(pc),0)
#define ai_surrendered(o,p) (*(p)=0,false)
#define critter_party_same(a,b) false
#define ai_flee(...) ((void)0)
#define sub_5681C0(...) ((void)0)
#define dialog_ui_is_local_pc_in_dialog() dialog_open
"""
code += section("game/stat.h", "typedef enum Race {", "extern const char* stat_lookup")
code += section("game/stat.c", "static int stat_reaction_tbl", "/**")
code += r"""
enum { STAT_BEAUTY=100 };
#define stat_is_extraordinary(o,k) (beauty[o]>=20)
static int stat_level_get(int obj, int stat) {
    int value=0;
    switch (stat) {
        case STAT_RACE: return race[obj];
        case STAT_BEAUTY: return beauty[obj];
"""
code += section("game/stat.c", "case STAT_REACTION_MODIFIER:", "case STAT_MAX_FOLLOWERS:")
code += r"""
    }
    return value;
}
"""
code += section("game/effect.c", "typedef enum EffectOperator", "static void effect_parse")
code += r"""
enum { EFFECT_CAUSE_RACE, EFFECT_CAUSE_BACKGROUND, EFFECT_CAUSE_CLASS, EFFECT_CAUSE_GENDER,
       EFFECT_SPECIAL_REACTION, EFFECT_LIST_CAPACITY=7 };
static Effect effect_special_effects[EFFECT_LIST_CAPACITY];
static void equip(int actor, int bonus) {
    effect_special_effects[actor]=(Effect){1,{EFFECT_SPECIAL_REACTION},{bonus},{EFFECT_OPERATOR_ADD}};
}
#define obj_type_is_critter(t) ((t)==OBJ_TYPE_PC || (t)==OBJ_TYPE_NPC)
#define obj_arrayfield_length_get(o,k) effect_special_effects[o].count
#define obj_arrayfield_uint32_get(o,k,i) (o)
"""
for name in ("effect_bounded", "effect_adjust_func", "effect_adjust_reaction"):
    code += function("game/effect.c", name)
code += section("game/dialog.c", "static int64_t dialog_speaker;", "typedef enum GeneratedDialog")
code += function("ui/tb_ui.c", "sub_57CC70")
code += section("game/reaction.c", "static int dword_5B684C", "// 0x4C0BD0")
code += function("game/reaction.c", "sub_4C1500")
code += function("game/reaction.c", "sub_4C0D00")
code += section("game/reaction.c", "int reaction_get(", "// 0x4C0D00")
code += r"""
enum { OBJ_TYPE_GOLD=9, OBJ_F_NPC_RETAIL_PRICE_MULTIPLIER };
#define player_is_pc_obj(o) ((o)==HERO || (o)==REMOTE)
#define item_gold_get(o) 0
#define item_worth(o) 100
#define item_check_sell(i,s,b) true
#define item_check_buy(i,s,b) true
#define object_hp_current(i) 10
#define object_hp_max(i) 10
#define basic_skill_effectiveness(o,k,i) ((o)==SECOND ? 20 : 0)
static int changed_pc, delta;
#define reaction_adj(n,p,d) (changed_pc=(p),delta=(d))
"""
code += section("game/reaction.h", "typedef enum Reaction", "bool reaction_init(")
code += function("game/reaction.c", "reaction_translate")
code += function("game/reaction.c", "reaction_barter")
code += function("game/reaction.c", "sub_4C1150")
code += function("game/reaction.c", "sub_4C11D0")
code += function("game/item.c", "item_cost")
code += r"""
static bool meets_threshold(int value) {
    struct { int npc_obj, pc_obj; } state={MERCHANT,HERO}, *a1=&state;
    enum {DIALOG_COND_RE};
    switch (DIALOG_COND_RE) {
"""
code += section("game/dialog.c", "case DIALOG_COND_RE:", "case DIALOG_COND_GOLD:")
code += r"""
    }
    return true;
}
static int failures;
#define CHECK(expr) do { if (!(expr)) {fprintf(stderr,"Failed %s\n",#expr); failures++;} } while (0)
int main(void) {
    for (int i=1;i<=SECOND;i++) beauty[i]=10;
    equip(HERO,8);
    equip(MERCHANT,99);
    beauty[HERO]=11;
    CHECK(reaction_get(MERCHANT,HERO)==50);
    selected=COMPANION;
    CHECK(reaction_preview(MERCHANT,HERO)==39);
    CHECK(reaction_get(MERCHANT,HERO)==50);
    sub_57CC70(COMPANION,MERCHANT);
    CHECK(last_pc==HERO);
    CHECK(dialog_speaker_get(HERO)==COMPANION);
    CHECK(reaction_get(MERCHANT,HERO)==39);
    equip(COMPANION,9);
    CHECK(reaction_get(MERCHANT,HERO)==48);
    beauty[COMPANION]=12;
    CHECK(reaction_get(MERCHANT,HERO)==55);
    race[COMPANION]=RACE_ELF;
    CHECK(reaction_get(MERCHANT,HERO)==60);
    aloof=1;
    CHECK(reaction_get(MERCHANT,HERO)==48);
    aloof=0; monstrous=1;
    CHECK(reaction_get(MERCHANT,HERO)==48);
    monstrous=0;
    CHECK(reaction_preview(MERCHANT,COMPANION)==60);
    CHECK(reaction_preview(MERCHANT,REMOTE)==10);
    CHECK(meets_threshold(60) && !meets_threshold(61));
    CHECK(sub_4C1150(MERCHANT,HERO,100)==96);
    CHECK(sub_4C1150(MERCHANT,COMPANION,100)==96);
    CHECK(reaction_get(OTHER,HERO)==50);
    CHECK(reaction_get(MERCHANT,REMOTE)==10);
    CHECK(sub_4C0CE0(MERCHANT,HERO)==50);
    hostile=1;
    CHECK(reaction_get(MERCHANT,HERO)==0);
    hostile=0;
    controlled=1;
    beauty[COMPANION]=6;
    CHECK(reaction_get(MERCHANT,HERO)==50);
    beauty[COMPANION]=12;
    controlled=0;
    race[COMPANION]=RACE_DARK_ELF;
    CHECK(reaction_get(MERCHANT,HERO)==60);
    valid=0;
    CHECK(reaction_get(MERCHANT,HERO)==50);
    valid=1; active=0;
    CHECK(reaction_get(MERCHANT,HERO)==50);
    active=1; member=0;
    CHECK(reaction_get(MERCHANT,HERO)==50);
    member=1; selected=SECOND; equip(SECOND,3);
    sub_57CC70(SECOND,MERCHANT);
    CHECK(reaction_get(MERCHANT,HERO)==42);
    dialog_open=0;
    sub_57CC70(SECOND,MERCHANT);
    CHECK(reaction_get(MERCHANT,HERO)==50);
    CHECK(dialog_speaker_get(HERO)==HERO);
    CHECK(reaction_preview(MERCHANT,HERO)==42);
    // The trade window can outlive the dialogue and passes its own buyer.
    CHECK(sub_4C1150(MERCHANT,SECOND,100)==116);
    CHECK(sub_4C1150(MERCHANT,HERO,100)==100);
    CHECK(item_cost(0,MERCHANT,SECOND,false)==116);
    CHECK(item_cost(0,SECOND,MERCHANT,false)==60);
    equip(SECOND,70);
    sub_4C11D0(MERCHANT,SECOND,80);
    CHECK(changed_pc==HERO && delta==2);
    changed_pc=0;
    selected=COMPANION;
    sub_4C11D0(MERCHANT,COMPANION,80);
    CHECK(!changed_pc);
    selected=0;
    CHECK(reaction_preview(MERCHANT,HERO)==50);
    return failures!=0;
}
"""
with tempfile.TemporaryDirectory() as work:
    exe = Path(work) / "reaction"
    cc = shlex.split(os.environ.get("CC", "cc"))
    subprocess.run([*cc, "-std=c17", "-Wall", "-Wextra", "-Wno-unused-parameter",
                    "-x", "c", "-", "-o", str(exe)], input=code, text=True, check=True)
    subprocess.run([str(exe)], check=True)
