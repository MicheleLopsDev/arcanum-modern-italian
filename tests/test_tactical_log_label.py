#!/usr/bin/env python3
"""The English compact log label fits the real font; locale, journal and action stay intact."""
from pathlib import Path
import os
import shlex
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
ui = root / 'source/src/ui'


def function(source, signature):
    start = source.index(signature)
    return source[start:source.index('\n}', start) + 2]


combat = (ui / 'modern_combat.inc').read_text()
modern = (ui / 'modern_ui.c').read_text()
bar = (ui / 'modern_bottom_bar.inc').read_text()
text = (ui / 'modern_button_text.inc').read_text()
assert 'tactical_button(log,1106,tactical_log_button_text(),tactical_log_open,true);' in combat
assert 'if(action==1106){tactical_log_open=!tactical_log_open;return true;}' in combat
assert 'game_text(modern_intgame_text(1004))' in modern  # full Modern journal caption
assert 'dword_64C674 = 1004;' in (ui / 'intgame.c').read_text()  # Classic still uses MES
assert 'fonts[BUTTON_FONT].size!=20*button_scale/100.0f' in modern
log_width = next(line.strip().split(',log_width=')[1][:-1] for line in combat.splitlines() if ',log_width=' in line)
box_inset = next(line.split('r.w-')[1].split(',')[0] for line in combat.splitlines() if 'button_label(BUTTON_FONT,label' in line)
box_vert = next(line.split('r.h-')[1].split('}')[0] for line in combat.splitlines() if 'button_label(BUTTON_FONT,label' in line)
height = next(line.strip().split('control_height=')[1].split(',')[0] for line in combat.splitlines() if 'control_height=' in line)

code = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#define STB_TRUETYPE_IMPLEMENTATION
#include "stb_truetype.h"
#include "modern_glyphs.h"
typedef uint32_t Uint32;
typedef struct {float x,y,w,h;} SDL_FRect;
typedef struct {int unused;} SDL_Texture;
typedef struct {stbtt_packedchar glyphs[GLYPH_COUNT];SDL_Texture* texture;float size,density;} NativeFont;
static NativeFont fonts[1];
static float canvas_w,canvas_h,density;
static SDL_Texture atlas;
static SDL_Texture* rgba_texture(int w,int h,Uint32* pixels)
{assert(w>0 && h>0 && pixels);return &atlas;}
static void SDL_DestroyTexture(SDL_Texture* texture) {(void)texture;}
static size_t SDL_strlcpy(char* dst,const char* src,size_t size)
{size_t n=strlen(src);if(size){size_t copy=n<size-1?n:size-1;memcpy(dst,src,copy);dst[copy]=0;}return n;}
static size_t SDL_strlcat(char* dst,const char* src,size_t size)
{size_t n=strlen(dst);return n+SDL_strlcpy(dst+n,src,size-n);}
static const char *language,*level,*caption;
static const char* SDL_getenv(const char* key)
{assert(!strcmp(key,"ARCANUM_UI_LANGUAGE"));return language;}
static const char* modern_intgame_text(int number)
{if(number==0)return level;assert(number==1004);return caption;}
static const char* game_text(const char* value) {return value;}
''' + '\n'.join(line for line in bar.splitlines() if line.startswith('#define BOTTOM_BAR_')) + '\n' + '\n'.join((
    function(modern, 'static bool make_font('),
    function(bar, 'static SDL_FRect bottom_bar_rect('),
    function(bar, 'static SDL_FRect bottom_bar_message_rect('),
    text[text.index('typedef struct ButtonTextLayout'):text.index('static bool button_label(')],
    function(combat, 'static const char* tactical_log_button_text('),
)) + f'''
static float ink_width(void)
{{
    SDL_FRect content=bottom_bar_message_rect();
    float gap=6;
    return {log_width}-{box_inset};
}}
#define INK_HEIGHT ({height}-{box_vert})
''' + r'''
static void expect(const char* locale,const char* level_text,const char* full,const char* wanted)
{
    language=locale;level=level_text;caption=full;
    assert(!strcmp(tactical_log_button_text(),wanted));
    assert(modern_intgame_text(1004)==full);
}
int main(int argc,char** argv)
{
    assert(argc==2);
    FILE* file=fopen(argv[1],"rb");assert(file);
    assert(!fseek(file,0,SEEK_END));long bytes=ftell(file);assert(bytes>0);rewind(file);
    unsigned char* font=malloc((size_t)bytes);assert(font);
    assert(fread(font,1,(size_t)bytes,file)==(size_t)bytes);fclose(file);
    expect(NULL,"Level","Log Book","Log");
    expect("off","Level","Log Book","Log");
    expect("en","Level","Log Book","Log");
    expect("off","Niveau","Journal","Journal");
    expect("off","Niveau","Log Book","Log Book");
    expect(NULL,"Nivel","Log Book","Log Book");
    expect("es","Nivel","Diario","Diario");
    expect("ru","Level","Log Book","Log Book");
    expect("uk","Level","Log Book","Log Book");
    expect("ru","Уровень","Журнал","Журнал");
    expect("uk","Рівень","Щоденник","Щоденник");
    expect("zz","Level","My notes","My notes");
    expect(NULL,"Level","Log Book","Log");
    const int screens[][2]={{1280,800},{960,720},{3440,1440}};
    for(size_t i=0;i<sizeof(screens)/sizeof(screens[0]);i++) {
        density=(float)screens[i][1]/900;canvas_w=screens[i][0]/density;canvas_h=screens[i][1]/density;
        for(int scale=75;scale<=150;scale+=25) {
            assert(make_font(&fonts[0],font,20*scale/100.0f));
            ButtonTextLayout label=button_text_layout(0,tactical_log_button_text(),ink_width(),INK_HEIGHT);
            assert(label.count==1 && !label.shortened && !strcmp(label.lines[0],"Log"));
            assert(label.ink[0].w<=ink_width() && label.height<=INK_HEIGHT);
        }
    }
    free(font);
    puts("PASS: real Book.ttf tactical Log fits at 75–150%; other locales and full caption preserved");
}
'''

with tempfile.TemporaryDirectory(prefix='arcanum-tactical-log-') as folder:
    path = Path(folder)
    (path / 'test.c').write_text(code)
    subprocess.run([*shlex.split(os.environ.get('CC', 'cc')), '-std=c17', '-Wall', '-Wextra', '-Werror',
                    '-I', str(root / 'source/third_party/stb'), '-I', str(ui),
                    str(path / 'test.c'), '-lm', '-o', str(path / 'test')], check=True)
    subprocess.run([str(path / 'test'), str(root / 'game/modern-ui/Book.ttf')], check=True)
