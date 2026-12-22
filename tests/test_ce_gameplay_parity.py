#!/usr/bin/env python3
"""Run gameplay decisions from the engine against Arcanum 1.0.7.4 boundary cases."""
import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1] / 'source/src'


def function(file, name):
    text = (root / file).read_text()
    match = re.search(rf'^(?:int|bool|void|AutoLevelError) {name}\([^;]+?\)\n\{{.*?^\}}', text, re.S | re.M)
    if not match:
        raise ValueError(f'Missing function {name}')
    return match.group()


code = r"""
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define SDL_min(a,b) ((a)<(b)?(a):(b))
#define SDL_max(a,b) ((a)>(b)?(a):(b))
#define gamelib_game_difficulty_get() GAME_DIFFICULTY_HARD
enum { GAME_DIFFICULTY_EASY, GAME_DIFFICULTY_NORMAL, GAME_DIFFICULTY_HARD };
#define effect_adjust_xp_gain(obj,x) (x)
#define modern_progression_gain(x) (x)
#define stat_level_get(obj,stat) (obj)
#define OBJ_HANDLE_NULL 0
enum {OBJ_F_TYPE,OBJ_F_ITEM_WEIGHT,OBJ_F_ITEM_MAGIC_WEIGHT_ADJ,OBJ_TYPE_GOLD=9,OBJ_TYPE_PC,OBJ_TYPE_NPC,RACE_DWARF=20};
#define obj_field_int32_get(obj,field) ((field)==OBJ_F_TYPE?OBJ_TYPE_PC:((field)==OBJ_F_ITEM_WEIGHT?5:3))
#define sub_462410(obj,field) (*(field)=2,0)
#define item_adjust_magic(item,owner,adj) (adj)
typedef struct { int num; struct { unsigned counters; } hdr; } Script;
static Script script = {1, {0x0201}};
#define obj_arrayfield_script_get(obj,field,index,p) (*(p)=script)
#define obj_arrayfield_script_set(obj,field,index,p) (script=*(p))
static struct { int cost; } magictech_spells[80];
static bool magictech_cheat_mode;
static int charged;
#define MT_80 80
#define spell_mastery_get(obj) 0
#define COLLEGE_FROM_SPELL(id) 0
#define sub_450420(obj,cost,flag,spell) (charged=(cost),true)
"""
for file, name in [('critter','critter_adjust_xp_gain'), ('ai','ai_is_stronger'),
                   ('item','item_weight'), ('script','script_local_counter_get'),
                   ('script','script_local_counter_set'), ('magictech','sub_4507D0')]:
    code += '\n' + function('game/'+file+'.c', name)

# Keep the real condition branches and supply only the state they read.
dialog = function('game/dialog.c', 'sub_4150D0')
code += r"""
enum {DIALOG_COND_GOLD, DIALOG_COND_FO, DIALOG_COND_LE};
typedef struct Node { int obj; struct Node* next; } ObjectNode;
typedef struct { ObjectNode* head; } ObjectList;
#define item_gold_get(obj) (obj)
#define object_list_followers(obj,p) ((p)->head=NULL)
#define object_list_destroy(p) ((void)0)
#define critter_leader_get(obj) (obj)
#define dialog_speaker_get(obj) (obj)
static bool check_dialog(int condition,int value,int pc,int leader){
    struct { int pc_obj, npc_obj; } state={pc,leader}, *a1=&state;
    ObjectList followers;
    ObjectNode *node;
    int64_t gold;
    switch(condition){
"""
for key in ('GOLD', 'FO', 'LE'):
    start = dialog.index('case DIALOG_COND_'+key+':')
    code += dialog[start:dialog.index('case DIALOG_COND_',start+6)]
code += """
    }
    return true;
}
"""

# A missing gold stack does not debit the sender in item_gold_transfer.
action = function('game/dialog.c', 'sub_415BA0')
code += r"""
#undef item_gold_get
#undef object_list_followers
enum { DIALOG_ACTION_GOLD };
static ObjectNode payers[] = {{1, &payers[1]}, {2, NULL}};
static int gold_by_actor[] = {0, 100, 100, 0, 0};
#define object_list_followers(obj,p) ((p)->head=payers)
#define item_gold_get(obj) gold_by_actor[obj]
#define item_gold_obj(obj) (gold_by_actor[obj] ? (obj) : 0)
#define tig_net_is_active() false
#define tig_net_is_host() true
#define object_script_execute(...) ((void)0)
#define object_destroy(obj) (gold_by_actor[obj]=0)
#undef obj_field_int32_get
#define obj_field_int32_get(obj,field) gold_by_actor[obj]
#define obj_field_int32_set(obj,field,n) (gold_by_actor[obj]=(n))
#define obj_field_int64_get(obj,field) 0
#define item_gold_create(qty,loc) ((void)(loc),(qty))
#define item_transfer(qty,obj) (gold_by_actor[obj]=(qty))
#define sub_4605D0() ((void)0)
"""
code += function('game/item.c', 'item_gold_transfer')
code += r"""
#undef object_script_execute
static void purchase(int value) {
    struct {int pc_obj, npc_obj;} state={4,3}, *a1=&state;
    ObjectList followers;
    ObjectNode* node;
    switch (DIALOG_ACTION_GOLD) {
"""
code += action[action.index('case DIALOG_ACTION_GOLD:'):action.index('case DIALOG_ACTION_RE:')]
code += """
    }
}
"""

# One table (54 built-in tables minus 53), three keys and a level cap.
wmap = (root/'ui/wmap_rnd.c').read_text()
for name in ['WmapRndEncounterTableEntry', 'WmapRndEncounterTable']:
    code += wmap[wmap.index('typedef struct '+name+' {'):wmap.index('} '+name+';')+len(name)+3]+'\n'
code += r"""
typedef struct {int num; char *str;} MesFileEntry;
static bool wmap_rnd_disabled, wmap_rnd_initialized;
static WmapRndEncounterTable *wmap_rnd_encounter_tables;
static int wmap_rnd_num_encounter_tables;
static int player_level;
#define player_get_local_pc_obj() player_level
#define script_global_flag_get(n) false
#define mes_load(...) true
#define mes_unload(...) ((void)0)
#define mes_get_msg(f,p) ((p)->str=((p)->num==49999?"-53":"MaxLevel: 10"))
#define mes_search(f,p) ((p)->num>=50000 && (p)->num<=50002)
#define wmap_rnd_mes_count_entries(f,n,p) (*(p)=3,true)
#define wmap_rnd_encounter_chart_parse(...) true
#define wmap_rnd_encounter_chart_exit(...) ((void)0)
#define wmap_rnd_encounter_table_clear() abort()
#define wmap_rnd_encounter_chart_clear() abort()
#define wmap_rnd_parse_critters(...) true
#define MALLOC malloc
#define tig_debug_printf(...) ((void)0)
#define tig_debug_println(...) ((void)0)
#define tig_str_parse_set_separator(...) ((void)0)
#define tig_str_parse_value(...) ((void)0)
static bool tig_str_parse_named_value(char **s,const char *label,int *value){
    if(strncmp(*s,label,strlen(label))) return false;
    *value=atoi(*s+strlen(label));
    *s += strlen(*s);
    return true;
}
"""
for name in ['wmap_rnd_encounter_table_init','wmap_rnd_encounter_table_entry_init','wmap_rnd_mod_load','wmap_rnd_encounter_entry_check']:
    code += '\n'+function('ui/wmap_rnd.c',name)
code += r"""
#define object_list_all_followers(obj,p) ((p)->head=party)
static ObjectNode party[2] = {{5, &party[1]}, {7, NULL}};
"""
code += '\n' + function('game/ai.c', 'ai_calc_party_size_and_level_internal')
code += r"""
#undef stat_level_get
typedef enum {AUTO_LEVEL_OK, AUTO_LEVEL_INSUFFIICIENT_POINTS, AUTO_LEVEL_UPDATE_FAILED} AutoLevelError;
enum {STRENGTH, STAT_UNSPENT_POINTS};
static int base[2] = {8, 2};
#define stat_base_get(obj,stat) base[stat]
#define stat_level_get(obj,stat) (base[stat]+2)
#define stat_cost(value) 1
#define stat_base_set(obj,stat,value) (base[stat]=(value))
#define record_attribute_change(...) ((void)0)
"""
code += '\n' + function('game/level.c', 'auto_level_stat')
code += r"""
#undef obj_field_int32_get
#define obj_field_int32_get(obj,field) ((obj)==1 ? OBJ_TYPE_PC : OBJ_TYPE_NPC)
#define ai_shitlist_has(npc,pc) false
#define sub_4C1500(npc,pc,flags) 50
#define sub_4C1290(npc,pc) 0
#define reputation_reaction_adj(pc,npc) 0
#define effect_adjust_reaction(obj,value) ((value)+((obj)==1 ? 10 : 0))
#define sub_459040(obj,flag,p) (*(p)=0,false)
"""
code += '\n' + function('game/reaction.c', 'sub_4C0D00')
code += r"""
#undef obj_field_int32_get
#include <limits.h>
static int weapons[2]={1,2};
static int equipped;
typedef int DamageType;
enum { ITEM_INV_LOC_WEAPON, ITEM_CANNOT_OK, BASIC_SKILL_MELEE, DAMAGE_TYPE_COUNT=5 };
#define obj_field_int32_get(obj,key) 2
#define item_wield_get(actor,slot) 0
#define sub_464D20(obj,slot,actor) ITEM_CANNOT_OK
#define sub_464C50(actor,slot) (equipped=0)
#define item_worth(obj) 0
#define object_dist(a,b) 5
#define obj_arrayfield_handle_get(obj,key,i) weapons[i]
#define item_weapon_ammo_type(obj) 10000
#define item_ammo_quantity_get(actor,type) 10
#define item_weapon_skill(obj) BASIC_SKILL_MELEE
#define IS_TECH_SKILL(skill) false
#define GET_TECH_SKILL(skill) (skill)
#define GET_BASIC_SKILL(skill) (skill)
#define tech_skill_level(actor,skill) (skill)
#define basic_skill_level(actor,skill) (skill)
#define tech_skill_effectiveness(actor,skill,target) 100
#define basic_skill_effectiveness(actor,skill,target) (100+0*(skill))
#define item_weapon_range(item,actor) 6
#define IS_WEAR_INV_LOC(slot) false
#define item_wield_set(item,slot) (equipped=(item))
static void item_weapon_damage(int item,int actor,int type,int skill,bool critical,int* low,int* high) {
    *low = *high = type==0 ? (item==1 ? 12 : 5) : 0;
}
"""
code += '\n' + function('game/item.c', 'item_wield_best')
code += r"""
#undef obj_field_int32_get
#define obj_field_int32_get(obj,field) ((obj)==1 ? OBJ_TYPE_PC : OBJ_TYPE_NPC)
enum {ITEM_CANNOT_NO_ROOM=10, ITEM_CANNOT_NOT_DROPPABLE};
static int holder=1, removal_error, shown_error, insert_checks;
#define item_parent(item,out) (*(out)=holder,true)
#define item_transfer_ex(...) false
#define object_script_execute(...) true
#define item_check_remove(item) removal_error
#define item_error_msg(actor,rc) (shown_error=(rc))
#define item_check_insert(item,actor,out) (++insert_checks,*(out)=1,ITEM_CANNOT_OK)
#define item_remove(item) (holder=0)
#define item_inventory_slots_get(actor,slots) ((slots)[0]=0)
#define item_inventory_slots_has_room_for(item,actor,loc,slots) ((slots)[0]==0)
#define item_insert(item,actor,loc) (holder=(actor))
#define item_cancel_decay(item) ((void)0)
#define item_decay(...) ((void)0)
"""
code += '\n' + function('game/item.c', 'sub_461CA0')
code += r"""
static int failures;
static void check(const char *test, int actual, int expected) {
    if (actual != expected) {
        fprintf(stderr, "%s got %d, expected %d\n", test, actual, expected);
        failures++;
    }
}
int main(void){
    wmap_rnd_mod_load();
    WmapRndEncounterTableEntry *e=wmap_rnd_encounter_tables[0].entries;
    check("first key", e[0].message_num, 50000);
    check("second key", e[1].message_num, 50001);
    check("third key", e[2].message_num, 50002);
    player_level = 10;
    check("at level cap", wmap_rnd_encounter_entry_check(e), 1);
    player_level++;
    check("above level cap", wmap_rnd_encounter_entry_check(e), 0);
    free(e);
    free(wmap_rnd_encounter_tables);
    check("gold boundary", check_dialog(DIALOG_COND_GOLD, -99, 99, 0), 1);
    check("too much gold", check_dialog(DIALOG_COND_GOLD, -99, 100, 0), 0);
    check("too little gold", check_dialog(DIALOG_COND_GOLD, 100, 99, 0), 0);
    check("level 18, le18", check_dialog(DIALOG_COND_LE, 18, 18, 0), 1);
    check("level 18, le-17", check_dialog(DIALOG_COND_LE, -17, 18, 0), 0);
    for (int follows = 0; follows <= 1; follows++) {
        check("fo 1", check_dialog(DIALOG_COND_FO, 1, 1, follows), follows);
        check("fo 0", check_dialog(DIALOG_COND_FO, 0, 1, follows), !follows);
    }
    purchase(-60);
    check("first payer", gold_by_actor[1], 40);
    check("second payer", gold_by_actor[2], 100);
    check("payment received once", gold_by_actor[3], 60);
    gold_by_actor[4] = 20;
    gold_by_actor[1] = 15;
    purchase(-60);
    check("hero contribution", gold_by_actor[4], 0);
    check("first follower contribution", gold_by_actor[1], 0);
    check("last follower covers remainder", gold_by_actor[2], 75);
    check("split payment received once", gold_by_actor[3], 120);
    purchase(-76);
    check("insufficient funds stay in the party", gold_by_actor[2], 75);
    check("no partial payment", gold_by_actor[3], 120);
    purchase(10);
    check("script reward still goes to hero", gold_by_actor[4], 10);
    removal_error = ITEM_CANNOT_NOT_DROPPABLE;
    check("blocked transfer", sub_461CA0(3, 2, -1), false);
    check("reason shown to owner", shown_error, removal_error);
    check("original holder", holder, 1);
    check("no insertion attempted", insert_checks, 0);
    removal_error = ITEM_CANNOT_OK;
    check("ordinary transfer", sub_461CA0(3, 2, -1), true);
    check("new holder", holder, 2);
    check("hard XP", critter_adjust_xp_gain(1, 100), 75);
    check("hard XP truncation", critter_adjust_xp_gain(1, 7), 6);
    check("auto level", auto_level_stat(1, STRENGTH, 10), AUTO_LEVEL_OK);
    check("base stat with bonus", base[STRENGTH], 10);
    check("remaining points", base[STAT_UNSPENT_POINTS], 0);
    int count, level;
    ai_calc_party_size_and_level_internal(20, &count, &level);
    check("party size", count, 3);
    check("party levels", level, 32);
    check("under 20", ai_is_stronger(10, 19), 0);
    check("difference 10", ai_is_stronger(9, 19), 1);
    check("at 20", ai_is_stronger(15, 20), 1);
    check("under 40", ai_is_stronger(35, 39), 0);
    check("at 40", ai_is_stronger(40, 40), 1);
    check("stack weight", item_weight(1, 0), 3);
    check("low byte", script_local_counter_get(1, 0, 0), 1);
    script_local_counter_set(1, 0, 0, 0x103);
    check("adjacent byte", script_local_counter_get(1, 0, 1), 2);
    script_local_counter_set(1, 0, 3, -1);
    check("high byte", script_local_counter_get(1, 0, 3), 255);
    const int expected[] = {0, 1, 1, 2, 2, 3, 3, 4};
    for (int cost = 0; cost < 8; cost++) {
        magictech_spells[0].cost = cost;
        sub_4507D0(1, 0);
        check("mastery charge", charged, expected[cost]);
    }
    check("reaction bonus on PC", sub_4C0D00(2, 1, 1, 0), 60);
    item_wield_best(10, ITEM_INV_LOC_WEAPON, 0);
    check("physical damage score", equipped, 1);
    item_wield_best(10, ITEM_INV_LOC_WEAPON, 11);
    check("best weapon first", equipped, 1);
    weapons[0]=2;
    weapons[1]=1;
    item_wield_best(10, ITEM_INV_LOC_WEAPON, 11);
    check("best weapon last", equipped, 1);
    return failures ? 1 : 0;
}
"""
with tempfile.TemporaryDirectory() as work:
    c = Path(work) / 'probe.c'
    exe = Path(work) / 'probe'
    c.write_text(code)
    cc = shlex.split(os.environ.get('CC', 'cc'))
    subprocess.run([*cc, '-std=c11', '-Wall', str(c), '-o', str(exe)], check=True)
    subprocess.run([str(exe)], check=True)
