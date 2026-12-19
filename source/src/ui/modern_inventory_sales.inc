/* The merchant can have a separate stock container. Always ask the NPC
 * for a quote, and exclude barter with followers (free transfers). */
static bool inventory_has_merchant(void)
{
    return inven_ui_created && inven_ui_mode == INVEN_UI_MODE_BARTER && !dword_6810FC
        && obj_handle_is_valid(inven_ui_pc_obj) && obj_handle_is_valid(qword_682C78)
        && obj_field_int32_get(qword_682C78, OBJ_F_TYPE) == OBJ_TYPE_NPC;
}

/* Bound the snapshot by the number of cells in the player's bag. Key by
 * handle so moving or sorting an item never transfers its offer to another. */
static struct {
    int64_t item;
    int price;
} inventory_offers[SDL_arraysize(dword_68111C)];
static int inventory_offer_count;

static void inventory_refresh_sales(void)
{
    inventory_offer_count = 0;
    if (!filter_sales || !inventory_has_merchant()) return;

    /* item_cost may execute SAP_BUY_OBJECT. Only request prices on explicit
     * activation and completed trades, never during rendering or hit tests.
     * Snapshot the handles before calling any merchant script. */
    int64_t pc = inven_ui_pc_obj, merchant = qword_682C78;
    int64_t* items;
    int count = item_list_get(pc, &items);
    for (int i = 0; i < count && inventory_offer_count < (int)SDL_arraysize(inventory_offers); i++) {
        if (!filter_sales || !inventory_has_merchant() || pc != inven_ui_pc_obj || merchant != qword_682C78) break;
        int64_t item = items[i], owner;
        if (!obj_handle_is_valid(item) || !item_parent(item, &owner) || owner != pc
            || (obj_field_int32_get(item, OBJ_F_FLAGS) & OF_OFF)
            || (obj_field_int32_get(item, OBJ_F_ITEM_FLAGS) & OIF_NO_DISPLAY)) continue;
        int slot = item_inventory_location_get(item);
        if (slot < 0 || slot >= (int)SDL_arraysize(dword_68111C) || item_check_remove(item) != ITEM_CANNOT_OK) continue;
        int price = item_cost(item, pc, merchant, false);
        if (price > 0) {
            inventory_offers[inventory_offer_count].item = item;
            inventory_offers[inventory_offer_count++].price = price;
        }
    }
    item_list_free(items);
}

void modern_inventory_toggle_sales(void)
{
    if (!inventory_has_merchant() || inven_ui_drag_item_obj) return;
    filter_sales = !filter_sales;
    qword_681458 = OBJ_HANDLE_NULL;
    dword_681440 = -1;
    byte_68241C[0] = '\0';
    inventory_refresh_sales();
}

ModernSaleStatus modern_inventory_sale_status(int64_t item)
{
    int64_t owner;
    if (!filter_sales || !inventory_has_merchant() || !item_parent(item, &owner)
        || owner != inven_ui_pc_obj) return SALE_UNFILTERED;
    for (int i = 0; i < inventory_offer_count; i++) {
        if (inventory_offers[i].item == item) {
            return inventory_offers[i].price > item_gold_get(qword_682C78)
                ? SALE_SHORT_ON_GOLD : SALE_ACCEPTED;
        }
    }
    return SALE_REFUSED;
}
