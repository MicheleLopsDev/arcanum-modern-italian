#!/usr/bin/env python3
"""Exercise the Modern inventory grid with a stub item-art provider."""
import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile


UI = Path(__file__).resolve().parents[1] / "source/src/ui"


def function(path, name):
    source = (UI / path).read_text()
    match = re.search(r"^static (?:void|ArtDrawResult) " + name + r"\([^\n]*\)\n\{", source, re.M)
    assert match, name
    return source[match.start():source.index("\n}", match.end()) + 2]


result_type = re.search(r"typedef enum \{[^{}]*\} ArtDrawResult;", (UI / "modern_ui.c").read_text())
assert result_type


code = r'''
#include <assert.h>
#include <math.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

typedef struct { float x, y, w, h; } SDL_FRect;
typedef struct { int x, y, w, h; } SDL_Rect;
typedef struct { int r, g, b, a; } SDL_Color;
typedef struct { int unused; } SDL_Texture;
typedef unsigned tig_art_id_t;
typedef struct { SDL_Texture* texture; int width, height; } ArtTexture;
enum { TIG_ART_TYPE_ITEM, TIG_ART_TYPE_INTERFACE, OBJ_F_ITEM_INV_AID, QUANTITY_FIELD };
enum { ITEM_HANDLE = 1, ICON_AID = 10 };
static const SDL_Color GOLD = {210, 178, 105, 255};
static const SDL_Color MUTED = {163, 145, 111, 255};
static const SDL_Color UI_RED_WASH = {104, 24, 18, 170};
static const SDL_Color UI_RED_BORDER = {180, 40, 29, 255};
static SDL_Texture texture;
static SDL_Texture* skill_icons_texture;
static void* renderer;
static bool occupied, available, submit_allowed, clipped;
static int legacy_x, legacy_y, reads, submissions, artwork, marker_fill, marker_outline, labels, diagnostics;
static const char* expected_reason;
static int64_t inventory_hover;
static float mouse_x, mouse_y;
static const SDL_FRect bounds = {20, 40, 320, 32};
static const SDL_FRect icon = {23, 43, 26, 26};
static bool same_rect(SDL_FRect a, SDL_FRect b)
{
    return a.x == b.x && a.y == b.y && a.w == b.w && a.h == b.h;
}
static void fill(SDL_FRect rect, SDL_Color color)
{
    (void)color;
    if (same_rect(rect, icon)) {
        assert(clipped && artwork == 0 && labels == 0);
        marker_fill++;
    }
}
static void outline(SDL_FRect rect, SDL_Color color)
{
    if (same_rect(rect, icon)) {
        assert(clipped && color.r == GOLD.r && labels == 0);
        marker_outline++;
    }
}
static void rule(float x, float y, float w, SDL_Color color)
{
    (void)x; (void)y; (void)w; (void)color;
}
static void panel_region(SDL_FRect rect, int x, int y, int w, int h, int panel)
{
    assert(same_rect(rect, bounds) && x == legacy_x && y == legacy_y);
    assert(w == 320 && h == 32 && panel == 2);
}
static bool SDL_SetRenderClipRect(void* r, const SDL_Rect* rect)
{
    (void)r;
    assert(clipped != (rect != NULL));
    if (rect) assert(rect->x == 20 && rect->y == 40 && rect->w == 320 && rect->h == 32);
    clipped = rect != NULL;
    return true;
}
static bool inside(SDL_FRect rect, float x, float y)
{
    return x >= rect.x && x < rect.x + rect.w && y >= rect.y && y < rect.y + rect.h;
}
static int64_t modern_inventory_at(int x, int y)
{
    return occupied && x == legacy_x + 16 && y == legacy_y + 16 ? ITEM_HANDLE : 0;
}
static int64_t inven_ui_drag_item_obj_get(void) { return 0; }
static bool inventory_match(int64_t obj) { return obj == ITEM_HANDLE; }
enum { SALE_UNFILTERED, SALE_SHORT_ON_GOLD };
static int modern_inventory_sale_status(int64_t obj) { assert(obj == ITEM_HANDLE); return SALE_UNFILTERED; }
static int item_inventory_location_get(int64_t obj) { assert(obj == ITEM_HANDLE); return 0; }
static void item_inv_icon_size(int64_t obj, int* w, int* h)
{
    assert(obj == ITEM_HANDLE);
    *w = *h = 1;
}
static int obj_field_int32_get(int64_t obj, int field)
{
    assert(obj == ITEM_HANDLE);
    return field == OBJ_F_ITEM_INV_AID ? ICON_AID : 3;
}
static int sub_462410(int64_t obj, int* field)
{
    assert(obj == ITEM_HANDLE);
    *field = QUANTITY_FIELD;
    return 0;
}
static void text_draw(int font, const char* text, float x, float y, SDL_Color color)
{
    assert(clipped && font == 0 && strcmp(text, "3") == 0 && color.r == GOLD.r);
    assert(x == 26 && y == 52);
    labels++;
}
static int tig_art_type(tig_art_id_t id) { (void)id; return TIG_ART_TYPE_ITEM; }
static int tig_art_num_get(tig_art_id_t id) { return (int)id; }
static ArtTexture* art_get(tig_art_id_t id)
{
    static ArtTexture art = {.texture = &texture, .width = 13, .height = 13};
    assert(id == ICON_AID && clipped);
    reads++;
    return available ? &art : NULL;
}
static bool SDL_RenderTexture(void* r, SDL_Texture* tex, const SDL_FRect* src, const SDL_FRect* dest)
{
    (void)r;
    assert(tex == &texture && src == NULL && same_rect(*dest, icon) && labels == 0);
    submissions++;
    if (submit_allowed) artwork++;
    return submit_allowed;
}
static uint64_t SDL_GetTicks(void) { return UINT64_C(4294967321); }
static void modern_diagnostic_log_append(const char* path, const char* previous, const char* message)
{
    assert(strcmp(path, "ArcanumModern/inventory-icons.log") == 0);
    assert(strcmp(previous, "ArcanumModern/inventory-icons.previous.log") == 0);
    char expected[160];
    assert(expected_reason);
    snprintf(expected, sizeof(expected),
        "ticks_ms=4294967321 event=inventory_icon_fallback reason=%s aid=0x0000000A fallback=attempted",
        expected_reason);
    assert(strcmp(message, expected) == 0);
    diagnostics++;
}
''' + result_type.group(0) + "\n" + function("modern_ui.c", "draw_art_id") + "\n" + function("modern_panels.inc", "inventory_grid") + r'''
static void frame(int x, int y, bool has_item, bool has_icon, bool draw_allowed)
{
    legacy_x = x;
    legacy_y = y;
    occupied = has_item;
    available = has_icon;
    submit_allowed = draw_allowed;
    mouse_x = 25;
    mouse_y = 45;
    inventory_hover = 0;
    reads = submissions = artwork = marker_fill = marker_outline = labels = 0;
    inventory_grid(bounds, x, y, 1, 0);
    assert(!clipped);
}
int main(int argc, char** argv)
{
    assert(argc == 2);
    bool refusal_first = strcmp(argv[1], "submission_refused") == 0;
    expected_reason = refusal_first ? "submission_refused" : "artwork_unavailable";

    frame(368, 49, true, true, true);
    assert(reads == 1 && submissions == 1 && artwork == 1 && marker_fill == 0 && marker_outline == 0);
    assert(inventory_hover == ITEM_HANDLE && labels == 1 && diagnostics == 0);

    frame(368, 49, true, refusal_first, false);
    assert(reads == 1 && submissions == refusal_first && artwork == 0 && marker_fill == 1 && marker_outline == 1);
    assert(inventory_hover == ITEM_HANDLE && labels == 1 && diagnostics == 1);

    frame(8, 209, true, !refusal_first, false);
    assert(reads == 1 && submissions == !refusal_first && artwork == 0 && marker_fill == 1 && marker_outline == 1);
    assert(inventory_hover == ITEM_HANDLE && labels == 1 && diagnostics == 1);

    frame(8, 209, false, false, false);
    assert(reads == 0 && submissions == 0 && artwork == 0 && marker_fill == 0 && marker_outline == 0);
    assert(inventory_hover == 0 && labels == 0 && diagnostics == 1);
    printf("PASS: occupied Modern inventory/barter marker and attempted diagnostic (%s first)\n", expected_reason);
}
'''
with tempfile.TemporaryDirectory(prefix="arcanum-inventory-icon-") as directory:
    path = Path(directory)
    source = path / "test.c"
    executable = path / "test"
    source.write_text(code)
    cc = shlex.split(os.environ.get("CC", "cc"))
    subprocess.run([*cc, "-std=c17", "-Wall", "-Wextra", str(source), "-o", str(executable), "-lm"], check=True)
    for first in ("artwork_unavailable", "submission_refused"):
        subprocess.run([str(executable), first], check=True)
