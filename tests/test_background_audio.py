#!/usr/bin/env python3
"""Check that sound follows application focus and mouse focus stays separate."""
import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
tig = root / 'source/first_party'
mss = (tig / 'mss_compat/src/mss_compat.c').read_text(encoding='utf-8')
core = (tig / 'tig/src/core.c').read_text(encoding='utf-8')
message = (tig / 'tig/src/message.c').read_text(encoding='utf-8')


def function(source, signature):
    start = source.index(signature + '\n{')
    return source[start:source.index('\n}\n', start) + 3]


reconcile = message[message.index('SDL_Window* window;'):]
reconcile = reconcile[:reconcile.index('\n}\n')]
for flag in ('SDL_WINDOW_INPUT_FOCUS', 'SDL_WINDOW_MINIMIZED', 'SDL_WINDOW_HIDDEN'):
    assert flag in reconcile, f'foreground must check {flag}'
assert re.search(r'bool active = foreground && SDL_GetMouseFocus\(\) == window;', reconcile), \
    'mouse activity must require the foreground window'
assert 'tig_set_foreground(foreground)' in reconcile

code = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#define AILCALL
typedef void* HDIGDRIVER;
typedef struct MIX_Mixer { float gain; } MIX_Mixer;
static MIX_Mixer device = { 0.8f };
static MIX_Mixer* mixer;
static float released_gain;
static bool released;
static int gain_sets;
static float MIX_GetMixerGain(MIX_Mixer* m) { return m->gain; }
static bool MIX_SetMixerGain(MIX_Mixer* m, float gain) { m->gain = gain; gain_sets++; return true; }

static bool tig_active;
static bool tig_foreground = true;
static int mouse_calls, sound_calls, logs;
static bool sound_state = true;
static void tig_mouse_set_active(bool active) { (void)active; mouse_calls++; }
static void tig_sound_set_active(bool active) { sound_state = active; sound_calls++; }
static void tig_debug_printf(const char* format, ...) { (void)format; logs++; }
IMPLEMENTATION
int main(void)
{
    /* Release before the mixer exists is harmless. */
    assert(AIL_digital_handle_release(NULL) == 1 && AIL_digital_handle_reacquire(NULL) == 1 && gain_sets == 0);

    mixer = &device;
    AIL_digital_handle_release(NULL);
    assert(device.gain == 0.0f);
    AIL_digital_handle_release(NULL);
    assert(device.gain == 0.0f && released_gain == 0.8f);
    AIL_digital_handle_reacquire(NULL);
    assert(device.gain == 0.8f);
    AIL_digital_handle_reacquire(NULL);
    assert(device.gain == 0.8f && gain_sets == 2);

    /* Pointer leaving a focused window must not touch sound. */
    tig_set_active(false);
    tig_set_active(true);
    assert(mouse_calls == 2 && sound_calls == 0);

    tig_set_foreground(false);
    assert(!tig_get_foreground() && !sound_state && sound_calls == 1 && logs == 1);
    tig_set_foreground(false);
    assert(sound_calls == 1 && logs == 1);
    tig_set_foreground(true);
    assert(tig_get_foreground() && sound_state && sound_calls == 2 && logs == 2);
    puts("PASS: sound follows application focus");
    return 0;
}
'''.replace('IMPLEMENTATION', '\n'.join([
    function(mss, 'int AILCALL AIL_digital_handle_reacquire(HDIGDRIVER drvr)'),
    function(mss, 'int AILCALL AIL_digital_handle_release(HDIGDRIVER drvr)'),
    function(core, 'void tig_set_active(bool is_active)'),
    function(core, 'void tig_set_foreground(bool is_foreground)'),
    function(core, 'bool tig_get_foreground(void)'),
]))

with tempfile.TemporaryDirectory(prefix='renaissance-background-audio-') as tmp:
    source = Path(tmp) / 'test.c'
    binary = Path(tmp) / 'test'
    source.write_text(code, encoding='utf-8')
    cc = shlex.split(os.environ.get('CC', 'cc -fsanitize=address,undefined -fno-sanitize-recover=all'))
    subprocess.run(cc + ['-std=gnu11', '-Wall', '-Wextra', '-Werror', str(source), '-o', str(binary)], check=True)
    subprocess.run([str(binary)], check=True)
