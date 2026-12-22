#ifndef ARCANUM_DIALOG_PACK_ENCODING_H_
#define ARCANUM_DIALOG_PACK_ENCODING_H_

#include "game/dialog_utf8_gate.h"

#include <string.h>

/* Narrow declaration recognizer, not a pack validator. Match the launcher's
 * manifest byte bound; fail closed at our own recursion limit. */
enum { DIALOG_PACK_MANIFEST_LIMIT = 1024 * 1024,
    DIALOG_PACK_JSON_DEPTH = 32 };

typedef struct DialogPackJson {
    const uint8_t* pos;
    const uint8_t* end;
    bool saw_encoding;
    bool utf8;
} DialogPackJson;

static inline int dialog_pack_peek(const DialogPackJson* json)
{
    return json->pos == json->end ? EOF : *json->pos;
}

static inline void dialog_pack_space(DialogPackJson* json)
{
    int c;
    while ((c = dialog_pack_peek(json)) == ' ' || c == '\t' || c == '\n' || c == '\r') {
        ++json->pos;
    }
}

static inline bool dialog_pack_take(DialogPackJson* json, int ch)
{
    if (dialog_pack_peek(json) != ch) {
        return false;
    }
    ++json->pos;
    return true;
}

static inline bool dialog_pack_hex(DialogPackJson* json, unsigned int* code)
{
    *code = 0;
    for (int i = 0; i < 4; ++i) {
        int c = dialog_pack_peek(json);
        if ('0' <= c && c <= '9')
            c -= '0';
        else if ('a' <= c && c <= 'f')
            c -= 'a' - 10;
        else if ('A' <= c && c <= 'F')
            c -= 'A' - 10;
        else
            return false;
        ++json->pos;
        *code = (*code << 4) + (unsigned int)c;
    }
    return true;
}

static inline bool dialog_pack_string(DialogPackJson* json, const char* token, bool* match)
{
    if (!dialog_pack_take(json, '"')) return false;
    for (;;) {
        int c = dialog_pack_peek(json);
        if (c < 0x20) return false;
        ++json->pos;
        if (c == '"') {
            if (match) *match = token != NULL && *token == '\0';
            return true;
        }
        if (c == '\\') {
            c = dialog_pack_peek(json);
            if (c == EOF) return false;
            ++json->pos;
            if (c == 'u') {
                unsigned int code;
                if (!dialog_pack_hex(json, &code)) return false;
                if (0xD800 <= code && code <= 0xDBFF) {
                    unsigned int low;
                    if (!dialog_pack_take(json, '\\') || !dialog_pack_take(json, 'u')
                        || !dialog_pack_hex(json, &low) || low < 0xDC00 || low > 0xDFFF) {
                        return false;
                    }
                    code = 0x10000;
                } else if (0xDC00 <= code && code <= 0xDFFF) {
                    return false;
                }
                c = (int)code;
            } else if (strchr("\"\\/bfnrt", c) == NULL) {
                return false;
            } else if (c != '"' && c != '\\' && c != '/') {
                c = 0; /* Escaped controls cannot match either ASCII token. */
            }
        }
        /* Only ASCII tokens are compared; unescaped UTF-8 was validated. */
        if (token) token = *token && c == (unsigned char)*token ? token + 1 : NULL;
    }
}

static inline bool dialog_pack_digits(DialogPackJson* json)
{
    const uint8_t* start = json->pos;
    int c;
    while ('0' <= (c = dialog_pack_peek(json)) && c <= '9')
        ++json->pos;
    return json->pos != start;
}

static inline bool dialog_pack_number(DialogPackJson* json)
{
    dialog_pack_take(json, '-');
    if (!dialog_pack_take(json, '0') && !dialog_pack_digits(json)) return false;
    if (dialog_pack_take(json, '.') && !dialog_pack_digits(json)) return false;
    if (dialog_pack_take(json, 'e') || dialog_pack_take(json, 'E')) {
        if (!dialog_pack_take(json, '+')) dialog_pack_take(json, '-');
        return dialog_pack_digits(json);
    }
    return true;
}

static inline bool dialog_pack_value(DialogPackJson* json, int depth)
{
    dialog_pack_space(json);
    int c = dialog_pack_peek(json);
    if (c == '"') return dialog_pack_string(json, NULL, NULL);
    if (c == '-' || ('0' <= c && c <= '9')) return dialog_pack_number(json);
    if (c == 'n' || c == 't' || c == 'f') {
        const char* literal = c == 'n' ? "null" : c == 't' ? "true"
                                                           : "false";
        while (*literal)
            if (!dialog_pack_take(json, *literal++)) return false;
        return true;
    }
    if (depth >= DIALOG_PACK_JSON_DEPTH || (c != '{' && c != '[')) return false;
    ++json->pos;
    int end = c == '{' ? '}' : ']';
    dialog_pack_space(json);
    if (dialog_pack_take(json, end)) return true;

    for (;;) {
        if (c == '{') {
            bool encoding = false;
            if (!dialog_pack_string(json, depth == 0 ? "encoding" : NULL, &encoding)) return false;
            dialog_pack_space(json);
            if (!dialog_pack_take(json, ':')) return false;
            if (encoding) {
                if (json->saw_encoding) return false;
                json->saw_encoding = true;
                dialog_pack_space(json);
                if (!dialog_pack_string(json, "utf-8", &json->utf8)) return false;
            } else if (!dialog_pack_value(json, depth + 1)) {
                return false;
            }
        } else if (!dialog_pack_value(json, depth + 1)) {
            return false;
        }
        dialog_pack_space(json);
        if (dialog_pack_take(json, end)) return true;
        if (!dialog_pack_take(json, ',')) return false;
        dialog_pack_space(json);
    }
}

static inline bool dialog_pack_declares_utf8(const uint8_t* bytes, size_t count)
{
    if (!bytes || count == 0 || count > DIALOG_PACK_MANIFEST_LIMIT) return false;
    DialogUtf8Gate utf8 = { 0 };
    if (!dialog_utf8_gate_feed(&utf8, bytes, count) || utf8.pending) return false;
    DialogPackJson json = { .pos = bytes, .end = bytes + count };
    dialog_pack_space(&json);
    if (dialog_pack_peek(&json) != '{' || !dialog_pack_value(&json, 0) || !json.utf8) return false;
    dialog_pack_space(&json);
    return json.pos == json.end;
}

#endif
