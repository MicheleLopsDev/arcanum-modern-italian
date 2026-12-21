#ifndef ARCANUM_DIALOG_UTF8_GATE_H_
#define ARCANUM_DIALOG_UTF8_GATE_H_

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

/* Uncompressed DLG size: published RU/UK 1.0.4 maxima 186971/176890 bytes. */
enum { DIALOG_UTF8_FILE_LIMIT = 1024 * 1024 };

typedef struct DialogUtf8Gate {
    size_t count;
    unsigned int pending;
    uint8_t min;
    uint8_t max;
} DialogUtf8Gate;

static inline bool dialog_utf8_gate_feed(DialogUtf8Gate* state, const uint8_t* bytes, size_t count)
{
    if (count > DIALOG_UTF8_FILE_LIMIT - state->count) {
        return false;
    }
    state->count += count;
    for (size_t i = 0; i < count; ++i) {
        uint8_t byte = bytes[i];
        if (state->pending) {
            if (byte < state->min || byte > state->max) {
                return false;
            }
            --state->pending;
            state->min = 0x80;
            state->max = 0xBF;
        } else if (byte == 0) {
            return false;
        } else if (byte >= 0x80) {
            state->min = 0x80;
            state->max = 0xBF;
            if (byte >= 0xC2 && byte <= 0xDF) {
                state->pending = 1;
            } else if (byte >= 0xE0 && byte <= 0xEF) {
                state->pending = 2;
                if (byte == 0xE0) state->min = 0xA0;
                if (byte == 0xED) state->max = 0x9F;
            } else if (byte >= 0xF0 && byte <= 0xF4) {
                state->pending = 3;
                if (byte == 0xF0) state->min = 0x90;
                if (byte == 0xF4) state->max = 0x8F;
            } else {
                return false;
            }
        }
    }
    return true;
}

/* Requires raw byte mode and an already-open plain stream. Call only after
 * parsing; its position and indicators are not restored. */
static inline bool dialog_utf8_validate_raw_file(FILE* stream)
{
    if (ferror(stream) || fseek(stream, 0, SEEK_SET) != 0) {
        return false;
    }
    DialogUtf8Gate state = { 0 };
    uint8_t bytes[4096];
    for (;;) {
        /* One byte beyond the limit is enough to reject an oversized file. */
        size_t remaining = DIALOG_UTF8_FILE_LIMIT - state.count;
        size_t request = remaining >= sizeof(bytes) ? sizeof(bytes) : remaining + 1;
        size_t count = fread(bytes, 1, request, stream);
        if (!dialog_utf8_gate_feed(&state, bytes, count) || ferror(stream)) {
            return false;
        }
        if (count < request) {
            return feof(stream) && state.pending == 0;
        }
    }
}

#endif
