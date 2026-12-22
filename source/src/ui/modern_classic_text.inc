/* A presentation-only UTF-8 backend for the retained Classic surfaces. */
#define CLASSIC_GLYPH_EDGE 128
#define CLASSIC_GLYPH_SLOTS 96

typedef struct ClassicGlyph {
    int code, height, x, y, w, h;
    unsigned char mask[CLASSIC_GLYPH_EDGE * CLASSIC_GLYPH_EDGE];
} ClassicGlyph;

typedef struct ClassicLine {
    const char* end;
    const char* next;
    int width;
} ClassicLine;

static ClassicGlyph classic_glyph_cache[CLASSIC_GLYPH_SLOTS];
static bool classic_text_logged;

/* Ignore only a trailing incomplete sequence, never malformed interior bytes. */
static bool classic_utf8_tail(const char* p)
{
    const unsigned char* b = (const unsigned char*)p;
    const unsigned char first = *b++;
    int size = first >= 0xC2 && first <= 0xDF ? 2
        : first >= 0xE0 && first <= 0xEF ? 3
        : first >= 0xF0 && first <= 0xF4 ? 4 : 0;
    for (int i = 1; i < size; i++, b++) {
        if (!*b) return true;
        if ((*b & 0xC0) != 0x80) return false;
        if (i == 1 && ((first == 0xE0 && *b < 0xA0) || (first == 0xED && *b >= 0xA0)
                          || (first == 0xF0 && *b < 0x90) || (first == 0xF4 && *b >= 0x90)))
            return false;
    }
    return false;
}

/* Mode 0: pass original bytes; 1: use equivalent bitmap bytes; 2: Unicode. */
static int classic_text_prepare(const char* text, const char** end, char** bitmap)
{
    const char* p = text;
    while (*p && !((unsigned char)*p & 0x80)) p++;
    if (!*p || floating_text_encoding() != GAME_TEXT_UTF8 || !floating_font_ready()) return 0;
    bool unicode = false;
    size_t bytes = 0;
    for (p = text; *p;) {
        const char* current = p;
        int code = floating_text_step(&p);
        if (code < 0) {
            if (!classic_utf8_tail(current)) return 0;
            break;
        }
        if (code == 0xFEFF) continue;
        if (floating_text_cp1252(code) < 0) unicode = true;
        bytes++;
    }
    *end = p;
    if (unicode) return 2;
    *bitmap = SDL_malloc(bytes + 1);
    if (!*bitmap) return 0;
    char* out = *bitmap;
    for (p = text; p < *end;) {
        int code = floating_text_step(&p);
        if (code != 0xFEFF) *out++ = (char)floating_text_cp1252(code);
    }
    *out = '\0';
    return 1;
}

size_t modern_ui_classic_trim_offset(const char* text, size_t length)
{
    if (!length) return 0;
    size_t pos = length - 1;
    if (!((unsigned char)text[pos] & 0x80) || !book_font_data
        || floating_text_encoding() != GAME_TEXT_UTF8)
        return pos;
    while (pos && ((unsigned char)text[pos] & 0xC0) == 0x80) pos--;
    const char* p = text + pos;
    return (floating_text_step(&p) >= 0 && p == text + length) || classic_utf8_tail(text + pos)
        ? pos : length - 1;
}

static int classic_pixel_height(const TigFont* font, int bitmap_height)
{
    float h = (float)bitmap_height;
    if (font->flags & TIG_FONT_SCALE) h *= font->scale;
    return h >= 1 && h <= CLASSIC_GLYPH_EDGE ? (int)h : 0;
}

static int classic_advance(int code, float scale)
{
    if (code == 0xFEFF || code == '\r') return 0;
    int advance, bearing;
    stbtt_GetCodepointHMetrics(&floating_font, code == '\t' ? ' ' : code, &advance, &bearing);
    int px = (int)ceilf(advance * scale);
    return code == '\t' ? 4 * px : px;
}

static ClassicLine classic_text_line(const char* start, const char* end, int limit, float scale)
{
    const char* p = start;
    ClassicLine split = { NULL, NULL, 0 };
    int width = 0;
    while (p < end) {
        const char* current = p;
        int code = floating_text_step(&p);
        if (code == '\n') return (ClassicLine){ current, p, width };
        int advance = classic_advance(code, scale);
        if (advance > limit - width) {
            if (code == ' ' || code == '\t') {
                while (p < end && (*p == ' ' || *p == '\t')) p++;
                return (ClassicLine){ current, p, width };
            }
            if (split.next != NULL) return split;
            if (current != start) return (ClassicLine){ current, current, width };
            return (ClassicLine){ p, p, limit };
        }
        if (code == ' ' || code == '\t') {
            if (current > start && current[-1] != ' ' && current[-1] != '\t') {
                const char* next = p;
                while (next < end && (*next == ' ' || *next == '\t')) next++;
                split = (ClassicLine){ current, next, width };
            }
        }
        width += advance;
        if (code == '-') split = (ClassicLine){ p, p, width };
    }
    return (ClassicLine){ p, p, width };
}

static bool classic_measure(TigFont* font, int (*line_height)(const TigFont*),
    void (*bitmap_measure)(TigFont*))
{
    if (tig_video_color_depth() != 32) return false;
    const char* end;
    char* bitmap = NULL;
    int mode = classic_text_prepare(font->str, &end, &bitmap);
    if (mode == 0) return false;
    if (mode == 1) {
        const char* original = font->str;
        font->str = bitmap;
        bitmap_measure(font);
        font->str = original;
        SDL_free(bitmap);
        return true;
    }
    int height = classic_pixel_height(font, line_height(font));
    if (!height) return false;
    int shadow = (font->flags & TIG_FONT_SHADOW) != 0;
    float scale = stbtt_ScaleForPixelHeight(&floating_font, (float)height);
    int limit = font->width > 0 ? SDL_max(0, font->width - shadow) : INT_MAX - shadow;
    int widest = 0, lines = 0;
    const char* p = font->str;
    while (p < end) {
        ClassicLine line = classic_text_line(p, end, limit, scale);
        widest = SDL_max(widest, line.width);
        if (lines < (INT_MAX - shadow) / height) lines++;
        p = line.next;
    }
    if (!font->width) font->width = widest + shadow;
    font->height = lines ? lines * height + shadow : 0;
    return true;
}

static ClassicGlyph* classic_cached_glyph(int code, int height, float scale)
{
    unsigned slot = ((unsigned)code * 31u + (unsigned)height) % CLASSIC_GLYPH_SLOTS;
    ClassicGlyph* glyph = &classic_glyph_cache[slot];
    if (glyph->code == code && glyph->height == height) return glyph;
    int right, bottom;
    stbtt_GetCodepointBitmapBox(&floating_font, code, scale, scale,
        &glyph->x, &glyph->y, &right, &bottom);
    glyph->code = code;
    glyph->height = height;
    glyph->w = right - glyph->x;
    glyph->h = bottom - glyph->y;
    if (glyph->w <= 0 || glyph->h <= 0 || glyph->w > CLASSIC_GLYPH_EDGE || glyph->h > CLASSIC_GLYPH_EDGE) {
        glyph->w = glyph->h = 0;
    } else {
        stbtt_MakeCodepointBitmap(&floating_font, glyph->mask, glyph->w, glyph->h,
            glyph->w, scale, scale, code);
    }
    return glyph;
}

static void classic_put_pixel(const TigVideoBufferData* buffer, const TigRect* clip,
    int64_t x, int64_t y, uint32_t color, bool add)
{
    if (x < 0 || x >= buffer->width || y < 0 || y >= buffer->height
        || x < clip->x || x >= (int64_t)clip->x + clip->width
        || y < clip->y || y >= (int64_t)clip->y + clip->height) return;
    uint32_t* row = (uint32_t*)((unsigned char*)buffer->pixels + (size_t)y * (size_t)buffer->pitch);
    row[x] = add ? tig_color_add(row[x], color) : color;
}

static bool classic_write(TigVideoBuffer* buffer, const TigFont* font,
    int (*line_height)(const TigFont*), const char* text, const TigRect* rect, TigRect* dirty,
    int (*bitmap_write)(TigVideoBuffer*, const char*, const TigRect*, TigRect*),
    int* result)
{
    TigVideoBufferData data;
    if (tig_video_buffer_data(buffer, &data) != TIG_OK || data.bpp != 32) return false;
    const char* end;
    char* bitmap = NULL;
    int mode = classic_text_prepare(text, &end, &bitmap);
    if (mode == 0) return false;
    if (!classic_text_logged) {
        SDL_Log("classic text backend: encoding=utf-8 face_loaded=1 surface_depth=%d", data.bpp);
        classic_text_logged = true;
    }
    if (mode == 1) {
        *result = bitmap_write(buffer, bitmap, rect, dirty);
        SDL_free(bitmap);
        return true;
    }
    int height = classic_pixel_height(font, line_height(font));
    if (!height || rect->width <= 0 || rect->height <= 0) return false;
    if (tig_video_buffer_lock(buffer) != TIG_OK) return false;
    if (tig_video_buffer_data(buffer, &data) != TIG_OK || !data.pixels || data.pitch <= 0) {
        tig_video_buffer_unlock(buffer);
        return false;
    }
    int shadow = (font->flags & TIG_FONT_SHADOW) != 0;
    float scale = stbtt_ScaleForPixelHeight(&floating_font, (float)height);
    int ascent, descent, gap;
    stbtt_GetFontVMetrics(&floating_font, &ascent, &descent, &gap);
    int row = 0;
    /* Like the bitmap font, report the laid-out text and not the whole area:
     * speech bubbles and dialogue options size and place themselves by it. */
    int64_t ink_left = (int64_t)rect->x + rect->width, ink_right = rect->x;
    const char* p = text;
    while (p < end && row <= rect->height - height) {
        ClassicLine line = classic_text_line(p, end, SDL_max(0, rect->width - shadow), scale);
        int64_t left = (int64_t)rect->x + ((font->flags & TIG_FONT_CENTERED) ? (rect->width - line.width - shadow) / 2 : 0);
        ink_left = SDL_min(ink_left, left);
        ink_right = SDL_max(ink_right, left + line.width + shadow);
        int64_t baseline = (int64_t)rect->y + row + (int)ceilf(ascent * scale);
        TigRect clip = *rect;
        clip.y = (int)((int64_t)rect->y + row);
        clip.height = SDL_min(height + shadow, rect->height - row);
        for (int offset = shadow; offset >= 0; offset--) {
            uint32_t color = offset ? tig_color_make(10, 10, 10) : font->color;
            bool add = !offset && (font->flags & TIG_FONT_BLEND_ADD) != 0;
            int64_t pen = left;
            for (const char* q = p; q < line.end;) {
                int code = floating_text_step(&q);
                if (code != ' ' && code != '\t' && code != '\r' && code != 0xFEFF) {
                    ClassicGlyph* glyph = classic_cached_glyph(code, height, scale);
                    if (glyph->w) {
                        ink_left = SDL_min(ink_left, pen + glyph->x + offset);
                        ink_right = SDL_max(ink_right, pen + glyph->x + glyph->w + offset);
                    }
                    for (int y = 0; y < glyph->h; y++) {
                        for (int x = 0; x < glyph->w; x++) {
                            if (glyph->mask[y * glyph->w + x] >= 128)
                                classic_put_pixel(&data, &clip, pen + glyph->x + x + offset,
                                    baseline + glyph->y + y + offset, color, add);
                        }
                    }
                }
                pen += classic_advance(code, scale);
            }
            for (int i = 0; i < line.width; i++) {
                if (font->flags & TIG_FONT_UNDERLINE)
                    classic_put_pixel(&data, &clip, left + i + offset,
                        (int64_t)clip.y + height - 1 + offset, offset ? color : font->underline_color, false);
                if (font->flags & TIG_FONT_STRIKE_THROUGH)
                    classic_put_pixel(&data, &clip, left + i + offset,
                        (int64_t)clip.y + height / 2 + offset, offset ? color : font->strike_through_color, false);
            }
        }
        row += height;
        p = line.next;
    }
    tig_video_buffer_unlock(buffer);
    if (dirty != NULL) {
        ink_left = SDL_max(ink_left, rect->x);
        ink_right = SDL_min(ink_right, (int64_t)rect->x + rect->width);
        *dirty = *rect;
        dirty->x = (int)ink_left;
        dirty->width = (int)SDL_max(0, ink_right - ink_left);
        dirty->height = row ? row + SDL_min(shadow, rect->height - row) : 0;
    }
    *result = TIG_OK;
    return true;
}

static const TigFontTextBackend classic_text_backend = { classic_measure, classic_write };

/* Classic without the Modern interface, chosen at startup or left after Modern
 * failed to start. Only UTF-8 text needs the face; legacy text never loads it. */
static void classic_text_start(void)
{
    if (floating_text_encoding() != GAME_TEXT_UTF8) return;
    if (!book_font_data) book_font_data = SDL_LoadFile("modern-ui/Book.ttf", &book_font_size);
    if (!floating_font_ready()) {
        SDL_Log("classic text backend: standalone face_loaded=0, bitmap font kept");
        SDL_free(book_font_data);
        book_font_data = NULL;
        return;
    }
    tig_font_set_text_backend(&classic_text_backend);
    SDL_Log("classic text backend: standalone face_loaded=1");
}

static void classic_text_exit(void)
{
    tig_font_set_text_backend(NULL);
    for (size_t i = 0; i < SDL_arraysize(classic_glyph_cache); i++) classic_glyph_cache[i].height = 0;
    classic_text_logged = false;
}
