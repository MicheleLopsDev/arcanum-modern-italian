'''Exercise the R3 target cycle before enemies have taken their first turn.'''
import os
from pathlib import Path
import shlex
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
source = (root / "source/src/ui/modern_gamepad_ui.inc").read_text(encoding="utf-8")
start = source.index("static void pad_cycle_target(void)\n{")
cycle = source[start:source.index("\n}", start) + 2]

code = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <string.h>

typedef struct ObjectNode { int64_t obj; struct ObjectNode* next; } ObjectNode;
typedef struct { ObjectNode* head; } ObjectList;
typedef int TigRect;
enum { HERO=1, ALLY, FIRST, SECOND, THIRD, BYSTANDER, HIDDEN, DEAD };
static ObjectNode nodes[DEAD];
static bool turn_based=true, armed=true, active[DEAD+1], attacking[DEAD+1];
static int64_t pad_target, pad_target_id;
static bool pad_cursor_mode=true, pad_target_stick_blocked, tactical_has_preview=true;
static int tactical_preview_time=100, early, skipped, count, index_in_cycle;
#define combat_input_actor() HERO
#define object_list_vicinity(actor,mask,list) ((list)->head=nodes)
#define object_list_destroy(list) ((void)0)
#define combat_turn_based_is_active() turn_based
#define combat_critter_is_combat_mode_active(obj) ((obj)==HERO ? armed : active[obj])
#define combat_attacks_party(obj,actor) attacking[obj]
#define player_is_local_pc_obj(obj) ((obj)==HERO)
#define critter_pc_leader_get(obj) ((obj)==ALLY ? HERO : 0)
#define player_get_local_pc_obj() HERO
#define critter_is_dead(obj) ((obj)==DEAD)
#define health_actor_visible(obj,rect) ((obj)!=HIDDEN)
#define obj_get_id(obj) (obj)
static void modern_pad_log(const char* event,int context,int action) {
    if (!strcmp(event,"target-turn-inactive")) { early=context; skipped=action; }
    else { assert(!strcmp(event,"target-cycle")); count=context; index_in_cycle=action; }
}
''' + cycle + r'''
int main(void) {
    for (int i=0;i<DEAD;i++) {
        nodes[i].obj=DEAD-i;
        nodes[i].next=i+1<DEAD ? &nodes[i+1] : NULL;
    }
    active[ALLY]=active[HIDDEN]=active[DEAD]=true;
    pad_cycle_target();
    assert(!pad_target && count==0 && index_in_cycle==-1);
    attacking[FIRST]=attacking[SECOND]=attacking[THIRD]=true;
    pad_cycle_target();
    assert(pad_target==FIRST && pad_target_id==FIRST && early==3 && skipped==1);
    assert(!pad_cursor_mode && pad_target_stick_blocked && !tactical_has_preview && !tactical_preview_time);
    active[SECOND]=true;
    pad_cycle_target();
    assert(pad_target==SECOND && early==2 && count==3 && index_in_cycle==1);
    pad_cycle_target(); assert(pad_target==THIRD);
    pad_cycle_target(); assert(pad_target==FIRST);
    turn_based=false;
    pad_cycle_target(); assert(pad_target==SECOND && count==1);
    armed=false;
    pad_cycle_target(); assert(pad_target==THIRD && count==4);
}
'''

with tempfile.TemporaryDirectory(prefix="arcanum-target-") as directory:
    path = Path(directory)
    (path / "target.c").write_text(code, encoding="utf-8")
    cc = shlex.split(os.environ.get("CC", "cc"))
    subprocess.run([*cc, "-std=c17", str(path / "target.c"), "-o", str(path / "target")], check=True)
    subprocess.run([str(path / "target")], check=True)
