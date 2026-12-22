#!/usr/bin/env python3
"""Check Modern dialogue pages: scroll, reply and options follow the current page."""
from pathlib import Path
import os, re, shlex, subprocess, tempfile

source=(Path(__file__).resolve().parents[1]/'source/src/ui/modern_panels.inc').read_text()
start=source.index('static const char* dialogue_visible_text(')
functions=source[start:source.index('static void draw_selector(',start)]
# Each option button chooses the option with the same index in the current state.
assert re.search(r'action>=800 && action<805 && p==4\)\{modern_dialog_choose\(action-800\)',source)
code=r'''
#include <assert.h>
#include <math.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
typedef struct {float x,y,w,h;} SDL_FRect;
typedef struct {int x,y,w,h;} SDL_Rect;
typedef struct {unsigned char r,g,b,a;} SDL_Color;
typedef struct {SDL_FRect rect;int action;bool available;} Button;
typedef struct DialogState {
    int64_t pc_obj,npc_obj;char reply[1000];int num_options;char options[5][1000];
} DialogState;
#define MAX_BUTTONS 64
#define DIALOG_MODERN_TEXT_CAPACITY 8192
#define BOTTOM_BAR_SOURCE_WIDTH 1920
#define BOTTOM_BAR_SOURCE_HEIGHT 160
static const SDL_Color GOLD={1,1,1,255},MUTED={2,2,2,255},UI_RED={3,3,3,255},UI_RED_WASH={4,4,4,255},UI_RED_BORDER={5,5,5,255};
static Button buttons[MAX_BUTTONS];static int button_count;
static float canvas_w=1600,canvas_h=900,mouse_x=-1,mouse_y=-1;
static void* renderer;
static int dialogue_scroll,dialogue_max,dialogue_choice=-1;
static SDL_FRect dialogue_view,dialogue_reply_view;
static int dialogue_reply_scroll,dialogue_reply_max;
static DialogState current;static bool active=true;
static char drawn[16][DIALOG_MODERN_TEXT_CAPACITY];static int drawn_count;
static const char* full_text[6];
static const char* dialog_ui_full_text(const DialogState* state,int field){(void)state;return full_text[field];}
static const DialogState* modern_dialog_state(void){return active?&current:NULL;}
static const char* game_text(const char* s){return s;}
static float text_line_height(void){return 27.0f;}
/* One test character is one wrapped line. */
static int menu_paragraph(const char* s,SDL_FRect r,int offset,SDL_Color c){(void)r;(void)offset;(void)c;return (int)strlen(s);}
static SDL_FRect bottom_bar_rect(int x,int y,int w,int h){(void)x;(void)y;(void)w;(void)h;return (SDL_FRect){0,760,1600,140};}
static void hud_panel(SDL_FRect r){(void)r;}
static bool modern_dialog_anchor(int* x,int* y){*x=400;*y=300;return true;}
static int hrp_iso_window_width_get(void){return 800;}
static int hrp_iso_window_height_get(void){return 600;}
static void fill(SDL_FRect r,SDL_Color c){(void)r;(void)c;}
static void outline(SDL_FRect r,SDL_Color c){(void)r;(void)c;}
static int portrait_get(int64_t o){(void)o;return 0;}
static void draw_portrait(int p,SDL_FRect r){(void)p;(void)r;}
static void object_examine(int64_t a,int64_t b,char* out){(void)a;(void)b;strcpy(out,"Speaker");}
static void button_label(int f,const char* s,SDL_FRect r,bool sel,SDL_Color c){(void)f;(void)s;(void)r;(void)sel;(void)c;}
static void rule(float x,float y,float w,SDL_Color c){(void)x;(void)y;(void)w;(void)c;}
static bool inside(SDL_FRect r,float x,float y){return x>=r.x && y>=r.y && x<r.x+r.w && y<r.y+r.h;}
static void SDL_SetRenderClipRect(void* r,const SDL_Rect* c){(void)r;(void)c;}
static size_t SDL_strlcpy(char* d,const char* s,size_t n){size_t l=strlen(s);if(n){size_t k=l<n-1?l:n-1;memcpy(d,s,k);d[k]=0;}return l;}
static void dialogue_paragraph(const char* text,SDL_FRect r,int offset,SDL_Color c){
    (void)r;(void)offset;(void)c;
    if(drawn_count<16 && strlen(text)>1)SDL_strlcpy(drawn[drawn_count++],text,DIALOG_MODERN_TEXT_CAPACITY);
}
static void dialogue_scroll_button(SDL_FRect r,int action,const char* label,bool on){(void)r;(void)action;(void)label;(void)on;}
'''+functions+r'''
static void page(int64_t npc,const char* reply,int count,const char* const* options){
    memset(&current,0,sizeof(current));
    current.npc_obj=npc;SDL_strlcpy(current.reply,reply,1000);current.num_options=count;
    for(int i=0;i<count;i++)SDL_strlcpy(current.options[i],options[i],1000);
}
static void draw(void){button_count=0;drawn_count=0;draw_dialogue();}
/* The current reply and every visible option are drawn; option buttons carry
 * the index of the option drawn at that place. */
static void check_content(void){
    assert(!strcmp(drawn[0],current.reply));
    int option=0;
    for(int i=1;i<drawn_count;i++){
        while(option<current.num_options && strcmp(drawn[i],current.options[option]))option++;
        assert(option<current.num_options);
    }
    for(int i=0;i<button_count;i++){
        int index=buttons[i].action-800;
        assert(index>=0 && index<current.num_options);
    }
}
static void scroll_down(void){
    dialogue_scroll=dialogue_max;dialogue_reply_scroll=dialogue_reply_max;
    assert(dialogue_scroll>0 && dialogue_reply_scroll>0);
}
int main(void){
    const char* reply="RRRRRRRRRRRRRRRRRRRR";
    const char* first[]={"AAAA","BBBB","CCCC","DDDD","EEEE"};
    const char* second[]={"FFFF","GGGG","HHHH","IIII","JJJJ"};
    page(7,reply,5,first);draw();check_content();
    assert(dialogue_scroll==0 && buttons[0].action==800);

    /* Redraws keep the scroll. */
    scroll_down();int options=dialogue_scroll,lines=dialogue_reply_scroll;
    draw();draw();check_content();
    assert(dialogue_scroll==options && dialogue_reply_scroll==lines);

    /* Barter: the dialogue is hidden, then the same page returns. */
    active=false;draw();active=true;draw();check_content();
    assert(dialogue_scroll==options && dialogue_reply_scroll==lines);

    /* Same reply, other options: a new page opens at the top. */
    page(7,reply,5,second);draw();check_content();
    assert(dialogue_scroll==0 && dialogue_reply_scroll==0);
    assert(!strcmp(drawn[1],"FFFF") && buttons[0].action==800);

    /* Same reply with fewer options, and a different speaker, are new pages too. */
    scroll_down();page(7,reply,4,second);draw();check_content();assert(dialogue_scroll==0);
    scroll_down();page(8,reply,4,second);draw();check_content();assert(dialogue_scroll==0);

    /* Another reply with the same options is a new page. */
    scroll_down();page(8,"SSSSSSSSSSSSSSSSSSSS",4,second);draw();check_content();
    assert(dialogue_scroll==0 && dialogue_reply_scroll==0);
    char a[1250],b[1250];
    memset(a,'a',sizeof(a)-1);a[sizeof(a)-1]=0;
    memcpy(b,a,sizeof(a));b[1100]='b';
    full_text[0]=a;
    draw();
    assert(!strcmp(drawn[0],a));
    dialogue_reply_scroll=10;
    draw();
    assert(dialogue_reply_scroll==10);
    full_text[0]=b;
    draw();
    assert(dialogue_reply_scroll==0 && !strcmp(drawn[0],b));
    full_text[1]=a;
    draw();
    assert(buttons[0].action==800 && !strcmp(drawn[1],a));
    dialogue_scroll=10;
    draw();
    assert(dialogue_scroll==10);
    full_text[1]=b;
    draw();
    assert(dialogue_scroll==0 && buttons[0].action==800 && !strcmp(drawn[1],b));
    puts("PASS: full tails reset scroll; redraw and barter keep scroll; drawn options preserve indices");
}
'''
def run(program):
    with tempfile.TemporaryDirectory(prefix='arcanum-dialogue-') as folder:
        p=Path(folder);(p/'test.c').write_text(program)
        subprocess.run([*shlex.split(os.environ.get('CC','cc')),'-std=c17','-Wall','-Wextra','-Werror',str(p/'test.c'),'-o',str(p/'test'),'-lm'],check=True)
        return subprocess.run([str(p/'test')],capture_output=True,text=True)

result=run(code)
print(result.stdout.strip())
if result.returncode:
    raise SystemExit(result.stderr or f'dialogue test exited {result.returncode}')
# Negative control: keying the page on the reply alone, as before, must fail.
same='bool same=page.npc==state->npc_obj && page.count==count && !strcmp(page.reply,dialogue_visible_text(state,0));'
assert code.count(same)==1
result=run(code.replace(same,'bool same=!strcmp(page.reply,dialogue_visible_text(state,0));count=0;'))
if result.returncode==0:
    raise SystemExit('reply-only page key was not detected')
print('PASS: a reply-only page key fails the same-reply scenario')
