/* Run only in a marked, isolated copy with companions. */
#define main top_bar_test_main
#include "check-top-bar.c"
#undef main
#include "game/ai.h"
#include "game/anim.h"
#include "game/anim_private.h"
#include "game/object_node.h"

static void held_binding(int binding)
{
    SDL_Event e={0};
    e.type=SDL_EVENT_KEY_DOWN;e.key.scancode=key_binding[binding];
    assert(handle_event(&e));modern_ui_tick();
    SDL_Delay(180);e.key.repeat=true;
    assert(handle_event(&e) && pending_action==-1);
    e.type=SDL_EVENT_KEY_UP;
    assert(handle_event(&e) && pending_action==-1);
}

static void capture(const char* prefix,const char* name)
{
    char path[4096];snprintf(path,sizeof(path),"%s-%s.png",prefix,name);render_check(path);
}

static void settle_ui(void)
{
    for(int i=0;i<45;i++){modern_ui_tick();SDL_Delay(25);}
    render_check(NULL);
}

static void check_retreat(int64_t pc,int64_t enemy)
{
    int64_t from=obj_field_int64_get(pc,OBJ_F_LOCATION);
    location_origin_set(from);iso_interface_refresh();
    for(int dir=0;dir<8;dir++){
        int64_t to,x,y;
        if(!location_in_range(from,dir,3,&to))continue;
        location_xy(to,&x,&y);x+=40;y+=20;
        TargetDescriptor td;
        AnimPath path;
        if(!target_pick_at_screen_xy_ex((int)x,(int)y,&td,TGT_OBJECT|TGT_OBJ_NO_T_WALL|TGT_TILE,false)
            || !td.is_loc || td.loc!=to || !anim_preview_path(pc,to,false,&path))continue;
        /* Taking over an ally can inherit the very attack we want to cancel. */
        if(!anim_is_attacking(pc,NULL,enemy)){
            AnimID current;AnimRunInfo* run;
            if(sub_423300(pc,&current) && anim_id_to_run_info(&current,&run))
                printf("Retreat: initial goal=%d\n",run->goals[0].type);
            assert(anim_goal_attack(pc,enemy));
        }
        for(int i=0;i<8;i++){tig_ping();gamelib_ping();modern_ui_tick();SDL_Delay(20);}
        assert(anim_is_attacking(pc,NULL,enemy));
        location_xy(to,&x,&y);x+=40;y+=20;
        assert(target_pick_at_screen_xy_ex((int)x,(int)y,&td,TGT_OBJECT|TGT_OBJ_NO_T_WALL|TGT_TILE,false) && td.is_loc && td.loc==to);
        TigMessage click={0};click.type=TIG_MESSAGE_MOUSE;
        click.data.mouse.x=(int)x;click.data.mouse.y=(int)y;
        click.data.mouse.event=TIG_MESSAGE_MOUSE_LEFT_BUTTON_DOWN;intgame_process_event(&click);
        SDL_Delay(120);
        click.data.mouse.event=TIG_MESSAGE_MOUSE_LEFT_BUTTON_UP;intgame_process_event(&click);
        assert(!anim_is_attacking(pc,NULL,enemy));
        /* Other combatants can force a detour. Check cancellation right away,
         * then allow the native walking animation to finish the path. */
        int64_t previous=0;
        const int frames=400;
        for(int i=0;i<frames && obj_field_int64_get(pc,OBJ_F_LOCATION)!=to;i++){
            assert(!anim_is_attacking(pc,NULL,enemy));
            int64_t current=obj_field_int64_get(pc,OBJ_F_LOCATION);
            if(previous!=current || i==frames-1){
                AnimID id;AnimRunInfo* run;
                bool active=sub_423300(pc,&id) && anim_id_to_run_info(&id,&run);
                printf("Retreat frame=%d direction=%d paused=%d rt=%d distance=%lld moved=%lld goal=%d attacking=%d\n",
                    i,dir,sub_45B300(),combat_realtime_active(),(long long)location_dist(current,to),
                    (long long)location_dist(from,current),active?run->goals[0].type:-1,anim_is_attacking(pc,NULL,enemy));
                previous=current;
            }
            tig_ping();gamelib_ping();modern_ui_tick();SDL_Delay(20);
        }
        assert(combat_realtime_active() && obj_field_int64_get(pc,OBJ_F_LOCATION)==to);
        puts("PASS: live ground click interrupts attack and moves the selected fighter");
        return;
    }
    assert(false);
}

static void verify_order(int64_t pc)
{
    int64_t order[128];
    int count=combat_turn_order(order,128);
    assert(tactical_active() && combat_is_turn_based() && count>1);
    bool hero=false,current=false;
    for(int i=0;i<count;i++){
        assert(critter_is_active(order[i]));
        if(order[i]==pc)hero=true;
        if(order[i]==combat_turn_based_whos_turn_get())current=true;
        for(int j=0;j<i;j++)assert(order[i]!=order[j]);
    }
    assert(hero && current);
}

int main(int argc,char** argv)
{
    int result=top_bar_test_main(argc,argv);if(result)return result;
    fixture_count=0;SDL_SetWindowSize(window,1600,900);update_geometry();render_check(NULL);
    int64_t pc=player_get_local_pc_obj();
    assert(party_count>0 && key_binding[KB_MODE]==SDL_SCANCODE_SPACE && combat_is_turn_based());
    int64_t ally=party_members[0];
    assert(modern_party_select(ally));
    combat_critter_activate_combat_mode(pc);
    combat_companion_ai_set(false);combat_companion_ai_sync();
    combat_turn_based_whos_turn_set(ally);settle_ui();
    assert(combat_input_actor()==ally);
    int64_t before[128],after[128];
    int count=combat_turn_order(before,128),round=combat_turn_based_turn_get();
    assert(combat_consume_action_points(ally,2));
    int ally_ap=combat_action_points_get();
    capture(argv[3],"turns");
    SDL_FRect mode=action_rect(1112);
    held_binding(KB_MODE);
    assert(combat_realtime_active() && !tactical_active() && !combat_turn_based_whos_turn_get());
    assert(modern_party_selected()==ally && combat_input_actor()==ally && combat_player_controls(ally));
    assert(!modern_follower_command_available(ally,0));
    held_click(1800);assert(combat_input_actor()==pc);
    held_click(1800);assert(combat_input_actor()==ally);
    if(party_count>1 && critter_is_active(party_members[1])){
        held_click(1801);assert(combat_input_actor()==party_members[1]);
        held_click(1800);assert(combat_input_actor()==ally);
        puts("PASS: real-time control switched between two companions");
    }
    held_click(2730);assert(combat_input_actor()==pc);
    held_click(1800);assert(combat_input_actor()==ally);
    assert(player_get_local_pc_obj()==pc && !modern_party_detached(ally));
    capture(argv[3],"melee");
    assert(mode.x==action_rect(1112).x);
    held_click(1112);verify_order(pc);settle_ui();
    assert(combat_input_actor()==ally && combat_player_controls(ally) && !combat_companion_ai_get());
    assert(combat_action_points_get()==ally_ap && combat_turn_based_turn_get()==round);
    assert(combat_turn_order(after,128)==count && !memcmp(before,after,count*sizeof(*after)));
    combat_turn_based_whos_turn_set(pc);settle_ui();
    assert(!combat_shared_turn_available(ally));
    assert(combat_consume_action_points(pc,3));
    int pc_ap=combat_action_points_get();
    combat_companion_ai_set(true);combat_companion_ai_sync();
    held_binding(KB_MODE);assert(combat_realtime_active() && combat_input_actor()==pc);
    held_click(1800);assert(combat_input_actor()==ally);
    held_binding(KB_MODE);verify_order(pc);settle_ui();
    assert(combat_input_actor()==pc && combat_action_points_get()==pc_ap && combat_companion_ai_get());
    assert(combat_player_controls(ally) && !combat_shared_turn_available(ally));
    assert(combat_turn_order(after,128)==count && !memcmp(before,after,count*sizeof(*after)));
    held_binding(KB_MODE);assert(combat_realtime_active());
    assert(gamelib_save("SlotMode","Suspended round"));
    assert(gamelib_load("SlotMode"));sub_5412D0();intgame_mode_set(INTGAME_MODE_MAIN);
    pc=player_get_local_pc_obj();object_flags_unset(pc,OF_OFF);render_check(NULL);
    assert(combat_realtime_active() && party_count>0);ally=party_members[0];
    held_binding(KB_MODE);verify_order(pc);settle_ui();
    assert(combat_input_actor()==pc && combat_action_points_get()==pc_ap && combat_turn_based_turn_get()==round);
    combat_companion_ai_set(false);combat_companion_ai_sync();
    combat_turn_based_whos_turn_set(ally);settle_ui();assert(combat_action_points_get()==ally_ap);
    puts("PASS: toggles preserve initiative, automatic allies and spent AP across a real-time save");
    SDL_SetWindowSize(window,1024,768);update_geometry();capture(argv[3],"narrow-turns");
    held_click(1112);assert(combat_realtime_active());
    assert(combat_input_actor()==ally);
    capture(argv[3],"narrow-melee");
    combat_critter_deactivate_combat_mode(pc);
    assert(!combat_realtime_active() && !combat_is_turn_based() && !modern_party_detached(ally));
    assert(modern_party_selected()==ally && modern_party_select(OBJ_HANDLE_NULL));
    assert(gamelib_save("SlotMode","Combat mode test"));
    assert(gamelib_load("SlotMode"));sub_5412D0();intgame_mode_set(INTGAME_MODE_MAIN);
    pc=player_get_local_pc_obj();object_flags_unset(pc,OF_OFF);
    combat_critter_activate_combat_mode(pc);render_check(NULL);
    assert(combat_realtime_active());
    held_binding(KB_MODE);verify_order(pc);
    combat_critter_deactivate_combat_mode(pc);combat_critter_activate_combat_mode(pc);
    assert(tactical_active());combat_critter_deactivate_combat_mode(pc);
    SDL_SetWindowSize(window,1600,900);update_geometry();render_check(NULL);
    mainmenu_ui_window_type_set(MM_WINDOW_OPTIONS);mainmenu_ui_open();modern_ui_menu_tick();
    held_click(418);assert(options_tab==3);capture(argv[3],"keys-1");
    held_click(420);assert(key_page==1);capture(argv[3],"keys-2");action_rect(480+KB_MODE);
    mainmenu_ui_close(false);modern_ui_menu_tick();render_check(NULL);
    assert(party_count>0);ally=party_members[0];
    ObjectList nearby;object_list_vicinity(pc,OBJ_TM_NPC,&nearby);
    int64_t enemy=0;
    for(ObjectNode* n=nearby.head;n;n=n->next){
        if(critter_pc_leader_get(n->obj)!=pc && critter_is_active(n->obj)){enemy=n->obj;break;}
    }
    object_list_destroy(&nearby);assert(enemy);
    combat_critter_activate_combat_mode(pc);combat_turn_based_toggle();
    combat_critter_deactivate_combat_mode(pc);
    ai_attack(enemy,ally,LOUDNESS_SILENT,0);
    assert(combat_realtime_active());
    for(int i=0;i<100 && !ai_is_fighting(ally);i++){
        tig_ping();gamelib_ping();modern_ui_tick();SDL_Delay(20);
    }
    assert(ai_is_fighting(ally) && !combat_player_controls(ally));
    held_click(1800);assert(combat_input_actor()==ally);
    held_binding(KB_MODE);verify_order(pc);assert(combat_input_actor()==ally);
    held_binding(KB_MODE);assert(combat_realtime_active() && combat_input_actor()==ally);
    held_click(2730);assert(combat_input_actor()==pc);
    assert(anim_goal_attack(pc,enemy));modern_ui_tick();
    assert(anim_is_attacking(pc,NULL,enemy));
    held_binding(KB_MODE);verify_order(pc);
    assert(!anim_is_attacking(pc,NULL,enemy));
    held_binding(KB_MODE);assert(combat_realtime_active());
    if(combat_input_actor()!=pc)held_click(2730);
    assert(combat_input_actor()==pc);
    check_retreat(pc,enemy);
    held_click(1800);assert(combat_input_actor()==ally);
    check_retreat(ally,enemy);
    assert(combat_input_actor()==ally && player_get_local_pc_obj()==pc);
    puts("PASS: modes, held shortcuts, companion AI, initiative, save/load, combat transitions and key pages");
    return 0;
}
