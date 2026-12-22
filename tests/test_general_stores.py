#!/usr/bin/env python3
"""Exercise the inventory source parser with stock and UAP general stores."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile

src = Path(__file__).resolve().parents[1] / "source/src"
game = src / "game"
proto = (game / "proto.c").read_text()
inventory = (game / "invensource.c").read_text()
header = (game / "invensource.h").read_text()

code = r'''
#include <assert.h>
#include <limits.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "game/mes.h"

#define OBJ_HANDLE_NULL 0
#define SDL_strupr(s) (s)
static bool uap;
static int errors;
static int64_t sub_4685A0(int id)
{
    if (id == 6029 || id == 6030 || (uap && id == 15213)) return id;
    return OBJ_HANDLE_NULL;
}

/* The object pool accepts a null handle as an empty value. */
static bool obj_handle_is_valid(int64_t obj) { return obj >= 0; }

static char *stock[2], *offers[2];
bool mes_find_next(int file, MesFileEntry* entry)
{
    assert(file == 1);
    if (entry->num == 2) return false;
    entry->str = stock[entry->num++];
    return true;
}
bool mes_search(int file, MesFileEntry* entry)
{
    return file == 2 && entry->num >= 1 && entry->num <= 2;
}
void mes_get_msg(int file, MesFileEntry* entry)
{
    assert(mes_search(file, entry));
    entry->str = offers[entry->num - 1];
}
'''
start = proto.index("bool proto_is_valid(int description)\n{")
code += proto[start:proto.index("\n}", start) + 2] + "\n"
code += header[header.index("#define INVEN_SOURCE_SET_SIZE"):header.index("bool invensource_init")]
code += inventory[inventory.index("#define MAX_INVEN_SOURCE_SET_NAME"):inventory.index("static bool invensource_editor")]
code += r'''
static char invensource_error[256];
static bool invensource_have_buy = true;
static void show_error(const char* msg) { assert(*msg); errors++; }
'''
start = inventory.index("bool parse_set_data(", inventory.index("void invensource_get_id_list("))
code += inventory[start:inventory.index("void show_error(", start)]
code += r'''
int main(void)
{
    NamedInvenSourceSet stores[2] = {0};
    invensource_sets = stores;
    invensource_num_sets = 2;
    stock[0] = "Rural: 500,1500 100,6029";
    stock[1] = "City: 1500,2500 100,6030";
    offers[0] = offers[1] = "6029 6030";
    assert(parse_set_data(1, 2) && !errors);
    assert(stores[0].set.cnt == 1 && stores[1].set.buy_cnt == 2);

    /* UAP adds a 33% chance of the Educator's Guide to both stock lists. */
    uap = true;
    stock[0] = "Rural: 500,1500 100,6029, 33,15213";
    stock[1] = "City: 1500,2500 100,6030, 33,15213";
    offers[1] = "6029 6030 15213";
    assert(parse_set_data(1, 2) && !errors);
    for (int i = 0; i < 2; i++) {
        InvenSourceSet* set = &stores[i].set;
        assert(set->cnt == 2 && set->basic_prototype[1] == 15213 && set->rate[1] == 33);
        assert(set->buy_cnt == 2 + i && set->buy_basic_prototype[0] == 6029);
    }
    assert(stores[1].set.buy_basic_prototype[2] == 15213);

    /* A missing prototype must still be rejected in either file. */
    uap = false;
    stock[1] = "City: 1500,2500 100,6030";
    assert(parse_set_data(1, 2) && errors > 0);
    for (int i = 0; i < 2; i++)
        assert(stores[i].set.cnt == 0 && stores[i].set.buy_cnt == 0);
    assert(!proto_is_valid(0) && !proto_is_valid(INT_MAX));
    puts("PASS: general store stock and buy lists with and without UAP");
}
'''
with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp) / "stores.c"
    path.write_text(code)
    cc = shlex.split(os.environ.get("CC", "cc"))
    subprocess.run([*cc, "-std=c11", "-Wall", "-Wextra", "-Werror", "-I", src,
                    path, "-o", "stores"], cwd=tmp, check=True)
    subprocess.run(["./stores"], cwd=tmp, check=True)
