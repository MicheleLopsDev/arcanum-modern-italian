#!/usr/bin/env python3
"""Exercise the production DLG loader, producer and slot consumer without game data."""
import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile

from dialog_archive_fixture import archive_source, write_inputs

root = Path(__file__).resolve().parents[1]
src = root / 'source/src'
game = (src / 'game/dialog.c').read_text()
ui = (src / 'ui/dialog_ui.c').read_text()


def function(text, name):
    lines = re.findall(rf"(?ms)^[^;{{}}\n]*\b{re.escape(name)}\([^;{{}}]*\)\n\{{\n.*?^\}}", text)
    assert len(lines) == 1, (name, len(lines))
    return lines[0]


assert 'dialog_publish_prose(a1, 0, female ? entry.full_female : entry.full_text,' in game
assert 'dialog_publish_prose(a3, a2 + 1, entry.full_text, entry.str, prefix)' in game
assert 'dialog_ui_clear_text();' in function(ui, 'dialog_ui_reset')
assert 'dialog_ui_clear_text();' in function(ui, 'dialog_ui_exit')

code = r'''
#include <assert.h>
#include <ctype.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include "game/dialog_presentation.h"
#include "game/dialog_utf8_gate.h"

#define MAX_ENTRIES 8
#define OBJ_HANDLE_NULL 0
#define TIG_MAX_PATH 260
#define REALLOC realloc
#define FREE free
#define SDL_isspace(v) isspace((unsigned char)(v))
#define SDL_strncasecmp strncasecmp
#define SDL_strcasecmp strcasecmp
typedef int64_t DateTime;
typedef struct { int dlg; int64_t pc_obj, npc_obj; char reply[1000], options[5][1000]; } DialogState;
typedef struct { bool owns_dialog; DialogState state; } DialogUiEntry;
static DialogUiEntry stru_66DAB8[MAX_ENTRIES];

static char* copy_string(const char* src)
{size_t n=strlen(src)+1;char* dst=malloc(n);assert(dst);return memcpy(dst,src,n);}
#define STRDUP copy_string
static size_t SDL_strlcpy(char* dst,const char* src,size_t cap)
{size_t n=strlen(src);if(cap){size_t copy=n<cap-1?n:cap-1;memcpy(dst,src,copy);dst[copy]=0;}return n;}
static unsigned expansion_cuts;
static void tig_debug_printf(const char* format,...)
{if(!strcmp(format,"DLG Modern expansion truncated at UTF-8 limit.\n"))++expansion_cuts;}
static bool global_utf8=true;
static bool modern_ui_game_text_is_utf8(void){return global_utf8;}
#ifdef ARCHIVE_FIXTURE
#include "archive-io.inc"
#else
typedef FILE TigFile;
typedef struct { bool utf8_text; } TigFileSource;
static bool marked=true;
static unsigned opens, closes, gates;
static TigFile* opened;
static TigFile* dialog_file_fopen(const char* path,const char* mode)
{assert(!opened && !strcmp(mode,"rt"));++opens;return opened=fopen(path,"rb");}
static void dialog_file_fclose(TigFile* file){assert(file==opened);++closes;fclose(file);opened=NULL;}
static int dialog_file_fgetc(TigFile* file){assert(file==opened);return fgetc(file);}
static TigFileSource tig_file_source(TigFile* file){assert(file==opened);return (TigFileSource){marked};}
static bool dialog_utf8_validate_plain_file(TigFile* file){return dialog_utf8_validate_raw_file(file);}
static bool tig_file_check_raw_utf8_pack(TigFile* file,bool(*check)(TigFile*))
{assert(file==opened);++gates;return check(file);}
#endif
static const char* name_value="Юрій";
static int64_t name_viewer;
static unsigned name_lookups;
static void object_examine_bounded(int64_t obj,int64_t viewer,char* out,size_t cap)
{assert(obj==1);name_viewer=viewer;++name_lookups;SDL_strlcpy(out,name_value,cap);}
static void object_examine(int64_t obj,int64_t viewer,char* out)
{assert(obj==1);(void)viewer;strcpy(out,name_value);}
static void modern_ui_normalize_game_text(const char* src,char* dst,size_t cap)
{SDL_strlcpy(dst,src,cap);}

''' + game[game.index('typedef struct DialogFileEntry'):game.index('static void dialog_state_init')] + r'''
static DialogFile file, *dialog_files=&file;
static bool dialog_parse_entry(TigFile*,DialogFileEntry*,int*,char*,char*);
static bool dialog_parse_field(TigFile*,char*,int*,char*);
static int dialog_entry_compare(const void*,const void*);
static void dialog_entry_copy(DialogFileEntry*,const DialogFileEntry*);
static void dialog_entry_free(DialogFileEntry*);
''' + ui[ui.index("enum { DIALOG_TEXT_FIELD_COUNT"):ui.index("// 0x67B960")] + game[
    game.index('static char* dialog_reply_write'):game.index('static int64_t dialog_speaker;')
 ] + game[game.index('typedef struct DialogProseView'):game.index('static void dialog_prose_append')] + chr(10).join(function(game,n) for n in [
    'dialog_load_internal','dialog_parse_entry','dialog_parse_field','dialog_entry_compare',
    'dialog_entry_copy','dialog_entry_free','sub_416B00','dialog_prose_append','dialog_expand_prose','dialog_publish_prose'
]) + r'''

#ifdef ARCHIVE_FIXTURE
#include "dialog_archive_driver.inc"
#else
static void repeat(FILE* out,int n,int value){while(n-- > 0)fputc(value,out);}
static void fixture(const char* path,bool invalid)
{
    FILE* out=fopen(path,"wb");assert(out);
    fputs("{100}{",out);repeat(out,998,'a');
    fputs("Ж@pcname@ + @npcname@ + @unknown@ + @broken}{",out);
    repeat(out,4094,'f');fputs("😀尾}{}{voice}{101}{command}\n",out);
    fputs("{101}{",out);repeat(out,997,'b');
    fputs("😀 tail}{0}{1}{condition}{100}{action}\n",out);
    if(invalid){fputs("outside",out);fputc(0xff,out);}
    assert(!fclose(out));
}
static void load(const char* path,bool expected)
{
    memset(&file,0,sizeof(file));SDL_strlcpy(file.path,path,sizeof(file.path));
    unsigned previous=opens;
    dialog_load_internal(&file);
    assert(opens==previous+1 && closes==opens && !opened);
    assert(file.entries_length==2 && file.confirmed_utf8==expected);
    assert(strlen(file.entries[0].str)==999 && strlen(file.entries[0].data.female_str)==999);
    assert(!strcmp(file.entries[0].conditions,"voice") && !strcmp(file.entries[0].actions,"command"));
    assert(file.entries[0].response_val==101 && !strcmp(file.entries[1].conditions,"condition"));
    assert((file.entries[0].full_text!=NULL)==expected && (file.entries[0].full_female!=NULL)==expected);
    assert((file.entries[1].full_text!=NULL)==expected && !file.entries[1].full_female);
}
static void unload(void)
{for(int i=0;i<file.entries_length;i++)dialog_entry_free(&file.entries[i]);free(file.entries);}

int main(int argc,char** argv)
{
    assert(argc==2);
    fixture(argv[1],false);
    load(argv[1],true);assert(gates==1);
    DialogState* live=&stru_66DAB8[0].state;
    live->pc_obj=1;live->npc_obj=2;
    DialogState stack=*live;
    assert(!dialog_publish_prose(&stack,0,file.entries[0].full_text,file.entries[0].str,""));
    assert(dialog_ui_full_text(&stack,0)==NULL);
    assert(dialog_publish_prose(live,0,file.entries[0].full_text,file.entries[0].str,""));
    const char* first=dialog_ui_full_text(live,0);assert(first);
    assert(strlen(live->reply)==998 && !memcmp(live->reply,first,998));
    assert(!strcmp(first+998,"ЖЮрій + Юрій +  + @broken") && name_viewer==2);
    uint64_t saved=dialog_text_writes[0][0];
    REPLY_W(live); /* same visible bytes, a later stock writer is nevertheless observable */
    assert(dialog_ui_full_text(live,0)==NULL && dialog_text_writes[0][0]==saved+1);
    assert(dialog_publish_prose(live,0,file.entries[0].full_female,file.entries[0].data.female_str,""));
    const char* second=dialog_ui_full_text(live,0);assert(second && strlen(second)==4094);
    assert(strlen(live->reply)==999 && !memcmp(live->reply,second,999));
    assert(dialog_publish_prose(live,3,file.entries[1].full_text,file.entries[1].str,"[101]"));
    assert(dialog_ui_full_text(live,2)==NULL);
    assert(!memcmp(dialog_ui_full_text(live,3),"[101]",5));
    assert(strstr(dialog_ui_full_text(live,3),"😀 tail")!=NULL);
    unload(); /* Release the fixture allocation, not the UI slot owner. */
    assert(strlen(dialog_ui_full_text(live,0))==4094);
    assert(strstr(dialog_ui_full_text(live,3),"😀 tail")!=NULL);

    char source[4096]="", long_name[2000];
    strcpy(long_name,"😀");memset(long_name+4,'x',sizeof(long_name)-5);long_name[sizeof(long_name)-1]=0;
    name_value=long_name;
    for(int i=0;i<10;i++)strcat(source,"@pcname@");
    assert(dialog_publish_prose(live,0,source,source,"") && name_viewer==0);
    assert(strlen(dialog_ui_full_text(live,0))==8191 && strlen(live->reply)==999);
    assert(expansion_cuts==1);
    name_value="A";
    char authored[1011], legacy[1000];
    strcpy(authored,"@pcname@"); memset(authored+8,'b',1002); authored[1010]=0;
    SDL_strlcpy(legacy,authored,sizeof(legacy));
    char stock[1000];
    sub_416B00(stock,legacy,live);
    assert(strlen(stock)==992);
    unsigned lookups=name_lookups;
    for(int field=0;field<=1;++field) {
        const char* prefix=field ? "[7]" : "";
        assert(dialog_publish_prose(live,field,authored,legacy,prefix));
        const char* classic=field ? live->options[0] : live->reply;
        assert(strlen(classic)==strlen(prefix)+992);
        assert(!strcmp(classic+strlen(prefix),stock));
        assert(strlen(dialog_ui_full_text(live,field))==strlen(prefix)+1003);
    }
    assert(name_lookups==lookups+2);
    memcpy(authored+998,"😀tail",9);SDL_strlcpy(legacy,authored,sizeof(legacy));
    for(int field=0;field<=1;++field) {
        assert(dialog_publish_prose(live,field,authored,legacy,""));
        assert(strlen(field ? live->options[0] : live->reply)==991);
        assert(strstr(dialog_ui_full_text(live,field),"😀tail"));
    }
    char edge[8193];
    for(size_t n=8190;n<=8192;++n){
        memset(edge,'a',n);edge[n]=0;name_value=edge;
        assert(dialog_publish_prose(live,0,"@pcname@","@pcname@",""));
        assert(strlen(dialog_ui_full_text(live,0))==(n<8191?n:8191));
        assert(expansion_cuts==(n==8192?2:1));
    }
    memset(edge,'a',8189);memcpy(edge+8189,"Ж",3);name_value=edge;
    assert(dialog_publish_prose(live,0,"@pcname@€Z","@pcname@€Z",""));
    assert(strlen(dialog_ui_full_text(live,0))==8191 && expansion_cuts==3);
    assert(dialog_publish_prose(live,0,"next","next",""));
    assert(!strcmp(dialog_ui_full_text(live,0),"next") && expansion_cuts==3);
    dialog_ui_clear_text();
    assert(dialog_ui_full_text(live,0)==NULL && dialog_text_writes[0][0]>saved);

    global_utf8=false;load(argv[1],false);assert(gates==1);unload();
    global_utf8=true;marked=false;load(argv[1],false);assert(gates==1);unload();
    marked=true;fixture(argv[1],true);load(argv[1],false);assert(gates==2);unload();
    puts("PASS: confirmed same stream, full source/expansion limits, Classic UTF-8 prefix, option and slot lifetime");
}
#endif
'''

with tempfile.TemporaryDirectory(prefix='arcanum-dlg-two-views-') as folder:
    temp = Path(folder)
    (temp / 'test.c').write_text(code, encoding='utf-8')
    flags = shlex.split(os.environ.get('DLG_TEST_CFLAGS', ''))
    subprocess.run([*shlex.split(os.environ.get('CC', 'cc')), '-std=c17', '-Wall', '-Wextra', '-Werror',
                    *flags, '-I', str(src), str(temp / 'test.c'), '-o', str(temp / 'test')], check=True)
    subprocess.run([str(temp / 'test'), str(temp / 'fixture.dlg')], check=True)
    for name in ('dialog_utf8_gate_probe', 'dialog_pack_encoding_probe'):
        probe = root / 'tests' / f'{name}.c'
        binary = temp / name
        subprocess.run([*shlex.split(os.environ.get('CC', 'cc')), '-std=c17', '-Wall', '-Wextra', '-Werror',
                        *flags, '-I', str(src), str(probe), '-o', str(binary)], check=True)
        subprocess.run([str(binary)], check=True)
    print('PASS: whole raw stream (invalid/NUL/oversize) and strict mount manifest probes')

    (temp / 'archive-io.inc').write_text(archive_source(root, function))
    write_inputs(temp)
    subprocess.run([*shlex.split(os.environ.get('CC', 'cc')), '-std=c17', '-Wall', '-Wextra', '-Werror',
                    *flags, '-DARCHIVE_FIXTURE', '-I', str(src), '-I', str(root / 'tests'),
                    str(temp / 'test.c'), '-lz', '-o', str(temp / 'archive-test')], check=True)
    subprocess.run([str(temp / 'archive-test')], cwd=temp, check=True)
