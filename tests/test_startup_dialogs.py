"""Check the real startup dialog layout and selection without requiring game data."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile

ui = Path(__file__).resolve().parents[1] / 'source/src/ui'


def function(file, name):
    source = (ui / file).read_text(encoding='utf-8')
    start = source.index('static void ' + name + '(')
    return source[start:source.index('\n}', start) + 2] + '\n'


code = r'''
#include <assert.h>
#include <math.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
typedef struct {float x,y,w,h;} SDL_FRect;
typedef struct {int type; struct {int scancode; bool repeat;} key;} SDL_Event;
enum {SDL_EVENT_KEY_DOWN,SDL_EVENT_KEY_UP,SDL_SCANCODE_ESCAPE,SDL_SCANCODE_LEFT,
      SDL_SCANCODE_RIGHT,SDL_SCANCODE_UP,SDL_SCANCODE_DOWN,SDL_SCANCODE_TAB,
      SDL_SCANCODE_RETURN,SDL_SCANCODE_KP_ENTER};
typedef enum {MENU_IVORY,MUTED,GOLD} SDL_Color;
#define SDL_arraysize(a) (sizeof(a)/sizeof((a)[0]))
#define SDL_snprintf snprintf
#define SDL_strlcpy(d,s,n) snprintf(d,n,"%s",s)
#define tr(fr,en) (fr)
#define menu_text(n) "Options"
static int text_scale, pending_action=-1, renderer, actions[3], buttons;
static float canvas_w=1200,canvas_h=900,zoom=1,top,bottom,last;
static float text_line_height(void){return 27*text_scale/100.f;}
static void SDL_GetRenderScale(int r,float* x,float* y){*x=*y=zoom;}
static void SDL_SetRenderScale(int r,float x,float y){assert(x==y);zoom=x;}
static void draw_menu_background(void){buttons=0;}
static void confirmation_frame(float w,float y,float extra){
    assert(w==736 && y>=0);
    top=y;bottom=y+360+extra;last=y+138;
    assert(fabsf(canvas_h-bottom-top)<.01f);
}
static int text_paragraph(int font,float step,const char* text,SDL_FRect r,int offset,SDL_Color color,bool centered){
    int rows=(int)ceilf(strlen(text)*text_scale*.1f/r.w);
    if(r.h>0){
        assert(centered && r.y*zoom>=last-.01f && r.h>=rows*step);
        last=(r.y+rows*step)*zoom;
    }
    return rows;
}
#include "modern_startup.inc"
static void confirmation_button(SDL_FRect r,int action,const char* label,int key_choice){
    assert(zoom==1 && r.w==420 && r.h==64 && r.x*2+r.w==canvas_w);
    assert(r.y>=last && r.y+r.h<=bottom-83 && buttons<3);
    last=r.y+r.h;actions[buttons++]=action;
}
''' + function('modern_expert_prompt.inc', 'expert_prompt_draw') + function('modern_tutorial.inc', 'tutorial_draw_invite') + r'''
static void key(int code){
    SDL_Event e={SDL_EVENT_KEY_DOWN,{code,false}};
    assert(startup_key_event(&e,buttons==2));
    int selected=startup_key_choice;
    e.key.repeat=true;
    assert(startup_key_event(&e,buttons==2) && startup_key_choice==selected);
}
int main(void){
    for(text_scale=75;text_scale<=150;text_scale+=25){
        expert_prompt_draw();
        assert(buttons==2 && actions[0]==688 && actions[1]==689);
        tutorial_draw_invite();
        assert(buttons==3 && actions[0]==680 && actions[1]==681 && actions[2]==682);
    }
    expert_prompt_draw();
    key(SDL_SCANCODE_RETURN);assert(pending_action==-1 && startup_key_choice==688);
    key(SDL_SCANCODE_DOWN);key(SDL_SCANCODE_RETURN);assert(pending_action==689);
    key(SDL_SCANCODE_ESCAPE);assert(pending_action==683);
    startup_key_choice=-1;tutorial_draw_invite();
    key(SDL_SCANCODE_UP);key(SDL_SCANCODE_RETURN);assert(pending_action==682);
    key(SDL_SCANCODE_TAB);key(SDL_SCANCODE_RETURN);assert(pending_action==680);
    key(SDL_SCANCODE_ESCAPE);assert(pending_action==681);
    puts("PASS: centered startup panels, text and footer bounds, stacked actions and held keys");
}
'''
with tempfile.TemporaryDirectory() as directory:
    path = Path(directory)
    (path / 'check.c').write_text(code, encoding='utf-8')
    subprocess.run([*shlex.split(os.environ.get('CC', 'cc')), '-std=c17', '-I', ui,
                    path / 'check.c', '-lm', '-o', path / 'check'], check=True)
    subprocess.run([path / 'check'], check=True)
