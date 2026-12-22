#!/usr/bin/env python3
"""Edit UTF-8 and legacy text with the production Classic text field code."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
src = root / 'source/src'


def source(name):
    text = (src / name).read_text(encoding='utf-8')
    return '\n'.join(line for line in text.splitlines() if not line.startswith('#include')) + '\n'


shim = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#define SDL_strcasecmp strcasecmp
#define SDL_getenv getenv
#define TIG_OK 0
typedef struct { int unused; } SDL_Window;
typedef struct { int unused; } GameInitInfo;
static int tig_video_window_get(SDL_Window** window) { *window = NULL; return TIG_OK; }
static bool SDL_StartTextInput(SDL_Window* window) { (void)window; return true; }
static bool SDL_StopTextInput(SDL_Window* window) { (void)window; return true; }
enum { SDLK_HOME = 1, SDLK_UP, SDLK_LEFT, SDLK_RIGHT, SDLK_DOWN, SDLK_INSERT,
    SDLK_DELETE, SDLK_BACKSPACE, SDLK_TAB, SDLK_RETURN };
enum { TIG_MESSAGE_KEYBOARD, TIG_MESSAGE_TEXT_INPUT };
typedef struct {
    int type;
    union {
        struct { int key; bool pressed; } keyboard;
        struct { const char* text; } text;
    } data;
} TigMessage;
'''

checks = r'''
/* The byte-wise editor this code replaces. ASCII and legacy text must still
 * behave exactly like it, including its size checks. */
typedef struct { char buffer[256]; int size, pos, len, overwrite, changes; } Bytes;

static void bytes_key(Bytes* b, int key)
{
    switch (key) {
    case SDLK_HOME: b->pos = 0; break;
    case SDLK_UP: if (b->pos - 40 >= 0) b->pos -= 40; break;
    case SDLK_LEFT: if (b->pos > 0) b->pos--; break;
    case SDLK_RIGHT: if (b->pos < b->len) b->pos++; break;
    case SDLK_DOWN: if (b->pos + 40 < b->len) b->pos += 40; break;
    case SDLK_INSERT: b->overwrite = !b->overwrite; break;
    case SDLK_BACKSPACE:
        if (b->pos <= 0) break;
        b->pos--;
        /* fallthrough */
    case SDLK_DELETE:
        if (b->pos < b->len) {
            memmove(b->buffer + b->pos, b->buffer + b->pos + 1, b->len - b->pos);
            b->buffer[b->len--] = '\0';
        }
        break;
    }
    b->changes++;
}

static void bytes_type(Bytes* b, const char* text)
{
    for (; *text; text++) {
        if ((*text >= '\0' && *text < ' ') || b->pos >= b->size - 1) break;
        if (!b->overwrite) {
            if (b->len > b->size - 1) return;
            b->len++;
            memmove(b->buffer + b->pos + 1, b->buffer + b->pos, b->len - b->pos);
        }
        b->buffer[b->pos] = *text;
        if (++b->pos > b->len) {
            b->len = b->pos;
            b->buffer[b->pos] = '\0';
        }
    }
    b->changes++;
}

static int changes;
static void on_change(TextEdit* edit) { (void)edit; changes++; }
static void on_enter(TextEdit* edit) { (void)edit; }
static char* field;
static TextEdit edit = { 0, NULL, 0, on_enter, on_change, NULL };

/* Text may reach `size` bytes plus its terminator, so ASan sees any overrun. */
static void open_field(int size, const char* text)
{
    free(field);
    field = calloc(1, (size_t)size + 1);
    assert(field && strlen(text) <= (size_t)size);
    strcpy(field, text);
    edit.buffer = field;
    edit.size = size;
    edit.flags = 0;
    textedit_ui_focus(&edit);
}

static void press(int key, int times)
{
    TigMessage msg = { .type = TIG_MESSAGE_KEYBOARD };
    msg.data.keyboard.key = key;
    msg.data.keyboard.pressed = true;
    while (times-- > 0) assert(textedit_ui_process_message(&msg));
}

static void type(const char* text)
{
    TigMessage msg = { .type = TIG_MESSAGE_TEXT_INPUT };
    msg.data.text.text = text;
    assert(textedit_ui_process_message(&msg));
}

static void expect(const char* text, int pos)
{
    if (strcmp(field, text) != 0 || textedit_ui_pos_get() != pos || textedit_ui_len != (int)strlen(text)) {
        fprintf(stderr, "expected '%s' at %d, got '%s' at %d, length %d\n",
            text, pos, field, textedit_ui_pos_get(), textedit_ui_len);
        abort();
    }
}

/* The cursor sits on a letter boundary and every letter is complete. */
static void expect_whole_letters(void)
{
    bool cursor = false;
    int pos = 0;
    assert(textedit_ui_len == (int)strlen(field) && textedit_ui_len <= edit.size);
    while (pos < textedit_ui_len) {
        unsigned char lead = (unsigned char)field[pos];
        int width = lead < 0x80 ? 1 : lead >= 0xF0 ? 4 : lead >= 0xE0 ? 3 : 2;
        assert(lead < 0x80 || lead >= 0xC2);
        cursor |= pos == textedit_ui_pos_get();
        for (int i = 1; i < width; i++) assert((field[pos + i] & 0xC0) == 0x80);
        pos += width;
    }
    assert(cursor || pos == textedit_ui_pos_get());
}

static unsigned seed = 1;
static int pick(int count)
{
    seed = seed * 1103515245u + 12345u;
    return (int)((seed >> 16) % (unsigned)count);
}

static int random_key(void)
{
    static const int keys[] = { SDLK_HOME, SDLK_UP, SDLK_LEFT, SDLK_LEFT, SDLK_RIGHT,
        SDLK_RIGHT, SDLK_DOWN, SDLK_INSERT, SDLK_DELETE, SDLK_BACKSPACE };
    return keys[pick(sizeof(keys) / sizeof(keys[0]))];
}

static void compare_with_bytes(const char* const* words, int count)
{
    static const int sizes[] = { 23, 50, 125 };
    for (int round = 0; round < 300; round++) {
        Bytes model = { .size = sizes[round % 3] };
        open_field(model.size, "");
        changes = 0;
        for (int step = 0; step < 300; step++) {
            if (pick(2)) {
                const char* word = words[pick(count)];
                type(word);
                bytes_type(&model, word);
            } else {
                int key = random_key();
                press(key, 1);
                bytes_key(&model, key);
            }
            expect(model.buffer, model.pos);
            assert(changes == model.changes);
        }
    }
}

static void check_word(const char* word, const char* first, const char* last)
{
    int length = (int)strlen(word), head = (int)strlen(first), tail = (int)strlen(last);
    char text[128];

    /* Backspace and Delete remove one whole letter at either end. */
    open_field(50, "");
    type(word);
    expect(word, length);
    press(SDLK_BACKSPACE, 1);
    snprintf(text, sizeof(text), "%.*s", length - tail, word);
    expect(text, length - tail);
    type(last);
    expect(word, length);
    press(SDLK_HOME, 1);
    press(SDLK_DELETE, 1);
    expect(word + head, 0);
    type(first);
    expect(word, head);

    /* The arrows step over whole letters and stop at both ends. */
    press(SDLK_LEFT, 2);
    expect(word, 0);
    press(SDLK_RIGHT, 1);
    expect(word, head);
    press(SDLK_RIGHT, 60);
    expect(word, length);
    press(SDLK_LEFT, 1);
    expect(word, length - tail);

    /* Overwriting swaps whole letters of different widths. */
    press(SDLK_INSERT, 1);
    type("x");
    snprintf(text, sizeof(text), "%.*sx", length - tail, word);
    expect(text, length - tail + 1);
    press(SDLK_LEFT, 1);
    type(last);
    expect(word, length);
    press(SDLK_BACKSPACE, 60);
    expect("", 0);
}

static void check_utf8(void)
{
    static const char* const ascii[] = { "a", "Virgil", "save 1", "x\ny", "0123456789" };
    static const char* const mixed[] = { "a", "\u00f1", "\u0436", "\u0457", "\u20ac", "\U0001F600",
        "\u00c9t\u00e9", "\u041c\u0438\u0440", "\u0407\u0436\u0430\u043a", "abc" };
    char text[256] = "";

    check_word("Merwin", "M", "n");
    check_word("\u00d1and\u00fa", "\u00d1", "\u00fa");
    check_word("\u00c9l\u00e8ve\u0153", "\u00c9", "\u0153");
    check_word("\u042f\u0440\u043e\u0441\u043b\u0430\u0432\u0451", "\u042f", "\u0451");
    check_word("\u0407\u0436\u0430\u0491\u0454", "\u0407", "\u0454");
    check_word("\u20acuro\U0001F600", "\u20ac", "\U0001F600");

    /* Up and Down move 40 letters, or stay put when there are fewer. */
    for (int i = 0; i < 60; i++) strcat(text, "\u0436");
    open_field(125, text);
    press(SDLK_UP, 1);
    expect(text, 40);
    press(SDLK_UP, 1);
    expect(text, 40);
    press(SDLK_HOME, 1);
    press(SDLK_DOWN, 1);
    expect(text, 80);
    press(SDLK_DOWN, 1);
    expect(text, 80);

    /* The limit rejects a letter that does not fit whole. */
    open_field(8, "");
    type("\u0436\u0436\u0436\u0436");
    expect("\u0436\u0436\u0436", 6);
    type("ab");
    expect("\u0436\u0436\u0436a", 7);
    open_field(8, "abcdefg");
    press(SDLK_HOME, 1);
    type("\u0436");
    expect("abcdefg", 0);
    press(SDLK_INSERT, 1);
    type("\u0436");
    expect("\u0436bcdefg", 2);
    type("\u0436");
    expect("\u0436bcdefg", 2);

    /* Path checks still apply, and half a letter is never stored. */
    open_field(23, "");
    edit.flags = TEXTEDIT_PATH_SAFE;
    type("\u041c\u0438/\u0440");
    expect("\u041c\u0438", 4);
    edit.flags = 0;
    type("\xd0");
    type("\xb6");
    type("\xe0\x80\x80");
    type("\xed\xa0\x80");
    expect("\u041c\u0438", 4);

    /* Legacy bytes from an old name survive and act as one character each. */
    open_field(23, "\xc6\xf3\xea");
    press(SDLK_LEFT, 1);
    expect("\xc6\xf3\xea", 2);
    type("\u0436");
    expect("\xc6\xf3\u0436\xea", 4);
    press(SDLK_BACKSPACE, 2);
    expect("\xc6\xea", 1);

    compare_with_bytes(ascii, sizeof(ascii) / sizeof(ascii[0]));

    for (int round = 0; round < 300; round++) {
        open_field(23 + pick(20), "");
        for (int step = 0; step < 300; step++) {
            if (pick(2)) type(mixed[pick(sizeof(mixed) / sizeof(mixed[0]))]);
            else press(random_key(), 1);
            expect_whole_letters();
        }
    }
}

static void check_legacy(void)
{
    /* Includes byte pairs that would also be valid UTF-8. */
    static const char* const words[] = { "a", "save 1", "\xf1", "\xc9t\xe9", "\xc6\xf3\xea",
        "\xd0\xb6", "\xc3\xb1", "\xe2\x82\xac", "\xff" };
    compare_with_bytes(words, sizeof(words) / sizeof(words[0]));
}

int main(int argc, char** argv)
{
    assert(argc == 2);
    if (strcmp(argv[1], "utf8") == 0) check_utf8();
    else check_legacy();
    textedit_ui_unfocus(&edit);
    free(field);
    return 0;
}
'''

code = (shim + source('game/text_encoding_selection.h') + source('ui/textedit_ui.h')
        + source('ui/textedit_ui.c') + checks)

with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp)
    (path / 'test.c').write_text(code, encoding='utf-8')
    cc = shlex.split(os.environ.get('CC', 'cc -fsanitize=address,undefined -fno-sanitize-recover=all'))
    subprocess.run(cc + ['-std=c11', '-Wall', '-Werror', '-g', str(path / 'test.c'), '-o', str(path / 'test')], check=True)

    def run(mode, encoding=None):
        env = {key: value for key, value in os.environ.items() if key != 'ARCANUM_GAME_ENCODING'}
        if encoding:
            env['ARCANUM_GAME_ENCODING'] = encoding
        subprocess.run([str(path / 'test'), mode], cwd=path, env=env, check=True)

    run('utf8', 'utf-8')
    run('legacy')
    for encoding in ('windows-1250', 'windows-1251', 'windows-1252'):
        run('legacy', encoding)

    # The language pack setting selects UTF-8 when the environment does not.
    (path / 'modern-ui').mkdir()
    (path / 'modern-ui/settings.ini').write_text('GameEncoding=utf-8\n', encoding='utf-8')
    run('utf8')
    run('legacy', 'windows-1251')
print('Text fields edit whole UTF-8 letters and keep legacy byte editing')
