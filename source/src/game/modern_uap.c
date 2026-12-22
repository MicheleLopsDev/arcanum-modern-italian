#include "game/modern_uap.h"
#include <tig/tig.h>
#include "game/gamelib.h"
#include "game/dialog_pack_encoding.h"

#define UAP_ROOT_FR "modern-ui/uap-fr/active/"
#define UAP_ROOT_EN "modern-ui/uap-en/active/"
/* French UAP + hotfix uses five slots; Spanish uses English UAP's spare slots. */
static char module_paths[6][TIG_MAX_PATH];
static bool disabled;
#define UAP_SPANISH UAP_ROOT_EN "hotfix/spanish/"
static bool spanish;

bool modern_uap_spanish(void)
{
    return spanish;
}

static bool marker_matches(const char* path, const char* expected)
{
    FILE* file = fopen(path, "rb");
    if (!file) return false;
    char marker[32];
    size_t size = fread(marker, 1, sizeof(marker), file);
    fclose(file);
    return size == strlen(expected) && !memcmp(marker, expected, size);
}

static const char* active_root(void)
{
    const char* roots[] = {UAP_ROOT_FR, UAP_ROOT_EN};
    const char* versions[] = {"2.0.2-fr-1\n", "2.0.2-en-1\n"};
    for (size_t i = 0; i < SDL_arraysize(roots); i++) {
        char path[TIG_MAX_PATH], marker[32] = {0};
        snprintf(path, sizeof(path), "%sready", roots[i]);
        FILE* file = fopen(path, "rb");
        if (!file) continue;
        size_t size = fread(marker, 1, sizeof(marker) - 1, file);
        fclose(file);
        if (size == strlen(versions[i]) && !strcmp(marker, versions[i])) return roots[i];
    }
    return NULL;
}

bool modern_uap_ready(void)
{
    return !disabled && active_root() && !tig_file_exists("Arcanum5.dat", NULL);
}

static const char* hotfix_root(void)
{
    const char* roots[] = {
        UAP_ROOT_FR "hotfix/", UAP_ROOT_EN "hotfix/",
        "modern-ui/uap-hotfix/fr/active/", "modern-ui/uap-hotfix/en/active/"
    };
    const char* base = modern_uap_ready() ? active_root() : NULL;
    bool manual = !base && tig_file_exists("Arcanum5.dat", NULL);
    for (int i = 0; i < 4; i++) {
        if (i < 2 && (!base || strcmp(base, i == 0 ? UAP_ROOT_FR : UAP_ROOT_EN))) continue;
        if (i >= 2 && !manual) continue;
        char path[TIG_MAX_PATH], marker[40] = {0};
        snprintf(path, sizeof(path), "%sready", roots[i]);
        FILE* file = fopen(path, "rb");
        if (!file) continue;
        size_t size = fread(marker, 1, sizeof(marker) - 1, file);
        fclose(file);
        // Keep the installed version active if the player declines the upgrade.
        const char* current = i % 2 ? "1.2.0-en-1\n" : "1.2.0-fr-1\n";
        const char* previous = i % 2 ? "1.1.0-en-1\n" : "1.1.0-fr-1\n";
        if (size != strlen(current) || (strcmp(marker, current) && strcmp(marker, previous))) continue;
        const char* files[] = {"Arcanum8.dat", "Arcanum.PATCH8", "french-module.dat"};
        bool complete = true;
        for (int j = 0; j < (i % 2 ? 2 : 3); j++) {
            snprintf(path, sizeof(path), "%s%s", roots[i], files[j]);
            file = fopen(path, "rb");
            if (!file) {
                complete = false;
                break;
            }
            fclose(file);
        }
        if (complete) return roots[i];
    }
    return NULL;
}

static bool hotfix_load(void)
{
    const char* root = hotfix_root();
    if (!root) return true;
    char path[TIG_MAX_PATH];
    snprintf(path, sizeof(path), "%sArcanum8.dat", root);
    return tig_file_repository_add(path);
}

static bool language_pack_manifest_utf8(const char* mounted_directory)
{
    /* TIG provides the path it actually stored after resolving the original
     * mount. Derive the manifest from that same directory's parent. */
#ifdef _WIN32
    const char* slash = strrchr(mounted_directory, '\\');
#else
    const char* slash = strrchr(mounted_directory, '/');
#endif
    if (slash == NULL || slash == mounted_directory
        || (SDL_strcasecmp(slash + 1, "global") != 0 && SDL_strcasecmp(slash + 1, "module") != 0)) {
        return false;
    }

    char manifest[TIG_MAX_PATH];
    size_t parent_length = (size_t)(slash - mounted_directory) + 1;
    const char filename[] = "pack.json";
    if (parent_length > sizeof(manifest) - sizeof(filename)) {
        return false;
    }
    memcpy(manifest, mounted_directory, parent_length);
    memcpy(manifest + parent_length, filename, sizeof(filename));
    SDL_PathInfo info;
    if (!SDL_GetPathInfo(manifest, &info) || info.type != SDL_PATHTYPE_FILE || info.size > DIALOG_PACK_MANIFEST_LIMIT) {
        return false;
    }
    FILE* file = fopen(manifest, "rb");
    if (file == NULL) {
        return false;
    }

    uint8_t* bytes = malloc(DIALOG_PACK_MANIFEST_LIMIT + 1);
    bool utf8 = false;
    if (bytes != NULL) {
        size_t count = fread(bytes, 1, DIALOG_PACK_MANIFEST_LIMIT + 1, file);
        utf8 = !ferror(file) && feof(file) && dialog_pack_declares_utf8(bytes, count);
        free(bytes);
    }
    fclose(file);
    return utf8;
}

static bool language_pack_directory(char path[TIG_MAX_PATH], const char* directory)
{
    const char* language = SDL_getenv("ARCANUM_UI_LANGUAGE");
    if (!language || !strcmp(language, "off")) return false;
    size_t length = SDL_strlen(language);
    if (length < 2 || length > 15) return false;
    for (size_t i = 0; i < length; i++) {
        if ((language[i] < 'a' || language[i] > 'z') && language[i] != '-') return false;
    }
    SDL_snprintf(path, TIG_MAX_PATH, "modern-ui/language-packs/%s/%s", language, directory);
    SDL_PathInfo info;
    return SDL_GetPathInfo(path, &info) && info.type == SDL_PATHTYPE_DIRECTORY;
}

static bool load_language_pack(void)
{
    char path[TIG_MAX_PATH];
    return !language_pack_directory(path, "global")
        || tig_file_repository_add_pack(path, language_pack_manifest_utf8);
}

bool modern_uap_load(void)
{
    spanish = false;
    if (!modern_uap_ready()) return hotfix_load() && load_language_pack();
    const char* root = active_root();
    bool french = !strcmp(root, UAP_ROOT_FR);
    const char* archives[] = {
        "global/arcanum5.dat", "global/arcanumxambient.dat",
        "global/arcanumxanims1base.dat", "global/arcanumxanims2dupes.dat",
        "global/arcanumxanims3uap.dat", "global/arcanumxraces.dat",
        "french-global.dat", "data"
    };
    for (size_t i = 0; i < SDL_arraysize(archives); i++) {
        if (!french && !strcmp(archives[i], "french-global.dat")) continue;
        char path[TIG_MAX_PATH];
        snprintf(path, sizeof(path), "%s%s", root, archives[i]);
        if (!tig_file_repository_add(path)) {
            tig_debug_printf("Cannot mount UAP overlay: %s\n", path);
            for (size_t j = 0; j < i; j++) {
                if (!french && !strcmp(archives[j], "french-global.dat")) continue;
                snprintf(path, sizeof(path), "%s%s", root, archives[j]);
                tig_file_repository_remove(path);
            }
            disabled = true;
            return false;
        }
    }
    if (!hotfix_load()) return false;
    if (!SDL_getenv("ARCANUM_UI_LANGUAGE") && !french && hotfix_root()
        && marker_matches(UAP_ROOT_EN "hotfix/ready", "1.2.0-en-1\n")
        && marker_matches(UAP_SPANISH "ready", "v3-1.2.0-es-1\n")) {
        FILE* module = fopen(UAP_SPANISH "module.dat", "rb");
        if (!module) return false;
        fclose(module);
        if (!tig_file_repository_add(UAP_SPANISH "global.dat")) return false;
        spanish = true;
    }
    return load_language_pack();
}

static bool module_path_mount_pack(const char* path, size_t* mounted, bool is_pack)
{
    if (*mounted >= SDL_arraysize(module_paths)) {
        tig_debug_printf("Cannot track another module overlay: %s\n", path);
        return false;
    }
    if (!(is_pack ? tig_file_repository_add_pack(path, language_pack_manifest_utf8) : tig_file_repository_add(path))) return false;
    SDL_strlcpy(module_paths[(*mounted)++], path, TIG_MAX_PATH);
    return true;
}

static bool module_path_mount(const char* path, size_t* mounted)
{
    return module_path_mount_pack(path, mounted, false);
}

bool modern_uap_module_load(const char* module)
{
    modern_uap_module_unload();
    size_t mounted = 0;
    if (modern_uap_ready()) {
        const char* root = active_root();
        const char* files[3] = {0};
        if (!SDL_strcasecmp(module, "Arcanum")) {
            files[0] = "modules/arcanum.patch1";
            files[1] = "modules/arcanum.patch9";
            if (!strcmp(root, UAP_ROOT_FR)) files[2] = "french-module.dat";
        } else if (!SDL_strcasecmp(module, "Vormantown")) {
            files[0] = "modules/vormantown.patch9";
        }
        for (int i = 0; i < 3 && files[i]; i++) {
            char path[TIG_MAX_PATH];
            snprintf(path, sizeof(path), "%s%s", root, files[i]);
            if (!module_path_mount(path, &mounted)) goto failed;
        }
    }
    const char* hotfix = hotfix_root();
    if (hotfix && !SDL_strcasecmp(module, "Arcanum")) {
        const char* files[] = {"Arcanum.PATCH8", "french-module.dat"};
        bool french = strstr(hotfix, "/fr/") || strstr(hotfix, "uap-fr/");
        for (int i = 0; i < (french ? 2 : 1); i++) {
            char path[TIG_MAX_PATH];
            snprintf(path, sizeof(path), "%s%s", hotfix, files[i]);
            if (!module_path_mount(path, &mounted)) goto failed;
        }
    }
    if (spanish && !SDL_strcasecmp(module, "Arcanum")
        && !module_path_mount(UAP_SPANISH "module.dat", &mounted)) goto failed;
    char path[TIG_MAX_PATH];
    if (!SDL_strcasecmp(module, "Arcanum") && language_pack_directory(path, "module")
        && !module_path_mount_pack(path, &mounted, true)) goto failed;
    return true;

failed:
    modern_uap_module_unload();
    return false;
}

void modern_uap_module_unload(void)
{
    for (size_t i = SDL_arraysize(module_paths); i > 0; i--) {
        char* path = module_paths[i - 1];
        if (*path) tig_file_repository_remove(path);
        *path = '\0';
    }
}

TigFile* modern_uap_original_sector(const char* path)
{
    if (!modern_uap_ready() && !hotfix_root()) return NULL;
    const char* module = gamelib_current_module_name_get();
    char archive[TIG_MAX_PATH];
    for (int patch = 9; patch >= -1; patch--) {
        if (patch >= 0) snprintf(archive, sizeof(archive), "./modules/%s.patch%d", module, patch);
        else snprintf(archive, sizeof(archive), "./modules/%s.dat", module);
        TigFile* stream = tig_file_fopen_repository(archive, path);
        if (stream) return stream;
    }
    return NULL;
}
