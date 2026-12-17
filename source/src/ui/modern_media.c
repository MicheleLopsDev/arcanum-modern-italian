#include "ui/modern_media.h"

#include <stdio.h>
#include <string.h>

#include <SDL3/SDL.h>

#define MEDIA_PREF "modern-ui/media.ini"
#define MEDIA_TEMP MEDIA_PREF ".tmp"
#define MEDIA_OFF "ReplacementMedia=off"
#define MEDIA_ON "ReplacementMedia=on"

static bool loaded;
static bool enabled = true;

bool modern_media_enabled(void)
{
    if (!loaded) {
        loaded = true;
        SDL_PathInfo info;
        if (!SDL_GetPathInfo(MEDIA_PREF, &info) || info.type != SDL_PATHTYPE_FILE || info.size > 64) {
            return enabled;
        }

        FILE* file = fopen(MEDIA_PREF, "rb");
        if (file != NULL) {
            char value[64];
            size_t length = fread(value, 1, sizeof(value), file);
            if (!ferror(file) && feof(file)) {
                enabled = !((length == sizeof(MEDIA_OFF) - 1 && memcmp(value, MEDIA_OFF, length) == 0)
                    || (length == sizeof(MEDIA_OFF "\n") - 1 && memcmp(value, MEDIA_OFF "\n", length) == 0)
                    || (length == sizeof(MEDIA_OFF "\r\n") - 1 && memcmp(value, MEDIA_OFF "\r\n", length) == 0));
            }
            fclose(file);
        }
    }
    return enabled;
}

bool modern_media_set(bool active)
{
    if (modern_media_enabled() == active) {
        return true;
    }

    FILE* file = fopen(MEDIA_TEMP, "wbx");
    if (file == NULL) {
        return false;
    }
    bool ok = fputs(active ? MEDIA_ON "\n" : MEDIA_OFF "\n", file) >= 0;
    ok = fclose(file) == 0 && ok;
    if (!ok || !SDL_RenamePath(MEDIA_TEMP, MEDIA_PREF)) {
        remove(MEDIA_TEMP);
        return false;
    }
    enabled = active;
    return true;
}
