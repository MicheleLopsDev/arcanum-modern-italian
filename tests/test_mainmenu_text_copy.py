#!/usr/bin/env python3
"""Check that main menu text copies stay inside their buffer with long UTF-8 text."""
import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
source = (root / 'source/src/ui/mainmenu_ui.c').read_text(encoding='utf-8')

match = re.search(r'^bool sub_541830\(char\* dst, size_t size, const char\* src\)\n\{', source, re.M)
assert match, 'sub_541830 must take the destination size'
function = source[match.start():source.index('\n}', match.start()) + 2]

buffer = re.search(r'^static char byte_64BC1C\[(\d+)\];', source, re.M)
assert buffer and int(buffer.group(1)) >= 2000, 'main menu text buffer must fit UTF-8 descriptions'
assert 'sub_541830(byte_64BC1C, sizeof(byte_64BC1C), str)' in source
assert 'pos = strlen(str);' not in source, 'trimming must index the copied text'

code = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdlib.h>
#include <string.h>
''' + function + r'''

static bool valid_utf8(const char* s)
{
    const unsigned char* p = (const unsigned char*)s;
    while (*p) {
        int extra = *p < 0x80 ? 0 : (*p & 0xE0) == 0xC0 ? 1 : (*p & 0xF0) == 0xE0 ? 2 : (*p & 0xF8) == 0xF0 ? 3 : -1;
        if (extra < 0) return false;
        p++;
        while (extra--) {
            if ((*p & 0xC0) != 0x80) return false;
            p++;
        }
    }
    return true;
}

static char* copy(size_t size, const char* src, bool* truncated)
{
    char* dst = malloc(size);
    assert(dst);
    *truncated = sub_541830(dst, size, src);
    return dst;
}

int main(void)
{
    bool truncated;
    char* dst;

    /* A Cyrillic background description longer than the old 1000-byte buffer. */
    char longer[1200] = {0};
    while (strlen(longer) + 2 < sizeof(longer)) strcat(longer, "\xd0\xb6");
    dst = copy(1000, longer, &truncated);
    assert(truncated && strlen(dst) == 998 && valid_utf8(dst));
    free(dst);

    /* Odd sizes must not split a two-byte character. */
    dst = copy(8, "abc\xd0\xb6\xd0\xb6\xd0\xb6", &truncated);
    assert(truncated && strcmp(dst, "abc\xd0\xb6\xd0\xb6") == 0);
    free(dst);
    dst = copy(7, "abc\xd0\xb6\xd0\xb6\xd0\xb6", &truncated);
    assert(truncated && strcmp(dst, "abc\xd0\xb6") == 0);
    free(dst);

    /* Text that fits is copied unchanged. */
    dst = copy(16, "\xd0\x9c\xd0\xb5\xd1\x80\xd0\xb2\xd0\xb8\xd0\xbd", &truncated);
    assert(!truncated && strcmp(dst, "\xd0\x9c\xd0\xb5\xd1\x80\xd0\xb2\xd0\xb8\xd0\xbd") == 0);
    free(dst);

    /* The \t escape keeps its original rendering: four spaces end the text. */
    dst = copy(16, "ab\\tcd", &truncated);
    assert(!truncated && strcmp(dst, "ab    ") == 0 && strcmp(dst + 7, "cd") == 0);
    free(dst);
    dst = copy(6, "ab\\tcd", &truncated);
    assert(truncated && strcmp(dst, "ab") == 0);
    free(dst);

    dst = copy(1, "x", &truncated);
    assert(truncated && dst[0] == '\0');
    free(dst);
    return 0;
}
'''

with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp)
    (path / 'test.c').write_text(code, encoding='utf-8')
    cc = shlex.split(os.environ.get('CC', 'cc -fsanitize=address,undefined -fno-sanitize-recover=all'))
    subprocess.run(cc + ['-std=c11', '-Wall', '-Werror', '-g', str(path / 'test.c'), '-o', str(path / 'test')], check=True)
    subprocess.run([str(path / 'test')], check=True)
print('Main menu text copies stay bounded')
