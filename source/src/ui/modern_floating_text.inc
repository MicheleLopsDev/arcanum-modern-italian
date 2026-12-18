/* Included by modern_ui.c after modern_encoding.h and stb_truetype.
 *
 * Floating text (tf.c) is drawn with the classic bitmap font, which selects
 * one glyph per byte. With UTF-8 game text, a non-ASCII character would turn
 * into two or more unrelated glyphs. Text in the configured legacy encodings
 * is never reinterpreted. UTF-8 text whose characters all exist in the
 * bitmap's Windows-1252 order is converted and keeps the bitmap glyphs; any
 * other UTF-8 line is drawn with the native face into the same buffer, so the
 * caller keeps position, colour, clipping, timing and fade. */

static const unsigned char* floating_font_source;
static stbtt_fontinfo floating_font;
static bool floating_encoding_read;
static GameTextEncoding floating_encoding_value;

/* Strict decoder: returns -1 for anything that is not well-formed UTF-8. */
static int floating_text_step(const char** text)
{
    const unsigned char* p = (const unsigned char*)*text;
    int c = *p++;
    int extra = 0, minimum = 0;
    if (c >= 0xC2 && c <= 0xDF) {
        extra = 1;
        minimum = 0x80;
        c &= 0x1F;
    } else if (c >= 0xE0 && c <= 0xEF) {
        extra = 2;
        minimum = 0x800;
        c &= 0x0F;
    } else if (c >= 0xF0 && c <= 0xF4) {
        extra = 3;
        minimum = 0x10000;
        c &= 0x07;
    } else if (c >= 0x80) {
        return -1;
    }
    for (int i = 0; i < extra; i++) {
        if ((*p & 0xC0) != 0x80) return -1;
        c = (c << 6) | (*p++ & 0x3F);
    }
    if (c < minimum || c > 0x10FFFF || (c >= 0xD800 && c <= 0xDFFF)) return -1;
    *text = (const char*)p;
    return c;
}

static int floating_text_cp1252(int c)
{
    if (c < 0x80 || (c >= 0xA0 && c <= 0xFF)) return c;
    for (size_t i = 0; i < SDL_arraysize(cp1252); i++) {
        /* Positions with no character in Windows-1252 hold their own byte. */
        if (cp1252[i] == c && c > 0xFF) return 0x80 + (int)i;
    }
    return -1;
}

/* Only the text encoding: loading every setting here would replace the
 * progression rules a save has already applied. */
static GameTextEncoding floating_text_encoding(void)
{
    if (settings_loaded) return game_encoding;
    if (!floating_encoding_read) {
        char configured[32] = "";
        const char* env = SDL_getenv("ARCANUM_GAME_ENCODING");
        if (!env || !*env) {
            FILE* file = fopen("modern-ui/settings.ini", "r");
            char line[128];
            while (file && fgets(line, sizeof(line), file)) {
                if (sscanf(line, " GameEncoding = %31s", configured) == 1) break;
            }
            if (file) fclose(file);
        }
        floating_encoding_value = parse_game_encoding(env && *env ? env : configured);
        floating_encoding_read = true;
    }
    return floating_encoding_value;
}

const char* modern_ui_bitmap_text(const char* text, char* buffer, size_t capacity)
{
    if (!text) return text;
    const char* p = text;
    while (*p && !((unsigned char)*p & 0x80)) p++;
    if (!*p || floating_text_encoding() != GAME_TEXT_UTF8) return text;

    size_t used = 0;
    p = text;
    while (*p) {
        int c = floating_text_step(&p);
        /* Malformed UTF-8 is an old resource: keep its bytes as before. */
        if (c < 0) return text;
        if (c == 0xFEFF) continue;
        int byte = floating_text_cp1252(c);
        if (byte < 0 || used + 1 >= capacity) return NULL;
        buffer[used++] = (char)byte;
    }
    if (!capacity) return NULL;
    buffer[used] = '\0';
    return buffer;
}

/* Reuses the face modern_ui_init loaded; without it the caller keeps the
 * bitmap font. The file is never read again during play. */
static bool floating_font_ready(void)
{
    if (!book_font_data || book_font_size < 12) return false;
    if (floating_font_source == book_font_data) return true;
    floating_font_source = NULL;
    if (stbtt_GetNumberOfFonts(book_font_data) < 1
        || !stbtt_InitFont(&floating_font, book_font_data, stbtt_GetFontOffsetForIndex(book_font_data, 0)))
        return false;
    floating_font_source = book_font_data;
    return true;
}

#define FLOATING_TEXT_GLYPHS 256
#define FLOATING_TEXT_CELL 128

/* Draws one line, wrapped like the bitmap font: at the last space that fits,
 * or at a character when the first word is too wide. Pixels are opaque, as
 * the buffer is colour-keyed, with the classic one-pixel shadow. Returns the
 * number of glyphs laid out; 0 leaves the buffer untouched. */
int modern_ui_floating_text(struct TigVideoBuffer* video_buffer, const char* text,
    int x, int y, int width, int glyph_height, uint32_t color, int* drawn_width)
{
    int codes[FLOATING_TEXT_GLYPHS];
    float pens[FLOATING_TEXT_GLYPHS];
    int count = 0, last_space = -1;
    float pen = 0, line_width = 0, space_width = 0;

    if (drawn_width) *drawn_width = 0;
    if (!video_buffer || !text || width < 2 || glyph_height < 1 || !floating_font_ready()) return 0;

    float scale = stbtt_ScaleForPixelHeight(&floating_font, (float)glyph_height);
    int ascent, descent, gap;
    stbtt_GetFontVMetrics(&floating_font, &ascent, &descent, &gap);

    const char* p = text;
    int previous = 0;
    while (*p && *p != '\n' && count < FLOATING_TEXT_GLYPHS) {
        int c = floating_text_step(&p);
        if (c < 0) return 0;
        if (c == 0xFEFF) continue;
        int advance, bearing;
        stbtt_GetCodepointHMetrics(&floating_font, c, &advance, &bearing);
        if (previous) pen += stbtt_GetCodepointKernAdvance(&floating_font, previous, c) * scale;
        float next = pen + advance * scale;
        /* Keep one column for the shadow. */
        if (c != ' ' && next > (float)(width - 1)) {
            if (last_space > 0) {
                count = last_space;
                line_width = space_width;
            }
            break;
        }
        if (c == ' ') {
            last_space = count;
            space_width = pen;
        }
        codes[count] = c;
        pens[count] = pen;
        count++;
        pen = next;
        if (c != ' ') line_width = pen;
        previous = c;
    }
    while (count > 0 && codes[count - 1] == ' ') count--;
    if (count == 0) return 0;

    if (tig_video_buffer_lock(video_buffer) != TIG_OK) return 0;
    TigVideoBufferData data;
    if (tig_video_buffer_data(video_buffer, &data) != TIG_OK || data.bpp != 32 || !data.pixels) {
        tig_video_buffer_unlock(video_buffer);
        return 0;
    }

    static unsigned char cell[FLOATING_TEXT_CELL * FLOATING_TEXT_CELL];
    int right = x + width < data.width ? x + width : data.width;
    int bottom = y + glyph_height + 2 < data.height ? y + glyph_height + 2 : data.height;
    int baseline = y + (int)ceilf(ascent * scale);
    uint32_t shadow = tig_color_make(10, 10, 10);
    int extent = (int)ceilf(line_width) + 1;
    for (int pass = 0; pass < 2; pass++) {
        int offset = pass == 0 ? 1 : 0;
        uint32_t ink = pass == 0 ? shadow : color;
        for (int i = 0; i < count; i++) {
            float origin = x + pens[i];
            int column = (int)floorf(origin);
            float shift = origin - column;
            int x0, y0, x1, y1;
            stbtt_GetCodepointBitmapBoxSubpixel(&floating_font, codes[i], scale, scale, shift, 0, &x0, &y0, &x1, &y1);
            int w = x1 - x0, h = y1 - y0;
            if (w <= 0 || h <= 0 || w > FLOATING_TEXT_CELL || h > FLOATING_TEXT_CELL) continue;
            stbtt_MakeCodepointBitmapSubpixel(&floating_font, cell, w, h, w, scale, scale, shift, 0, codes[i]);
            for (int row = 0; row < h; row++) {
                int py = baseline + y0 + row + offset;
                if (py < y || py < 0 || py >= bottom) continue;
                uint32_t* line = (uint32_t*)((unsigned char*)data.pixels + (size_t)py * (size_t)data.pitch);
                for (int col = 0; col < w; col++) {
                    int px = column + x0 + col + offset;
                    if (px < x || px < 0 || px >= right || cell[row * w + col] < 128) continue;
                    line[px] = ink;
                    if (px - x + 1 > extent) extent = px - x + 1;
                }
            }
        }
    }
    tig_video_buffer_unlock(video_buffer);

    if (drawn_width) *drawn_width = extent < width ? extent : width;
    return count;
}
