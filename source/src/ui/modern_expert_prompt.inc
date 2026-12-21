/* This invitation belongs to the installation, independently of campaign saves
 * and of the optional tutorial. Escape defers the decision until next launch. */
static bool expert_checked, expert_invite;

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
        startup_key_choice = -1;
        pressed_action = -1;
        click_captured = false;
        button_count = 0;
        modern_pad_barrier(&gamepad);
        tutorial_check();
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
    StartupLine lines[] = {
        {tr("Nouvelle IA de combat","New combat AI"), MENU_IVORY, 0},
        {tr("Ennemis et alliés automatiques tiennent compte de la lumière, des obstacles et des dangers. Ils planifient leur tour ou réévaluent la situation entre les actions en temps réel.",
           "Enemies and automatic allies consider light, obstacles and hazards. They plan their turn or reassess the situation between actions in real time."), MUTED, 12},
        {tr("Vos compagnons peuvent changer d’arme et utiliser leurs consommables, même rares. Les objets de quête reconnus sont protégés. Vous pouvez reprendre la main à tout moment.",
           "Companions can switch weapons and use consumables, including rare ones. Recognized quest items are protected. You can take manual control at any time."), GOLD, 12},
        {route, MUTED, 16},
    };
    SDL_FRect choices[2];
    draw_startup_panel(lines, SDL_arraysize(lines), choices, SDL_arraysize(choices));
    confirmation_button(choices[0], 688, tr("Activer Expert","Enable Expert"), startup_key_choice);
    confirmation_button(choices[1], 689, tr("Garder Classique","Keep Classic"), startup_key_choice);
}
