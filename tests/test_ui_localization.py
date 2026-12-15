#!/usr/bin/env python3
"""Check English/French/Spanish UI selection and translated format arguments."""
from pathlib import Path
import json, os, re, subprocess, tempfile

root=Path(__file__).resolve().parents[1]
ui=root/'source/src/ui'
source=(ui/'modern_ui.c').read_text()
# Stop at the translator's closing brace, independent of the encoding implementation.
start=source.index('typedef struct UiTranslation')
translate=source.index('const char* modern_ui_translate(',start)
catalogue=source[start:source.index('\n}',translate)+2]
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
spanish = dict((json.loads(en), json.loads(es)) for en, es in
               re.findall(r'\{('+literal+r'), ('+literal+r')\}', (ui/'modern_spanish.inc').read_text()))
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
#include "modern_spanish.inc"
static bool modern_uap_spanish(void){return !strcmp(level,"Nivel");}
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
'''+catalogue+r'''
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
    es = spanish[json.loads(en)]
    assert formats.findall(json.loads(en)) == formats.findall(es), (en, es)
    code+=f'level="Nivel";assert(!strcmp(modern_ui_translate({fr},{en}),{json.dumps(es, ensure_ascii=False)}));\n'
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
assert(strcmp(spanish_label("End turn"),"End turn"));
assert(!strcmp(modern_ui_translate("Fin du tour","End turn"),spanish_label("End turn")));
reset_catalogue();
file_read_fails=true;
level="Level";
assert(!strcmp(modern_ui_translate("Charger","Load game"),"Load game"));
assert(ui_translation_count==0);
reset_catalogue();
'''
code+=f'puts("PASS: {len(pairs)} trilingual UI strings, external catalogue, format validation and fallback");\n}}\n'
with tempfile.TemporaryDirectory(prefix='arcanum-localization-') as directory:
    p=Path(directory);(p/'test.c').write_text(code)
    subprocess.run([os.environ.get('CC','cc'),'-std=c17','-Wall','-Wextra','-Werror','-I'+str(ui),str(p/'test.c'),'-o',str(p/'test')],check=True)
    subprocess.run([str(p/'test')],check=True)
