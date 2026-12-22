"""Run the production combat planners without an installation or a save."""
import json
import os
import re
from pathlib import Path
import shlex
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
# Keep the native exclusions in sync with the campaign catalogue, including
# instances which use a common description and a unique GUID.
catalogue = json.loads((root / "resources/aid/descriptions.json").read_text(encoding="utf-8"))
quest_ids = {row["id"] for row in catalogue["entries"] if "[quest]" in row["en"].lower()}
adapter = (root / "source/src/game/modern_combat_ai.c").read_text(encoding="utf-8")
table = adapter.split("protected_ids[] = {")[1].split("};")[0]
assert quest_ids == set(map(int, re.findall(r"\d+", table)))
for row in catalogue["variants"]:
    if row["description"] not in quest_ids and row["effect"] in quest_ids:
        assert ('{%d,"%s"}' % (row["description"], row["guid"])) in adapter

idle_check = adapter[adapter.index("static void check_realtime_idle("):adapter.index("static void trace_decision(")]
movement = adapter[adapter.index("typedef struct AiReach"):adapter.index('#include "modern_ai_spells.inc"')]
fixture = r'''
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include "game/modern_ai_planner.h"

/* A corridor with room to approach the leader. No hidden target lookup. */
enum { MAX_STEPS=8, OF_DESTROYED=1, OF_OFF=2, PATH_FLAG_0x0002=2,
       PATH_FLAG_0x0004=4, PATH_FLAG_0x0400=1024 };
typedef uint64_t Uint64;
typedef unsigned PathFlags;
typedef struct { int64_t actor; int distance; bool ally, detached, locked; } Profile;
typedef struct { int64_t last_seen, previous; Uint64 idle_since, next_idle_check; } AiMemory;
static AiMemory memory[2];
typedef struct {
    Profile profile;
    AiMemory* history;
    AiBattlefield field;
    int64_t enemies[AI_TARGETS], tiles[AI_TILES], origin;
    int enemy_count, focus, points, step, range, budget_ms, regroup_distance;
    Uint64 started, now;
    bool realtime, root, run, flood_limited;
} AiWorldSnapshot;
typedef struct {
    int64_t actor, from, to;
    int capacity;
    int8_t* rotations;
    unsigned flags;
    int extra;
} PathCreateInfo;
static bool reachable=true, dead;
static int64_t hazard;
#define SDL_min(a,b) ((a)<(b)?(a):(b))
#define SDL_clamp(v,a,b) ((v)<(a)?(a):SDL_min(v,b))
#define SDL_GetTicks() 0
#define critter_pc_leader_get(actor) ((actor)==2 ? 1 : 0)
#define obj_handle_is_valid(obj) ((obj)>0)
#define player_is_local_pc_obj(obj) ((obj)==1)
#define obj_field_int32_get(obj,field) 0
#define critter_is_dead(obj) dead
#define location_dist(a,b) llabs((a)-(b))
#define LOCATION_GET_X(loc) (loc)
#define LOCATION_GET_Y(loc) 0
#define exposure(s,loc) 0
#define terrain(s,loc) ((loc)==hazard ? 1000 : 0)
#define affordable(s,cost) ((s)->points>=(cost))
#define expired(s) false
#define critter_can_open_portals(actor) true
#define critter_can_jump_window(actor) false
#define path_translate_flags(flags) (flags)
#define attack_line(s,from,to) true
#define tile_is_blocking(loc,loose) ((loc)==20)
#define object_calc_traversal_cost(a,l,r,t,b,k,w) ((void)(t),(void)(k),0)
static int64_t position(int64_t obj) {
    assert(obj==1 || obj==3);
    return obj==1 ? 20 : 24;
}
static bool location_in_dir(int64_t loc, int dir, int64_t* out) {
    *out=loc+(dir ? -1 : 1);
    return dir<2;
}
static int path_make_to_goals_timed(PathCreateInfo* path, int64_t* goals, int n, int ms) {
    assert(n==2 && goals[1]==19 && ms>0);
    path->rotations[0]=0;
    return reachable ? 8 : 0;
}
static bool busy;
static int reports;
#define sub_423300(actor,id) busy
#define tig_art_id_rotation_get(id) 6
static void modern_diagnostic_log_append(const char* path,const char* previous,const char* message) {
    assert(strstr(path,"expert-idle.log") && strstr(previous,"expert-idle.previous.log"));
    assert(strstr(message,"idle_ms=") && strstr(message,"actor_slot="));
    reports++;
}
''' + movement + idle_check + r'''
static void lost_contact(void)
{
    AiWorldSnapshot s={.history=&memory[0],.now=100,.profile={.actor=2,.ally=true}};
    AiPlan plan={0};
    check_realtime_idle(&s,&plan);
    s.now=9000;
    check_realtime_idle(&s,&plan);
    assert(!plan.first.kind && !reports);
    s.realtime=true;
    check_realtime_idle(&s,&plan);
    s.now=11499;
    check_realtime_idle(&s,&plan);
    assert(!plan.first.kind && !reports);
    s.now++;
    busy=true;
    check_realtime_idle(&s,&plan);
    assert(!plan.first.kind);
    busy=false;
    check_realtime_idle(&s,&plan);
    assert(plan.first.kind==AI_TURN && plan.first.detail==2 && reports==1);
    plan=(AiPlan){0};
    s.now+=4000;
    check_realtime_idle(&s,&plan);
    assert(!plan.first.kind && reports==1);
    s.now+=1000;
    s.enemy_count=1;
    check_realtime_idle(&s,&plan);
    assert(!plan.first.kind && reports==2);
    s.enemy_count=0;
    s.now+=5000;
    plan.first=(AiAction){.kind=AI_TURN,.detail=7};
    check_realtime_idle(&s,&plan);
    assert(plan.first.detail==7 && reports==2);
    plan=(AiPlan){0};
    s.now+=100;
    check_realtime_idle(&s,&plan);
    assert(!plan.first.kind && reports==2);
}

static void regroup(void)
{
    AiMemory history={0};
    AiWorldSnapshot s={.profile={.actor=2,.ally=true},.history=&history,.origin=11,
        .range=12,.points=13,.step=1,.budget_ms=16,.run=true};
    s.profile.ally=false; assert(!movement_goal(&s));
    s.profile.ally=true; s.realtime=true; assert(!movement_goal(&s));
    s.realtime=false; s.profile.detached=true; assert(!movement_goal(&s));
    s.profile.detached=false; s.profile.locked=true; assert(!movement_goal(&s));
    s.profile.locked=false; dead=true; assert(!movement_goal(&s)); dead=false;
    s.origin=18; assert(!movement_goal(&s)); s.origin=11;
    history.last_seen=7; assert(movement_goal(&s)==7);
    s.enemy_count=1; s.enemies[0]=3; assert(movement_goal(&s)==24);
    assert(!s.regroup_distance);
    s.enemy_count=0; history.last_seen=0;
    s.root=true; positions(&s); assert(s.field.positions==1); s.root=false;
    reachable=false; positions(&s); assert(s.field.positions==1); reachable=true;
    hazard=12; positions(&s); assert(!ai_search(&s.field,13,30,2).first.kind); hazard=0;
    positions(&s);
    AiPlan plan=ai_search(&s.field,13,30,2);
    assert(s.regroup_distance==9 && plan.first.kind==AI_MOVE);
    assert(plan.first.location==12 && plan.first.cost<=13 && plan.points>=0);
    assert(s.tiles[plan.first.destination]==18);
}

static AiAction hit(int cost, int damage, int shots)
{
    return (AiAction){.kind=AI_HIT, .cost=cost, .damage=damage, .shots=shots};
}

static void tied_targets(void)
{
    AiBattlefield f={.positions=1,.hp={20,20}};
    AiAction first=hit(4,8,1);
    first.target=1;
    ai_offer(&f.options[0],first);
    ai_offer(&f.options[0],hit(4,8,1));
    ai_offer(&f.options[0],hit(4,18,0));
    for(int repeat=0;repeat<3;repeat++){
        AiPlan turn=ai_search(&f,4,10,4);
        AiPlan realtime=ai_realtime_search(&f,10,2);
        assert(turn.evaluated==2 && turn.first.target==1);
        assert(realtime.evaluated==2 && realtime.first.target==1);
    }
    assert(ai_search(&f,3,10,4).evaluated==0);
}

static void realtime_scenarios(void)
{
    AiBattlefield f={.positions=2,.hp={25}};
    f.travel[1]=(AiAction){.kind=AI_MOVE,.cost=2,.destination=1};
    ai_offer(&f.options[1],hit(4,16,1));
    assert(!ai_realtime_search(&f,10,1).first.kind);
    assert(ai_realtime_search(&f,10,2).first.kind==AI_MOVE);
    ai_offer(&f.options[0],hit(4,11,1));
    assert(ai_realtime_search(&f,10,2).first.kind==AI_HIT);
    f.exposure[0]=18;
    assert(ai_realtime_search(&f,10,2).first.kind==AI_MOVE);
    f.exposure[1]=100;
    assert(ai_realtime_search(&f,10,2).first.kind==AI_HIT);
    f.options[0].actions[0].shots=0;
    ai_offer(&f.options[0],(AiAction){.kind=AI_CAST,.cost=4,.damage=30,.fatigue=7});
    assert(!ai_realtime_search(&f,7,2).first.kind);
    assert(ai_realtime_search(&f,8,2).first.kind==AI_CAST);
    ai_offer(&f.options[0],(AiAction){.kind=AI_USE,.cost=4,.utility=45,.once=true});
    assert(ai_realtime_search(&f,8,2).first.kind==AI_USE);
    /* There is no AP pool. A slow weapon remains a valid choice. */
    f.options[0]=(AiOptions){0};
    ai_offer(&f.options[0],hit(10,8,1));
    assert(ai_realtime_search(&f,1,1).first.kind==AI_HIT);
    assert(!ai_search(&f,5,1,1).first.kind);
}

static void scenarios(void)
{
    AiBattlefield f = {.positions=2, .hp={40}, .exposure={3,0}};
    assert(!ai_search(&f, 4, 5, 4).first.kind);
    f.travel[1]=(AiAction){.kind=AI_MOVE, .cost=3, .utility=-4, .destination=1};
    ai_offer(&f.options[1],hit(4,17,1));
    ai_offer(&f.options[0],hit(4,6,2));
    AiBattlefield original=f;
    assert(ai_search(&f,7,10,1).first.kind==AI_HIT);
    assert(ai_search(&f,6,10,4).first.kind==AI_HIT);
    AiPlan p=ai_search(&f,7,10,4);
    assert(p.first.kind==AI_MOVE && p.points==0 && p.harm[0]==17);
    assert(!memcmp(&f,&original,sizeof f));
    f.exposure[1]=100;
    p=ai_search(&f,50,10,4);
    assert(p.first.kind==AI_HIT && p.attacks==2 && p.harm[0]==12);
    ai_offer(&f.options[0],(AiAction){.kind=AI_USE,.utility=40,.cost=4,.once=true});
    p=ai_search(&f,8,10,4);
    assert(p.first.kind==AI_USE && p.attacks==1 && p.score==43);
    ai_offer(&f.options[0],(AiAction){.kind=AI_CAST,.utility=99,.cost=4,.fatigue=10});
    assert(ai_search(&f,4,10,4).first.kind==AI_USE);
    assert(ai_search(&f,4,11,4).first.kind==AI_CAST);
    f=(AiBattlefield){.positions=1,.hp={3,30},.threat={12,2}};
    ai_offer(&f.options[0],hit(2,7,9));
    AiAction other=hit(2,12,9);
    other.target=1;
    ai_offer(&f.options[0],other);
    p=ai_search(&f,4,10,4);
    assert(p.harm[0]==7 && p.harm[1]==12 && p.score==35);
    f.hp[1]=1000;
    for(int i=1;i<=50;i++){
        other.damage=i;
        ai_offer(&f.options[0],other);
    }
    assert(f.options[0].count==AI_CHOICES && f.options[0].actions[0].damage==50);
    assert(ai_search(&f,100,10,99).attacks==AI_DEPTH);
}

/* Paired small duels. Both sides have identical weapons and the same AP.
 * The baseline always takes the strongest immediate shot. The other side
 * searches sequences. Play each seed twice, swapping initiative. */
static int duel(unsigned seed, int first)
{
    int hp[2]={60,60};
    int ap=6+(seed%7);
    int quick=3+(seed/7)%6;
    int heavy=quick+1+(seed/42)%9;
    for(int turn=0;turn<100;turn++){
        int actor=(turn+first)%2, target=1-actor;
        int points=ap;
        while(points>=3){
            AiBattlefield f={.positions=1,.hp={hp[target]}};
            ai_offer(&f.options[0],hit(3,quick,4));
            ai_offer(&f.options[0],hit(6,heavy,4));
            AiPlan p=ai_search(&f,points,20,actor?1:4);
            assert(p.first.kind==AI_HIT && p.first.cost<=points);
            points-=p.first.cost;
            hp[target]-=p.first.damage;
            if(hp[target]<=0)return actor;
        }
    }
    assert(0);
    return -1;
}

static void healing(void)
{
    assert(ai_magic_heal_weight(0,55,false)==100);
    assert(ai_magic_heal_weight(-10,55,false)==100);
    assert(ai_magic_heal_weight(37,31,false)==64);
    assert(ai_magic_heal_weight(38,31,false)==0);
    assert(ai_magic_heal_weight(38,30,false)>0);
    assert(ai_magic_heal_weight(66,10,false)==35);
    assert(ai_magic_heal_weight(66,10,true)==0);
    assert(ai_magic_heal_weight(100,1,false)==0);
    AiBattlefield f={.positions=1};
    ai_offer(&f.options[0],(AiAction){.kind=AI_CAST,.cost=4,.utility=60*ai_magic_heal_weight(66,10,false)/100});
    ai_offer(&f.options[0],(AiAction){.kind=AI_SKILL,.cost=4,.utility=57});
    assert(ai_search(&f,4,20,1).first.kind==AI_SKILL);
    assert(ai_realtime_search(&f,20,1).first.kind==AI_SKILL);
}

int main(void)
{
    lost_contact();
    healing();
    regroup();
    tied_targets();
    realtime_scenarios();
    scenarios();
    int wins=0;
    for(unsigned i=0;i<1000;i++){
        for(int first=0;first<2;first++){
            int result=duel(i,first);
            assert(result==duel(i,first));
            wins+=result==0;
        }
    }
    assert(wins>1000);
    printf("Expert planner: %d/2000 against one-step search in synthetic duels\n",wins);
}
'''
with tempfile.TemporaryDirectory() as temp:
    exe = Path(temp) / 'planner'
    subprocess.run([*shlex.split(os.environ.get("CC", "cc")), "-std=c17", "-Wall",
                    "-Wextra", "-Werror", "-I", str(root / 'source/src'), "-x", "c",
                    "-", "-o", str(exe)], input=fixture, text=True, check=True)
    subprocess.run([str(exe)], check=True)
