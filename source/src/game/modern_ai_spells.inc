/* Every college in spell.h, five ranks per line. Manual effects can change
 * quest state, consume a corpse, remove loot or initiate travel. */
typedef enum AiSpellRole {
    MANUAL, UTILITY, ATTACK, CONTROL, BOOST, SUMMON, WALL, CLOUD, RESTORE,
    CURE, REVIVE, DISPEL, LIGHT, REVEAL, DRAIN, DESTROY
} AiSpellRole;
static const AiSpellRole roles[] = {
    CONTROL, MANUAL, CONTROL, MANUAL, MANUAL,
    UTILITY, UTILITY, UTILITY, REVEAL, UTILITY,
    BOOST, ATTACK, CONTROL, BOOST, SUMMON,
    BOOST, ATTACK, WALL, BOOST, SUMMON,
    BOOST, WALL, ATTACK, BOOST, SUMMON,
    BOOST, CLOUD, ATTACK, BOOST, SUMMON,
    BOOST, ATTACK, WALL, ATTACK, DESTROY,
    MANUAL, CONTROL, CONTROL, CONTROL, CONTROL,
    BOOST, DISPEL, BOOST, CONTROL, BOOST,
    BOOST, CONTROL, CONTROL, CONTROL, CONTROL,
    CONTROL, CONTROL, CONTROL, SUMMON, RESTORE,
    ATTACK, MANUAL, SUMMON, MANUAL, ATTACK,
    RESTORE, CURE, RESTORE, BOOST, REVIVE,
    LIGHT, CONTROL, BOOST, SUMMON, BOOST,
    CONTROL, SUMMON, SUMMON, SUMMON, SUMMON,
    MANUAL, CONTROL, BOOST, CONTROL, BOOST,
};
static_assert(SDL_arraysize(roles)==SPELL_COUNT, "Classify each spell");

static int count_in_area(const AiWorldSnapshot* s, int64_t loc, int radius)
{
    int hits=0;
    for (int i=0; i<s->enemy_count; i++)
        if (location_dist(position(s->enemies[i]),loc)<=radius) hits++;
    return hits;
}

static int aid_value(const AiWorldSnapshot* s, int64_t target, AiSpellRole role)
{
    bool dead=critter_is_dead(target);
    if (role==REVIVE) return dead && expert_ai_in_party(target)==s->profile.ally ? 42 : 0;
    if (dead) return 0;
    int hp=health(target);
    if (role==RESTORE) {
        if (s->history->healed==target && (!s->realtime || s->now<s->history->heal_until)) return 0;
        if (obj_field_int32_get(target,OBJ_F_CRITTER_FLAGS)&(OCF_MECHANICAL|OCF_UNDEAD)) return 0;
        return hp<75 ? (100-hp)/3+(hp<30?22:0)+s->profile.healing/12 : 0;
    }
    if (role==CURE) return stat_level_get(target,STAT_POISON_LEVEL)>0 ? 20 : 0;
    if (role==DRAIN) return critter_fatigue_current(target)<critter_fatigue_max(target)/3 ? 18 : 0;
    if (role==DISPEL) return obj_field_int32_get(target,OBJ_F_SPELL_FLAGS)&(OSF_ENTANGLED|OSF_SHRUNK|OSF_BONDS_OF_MAGIC) ? 27 : 0;
    if (role==REVEAL) return !s->enemy_count ? 10 : 0;
    if (role==LIGHT) return 0;
    if (role==BOOST && s->enemy_count) return 6+s->profile.defense/12+(hp<50?5:0);
    return 0;
}

/* Evaluate the actual oriented wall footprint, including occupied gaps. */
static int wall_value(const AiWorldSnapshot* s, TargetContext* ctx, int64_t enemy, bool fire)
{
    TargetList targets={0};
    ctx->targets=&targets;
    if (!target_preview(ctx,true)) return 0;
    int score=0;
    int64_t enemy_loc=position(enemy);
    for (int j=0; j<targets.cnt; j++) {
        int64_t loc=targets.entries[j].loc;
        if (!loc || loc==s->origin) return 0;
        for (int i=1;i<s->friend_count;i++)
            if (loc==position(s->friends[i])) return 0;
        if (fire && (!safe_area(s,loc,1,s->origin) || get_fire_at_location(loc))) return 0;
        if (location_dist(loc,enemy_loc)<=1) score+=fire?10:4;
        if (location_dist(loc,s->origin)<=1) score-=10;
    }
    if (s->range<=1 && !fire) score-=8;
    return score;
}

static int spell_power(const MagicTechInfo* info)
{
    const MagicTechComponentList* list=&info->components[MAGICTECH_ACTION_BEGIN];
    int total=0;
    for (int j=0;j<list->cnt;j++) {
        const MagicTechComponentInfo* c=&list->entries[j];
        if (c->type==MTC_DAMAGE)
            total+=SDL_clamp((c->data.damage.damage_min+c->data.damage.damage_max)/2,0,45);
    }
    return total?total:10;
}

static void spell_option(AiWorldSnapshot* s, int spell, int64_t item, int cost, AiSpellRole role,
    int tile, int64_t target, int64_t loc, int enemy)
{
    int64_t actor=s->profile.actor, from=s->tiles[tile];
    MagicTechInfo* info=&magictech_spells[spell];
    TargetParams params=info->target_params[MAGICTECH_ACTION_BEGIN];
    if (target && target!=actor) loc=position(target);
    if (target==actor) loc=from;
    if (!loc || location_dist(from,loc)>magictech_get_range(spell) || !clear_shot(actor,from,loc)) return;
    if (target && magictech_is_under_influence_of(target,spell)) return;
    TargetContext ctx={0};
    target_context_init(&ctx,NULL,actor);
    ctx.params=&params;
    ctx.source_loc=from;
    ctx.target_loc=ctx.orig_target_loc=loc;
    ctx.target_obj=ctx.orig_target_obj=target;
    int value=0, damage=0;
    int radius=SDL_clamp(params.radius,0,20);
    if (role==WALL) {
        if (radius>8) return;
        value=wall_value(s,&ctx,s->enemies[enemy],spell==SPELL_WALL_OF_FIRE);
    } else {
        if (!target_preview(&ctx,false)) return;
        if (role==SUMMON) {
            if (terrain(s,loc)>0 || !s->enemy_count) return;
            value=16+(s->enemy_count>s->friend_count?7:0);
        } else if (role==CLOUD) {
            if (s->range>1 || health(actor)>55) return;
            value=12;
        } else if (role==ATTACK || role==CONTROL || role==DESTROY || role==LIGHT) {
            if (!s->enemy_count) return;
            int64_t foe=s->enemies[enemy];
            int hits=radius ? count_in_area(s,loc,radius) : 1;
            if (!hits || (radius && !safe_area(s,loc,radius,target==actor?0:from))) return;
            if (role==LIGHT) {
                if ((sub_4D9240(loc,0,0)&255)>75 || critter_has_dark_sight(actor)) return;
                value=6+s->allies_near*2;
            } else if (role==CONTROL) {
                if (obj_field_int32_get(foe,OBJ_F_CRITTER_FLAGS)&(OCF_STUNNED|OCF_PARALYZED)) return;
                if (spell==SPELL_DISARM && !item_wield_get(foe,ITEM_INV_LOC_WEAPON)) return;
                value=6+s->field.threat[enemy]+(hits-1)*7;
            } else {
                if (spell==SPELL_POISON_VAPOURS &&
                    (obj_field_int32_get(foe,OBJ_F_CRITTER_FLAGS)&(OCF_UNDEAD|OCF_MECHANICAL))) return;
                damage=spell_power(info);
                value=(hits-1)*damage/2;
            }
            if (obj_field_int32_get(foe,OBJ_F_SPELL_FLAGS)&OSF_FULL_REFLECTION) return;
        } else {
            if (!target) return;
            value=aid_value(s,target,role);
            if (value && spell==SPELL_MAJOR_HEALING && health(target)<40) value+=8;
            if (value && spell==SPELL_HASTEN) value+=7;
            if (value && role==RESTORE) value=value*ai_healing_weight(actor,target,spell)/100;
        }
    }
    if (value<=0 && !damage) return;
    if (info->maintenance.period>0) value-=info->maintenance.cost;
    if (item) value-=3;
    if (cost && s->fatigue-s->reserve-cost < 5) value-=12;
    ai_offer(&s->field.options[tile],(AiAction){.kind=item?AI_USE:AI_CAST,.item=item,.object=target,
        .location=loc,.target=enemy,.detail=spell,.cost=4,.damage=damage,.utility=value,
        .fatigue=cost,.once=item || role!=ATTACK || radius>0});
}

static void spell_choices(AiWorldSnapshot* s,int spell,int64_t item)
{
    int64_t actor=s->profile.actor;
    if (spell<0 || spell>=MT_SPELL_COUNT || !magictech_spells || !affordable(s,4)) return;
    MagicTechInfo* info=&magictech_spells[spell];
    if (!magictech_is_enabled(spell)) return;
    AiSpellRole role=MANUAL;
    if (spell<SPELL_COUNT) role=roles[spell];
    else if (item) {
        if (info->ai.healing_light>=0 || info->ai.healing_medium>=0 || info->ai.healing_heavy>=0) role=RESTORE;
        else if (info->ai.cure_poison>=0) role=CURE;
        else if (info->ai.fatigue_recover>=0) role=DRAIN;
        else if (info->ai.offensive>=0) role=ATTACK;
        else if (info->ai.defensive1>=0) role=BOOST;
    }
    if (role==MANUAL || role==UTILITY || (role==DESTROY && s->profile.ally)) return;
    int cost=0;
    if (!item) {
        if (s->iq<spell_min_intelligence(spell) || stat_level_get(actor,STAT_WILLPOWER)<spell_min_willpower(spell)
            || (obj_field_int32_get(actor,OBJ_F_SPELL_FLAGS)&OSF_BONDS_OF_MAGIC)
            || !modern_spell_resources(actor,spell,&cost) || cost+s->reserve>=s->fatigue) return;
        if ((obj_field_int32_get(actor,OBJ_F_NPC_FLAGS)&ONF_CAST_HIGHEST)
            && spell_college_level_get(actor,COLLEGE_FROM_SPELL(spell))+5*COLLEGE_FROM_SPELL(spell)-1!=spell) return;
    }
    if (info->maintenance.period>0) {
        int drain=spell<SPELL_COUNT?spell_maintain_cost(spell,actor,NULL):info->maintenance.cost;
        if (s->maintained>=s->iq/4 || sub_450B40(actor)<=0 || s->fatigue-s->reserve-cost<=drain+1) return;
    }
    uint64_t tgt=info->target_params[0].tgt;
    if (role==WALL || role==SUMMON || role==CLOUD) {
        if (role!=SUMMON && s->history->placed_field) return;
        if (!s->enemy_count || (role==SUMMON && critter_num_followers(actor,false)>0)) return;
        int64_t enemy=position(s->enemies[s->focus]);
        for (int r=0;r<8 && !expired(s);r++) {
            int64_t loc;
            if (location_in_dir(enemy,r,&loc) && loc!=s->origin)
                spell_option(s,spell,item,cost,role,0,0,loc,s->focus);
        }
        return;
    }
    bool offense=role==CONTROL || role==ATTACK || role==DESTROY || role==LIGHT;
    int count=offense?s->enemy_count:s->friend_count;
    for (int i=0;i<count && !expired(s);i++) {
        int64_t target=offense?s->enemies[i]:s->friends[i];
        if (tgt&(TGT_SELF|TGT_OBJ_SELF)) target=actor;
        if (!offense && !aid_value(s,target,role)) continue;
        bool ground=(tgt&TGT_TILE) && !(tgt&TGT_OBJECT);
        int64_t loc=position(target);
        for (int t=0;t<s->field.positions && !expired(s);t++) {
            if (!affordable(s,s->field.travel[t].cost+4)) continue;
            if (t && (!offense || target==actor || item)) break;
            spell_option(s,spell,item,cost,role,t,ground?0:target,loc,offense?i:0);
        }
        if (ground && offense && info->target_params[0].radius>0) {
            for (int r=0;r<8 && !expired(s);r++) {
                int64_t offset;
                if (location_in_dir(loc,r,&offset) && count_in_area(s,offset,info->target_params[0].radius)>1)
                    spell_option(s,spell,item,cost,role,0,0,offset,i);
            }
        }
        if (tgt&(TGT_SELF|TGT_OBJ_SELF)) break;
    }
}
