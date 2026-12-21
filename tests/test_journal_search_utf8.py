#!/usr/bin/env python3
"""Search the Modern journal for accented Latin and Cyrillic synthetic text."""
import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile
import unicodedata

root = Path(__file__).resolve().parents[1]
ui = root / 'source/src/ui'
source = (ui / 'modern_ui.c').read_text(encoding='utf-8')
encoding = (ui / 'modern_encoding.h').read_text(encoding='utf-8').replace('#include <SDL3/SDL.h>', '')


def function(name):
    match = re.search(r'^static .+\b' + name + r'\([^;\n]+\n\{', source, re.M)
    return source[match.start():source.index('\n}', match.start()) + 2]


def between(start, end):
    first = source.index(start)
    return source[first:source.index(end, first) + len(end)]


def quoted(text):
    return '"' + ''.join('\\%03o' % byte for byte in text.encode('utf-8')) + '"'


def nfd(text):
    return unicodedata.normalize('NFD', text)


# Every composed letter of the journal font that has a canonical decomposition.
pairs = [chr(c) for c in [*range(0xC0, 0x180), *range(0x400, 0x460)]
         if unicodedata.normalize('NFD', chr(c)) != chr(c)]

ENTRY_ES = 'El niño soñó con un camión en la ciudad.'
ENTRY_FR = 'Une forêt brûlée près du château, ça et là.'
ENTRY_RU = 'Ёлка стоит у твоей двери. Йод и съезд № 7.'
ENTRY_UK = 'Її ґанок біля річки, Європа і їжак.'
ENTRY_ASCII = 'Who keeps the 3 keys? Ask at the mill - today.'

# (entry, query, matches)
cases = [
    # Existing behavior: ASCII, case, Latin accents ignored, punctuation variants.
    (ENTRY_ASCII, 'KEYS? ask', True), (ENTRY_ASCII, 'mill – today', True),
    (ENTRY_ASCII, 'mills', False), (ENTRY_ASCII, '', True),
    ('The miller’s “key”', 'miller\'s "KEY"', True),
    (ENTRY_FR, 'foret brulee', True), (ENTRY_FR, 'FORÊT BRÛLÉE', True),
    (ENTRY_FR, 'ÇA ET LÀ', True), (ENTRY_FR, 'forât', False),
    (ENTRY_ES, 'camion', True), (ENTRY_ES, 'CAMIÓN', True),
    (ENTRY_ES, 'NIÑO SOÑÓ', True),
    # Distinct letters stay distinct; no folding is added.
    (ENTRY_ES, 'nino', False), (ENTRY_RU, 'елка', False), (ENTRY_RU, 'иод', False),
    (ENTRY_UK, 'іі', False), (ENTRY_UK, 'ганок', False), (ENTRY_UK, 'европа', False),
    # Cyrillic case in both directions.
    (ENTRY_RU, 'ёЛКА СТОИТ', True), (ENTRY_RU, 'ТВОЕЙ ДВЕРИ', True),
    (ENTRY_RU, 'йОД И СЪЕЗД', True), (ENTRY_UK, 'її ҐАНОК', True),
    (ENTRY_UK, 'РІЧКИ, єВРОПА І ЇЖАК', True),
    # A letter is not a question mark, and a question mark is not a letter.
    (ENTRY_ASCII, 'ñ', False), (ENTRY_ASCII, 'Ñ', False), (ENTRY_ASCII, '¿', False),
    (ENTRY_ES, '?', False), (ENTRY_ES, 'ni?o', False), (ENTRY_ASCII, '№', False),
    (ENTRY_RU, '№ 7', True), ('¿Dónde? ¡Aquí!', '¡aquí', True), ('¿Dónde? ¡Aquí!', '!aquí', False),
    # Decomposed base letters keep the distinction their composed form has.
    (ENTRY_ES, nfd('nino'), False), (ENTRY_ES, nfd('ñino'), False),
    (nfd(ENTRY_RU), 'елка', False), (nfd(ENTRY_RU), 'иод', False),
]
# Canonically equivalent text finds the same entries in either direction.
for text, query in ((ENTRY_ES, 'NIÑO soñó'), (ENTRY_ES, 'camión'), (ENTRY_FR, 'Forêt BRÛLÉE près'),
                    (ENTRY_FR, 'château, ça'), (ENTRY_RU, 'ёлка'), (ENTRY_RU, 'ТВОЕЙ'),
                    (ENTRY_RU, 'йод'), (ENTRY_UK, 'Її'), (ENTRY_UK, 'ЇЖАК')):
    cases += [(text, nfd(query), True), (nfd(text), query, True), (nfd(text), nfd(query), True)]

code = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include "modern_glyphs.h"
#define SDL_strcasecmp strcasecmp
#define SDL_arraysize(a) (sizeof(a)/sizeof((a)[0]))
typedef uint16_t Uint16;
typedef uint32_t Uint32;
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
static char* SDL_UCS4ToUTF8(Uint32 value,char* out)
{
    if(value<0x80) {*out++=(char)value;return out;}
    unsigned extra=value<0x800?1:value<0x10000?2:3;
    *out++=(char)((0xFFu<<(7-extra))|(value>>(6*extra)));
    while(extra) *out++=(char)(0x80|((value>>(6*--extra))&0x3F));
    return out;
}
static int SDL_strlcpy(char* dst,const char* src,size_t size) {return snprintf(dst,size,"%s",src);}
static size_t SDL_strlcat(char* dst,const char* src,size_t size)
{size_t n=strlen(dst);assert(n<size);return n+(size_t)snprintf(dst+n,size-n,"%s",src);}
''' + encoding + r'''
typedef struct {char text[512]; int style; bool heading,entry_start; int entry;} BookLine;
typedef struct {int type; struct {const char* text;} text;} SDL_Event;
enum {SDL_EVENT_TEXT_INPUT=1, QUEST_STATE_ACCEPTED=1, QUEST_STATE_ACHIEVED, QUEST_STATE_COMPLETED,
    QUEST_STATE_BOTCHED, QUEST_STATE_OTHER_COMPLETED, QUEST_STATE_MENTIONED, QUEST_STATE_UNKNOWN};
static BookLine* lines;
static size_t line_count, line_capacity;
static int chapter, quest_filter, spread, lines_per_page=20, spread_count, entry_count, matched_count;
static bool dirty, searching=true, journal_favorites;
static int current_entry=-1, journal_jump=-1;
static const char* entry;
''' + between('static char search[', ';') + r'''
static const char* tr(const char* fr,const char* en) {(void)fr;return en;}
static void notebook_sync(void) {}
static void modern_companions_refresh(void) {}
static int modern_companions_count(void) {return 1;}
static int modern_logbook_select(int tab) {(void)tab;return 1;}
static int modern_logbook_entry(int i,char* s,size_t n) {(void)i;SDL_strlcpy(s,entry,n);return 1;}
static int modern_logbook_id(int i) {(void)i;return 90001;}
static int journal_mark_index(int tab,int id) {(void)tab;(void)id;return -1;}
static int player_get_local_pc_obj(void) {return 0;}
static bool background_profile_read(int pc,char* name,size_t n,char* text,size_t s)
{(void)pc;(void)name;(void)n;(void)text;(void)s;return false;}
static int quest_state_get(int pc,int id) {(void)pc;(void)id;return QUEST_STATE_ACCEPTED;}
static void companion_journal_entry(int i,char* s,size_t n) {(void)i;SDL_strlcpy(s,entry,n);}
''' + function('add_line') + r'''
static void wrap_text(const char* text,int style,bool is_entry) {(void)is_entry;add_line(text,style,false);}
'''
for name in ('quest_filter_matches', 'fold', 'rebuild_book'):
    code += '\n' + function(name)
code += r'''
static bool type_text(SDL_Event* event)
{
    ''' + between('if(event->type==SDL_EVENT_TEXT_INPUT && searching) {', '\n    }') + r'''
    return false;
}
static void backspace(void)
{
''' + between('size_t n=strlen(search);', 'spread=0;}') + r'''
}
static int failures;
static void expect(bool ok,const char* what,const char* text,const char* query)
{
    if(!ok) {failures++;fprintf(stderr,"FAIL %s: query <%s> entry <%s>\n",what,query,text);}
}
/* Type through the SDL event branch, then filter with the production rebuild. */
static bool found(int tab,const char* text,const char* query)
{
    SDL_Event event={SDL_EVENT_TEXT_INPUT,{query}};
    chapter=tab;entry=text;search[0]=0;
    assert(type_text(&event) && dirty && !strcmp(search,query));
    rebuild_book();
    assert(!dirty && line_count);
    return matched_count==1;
}
typedef struct {const char* text; const char* query; bool match;} Case;
static const Case cases[]={
''' + ',\n'.join('{%s,%s,%d}' % (quoted(t), quoted(q), m) for t, q, m in cases) + r'''
};
static const char* pairs[][2]={
''' + ',\n'.join('{%s,%s}' % (quoted(p), quoted(nfd(p))) for p in pairs) + r'''
};
static void legacy(GameTextEncoding source_encoding,const char* text,const char* query)
{
    char raw[256];
    game_encoding=source_encoding;to_game(text,raw,sizeof(raw));
    expect(found(0,raw,query),"legacy encoding",text,query);
}
int main(void)
{
    game_encoding=GAME_TEXT_UTF8;
    for(size_t i=0;i<SDL_arraysize(cases);i++) for(int tab=0;tab<=7;tab+=7)
        expect(found(tab,cases[i].text,cases[i].query)==cases[i].match,
            cases[i].match?"missed":"false match",cases[i].text,cases[i].query);
    for(size_t i=0;i<SDL_arraysize(pairs);i++) {
        char composed[64],decomposed[64];
        fold(pairs[i][0],composed,sizeof(composed));fold(pairs[i][1],decomposed,sizeof(decomposed));
        expect(!strcmp(composed,decomposed),"canonical pair",pairs[i][0],pairs[i][1]);
    }
    /* A mark without a composed form is neither dropped nor merged. */
    expect(!found(0,"q\314\201","q\314\200x"),"unpaired mark","q+0301","q+0300 x");
    expect(!found(0,"\303\251t\303\251","\303\251\314\201t"),"second mark","ete","e+0301+0301 t");

    /* A full buffer never leaves half a letter behind. */
    for(size_t size=1;size<12;size++) {
        char out[12];memset(out,'x',sizeof(out));
        fold("a\303\261\321\221\342\204\226b",out,size);
        assert(strlen(out)<size);
        for(const char* p=out;*p;)SDL_StepUTF8(&p,NULL);
    }
    /* Typing past the limit is refused whole; backspace removes whole letters. */
    SDL_Event letter={SDL_EVENT_TEXT_INPUT,{"\321\221"}};
    search[0]=0;for(int i=0;i<200;i++)type_text(&letter);
    assert(strlen(search)==sizeof(search)-2);
    size_t length=strlen(search);backspace();assert(strlen(search)==length-2);

    legacy(GAME_TEXT_CP1252,"El niño soñó",''' + quoted(nfd('NIÑO SOÑÓ')) + r''');
    legacy(GAME_TEXT_CP1251,"Ёлка, їжак",''' + quoted(nfd('ЇЖАК')) + r''');
    legacy(GAME_TEXT_CP1250,"Łódź",''' + quoted(nfd('ŁÓDŹ')) + r''');
    free(lines);
    if(failures) {fprintf(stderr,"%d failure(s)\n",failures);return 1;}
    printf("PASS: Modern journal search, %zu cases in entry and companion tabs, %zu canonical pairs, legacy encodings\n",
        SDL_arraysize(cases),SDL_arraysize(pairs));
    return 0;
}
'''

compiler = shlex.split(os.environ.get('CC', 'cc'))
with tempfile.TemporaryDirectory(prefix='arcanum-journal-search-') as name:
    work = Path(name)
    (work / 'test.c').write_text(code, encoding='utf-8')
    subprocess.run([*compiler, '-std=gnu17', '-Wall', '-Wextra', '-Werror', '-Wno-unused-function',
                    '-I' + str(ui), '-I' + str(root / 'source/src'), str(work / 'test.c'),
                    '-o', str(work / 'test')], check=True)
    subprocess.run([str(work / 'test')], check=True)
