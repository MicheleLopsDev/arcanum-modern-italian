#!/usr/bin/env python3
"""Check turn-based movement for party members, AI companions and enemies."""
from pathlib import Path
import os, re, shlex, subprocess, tempfile

root = Path(__file__).resolve().parents[1]/'source/src/game'
def function(file, name):
    source = (root/file).read_text()
    m = re.search(r'^\w[^\n]*\b'+name+r'\([^;\n]*\)\n\{',source,re.M)
    assert m,name
    return source[m.start():source.index('\n}',m.end())+2]+'\n'

code = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#define ALWAYS_RUN_KEY 1
#define SDL_KMOD_CTRL 1
#define SDL_KMOD_NUM 2
#define MULTIPLAYER_ALWAYS_RUN 1
static bool tactical_enabled=true,combat_turn_based_active=true,combat_fast_turn_based;
static bool controlled[5]={false,true,true,false,true};
static bool always_run,network;
static int64_t actor=2;
static int settings,modifiers;
static bool combat_player_controls(int64_t obj){return controlled[obj]&&(obj==1||(tactical_enabled&&combat_turn_based_active));}
static int64_t combat_turn_based_whos_turn_get(void){return actor;}
static bool tig_net_is_active(void){return network;}
static int multiplayer_find_slot_from_obj(int64_t obj){return obj==1?0:-1;}
static int multiplayer_flags_get(int slot){(void)slot;return 1;}
static int settings_get_value(int* s,int key){(void)s;(void)key;return always_run;}
static bool tig_kb_get_modifier(int flag){return (modifiers&flag)!=0;}
''' + function('combat.c','sub_4B8040') + function('anim.c','get_always_run') + r'''
int main(void){
 /* Both allies animate even before drawing weapons; no Virgil-specific ID. */
 for(actor=2;actor<=4;actor+=2){
  for(int fast=0;fast<=1;fast++){
   combat_fast_turn_based=fast;
   assert(!sub_4B8040(actor));
  }
  for(int run=0;run<=1;run++)for(modifiers=0;modifiers<4;modifiers++){
   always_run=run;assert(get_always_run(actor)==get_always_run(1));
  }
 }
 /* Switching one ally to AI must not skip its route. Actor 3 is an enemy. */
 controlled[2]=false;
 for(actor=1;actor<=4;actor++){
  for(int tactical=0;tactical<=1;tactical++)for(int fast=0;fast<=1;fast++){
   tactical_enabled=tactical;combat_fast_turn_based=fast;
   combat_turn_based_active=true;
   assert(sub_4B8040(actor)==(!tactical&&fast));
   assert(!sub_4B8040(actor==1?2:1));
   combat_turn_based_active=false;
   assert(!sub_4B8040(actor));
  }
 }
 controlled[2]=true;
 /* Outside tactical combat, NPC preferences ignore the player's modifier. */
 combat_turn_based_active=false;always_run=true;modifiers=SDL_KMOD_CTRL;
 assert(get_always_run(2)&&!get_always_run(1));
 network=true;assert(get_always_run(1)&&!get_always_run(2));
 puts("PASS: manual and AI allies, enemies, Classic fast turns, walk/run controls and network isolation");
}
'''
with tempfile.TemporaryDirectory(prefix='arcanum-movement-') as directory:
    p=Path(directory);(p/'test.c').write_text(code)
    subprocess.run([*shlex.split(os.environ.get('CC','cc')),'-std=c17','-Wall','-Wextra',str(p/'test.c'),'-o',str(p/'test')],check=True)
    subprocess.run([str(p/'test')],check=True)
