#!/usr/bin/env python3
"""Exercise the MES loader and the book presentation boundary on synthetic prose."""
import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / 'source/src'


def source(path):
    return (SRC / path).read_text(encoding='utf-8')


def function(text, name):
    start = re.search(r'^.*\b' + name + r'\([^\n]*\n(?:    [^\n]*\n)?\{', text, re.M).start()
    body = text.index('\n{', start)+1
    end = text.index('\n', body)
    if text[body:end].endswith('}'):
        return text[start:end]
    return text[start:text.index('\n}', body) + 2]


mes = source('game/mes.c')
written = source('ui/written_ui.c')
modern = source('ui/modern_ui.c')
panels = source('ui/modern_panels.inc')
encoding = source('ui/modern_encoding.h').replace('#include <SDL3/SDL.h>', '')
code = r'''
#include <assert.h>
#include <stdbool.h>
#include <ctype.h>
#include <stdint.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include "game/mes.h"
#define SDL_isdigit(c) isdigit((unsigned char)(c))
#define SDL_isspace(c) isspace((unsigned char)(c))
#define SDL_strcasecmp strcasecmp
#define SDL_getenv getenv
#define tig_debug_printf(...) fprintf(stderr, __VA_ARGS__)
#define tig_file_fopen fopen
#define tig_file_fclose fclose
#define tig_file_fgets fgets
#define MALLOC malloc
#define REALLOC realloc
#define SDL_max(a,b) ((a)>(b)?(a):(b))
#define SDL_arraysize(a) (sizeof(a)/sizeof((a)[0]))
typedef FILE TigFile;
typedef uint32_t Uint32;
typedef uint16_t Uint16;
typedef struct { size_t size; int num_entries, max_entries; char* data; MesFileEntry* entries; } MesFile;
static const char* current_mes_file_path;
static int mes_file_parse_line, mes_file_parse_pos, mes_file_parse_len;
static char mes_file_parse_buffer[MAX_STRING];
static size_t tig_file_filelength(TigFile* file) {
    assert(!fseek(file,0,SEEK_END));
    long length=ftell(file);
    assert(length>=0 && !fseek(file,0,SEEK_SET));
    return (size_t)length;
}
static TigFile* tig_file_fopen_repository(const char* root,const char* file) {
    (void)root; return fopen(file,"rb");
}
static void check_duplicates(MesFile* file) { (void)file; }

/* Host-independent SDL adapter, called only on valid UTF-8 test data. */
static Uint32 SDL_StepUTF8(const char** source,void* unused) {
    (void)unused;
    const unsigned char* p=(const unsigned char*)*source;
    Uint32 value=*p++;
    if (value >= 0xC0) {
        unsigned extra=value<0xE0?1:value<0xF0?2:3;
        value&=(1u<<(6-extra))-1;
        while(extra--) { assert((*p&0xC0)==0x80); value=(value<<6)|(*p++&0x3F); }
    }
    *source=(const char*)p; return value;
}
static char* SDL_UCS4ToUTF8(Uint32 value,char* output) {
    if (value<0x80) {*output++=(char)value; return output;}
    unsigned extra=value<0x800?1:value<0x10000?2:3;
    *output++=(char)((0xFFu<<(7-extra))|(value>>(6*extra)));
    while (extra) {*output++=(char)(0x80|((value>>(6*--extra))&0x3F));}
    return output;
}
'''
code += '\n#include "game/text_encoding_selection.h"\n'
code += '\n' + '\n'.join(function(mes, name) for name in (
    'consume_next_char', 'parse_field', 'parse_entry', 'mes_file_open', 'mes_file_close',
    'compare_mes_file_entry', 'copy_mes_file_entry', 'mes_load_internal',
))
code += '\n' + encoding + '\n' + function(modern, 'game_text')
code += '\n' + function(written, 'written_ui_parse')
code += r'''
enum { WRITTEN_TYPE_BOOK, WRITTEN_TYPE_NEWSPAPER, WRITTEN_TYPE_TELEGRAM,
       WRITTEN_TEXT_ALIGNMENT_CENTER, TEN=10 };
static int written_ui_type=WRITTEN_TYPE_BOOK;
static int written_ui_num=1,written_ui_mes_file;
static char written_ui_text[1];
static int modern_newspaper_fillers[1];
static struct { int message_num,alignment; } written_ui_telegram_elements[1];
static MesFile* active_book;
static int modern_written_paragraph_count(void) { return active_book->num_entries; }
bool mes_search(int handle,MesFileEntry* entry) {
    (void)handle;
    for(int i=0;i<active_book->num_entries;i++) {
        if(active_book->entries[i].num==entry->num) {
            *entry=active_book->entries[i];
            return true;
        }
    }
    return false;
}
typedef struct {float x,y,w,h;} SDL_FRect;
typedef struct {unsigned char r,g,b,a;} SDL_Color;
static struct {struct {float xadvance;} glyphs[1];float density;} fonts[]={{ {{1}},1 },{ {{1}},1 }};
static const char* last_marker;
static int marker_draws,left_rows,right_rows;
static int codepoint(const char** str) { return (int)SDL_StepUTF8(str,NULL); }
static int glyph_index(int c) { (void)c; return 0; }
static float text_measure(int font,const char* text) { (void)font; return (float)strlen(text); }
static void text_draw(int font,const char* text,float x,float y,SDL_Color color) {
    (void)font; (void)x; (void)y; (void)color;
    if (last_marker && strstr(text,last_marker)) marker_draws++;
    if (x<100) left_rows++; else right_rows++;

}
'''
code += '\n' + function(modern, 'text_paragraph')
code += '\n' + function(written, 'modern_written_book_paragraph')
code += '\n' + function(written, 'written_ui_parse_classic_page') + '\n'

code += r'''
typedef struct {int cap,rate;} ProgressionRules;
static int text_scale,button_scale;
static bool follow_camera,skip_map_generation,settings_loaded;
static char configured_encoding[GAME_TEXT_ENCODING_NAME_CAPACITY];
static const char* encoding_source;
static void modern_progression_set_rules(ProgressionRules rules,bool save) {(void)rules;(void)save;}

static const SDL_Color INK={0,0,0,255};
static int written_scroll,written_step,written_max;
static float canvas_w=280,canvas_h=200;
static void* paper_texture;
static float text_line_height(void) {return 1;}
static void written_book_picture(const char* text,SDL_FRect p,int skip,int font) {
    (void)text;(void)p;(void)skip;(void)font;assert(false);
}
static void fill(SDL_FRect r,SDL_Color c) {(void)r;(void)c;}
static void frame(SDL_FRect r) {(void)r;}
static void material(void* t,SDL_FRect r) {(void)t;(void)r;}
static void centered(int f,const char* t,float x,float y,SDL_Color c) {
    (void)f;(void)t;(void)x;(void)y;(void)c;
}
static void menu_button(SDL_FRect r,int action,const char* label,bool enabled) {
    (void)r;(void)action;(void)label;(void)enabled;
}
static const char* menu_text(int n) {(void)n;return "Close";}
'''
code += '\n' + '\n'.join(function(modern, name) for name in (
    'load_settings', 'menu_paragraph_aligned', 'menu_paragraph',
))
code += '\n' + '\n'.join(function(panels, name) for name in (
    'written_document_page', 'written_book_page', 'draw_written_book',
))

code += r'''
int main(int argc,char** argv) {
    assert(argc==8);
    current_mes_file_path=argv[2];
    MesFile file={0};
    mes_load_internal(&file,NULL,argv[1]);
    assert(file.num_entries==2 && file.entries[0].num==1 && file.entries[1].num==2);
    assert(!strcmp(file.entries[1].str,"Next entry"));
    size_t expected=(size_t)strtoul(argv[3],NULL,10);
    if (strlen(file.entries[0].str)!=expected) {
        fprintf(stderr,"visible extent %zu, expected %zu\n",strlen(file.entries[0].str),expected);
        return 2;
    }
    puts(file.entries[0].str);
    // The MES above is loaded before UI settings, as in production startup.
    assert(!settings_loaded);
    load_settings();
    assert(settings_loaded);
    assert(game_encoding==(!strcmp(argv[6],"utf8") ? GAME_TEXT_UTF8 : GAME_TEXT_CP1252));
    assert(!strcmp(encoding_source,argv[7]));
    if (!strcmp(argv[4],"display")) {
        int font,centered;
        char* text;
        char legacy[MES_LEGACY_BOOK_CAPACITY];
        active_book=&file;
        bool modern_centered;
        const char* modern_text=modern_written_book_paragraph(0,&modern_centered,&font);
        assert(modern_text==file.entries[0].str+5 && font==481 && !modern_centered);
        const char* converted=game_text(modern_text);
        assert(!strcmp(converted,modern_text));
        last_marker=argv[5];
        draw_written_book();
        int max=written_max;
        assert(written_step==10 && max>0 && max%written_step==0);
        assert(left_rows>0 && right_rows>0 && marker_draws==0);
        int marker_spread=-1;
        for(int spread=written_step;spread<=max;spread+=written_step) {
            marker_draws=left_rows=right_rows=0;
            written_scroll=spread+1;  // production normalizes to a spread boundary
            draw_written_book();
            assert(written_scroll==spread && written_max==max && written_step==10);
            if(marker_draws) {
                assert(marker_draws==1 && marker_spread==-1);
                marker_spread=spread;
            }
        }
        assert(marker_spread>0);
        written_scroll=max+100;
        draw_written_book();
        assert(written_scroll==max);
        if (expected>=MES_LEGACY_BOOK_CAPACITY) {
            written_ui_parse_classic_page(file.entries[0].str,&font,&centered,&text,legacy);
            assert(strlen(text)==MES_LEGACY_BOOK_CAPACITY-1-5);
            assert(!strcmp(text,legacy+5));
        }
    }
    (void)written_ui_type;
    char round_trip[4];
    to_game("x",round_trip,sizeof(round_trip));
    assert(!strcmp(round_trip,"x"));
    free(file.entries); free(file.data);
}
'''

def prose(size, suffix=b''):
    phrase='Тиха ніч, ясне небо. '.encode()
    blocks,remainder=divmod(size-5-len(suffix),len(phrase))
    return b'481l '+phrase*blocks+b'x'*remainder+suffix


with tempfile.TemporaryDirectory(prefix='arcanum-utf8-gamebook-') as tmp:
    path=Path(tmp)
    (path/'test.c').write_text(code, encoding='utf-8')
    exe=path/'test'
    subprocess.run([*shlex.split(os.environ.get('CC','cc')), '-std=c17', '-Wall', '-Wextra',
                    '-Werror', '-I'+str(SRC), str(path/'test.c'), '-o', str(exe), '-lm'],check=True)

    (path/'modern-ui').mkdir()
    settings_file=path/'modern-ui/settings.ini'

    def verify(data, expected, encoding='utf-8', *, ini=None, resolved='utf8',
               source='environment', book=True, warning=None, display=False):
        if ini is None:
            settings_file.unlink(missing_ok=True)
        else:
            settings_file.write_text(ini,encoding='utf-8')
        fixture=path/'prose.mes'
        fixture.write_bytes(b'{1}{'+data+b'}\n{2}{Next entry}')
        env=os.environ.copy()
        env.pop('ARCANUM_GAME_ENCODING',None)
        if encoding is not None:
            env['ARCANUM_GAME_ENCODING']=encoding
        completed=subprocess.run([exe, fixture, r'mes\gamebook.mes' if book else r'mes\inventory.mes',
                                  str(len(expected)), 'display' if display else 'raw', 'LASTMARKER',
                                  resolved, source], cwd=path, env=env, capture_output=True)
        assert completed.returncode==0, completed.stderr.decode()
        assert completed.stdout==expected+b'\n'
        if warning:
            assert warning in completed.stderr.decode()
        else:
            assert not completed.stderr

    long=prose(4388,b' LASTMARKER')
    verify(long,long,display=True)
    verify(long,long,'UTF8',display=True)
    utf8_ini='TextScale=125\nGameEncoding=windows-1252\n GameEncoding = UTF-8\nGameEncoding=   \n'
    verify(long,long,None,ini=utf8_ini,source='settings',display=True)
    verify(long,long,'',ini=utf8_ini,source='settings',display=True)
    verify(long,long,'utf-8',ini='GameEncoding=windows-1252\n',display=True)
    for conflict in ('windows-1252','unrecognized-encoding'):
        verify(long,long[:4095],conflict,ini=utf8_ini,resolved='legacy',
               source='environment' if conflict=='windows-1252' else 'invalid-fallback',
               warning='String too long')
    for size in (4094,4095,4096,8190,8191):
        wanted=prose(size,b' LASTMARKER')
        verify(wanted,wanted,display=True)
    aligned=prose(8191)
    verify(aligned+b'x',aligned,warning='UTF-8 book paragraph exceeds 8191 bytes')
    for glyph in ('ї','€','𐐷'):
        aligned=prose(8190)
        verify(aligned+glyph.encode()+b' tail',aligned,warning='UTF-8 book paragraph exceeds 8191 bytes')
    legacy=(b'481l '+b'Version fran\xe7aise. '*220)[:4200]
    for selected,reason in ((None,'default'),('','default'),('windows-1252','environment'),
                            ('invalid-encoding','invalid-fallback')):
        verify(legacy,legacy[:4095],selected,resolved='legacy',source=reason,warning='String too long')
    verify(legacy,legacy[:4095],None,ini='GameEncoding=cp1252\n',resolved='legacy',
           source='settings',warning='String too long')
    regular=prose(1999)
    verify(regular+b' additional prose',regular,None,ini=utf8_ini,source='settings',
           book=False,warning='String too long')
    print('PASS: valid long UTF-8 gamebook text, modern readback and scrolling, Classic limit, oversized diagnostics and ordinary MES control')
