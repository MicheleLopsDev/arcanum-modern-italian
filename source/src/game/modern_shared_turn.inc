enum {SHARED_TURN_CAPACITY=128};
typedef struct SharedTurnMember {
    int64_t actor;
    int points;
    bool started, ended;
} SharedTurnMember;
static SharedTurnMember shared_turn_members[SHARED_TURN_CAPACITY];
static int shared_turn_count;

/* A mode switch suspends the round. Keep handles only, since the engine
 * releases the combat list and actors can leave the area in real time. */
enum { TURN_ORDER_CAPACITY=4096 };
static struct {
    int64_t order[TURN_ORDER_CAPACITY];
    int count, first, current, points;
} paused_turn;

static SharedTurnMember* shared_turn_member(int64_t actor,bool create)
{
    for(int i=0;i<shared_turn_count;i++)if(shared_turn_members[i].actor==actor)return &shared_turn_members[i];
    if(!create || shared_turn_count==SHARED_TURN_CAPACITY)return NULL;
    SharedTurnMember* member=&shared_turn_members[shared_turn_count++];
    *member=(SharedTurnMember){.actor=actor};
    return member;
}

static void shared_turn_store(void)
{
    if(!tactical_enabled || !combat_turn_based_active || !dword_5FC240)return;
    SharedTurnMember* member=shared_turn_member(dword_5FC240->obj,false);
    if(member && member->started)member->points=combat_action_points;
}

static bool shared_turn_restore(int64_t actor)
{
    if(paused_turn.count){
        /* Non-party actors have no shared-turn entry of their own. */
        paused_turn.count=0;
        if(actor==paused_turn.order[paused_turn.current]){
            combat_action_points=paused_turn.points;
            return true;
        }
    }
    if(!tactical_enabled || gamelib_in_load() || !combat_party_control_eligible(actor))return false;
    SharedTurnMember* member=shared_turn_member(actor,true);
    if(!member || !member->started)return false;
    combat_action_points=member->ended?0:member->points;
    return true;
}

static void shared_turn_started(int64_t actor)
{
    if(!tactical_enabled || gamelib_in_load() || !combat_party_control_eligible(actor))return;
    SharedTurnMember* member=shared_turn_member(actor,true);
    if(member){member->started=true;member->points=combat_action_points;}
}

static bool shared_turn_block(ObjectNode** first,ObjectNode** last)
{
    *first=*last=NULL;
    if(!tactical_enabled || !combat_turn_based_active || !dword_5FC240
        || !combat_party_control_eligible(dword_5FC240->obj))return false;
    bool found=false;
    for(ObjectNode* node=combat_critter_list.head;node;node=node->next){
        bool current=node==dword_5FC240;
        if(!current && (!obj_handle_is_valid(node->obj) || !critter_is_active(node->obj) || sub_4B7DC0(node->obj)))continue;
        if(combat_party_control_eligible(node->obj)){
            if(!*first)*first=node;
            *last=node;
            if(current)found=true;
        }else{
            if(found)break;
            *first=*last=NULL;
        }
    }
    return found;
}

bool combat_shared_turn_available(int64_t actor)
{
    ObjectNode *first,*last;
    if(!obj_handle_is_valid(actor) || !critter_is_active(actor) || !combat_player_controls(actor)
        || !shared_turn_block(&first,&last))return false;
    SharedTurnMember* member=shared_turn_member(actor,false);
    if(member && (member->ended || (member->started && member->points<=0 && actor!=combat_input_actor())))return false;
    if(!member && shared_turn_count==SHARED_TURN_CAPACITY)return false;
    for(ObjectNode* node=first;node;node=node->next){
        if(node->obj==actor)return true;
        if(node==last)break;
    }
    return false;
}

bool combat_shared_turn_select(int64_t actor)
{
    int64_t current=combat_input_actor();
    if(actor==current || combat_action_points<=0 || !combat_input_ready(current) || !combat_shared_turn_available(actor))return false;
    AnimID animation,fidget;
    if(sub_423300(actor,&animation) && (!anim_is_current_goal_type(actor,AG_ANIM_FIDGET,&fidget)
        || !anim_id_is_equal(&animation,&fidget)))return false;
    shared_turn_store();
    combat_required_action_points=0;
    qword_5FC258=OBJ_HANDLE_NULL;dword_5FC260=0;dword_5FC264=false;
    combat_turn_based_whos_turn_set(actor);
    return combat_input_actor()==actor;
}

static bool shared_turn_next(void)
{
    if(!tactical_enabled || !combat_turn_based_active || !dword_5FC240)return false;
    SharedTurnMember* member=shared_turn_member(dword_5FC240->obj,false);
    if(!member)return false;
    member->points=0;member->ended=true;
    ObjectNode *first,*last;
    if(!shared_turn_block(&first,&last))return false;
    for(ObjectNode* node=first;node;node=node->next){
        member=shared_turn_member(node->obj,false);
        if(obj_handle_is_valid(node->obj) && critter_is_active(node->obj) && !sub_4B7DC0(node->obj)
            && combat_party_control_eligible(node->obj) && (!member || !member->ended)){
            dword_5FC240=node;
            qword_5FC258=OBJ_HANDLE_NULL;dword_5FC260=0;dword_5FC264=false;
            combat_turn_based_subturn_start();
            return true;
        }
        if(node==last)break;
    }
    dword_5FC240=last;
    return false;
}

static bool shared_turn_pause(void)
{
    shared_turn_store();
    ObjectNode *first,*last;
    if(!shared_turn_block(&first,&last))first=dword_5FC240;
    int count=0;
    paused_turn.first=paused_turn.current=-1;
    for(ObjectNode* node=combat_critter_list.head;node;node=node->next){
        if(count==TURN_ORDER_CAPACITY)return false;
        if(node==first)paused_turn.first=count;
        if(node==dword_5FC240)paused_turn.current=count;
        paused_turn.order[count++]=node->obj;
    }
    if(paused_turn.first<0 || paused_turn.current<0)return false;
    paused_turn.points=combat_action_points;
    paused_turn.count=count;
    return true;
}

/* Match only actors still present. New arrivals follow the existing order.
 * The returned cursor skips completed blocks even if the old actor left. */
static ObjectNode* shared_turn_order(const int64_t* order,int count,int first)
{
    ObjectNode* ordered=NULL;
    ObjectNode** tail=&ordered;
    ObjectNode** cursor=&ordered;
    for(int i=0;i<count;i++){
        if(i==first)cursor=tail;
        ObjectNode** link=&combat_critter_list.head;
        while(*link && (*link)->obj!=order[i])link=&(*link)->next;
        if(*link){
            ObjectNode* node=*link;*link=node->next;
            *tail=node;tail=&node->next;
        }
    }
    *tail=combat_critter_list.head;
    combat_critter_list.head=ordered;
    return *cursor;
}

/* Give the initiator the opening move before any NPC scripts run.
 * Move the existing node only. Everyone else keeps their relative order. */
static void shared_turn_opening(int64_t actor)
{
    if(!actor || paused_turn.count || !obj_handle_is_valid(actor)
        || !critter_is_active(actor) || sub_4B7DC0(actor))return;
    for(ObjectNode* node=combat_critter_list.head;node;node=node->next){
        if(node->obj==actor){
            shared_turn_order(&actor,1,0);
            if(combat_party_control_eligible(actor))combat_mode_actor=actor;
            return;
        }
    }
}

/* Selection may change the cursor within a shared turn, never initiative. */
static void shared_turn_prefer(int64_t actor)
{
    if(!actor || !combat_shared_turn_available(actor))return;
    for(ObjectNode* node=combat_critter_list.head;node;node=node->next){
        if(node->obj==actor){dword_5FC240=node;return;}
    }
}

static bool shared_turn_write_members(TigFile* file,int count)
{
    bool ok=tig_file_fwrite(&count,sizeof(count),1,file)==1;
    for(int i=0;ok && i<count;i++){
        SharedTurnMember* member=&shared_turn_members[i];
        ObjectID oid=obj_handle_is_valid(member->actor)?obj_get_id(member->actor):(ObjectID){.type=OID_TYPE_NULL};
        int state=(member->started?1:0)|(member->ended?2:0);
        ok=tig_file_fwrite(&oid,sizeof(oid),1,file)==1
            && tig_file_fwrite(&member->points,sizeof(member->points),1,file)==1
            && tig_file_fwrite(&state,sizeof(state),1,file)==1;
    }
    return ok;
}

/* The optional archive member keeps the native data.sav layout compatible. */
static bool shared_turn_save(void)
{
    shared_turn_store();
    TigFile* file=tig_file_fopen("Save\\Current\\modern-turns.dat","wb");
    if(!file)return false;
    int version=1,count=tactical_enabled && combat_turn_based_active?shared_turn_count:0;
    bool paused=!combat_turn_based_active && paused_turn.count>0;
    bool ok=tig_file_fwrite(&version,sizeof(version),1,file)==1
        && tig_file_fwrite(&combat_turn_based_turn,sizeof(combat_turn_based_turn),1,file)==1
        && shared_turn_write_members(file,count);
    int order_count=paused?paused_turn.count:0;
    if(count)for(ObjectNode* node=combat_critter_list.head;node;node=node->next)order_count++;
    ok=ok && order_count<=TURN_ORDER_CAPACITY && tig_file_fwrite(&order_count,sizeof(order_count),1,file)==1;
    ObjectNode* node=combat_critter_list.head;
    for(int i=0;ok && i<order_count;i++){
        int64_t actor=paused?paused_turn.order[i]:node->obj;
        if(!paused)node=node->next;
        ObjectID oid=obj_handle_is_valid(actor)?obj_get_id(actor):(ObjectID){.type=OID_TYPE_NULL};
        ok=tig_file_fwrite(&oid,sizeof(oid),1,file)==1;
    }
    /* Optional trailing setting: old readers ignore it, old saves default to manual. */
    int companion_ai=companion_ai_requested?1:0;
    ok=ok && tig_file_fwrite(&companion_ai,sizeof(companion_ai),1,file)==1;
    /* Older readers ignore the order outside turns and stop at companion_ai. */
    if(paused)ok=ok && tig_file_fwrite(&paused_turn.first,sizeof(int),1,file)==1
        && tig_file_fwrite(&paused_turn.current,sizeof(int),1,file)==1
        && tig_file_fwrite(&paused_turn.points,sizeof(int),1,file)==1
        && shared_turn_write_members(file,shared_turn_count);
    if(tig_file_fclose(file)!=0)ok=false;
    return ok;
}

static bool shared_turn_read_required(void* value, size_t size, TigFile* file, const char** refusal)
{
    if (tig_file_fread(value, size, 1, file) == 1) {
        return true;
    }
    *refusal = gamelib_save_read_refusal_detail(file, "modern-turns.dat:unreadable", "modern-turns.dat:truncated");
    return false;
}

static bool shared_turn_read_members(TigFile* file,bool allowed,const char** refusal)
{
    int count;
    if(!shared_turn_read_required(&count,sizeof(count),file,refusal) || count<0 || count>SHARED_TURN_CAPACITY
        || (!allowed && count))return false;
    for(int i=0;i<count;i++){
        ObjectID oid;int points,state;
        if(!shared_turn_read_required(&oid,sizeof(oid),file,refusal)
            || !shared_turn_read_required(&points,sizeof(points),file,refusal)
            || !shared_turn_read_required(&state,sizeof(state),file,refusal) || points<0 || state<0 || state>3)return false;
        int64_t actor=obj_pool_perm_lookup(oid);
        if(actor){
            if(shared_turn_member(actor,false))return false;
            SharedTurnMember* member=shared_turn_member(actor,true);
            member->points=points;member->started=(state&1)!=0;member->ended=(state&2)!=0;
        }
    }
    return true;
}

static bool shared_turn_load(void)
{
    paused_turn.count=0;
    companion_ai_enabled=companion_ai_requested=false;
    shared_turn_count=0;
    if(!tactical_enabled)return true;
    TigFile* file=tig_file_fopen("Save\\Current\\modern-turns.dat","rb");
    if(file){
        int version=0,round=0;
        const char* refusal = "modern-turns.dat:content";
        bool ok = shared_turn_read_required(&version, sizeof(version), file, &refusal);
        if (ok && version != 1) {
            refusal = "modern-turns.dat:version";
            ok = false;
        }
        ok = ok
            && shared_turn_read_required(&round,sizeof(round),file,&refusal) && (!combat_turn_based_active || round==combat_turn_based_turn)
            && shared_turn_read_members(file,combat_turn_based_active,&refusal);
        int order_count=0;
        int64_t* order=paused_turn.order;
        ok=ok && shared_turn_read_required(&order_count,sizeof(order_count),file,&refusal) && order_count>=0 && order_count<=TURN_ORDER_CAPACITY;
        for(int i=0;ok && i<order_count;i++){
            ObjectID oid;
            ok=shared_turn_read_required(&oid,sizeof(oid),file,&refusal);
            order[i]=ok?obj_pool_perm_lookup(oid):OBJ_HANDLE_NULL;
        }
        int companion_ai=0;
        if(ok && tig_file_fread(&companion_ai,sizeof(companion_ai),1,file)==1) {
            if(companion_ai!=0 && companion_ai!=1)ok=false;
            else companion_ai_requested=companion_ai!=0;
        }
        if(ok && !combat_turn_based_active && order_count){
            ok=round==combat_turn_based_turn
                && shared_turn_read_required(&paused_turn.first,sizeof(int),file,&refusal)
                && shared_turn_read_required(&paused_turn.current,sizeof(int),file,&refusal)
                && shared_turn_read_required(&paused_turn.points,sizeof(int),file,&refusal)
                && paused_turn.first>=0 && paused_turn.first<=paused_turn.current
                && paused_turn.current<order_count && paused_turn.points>=0
                && shared_turn_read_members(file,true,&refusal);
            if(ok)paused_turn.count=order_count;
        }
        if (!ok && refusal != NULL) {
            gamelib_save_log("load_refused", refusal);
        }
        tig_file_fclose(file);
        if(!ok){shared_turn_count=0;return false;}
        if(!combat_turn_based_active){companion_ai_enabled=companion_ai_requested;return true;}
        shared_turn_order(order,order_count,0);
    }else{
        if(!combat_turn_based_active)return true;
        for(ObjectNode* node=combat_critter_list.head;node && node!=dword_5FC240;node=node->next){
            if(combat_party_control_eligible(node->obj)){
                SharedTurnMember* member=shared_turn_member(node->obj,true);
                if(member){member->started=true;member->ended=true;}
            }
        }
    }
    if(dword_5FC240 && combat_party_control_eligible(dword_5FC240->obj)){
        SharedTurnMember* member=shared_turn_member(dword_5FC240->obj,true);
        if(!member)return false;
        member->started=true;member->ended=false;member->points=combat_action_points;
    }
    return true;
}
