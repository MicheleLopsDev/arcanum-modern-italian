#!/usr/bin/env python3
"""Exercise the production TIG entry points with authored bitmap art and text.

Use --baseline-ref SHA for a second native build of the pre-change bitmap
renderer and a byte-for-byte comparison of its metrics and output hash.
"""
from pathlib import Path
import argparse
import os
import shlex
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
ui = root / 'source/src/ui'
tig = root / 'source/first_party/tig'
parser = argparse.ArgumentParser()
parser.add_argument('--baseline-ref')
opts = parser.parse_args()
stb = root / 'source/third_party/stb'
font = root / 'game/modern-ui/Book.ttf'
header = (tig / 'include/tig/font.h').read_text().replace('#include "tig/types.h"', '')
color_header = (tig / 'include/tig/color.h').read_text()
color_add_start = color_header.index('static inline tig_color_t tig_color_add(')
color_add = color_header[color_add_start:color_header.index('\n}', color_add_start) + 2]
encoding = (ui / 'modern_encoding.h').read_text().replace('#include <SDL3/SDL.h>', '')
floating = (ui / 'modern_floating_text.inc').read_text()
classic = (ui / 'modern_classic_text.inc').read_text()
shim = r'''
#include <assert.h>
#include <limits.h>
#include <math.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifndef _WIN32
#include <strings.h>
#define SDL_strcasecmp strcasecmp
#else
#define SDL_strcasecmp _stricmp
#endif
#include "stb_truetype.h"
#define SDL_arraysize(a) (sizeof(a)/sizeof((a)[0]))
#define SDL_min(a,b) ((a)<(b)?(a):(b))
#define SDL_max(a,b) ((a)>(b)?(a):(b))
#define SDL_malloc malloc
#define SDL_free free
#define MALLOC malloc
#define FREE free
#define TIG_OK 0
#define TIG_ERR_GENERIC 1
#define TIG_ART_BLT_BLEND_ADD 1
#define TIG_ART_BLT_BLEND_ALPHA_SRC 2
#define TIG_ART_BLT_BLEND_COLOR_CONST 4
#define TIG_ART_SYSTEM_FONT 0
typedef uint16_t Uint16;
typedef uint32_t Uint32, tig_color_t;
typedef uintptr_t tig_font_handle_t;
typedef uint32_t tig_art_id_t;
typedef struct { int reserved; } TigInitInfo;
typedef struct { int x,y,width,height; } TigRect;
typedef struct { int width,height,hot_x,hot_y; } TigArtFrameData;
typedef struct { int reserved; } TigArtAnimData;
typedef struct TigVideoBuffer { int width,height,pitch,bpp,locks; uint32_t* pixels; } TigVideoBuffer;
typedef struct { int width,height,pitch,bpp; void* pixels; } TigVideoBufferData;
typedef struct {
    unsigned flags;
    TigRect *dst_rect,*src_rect;
    TigVideoBuffer* dst_video_buffer;
    tig_art_id_t art_id;
    tig_color_t color;
} TigArtBlitInfo;
static tig_color_t tig_color_make(int r,int g,int b) { return 0xFF000000u | (uint32_t)(r<<16|g<<8|b); }
static int tig_art_misc_id_create(int n,int f,tig_art_id_t* art) { (void)n;(void)f;*art=0;return TIG_OK; }
static int tig_art_anim_data(tig_art_id_t art,TigArtAnimData* d) { (void)art;(void)d;return TIG_OK; }
static tig_art_id_t tig_art_id_frame_set(tig_art_id_t art,int frame) { (void)art;return (tig_art_id_t)frame; }
static int tig_art_frame_data(tig_art_id_t art,TigArtFrameData* data)
{
    *data=(TigArtFrameData){3+(int)(art%4),12,4+(int)(art%4),10};
    return TIG_OK;
}
static void ink(TigVideoBuffer* b,int x,int y,uint32_t color)
{
    if (x>=0 && x<b->width && y>=0 && y<b->height) b->pixels[y*b->width+x]=color;
}
static int tig_art_blit(TigArtBlitInfo* info)
{
    TigRect r=*info->dst_rect;
    for(int y=0;y<r.height;y++) for(int x=0;x<r.width;x++)
        if ((unsigned)(x+y+1)%5 != info->art_id%5)
            ink(info->dst_video_buffer,r.x+x,r.y+y,info->color ^ info->art_id);
    return TIG_OK;
}
static int tig_video_buffer_fill(TigVideoBuffer* b,const TigRect* r,tig_color_t color)
{
    for(int y=0;y<r->height;y++) for(int x=0;x<r->width;x++) ink(b,r->x+x,r->y+y,color);
    return TIG_OK;
}
#ifndef BASELINE
static int screen_depth=32;
static int tig_video_color_depth(void){return screen_depth;}
static int tig_video_buffer_lock(TigVideoBuffer* b) { b->locks++;return TIG_OK; }
static int tig_video_buffer_unlock(TigVideoBuffer* b) { b->locks--;return TIG_OK; }
static int tig_video_buffer_data(TigVideoBuffer* b,TigVideoBufferData* d)
{
    *d=(TigVideoBufferData){b->width,b->height,b->pitch,b->bpp,b->locks?b->pixels:NULL};
    return TIG_OK;
}
static Uint32 SDL_StepUTF8(const char** s,size_t* n){(void)n;return (unsigned char)*(*s)++;}
static char* SDL_UCS4ToUTF8(Uint32 c,char* d){*d++=(char)c;return d;}
static const char* SDL_getenv(const char* name){(void)name;return NULL;}
static void* SDL_LoadFile(const char* path,size_t* size){(void)path;(void)size;return NULL;}
static void SDL_Log(const char* format,...){(void)format;}
static const unsigned tig_color_red_mask=0xFF0000u, tig_color_green_mask=0x00FF00u;
static const unsigned tig_color_blue_mask=0x0000FFu, tig_color_alpha_mask=0xFF000000u;
static bool settings_loaded=true;
static unsigned char* book_font_data;
static size_t book_font_size;
#endif
'''
probe = r'''
#define W 384
#define H 256
#define BG 0xAA00BB00u
static uint32_t pixels[W*H];
static uint32_t background=BG;
static TigVideoBuffer buffer={W,H,W*4,32,0,pixels};
static TigFont font;
static const TigRect box={9,13,140,151};
typedef struct {int width,height,dirty_w,dirty_h,rc;uint32_t hash;} Receipt;

static Receipt render(const char* str,int limit,TigRect rect,unsigned flags)
{
    for(size_t i=0;i<sizeof(pixels)/sizeof(*pixels);i++) pixels[i]=background;
    font.flags=flags;
    TigFont query={.str=str,.width=limit};
    TigRect dirty={0};
    tig_font_measure(&query);
    assert(query.str==str);
    int rc=tig_font_write(&buffer,str,&rect,&dirty);
    uint32_t hash=2166136261u;
    for(size_t i=0;i<sizeof(pixels)/sizeof(*pixels);i++) hash=(hash^pixels[i])*16777619u;
    assert(buffer.locks==0);
    return (Receipt){query.width,query.height,dirty.width,dirty.height,rc,hash};
}
static void equal(Receipt a,Receipt b)
{
    assert(a.width==b.width && a.height==b.height && a.hash==b.hash);
    assert(a.dirty_w==b.dirty_w && a.dirty_h==b.dirty_h && a.rc==b.rc);
}
static void print_receipt(Receipt r)
{
    printf("%d %d %d %d %d %08x\n",r.width,r.height,r.dirty_w,r.dirty_h,r.rc,r.hash);
}
int main(void)
{
    assert(tig_font_init(NULL)==TIG_OK);
    tig_font_handle_t handle;
    font=(TigFont){.color=0xffdddd99,.underline_color=0xff35ae40,.strike_through_color=0xff8055ee,.scale=1.5f};
    tig_font_create(&font,&handle);
    /* Install the same authored face throughout; compare the actual writes. */
    static const char* const old[]={
        "Open inventory\nNow", "Un caf\xe9\x20 " "d\xe9j\xe0", "El ca\xf1\xf3n est\xe1 aqu\xed",
        "Za\xbf" "\xf3" "\xb3" "\xe6 g\xea" "\x9cl\xb9 ja\x9f\xf1", "\xcf\xf0\xe8\xe2\xb3\xf2"
    };
    static const unsigned flags[] = {0,TIG_FONT_SHADOW,TIG_FONT_CENTERED|TIG_FONT_SCALE,
        TIG_FONT_UNDERLINE|TIG_FONT_STRIKE_THROUGH};
    for(size_t i=0;i<sizeof(old)/sizeof(*old);i++) for(size_t j=0;j<sizeof(flags)/sizeof(*flags);j++) {
        tig_font_destroy(handle);
        font.flags=flags[j];
        tig_font_create(&font,&handle);
        tig_font_push(handle);
        print_receipt(render(old[i],140,box,flags[j]));
        print_receipt(render(old[i],0,box,flags[j]));
        tig_font_pop();
    }
#ifndef BASELINE
    FILE* f=fopen(FONT_PATH,"rb"); assert(f);
    assert(fseek(f,0,SEEK_END)==0); long n=ftell(f);assert(n>0);
    assert(fseek(f,0,SEEK_SET)==0);book_font_size=(size_t)n;
    book_font_data=malloc(book_font_size);assert(book_font_data);
    assert(fread(book_font_data,1,book_font_size,f)==book_font_size);fclose(f);
    font.flags=0;tig_font_destroy(handle);tig_font_create(&font,&handle);
    tig_font_push(handle);
    Receipt control[sizeof(old)/sizeof(*old)];
    for(size_t i=0;i<sizeof(old)/sizeof(*old);i++) control[i]=render(old[i],140,box,0);
    const char* ru="Журнал: проверка длинной строки";
    const char* uk="Їжак ґречно питає, звідкіля іти";
    Receipt byte_ru=render(ru,140,box,0);
    tig_font_set_text_backend(&classic_text_backend);
    for(size_t i=0;i<sizeof(old)/sizeof(*old);i++) {
        game_encoding=i==3?parse_game_encoding("windows-1250"):i==4?parse_game_encoding("windows-1251"):parse_game_encoding("windows-1252");
        equal(control[i],render(old[i],140,box,0));
    }
    game_encoding=GAME_TEXT_UTF8;
    equal(control[0],render(old[0],140,box,0));
    equal(control[1],render("Un café  déjà",140,box,0));
    equal(control[2],render("El cañón está aquí",140,box,0));
    assert(floating_font_ready());
    const char* letters=uk;
    while (*letters) {
        int c=floating_text_step(&letters);
        if(c>=0x0400) assert(stbtt_FindGlyphIndex(&floating_font,c)>0);
    }
    assert(render(ru,140,box,0).hash!=byte_ru.hash);

    /* Each foreground pixel must match a literal stock-style RGB sum over a
     * known nonblack destination; untouched pixels and alpha are also checked.
     * The pair varies which channels saturate, not just the rendered hash. */
    const uint32_t backgrounds[] = {0xFF427EF0u, 0xFFE82050u};
    const uint32_t foregrounds[] = {0xFF081023u, 0xFF607020u};
    const uint32_t expected_ink[] = {0xFF4A8EFFu, 0xFFFF9070u};
    static bool ink_mask[W*H];
    for(size_t k=0;k<sizeof(backgrounds)/sizeof(*backgrounds);k++) {
        background=backgrounds[k];
        tig_font_pop();tig_font_destroy(handle);
        font.flags=0;font.color=foregrounds[k];
        tig_font_create(&font,&handle);tig_font_push(handle);
        assert(render(uk,140,box,0).rc==TIG_OK);
        size_t count=0;
        for(size_t i=0;i<W*H;i++) {
            ink_mask[i]=pixels[i]!=background;
            if(ink_mask[i]) { assert(pixels[i]==foregrounds[k]);count++; }
        }
        assert(count>0 && count<W*H);
        tig_font_pop();tig_font_destroy(handle);
        font.flags=TIG_FONT_BLEND_ADD;
        tig_font_create(&font,&handle);tig_font_push(handle);
        assert(render(uk,140,box,TIG_FONT_BLEND_ADD).rc==TIG_OK);
        for(size_t i=0;i<W*H;i++) assert(pixels[i]==(ink_mask[i]?expected_ink[k]:background));
    }
    background=BG;
    tig_font_pop();tig_font_destroy(handle);
    font.flags=0;font.color=0xffdddd99;
    tig_font_create(&font,&handle);tig_font_push(handle);
    for(int w=16;w<=160;w+=11) {
        TigRect clip=box;clip.width=w;
        Receipt r=render(uk,w,clip,0);
        assert(r.rc==TIG_OK && r.dirty_h==r.height && r.height>=12);
        bool has_ink=false;
        for(int y=0;y<H;y++) for(int x=0;x<W;x++) if(pixels[y*W+x]!=BG) {
            assert(x>=clip.x && x<clip.x+clip.width && y>=clip.y && y<clip.y+clip.height);
            has_ink=true;
        }
        assert(has_ink);
    }
    float scale=stbtt_ScaleForPixelHeight(&floating_font,12);
    const char* words="Їжак ґречно\nтак";const char* end=words+strlen(words);
    const char* space=strchr(words,' ');
    int width=classic_text_line(words,space,INT_MAX,scale).width;
    ClassicLine row=classic_text_line(words,end,width+3,scale);
    assert(row.end==space && row.next==space+1);
    const char* hyphenated="Їжак-ґречно";
    const char* hyphen=strchr(hyphenated,'-')+1;
    width=classic_text_line(hyphenated,hyphen,INT_MAX,scale).width;
    assert(classic_text_line(hyphenated,hyphenated+strlen(hyphenated),width,scale).next==hyphen);
    assert(classic_text_line(words,end,INT_MAX,scale).next==strchr(words,'\n')+1);
    assert(classic_text_line(words,end,1,scale).next==words+strlen("Ї"));
    const uint32_t ordinary=render(uk,140,box,0).hash;
    const unsigned style[]={TIG_FONT_CENTERED,TIG_FONT_SHADOW,TIG_FONT_UNDERLINE,TIG_FONT_STRIKE_THROUGH,TIG_FONT_SCALE};
    for(size_t i=0;i<sizeof(style)/sizeof(*style);i++){
        tig_font_pop();tig_font_destroy(handle);font.flags=style[i];tig_font_create(&font,&handle);tig_font_push(handle);
        assert(render(uk,140,box,style[i]).hash!=ordinary);
    }
    tig_font_pop();tig_font_destroy(handle);font.flags=0;tig_font_create(&font,&handle);tig_font_push(handle);
    char many[2*300+1];
    for(size_t i=0;i<300;i++) memcpy(many+2*i,"Ж",2);
    many[600]=0;
    Receipt long_result=render(many,200,(TigRect){0,0,200,H},0);
    assert(long_result.height>12 && long_result.dirty_h==long_result.height);
    many[512]=0;
    assert(render(many,200,(TigRect){0,0,200,H},0).hash!=long_result.hash);
    char cut[]="журнал ї";
    size_t pos=modern_ui_classic_trim_offset(cut,strlen(cut));cut[pos]=0;
    assert(strcmp(cut,"журнал ")==0);
    equal(render(cut,140,box,0),render("журнал \321",140,box,0));
    buffer.bpp=screen_depth=16;
    Receipt non32=render(ru,140,box,0);
    equal(non32,byte_ru);
    buffer.bpp=screen_depth=32;
    /* Already-converted floater bytes can coincidentally form valid UTF-8. */
    tig_font_pop();tig_font_destroy(handle);font.flags=TIG_FONT_BITMAP_ONLY;
    tig_font_create(&font,&handle);tig_font_push(handle);
    const char* converted="\xc3\xa9";
    Receipt floater=render(converted,140,box,TIG_FONT_BITMAP_ONLY);
    tig_font_set_text_backend(NULL);
    equal(floater,render(converted,140,box,TIG_FONT_BITMAP_ONLY));
    classic_text_exit();
    equal(byte_ru,render(ru,140,box,0));
    free(book_font_data);
    tig_font_pop();
#endif
    tig_font_destroy(handle);
    tig_font_exit();
    return 0;
}
'''

def function(path, signature):
    text = path.read_text(encoding='utf-8')
    start = text.index(signature + '\n{')
    return text[start:text.index('\n}', start) + 2] + '\n'


# Classic started directly (ARCANUM_LEGACY_UI) or left after Modern failed: the
# real modern_ui_init, speech bubble and dialogue option code over the real
# renderer. Only the Modern start itself and the game around them are stubs.
direct_shim = shim
for old, new in (
    ('static void* SDL_LoadFile(const char* path,size_t* size){(void)path;(void)size;return NULL;}\n', ''),
    ('static const char* SDL_getenv(const char* name){(void)name;return NULL;}',
     '''static const char* encoding_name;
static const char* SDL_getenv(const char* name)
{
    return strcmp(name,"ARCANUM_GAME_ENCODING")==0 ? encoding_name : NULL;
}
static int font_loads;
static bool font_missing;
static void* SDL_LoadFile(const char* path,size_t* size)
{
    assert(strcmp(path,"modern-ui/Book.ttf")==0);
    font_loads++;
    FILE* f=font_missing?NULL:fopen(FONT_PATH,"rb");
    if(!f) return NULL;
    assert(fseek(f,0,SEEK_END)==0);long n=ftell(f);assert(n>0);assert(fseek(f,0,SEEK_SET)==0);
    void* data=malloc((size_t)n);assert(data && fread(data,1,(size_t)n,f)==(size_t)n);fclose(f);
    *size=(size_t)n;return data;
}'''),
    ('static bool settings_loaded=true;', 'static bool settings_loaded=false;'),
):
    assert direct_shim.count(old) == 1
    direct_shim = direct_shim.replace(old, new)

game = root / 'source/src/game'
screens = r'''
static bool modern_ui_start(void){return false;}
''' + function(ui / 'modern_ui.c', 'bool modern_ui_init(void)') + r'''
#define OF_TEXT 1
#define TEXT_BUBBLE_IN_USE 1
#define TB_POS_INVALID (-1)
/* strdup is not declared by every libc under -std=c17. */
static char* copy_text(const char* text)
{
    size_t size=strlen(text)+1;
    char* copy=malloc(size);
    assert(copy);
    return memcpy(copy,text,size);
}
#define STRDUP copy_text
#define TEXT_CONVERSATION_HOR_PADDING 6
#define TEXT_CONVERSATION_VERT_SPACING 3
typedef struct { unsigned flags;int64_t obj;unsigned timestamp,duration;TigVideoBuffer* video_buffer;
    TigRect rect;int pos;char* text;int type; } TextBubble;
typedef struct { int x,y; } TigMouseState;
static uint32_t screen[640*200];
static TigVideoBuffer screen_buffer={640,200,640*4,32,0,screen};
static TextBubble bubble={.video_buffer=&screen_buffer};
static TigRect tb_content_rect={0,0,200,200};
static tig_color_t tb_background_color=0xFF0000FFu;
static tig_font_handle_t tb_fonts[1];
static unsigned gamelib_ping_time,tb_text_duration;
static TextBubble* find_free_text_bubble(int64_t obj){(void)obj;return &bubble;}
static void object_flags_set(int64_t obj,unsigned flags){(void)obj;(void)flags;}
static void tb_get_rect(TextBubble* tb,TigRect* rect){*rect=tb->rect;}
static void tb_iso_window_invalidate_rect(TigRect* rect){(void)rect;}
static bool tc_editor,dword_5FF544,tc_active;
static const char* tc_options[5];
static int tc_line_height=16,tc_highlighted_idx=-1;
static TigRect tc_content_rect,tc_iso_window_rect={0,0,640,480};
static TigRect tc_intermediate_video_buffer_rect={0,0,640,100};
static TigVideoBuffer* tc_scratch_video_buffer=&screen_buffer;
static tig_font_handle_t tc_white_font,tc_yellow_font,tc_red_font;
static int tig_mouse_get_state(TigMouseState* m){(void)m;return TIG_ERR_GENERIC;}
static void tc_iso_window_invalidate_rect(TigRect* rect){(void)rect;}
''' + function(game / 'tb.c', 'void tb_add(int64_t obj, int type, const char* str)') \
    + function(game / 'tc.c', 'void tc_set_option(int index, const char* str)')

direct_probe = r'''
typedef struct { TigRect bubble;int option;uint32_t hash; } Shown;

static uint32_t digest(void)
{
    uint32_t hash=2166136261u;
    for(size_t i=0;i<sizeof(screen)/sizeof(*screen);i++) hash=(hash^screen[i])*16777619u;
    return hash;
}
/* The reported area must hold every drawn pixel and no more than its text. */
static void check_extent(TigRect area,TigRect reported,tig_color_t background)
{
    int left=INT_MAX,right=-1;
    for(int y=area.y;y<area.y+area.height;y++) for(int x=area.x;x<area.x+area.width;x++)
        if(screen[y*640+x]!=background) {left=SDL_min(left,x);right=SDL_max(right,x);}
    assert(right>=0 && reported.x<=left && reported.x+reported.width>right);
    assert(left-reported.x<=8 && reported.x+reported.width-right<=8);
}
static Shown show(const char* text)
{
    Shown shown;
    memset(screen,0,sizeof(screen));
    free(bubble.text);bubble.text=NULL;
    tb_add(1,0,text);
    check_extent(tb_content_rect,bubble.rect,tb_background_color);
    shown.bubble=bubble.rect;
    shown.hash=digest();
    memset(screen,0,sizeof(screen));
    tc_content_rect=(TigRect){320,0,0,100};
    tc_set_option(1,text);
    shown.option=tc_content_rect.width;
    assert(tc_content_rect.x==(640-shown.option)/2);
    shown.hash=shown.hash*31u+digest();
    return shown;
}
static bool same(Shown a,Shown b)
{
    return memcmp(&a.bubble,&b.bubble,sizeof(a.bubble))==0 && a.option==b.option && a.hash==b.hash;
}
static void start(const char* encoding)
{
    classic_text_exit();
    free(book_font_data);book_font_data=NULL;floating_font_source=NULL;floating_encoding_read=false;
    encoding_name=encoding;font_loads=0;
    assert(!modern_ui_init());
}
int main(void)
{
    static const char* const utf8[]={"Open the door","¿Dónde está el cañón?","Déjà vu, garçon"};
    static const char* const legacy[]={"Open the door",("\xbf" "D\xf3nde est\xe1 el ca\xf1\xf3n?"),"D\xe9j\xe0 vu, gar\xe7on"};
    static const char* const cyrillic[]={"Журнал","Їжак ґречно"};
    assert(tig_font_init(NULL)==TIG_OK);
    TigFont font={.flags=TIG_FONT_CENTERED|TIG_FONT_SHADOW,.color=0xffdddd99};
    tig_font_create(&font,&tb_fonts[0]);
    font.flags=TIG_FONT_SHADOW;
    tig_font_create(&font,&tc_white_font);
    Shown stock[3],bytes[2];
    for(int i=0;i<3;i++) stock[i]=show(legacy[i]);
    for(int i=0;i<2;i++) bytes[i]=show(cyrillic[i]);

    /* Legacy text keeps the stock result and never loads the face. */
    start("windows-1252");
    assert(font_loads==0 && text_backend==NULL);
    for(int i=0;i<3;i++) assert(same(stock[i],show(legacy[i])));

    /* UTF-8 Latin draws exactly what the legacy bytes draw. */
    start("utf-8");
    assert(font_loads==1 && text_backend==&classic_text_backend);
    for(int i=0;i<3;i++) assert(same(stock[i],show(utf8[i])));
    for(int i=0;i<2;i++) {
        Shown shown=show(cyrillic[i]);
        assert(shown.hash!=bytes[i].hash);
        assert(shown.bubble.x>0 && shown.bubble.width<tb_content_rect.width);
        assert(shown.option<320);
    }

    /* Without a usable face Classic keeps the bitmap font. */
    font_missing=true;
    start("utf-8");
    assert(font_loads==1 && text_backend==NULL && book_font_data==NULL);
    for(int i=0;i<2;i++) assert(same(bytes[i],show(cyrillic[i])));
    classic_text_exit();
    free(bubble.text);
    tig_font_destroy(tb_fonts[0]);tig_font_destroy(tc_white_font);
    tig_font_exit();
    return 0;
}
'''


def run(work, engine, baseline, direct=False):
    source = '\n'.join(l for l in engine.splitlines() if not l.startswith('#include "tig/'))
    modern = '' if baseline else color_add + '\n' + encoding + '\n' + floating + '\n' + classic
    stem = 'direct' if direct else 'baseline' if baseline else 'candidate'
    test = work / (stem + '.c')
    test.write_text('\n'.join(
        (direct_shim, header, source, modern, screens, direct_probe) if direct
        else (shim, header, source, modern, probe)), encoding='utf-8')
    exe = work / stem
    compiler = shlex.split(os.environ.get('CC', 'cc'))
    flags = shlex.split(os.environ.get('CFLAGS', ''))
    subprocess.run([*compiler, '-std=c17', *flags, '-I' + str(stb), '-I' + str(ui.parent),
                    '-DFONT_PATH="' + font.as_posix() + '"', *(['-DBASELINE'] if baseline else []),
                    str(test), str(work / 'stb.c'), '-lm', '-o', str(exe)], check=True)
    return subprocess.check_output([str(exe)], cwd=work)

with tempfile.TemporaryDirectory(prefix='arcanum-classic-text-') as name:
    work = Path(name)
    (work / 'stb.c').write_text('#define STB_TRUETYPE_IMPLEMENTATION\n#include "stb_truetype.h"\n')
    candidate = run(work, (tig / 'src/font.c').read_text(), False)
    assert len(candidate.splitlines()) == 40
    run(work, (tig / 'src/font.c').read_text(), False, direct=True)
    if opts.baseline_ref:
        baseline = subprocess.check_output(['git', 'show', opts.baseline_ref + ':source/first_party/tig/src/font.c'],
                                           cwd=root, text=True)
        assert candidate == run(work, baseline, True), 'bitmap output differs from unmodified baseline'
    print('PASS: production TIG font routing, legacy bitmap equivalence, UTF-8 Classic rendering and direct Classic start')
