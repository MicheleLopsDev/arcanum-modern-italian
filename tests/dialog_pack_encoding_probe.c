#include <assert.h>

#include "game/dialog_pack_encoding.h"

#define CHECK_JSON(text, expected) assert(dialog_pack_declares_utf8((const uint8_t*)text, sizeof(text) - 1) == expected)

int main(void)
{
    CHECK_JSON("{\"encoding\":\"utf-8\"}", true);
    CHECK_JSON(" \n{\"encod\\u0069ng\":\"utf\\u002d8\",\"z\":[null,true,false,-1.25e+12,{\"encoding\":4,\"t\":\"\\uD83D\\uDE00\\t\\/\\\\\""
               "}]}",
        true);
    CHECK_JSON("{\"nested\":{\"encoding\":\"utf-8\"}}", false);
    CHECK_JSON("{\"encoding\":\"utf-8\",\"encoding\":\"utf-8\"}", false);
    CHECK_JSON("{\"encod\\u0069ng\":\"utf-8\",\"encoding\":\"windows-1252\"}", false);
    CHECK_JSON("{\"encoding\":\"utf-8\",\"encod\\u0069ng\":false}", false);
    CHECK_JSON("{\"encoding\":\"UTF-8\"}", false);
    CHECK_JSON("{\"encoding\":\"utf-8\",\"x\":\"\\q\"}", false);
    CHECK_JSON("{\"encoding\":\"utf-8\",\"x\":\"\\uD800x\"}", false);
    CHECK_JSON("{\"encoding\":\"utf-8\",\"x\":\"\\uDC00\"}", false);
    CHECK_JSON("{\"encoding\":\"utf-8\",\"x\":\"\\u12Z4\"}", false);
    CHECK_JSON("{\"encoding\":\"utf-8\",\"x\":\"\xFF\"}", false);
    CHECK_JSON("{\"encoding\":\"utf-8\",\"x\":\"line\n\"}", false);
    CHECK_JSON("{\"encoding\":\"utf-8\",\"x\":01}", false);
    CHECK_JSON("{\"encoding\":\"utf-8\",\"x\":1.e2}", false);
    CHECK_JSON("{\"encoding\":\"utf-8\",\"x\":1e+}", false);
    CHECK_JSON("{\"encoding\":\"utf-8\",}", false);
    CHECK_JSON("{\"encoding\":\"utf-8\",\"x\":[true,]}", false);
    CHECK_JSON("{\"encoding\":\"utf-8\",\"x\":[null", false);
    CHECK_JSON("{\"encoding\":\"utf-8\"}\0 ", false);
    CHECK_JSON("{\"encoding\":\"utf-8\"}{}", false);

    static uint8_t bounded[DIALOG_PACK_MANIFEST_LIMIT + 1];
    memset(bounded, ' ', sizeof(bounded));
    const char prefix[] = "{\"encoding\":\"utf-8\"}";
    memcpy(bounded, prefix, sizeof(prefix) - 1);
    assert(dialog_pack_declares_utf8(bounded, DIALOG_PACK_MANIFEST_LIMIT));
    assert(!dialog_pack_declares_utf8(bounded, sizeof(bounded)));

    const char start[] = "{\"encoding\":\"utf-8\",\"depth\":";
    for (int levels = DIALOG_PACK_JSON_DEPTH - 1; levels <= DIALOG_PACK_JSON_DEPTH; ++levels) {
        size_t used = sizeof(start) - 1;
        memcpy(bounded, start, used);
        memset(bounded + used, '[', (size_t)levels);
        used += (size_t)levels;
        bounded[used++] = '0';
        memset(bounded + used, ']', (size_t)levels);
        used += (size_t)levels;
        bounded[used++] = '}';
        assert(dialog_pack_declares_utf8(bounded, used) == (levels < DIALOG_PACK_JSON_DEPTH));
    }
    return 0;
}
