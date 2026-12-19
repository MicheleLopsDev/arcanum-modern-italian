#!/usr/bin/env python3
"""Check floating combat text in UTF-8 and the legacy encodings.

The classic bitmap font selects one glyph per byte, so UTF-8 "Удар" used to
reach it as eight glyph requests. The test drives the real text selection and
native line renderer with the shipped Book.ttf and synthetic strings."""
from pathlib import Path
import os, shlex, subprocess, tempfile

root = Path(__file__).resolve().parents[1]
ui = root / 'source/src/ui'
floating = (ui / 'modern_floating_text.inc').read_text(encoding='utf-8')
tf = (root / 'source/src/game/tf.c').read_text(encoding='utf-8')

# The floater keeps one path: selection first, the bitmap font only for the
# text that selection returns, the native face only for what it rejects.
add = tf[tf.index('void tf_add('):tf.index('\n}\n', tf.index('void tf_add('))]
assert 'modern_ui_bitmap_text(str,' in add
assert 'tig_font_write(entry->video_buffer, text != NULL ? text : str,' in add
assert add.index('modern_ui_bitmap_text(') < add.index('modern_ui_floating_text(') < add.index('tig_font_write(')
# Classic play must not reload every setting (progression rules) or read the
# face again: the floater reads only the encoding and reuses the loaded face.
assert 'load_settings' not in floating and 'SDL_LoadFile' not in floating

font = root / 'game/modern-ui/Book.ttf'
temp = tempfile.TemporaryDirectory(prefix='arcanum-floating-text-')
work = Path(temp.name)

encoding = (ui / 'modern_encoding.h').read_text(encoding='utf-8').replace('#include <SDL3/SDL.h>', '')
# The save-recovery warning uses the same encoding choice for the engine's message line.
modern_ui = (ui / 'modern_ui.c').read_text(encoding='utf-8')
start = modern_ui.index('const char* modern_ui_progression_recovered_notice(')
notice = modern_ui[start:modern_ui.index('\n}\n', start) + 3]
gamelib = (root / 'source/src/game/gamelib.c').read_text(encoding='utf-8')
assert 'modern_ui_progression_recovered_notice(notice, sizeof(notice))' in gamelib
assert 'Save loaded.' not in gamelib

code = r'''
#include <assert.h>
#include <math.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include "stb_truetype.h"
typedef uint16_t Uint16;
typedef uint32_t Uint32;
#define SDL_arraysize(a) (sizeof(a)/sizeof((a)[0]))
#define SDL_strcasecmp strcasecmp
/* Real UTF-8 for to_encoding(); the floater has its own strict decoder. */
static Uint32 SDL_StepUTF8(const char** s, size_t* n)
{
    (void)n;
    const unsigned char* p = (const unsigned char*)*s;
    Uint32 c = *p++;
    int extra = c >= 0xF0 ? 3 : c >= 0xE0 ? 2 : c >= 0xC0 ? 1 : 0;
    if (extra) c &= 0x3Fu >> extra;
    while (extra--) c = (c << 6) | (*p++ & 0x3Fu);
    *s = (const char*)p;
    return c;
}
static char* SDL_UCS4ToUTF8(Uint32 c, char* d)
{
    if (c < 0x80) {
        *d++ = (char)c;
    } else if (c < 0x800) {
        *d++ = (char)(0xC0 | c >> 6);
        *d++ = (char)(0x80 | (c & 0x3F));
    } else if (c < 0x10000) {
        *d++ = (char)(0xE0 | c >> 12);
        *d++ = (char)(0x80 | (c >> 6 & 0x3F));
        *d++ = (char)(0x80 | (c & 0x3F));
    } else {
        *d++ = (char)(0xF0 | c >> 18);
        *d++ = (char)(0x80 | (c >> 12 & 0x3F));
        *d++ = (char)(0x80 | (c >> 6 & 0x3F));
        *d++ = (char)(0x80 | (c & 0x3F));
    }
    return d;
}
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wunused-function"
#pragma GCC diagnostic ignored "-Wunused-variable"
''' + encoding + r'''
#pragma GCC diagnostic pop

#define TIG_OK 0
typedef uint32_t tig_color_t;
typedef struct TigVideoBuffer { int width, height, pitch, locks; uint32_t* pixels; } TigVideoBuffer;
typedef struct { int flags, width, height, pitch, background_color, color_key, bpp; void* pixels; } TigVideoBufferData;
static tig_color_t tig_color_make(int r, int g, int b){return 0xFF000000u|(uint32_t)(r<<16|g<<8|b);}
static int tig_video_buffer_lock(TigVideoBuffer* b){b->locks++;return TIG_OK;}
static int tig_video_buffer_unlock(TigVideoBuffer* b){b->locks--;return TIG_OK;}
static int tig_video_buffer_data(TigVideoBuffer* b, TigVideoBufferData* d)
{
    memset(d,0,sizeof(*d));
    d->width=b->width;d->height=b->height;d->pitch=b->pitch;d->bpp=32;d->pixels=b->pixels;
    return TIG_OK;
}

/* What modern_ui_init loaded and decided; the floater only reads them. */
static unsigned char* book_font_data;
static size_t book_font_size;
static bool settings_loaded = true;
static const char* environment_encoding;
static int environment_reads;
static const char* SDL_getenv(const char* name)
{
    assert(!strcmp(name,"ARCANUM_GAME_ENCODING"));
    environment_reads++;
    return environment_encoding;
}
static void load_book(void)
{
    FILE* f=fopen(FONT_PATH,"rb");
    assert(f);
    fseek(f,0,SEEK_END);long n=ftell(f);fseek(f,0,SEEK_SET);
    book_font_data=malloc((size_t)n);
    assert(book_font_data && fread(book_font_data,1,(size_t)n,f)==(size_t)n);
    fclose(f);book_font_size=(size_t)n;
}

#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wmissing-prototypes"
''' + floating + r'''
static const char* translation;
static const char* modern_ui_translate(const char* fr, const char* en)
{
    (void)fr;
    return translation ? translation : en;
}
''' + notice + r'''
#pragma GCC diagnostic pop

#define BG 0xFF0000FFu
#define W 200
#define GLYPH 12
#define H (GLYPH + 2)
static uint32_t pixels[(H + 4) * W];
static TigVideoBuffer buffer = { W, H + 4, W * 4, 0, pixels };

static int render(const char* text, uint32_t color, int* width, int* ink, int* shadow)
{
    for (size_t i = 0; i < SDL_arraysize(pixels); i++) pixels[i] = BG;
    int glyphs = modern_ui_floating_text(&buffer, text, 0, 0, W, GLYPH, color, width);
    assert(buffer.locks == 0);
    *ink = *shadow = 0;
    for (int y = 0; y < H + 4; y++)
        for (int x = 0; x < W; x++) {
            uint32_t p = pixels[y * W + x];
            if (p == BG) continue;
            /* Nothing outside the entry, nor right of the reported width. */
            assert(y < H && x < *width);
            if (p == color) (*ink)++;
            else if (p == tig_color_make(10, 10, 10)) (*shadow)++;
            else assert(!"unexpected colour");
        }
    return glyphs;
}

int main(void)
{
    char out[64];
    const char* hit = "Удар";
    const char* hedgehog = "Їжак";
    assert(strlen(hit) == 8 && strlen(hedgehog) == 8);

    /* Legacy encodings are passed through unchanged, byte for byte. */
    const char* legacy[] = { "Hit", "Esquiv\xe9", "\xd3\xe4\xe0\xf0", hit };
    GameTextEncoding old[] = { GAME_TEXT_CP1252, GAME_TEXT_CP1250, GAME_TEXT_CP1251 };
    for (size_t e = 0; e < SDL_arraysize(old); e++) {
        game_encoding = old[e];
        for (size_t i = 0; i < SDL_arraysize(legacy); i++)
            assert(modern_ui_bitmap_text(legacy[i], out, sizeof(out)) == legacy[i]);
    }

    /* Before settings are loaded (Classic): only the encoding is read, once,
     * and never for ASCII; game settings stay untouched. */
    settings_loaded = false;
    game_encoding = GAME_TEXT_CP1251;
    assert(modern_ui_bitmap_text("Hit", out, sizeof(out)) != NULL && environment_reads == 0);
    environment_encoding = "utf-8";
    assert(modern_ui_bitmap_text(hit, out, sizeof(out)) == NULL && environment_reads == 1);
    assert(modern_ui_bitmap_text(hedgehog, out, sizeof(out)) == NULL && environment_reads == 1);
    assert(!settings_loaded && game_encoding == GAME_TEXT_CP1251);
    /* As with books, the last GameEncoding entry wins without an override. */
    environment_encoding = NULL;
    floating_encoding_read = false;
    assert(modern_ui_bitmap_text(hit, out, sizeof(out)) == NULL && environment_reads == 2);
    settings_loaded = true;

    game_encoding = GAME_TEXT_UTF8;
    /* ASCII and malformed (old) bytes keep the bitmap font as before. */
    const char* ascii = "Critical hit!";
    assert(modern_ui_bitmap_text(ascii, out, sizeof(out)) == ascii);
    const char* old_french = "Esquiv\xe9";
    assert(modern_ui_bitmap_text(old_french, out, sizeof(out)) == old_french);
    const char* surrogate = "\xed\xa0\x80";
    assert(modern_ui_bitmap_text(surrogate, out, sizeof(out)) == surrogate);
    assert(modern_ui_bitmap_text(NULL, out, sizeof(out)) == NULL);

    /* French in UTF-8 becomes the bitmap's own Windows-1252 bytes. */
    assert(modern_ui_bitmap_text("Esquivé", out, sizeof(out)) == out && !strcmp(out, "Esquiv\xe9"));
    assert(modern_ui_bitmap_text("\xef\xbb\xbf" "Cœur à l’œuvre", out, sizeof(out)) == out
        && !strcmp(out, "C\x9c" "ur \xe0 l\x92\x9c" "uvre"));
    assert(modern_ui_bitmap_text("Esquivé", out, 7) == NULL);

    /* Characters outside Windows-1252 never reach the bitmap font. */
    const char* native[] = { hit, hedgehog, "Łódź", "Příliš žluťoučký kůň", "Ёж 5%", "\xc2\x81" };
    for (size_t i = 0; i < SDL_arraysize(native); i++)
        assert(modern_ui_bitmap_text(native[i], out, sizeof(out)) == NULL);

    /* Without the loaded face nothing is drawn: the caller keeps the bitmap. */
    int width, ink, shadow;
    uint32_t red = tig_color_make(255, 0, 0);
    assert(render(hit, red, &width, &ink, &shadow) == 0 && ink == 0);
    unsigned char junk[8] = {0};
    book_font_data = junk;
    book_font_size = sizeof(junk);
    assert(render(hit, red, &width, &ink, &shadow) == 0 && floating_font_source == NULL);

    /* The native face draws one glyph per character: four, not eight. */
    load_book();
    assert(render(hit, red, &width, &ink, &shadow) == 4 && width > 4 && width < W && ink > 10 && shadow > 10);
    assert(render(hedgehog, red, &width, &ink, &shadow) == 4 && ink > 10 && shadow > 10);
    assert(floating_font_source == book_font_data);
    for (const char* c = "УдарЇжакŁódźPříliš"; *c;) {
        int code = floating_text_step(&c);
        assert(code > 0 && stbtt_FindGlyphIndex(&floating_font, code) != 0);
    }
    assert(render("Łódź", tig_color_make(0, 255, 0), &width, &ink, &shadow) == 4 && ink > 10);

    /* One line, wrapped at the last space that fits; nothing past the entry. */
    int line = render("Уклонение уклонение уклонение уклонение уклонение уклонение", red, &width, &ink, &shadow);
    assert(line > 0 && line < 60 && width <= W);
    int word = render("Ууууууууууууууууууууууууууууууууууууууууууууууууууууууу", red, &width, &ink, &shadow);
    assert(word > 0 && word < 55 && width <= W);

    /* Malformed input or no room draws nothing and leaves the bitmap path. */
    assert(render("\xd0", red, &width, &ink, &shadow) == 0 && width == 0 && ink == 0);
    for (size_t i = 0; i < SDL_arraysize(pixels); i++) pixels[i] = BG;
    assert(modern_ui_floating_text(&buffer, hit, 0, 0, 1, GLYPH, red, &width) == 0);

    free(book_font_data);
    book_font_data = NULL;
    assert(modern_ui_floating_text(&buffer, hit, 0, 0, W, GLYPH, red, &width) == 0);

    /* The save-recovery warning reaches the message line in the game's
     * encoding: Modern decodes it for the HUD, Classic draws the bytes. */
    char line_text[512];
    const char* english = "Save loaded. Level cap reset to uncapped and XP gain to 100%. Change them in Options > Game.";
    const char* french = "Sauvegarde chargée. Niveau sans limite, gains d'XP à 100 %. Réglages : Options > Jeu.";
    game_encoding = GAME_TEXT_CP1252;
    translation = french;
    assert(modern_ui_progression_recovered_notice(line_text, sizeof(line_text)) == line_text);
    assert(strstr(line_text, "charg\xe9" "e.") && strstr(line_text, "\xe0 100 %") && strstr(line_text, "R\xe9glages")
        && !strchr(line_text, '\xc3'));
    translation = "Partida cargada. Límite de nivel eliminado. Opciones > Juego.";
    modern_ui_progression_recovered_notice(line_text, sizeof(line_text));
    assert(!strcmp(line_text, "Partida cargada. L\xedmite de nivel eliminado. Opciones > Juego."));
    translation = NULL;
    assert(!strcmp(modern_ui_progression_recovered_notice(line_text, sizeof(line_text)), english));
    game_encoding = GAME_TEXT_UTF8;
    translation = french;
    assert(!strcmp(modern_ui_progression_recovered_notice(line_text, sizeof(line_text)), french));
    /* Classic before settings load: the configured encoding, settings untouched. */
    settings_loaded = false;
    floating_encoding_read = false;
    environment_encoding = "windows-1251";
    game_encoding = GAME_TEXT_CP1252;
    translation = "Сохранение загружено.";
    modern_ui_progression_recovered_notice(line_text, sizeof(line_text));
    assert(!strcmp(line_text, "\xd1\xee\xf5\xf0\xe0\xed\xe5\xed\xe8\xe5 \xe7\xe0\xe3\xf0\xf3\xe6\xe5\xed\xee."));
    assert(!settings_loaded && game_encoding == GAME_TEXT_CP1252);
    settings_loaded = true;
    translation = NULL;
    puts("PASS: floating text keeps legacy bytes, maps French, draws RU/UK/CS/PL natively");
    puts("PASS: save-recovery warning in Windows-1252 (FR/ES), Windows-1251 and UTF-8");
    return 0;
}
'''

stb = root / 'source/third_party/stb'
(work / 'test.c').write_text(code, encoding='utf-8')
(work / 'stb.c').write_text('#define STB_TRUETYPE_IMPLEMENTATION\n#include "stb_truetype.h"\n')
compiler = shlex.split(os.environ.get('CC', 'cc'))
common = [*compiler, '-std=c17', '-I' + str(stb), '-I' + str(ui.parent)]
subprocess.run([*common, '-w', '-c', str(work / 'stb.c'), '-o', str(work / 'stb.o')], check=True)
subprocess.run([*common, '-Wall', '-Wextra', '-Werror', '-DFONT_PATH=' + '"' + font.as_posix() + '"',
                '-c', str(work / 'test.c'), '-o', str(work / 'test.o')], check=True)
subprocess.run([*compiler, str(work / 'test.o'), str(work / 'stb.o'), '-lm', '-o', str(work / 'test')], check=True)
(work / 'modern-ui').mkdir()
(work / 'modern-ui/settings.ini').write_text('GameEncoding=windows-1252\nGameEncoding=utf-8\n')
subprocess.run([str(work / 'test')], cwd=work, check=True)
