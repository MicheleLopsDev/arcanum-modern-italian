"""Verify controller dispatch at the engine's inventory mouse boundary."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile

ui = Path(__file__).resolve().parents[1] / "source/src/ui"
source = (ui / "inven_ui.c").read_text()
start = source.index("void modern_inventory_gamepad_activate(")
activate = source[start:source.index("\n}", start) + 2]
header = (ui / "inven_ui.h").read_text()
modes = header[header.index("typedef enum InvenUiMode"):header.index("} InvenUiMode;") + len("} InvenUiMode;")]

code = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
''' + modes + r'''
enum { OBJ_HANDLE_NULL, TIG_MESSAGE_MOUSE_MOVE, TIG_MESSAGE_MOUSE_LEFT_BUTTON_DOWN,
    TIG_MESSAGE_MOUSE_LEFT_BUTTON_UP, TIG_MESSAGE_MOUSE_RIGHT_BUTTON_UP };
static bool inven_ui_created=true, dword_68346C;
static int64_t inven_ui_drag_item_obj;
static int inven_ui_mode, events, last, logs;
static void modern_inventory_mouse(int x,int y,int event) {
    assert(x==384 && y==65 && !dword_68346C);
    if(!events++)assert(event==TIG_MESSAGE_MOUSE_MOVE);
    last=event;
}
static void modern_pad_log(const char* event,int mode,int action) {
    assert(!strcmp(event,"inventory-service") && mode==inven_ui_mode);
    assert(action==TIG_MESSAGE_MOUSE_LEFT_BUTTON_UP);
    logs++;
}
''' + activate + r'''
static void check(int mode,bool secondary,int expected) {
    events=0;
    inven_ui_mode=mode;
    dword_68346C=true;
    modern_inventory_gamepad_activate(384,65,secondary);
    assert(events==2 && last==expected && !dword_68346C);
}
int main(void) {
    check(INVEN_UI_MODE_NPC_IDENTIFY,false,TIG_MESSAGE_MOUSE_LEFT_BUTTON_UP);
    check(INVEN_UI_MODE_NPC_REPAIR,false,TIG_MESSAGE_MOUSE_LEFT_BUTTON_UP);
    check(INVEN_UI_MODE_NPC_IDENTIFY,true,TIG_MESSAGE_MOUSE_RIGHT_BUTTON_UP);
    check(INVEN_UI_MODE_INVENTORY,false,TIG_MESSAGE_MOUSE_LEFT_BUTTON_DOWN);
    check(INVEN_UI_MODE_LOOT,false,TIG_MESSAGE_MOUSE_LEFT_BUTTON_DOWN);
    check(INVEN_UI_MODE_BARTER,true,TIG_MESSAGE_MOUSE_RIGHT_BUTTON_UP);
    inven_ui_drag_item_obj=42;
    check(INVEN_UI_MODE_INVENTORY,false,TIG_MESSAGE_MOUSE_LEFT_BUTTON_UP);
    assert(logs==2);
}
'''

with tempfile.TemporaryDirectory() as directory:
    path = Path(directory)
    (path / "test.c").write_text(code)
    cc = shlex.split(os.environ.get("CC", "cc"))
    subprocess.run([*cc, "-std=c17", "test.c", "-o", "test"], cwd=path, check=True)
    subprocess.run([path / "test"], cwd=path, check=True)
