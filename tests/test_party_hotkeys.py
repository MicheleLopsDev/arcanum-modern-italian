#!/usr/bin/env python3
"""Exercise per-character shortcuts, stable identities and save compatibility."""
from pathlib import Path
import os
import shlex
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
source = (root/'source/src/ui/modern_hotkeys.inc').read_text().replace('#include "ui/item_ui.h"', '')
native = (root/'source/src/ui/hotkey_ui.c').read_text()
start = native.index('bool modern_hotkey_assign(')
assign = native[start:native.index('\n}', start)+2]
harness = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
typedef struct {int id;} ObjectID;
typedef unsigned int tig_art_id_t;
typedef struct {int64_t obj;struct {ObjectID objid;} field_8;} Ref;
typedef struct {int slot,type,data,count,flags,art_id;Ref item_obj;struct {int art_num;} info;} Hotkey;
enum {HOTKEY_NONE,HOTKEY_ITEM,HOTKEY_SKILL,HOTKEY_SPELL,HOTKEY_ITEM_SPELL};
enum {OBJ_F_TYPE,OBJ_F_ITEM_SPELL_MANA_STORE,OBJ_F_CRITTER_INVENTORY_NUM,OBJ_F_DESCRIPTION,OBJ_F_ITEM_DESCRIPTION_UNKNOWN,
      OBJ_F_CRITTER_INVENTORY_LIST_IDX,OBJ_TYPE_SCROLL=10,OBJ_TYPE_FOOD,HOTKEY_RESOLVED=2};
#define TIG_ART_ID_INVALID -1
#define SPELL_COUNT 80
#define MT_SPELL_COUNT 256
typedef FILE TigFile;
#define tig_file_fwrite fwrite
static bool simulate_short_read;
static int simulated_read_number, read_count;
static size_t tig_file_fread(void* value,size_t size,size_t count,TigFile* file){
    read_count++;
    return simulate_short_read || read_count == simulated_read_number ? 0 : fread(value,size,count,file);
}
static const char* gamelib_save_read_refusal_detail(TigFile* stream,const char* unreadable,const char* truncated){
    assert(stream);assert(!strcmp(unreadable,"modern-hotkeys.dat:unreadable"));
    assert(!strcmp(truncated,"modern-hotkeys.dat:truncated"));
    return simulate_short_read || read_count == simulated_read_number ? truncated : NULL;
}
static unsigned refusal_count;
static void gamelib_save_log(const char* event,const char* detail){
    assert(!strcmp(event,"load_refused"));
    assert(!strcmp(detail,"modern-hotkeys.dat:truncated"));
    refusal_count++;
}
#define tig_file_fclose fclose
static int64_t actor=1,item_owner=2;
static int generation,activated,activated_data,item_type;
static bool item_exists=true,known=true;
static Hotkey hero[10];
static int64_t combat_input_actor(void){return actor;}
static bool obj_handle_is_valid(int64_t obj){return obj>0;}
static bool player_is_local_pc_obj(int64_t obj){return obj==1;}
static ObjectID obj_get_id(int64_t obj){return (ObjectID){(int)obj-generation};}
static bool objid_is_equal(ObjectID a,ObjectID b){return a.id==b.id;}
static Hotkey* sub_57F240(int index){return &hero[index];}
static int64_t obj_pool_perm_lookup(ObjectID id){return item_exists?id.id+generation:0;}
static bool item_parent(int64_t item,int64_t* owner){*owner=item_owner;return item>0;}
static void sub_57E5A0(Hotkey* h){h->type=HOTKEY_NONE;h->item_obj.obj=0;h->art_id=-1;}
static void sub_4440E0(int64_t item,Ref* ref){ref->obj=item;ref->field_8.objid=obj_get_id(item);}
static int sub_554BE0(int64_t item){return (int)item;}
static int inventory[8],length;
static int64_t obj_arrayfield_handle_get(int64_t owner,int field,int i){
 assert(owner==actor && field==OBJ_F_CRITTER_INVENTORY_LIST_IDX && i<length);return inventory[i];
}
static int sub_49B290(int64_t item){return item==43?11060:11059;}
static bool spell_is_known(int64_t who,int spell){assert(who>0 && spell>=0 && spell<80);return known;}
static bool combat_input_ready(int64_t who){return who>0;}
static bool item_is_identified(int64_t item){return item>0;}
static int item_magic_tech_complexity(int64_t item){return item>0?10:0;}
static bool magictech_is_tech(int spell){return spell==90;}
static bool sub_45A030(int spell){return spell==91;}
static int mt_item_spell(int64_t item,int slot){return item>0&&slot==0?(item==42?33:42):-1;}
static int obj_field_int32_get(int64_t item,int field){
 assert(item>0);if(field==OBJ_F_CRITTER_INVENTORY_NUM)return length;
 return field==OBJ_F_TYPE?item_type:10;
}
static void item_ui_activate(int64_t who,int64_t item){assert(who==actor);activated=(int)item;activated_data=-1;}
static void spell_ui_activate(int64_t item,int spell){assert(item==40);activated=40;activated_data=spell;}
static int spell_icon(int spell){return 100+spell;}
static int sub_579F70(int skill){return 200+skill;}
static int tig_art_interface_id_create(int id,int a,int b,int c,int* out){(void)a;(void)b;(void)c;*out=id;return 0;}
static void intgame_hotkey_activate(Hotkey* h){assert(h->flags&HOTKEY_RESOLVED);activated=(int)actor;activated_data=h->data;sub_57E5A0(h);}
static TigFile* tig_file_fopen(const char* name,const char* mode){(void)name;return fopen("hotkeys.dat",mode);}
''' + source + r'''
enum {OBJ_TYPE_GOLD=30,OBJ_TYPE_AMMO,ITEM_CANNOT_NO_ROOM};
static int old_location=2006,free_location=-1,room_errors;
static bool tig_net_is_active(void){return false;}
static void sub_575770(void){}
static int item_inventory_location_get(int64_t item){assert(item==40);return old_location;}
static int item_find_free_inv_loc_for_insertion(int64_t item,int64_t owner){assert(item==40&&owner==1);return free_location;}
static void item_error_msg(int64_t owner,int reason){assert(owner==1&&reason==ITEM_CANNOT_NO_ROOM);room_errors++;}
static void item_location_set(int64_t item,int location){assert(item==40&&location>=0);old_location=location;}
static void inven_ui_update(int64_t owner){assert(owner==1);}
static void intgame_hotkey_refresh(int index){assert(index>=0&&index<10);}
''' + assign + r'''
int main(void){
 hero[0]=(Hotkey){.type=HOTKEY_SKILL,.data=0};
 assert(modern_hotkey_get(0)==&hero[0]);
 actor=2;assert(!modern_hotkey_get(0));
 assert(companion_hotkey_assign(2,0,HOTKEY_SPELL,7,0));
 assert(companion_hotkey_assign(2,1,HOTKEY_ITEM,0,40));
 actor=3;assert(!modern_hotkey_get(0));
 assert(companion_hotkey_assign(3,0,HOTKEY_SKILL,2,0));
 actor=2;assert(modern_hotkey_get(0)->data==7 && hero[0].data==0);
 modern_hotkey_activate(0);assert(activated==2 && activated_data==7);
 assert(modern_hotkey_get(0)->type==HOTKEY_SPELL);
 assert(companion_hotkey_assign(2,10,HOTKEY_SKILL,1,0));
 actor=1;assert(companion_hotkey_assign(1,19,HOTKEY_SKILL,3,0));
 modern_hotkey_activate(19);assert(activated==1&&activated_data==3);
 assert(modern_hotkey_get(19)->type==HOTKEY_SKILL&&modern_hotkey_get(0)==&hero[0]);
 actor=2;
 assert(companion_hotkey_assign(2,12,HOTKEY_ITEM_SPELL,42,40));
 known=false;modern_hotkey_activate(12);assert(activated==40&&activated_data==42);known=true;
 assert(companion_hotkeys_save());companion_hotkey_count=0;
 assert(companion_hotkeys_load());assert(companion_hotkey_count==3);assert(modern_hotkey_get(12)->type==HOTKEY_ITEM_SPELL);
 assert(modern_hotkey_get(10)->data==1&&modern_hotkey_get(0)->data==7);
 actor=1;assert(modern_hotkey_get(19)->data==3);actor=2;
 /* Version-one files contain only ten slots per owner. */
 FILE* legacy=fopen("hotkeys.dat","wb");int version=1;
 fwrite(&version,sizeof(int),1,legacy);fwrite(&companion_hotkey_count,sizeof(int),1,legacy);
 for(int i=0;i<companion_hotkey_count;i++){
  CompanionHotkeys* bank=&companion_hotkeys[i];fwrite(&bank->owner,sizeof(ObjectID),1,legacy);
  for(int j=0;j<10;j++) {Hotkey* h=&bank->slots[j];fwrite(&h->type,sizeof(int),1,legacy);fwrite(&h->data,sizeof(int),1,legacy);fwrite(&h->item_obj.field_8.objid,sizeof(ObjectID),1,legacy);}
 }
 fclose(legacy);assert(companion_hotkeys_load());
 assert(modern_hotkey_get(0)->data==7&&modern_hotkey_get(10)->type==HOTKEY_NONE);
 generation=100;actor=102;item_owner=102;
 assert(modern_hotkey_get(0)->data==7);
 assert(modern_hotkey_get(1)->item_obj.obj==140);
 actor=103;assert(modern_hotkey_get(0)->data==2);
 actor=102;item_owner=103;assert(modern_hotkey_get(1)->type==HOTKEY_NONE);
 known=false;assert(modern_hotkey_get(0)->type==HOTKEY_NONE);known=true;
 assert(!modern_hotkey_get(-1) && !modern_hotkey_get(20));
 actor=0;assert(!modern_hotkey_get(0));
 remove("hotkeys.dat");assert(companion_hotkeys_load() && companion_hotkey_count==0);
 assert(refusal_count==0);assert(companion_hotkeys_save());
 simulate_short_read=true;
 assert(!companion_hotkeys_load()&&companion_hotkey_count==0&&refusal_count==1);
 simulate_short_read=false;
 /* Equipment is an exact reference even if native activation clears its argument. */
 actor=item_owner=1;generation=0;
 hero[6].type=HOTKEY_ITEM;sub_4440E0(40,&hero[6].item_obj);
 assert(modern_hotkey_get(6)->item_obj.obj==40);
 assert(!modern_hotkey_assign(6,HOTKEY_ITEM,0,41));
 assert(room_errors==1 && old_location==2006 && modern_hotkey_get(6)->item_obj.obj==40);
 free_location=4;assert(modern_hotkey_assign(6,HOTKEY_ITEM,0,41));
 assert(old_location==4 && modern_hotkey_get(6)->item_obj.obj==41);
 assert(modern_hotkey_assign(6,HOTKEY_SKILL,3,0) && modern_hotkey_get(6)==&hero[6]);
 assert(modern_hotkey_assign(1,HOTKEY_ITEM,0,41));
 assert(modern_hotkey_assign(0,HOTKEY_ITEM,0,40));
 modern_hotkey_activate(0);modern_hotkey_activate(1);modern_hotkey_activate(0);
 assert(modern_hotkey_get(0)->item_obj.obj==40 && modern_hotkey_get(1)->item_obj.obj==41);
 item_owner=2;assert(modern_hotkey_get(1)->type==HOTKEY_NONE);
 item_owner=1;item_type=OBJ_TYPE_SCROLL;
 for(int i=0;i<4;i++)inventory[i]=40+i;
 length=4;
 assert(companion_hotkey_assign(1,2,HOTKEY_ITEM_SPELL,42,40));
 assert(companion_hotkey_assign(1,12,HOTKEY_ITEM,0,40));
 assert(modern_hotkey_get(2)->count==2 && modern_hotkey_get(12)->count==2);
 inventory[0]=41;inventory[1]=43;length=3;
 modern_hotkey_activate(2);assert(activated==41 && modern_hotkey_get(2)->count==1);
 inventory[0]=42;length=2;
 activated=0;modern_hotkey_activate(2);modern_hotkey_activate(12);assert(!activated);
 assert(modern_hotkey_get(2)->count==0 && !modern_hotkey_get(2)->item_obj.obj);
 assert(companion_hotkeys_save() && companion_hotkeys_load());
 assert(modern_hotkey_get(2)->count==0 && modern_hotkey_get(2)->art_id==142);
 assert(modern_hotkey_stock_description(2)==10 && modern_hotkey_stock_description(10)==-1);
 inventory[2]=44;length=3;
 assert(modern_hotkey_get(12)->item_obj.obj==44 && modern_hotkey_get(12)->count==1);
 modern_hotkey_activate(2);assert(activated==44);
 actor=item_owner=2;item_type=OBJ_TYPE_FOOD;
 assert(companion_hotkey_assign(2,0,HOTKEY_ITEM,0,44));
 assert(modern_hotkey_get(0)->count==1);
 length=0;assert(modern_hotkey_get(0)->count==0);
 inventory[0]=45;length=1;assert(modern_hotkey_get(0)->item_obj.obj==45);
 assert(companion_hotkey_assign(2,0,HOTKEY_SKILL,3,0));
 assert(modern_hotkey_get(0)->type==HOTKEY_SKILL && modern_hotkey_get(0)->count==-1);
 assert(refusal_count==1 && companion_hotkeys_save());
 const int first_stock_read=7; /* version, count, owner, type, data, object, then stock */
 simulated_read_number=first_stock_read;read_count=0;
 assert(!companion_hotkeys_load()&&companion_hotkey_count==0&&refusal_count==2);
 simulated_read_number=0;
 assert(companion_hotkeys_load()&&refusal_count==2);
 puts("PASS: separate hero/companion banks, actor activation, persistent bindings, changed handles, removed items/spells and old saves");
}
'''
with tempfile.TemporaryDirectory(prefix='arcanum-party-hotkeys-') as directory:
    temp = Path(directory)
    (temp/'test.c').write_text(harness)
    subprocess.run([*shlex.split(os.environ.get('CC','cc')), '-std=c17', '-Wall', '-Wextra', '-Werror', str(temp/'test.c'), '-o', str(temp/'test')], check=True)
    subprocess.run([str(temp/'test')], cwd=temp, check=True)
