#include <assert.h>
#include <string.h>

#include "game/dialog_utf8_plain_file.h"

static bool after_parser(const uint8_t* bytes, size_t count)
{
    FILE* file = tmpfile();
    assert(file != NULL);
    assert(fwrite(bytes, 1, count, file) == count);
    assert(fseek(file, 0, SEEK_SET) == 0);
    char parsed[5];
    assert(fgets(parsed, sizeof(parsed), file) != NULL && !strcmp(parsed, "{ok}"));
    bool valid = dialog_utf8_validate_plain_file(file);
    assert(fclose(file) == 0);
    return valid;
}

int main(void)
{
    const uint8_t valid[] = "{ok}\r\n\xEF\xBF\xBD \xC5\x81 \xF0\x9F\x99\x82";
    const uint8_t invalid[] = "{ok}\r\n\xFF";
    const uint8_t nul[] = "{ok}\r\n\0suffix";
    const uint8_t truncated[] = "{ok}\r\n\xE2\x82";
    const uint8_t overlong[] = "{ok}\r\n\xE0\x80\x80";
    const uint8_t surrogate[] = "{ok}\r\n\xED\xA0\x80";
    const uint8_t outside[] = "{ok}\r\n\xF4\x90\x80\x80";
    assert(after_parser(valid, sizeof(valid) - 1));
    assert(!after_parser(invalid, sizeof(invalid) - 1));
    assert(!after_parser(nul, sizeof(nul) - 1));
    assert(!after_parser(truncated, sizeof(truncated) - 1));
    assert(!after_parser(overlong, sizeof(overlong) - 1));
    assert(!after_parser(surrogate, sizeof(surrogate) - 1));
    assert(!after_parser(outside, sizeof(outside) - 1));

    static uint8_t boundary[DIALOG_UTF8_FILE_LIMIT + 1];
    memset(boundary, 'x', sizeof(boundary));
    memcpy(boundary, "{ok}", 4);
    memcpy(boundary + 4095, "\xC5\x81", 2);
    assert(after_parser(boundary, DIALOG_UTF8_FILE_LIMIT));
    assert(!after_parser(boundary, sizeof(boundary)));
    return 0;
}
