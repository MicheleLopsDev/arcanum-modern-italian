#!/usr/bin/env python3
"""Native creation labels and detail pane, using synthetic MES records."""
import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
src = root / 'source/src'
ui = (src / 'ui/modern_ui.c').read_text()
classic = (src / 'game/background.c').read_text()
menu = (src / 'ui/mainmenu_ui.c').read_text()
types = (src / 'ui/modern_ui.h').read_text()
buttons = (src / 'ui/modern_button_text.inc').read_text()


def section(text, start, end):
    return text[text.index(start):text.index(end, text.index(start))]


def function(text, declaration):
    start = re.search(re.escape(declaration) + r"[^;]*?\n\{", text).start()
    return text[start:text.index('\n}', start) + 2]


# Exercise the exact render helpers and check the production wiring without
# starting the game or loading any original MES resources.
character = function(menu, 'bool modern_mainmenu_character(')
assert 'character->background_text = background_description_get_text(background);' in character
assert 'background_description_get_name(' not in character
assert 'sub_542DF0(background_description_get_name(background),' in menu
assert re.search(r'background_shortened=text_in_button\([^;]+modern_background_name\(c.background_text\)', ui)
assert 'modern_background_description(&c,background_shortened,full_description,' in ui
assert 'description_panel(detail,' in ui

code = r'''
#include <assert.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include "game/mes.h"
#include "stb_truetype.h"
#include "ui/modern_glyphs.h"
typedef uint16_t Uint16;
typedef uint32_t Uint32;
typedef struct {float x,y,w,h;} SDL_FRect;
typedef struct {int x,y,w,h;} SDL_Rect;
typedef struct {unsigned char r,g,b,a;} SDL_Color;
typedef void SDL_Texture;
#define SDL_arraysize(a) (sizeof(a)/sizeof((a)[0]))
#define SDL_min(a,b) ((a)<(b)?(a):(b))
#define SDL_max(a,b) ((a)>(b)?(a):(b))
#define SDL_strcasecmp strcasecmp
#define tig_debug_printf(...) ((void)0)
static size_t SDL_strlcpy(char* dst,const char* src,size_t size)
{
    size_t n=strlen(src);
    if(size) {size_t copy=SDL_min(n,size-1);memcpy(dst,src,copy);dst[copy]=0;}
    return n;
}
static size_t SDL_strlcat(char* dst,const char* src,size_t size)
{
    size_t n=strlen(dst);return n+SDL_strlcpy(dst+n,src,size-n);
}
/* Minimal SDL encoding adapter, only called on valid fixture text. */
static Uint32 SDL_StepUTF8(const char** source,void* unused)
{
    (void)unused;
    const unsigned char* p=(const unsigned char*)*source;
    Uint32 value=*p++;
    if(value>=0xC0) {
        unsigned extra=value<0xE0?1:value<0xF0?2:3;
        value&=(1u<<(6-extra))-1;
        while(extra--) {assert((*p&0xC0)==0x80);value=(value<<6)|(*p++&0x3F);}
    }
    *source=(const char*)p;return value;
}
static char* SDL_UCS4ToUTF8(Uint32 value,char* output)
{
    if(value<0x80) {*output++=(char)value;return output;}
    unsigned extra=value<0x800?1:value<0x10000?2:3;
    *output++=(char)((0xFFu<<(7-extra))|(value>>(6*extra)));
    while(extra) {*output++=(char)(0x80|((value>>(6*--extra))&0x3F));}
    return output;
}
static char* raw;
static mes_file_handle_t background_description_mes_file;
bool mes_search(mes_file_handle_t file, MesFileEntry* entry)
{
    (void)file;
    if (entry->num != 1001) return false;
    entry->str = raw;
    return true;
}
#define FIRST_DESCRIPTION_ID 1000
''' + re.search(r'^#define BACKGROUND_NAME_LENGTH .+$', classic, re.M)[0] + r'''
static char classic_name[BACKGROUND_NAME_LENGTH];
static char* background_description_name = classic_name;
'''
for name in ('background_description_get_text', 'background_description_get_body',
             'background_description_get_name'):
    code += '\n' + function(classic, 'char* ' + name + '(')
code += '\n' + (src / 'ui/modern_encoding.h').read_text().replace('#include <SDL3/SDL.h>', '')
code += '\n' + section(types, 'typedef struct ModernCharacter', 'bool modern_mainmenu_character(')
code += '\n' + function(ui, 'static const char* game_text(')
for name in ('modern_background_name', 'modern_background_description'):
    code += '\n' + function(ui, 'static const char* ' + name + '(')
code += '\n' + section(ui, 'typedef struct NativeFont', 'typedef struct ArtTexture')
code += r'''
#define MENU_BUTTON_FONT 0
static NativeFont fonts[1];
static int renderer;
static float mouse_x=-1, mouse_y=-1, density=800.f/900;
static SDL_Texture* rgba_texture(int w,int h,Uint32* data)
{
    (void)w;(void)h;(void)data;return &renderer;
}
static void SDL_DestroyTexture(SDL_Texture* texture){(void)texture;}
static bool SDL_RenderClipEnabled(int r){(void)r;return false;}
static void SDL_GetRenderClipRect(int r,SDL_Rect* c){(void)r;*c=(SDL_Rect){0};}
static void SDL_SetRenderClipRect(int r,const SDL_Rect* c){(void)r;(void)c;}
static void SDL_GetRectIntersection(const SDL_Rect* a,const SDL_Rect* b,SDL_Rect* c)
{(void)a;(void)b;(void)c;assert(false);}
static bool inside(SDL_FRect r,float x,float y){(void)r;(void)x;(void)y;return false;}
'''
for declaration in ('static bool make_font(', 'static float text_measure('):
    code += '\n' + function(ui, declaration)
code += r'''
static char drawn[8192];
static float available_width;
static void text_draw(int font,const char* text,float x,float y,SDL_Color color)
{
    (void)x;(void)y;(void)color;
    assert(text_measure(font,text) <= available_width + 1);
    for(const char* p=text;*p;) assert(codepoint(&p)!='?');
    assert(SDL_strlcat(drawn,text,sizeof(drawn))<sizeof(drawn));
    assert(SDL_strlcat(drawn," ",sizeof(drawn))<sizeof(drawn));
}
'''
code += '\n' + buttons
code += r'''
static void button(SDL_FRect rect,int action,const char* label,int icon,bool selected,bool available)
{
    (void)label;(void)icon;(void)selected;
    assert(action==532 && available && rect.w==264 && rect.h==72);
}
static SDL_Color menu_control_color(SDL_FRect rect,bool selected,bool available)
{(void)rect;(void)selected;(void)available;return (SDL_Color){0};}
'''
code += '\n' + function(ui, 'static bool text_in_button(')
code += '\n' + function(ui, 'static int text_paragraph(')
code += r'''
static void without_whitespace(char* text)
{
    char* out=text;
    for(const char* p=text;*p;p++) if(!strchr(" \n\r\t",*p)) *out++=*p;
    *out=0;
}

static void check_record(const char* title,const char* expected_name,const char* ending,
    const char* body,bool shortened)
{
    char record[MAX_STRING];
    assert(snprintf(record,sizeof(record),"%s%s%s",title,ending,body)<(int)sizeof(record));
    char copy[MAX_STRING];strcpy(copy,record);
    raw=record;
    ModernCharacter c = {
        .background_text=background_description_get_text(1001),
        .description=background_description_get_body(1001),
        .description_kind=2,
    };
    assert(!strcmp(c.description, *ending?body:title));
    assert(!strcmp(modern_background_name(c.background_text),expected_name));

    drawn[0]=0;
    available_width=240; /* 360 left column - 96 arrows - 24 text padding. */
    bool clipped = text_in_button((SDL_FRect){0,0,264,72},532,
        modern_background_name(c.background_text),true,true);
    if(clipped!=shortened) fprintf(stderr,"Unexpected clipping: %.1f (got %d, wanted %d) %s\n",fonts[0].size,clipped,shortened,title);
    assert(clipped==shortened);
    bool drawn_ellipsis=strstr(drawn,"...")!=NULL;
    assert(drawn_ellipsis==shortened);
    if(!clipped) {
        char expect[256];strcpy(expect,expected_name);
        without_whitespace(expect);without_whitespace(drawn);
        assert(!strcmp(drawn,expect));
    }

    char full[GAME_TEXT_PRESENTATION_CAPACITY], expected[GAME_TEXT_PRESENTATION_CAPACITY];
    const char* detail=modern_background_description(&c,clipped,full,sizeof(full));
    if(clipped && *ending) snprintf(expected,sizeof(expected),"%s\n%s",expected_name,body);
    else if(!*ending) strcpy(expected,expected_name);
    else strcpy(expected,body);
    assert(!strcmp(detail,expected));

    /* Measure with the production logical content width on the 1280x800 Deck.
     * Replay each scroll offset to prove that wrapping leaves no text behind. */
    float step=fonts[0].size*27/20;
    SDL_FRect content={0,0,823,step};
    available_width=content.w;
    int rows=text_paragraph(0,step,detail,content,0,(SDL_Color){0},false);
    drawn[0]=0;
    for(int row=0;row<rows;row++)
        assert(text_paragraph(0,step,detail,content,row,(SDL_Color){0},false)==rows);
    without_whitespace(drawn);without_whitespace(expected);
    assert(!strcmp(drawn,expected));
    c.description_kind=1;
    c.description="Race text is unaffected.";
    assert(!strcmp(modern_background_description(&c,clipped,full,sizeof(full)),c.description));
    assert(!strcmp(copy,record)); /* no changes to the game data */
}

int main(int argc,char** argv)
{
    assert(argc==2);
    FILE* f=fopen(argv[1],"rb"); assert(f);
    assert(!fseek(f,0,SEEK_END));
    long size=ftell(f);assert(size>0 && !fseek(f,0,SEEK_SET));
    unsigned char* font=malloc((size_t)size);assert(font);
    assert(fread(font,1,(size_t)size,f)==(size_t)size && !fclose(f));

    game_encoding=parse_game_encoding("utf-8");
    const char* split="Переплётчица из старой обсерватории";
    assert(((unsigned char)split[31]&0xC0)==0x80);
    char before[MAX_STRING];
    snprintf(before,sizeof(before),"%s\nEarly notes.",split);
    raw=before;
    const unsigned char* legacy=(const unsigned char*)background_description_get_name(1001);
    assert(strlen((const char*)legacy)==31 && legacy[30]==(unsigned char)split[30]);
    assert(legacy[30]>=0xC0 && !legacy[31]); /* original byte-truncated title */
    char crlf[]="Їжачок із Ґанку\r\nAn ordinary body.";
    raw=crlf;
    const char* old=background_description_get_name(1001);
    assert(old[strlen(old)-1]=='\r'); /* distinct legacy CRLF behaviour */
    assert(!strcmp(modern_background_name(background_description_get_text(1001)),"Їжачок із Ґанку"));

    const char* body="У майстерні біля річки учні зберігали записи. Це другий рядок оповіді.\n"
        "Після ярмарку надійшли листи, і помічниця розклала їх за датою.";
    const char* long_name="Зберігачка карт і листів зі старої ґуральні неподалік від західного мосту";
    for(int scale=75;scale<=150;scale+=25) {
        assert(make_font(&fonts[0],font,20*scale/100.f));
        check_record(long_name,long_name,"\r\n",body,scale>=100);
        check_record(split,split,"\n",body,false);
        check_record("Їжачок із Ґанку","Їжачок із Ґанку","\r\n",body,false);
        check_record("Tinkerer","Tinkerer","\n","Two ordinary lines.\nOnly the body appears here.",false);
    }
    check_record(long_name,long_name,"","",true); /* No duplicate if there is no body. */
    game_encoding=parse_game_encoding("windows-1252");
    check_record("Apprenti d'atelier \xe9" "cossais","Apprenti d'atelier écossais","\n","Texte intact.",false);
    check_record("Apprenti","Apprenti","","",false);
    assert(!*modern_background_name(background_description_get_text(1002)));
    free(font);
    puts("PASS: Modern names, LF and CRLF, legacy bytes, wrap and accessible detail at 75–150%");
    return 0;
}
'''

stb = root / 'source/third_party/stb'
compiler = shlex.split(os.environ.get('CC', 'cc'))
with tempfile.TemporaryDirectory(prefix='arcanum-background-names-') as name:
    path = Path(name)
    (path / 'test.c').write_text(code, encoding='utf-8')
    (path / 'stb.c').write_text('#define STB_TRUETYPE_IMPLEMENTATION\n#include "stb_truetype.h"\n')
    common = [*compiler, '-std=c17', '-I'+str(stb), '-I'+str(src)]
    subprocess.run([*common, '-w', '-c', str(path / 'stb.c'), '-o', str(path / 'stb.o')], check=True)
    subprocess.run([*common, '-Wall', '-Wextra', '-Werror', '-Wno-unused-function',
                    str(path / 'test.c'), str(path / 'stb.o'), '-lm', '-o', str(path / 'test')], check=True)
    subprocess.run([str(path / 'test'), str(root / 'game/modern-ui/Book.ttf')], check=True)
