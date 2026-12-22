"""Check Dodge against the original Arcanum 1.0.7.4 skill calculation (#94)."""
import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile

game = Path(__file__).resolve().parents[1] / "source/src/game"
header = (game / "skill.h").read_text()
source = (game / "skill.c").read_text()


def function(name):
    match = re.search(rf"^int {name}\([^;]+?\)\n\{{.*?^\}}", source, re.M | re.S)
    assert match, name
    return match.group()


def table(name):
    match = re.search(rf"^static (?:unsigned )?int {name}\[.*?^\}};", source, re.M | re.S)
    assert match, name
    return match.group()


code = r"""
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

enum { PC = 1, NPC };
enum { STAT_DEXTERITY, STAT_PERCEPTION, STAT_INTELLIGENCE, STAT_WILLPOWER, STAT_CHARISMA };
enum { GAME_DIFFICULTY_EASY, GAME_DIFFICULTY_NORMAL, GAME_DIFFICULTY_HARD };
static int points, bonus, dexterity = 18, difficulty = GAME_DIFFICULTY_NORMAL;
static bool brilliant;

#define obj_field_int32_get(obj, field) (obj)
#define obj_type_is_critter(obj) ((obj) == PC || (obj) == NPC)
#define obj_arrayfield_int32_get(obj, field, bs) points
#define critter_is_monstrous(obj) false
#define effect_adjust_basic_skill_level(obj, bs, level) ((level) + bonus)
#define stat_level_get(obj, stat) ((stat) == STAT_DEXTERITY ? dexterity : 18)
#define stat_is_extraordinary(obj, stat) ((stat) == STAT_INTELLIGENCE && brilliant)
#define player_get_local_pc_obj() PC
#define gamelib_game_difficulty_get() difficulty
#define basic_skill_vs(obj, bs, target) ((void)(target), abort(), 0)
"""
code += header[header.index("typedef enum BasicSkill"):header.index("typedef enum Training")]
code += source[source.index("#define SKILL_CHECK_HIT_LOC"):source.index("static unsigned int skill_flags")]
code += "\n".join(table(name) for name in ("skill_flags", "basic_skill_stats", "max_skill_level_tbl"))
code += "\n" + "\n".join(function(name) for name in (
    "basic_skill_points_get", "basic_skill_base", "basic_skill_stat",
    "max_skill_for_stat_level", "basic_skill_level", "basic_skill_effectiveness",
))
code += r"""
static void check_dodge(int actor, int expected)
{
    int actual = basic_skill_effectiveness(actor, BASIC_SKILL_DODGE, 0);
    if (actual != expected) {
        fprintf(stderr, "Dodge actor=%d points=%d DX=%d bonus=%d difficulty=%d expected=%d got=%d\n",
            actor, points, dexterity, bonus, difficulty, expected, actual);
        exit(1);
    }
}

int main(void)
{
    // Original 1.0.7.4: base points shifted at 0x4C5E9A, effective level doubled at 0x4C6333.
    const int vanilla[] = { 0, 8, 16, 24, 32, 40 };
    for (points = 0; points <= 5; points++) {
        check_dodge(PC, vanilla[points]);
        check_dodge(NPC, vanilla[points]);
    }

    points = 2;
    dexterity = 8; // Dexterity caps the effective level at 7.
    check_dodge(PC, 14);
    check_dodge(NPC, 14);
    dexterity = 18;
    bonus = -1;
    check_dodge(PC, 14);
    bonus = 0;

    points = 5;
    difficulty = GAME_DIFFICULTY_EASY;
    check_dodge(PC, 60);
    check_dodge(NPC, 40);
    difficulty = GAME_DIFFICULTY_HARD;
    check_dodge(PC, 30);
    check_dodge(NPC, 40);
    difficulty = GAME_DIFFICULTY_NORMAL;
    brilliant = true;
    check_dodge(PC, 50);

    // Healing still uses its own multiplier and the shared 95% ceiling.
    brilliant = false;
    assert(basic_skill_effectiveness(PC, BASIC_SKILL_HEAL, 0) == 95);
    points = 1;
    assert(basic_skill_effectiveness(PC, BASIC_SKILL_HEAL, 0) == 20);
    assert(basic_skill_effectiveness(PC, BASIC_SKILL_MELEE, 0) == 45);
}
"""
with tempfile.TemporaryDirectory() as directory:
    path = Path(directory)
    (path / "test.c").write_text(code)
    subprocess.run([*shlex.split(os.environ.get("CC", "cc")), "-std=c11", "-Wall", "-Wextra",
                    "-Werror", str(path / "test.c"), "-o", str(path / "test")], check=True)
    subprocess.run([str(path / "test")], check=True)
print("Dodge progression, effective levels and modifiers OK")
