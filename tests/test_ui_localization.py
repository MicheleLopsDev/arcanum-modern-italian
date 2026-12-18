#!/usr/bin/env python3
"""Check English/French UI selection and translated format arguments."""
from pathlib import Path
import json, os, re, shlex, subprocess, tempfile

root=Path(__file__).resolve().parents[1]
ui=root/'source/src/ui'
source=(ui/'modern_ui.c').read_text()
# Stop at the translator's closing brace, independent of the encoding implementation.
start=source.index('typedef struct UiTranslation')
translate=source.index('const char* modern_ui_translate(',start)
catalogue=source[start:source.index('\n}',translate)+2]
# Compile the production AID selector used by modern_ui_item_description, not
# a test call to the internal catalogue lookup with a hard-coded selector.
aid=(ui/'modern_aid.inc').read_text()
aid_type=aid[aid.index('typedef struct ModernAidEntry'):].splitlines()[0]
aid_start=aid.index('static const char* aid_translation(')
aid_lookup=aid[aid_start:aid.index('\n}',aid_start)+2]
item_start=aid.index('bool modern_ui_item_description(')
item=aid[item_start:aid.index('\n}',item_start)+2]
assert re.search(r'\baid_expand\(\s*aid_translation\(\s*entry\s*\)',item)


literal=r'"(?:[^"\\]|\\.)*"'
pair=re.compile(r'\b(?:tr|modern_ui_translate)\(\s*('+literal+r')\s*,\s*('+literal+r')\s*\)',re.S)
formats=re.compile(r'%(?:[-+ #0]*\d*(?:\.\d+)?(?:hh|ll|[hljztL])?[diuoxXfFeEgGaAcsp]|%)')
pairs=[]
for path in sorted(ui.glob('modern*')):
    if path.suffix not in ('.c','.inc'):continue
    for match in pair.finditer(path.read_text()):
        fr,en=map(json.loads,match.groups())
        assert en.strip(),(path,fr)
        assert formats.findall(fr)==formats.findall(en),(path,fr,en)
        pairs.append(match.groups())
assert pairs
code=r'''
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define SDL_arraysize(a) (sizeof(a)/sizeof((a)[0]))
#define SDL_snprintf snprintf
#define SDL_strlen strlen
#define SDL_strcmp strcmp
#define SDL_strncmp strncmp
#define SDL_strchr strchr
#define SDL_free free
#define SDL_qsort qsort
#define SDL_bsearch bsearch
#define tig_debug_printf(...) ((void)0)
enum { SDL_PATHTYPE_FILE = 1 };
typedef struct {int type; size_t size;} SDL_PathInfo;
static const char* level;
static const char* locale;
static const char* fixture;
static bool file_read_fails;
static const char* modern_intgame_text(int id){(void)id;return level;}
static const char* SDL_getenv(const char* name)
{
    assert(!strcmp(name,"ARCANUM_UI_LANGUAGE"));
    return locale;
}
static bool SDL_GetPathInfo(const char* path, SDL_PathInfo* info)
{
    assert(!strcmp(path,"modern-ui/language-packs/ru/interface.tsv"));
    if (!fixture) return false;
    *info=(SDL_PathInfo){SDL_PATHTYPE_FILE,strlen(fixture)};
    return true;
}
static void* SDL_LoadFile(const char* path, size_t* size)
{
    assert(!strcmp(path,"modern-ui/language-packs/ru/interface.tsv"));
    if (file_read_fails) return NULL;
    *size=strlen(fixture);
    char* copy=malloc(*size+1);
    assert(copy);
    memcpy(copy,fixture,*size+1);
    return copy;
}
'''+catalogue+'\n'+aid_type+'\n'+aid_lookup+r'''
static void reset_catalogue(void)
{
    SDL_free(ui_translation_data);
    ui_translation_data=NULL;
    ui_translation_count=0;
    ui_translation_loaded=false;
}

int main(void){
'''
for fr,en in pairs:
    code+=f'level="Level";assert(!strcmp(modern_ui_translate({fr},{en}),{en}));\n'
    code+=f'level="Niveau";assert(!strcmp(modern_ui_translate({fr},{en}),{fr}));\n'
code+='level="Stufe";assert(!strcmp(modern_ui_translate("fr","en"),"en"));\n'
code+=r'''
locale="ru";
fixture="# Comment\r\nLoad game\tЗагрузить игру\r\n"
        "Value: %d\tЗначение: %d\nCount: %d\tКоличество: %s\n"
        "Invalid\tbroken\trow\n";
reset_catalogue();
level="Niveau";
assert(!strcmp(modern_ui_translate("Charger","Load game"),"Загрузить игру"));
assert(!strcmp(modern_ui_translate("Valeur : %d","Value: %d"),"Значение: %d"));
assert(!strcmp(modern_ui_translate("Nombre : %d","Count: %d"),"Nombre : %d"));
assert(!strcmp(modern_ui_translate("Invalide","Invalid"),"Invalide"));
assert(ui_translation_count==2);
level="Nivel";
assert(!strcmp(modern_ui_translate("Charger","Load game"),"Загрузить игру"));
reset_catalogue();
file_read_fails=true;
level="Level";
assert(!strcmp(modern_ui_translate("Charger","Load game"),"Load game"));
assert(ui_translation_count==0);
reset_catalogue();
file_read_fails=false;
fixture="W\tЗ\n";
assert(!strcmp(modern_ui_translate("O","W"),"З"));
assert(!strcmp(modern_ui_translate("S","S"),"S"));
reset_catalogue();
fixture="S\tЮ\nFollow the plotted route\tСледовать маршруту\n";
assert(!strcmp(modern_ui_translate("S","S"),"Ю"));
assert(!strcmp(modern_ui_translate("route","Follow the plotted route"),"Следовать маршруту"));
reset_catalogue();
'''
code+=r'''
fixture="Casts any random spell:30% chance you will be the target\tChance to target you: 30%\n";
assert(ui_translation_count==0);
const char* aid_key="Casts any random spell:30% chance you will be the target";
(void)modern_ui_translate("fallback",aid_key);
assert(ui_translation_count==1);
const ModernAidEntry effect={15159,"fallback",aid_key};
assert(!strcmp(aid_translation(&effect),"Chance to target you: 30%"));
assert(!strcmp(modern_ui_translate("fallback",aid_key),aid_key));
reset_catalogue();
fixture="@i43@:1-12 @i44@:3-9 (5% Chance of Fear) @i46@:20 @i28@:10 MC:20\t"
        "@i43@:1-12 @i44@:3-9 (5% chance of fear) @i46@:20 @i28@:10 MC:20\n";
const char* aid_6100="@i43@:1-12 @i44@:3-9 (5% Chance of Fear) @i46@:20 @i28@:10 MC:20";
const ModernAidEntry fear={6100,"fallback",aid_6100};
assert(!strcmp(aid_translation(&fear),
               "@i43@:1-12 @i44@:3-9 (5% chance of fear) @i46@:20 @i28@:10 MC:20"));
assert(!strcmp(modern_ui_translate("fallback",aid_6100),aid_6100));
reset_catalogue();
// This prose was accepted by the old generic matcher: both sides match "% c".
fixture="Casts any random spell:30% chance you will be the target\t"
        "A random spell has a 30% chance to target you\n";
assert(ui_translation_format_matches(aid_key,"A random spell has a 30% chance to target you"));
assert(!strcmp(aid_translation(&effect),"A random spell has a 30% chance to target you"));
assert(!strcmp(modern_ui_translate("fallback",aid_key),aid_key));
assert(ui_translation_count==1);
reset_catalogue();
const char* examples[]={"30% no chance","30% ne risque rien","30% немає шансу"};
for (size_t i=0;i<SDL_arraysize(examples);i++) {
    char row[256];
    SDL_snprintf(row,sizeof(row),"%s\t%s\n",aid_key,examples[i]);
    fixture=row;
    assert(!strcmp(aid_translation(&effect),examples[i]));
    assert(!strcmp(modern_ui_translate("fallback",aid_key),aid_key));
    assert(ui_translation_count==1);
    reset_catalogue();
}

'''
code+=f'puts("PASS: {len(pairs)} built-in UI strings, external catalogue, format validation and fallback");\n}}\n'
with tempfile.TemporaryDirectory(prefix='arcanum-localization-') as directory:
    p=Path(directory);(p/'test.c').write_text(code)
    compiler=shlex.split(os.environ.get('CC','cc'))
    subprocess.run([*compiler,'-std=c17','-Wall','-Wextra','-Werror','-I'+str(ui),str(p/'test.c'),'-o',str(p/'test')],check=True)
    subprocess.run([str(p/'test')],check=True)
