#!/usr/bin/env python3
"""Exercise Modern journal geometry, rebuilding and drawing with synthetic text."""
import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile

from ui_utf8_fixture import SDL_UTF8_STUBS, append_utf8_source

root = Path(__file__).resolve().parents[1]
ui = root / 'source/src/ui'
source = (ui / 'modern_ui.c').read_text(encoding='utf-8')


def function(name):
    match = re.search(r'^static .+\b' + name + r'\([^;\n]+\n\{', source, re.M)
    return source[match.start():source.index('\n}', match.start()) + 2]


code = r'''
#include <assert.h>
#include <math.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "modern_glyphs.h"
#include "stb_truetype.h"
''' + SDL_UTF8_STUBS + r'''

typedef uint8_t Uint8;
typedef uint64_t Uint64;
typedef struct {float x,y,w,h;} SDL_FRect;
typedef struct {Uint8 r,g,b,a;} SDL_Color;
typedef struct {SDL_FRect rect; int action; bool enabled;} Button;
typedef struct {int chapter,id;} JournalMark;
typedef struct {char text[512]; int style; bool heading,entry_start; int entry;} BookLine;
typedef struct {int texture;} SDL_Texture;
typedef struct {
    stbtt_packedchar glyphs[GLYPH_COUNT];
    float size, density;
    SDL_Texture* texture;
} NativeFont;
enum { BUTTON_FONT=5, MENU_BUTTON_FONT=6, FONT_COUNT=7 };
static NativeFont fonts[FONT_COUNT];
static void* renderer;
static SDL_Texture texture;
static SDL_Texture* paper_texture;
static Uint8* book_font_data;
static const SDL_Color GOLD={0}, INK={.r=1}, MUTED={0}, UI_RED_BORDER={0};
static const int chapter_art[7]={0};
static Button buttons[128];
static BookLine* lines;
static size_t line_count, line_capacity;
static int chapter, quest_filter, spread, lines_per_page, spread_count;
static int entry_count, matched_count, button_count, journal_target_count;
static bool dirty, searching, journal_favorites;
static JournalMark journal_targets[64];
static int tracked_quest=-1, current_entry=-1, journal_jump=-1;
static int output_width, output_height, text_scale, button_scale=100;
static int width, height;
static float mouse_x, mouse_y, density, canvas_w, canvas_h, text_width;
static SDL_FRect panel,book,pages_seen[2];
static int pages_count;
static char search[256];
static bool french;
static const char* empty_override;
static const char* entry;
static float text_size(void) {return 20*text_scale/100.0f;}
static float text_line_height(void) {return 27*text_scale/100.0f;}
static int SDL_strlcpy(char* dst,const char* src,size_t size)
{return snprintf(dst,size,"%s",src);}
static Uint64 SDL_GetTicks(void) {return 0;}
static void SDL_GetCurrentRenderOutputSize(void* r,int* w,int* h)
{(void)r;*w=width;*h=height;}
static SDL_Texture* rgba_texture(int w,int h,const Uint32* pixels)
{assert(w>0 && h>0 && pixels);return &texture;}
static void SDL_DestroyTexture(SDL_Texture* tex){(void)tex;}
static void SDL_SetTextureColorMod(SDL_Texture* t,Uint8 r,Uint8 g,Uint8 b)
{(void)t;(void)r;(void)g;(void)b;}
static void SDL_SetTextureAlphaMod(SDL_Texture* t,Uint8 a){(void)t;(void)a;}
static float ink_right,ink_bottom;
static void SDL_RenderTexture(void* r,SDL_Texture* t,const SDL_FRect* src,const SDL_FRect* dst)
{
    (void)r;(void)t;
    if(src->w>0 && src->h>0) {
        ink_right=fmaxf(ink_right,dst->x+dst->w);
        ink_bottom=fmaxf(ink_bottom,dst->y+dst->h);
    }
}
static void log_font_build(Uint64 started,int failed,int reduced)
{(void)started;(void)reduced;assert(!failed);}
static const char* tr(const char* fr,const char* en)
{
    if(empty_override && (!strcmp(en,"No entries match your search.")
        || !strcmp(en,"No entries in this section.")))return empty_override;
    return french?fr:en;
}
static void notebook_sync(void){}
static void modern_companions_refresh(void){}
static int modern_companions_count(void){return 0;}
static int modern_logbook_select(int i){(void)i;return entry?1:0;}
static int modern_logbook_entry(int i,char* s,size_t n)
{assert(i==0 && entry);SDL_strlcpy(s,entry,n);return 1;}
static int modern_logbook_id(int i){assert(i==0);return 90001;}
static int journal_mark_index(int tab,int id){(void)tab;(void)id;return -1;}
static int player_get_local_pc_obj(void){return 0;}
static bool background_profile_read(int pc,char* name,size_t n,char* text,size_t s)
{(void)pc;(void)name;(void)n;(void)text;(void)s;return false;}
static int quest_state_get(int pc,int id){(void)pc;(void)id;return 0;}
static bool quest_filter_matches(int filter,int state){(void)filter;(void)state;return true;}
static void companion_journal_entry(int i,char* s,size_t n){(void)i;(void)n;*s=0;}
static void from_game(const char* raw,char* s,size_t n){SDL_strlcpy(s,raw,n);}
static void fill(SDL_FRect r,SDL_Color c){(void)r;(void)c;}
static void frame(SDL_FRect r){(void)r;}
static void hud_panel(SDL_FRect r){(void)r;}
static const char* game_text(const char* s){return s;}
static const char* modern_intgame_text(int id){(void)id;return "Journal";}
static const char* journal_chapter_label(int id){(void)id;return "Notes";}
static void button_label(int f,const char* s,SDL_FRect r,bool center,SDL_Color c)
{(void)f;(void)s;(void)r;(void)center;(void)c;}
static void button(SDL_FRect r,int action,const char* s,int art,bool active,bool enabled)
{(void)r;(void)action;(void)s;(void)art;(void)active;(void)enabled;}
static void centered(int f,const char* s,float x,float y,SDL_Color c)
{(void)f;(void)s;(void)x;(void)y;(void)c;}
static void rule(float x,float y,float w,SDL_Color c){(void)x;(void)y;(void)w;(void)c;}
static void outline(SDL_FRect r,SDL_Color c){(void)r;(void)c;}
static bool inside(SDL_FRect r,float x,float y){(void)r;(void)x;(void)y;return false;}
static void draw_art(int art,SDL_FRect r,bool mode){(void)art;(void)r;(void)mode;}
static void material(SDL_Texture* t,SDL_FRect r)
{(void)t;assert(pages_count<2);pages_seen[pages_count++]=r;}
static void journal_symbol(SDL_FRect r,bool pin,bool a,bool b)
{(void)r;(void)pin;(void)a;(void)b;}
static SDL_Color menu_control_color(SDL_FRect r,bool a,bool b)
{(void)r;(void)a;(void)b;return GOLD;}
enum {QUEST_STATE_COMPLETED, QUEST_STATE_BOTCHED, QUEST_STATE_MENTIONED};
static const char* modern_logbook_state_label(int s){(void)s;return "";}
'''
code += append_utf8_source(ui)
for name in ('make_font', 'text_measure', 'text_draw', 'add_line', 'wrap_text',
             'fold_search', 'fold_journal', 'rebuild_book', 'update_geometry', 'draw_journal'):
    code += '\n' + function(name)

code += r'''
static void journal_frame(int w,int h,int scale,const char* query,const char* label)
{
    width=w;height=h;text_scale=scale;
    SDL_strlcpy(search,query,sizeof(search));
    empty_override=label;
    dirty=true;spread=0;button_count=0;pages_count=0;
    ink_right=0;ink_bottom=0;
    update_geometry();
    draw_journal();
    assert(pages_count==2);
}

static void empty_message(const char* expected,bool short_label,bool report)
{
    assert(matched_count==0 && spread_count==1 && journal_target_count==0);
    const SDL_FRect left=pages_seen[0];
    if(report || ink_right>left.x+left.w)
        fprintf(stderr,"%dx%d %d%%: ink right %.1f px, left paper ends %.1f px, gutter center %.1f px; %zu row(s)\n",
            width,height,text_scale,ink_right*density,(left.x+left.w)*density,
            (book.x+book.w/2)*density,line_count);
    assert(ink_right<=left.x+left.w && ink_bottom<book.y+book.h-43);
    assert(line_count>0 && line_count<=(size_t)lines_per_page);
    if(short_label)assert(line_count==1 && !strcmp(lines[0].text,expected));
    const char* rest=expected;
    for(size_t i=0;i<line_count;i++) {
        const BookLine* line=&lines[i];
        assert(!line->heading && !line->entry_start && line->entry==-1 && line->style==0);
        const size_t n=strlen(line->text);
        assert(n && !strncmp(rest,line->text,n));
        rest+=n;
        if(*rest==' ')rest++;
        assert(((unsigned char)*rest & 0xC0)!=0x80);
    }
    assert(!*rest);
}

int main(int argc,char** argv)
{
    assert(argc==2);
    FILE* f=fopen(argv[1],"rb"); assert(f && !fseek(f,0,SEEK_END));
    long len=ftell(f);assert(len>0 && !fseek(f,0,SEEK_SET));
    book_font_data=malloc((size_t)len);assert(book_font_data);
    assert(fread(book_font_data,1,(size_t)len,f)==(size_t)len && !fclose(f));

    const char* polish="Żaden wpis nie pasuje do tych bardzo szczegółowych kryteriów wyszukiwania. Spróbuj wpisać krótszą frazę.";
    const char* czech="V tomto oddílu zatím nejsou žádné čitelné záznamy. Vraťte se sem, až si zapíšete průběh své cesty.";
    entry="Łódź";
    const char* deck_probe="Późną nocą żółty ćwiczebny dźwięk śpi w kącie. ĄĆĘŁŃÓŚŹŻ ąćęłńóśźż";
    journal_frame(1280,800,100,"Absent",deck_probe);
    empty_message(deck_probe,false,true);
    assert(line_count>1);
    for(int scale=75;scale<=150;scale+=25) {
        // A nonempty section with zero matched entries follows the same draw path as an empty section.
        journal_frame(1280,800,scale,"Absent",polish);
        empty_message(polish,false,scale==100 || scale==150);
        assert(line_count>1);
        entry=NULL;
        journal_frame(960,800,scale,"",czech);
        empty_message(czech,false,scale==150);
        assert(line_count>1);
        entry="Łódź";
    }

    // A word wider than the pane still must split at UTF-8 boundaries.
    const char* long_word="ĄĆĘŁŃÓŚŹŻąćęłńóśźżĄĆĘŁŃÓŚŹŻąćęłńóśźżĄĆĘŁŃÓŚŹŻąćęłńóśźżĄĆĘŁŃÓŚŹŻąćęłńóśźż";
    journal_frame(960,800,150,"Absent",long_word);
    empty_message(long_word,false,false);
    assert(line_count>1);

    journal_frame(1280,800,100,"Absent",NULL);
    empty_message("No entries match your search.",true,false);
    entry=NULL;
    journal_frame(1280,800,100,"",NULL);
    empty_message("No entries in this section.",true,false);
    entry="Łódź";
    french=true;
    journal_frame(1280,800,100,"Absent",NULL);
    empty_message("Aucune entrée ne correspond à la recherche.",true,false);
    french=false;
    const char* spanish="No se encontraron entradas.";
    journal_frame(1280,800,100,"Absent",spanish);
    empty_message(spanish,true,false);

    journal_frame(1280,800,100,"ŁÓDŹ",polish);
    assert(matched_count==1 && line_count==2 && !strcmp(lines[0].text,"Łódź"));
    assert(lines[0].heading && lines[0].entry_start && lines[0].entry==90001 && lines[0].style==1);
    assert(!*lines[1].text && journal_target_count==1);
    free(lines);
    free(book_font_data);
    puts("PASS: Modern journal empty messages fit the page without losing text");
    return 0;
}
'''

compiler = shlex.split(os.environ.get('CC', 'cc'))
with tempfile.TemporaryDirectory(prefix='arcanum-journal-empty-text-') as name:
    work = Path(name)
    (work / 'test.c').write_text(code, encoding='utf-8')
    (work / 'stb.c').write_text('#define STB_TRUETYPE_IMPLEMENTATION\n#include "stb_truetype.h"\n')
    common = [*compiler, '-std=c17', '-I'+str(ui), '-I'+str(root / 'source/third_party/stb')]
    subprocess.run([*common, '-w', '-c', str(work / 'stb.c'), '-o', str(work / 'stb.o')], check=True)
    subprocess.run([*common, '-Wall', '-Wextra', '-Werror', str(work / 'test.c'),
                    str(work / 'stb.o'), '-lm', '-o', str(work / 'test')], check=True)
    subprocess.run([str(work / 'test'), str(root / 'game/modern-ui/Book.ttf')], check=True)
