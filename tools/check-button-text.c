/* Link in place of main.c and modern_ui.c; requires an isolated marked copy.
 * Usage: check-button-text GAME CAPTURE_DIRECTORY [SAVE_SLOT] */
#undef NDEBUG
#include <assert.h>
#include <stdio.h>
#ifdef _WIN32
#include <io.h>
#include <direct.h>
#include <process.h>
#define chdir _chdir
#define access _access
#define getpid _getpid
#define R_OK 4
#else
#include <unistd.h>
#endif
#include <tig/tig.h>
#include "game/descriptions.h"
#include "game/ai.h"
#include "game/tile.h"
#include "game/trap.h"
#include "game/obj_pool.h"
#include "game/spell.h"
#include "game/gamelib.h"
#include "game/gsound.h"
#include "game/highres_config.h"
#include "game/name.h"
#include "game/modern_house.h"
#include "ui/gameuilib.h"
#include "ui/sleep_ui.h"
#include "ui/fate_ui.h"
#include <SDL3/SDL.h>
static SDL_Window* check_keyboard_focus(void);
/* The optional headless integration mode has no desktop window. Real focus
 * acquisition/loss remains covered by check-gamepad and the X11 UI run. */
#define SDL_GetKeyboardFocus check_keyboard_focus
#include "../source/src/ui/modern_ui.c"
#undef SDL_GetKeyboardFocus
static SDL_Window* check_keyboard_focus(void)
{
    return SDL_getenv("ARCANUM_CHECK_GAMEPAD_HEADLESS")?window:SDL_GetKeyboardFocus();
}
/* Avoid a modal CRT assertion dialog in unattended native capture jobs. */
#undef assert
#define assert(condition) do { if(!(condition)){fprintf(stderr,"FAIL line %d: %s\n",__LINE__,#condition);exit(3);} } while(0)
void sub_549A70(void);
void sub_5412D0(void);



static const char* capture_dir;
static void capture_frame(const char* name)
{
    modern_ui_tick();iso_redraw();tig_window_invalidate_rect(NULL);tig_window_display();
    if(name){
        SDL_Surface* surface=SDL_RenderReadPixels(renderer,NULL);assert(surface);
        char path[4096];snprintf(path,sizeof(path),"%s/%s.png",capture_dir,name);
        assert(SDL_SavePNG(surface,path));SDL_DestroySurface(surface);
    }
}
static void click_action(int action)
{
    capture_frame(NULL);int index=-1;
    for(int i=0;i<button_count;i++)if(buttons[i].action==action)index=i;
    if(index<0)fprintf(stderr,"Missing menu action %d in window %d\n",action,mainmenu_ui_window_type_get());
    assert(index>=0);
    int w,h;SDL_GetWindowSize(window,&w,&h);SDL_FRect r=buttons[index].rect;
    SDL_Event event;SDL_zero(event);event.type=SDL_EVENT_MOUSE_BUTTON_DOWN;
    event.button.button=SDL_BUTTON_LEFT;event.button.down=true;
    event.button.x=(r.x+r.w/2)*w/canvas_w;event.button.y=(r.y+r.h/2)*h/canvas_h;
    assert(handle_event(&event));modern_ui_tick();SDL_Delay(180);
    event.type=SDL_EVENT_MOUSE_BUTTON_UP;event.button.down=false;assert(handle_event(&event));modern_ui_tick();
}
static void check_labels(void)
{
    const char* labels[]={"Compétences technologiques","Technological Disciplines","Spell Colleges",
        "Rumeurs et notes","Rumors & Notes","Épée élémentaire enchantée","Arcane","ABCXYZsansaucunespaceallonge"};
    const int widths[]={109,122,180,28};
    for(int f=BUTTON_FONT;f<=MENU_BUTTON_FONT;f++)for(int i=0;i<8;i++)for(int j=0;j<4;j++) {
        ButtonTextLayout l=button_text_layout(f,labels[i],widths[j],36);
        assert(l.count>=1&&l.count<=2&&l.height<=36);
        for(int k=0;k<l.count;k++)assert(l.ink[k].w<=widths[j]);
        if(!l.shortened) {
            char combined[2048];SDL_strlcpy(combined,l.lines[0],sizeof(combined));
            if(l.count==2){SDL_strlcat(combined," ",sizeof(combined));SDL_strlcat(combined,l.lines[1],sizeof(combined));}
            assert(!strcmp(combined,labels[i]));
        }
    }
    float x=mouse_x,y=mouse_y;mouse_x=25;mouse_y=25;button_overflow_hint[0]=0;
    SDL_Rect old_clip={0,0,100,100},after;SDL_SetRenderClipRect(renderer,&old_clip);
    button_label(BUTTON_FONT,labels[0],(SDL_FRect){20,20,35,20},true,GOLD);
    assert(!strcmp(button_overflow_hint,labels[0]));assert(SDL_RenderClipEnabled(renderer));
    SDL_GetRenderClipRect(renderer,&after);assert(!memcmp(&old_clip,&after,sizeof(after)));
    SDL_SetRenderClipRect(renderer,NULL);mouse_x=x;mouse_y=y;
}
static void check_large_font(void)
{
    /* A large menu font must fit the atlas with both alphabets present. */
    float saved_density = density;
    NativeFont large = {0};
    density = 2880.0f / 900.0f;
    assert(make_font(&large, book_font_data, 63.0f));
    assert(large.size == 63.0f && large.density > 0);
    assert(large.glyphs[glyph_index(0x0401)].xadvance > 0);
    assert(large.glyphs[glyph_index(0x010D)].xadvance > 0);
    SDL_DestroyTexture(large.texture);
    density = saved_density;
}

static void check_settings(void)
{
    FILE* file=fopen("modern-ui/settings.ini","w");assert(file);fputs("TextSize=24\n",file);fclose(file);
    load_settings();assert(text_scale==125);
    file=fopen("modern-ui/settings.ini","w");assert(file);fputs("ButtonTextScale=150\nTextSize=22\n",file);fclose(file);
    load_settings();assert(text_scale==100 && button_scale==150);
    file=fopen("modern-ui/settings.ini","w");assert(file);fputs("TextScale=125\n",file);fclose(file);
    load_settings();assert(text_scale==125 && button_scale==125);
    file=fopen("modern-ui/settings.ini","w");assert(file);fputs("TextScale=75\nButtonTextScale=150\nTextSize=26\n",file);fclose(file);
    load_settings();assert(text_scale==75 && button_scale==150);
    file=fopen("modern-ui/settings.ini","w");assert(file);fputs("ButtonTextScale=10000\nTextSize=-2\nTextScale=88\n",file);fclose(file);
    load_settings();assert(text_scale==100 && button_scale==100);
    modern_progression_set_rules((ProgressionRules){100,75},true);
    text_scale=125;save_settings();text_scale=75;
    load_settings();assert(text_scale==125);
    assert(modern_progression_rules(true).cap==100 && modern_progression_rules(true).rate==75);
    modern_progression_set_rules((ProgressionRules){50,100},true);
    text_scale=100;save_settings();
}
#include "check-portrait-in-game.inc"
#include "check-tutorial-portrait.inc"
#include "check-maintained-scroll.inc"
#include "check-progression.inc"

static void check_party_hints(void)
{
    const int sizes[][2]={{2560,1440},{800,600}};
    const int scales[]={75,100,125,150};
    for(int size=0;size<2;size++)for(int s=0;s<4;s++) {
        assert(SDL_SetWindowSize(window,sizes[size][0],sizes[size][1]));
        text_scale=scales[s];capture_frame(NULL);assert(party_count>0);
        assert(control_symbol((SDL_FRect){0,0,22,22},"=",true,false));
        assert(control_symbol((SDL_FRect){0,0,22,22},"/",true,false));
        SDL_FRect card=party_rect(1);
        SDL_WarpMouseInWindow(window,sizes[size][0]/2,sizes[size][1]/2);
        char name[80];snprintf(name,sizeof(name),"party-idle-%dx%d-%d",sizes[size][0],sizes[size][1],scales[s]);
        capture_frame(name);
        SDL_WarpMouseInWindow(window,(card.x+15)*sizes[size][0]/canvas_w,
            (card.y+15)*sizes[size][1]/canvas_h);
        snprintf(name,sizeof(name),"party-grouped-%dx%d-%d",sizes[size][0],sizes[size][1],scales[s]);
        capture_frame(name);
        assert(!*button_overflow_hint);
        assert(!modern_party_detached(party_members[0]));
        click_action(2600);assert(modern_party_detached(party_members[0]));
        snprintf(name,sizeof(name),"party-detached-%dx%d-%d",sizes[size][0],sizes[size][1],scales[s]);
        capture_frame(name);assert(!*button_overflow_hint);
        click_action(2600);assert(!modern_party_detached(party_members[0]));
        /* A truncated name already has the complete party tooltip. */
        for(int row=0;row<party_companion_rows() && row<party_count;row++) {
            char label[1024];object_examine(party_members[row],player_get_local_pc_obj(),label);
            if(text_measure(0,game_text(label))>party_rect(row+1).w-14){card=party_rect(row+1);break;}
        }
        SDL_WarpMouseInWindow(window,(card.x+card.w/2)*sizes[size][0]/canvas_w,
            (card.y+56+text_line_height()/2)*sizes[size][1]/canvas_h);
        capture_frame(NULL);assert(!*button_overflow_hint);
    }
    puts("PASS: party symbols, one descriptive tooltip, grouping clicks, 75-150%, 2560x1440 and 800x600");
}

static void check_hud_hints(void)
{
    const int sizes[][2]={{2560,1440},{800,600}},scales[]={75,100,125,150};
    const int actions[]={0,1,2,3,9,5,6,8};
    for(int size=0;size<2;size++)for(int s=0;s<4;s++) {
        assert(SDL_SetWindowSize(window,sizes[size][0],sizes[size][1]));
        text_scale=scales[s];capture_frame(NULL);
        for(int a=0;a<=SDL_arraysize(actions);a++) {
            SDL_FRect r=top_bar_rect(1076,17,250,57);
            if(a<SDL_arraysize(actions)) {
                bool found=false;
                for(int b=0;b<button_count;b++)if(buttons[b].action==actions[a]){r=buttons[b].rect;found=true;break;}
                assert(found);
            }
            SDL_WarpMouseInWindow(window,(r.x+r.w/2)*sizes[size][0]/canvas_w,(r.y+r.h/2)*sizes[size][1]/canvas_h);
            char name[80];snprintf(name,sizeof(name),"hud-hint-%d-%dx%d-%d",a,sizes[size][0],sizes[size][1],scales[s]);
            capture_frame(name);assert(!*button_overflow_hint);
        }
    }
    puts("PASS: HUD shortcut and clock hints, 75-150%, 2560x1440 and 800x600");
}

static void check_combat_hints(void)
{
    int64_t pc=player_get_local_pc_obj();
    combat_tactical_enable();combat_critter_activate_combat_mode(pc);
    combat_turn_based_whos_turn_set(pc);capture_frame(NULL);assert(tactical_active());
    const int sizes[][2]={{2560,1440},{800,600}},scales[]={75,100,125,150};
    for(int size=0;size<2;size++)for(int s=0;s<4;s++) {
        assert(SDL_SetWindowSize(window,sizes[size][0],sizes[size][1]));
        text_scale=scales[s];SDL_WarpMouseInWindow(window,0,0);capture_frame(NULL);
        modern_ui_message(tr("Un vieil autel de pierre.","An old stone altar."));
        char name[80];snprintf(name,sizeof(name),"combat-message-%dx%d-%d",sizes[size][0],sizes[size][1],scales[s]);
        capture_frame(name);assert(!*button_overflow_hint);
        modern_ui_message(tr("Un vieil autel de pierre. Une longue inscription couvre la pierre, presque effacee par le temps.",
            "An old stone altar. A long inscription covers the stone, almost worn away by the passage of time."));
        snprintf(name,sizeof(name),"combat-long-message-%dx%d-%d",sizes[size][0],sizes[size][1],scales[s]);
        capture_frame(name);message_text[0]=0;
        for(int a=0;a<3;a++) {
            SDL_FRect r=bottom_bar_rect(14,12,142,412);
            if(a) {
                int action=a==1?1109:1200;bool found=false;
                for(int b=0;b<button_count;b++)if(buttons[b].action==action){r=buttons[b].rect;found=true;break;}
                assert(found);
            }
            SDL_WarpMouseInWindow(window,(r.x+r.w/2)*sizes[size][0]/canvas_w,(r.y+r.h/2)*sizes[size][1]/canvas_h);
            snprintf(name,sizeof(name),"combat-hint-%d-%dx%d-%d",a,sizes[size][0],sizes[size][1],scales[s]);
            capture_frame(name);assert(!*button_overflow_hint);
        }
    }
    puts("PASS: combat messages, gauges, companion AI and initiative hints, 75-150%, 2560x1440 and 800x600");
}

static void check_stat_colors(void)
{
    int64_t pc=player_get_local_pc_obj();
    SDL_Color neutral=sheet_stat_color(pc,STAT_CONSTITUTION);
    assert(!memcmp(&neutral,&GOLD,sizeof(GOLD)));
    assert(effect_is_single_stat_adjustment(160,STAT_CONSTITUTION,1));
    assert(effect_is_single_stat_adjustment(141,STAT_PERCEPTION,-1));
    assert(effect_is_single_stat_adjustment(140,STAT_PERCEPTION,1));
    const int innate[]={EFFECT_CAUSE_RACE,EFFECT_CAUSE_BACKGROUND,EFFECT_CAUSE_CLASS,EFFECT_CAUSE_GENDER};
    int initial=stat_level_get(pc,STAT_CONSTITUTION);
    for(int i=0;i<4;i++) {
        effect_add(pc,160,innate[i]);
        assert(stat_level_get(pc,STAT_CONSTITUTION)==initial+1);
        SDL_Color color=sheet_stat_color(pc,STAT_CONSTITUTION);
        assert(!memcmp(&color,&neutral,sizeof(color)));
        assert(effect_remove_one_with_cause(pc,160,innate[i]));
    }
    effect_add(pc,160,EFFECT_CAUSE_ITEM);
    effect_add(pc,141,EFFECT_CAUSE_SPELL);
    SDL_Color positive=sheet_stat_color(pc,STAT_CONSTITUTION),negative=sheet_stat_color(pc,STAT_PERCEPTION);
    assert(positive.g>positive.r && negative.r>negative.g);
    assert(charedit_open(pc,CHAREDIT_MODE_ACTIVE));
    const int scales[]={75,100,125,150};
    assert(SDL_SetWindowSize(window,1920,1080));
    for(int i=0;i<4;i++) {
        text_scale=scales[i];char name[60];snprintf(name,sizeof(name),"sheet-effects-%d",scales[i]);capture_frame(name);
    }
    /* Opposite external effects cancel, and removing equipment/spells restores
     * the ordinary color without reopening the sheet. */
    effect_add(pc,140,EFFECT_CAUSE_SPELL);
    SDL_Color cancelled=sheet_stat_color(pc,STAT_PERCEPTION);
    assert(!memcmp(&cancelled,&neutral,sizeof(cancelled)));
    assert(effect_remove_one_with_cause(pc,140,EFFECT_CAUSE_SPELL));
    assert(effect_remove_one_with_cause(pc,141,EFFECT_CAUSE_SPELL));
    assert(effect_remove_one_with_cause(pc,160,EFFECT_CAUSE_ITEM));
    for(int stat=STAT_STRENGTH;stat<=STAT_CHARISMA;stat++) {
        SDL_Color color=sheet_stat_color(pc,stat);assert(!memcmp(&color,&neutral,sizeof(color)));
    }
    capture_frame("sheet-effects-removed");charedit_close();
    int64_t followers[1];assert(modern_followers_get(followers,1)==1);
    effect_add(followers[0],160,EFFECT_CAUSE_ITEM);
    assert(charedit_open(followers[0],CHAREDIT_MODE_PASSIVE));
    SDL_Color follower=sheet_stat_color(followers[0],STAT_CONSTITUTION);
    assert(!memcmp(&follower,&positive,sizeof(follower)));
    text_scale=100;capture_frame("sheet-follower-effects");charedit_close();
    assert(effect_remove_one_with_cause(followers[0],160,EFFECT_CAUSE_ITEM));
    puts("PASS: external bonuses/penalties, innate effects excluded, cancellation/removal, companion sheet, 75-150%");
}

#include "check-expert-ai.inc"
#include "check-barter.inc"

static void create_party_fixture(void)
{
    if(SDL_getenv("ARCANUM_CHECK_EXPERT_COMBAT")) {
        create_expert_fixture();
        return;
    }
    /* English installations need their own objects, not a French UAP save. */
    assert(map_preprocess_mobile("ShopMap"));
    assert(map_open("maps\\ShopMap","party-hint-fixture",false));
    PlayerCreateInfo info;player_create_info_init(&info);
    info.basic_prototype=16066;info.loc=location_make(30,30);
    assert(player_obj_create_player(&info));
    int64_t follower;
    assert(object_create(sub_4685A0(BP_BASIC_MALE_NPC),location_make(31,30),&follower));
    assert(critter_follow(follower,info.obj,true));
}

static void check_native_map_note(void)
{
    wmap_ui_open();panels_tick();modern_map_action(1);capture_frame(NULL);
    assert(map_camera_local);
    int nx=-1,ny=-1;
    for(int y=0;y<map_local.height && nx<0;y+=8)for(int x=0;x<map_local.width;x+=8)
        if(modern_map_local_note(x,y,4)){nx=x;ny=y;break;}
    assert(nx>=0);
    int route_count=map_local.count;
    const int scales[]={100,150};
    for(int i=0;i<2;i++) {
        text_scale=scales[i];capture_frame(NULL);
        map_camera.x=nx-map_camera.width/2;map_camera.y=ny-map_camera.height/2;
        map_camera_clamp(&map_camera,map_camera_width,map_camera_height);capture_frame(NULL);
        int width,height;SDL_GetWindowSize(window,&width,&height);
        float px=map_destination.x+(nx-map_camera.x)*map_camera.scale;
        float py=map_destination.y+(ny-map_camera.y)*map_camera.scale;
        SDL_WarpMouseInWindow(window,px*width/canvas_w,py*height/canvas_h);
        char name[64];snprintf(name,sizeof(name),"native-map-note-%d",scales[i]);capture_frame(name);
        assert(modern_map_local_note(nx,ny,(int)ceilf(10/map_camera.scale)));
        assert(map_local.count==route_count);
        /* Same typography and clamping as native notes, at both screen edges. */
        const char* label=game_text(modern_map_local_note(nx,ny,10));
        draw_map_note_hint(label,(SDL_FRect){canvas_w-4,canvas_h-4,16,16});
        SDL_Surface* surface=SDL_RenderReadPixels(renderer,NULL);assert(surface);
        char path[4096];snprintf(path,sizeof(path),"%s/native-map-note-edge-%d.png",capture_dir,scales[i]);
        assert(SDL_SavePNG(surface,path));SDL_DestroySurface(surface);
    }
    puts("PASS: native map annotation rendering, 100/150% text, edge tooltip and unchanged route");
}

#include "check-companion-journal.inc"
#include "check-map-coordinates.inc"
#include "check-gamepad-ui.inc"
#include "check-tutorial-gamepad.inc"

/* Run with --party-fixture and ARCANUM_CHECK_WORLD_EDGES=1. Read before
 * HUD composition and presentation so the test also works on GPU backends. */
static void check_world_pixels(SDL_Renderer* output)
{
    int w,h;
    SDL_FRect view;
    assert(SDL_GetRenderOutputSize(output,&w,&h));
    assert(SDL_GetRenderLogicalPresentationRect(output,&view));
    assert(view.x==0 && view.y==0 && view.w==w && view.h==h);
    SDL_Surface* s=SDL_RenderReadPixels(output,NULL);
    assert(s && s->w==w && s->h==h);
    for(int y=0;y<h;y++)for(int x=0;x<w;x+=y==0 || y==h-1?1:w-1){
        Uint8 r,g,b;
        assert(SDL_ReadSurfacePixel(s,x,y,&r,&g,&b,NULL));
        assert(r==255 && g==255 && b==255);
    }
    SDL_DestroySurface(s);
}

static void check_world_edges(void)
{
    const int sizes[][2]={{1920,1080},{1280,800},{1365,767}};
    for(size_t i=0;i<SDL_arraysize(sizes);i++){
        assert(SDL_SetWindowSize(window,sizes[i][0],sizes[i][1]));
        for(int z=55;z<=165;z+=10){
            world_zoom=z/100.0f;
            world_zoom_sync();
            assert(tig_video_fill(NULL,tig_color_make(255,255,255))==TIG_OK);
            tig_video_set_slide_overlay(check_world_pixels);
            SDL_SetRenderDrawColor(renderer,0,0,255,255);
            assert(tig_video_flip()==TIG_OK);
            tig_video_set_slide_overlay(NULL);
        }
    }
    capture_frame("world-edges");
    puts("PASS: all four world edges across fractional zooms and window sizes");
}

static void check_confirmation(void)
{
    assert(confirmation_texture);
    assert(SDL_SetWindowSize(window,1600,900));
    button_scale=text_scale=100;
    capture_frame("confirmation-world");
    expert_checked=true;expert_invite=false;
    tutorial_checked=true;tutorial_invite=false;
    mainmenu_ui_start(MM_TYPE_IN_PLAY);
    capture_frame("confirmation-pause");
    confirming_menu=true;
    const int messages[]={5100,5150,5064};
    const char* names[]={"confirmation-quit","confirmation-delete","confirmation-overwrite"};
    for(int i=0;i<3;i++){
        SDL_strlcpy(confirmation_text,menu_text(messages[i]),sizeof(confirmation_text));
        assert(*confirmation_text);
        capture_frame(names[i]);
        assert(button_count==2 && buttons[0].action==450 && buttons[1].action==451);
        for(int j=0;j<2;j++){
            SDL_FRect r=buttons[j].rect;
            assert(hit(r.x+r.w/2,r.y+r.h/2)==450+j);
            assert(r.y+r.h<canvas_h && r.x>0 && r.x+r.w<canvas_w);
        }
    }
    SDL_strlcpy(confirmation_text,menu_text(5100),sizeof(confirmation_text));
    assert(SDL_SetWindowSize(window,800,600));button_scale=text_scale=150;
    capture_frame("confirmation-large");
    SDL_strlcat(confirmation_text,"\n",sizeof(confirmation_text));
    SDL_strlcat(confirmation_text,menu_text(5150),sizeof(confirmation_text));
    capture_frame("confirmation-multiline");
    assert(buttons[0].rect.y+buttons[0].rect.h<canvas_h);
    assert(SDL_SetWindowSize(window,2560,1440));button_scale=text_scale=100;
    mainmenu_ui_close(false);
    mainmenu_ui_window_type_set(MM_WINDOW_MAINMENU);
    mainmenu_ui_open();
    SDL_strlcpy(confirmation_text,menu_text(5100),sizeof(confirmation_text));
    capture_frame("confirmation-title");
    SDL_Event event={0};event.type=SDL_EVENT_MOUSE_BUTTON_DOWN;
    event.button.button=SDL_BUTTON_LEFT;event.button.down=true;
    for(int j=0;j<2;j++){
        SDL_FRect r=buttons[j].rect;
        event.button.x=(r.x+r.w/2)*2560/canvas_w;
        event.button.y=(r.y+r.h/2)*1440/canvas_h;
        event.type=SDL_EVENT_MOUSE_BUTTON_DOWN;event.button.down=true;
        assert(handle_event(&event) && pressed_action==450+j);
        SDL_Delay(120);
        event.type=SDL_EVENT_MOUSE_BUTTON_UP;event.button.down=false;
        assert(handle_event(&event) && pending_action==450+j);
        pending_action=-1;
    }
    puts("PASS: localized confirmation dialogs, title and pause menus, large text, held clicks on both actions");
}

int main(int argc,char** argv)
{
    if((argc!=3&&argc!=4)||chdir(argv[1])||access(".map-export-sandbox",R_OK))return 2;
    setvbuf(stdout,NULL,_IONBF,0);
#ifdef _WIN32
    _set_error_mode(_OUT_TO_STDERR);
#endif
    puts("Starting isolated typography capture");
    if(SDL_getenv("ARCANUM_CHECK_GAMEPAD"))SDL_SetHint(SDL_HINT_GAMECONTROLLER_IGNORE_DEVICES_EXCEPT,"0x1209/0xa11c");
    const char* check_video=SDL_getenv("ARCANUM_CHECK_GAMEPAD")?
        (!strcmp(SDL_GetPlatform(),"Windows")?"windows":"x11"):"dummy";
    if(SDL_getenv("ARCANUM_CHECK_GAMEPAD_HEADLESS")) {
        check_video="dummy";
        SDL_SetHint(SDL_HINT_JOYSTICK_ALLOW_BACKGROUND_EVENTS,"1");
    }
    SDL_SetHintWithPriority(SDL_HINT_VIDEO_DRIVER,check_video,SDL_HINT_OVERRIDE);
    SDL_SetHintWithPriority(SDL_HINT_AUDIO_DRIVER,"dummy",SDL_HINT_OVERRIDE);
    SDL_SetHintWithPriority(SDL_HINT_RENDER_DRIVER,"software",SDL_HINT_OVERRIDE);
    highres_config_load();
    TigInitInfo init={0};init.width=1360;init.height=768;init.bpp=32;
    init.texture_width=init.texture_height=2048;init.flags=TIG_INITIALIZE_WINDOWED|TIG_INITIALIZE_NO_SOUND;
    if(SDL_getenv("ARCANUM_CHECK_TUTORIAL_PORTRAIT") || SDL_getenv("ARCANUM_CHECK_TUTORIAL_GAMEPAD")
        || SDL_getenv("ARCANUM_CHECK_MAP_COORDINATES"))init.flags &= ~TIG_INITIALIZE_NO_SOUND;
    init.art_file_path_resolver=name_resolve_path;init.art_id_reset_func=name_normalize_aid;init.sound_file_path_resolver=gsound_resolve_path;
    puts("Initialize TIG");assert(tig_init(&init)==TIG_OK);intgame_set_iso_window_width(init.width);intgame_set_iso_window_height(init.height);
    puts("Initialize game");GameInitInfo game={0};assert(intgame_create_iso_window(&game.iso_window_handle)&&gamelib_init(&game));
    sub_549A70();assert(gameuilib_init(&game)&&gamelib_mod_load("Arcanum")&&gameuilib_mod_load());
    puts("Initialize native interface");gamelib_splash_clear();assert(modern_ui_init());
    printf("Test process %ld, SDL window %u, isolated directory %s\n",(long)getpid(),SDL_GetWindowID(window),argv[1]);

    if(SDL_getenv("ARCANUM_CHECK_SPANISH")){
        assert(!modern_uap_spanish());
        assert(strstr(game_text(stat_name(STAT_STRENGTH)), "Fuerza"));
        const char* agent = modern_house_description(61005);
        assert(agent && !strcmp(agent, "Agente inmobiliario"));
        TigFile* dialogue = tig_file_fopen("dlg/48301_estate_agent.dlg", "rt");
        char line[512];
        assert(dialogue && tig_file_fgets(line, sizeof(line), dialogue));
        assert(strstr(line, "agente inmobiliario"));
        tig_file_fclose(dialogue);
        assert(!strcmp(tr("Niveau maximum","Level cap"),"Nivel máximo"));
        assert(!strcmp(modern_tutorial_dialog_path("dlg\\48874_guide.dlg"),"tutorial\\pack\\48874_guide.dlg"));
        assert(strstr(modern_tutorial_quest_text(1980),"Lobos"));
        mes_file_handle_t books;
        assert(mes_load("mes\\gamebook.mes",&books));
        MesFileEntry entry;
        int long_entries=0;
        assert(mes_find_first(books,&entry));
        do {
            if(strlen(entry.str)>=2000)long_entries++;
        } while(mes_find_next(books,&entry));
        assert(long_entries==13);
        assert(mes_unload(books));
        puts("PASS: Spanish UI, stats, housing, dialogue, guide, journal and 13 full-length book entries");
    }
    capture_dir=argv[2];
    if(argc==4 && !strcmp(argv[3],"--party-fixture"))create_party_fixture();
    else assert(gamelib_load(argc==4?argv[3]:"Slot0002"));
    sub_5412D0();in_game=true;
    intgame_mode_set(INTGAME_MODE_MAIN);
    int64_t pc=player_get_local_pc_obj();object_flags_unset(pc,OF_OFF);
    location_origin_set(obj_field_int64_get(pc,OBJ_F_LOCATION));iso_interface_refresh();

    if(SDL_getenv("ARCANUM_CHECK_EXPERT_COMBAT")){check_expert_combat(pc);return 0;}
    if(SDL_getenv("ARCANUM_CHECK_EXPERT")){check_expert_invitation();return 0;}
    expert_checked=true;expert_invite=false;
    if(SDL_getenv("ARCANUM_CHECK_BARTER")){check_barter(pc);return 0;}
    if(SDL_getenv("ARCANUM_CHECK_TUTORIAL_GAMEPAD")){check_tutorial_gamepad();return 0;}
    if(SDL_getenv("ARCANUM_CHECK_WORLD_EDGES")){check_world_edges();return 0;}
    if(SDL_getenv("ARCANUM_CHECK_CONFIRMATION")){check_confirmation();return 0;}
    if(SDL_getenv("ARCANUM_CHECK_GAMEPAD")){check_gamepad_ui();return 0;}
    if(SDL_getenv("ARCANUM_CHECK_PARTY_HINTS")){check_party_hints();return 0;}
    if(SDL_getenv("ARCANUM_CHECK_NATIVE_MAP_NOTE")){check_native_map_note();return 0;}
    if(SDL_getenv("ARCANUM_CHECK_COMPANIONS")){check_companion_journal();return 0;}
    if(SDL_getenv("ARCANUM_CHECK_MAP_COORDINATES")){check_map_coordinates();return 0;}
    if(SDL_getenv("ARCANUM_CHECK_HUD_HINTS")){check_hud_hints();return 0;}
    if(SDL_getenv("ARCANUM_CHECK_COMBAT_HINTS")){check_combat_hints();return 0;}
    if(SDL_getenv("ARCANUM_CHECK_STAT_COLORS")){check_stat_colors();return 0;}
    if(SDL_getenv("ARCANUM_CHECK_PROGRESSION")){check_progression();return 0;}
    if(SDL_getenv("ARCANUM_CHECK_TUTORIAL_PORTRAIT")){check_tutorial_portrait(pc,argc==4 && !strcmp(argv[3],"--party-fixture"));return 0;}
    if(SDL_getenv("ARCANUM_CHECK_MAINTAINED_SCROLL")){check_maintained_scroll(pc);return 0;}



    const char* portrait_check=SDL_getenv("ARCANUM_CHECK_PORTRAIT");
    if(portrait_check){check_portrait_in_game(pc,portrait_check);return 0;}
    check_large_font();
    check_settings();
    const int scales[]={75,100,125,150};
    for(int s=0;s<4;s++){
        button_scale=text_scale=scales[s];update_geometry();check_labels();
        assert(fonts[0].size==text_size()&&fonts[1].size==text_size());
        assert(fonts[2].size==24*scales[s]/100.0f&&fonts[3].size==30*scales[s]/100.0f);
        assert(fonts[BUTTON_FONT].size==text_size()&&fonts[MENU_BUTTON_FONT].size==text_size());
        char name[80];
        int64_t followers[128];int follower_count=modern_followers_get(followers,128);
        int64_t inspected=follower_count?followers[0]:pc;
        char object_name[MAX_STRING];object_examine(inspected,pc,object_name);object_hover_obj_set(inspected);
        assert(modern_examine_begin(pc,inspected));intgame_examine_object(pc,inspected,object_name);modern_examine_end();
        assert(modern_hover_details());
        snprintf(name,sizeof(name),"hud-%d",scales[s]);capture_frame(name);
        object_hover_obj_set(OBJ_HANDLE_NULL);
        assert(charedit_open(pc,CHAREDIT_MODE_ACTIVE));
        snprintf(name,sizeof(name),"sheet-%d",scales[s]);capture_frame(name);charedit_close();
        logbook_ui_open(pc);assert(journal);
        snprintf(name,sizeof(name),"journal-%d",scales[s]);capture_frame(name);
        if(scales[s]==150) {
            for(int i=0;i<button_count;i++)if(buttons[i].action==103) {
                SDL_FRect r=buttons[i].rect;int w,h;SDL_GetWindowSize(window,&w,&h);
                SDL_WarpMouseInWindow(window,(r.x+r.w/2)*w/canvas_w,(r.y+r.h/2)*h/canvas_h);break;
            }
            capture_frame("journal-overflow-hover");
            assert(!strcmp(button_overflow_hint,game_text(modern_logbook_tab_label(3))));
            SDL_WarpMouseInWindow(window,0,0);
        }
        if(scales[s]==125){
            click_action(203);assert(text_scale==150);capture_frame(NULL);assert(fonts[0].size==30 && fonts[BUTTON_FONT].size==25);
            click_action(202);assert(text_scale==125);
            text_scale=75;load_settings();assert(text_scale==125);
        }
        logbook_ui_close();
        assert(inven_ui_create(pc,OBJ_HANDLE_NULL,INVEN_UI_MODE_INVENTORY));
        snprintf(name,sizeof(name),"inventory-%d",scales[s]);capture_frame(name);inven_ui_destroy();
        if(follower_count){
            dialog_ui_start_dialog(pc,followers[0],1079,0,1);
            assert(modern_dialog_state() && modern_dialog_state()->num_options>0);
            if(modern_dialog_state()){
                snprintf(name,sizeof(name),"dialogue-%d",scales[s]);capture_frame(name);
                assert(dialogue_view.y+dialogue_view.h+16<bottom_bar_rect(0,0,0,0).y);
                dialog_ui_end_dialog(pc,0);
            }
        }
    }
    mainmenu_ui_start(MM_TYPE_IN_PLAY);modern_ui_tick();click_action(502);
    assert(mainmenu_ui_window_type_get()==MM_WINDOW_OPTIONS);capture_frame("graphics-150");
    assert(pad_value_pair(475)==474);
    click_action(474);click_action(474);capture_frame("graphics-split");
    assert(text_scale==150 && button_scale==100 && fonts[BUTTON_FONT].size==20 && fonts[1].size==30);
    click_action(475);assert(button_scale==125 && text_scale==150);
    click_action(426);assert(text_scale==125);
    click_action(426);assert(text_scale==100);
    click_action(426);assert(text_scale==75);capture_frame("graphics-75");
    click_action(428);assert(text_scale==100);
    click_action(427);assert(text_scale==125);
    click_action(427);assert(text_scale==150);
    text_scale=button_scale=75;load_settings();assert(text_scale==150 && button_scale==100);
    capture_frame("graphics-persisted-150");
    click_action(428);assert(text_scale==100);capture_frame("graphics-default");
    click_action(406);assert(modern_options_in_play());
    click_action(477);click_action(478);capture_frame("rules-100");
    assert(modern_progression_rules(false).cap==100 && modern_progression_rules(false).rate==75);
    click_action(477);click_action(478);click_action(478);
    assert(modern_progression_rules(false).cap==0 && modern_progression_rules(false).rate==25);
    assert(modern_progression_rules(true).cap==50 && modern_progression_rules(true).rate==100);
    button_scale=text_scale=150;capture_frame("rules-150");
    click_action(476);click_action(479);
    assert(modern_progression_rules(false).cap==100 && modern_progression_rules(false).rate==50);
    click_action(407);
    /* Check atlas packing and logical bounds at common low/high DPI outputs. */
    const int sizes[][2]={{800,600},{1920,1080},{3840,2160}};
    for(int i=0;i<3;i++) {
        assert(SDL_SetWindowSize(window,sizes[i][0],sizes[i][1]));
        text_scale=150;update_geometry();check_labels();
        for(int f=0;f<FONT_COUNT;f++)assert(fonts[f].texture&&fonts[f].density==density);
        SDL_FRect content=bottom_bar_message_rect();
        assert(content.h>=3*text_size());
        SDL_FRect slot=bottom_bar_rect(536,14,94,94);
        text_scale=75;update_geometry();
        SDL_FRect small=bottom_bar_rect(536,14,94,94);
        assert(!memcmp(&small,&slot,sizeof(slot)) && fonts[BUTTON_FONT].size==30);
        text_scale=150;update_geometry();
        assert(bottom_bar_rect(0,0,BOTTOM_BAR_SOURCE_WIDTH,BOTTOM_BAR_SOURCE_HEIGHT).x>=0);
        char size_name[80];snprintf(size_name,sizeof(size_name),"graphics-%dx%d-150",sizes[i][0],sizes[i][1]);capture_frame(size_name);
        assert(fonts[4].size==63&&fonts[MENU_BUTTON_FONT].size==30);
    }
    /* Inspect the narrowest supported canvas as well as the options screen. */
    assert(SDL_SetWindowSize(window,800,600));text_scale=150;update_geometry();
    mainmenu_ui_close(false);intgame_mode_set(INTGAME_MODE_MAIN);
    logbook_ui_open(pc);capture_frame("journal-800x600-150");logbook_ui_close();
    assert(inven_ui_create(pc,OBJ_HANDLE_NULL,INVEN_UI_MODE_INVENTORY));
    capture_frame("inventory-800x600-150");inven_ui_destroy();
    /* Skip the optional first-run invitations in the disposable fixture. */
    expert_checked=true;expert_invite=false;
    tutorial_checked=true;tutorial_invite=false;
    mainmenu_ui_start(MM_TYPE_DEFAULT);
    mainmenu_ui_close(false);
    mainmenu_ui_window_type_set(MM_WINDOW_MAINMENU);
    mainmenu_ui_open();tig_mouse_show();modern_ui_tick();
    click_action(501);click_action(406);
    assert(!modern_options_in_play() && options_tab==0);
    assert(pad_value_pair(476)==476 && pad_value_pair(479)==478);
    capture_frame("rules-new-game-800x600");
    click_action(477);click_action(478);
    modern_progression_set_rules((ProgressionRules){50,100},true);
    load_settings();modern_progression_reset();
    assert(modern_progression_limit()==100 && modern_progression_rules(false).rate==75);
    modern_progression_set_rules((ProgressionRules){50,100},true);
    button_scale=text_scale=100;save_settings();
    puts("PASS: real font bounds, French/English wrapping, complete hover labels, 75–150%, click holds, persisted preferences and shared reading fonts");
    return 0;
}
