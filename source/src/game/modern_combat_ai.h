#ifndef ARCANUM_GAME_MODERN_COMBAT_AI_H_
#define ARCANUM_GAME_MODERN_COMBAT_AI_H_

#include "game/context.h"

typedef struct AiActorProfile {
    int64_t actor, focus;
    int sound, distance, defense, healing;
    bool ally, locked, detached;
} AiActorProfile;

void expert_ai_reset(void);
int ai_healing_weight(int64_t actor, int64_t target, int spell);
void ai_healing_resisted(int64_t actor, int64_t target, int spell);
int64_t ai_party_healing_supply(int64_t actor, int64_t target, bool* bandage);
bool ai_healing_item_allowed(int64_t actor, int64_t item);
bool expert_ai_realtime_ready(int64_t actor);
bool expert_ai_throw_safe(int64_t actor, int64_t item, int64_t loc);
bool expert_ai_in_party(int64_t obj);
void expert_ai_act(const AiActorProfile* profile);
bool expert_ai_protects(int64_t actor, int64_t other);
bool expert_ai_hostile(int64_t actor, int64_t other);
int expert_ai_line(int64_t actor, int64_t from, int64_t to, int64_t* blocker);
void expert_ai_observe(int64_t attacker, int64_t target, int damage, int type);
#endif
