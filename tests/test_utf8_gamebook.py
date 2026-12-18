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
    return text[start:text.index('\n}', start) + 2]


mes = source('game/mes.c')
written = source('ui/written_ui.c')
modern = source('ui/modern_ui.c')
encoding = source('ui/modern_encoding.h').replace('#include <SDL3/SDL.h>', '')
code = r'''
#include <assert.h>
#include <stdbool.h>
#include <ctype.h>
#include <stdint.h>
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
typedef struct {int unused;} SDL_Color;
static struct {struct {float xadvance;} glyphs[1];float density;} fonts[]={{ {{1}},1 }};
static const char* last_marker;
static bool marker_drawn;
static int codepoint(const char** str) { return (int)SDL_StepUTF8(str,NULL); }
static int glyph_index(int c) { (void)c; return 0; }
static float text_measure(int font,const char* text) { (void)font; return (float)strlen(text); }
static void text_draw(int font,const char* text,float x,float y,SDL_Color color) {
    (void)font; (void)x; (void)y; (void)color;
    if (strstr(text,last_marker)) marker_drawn=true;
}
'''
code += '\n' + function(modern, 'text_paragraph')
code += '\n' + function(written, 'modern_written_book_paragraph')
code += '\n' + function(written, 'written_ui_parse_classic_page') + '\n'
code += r'''
int main(int argc,char** argv) {
    assert(argc==6);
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
    if (!strcmp(argv[4],"display")) {
        int font,centered;
        char* text;
        char legacy[MES_LEGACY_BOOK_CAPACITY];
        active_book=&file;
        bool modern_centered;
        const char* modern_text=modern_written_book_paragraph(0,&modern_centered,&font);
        assert(modern_text==file.entries[0].str+5 && font==481 && !modern_centered);
        const char* env=getenv("ARCANUM_GAME_ENCODING");
        game_encoding=parse_game_encoding(env?env:"");
        assert(game_encoding==GAME_TEXT_UTF8);
        const char* converted=game_text(modern_text);
        assert(!strcmp(converted,modern_text));
        last_marker=argv[5];
        SDL_FRect page={0,0,100,0};
        int total=text_paragraph(0,1,converted,page,0,(SDL_Color){0},false);
        int row=0;
        page.h=6;
        while(row<total) {
            assert(text_paragraph(0,1,converted,page,row,(SDL_Color){0},false)==total);
            row+=6;
        }
        assert(marker_drawn);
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
                    '-Werror', '-I'+str(SRC), str(path/'test.c'), '-o', str(exe)],check=True)

    def verify(data, expected, encoding='utf-8', *, book=True, warning=None, display=False):
        fixture=path/'prose.mes'
        fixture.write_bytes(b'{1}{'+data+b'}\n{2}{Next entry}')
        env=os.environ.copy()
        env.pop('ARCANUM_GAME_ENCODING',None)
        if encoding is not None:
            env['ARCANUM_GAME_ENCODING']=encoding
        completed=subprocess.run([exe, fixture, r'mes\gamebook.mes' if book else r'mes\inventory.mes',
                                  str(len(expected)), 'display' if display else 'raw', 'LASTMARKER'],
                                  env=env, capture_output=True)
        assert completed.returncode==0, completed.stderr.decode()
        assert completed.stdout==expected+b'\n'
        if warning:
            assert warning in completed.stderr.decode()
        else:
            assert not completed.stderr

    long=prose(4388,b' LASTMARKER')
    verify(long,long,display=True)
    verify(long,long,'UTF8',display=True)
    for size in (4094,4095,4096,8190,8191):
        wanted=prose(size,b' LASTMARKER')
        verify(wanted,wanted,display=True)
    aligned=prose(8191)
    verify(aligned+b'x',aligned,warning='UTF-8 book paragraph exceeds 8191 bytes')
    for glyph in ('ї','€','𐐷'):
        aligned=prose(8190)
        verify(aligned+glyph.encode()+b' tail',aligned,warning='UTF-8 book paragraph exceeds 8191 bytes')
    legacy=(b'481l '+b'Version fran\xe7aise. '*220)[:4200]
    for encoding in (None,'windows-1252','invalid-encoding'):
        verify(legacy,legacy[:4095],encoding,warning='String too long')
    regular=prose(1999)
    verify(regular+b' additional prose',regular,book=False,warning='String too long')
    print('PASS: valid long UTF-8 gamebook text, modern readback and scrolling, Classic limit, oversized diagnostics and ordinary MES control')
