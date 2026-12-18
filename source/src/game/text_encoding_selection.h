#ifndef ARCANUM_GAME_TEXT_ENCODING_SELECTION_H_
#define ARCANUM_GAME_TEXT_ENCODING_SELECTION_H_

#define GAME_TEXT_ENCODING_ENV "ARCANUM_GAME_ENCODING"
#define GAME_TEXT_PRESENTATION_CAPACITY 8192

static inline bool game_text_encoding_is_utf8(const char* name)
{
    return name && (!SDL_strcasecmp(name, "utf-8") || !SDL_strcasecmp(name, "utf8"));
}

#endif
