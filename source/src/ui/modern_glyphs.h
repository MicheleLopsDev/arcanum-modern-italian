#ifndef MODERN_GLYPHS_H
#define MODERN_GLYPHS_H

#define GLYPH_FIRST 32
#define LATIN_COUNT 352
#define CYRILLIC_FIRST 0x0400
#define CYRILLIC_COUNT 0x92
#define GLYPH_COUNT (LATIN_COUNT + CYRILLIC_COUNT + 1)

/* Compact atlas order shared by font packing, measurement and drawing. */
static int glyph_index(int c)
{
    if (c >= GLYPH_FIRST && c < GLYPH_FIRST + LATIN_COUNT) return c - GLYPH_FIRST;
    if (c >= CYRILLIC_FIRST && c < CYRILLIC_FIRST + CYRILLIC_COUNT)
        return LATIN_COUNT + c - CYRILLIC_FIRST;
    if (c == 0x2116) return GLYPH_COUNT - 1; // Numero sign
    return -1;
}

static int codepoint(const char** text)
{
    const unsigned char* p = (const unsigned char*)*text;
    int c = *p++;
    if (c >= 0xC2 && c < 0xE0 && (*p & 0xC0) == 0x80) {
        c = ((c & 31) << 6) | (*p++ & 63);
    } else if (c >= 0xE0 && c < 0xF0 && p[0] && p[1]
        && (p[0] & 0xC0) == 0x80 && (p[1] & 0xC0) == 0x80) {
        c = ((c & 15) << 12) | ((p[0] & 63) << 6) | (p[1] & 63);
        p += 2;
    } else if (c >= 0xF0 && c <= 0xF4 && (p[0] & 0xC0) == 0x80
        && (p[1] & 0xC0) == 0x80 && (p[2] & 0xC0) == 0x80) {
        p += 3;
        c = '?';
    }
    *text = (const char*)p;
    if (c == 0x2018 || c == 0x2019) c = '\'';
    if (c == 0x201C || c == 0x201D) c = '"';
    if (c == 0x2013 || c == 0x2014) c = '-';
    if (c == 0x2026) c = '.';
    if (glyph_index(c) < 0) c = '?';
    return c;
}

#endif
