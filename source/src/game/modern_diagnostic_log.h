#ifndef MODERN_DIAGNOSTIC_LOG_H_
#define MODERN_DIAGNOSTIC_LOG_H_

#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <SDL3/SDL_filesystem.h>

#ifdef SDL_PLATFORM_IOS
#include <sys/stat.h>
#else
#include <SDL3/SDL_error.h>
#endif

static inline bool modern_diagnostic_log_size(const char* path, uint64_t* size)
{
#ifdef SDL_PLATFORM_IOS
    // iOS launches in Documents; SDL relative filesystem calls use App Support.
    struct stat info;
    if (stat(path, &info) != 0 || !S_ISREG(info.st_mode) || info.st_size < 0) {
        return false;
    }
    *size = (uint64_t)info.st_size;
#else
    SDL_PathInfo info;
    if (!SDL_GetPathInfo(path, &info) || info.type != SDL_PATHTYPE_FILE) {
        return false;
    }
    *size = info.size;
#endif
    return true;
}

static inline bool modern_diagnostic_log_replace(const char* path, const char* previous)
{
#ifdef SDL_PLATFORM_IOS
    return rename(path, previous) == 0;
#else
    return SDL_RenamePath(path, previous);
#endif
}

// Best effort: preserve errno and never grow an unrotatable active log.
static inline void modern_diagnostic_log_append(const char* path, const char* previous, const char* message)
{
    const size_t limit = 1024 * 1024;
    int saved_errno = errno;
    size_t length = strlen(message);
    FILE* log = length < limit ? fopen(path, "ab") : NULL;
    if (log != NULL) {
#ifndef SDL_PLATFORM_IOS
        const char* error = SDL_GetError();
        char* saved_error = NULL;
        if (*error != '\0') {
            size_t error_size = strlen(error) + 1;
            saved_error = malloc(error_size);
            if (saved_error == NULL) {
                fclose(log);
                errno = saved_errno;
                return;
            }
            memcpy(saved_error, error, error_size);
        }
#endif
        uint64_t size;
        if (!modern_diagnostic_log_size(path, &size)) {
            fclose(log);
            log = NULL;
        } else if (size > limit - 1 - length) {
            int closed = fclose(log);
            // Replace in one operation so a failed rotation leaves both logs intact.
            log = closed == 0 && modern_diagnostic_log_replace(path, previous) ? fopen(path, "ab") : NULL;
        }
        if (log != NULL) {
            fprintf(log, "%s\n", message);
            fclose(log);
        }
#ifndef SDL_PLATFORM_IOS
        if (saved_error != NULL) {
            if (strcmp(saved_error, SDL_GetError()) != 0) {
                SDL_SetError("%s", saved_error);
            }
            free(saved_error);
        } else if (*SDL_GetError() != '\0') {
            SDL_ClearError();
        }
#endif
    }
    errno = saved_errno;
}

#endif
