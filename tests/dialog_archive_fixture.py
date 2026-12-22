"""One authored DAT + loose pack, using TIG's actual mount, archive and resolution code."""
import struct


def archive_source(root, function):
    tig = root / 'source/first_party/tig'
    read = lambda name: (tig / name).read_text()
    fs = read('src/file.c')
    db = read('src/database.c')
    dbh = read('include/tig/database.h')
    compat = read('src/compat.c')
    fh = read('include/tig/file.h')
    game = (root / 'source/src/game/dialog.c').read_text()
    # No SDL, fpattern, ignored entries or caches in this source-only POSIX
    # fixture. Do not stub the DAT reader, pack open, source mark or raw check.
    platform = r"""
#include <dirent.h>
#include <sys/stat.h>
#include <unistd.h>
#include <zlib.h>
#include "game/dialog_utf8_plain_file.h"
#include "game/dialog_pack_encoding.h"
#define MALLOC malloc
#define CALLOC calloc
#define SDL_strcmp strcmp
#define SDL_FOURCC(A,B,C,D) ((A) | ((B)<<8) | ((C)<<16) | ((D)<<24))
#define PATH_SEPARATOR '/'
#define CACHE_DIR_NAME "TIGCache"
#define compat_join_path(path, size, ...) compat_join_path_ex(path,size,__VA_ARGS__,NULL)
typedef struct { uint8_t data[16]; } TigGuid;
typedef struct { int type; } SDL_PathInfo;
enum { SDL_PATHTYPE_DIRECTORY = 1 };
static bool SDL_GetPathInfo(const char* path, SDL_PathInfo* info)
{ struct stat st; if (stat(path,&st)!=0) return false; info->type=S_ISDIR(st.st_mode)?SDL_PATHTYPE_DIRECTORY:0; return true; }
static void SDL_strlwr(char* p){ for(;*p;++p)*p=(char)tolower((unsigned char)*p); }
static int fpattern_isvalid(const char* p){(void)p;return 0;}
static int fpattern_matchn(const char* p,const char* s){(void)p;(void)s;abort();}
static void tig_file_rmdir_recursively_native(const char* p){assert(access(p,F_OK)!=0);}
static unsigned tig_file_ignored(const char* p){(void)p;return 0;}
#define tig_file_remove remove
"""
    def functions(text, names):
        return '\n'.join(function(text, name) for name in names.split())
    # The complete native DAT reader consumes the on-disk fixture table, not a
    # source-identity or database-hit stub.
    pieces = [platform, dbh[dbh.index('typedef struct TigDatabase '):dbh.index('#ifdef __cplusplus', dbh.index('int tig_database_ferror'))],
              functions(compat,'compat_fopen compat_windows_path_to_native compat_resolve_path compat_join_path_ex'),
              db[db.index('#define FOURCC_DAT'):],
              fh[fh.index('typedef struct TigFile TigFile;'):fh.index('typedef struct TigFileInfo')],
              fs[fs.index('static TigFilePathRedirector tig_file_path_redirector;'):fs.index('typedef struct TigFileIgnore')],
              'static TigFileRepository* tig_file_repositories_head;\nstatic uint64_t tig_file_last_repository_id;',
              functions(fs,'tig_file_repository_id_new tig_file_repository_add_native tig_file_repository_add_path '
                        'tig_file_repository_add tig_file_repository_add_pack tig_file_repository_remove_all '
                        'tig_file_create tig_file_destroy'),
              fs[fs.index('// 0x530C00'):fs.index('// 0x530F90')],
              functions(fs,'tig_file_fclose tig_file_fopen_native tig_file_fopen tig_file_fgets tig_file_source tig_file_check_raw_utf8_pack'),
              next(line for line in (root/'source/src/game/mes.h').read_text().splitlines() if line.startswith('#define MAX_STRING ')),
              '\n'.join(line for line in game.splitlines() if line.startswith('static ') and ' dialog_file_tmp_str' in line),
              functions(game,'dialog_file_fopen dialog_file_fclose dialog_file_fgetc')]
    return '\n'.join(pieces)


def write_inputs(directory):
    stock = b'{100}{stock}{}{}{}{0}{}\n'
    filename = b'dlg\\override.dlg\0'
    table = struct.pack('<II', 1, len(filename)) + filename + struct.pack('<IIIII', 0, 1, len(stock), len(stock), 0)
    table = struct.pack('<I', len(stock) + 4) + table
    (directory / 'stock.dat').write_bytes(stock + table + b' TAD' + struct.pack('<II', len(filename), len(table) + 8))
    contents = b'{100}{' + ('Ж' * 600).encode() + b'TAIL}{}{}{}{0}{}\n'
    for folder in ('pack', 'shadow'):
        (directory / folder / 'dlg').mkdir(parents=True)
        for name in ('override', 'new'):
            (directory / folder / 'dlg' / (name + '.dlg')).write_bytes(contents)
    (directory / 'pack/pack.json').write_text('{"encoding":"utf-8"}')
