/* Native, portable launcher presentation. Update logic lives in tools/launcher.
 * State is private UTF-8 text; stdout pipes actions and submitted feedback to the launcher. */
#include <SDL3/SDL.h>
#include <SDL3/SDL_main.h>
#define STB_IMAGE_IMPLEMENTATION
#define STBI_ONLY_PNG
#include "stb_image.h"
#define STB_TRUETYPE_IMPLEMENTATION
#include "stb_truetype.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static SDL_Renderer* renderer;
// White Discord symbol from https://discord.com/branding, shared with Win32.
extern const unsigned char modern_discord_png[];
extern const size_t modern_discord_png_size;
static SDL_Texture* discord_icon;
static SDL_FRect discord_button;
enum { FONT_DENSITY = 2, FONT_SIZE = 512 * FONT_DENSITY, FONT_HEIGHT = 19 * FONT_DENSITY, LATIN_FIRST = 0x20, LATIN_EXT_FIRST = 0x0100,
    LATIN_COUNT = LATIN_EXT_FIRST - LATIN_FIRST, LATIN_EXT_COUNT = 0x80,
    CYRILLIC_FIRST = 0x0400, CYRILLIC_COUNT = 0x92 };
/* Match the Modern UI Cyrillic range without repacking the existing Latin glyphs. */
static SDL_Texture *background, *font, *cyrillic_font;
static stbtt_bakedchar glyphs[LATIN_COUNT + LATIN_EXT_COUNT], cyrillic_glyphs[CYRILLIC_COUNT];
static bool latin_extended_present[LATIN_EXT_COUNT], cyrillic_present[CYRILLIC_COUNT];
static char *state, *status_text, *version_text, *heading, *play_text, *auto_text, *notes;
static int percent, automatic, playable, closable = 1, offer, scroll_line, focus_item;
static int packs_tab, feedback_tab, community_available, community_busy, language;
static int picker_tab, picker_index, picker_scroll, picker_enabled, picker_pending;
static char picker_caption[256] = "Game language";
static char picker_status[512], picker_cancel[64] = "Cancel";
/* Match the order of CHROME_LABELS in the Rust state producer. */
enum ChromeLabel {
    LABEL_NEWS, LABEL_FEEDBACKS, LABEL_REMOVE, LABEL_REFRESH,
    LABEL_RELEASES, LABEL_SEND, LABEL_PRIVACY, LABEL_GITHUB, LABEL_COUNT
};
enum { LABEL_LIMIT = 128 };
static const char* chrome_labels[LABEL_COUNT];
static const char* const default_labels[LABEL_COUNT][3] = {
    {"News", "Actualités", "Noticias"},
    {"Feedbacks", "Feedbacks", "Opiniones"},
    {"Remove", "Retirer", "Quitar"},
    {"Refresh", "Actualiser", "Actualizar lista"},
    {"Older releases on GitHub", "Versions plus anciennes sur GitHub", "Versiones anteriores en GitHub"},
    {"Send", "Envoyer", "Enviar"},
    {"Privacy", "Confidentialité", "Privacidad"},
    {"You like it? Star it on GitHub!", "Ça vous plaît ? Une étoile sur GitHub !", "¿Te gusta? ¡Dale una estrella en GitHub!"},
};
enum { MESSAGE = 5, EMAIL, SEND, PRIVACY, GITHUB, DISCORD, FEEDBACK_COUNT = GITHUB + 1 };
static char feedback_text[8001], feedback_email[1025];
static const char* email_label;
static SDL_FRect news_tab={82,303,130,30}, feedback_tab_button={222,303,140,30};
static SDL_FRect email_field, feedback_field, send_button, privacy_button, github_button;
static SDL_FRect play_button, auto_button, language_button, install_button;
static int canvas_w, canvas_h;

static unsigned codepoint(const char** p)
{
    const unsigned char* s=(const unsigned char*)*p;
    unsigned c=*s++;
    if(c>=0xc0 && c<0xe0 && s[0]){c=((c&31)<<6)|(s[0]&63);s++;}
    else if(c>=0xe0 && c<0xf0 && s[0] && s[1]){c=((c&15)<<12)|((s[0]&63)<<6)|(s[1]&63);s+=2;}
    else if(c>=0xf0 && s[0] && s[1] && s[2]){c='?';s+=3;}
    *p=(const char*)s;
    if(c==0x2192)c='>';if(c==0x201c||c==0x201d)c='"';
    if(c==0x2022)c='-';if(c==0x2019)c='\'';if(c==0x2013||c==0x2014)c='-';if(c==0x2026)c='.';
    return c;
}

static const stbtt_bakedchar* glyph(unsigned c, SDL_Texture** atlas, int* index)
{
    if (cyrillic_font && c >= CYRILLIC_FIRST && c < CYRILLIC_FIRST + CYRILLIC_COUNT && cyrillic_present[c - CYRILLIC_FIRST]) {
        if (atlas) *atlas = cyrillic_font;
        if (index) *index = (int)(c - CYRILLIC_FIRST);
        return cyrillic_glyphs;
    }
    if (c < LATIN_FIRST || c >= LATIN_EXT_FIRST + LATIN_EXT_COUNT
        || (c >= LATIN_EXT_FIRST && !latin_extended_present[c - LATIN_EXT_FIRST])) c = '?';
    if (atlas) *atlas = font;
    if (index) *index = (int)(c - LATIN_FIRST);
    return glyphs;
}

static float advance(unsigned c)
{
    int index;
    const stbtt_bakedchar* chars = glyph(c, NULL, &index);
    return chars[index].xadvance / FONT_DENSITY;
}
static float width(const char* text)
{float w=0;while(*text && *text!='\n'){unsigned c=codepoint(&text);w+=advance(c);}return w;}
static void text_scaled(const char* str,float x,float y,SDL_Color color,float scale)
{
    const float origin_x=x;
    x *= FONT_DENSITY;
    SDL_Texture* current_atlas = NULL;
    while(*str && *str!='\n'){
        unsigned c=codepoint(&str);stbtt_aligned_quad q;float baseline=(y+18)*FONT_DENSITY;
        SDL_Texture* atlas;
        int index;
        const stbtt_bakedchar* chars = glyph(c, &atlas, &index);
        if (atlas != current_atlas) {
            SDL_SetTextureColorMod(atlas,color.r,color.g,color.b);SDL_SetTextureAlphaMod(atlas,color.a);
            current_atlas = atlas;
        }
        stbtt_GetBakedQuad(chars,FONT_SIZE,FONT_SIZE,index,&x,&baseline,&q,1);
        SDL_FRect src={q.s0*FONT_SIZE,q.t0*FONT_SIZE,(q.s1-q.s0)*FONT_SIZE,(q.t1-q.t0)*FONT_SIZE};
        SDL_FRect dst={q.x0/FONT_DENSITY,q.y0/FONT_DENSITY,(q.x1-q.x0)/FONT_DENSITY,(q.y1-q.y0)/FONT_DENSITY};
        if(scale<1) {
            dst.x=origin_x+(dst.x-origin_x)*scale;dst.y=y+(dst.y-y)*scale;
            dst.w*=scale;dst.h*=scale;
        }
        SDL_RenderTexture(renderer,atlas,&src,&dst);
    }
}
static void text(const char* str,float x,float y,SDL_Color color)
{
    text_scaled(str,x,y,color,1);
}
static void fill(SDL_FRect r,SDL_Color c){SDL_SetRenderDrawColor(renderer,c.r,c.g,c.b,c.a);SDL_RenderFillRect(renderer,&r);}
static float caption_center(const char* label)
{
    float top=0,bottom=0;
    while(*label) {
        int index;
        const stbtt_bakedchar* chars=glyph(codepoint(&label),NULL,&index);
        const stbtt_bakedchar* g=&chars[index];
        if(g->x1>g->x0 && g->y1>g->y0) {
            if(g->yoff<top) top=g->yoff;
            float last=g->yoff+g->y1-g->y0;
            if(last>bottom) bottom=last;
        }
    }
    return 18+(top+bottom)/(2*FONT_DENSITY);
}
static void draw_button(SDL_FRect r,const char* label,int focused,int enabled,float label_width,float scale)
{
    fill(r,(SDL_Color){44,34,21,255});SDL_SetRenderDrawColor(renderer,156,130,92,255);SDL_RenderRect(renderer,&r);
    // Center fitted ink, not the legacy line offset (which can put
    // descenders over the bottom of the small button's focus ring).
    float center=scale<1?caption_center(label):11;
    text_scaled(label,r.x+(r.w-label_width*scale)/2,r.y+(r.h-2*center*scale)/2,
        enabled?(SDL_Color){241,206,159,255}:(SDL_Color){115,112,103,255},scale);
    if(focused){r.x+=4;r.y+=4;r.w-=8;r.h-=8;SDL_RenderRect(renderer,&r);}
}
static void button(SDL_FRect r,const char* label,int focused,int enabled)
{
    draw_button(r,label,focused,enabled,width(label),1);
}
static void action(const char* name){puts(name);fflush(stdout);}
static int inside(SDL_FRect r,float x,float y){return x>=r.x&&x<r.x+r.w&&y>=r.y&&y<r.y+r.h;}
static const char* default_chrome_label(enum ChromeLabel label)
{
    return default_labels[label][language == 2 ? 2 : language ? 1 : 0];
}
static const char* chrome_label(enum ChromeLabel label)
{
    return chrome_labels[label] ? chrome_labels[label] : default_chrome_label(label);
}

enum { CHROME_LABEL_PADDING = 6 };
static float chrome_label_scale(SDL_FRect rect,enum ChromeLabel label,float label_width)
{
    float space=rect.w-2*CHROME_LABEL_PADDING;
    // Keep stock labels at their original size. Fit the full translated
    // caption inside the same control and its existing keyboard focus ring.
    if(label_width>space && strcmp(chrome_label(label),default_chrome_label(label)))
        return space/label_width;
    return 1;
}
static void chrome_button(SDL_FRect rect,enum ChromeLabel label,int focused,int enabled)
{
    const char* caption=chrome_label(label);
    float label_width=width(caption);
    draw_button(rect,caption,focused,enabled,label_width,chrome_label_scale(rect,label,label_width));
}

static void read_chrome_labels(char* header)
{
    static const char prefix[] = "\tlabels-v1\t";
    memset(chrome_labels, 0, sizeof(chrome_labels));
    char* field = strchr(header, '\t');
    if (!field || strncmp(field, prefix, sizeof(prefix) - 1) != 0) return;
    field += sizeof(prefix) - 1;
    const char* next_labels[LABEL_COUNT] = {0};
    for (int i = 0; i < LABEL_COUNT; ++i) {
        char* end = strchr(field, '\t');
        if ((end != NULL) != (i < LABEL_COUNT - 1)) return;
        if (end) *end = 0;
        if (strlen(field) > LABEL_LIMIT || strchr(field, '\r')) return;
        for (const char* scan = field; *scan;) {
            const char* before = scan;
            if (SDL_StepUTF8(&scan, NULL) == SDL_INVALID_UNICODE_CODEPOINT && scan == before + 1)
                return;
        }
        if (*field) next_labels[i] = field;
        if (end) field = end + 1;
    }
    memcpy(chrome_labels, next_labels, sizeof(chrome_labels));
}

static void read_picker(const char* path)
{
    char sidecar[4096];
    if (snprintf(sidecar, sizeof(sidecar), "%s.language", path) >= (int)sizeof(sidecar)) return;
    size_t size;
    char* data = SDL_LoadFile(sidecar, &size);
    if (!data || size >= 4096) { SDL_free(data); return; }
    char* header = data;
    char* title = strchr(header, '\n');
    char* status = title ? strchr(title + 1, '\n') : NULL;
    char* cancel = status ? strchr(status + 1, '\n') : NULL;
    if (title && status && cancel) {
        *title++ = 0;
        *status++ = 0;
        *cancel++ = 0;
        int enabled, pending;
        if (sscanf(header, "%d %d", &enabled, &pending) == 2) {
            picker_enabled = enabled;
            picker_pending = pending;
            SDL_strlcpy(picker_caption, title, sizeof(picker_caption));
            SDL_strlcpy(picker_status, status, sizeof(picker_status));
            SDL_strlcpy(picker_cancel, cancel, sizeof(picker_cancel));
        }
    }
    SDL_free(data);
}

#include "notes.h"

static void read_state(const char* path)
{
    read_picker(path);
    size_t length=0;char* data=SDL_LoadFile(path,&length);if(!data||length>4*1024*1024){SDL_free(data);return;}
    if(state && strcmp(state,data)==0){SDL_free(data);return;}
    /* Keep an untouched copy for change detection; publish only a complete
     * state and keep its strings alive as one generation. */
    static char* parsed;
    char* next = SDL_strdup(data);
    if (!next) { SDL_free(data); return; }
    char* fields[7];
    char* cursor = next;
    for (int i = 0; i < 6; ++i) {
        fields[i] = cursor;
        char* newline = strchr(cursor, '\n');
        if (!newline) { SDL_free(next); SDL_free(data); return; }
        *newline = 0;
        cursor = newline + 1;
    }
    fields[6] = cursor;
    char a[8], p[8], c[8];
    int next_percent, next_offer=0, next_tab=0, next_available=0, next_busy=0, next_language=0;
    if (sscanf(fields[0], "%d %7s %7s %7s %d %d %d %d %d", &next_percent, a, p, c, &next_offer,
        &next_tab, &next_available, &next_busy, &next_language) < 4) {
        SDL_free(next);
        SDL_free(data);
        return;
    }
    SDL_free(state); state = data;
    if (notes && !feedback_tab && !picker_tab && next_tab == 0 && strcmp(notes, fields[6])) scroll_line = 0;
    SDL_free(parsed); parsed = next;
    read_note_styles(next_tab == 0 ? fields[0] : "", fields[6]);
    read_chrome_labels(fields[0]);
    if (offer != next_offer || packs_tab != (next_tab == 2)) {scroll_line=0;focus_item=0;}
    if(picker_tab!=(next_tab==3)){picker_scroll=picker_index=0;focus_item=2;}
    percent=next_percent;offer=next_offer;packs_tab=next_tab==2;picker_tab=next_tab==3;feedback_tab=next_tab==1;
    community_available=next_available;community_busy=next_busy;language=next_language;
    automatic=strcmp(a,"true")==0;playable=strcmp(p,"true")==0;closable=strcmp(c,"true")==0;
    status_text=fields[1];version_text=fields[2];heading=fields[3];play_text=fields[4];auto_text=fields[5];notes=fields[6];
    measure_notes(false);
    if (feedback_tab) {
        char* label = strchr(notes, '\n');
        email_label = label ? label + 1 : "";
    }
}
static SDL_FRect pack_buttons[5], releases_button;
static const char* pack_actions[]={"previous","next","apply","remove","refresh"};

// Window points keep the text at a stable size across Retina and standard
// displays. Only scale down when the original layout cannot fit.
static bool update_layout(SDL_Window* window)
{
    int w, h;
    if (!SDL_GetWindowSize(window,&w,&h)) return false;
    int width = SDL_max(900, SDL_min(w, (h*45+15)/31));
    int height = (width*31+22)/45;
    if (canvas_w == width && canvas_h == height) return true;
    if (!SDL_SetRenderLogicalPresentation(renderer,width,height,SDL_LOGICAL_PRESENTATION_LETTERBOX))
        return false;
    canvas_w = width;
    canvas_h = height;
    int dx = width - 900, dy = height - 620;
    note_panel.w = 736 + dx;
    note_panel.h = 138 + dy;
    note_rows = (note_panel.h - 6) / NOTE_PITCH;
    measure_notes(true);

    discord_button = (SDL_FRect){442+dx,33,34,28};
    language_button = (SDL_FRect){486+dx,33,331,28};
    play_button = (SDL_FRect){562+dx,525+dy,256,42};
    auto_button = (SDL_FRect){82,530+dy,430,32};
    install_button = (SDL_FRect){82,525+dy,210,42};
    releases_button = (SDL_FRect){82+dx/2,489+dy,736,26};
    static const int pack_x[] = {82,151,220,430,600};
    static const int pack_w[] = {61,61,202,162,218};
    for (int i=0;i<5;i++)
        pack_buttons[i] = (SDL_FRect){pack_x[i]+dx/2,489+dy,pack_w[i],26};
    feedback_field = (SDL_FRect){82,343,736+dx,78+dy};
    email_field = (SDL_FRect){370,427+dy,448+dx,26};
    send_button = (SDL_FRect){608+dx,489+dy,210,26};
    privacy_button = (SDL_FRect){82,489+dy,150,26};
    github_button = (SDL_FRect){244+dx/2,489+dy,350,26};
    return true;
}

// Stretch only the dark gaps in the artwork. Keep the title, ornaments
// and frame corners at their original size.
static void draw_background(void)
{
    if (canvas_w == 900) {
        SDL_RenderTexture(renderer,background,NULL,NULL);
        return;
    }
    int dx = canvas_w-900, dy = canvas_h-620;
    const int sx[] = {0,245,264,646,685,900};
    const int sy[] = {0,350,555,620};
    const int x[] = {0,245,264+dx/2,646+dx/2,685+dx,canvas_w};
    const int y[] = {0,350,555+dy,canvas_h};
    float w,h;
    SDL_GetTextureSize(background,&w,&h);
    for (int j=0;j<3;j++) {
        for (int i=0;i<5;i++) {
            SDL_FRect src = {sx[i]*w/900,sy[j]*h/620,(sx[i+1]-sx[i])*w/900,(sy[j+1]-sy[j])*h/620};
            SDL_FRect dst = {x[i],y[j],x[i+1]-x[i],y[j+1]-y[j]};
            SDL_RenderTexture(renderer,background,&src,&dst);
        }
    }
}

enum { PICKER_VISIBLE = 11, PICKER_STATE_WIDTH = 144, PICKER_PADDING = 8 };
static SDL_FRect picker_row(int row)
{
    return (SDL_FRect){language_button.x - 74, 63 + 27 * row, 405, 27};
}

static const char* picker_line(int index)
{
    const char* line = notes;
    while (line && *line && index-- > 0) {
        line = strchr(line, '\n');
        if (line) ++line;
    }
    return line && *line ? line : NULL;
}

static int picker_count(void)
{
    int n = 0;
    for (const char* row = notes; row && *row; ++n) {
        row = strchr(row, '\n');
        if (row) ++row;
    }
    return n;
}

static void picker_move(int offset)
{
    int n = picker_count();
    picker_index = SDL_clamp(picker_index + offset, 0, n > 0 ? n - 1 : 0);
    if (picker_index < picker_scroll) picker_scroll = picker_index;
    if (picker_index >= picker_scroll + PICKER_VISIBLE) picker_scroll = picker_index - PICKER_VISIBLE + 1;
}

static void picker_choose(int index)
{
    const char* line = picker_line(index);
    if (!line) return;
    const char* end = strchr(line, '\n');
    const char* tab = strchr(line, '\t');
    char cmd[48];
    if (!tab || (end && tab > end) || tab - line >= (int)sizeof(cmd)) return;
    memcpy(cmd, line, (size_t)(tab - line));
    cmd[tab - line] = 0;
    if (strcmp(cmd, "language") == 0 || SDL_strncmp(cmd, "pick:local:", 11) == 0
        || SDL_strncmp(cmd, "pick:download:", 14) == 0
        || SDL_strncmp(cmd, "pick:info:", 10) == 0) action(cmd);
}

static void picker_field(char* out, size_t capacity, const char* start, const char* end)
{
    size_t length = SDL_min((size_t)(end - start), capacity - 1);
    while (length && ((unsigned char)start[length] & 0xc0) == 0x80) --length;
    memcpy(out, start, length);
    out[length] = 0;
}

static void fit_picker_name(char* name, size_t capacity, float available)
{
    static const char ellipsis[] = "...";
    if (width(name) <= available) return;
    float remaining = available - width(ellipsis);
    const char* end = name;
    while (*end) {
        const char* next = end;
        remaining -= advance(codepoint(&next));
        if (remaining < 0 || (size_t)(next - name) + sizeof(ellipsis) > capacity) break;
        end = next;
    }
    memcpy(name + (end - name), ellipsis, sizeof(ellipsis));
}

static SDL_Rect picker_state_clip(SDL_FRect row)
{
    return (SDL_Rect){(int)(row.x + row.w - PICKER_STATE_WIDTH - PICKER_PADDING),
        (int)row.y + 2, PICKER_STATE_WIDTH, (int)row.h - 4};
}

static void draw_picker(void)
{
    if (!picker_tab) return;
    if (!notes || !*notes) {
        button(picker_row(0), heading && *heading ? heading : "Checking languages...", 0, 0);
        return;
    }
    picker_move(0);
    for (int i = 0; i < PICKER_VISIBLE; ++i) {
        const char* line = picker_line(i + picker_scroll);
        if (!line) break;
        const char* end = strchr(line, '\n');
        const char* tab = strchr(line, '\t');
        if (!tab || (end && tab > end)) continue;
        ++tab;
        if (!end) end = line + strlen(line);
        const char* separator = memchr(tab, '\t', (size_t)(end - tab));
        char label[256], state[128];
        picker_field(label, sizeof(label), tab, separator ? separator : end);
        picker_field(state, sizeof(state), separator ? separator + 1 : end, end);
        SDL_FRect row = picker_row(i);
        SDL_Rect clip = {(int)row.x, (int)row.y, (int)row.w, (int)row.h};
        int focused = i + picker_scroll == picker_index;
        SDL_SetRenderClipRect(renderer, &clip);
        if (!*state) {
            // Accept the old single-field row, and center the Manage entry.
            fit_picker_name(label, sizeof(label), row.w - 2 * PICKER_PADDING);
            button(row, label, focused, 1);
        } else {
            const SDL_Color gold = {241,206,159,255};
            SDL_Rect state_clip = picker_state_clip(row);
            SDL_Rect name_clip = {clip.x + PICKER_PADDING, state_clip.y,
                state_clip.x - clip.x - 2 * PICKER_PADDING, state_clip.h};
            const float top = row.y + (row.h - 22) / 2;
            button(row, "", focused, 1);
            SDL_SetRenderClipRect(renderer, &name_clip);
            fit_picker_name(label, sizeof(label), (float)name_clip.w - 2);
            text(label, (float)name_clip.x, top, gold);
            SDL_SetRenderClipRect(renderer, &state_clip);
            float natural = width(state);
            float scale = natural > state_clip.w - 2 ? (state_clip.w - 2) / natural : 1;
            text_scaled(state, state_clip.x + state_clip.w - 1 - natural * scale, top, gold, scale);
        }
        SDL_SetRenderClipRect(renderer, NULL);
    }
}

static void draw(void)
{
    SDL_SetRenderDrawColor(renderer,0,0,0,255);SDL_RenderClear(renderer);
    draw_background();
    int dx = canvas_w-900, dy = canvas_h-620;
    SDL_Color gold={241,206,159,255},muted={158,153,131,255};
    if(status_text)text(status_text,(canvas_w-width(status_text))/2,242,gold);
    fill((SDL_FRect){80,282,740+dx,5},(SDL_Color){60,48,38,255});if(percent>0)fill((SDL_FRect){80,282,(740+dx)*(percent>100?100:percent)/100.0f,5},(SDL_Color){193,153,97,255});
    chrome_button(news_tab,LABEL_NEWS,focus_item==3,1);chrome_button(feedback_tab_button,LABEL_FEEDBACKS,focus_item==4,1);
    if(picker_tab) {
        fill((SDL_FRect){82,343,note_panel.w,note_panel.h},(SDL_Color){23,17,12,255});
    } else if(packs_tab){
        draw_notes();
        const char* labels[]={"<",">",heading};
        for(int i=0;i<3;i++)button(pack_buttons[i],labels[i],focus_item==5+i,closable);
        chrome_button(pack_buttons[3],LABEL_REMOVE,focus_item==8,closable);
        chrome_button(pack_buttons[4],LABEL_REFRESH,focus_item==9,closable);
    }else if(!feedback_tab){SDL_Rect heading_clip={382,303,436+dx,30};SDL_SetRenderClipRect(renderer,&heading_clip);if(heading)text(heading,382,308,muted);SDL_SetRenderClipRect(renderer,NULL);draw_notes();chrome_button(releases_button,LABEL_RELEASES,focus_item==5,1);}else {
        fill(feedback_field,(SDL_Color){23,17,12,255});SDL_Rect clip={82,343,736+dx,78+dy};SDL_SetRenderClipRect(renderer,&clip);
        int visible = (int)feedback_field.h/23;
        int lines=0;float measure=92;for(const char* q=feedback_text;*q;){if(*q=='\n'){q++;measure=92;lines++;continue;}unsigned c=codepoint(&q);if(measure+advance(c)>800+dx){measure=92;lines++;}measure+=advance(c);}
        float x=92,y=347-SDL_max(0,lines+1-visible)*23;for(const char* q=feedback_text;*q;){if(*q=='\n'){q++;x=92;y+=23;continue;}const char* previous=q;unsigned c=codepoint(&q);if(x+advance(c)>800+dx){x=92;y+=23;}char letter[8]={0};memcpy(letter,previous,(size_t)(q-previous));text(letter,x,y,gold);x+=advance(c);}
        if(focus_item==MESSAGE)fill((SDL_FRect){x,y+2,1,20},gold);
        clip=(SDL_Rect){82,427+dy,284,26};
        SDL_SetRenderClipRect(renderer,&clip);
        text(email_label,82,428+dy,gold);
        SDL_SetRenderClipRect(renderer,NULL);
        fill(email_field,(SDL_Color){23,17,12,255});
        clip=(SDL_Rect){376,427+dy,436+dx,26};
        SDL_SetRenderClipRect(renderer,&clip);
        float length=width(feedback_email);
        x=SDL_min(376,810+dx-length);
        text(feedback_email,x,428+dy,gold);
        if(focus_item==EMAIL)fill((SDL_FRect){x+length,430+dy,1,20},gold);
        clip=(SDL_Rect){82,458+dy,736+dx,28};
        SDL_SetRenderClipRect(renderer,&clip);
        if(notes)text(notes,82,458+dy,muted);
        SDL_SetRenderClipRect(renderer,NULL);
        chrome_button(send_button,LABEL_SEND,focus_item==SEND,community_available&&!community_busy);
        chrome_button(privacy_button,LABEL_PRIVACY,focus_item==PRIVACY,1);
        chrome_button(github_button,LABEL_GITHUB,focus_item==GITHUB,1);
    }
    if (discord_icon) {
        button(discord_button, "", focus_item == DISCORD, 1);
        SDL_FRect icon = {discord_button.x + 7, discord_button.y + 6, 20, 15};
        SDL_RenderTexture(renderer, discord_icon, NULL, &icon);
    }
    button(play_button,play_text?play_text:"Play",focus_item==0,playable);button(language_button,picker_pending?picker_cancel:picker_caption,focus_item==2,picker_pending||picker_enabled);
    if(*picker_status && !picker_tab) {
        SDL_Rect clip={82,208,736+dx,28};SDL_SetRenderClipRect(renderer,&clip);
        text(picker_status,SDL_max(82,(canvas_w-width(picker_status))/2),210,muted);SDL_SetRenderClipRect(renderer,NULL);
    }
    draw_picker();
    if(offer)button(install_button,auto_text?auto_text:"Install",focus_item==1,1);else {
    fill((SDL_FRect){82,540+dy,14,14},(SDL_Color){50,41,28,255});SDL_SetRenderDrawColor(renderer,193,153,97,255);SDL_FRect box={82,540+dy,14,14};SDL_RenderRect(renderer,&box);if(automatic)text("x",84,535+dy,gold);
    if(auto_text)text(auto_text,104,535+dy,focus_item==1?gold:muted);}if(version_text)text(version_text,80,578+dy,muted);
}

/* Check mode compares visible pixels, not only successful SDL calls. */
static bool report_render(bool check_fit, bool check_picker_layout)
{
    SDL_Surface* pixels = SDL_RenderReadPixels(renderer, NULL);
    if (!pixels) return false;
    SDL_Surface* rgba = SDL_ConvertSurface(pixels, SDL_PIXELFORMAT_RGBA32);
    SDL_DestroySurface(pixels);
    if (!rgba) return false;
    Uint32 hash=2166136261u, guard=2166136261u, picker_hash=2166136261u;
    SDL_FRect viewport;
    if((check_fit || check_picker_layout) && !SDL_GetRenderLogicalPresentationRect(renderer,&viewport)) {
        SDL_DestroySurface(rgba);
        return false;
    }
    SDL_Rect state_column = picker_state_clip(picker_row(0));
    const SDL_FRect state_area = {(float)state_column.x,(float)state_column.y,
        (float)state_column.w,(float)state_column.h};
    for (int y = 0; y < rgba->h; y++) {
        const unsigned char* row = (const unsigned char*)rgba->pixels + y*rgba->pitch;
        for (int x = 0; x < rgba->w*4; x++) {
            hash=(hash^row[x])*16777619u;
            if(check_fit || check_picker_layout) {
                const float logical_x=(x/4+.5f-viewport.x)*900/viewport.w;
                const float logical_y=(y+.5f-viewport.y)*620/viewport.h;
                const SDL_FRect interior={privacy_button.x+1,privacy_button.y+1,privacy_button.w-2,privacy_button.h-2};
                if(check_fit && !inside(interior,logical_x,logical_y)) guard=(guard^row[x])*16777619u;
                if(check_picker_layout && inside(state_area,logical_x,logical_y))
                    picker_hash=(picker_hash^row[x])*16777619u;
            }
        }
    }
    SDL_DestroySurface(rgba);
    printf("PASS: launcher background, UTF-8 text, notes and controls rendered (%08x), status width %.2f", (unsigned)hash, width(status_text));
    if(check_fit) {
        float natural=width(chrome_label(LABEL_PRIVACY));
        printf(", privacy %.2f fitted %.2f guard %08x",natural,
            natural*chrome_label_scale(privacy_button,LABEL_PRIVACY,natural),(unsigned)guard);
    }
    if(check_picker_layout) printf(", picker state %08x",(unsigned)picker_hash);
    puts("");
    return true;
}
static bool picker_event(const SDL_Event* event)
{
    if (!picker_tab) return false;
    switch (event->type) {
    case SDL_EVENT_MOUSE_WHEEL:
        picker_move(event->wheel.y > 0 ? -3 : 3);
        return true;
    case SDL_EVENT_MOUSE_BUTTON_UP:
        if (event->button.button == SDL_BUTTON_LEFT) {
            for (int i = 0; i < PICKER_VISIBLE && picker_line(i + picker_scroll); ++i) {
                if (inside(picker_row(i), event->button.x, event->button.y)) {
                    picker_choose(i + picker_scroll);
                    return true;
                }
            }
            action("close-picker");
        }
        return true;
    case SDL_EVENT_KEY_DOWN:
        switch (event->key.key) {
        case SDLK_ESCAPE: action("close-picker"); break;
        case SDLK_UP: picker_move(-1); break;
        case SDLK_DOWN: picker_move(1); break;
        case SDLK_PAGEUP: picker_move(-PICKER_VISIBLE); break;
        case SDLK_PAGEDOWN: picker_move(PICKER_VISIBLE); break;
        case SDLK_TAB: picker_move(event->key.mod & SDL_KMOD_SHIFT ? -1 : 1); break;
        case SDLK_RETURN: case SDLK_SPACE: picker_choose(picker_index); break;
        }
        return true;
    default: return false;
    }
}

static void activate_language(void)
{
    if (picker_pending) action("cancel-picker");
    else if (picker_enabled) action("game-language");
}

static bool language_event(const SDL_Event* event)
{
    if (event->type == SDL_EVENT_KEY_DOWN && event->key.repeat) {
        SDL_Keycode key = event->key.key;
        /* A rendered state change does not turn a held key into a new
         * activation or dismissal. Keep navigation autorepeat. */
        if (key == SDLK_ESCAPE || ((picker_tab || focus_item == 2) &&
            (key == SDLK_RETURN || key == SDLK_SPACE))) return true;
    }
    if (picker_event(event)) return true;
    if (event->type == SDL_EVENT_KEY_DOWN && focus_item == 2 &&
        (event->key.key == SDLK_RETURN || event->key.key == SDLK_SPACE)) {
        activate_language();
        return true;
    }
    return false;
}

/* Headless input probe uses the same event handler as the displayed launcher. */
static bool probe_picker_input(void)
{
    if (!picker_tab || picker_count() != 6 || !picker_enabled) return false;
    focus_item = 2;
    picker_tab = 0;
    SDL_Event e = {.type = SDL_EVENT_KEY_DOWN};
    e.key.key = SDLK_RETURN;
    if (!language_event(&e)) return false; /* Open with a fresh press. */
    picker_tab = 1;
    e.key.repeat = true;
    if (!language_event(&e)) return false; /* Still holding Return: do not choose the original edition. */
    e.key.key = SDLK_SPACE;
    if (!language_event(&e)) return false;
    e.key.key = SDLK_DOWN;
    for (int i = 0; i < 3; ++i) if (!language_event(&e)) return false; /* Navigation repeats. */
    e.key.key = SDLK_RETURN;
    e.key.repeat = false;
    if (!language_event(&e)) return false;
    e = (SDL_Event){.type = SDL_EVENT_MOUSE_BUTTON_UP};
    e.button.button = SDL_BUTTON_LEFT;
    SDL_FRect ru = picker_row(2);
    e.button.x = ru.x + ru.w / 2;
    e.button.y = ru.y + ru.h / 2;
    if (!language_event(&e)) return false;
    e = (SDL_Event){.type = SDL_EVENT_KEY_DOWN};
    e = (SDL_Event){.type = SDL_EVENT_MOUSE_BUTTON_UP};
    e.button.button = SDL_BUTTON_LEFT;
    SDL_FRect fr = picker_row(4);
    e.button.x = fr.x + fr.w / 2;
    e.button.y = fr.y + fr.h / 2;
    if (!language_event(&e)) return false;
    e = (SDL_Event){.type = SDL_EVENT_KEY_DOWN};
    e.key.key = SDLK_ESCAPE;
    if (!language_event(&e)) return false;
    picker_tab = 0;
    e.key.repeat = true;
    if (!language_event(&e)) { /* Main loop would interpret this as Quit. */
        action("unexpected-held-escape");
    }
    e.key.key = SDLK_RETURN;
    if (!language_event(&e)) return false; /* Do not reopen from held activation. */
    picker_pending = 1;
    e.key.key = SDLK_SPACE;
    if (!language_event(&e)) return false; /* Do not cancel from held activation. */
    e.key.repeat = false;
    return language_event(&e); /* A fresh press can still cancel. */
}

static void append_feedback(const char* input)
{
    char* field = focus_item == EMAIL ? feedback_email : feedback_text;
    size_t capacity = focus_item == EMAIL ? sizeof(feedback_email) : sizeof(feedback_text);
    size_t n = strlen(field), add = strlen(input);
    if (focus_item == EMAIL && strpbrk(input, "\r\n")) return;
    if (add < capacity - n) memcpy(field + n, input, add + 1);
}

static bool feedback_event(const SDL_Event* event)
{
    if (!feedback_tab || (focus_item != MESSAGE && focus_item != EMAIL)) return false;
    if (event->type == SDL_EVENT_TEXT_INPUT) {
        append_feedback(event->text.text);
        return true;
    }
    if (event->type != SDL_EVENT_KEY_DOWN) return false;
    switch (event->key.key) {
    case SDLK_V:
        if (!(event->key.mod & (SDL_KMOD_CTRL | SDL_KMOD_GUI))) return false;
        if (!event->key.repeat) {
            char* pasted = SDL_GetClipboardText();
            if (pasted) append_feedback(pasted);
            SDL_free(pasted);
        }
        return true;
    case SDLK_BACKSPACE: {
        char* field = focus_item == EMAIL ? feedback_email : feedback_text;
        size_t n = strlen(field);
        if (n) {
            do { --n; } while (n && ((unsigned char)field[n] & 0xc0) == 0x80);
            field[n] = 0;
        }
        return true;
    }
    case SDLK_RETURN:
        if (focus_item == MESSAGE) append_feedback("\n");
        return true;
    case SDLK_SPACE:
        return true;
    default:
        return false;
    }
}

static void write_hex(const char* field)
{
    for (const unsigned char* p=(const unsigned char*)field; *p; ++p) printf("%02x", *p);
}

static void community_action(int item,const char* path,SDL_Window* window)
{
    if(item==DISCORD){action("discord");return;}
    if(item==3){action("news");return;}if(item==4){action("feedback");return;}
    if(packs_tab){if(item>=5&&item<10&&closable)action(pack_actions[item-5]);return;}
    if(!feedback_tab){if(item==5)action("releases");return;}
    if(item==GITHUB){action("github");return;}
    if(item==SEND && community_available && !community_busy){
        fputs("feedback:",stdout);
        write_hex(feedback_text);
        if (*feedback_email) {
            putchar(':');
            write_hex(feedback_email);
        }
        puts("");
        fflush(stdout);
        return;
    }
    if(item==PRIVACY){
        char notice_path[4096];snprintf(notice_path,sizeof(notice_path),"%s.privacy",path);char* notice=SDL_LoadFile(notice_path,NULL);if(!notice)return;
        SDL_ShowSimpleMessageBox(SDL_MESSAGEBOX_INFORMATION,chrome_label(LABEL_PRIVACY),notice,window);
        SDL_free(notice);
    }
}
static bool latin_extended_widths_fit(const stbtt_fontinfo* info)
{
    float scale = stbtt_ScaleForPixelHeight(info, FONT_HEIGHT);
    for (int i = 0; i < LATIN_EXT_COUNT; i++) {
        int left, right;
        stbtt_GetCodepointBitmapBox(info, LATIN_EXT_FIRST + i, scale, scale, &left, NULL, &right, NULL);
        // The stb row packer requires a glyph and its left margin to fit on an empty row.
        if (right - left >= FONT_SIZE - 1) return false;
    }
    return true;
}

static SDL_Texture* font_atlas(const void* data, int first, int count, stbtt_bakedchar* chars)
{
    unsigned char* bitmap = calloc(FONT_SIZE * FONT_SIZE, 1);
    unsigned char* rgba = malloc(FONT_SIZE * FONT_SIZE * 4);
    SDL_Texture* atlas = NULL;
    if (bitmap && rgba && stbtt_BakeFontBitmap(data, 0, FONT_HEIGHT, bitmap, FONT_SIZE, FONT_SIZE, first, count, chars) > 0) {
        for (int i = 0; i < FONT_SIZE * FONT_SIZE; i++) {
            rgba[i*4] = rgba[i*4+1] = rgba[i*4+2] = 255;
            rgba[i*4+3] = bitmap[i];
        }
        SDL_Surface* surface = SDL_CreateSurfaceFrom(FONT_SIZE, FONT_SIZE, SDL_PIXELFORMAT_RGBA32, rgba, FONT_SIZE*4);
        if (surface) {
            atlas = SDL_CreateTextureFromSurface(renderer, surface);
            SDL_DestroySurface(surface);
            if (atlas) SDL_SetTextureBlendMode(atlas, SDL_BLENDMODE_BLEND);
        }
    }
    free(bitmap);
    free(rgba);
    return atlas;
}

static bool probe_resize(SDL_Window* window)
{
    float low,high;
    if (!SDL_GetWindowAspectRatio(window,&low,&high) || low!=45.f/31.f || low!=high) return false;
    int rows = note_rows, width = note_panel.w, lines = note_scroll_max + rows;
    SDL_Rect sample = {94,345,200,NOTE_PITCH};
    draw();
    SDL_Surface* before = SDL_RenderReadPixels(renderer,&sample);
    if (!before) return false;
    if (!SDL_SetWindowSize(window,1350,930) || !SDL_SyncWindow(window)
        || !update_layout(window) || !note_scroll_max || note_scroll_max + note_rows >= lines) {
        SDL_DestroySurface(before);
        return false;
    }
    draw();
    SDL_Surface* after = SDL_RenderReadPixels(renderer,&sample);
    bool same = after && before->format == after->format && before->w == after->w && before->h == after->h;
    for (int i=0;same && i<before->h;i++) {
        same = !memcmp((Uint8*)before->pixels+i*before->pitch,(Uint8*)after->pixels+i*after->pitch,
            before->w*SDL_BYTESPERPIXEL(before->format));
    }
    SDL_DestroySurface(before);
    SDL_DestroySurface(after);
    if (!same) return false;
    // A round trip through a narrower layout must keep the same passage visible.
    scroll_line = 4;
    draw();
    size_t anchor = note_anchor;
    if (!SDL_SetWindowSize(window,900,620) || !SDL_SyncWindow(window) || !update_layout(window)) return false;
    draw();
    if (!SDL_SetWindowSize(window,1350,930) || !SDL_SyncWindow(window) || !update_layout(window)
        || scroll_line != 4 || note_anchor != anchor) return false;
    scroll_line = 0;
    draw();
    SDL_Event events[] = {
        {.button={.type=SDL_EVENT_MOUSE_BUTTON_DOWN,.button=SDL_BUTTON_LEFT,.x=1259,.y=351}},
        {.motion={.type=SDL_EVENT_MOUSE_MOTION,.x=1259,.y=783}},
        {.button={.type=SDL_EVENT_MOUSE_BUTTON_UP,.button=SDL_BUTTON_LEFT,.x=1259,.y=783}},
        {.button={.type=SDL_EVENT_MOUSE_BUTTON_UP,.button=SDL_BUTTON_LEFT,.x=1140,.y=856}},
    };
    for (size_t i=0; i<SDL_arraysize(events); i++) {
        events[i].window.windowID = SDL_GetWindowID(window);
        if (!SDL_PushEvent(&events[i])) return false;
    }
    fprintf(stderr,"rows %d -> %d, width %d -> %d, same text pixels\n",rows,note_rows,width,note_panel.w);
    return true;
}

int main(int argc,char** argv)
{
    bool check_resize = argc==5 && strcmp(argv[4],"--check-resize")==0;
    bool check_picker = argc==5 && strcmp(argv[4],"--check-picker")==0;
    bool check_picker_layout = argc==5 && strcmp(argv[4],"--check-picker-layout")==0;
    bool check_discord = argc==5 && strcmp(argv[4],"--check-discord")==0;
    bool check_feedback = argc==5 && strcmp(argv[4],"--check-feedback")==0;
    bool fit = argc>=6 && strcmp(argv[4],"--check-label-fit")==0;
    bool sequence = fit || (argc>=6 && strcmp(argv[4],"--check-label-states")==0);
    int next_state=5;
    const char* state_path=argv[1];
    bool check = check_resize || check_picker || check_picker_layout || check_feedback || check_discord || sequence
        || (argc==5 && strcmp(argv[4],"--check-render")==0);
    if(argc!=4 && !check)return 2;
    if(!SDL_Init(SDL_INIT_VIDEO)){fprintf(stderr,"%s\n",SDL_GetError());return 1;}
    SDL_Rect usable={0,0,1000,760};SDL_GetDisplayUsableBounds(SDL_GetPrimaryDisplay(),&usable);
    // 900 by 620 logical units. Use whole multiples of 45:31 on small desktops.
    int units = check ? 20 : SDL_clamp(SDL_min((usable.w-20)/45,(usable.h-60)/31),1,20);
    int width_px = 45*units, height_px = 31*units;
    SDL_Window* window=SDL_CreateWindow("Arcanum Renaissance",width_px,height_px,SDL_WINDOW_HIGH_PIXEL_DENSITY|SDL_WINDOW_RESIZABLE|(check?SDL_WINDOW_HIDDEN:0));
    if (!window) return 1;
    const float ratio = 45.f/31.f;
    if (!SDL_SetWindowAspectRatio(window,ratio,ratio)) SDL_Log("Window aspect: %s",SDL_GetError());
    int minimum = SDL_min(units,14);
    SDL_SetWindowMinimumSize(window,45*minimum,31*minimum);
    renderer = SDL_CreateRenderer(window,NULL);
    if (!renderer || !update_layout(window)) return 1;
    // SDL opens UTF-8 paths on Windows, including non-ASCII installation folders.
    size_t bytes;
    unsigned char* png = SDL_LoadFile(argv[2], &bytes);
    if (!png || bytes > SDL_MAX_SINT32) return 1;
    int w,h,channels;
    unsigned char* image=stbi_load_from_memory(png,(int)bytes,&w,&h,&channels,4);
    SDL_free(png);
    if (!image) return 1;
    SDL_Surface* surface=SDL_CreateSurfaceFrom(w,h,SDL_PIXELFORMAT_RGBA32,image,w*4);background=SDL_CreateTextureFromSurface(renderer,surface);SDL_DestroySurface(surface);stbi_image_free(image);
    image = stbi_load_from_memory(modern_discord_png, (int)modern_discord_png_size, &w, &h, &channels, 4);
    if (image) {
        surface = SDL_CreateSurfaceFrom(w, h, SDL_PIXELFORMAT_RGBA32, image, w*4);
        if (surface) {
            discord_icon = SDL_CreateTextureFromSurface(renderer, surface);
            SDL_DestroySurface(surface);
        }
        stbi_image_free(image);
    }
    if (check && !discord_icon) return 1;
    size_t size;void* font_data=SDL_LoadFile(argv[3],&size);if(!font_data)return 1;
    stbtt_fontinfo info;
    if (!stbtt_InitFont(&info, font_data, 0)) { SDL_free(font_data); return 1; }
    for (int i = 0; i < CYRILLIC_COUNT; i++) cyrillic_present[i] = stbtt_FindGlyphIndex(&info, CYRILLIC_FIRST + i) != 0;
    // Append Latin Extended-A to the existing atlas, keeping the Latin-1 glyphs in place.
    if (latin_extended_widths_fit(&info)) {
        font = font_atlas(font_data, LATIN_FIRST, LATIN_COUNT + LATIN_EXT_COUNT, glyphs);
    }
    if (font) {
        for (int i = 0; i < LATIN_EXT_COUNT; i++) {
            latin_extended_present[i] = stbtt_FindGlyphIndex(&info, LATIN_EXT_FIRST + i) != 0;
        }
    } else {
        font = font_atlas(font_data, LATIN_FIRST, LATIN_COUNT, glyphs);
    }
    cyrillic_font = font_atlas(font_data, CYRILLIC_FIRST, CYRILLIC_COUNT, cyrillic_glyphs);
    SDL_free(font_data);
    if (!font) return 1;
    // A missing second texture must not prevent use of the original Latin atlas.
    if (!cyrillic_font) SDL_Log("Launcher Cyrillic atlas unavailable; using fallback glyphs");
    SDL_StartTextInput(window);
    if (check_feedback) {
        /* Drive the same tab, text and submit handling as the interactive form. */
        focus_item = MESSAGE;
        SDL_Event events[] = {
            { .text = { .type = SDL_EVENT_TEXT_INPUT, .text = "Test: café" } },
            { .key = { .type = SDL_EVENT_KEY_DOWN, .key = SDLK_RETURN } },
            { .text = { .type = SDL_EVENT_TEXT_INPUT, .text = "Line two" } },
            { .key = { .type = SDL_EVENT_KEY_DOWN, .key = SDLK_TAB } },
            { .key = { .type = SDL_EVENT_KEY_DOWN, .key = SDLK_TAB } },
            { .key = { .type = SDL_EVENT_KEY_DOWN, .key = SDLK_RETURN } },
            { .button = { .type = SDL_EVENT_MOUSE_BUTTON_UP, .button = SDL_BUTTON_LEFT, .x = 480, .y = 440 } },
            { .text = { .type = SDL_EVENT_TEXT_INPUT, .text = "me+test@example.orgé" } },
            { .key = { .type = SDL_EVENT_KEY_DOWN, .key = SDLK_BACKSPACE } },
            { .key = { .type = SDL_EVENT_KEY_DOWN, .key = SDLK_RETURN } },
            { .key = { .type = SDL_EVENT_KEY_DOWN, .key = SDLK_TAB } },
            { .key = { .type = SDL_EVENT_KEY_DOWN, .key = SDLK_RETURN } },
            { .key = { .type = SDL_EVENT_KEY_DOWN, .key = SDLK_RETURN, .repeat = true } },
        };
        for (size_t i = 0; i < SDL_arraysize(events); i++) {
            if (!SDL_PushEvent(&events[i])) return 1;
        }
    }
    bool running=true;while(running){read_state(state_path);SDL_Event event;
        if (check_discord) {
            focus_item = 1;
            SDL_Event events[] = {
                { .key = { .type = SDL_EVENT_KEY_DOWN, .key = SDLK_TAB } },
                { .key = { .type = SDL_EVENT_KEY_DOWN, .key = SDLK_RETURN } },
                { .key = { .type = SDL_EVENT_KEY_DOWN, .key = SDLK_RETURN, .repeat = true } },
                { .key = { .type = SDL_EVENT_KEY_DOWN, .key = SDLK_SPACE } },
                { .key = { .type = SDL_EVENT_KEY_DOWN, .key = SDLK_SPACE, .repeat = true } },
                { .key = { .type = SDL_EVENT_KEY_DOWN, .key = SDLK_TAB } },
                { .key = { .type = SDL_EVENT_KEY_DOWN, .key = SDLK_RETURN } },
                { .button = { .type = SDL_EVENT_MOUSE_BUTTON_UP, .button = SDL_BUTTON_LEFT, .windowID = SDL_GetWindowID(window) } },
            };
            SDL_MouseButtonEvent* click = &events[SDL_arraysize(events) - 1].button;
            if (!SDL_RenderCoordinatesToWindow(renderer, 459, 47, &click->x, &click->y)) return 1;
            for (size_t i = 0; i < SDL_arraysize(events); i++) {
                if (!SDL_PushEvent(&events[i])) return 1;
            }
        }
        if (check_resize && !probe_resize(window)) return 1;
        if(fit) {
            // Route a hidden-window synthetic click through the real hit test.
            SDL_Event click={.type=SDL_EVENT_MOUSE_BUTTON_UP};
            click.button.button=SDL_BUTTON_LEFT;click.button.windowID=SDL_GetWindowID(window);
            if(!feedback_tab || !SDL_RenderCoordinatesToWindow(renderer,
                privacy_button.x+privacy_button.w/2,privacy_button.y+privacy_button.h/2,
                &click.button.x,&click.button.y) || !SDL_PushEvent(&click)) return 1;
        }
        while(SDL_PollEvent(&event)){
            if (event.type == SDL_EVENT_WINDOW_RESIZED || event.type == SDL_EVENT_WINDOW_PIXEL_SIZE_CHANGED) {
                if (!update_layout(window)) return 1;
                continue;
            }
            SDL_ConvertEventToRenderCoordinates(renderer,&event);
            if(note_event(&event) || language_event(&event) || feedback_event(&event)) continue;
            if(event.type==SDL_EVENT_QUIT){if(closable){action("quit");running=false;}}
            else if(event.type==SDL_EVENT_MOUSE_WHEEL){scroll_line-=(int)(event.wheel.y*3);if(scroll_line<0)scroll_line=0;}
            else if (event.type == SDL_EVENT_MOUSE_BUTTON_UP && event.button.button == SDL_BUTTON_LEFT) {
                float x = event.button.x, y = event.button.y;
                int item = -1;
                if (inside(play_button,x,y) && playable) action("play");
                else if (inside(offer ? install_button : auto_button,x,y)) action("auto");
                else if (inside(language_button,x,y)) activate_language();
                else if (discord_icon && inside(discord_button,x,y)) item=DISCORD;
                else if (inside(news_tab,x,y)) item=3;
                else if (inside(feedback_tab_button,x,y)) item=4;
                else if (packs_tab) {
                    for (int i=0; i<5; i++) if (inside(pack_buttons[i],x,y)) item=5+i;
                } else if (!feedback_tab && inside(releases_button,x,y)) item=5;
                else if (feedback_tab) {
                    if (inside(feedback_field,x,y)) item=MESSAGE;
                    else if (inside(email_field,x,y)) item=EMAIL;
                    else if (inside(send_button,x,y)) item=SEND;
                    else if (inside(privacy_button,x,y)) item=PRIVACY;
                    else if (inside(github_button,x,y)) item=GITHUB;
                }
                if (item>=0) {
                    focus_item=item;
                    if(!fit)community_action(item,state_path,window);
                }
            }
            else if(event.type==SDL_EVENT_KEY_DOWN){
                if ((focus_item == DISCORD || (feedback_tab && focus_item == SEND)) && event.key.repeat &&
                    (event.key.key == SDLK_RETURN || event.key.key == SDLK_SPACE)) continue;
                switch (event.key.key) {
                case SDLK_ESCAPE:
                    if (closable) { action("quit"); running=false; }
                    break;
                case SDLK_TAB:
                    if (focus_item == 1 && discord_icon) focus_item = DISCORD;
                    else if (focus_item == DISCORD) focus_item = 2;
                    else focus_item = (focus_item+1) % (packs_tab ? 10 : feedback_tab ? FEEDBACK_COUNT : 6);
                    break;
                case SDLK_RETURN:
                case SDLK_SPACE:
                    if (focus_item == 0) { if (playable) action("play"); }
                    else if (focus_item == 1) action("auto");
                    else community_action(focus_item, argv[1], window);
                    break;
                case SDLK_DOWN: scroll_line++; break;
                case SDLK_UP: if (scroll_line > 0) scroll_line--; break;
                case SDLK_PAGEDOWN: scroll_line += note_rows; break;
                case SDLK_PAGEUP: scroll_line = SDL_max(0, scroll_line - note_rows); break;
                }
            }
        }
        draw();
        if(check) {
            if((check_resize && scroll_line != note_scroll_max) || !status_text || !notes || (fit && focus_item!=PRIVACY) || !report_render(fit, check_picker_layout)
                || (check_picker && !probe_picker_input())) return 1;
            if(sequence && next_state<argc) state_path=argv[next_state++];
            else running=false;
        }
        SDL_RenderPresent(renderer);SDL_Delay(33);
    }
    if (discord_icon) SDL_DestroyTexture(discord_icon);
    SDL_free(note_styles);
    SDL_DestroyTexture(cyrillic_font);SDL_DestroyTexture(font);SDL_DestroyTexture(background);SDL_DestroyRenderer(renderer);SDL_DestroyWindow(window);SDL_Quit();return 0;
}
