#!/usr/bin/env python3
"""Exercise production FR/EN/ES repository mounting, precedence and rollback."""
from pathlib import Path
import os, subprocess, tempfile
root=Path(__file__).resolve().parents[1]
source=(root/'source/src/game/modern_uap.c').read_text()
source='\n'.join(line for line in source.splitlines() if not line.startswith('#include'))
code=r'''
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include "game/dialog_pack_encoding.h"
#include <string.h>
#include <strings.h>
#include <sys/stat.h>
#include <unistd.h>
#define TIG_MAX_PATH 260
#define SDL_arraysize(a) (sizeof(a)/sizeof((a)[0]))
#define SDL_strcasecmp strcasecmp
#define SDL_strlen strlen
#define SDL_snprintf snprintf
#define tig_debug_printf(...) ((void)0)
enum { SDL_PATHTYPE_DIRECTORY = 1, SDL_PATHTYPE_FILE };
typedef struct { int type; uint64_t size; } SDL_PathInfo;
typedef FILE TigFile;
static const char* language;
/* Simulate a case-sensitive filesystem and the existing case-folding mount
 * choice, even when running this fixture on a case-insensitive host. */
static const char* effective_case_variant;
static const char* lower_manifest;
static const char* upper_manifest;
static unsigned manifest_reads;
static const char* manifest_for(const char* path)
{
    if (!effective_case_variant) return NULL;
    if (!strcmp(path, "modern-ui/language-packs/zz/pack.json")) return lower_manifest;
    if (!strcmp(path, "modern-ui/language-packs/ZZ/pack.json")) return upper_manifest;
    return NULL;
}
static FILE* fixture_fopen(const char* path, const char* mode)
{
    const char* contents=manifest_for(path);
    if (!contents) return fopen(path,mode);
    assert(!strcmp(mode,"rb"));
    ++manifest_reads;
    FILE* file=tmpfile();
    assert(file && fputs(contents,file)>=0 && !fseek(file,0,SEEK_SET));
    return file;
}

static const char* SDL_getenv(const char* name)
{
    assert(!strcmp(name, "ARCANUM_UI_LANGUAGE"));
    return language;
}
static bool SDL_GetPathInfo(const char* path, SDL_PathInfo* info)
{
    const char* contents=manifest_for(path);
    if (contents) {
        info->type=SDL_PATHTYPE_FILE;
        info->size=strlen(contents);
        return true;
    }
    struct stat status;
    if (stat(path, &status) != 0) return false;
    info->type = S_ISDIR(status.st_mode) ? SDL_PATHTYPE_DIRECTORY : S_ISREG(status.st_mode) ? SDL_PATHTYPE_FILE : 0;
    info->size = (uint64_t)status.st_size;
    return true;
}
static void SDL_strlcpy(char* dst,const char* src,size_t n){snprintf(dst,n,"%s",src);}
static bool installed;
static int added,removed,fail_at=-1;
static bool marked[16];
static char paths[16][260],removed_paths[16][260];
static bool tig_file_exists(const char* p,void* unused){(void)unused;assert(!strcmp(p,"Arcanum5.dat"));return installed;}
static bool tracked_add(const char* p, bool utf8){assert(added<16);marked[added]=utf8;snprintf(paths[added],260,"%s",p);return added++!=fail_at;}
static const char* mount_choice(const char* path)
{
    return effective_case_variant && !strcmp(path,"modern-ui/language-packs/zz/global")
        ? effective_case_variant : path;
}
static bool tig_file_repository_add(const char* p){return tracked_add(mount_choice(p),false);}
static bool tig_file_repository_add_pack(const char* p,bool (*probe)(const char*))
{
    const char* effective=mount_choice(p);
    bool utf8=probe(effective);
    return tracked_add(effective,utf8);
}
static void tig_file_repository_remove(const char* p){assert(removed<16);snprintf(removed_paths[removed++],260,"%s",p);}
static const char* gamelib_current_module_name_get(void){return "Arcanum";}
static TigFile* tig_file_fopen_repository(const char* repo,const char* path){(void)repo;(void)path;return NULL;}
void modern_uap_module_unload(void);
#define fopen fixture_fopen
'''+source+r'''
#undef fopen
static void marker(const char* lang,const char* text){char path[260];snprintf(path,260,"modern-ui/uap-%s",lang);mkdir(path,0700);snprintf(path,260,"modern-ui/uap-%s/active",lang);mkdir(path,0700);snprintf(path,260,"modern-ui/uap-%s/active/ready",lang);FILE* f=fopen(path,"wb");assert(f);fputs(text,f);fclose(f);}
static void check_french_language_pack(void)
{
    const char* expected[] = {
        "modern-ui/uap-fr/active/modules/arcanum.patch1",
        "modern-ui/uap-fr/active/modules/arcanum.patch9",
        "modern-ui/uap-fr/active/french-module.dat",
        "modern-ui/uap-fr/active/hotfix/Arcanum.PATCH8",
        "modern-ui/uap-fr/active/hotfix/french-module.dat",
        "modern-ui/language-packs/ru/module",
    };
    marker("fr", "2.0.2-fr-1\n");
    FILE* file = fopen("modern-ui/uap-fr/active/hotfix/Arcanum8.dat", "wb");
    assert(file);
    fclose(file);
    assert(mkdir("modern-ui/language-packs", 0700) == 0);
    assert(mkdir("modern-ui/language-packs/ru", 0700) == 0);
    assert(mkdir(expected[5], 0700) == 0);
    language = "ru";

    added = removed = 0;
    size_t full = SDL_arraysize(module_paths);
    assert(!module_path_mount("extra", &full));
    assert(!added);

    fail_at = 5;
    assert(!modern_uap_module_load("Arcanum"));
    assert(added == 6 && removed == 5);
    for (int i = 0; i < added; i++) assert(!strcmp(paths[i], expected[i]));
    for (int i = 0; i < removed; i++) assert(!strcmp(removed_paths[i], expected[4 - i]));
    modern_uap_module_unload();
    assert(removed == 5);

    fail_at = -1;
    added = removed = 0;
    assert(modern_uap_module_load("Arcanum"));
    assert(added == 6 && !removed);
    for (int i = 0; i < added; i++) assert(!strcmp(paths[i], expected[i]));

    assert(modern_uap_module_load("Vormantown"));
    assert(added == 7 && removed == 6);
    for (int i = 0; i < removed; i++) assert(!strcmp(removed_paths[i], expected[5 - i]));
    assert(!strcmp(paths[6], "modern-ui/uap-fr/active/modules/vormantown.patch9"));
    modern_uap_module_unload();
    assert(removed == 7 && !strcmp(removed_paths[6], paths[6]));
}
int main(void){
 mkdir("modern-ui",0700);assert(!modern_uap_ready());
 marker("en","partial");assert(!modern_uap_ready());
 for(int french=0;french<2;french++){
  const char* lang=french?"fr":"en";marker(lang,french?"2.0.2-fr-1\n":"2.0.2-en-1\n");
  assert(modern_uap_ready());installed=true;assert(!modern_uap_ready());installed=false;
  added=removed=0;assert(modern_uap_load());assert(added==(french?8:7));
  for(int i=0;i<added;i++) {assert(strstr(paths[i],french?"uap-fr/":"uap-en/"));if(!french)assert(!strstr(paths[i],"french"));}
  assert(strstr(paths[added-1],"/data"));
  added=removed=0;assert(modern_uap_module_load("Arcanum"));assert(added==(french?3:2));
  assert(strstr(paths[0],"arcanum.patch1") && strstr(paths[1],"arcanum.patch9"));
  modern_uap_module_unload();assert(removed==added);
  for(int i=0;i<added;i++)assert(!strcmp(removed_paths[i],paths[added-1-i]));
  added=removed=0;assert(modern_uap_module_load("Vormantown"));assert(added==1&&strstr(paths[0],"vormantown.patch9"));modern_uap_module_unload();
  added=removed=0;assert(modern_uap_module_load("Other"));assert(!added);
  char hotfix_dir[260],hotfix_path[300];snprintf(hotfix_dir,sizeof(hotfix_dir),"modern-ui/uap-%s/active/hotfix",lang);mkdir(hotfix_dir,0700);
  const char* hotfix_files[]={"Arcanum8.dat","Arcanum.PATCH8","french-module.dat","ready"};
  for(int i=0;i<4;i++){snprintf(hotfix_path,sizeof(hotfix_path),"%s/%s",hotfix_dir,hotfix_files[i]);FILE* f=fopen(hotfix_path,"wb");assert(f);if(i==3)fputs(french?"1.1.0-fr-1\n":"1.1.0-en-1\n",f);fclose(f);}
  added=removed=0;assert(modern_uap_load());assert(added==(french?9:8));assert(strstr(paths[added-1],"hotfix/Arcanum8.dat"));
  added=removed=0;assert(modern_uap_module_load("Arcanum"));assert(added==(french?5:3));assert(strstr(paths[added-(french?2:1)],"hotfix/Arcanum.PATCH8"));
  modern_uap_module_unload();assert(removed==added);for(int i=0;i<added;i++)assert(!strcmp(removed_paths[i],paths[added-1-i]));
  FILE* current=fopen(hotfix_path,"wb");assert(current);fputs(french?"1.2.0-fr-1\n":"1.2.0-en-1\n",current);fclose(current);
  added=removed=0;assert(modern_uap_load());assert(added==(french?9:8));
  added=removed=0;assert(modern_uap_module_load("Arcanum"));assert(added==(french?5:3));modern_uap_module_unload();assert(removed==added);
  added=removed=0;assert(modern_uap_module_load("Vormantown"));assert(added==1);modern_uap_module_unload();
  if(!french){
   mkdir(UAP_SPANISH,0700);
   FILE* es=fopen(UAP_SPANISH "ready","wb");assert(es);fputs("v3-1.2.0-es-1\n",es);fclose(es);
   es=fopen(UAP_SPANISH "module.dat","wb");assert(es);fclose(es);
   added=removed=0;assert(modern_uap_load()&&modern_uap_spanish());
   assert(added==9&&!strcmp(paths[8],UAP_SPANISH "global.dat"));
   added=removed=0;assert(modern_uap_module_load("Arcanum"));
   assert(added==4&&!strcmp(paths[3],UAP_SPANISH "module.dat"));
   modern_uap_module_unload();assert(removed==4&&!strcmp(removed_paths[0],paths[3]));
   added=removed=0;assert(modern_uap_module_load("Vormantown"));assert(added==1);modern_uap_module_unload();
   assert(mkdir("modern-ui/language-packs",0700)==0);
   assert(mkdir("modern-ui/language-packs/zz",0700)==0);
   assert(mkdir("modern-ui/language-packs/zz/global",0700)==0);
   assert(mkdir("modern-ui/language-packs/zz/module",0700)==0);
   language="zz";
   added=removed=0;assert(modern_uap_load()&&!modern_uap_spanish());
   assert(added==9&&!strcmp(paths[8],"modern-ui/language-packs/zz/global"));
   assert(!marked[8]);
   FILE* manifest=fopen("modern-ui/language-packs/zz/pack.json","wb");assert(manifest);
   fputs("{\"encoding\":\"utf-8\"}",manifest);fclose(manifest);
   added=removed=0;assert(modern_uap_load());
   assert(added==9&&marked[8]&&!strcmp(paths[8],"modern-ui/language-packs/zz/global"));
   for(int i=0;i<8;i++)assert(!marked[i]);
   /* Same chosen stock directory, contradictory declaration on requested sibling. */
   effective_case_variant="modern-ui/language-packs/ZZ/global";
   lower_manifest="{\"encoding\":\"utf-8\"}";
   upper_manifest="{\"encoding\":\"windows-1252\"}";
   added=0;assert(tig_file_repository_add("modern-ui/language-packs/zz/global"));
   assert(added==1&&!strcmp(paths[0],effective_case_variant)&&!marked[0]);
   assert(!manifest_reads);
   added=0;assert(load_language_pack());
   assert(added==1&&!strcmp(paths[0],effective_case_variant)&&!marked[0]);
   assert(manifest_reads==1);
   lower_manifest="{\"encoding\":\"windows-1252\"}";
   upper_manifest="{\"encoding\":\"utf-8\"}";
   added=0;assert(load_language_pack());
   assert(added==1&&!strcmp(paths[0],effective_case_variant)&&marked[0]);
   assert(manifest_reads==2);
   effective_case_variant=NULL;

   added=removed=0;fail_at=3;assert(!modern_uap_module_load("Arcanum"));
   assert(added==4&&removed==3);
   for(int i=0;i<3;i++)assert(!strcmp(removed_paths[i],paths[2-i]));
   modern_uap_module_unload();assert(removed==3);
   added=removed=0;fail_at=-1;assert(modern_uap_module_load("Arcanum"));
   assert(added==4&&!strcmp(paths[3],"modern-ui/language-packs/zz/module"));
   assert(marked[3]&&!marked[0]&&!marked[1]&&!marked[2]);
   manifest=fopen("modern-ui/language-packs/zz/pack.json","wb");assert(manifest);
   fputs("{\"encoding\":\"utf-8\",\"encoding\":\"windows-1252\"}",manifest);fclose(manifest);
   assert(modern_uap_module_load("Vormantown"));
   assert(added==5&&removed==4&&strstr(paths[4],"vormantown.patch9"));
   for(int i=0;i<4;i++)assert(!strcmp(removed_paths[i],paths[3-i]));
   assert(modern_uap_module_load("Arcanum"));
   assert(added==9&&removed==5&&!strcmp(removed_paths[4],paths[4]));
   for(int i=0;i<4;i++)assert(!strcmp(paths[i],paths[i+5]));
   assert(!marked[8]);
   modern_uap_module_unload();assert(removed==9);
   language="off";added=removed=0;assert(modern_uap_load()&&!modern_uap_spanish()&&added==8);
   language=NULL;
   assert(rmdir("modern-ui/language-packs/zz/global")==0);
   assert(rmdir("modern-ui/language-packs/zz/module")==0);
   assert(unlink("modern-ui/language-packs/zz/pack.json")==0);
   assert(rmdir("modern-ui/language-packs/zz")==0);
   assert(rmdir("modern-ui/language-packs")==0);
   es=fopen(UAP_ROOT_EN "hotfix/ready","wb");assert(es);fputs("1.1.0-en-1\n",es);fclose(es);
   added=removed=0;assert(modern_uap_load()&&!modern_uap_spanish());assert(added==8);
  }
  snprintf(hotfix_path,sizeof(hotfix_path),"%s/Arcanum8.dat",hotfix_dir);unlink(hotfix_path);
  added=removed=0;assert(modern_uap_load());assert(added==(french?8:7));
  added=removed=0;fail_at=1;assert(!modern_uap_module_load("Arcanum"));assert(removed==1&&!strcmp(paths[0],removed_paths[0]));fail_at=-1;
  added=removed=0;fail_at=french?7:6;assert(!modern_uap_load());assert(removed==fail_at);assert(!modern_uap_ready());disabled=false;fail_at=-1;
  char path[260];snprintf(path,260,"modern-ui/uap-%s/active/ready",lang);unlink(path);
 }
 check_french_language_pack();
 puts("PASS: FR/EN/ES overlays, external language pack precedence, capacity, rollback and module switching");
}
'''
with tempfile.TemporaryDirectory(prefix='arcanum-uap-mount-') as d:
 p=Path(d);(p/'test.c').write_text(code)
 subprocess.run([os.environ.get('CC','cc'),'-std=c17','-Wall','-Wextra','-Werror','-I',str(root/'source/src'),str(p/'test.c'),'-o',str(p/'test')],check=True)
 subprocess.run([str(p/'test')],cwd=p,check=True)
