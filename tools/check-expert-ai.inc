/* Linked with the engine and modern UI by build-companion-ai-check.py.
 * Each combat runs on a fresh starting map in a marked disposable copy. */
#include "game/random.h"
#include "game/modern_combat_ai.h"

static void check_expert_shot(int64_t actor,int64_t victim,int64_t weapon)
{
    SkillInvocation preview={0};
    skill_invocation_init(&preview);
    preview.source.obj=actor;
    preview.target.obj=victim;
    preview.item.obj=weapon;
    preview.skill=item_weapon_skill(weapon);
    SkillInvocation native=preview;
    random_seed(1234);
    int expected=random_rand();
    random_seed(1234);
    int estimate=skill_difficulty_at(&preview,obj_field_int64_get(actor,OBJ_F_LOCATION));
    assert(random_rand()==expected);
    int actual=skill_invocation_difficulty(&native);
    /* A forecast cannot read the target's hidden armor class. */
    assert(estimate-preview.result_armor_penalty==actual-native.result_armor_penalty);
    assert(preview.flags==native.flags);
}

static void check_expert_resume(int64_t pc)
{
    assert(combat_turn_based_whos_turn_get()==pc);
    int points=combat_action_points_get(),round=combat_turn_based_turn_get();
    char slot[9],path[32];
    for(int i=0;;i++){
        assert(i<1000);
        snprintf(slot,sizeof(slot),"SlotE%03d",i);
        snprintf(path,sizeof(path),"save\\%s.tfai",slot);
        if(tig_file_exists(path,NULL))continue;
        snprintf(path,sizeof(path),"save\\%s.tfaf",slot);
        if(!tig_file_exists(path,NULL))break;
    }
    assert(gamelib_save(slot,"Expert AI fixture"));
    settings_set_value(&settings,MODERN_ALLY_AI_KEY,0);
    settings_set_value(&settings,MODERN_ENEMY_AI_KEY,0);
    /* First load with Classic, then replay the same decision at two zooms. */
    for(int i=0;i<3;i++){
        settings_set_value(&settings,MODERN_ALLY_AI_KEY,i!=0);
        assert(gamelib_load(slot));
        sub_5412D0();
        assert(combat_turn_based_is_active());
        assert(combat_turn_based_whos_turn_get()==player_get_local_pc_obj());
        assert(combat_action_points_get()==points && combat_turn_based_turn_get()==round);
        assert(settings_get_value(&settings,MODERN_ALLY_AI_KEY)==(i!=0));
        assert(!settings_get_value(&settings,MODERN_ENEMY_AI_KEY));
        if(!i)continue;
        int64_t followers[8];
        assert(modern_followers_get(followers,8)>0);
        combat_companion_ai_set(true);
        combat_companion_ai_sync();
        world_zoom=i==1 ? 1.0f : 1.5f;
        world_zoom_sync();
        random_seed(1234);
        combat_turn_based_whos_turn_set(followers[0]);
        assert(sub_423300(followers[0],NULL));
    }
}

static void create_expert_fixture(void)
{
    int start=map_by_type(MAP_TYPE_START_MAP);char* name;int64_t x,y;
    assert(map_get_name(start,&name)&&map_get_starting_location(start,&x,&y));
    assert(map_preprocess_mobile(name));char map_path[512];snprintf(map_path,sizeof(map_path),"maps\\%s",name);
    /* A fresh process must find the generated actors in the archive itself.
     * Only map data under Save\Current travels with the save. */
    assert(map_open(map_path,"Save\\Current\\expert-fixture",false));
    PlayerCreateInfo info;player_create_info_init(&info);
    info.basic_prototype=16066;info.loc=location_make(x,y);assert(player_obj_create_player(&info));
    ObjectList nearby;object_list_vicinity(info.obj,OBJ_TM_NPC,&nearby);
    for(ObjectNode* n=nearby.head;n;n=n->next)object_flags_set(n->obj,OF_OFF);
    object_list_destroy(&nearby);
    for(int dy=-48;dy<=48;dy+=8)for(int dx=-48;dx<=48;dx+=8){
        bool clear=true;
        for(int j=-4;j<=4 && clear;j++)for(int i=-2;i<=6 && clear;i++){
            int64_t loc=location_make(x+dx+i,y+dy+j);
            if(tile_is_blocking(loc,false) || object_traversal_is_blocked(info.obj,loc,5,0,NULL)
                || object_traversal_is_blocked(info.obj,loc,3,0,NULL))clear=false;
        }
        if(!clear)continue;
        sub_43E770(info.obj,location_make(x+dx,y+dy),0,0);
        ai_objects_in_radius(info.obj,14,&nearby,OBJ_TM_NPC);
        for(ObjectNode* n=nearby.head;n;n=n->next)object_flags_set(n->obj,OF_OFF);
        object_list_destroy(&nearby);
        int64_t follower;
        assert(object_create(sub_4685A0(BP_BASIC_MALE_NPC),location_make(x+dx+1,y+dy+1),&follower));
        assert(critter_follow(follower,info.obj,true));
        return;
    }
    assert(false);
}

static void check_party_healer(int64_t pc,int64_t actor,const char* mode)
{
    bool neutral=strstr(mode,"neutral")!=NULL;
    bool risk=strstr(mode,"risk")!=NULL;
    bool realtime=strstr(mode,"real")!=NULL;
    bool bandage=strstr(mode,"bandage")!=NULL;
    bool quest=strstr(mode,"quest")!=NULL;
    bool salve=quest || strstr(mode,"salve")!=NULL;
    bool stocked=strstr(mode,"stock")!=NULL;
    bool ambient=strstr(mode,"idle")!=NULL;
    bool classic=strstr(mode,"classic")!=NULL;
    settings_set_value(&settings,MODERN_ALLY_AI_KEY,!classic);
    settings_set_value(&settings,MODERN_AUTOSAVE_KEY,0);
    int64_t loc=obj_field_int64_get(actor,OBJ_F_LOCATION);
    sub_43E770(pc,location_make(LOCATION_GET_X(loc)+1,LOCATION_GET_Y(loc)),0,0);
    stat_base_set(actor,STAT_INTELLIGENCE,18);
    stat_base_set(actor,STAT_MAGICK_POINTS,1);
    stat_base_set(actor,STAT_WILLPOWER,16);
    stat_base_set(actor,STAT_DEXTERITY,14);
    spell_college_level_set(actor,COLLEGE_NECROMANTIC_WHITE,1);
    assert(spell_is_known(actor,SPELL_MINOR_HEALING));
    stat_base_set(pc,STAT_TECH_POINTS,neutral?0:risk?12:30);
    object_hp_damage_set(pc,object_hp_max(pc)-4);
    object_set_current_aid(actor,tig_art_id_rotation_set(obj_field_int32_get(actor,OBJ_F_CURRENT_AID),object_rot(actor,pc)));
    int64_t gift=0;
    if(stocked){
        /* A loaded companion can already carry a remedy. */
        for(int i=0;i<obj_field_int32_get(actor,OBJ_F_CRITTER_INVENTORY_NUM);i++){
            int64_t obj=obj_arrayfield_handle_get(actor,OBJ_F_CRITTER_INVENTORY_LIST_IDX,i);
            if(obj_field_int32_get(obj,OBJ_F_DESCRIPTION)==BP_HEALING_SALVE)gift=obj;
        }
        assert(gift);
    }
    if(bandage || salve){
        assert(object_create(sub_4685A0(bandage?BP_BANDAGES:BP_HEALING_SALVE),loc,&gift));
        assert(item_transfer(gift,actor));
        item_flags_set(gift,OIF_IDENTIFIED);
        if(quest)obj_field_int32_set(gift,OBJ_F_DESCRIPTION,30014);
        if(bandage)assert(basic_skill_points_set(actor,BASIC_SKILL_HEAL,4)==4);
    }
    int charges=bandage?obj_field_int32_get(gift,OBJ_F_GENERIC_USAGE_COUNT_REMAINING):0;
    int fatigue=critter_fatigue_current(actor);
    int cost=spell_cast_cost(SPELL_MINOR_HEALING,actor);
    int resistance=magictech_target_resistance(pc);
    printf("Healer %s resistance=%d\n",mode,resistance);
    assert(resistance==(neutral?0:risk?66:100));
    random_seed(1234);
    if(ambient){
        ai_process(actor);
    }else{
        int64_t enemy;
        assert(object_create(sub_4685A0(BP_BASIC_MALE_NPC),location_make(LOCATION_GET_X(loc)+4,LOCATION_GET_Y(loc)-1),&enemy));
        if(realtime)assert(sub_4B6C90(false));
        combat_critter_activate_combat_mode(pc);
        if(realtime){
            assert(combat_realtime_active());
            /* Keep melee and running costs out of the fatigue measurement. */
            obj_field_int32_set(actor,OBJ_F_SPELL_FLAGS,obj_field_int32_get(actor,OBJ_F_SPELL_FLAGS)|OSF_ENTANGLED);
            ai_timeevent_clear(enemy);
            ai_timeevent_clear(actor);
            ai_target_lock(actor,enemy);
            sub_4AD790(actor,0);
        }else{
            combat_companion_ai_set(true);
            combat_companion_ai_sync();
            ai_target_lock(actor,enemy);
            combat_turn_based_whos_turn_set(actor);
        }
    }
    for(int i=0;i<380 && (ambient || realtime ? i<100 : combat_turn_based_whos_turn_get()==actor);i++){
        modern_ui_tick();tig_ping();gamelib_ping();SDL_Delay(16);
    }
    int spent=fatigue-critter_fatigue_current(actor);
    printf("Healer result hp=%d fatigue spent=%d cost=%d\n",object_hp_current(pc),spent,cost);
    if(quest){
        int64_t owner=0;
        assert(obj_handle_is_valid(gift) && item_parent(gift,&owner) && owner==actor);
        assert(object_hp_current(pc)==4 && spent<=0);
    }
    else if(bandage){
        /* The native Heal roll can fail. A charge is spent on either outcome. */
        assert(charges>0 && spent<=0);
        assert(!obj_handle_is_valid(gift) || obj_field_int32_get(gift,OBJ_F_GENERIC_USAGE_COUNT_REMAINING)<charges);
    }
    else if(salve || stocked)assert(object_hp_current(pc)>4 && spent<=0);
    else if(neutral)assert(object_hp_current(pc)>4 && spent>=cost);
    else if(risk){
        /* Classic consumes a different sequence of rolls. Here its emergency
         * heal succeeds and lifts the patient above the critical threshold.
         * Expert gets resisted. Neither should cast a second time. */
        assert(spent==cost);
        if(classic || ambient)assert(100*object_hp_current(pc)>30*object_hp_max(pc));
        else assert(object_hp_current(pc)==4);
        assert(ai_healing_weight(actor,pc,SPELL_MINOR_HEALING)==0);
        assert(ai_healing_weight(actor,actor,SPELL_MINOR_HEALING)==100);
    }else assert(object_hp_current(pc)==4 && spent<=0);
}

static void check_expert_combat(int64_t pc)
{
    int64_t enemy=0,allies[8];
    assert(modern_followers_get(allies,8)>0);
    const char* mode=SDL_getenv("ARCANUM_CHECK_EXPERT_COMBAT");
    if(!strncmp(mode,"medic-",6)){check_party_healer(pc,allies[0],mode);return;}
    bool realtime=!strncmp(mode,"rt-",3);
    if(realtime)mode+=3;
    bool search_ally=!strcmp(mode,"search-ally");
    bool search=search_ally || !strcmp(mode,"search-enemy");
    bool duel=!strcmp(mode,"duel");
    bool handoff=!strcmp(mode,"handoff");
    bool intercept=!strcmp(mode,"intercept");
    bool splash=intercept || !strcmp(mode,"splash");
    bool grenade=splash || !strcmp(mode,"grenade");
    bool takeover=!strcmp(mode,"takeover");
    bool vanish=!strcmp(mode,"vanish");
    bool detect=!strcmp(mode,"detect");
    bool resume=!strcmp(mode,"resume");
    bool gun=takeover || detect || vanish || resume || !strcmp(mode,"gun");
    bool ally=search_ally || duel || handoff || grenade || gun || !strcmp(mode,"ally") || !strcmp(mode,"trap") || !strcmp(mode,"quest");
    bool heal=!strcmp(mode,"heal") || !strcmp(mode,"quest");
    bool hidden=!strcmp(mode,"hidden");
    bool fire=!strcmp(mode,"fire");
    bool cast=!strcmp(mode,"spell") || !strcmp(mode,"behind");
    bool ward=!strcmp(mode,"ward");
    bool wall=!strcmp(mode,"wall");
    settings_set_value(&settings,MODERN_ENEMY_AI_KEY,duel || !ally);
    settings_set_value(&settings,MODERN_ALLY_AI_KEY,ally);
    settings_set_value(&settings,MODERN_AUTOSAVE_KEY,0);
    int64_t origin=obj_field_int64_get(pc,OBJ_F_LOCATION);
    assert(object_create(sub_4685A0(BP_BASIC_MALE_NPC),location_make(LOCATION_GET_X(origin)+((grenade || duel)?6:4),LOCATION_GET_Y(origin)),&enemy));
    int64_t actor=ally?allies[0]:enemy;
    int64_t victim=ally?enemy:pc;
    int64_t start=obj_field_int64_get(actor,OBJ_F_LOCATION);
    stat_base_set(actor,STAT_INTELLIGENCE,14);
    stat_base_set(actor,STAT_DEXTERITY,14);
    stat_base_set(actor,STAT_PERCEPTION,14);
    object_set_current_aid(actor,tig_art_id_rotation_set(obj_field_int32_get(actor,OBJ_F_CURRENT_AID),object_rot(actor,victim)));
    if(cast){
        stat_base_set(actor,STAT_WILLPOWER,16);
        spell_college_level_set(actor,COLLEGE_NECROMANTIC_BLACK,1);
        assert(spell_is_known(actor,SPELL_HARM));
    }
    if(!strcmp(mode,"behind"))
        object_set_current_aid(actor,tig_art_id_rotation_set(obj_field_int32_get(actor,OBJ_F_CURRENT_AID),(object_rot(actor,victim)+4)%8));
    if(wall){
        stat_base_set(actor,STAT_WILLPOWER,16);
        spell_college_level_set(actor,COLLEGE_FIRE,2);
        obj_field_int32_set(actor,OBJ_F_NPC_FLAGS,obj_field_int32_get(actor,OBJ_F_NPC_FLAGS)|ONF_CAST_HIGHEST);
        assert(spell_is_known(actor,SPELL_WALL_OF_FIRE));
    }
    if(ward){
        stat_base_set(actor,STAT_WILLPOWER,16);
        spell_college_level_set(actor,COLLEGE_NECROMANTIC_WHITE,1);
        object_hp_damage_set(actor,object_hp_max(actor)-6);
    }
    int64_t hazard=0, gift=0;
    if(hidden)object_flags_set(victim,OF_INVISIBLE);
    if(fire || !strcmp(mode,"trap")){
        hazard=location_make(LOCATION_GET_X(origin)+2,LOCATION_GET_Y(origin));
        int64_t obj;
        assert(object_create(sub_4685A0(fire?BP_WALL_OF_FIRE:BP_MECHANICAL_TRAP),hazard,&obj));
        if(!fire){
            assert(!trap_is_spotted(actor,obj));
            object_flags_set(obj,OF_TRAP_SPOTTED);
            assert(trap_is_spotted(actor,obj) && get_trap_at_location(hazard)==obj);
        }
    }
    if(grenade){
        assert(object_create(sub_4685A0(BP_EXPLOSIVE_GRENADE),start,&gift));
        assert(item_transfer(gift,actor));
        item_flags_set(gift,OIF_IDENTIFIED);
        stat_base_set(actor,STAT_DEXTERITY,20);
        stat_base_set(actor,STAT_STRENGTH,16);
        assert(basic_skill_points_set(actor,BASIC_SKILL_THROWING,4)==4);
        if(splash && !intercept)sub_43E770(pc,location_make(LOCATION_GET_X(origin)+6,LOCATION_GET_Y(origin)+1),0,0);
    }
    if(gun || heal){
        assert(object_create(sub_4685A0(gun?BP_REVOLVER:BP_HEALING_SALVE),start,&gift));
        assert(item_transfer(gift,actor));
        item_flags_set(gift,OIF_IDENTIFIED);
        if(gun){
            int64_t bullets;
            assert(object_create(sub_4685A0(BP_BULLET),start,&bullets));
            obj_field_int32_set(bullets,OBJ_F_AMMO_QUANTITY,20);
            assert(item_transfer(bullets,actor));
            object_set_current_aid(actor,tig_art_id_rotation_set(obj_field_int32_get(pc,OBJ_F_CURRENT_AID),object_rot(actor,victim)));
            stat_base_set(actor,STAT_PERCEPTION,vanish?16:20);
            assert(tech_skill_points_set(actor,TECH_SKILL_FIREARMS,4)==4);
            assert(sub_464D20(gift,ITEM_INV_LOC_WEAPON,actor)==ITEM_CANNOT_OK);
        }else{
            object_hp_damage_set(actor,object_hp_max(actor)-6);
            if(ally)obj_field_int32_set(gift,OBJ_F_DESCRIPTION,30014);
        }
    }
    int fatigue_before=critter_fatigue_current(actor);
    if(realtime){
        assert(sub_4B6C90(false));
        combat_critter_activate_combat_mode(pc);
        assert(combat_realtime_active() && !combat_turn_based_is_active());
        ai_timeevent_clear(enemy);
        ai_timeevent_clear(allies[0]);
        if(duel){
            /* Both sides use the normal hostility and reaction path. */
            stat_base_set(actor,STAT_DEXTERITY,20);
            stat_base_set(enemy,STAT_DEXTERITY,20);
            assert(basic_skill_points_set(actor,BASIC_SKILL_MELEE,4)==4);
            assert(basic_skill_points_set(enemy,BASIC_SKILL_MELEE,4)==4);
            object_set_current_aid(enemy,tig_art_id_rotation_set(obj_field_int32_get(enemy,OBJ_F_CURRENT_AID),object_rot(enemy,actor)));
        }else ai_target_lock(actor,victim);
        if(handoff){
            assert(modern_party_select(actor));
            assert(combat_player_controls(actor));
        }
        sub_45B320();
        ai_process(actor);
        assert(obj_field_int64_get(actor,OBJ_F_LOCATION)==start && !item_wield_get(actor,ITEM_INV_LOC_WEAPON));
        sub_45B340();
        if(duel){
            ai_attack(enemy,actor,LOUDNESS_NORMAL,0);
            sub_4AD790(enemy,0);
        }
        sub_4AD790(actor,0);
        Uint64 began=SDL_GetTicks();
        bool released=false, crossed=false;
        int64_t holder=0;
        Uint64 changed_at=0;
        int remaining=0;
        int reverse=(object_rot(actor,victim)+4)%8;
        while(SDL_GetTicks()-began<(search?9500:3800)){
            modern_ui_tick();tig_ping();gamelib_ping();SDL_Delay(16);
            int64_t current=obj_field_int64_get(actor,OBJ_F_LOCATION);
            if(hazard)assert(current!=hazard);
            if(search){
                if(!changed_at && current!=start){
                    /* Cross behind the pursuer during its first move. It will
                     * finish nine tiles away, beyond hearing but within sight. */
                    int64_t behind=start;
                    for(int i=0;i<(search_ally?7:6);i++)assert(location_in_dir(behind,reverse,&behind));
                    sub_43E770(victim,behind,0,0);
                    changed_at=SDL_GetTicks();
                }
                if(changed_at && ai_can_see(actor,victim)!=0 && ai_can_hear(actor,victim,1)!=0)crossed=true;
                if(crossed && object_dist(actor,victim)<=1)break;
                continue;
            }
            if(duel){
                if(object_hp_damage_get(actor)>0 || object_hp_damage_get(enemy)>0)break;
                continue;
            }
            if(handoff && !released){
                assert(current==start && modern_party_selected()==actor);
                if(SDL_GetTicks()-began<500)continue;
                assert(modern_party_select(0));
                assert(!combat_player_controls(actor));
                released=true;
            }
            if(intercept && !crossed && anim_is_current_goal_type(actor,AG_THROW_ITEM,NULL)){
                sub_43E770(pc,location_make(LOCATION_GET_X(origin)+6,LOCATION_GET_Y(origin)+1),0,0);
                crossed=true;
            }
            if(grenade){
                bool held=obj_handle_is_valid(gift) && item_parent(gift,&holder) && holder==actor;
                if(splash)assert(held);
                else if(!held)break;
                if(crossed && !anim_is_current_goal_type(actor,AG_THROW_ITEM,NULL))break;
            }
            if(hidden)assert(current==start && object_hp_damage_get(victim)==0);
            if(takeover || vanish || detect){
                int rounds=item_ammo_quantity_get(actor,item_weapon_ammo_type(gift));
                if(!changed_at && rounds<20){
                    if(vanish || detect){
                        object_flags_set(victim,OF_INVISIBLE);
                        assert((ai_can_see(actor,victim)==0)==detect);
                    }
                    else assert(modern_party_select(actor) && combat_player_controls(actor));
                    changed_at=SDL_GetTicks();
                    remaining=rounds;
                }
                if(changed_at){
                    if(detect && rounds<remaining)break;
                    assert(rounds==remaining);
                    if(SDL_GetTicks()-changed_at>1000)break;
                }
            }else if(gun && item_ammo_quantity_get(actor,item_weapon_ammo_type(gift))<=18)break;
            if(critter_is_dead(victim))break;
            if(cast && object_hp_damage_get(victim)>0)break;
            if(heal && !ally && object_hp_current(actor)>6)break;
            if(heal && ally && object_dist(actor,victim)<=1)break;
            if(ward && object_hp_current(actor)>6 && SDL_GetTicks()-began>1200)break;
            if(!hidden && !grenade && !gun && !cast && !heal && !wall && !ward && object_dist(actor,victim)<=1)break;
        }
        printf("Expert RT %s distance %lld, hp %d, fatigue %d -> %d, elapsed %llu ms\n",mode,
            (long long)object_dist(actor,victim),object_hp_current(victim),fatigue_before,
            critter_fatigue_current(actor),(unsigned long long)(SDL_GetTicks()-began));
        if(search)assert(crossed && object_dist(actor,victim)<=1);
        else if(duel)assert(object_hp_damage_get(actor)>0 || object_hp_damage_get(enemy)>0);
        else if(cast)assert(critter_fatigue_current(actor)<fatigue_before && object_hp_damage_get(victim)>0);
        else if(intercept)assert(crossed && !anim_is_current_goal_type(actor,AG_THROW_ITEM,NULL));
        else if(splash)assert(obj_handle_is_valid(gift) && item_parent(gift,&holder) && holder==actor);
        else if(grenade)assert(!obj_handle_is_valid(gift) || !item_parent(gift,&holder) || holder!=actor);
        else if(detect)assert(changed_at && item_ammo_quantity_get(actor,item_weapon_ammo_type(gift))<remaining);
        else if(takeover || vanish)assert(changed_at && SDL_GetTicks()-changed_at>1000);
        else if(gun)assert(item_wield_get(actor,ITEM_INV_LOC_WEAPON)==gift && item_ammo_quantity_get(actor,item_weapon_ammo_type(gift))<20);
        else if(heal && ally)assert(obj_handle_is_valid(gift) && item_parent(gift,&holder) && holder==actor);
        else if(heal || ward){
            assert(object_hp_current(actor)>6);
            if(ward)assert(fatigue_before-critter_fatigue_current(actor)<=spell_cast_cost(SPELL_MINOR_HEALING,actor));
        }
        else if(wall)assert(critter_fatigue_current(actor)<fatigue_before);
        else if(!hidden)assert(object_dist(actor,victim)<=1);
        if(handoff){
            assert(released);
            combat_turn_based_toggle();
            assert(combat_turn_based_is_active() && !combat_realtime_active());
            combat_turn_based_toggle();
            assert(combat_realtime_active() && !combat_turn_based_is_active());
        }
        return;
    }
    combat_critter_activate_combat_mode(pc);
    assert(combat_turn_based_is_active());
    combat_companion_ai_set(true);combat_companion_ai_sync();
    ai_target_lock(actor,victim);
    assert(!combat_player_controls(actor));
    int shot_cost=0;
    if(gun){
        check_expert_shot(actor,victim,gift);
        shot_cost=combat_weapon_cost(actor,gift);
        assert(combat_turn_based_whos_turn_get()==pc);
        int points=combat_action_points_get();
        assert(!sub_423300(actor,NULL));
        ai_process(actor);
        assert(!sub_423300(actor,NULL) && combat_turn_based_whos_turn_get()==pc);
        assert(combat_action_points_get()==points && item_wield_get(actor,ITEM_INV_LOC_WEAPON)!=gift);
        if(resume){
            check_expert_resume(pc);
            return;
        }
    }
    combat_turn_based_whos_turn_set(actor);
    int initial=combat_action_points_get();
    bool fired=false;
    for(int i=0;i<500 && combat_turn_based_whos_turn_get()==actor;i++){
        modern_ui_tick();tig_ping();gamelib_ping();SDL_Delay(16);
        if(gun && !fired && combat_action_points_get()<initial){
            assert(item_wield_get(actor,ITEM_INV_LOC_WEAPON)==gift);
            assert(combat_attack_cost(actor)==shot_cost && initial-combat_action_points_get()==shot_cost);
            fired=true;
        }
        if(hazard)assert(obj_field_int64_get(actor,OBJ_F_LOCATION)!=hazard);
    }
    int64_t finish=obj_field_int64_get(actor,OBJ_F_LOCATION);
    printf("Expert %s distance %lld -> %lld, hp %d, turn finished %d\n",mode,
        (long long)location_dist(start,obj_field_int64_get(victim,OBJ_F_LOCATION)),
        (long long)location_dist(finish,obj_field_int64_get(victim,OBJ_F_LOCATION)),
        object_hp_current(victim),combat_turn_based_whos_turn_get()!=actor);
    assert(combat_turn_based_whos_turn_get()!=actor);
    int64_t owner=0;
    if(wall){
        int cost=spell_cast_cost(SPELL_WALL_OF_FIRE,actor);
        int spent=fatigue_before-critter_fatigue_current(actor);
        assert(spent>0 && spent<2*cost);
    }
    else if(cast)assert(critter_fatigue_current(actor)<fatigue_before && finish==start);
    else if(splash)assert(obj_handle_is_valid(gift) && item_parent(gift,&owner) && owner==actor);
    else if(grenade)assert(!obj_handle_is_valid(gift) || !item_parent(gift,&owner) || owner!=actor);
    else if(gun)assert(fired && item_ammo_quantity_get(actor,item_weapon_ammo_type(gift))<20);
    else if(heal && ally)assert(obj_handle_is_valid(gift) && item_parent(gift,&owner) && owner==actor);
    else if(heal || ward)assert(object_hp_current(actor)>6);
    else if(hidden)assert(finish==start && object_hp_damage_get(victim)==0);
    else assert(finish!=start);
}

static void check_expert_invitation(void)
{
    expert_checked=false;
    settings_set_value(&settings,MODERN_AI_PROMPT_KEY,0);
    tutorial_checked=true;tutorial_invite=false;
    mainmenu_ui_start(MM_TYPE_DEFAULT);
    mainmenu_ui_close(false);
    mainmenu_ui_window_type_set(MM_WINDOW_MAINMENU);
    mainmenu_ui_open();tig_mouse_show();modern_ui_tick();
    text_scale=button_scale=150;
    capture_frame("expert-invitation");
    assert(expert_invite);
    SDL_Event e={0};e.type=SDL_EVENT_KEY_DOWN;e.key.scancode=SDL_SCANCODE_ESCAPE;
    assert(handle_event(&e));modern_ui_tick();SDL_Delay(150);
    e.type=SDL_EVENT_KEY_UP;handle_event(&e);modern_ui_tick();
    assert(!expert_invite && !settings_get_value(&settings,MODERN_AI_PROMPT_KEY));
    expert_checked=false;modern_ui_tick();click_action(689);
    assert(!expert_invite && !settings_get_value(&settings,MODERN_ALLY_AI_KEY));
    expert_checked=false;modern_ui_tick();assert(!expert_invite);
    settings_set_value(&settings,MODERN_AI_PROMPT_KEY,0);
    expert_checked=false;modern_ui_tick();click_action(688);
    assert(!expert_invite && settings_get_value(&settings,MODERN_ENEMY_AI_KEY)==1);
    assert(settings_get_value(&settings,MODERN_ALLY_AI_KEY)==1);
    click_action(501);click_action(406);capture_frame("expert-options");
    assert(options_tab==0 && pad_value_pair(685)==684 && pad_value_pair(687)==686);
    click_action(684);assert(!settings_get_value(&settings,MODERN_ENEMY_AI_KEY));
    assert(settings_get_value(&settings,MODERN_ALLY_AI_KEY)==1);
    click_action(686);click_action(685);
    Settings check={0};settings_init(&check,"arcanum.cfg");settings_load(&check);
    assert(settings_get_value(&check,MODERN_ENEMY_AI_KEY)==1 && !settings_get_value(&check,MODERN_ALLY_AI_KEY));
    assert(settings_get_value(&check,MODERN_AI_PROMPT_KEY)==1);
    settings_exit(&check);
    text_scale=button_scale=100;capture_frame("expert-options-default");
    puts("PASS: Expert invitation, deferral, opt-in and separate persistent preferences");
}
