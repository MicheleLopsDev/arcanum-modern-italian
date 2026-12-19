#!/usr/bin/env python3
"""A clipped first terrain tile must not inherit stale lighting."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
src = (root / 'source/src/game/light.c').read_text()
start = src.index('bool sub_4DA360(')
lighting = src[start:src.index('\n}', start) + 2]
code = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
typedef uint32_t tig_color_t;
static int dword_602ED0, dword_602ED4, locks;
static int dword_603418 = 3, dword_60341C = 3;
static int lighter_pitch = 3, darker_pitch = 3;
static tig_color_t lighter_colors[9], darker_colors[9];
static void light_buffers_lock(void) { ++locks; }
static void light_buffers_unlock(void) { --locks; }
static tig_color_t tig_color_add(tig_color_t a, tig_color_t b) { return a + b; }
static tig_color_t tig_color_sub(tig_color_t a, tig_color_t b) { return b - a; }
''' + lighting + r'''
int main(void) {
    tig_color_t samples[9] = {0};
    const int edges[][2] = {{40,-20}, {-40,0}, {40,0}, {0,20}};
    for (int i = 0; i < 4; ++i) {
        samples[0] = 0xabcdef;
        assert(!sub_4DA360(edges[i][0], edges[i][1], 0x123456, samples));
        assert(samples[0] == 0x123456 && locks == 0);
    }
    lighter_colors[4] = 1;
    assert(sub_4DA360(0, 0, 10, samples));
    assert(samples[0] == 10 && samples[4] == 11 && locks == 0);
}
'''
with tempfile.TemporaryDirectory() as tmp:
    binary = Path(tmp) / 'lighting'
    subprocess.run([*shlex.split(os.environ.get('CC', 'cc')), '-std=c17', '-x', 'c',
                    '-', '-o', str(binary)], input=code, text=True, check=True)
    subprocess.run([binary], check=True)
