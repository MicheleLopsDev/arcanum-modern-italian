"""Resolve rear melee attacks with fixed weapon damage and awareness."""
import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile

game = Path(__file__).resolve().parents[1] / "source/src/game"


def function(file, name):
    text = (game / file).read_text()
    match = re.search(rf"^(?:static )?(?:void|bool) {name}\([^;]+?\)\n\{{.*?^\}}", text, re.M | re.S)
    assert match, name
    return match.group()


code = r"""
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

enum { OBJ_HANDLE_NULL, ACTOR, VICTIM, WEAPON };
enum { OBJ_F_TYPE, OBJ_F_LOCATION, OBJ_F_CURRENT_AID, OBJ_F_ITEM_USE_AID_FRAGMENT,
       OBJ_F_CRITTER_FLAGS, OBJ_F_CRITTER_FLAGS2, OBJ_F_SPELL_FLAGS };
enum { BASIC_SKILL_MELEE, BASIC_SKILL_BACKSTAB, BASIC_SKILL_THROWING };
enum { TRAINING_NONE, TRAINING_APPRENTICE, TRAINING_EXPERT };
enum { TIG_ART_WEAPON_TYPE_DAGGER, TIG_ART_WEAPON_TYPE_SWORD, TIG_ART_WEAPON_TYPE_AXE,
       TIG_ART_WEAPON_TYPE_TWO_HANDED_SWORD, CLUB };
enum { CF_RANGED = 512, LOUDNESS_SILENT = 0, OCF_UNDEAD = 1, OCF_MECHANICAL = 2,
       OCF_FATIGUE_LIMITING = 4, OCF2_FATIGUE_DRAINING = 8, OSF_STONED = 1,
       OSF_BODY_OF_EARTH = 2, OSF_BODY_OF_FIRE = 4, OSF_BODY_OF_WATER = 8, OSF_HARDENED_HANDS = 16 };
typedef enum { DAMAGE_TYPE_NORMAL, DAMAGE_TYPE_POISON, DAMAGE_TYPE_ELECTRICAL,
               DAMAGE_TYPE_FIRE, DAMAGE_TYPE_FATIGUE, DAMAGE_TYPE_COUNT } DamageType;
typedef struct {
    int64_t attacker_obj, target_obj, weapon_obj, target_loc, field_28, field_30;
    int flags, skill, hit_loc, dam_flags, total_dam, dam[DAMAGE_TYPE_COUNT];
} CombatContext;
static int tier, effective, subtype, direction = 4, weapon = WEAPON, unheard;
static int obj_field_int32_get(int64_t obj, int field)
{
    if (field == OBJ_F_TYPE) return (int)obj;
    if (field == OBJ_F_ITEM_USE_AID_FRAGMENT) { assert(obj == WEAPON); return subtype; }
    return 0;
}
#define obj_field_int64_get(o,f) (o)
#define obj_type_is_critter(o) ((o)==ACTOR || (o)==VICTIM)
#define object_rot(a,b) (assert((a)==VICTIM && (b)==ACTOR), direction)
#define location_rot(a,b) object_rot(a,b)
#define position(obj) (obj)
#define tig_art_id_rotation_get(id) (id)
#define tig_art_item_id_subtype_get(id) (id)
#define basic_skill_training_get(a,s) (assert((a)==ACTOR && (s)==BASIC_SKILL_BACKSTAB), tier)
#define basic_skill_level(a,s) (assert((a)==ACTOR && (s)==BASIC_SKILL_BACKSTAB), effective)
#define combat_critter_weapon(obj) (weapon)
#define item_weapon_skill(obj) BASIC_SKILL_MELEE
#define item_weapon_range(obj,actor) 1
#define ai_can_see(t,a) 1000
#define ai_can_hear(t,a,l) (unheard)
#define item_weapon_damage(w,a,t,s,f,lo,hi) (*(lo)=*(hi)=(t)==DAMAGE_TYPE_NORMAL ? 3 : 0)
static char diagnostic[96];
static void combat_diagnostic_event(const char* event, const CombatContext* c,
    const char* detail, const void* before_a, const void* before_t)
{
    assert(!strcmp(event, "backstab") && c->attacker_obj == ACTOR && c->target_obj == VICTIM);
    assert(c->dam[DAMAGE_TYPE_NORMAL] == 3 + effective * (unheard ? 5 : 1));
    assert(!before_a && !before_t);
    snprintf(diagnostic, sizeof(diagnostic), "%s", detail);
}
#define random_between(lo,hi) ((lo) + ((hi)-(lo))/2)
"""
code += "\n".join([function("critter.c", "critter_is_facing_to"),
                   function("critter.c", "critter_can_backstab_with"),
                   function("critter.c", "critter_can_backstab"),
                   function("modern_combat_ai.c", "backstab_at"),
                   function("combat.c", "sub_4B2210"),
                   function("combat.c", "combat_calc_dmg")])
code += r"""
static void check(int bonus)
{
    CombatContext combat = {0};
    diagnostic[0] = 0;
    sub_4B2210(ACTOR, VICTIM, &combat);
    combat_calc_dmg(&combat);
    assert(combat.dam[DAMAGE_TYPE_NORMAL] == 3 + bonus);
    char expected[96] = {0};
    if (bonus) snprintf(expected, sizeof(expected), "level=%d training=%d bonus=%d", effective, tier, bonus);
    assert(!strcmp(diagnostic, expected));
    assert(backstab_at(ACTOR, VICTIM, ACTOR, weapon) == (bonus != 0));
    for (int i = 1; i < DAMAGE_TYPE_COUNT; i++) assert(!combat.dam[i]);
}

int main(void)
{
    check(0);
    effective = 6;
    check(6);
    effective = 8;
    for (direction = 0; direction < 8; direction++)
        check(direction >= 3 && direction <= 5 ? 8 : 0);
    direction = 4;
    unheard = 1000;
    check(40);
    unheard = 0;
    weapon = OBJ_HANDLE_NULL;
    check(0);
    weapon = WEAPON;
    tier = TRAINING_APPRENTICE;
    check(8);
    subtype = TIG_ART_WEAPON_TYPE_SWORD;
    check(0);
    tier = TRAINING_EXPERT;
    for (; subtype < CLUB; subtype++) check(8);
    check(0);
}
"""
with tempfile.TemporaryDirectory() as directory:
    path = Path(directory)
    (path / "test.c").write_text(code)
    subprocess.run([*shlex.split(os.environ.get("CC", "cc")), "-std=c11", "-Wall", "-Wextra",
                    "-Werror", str(path / "test.c"), "-o", str(path / "test")], check=True)
    subprocess.run([str(path / "test")], check=True)
print("Backstab damage, rear arc, awareness and weapon training OK")
