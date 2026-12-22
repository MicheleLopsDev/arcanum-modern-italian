#ifndef ARCANUM_DIALOG_UTF8_PLAIN_FILE_H_
#define ARCANUM_DIALOG_UTF8_PLAIN_FILE_H_

#include "game/dialog_utf8_gate.h"

#ifdef _WIN32
#include <io.h>
#include <windows.h>
#endif

/* Terminal data read on this privately owned, read-only FILE. On Windows,
 * leave the CRT text-mode buffer alone and borrow its synchronous disk
 * handle for the final raw read. The caller must only fclose afterwards. */
static inline bool dialog_utf8_validate_plain_file(FILE* stream)
{
#ifdef _WIN32
    if (ferror(stream)) {
        return false;
    }
    int fd = _fileno(stream);
    if (fd < 0) {
        return false;
    }
    intptr_t borrowed = _get_osfhandle(fd);
    if (borrowed == -1 || borrowed == -2) {
        return false;
    }
    HANDLE handle = (HANDLE)borrowed;
    LARGE_INTEGER zero = { 0 };
    if (GetFileType(handle) != FILE_TYPE_DISK || !SetFilePointerEx(handle, zero, NULL, FILE_BEGIN)) {
        return false;
    }

    DialogUtf8Gate state = { 0 };
    uint8_t bytes[4096];
    for (;;) {
        /* One byte beyond the limit is enough to reject an oversized file. */
        size_t remaining = DIALOG_UTF8_FILE_LIMIT - state.count;
        DWORD request = (DWORD)(remaining >= sizeof(bytes) ? sizeof(bytes) : remaining + 1);
        DWORD received = 0;
        if (!ReadFile(handle, bytes, request, &received, NULL)
            || !dialog_utf8_gate_feed(&state, bytes, (size_t)received)) {
            return false;
        }
        if (received == 0) {
            return state.pending == 0;
        }
    }
#else
    return dialog_utf8_validate_raw_file(stream);
#endif
}

#endif
