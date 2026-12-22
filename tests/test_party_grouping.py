from pathlib import Path
import os
import shlex
import subprocess
import tempfile

root=Path(__file__).resolve().parents[1]
body=(root/'source/src/ui/modern_party_control.inc').read_text()
ui=(root/'source/src/ui/follower_ui.c').read_text()

def function(signature):
    start=ui.index(signature+'\n{')
    return ui[start:ui.index('\n}',start)+2]+'\n'

code=r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
static bool bound_familiar;
static bool critter_can_command_familiar(int64_t obj){return obj==2 && bound_familiar;}
#define OBJ_HANDLE_NULL 0
#define INTGAME_MODE_MAIN 0
#define INTGAME_MODE_SKILL 1
#define INTGAME_MODE_SPELL 2
#define INTGAME_MODE_ITEM 3
static int mode;
static int intgame_mode_get(void){return mode;}
static bool intgame_mode_set(int value){mode=value;return true;}
static void object_hover_obj_set(int64_t obj){assert(!obj);}
static void dialog_speaker_set(int64_t value,int64_t npc){(void)value;(void)npc;}
#define OBJ_TYPE_NPC 1
#define OBJ_F_FLAGS 4
#define OBJ_F_NPC_FLAGS 5
#define ONF_AI_WAIT_HERE 1
#define OF_DESTROYED 1
#define OF_EXTINCT 2
#define OF_OFF 4
static void combat_log_control(int64_t from,int64_t to,const char* why){assert(from==2&&to==1&&why);}
#define OBJ_F_TYPE 1
#define OBJ_F_CRITTER_FLAGS 2
#define OBJ_F_SPELL_FLAGS 3
#define OCF_FLEEING 1
#define OCF_SPELL_FLEE 2
#define OCF_SURRENDERED 4
#define OSF_MIND_CONTROLLED 8
typedef struct {int64_t id;} ObjectID;
typedef FILE TigFile;
static bool combat,dialog,interruptible=true,alive=true,member=true;
static int interruptions,flags,spells,object_flags,catchups,npc_flags;
static bool ai_follower_release(int64_t obj,int64_t target){(void)obj;(void)target;catchups++;return false;}
static bool obj_handle_is_valid(int64_t obj){return obj>=1&&obj<=3;}
static int64_t player_get_local_pc_obj(void){return 1;}
static int obj_field_int32_get(int64_t obj,int field){
 if(field==OBJ_F_NPC_FLAGS)return npc_flags;
 if(field==OBJ_F_FLAGS)return object_flags;
 if(field==OBJ_F_TYPE)return obj==1?0:OBJ_TYPE_NPC;
 return field==OBJ_F_CRITTER_FLAGS?flags:spells;
}
static int64_t critter_pc_leader_get(int64_t obj){return member&&obj==2?1:0;}
static ObjectID obj_get_id(int64_t obj){return (ObjectID){obj};}
static bool objid_is_equal(ObjectID a,ObjectID b){return a.id==b.id;}
static bool realtime;
static bool combat_realtime_active(void){return realtime;}
static bool combat_turn_based_is_active(void){return combat;}
static bool dialog_ui_is_in_dialog(int64_t obj){(void)obj;return dialog;}
static bool critter_is_active(int64_t obj){return obj&&alive&&!(object_flags&OF_OFF);}
static bool sub_424070(int64_t obj,int a,int b,int c){(void)obj;(void)a;(void)b;(void)c;interruptions++;return interruptible;}
static FILE* tig_file_fopen(const char* path,const char* mode){(void)path;return fopen("party.dat",mode);}
static bool simulate_short_read;
static size_t tig_file_fread(void* value,size_t size,size_t count,TigFile* file){
    return simulate_short_read?0:fread(value,size,count,file);
}
static const char* gamelib_save_read_refusal_detail(TigFile* stream,const char* unreadable,const char* truncated){
    assert(stream);assert(!strcmp(unreadable,"modern-party.dat:unreadable"));
    assert(!strcmp(truncated,"modern-party.dat:truncated"));
    return simulate_short_read?unreadable:NULL;
}
static unsigned refusal_count;
static void gamelib_save_log(const char* event,const char* detail){
    assert(!strcmp(event,"load_refused"));
    assert(!strcmp(detail,"modern-party.dat:unreadable"));
    refusal_count++;
}
#define tig_file_fwrite fwrite
#define tig_file_fclose fclose
typedef uint64_t Uint64;
static Uint64 now;
static Uint64 SDL_GetTicks(void){return now;}
static bool busy,paused;
static int follows,stops,distance=6;
static bool tig_net_is_active(void){return false;}
static bool gamelib_in_load(void){return false;}
static bool sub_45B300(void){return paused;}
static bool dialog_ui_is_local_pc_in_dialog(void){return dialog;}
static bool sub_423300(int64_t obj,void* id){assert(obj==1&&!id);return busy;}
static void party_stop_following(int64_t obj){if(obj==1)stops++;}
static int object_dist(int64_t obj,int64_t target){assert(obj==1&&target==2);return distance;}
static bool anim_goal_follow_obj(int64_t obj,int64_t target){assert(obj==1&&target==2);follows++;return true;}
''' + body + r'''
enum { FOLLOWER_UI_BUTTON_COUNT=3, TIG_WINDOW_HANDLE_INVALID=-1 };
static bool follower_ui_initialized=true, follower_ui_visible;
static int follower_ui_top_index, follower_ui_followers_count;
static int follower_ui_windows[]={0,1,2}, follower_ui_drop_down_menu_window;
static int hidden, refreshes;
static void tig_window_hide(int window){hidden|=1<<window;}
static void follower_ui_drop_down_menu_destroy(void){follower_ui_drop_down_menu_window=TIG_WINDOW_HANDLE_INVALID;}
static void follower_ui_refresh(void){refreshes++;}
static char last_event[128];
static void modern_diagnostic_log_append(const char* path,const char* previous,const char* message){
    assert(!strcmp(path,"ArcanumModern/follower-events.log"));
    assert(!strcmp(previous,"ArcanumModern/follower-events.previous.log"));
    snprintf(last_event,sizeof(last_event),"%s",message);
}
void follower_ui_hide(void);
'''
for signature in ('static void follower_ui_log_party(const char* event)', 'void follower_ui_reset(void)',
                  'void follower_ui_hide(void)', 'void follower_ui_show(void)'):
    code+=function(signature)
code+=r'''
int main(void){
 assert(party_control_load());assert(!modern_party_detached(2));
 assert(!modern_party_set_grouped(3,false));
 assert(modern_party_set_grouped(2,false));assert(interruptions==1&&modern_party_detached(2));
 assert(modern_party_select(2)&&modern_party_selected()==2&&interruptions==1);
 mode=INTGAME_MODE_SKILL;assert(modern_party_select(0)&&mode==INTGAME_MODE_MAIN);assert(catchups==0);
 assert(modern_party_select(2));
 // Pause, resume, then save while the portraits are hidden.
 follower_ui_visible=false;follower_ui_top_index=1;
 for(int i=0;i<2;i++){
    follower_ui_hide();
    assert(modern_party_selected()==2 && modern_party_detached(2));
    assert(!strcmp(last_event,"time_ms=0 event=panel_hide selected=1 detached=1"));
    assert(hidden==7 && follower_ui_drop_down_menu_window==TIG_WINDOW_HANDLE_INVALID);
    if(i==1)assert(party_control_save());
    follower_ui_show();
    assert(!strcmp(last_event,"time_ms=0 event=panel_show selected=1 detached=1"));
    assert(refreshes==i+1 && !follower_ui_visible && follower_ui_top_index==1);
    assert(modern_party_selected()==2 && !modern_party_follow_target(2,1));
 }
 follower_ui_reset();
 assert(strstr(last_event,"event=party_reset selected=1 detached=1"));
 assert(!modern_party_selected() && !modern_party_detached(2));
 assert(follower_ui_visible && follower_ui_top_index==0);
 assert(party_control_load()&&modern_party_detached(2)&&!modern_party_selected());
 assert(modern_party_select(2));combat=true;
 assert(!modern_party_selected()&&!modern_party_set_grouped(2,true));
 combat=false;realtime=true;
 assert(!modern_party_selected()&&modern_party_select(2)&&modern_party_selected()==2);
 assert(!modern_party_detached(2)&&!modern_party_set_grouped(2,true));
 assert(!modern_party_select(3)&&modern_party_selected()==2);
 assert(modern_party_select(0)&&!modern_party_selected()&&catchups==0);
 realtime=false;assert(modern_party_detached(2));
 assert(modern_party_set_grouped(2,true)&&!modern_party_detached(2));
 realtime=true;assert(modern_party_select(2)&&modern_party_selected()==2);
 assert(interruptions==1&&party_detached_count==0);
 flags=OCF_FLEEING;assert(!modern_party_selected()&&!modern_party_select(2));flags=0;
 assert(modern_party_select(2));realtime=false;
 assert(modern_party_selected()==2&&!modern_party_detached(2));
 object_flags=OF_OFF;assert(!modern_party_selected());object_flags=0;assert(modern_party_selected()==2);
 assert(modern_party_follow_target(1,0)==2 && modern_party_follow_target(3,1)==2);
 follower_ui_hide();follower_ui_show();
 assert(modern_party_selected()==2 && modern_party_follow_target(1,0)==2);
 assert(modern_party_follow_target(2,1)==0 && modern_party_follow_target(4,5)==5);
 int64_t members[]={2,3};
 paused=true;modern_party_follow_tick(members,2);paused=false;assert(!follows&&!stops);
 busy=true;modern_party_follow_tick(members,2);busy=false;assert(!follows&&stops==1);
 now=200;distance=4;modern_party_follow_tick(members,2);assert(!follows);
 now=400;distance=6;modern_party_follow_tick(members,2);assert(follows==1);
 now=410;modern_party_follow_tick(members,2);assert(follows==1);
 assert(modern_party_set_grouped(2,false)&&modern_party_selected()==2);
 modern_party_follow_tick(members,2);assert(follows==1&&stops==2);
 assert(modern_party_follow_target(1,0)==0 && modern_party_follow_target(3,1)==1);
 realtime=true;assert(modern_party_follow_target(1,0)==0);realtime=false;
 assert(modern_party_set_grouped(2,true)&&modern_party_selected()==2);
 modern_party_follow_tick(members,2);assert(follows==2);
 npc_flags=ONF_AI_WAIT_HERE;assert(modern_party_follow_target(1,0)==0);npc_flags=0;
 assert(modern_party_select(0)&&catchups==1);
 assert(modern_party_select(2)&&!modern_party_detached(2)&&modern_party_follow_target(1,0)==2);
 assert(modern_party_select(0)&&modern_party_follow_target(1,0)==0);
 assert(modern_party_select(2));object_flags=OF_OFF;modern_party_follow_tick(members,2);
 object_flags=0;assert(!modern_party_selected());
 dialog=true;assert(!modern_party_select(2));dialog=false;
 interruptible=false;assert(!modern_party_select(2)&&!modern_party_detached(2));
 interruptible=true;spells=OSF_MIND_CONTROLLED;assert(!modern_party_select(2));
 bound_familiar=true;assert(modern_party_select(2));bound_familiar=false;assert(!modern_party_selected());
 spells=0;assert(modern_party_select(2));member=false;assert(!modern_party_selected());member=true;
 assert(modern_party_select(2));alive=false;assert(!modern_party_selected());alive=true;
 for(int state=1;state<=3;state++){object_flags=state;assert(!modern_party_select(2)&&!modern_party_set_grouped(2,true)&&!modern_party_selected());}
 object_flags=0;
 assert(modern_party_set_grouped(2,true));assert(party_control_save());
 party_detached_count=1;assert(party_control_load()&&!modern_party_detached(2));
 assert(refusal_count==0);assert(party_control_save());
 simulate_short_read=true;
 assert(!party_control_load()&&party_detached_count==0&&refusal_count==1);
 simulate_short_read=false;
 puts("PASS: grouping, selection, membership, combat/dialog guards and save/load");
}
'''
with tempfile.TemporaryDirectory(prefix='arcanum-grouping-') as directory:
    p=Path(directory);(p/'test.c').write_text(code)
    subprocess.run([*shlex.split(os.environ.get('CC','cc')),'-std=c17','-Wall','-Wextra',str(p/'test.c'),'-o',str(p/'test')],check=True)
    subprocess.run([str(p/'test')],cwd=p,check=True)
