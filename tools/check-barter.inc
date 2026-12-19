/* ARCANUM_CHECK_BARTER=1 with --party-fixture on an isolated installation. */
#include "game/invensource.h"

static int64_t barter_fixture_item(int64_t owner,int proto)
{
    int64_t item;
    assert(object_create(sub_4685A0(proto),obj_field_int64_get(owner,OBJ_F_LOCATION),&item));
    assert(item_transfer(item,owner));
    item_flags_set(item,OIF_IDENTIFIED);
    return item;
}

static void check_barter(int64_t pc)
{
    int64_t merchant,party[8];
    assert(modern_followers_get(party,8)>0);
    int64_t loc=location_make(32,30);
    assert(object_create(sub_4685A0(BP_BASIC_MALE_NPC),loc,&merchant));
    int64_t weapon=barter_fixture_item(pc,BP_REVOLVER);
    int64_t stolen=barter_fixture_item(pc,BP_DAGGER);
    int64_t supply=barter_fixture_item(pc,BP_HEALING_SALVE);
    int64_t bound=barter_fixture_item(pc,BP_AXE);
    int64_t stock=barter_fixture_item(merchant,BP_SWORD);
    barter_fixture_item(merchant,BP_HELMET);
    item_flags_set(stolen,OIF_STOLEN);
    item_flags_set(bound,OIF_NO_DROP);
    int source=0;
    for(int id=1;id<=300;id++){
        InvenSourceSet set={0};
        invensource_get_id_list(id,&set);
        if(set.buy_all){source=id;break;}
    }
    assert(source);
    obj_field_int32_set(merchant,OBJ_F_CRITTER_INVENTORY_SOURCE,source);
    assert(item_cost(weapon,pc,merchant,false)>0 && item_cost(supply,pc,merchant,false)>0);
    assert(!item_cost(stolen,pc,merchant,false));
    button_scale=text_scale=100;
    assert(inven_ui_create(pc,merchant,INVEN_UI_MODE_BARTER));
    panels_tick();capture_frame("merchant-all");
    ModernInventory state;
    assert(modern_inventory_state(&state) && state.merchant && !state.sellable);
    click_action(2409);capture_frame("merchant-sellable");
    assert(modern_inventory_state(&state) && state.sellable);
    assert(inventory_match(weapon) && inventory_match(supply) && inventory_match(stock));
    assert(!inventory_match(stolen) && !inventory_match(bound));
    assert(modern_inventory_sale_status(stock)==SALE_UNFILTERED);
    assert(modern_inventory_sale_status(weapon)==SALE_SHORT_ON_GOLD);
    for(int i=0;i<button_count;i++)if(buttons[i].action==2409){
        int w,h;SDL_GetWindowSize(window,&w,&h);
        SDL_WarpMouseInWindow(window,(buttons[i].rect.x+10)*w/canvas_w,(buttons[i].rect.y+10)*h/canvas_h);
    }
    capture_frame("merchant-hint");
    SDL_WarpMouseInWindow(window,0,0);
    assert(item_transfer(item_gold_create(50000,loc),merchant));
    assert(modern_inventory_sale_status(weapon)==SALE_ACCEPTED);
    click_action(2402);
    assert(inventory_match(weapon) && !inventory_match(stolen) && !inventory_match(supply));
    click_action(2401);
    /* Execute a real sale and purchase while the filter stays enabled. */
    int64_t owner;
    int slot=item_inventory_location_get(weapon);
    int x=368+(slot%10)*32+16,y=49+(slot/10)*32+16;
    assert(modern_inventory_at(x,y)==weapon);
    modern_inventory_gamepad_activate(x,y,true);
    assert(item_parent(weapon,&owner) && owner==merchant && item_gold_get(pc)>0);
    assert(modern_inventory_sale_status(weapon)==SALE_UNFILTERED);
    assert(item_transfer(item_gold_create(50000,loc),pc));
    slot=item_inventory_location_get(stock);
    x=8+(slot%10)*32+16;y=209+(slot/10)*32+16;
    assert(modern_inventory_at(x,y)==stock);
    modern_inventory_gamepad_activate(x,y,true);
    assert(item_parent(stock,&owner) && owner==pc && modern_inventory_sale_status(stock)==SALE_ACCEPTED);
    button_scale=text_scale=150;
    assert(SDL_SetWindowSize(window,800,600));
    capture_frame("merchant-large");
    click_action(2409);assert(inventory_match(stolen));
    obj_field_int32_set(merchant,OBJ_F_NPC_FLAGS,obj_field_int32_get(merchant,OBJ_F_NPC_FLAGS)|ONF_FENCE);
    click_action(2409);assert(inventory_match(stolen));
    /* A merchant with no matching buy list refuses ordinary goods until
     * the player qualifies for the Expert Haggle exception. */
    click_action(2409);
    obj_field_int32_set(merchant,OBJ_F_CRITTER_INVENTORY_SOURCE,0);
    click_action(2409);assert(!inventory_match(stock) && inventory_match(weapon));
    click_action(2409);
    stat_base_set(pc,STAT_WILLPOWER,18);
    assert(basic_skill_points_set(pc,BASIC_SKILL_HAGGLE,4)==4);
    assert(basic_skill_training_set(pc,BASIC_SKILL_HAGGLE,TRAINING_APPRENTICE)==TRAINING_APPRENTICE);
    assert(basic_skill_training_set(pc,BASIC_SKILL_HAGGLE,TRAINING_EXPERT)==TRAINING_EXPERT);
    click_action(2409);assert(inventory_match(stock) && !inventory_match(bound));
    inven_ui_destroy();panels_tick();
    assert(inven_ui_create(pc,party[0],INVEN_UI_MODE_BARTER));
    panels_tick();capture_frame("merchant-companion");
    assert(modern_inventory_state(&state) && !state.merchant && !state.sellable);
    for(int i=0;i<button_count;i++)assert(buttons[i].action!=2409);
    inven_ui_destroy();
    puts("PASS: merchant, trade, funds, category, theft, fence, Haggle, bound items and companion");
}
