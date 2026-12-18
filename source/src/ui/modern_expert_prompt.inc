/* This invitation belongs to the installation, independently of campaign saves
 * and of the optional tutorial. Escape defers the decision until next launch. */
static bool expert_checked, expert_invite;
static int expert_choice = -1;

static bool expert_prompt_tick(void)
{
    if (!expert_checked && !tig_net_is_active()) {
        expert_checked = true;
        expert_invite = settings_get_value(&settings, MODERN_AI_PROMPT_KEY) < 1;
        if (expert_invite) {
            button_count = 0;
            pressed_action = pending_action = -1;
            click_captured = false;
            modern_pad_barrier(&gamepad);
        }
    }
    if (!expert_invite) return false;
    int action = pending_action;
    pending_action = -1;
    if (action == 688 || action == 689 || action == 683) {
        if (action != 683) {
            settings_set_value(&settings, MODERN_ENEMY_AI_KEY, action == 688);
            settings_set_value(&settings, MODERN_ALLY_AI_KEY, action == 688);
            settings_set_value(&settings, MODERN_AI_PROMPT_KEY, 1);
            settings_save(&settings);
        }
        expert_invite = false;
        pressed_action = -1;
        click_captured = false;
        button_count = 0;
        modern_pad_barrier(&gamepad);
        tutorial_check();
    }
    return true;
}

static bool expert_prompt_event(const SDL_Event* event)
{
    if (event->type == SDL_EVENT_MOUSE_MOTION) expert_choice = -1;
    if (event->type != SDL_EVENT_KEY_DOWN && event->type != SDL_EVENT_KEY_UP) return false;
    if (event->type == SDL_EVENT_KEY_DOWN && !event->key.repeat) {
        switch (event->key.scancode) {
        case SDL_SCANCODE_ESCAPE: pending_action = 683; break;
        case SDL_SCANCODE_LEFT: expert_choice = 688; break;
        case SDL_SCANCODE_RIGHT: expert_choice = 689; break;
        case SDL_SCANCODE_TAB: expert_choice = expert_choice == 688 ? 689 : 688; break;
        case SDL_SCANCODE_RETURN:
        case SDL_SCANCODE_KP_ENTER:
            if (expert_choice < 0) expert_choice = 688;
            else pending_action = expert_choice;
            break;
        default: break;
        }
    }
    return true;
}

static void expert_prompt_draw(void)
{
    char route[512], tab[128];
    SDL_strlcpy(tab, menu_text(4000), sizeof(tab));
    SDL_snprintf(route, sizeof(route),
        tr("La difficulté générale reste inchangée. Réglez séparément l’IA des ennemis et des alliés dans %s, onglet %s.",
           "Game difficulty stays the same. You can adjust enemy and ally AI separately in %s, under %s."),
        menu_text(12), tab);
    const char* paragraphs[] = {
        tr("Ennemis et alliés automatiques tiennent compte de la lumière, des obstacles et des dangers. Ils planifient leur tour ou réévaluent la situation entre les actions en temps réel.",
           "Enemies and automatic allies consider light, obstacles and hazards. They plan their turn or reassess the situation between actions in real time."),
        tr("Vos compagnons peuvent changer d’arme et utiliser leurs consommables, même rares. Les objets de quête reconnus sont protégés. Vous pouvez reprendre la main à tout moment.",
           "Companions can switch weapons and use consumables, including rare ones. Recognized quest items are protected. You can take manual control at any time."),
        route
    };
    draw_menu_background();
    float width = fminf(880, canvas_w - 32), x = (canvas_w - width) / 2;
    SDL_FRect body = { x + 32, 0, width - 64, 0 };
    float heights[3], height = 190;
    for (int i = 0; i < 3; i++) {
        heights[i] = menu_paragraph(paragraphs[i], body, 0, GOLD) * text_line_height();
        height += heights[i];
    }
    float y = (canvas_h - height) / 2;
    menu_plaque((SDL_FRect){x,y,width,height},true,false);
    centered(2,tr("Nouvelle IA de combat","New combat AI"),canvas_w/2,y+26,GOLD);
    body.y = y + 77;
    for (int i = 0; i < 3; i++) {
        body.h = heights[i];
        menu_paragraph(paragraphs[i], body, 0, GOLD);
        body.y += body.h + 12;
    }
    float half = (body.w - 16) / 2;
    for (int i = 0; i < 2; i++) {
        SDL_FRect r = {body.x+i*(half+16),y+height-76,half,50};
        menu_button(r,688+i,i?tr("Garder Classique","Keep Classic"):tr("Activer Expert","Enable Expert"),true);
        if (expert_choice == 688+i) rule(r.x,r.y+r.h+3,r.w,GOLD);
    }
}
