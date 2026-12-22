/* Expert combat AI. Only commit() may schedule goals or change inventory. */
#include "game/modern_combat_ai.h"

#include "game/ai.h"
#include "game/anim.h"
#include "game/anim_private.h"
#include "game/combat.h"
#include "game/critter.h"
#include "game/descriptions.h"
#include "game/gamelib.h"
#include "game/item.h"
#include "game/light.h"
#include "game/location.h"
#include "game/magictech.h"
#include "game/mt_ai.h"
#include "game/material.h"
#include "game/mt_item.h"
#include "game/obj.h"
#include "game/obj_pool.h"
#include "game/object.h"
#include "game/object_node.h"
#include "game/path.h"
#include "game/player.h"
#include "game/resistance.h"
#include "game/skill.h"
#include "game/spell.h"
#include "game/stat.h"
#include "game/tile.h"
#include "game/trap.h"
#include "game/timeevent.h"
#include "game/modern_ai_planner.h"
#include "game/modern_diagnostic_log.h"

#include <stdio.h>
#include <stdlib.h>

enum { MEMORY_SIZE = 128, MAX_WEAPONS = 8, MAX_ALLIES = 32, MAX_STEPS = 8 };
typedef struct AiMemory {
    int64_t actor, target, focus, last_seen, previous, destination;
    int64_t healed;
    Uint64 heal_until;
    int upkeep_spell, upkeep_id;
    int round, points, stalls, type, damage;
    bool switched, placed_field;
    Uint64 idle_since, next_idle_check;
    Uint64 next_decision, weapon_until, field_until, retreat_until, seen_until, active_until, supplies_until;
} AiMemory;

typedef struct AiWeapon {
    int64_t item;
    int skill, cost, range, shots, training, damage[DAMAGE_TYPE_COUNT];
} AiWeapon;

typedef struct AiWorldSnapshot {
    AiActorProfile profile;
    AiBattlefield field;
    AiMemory* history;
    int64_t explosives[8], origin, enemies[AI_TARGETS], friends[MAX_ALLIES], tiles[AI_TILES], weapon;
    AiWeapon weapons[MAX_WEAPONS];
    int enemy_count, friend_count, weapon_count, points, fatigue, iq, depth, range, step;
    int fire, focus, round, incoming, allies_near, heard_direction, regroup_distance;
    bool run, animal, mechanical, root, nonlethal;
    int reserve, maintained;
    bool realtime;
    Uint64 started, now;
    int budget_ms;
    bool flood_limited;
} AiWorldSnapshot;

static AiMemory memory[MEMORY_SIZE];
static int cursor;

/* Keep failed attempts per pair. Healing another companion must not erase
 * the first one's resistance. Nothing here is serialized. */
typedef struct ResistedHeal {
    int64_t actor, target;
    int round;
    Uint64 until;
} ResistedHeal;
static ResistedHeal resisted_heals[MEMORY_SIZE];
static int heal_cursor;
static Uint64 last_heal_skip;

void expert_ai_reset(void)
{
    memset(memory, 0, sizeof(memory));
    cursor = 0;
    memset(resisted_heals, 0, sizeof(resisted_heals));
    heal_cursor = 0;
    last_heal_skip = 0;
}

static AiMemory* recall(int64_t actor, bool create)
{
    for (int i = 0; i < MEMORY_SIZE; i++) {
        if (memory[i].actor == actor) return &memory[i];
    }
    if (!create) return NULL;
    AiMemory* m = &memory[cursor];
    cursor = (cursor+1) % MEMORY_SIZE;
    *m = (AiMemory){ .actor = actor, .round = -1, .type = -1, .upkeep_spell = -1, .upkeep_id = -1 };
    return m;
}

static int64_t position(int64_t obj)
{
    return obj_field_int64_get(obj, OBJ_F_LOCATION);
}

static bool expired(const AiWorldSnapshot* s)
{
    return SDL_GetTicks() - s->started >= (Uint64)s->budget_ms;
}

/* timeevent_ping advances the game clock by 8 ms per unpaused millisecond.
 * Pausing a menu must not make actors react faster or expire reservations. */
static Uint64 combat_clock_ms(void)
{
    DateTime t=sub_45A7C0();
    return (86400000ULL*t.days+t.milliseconds)/8;
}

bool expert_ai_realtime_ready(int64_t actor)
{
    if (sub_45B300() || !critter_is_active(actor) || combat_player_controls(actor)) return false;
    AnimID current, fidget;
    if (sub_423300(actor,&current) && (!anim_is_current_goal_type(actor,AG_ANIM_FIDGET,&fidget)
        || !anim_id_is_equal(&current,&fidget))) return false;
    AiMemory* m=recall(actor,false);
    return !m || combat_clock_ms()>=m->next_decision;
}

static bool can_act(const AiWorldSnapshot* s)
{
    int64_t actor=s->profile.actor;
    if (tig_net_is_active() || gamelib_in_load() || !obj_handle_is_valid(actor)
        || combat_player_controls(actor) || !critter_is_active(actor)) return false;
    if (s->realtime) return combat_realtime_active() && !sub_45B300();
    return combat_turn_based_is_active() && combat_turn_based_whos_turn_get()==actor;
}

/* Action points and animation time are separate resources. */
static bool affordable(const AiWorldSnapshot* s, int cost)
{
    return s->realtime || cost<=s->points;
}

bool expert_ai_in_party(int64_t obj)
{
    if (player_is_local_pc_obj(obj) || player_is_local_pc_obj(critter_pc_leader_get(obj))) return true;
    int64_t summoner=0;
    return (obj_field_int32_get(obj,OBJ_F_SPELL_FLAGS)&OSF_SUMMONED)
        && sub_459040(obj,OSF_SUMMONED,&summoner) && summoner && obj_handle_is_valid(summoner)
        && (player_is_local_pc_obj(summoner) || player_is_local_pc_obj(critter_pc_leader_get(summoner)));
}

static bool friendly(const AiWorldSnapshot* s, int64_t obj)
{
    return obj == s->profile.actor || (s->profile.ally && expert_ai_in_party(obj))
        || expert_ai_protects(s->profile.actor, obj);
}

static bool seen(int64_t actor, int64_t obj)
{
    return ai_can_see(actor, obj) == 0;
}

static bool audible(int64_t actor, int64_t obj)
{
    return !(obj_field_int32_get(obj, OBJ_F_FLAGS) & OF_INVISIBLE)
        && !(obj_field_int32_get(obj, OBJ_F_SPELL_FLAGS) & OSF_INVISIBLE)
        && !critter_is_concealed(obj) && ai_can_hear(actor, obj, 1) == 0;
}

void expert_ai_observe(int64_t attacker, int64_t target, int damage, int type)
{
    if (!attacker || !target || tig_net_is_active()
        || !obj_handle_is_valid(target) || !obj_handle_is_valid(attacker) || !obj_type_is_critter(obj_field_int32_get(attacker, OBJ_F_TYPE))
        || damage < 0) return;
    AiMemory* m = recall(attacker, false);
    if (m && m->target == target && seen(attacker,target)) {
        m->damage = damage;
        m->type = type;
    }
}

static int health(int64_t obj)
{
    return (int)(100LL * object_hp_current(obj) / SDL_max(1, object_hp_max(obj)));
}

static void trace_healing(const char* result, int resistance)
{
    const char* trace=SDL_getenv("ARCANUM_EXPERT_TRACE");
    if (!trace || strcmp(trace,"1")) return;
    Uint64 now=combat_clock_ms();
    /* Outside combat the same patient can be considered on every heartbeat. */
    if (!strcmp(result,"skip") || !strcmp(result,"wait")) {
        if (last_heal_skip && now>=last_heal_skip && now-last_heal_skip<1000) return;
        last_heal_skip=now;
    }
    char line[160];
    snprintf(line,sizeof(line),"time_ms=%llu mode=%s resistance=%d result=%s",
        (unsigned long long)now,combat_turn_based_is_active()?"turn":
        combat_realtime_active()?"real_time":"idle",resistance,result);
    modern_diagnostic_log_append("ArcanumModern/party-healing.log",
        "ArcanumModern/party-healing.previous.log",line);
}

static bool party_heal(int64_t actor, int64_t target)
{
    return actor && target && actor!=target && !tig_net_is_active()
        && obj_field_int32_get(actor,OBJ_F_TYPE)==OBJ_TYPE_NPC
        && obj_type_is_critter(obj_field_int32_get(target,OBJ_F_TYPE))
        && expert_ai_in_party(actor) && expert_ai_in_party(target);
}

static bool restorative(int spell)
{
    if (spell<0 || spell>=MT_SPELL_COUNT || !magictech_spells) return false;
    const MagicTechInfoAI* ai=&magictech_spells[spell].ai;
    return spell==SPELL_MINOR_HEALING || spell==SPELL_MAJOR_HEALING || spell==SPELL_REGENERATE
        || ai->healing_light>=0 || ai->healing_medium>=0 || ai->healing_heavy>=0;
}

void ai_healing_resisted(int64_t actor, int64_t target, int spell)
{
    if (!restorative(spell) || !party_heal(actor,target)) return;
    last_heal_skip=0;
    resisted_heals[heal_cursor]=(ResistedHeal){actor,target,combat_turn_based_turn_get(),combat_clock_ms()+6000};
    heal_cursor=(heal_cursor+1)%MEMORY_SIZE;
    trace_healing("resisted",magictech_target_resistance(target));
}

static bool recent_resistance(int64_t actor, int64_t target)
{
    for (int i=0;i<MEMORY_SIZE;i++) {
        const ResistedHeal* h=&resisted_heals[i];
        if (h->actor==actor && h->target==target
            && (combat_turn_based_is_active()?h->round==combat_turn_based_turn_get():combat_clock_ms()<h->until))
            return true;
    }
    return false;
}

int ai_healing_weight(int64_t actor, int64_t target, int spell)
{
    if (!restorative(spell) || (magictech_spells[spell].flags&(MAGICTECH_IS_TECH|MAGICTECH_NO_RESIST))
        || !party_heal(actor,target)) return 100;
    int resistance=magictech_target_resistance(target);
    bool resisted=recent_resistance(actor,target);
    int weight=ai_magic_heal_weight(resistance,health(target),resisted);
    if (!weight) trace_healing(resisted?"wait":"skip",resistance);
    return weight;
}

static int enemy_index(const AiWorldSnapshot* s, int64_t obj)
{
    for (int i = 0; i < s->enemy_count; i++) if (s->enemies[i] == obj) return i;
    return -1;
}

static void perceive(AiWorldSnapshot* s, int64_t obj)
{
    int64_t actor = s->profile.actor;
    if (!obj || obj == actor || !obj_handle_is_valid(obj)
        || (obj_field_int32_get(obj, OBJ_F_FLAGS) & (OF_DESTROYED|OF_OFF|OF_DONTDRAW))) return;
    bool focus = obj == s->profile.focus;
    if (!seen(actor,obj)) {
        /* A noise can tell us where to look, never whom to shoot. */
        if (focus && audible(actor,obj) && !critter_is_facing_to(actor,obj))
            s->heard_direction = object_rot(actor,obj);
        return;
    }
    if (!focus && friendly(s,obj)) {
        if (!s->profile.detached && s->friend_count < MAX_ALLIES) s->friends[s->friend_count++] = obj;
        return;
    }
    if (s->enemy_count >= AI_TARGETS || critter_is_dead(obj) || (s->profile.locked && !focus)
        || (!focus && !expert_ai_hostile(actor,obj))) return;
    if (critter_is_unconscious(obj) && s->nonlethal) return;
    int index = s->enemy_count++;
    s->enemies[index] = obj;
    /* Quantize injuries. The planner receives only a wound band. */
    int ratio = health(obj);
    s->field.hp[index] = ratio <= 15 ? 5 : ratio <= 35 ? 12 : ratio <= 65 ? 24 : 45;
    int threat = 7;
    int64_t weapon = item_wield_get(obj, ITEM_INV_LOC_WEAPON);
    if (weapon && item_weapon_range(weapon, obj) > 1) threat += 4;
    if (obj_field_int32_get(obj, OBJ_F_CRITTER_FLAGS) & (OCF_STUNNED|OCF_PARALYZED)) threat = 2;
    if (focus) {
        s->focus = index;
        s->history->last_seen = position(obj);
        if (s->realtime) s->history->seen_until=s->now+2500;
        if (obj_field_int32_get(obj, OBJ_F_NAME) == 6719 && s->iq < 5) threat += 50;
    }
    s->field.threat[index] = threat;
}

static void coordinate(AiWorldSnapshot* s)
{
    for (int j = 1; j < s->friend_count; j++) {
        int64_t other = s->friends[j];
        if (critter_is_dead(other) || critter_is_unconscious(other)
            || object_dist(s->profile.actor,other) > 8) continue;
        s->allies_near++;
        AiMemory* m = recall(other,false);
        if (!m || (s->realtime ? m->active_until<=s->now : m->round<s->round-1)
            || (!s->animal && s->iq < 6)) continue;
        int i = enemy_index(s,m->target);
        if (i >= 0) s->field.threat[i] += 4;
    }
    if (s->realtime) return;
    int64_t order[128];
    int count = combat_turn_order(order,128);
    for (int j = 0; j < count; j++) {
        if (order[j] != s->profile.actor) continue;
        for (int k = 1; k < count && k <= 3; k++) {
            int i = enemy_index(s, order[(j+k)%count]);
            if (i >= 0) s->field.threat[i] += 5-k;
        }
        break;
    }
}

static bool protected_item(int64_t item)
{
    if (!item || !obj_handle_is_valid(item)) return true;
    unsigned flags = obj_field_int32_get(item, OBJ_F_ITEM_FLAGS);
    if (flags & (OIF_NO_DROP|OIF_WONT_SELL|OIF_HEXED|OIF_NO_DISPLAY|OIF_UBER)) return true;
    if (obj_arrayfield_length_get(item, OBJ_F_SCRIPTS_IDX) > 0) return true;
    int description = obj_field_int32_get(item, OBJ_F_DESCRIPTION);
    int effect = obj_field_int32_get(item, OBJ_F_ITEM_DESCRIPTION_EFFECTS);
    /* Campaign quest descriptions and effects, including named variants.
     * Derived from the MIT-licensed AID catalogue, resources/aid/LICENSE.txt. */
    static const int protected_ids[] = {
        8159, 8207, 10124, 14106, 15180, 15211, 30014, 30016, 30017, 30021, 30030, 30033,
        30034, 30047, 30072, 30075, 30085, 30088, 30089, 30115, 30116, 30199, 30200, 30233,
        30262, 30265, 30285, 30365, 30366, 30367, 30368, 30369, 30370, 30371, 30372, 30374,
        30375, 30377, 30378, 30379, 30460, 30461, 30464, 30469, 30471, 30472, 30481, 30487,
        30488, 30489, 30500, 30513, 30567, 30568, 30569, 30570, 30571, 30572, 30573, 30574,
        30575, 30576, 30577, 30578, 30579, 30580, 30581, 30582, 30630, 30636, 30647, 30648,
        30673, 30681, 30774, 30777, 30782, 30783, 30784, 30785, 30786, 30853, 30864, 30873,
        30874, 30881, 30894, 30895, 30896, 30897, 30898, 30899, 30900, 30901, 30916, 30918,
        30924, 30934, 30957, 30963, 30964, 31061, 31071, 31136, 31144, 31153, 31156, 31161,
        40000, 40019, 40027, 40030, 40031, 40032, 40034, 40035, 40036, 40038, 40039, 40040,
        40041, 40042, 40043, 40044, 40045, 40046, 40047, 40048, 40049, 40050, 40051, 40052,
        40053, 40054, 40055, 40056, 40057, 40058
    };
    for (size_t i = 0; i < SDL_arraysize(protected_ids); i++)
        if (description == protected_ids[i] || effect == protected_ids[i]) return true;
    static const struct { int description; const char* guid; } variants[] = {
        {4015,"G_0046A4B8_0F35_11D4_8F1D_00E02920220C"},
        {8184,"G_14297418_D0A4_4A98_91DD_E927C3F8268F"},
        {26000,"G_146500FC_286B_41D5_99B3_CF2442C76740"},
        {15121,"G_165EE4A1_5FF9_11D4_8F1D_00A0CC6511C6"},
        {4015,"G_4A96BFA0_1328_11D4_8F1D_00E02920220C"},
        {14063,"G_50E313A4_1E21_11D4_8F1D_00E02920220C"},
        {4015,"G_51BC25D3_93DD_42FE_BCEB_7A04771A5852"},
        {14064,"G_53614572_54A5_4B2E_9FB0_E4CF1675F35F"},
        {15098,"G_5A01438F_B8D8_4055_AEE1_9CDAAE9EDADB"},
        {15127,"G_5A69E143_1EDF_4835_BED0_B935D1ED455A"},
        {15065,"G_5F4C01B2_FACE_11D3_8F1D_00E02920220C"},
        {15099,"G_632EBE18_A177_4259_ACC9_079DF5F427A6"},
        {4015,"G_6DAA3A6C_3B8D_49C5_898E_3B9B0B102E47"},
        {15096,"G_6DEA98A2_CF1E_43BA_B9D7_324AD0947A34"},
        {14062,"G_70FA9AA1_BFA0_4642_B1FA_89511C6B64D1"},
        {8054,"G_72D05AE0_153E_11D4_8F1D_00E02920220C"},
        {15067,"G_85EF4638_DEF7_4D30_AC88_CAC5E328D9B2"},
        {4015,"G_92D51834_B62D_47DB_A59E_7C7DED80B57B"},
        {15099,"G_93007CC6_A864_4650_B141_D88C8A65336F"},
        {8055,"G_99609A59_A4FD_436E_9E2D_098881D44391"},
        {8093,"G_A60820C2_1155_46D8_9BB5_4462933F5AE2"},
        {4015,"G_B0F89D26_7E8B_4D04_90D9_FD4BE8D3C0FB"},
        {8055,"G_BFAC9A80_E0FF_4221_84CF_BFD6F7CAAB51"},
        {26000,"G_D8F6EF0A_1C60_45EE_B185_96C12A90F7E1"},
        {4015,"G_EDE24266_8FE4_4043_9188_6F4832665EBB"},
    };
    char guid[OID_STR_LEN]={0};
    for (size_t i=0; i<SDL_arraysize(variants); i++) {
        if (description!=variants[i].description) continue;
        if (!guid[0]) {
            /* obj_get_id would assign an ID to a new item while planning. */
            ObjectID id=obj_pool_perm_reverse_lookup(item);
            if (id.type!=OID_TYPE_GUID) break;
            objid_id_to_str(guid,id);
        }
        if (!strcmp(guid,variants[i].guid)) return true;
    }
    return false;
}

bool ai_healing_item_allowed(int64_t actor, int64_t item)
{
    return !item || !expert_ai_in_party(actor) || !protected_item(item);
}

static void inventory_weapon(AiWorldSnapshot* s, int64_t item)
{
    int64_t actor = s->profile.actor;
    if (item && obj_field_int32_get(item, OBJ_F_TYPE) != OBJ_TYPE_WEAPON) return;
    if (item != s->weapon && (s->history->switched
        || (s->weapon && protected_item(s->weapon))
        || (item && sub_464D20(item,ITEM_INV_LOC_WEAPON,actor) != ITEM_CANNOT_OK))) return;
    if (item && protected_item(item) && (item!=s->weapon ||
        (obj_field_int32_get(item,OBJ_F_WEAPON_FLAGS)&OWF_DEFAULT_THROWS))) return;
    int ammo = item_weapon_ammo_type(item), shots = 100;
    if (ammo != 10000) {
        if (ammo<0 || ammo>=TIG_ART_AMMO_TYPE_COUNT) return;
        int cost = obj_field_int32_get(item,OBJ_F_WEAPON_AMMO_CONSUMPTION);
        if (cost > 0) {
            int quantity=item_ammo_quantity_get(actor,ammo);
            if (quantity<cost) return;
            /* combat_consume_ammo only decrements party stacks. */
            if (s->profile.ally) shots=quantity/cost;
        }
    }
    if (item && (obj_field_int32_get(item,OBJ_F_WEAPON_FLAGS)&OWF_DEFAULT_THROWS)) shots=1;
    if (shots<=0) return;
    int skill = item_weapon_skill(item);
    AiWeapon w = { .item=item, .skill=skill, .cost=combat_weapon_cost(actor,item), .shots=shots,
        .range=item?item_weapon_range(item,actor):1 };
    w.training = IS_TECH_SKILL(skill) ? tech_skill_training_get(actor,GET_TECH_SKILL(skill))
        : basic_skill_training_get(actor,GET_BASIC_SKILL(skill));
    for (int i = 0; i < DAMAGE_TYPE_COUNT; i++) {
        int low=0, high=0;
        item_weapon_damage(item,actor,i,skill,false,&low,&high);
        w.damage[i] = (low+high)/2;
    }
    if (s->weapon_count < MAX_WEAPONS) s->weapons[s->weapon_count++] = w;
    s->range = SDL_max(s->range,w.range);
}

static bool clear_shot(int64_t actor, int64_t from, int64_t to)
{
    int64_t block;
    return expert_ai_line(actor,from,to,&block) < 100 && !block;
}

/* Classic normally stops looking in the inventory as soon as it finds a
 * known healing spell. Check the companion's own supplies first if the
 * patient resists magic. The same path handles healing between battles. */
int64_t ai_party_healing_supply(int64_t actor, int64_t target, bool* bandage)
{
    if (!party_heal(actor,target) || !magictech_spells
        || (obj_field_int32_get(target,OBJ_F_CRITTER_FLAGS)&(OCF_MECHANICAL|OCF_UNDEAD))) return 0;
    int risk=magictech_target_resistance(target);
    if (risk<AI_HEAL_RISK && !recent_resistance(actor,target)) return 0;
    int count=obj_field_int32_get(actor,OBJ_F_CRITTER_INVENTORY_NUM);
    for (int i=0;i<count;i++) {
        int64_t item=obj_arrayfield_handle_get(actor,OBJ_F_CRITTER_INVENTORY_LIST_IDX,i);
        if (protected_item(item)) continue;
        if (basic_skill_points_get(actor,BASIC_SKILL_HEAL)>0
            && ai_check_use_skill(actor,target,item,SKILL_HEAL)==AI_USE_SKILL_OK
            && (!combat_turn_based_is_active() || object_dist(actor,target)<=1)) {
            *bandage=true;
            trace_healing("bandage",risk);
            return item;
        }
        if (obj_field_int32_get(item,OBJ_F_TYPE)!=OBJ_TYPE_FOOD
            || obj_field_int32_get(item,OBJ_F_ITEM_SPELL_MANA_STORE)==0) continue;
        int spell=mt_item_spell(item,0);
        if (!restorative(spell) || !magictech_is_enabled(spell)) continue;
        MagicTechInfo* info=&magictech_spells[spell];
        TargetParams params=info->target_params[MAGICTECH_ACTION_BEGIN];
        if (!(info->flags&MAGICTECH_IS_TECH) || (params.tgt&(TGT_SELF|TGT_OBJ_SELF))
            || (info->item_triggers && !(info->item_triggers&(MT_ITEM_TRIG_ITEM_USED|MT_ITEM_TRIG_USER_ACTIVATE)))
            || object_dist(actor,target)>magictech_get_range(spell)
            || !clear_shot(actor,position(actor),position(target))) continue;
        TargetContext ctx={0};
        target_context_init(&ctx,NULL,actor);
        ctx.params=&params;
        ctx.source_loc=position(actor);
        ctx.target_loc=ctx.orig_target_loc=position(target);
        ctx.target_obj=ctx.orig_target_obj=target;
        if (!target_preview(&ctx,false)) continue;
        *bandage=false;
        trace_healing("remedy",risk);
        return item;
    }
    return 0;
}

/* Match the native attack animation's cover cutoff. */
static bool attack_line(const AiWorldSnapshot* s, int64_t from, int64_t to)
{
    int64_t blocker=0;
    return expert_ai_line(s->profile.actor,from,to,&blocker)<(s->realtime?26:100) && !blocker;
}

static bool safe_area(const AiWorldSnapshot* s, int64_t loc, int radius, int64_t from)
{
    if (radius <= 0) return true;
    if (from && location_dist(from,loc) <= radius) return false;
    if (s->realtime) {
        for (int i=1;i<s->friend_count;i++) {
            AiMemory* m=recall(s->friends[i],false);
            if (m && m->destination && m->active_until>s->now && location_dist(m->destination,loc)<=radius)
                return false;
        }
    }
    ObjectList list;
    LocRect box = {LOCATION_GET_X(loc)-radius,LOCATION_GET_Y(loc)-radius,
        LOCATION_GET_X(loc)+radius,LOCATION_GET_Y(loc)+radius};
    object_list_rect(&box,OBJ_TM_CRITTER,&list);
    bool safe = true;
    for (ObjectNode* n=list.head; n; n=n->next) {
        if (n->obj != s->profile.actor && !(obj_field_int32_get(n->obj,OBJ_F_FLAGS)&(OF_DESTROYED|OF_OFF|OF_DONTDRAW))
            && !critter_is_dead(n->obj)
            && location_dist(position(n->obj),loc) <= radius && enemy_index(s,n->obj)<0
            && (seen(s->profile.actor,n->obj) || audible(s->profile.actor,n->obj))) {
            safe = false;
            break;
        }
    }
    object_list_destroy(&list);
    return safe;
}

static bool backstab_at(int64_t actor, int64_t target, int64_t from, int64_t item)
{
    if (!item) return false;
    int rot = location_rot(position(target),from);
    int facing = tig_art_id_rotation_get(obj_field_int32_get(target,OBJ_F_CURRENT_AID));
    int delta = (rot-facing+8)%8;
    return delta >= 3 && delta <= 5 && critter_can_backstab_with(actor,item);
}

static int blast_radius(int64_t item)
{
    int radius = 0;
    for (int i = 0; i < 5; i++) {
        int spell = mt_item_spell(item,i);
        if (spell >= 0 && spell < MT_SPELL_COUNT && magictech_spells
            && magictech_spells[spell].item_triggers)
            radius = SDL_max(radius,sub_4502B0(spell));
    }
    return radius;
}

/* Recheck the landing tile on the release frame. The grenade still
 * belongs to the NPC at this point, so aborting does not consume it. */
bool expert_ai_throw_safe(int64_t actor, int64_t item, int64_t loc)
{
    AiMemory* m=recall(actor,false);
    int64_t owner=0;
    if (!combat_realtime_active() || combat_player_controls(actor) || !m || !m->target
        || !obj_handle_is_valid(m->target) || critter_is_dead(m->target)
        || !seen(actor,m->target) || !item_parent(item,&owner) || owner!=actor
        || !clear_shot(actor,position(actor),loc)
        || location_dist(position(actor),loc)>item_throwing_distance(item,actor)) return false;
    int radius=SDL_max(1,blast_radius(item));
    if (location_dist(position(m->target),loc)>radius) return false;
    AiWorldSnapshot probe={0};
    probe.profile.actor=actor;
    probe.profile.ally=expert_ai_in_party(actor);
    if (friendly(&probe,m->target)) return false;
    probe.enemies[probe.enemy_count++]=m->target;
    ObjectList list;
    ai_objects_in_radius(actor,(int)location_dist(position(actor),loc)+radius+1,&list,OBJ_TM_CRITTER);
    for (ObjectNode* n=list.head;n && probe.enemy_count<AI_TARGETS;n=n->next) {
        int64_t other=n->obj;
        if (other!=actor && other!=m->target && location_dist(position(other),loc)<=radius+1
            && !critter_is_dead(other) && seen(actor,other) && !friendly(&probe,other)
            && expert_ai_hostile(actor,other)) probe.enemies[probe.enemy_count++]=other;
    }
    object_list_destroy(&list);
    return safe_area(&probe,loc,radius+1,position(actor));
}

static void attacks(AiWorldSnapshot* s, int tile, int enemy, const AiWeapon* w)
{
    int64_t actor = s->profile.actor, target = s->enemies[enemy], from = s->tiles[tile];
    int dist = (int)location_dist(from,position(target));
    if (dist > SDL_max(1,w->range) || !affordable(s,w->cost+s->field.travel[tile].cost)) return;
    if (!attack_line(s,from,position(target))) return;
    if (w->item && !safe_area(s,position(target),blast_radius(w->item),from)) return;
    bool backstab = dist <= 1 && backstab_at(actor,target,from,w->item);
    SkillInvocation si = {0};
    skill_invocation_init(&si);
    si.source.obj = actor;
    si.target.obj = target;
    si.item.obj = w->item;
    si.skill = w->skill;
    if (backstab) si.flags |= SKILL_INVOCATION_BACKSTAB;
    int base = IS_TECH_SKILL(w->skill) ? tech_skill_effectiveness(actor,GET_TECH_SKILL(w->skill),target)
        : basic_skill_effectiveness(actor,GET_BASIC_SKILL(w->skill),target);
    int chance = base - skill_difficulty_at(&si,from);
    if (chance <= 0 || (si.flags & (SKILL_INVOCATION_BLOCKED_SHOT|SKILL_INVOCATION_PENALTY_RANGE))) return;
    if (w->item) chance -= chance * SDL_clamp(item_aptitude_crit_failure_chance(w->item,actor),0,100)/100;
    int damage = 0;
    for (int type=0; type<DAMAGE_TYPE_COUNT; type++) {
        int value = w->damage[type];
        if (type == DAMAGE_TYPE_POISON && (obj_field_int32_get(target,OBJ_F_CRITTER_FLAGS)&(OCF_UNDEAD|OCF_MECHANICAL))) continue;
        if (type == DAMAGE_TYPE_FATIGUE) value /= 3;
        if (s->iq>=5 && s->history->target == target && s->history->type == type && s->history->damage == 0) value /= 4;
        damage += value;
    }
    if (backstab) damage += basic_skill_level(actor,BASIC_SKILL_BACKSTAB);
    if (damage <= 0) damage = 2;
    int aim = HIT_LOC_TORSO;
    if (s->iq >= 9 && w->training >= TRAINING_EXPERT && chance > 95 && !backstab) {
        si.flags |= SKILL_INVOCATION_AIM;
        si.hit_loc = dist > 1 ? HIT_LOC_LEG : HIT_LOC_HEAD;
        int aimed = base - skill_difficulty_at(&si,from);
        if (aimed >= 90) { aim = si.hit_loc; chance = aimed; }
    }
    chance = SDL_clamp(chance,0,95);
    if (chance == 0) return;
    int gain = s->field.threat[enemy]*chance/300 + (backstab?5:0) + (aim?2:0);
    if (w->item != s->weapon) gain -= 2;
    if (dist == 1 && (obj_field_int32_get(target,OBJ_F_SPELL_FLAGS)&OSF_BODY_OF_FIRE)
        && s->fire < 45 && w->range <= 1) gain -= 9;
    ai_offer(&s->field.options[tile], (AiAction){.kind=AI_HIT, .object=target, .item=w->item, .target=enemy,
        .cost=w->cost, .damage=SDL_max(1,damage*chance/100), .utility=gain, .detail=aim, .shots=w->shots});
}

/* Stop short of known ground traps and harmful fields. A step into fire can
 * still be worth taking for a fire-resistant creature. */
static int terrain(const AiWorldSnapshot* s, int64_t loc)
{
    int64_t actor = s->profile.actor;
    if (trap_party_avoids_location(actor,loc)) return 1000;
    int64_t trap = get_trap_at_location(loc);
    if (trap && trap_is_spotted(actor,trap)) return 1000;
    int danger = 0;
    if (get_fire_at_location(loc)) danger = s->fire < 45 ? 1000 : (100-s->fire)/4;
    ObjectList list;
    object_list_location(loc,OBJ_TM_SCENERY,&list);
    for (ObjectNode* n=list.head; n; n=n->next) {
        int id = obj_field_int32_get(n->obj,OBJ_F_DESCRIPTION);
        if (id == BP_WALL_OF_FIRE && s->fire < 45) danger = 1000;
        if (id == BP_LIT_DYNAMITE) danger = 1000;
        if (id == BP_FOG_CLOUD) danger += s->range > 1 ? 3 : 0;
        if (id != BP_FOG_CLOUD && obj_field_int32_get(n->obj,OBJ_F_MATERIAL)==MATERIAL_GAS
            && !s->mechanical && !(obj_field_int32_get(actor,OBJ_F_CRITTER_FLAGS)&OCF_UNDEAD))
            danger += SDL_max(0,100-object_get_resistance(actor,RESISTANCE_TYPE_POISON,false))/3;
    }
    object_list_destroy(&list);
    return danger;
}

static int exposure(const AiWorldSnapshot* s, int64_t loc)
{
    int danger = 0;
    for (int i=0; i<s->enemy_count; i++) {
        int64_t enemy=s->enemies[i];
        if (critter_is_unconscious(enemy)) continue;
        int distance=(int)location_dist(position(enemy),loc);
        if (distance <= 1) danger += s->range > 1 ? 12 : 3;
        else {
            int64_t item=item_wield_get(enemy,ITEM_INV_LOC_WEAPON);
            if (item && distance <= item_weapon_range(item,enemy)) {
                int64_t blocker;
                int cover=expert_ai_line(enemy,position(enemy),loc,&blocker);
                if (!blocker && cover<100) danger += (100-cover)*(int)(sub_4D9240(loc,0,0)&255)/4000;
            } else if (distance <= 3) danger += 2;
        }
    }
    for (int i=1; i<s->friend_count; i++) {
        int64_t other=s->friends[i];
        AiMemory* m=recall(other,false);
        if (m && m->destination==loc && (s->realtime ? m->active_until>s->now : m->round==s->round)) danger+=7;
        if (location_dist(position(other),loc)<=1) danger += s->animal ? 0 : 1;
    }
    for (int i=0; i<s->incoming; i++)
        if (location_dist(loc,s->explosives[i]) <= 3) danger+=50;
    return danger;
}

typedef struct AiReach {
    int64_t loc, first;
    int steps, risk, score;
} AiReach;

/* An ally can know the party is in combat without seeing the attacker.
 * Approach the leader, never the hidden target's current position. */
static int64_t movement_goal(AiWorldSnapshot* s)
{
    if (s->enemy_count) return position(s->enemies[s->focus]);
    int64_t last = s->history->last_seen;
    if (s->realtime || !s->profile.ally || s->profile.detached || s->profile.locked
        || (last && location_dist(s->origin,last)>1)) return last;

    int64_t leader = critter_pc_leader_get(s->profile.actor);
    if (!leader || !obj_handle_is_valid(leader) || !player_is_local_pc_obj(leader)
        || (obj_field_int32_get(leader,OBJ_F_FLAGS)&(OF_DESTROYED|OF_OFF))
        || critter_is_dead(leader)) return last;
    int64_t loc = position(leader);
    int distance = (int)location_dist(s->origin,loc);
    if (distance<=2) return last;
    s->regroup_distance = distance;
    return loc;
}

/* Use a bounded flood to rank endpoints. Recheck the animation path at
 * commitment and retain a safe first step if the engine chose a detour. */
static void positions(AiWorldSnapshot* s)
{
    int64_t actor=s->profile.actor;
    s->tiles[0]=s->origin;
    s->field.positions=1;
    s->field.exposure[0]=exposure(s,s->origin)+SDL_min(40,terrain(s,s->origin));
    if (s->root || !affordable(s,s->step) || expired(s)) return;
    int64_t goal=movement_goal(s);
    if (!goal) return;
    int distance=(int)location_dist(s->origin,goal);
    int preferred=s->regroup_distance ? 2 : s->range<=1 ? 1 : SDL_clamp(s->profile.distance,2,s->range);
    PathFlags flags=0;
    if (!critter_can_open_portals(actor)) flags |= PATH_FLAG_0x0002;
    if (!critter_can_jump_window(actor)) flags |= PATH_FLAG_0x0004;
    unsigned traversal=path_translate_flags(flags);
    int64_t approach=0;
    bool blocked=!attack_line(s,s->origin,goal);
    if (distance>1 && (s->regroup_distance || blocked || (!s->realtime && distance>s->range))) {
        int64_t goals[8];
        int count=0;
        for (int i=0;i<8;i++) {
            int64_t adjacent;
            if (location_in_dir(goal,i,&adjacent)) goals[count++]=adjacent;
        }
        int8_t rotations[36];
        PathCreateInfo path={actor,s->origin,goal,36,rotations,flags|PATH_FLAG_0x0400,0};
        int remaining=s->budget_ms-(int)(SDL_GetTicks()-s->started);
        int path_ms=SDL_min(remaining,s->budget_ms/4);
        if (count && path_ms>0 && path_make_to_goals_timed(&path,goals,count,path_ms)>0)
            location_in_dir(s->origin,rotations[0],&approach);
        if (s->regroup_distance && !approach) return;
    }
    enum { SIDE=MAX_STEPS*2+1 };
    AiReach queue[SIDE*SIDE]={{s->origin,s->origin,0,0,0}};
    bool visited[SIDE][SIDE]={{false}};
    visited[MAX_STEPS][MAX_STEPS]=true;
    int count=1, limit=s->realtime ? (s->run?3:2) : SDL_min(MAX_STEPS,s->points/s->step);
    int tile_limit=s->realtime ? 10 : AI_TILES;
    AiReach best[AI_TILES]={0};
    int used=0;
    /* Leave part of the decision for scoring the reachable tiles. Otherwise
     * a long flood can discard every endpoint it has already found. */
    for (int i=0; i<count; i++) {
        if (i && SDL_GetTicks()-s->started >= (Uint64)(s->budget_ms/2)) {
            s->flood_limited=true;
            break;
        }
        AiReach cur=queue[i];
        if (cur.steps>=limit) continue;
        for (int r=0;r<8;r++) {
            int64_t loc;
            if (!location_in_dir(cur.loc,r,&loc) || tile_is_blocking(loc,false)) continue;
            int x=(int)(LOCATION_GET_X(loc)-LOCATION_GET_X(s->origin))+MAX_STEPS;
            int y=(int)(LOCATION_GET_Y(loc)-LOCATION_GET_Y(s->origin))+MAX_STEPS;
            if (x<0 || y<0 || x>=SIDE || y>=SIDE || visited[x][y]) continue;
            bool window=false;
            int64_t block=0;
            int type=0;
            if (object_calc_traversal_cost(actor,cur.loc,r,traversal,&block,&type,&window) || block) continue;
            visited[x][y]=true;
            int risk=terrain(s,loc);
            if (risk>=1000) continue;
            AiReach p={loc,i?cur.first:loc,cur.steps+1,cur.risk+risk+(window?3:0),0};
            queue[count++]=p;
            int d=(int)location_dist(loc,goal);
            int progress=abs(distance-preferred)-abs(d-preferred);
            p.score=3*progress-p.risk-p.steps;
            if (p.first==approach) p.score+=4;
            if (p.first==s->history->previous) p.score-=12;
            if (!s->regroup_distance && s->range>1 && d<=s->range && attack_line(s,loc,goal)) p.score+=4;
            if (!s->regroup_distance && d==1 && s->range==1) p.score+=5;
            if (p.steps==1) p.score+=3;
            int slot=used;
            while (slot && p.score>best[slot-1].score) slot--;
            if (slot>=tile_limit-1) continue;
            if (used<tile_limit-1) used++;
            for (int j=used-1;j>slot;j--) best[j]=best[j-1];
            best[slot]=p;
        }
    }
    for (int i=0;i<used && !expired(s);i++) {
        AiReach p=best[i];
        int j=s->field.positions++;
        s->tiles[j]=p.loc;
        int d=(int)location_dist(p.loc,goal);
        int value=2*(abs(distance-preferred)-abs(d-preferred))-p.risk;
        if (p.first==approach) value+=3;
        if (p.first==s->history->previous) value-=15;
        if (!s->regroup_distance && s->range>1 && distance<=s->range && distance>preferred) value=SDL_min(0,value);
        if (s->realtime && blocked && d<=s->range && attack_line(s,p.loc,goal)) value+=5;
        s->field.exposure[j]=exposure(s,p.loc);
        s->field.travel[j]=(AiAction){.kind=AI_MOVE,.location=p.first,
            /* AG_ATTEMPT_MOVE ends with the NPC recovery and termination charges. */
            .cost=s->realtime ? p.steps*s->step : p.steps==1 ? SDL_min(s->points,2*s->step+2) : s->step*p.steps+2+s->step,
            .destination=j,.utility=value,.fatigue=s->run?p.steps/5:0};
    }
}

#include "modern_ai_spells.inc"

static void supplies(AiWorldSnapshot* s, int64_t item)
{
    if (!affordable(s,2) || protected_item(item)) return;
    int64_t actor=s->profile.actor;
    int type=obj_field_int32_get(item,OBJ_F_TYPE);
    unsigned flags=obj_field_int32_get(item,OBJ_F_ITEM_FLAGS);
    if (type==OBJ_TYPE_GENERIC) {
        unsigned generic=obj_field_int32_get(item,OBJ_F_GENERIC_FLAGS);
        if (generic&OGF_IS_GRENADE) {
            if (basic_skill_points_get(actor,BASIC_SKILL_THROWING)<=0) return;
            int radius=SDL_max(1,blast_radius(item));
            for (int i=0;i<s->enemy_count && !expired(s);i++) {
                int64_t loc=position(s->enemies[i]);
                if (location_dist(s->origin,loc)>item_throwing_distance(item,actor)
                    || !clear_shot(actor,s->origin,loc) || !safe_area(s,loc,radius+1,s->origin)) continue;
                ai_offer(&s->field.options[0],(AiAction){.kind=AI_THROW,.item=item,.location=loc,
                    .cost=2,.target=i,.damage=10,.utility=11*(count_in_area(s,loc,radius)-1)-3,.once=true});
            }
            return;
        }
        if (affordable(s,4) && (generic&OGF_IS_HEALING_ITEM) && basic_skill_points_get(actor,BASIC_SKILL_HEAL)>0) {
            for (int i=0;i<s->friend_count && !expired(s);i++) {
                int64_t target=s->friends[i];
                int value=aid_value(s,target,RESTORE);
                if (value && object_dist(actor,target)<=1
                    && ai_check_use_skill(actor,target,item,SKILL_HEAL)==AI_USE_SKILL_OK)
                    ai_offer(&s->field.options[0],(AiAction){.kind=AI_SKILL,.object=target,.item=item,
                        .detail=SKILL_HEAL,.cost=4,.utility=value-3,.once=true});
            }
        }
    }
    if (!affordable(s,4)) return;
    if (s->profile.ally && !(flags&OIF_IDENTIFIED) && type!=OBJ_TYPE_FOOD && type!=OBJ_TYPE_SCROLL) return;
    if (type==OBJ_TYPE_WEAPON || type==OBJ_TYPE_ARMOR || type==OBJ_TYPE_KEY || type==OBJ_TYPE_WRITTEN) return;
    if (obj_field_int32_get(item,OBJ_F_ITEM_SPELL_MANA_STORE)==0 && !(flags&OIF_IS_MAGICAL)) return;
    int spell=mt_item_spell(item,0);
    if (spell>=0 && spell<MT_SPELL_COUNT && magictech_spells) {
        if (type==OBJ_TYPE_SCROLL && (spell>=SPELL_COUNT || s->iq<spell_min_intelligence(spell))) return;
        if (s->profile.ally && spell==SPELL_DISINTEGRATE) return;
        unsigned trigger=magictech_spells[spell].item_triggers;
        if (!trigger || (trigger&(MT_ITEM_TRIG_ITEM_USED|MT_ITEM_TRIG_USER_ACTIVATE))) spell_choices(s,spell,item);
    }
    if (flags&OIF_VALID_AI_ACTION) {
        int action=obj_field_int32_get(item,OBJ_F_ITEM_AI_ACTION);
        AiSpellRole role;
        switch (action) {
        case MAGICTECH_AI_ACTION_HEAL_LIGHT:
        case MAGICTECH_AI_ACTION_HEAL_MEDIUM:
        case MAGICTECH_AI_ACTION_HEAL_HEAVY: role=RESTORE; break;
        case MAGICTECH_AI_ACTION_CURE_POISON: role=CURE; break;
        case MAGICTECH_AI_ACTION_FATIGUE_RECOVER: role=DRAIN; break;
        default: return;
        }
        int value=aid_value(s,actor,role);
        if (value>0) ai_offer(&s->field.options[0],(AiAction){.kind=AI_USE,.object=actor,
            .item=item,.cost=4,.utility=value-3,.once=true});
    }
}

static void field_skills(AiWorldSnapshot* s)
{
    int64_t actor=s->profile.actor;
    if (affordable(s,4) && s->weapon && !protected_item(s->weapon)
        && tech_skill_training_get(actor,TECH_SKILL_REPAIR)>=TRAINING_MASTER
        && object_hp_damage_get(s->weapon)>0 && health(s->weapon)<25)
        ai_offer(&s->field.options[0],(AiAction){.kind=AI_SKILL,.detail=SKILL_REPAIR,
            .object=s->weapon,.cost=4,.utility=8,.once=true});
    if (affordable(s,4) && s->enemy_count && tech_skill_training_get(actor,TECH_SKILL_DISARM_TRAPS)>=TRAINING_EXPERT) {
        int64_t loc;
        int dir=location_rot(s->origin,position(s->enemies[s->focus]));
        if (location_in_dir(s->origin,dir,&loc)) {
            int64_t trap=get_trap_at_location(loc);
            if (trap && trap_is_spotted(actor,trap) && tech_skill_effectiveness(actor,TECH_SKILL_DISARM_TRAPS,trap)>=85)
                ai_offer(&s->field.options[0],(AiAction){.kind=AI_SKILL,.detail=SKILL_DISARM_TRAPS,
                    .object=trap,.cost=4,.utility=6,.once=true});
        }
    }
    if ((!s->weapon || (s->weapon_count && !s->weapons[0].item)) && !critter_is_monstrous(actor)
        && (!s->profile.ally || settings_get_value(&settings,MODERN_FOLLOWER_AUTO_PICKUP_KEY))) {
        ObjectList list;
        ai_objects_in_radius(actor,1,&list,OBJ_TM_WEAPON|OBJ_TM_AMMO);
        for (ObjectNode* n=list.head; n && !expired(s); n=n->next) {
            int64_t item=n->obj;
            if (protected_item(item) || (obj_field_int32_get(item,OBJ_F_ITEM_FLAGS)&OIF_NO_NPC_PICKUP)
                || (obj_field_int32_get(item,OBJ_F_FLAGS)&(OF_OFF|OF_INVENTORY|OF_DESTROYED|OF_DONTDRAW))
                || !clear_shot(actor,s->origin,position(item))) continue;
            if (obj_field_int32_get(item,OBJ_F_TYPE)==OBJ_TYPE_AMMO) {
                if (!s->weapon || item_weapon_ammo_type(s->weapon)!=obj_field_int32_get(item,OBJ_F_AMMO_TYPE)) continue;
            } else if (sub_464D20(item,ITEM_INV_LOC_WEAPON,actor)!=ITEM_CANNOT_OK) continue;
            ai_offer(&s->field.options[0],(AiAction){.kind=AI_PICK,.object=item,.cost=1,.utility=9,.once=true});
        }
        object_list_destroy(&list);
    }
}

static void build_options(AiWorldSnapshot* s)
{
    int64_t actor=s->profile.actor;
    int count=obj_field_int32_get(actor,OBJ_F_CRITTER_INVENTORY_NUM);
    inventory_weapon(s,s->weapon);
    for (int i=0;i<count && !expired(s);i++) {
        int64_t item=obj_arrayfield_handle_get(actor,OBJ_F_CRITTER_INVENTORY_LIST_IDX,i);
        if (item && item!=s->weapon && obj_field_int32_get(item,OBJ_F_TYPE)==OBJ_TYPE_WEAPON)
            inventory_weapon(s,item);
    }
    if (!s->weapon_count && s->weapon) inventory_weapon(s,0);
    if (!s->weapon_count) s->range=1;
    if (s->iq>=5 && magictech_spells) {
        for (int i=0;i<SPELL_COUNT;i++) {
            if (roles[i]==ATTACK && spell_is_known(actor,i) && spell_cast_cost(i,actor)<s->fatigue)
                s->range=SDL_max(s->range,magictech_get_range(i));
        }
    }
    /* Keep an immediately usable attack even if movement exhausts the
     * budget. In turn-based combat an empty plan ends the actor's turn. */
    if (s->enemy_count) {
        s->tiles[0]=s->origin;
        for (int w=0;w<s->weapon_count && (!w || !expired(s));w++)
            attacks(s,0,s->focus,&s->weapons[w]);
    }
    positions(s);
    for (int t=0;t<s->field.positions && !expired(s);t++) {
        for (int j=0;j<s->enemy_count && !expired(s);j++) {
            if (!t && j==s->focus) continue;
            for (int w=0;w<s->weapon_count && !expired(s);w++)
                attacks(s,t,j,&s->weapons[w]);
        }
    }
    if (s->profile.detached || expired(s)) return;
    bool use_supplies=!s->realtime || s->now>=s->history->supplies_until;
    if (use_supplies) field_skills(s);
    for (int i=0;use_supplies && i<count && !expired(s);i++) {
        int64_t item=obj_arrayfield_handle_get(actor,OBJ_F_CRITTER_INVENTORY_LIST_IDX,i);
        if (item && item!=s->weapon) supplies(s,item);
    }
    if (magictech_spells) {
        for (int spell=0; spell<SPELL_COUNT && !expired(s); spell++)
            if (spell_is_known(actor,spell)) spell_choices(s,spell,0);
    }
}

static bool commit(AiWorldSnapshot* s, AiAction a)
{
    int64_t actor=s->profile.actor,owner=0;
    if (!can_act(s) || (!s->realtime && combat_action_points_get()<a.cost) || (a.object && !obj_handle_is_valid(a.object))
        || (a.item && (!obj_handle_is_valid(a.item) || !item_parent(a.item,&owner) || owner!=actor))) return false;
    if ((a.kind==AI_CAST || a.kind==AI_USE) && a.detail>=0 && a.detail<SPELL_COUNT
        && (roles[a.detail]==WALL || roles[a.detail]==CLOUD)) {
        s->history->placed_field=true;
        if (s->realtime) s->history->field_until=s->now+4000;
    }
    switch (a.kind) {
    case AI_TURN:
        return anim_goal_rotate(actor,a.detail);
    case AI_HIT:
        if (!seen(actor,a.object) || critter_is_dead(a.object)) return false;
        if (s->weapon!=a.item) {
            if (a.item) {
                if (protected_item(a.item) || !item_wield_set(a.item,ITEM_INV_LOC_WEAPON)) return false;
            } else if (protected_item(s->weapon) || !sub_464C50(actor,ITEM_INV_LOC_WEAPON)) return false;
            if (!can_act(s) || !obj_handle_is_valid(a.object)) return false;
            s->history->switched=true;
            if (s->realtime) s->history->weapon_until=s->now+1200;
        }
        return anim_goal_attack_aimed(actor,a.object,s->profile.sound,a.detail,s->realtime);
    case AI_MOVE:
        if (location_dist(s->origin,a.location)!=1 || terrain(s,a.location)>=1000) return false;
        if (!expired(s) && s->tiles[a.destination]!=a.location) {
            AnimPath path;
            int64_t loc=s->origin;
            if (anim_preview_path(actor,s->tiles[a.destination],false,&path)
                && path.max>0 && path.max<=MAX_STEPS && path.max*s->step+(s->realtime?0:2+s->step)<=a.cost) {
                for (int i=0;i<path.max;i++) {
                    int64_t next;
                    if (!location_in_dir(loc,path.rotations[i],&next) || terrain(s,next)>0) break;
                    loc=next;
                    if (loc==s->tiles[a.destination]) a.location=loc;
                }
            }
        }
        if (!(s->run ? anim_goal_run_to_tile(actor,a.location) : anim_goal_walk_to_tile(actor,a.location)))
            return false;
        if (s->history->actor==actor) {
            s->history->previous=s->origin;
            s->history->destination=a.location;
        }
        return true;
    case AI_CAST: {
        MagicTechInvocation cast={0};
        magictech_invocation_init(&cast,actor,a.detail);
        if (a.object) sub_4440E0(a.object,&cast.target_obj);
        else cast.target_loc=a.location;
        /* The native run path already checks the invocation, including the
         * aptitude roll. Do not check it twice. */
        if (a.object==actor && roles[a.detail]==BOOST && magictech_spells[a.detail].maintenance.period>0) {
            s->history->upkeep_spell=a.detail;
            s->history->upkeep_id=-1;
        }
        magictech_invocation_run(&cast);
        return obj_handle_is_valid(actor) && sub_423300(actor,NULL);
    }
    case AI_THROW:
        return anim_goal_throw_item_ex(actor,a.item,a.location,s->realtime);
    case AI_USE:
        return a.object ? anim_goal_use_item_on_obj(actor,a.object,a.item,0)
                        : anim_goal_use_item_on_loc(actor,a.location,a.item,0);
    case AI_SKILL:
        if (a.detail==SKILL_DISARM_TRAPS) return skill_disarm_trap(actor,1,a.object);
        return anim_goal_use_skill_on(actor,a.object,a.item,a.detail,0);
    case AI_PICK:
        return item_check_insert(a.object,actor,NULL)==ITEM_CANNOT_OK && anim_goal_pickup_item(actor,a.object);
    default: return false;
    }
}

/* A pursuer can pass forever once its last sighting expires. Look behind
 * without consulting the unseen target. Perception runs again next heartbeat. */
static void check_realtime_idle(AiWorldSnapshot* s, AiPlan* plan)
{
    if (!s->realtime) return;
    AiMemory* m=s->history;
    if (plan->first.kind!=AI_PASS) {
        m->next_idle_check=0;
        return;
    }
    if (!m->next_idle_check) {
        m->idle_since=s->now;
        m->next_idle_check=s->now+2500;
        return;
    }
    if (s->now<m->next_idle_check) return;
    if (!s->enemy_count) {
        // anim_goal_rotate ignores requests while a fidget is playing.
        if (sub_423300(s->profile.actor,NULL)) return;
        int facing=tig_art_id_rotation_get(obj_field_int32_get(s->profile.actor,OBJ_F_CURRENT_AID));
        plan->first=(AiAction){.kind=AI_TURN,.detail=(facing+4)%8};
    }
    m->next_idle_check=s->now+5000;
    char line[192];
    snprintf(line,sizeof(line),"time_ms=%llu actor_slot=%d side=%s idle_ms=%llu enemies=%d tiles=%d sequences=%d action=%s",
        (unsigned long long)s->now,(int)(m-memory),s->profile.ally?"ally":"enemy",
        (unsigned long long)(s->now-m->idle_since),s->enemy_count,s->field.positions,plan->evaluated,
        s->enemy_count?"pass":"look_behind");
    modern_diagnostic_log_append("ArcanumModern/expert-idle.log",
        "ArcanumModern/expert-idle.previous.log",line);
}

static void trace_decision(const AiWorldSnapshot* s, AiPlan plan, bool accepted, Uint64 planning_ms)
{
    if (!s->realtime && SDL_getenv("ARCANUM_TACTICAL_TRACE")) {
        tig_debug_printf("Tactical Expert: actor_slot=%d tiles=%d sequences=%d action=%d target=%d destination=%d "
            "detail=%d cost=%d score=%d started=%d planning_ms=%llu budget_ms=%d\n",
            (int)(s->history-memory),s->field.positions,plan.evaluated,plan.first.kind,
            plan.first.target,plan.first.destination,plan.first.detail,plan.first.cost,plan.score,accepted,
            (unsigned long long)planning_ms,s->budget_ms);
    }
    const char* trace=SDL_getenv("ARCANUM_EXPERT_TRACE");
    if (!trace || strcmp(trace,"1")) return;
    Uint64 elapsed=SDL_GetTicks()-s->started;
    const char* path="ArcanumModern/expert-ai.log";
    FILE* log=fopen(path,"ab+");
    if (!log) return;
    if (fseek(log,0,SEEK_END)==0 && ftell(log)>=1024*1024) {
        fclose(log);
        remove("ArcanumModern/expert-ai.previous.log");
        if (rename(path,"ArcanumModern/expert-ai.previous.log")!=0) return;
        log=fopen(path,"ab");
        if (!log) return;
    }
    const char* kinds[]={"pass","move","attack","spell","use","throw","skill","pickup","turn"};
    if (s->realtime) fprintf(log,"mode=real_time time_ms=%llu ",(unsigned long long)s->now);
    else fprintf(log,"round=%d ap=%d ",s->round,s->points);
    bool limited=planning_ms >= (Uint64)s->budget_ms;
    fprintf(log,"side=%s actor_slot=%d depth=%d enemies=%d tiles=%d sequences=%d choice=%s detail=%d cost=%d "
        "score=%d outcome=%s budget_ms=%d planning_ms=%llu flood_limited=%d ms=%llu",
        s->profile.ally?"ally":"enemy",(int)(s->history-memory),s->depth,s->enemy_count,s->field.positions,
        plan.evaluated,kinds[plan.first.kind],plan.first.detail,plan.first.cost,plan.score,
        accepted?"started":plan.first.kind?"rejected":limited?"budget":"no_gain",
        s->budget_ms,(unsigned long long)planning_ms,s->flood_limited,(unsigned long long)elapsed);
    if (s->regroup_distance) fprintf(log," regroup_distance=%d",s->regroup_distance);
    for (int i=0;i<s->field.options[0].count && i<3;i++) {
        AiAction a=s->field.options[0].actions[i];
        fprintf(log," %s=%d",kinds[a.kind],ai_gain(a));
    }
    fputc('\n',log);
    fclose(log);
}

void expert_ai_act(const AiActorProfile* profile)
{
    int64_t actor=profile->actor;
    AiWorldSnapshot s={0};
    s.profile=*profile;
    s.realtime=combat_realtime_active();
    if (!actor || !profile->focus || !obj_handle_is_valid(profile->focus) || !can_act(&s)
        || (s.realtime && !expert_ai_realtime_ready(actor))) return;
    s.started=SDL_GetTicks();
    s.budget_ms=s.realtime ? 4 : 16;
    s.heard_direction=-1;
    s.origin=position(actor);
    s.history=recall(actor,true);
    if (s.realtime) {
        s.now=combat_clock_ms();
        /* Claim this decision before invoking any callback that can trigger
         * a second ai_process (damage, a miss, or a nearby alert). */
        s.history->next_decision=s.now+125;
        s.history->switched=s.history->weapon_until>s.now;
        s.history->placed_field=s.history->field_until>s.now;
        if (s.now>=s.history->retreat_until) s.history->previous=0;
        if (s.now>=s.history->seen_until) s.history->last_seen=0;
        s.history->destination=0;
    } else {
        s.round=combat_turn_based_turn_get();
        s.points=combat_action_points_get();
        if (s.history->round!=s.round) {
            s.history->round=s.round;
            s.history->healed=0;
            s.history->previous=s.history->destination=0;
            s.history->points=s.history->stalls=0;
            s.history->switched=false;
            s.history->placed_field=false;
        }
        if (s.history->points==s.points && ++s.history->stalls>1) return;
        if (s.history->points!=s.points) s.history->stalls=0;
        s.history->points=s.points;
    }
    if (s.history->focus!=profile->focus) {
        s.history->focus=profile->focus;
        s.history->next_idle_check=0;
        s.history->last_seen=0;
    }
    unsigned flags=obj_field_int32_get(actor,OBJ_F_CRITTER_FLAGS);
    s.animal=(flags&OCF_ANIMAL)!=0;
    s.mechanical=(flags&OCF_MECHANICAL)!=0;
    s.nonlethal=(flags&OCF_NON_LETHAL_COMBAT)!=0;
    s.root=(obj_field_int32_get(actor,OBJ_F_SPELL_FLAGS)&OSF_ENTANGLED)!=0;
    s.fatigue=critter_fatigue_current(actor);
    if (s.fatigue>0 && !profile->detached) {
        int ids[32], spells[32];
        int n=modern_maintained_spells(actor,ids,spells,32);
        s.maintained=n;
        for (int i=0;i<n;i++) {
            s.reserve+=SDL_max(0,spell_maintain_cost(spells[i],actor,NULL));
            if (spells[i]==s.history->upkeep_spell && s.history->upkeep_id<0)
                s.history->upkeep_id=ids[i];
        }
        /* Only release a self-buff started by this AI during this fight. */
        if (s.reserve>0 && s.fatigue<=s.reserve+1 && s.history->upkeep_id>=0) {
            MagicTechRunInfo* run;
            if (magictech_id_to_run_info(s.history->upkeep_id,&run)
                && run->parent_obj.obj==actor && run->target_obj.obj==actor
                && run->action==MAGICTECH_ACTION_MAINTAIN && run->spell==s.history->upkeep_spell) {
                int id=s.history->upkeep_id;
                s.history->upkeep_spell=s.history->upkeep_id=-1;
                magictech_interrupt(id);
                if (!can_act(&s) || !obj_handle_is_valid(profile->focus)) return;
                s.fatigue=critter_fatigue_current(actor);
                s.maintained--;
            }
        }
    }
    s.run=s.fatigue>8 && critter_encumbrance_level_get(actor)<ENCUMBRANCE_LEVEL_SIGNIFICANT
        && (!critter_is_concealed(actor) || basic_skill_training_get(actor,BASIC_SKILL_PROWLING)>=TRAINING_MASTER);
    s.step=s.run?1:2;
    s.iq=stat_level_get(actor,STAT_INTELLIGENCE);
    s.depth=s.animal?2:s.iq>=12?4:s.iq>=7?3:s.iq>=4?2:1;
    if (s.realtime) s.depth=SDL_min(2,s.depth);
    s.fire=SDL_clamp(object_get_resistance(actor,RESISTANCE_TYPE_FIRE,false),0,100);
    s.weapon=item_wield_get(actor,ITEM_INV_LOC_WEAPON);
    s.friends[s.friend_count++]=actor;
    perceive(&s,profile->focus);
    ObjectList list;
    if (s.realtime) {
        /* No initiative list exists outside turns. Keep the legal focus
         * first, then consider visible participants and nearby companions. */
        ai_objects_in_radius(actor,20,&list,OBJ_TM_CRITTER);
        for (ObjectNode* n=list.head;n && !expired(&s);n=n->next) {
            int64_t obj=n->obj;
            if (obj==profile->focus || obj==actor || critter_is_dead(obj)) continue;
            if (combat_critter_is_combat_mode_active(obj) || (profile->ally && expert_ai_in_party(obj))
                || (obj_field_int32_get(obj,OBJ_F_TYPE)==OBJ_TYPE_NPC && ai_is_fighting(obj)))
                perceive(&s,obj);
        }
        object_list_destroy(&list);
    } else {
        int64_t actors[128];
        int count=combat_visibility_actors(actors,128);
        for (int i=0;i<count && !expired(&s);i++) if (actors[i]!=profile->focus) perceive(&s,actors[i]);
    }
    ai_objects_in_radius(actor,10,&list,OBJ_TM_SCENERY);
    for (ObjectNode* n=list.head;n && s.incoming<8;n=n->next) {
        if (obj_field_int32_get(n->obj,OBJ_F_DESCRIPTION)==BP_LIT_DYNAMITE && seen(actor,n->obj))
            s.explosives[s.incoming++]=position(n->obj);
    }
    object_list_destroy(&list);
    if (s.profile.ally && !s.profile.detached) {
        /* Fallen followers leave the turn order. Only consider our own party. */
        ai_objects_in_radius(actor,12,&list,OBJ_TM_CRITTER);
        for (ObjectNode* n=list.head;n && s.friend_count<MAX_ALLIES && !expired(&s);n=n->next) {
            if (n->obj!=actor && critter_is_dead(n->obj) && expert_ai_in_party(n->obj) && seen(actor,n->obj))
                s.friends[s.friend_count++]=n->obj;
        }
        object_list_destroy(&list);
    }
    coordinate(&s);
    build_options(&s);
    AiPlan plan=s.realtime ? ai_realtime_search(&s.field,s.fatigue,s.depth)
                           : ai_search(&s.field,s.points,s.fatigue,s.depth);
    if (!s.enemy_count && s.heard_direction>=0 && (!plan.first.kind || (plan.first.kind==AI_MOVE && !s.regroup_distance)))
        plan.first=(AiAction){.kind=AI_TURN,.detail=s.heard_direction};
    check_realtime_idle(&s,&plan);
    if (plan.first.kind==AI_HIT || plan.first.kind==AI_THROW || (plan.first.kind==AI_CAST && plan.first.damage)) {
        int64_t target=s.enemies[plan.first.target];
        if (target!=s.history->target) s.history->type=-1;
        s.history->target=target;
        if (target==profile->focus) s.history->last_seen=position(target);
    }
    Uint64 planning_ms=SDL_GetTicks()-s.started;
    bool accepted=commit(&s,plan.first);
    /* A remedy can still be resolving when the next decision starts.
     * Do not follow it with an emergency cast on the same patient. */
    if (accepted && s.history->actor==actor
        && ((plan.first.kind==AI_USE && restorative(plan.first.detail))
            || (plan.first.kind==AI_SKILL && plan.first.detail==SKILL_HEAL))
        && party_heal(actor,plan.first.object)
        && magictech_target_resistance(plan.first.object)>=AI_HEAL_RISK) {
        s.history->healed=plan.first.object;
        s.history->heal_until=s.now+1600;
    }
    if (s.realtime && s.history->actor==actor) {
        AiMoveKind kind=plan.first.kind;
        if (accepted) {
            s.history->active_until=s.now+1000;
            if (kind==AI_MOVE) s.history->retreat_until=s.now+950;
            if (kind==AI_USE || kind==AI_PICK || kind==AI_SKILL || kind==AI_THROW)
                s.history->supplies_until=s.now+850;
            if (kind==AI_CAST) {
                s.history->next_decision=s.now+350;
                if (roles[plan.first.detail]==RESTORE) {
                    s.history->healed=plan.first.object;
                    s.history->heal_until=s.now+1600;
                }
            }
        } else {
            s.history->destination=0;
            s.history->next_decision=s.now+250;
        }
    }
    trace_decision(&s,plan,accepted,planning_ms);
}
