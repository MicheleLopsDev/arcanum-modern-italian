#ifndef MODERN_ENCODING_H
#define MODERN_ENCODING_H

#include <SDL3/SDL.h>
#include <string.h>

#include "game/text_encoding_selection.h"

static const unsigned short cp1252[32] = {
    0x20AC,0x81,0x201A,0x192,0x201E,0x2026,0x2020,0x2021,
    0x2C6,0x2030,0x160,0x2039,0x152,0x8D,0x17D,0x8F,
    0x90,0x2018,0x2019,0x201C,0x201D,0x2022,0x2013,0x2014,
    0x2DC,0x2122,0x161,0x203A,0x153,0x9D,0x17E,0x178};

static const Uint16 cp1250[128] = {
    0x20AC, 0xFFFD, 0x201A, 0xFFFD, 0x201E, 0x2026, 0x2020, 0x2021,
    0xFFFD, 0x2030, 0x0160, 0x2039, 0x015A, 0x0164, 0x017D, 0x0179,
    0xFFFD, 0x2018, 0x2019, 0x201C, 0x201D, 0x2022, 0x2013, 0x2014,
    0xFFFD, 0x2122, 0x0161, 0x203A, 0x015B, 0x0165, 0x017E, 0x017A,
    0x00A0, 0x02C7, 0x02D8, 0x0141, 0x00A4, 0x0104, 0x00A6, 0x00A7,
    0x00A8, 0x00A9, 0x015E, 0x00AB, 0x00AC, 0x00AD, 0x00AE, 0x017B,
    0x00B0, 0x00B1, 0x02DB, 0x0142, 0x00B4, 0x00B5, 0x00B6, 0x00B7,
    0x00B8, 0x0105, 0x015F, 0x00BB, 0x013D, 0x02DD, 0x013E, 0x017C,
    0x0154, 0x00C1, 0x00C2, 0x0102, 0x00C4, 0x0139, 0x0106, 0x00C7,
    0x010C, 0x00C9, 0x0118, 0x00CB, 0x011A, 0x00CD, 0x00CE, 0x010E,
    0x0110, 0x0143, 0x0147, 0x00D3, 0x00D4, 0x0150, 0x00D6, 0x00D7,
    0x0158, 0x016E, 0x00DA, 0x0170, 0x00DC, 0x00DD, 0x0162, 0x00DF,
    0x0155, 0x00E1, 0x00E2, 0x0103, 0x00E4, 0x013A, 0x0107, 0x00E7,
    0x010D, 0x00E9, 0x0119, 0x00EB, 0x011B, 0x00ED, 0x00EE, 0x010F,
    0x0111, 0x0144, 0x0148, 0x00F3, 0x00F4, 0x0151, 0x00F6, 0x00F7,
    0x0159, 0x016F, 0x00FA, 0x0171, 0x00FC, 0x00FD, 0x0163, 0x02D9
};

static const Uint16 cp1251[128] = {
    0x0402, 0x0403, 0x201A, 0x0453, 0x201E, 0x2026, 0x2020, 0x2021,
    0x20AC, 0x2030, 0x0409, 0x2039, 0x040A, 0x040C, 0x040B, 0x040F,
    0x0452, 0x2018, 0x2019, 0x201C, 0x201D, 0x2022, 0x2013, 0x2014,
    0xFFFD, 0x2122, 0x0459, 0x203A, 0x045A, 0x045C, 0x045B, 0x045F,
    0x00A0, 0x040E, 0x045E, 0x0408, 0x00A4, 0x0490, 0x00A6, 0x00A7,
    0x0401, 0x00A9, 0x0404, 0x00AB, 0x00AC, 0x00AD, 0x00AE, 0x0407,
    0x00B0, 0x00B1, 0x0406, 0x0456, 0x0491, 0x00B5, 0x00B6, 0x00B7,
    0x0451, 0x2116, 0x0454, 0x00BB, 0x0458, 0x0405, 0x0455, 0x0457,
    0x0410, 0x0411, 0x0412, 0x0413, 0x0414, 0x0415, 0x0416, 0x0417,
    0x0418, 0x0419, 0x041A, 0x041B, 0x041C, 0x041D, 0x041E, 0x041F,
    0x0420, 0x0421, 0x0422, 0x0423, 0x0424, 0x0425, 0x0426, 0x0427,
    0x0428, 0x0429, 0x042A, 0x042B, 0x042C, 0x042D, 0x042E, 0x042F,
    0x0430, 0x0431, 0x0432, 0x0433, 0x0434, 0x0435, 0x0436, 0x0437,
    0x0438, 0x0439, 0x043A, 0x043B, 0x043C, 0x043D, 0x043E, 0x043F,
    0x0440, 0x0441, 0x0442, 0x0443, 0x0444, 0x0445, 0x0446, 0x0447,
    0x0448, 0x0449, 0x044A, 0x044B, 0x044C, 0x044D, 0x044E, 0x044F
};

typedef enum GameTextEncoding {
    GAME_TEXT_CP1252,
    GAME_TEXT_CP1250,
    GAME_TEXT_CP1251,
    GAME_TEXT_UTF8,
} GameTextEncoding;

static GameTextEncoding game_encoding = GAME_TEXT_CP1252;

static GameTextEncoding parse_game_encoding(const char* name)
{
    if (!SDL_strcasecmp(name, "windows-1250") || !SDL_strcasecmp(name, "cp1250"))
        return GAME_TEXT_CP1250;
    if (!SDL_strcasecmp(name, "windows-1251") || !SDL_strcasecmp(name, "cp1251"))
        return GAME_TEXT_CP1251;
    if (game_text_encoding_is_utf8(name))
        return GAME_TEXT_UTF8;
    return GAME_TEXT_CP1252;
}

static const Uint16* game_text_table(GameTextEncoding encoding)
{
    if (encoding == GAME_TEXT_CP1250) return cp1250;
    if (encoding == GAME_TEXT_CP1251) return cp1251;
    return NULL;
}

static bool append_utf8(char** dst, size_t* available, Uint32 codepoint)
{
    char bytes[4];
    size_t width = SDL_UCS4ToUTF8(codepoint, bytes) - bytes;
    if (width >= *available) return false;
    memcpy(*dst, bytes, width);
    *dst += width;
    *available -= width;
    return true;
}

/* Game resources and save fields stay in their configured encoding. The
 * native renderer and SDL text input use UTF-8 at the UI boundary. */
static void from_game(const char* src, char* dst, size_t capacity)
{
    if (!capacity) return;
    const Uint16* table = game_text_table(game_encoding);
    while (src && *src) {
        Uint32 codepoint;
        if (game_encoding == GAME_TEXT_UTF8) {
            codepoint = SDL_StepUTF8(&src, NULL);
            if (codepoint == 0xFEFF) continue;
        } else {
            unsigned byte = (unsigned char)*src++;
            if (table && byte >= 128) codepoint = table[byte - 128];
            else if (byte >= 128 && byte < 160) codepoint = cp1252[byte - 128];
            else codepoint = byte;
        }
        if (codepoint < 128) {
            if (capacity <= 1) break;
            *dst++ = (char)codepoint;
            capacity--;
        } else if (!append_utf8(&dst, &capacity, codepoint)) {
            break;
        }
    }
    *dst = 0;
}

static void to_encoding(GameTextEncoding encoding, const char* src, char* dst, size_t capacity)
{
    if (!capacity) return;
    const Uint16* table = game_text_table(encoding);
    while (*src && capacity > 1) {
        Uint32 c = SDL_StepUTF8(&src, NULL);
        if (c < 32 || (c >= 127 && c < 160) || c == 0xFEFF || c == 0xFFFD) continue;
        if (encoding == GAME_TEXT_UTF8) {
            if (!append_utf8(&dst, &capacity, c)) break;
            continue;
        }
        if (table && c >= 128) {
            size_t index = 0;
            while (index < 128 && table[index] != c) index++;
            if (index == 128) continue;
            c = 128 + index;
        } else if (c > 255) {
            size_t index = 0;
            while (index < SDL_arraysize(cp1252) && cp1252[index] != c) index++;
            if (index == SDL_arraysize(cp1252)) continue;
            c = 128 + index;
        }
        *dst++ = (char)c;
        capacity--;
    }
    *dst = 0;
}

static void to_game(const char* src, char* dst, size_t capacity)
{
    to_encoding(game_encoding, src, dst, capacity);
}

#endif
