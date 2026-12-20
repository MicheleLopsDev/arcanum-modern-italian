#!/usr/bin/env python3
"""Exercise production follow movement routing, stopping and bounded diagnostics."""
from pathlib import Path
import os
import shlex
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
source = (root/'source/src/ui/modern_ui.c').read_text()
def function(name):
    start = source.index('static int64_t '+name+'(void)')
    return source[start:source.index('\n}', start)+2]
walk = source[source.index('typedef struct FollowWalk'):source.index('\nvoid modern_ui_tick(void)')]
code = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <errno.h>
#include <math.h>
#include <string.h>
typedef uint64_t Uint64;
typedef struct { int slot; } AnimID;
typedef struct { int curr,max,flags; int64_t field_E8,field_F0; unsigned char rotations[64]; } AnimPath;
typedef struct { AnimID id; int flags,current_goal; int64_t anim_obj,extra_target_tile; struct { int type; struct {int64_t loc;} params[1]; } goals[2]; AnimPath path; } AnimRunInfo;
enum {AG_MOVE_TO_TILE,AG_RUN_TO_TILE,AG_ATTEMPT_MOVE,AGDATA_TARGET_TILE=0,OBJ_F_LOCATION=0,OBJ_F_OFFSET_X=1,OBJ_F_OFFSET_Y=2,PRIORITY_3=3,INTGAME_MODE_MAIN=0,SDL_SCANCODE_W=0,SDL_SCANCODE_A,SDL_SCANCODE_S,SDL_SCANCODE_D};
static int64_t selected,positions[4]={0,100,200,300};
static int offsets[4][2];
static bool active=true,allowed=true,keys[4],valid[4]={false,true,true,true},path_ok=true;
typedef struct {float x,y,length;} ModernPadVector;
static struct {bool enabled,active,focused;ModernPadVector left;} gamepad={true,true,true,{0}};
static bool pad_radial,detour;
static int turns[32],turn_count;
static bool pad_world_ready(void){return allowed;}
static bool pad_aiming(void){return false;}
static bool tactical_active(void){return false;}
static int critter_encumbrance_level_get(int64_t obj){(void)obj;return 0;}
static void modern_map_route_cancel_tracking(void){}
static void modern_pad_log(const char* event,int from,int to){
 if(!strcmp(event,"stick-turn")){assert(from>=0 && from<16 && turn_count<32);turns[turn_count++]=to;}
}
static unsigned follow_walk_taps;
static Uint64 now=1000;
static AnimRunInfo anim_run_info[4];
static int commands[4],interrupted[4];
static int64_t player_get_local_pc_obj(void){return 1;}
static int64_t modern_party_selected(void){return valid[selected]?selected:0;}
static bool obj_handle_is_valid(int64_t obj){return valid[obj];}
static bool critter_is_active(int64_t obj){return valid[obj];}
static bool modern_follow_camera_active(void){return active;}
static bool modern_camera_enabled(void){return allowed;}
static int intgame_mode_get(void){return 0;}
static bool modern_camera_key(int key){return keys[key];}
static Uint64 SDL_GetTicks(void){return now;}
static int anim_find_first(int64_t obj){return anim_run_info[obj].anim_obj==obj?(int)obj:-1;}
static int anim_find_next(int slot,int64_t obj){(void)slot;(void)obj;return -1;}
static bool anim_id_to_run_info(AnimID* id,AnimRunInfo** run){*run=&anim_run_info[id->slot];return (*run)->anim_obj!=0;}
static bool anim_interrupt(AnimID* id,int priority){(void)priority;interrupted[id->slot]++;anim_run_info[id->slot].anim_obj=0;return true;}
static int64_t obj_field_int64_get(int64_t obj,int field){(void)field;return positions[obj];}
static int obj_field_int32_get(int64_t obj,int field){return offsets[obj][field==OBJ_F_OFFSET_Y?1:0];}
/* Encode the eight movement vectors on a grid with a row width of 100. */
static const int stride[8]={-101,-1,99,100,101,1,-99,-100};
static bool location_in_dir(int64_t tile,int dir,int64_t* out){*out=tile+stride[dir];return true;}
static bool location_in_range(int64_t tile,int dir,int steps,int64_t* out){
 *out=tile+steps*stride[dir];return true;
}
static bool anim_preview_from_tile(int64_t obj,int64_t from,int64_t dest,AnimPath* path){
 (void)obj;
 if(!path_ok)return false;
 int dy=(int)round((dest-from)/100.0),dx=(int)(dest-from)-dy*100;
 path->max=0;
 while(dx || dy){
  int step=(dx>0)-(dx<0)+100*((dy>0)-(dy<0));
  int d=0;while(d<8 && stride[d]!=step)d++;
  assert(d<8 && path->max<8);path->rotations[path->max++]=(unsigned char)d;
  dx-=(dx>0)-(dx<0);dy-=(dy>0)-(dy<0);
 }
 if(detour)path->rotations[0]=4;
 return true;
}
static int location_dist(int64_t a,int64_t b){
 int dy=(int)round((b-a)/100.0),dx=(int)(b-a)-dy*100;
 return abs(dx)>abs(dy)?abs(dx):abs(dy);
}
static bool tig_net_is_active(void){return false;}
static bool anim_preview_path(int64_t obj,int64_t dest,bool flag,AnimPath* path){(void)flag;*path=(AnimPath){.max=location_dist(dest,positions[obj])};return path_ok;}
static bool anim_goal_move_to_tile(int64_t obj,int64_t dest){commands[obj]++;anim_run_info[obj]=(AnimRunInfo){.id={.slot=(int)obj},.flags=0x01,.current_goal=0,.anim_obj=obj,.path={.curr=0,.max=8,.field_E8=positions[obj]}};anim_run_info[obj].goals[0].type=AG_MOVE_TO_TILE;anim_run_info[obj].goals[0].params[0].loc=dest;return true;}
static bool anim_goal_walk_to_tile(int64_t obj,int64_t dest){return anim_goal_move_to_tile(obj,dest);}
static bool anim_goal_run_to_tile(int64_t obj,int64_t dest){
 anim_goal_move_to_tile(obj,dest);anim_run_info[obj].goals[0].type=AG_RUN_TO_TILE;return true;
}
static bool sub_423300(int64_t obj,AnimID* id){id->slot=(int)obj;return true;}
''' + function('follow_control_actor') + '\n' + walk + r'''
int main(void){
 assert(follow_control_actor()==1);
 keys[0]=true;follow_walk_tick();assert(follow_walk.pc==1 && commands[1]==1);
 /* Hold W while changing selection: finish the old actor's step and route anew. */
 selected=2;now+=16;follow_walk_tick();
 assert(follow_control_actor()==2 && follow_walk.pc==2 && commands[1]==2 && commands[2]==1);
 int hero_commands=commands[1];
 now+=300;follow_walk_tick();assert(commands[1]==hero_commands);
 /* A delayed release must shorten the companion's path too. */
 keys[0]=false;now+=16;follow_walk_tick();assert(!follow_walk.pc && commands[2]==2);
 /* Short taps, a second companion and deselection all use the same routing. */
 selected=3;follow_walk_taps=1;now+=16;follow_walk_tick();assert(follow_walk.pc==3);
 keys[0]=true;selected=0;now+=16;follow_walk_tick();assert(follow_walk.pc==1 && commands[3]==1);
 selected=2;now+=16;follow_walk_tick();assert(follow_walk.pc==2);
 valid[2]=false;now+=16;follow_walk_tick();assert(follow_walk.pc==1);
 /* Opening a menu while held stops movement; release in the menu stays stopped. */
 allowed=false;now+=16;follow_walk_tick();assert(!follow_walk.pc);
 keys[0]=false;allowed=true;now+=16;follow_walk_tick();assert(!follow_walk.pc);
 /* A path failure never redirects movement back to the hero. */
 selected=3;path_ok=false;keys[0]=true;now+=200;hero_commands=commands[1];
 follow_walk_tick();assert(!follow_walk.pc && commands[1]==hero_commands);
 /* Once an actor moves off start_tile and is near tile center, release cancels immediately. */
 path_ok=true;selected=0;keys[0]=true;now+=200;follow_walk_tick();assert(follow_walk.pc==1);
 positions[1]=102;offsets[1][0]=4;offsets[1][1]=-4;
 keys[0]=false;now+=16;follow_walk_tick();assert(!follow_walk.pc && interrupted[1]==1);
 /* Mid-stride release truncates the active path to the current step target. */
 positions[1]=100;offsets[1][0]=0;offsets[1][1]=0;
 keys[0]=true;now+=200;follow_walk_tick();assert(follow_walk.pc==1);
 positions[1]=102;offsets[1][0]=20;offsets[1][1]=0;
 anim_run_info[1].flags|=0x10;anim_run_info[1].current_goal=1;
 anim_run_info[1].goals[1].type=AG_ATTEMPT_MOVE;
 anim_run_info[1].path.curr=2;anim_run_info[1].path.max=6;
 anim_run_info[1].path.flags=0x04;anim_run_info[1].extra_target_tile=103;
 keys[0]=false;now+=16;follow_walk_tick();
 assert(!follow_walk.pc && interrupted[1]==1);
 assert(anim_run_info[1].path.max==3 && (anim_run_info[1].path.flags&0x04)==0);
 assert(anim_run_info[1].path.field_F0==103);
 /* Keyboard -> gamepad takeover -> keyboard resumption in the same direction has no stale cooldown. */
 positions[1]=100;offsets[1][0]=0;offsets[1][1]=0;
 keys[0]=true;now+=200;follow_walk_tick();assert(follow_walk.pc==1);
 gamepad.left=(ModernPadVector){0,-1,1};positions[1]=102;now+=16;follow_walk_tick();
 assert(follow_walk.pc==1 && follow_walk_animation()->goals[0].type==AG_RUN_TO_TILE);
 positions[1]+=stride[0];gamepad.left=(ModernPadVector){0};int before_resume=commands[1];now+=16;follow_walk_tick();
 assert(follow_walk.pc==1 && commands[1]==before_resume+1);
 /* Mouse click-to-move replacing the active walk is never cancelled when WASD is released. */
 anim_run_info[1].goals[0].params[0].loc=150;
 int before_mouse_release=commands[1],before_mouse_interrupt=interrupted[1];
 keys[0]=false;now+=16;follow_walk_tick();
 assert(!follow_walk.pc && anim_run_info[1].goals[0].params[0].loc==150);
 assert(commands[1]==before_mouse_release && interrupted[1]==before_mouse_interrupt);
 /* All sixteen headings including the wrap around north. No off-course detours. */
 int64_t dest;int first;
 for(int h=0;h<16;h++){
  assert(pad_heading(h*0.3926990817f,-1)==h);
  assert(pad_preview(1,10000,h,4,&dest,&first));
  assert(dest==10000+2*stride[h/2]+2*stride[((h+1)/2)&7]);
 }
 assert(pad_heading(6.27f,0)==0 && pad_heading(0.28f,0)==0 && pad_heading(0.29f,1)==1);
 detour=true;assert(!pad_preview(1,10000,1,4,&dest,&first));detour=false;
 AnimRunInfo run={.flags=0x10,.current_goal=1,.path={.max=3}};
 run.goals[1].type=AG_ATTEMPT_MOVE;run.extra_target_tile=103;
 assert(pad_stride_end(&run,102)==103 && pad_stride_end(&run,103)==103);
 run.extra_target_tile=0;run.path.flags=2;assert(pad_stride_end(&run,103)==103);
 /* A slow quarter circle traverses both intermediate headings at different frame rates.
  * A reversal, an actor change and release must not wait on smoothing or path retries. */
 valid[2]=true;
 for(int dt=7;dt<=33;dt+=13){
  turn_count=0;positions[1]=10000;selected=0;
  for(int ms=0;ms<1100;ms+=dt){
   float a=fminf(ms/1000.f,1.f)*1.57079633f;
   gamepad.left=(ModernPadVector){sinf(a),-cosf(a),1};now+=dt;follow_walk_tick();
   assert(follow_walk.pc==1);
  }
  assert(turn_count==4 && turns[0]==1 && turns[1]==2 && turns[2]==3 && turns[3]==4);
  gamepad.left=(ModernPadVector){-1,0,1};now+=dt;follow_walk_tick();
  assert(turn_count==5 && turns[4]==12 && follow_walk.direction==6);
  selected=2;gamepad.left=(ModernPadVector){0,-1,1};now+=dt;follow_walk_tick();
  assert(follow_walk.pc==2 && follow_walk.direction==0);
  gamepad.left=(ModernPadVector){0};now+=dt;follow_walk_tick();assert(!follow_walk.pc);
 }
 puts("PASS: 16 headings, diagonal turn smoothing, mid-stride previews, detours and release");
 /* Rotation is bounded and preserves errno even when the directory is absent. */
 FILE* f=fopen("ArcanumModern/follow-input.log","wb");assert(f);
 assert(!fseek(f,1024*1024-1,SEEK_SET));fputc('x',f);fclose(f);
 errno=EDOM;follow_walk_log("test",3,0,1,0,1);assert(errno==EDOM);
 assert(rename("ArcanumModern","hidden")==0);
 errno=EDOM;follow_walk_log("unwritable",3,0,1,0,0);assert(errno==EDOM);
 assert(rename("hidden","ArcanumModern")==0);
 puts("PASS: held selection changes, companion release, taps, invalid selection, menus, blocked paths and log rotation");
}
'''
with tempfile.TemporaryDirectory(prefix='arcanum-follow-input-') as folder:
    path=Path(folder);(path/'ArcanumModern').mkdir()
    (path/'test.c').write_text(code)
    subprocess.run([*shlex.split(os.environ.get('CC','cc')),'-std=c17','-Wall','-Wextra',str(path/'test.c'),'-o',str(path/'test'),'-lm'],check=True)
    subprocess.run([str(path/'test')],cwd=path,check=True)
    assert (path/'ArcanumModern/follow-input.previous.log').stat().st_size == 1024*1024
    log=(path/'ArcanumModern/follow-input.log').read_text()
    assert 'event=test actor=3 hero=1' in log and 'ticks_ms=' in log and 'outcome=1' in log
