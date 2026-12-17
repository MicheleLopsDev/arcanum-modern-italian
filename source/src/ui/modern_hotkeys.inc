#include "ui/item_ui.h"

enum { COMPANION_HOTKEY_BANKS = 128, COMPANION_HOTKEY_SLOTS = 20 };
/* Keep enough information to display and refill an empty shortcut without
   retaining a destroyed object or saving a localized item name. */
typedef struct QuickStock {
    int prototype;
    int spell;
    int identified;
    int description;
    tig_art_id_t icon;
} QuickStock;
typedef struct CompanionHotkeys {
    ObjectID owner;
    Hotkey slots[COMPANION_HOTKEY_SLOTS];
    QuickStock stock[COMPANION_HOTKEY_SLOTS];
} CompanionHotkeys;
static CompanionHotkeys companion_hotkeys[COMPANION_HOTKEY_BANKS];
static int companion_hotkey_count;

static CompanionHotkeys* companion_hotkey_bank(int64_t actor, bool create)
{
    ObjectID owner = obj_get_id(actor);
    for (int i = 0; i < companion_hotkey_count; i++) {
        if (objid_is_equal(owner, companion_hotkeys[i].owner)) return &companion_hotkeys[i];
    }
    if (!create || companion_hotkey_count == COMPANION_HOTKEY_BANKS) return NULL;
    CompanionHotkeys* bank = &companion_hotkeys[companion_hotkey_count++];
    memset(bank, 0, sizeof(*bank));
    bank->owner = owner;
    for (int i = 0; i < COMPANION_HOTKEY_SLOTS; i++) {
        bank->slots[i].slot = -1;
        bank->slots[i].art_id = TIG_ART_ID_INVALID;
    }
    return bank;
}

static bool hotkey_item_spell_valid(int64_t actor,int64_t item,int spell)
{
    int64_t owner;
    if(!item || !obj_handle_is_valid(item) || !item_parent(item,&owner) || owner!=actor
        || obj_field_int32_get(item,OBJ_F_ITEM_SPELL_MANA_STORE)==0
        || !item_is_identified(item) || item_magic_tech_complexity(item)<=0
        || spell<0 || spell>=MT_SPELL_COUNT || magictech_is_tech(spell) || sub_45A030(spell))return false;
    for(int i=0;i<5;i++)if(mt_item_spell(item,i)==spell)return true;
    return false;
}

static void quick_stock_init(QuickStock* stock, Hotkey* hotkey, int64_t item)
{
    int type = obj_field_int32_get(item, OBJ_F_TYPE);
    if (type != OBJ_TYPE_FOOD && type != OBJ_TYPE_SCROLL) return;
    stock->prototype = sub_49B290(item);
    stock->spell = mt_item_spell(item, 0);
    stock->identified = item_is_identified(item);
    stock->description = obj_field_int32_get(item, stock->identified ? OBJ_F_DESCRIPTION : OBJ_F_ITEM_DESCRIPTION_UNKNOWN);
    stock->icon = hotkey->art_id;
}

int modern_hotkey_stock_description(int index)
{
    int64_t actor = combat_input_actor();
    if (!actor || !obj_handle_is_valid(actor) || index < 0 || index >= COMPANION_HOTKEY_SLOTS) return -1;
    CompanionHotkeys* bank = companion_hotkey_bank(actor, false);
    return bank && bank->stock[index].prototype ? bank->stock[index].description : -1;
}

static void quick_stock_refresh(int64_t actor, Hotkey* hotkey, QuickStock* stock)
{
    int64_t chosen = 0;
    int length = obj_field_int32_get(actor, OBJ_F_CRITTER_INVENTORY_NUM);
    hotkey->count = 0;
    for (int i = 0; i < length; i++) {
        int64_t item = obj_arrayfield_handle_get(actor, OBJ_F_CRITTER_INVENTORY_LIST_IDX, i);
        if (!item || !obj_handle_is_valid(item)) continue;
        int type = obj_field_int32_get(item, OBJ_F_TYPE);
        if ((type != OBJ_TYPE_FOOD && type != OBJ_TYPE_SCROLL)
            || sub_49B290(item) != stock->prototype || mt_item_spell(item, 0) != stock->spell
            || (stock->identified && !item_is_identified(item))) continue;
        if (hotkey->type == HOTKEY_ITEM_SPELL && !hotkey_item_spell_valid(actor, item, hotkey->data)) continue;
        hotkey->count++;
        if (!chosen || item == hotkey->item_obj.obj) chosen = item;
    }
    if (chosen) {
        sub_4440E0(chosen, &hotkey->item_obj);
        if (!stock->identified && item_is_identified(chosen)) {
            stock->identified = true;
            stock->description = obj_field_int32_get(chosen, OBJ_F_DESCRIPTION);
            if (hotkey->type == HOTKEY_ITEM) stock->icon = sub_554BE0(chosen);
        }
    } else {
        memset(&hotkey->item_obj, 0, sizeof(hotkey->item_obj));
    }
    hotkey->art_id = stock->icon;
}

static bool companion_hotkey_assign(int64_t actor, int index, int type, int data, int64_t item);

Hotkey* modern_hotkey_get(int index)
{
    int64_t actor = combat_input_actor();
    if (index < 0 || index >= COMPANION_HOTKEY_SLOTS || !actor || !obj_handle_is_valid(actor)) return NULL;
    CompanionHotkeys* bank = companion_hotkey_bank(actor, false);
    if (player_is_local_pc_obj(actor) && index < 10) {
        Hotkey* native = sub_57F240(index);
        if (!bank || bank->slots[index].type == HOTKEY_NONE) {
            /* Mirror old physical slots before native removal notifications
               clear them. Leave the actual item where the save put it. */
            if (native->type != HOTKEY_ITEM && native->type != HOTKEY_ITEM_SPELL) return native;
            int64_t item = obj_pool_perm_lookup(native->item_obj.field_8.objid), owner;
            if (!item || !item_parent(item, &owner) || owner != actor) return NULL;
            if (!companion_hotkey_assign(actor, index, native->type, native->data, item)) return native;
            bank = companion_hotkey_bank(actor, false);
        }
    }
    if (!bank) return NULL;
    Hotkey* hotkey = &bank->slots[index];
    QuickStock* stock = &bank->stock[index];
    if (stock->prototype) {
        quick_stock_refresh(actor, hotkey, stock);
        return hotkey;
    }
    if(hotkey->type==HOTKEY_ITEM_SPELL) {
        int64_t item=obj_pool_perm_lookup(hotkey->item_obj.field_8.objid);
        if(!hotkey_item_spell_valid(actor,item,hotkey->data))sub_57E5A0(hotkey);
        else {
            sub_4440E0(item,&hotkey->item_obj);
            hotkey->info.art_num=spell_icon(hotkey->data);
            tig_art_interface_id_create(hotkey->info.art_num,0,0,0,&hotkey->art_id);
        }
    }
    if (hotkey->type == HOTKEY_ITEM) {
        int64_t item = obj_pool_perm_lookup(hotkey->item_obj.field_8.objid), owner;
        if (!item || !item_parent(item, &owner) || owner != actor) {
            sub_57E5A0(hotkey);
        } else {
            sub_4440E0(item, &hotkey->item_obj);
            hotkey->art_id = sub_554BE0(item);
            hotkey->count = -1;
        }
    } else if (hotkey->type == HOTKEY_SPELL && !spell_is_known(actor, hotkey->data)) {
        sub_57E5A0(hotkey);
    }
    /* Version 1/2 saves only recorded the individual object. */
    if (hotkey->type == HOTKEY_ITEM || hotkey->type == HOTKEY_ITEM_SPELL) {
        quick_stock_init(stock, hotkey, hotkey->item_obj.obj);
        if (stock->prototype) quick_stock_refresh(actor, hotkey, stock);
    }
    return hotkey;
}

// Scrolls use native item targeting, which consumes the inventory object only
// when a target is accepted. Item use calls spell_ui internally: routing back
// into item use from spell_ui_apply would recurse.
void modern_item_spell_activate(int64_t actor,int64_t item,int spell)
{
    if(!combat_input_ready(actor) || !hotkey_item_spell_valid(actor,item,spell))return;
    if(obj_field_int32_get(item,OBJ_F_TYPE)==OBJ_TYPE_SCROLL)item_ui_activate(actor,item);
    else spell_ui_activate(item,spell);
}

void modern_hotkey_activate(int index)
{
    Hotkey* hotkey = modern_hotkey_get(index);
    if (!hotkey || hotkey->type == HOTKEY_NONE) return;
    if ((hotkey->type == HOTKEY_ITEM || hotkey->type == HOTKEY_ITEM_SPELL) && !hotkey->item_obj.obj) return;
    if(hotkey->type==HOTKEY_ITEM_SPELL) {
        modern_item_spell_activate(combat_input_actor(),hotkey->item_obj.obj,hotkey->data);
        return;
    }
    /* Equipping clears the native action. Never let it clear the binding. */
    Hotkey action = *hotkey;
    action.flags |= HOTKEY_RESOLVED;
    intgame_hotkey_activate(&action);
}

static bool companion_hotkey_assign(int64_t actor, int index, int type, int data, int64_t item)
{
    CompanionHotkeys* bank = companion_hotkey_bank(actor, true);
    if (!bank) return false;
    Hotkey* hotkey = &bank->slots[index];
    bank->stock[index] = (QuickStock){0};
    *hotkey = (Hotkey){ .slot = -1, .type = type, .data = data, .count = -1, .art_id = TIG_ART_ID_INVALID };
    if (type == HOTKEY_ITEM) {
        sub_4440E0(item, &hotkey->item_obj);
        hotkey->art_id = sub_554BE0(item);
    } else {
        if(type==HOTKEY_ITEM_SPELL)sub_4440E0(item,&hotkey->item_obj);
        hotkey->info.art_num = (type == HOTKEY_SPELL || type == HOTKEY_ITEM_SPELL) ? spell_icon(data) : sub_579F70(data);
        tig_art_interface_id_create(hotkey->info.art_num, 0, 0, 0, &hotkey->art_id);
    }
    if (type == HOTKEY_ITEM || type == HOTKEY_ITEM_SPELL)
        quick_stock_init(&bank->stock[index], hotkey, item);
    return true;
}

/* A separate archive member preserves the native hero hotkey save layout. */
static bool companion_hotkeys_save(void)
{
    TigFile* file = tig_file_fopen("Save\\Current\\modern-hotkeys.dat", "wb");
    if (!file) return false;
    int version = 3;
    bool ok = tig_file_fwrite(&version, sizeof(version), 1, file) == 1
        && tig_file_fwrite(&companion_hotkey_count, sizeof(companion_hotkey_count), 1, file) == 1;
    for (int i = 0; ok && i < companion_hotkey_count; i++) {
        CompanionHotkeys* bank = &companion_hotkeys[i];
        ok = tig_file_fwrite(&bank->owner, sizeof(ObjectID), 1, file) == 1;
        for (int j = 0; ok && j < COMPANION_HOTKEY_SLOTS; j++) {
            Hotkey* hotkey = &bank->slots[j];
            ok = tig_file_fwrite(&hotkey->type, sizeof(hotkey->type), 1, file) == 1
                && tig_file_fwrite(&hotkey->data, sizeof(hotkey->data), 1, file) == 1
                && tig_file_fwrite(&hotkey->item_obj.field_8.objid, sizeof(ObjectID), 1, file) == 1
                && tig_file_fwrite(&bank->stock[j], sizeof(QuickStock), 1, file) == 1;
        }
    }
    if (tig_file_fclose(file) != 0) ok = false;
    return ok;
}

static bool companion_hotkeys_read_required(void* value, size_t size, TigFile* file, const char** refusal)
{
    if (tig_file_fread(value, size, 1, file) == 1) {
        return true;
    }
    *refusal = gamelib_save_read_refusal_detail(file, "modern-hotkeys.dat:unreadable", "modern-hotkeys.dat:truncated");
    return false;
}

static bool companion_hotkeys_load(void)
{
    companion_hotkey_count = 0;
    TigFile* file = tig_file_fopen("Save\\Current\\modern-hotkeys.dat", "rb");
    if (!file) return true;
    int version, count;
    const char* refusal = "modern-hotkeys.dat:content";
    bool ok = companion_hotkeys_read_required(&version, sizeof(version), file, &refusal);
    if (ok && (version < 1 || version > 3)) {
        refusal = "modern-hotkeys.dat:version";
        ok = false;
    }
    ok = ok && companion_hotkeys_read_required(&count, sizeof(count), file, &refusal) && count >= 0 && count <= COMPANION_HOTKEY_BANKS;
    for (int i = 0; ok && i < count; i++) {
        CompanionHotkeys* bank = &companion_hotkeys[i];
        memset(bank, 0, sizeof(*bank));
        ok = companion_hotkeys_read_required(&bank->owner, sizeof(ObjectID), file, &refusal);
        for (int previous = 0; ok && previous < i; previous++)
            if (objid_is_equal(bank->owner, companion_hotkeys[previous].owner)) ok = false;
        for (int j = 0; ok && j < COMPANION_HOTKEY_SLOTS; j++) {
            Hotkey* hotkey = &bank->slots[j];
            hotkey->slot = -1;
            hotkey->count = -1;
            hotkey->art_id = TIG_ART_ID_INVALID;
            if (version == 1 && j >= 10) continue;
            ok = companion_hotkeys_read_required(&hotkey->type, sizeof(hotkey->type), file, &refusal)
                && companion_hotkeys_read_required(&hotkey->data, sizeof(hotkey->data), file, &refusal)
                && companion_hotkeys_read_required(&hotkey->item_obj.field_8.objid, sizeof(ObjectID), file, &refusal);
            if (!ok) break;
            if (version >= 3) {
                QuickStock* stock = &bank->stock[j];
                ok = companion_hotkeys_read_required(stock, sizeof(*stock), file, &refusal)
                    && stock->prototype >= 0
                    && (!stock->prototype || hotkey->type == HOTKEY_ITEM || hotkey->type == HOTKEY_ITEM_SPELL);
                if (!ok) break;
            }
            switch (hotkey->type) {
            case HOTKEY_NONE:
            case HOTKEY_ITEM:
                break;
            case HOTKEY_ITEM_SPELL:
                ok=hotkey->data>=0 && hotkey->data<MT_SPELL_COUNT;
                break;
            case HOTKEY_SKILL:
            case HOTKEY_SPELL:
                ok = hotkey->data >= 0 && hotkey->data < (hotkey->type == HOTKEY_SPELL ? SPELL_COUNT : 4);
                if (ok) {
                    hotkey->info.art_num = hotkey->type == HOTKEY_SPELL ? spell_icon(hotkey->data) : sub_579F70(hotkey->data);
                    tig_art_interface_id_create(hotkey->info.art_num, 0, 0, 0, &hotkey->art_id);
                }
                break;
            default:
                ok = false;
            }
        }
    }
    if (!ok && refusal != NULL) {
        gamelib_save_log("load_refused", refusal);
    }
    tig_file_fclose(file);
    if (ok) companion_hotkey_count = count;
    return ok;
}
