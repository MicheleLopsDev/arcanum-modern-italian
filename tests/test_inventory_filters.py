#!/usr/bin/env python3
"""Filtered bags preserve native positions and match localized names safely."""
from pathlib import Path
import subprocess,os,tempfile,shlex
from ui_utf8_fixture import SDL_UTF8_STUBS, append_utf8_source
root=Path(__file__).resolve().parents[1]/'source/src/ui'
s=(root/'modern_panels.inc').read_text();ui=(root/'modern_ui.c').read_text()
def fn(text,name):
 a=text.rfind('\n',0,text.index(name+'('))+1;b=text.index('\n}',a)+2;return text[a:b]
code=r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#include <stdio.h>
''' + (root / 'modern_glyphs.h').read_text() + r'''
enum {OBJ_F_TYPE,OBJ_TYPE_WEAPON,OBJ_TYPE_ARMOR,OBJ_TYPE_FOOD,OBJ_TYPE_SCROLL,OBJ_TYPE_OTHER,
      OBJ_TYPE_NPC,OBJ_F_FLAGS,OBJ_F_ITEM_FLAGS,INVEN_UI_MODE_BARTER};
enum {OF_OFF=1,OIF_NO_DISPLAY=2,ITEM_CANNOT_OK=0};
#define SDL_arraysize(a) (sizeof(a)/sizeof((a)[0]))
typedef enum { SALE_UNFILTERED, SALE_REFUSED, SALE_ACCEPTED, SALE_SHORT_ON_GOLD } ModernSaleStatus;
static int inventory_filter;static char inventory_query[128];
static bool inven_ui_created=true,dword_6810FC,filter_sales;
static int inven_ui_mode=INVEN_UI_MODE_BARTER,dword_68111C[120],gold,quotes;
static int64_t inven_ui_pc_obj=7,qword_682C78=6,inven_ui_drag_item_obj;
static int64_t qword_681458;
static int dword_681440;
static char byte_68241C[80];
#define OBJ_HANDLE_NULL 0
static bool obj_handle_is_valid(int64_t o){return o>=1 && o<=7;}
static int obj_field_int32_get(int64_t o,int f){return f==OBJ_F_TYPE?o:0;}
static bool item_parent(int64_t o,int64_t* owner){*owner=o==5?6:7;return true;}
static int item_list_get(int64_t pc,int64_t** items){
 static int64_t bag[]={1,2,3,4};assert(pc==7);*items=bag;return 4;
}
static void item_list_free(int64_t* items){(void)items;}
static int item_inventory_location_get(int64_t o){return o==4?1004:(int)o;}
static int item_check_remove(int64_t o){return o==3;}
static int item_gold_get(int64_t merchant){assert(merchant==6);return gold;}
static int item_cost(int64_t o,int64_t pc,int64_t vendor,bool ignore){
 assert(pc==7 && vendor==6 && !ignore && (o==1 || o==2));quotes++;return o==1?50:0;
}
''' + (root/'modern_inventory_sales.inc').read_text() + r'''
static int64_t player_get_local_pc_obj(void){return 1;}
static const char* names[]={"","Épée forgée","Armure","Potion","Parchemin","Clé"};
static void object_examine(int64_t o,int64_t pc,char* b){(void)pc;strcpy(b,names[o]);}
static const char* game_text(const char* s){return s;}
static void SDL_strlcat(char* d,const char* s,size_t n){strncat(d,s,n-strlen(d)-1);}
''' + SDL_UTF8_STUBS + append_utf8_source(root) + fn(ui,'fold_search') + fn(ui,'fold_inventory') \
    + fn(s,'inventory_match') + fn(s,'inventory_query_edit') + r'''
int main(void){
 char folded[80];
 fold_inventory("АрКаНуМ Ёж ЇЄҐ",folded,sizeof(folded));assert(!strcmp(folded,"арканум ёж їєґ"));
 fold_inventory("Příliš žluťoučký kůň Łódź",folded,sizeof(folded));assert(!strcmp(folded,"prilis zlutoucky kun lodz"));
 fold_inventory("ЯЯ",folded,4);assert(!strcmp(folded,"я"));
 assert(!inventory_match(0) && !inventory_match(90));
 inventory_query_edit("epee",false);assert(inventory_match(1) && !inventory_match(2));
 inventory_filter=2;assert(!inventory_match(1));
 inventory_query[0]=0;assert(inventory_match(2));
 inventory_filter=3;assert(inventory_match(3) && inventory_match(4) && !inventory_match(5));
 inventory_filter=4;assert(inventory_match(5));
 inventory_filter=0;inventory_query_edit("Clé",false);assert(inventory_match(5));
 inventory_query_edit("",true);assert(!strcmp(inventory_query,"Cl"));
 dword_6810FC=true;modern_inventory_toggle_sales();assert(!filter_sales && !quotes);
 dword_6810FC=false;inven_ui_mode=0;modern_inventory_toggle_sales();assert(!filter_sales);
 inven_ui_mode=INVEN_UI_MODE_BARTER;modern_inventory_toggle_sales();assert(filter_sales && quotes==2);
 assert(inventory_match(5) && modern_inventory_sale_status(5)==SALE_UNFILTERED);
 inventory_query[0]=0;inventory_query_edit("epee",false);inventory_filter=1;
 for(int i=0;i<500;i++)assert(inventory_match(1) && modern_inventory_sale_status(1)==SALE_SHORT_ON_GOLD);
 gold=50;assert(modern_inventory_sale_status(1)==SALE_ACCEPTED && quotes==2);
 inventory_filter=2;inventory_query[0]=0;assert(!inventory_match(1) && !inventory_match(2));
 inventory_filter=0;assert(!inventory_match(3) && inventory_match(5));
 modern_inventory_toggle_sales();assert(quotes==2 && inventory_match(2));
 puts("PASS: merchant-only offers, cached script checks, changing funds and vendor stock");
 puts("PASS: accent/case search, category intersections, invalid objects and UTF-8 backspace");
}
'''
with tempfile.TemporaryDirectory(prefix='arcanum-filters-') as d:
 p=Path(d);(p/'test.c').write_text(code)
 subprocess.run(shlex.split(os.environ.get('CC','cc'))+['-std=c17','-Wall','-Wextra','-Werror',str(p/'test.c'),'-o',str(p/'test')],check=True)
 subprocess.run([str(p/'test')],check=True)
