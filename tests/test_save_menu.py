#!/usr/bin/env python3
"""Exercise shared save/load indexing, default save naming and safe native save-name editing."""
from pathlib import Path
import os, shlex, subprocess, tempfile
root=Path(__file__).resolve().parents[1]
s=(root/'source/src/ui/mainmenu_ui.c').read_text(encoding='utf-8')
body=s[s.index('static bool modern_mainmenu_save_screen(void)\n{'):s.index('const char* modern_mainmenu_save_location(')]
code=r'''
#if !defined(_WIN32) && !defined(_POSIX_C_SOURCE)
#define _POSIX_C_SOURCE 200809L
#endif
#include <assert.h>
#include <ctype.h>
#include <stdbool.h>
#include <string.h>
#include <stdio.h>
#include <time.h>
enum {MM_WINDOW_LOAD_GAME,MM_WINDOW_SAVE_GAME,MM_WINDOW_OTHER};
typedef struct {int selected_index;} MainMenuWindowInfo;
typedef struct {int marker;} GameSaveInfo;
typedef struct {int num;const char* str;} MesFileEntry;
static int mainmenu_ui_window_type,mainmenu_ui_mainmenu_mes_file;
static MainMenuWindowInfo windows[3],*main_menu_window_info[]={windows,windows+1,windows+2};
static struct {unsigned count;const char* names[2];} mainmenu_ui_gsl={2,{"Slot0000First","Slot0001Second"}};
static char mainmenu_ui_textedit_buffer[128];
static bool mainmenu_ui_gsi_loaded;
static GameSaveInfo mainmenu_ui_gsi;
static int loaded=-1,releases;
static bool test_utf8;
static const char* test_area_name="Crash Site";
static bool mainmenu_ui_text_is_utf8(void){return test_utf8;}
static const char* modern_mainmenu_current_area_name(void){return test_area_name;}
static void mes_get_msg(int f,MesFileEntry* e){(void)f;assert(e->num==5055);e->str="New save";}
static const char* sub_543040(int i){assert(i>=0&&i<2);return mainmenu_ui_gsl.names[i]+8;}
static void gamelib_saveinfo_exit(GameSaveInfo* p){(void)p;releases++;}
static bool gamelib_saveinfo_load(const char* name,GameSaveInfo* p){(void)p;loaded=name==mainmenu_ui_gsl.names[0]?0:1;return true;}
static void mainmenu_ui_save_game_refresh(void* p){(void)p;}
static void mainmenu_ui_load_game_refresh(void* p){(void)p;}
'''+body+r'''
static bool is_valid_utf8(const char* s){
 const unsigned char* p=(const unsigned char*)s;
 while(*p){
  size_t len=modern_mainmenu_utf8_char_len(p);
  if(len==0)return false;
  p+=len;
 }
 return true;
}
static bool is_short_stamp(const char* s){
 /* YYMMDD-HHMM */
 return strlen(s)==11
  && isdigit((unsigned char)s[0]) && isdigit((unsigned char)s[1])
  && isdigit((unsigned char)s[2]) && isdigit((unsigned char)s[3])
  && isdigit((unsigned char)s[4]) && isdigit((unsigned char)s[5]) && s[6]=='-'
  && isdigit((unsigned char)s[7]) && isdigit((unsigned char)s[8])
  && isdigit((unsigned char)s[9]) && isdigit((unsigned char)s[10]);
}
static bool is_full_stamp(const char* s){
 /* YYYY-MM-DD HH-MM-SS */
 return strlen(s)==19
  && isdigit((unsigned char)s[0]) && isdigit((unsigned char)s[1])
  && isdigit((unsigned char)s[2]) && isdigit((unsigned char)s[3]) && s[4]=='-'
  && isdigit((unsigned char)s[5]) && isdigit((unsigned char)s[6]) && s[7]=='-'
  && isdigit((unsigned char)s[8]) && isdigit((unsigned char)s[9]) && s[10]==' '
  && isdigit((unsigned char)s[11]) && isdigit((unsigned char)s[12]) && s[13]=='-'
  && isdigit((unsigned char)s[14]) && isdigit((unsigned char)s[15]) && s[16]=='-'
  && isdigit((unsigned char)s[17]) && isdigit((unsigned char)s[18]);
}
static void assert_area_default(const char* expected_prefix,bool check_utf8){
 const char* desc=modern_mainmenu_save_description();
 size_t plen=strlen(expected_prefix);
 assert(strlen(desc)==plen+1+11 && strlen(desc)<=23);
 assert(!memcmp(desc,expected_prefix,plen) && desc[plen]==' ');
 assert(is_short_stamp(desc+plen+1));
 if(check_utf8)assert(is_valid_utf8(desc));
}
int main(void){
 mainmenu_ui_window_type=MM_WINDOW_LOAD_GAME;
 assert(!strcmp(modern_mainmenu_save_name(0),"First"));
 modern_mainmenu_save_select(1);assert(loaded==1&&windows[0].selected_index==1&&modern_mainmenu_save_info());
 modern_mainmenu_save_select(2);assert(loaded==1&&windows[0].selected_index==1);
 mainmenu_ui_window_type=MM_WINDOW_SAVE_GAME;
 assert(!strcmp(modern_mainmenu_save_name(0),"New save"));
 assert(!strcmp(modern_mainmenu_save_name(1),"First"));
 assert(!strcmp(modern_mainmenu_save_name(2),"Second"));
 assert(!*modern_mainmenu_save_name(3));
 modern_mainmenu_save_select(1);assert(loaded==0&&windows[1].selected_index==1);
 modern_mainmenu_save_select(0);assert(!modern_mainmenu_save_info()&&releases==2);
 assert(!modern_mainmenu_save_name_is_manual());
 assert_area_default("Crash Site",false);
 /* Manual input must be preserved across selecting existing saves and returning to slot 0. */
 modern_mainmenu_save_description_set("Before Boss");
 assert(modern_mainmenu_save_name_is_manual());
 modern_mainmenu_save_select(1);
 modern_mainmenu_save_select(2);
 modern_mainmenu_save_select(0);
 assert(!strcmp(modern_mainmenu_save_description(),"Before Boss"));
 assert(modern_mainmenu_save_name_is_manual());
 /* Legacy accented CP1252 and path-safe filtering + 23-byte limit. */
 modern_mainmenu_save_description_set("Tarant \xe9t\xe9 /:*?<>|\\\"'\n");
 assert(!strcmp(modern_mainmenu_save_description(),"Tarant \xe9t\xe9 "));
 modern_mainmenu_save_description_set("12345678901234567890123456789");assert(strlen(modern_mainmenu_save_description())==23);
 modern_mainmenu_save_select(2);modern_mainmenu_save_description_set("ignored");assert(strlen(modern_mainmenu_save_description())==23);
 modern_mainmenu_save_select(0);assert(strlen(modern_mainmenu_save_description())==23);
 modern_mainmenu_save_description_set("");assert(!*modern_mainmenu_save_description());
 /* Explicitly clearing the field is also preserved within the same save dialog session. */
 modern_mainmenu_save_select(1);modern_mainmenu_save_select(0);assert(!*modern_mainmenu_save_description());
 /* New save dialog session regenerates default names for UTF-8 multibyte area names. */
 test_utf8=true;
 /* Cyrillic "Tarant" (12 UTF-8 bytes) must truncate cleanly at 10 bytes (5 chars), never splitting a character. */
 modern_mainmenu_save_session_reset();windows[1].selected_index=1;
 test_area_name="\xD0\xA2\xD0\xB0\xD1\x80\xD0\xB0\xD0\xBD\xD1\x82";
 modern_mainmenu_save_select(0);
 assert_area_default("\xD0\xA2\xD0\xB0\xD1\x80\xD0\xB0\xD0\xBD",true);
 /* Cyrillic multi-word area name trims trailing space before timestamp without splitting UTF-8. */
 modern_mainmenu_save_session_reset();windows[1].selected_index=1;
 test_area_name="\xD0\x9C\xD0\xB5\xD1\x81\xD1\x82\xD0\xBE \xD0\xBA\xD1\x80\xD1\x83\xD1\x88\xD0\xB5\xD0\xBD\xD0\xB8\xD1\x8F";
 modern_mainmenu_save_select(0);
 assert_area_default("\xD0\x9C\xD0\xB5\xD1\x81\xD1\x82\xD0\xBE",true);
 /* 3-byte (Euro) and 4-byte (emoji) UTF-8 sequences respect character boundaries. */
 modern_mainmenu_save_session_reset();windows[1].selected_index=1;
 test_area_name="\xE2\x82\xAC\xE2\x82\xAC\xE2\x82\xAC\xE2\x82\xAC\xE2\x82\xAC";
 modern_mainmenu_save_select(0);
 assert_area_default("\xE2\x82\xAC\xE2\x82\xAC\xE2\x82\xAC",true);
 modern_mainmenu_save_session_reset();windows[1].selected_index=1;
 test_area_name="\xF0\x9F\x98\x80\xF0\x9F\x98\x80\xF0\x9F\x98\x80";
 modern_mainmenu_save_select(0);
 assert_area_default("\xF0\x9F\x98\x80\xF0\x9F\x98\x80",true);
 /* UTF-8 BOM and invalid continuation bytes are skipped cleanly. */
 modern_mainmenu_save_session_reset();windows[1].selected_index=1;
 test_area_name="\xEF\xBB\xBF\x80\xFF\xD0\xA2\xD0\xB0\xD1\x80\xD0\xB0\xD0\xBD\xD1\x82";
 modern_mainmenu_save_select(0);
 assert_area_default("\xD0\xA2\xD0\xB0\xD1\x80\xD0\xB0\xD0\xBD",true);
 /* Manual UTF-8 save-name entry never splits a 2-byte character across byte 23. */
 modern_mainmenu_save_description_set("1234567890123456789012\xD0\xAF");
 assert(!strcmp(modern_mainmenu_save_description(),"1234567890123456789012") && is_valid_utf8(modern_mainmenu_save_description()));
 /* Legacy single-byte CP1251 and CP1252 area names preserve all single-byte glyphs up to 11 bytes. */
 test_utf8=false;
 modern_mainmenu_save_session_reset();windows[1].selected_index=1;
 test_area_name="\xD2\xE0\xF0\xE0\xED\xF2";
 modern_mainmenu_save_select(0);
 assert_area_default("\xD2\xE0\xF0\xE0\xED\xF2",false);
 modern_mainmenu_save_session_reset();windows[1].selected_index=1;
 test_area_name="\xCC\xE5\xF1\xF2\xEE \xEA\xF0\xF3\xF8\xE5\xED\xE8\xFF";
 modern_mainmenu_save_select(0);
 assert_area_default("\xCC\xE5\xF1\xF2\xEE \xEA\xF0\xF3\xF8\xE5",false);
 modern_mainmenu_save_session_reset();windows[1].selected_index=1;
 test_area_name="Tarant \xe9t\xe9";
 modern_mainmenu_save_select(0);
 assert_area_default("Tarant \xe9t\xe9",false);
 /* Empty or path-unsafe-only area names fall back to full YYYY-MM-DD HH-MM-SS timestamp. */
 modern_mainmenu_save_session_reset();windows[1].selected_index=1;
 test_area_name="";
 modern_mainmenu_save_select(0);
 assert(is_full_stamp(modern_mainmenu_save_description()));
 modern_mainmenu_save_session_reset();windows[1].selected_index=1;
 test_area_name=":/:*?<>|\\\"'";
 modern_mainmenu_save_select(0);
 assert(is_full_stamp(modern_mainmenu_save_description()));
 mainmenu_ui_gsl.count=0;modern_mainmenu_save_select(0);assert(windows[1].selected_index==0&&!modern_mainmenu_save_info());
 mainmenu_ui_window_type=MM_WINDOW_OTHER;modern_mainmenu_save_select(0);assert(!*modern_mainmenu_save_name(0));
 puts("PASS: new slot, existing slot offsets, empty list, preview lifetime, UTF-8/legacy default save names, manual input preservation and length limit");
}
'''
with tempfile.TemporaryDirectory(prefix='arcanum-save-menu-') as folder:
 p=Path(folder);(p/'test.c').write_text(code)
 subprocess.run([*shlex.split(os.environ.get('CC','cc')),'-std=c17','-Wall','-Wextra','-Werror',str(p/'test.c'),'-o',str(p/'test')],check=True)
 subprocess.run([str(p/'test')],check=True)
