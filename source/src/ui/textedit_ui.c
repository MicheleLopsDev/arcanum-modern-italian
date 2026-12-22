#include "ui/textedit_ui.h"

#include "game/text_encoding_selection.h"

/**
 * Number of characters skipped by the up and down keys.
 */
#define TEXTEDIT_PAGE 40

static bool textedit_ui_configured_utf8(void);
static int textedit_ui_char_width(const char* str, int available);
static int textedit_ui_next(int pos);
static int textedit_ui_prev(int pos);
static void textedit_ui_snap(void);
static void textedit_ui_replace(int old_width, const char* str, int new_width);
static bool textedit_ui_validate(char ch);

/**
 * Flag indicating whether a text edit control is currently focused.
 *
 * 0x66DAA4
 */
static int textedit_ui_focused;

/**
 * Buffer to store the initial value of the text edit control.
 *
 * NOTE: Odd buffer size.
 *
 * 0x66D9D8
 */
static char textedit_ui_backup[204];

/**
 * Pointer to the currently focused text edit control.
 *
 * 0x66DAA8
 */
static TextEdit* textedit_ui_current_textedit;

/**
 * Current cursor position within the text edit buffer.
 *
 * 0x66DAAC
 */
static int textedit_ui_pos;

/**
 * Flag indicating whether a text edit control in overwrite mode.
 *
 * 0x66DAB0
 */
static int textedit_ui_overwrite_mode;

/**
 * Length of the text in the current text edit buffer.
 *
 * 0x66DAB
 */
static int textedit_ui_len;

/**
 * Whether the focused text is UTF-8. Legacy encodings use one byte per
 * character.
 */
static bool textedit_ui_utf8;

/**
 * Called when the game is initialized.
 *
 * 0x566E20
 */
bool textedit_ui_init(GameInitInfo* init_info)
{
    (void)init_info;

    return true;
}

/**
 * Called when the game is being reset.
 *
 * 0x566E30
 */
void textedit_ui_reset(void)
{
}

/**
 * Called when the game shuts down.
 *
 * 0x566E40
 */
void textedit_ui_exit(void)
{
}

/**
 * Sets focus to a specified text edit control.
 *
 * 0x566E50
 */
void textedit_ui_focus(TextEdit* textedit)
{
    SDL_Window* window;

    if (tig_video_window_get(&window) == TIG_OK) {
        SDL_StartTextInput(window);
    }

    textedit_ui_current_textedit = textedit;

    if (*textedit->buffer != '\0') {
        textedit_ui_pos = (int)strlen(textedit->buffer);
        textedit_ui_len = textedit_ui_pos;
    } else {
        textedit_ui_pos = 0;
        textedit_ui_len = 0;
    }

    textedit_ui_overwrite_mode = 0;
    textedit_ui_utf8 = textedit_ui_configured_utf8();

    strcpy(textedit_ui_backup, textedit->buffer);
    textedit_ui_focused = true;
}

/**
 * Removes focus from a specified text edit control.
 *
 * 0x566ED0
 */
void textedit_ui_unfocus(TextEdit* textedit)
{
    SDL_Window* window;

    (void)textedit;

    if (tig_video_window_get(&window) == TIG_OK) {
        SDL_StopTextInput(window);
    }

    textedit_ui_current_textedit = NULL;
    textedit_ui_pos = 0;
    textedit_ui_focused = false;
}

/**
 * Checks if a text edit control is currently focused.
 *
 * 0x566EF0
 */
bool textedit_ui_is_focused(void)
{
    return textedit_ui_focused;
}

/**
 * Checks if the game text encoding is set to UTF-8.
 */
bool textedit_ui_configured_utf8(void)
{
    const char* env = SDL_getenv(GAME_TEXT_ENCODING_ENV);
    char configured[GAME_TEXT_ENCODING_NAME_CAPACITY] = "";

    if (env == NULL || *env == '\0') {
        game_text_read_configured_encoding(configured);
    }

    return game_text_encoding_is_utf8(game_text_select_encoding(env, configured));
}

/**
 * Returns the size in bytes of the character at the start of `str`, or 0 if the
 * bytes are not a complete UTF-8 character.
 */
int textedit_ui_char_width(const char* str, int available)
{
    const unsigned char* bytes = (const unsigned char*)str;
    unsigned int min;
    unsigned int max;
    int width;
    int index;

    if (available <= 0) {
        return 0;
    }

    if (!textedit_ui_utf8 || bytes[0] < 0x80) {
        return 1;
    }

    if (bytes[0] >= 0xC2 && bytes[0] <= 0xDF) {
        width = 2;
    } else if (bytes[0] >= 0xE0 && bytes[0] <= 0xEF) {
        width = 3;
    } else if (bytes[0] >= 0xF0 && bytes[0] <= 0xF4) {
        width = 4;
    } else {
        return 0;
    }

    if (width > available) {
        return 0;
    }

    // The second byte excludes overlong forms, surrogates and values above
    // U+10FFFF.
    min = bytes[0] == 0xE0 ? 0xA0 : bytes[0] == 0xF0 ? 0x90 : 0x80;
    max = bytes[0] == 0xED ? 0x9F : bytes[0] == 0xF4 ? 0x8F : 0xBF;
    if (bytes[1] < min || bytes[1] > max) {
        return 0;
    }

    for (index = 2; index < width; index++) {
        if ((bytes[index] & 0xC0) != 0x80) {
            return 0;
        }
    }

    return width;
}

/**
 * Returns the position after the character at `pos`. Bytes that are not UTF-8,
 * such as those from an old save, count as one character each.
 */
int textedit_ui_next(int pos)
{
    int width;

    if (pos >= textedit_ui_len) {
        return pos;
    }

    width = textedit_ui_char_width(&(textedit_ui_current_textedit->buffer[pos]),
        textedit_ui_len - pos);

    return pos + (width > 0 ? width : 1);
}

/**
 * Returns the position of the character before `pos`.
 */
int textedit_ui_prev(int pos)
{
    int width;

    if (pos <= 0) {
        return pos;
    }

    for (width = 2; width <= 4 && width <= pos; width++) {
        if (textedit_ui_char_width(&(textedit_ui_current_textedit->buffer[pos - width]), width) == width) {
            return pos - width;
        }
    }

    return pos - 1;
}

/**
 * Moves the cursor to the start of the character it is inside of. This happens
 * when a deletion joins stray bytes into a complete character, or when the text
 * is replaced.
 */
void textedit_ui_snap(void)
{
    int offset;

    for (offset = 1; offset <= 3 && offset <= textedit_ui_pos; offset++) {
        if (textedit_ui_char_width(&(textedit_ui_current_textedit->buffer[textedit_ui_pos - offset]),
                textedit_ui_len - textedit_ui_pos + offset)
            > offset) {
            textedit_ui_pos -= offset;
            break;
        }
    }
}

/**
 * Replaces `old_width` bytes at the cursor with `new_width` bytes from `str`.
 */
void textedit_ui_replace(int old_width, const char* str, int new_width)
{
    char* dst = &(textedit_ui_current_textedit->buffer[textedit_ui_pos]);

    // Move the rest of the string together with its terminator.
    memmove(dst + new_width,
        dst + old_width,
        textedit_ui_len - textedit_ui_pos - old_width + 1);
    memcpy(dst, str, new_width);
    textedit_ui_len += new_width - old_width;
}

/**
 * Processes input for the focused text edit control.
 *
 * 0x566F00
 */
bool textedit_ui_process_message(TigMessage* msg)
{
    int pos;
    int count;

    if (textedit_ui_current_textedit == NULL) {
        return false;
    }

    if (msg->type == TIG_MESSAGE_KEYBOARD) {
        if (msg->data.keyboard.pressed) {
            switch (msg->data.keyboard.key) {
            case SDLK_HOME:
                // Move cursor to beginning of the string.
                textedit_ui_pos = 0;
                break;
            case SDLK_UP:
                // Move cursor one "page" left.
                pos = textedit_ui_pos;
                for (count = 0; count < TEXTEDIT_PAGE && pos > 0; count++) {
                    pos = textedit_ui_prev(pos);
                }
                if (count == TEXTEDIT_PAGE) {
                    textedit_ui_pos = pos;
                }
                break;
            case SDLK_LEFT:
                // Move cursor left.
                textedit_ui_pos = textedit_ui_prev(textedit_ui_pos);
                break;
            case SDLK_RIGHT:
                // Move cursor right.
                textedit_ui_pos = textedit_ui_next(textedit_ui_pos);
                break;
            case SDLK_DOWN:
                // Move cursor one "page" right.
                pos = textedit_ui_pos;
                for (count = 0; count < TEXTEDIT_PAGE && pos < textedit_ui_len; count++) {
                    pos = textedit_ui_next(pos);
                }
                if (pos < textedit_ui_len) {
                    textedit_ui_pos = pos;
                }
                break;
            case SDLK_INSERT:
                // Toggle insert/overwrite mode.
                textedit_ui_overwrite_mode = !textedit_ui_overwrite_mode;
                break;
            case SDLK_DELETE:
                // Delete character after cursor.
                if (textedit_ui_pos < textedit_ui_len) {
                    textedit_ui_replace(textedit_ui_next(textedit_ui_pos) - textedit_ui_pos, "", 0);
                    textedit_ui_snap();
                }
                break;
            case SDLK_BACKSPACE:
                // Delete character before cursor.
                if (textedit_ui_pos > 0) {
                    pos = textedit_ui_pos;
                    textedit_ui_pos = textedit_ui_prev(pos);
                    textedit_ui_replace(pos - textedit_ui_pos, "", 0);
                    textedit_ui_snap();
                }
                break;
            case SDLK_TAB:
                // Handle tab key with callback.
                if (textedit_ui_current_textedit->on_tab != NULL) {
                    textedit_ui_current_textedit->on_tab(textedit_ui_current_textedit);
                }
                return true;
            case SDLK_RETURN:
                // Handle enter key with callback.
                textedit_ui_current_textedit->on_enter(textedit_ui_current_textedit);
                return true;
            default:
                return false;
            }

            // Trigger the change callback.
            if (textedit_ui_current_textedit->on_change != NULL) {
                textedit_ui_current_textedit->on_change(textedit_ui_current_textedit);
            }

            return true;
        }

        return false;
    }

    if (msg->type == TIG_MESSAGE_TEXT_INPUT) {
        const char* pch = msg->data.text.text;
        int available = (int)strlen(pch);
        while (*pch != '\0') {
            int width = textedit_ui_char_width(pch, available);
            int old_width = 0;

            // Validate character input. A character that does not fit whole is
            // rejected.
            if ((*pch >= '\0' && *pch < ' ')
                || width == 0
                || textedit_ui_pos + width > textedit_ui_current_textedit->size - 1
                || !textedit_ui_validate(*pch)) {
                break;
            }

            if (textedit_ui_overwrite_mode) {
                old_width = textedit_ui_next(textedit_ui_pos) - textedit_ui_pos;
            }

            // Check max string size.
            if (width > old_width
                && textedit_ui_len + width - old_width > textedit_ui_current_textedit->size) {
                return true;
            }

            // Write character at cursor.
            textedit_ui_replace(old_width, pch, width);
            textedit_ui_pos += width;

            pch += width;
            available -= width;
        }

        // Trigger the change callback.
        if (textedit_ui_current_textedit->on_change != NULL) {
            textedit_ui_current_textedit->on_change(textedit_ui_current_textedit);
        }

        return true;
    }

    return false;
}

/**
 * Validates a character based on text edit control flags.
 *
 * 0x5671E0
 */
bool textedit_ui_validate(char ch)
{
    if ((textedit_ui_current_textedit->flags & TEXTEDIT_PATH_SAFE) != 0) {
        switch (ch) {
        case '"':
        case '\'':
        case '*':
        case '/':
        case ':':
        case '<':
        case '>':
        case '?':
        case '\\':
        case '|':
            return false;
        }
    }

    if ((textedit_ui_current_textedit->flags & TEXTEDIT_NO_ALPHA) != 0) {
        if (ch >= 'A' && ch <= 'Z') {
            return false;
        }

        if (ch >= 'a' && ch <= 'z') {
            return false;
        }
    }

    return true;
}

/**
 * Clears the content of the focused text edit control.
 *
 * 0x5672A0
 */
void textedit_ui_clear(void)
{
    textedit_ui_pos = 0;
    textedit_ui_len = 0;

    if (textedit_ui_current_textedit != NULL) {
        *textedit_ui_current_textedit->buffer = '\0';
        if (textedit_ui_current_textedit != NULL) {
            textedit_ui_current_textedit->on_change(textedit_ui_current_textedit);
        }
    }
}

/**
 * Restores the content of the focused text edit control from the backup buffer.
 *
 * 0x5672D0
 */
void textedit_ui_restore(void)
{
    if (textedit_ui_current_textedit != NULL) {
        strcpy(textedit_ui_current_textedit->buffer, textedit_ui_backup);

        // Keep the cursor in place when it is still inside the restored text.
        textedit_ui_len = (int)strlen(textedit_ui_current_textedit->buffer);
        if (textedit_ui_pos > textedit_ui_len) {
            textedit_ui_pos = textedit_ui_len;
        }
        textedit_ui_snap();

        if (textedit_ui_current_textedit != NULL) {
            textedit_ui_current_textedit->on_change(textedit_ui_current_textedit);
        }
    }
}

/**
 * Submits the content of the focused text edit control.
 *
 * 0x567320
 */
void textedit_ui_submit(void)
{
    if (textedit_ui_current_textedit != NULL) {
        textedit_ui_current_textedit->on_enter(textedit_ui_current_textedit);
    }
}

/**
 * Returns the current cursor position.
 */
int textedit_ui_pos_get(void)
{
    return textedit_ui_pos;
}
