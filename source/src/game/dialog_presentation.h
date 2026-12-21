#ifndef ARCANUM_GAME_DIALOG_PRESENTATION_H_
#define ARCANUM_GAME_DIALOG_PRESENTATION_H_

#include <stddef.h>

enum {
    DIALOG_CLASSIC_TEXT_CAPACITY = 1000,
    DIALOG_SOURCE_TEXT_LIMIT = 4095,
    DIALOG_MODERN_TEXT_CAPACITY = 8192,
};

/* Prefix of a valid UTF-8 span. If cutting, text[length] is still in the span. */
static inline size_t dialog_utf8_prefix_length(const char* text, size_t length, size_t limit)
{
    if (length <= limit) return length;
    while (limit != 0 && ((unsigned char)text[limit] & 0xC0) == 0x80) --limit;
    return limit;
}

#endif
