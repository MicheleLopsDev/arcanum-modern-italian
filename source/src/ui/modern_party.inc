/* Party portraits use the native-resolution canvas, never the world raster. */
static int64_t party_members[128],party_pressed_obj,party_action_obj,party_menu_obj;
static int party_count,party_page,party_pressed=-1;
static bool party_capture;
static Uint8 party_pressed_button;
static float party_menu_y;
static bool party_has_points(int64_t obj)
{
    return modern_charedit_manual_follower(obj) && stat_level_get(obj,STAT_UNSPENT_POINTS)>0;
}
static bool party_active(void)
{
    return enabled && hud && visible() && !native_menu() && !native_panel() && !journal;
}
static bool party_visible(void)
{
    return !hud_hidden && party_active();
}
static float party_row_height(void){return 78+2*text_line_height();}
static int party_rows(void){return (int)fmaxf(1,fminf(6,(bottom_bar_rect(0,0,0,0).y-152)/party_row_height()));}
static int party_companion_rows(void){return (int)fmaxf(1,party_rows()-1);}
static SDL_FRect party_rect(int row){return (SDL_FRect){12,88+row*party_row_height(),94,party_row_height()-2};}
static bool party_can_dismiss(int64_t obj)
{
    return !tactical_active() && !combat_turn_based_is_active() && !tig_net_is_active()
        && intgame_mode_get()==INTGAME_MODE_MAIN && !dialog_ui_is_local_pc_in_dialog()
        && critter_can_command_familiar(obj);
}
static SDL_FRect party_menu_rect(void){return (SDL_FRect){114,party_menu_y,265,party_can_dismiss(party_menu_obj)?329:294};}
static SDL_FRect party_player_rect(void)
{
    return party_rect(0);
}
static bool party_region(float x,float y)
{
    if(!party_visible())return false;
    int64_t pc=player_get_local_pc_obj();
    int comp_rows=party_companion_rows();
    int count=party_count>comp_rows?comp_rows:party_count;
    bool has_pager=party_count>comp_rows;
    bool has_hero=pc && obj_handle_is_valid(pc);
    return (has_hero && inside(party_player_rect(),x,y))
        || (count>0 && inside((SDL_FRect){12,88+party_row_height(),94,count*party_row_height()+(has_pager?28:0)},x,y))
        || (party_menu_obj && inside(party_menu_rect(),x,y));
}
static void party_tick(void)
{
    modern_followers_sync(enabled);
    if(!party_active()){party_menu_obj=0;return;}
    if(combat_realtime_active())party_menu_obj=0;
    party_count=modern_followers_get(party_members,128);
    modern_party_follow_tick(party_members,party_count);
    int comp_rows=party_companion_rows();
    int pages=(party_count+comp_rows-1)/comp_rows;
    if(party_page>=pages)party_page=pages>0?pages-1:0;
    if(party_menu_obj){
        bool found=false;for(int i=0;i<party_count;i++)if(party_members[i]==party_menu_obj)found=true;
        if(!found)party_menu_obj=0;
    }
}
static void draw_party(void)
{
    if(!party_visible())return;
    bool exploration=!tactical_active() && !combat_realtime_active();
    int64_t pc=player_get_local_pc_obj();
    if(pc && obj_handle_is_valid(pc)) {
        SDL_FRect hr=party_player_rect();
        bool hero_selected=tactical_active()?pc==tactical_actor:!modern_party_selected();
        button(hr,2730,"",-1,hero_selected,true);
        SDL_FRect portrait={hr.x+27,hr.y+6,40,48};
        fill(portrait,(SDL_Color){12,9,6,255});outline(portrait,hero_selected?GOLD:MUTED);
        tactical_portrait(pc,(SDL_FRect){portrait.x+3,portrait.y+3,portrait.w-6,portrait.h-6});
        char hname[1024];object_examine(pc,pc,hname);
        button_label(0,game_text(hname),(SDL_FRect){hr.x+7,hr.y+56,hr.w-14,text_line_height()},true,menu_control_color(hr,hero_selected,true));
        float bar_y=hr.y+58+text_line_height();
        int hp=object_hp_current(pc),max=object_hp_max(pc);
        int ft=critter_fatigue_current(pc),ftmax=critter_fatigue_max(pc);
        SDL_Color health=stat_level_get(pc,STAT_POISON_LEVEL)>=20?(SDL_Color){90,174,75,255}:(SDL_Color){192,54,42,255};
        fill((SDL_FRect){hr.x+6,bar_y,82,4},(SDL_Color){49,30,25,255});
        fill((SDL_FRect){hr.x+6,bar_y,82*fmaxf(0,fminf(1,max>0?(float)hp/max:0)),4},health);
        fill((SDL_FRect){hr.x+6,bar_y+6,82,3},(SDL_Color){29,30,49,255});
        fill((SDL_FRect){hr.x+6,bar_y+6,82*fmaxf(0,fminf(1,ftmax>0?(float)ft/ftmax:0)),3},(SDL_Color){83,113,213,255});
        char values[60];snprintf(values,sizeof(values),"%d / %d",hp,max);
        button_label(0,values,(SDL_FRect){hr.x+4,bar_y+12,hr.w-8,text_line_height()},true,GOLD);
        if(inside(hr,mouse_x,mouse_y) && !party_menu_obj){
            button_overflow_hint[0]=0;
            char detail[1200];
            snprintf(detail,sizeof(detail),"%s  ·  %s : %d / %d  ·  %s : %d / %d  ·  %s",
                game_text(hname),character_text(106),hp,max,character_text(107),ft,ftmax,
                hero_selected?tr("Contrôlé","Controlled"):tr("Cliquer pour contrôler","Click to control"));
            float width=fminf(fminf(canvas_w-138,720),text_measure(0,detail)+24);
            SDL_FRect content={126,0,width-24,0};
            int rows=menu_paragraph(detail,content,0,GOLD);
            float height=rows*text_line_height()+16;
            float tip_y=hr.y+15;
            if(tutorial_gamepad && modern_tutorial_active())tip_y=fmaxf(tip_y,canvas_h*0.42f);
            SDL_FRect tip={114,fmaxf(8,fminf(canvas_h-height-8,tip_y)),width,height};
            hud_panel(tip);content.y=tip.y+8;content.h=height-16;
            menu_paragraph(detail,content,0,GOLD);
        }
    }
    int comp_rows=party_companion_rows();
    for(int row=0;row<comp_rows;row++){
        int index=party_page*comp_rows+row;if(index>=party_count)break;
        int64_t obj=party_members[index];if(!obj_handle_is_valid(obj))continue;
        SDL_FRect r=party_rect(1+row);
        bool selected=(tactical_active() && obj==tactical_actor) || obj==modern_party_selected();
        button(r,1800+index,"",-1,selected,true);
        if(exploration)button((SDL_FRect){r.x+4,r.y+4,22,22},2600+index,modern_party_detached(obj)?"/":"=",-1,false,intgame_mode_get()==INTGAME_MODE_MAIN);
        SDL_FRect portrait={r.x+27,r.y+6,40,48};
        fill(portrait,(SDL_Color){12,9,6,255});outline(portrait,selected?GOLD:MUTED);
        tactical_portrait(obj,(SDL_FRect){portrait.x+3,portrait.y+3,portrait.w-6,portrait.h-6});
        bool has_points=party_has_points(obj);
        if(has_points) {
            SDL_FRect badge={portrait.x+portrait.w-13,portrait.y+portrait.h-16,19,19};
            button(badge,2800+index,"",-1,false,true);
            fill(badge,(SDL_Color){44,31,12,255});outline(badge,GOLD);
            fill((SDL_FRect){badge.x+8,badge.y+4,3,11},GOLD);
            fill((SDL_FRect){badge.x+4,badge.y+8,11,3},GOLD);
        }
        char name[1024];object_examine(obj,player_get_local_pc_obj(),name);
        button_label(0,game_text(name),(SDL_FRect){r.x+7,r.y+56,r.w-14,text_line_height()},true,menu_control_color(r,selected,true));
        float bar_y=r.y+58+text_line_height();
        int hp=object_hp_current(obj),max=object_hp_max(obj);
        int ft=critter_fatigue_current(obj),ftmax=critter_fatigue_max(obj);
        SDL_Color health=stat_level_get(obj,STAT_POISON_LEVEL)>=20?(SDL_Color){90,174,75,255}:(SDL_Color){192,54,42,255};
        fill((SDL_FRect){r.x+6,bar_y,82,4},(SDL_Color){49,30,25,255});
        fill((SDL_FRect){r.x+6,bar_y,82*fmaxf(0,fminf(1,max>0?(float)hp/max:0)),4},health);
        fill((SDL_FRect){r.x+6,bar_y+6,82,3},(SDL_Color){29,30,49,255});
        fill((SDL_FRect){r.x+6,bar_y+6,82*fmaxf(0,fminf(1,ftmax>0?(float)ft/ftmax:0)),3},(SDL_Color){83,113,213,255});
        char values[60];snprintf(values,sizeof(values),"%d / %d",hp,max);
        button_label(0,values,(SDL_FRect){r.x+4,bar_y+12,r.w-8,text_line_height()},true,GOLD);
        if(inside(r,mouse_x,mouse_y) && !party_menu_obj){
            /* This complete description also covers truncated names/values. */
            button_overflow_hint[0]=0;
            char detail[1200];snprintf(detail,sizeof(detail),"%s  ·  %s : %d / %d  ·  %s : %d / %d%s%s",game_text(name),character_text(106),hp,max,character_text(107),ft,ftmax,exploration?"  ·  ":"",!exploration?"":modern_party_detached(obj)?tr("Détaché — cliquer / pour regrouper","Ungrouped — click / to group"):tr("Groupé — cliquer = pour détacher","Grouped — click = to ungroup"));
            if(has_points) {
                size_t used=strlen(detail);
                snprintf(detail+used,sizeof(detail)-used,"  ·  %s : %d (+)",character_text(0),stat_level_get(obj,STAT_UNSPENT_POINTS));
            }
            float width=fminf(fminf(canvas_w-138,720),text_measure(0,detail)+24);
            SDL_FRect content={126,0,width-24,0};
            int rows=menu_paragraph(detail,content,0,GOLD);
            float height=rows*text_line_height()+16;
            float tip_y=r.y+15;
            if(tutorial_gamepad && modern_tutorial_active())tip_y=fmaxf(tip_y,canvas_h*0.42f);
            SDL_FRect tip={114,fmaxf(8,fminf(canvas_h-height-8,tip_y)),width,height};
            hud_panel(tip);content.y=tip.y+8;content.h=height-16;
            menu_paragraph(detail,content,0,GOLD);
        }
    }
    if(party_count>comp_rows){
        float y=88+(1+comp_rows)*party_row_height();
        button((SDL_FRect){12,y,43,27},1930,"<",-1,false,party_page>0);
        button((SDL_FRect){63,y,43,27},1931,">",-1,false,(party_page+1)*comp_rows<party_count);
    }
    if(party_menu_obj){
        SDL_FRect r=party_menu_rect();hud_panel(r);
        for(int i=0;i<8;i++){
            const char* label=game_text(modern_follower_text(i));
            if(i==FOLLOWER_UI_COMMAND_WAIT && critter_is_bound_familiar(party_menu_obj)
                && (obj_field_int32_get(party_menu_obj,OBJ_F_NPC_FLAGS)&ONF_AI_WAIT_HERE))
                label=tr("Suivre","Follow");
            tactical_button((SDL_FRect){r.x+8,r.y+8+i*35,r.w-16,31},1940+i,label,false,modern_follower_command_available(party_menu_obj,i));
        }
        if(party_can_dismiss(party_menu_obj))
            tactical_button((SDL_FRect){r.x+8,r.y+288,r.w-16,31},1948,tr("Renvoyer le familier","Dismiss familiar"),false,true);
    }
}
static void party_control_portrait(int64_t obj)
{
    int64_t previous=combat_input_actor();
    if(obj==previous)obj=OBJ_HANDLE_NULL;
    bool changed=modern_party_select(obj);
    int64_t actor=combat_input_actor();
    combat_log_control(previous,actor,changed?"portrait":"portrait_rejected");
    if(changed && actor)location_origin_set(obj_field_int64_get(actor,OBJ_F_LOCATION));
}

static bool party_action(int action)
{
    if(action>=2800 && action<2928) {
        if(party_has_points(party_action_obj))modern_follower_command(party_action_obj,7);
        return true;
    }
    if(action==2730){
        int64_t pc=player_get_local_pc_obj();
        if(tactical_active() && intgame_mode_get()==INTGAME_MODE_MAIN && pc){
            if(!combat_shared_turn_select(pc))tactical_camera_focus(pc,false);
        } else {
            party_control_portrait(0);
        }
        return true;
    }
    if(action>=2600 && action<2728){
        modern_party_set_grouped(party_action_obj,modern_party_detached(party_action_obj));return true;
    }
    if(action==1930 || action==1931){party_page+=action==1930?-1:1;if(party_page<0)party_page=0;return true;}
    if(action==1948){
        int64_t obj=party_action_obj;
        if(!party_can_dismiss(obj))return true;
        const SDL_MessageBoxButtonData choices[]={
            {SDL_MESSAGEBOX_BUTTON_ESCAPEKEY_DEFAULT|SDL_MESSAGEBOX_BUTTON_RETURNKEY_DEFAULT,0,tr("Garder","Keep")},
            {0,1,tr("Renvoyer","Dismiss")}
        };
        SDL_MessageBoxData box={SDL_MESSAGEBOX_WARNING,window,tr("Renvoyer le familier","Dismiss familiar"),
            tr("Ce familier disparaîtra définitivement. Le renvoyer ?","This familiar will disappear permanently. Dismiss it?"),2,choices,NULL};
        int choice=0;
        if(SDL_ShowMessageBox(&box,&choice) && choice==1 && party_can_dismiss(obj)){
            modern_party_set_grouped(obj,true);
            critter_dismiss_familiar(obj);
        }
        return true;
    }
    if(action>=1940 && action<1948){modern_follower_command(party_action_obj,action-1940);return true;}
    if(action<1800 || action>=1928)return false;
    int64_t obj=party_action_obj;
    if(!obj || !obj_handle_is_valid(obj) || !player_is_local_pc_obj(critter_pc_leader_get(obj)))return true;
    if(intgame_mode_get()==INTGAME_MODE_DIALOG)return true;
    if(tactical_active() && intgame_mode_get()==INTGAME_MODE_MAIN){
        if(!combat_shared_turn_select(obj))tactical_camera_focus(obj,false);return true;
    }
    if(!tactical_active() && intgame_mode_get()==INTGAME_MODE_MAIN){
        party_control_portrait(obj);
        return true;
    }
    if(tactical_active() && !combat_input_ready(combat_input_actor()))return true;
    TargetDescriptor td;target_descriptor_set_obj(&td,obj);sub_54EA80(&td);
    return true;
}
static int64_t party_button_object(int action)
{
    if(action>=1800 && action<1800+party_count)return party_members[action-1800];
    if(action>=2600 && action<2600+party_count)return party_members[action-2600];
    if(action>=2800 && action<2800+party_count)return party_members[action-2800];
    return party_menu_obj;
}

static void party_open_commands(int64_t obj,float y)
{
    modern_follower_log_menu(obj);
    party_menu_obj=obj;
    party_menu_y=fminf(canvas_h-130-party_menu_rect().h,fmaxf(88,y));
}

static bool party_event(SDL_Event* event)
{
    if(!party_visible()){party_menu_obj=0;party_capture=false;return false;}
    int ww,wh;SDL_GetWindowSize(window,&ww,&wh);if(ww<=0 || wh<=0)return false;
    if(party_menu_obj && (event->type==SDL_EVENT_KEY_DOWN || event->type==SDL_EVENT_KEY_UP) && event->key.scancode==SDL_SCANCODE_ESCAPE){
        if(event->type==SDL_EVENT_KEY_DOWN)party_menu_obj=0;return true;
    }
    if(event->type==SDL_EVENT_MOUSE_MOTION)return party_region(event->motion.x*canvas_w/ww,event->motion.y*canvas_h/wh);
    if(event->type==SDL_EVENT_MOUSE_WHEEL){
        if(!party_region(event->wheel.mouse_x*canvas_w/ww,event->wheel.mouse_y*canvas_h/wh))return false;
        if(!party_menu_obj){float delta=event->wheel.direction==SDL_MOUSEWHEEL_FLIPPED?-event->wheel.y:event->wheel.y;
            if(delta>0 && party_page>0)party_page--;else if(delta<0 && (party_page+1)*party_companion_rows()<party_count)party_page++;}
        return true;
    }
    if(event->type!=SDL_EVENT_MOUSE_BUTTON_DOWN && event->type!=SDL_EVENT_MOUSE_BUTTON_UP)return false;
    float x=event->button.x*canvas_w/ww,y=event->button.y*canvas_h/wh;
    if(event->button.down){
        if(!party_menu_obj && !party_region(x,y))return false;
        party_capture=true;party_pressed=hit(x,y);party_pressed_button=event->button.button;
        party_pressed_obj=party_button_object(party_pressed);
        if(party_menu_obj && !inside(party_menu_rect(),x,y)){party_menu_obj=0;party_pressed=-1;}
        return true;
    }
    if(!party_capture)return false;
    party_capture=false;
    if(event->button.button!=party_pressed_button || party_pressed!=hit(x,y))return true;
    if(!combat_realtime_active() && party_pressed_button==SDL_BUTTON_RIGHT && party_pressed>=1800 && party_pressed<1928){
        party_open_commands(party_pressed_obj,y);
    } else if(party_pressed_button==SDL_BUTTON_LEFT && party_pressed>=1800){
        party_action_obj=party_pressed_obj;pending_action=party_pressed;party_menu_obj=0;
    }
    return true;
}
