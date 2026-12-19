#!/usr/bin/env python3
"""Exercise the camera handler with macOS fullscreen focus and display geometry."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
source = (root / "source/src/main.c").read_text()
loop_end = source.index("\n}", source.index("void main_loop(void)\n{")) + 2
handler = source[loop_end:source.index("// 0x402010")]
scroll = (root / "source/src/game/scroll.h").read_text()
directions = scroll[scroll.index("typedef enum ScrollDirection"):scroll.index("typedef void")]

code = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#define SDL_PLATFORM_MACOS 1
#define TIG_OK 0
#define SDL_WINDOW_FULLSCREEN 1
typedef int SDL_Window, SDL_Renderer;
typedef struct { int x,y,w,h; } SDL_Rect;
typedef struct { int x,y; } TigMouseState;
static SDL_Window game, other;
static SDL_Renderer renderer;
static SDL_Window *keyboard=&game, *mouse=&game;
static SDL_Rect display={-1600,-200,1600,1033};
static int top=-167, flags=SDL_WINDOW_FULLSCREEN, direction, records;
static float gx=-800, gy=-200;
static bool follow, combat;
static TigMouseState last={400,3};
static bool modern_combat_input_blocked(void){return combat;}
static bool modern_follow_camera_active(void){return follow;}
static bool tig_get_active(void){return mouse==&game;}
static void tig_mouse_get_state(TigMouseState* s){*s=last;}
static int hrp_iso_window_width_get(void){return 800;}
static int hrp_iso_window_height_get(void){return 500;}
static void scroll_start(int d){direction=d;}
static void scroll_stop(void){direction=-1;}
static int tig_video_window_get(SDL_Window** w){*w=&game;return TIG_OK;}
static int tig_video_renderer_get(SDL_Renderer** r){*r=&renderer;return TIG_OK;}
static SDL_Window* SDL_GetKeyboardFocus(void){return keyboard;}
static SDL_Window* SDL_GetMouseFocus(void){return mouse;}
static int SDL_GetWindowFlags(SDL_Window* w){return flags;}
static int SDL_GetDisplayForWindow(SDL_Window* w){return 1;}
static bool SDL_GetDisplayBounds(int id,SDL_Rect* d){*d=display;return true;}
static bool SDL_GetWindowPosition(SDL_Window* w,int* x,int* y){*x=-1600;*y=top;return true;}
static bool SDL_GetWindowSize(SDL_Window* w,int* x,int* y){*x=1600;if(y)*y=1000;return true;}
static void SDL_GetGlobalMouseState(float* x,float* y){*x=gx;*y=gy;}
static bool SDL_RenderCoordinatesFromWindow(SDL_Renderer* r,float x,float y,float* rx,float* ry){
    *rx=x/2; if(ry)*ry=y/2; return true;
}
static unsigned long long SDL_GetTicks(void){return 1234;}
static void modern_diagnostic_log_append(const char* path,const char* previous,const char* line){
    assert(strstr(line,"ticks_ms=1234"));
    assert(strstr(line,records%2 ? "fullscreen_top_edge=leave" : "fullscreen_top_edge=enter"));
    records++;
}
''' + directions + handler + r'''
static void check(int expected){
    direction=-2;
    handle_mouse_scroll();
    assert(direction==expected);
}
int main(void){
    check(SCROLL_DIRECTION_UP);
    mouse=NULL;
    check(SCROLL_DIRECTION_UP);
    last=(TigMouseState){400,250}; /* A quick move can skip the last in-window pixel. */
    for(int i=0;i<120;i++) check(SCROLL_DIRECTION_UP);
    assert(records==1);
    gy=-180; gx=-1585; check(SCROLL_DIRECTION_UP_LEFT);
    gx=-16; check(SCROLL_DIRECTION_UP_RIGHT);
    gx=0; check(-1);
    assert(records==2);
    gx=-1601; check(-1);
    gx=-800; gy=-201; check(-1);
    gy=-166; check(-1);
    gy=-200; keyboard=&other; check(-1);
    keyboard=&game; mouse=&other; check(-1);
    mouse=NULL; flags=0; check(-1);
    flags=SDL_WINDOW_FULLSCREEN; combat=true; check(-1);
    combat=false; follow=true; check(-1);
    follow=false; top=-200; check(SCROLL_DIRECTION_UP);
    mouse=&game; check(-1);
    last=(TigMouseState){0,250}; check(SCROLL_DIRECTION_LEFT);
    last=(TigMouseState){799,250}; check(SCROLL_DIRECTION_RIGHT);
    last=(TigMouseState){400,499}; check(SCROLL_DIRECTION_DOWN);
    last=(TigMouseState){400,8}; check(-1);
    last.y=0; check(SCROLL_DIRECTION_UP);
    puts("PASS: fullscreen top strip, corners, focus, camera guards and normal edges");
}
'''
with tempfile.TemporaryDirectory() as directory:
    path = Path(directory)
    (path / "test.c").write_text(code)
    subprocess.run([*shlex.split(os.environ.get("CC", "cc")), "-std=c17", "test.c", "-o", "test"],
                   cwd=path, check=True)
    subprocess.run(["./test"], cwd=path, check=True)
