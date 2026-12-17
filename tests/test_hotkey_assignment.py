#!/usr/bin/env python3
"""Check the production binding adapter's validation before native mutation."""
from pathlib import Path
import os, subprocess, tempfile
root=Path(__file__).resolve().parents[1]
s=(root/'source/src/ui/hotkey_ui.c').read_text()
a=s.index('bool modern_hotkey_assign(');body=s[a:s.index('\n}',a)+2]
code=r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#define OBJ_HANDLE_NULL 0
#define SPELL_COUNT 80
#define OBJ_F_TYPE 1
#define ITEM_CANNOT_NO_ROOM 1
enum { HOTKEY_NONE,HOTKEY_ITEM,HOTKEY_SKILL,HOTKEY_SPELL,HOTKEY_ITEM_SPELL };
enum { OBJ_TYPE_GOLD,OBJ_TYPE_AMMO,OBJ_TYPE_OTHER };
typedef struct {int64_t obj;} Ref;
typedef struct {int type,data,count,art_id;Ref item_obj;struct {int art_num;} info;} Hotkey;
typedef struct {int id;} QuickStock;
typedef struct {Hotkey slots[20];QuickStock stock[20];} CompanionHotkeys;
static Hotkey hero[10];
static CompanionHotkeys bank;
static int calls,bank_calls,room,errors,moves,object_type=OBJ_TYPE_OTHER;
static bool ready=true,network,known=true,bank_available=true;
static int64_t owner_id=1;
static int64_t combat_input_actor(void){return 1;}
static bool combat_input_ready(int64_t x){(void)x;return ready;}
static bool tig_net_is_active(void){return network;}
static bool player_is_local_pc_obj(int64_t actor){return actor==1;}
static CompanionHotkeys* companion_hotkey_bank(int64_t actor,bool create){assert(actor==1);(void)create;return bank_available?&bank:0;}
static bool companion_hotkey_assign(int64_t actor,int index,int type,int data,int64_t item){
 assert(actor==1 && index>=0 && index<20);
 bank.slots[index]=(Hotkey){.type=type,.data=data,.item_obj={item}};bank_calls++;return true;
}
static bool hotkey_item_spell_valid(int64_t a,int64_t item,int spell){return a==1&&item==42&&spell==42&&owner_id==1;}
static bool spell_is_known(int64_t x,int n){(void)x;(void)n;return known;}
static bool obj_handle_is_valid(int64_t x){return x>0;}
static bool item_parent(int64_t x,int64_t* out){*out=owner_id;return x>0;}
static int obj_field_int32_get(int64_t x,int f){(void)x;(void)f;return object_type;}
static int item_inventory_location_get(int64_t x){assert(x==42);return 2000;}
static int item_find_free_inv_loc_for_insertion(int64_t x,int64_t p){(void)x;(void)p;return room?0:-1;}
static void item_error_msg(int64_t p,int reason){assert(p==1&&reason==ITEM_CANNOT_NO_ROOM);errors++;}
static void item_location_set(int64_t item,int location){assert(item==42&&location==0);moves++;}
static void inven_ui_update(int64_t actor){assert(actor==1);}
static void sub_575770(void){}
static Hotkey* sub_57F240(int index){assert(index>=0&&index<10);return &hero[index];}
static void sub_57E5A0(Hotkey* h){*h=(Hotkey){0};}
static int spell_icon(int spell){return 100+spell;}
static int sub_579F70(int skill){return 200+skill;}
static void tig_art_interface_id_create(int id,int a,int b,int c,int* out){assert(!a&&!b&&!c);*out=id;}
static void intgame_hotkey_refresh(int index){assert(index>=0&&index<10);calls++;}
'''+body+r'''
int main(void){
 assert(!modern_hotkey_assign(-1,HOTKEY_SKILL,0,0));assert(!modern_hotkey_assign(20,HOTKEY_SKILL,0,0));
 assert(!modern_hotkey_assign(0,HOTKEY_SPELL,80,0));known=false;assert(!modern_hotkey_assign(0,HOTKEY_SPELL,2,0));known=true;
 ready=false;assert(!modern_hotkey_assign(0,HOTKEY_SKILL,0,0));ready=true;
 network=true;assert(!modern_hotkey_assign(0,HOTKEY_SKILL,0,0));network=false;
 owner_id=2;assert(!modern_hotkey_assign(0,HOTKEY_ITEM,0,42));owner_id=1;
 object_type=OBJ_TYPE_GOLD;assert(!modern_hotkey_assign(0,HOTKEY_ITEM,0,42));object_type=OBJ_TYPE_OTHER;
 assert(!modern_hotkey_assign(0,HOTKEY_ITEM_SPELL,43,42));
 assert(calls==0&&bank_calls==0);
 assert(modern_hotkey_assign(10,HOTKEY_SKILL,2,0));assert(modern_hotkey_assign(19,HOTKEY_ITEM,0,42));
 assert(bank_calls==2&&calls==0&&bank.slots[10].data==2&&bank.slots[19].item_obj.obj==42);
 /* Legacy slots physically held the item. Replacing one still needs room. */
 hero[0]=(Hotkey){.type=HOTKEY_ITEM,.item_obj={42}};
 assert(modern_hotkey_assign(0,HOTKEY_ITEM,0,42));assert(!errors&&!moves);
 assert(!modern_hotkey_assign(0,HOTKEY_SPELL,2,0));
 assert(errors==1&&!moves&&!calls&&hero[0].item_obj.obj==42);
 room=1;assert(modern_hotkey_assign(0,HOTKEY_SPELL,2,0));
 assert(moves==1&&calls==1&&!hero[0].item_obj.obj&&hero[0].art_id==102);
 /* New references can be replaced without moving anything. */
 room=0;bank_available=false;assert(!modern_hotkey_assign(0,HOTKEY_ITEM,0,42));
 assert(hero[0].type==HOTKEY_SPELL);bank_available=true;
 assert(modern_hotkey_assign(0,HOTKEY_ITEM,0,42));assert(bank.slots[0].item_obj.obj==42&&!hero[0].type);
 assert(modern_hotkey_assign(9,HOTKEY_SKILL,3,0));assert(calls==2&&hero[9].art_id==203);
 assert(modern_hotkey_assign(9,HOTKEY_ITEM_SPELL,42,42));assert(bank.slots[9].item_obj.obj==42&&!hero[9].type);
 bank.stock[9].id=42;
 assert(modern_hotkey_assign(9,HOTKEY_SKILL,1,0));assert(!bank.slots[9].item_obj.obj&&!bank.stock[9].id);
 assert(calls==3&&bank_calls==4&&moves==1&&errors==1);
}
'''
with tempfile.TemporaryDirectory(prefix='arcanum-hotkeys-') as folder:
 p=Path(folder);(p/'test.c').write_text(code)
 subprocess.run([os.environ.get('CC','cc'),'-std=c17','-Wall','-Wextra',str(p/'test.c'),'-o',str(p/'test')],check=True)
 subprocess.run([str(p/'test')],check=True)
print('PASS: slots, known spells, actor ownership, busy/network guards, full backpack and native dispatch')
