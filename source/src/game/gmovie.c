#include "game/gmovie.h"

#include <stdio.h>

#include "game/gsound.h"
#include "game/mes.h"
#include "ui/modern_media.h"

/**
 * "movies.mes"
 *
 * 0x59F02C
 */
static mes_file_handle_t movies_mes_file = MES_FILE_HANDLE_INVALID;

/**
 * Called when a module is being loaded.
 *
 * 0x40DE20
 */
bool gmovie_mod_load(void)
{
    // Load "movies.mes" (might be absent).
    if (!mes_load("movies\\movies.mes", &movies_mes_file)) {
        movies_mes_file = MES_FILE_HANDLE_INVALID;
    }

    return true;
}

/**
 * Called when a module is being unloaded.
 *
 * 0x40DE50
 */
void gmovie_mod_unload(void)
{
    // Unload "movies.mes".
    if (movies_mes_file != MES_FILE_HANDLE_INVALID) {
        mes_unload(movies_mes_file);
        movies_mes_file = MES_FILE_HANDLE_INVALID;
    }
}

/**
 * Plays a game movie specified by ID (from "movies.mes" file).
 *
 * 0x40DE70
 */
void gmovie_play(int movie, GameMovieFlags flags, int sound_track)
{
    MesFileEntry mes_file_entry;
    char path[TIG_MAX_PATH];

    // Check if "movies.mes" was successfully initialized.
    if (movies_mes_file == MES_FILE_HANDLE_INVALID) {
        return;
    }

    // Search for file name in "movies.mes".
    mes_file_entry.num = movie;
    if (!mes_search(movies_mes_file, &mes_file_entry)) {
        return;
    }

    // Build a full movie path and play it.
    snprintf(path, sizeof(path), "movies\\%s", mes_file_entry.str);
    gmovie_play_path(path, flags, sound_track);
}

/**
 * Plays a game movie specified by its file path.
 *
 * 0x40DEE0
 */
void gmovie_play_path(const char* path, GameMovieFlags flags, int sound_track)
{
    char temp_path[TIG_MAX_PATH];
    unsigned int movie_flags;

    // Presentation-only replacements live outside the campaign data and map cache.
    char replacement[TIG_MAX_PATH] = {0};
    SDL_PathInfo info;
    if (modern_media_enabled() && SDL_strncasecmp(path, "movies\\", 7) == 0) {
        const char* filename = path + 7;
        size_t length = SDL_strlen(filename);
        if (length > 4 && SDL_strcasecmp(filename + length - 4, ".bik") == 0
            && !SDL_strchr(filename, '/') && !SDL_strchr(filename, '\\')) {
            int written = SDL_snprintf(replacement, sizeof(replacement), "modern-ui/hd-movies/%s", filename);
            if (written < 0 || (size_t)written >= sizeof(replacement)
                || !SDL_GetPathInfo(replacement, &info) || info.type != SDL_PATHTYPE_FILE) {
                replacement[0] = '\0';
            }
        }
    }

    // The movie player needs a physical path, including for archived movies.
    if (!*replacement && !tig_file_extract(path, temp_path)) return;

    // Lock game sound system to ensure exclusive audio access during movie
    // playback.
    gsound_lock();

    // Convert game movie flags to TIG movie flags.
    movie_flags = 0;

    if ((flags & GAME_MOVIE_FADE_IN) != 0) {
        movie_flags |= TIG_MOVIE_FADE_IN;
    }

    if ((flags & GAME_MOVIE_FADE_OUT) != 0) {
        movie_flags |= TIG_MOVIE_FADE_OUT;
    }

    if ((flags & GAME_MOVIE_IGNORE_KEYBOARD) != 0) {
        movie_flags |= TIG_MOVIE_IGNORE_KEYBOARD;
    }

    if ((flags & GAME_MOVIE_NO_FINAL_FLIP) != 0) {
        movie_flags |= TIG_MOVIE_NO_FINAL_FLIP;
    }

    // Play the movie. This is a blocking call, which will return when movie
    // playback ends.
    if (!*replacement) {
        tig_movie_play(temp_path, movie_flags, sound_track);
    } else if (tig_movie_play(replacement, movie_flags, sound_track) != TIG_OK
        && tig_file_extract(path, temp_path)) {
        tig_movie_play(temp_path, movie_flags, sound_track);
    }

    // Resume sound system.
    gsound_unlock();
}
