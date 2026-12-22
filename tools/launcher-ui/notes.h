/* Release text and UTF-8 byte ranges come from tools/launcher/src/notes.rs.
 * Plain states, including package prompts, use the same wrapping and scrolling. */
enum NoteStyle {
    NOTE_STRONG = 1, NOTE_ITALIC = 2, NOTE_HEADING = 4, NOTE_CODE = 8,
    NOTE_LINK = 16, NOTE_STRIKE = 32, NOTE_VERSION = 64
};
enum { NOTE_LEFT = 94, NOTE_PITCH = 22 };
static SDL_Rect note_panel = {82,343,736,138};
static int note_rows = 6;
// Preserve the first visible character through successive changes of line width.
static size_t note_anchor;
static int anchored_line = -1;
static unsigned char* note_styles;
static int note_scroll_max;
static float note_thumb, note_drag = -1;

static void read_note_styles(const char* header, const char* body)
{
    SDL_free(note_styles);
    note_styles = NULL;
    const char* field = strstr(header, "|md1:");
    if (!field || field > header + strcspn(header, "\t")) return;
    field += 5;
    size_t size = strlen(body), last = 0;
    unsigned char* styles = SDL_calloc(size + 1, 1);
    if (!styles) return;
    while (*field && *field != '\t') {
        char* end;
        unsigned long first = strtoul(field, &end, 10);
        if (end == field || *end != ',' || first < last) goto invalid;
        field = end + 1;
        unsigned long limit = strtoul(field, &end, 10);
        if (*end != ',' || limit <= first || limit > size) goto invalid;
        field = end + 1;
        unsigned long style = strtoul(field, &end, 10);
        if (*end != ';' || !style || style > 127) goto invalid;
        memset(styles + first, (int)style, limit - first);
        last = limit;
        field = end + 1;
    }
    note_styles = styles;
    return;
invalid:
    SDL_free(styles);
}

static int note_style(const char* p)
{
    return note_styles ? note_styles[p - notes] : 0;
}

static float note_advance(unsigned c, int style)
{
    if (c == '-') return advance(c) + ((style & NOTE_STRONG) ? 3.f : 0);
    if (c == '\t') return 4 * advance(' ');
    return advance(c) * ((style & NOTE_HEADING) ? 1.14f : 1) + ((style & NOTE_STRONG) ? .65f : 0);
}

static void note_glyph(const char* start, unsigned c, int style, float x, float y, float step)
{
    SDL_Color color = {223,205,181,255};
    if (style & NOTE_CODE) {
        fill((SDL_FRect){x,y+2,step+.5f,19}, (SDL_Color){63,46,29,255});
        color = (SDL_Color){255,222,160,255};
    } else if (style & NOTE_LINK) {
        color = (SDL_Color){148,204,205,255};
        fill((SDL_FRect){x,y+20,step+.5f,1}, color);
    } else if (style & NOTE_VERSION) {
        color = (SDL_Color){224,163,86,255};
    } else if (style & (NOTE_STRONG | NOTE_HEADING)) {
        color = (SDL_Color){255,217,154,255};
    }
    if (strncmp(start, "•", 3) == 0) {
        fill((SDL_FRect){x+1,y+10,5,5}, color);
    } else if (c != ' ' && c != '\t') {
        float scale = ((style & NOTE_HEADING) ? 1.14f : 1) / FONT_DENSITY;
        float baseline = y + 18, pen = x;
        int index;
        SDL_Texture* atlas;
        const stbtt_bakedchar* chars = glyph(c, &atlas, &index);
        const stbtt_bakedchar* g = chars + index;
        SDL_FRect src = {g->x0, g->y0, g->x1-g->x0, g->y1-g->y0};
        SDL_SetTextureColorMod(atlas,color.r,color.g,color.b);
        SDL_SetTextureAlphaMod(atlas,255);
        float shear = (style & NOTE_ITALIC) ? .22f : 0;
        for (int i=0; i <= !!(style & NOTE_STRONG); ++i) {
            SDL_FPoint top = {pen + (g->xoff - shear*g->yoff)*scale, baseline + g->yoff*scale};
            SDL_FPoint right = {top.x + src.w*scale, top.y};
            SDL_FPoint down = {top.x - shear*src.h*scale, top.y + src.h*scale};
            if (shear != 0) {
                SDL_RenderTextureAffine(renderer,atlas,&src,&top,&right,&down);
            } else {
                SDL_FRect dst = {top.x,top.y,src.w*scale,src.h*scale};
                SDL_RenderTexture(renderer,atlas,&src,&dst);
            }
            pen += .8f;
        }
    }
    if (style & NOTE_STRIKE) fill((SDL_FRect){x,y+12,step+.5f,1},color);
}

// Wrap at spaces first, then split oversized words only at code point boundaries.
static int layout_notes(bool paint, bool reflow)
{
    const int right = note_panel.x + note_panel.w - 20;
    bool find_anchor = paint && anchored_line != scroll_line;
    const char* p = notes ? notes : "";
    float x = NOTE_LEFT, indent = NOTE_LEFT;
    int line = 0;
    while (*p) {
        if (paint && line >= scroll_line + note_rows) break;
        if (*p == '\n') {
            if (reflow && (size_t)(p - notes) == note_anchor) scroll_line = line;
            if (find_anchor && line == scroll_line) {
                note_anchor = (size_t)(p - notes);
                find_anchor = false;
            }
            if (paint && p != notes && (note_style(p-1) & NOTE_VERSION)
                && line >= scroll_line && x+15 < right)
                fill((SDL_FRect){x+12,357+(line-scroll_line)*NOTE_PITCH,right-x-12,1},(SDL_Color){98,68,35,255});
            p++;
            x = indent = NOTE_LEFT;
            line++;
            continue;
        }
        if (*p != ' ' && p != notes && p[-1] == ' ' && x > indent) {
            const char* end = p;
            float word = 0;
            while (*end && *end != ' ' && *end != '\n' && word <= right - indent) {
                int style = note_style(end);
                word += note_advance(codepoint(&end), style);
            }
            if (x + word > right) {
                line++;
                x = indent;
            }
        }
        const char* start = p;
        int style = note_style(p);
        unsigned c = codepoint(&p);
        float step = note_advance(c,style);
        if (x + step > right) {
            if (c == ' ') continue;
            x = indent;
            line++;
        }
        if (reflow && (size_t)(start - notes) == note_anchor) scroll_line = line;
        if (find_anchor && line == scroll_line) {
            note_anchor = (size_t)(start - notes);
            find_anchor = false;
        }
        if (paint && line >= scroll_line && line < scroll_line + note_rows)
            note_glyph(start,c,style,x,345+(line-scroll_line)*NOTE_PITCH,step);
        x += step;
        if (strncmp(start, "•", 3) == 0 && x < NOTE_LEFT + 120)
            indent = x + advance(' ');
    }
    if (paint || reflow) anchored_line = scroll_line;
    return line + 1;
}

static SDL_FRect note_track(void)
{
    return (SDL_FRect){note_panel.x + note_panel.w - 11, note_panel.y + 6, 5, note_panel.h - 14};
}

static void measure_notes(bool resized)
{
    bool at_end = resized && note_scroll_max > 0 && scroll_line >= note_scroll_max;
    bool reflow = resized && anchored_line >= 0 && !at_end;
    if (!resized) anchored_line = -1;
    note_drag = -1;
    int lines = feedback_tab || picker_tab ? 0 : layout_notes(false, reflow);
    note_scroll_max = SDL_max(0, lines - note_rows);
    scroll_line = at_end ? note_scroll_max : SDL_clamp(scroll_line, 0, note_scroll_max);
    float height = note_track().h;
    note_thumb = SDL_max(14.f, height * note_rows / (note_scroll_max + note_rows));
}

static void draw_notes(void)
{
    fill((SDL_FRect){note_panel.x,note_panel.y,note_panel.w,note_panel.h},(SDL_Color){23,17,12,255});
    SDL_SetRenderClipRect(renderer,&note_panel);
    scroll_line = SDL_clamp(scroll_line,0,note_scroll_max);
    layout_notes(true, false);
    SDL_SetRenderClipRect(renderer,NULL);
    if (note_scroll_max) {
        SDL_FRect track = note_track();
        float y = track.y + (track.h-note_thumb)*scroll_line/note_scroll_max;
        fill(track,(SDL_Color){63,51,33,255});
        fill((SDL_FRect){track.x,y,track.w,note_thumb},(SDL_Color){187,147,90,255});
    }
}

static bool note_event(const SDL_Event* e)
{
    if (e->type == SDL_EVENT_MOUSE_BUTTON_UP || e->type == SDL_EVENT_WINDOW_FOCUS_LOST) {
        bool dragging = note_drag >= 0;
        note_drag = -1;
        return dragging;
    }
    if (feedback_tab || picker_tab || !note_scroll_max) return false;
    SDL_FRect track = note_track();
    float travel = track.h - note_thumb;
    if (e->type == SDL_EVENT_MOUSE_BUTTON_DOWN && e->button.button == SDL_BUTTON_LEFT
        && inside((SDL_FRect){track.x-6,track.y,17,track.h},e->button.x,e->button.y)) {
        float offset = e->button.y - track.y - travel*scroll_line/note_scroll_max;
        if (offset >= 0 && offset <= note_thumb) note_drag = offset;
        else scroll_line += offset < 0 ? -note_rows : note_rows;
        return true;
    }
    if (e->type == SDL_EVENT_MOUSE_MOTION && note_drag >= 0) {
        float fraction = (e->motion.y-track.y-note_drag)/travel;
        scroll_line = (int)(SDL_clamp(fraction,0.f,1.f)*note_scroll_max+.5f);
        return true;
    }
    return false;
}
