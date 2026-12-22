#!/usr/bin/env python3
"""Fail closed on unclassified raw reply/option member uses in engine sources.

This is an inventory guard, not a proof against arbitrary pointer or struct
aliases. The four approved raw option aliases must still target command suffixes.
"""
from collections import Counter
from pathlib import Path
import os
import re
import shlex
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]
MEMBER = re.compile(r'(?:->|\.)\s*(?:reply|options)\b')
C_QUOTED = re.compile(r'/\*.*?\*/|//[^\n]*|"(?:[^"\\]|\\.)*"|\x27(?:[^\x27\\]|\\.)*\x27', re.S)

# Audited raw accesses: writer-pointer returns, unevaluated sizes, reads,
# command suffixes, and the separately typed combat-AI options member.
ALLOWED = {'source/src/game/dialog.c': {'return state->reply;': 1,
                              'return state->options[index];': 1,
                              'strcpy(buffer, state.reply);': 1,
                              'cnt = dialog_parse_params(v1, &(a5->options[a4][strlen(a5->options[a4]) + 1]));': 1,
                              "pch = strchr(&(a5->options[a4][strlen(a5->options[a4]) + 1]), '$');": 1,
                              'dialog_offer_directions(&(a5->options[a4][strlen(a5->options[a4]) + 1]), a2, a3, false, a5);': 1,
                              'dialog_offer_directions(&(a5->options[a4][strlen(a5->options[a4]) + 1]), a2, a3, true, a5);': 1,
                              'pch = a3->options[a2];': 4,
                              'snprintf(REPLY_W(state), sizeof(state->reply), buffer, amt);': 1,
                              "if (a1->reply[0] != '\\0') {": 1,
                              'snprintf(OPTION_W(state, index), sizeof(state->options[index]), buffer, name);': 1,
                              'snprintf(OPTION_W(state, index), sizeof(state->options[index]), buffer, spell_name(spell));': 1,
                              'snprintf(REPLY_W(state), sizeof(state->reply), buffer, leagues);': 1,
                              'pos = strlen(state->reply);': 1,
                              "if (state->reply[pos - 1] != '.'": 1,
                              "&& state->reply[pos - 1] != '?'": 1,
                              "&& state->reply[pos - 1] != '!') {": 1},
 'source/src/game/modern_ai_planner.h': {'const AiOptions* options = &field->options[tile];': 1,
                                         'const AiOptions* options = &field->options[beam[i].position];': 1,
                                         'const AiOptions* follow = &field->options[next.position];': 1},
 'source/src/game/modern_ai_spells.inc': {'ai_offer(&s->field.options[tile],(AiAction){.kind=item?AI_USE:AI_CAST,.item=item,.object=target,': 1},
 'source/src/game/modern_combat_ai.c': {'ai_offer(&s->field.options[tile], (AiAction){.kind=AI_HIT, .object=target, .item=w->item, .target=enemy,': 1,
                                        'ai_offer(&s->field.options[0],(AiAction){.kind=AI_THROW,.item=item,.location=loc,': 1,
                                        'ai_offer(&s->field.options[0],(AiAction){.kind=AI_SKILL,.object=target,.item=item,': 1,
                                        'if (value>0) ai_offer(&s->field.options[0],(AiAction){.kind=AI_USE,.object=actor,': 1,
                                        'ai_offer(&s->field.options[0],(AiAction){.kind=AI_SKILL,.detail=SKILL_REPAIR,': 1,
                                        'ai_offer(&s->field.options[0],(AiAction){.kind=AI_SKILL,.detail=SKILL_DISARM_TRAPS,': 1,
                                        'ai_offer(&s->field.options[0],(AiAction){.kind=AI_PICK,.object=item,.cost=1,.utility=9,.once=true});': 1,
                                        'for (int i=0;i<s->field.options[0].count && i<3;i++) {': 1,
                                        'AiAction a=s->field.options[0].actions[i];': 1},
 'source/src/game/script.c': {'script_float_line_func(objs[index], v1.pc_obj, v1.reply, v1.speech_id);': 1,
                              'ui_message.str = v1.reply;': 1},
 'source/src/ui/dialog_ui.c': {'entry->state.reply,': 3,
                               'entry->state.options[option]);': 1,
                               'intgame_dialog_set_option(index, entry->state.options[index]);': 1,
                               'return field == 0 ? state->reply : state->options[field - 1];': 1},
 'source/src/ui/modern_panels.inc': {'bool same=page.npc==state->npc_obj && page.count==count && !strcmp(page.reply,dialogue_visible_text(state,0));': 1,
                                     'for(int i=0;same && i<count;i++)same=!strcmp(page.options[i],dialogue_visible_text(state,i+1));': 1,
                                     'SDL_strlcpy(page.reply,dialogue_visible_text(state,0),sizeof(page.reply));': 1,
                                     'for(int i=0;i<count;i++)SDL_strlcpy(page.options[i],dialogue_visible_text(state,i+1),sizeof(page.options[i]));': 1,
                                     'return game_text(field == 0 ? state->reply : state->options[field - 1]);': 1}}


def references(text):
    masked = C_QUOTED.sub(lambda match: re.sub(r'[^\n]', ' ', match[0]), text)
    lines = set()
    for match in MEMBER.finditer(masked):
        start = text.rfind('\n', 0, match.start()) + 1
        end = text.find('\n', match.end())
        lines.add((start, len(text) if end < 0 else end))
    return Counter(text[start:end].strip() for start, end in lines)


def violations(path, text):
    actual = references(text)
    allowed = Counter(ALLOWED.get(path, {}))
    if actual != allowed:
        return list((actual - allowed).elements()) + list((allowed - actual).elements())
    if path == 'source/src/game/dialog.c':
        alias = r'pch = a3->options\[a2\];'
        suffix = r'strcpy\(&\(pch\[strlen\(pch\) \+ 1\]\), entry\.str \+ 2\);'
        if len(re.findall(alias + r'\s*' + suffix, text)) != 4:
            return ['expected four explicit writes after the option terminator']
    return []


def behavior():
    path = 'source/src/game/dialog.c'
    game = (ROOT / path).read_text()
    ui = (ROOT / 'source/src/ui/dialog_ui.c').read_text()
    assert not violations(path, game)
    assert violations(path, game + "\nvoid bypass(DialogState* s) { s->reply[0] = 0; }\n")
    assert violations(path, game + "\nvoid bypass(DialogState* s) { s->\n  options[0][0] = 0; }\n")
    suffix = "strcpy(&(pch[strlen(pch) + 1]), entry.str + 2);"
    assert violations(path, game.replace(suffix, "strcpy(pch, entry.str + 2);", 1))

    counter_block = ui[ui.index("enum { DIALOG_TEXT_FIELD_COUNT"):ui.index("// 0x67B960")]
    wrappers = game[game.index("static char* dialog_reply_write"):game.index("static int64_t dialog_speaker;")]
    code = r"""
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#include <stddef.h>
#define MAX_ENTRIES 8
#define DIALOG_CLASSIC_TEXT_CAPACITY 1000
#define DIALOG_MODERN_TEXT_CAPACITY 8192
static size_t SDL_strlcpy(char* dst,const char* src,size_t cap)
{size_t n=strlen(src);if(cap){size_t copy=n<cap-1?n:cap-1;memcpy(dst,src,copy);dst[copy]=0;}return n;}
typedef struct { int dlg; char reply[1000]; char options[5][1000]; } DialogState;
typedef struct { bool owns_dialog; DialogState state; } DialogUiEntry;
static DialogUiEntry stru_66DAB8[MAX_ENTRIES];
""" + counter_block + wrappers + r"""
typedef struct { uint64_t counter; int dlg; const char* classic; const char* full; } Record;

static const char* choose(int slot, int field, const char* text, const Record* record)
{
    if (record == NULL) return text;
    uint64_t generation = dialog_text_writes[slot][field];
    return generation != UINT64_MAX && generation == record->counter
        && record->dlg == stru_66DAB8[slot].state.dlg
        && strcmp(record->classic, text) == 0 ? record->full : text;
}

int main(void)
{
    DialogState* live = &stru_66DAB8[0].state;
    DialogState stack = { 0 };
    stru_66DAB8[0].owns_dialog = true;
    live->dlg = 12;
    int slot = 0;
    DialogState* states[] = { live };
    char* reply = REPLY_W(states[slot++]);
    assert(slot == 1 && reply == live->reply);
    strcpy(reply, "Same visible line");
    const Record record = { 1, 12, "Same visible line", "Same visible line; longer tail." };
    assert(choose(0, 0, live->reply, &record) == record.full);
    assert(dialog_ui_can_publish_text(live));
    assert(!dialog_ui_can_publish_text(&stack));
    dialog_ui_publish_text(live,0,record.full);
    assert(!strcmp(dialog_ui_full_text(live,0),record.full));
    dialog_ui_publish_text(&stack,0,"Should not escape");
    assert(dialog_ui_full_text(&stack,0)==NULL);

    strcpy(REPLY_W(&stack), "Script stack");
    assert(dialog_text_writes[0][0] == 1);
    /* Release/reload for barter and suspend/resume make no text writes.
     * The record owns copies (modeled here with data independent of the file). */
    stru_66DAB8[0].owns_dialog = false;
    assert(dialog_ui_full_text(live,0)!=NULL);
    assert(choose(0, 0, live->reply, &record) == record.full);
    stru_66DAB8[0].owns_dialog = true;
    assert(choose(0, 0, live->reply, &record) == record.full);
    stru_66DAB8[0].owns_dialog = false;
    strcpy(REPLY_W(live), "Same visible line");
    assert(dialog_text_writes[0][0] == 2);
    assert(dialog_ui_full_text(live,0)==NULL);
    assert(choose(0, 0, live->reply, &record) == live->reply);
    stru_66DAB8[0].owns_dialog = true;
    assert(choose(0, 0, live->reply, &record) == live->reply);
    const Record next = { 2, 12, record.classic, "Same visible line; a different longer tail." };
    assert(choose(0, 0, live->reply, &next) == next.full);
    assert(strcmp(record.full, next.full) != 0);
    dialog_ui_publish_text(live,0,next.full);
    assert(!strcmp(dialog_ui_full_text(live,0),next.full));
    live->dlg++;
    assert(dialog_ui_full_text(live,0)==NULL);
    live->dlg--;
    live->reply[0]='X';
    assert(dialog_ui_full_text(live,0)==NULL);
    live->reply[0]='S';
    assert(!strcmp(dialog_ui_full_text(live,0),next.full));
    dialog_ui_clear_text();
    assert(dialog_ui_full_text(live,0)==NULL && dialog_text_writes[0][0]==2);

    int option = 2;
    stru_66DAB8[0].owns_dialog = false;
    char* out = OPTION_W(live, option++);
    assert(option == 3 && out == live->options[2]);
    strcpy(out, "Choose this");
    strcpy(out + strlen(out) + 1, "command");
    assert(dialog_text_writes[0][3] == 1 && dialog_text_writes[0][2] == 0);
    assert(strcmp(out + strlen(out) + 1, "command") == 0);
    dialog_ui_publish_text(live,3,"Full option");
    assert(!strcmp(dialog_ui_full_text(live,3),"Full option"));
    assert(dialog_ui_full_text(live,2)==NULL);
    assert(!strcmp(out + strlen(out) + 1,"command"));

    dialog_text_writes[0][0] = UINT64_MAX - 1;
    strcpy(REPLY_W(live), "Same visible line");
    strcpy(REPLY_W(live), "Same visible line");
    assert(dialog_text_writes[0][0] == UINT64_MAX);
    const Record saturated = { UINT64_MAX, 12, record.classic, record.full };
    assert(choose(0, 0, live->reply, &saturated) == live->reply);

    /* Real reset will clear records, not the process counters. */
    assert(choose(0, 0, live->reply, NULL) == live->reply);
    assert(dialog_text_writes[0][0] == UINT64_MAX && dialog_text_writes[0][3] == 1);
    stru_66DAB8[0].owns_dialog = false;
    strcpy(REPLY_W(&stack), "Not registered");
    assert(dialog_text_writes[0][3] == 1);
    assert(dialog_text_writes[0][0] == UINT64_MAX);
    return 0;
}
"""
    compiler = shlex.split(os.environ.get("CC", "cc"))
    with tempfile.TemporaryDirectory(prefix="dialog-text-writers-") as temp:
        fixture = Path(temp) / "probe.c"
        binary = Path(temp) / "probe"
        fixture.write_text(code)
        subprocess.run(compiler + ["-std=c17", "-Wall", "-Wextra", "-Werror",
                                  str(fixture), "-o", str(binary)], check=True)
        subprocess.run([str(binary)], check=True)


def main():
    seen = set()
    failures = []
    for path in sorted((ROOT / 'source/src').rglob('*')):
        if path.suffix not in ('.c', '.h', '.inc', '.cc', '.cpp', '.hpp'):
            continue
        name = path.relative_to(ROOT).as_posix()
        seen.add(name)
        for violation in violations(name, path.read_text(errors='replace')):
            failures.append((name, violation))
    failures.extend((name, 'approved path missing') for name in ALLOWED.keys() - seen)
    for name, unmatched in failures:
        print(f'{name}: unclassified or missing raw text access: {unmatched}', file=sys.stderr)
    if failures:
        return 1
    behavior()
    print("PASS: raw text inventory, bypass mutations, per-field generations and authored lifetime model")
    return 0


if __name__ == '__main__':
    sys.exit(main())
