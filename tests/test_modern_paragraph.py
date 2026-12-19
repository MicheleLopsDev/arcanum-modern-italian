#!/usr/bin/env python3
"""Compare the Modern text rows sent to the renderer from LF and CRLF prose."""
import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
ui = root / 'source/src/ui'
source = (ui / 'modern_ui.c').read_text(encoding='utf-8')


def function(name):
    start = re.search(r'^static .+\b' + name + r'\([^;\n]+\n\{', source, re.M).start()
    return source[start:source.index('\n}', start) + 2]


code = r'''
#include <assert.h>
#include <stdbool.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "modern_glyphs.h"
#include "stb_truetype.h"

typedef struct {float x,y,w,h;} SDL_FRect;
typedef struct {unsigned char r,g,b,a;} SDL_Color;
typedef struct {stbtt_packedchar glyphs[GLYPH_COUNT];float density;} NativeFont;
static NativeFont fonts[1];
#define SDL_max(a,b) ((a)>(b)?(a):(b))

typedef struct {char line[256];float x,y;} Paint;
static struct {Paint row[24];int count;} trace;
static void text_draw(int font,const char* text,float x,float y,SDL_Color color)
{
    (void)font;(void)color;
    assert(trace.count<24 && strlen(text)<256);
    Paint* paint=&trace.row[trace.count++];
    strcpy(paint->line,text);
    paint->x=x;
    paint->y=y;
}
'''
code += '\n' + function('text_measure') + '\n' + function('text_paragraph')
code += '\n' + re.search(r'^enum \{ OPTIONS_GAME_HELP_FOOTER.*$', source, re.M).group()
code += r"""
static int text_scale;
static float text_size(void) {return 20*text_scale/100.f;}
static const SDL_Color MUTED = {1,2,3,255};
"""
for name in ('options_game_frame_height', 'draw_autopick_help'):
    code += '\n' + function(name)
menu = function('draw_menu')
assert 'frame_h = options_game_frame_height(h, y, canvas_h);' in menu
assert 'frame((SDL_FRect){x,y,w,frame_h});' in menu
assert 'draw_autopick_help(help, ox, row, ow, y + frame_h);' in menu

code += r'''
static void compare(const char* lf,const char* crlf,float width)
{
    SDL_FRect view={17,5,width,54};
    for(int centered=0;centered<=1;centered++) {
        trace.count=0;
        int rows=text_paragraph(0,27,lf,view,0,(SDL_Color){0},centered!=0);
        for(int offset=0;offset<=rows;offset++) {
            trace.count=0;
            assert(text_paragraph(0,27,lf,view,offset,(SDL_Color){0},centered!=0)==rows);
            Paint expected[24];
            int count=trace.count;
            memcpy(expected,trace.row,(size_t)count*sizeof(*expected));

            trace.count=0;
            assert(text_paragraph(0,27,crlf,view,offset,(SDL_Color){0},centered!=0)==rows);
            assert(trace.count==count);
            for(int i=0;i<count;i++) {
                assert(!strcmp(expected[i].line,trace.row[i].line));
                assert(expected[i].x==trace.row[i].x && expected[i].y==trace.row[i].y);
            }
        }
    }
}

static void autopick_help(const char* help, float width)
{
    const float x=215, panel_top=35;
    /* All eight Game options, two AI settings, cap/rate, two save
     * settings, Companions heading, then the unlimited followers row. */
    const float row=panel_top+175+(8+4+2+1)*33+40;
    const float bottom=panel_top+options_game_frame_height(830,panel_top,900);
    assert(bottom<=900-8);
    const float back_x_end=x+OPTIONS_BACK_WIDTH;
    float help_right=x+width;

    trace.count=0;
    draw_autopick_help(help,x,row,width,bottom);
    assert(trace.count>0);
    char painted[512]="";
    for(int i=0;i<trace.count;i++) {
        const Paint* word_line=&trace.row[i];
        assert(word_line->x>back_x_end);
        assert(word_line->y>row+32 && word_line->y+text_size()<=bottom-8);
        assert(word_line->x+text_measure(0,word_line->line)<=help_right+.01f);
        assert(strlen(painted)+strlen(word_line->line)+2<sizeof(painted));
        if(i)strcat(painted," ");
        strcat(painted,word_line->line);
    }
    if(strcmp(help,painted))fprintf(stderr,"scale=%d width=%f got <%s> expected <%s>\n", text_scale,width,painted,help);
    assert(!strcmp(help,painted));
}

int main(int argc,char** argv)
{
    assert(argc==2);
    FILE* f=fopen(argv[1],"rb"); assert(f && !fseek(f,0,SEEK_END));
    long len=ftell(f);assert(len>0 && !fseek(f,0,SEEK_SET));
    unsigned char* bytes=malloc((size_t)len);assert(bytes);
    assert(fread(bytes,1,(size_t)len,f)==(size_t)len && !fclose(f));
    stbtt_fontinfo book;
    assert(stbtt_InitFont(&book,bytes,0));
    const char* ascii="  A note? Was it sealed.\n\tKeep it.\n\nDone.\n";
    const char* ascii_crlf="  A note? Was it sealed.\r\n\tKeep it.\r\n\r\nDone.\r\n";
    const char* utf8="Знайдена стара мапа ґанку?\n\n\tЁмкость пустая.\n";
    const char* utf8_crlf="Знайдена стара мапа ґанку?\r\n\r\n\tЁмкость пустая.\r\n";
    for(int scale=75;scale<=150;scale+=25) {
        float pixel_scale=stbtt_ScaleForPixelHeight(&book,20*scale/100.f);
        fonts[0].density=1;
        for(int cp=32;cp<=0x0491;cp++) {
            int index=glyph_index(cp);
            if(index<0)continue;
            int advance,bearing;
            stbtt_GetCodepointHMetrics(&book,cp,&advance,&bearing);
            fonts[0].glyphs[index].xadvance=advance*pixel_scale;
        }

        text_scale=scale;
        /* 1280x800 yields the 1010-wide panel in the 900-unit Modern canvas.
         * The two Cyrillic samples are synthetic and intentionally long. */
        const char* help[]={
            "Companions collect items from the ground. Yes is the original game’s default.",
            "Помощники внимательно осматривают пол и подбирают находки. В исходной игре этот параметр уже включён в самом начале.",
            "Помічники уважно оглядають підлогу й підбирають знахідки. У початковій грі цей параметр увімкнено від самого початку."
        };
        for(unsigned i=0;i<sizeof(help)/sizeof(*help);i++) {
            autopick_help(help[i],1010-128);
            autopick_help(help[i],850-128); /* narrower resized window */
        }

        /* At the exact width of visible ink, CR must not trigger a retry or
         * move the last word to a new line. Wide rows expose a literal CR. */
        compare(ascii,ascii_crlf,text_measure(0,"A note? Was it sealed."));
        compare(utf8,utf8_crlf,text_measure(0,"Знайдена стара мапа ґанку?"));
        compare(ascii,ascii_crlf,500);
        compare(utf8,utf8_crlf,500);
        compare(utf8,utf8_crlf,40); /* internal wrapping and scroll offsets */

        trace.count=0;
        SDL_FRect rect={0,0,500,108};
        assert(text_paragraph(0,27,ascii_crlf,rect,0,(SDL_Color){0},false)==4);
        assert(trace.count==4 && !strcmp(trace.row[0].line,"A note? Was it sealed.")
            && !strcmp(trace.row[1].line,"Keep it.") && !*trace.row[2].line
            && !strcmp(trace.row[3].line,"Done."));
        trace.count=0;
        assert(text_paragraph(0,27,"\r\n\r\n  \r\n",rect,0,(SDL_Color){0},false)==3);
        assert(trace.count==3 && !*trace.row[0].line && !*trace.row[1].line && !*trace.row[2].line);
        trace.count=0;
        assert(text_paragraph(0,27,"\rA lone\rbreak?\r",rect,0,(SDL_Color){0},false)==1);
        assert(!strcmp(trace.row[0].line,"A lone\rbreak?\r")); /* old lone-CR behavior */
    }
    free(bytes);
    puts("PASS: LF and CRLF produce identical visible text, wrap, centering and scrolling; full Autopick help fits");
    return 0;
}
'''

compiler = shlex.split(os.environ.get('CC', 'cc'))
with tempfile.TemporaryDirectory(prefix='arcanum-modern-paragraph-') as name:
    work = Path(name)
    (work / 'test.c').write_text(code, encoding='utf-8')
    (work / 'stb.c').write_text('#define STB_TRUETYPE_IMPLEMENTATION\n#include "stb_truetype.h"\n')
    common = [*compiler, '-std=c17', '-I'+str(ui), '-I'+str(root / 'source/third_party/stb')]
    subprocess.run([*common, '-w', '-c', str(work / 'stb.c'), '-o', str(work / 'stb.o')], check=True)
    subprocess.run([*common, '-Wall', '-Wextra', '-Werror', str(work / 'test.c'),
                    str(work / 'stb.o'), '-lm', '-o', str(work / 'test')], check=True)
    subprocess.run([str(work / 'test'), str(root / 'game/modern-ui/Book.ttf')], check=True)
