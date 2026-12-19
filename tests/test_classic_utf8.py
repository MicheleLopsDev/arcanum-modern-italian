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

def run(work, engine, baseline):
    source = '\n'.join(l for l in engine.splitlines() if not l.startswith('#include "tig/'))
    modern = '' if baseline else color_add + '\n' + encoding + '\n' + floating + '\n' + classic
    stem = 'baseline' if baseline else 'candidate'
    test = work / (stem + '.c')
    test.write_text('\n'.join((shim, header, source, modern, probe)), encoding='utf-8')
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
    if opts.baseline_ref:
        baseline = subprocess.check_output(['git', 'show', opts.baseline_ref + ':source/first_party/tig/src/font.c'],
                                           cwd=root, text=True)
        assert candidate == run(work, baseline, True), 'bitmap output differs from unmodified baseline'
    print('PASS: production TIG font routing, legacy bitmap equivalence and UTF-8 Classic rendering')
