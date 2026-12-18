#ifndef ARCANUM_GAME_TEXT_ENCODING_SELECTION_H_
#define ARCANUM_GAME_TEXT_ENCODING_SELECTION_H_

#include <stdio.h>

#define GAME_TEXT_ENCODING_ENV "ARCANUM_GAME_ENCODING"
#define GAME_TEXT_PRESENTATION_CAPACITY 8192

#define GAME_TEXT_SETTINGS_PATH "modern-ui/settings.ini"
#define GAME_TEXT_ENCODING_NAME_CAPACITY 32
#define GAME_TEXT_SETTINGS_LINE_CAPACITY 128

static inline bool game_text_read_encoding_line(const char* line, char* encoding)
{
    return sscanf(line, " GameEncoding = %31s", encoding) == 1;
}

static inline const char* game_text_select_encoding(const char* environment, const char* configured)
{
    return environment && *environment ? environment : configured;
}

static inline void game_text_read_configured_encoding(char* encoding)
{
    encoding[0] = '\0';
    FILE* file = fopen(GAME_TEXT_SETTINGS_PATH, "r");
    if (file) {
        char line[GAME_TEXT_SETTINGS_LINE_CAPACITY];
        while (fgets(line, sizeof(line), file)) {
            game_text_read_encoding_line(line, encoding);
        }
        fclose(file);
    }
}

static inline bool game_text_encoding_is_utf8(const char* name)
{
    return name && (!SDL_strcasecmp(name, "utf-8") || !SDL_strcasecmp(name, "utf8"));
}

#endif
