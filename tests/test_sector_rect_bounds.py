#!/usr/bin/env python3
"""Check that large zoomed-out views stay inside the sector rectangle limits."""
import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
game = root / 'source/src/game'
sector = (game / 'sector.c').read_text(encoding='utf-8')
context = (game / 'context.h').read_text(encoding='utf-8')


def function(signature):
    start = sector.index(signature + '\n{')
    return sector[start:sector.index('\n}\n', start) + 3]


limit = int(re.search(r'#define SECTOR_RECT_MAX (\d+)', context).group(1))
assert limit >= 5, 'a 4096-pixel view can touch 5 sectors'
types = context[context.index('typedef struct SectorRectRow'):context.index('} SectorRect;') + len('} SectorRect;')]

# Every per-column array that mirrors a SectorRect row must use the same limit.
for name in ('object.c', 'tile.c'):
    text = (game / name).read_text(encoding='utf-8')
    stale = re.findall(r'\b(?:indexes|widths|locks|sectors|locations|v5|sector_lock_results)\[3\];', text)
    assert not stale, f'{name} still has 3-column arrays: {stale}'
assert 'int64_t sectors[SECTOR_RECT_MAX * SECTOR_RECT_MAX];' in (game / 'object.h').read_text(encoding='utf-8')

code = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#define SECTOR_RECT_MAX @@LIMIT@@
#define LOCATION_MAKE(x, y) (((int64_t)(y) << 32) | (uint32_t)(x))
typedef struct { int64_t x1, y1, x2, y2; } LocRect;
@@TYPES@@
static int logged;
static int64_t sector_id_from_loc(int64_t loc) { return loc; }
static int tile_id_from_loc(int64_t loc) { return (int)(loc & 63); }
static void tig_debug_printf(const char* format, ...) { (void)format; logged++; }
@@BOUNDARIES@@
@@CLIP@@
@@RECT@@
static void check(int64_t x1, int64_t y1, int64_t x2, int64_t y2, int rows, int cols)
{
    SectorRect* rect = malloc(sizeof(*rect));
    LocRect loc = { x1, y1, x2, y2 };
    assert(rect && sector_rect_from_loc_rect(&loc, rect));
    assert(rect->num_rows == rows);
    for (int y = 0; y < rect->num_rows; y++) assert(rect->rows[y].num_cols == cols);
    free(rect);
}
int main(void)
{
    check(10, 10, 100, 100, 2, 2);                 /* original-size view */
    assert(logged == 0);
    check(60, 60, 60 + 200, 60 + 200, 5, 5);       /* zoomed out: 5 sectors per axis */
    assert(logged == 0);
    check(0, 0, 64 * 20, 64 * 20, @@LIMIT@@, @@LIMIT@@);   /* far beyond the limit is clipped */
    assert(logged == 1);
    check(0, 0, 64 * 20, 64 * 20, @@LIMIT@@, @@LIMIT@@);
    assert(logged == 1);
    puts("PASS: sector rectangles stay bounded");
    return 0;
}
'''
code = (code.replace('@@LIMIT@@', str(limit))
        .replace('@@TYPES@@', types)
        .replace('@@BOUNDARIES@@', function('int sector_compute_boundaries(int64_t start, int64_t end, int size, int64_t* boundaries)'))
        .replace('@@CLIP@@', function('static int64_t sector_rect_clip_end(int64_t start, int64_t end)'))
        .replace('@@RECT@@', function('bool sector_rect_from_loc_rect(LocRect* loc_rect, SectorRect* sector_rect)')))

with tempfile.TemporaryDirectory(prefix='renaissance-sector-rect-') as tmp:
    source = Path(tmp) / 'test.c'
    binary = Path(tmp) / 'test'
    source.write_text(code, encoding='utf-8')
    cc = shlex.split(os.environ.get('CC', 'cc -fsanitize=address,undefined -fno-sanitize-recover=all'))
    subprocess.run(cc + ['-std=gnu11', '-Wall', '-Wextra', '-Werror', '-fstack-protector-all',
                         str(source), '-o', str(binary)], check=True)
    subprocess.run([str(binary)], check=True)
