/* Pure, bounded turn search. Values are in expected hit point equivalents.
 * The engine adapter provides legal actions and an approximate health budget
 * per visible enemy. No object access, scripts, RNG or animation callbacks. */
#ifndef ARCANUM_GAME_MODERN_AI_PLANNER_H_
#define ARCANUM_GAME_MODERN_AI_PLANNER_H_
#include <stdbool.h>
#include <stdint.h>
#include <string.h>

enum { AI_TILES = 24, AI_CHOICES = 12, AI_BEAM = 6, AI_TARGETS = 32, AI_DEPTH = 4 };

/* Preserve the native 38% risk threshold and the critical health exception.
 * The native roll is strictly less than resistance. Even at 100 resistance
 * the one lucky roll is too unlikely to justify an automatic cast. */
enum { AI_HEAL_RISK = 38, AI_HEAL_CRITICAL = 30 };
static int ai_magic_heal_weight(int resistance, int hp_percent, bool resisted)
{
    if (resistance >= 100 || resisted) return 0;
    if (resistance >= AI_HEAL_RISK && hp_percent > AI_HEAL_CRITICAL) return 0;
    return resistance > 1 ? 101 - resistance : 100;
}

typedef enum AiMoveKind {
    AI_PASS, AI_MOVE, AI_HIT, AI_CAST, AI_USE, AI_THROW, AI_SKILL, AI_PICK, AI_TURN
} AiMoveKind;

typedef struct AiAction {
    AiMoveKind kind;
    int64_t object, item, location;
    int target, cost, fatigue, damage, utility, detail, destination, shots;
    bool once;
} AiAction;

typedef struct AiOptions {
    AiAction actions[AI_CHOICES];
    int count;
} AiOptions;

typedef struct AiBattlefield {
    AiOptions options[AI_TILES];
    AiAction travel[AI_TILES];
    int positions, hp[AI_TARGETS], threat[AI_TARGETS], exposure[AI_TILES];
} AiBattlefield;

typedef struct AiPlan {
    AiAction first;
    int points, fatigue, position, utility, score;
    int harm[AI_TARGETS], attacks, evaluated;
    int64_t weapon;
    bool special;
} AiPlan;

static int ai_gain(AiAction a)
{
    return a.utility + a.damage - a.fatigue / 3;
}

static void ai_offer(AiOptions* list, AiAction a)
{
    if (a.cost <= 0 || a.target < 0 || a.target >= AI_TARGETS) return;
    int i = list->count;
    while (i > 0 && ai_gain(a) > ai_gain(list->actions[i-1])) i--;
    if (i == AI_CHOICES) return;
    if (list->count < AI_CHOICES) list->count++;
    for (int j = list->count-1; j > i; j--) list->actions[j] = list->actions[j-1];
    list->actions[i] = a;
}

static bool ai_extend(const AiBattlefield* field, AiPlan* next, AiAction a)
{
    if (a.cost <= 0 || a.cost > next->points || (a.fatigue > 0 && a.fatigue >= next->fatigue)) return false;
    if (a.once && next->special) return false;
    if (a.kind == AI_MOVE) {
        if (next->position || a.destination <= 0 || a.destination >= field->positions) return false;
        next->position = a.destination;
    }
    if (a.kind == AI_HIT) {
        if (next->attacks && next->weapon != a.item) return false;
        if (next->attacks >= a.shots) return false;
        next->weapon = a.item;
        next->attacks++;
    }
    int t = a.target;
    if (a.damage > 0) {
        int left = field->hp[t] - next->harm[t];
        if (left <= 0) return false;
        next->harm[t] += a.damage;
        if (left <= a.damage) {
            next->utility += field->threat[t] + 8;
            a.damage = left;
        }
    }
    if (a.once) next->special = true;
    if (!next->first.kind) next->first = a;
    next->points -= a.cost;
    next->fatigue -= a.fatigue;
    next->utility += ai_gain(a);
    next->score = next->utility - field->exposure[next->position];
    return true;
}

/* Real time has no AP or initiative. Compare an immediate action with a
 * short move and a discounted opportunity at its destination. Only the
 * first action is submitted, even for an intelligent actor. */
static AiPlan ai_realtime_search(const AiBattlefield* field, int fatigue, int depth)
{
    AiPlan best = { .score = -field->exposure[0] };
    int evaluated = 0;
    for (int tile = 0; tile < field->positions; tile++) {
        AiAction move = field->travel[tile];
        if (tile && (move.kind != AI_MOVE || (move.fatigue && move.fatigue >= fatigue))) continue;
        int score = move.utility - field->exposure[tile];
        if (tile) evaluated++;
        if (tile && score > best.score) best = (AiPlan){ .first = move, .score = score };
        if (tile && depth < 2) continue;
        const AiOptions* options = &field->options[tile];
        for (int j = 0; j < options->count; j++) {
            AiAction action = options->actions[j];
            if (action.kind == AI_HIT && action.shots <= 0) continue;
            if (action.fatigue > 0 && action.fatigue + move.fatigue >= fatigue) continue;
            evaluated++;
            int benefit = ai_gain(action);
            if (action.damage > 0 && action.damage >= field->hp[action.target])
                benefit += field->threat[action.target] + 8 - (action.damage - field->hp[action.target]);
            if (benefit <= 0) continue;
            /* Long wind-ups cost opportunities. A moving target may leave
             * the line of fire before the next decision. */
            if (action.kind == AI_HIT) benefit = (benefit * 8 + action.cost + 3) / (action.cost + 4);
            int value = score + (tile ? benefit * 2 / 3 - move.cost / 2 : benefit);
            if (value > best.score)
                best = (AiPlan){ .first = tile ? move : action, .score = value };
        }
    }
    best.evaluated = evaluated;
    return best;
}

static AiPlan ai_search(const AiBattlefield* field, int points, int fatigue, int depth)
{
    AiPlan beam[AI_BEAM] = {0}, best = {0};
    int evaluated = 0;
    beam[0].points = points;
    beam[0].fatigue = fatigue;
    best.score = -field->exposure[0];
    int count = 1;
    for (int step = 0; step < depth && step < AI_DEPTH && count; step++) {
        AiPlan choices[AI_BEAM];
        int n = 0;
        for (int i = 0; i < count; i++) {
            const AiOptions* options = &field->options[beam[i].position];
            int moves = beam[i].position ? 0 : field->positions-1;
            for (int j = 0; j < options->count + moves; j++) {
                AiAction action = j < options->count ? options->actions[j]
                    : field->travel[j-options->count+1];
                AiPlan next = beam[i];
                if (!ai_extend(field, &next, action)) continue;
                evaluated++;
                if (next.score > best.score) best = next;
                if (next.points <= 0) continue;
                /* Keep promising approaches even before the follow-up shot. */
                int rank = next.score;
                if (action.kind == AI_MOVE) {
                    const AiOptions* follow = &field->options[next.position];
                    for (int k = 0; k < follow->count; k++) {
                        if (follow->actions[k].cost <= next.points) {
                            rank += ai_gain(follow->actions[k]);
                            break;
                        }
                    }
                }
                next.score = rank;
                int insert = n;
                while (insert && rank > choices[insert-1].score) insert--;
                if (insert == AI_BEAM) continue;
                if (n < AI_BEAM) n++;
                for (int k = n-1; k > insert; k--) choices[k] = choices[k-1];
                choices[insert] = next;
            }
        }
        count = n;
        memcpy(beam, choices, n*sizeof(*beam));
    }
    best.evaluated = evaluated;
    return best;
}
#endif
