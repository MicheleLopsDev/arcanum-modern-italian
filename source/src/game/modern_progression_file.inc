/* Native v1 progression sidecar. Award IDs stay opaque: the caller maps them
 * to game objects, while this unit owns file layout, validation and the tail. */
#include <stdio.h>

#define PROGRESSION_XP_MAX 2000000000
#define PROGRESSION_GROUPS 128
#define ENCOUNTER_GRACE_MS 5000

/* Existing v1 readers stop after the pending awards. Keep that prefix intact
 * and identify the optional settings block separately. */
static const char rules_tag[4] = {'X','P','R','1'};

static bool valid_rules(ProgressionRules rules)
{
    return (rules.cap == 0 || rules.cap == 50 || rules.cap == 100)
        && rules.rate >= 25 && rules.rate <= 100 && rules.rate % 25 == 0;
}

typedef enum ProgressionFileResult {
    PROGRESSION_FILE_OK,
    PROGRESSION_FILE_RECOVERED_RULES,
    PROGRESSION_FILE_OPEN_FAILED,
    PROGRESSION_FILE_INVALID,
} ProgressionFileResult;

static bool progression_file_save(const char* path, unsigned grace, int count,
    void* id, size_t id_size, int (*award)(int, void*),
    ProgressionRules rules, unsigned remainder)
{
    TigFile* file = tig_file_fopen(path, "wb");
    if (file == NULL) return false;

    unsigned version = 1;
    bool ok = tig_file_fwrite(&version, sizeof(version), 1, file) == 1
        && tig_file_fwrite(&grace, sizeof(grace), 1, file) == 1
        && tig_file_fwrite(&count, sizeof(count), 1, file) == 1;
    for (int i = 0; ok && i < count; i++) {
        int amount = award(i, id);
        ok = tig_file_fwrite(id, id_size, 1, file) == 1
            && tig_file_fwrite(&amount, sizeof(amount), 1, file) == 1;
    }

    if (ok) {
        ok = tig_file_fwrite(rules_tag, sizeof(rules_tag), 1, file) == 1
            && tig_file_fwrite(&rules.cap, sizeof(int), 1, file) == 1
            && tig_file_fwrite(&rules.rate, sizeof(int), 1, file) == 1
            && tig_file_fwrite(&remainder, sizeof(remainder), 1, file) == 1;
    }
    if (tig_file_fclose(file) != 0) ok = false;
    return ok;
}

static ProgressionFileResult progression_file_load(const char* path,
    void* id, size_t id_size, bool (*award)(const void*, int),
    unsigned* grace_out, ProgressionRules* rules, unsigned* remainder)
{
    /* Older campaigns always used the extended curve at the normal rate. */
    *rules = (ProgressionRules){0, 100};
    *remainder = 0;
    *grace_out = 0;
    if (!tig_file_exists(path, NULL)) return PROGRESSION_FILE_OK;

    TigFile* file = tig_file_fopen(path, "rb");
    if (file == NULL) return PROGRESSION_FILE_OPEN_FAILED;

    unsigned version = 0, grace = 0;
    int count = 0;
    bool ok = tig_file_fread(&version, sizeof(version), 1, file) == 1 && version == 1
        && tig_file_fread(&grace, sizeof(grace), 1, file) == 1 && grace <= ENCOUNTER_GRACE_MS
        && tig_file_fread(&count, sizeof(count), 1, file) == 1 && count >= 0 && count <= PROGRESSION_GROUPS;
    for (int i = 0; ok && i < count; i++) {
        int amount;
        ok = tig_file_fread(id, id_size, 1, file) == 1
            && tig_file_fread(&amount, sizeof(amount), 1, file) == 1 && amount >= 0 && amount <= PROGRESSION_XP_MAX
            && award(id, amount);
    }

    ProgressionFileResult result = PROGRESSION_FILE_OK;
    if (ok) {
        int position = tig_file_ftell(file);
        int length = tig_file_filelength(file);
        if (position < 0 || length < position) {
            ok = false;
        } else if (length > position) {
            enum { XPR1_SIZE = 16 };
            _Static_assert(sizeof(rules_tag) + 2 * sizeof(int) + sizeof(unsigned) == XPR1_SIZE,
                "XPR1 must retain the native v1 wire layout");
            char tag[sizeof(rules_tag)];
            ProgressionRules loaded;
            unsigned loaded_remainder;
            // Establish the whole block and its tag before interpreting any field.
            ok = length - position == XPR1_SIZE
                && tig_file_fread(tag, sizeof(tag), 1, file) == 1
                && tig_file_fread(&loaded.cap, sizeof(loaded.cap), 1, file) == 1
                && tig_file_fread(&loaded.rate, sizeof(loaded.rate), 1, file) == 1
                && tig_file_fread(&loaded_remainder, sizeof(loaded_remainder), 1, file) == 1
                && memcmp(tag, rules_tag, sizeof(tag)) == 0;
            if (ok) {
                if (valid_rules(loaded) && loaded_remainder < 100 && loaded_remainder % 25 == 0) {
                    *rules = loaded;
                    *remainder = loaded_remainder;
                } else {
                    // The legacy defaults replace all three values together.
                    result = PROGRESSION_FILE_RECOVERED_RULES;
                }
            }
        }
        // Require a real clean EOF as well as the length reported by TIG.
        // In particular a narrowed length cannot disguise extra bytes.
        ok = ok && tig_file_ftell(file) == length && tig_file_fgetc(file) == EOF
            && tig_file_feof(file) && !tig_file_ferror(file);
    }

    if (tig_file_fclose(file) != 0) ok = false;
    if (!ok) return PROGRESSION_FILE_INVALID;
    *grace_out = grace;
    return result;
}
