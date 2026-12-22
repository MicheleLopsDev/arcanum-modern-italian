enum {PARTY_DETACHED_LIMIT=128};
static ObjectID party_detached[PARTY_DETACHED_LIMIT];
static int party_detached_count;
static int64_t party_selected;
static int64_t party_last_guide;

static bool party_control_member(int64_t obj)
{
    int64_t pc=player_get_local_pc_obj();
    return obj && pc && obj_handle_is_valid(obj)
        && obj_field_int32_get(obj,OBJ_F_TYPE)==OBJ_TYPE_NPC
        && !(obj_field_int32_get(obj,OBJ_F_FLAGS)&(OF_DESTROYED|OF_EXTINCT))
        && critter_pc_leader_get(obj)==pc;
}

static bool party_has_detachment(int64_t obj)
{
    if(!party_detached_count || !party_control_member(obj))return false;
    ObjectID id=obj_get_id(obj);
    for(int i=0;i<party_detached_count;i++)if(objid_is_equal(id,party_detached[i]))return true;
    return false;
}

bool modern_party_detached(int64_t obj)
{
    return !combat_realtime_active() && party_has_detachment(obj);
}

bool modern_party_set_grouped(int64_t obj,bool grouped)
{
    if(!party_control_member(obj) || combat_turn_based_is_active() || combat_realtime_active()
        || dialog_ui_is_in_dialog(player_get_local_pc_obj()))return false;
    ObjectID id=obj_get_id(obj);
    int index=0;while(index<party_detached_count && !objid_is_equal(id,party_detached[index]))index++;
    if(grouped){
        if(index<party_detached_count)party_detached[index]=party_detached[--party_detached_count];
    }else if(index==party_detached_count){
        if(party_detached_count==PARTY_DETACHED_LIMIT || (obj!=party_selected && !sub_424070(obj,3,0,0)))return false;
        party_detached[party_detached_count++]=id;
    }
    return true;
}

static bool party_can_control(int64_t obj)
{
    return party_control_member(obj) && critter_is_active(obj)
        && !(obj_field_int32_get(obj,OBJ_F_CRITTER_FLAGS)&(OCF_FLEEING|OCF_SPELL_FLEE|OCF_SURRENDERED))
        && (!(obj_field_int32_get(obj,OBJ_F_SPELL_FLAGS)&OSF_MIND_CONTROLLED) || critter_can_command_familiar(obj));
}

int64_t modern_party_selected(void)
{
    if(party_selected && combat_turn_based_is_active())party_selected=OBJ_HANDLE_NULL;
    if(party_selected && !party_can_control(party_selected)){
        /* Pathfinding temporarily marks its destination OF_OFF while checking
         * traversal. A nested query must not permanently revoke control. */
        if(party_control_member(party_selected) && (obj_field_int32_get(party_selected,OBJ_F_FLAGS)&OF_OFF))
            return OBJ_HANDLE_NULL;
        int64_t previous=party_selected;
        party_selected=OBJ_HANDLE_NULL;
        const char* reason=party_control_member(previous)?"unavailable":"left_party";
        combat_log_control(previous,player_get_local_pc_obj(),reason);
    }
    return party_selected;
}

/* Only redirect movement. Scripts, dialogue and allegiance keep the original leader. */
int64_t modern_party_follow_target(int64_t obj,int64_t leader)
{
    int64_t selected=modern_party_selected();
    if(obj==selected || party_has_detachment(obj))return OBJ_HANDLE_NULL;
    if(!selected || party_has_detachment(selected)
        || (obj_field_int32_get(selected,OBJ_F_NPC_FLAGS)&ONF_AI_WAIT_HERE))return leader;
    int64_t pc=player_get_local_pc_obj();
    return obj==pc || leader==pc ? selected : leader;
}

bool modern_party_select(int64_t obj)
{
    if(dialog_ui_is_in_dialog(player_get_local_pc_obj()))return false;
    if(obj && (combat_turn_based_is_active() || !party_can_control(obj)))return false;
    int64_t previous=modern_party_selected();
    bool realtime=combat_realtime_active();
    if(obj && obj!=previous && !realtime && !modern_party_detached(obj) && !sub_424070(obj,3,0,0))return false;
    if(obj!=party_selected && (intgame_mode_get()==INTGAME_MODE_SKILL || intgame_mode_get()==INTGAME_MODE_SPELL || intgame_mode_get()==INTGAME_MODE_ITEM))intgame_mode_set(INTGAME_MODE_MAIN);
    if(obj!=party_selected){
        dialog_speaker_set(OBJ_HANDLE_NULL, OBJ_HANDLE_NULL);
        object_hover_obj_set(OBJ_HANDLE_NULL);
    }
    party_selected=obj;
    if(!realtime && previous && previous!=obj && !modern_party_detached(previous))ai_follower_release(previous,party_selected);
    return modern_party_selected()==obj;
}

void modern_party_follow_tick(const int64_t* members, int count)
{
    static Uint64 next_check;
    if ((!party_selected && !party_last_guide) || tig_net_is_active() || gamelib_in_load()
        || combat_turn_based_is_active() || sub_45B300() || dialog_ui_is_local_pc_in_dialog()) return;

    int64_t pc = player_get_local_pc_obj();
    if (!pc) return;
    int64_t target = modern_party_follow_target(pc, OBJ_HANDLE_NULL);
    /* Outside a synchronous path query, an off-map actor really is unavailable. */
    if (party_selected && !target && (obj_field_int32_get(party_selected, OBJ_F_FLAGS) & OF_OFF)) {
        int64_t previous = party_selected;
        party_selected = OBJ_HANDLE_NULL;
        combat_log_control(previous, pc, "unavailable");
    }
    if (target != party_last_guide) {
        party_stop_following(pc);
        for (int i = 0; i < count; ++i) party_stop_following(members[i]);
        party_last_guide = target;
        next_check = 0;
    }

    /* The hero has no NPC heartbeat. Let the usual follow goal handle spacing and paths. */
    Uint64 now = SDL_GetTicks();
    if (!target || now < next_check || intgame_mode_get() != INTGAME_MODE_MAIN) return;
    next_check = now + 200;
    if (critter_is_active(pc) && !sub_423300(pc, NULL) && object_dist(pc, target) > 4)
        anim_goal_follow_obj(pc, target);
}

static bool party_control_save(void)
{
    TigFile* file=tig_file_fopen("Save\\Current\\modern-party.dat","wb");
    if(!file)return false;
    int version=1;
    bool ok=tig_file_fwrite(&version,sizeof(version),1,file)==1
        && tig_file_fwrite(&party_detached_count,sizeof(party_detached_count),1,file)==1;
    for(int i=0;ok && i<party_detached_count;i++)ok=tig_file_fwrite(&party_detached[i],sizeof(ObjectID),1,file)==1;
    if(tig_file_fclose(file))ok=false;
    return ok;
}

static bool party_control_read_required(void* value, size_t size, TigFile* file, const char** refusal)
{
    if (tig_file_fread(value, size, 1, file) == 1) {
        return true;
    }
    *refusal = gamelib_save_read_refusal_detail(file, "modern-party.dat:unreadable", "modern-party.dat:truncated");
    return false;
}

static bool party_control_load(void)
{
    party_detached_count=0;party_selected=party_last_guide=OBJ_HANDLE_NULL;
    TigFile* file=tig_file_fopen("Save\\Current\\modern-party.dat","rb");
    if(!file)return true;
    int version,count;
    const char* refusal = "modern-party.dat:content";
    bool ok = party_control_read_required(&version, sizeof(version), file, &refusal);
    if (ok && version != 1) {
        refusal = "modern-party.dat:version";
        ok = false;
    }
    ok = ok && party_control_read_required(&count, sizeof(count), file, &refusal) && count>=0 && count<=PARTY_DETACHED_LIMIT;
    for(int i=0;ok && i<count;i++){
        ok=party_control_read_required(&party_detached[i], sizeof(ObjectID), file, &refusal);
        for(int j=0;ok && j<i;j++)if(objid_is_equal(party_detached[i],party_detached[j]))ok=false;
    }
    if (!ok && refusal != NULL) {
        gamelib_save_log("load_refused", refusal);
    }
    tig_file_fclose(file);
    if(ok)party_detached_count=count;
    return ok;
}
