#ifndef ARCANUM_GAME_MODERN_PROGRESSION_H_
#define ARCANUM_GAME_MODERN_PROGRESSION_H_

#include <stdbool.h>
#include <stdint.h>

typedef struct ProgressionRules {
    int cap; /* Zero uses the complete installed XP curve. */
    int rate;
} ProgressionRules;

ProgressionRules modern_progression_rules(bool defaults);
void modern_progression_set_rules(ProgressionRules rules, bool defaults);
int modern_progression_limit(void);
int modern_progression_gain(int amount);
int modern_progression_total(int64_t member, int xp, int gain);
void modern_progression_reset(void);
void modern_progression_tick(void);
bool modern_progression_save(void);
typedef enum ModernProgressionLoadResult {
    MODERN_PROGRESSION_LOAD_FAILED = 0,
    MODERN_PROGRESSION_LOAD_OK,
    MODERN_PROGRESSION_LOAD_RECOVERED_RULES,
} ModernProgressionLoadResult;
ModernProgressionLoadResult modern_progression_load(void);
void modern_combat_xp_add(int64_t actor, int amount);
bool modern_combat_xp_sharing(void);
void modern_encounter_started(void);
void modern_encounter_travel(bool moving);
void modern_encounter_advance(unsigned milliseconds);
unsigned modern_encounter_grace_remaining(void);

#endif
