enum { MAP_START, MAP_PLAY, MAP_SKIP, MAP_CHOICES };

static void map_progress_bar(SDL_FRect track, float fraction, bool waiting)
{
    fill(track,(SDL_Color){12,6,3,255});
    outline(track,(SDL_Color){145,100,47,255});
    float width=track.w-8;
    SDL_FRect bar={track.x+4,track.y+4,width*fraction,track.h-8};
    if(waiting) {
        bar.w=width/5;
        bar.x+=(width-bar.w)*(0.5f-0.5f*cosf((SDL_GetTicks()%2400)*6.2831853f/2400));
    }
    if(bar.w<1)return;
    fill(bar,(SDL_Color){169,104,34,255});
    fill((SDL_FRect){bar.x,bar.y,bar.w,bar.h/2},GOLD);
    rule(bar.x,bar.y,bar.w,MENU_IVORY);
}

/* Measure translated lines before placing the plaques. The crest and footer
 * use the same fixed-size artwork as the main menu's confirmation dialogs. */
static void draw_map_dialog(bool asking, bool manual, bool failed, const char* status,
    float fraction, bool waiting, int selection, int clicked, SDL_FRect* choices)
{
    float cx=canvas_w/2,w=fminf(736,canvas_w-16);
    SDL_FRect body={cx-w/2+92,0,w-184,0};
    const char* lines[]={
        asking?tr("Générer les cartes HD ?", "Generate HD maps?"):tr("Préparation des cartes HD", "Preparing HD maps"),
        failed?tr("La préparation n’a pas pu se terminer.", "Preparation could not be completed.")
              :tr("Les cartes sont créées à partir de votre installation du jeu.", "Maps are generated from your installed game files."),
        failed?tr("Journal : modern-ui/.map-work/generation.log", "Log: modern-ui/.map-work/generation.log")
              :tr("5 à 10 min selon votre PC  ·  Environ 8 Go sur le disque", "5 to 10 min depending on your PC  ·  About 8 GB on disk"),
        status,
        tr("Reprise possible dans Options > Graphismes > Cartes HD.", "Resume from Options > Graphics > HD maps."),
    };
    float steps[]={32*text_scale/100.0f,text_line_height(),text_line_height(),text_line_height(),text_line_height()};
    SDL_Color colors[]={MENU_IVORY,MUTED,GOLD,MENU_IVORY,MUTED};
    float offsets[5],heights[5],top=138;
    for(int i=0;i<5;i++) {
        if(i==3) {
            if(asking)continue;
            top+=failed?8:46;
        }
        if(i==4)top+=12;
        offsets[i]=top;
        heights[i]=steps[i]*text_paragraph(i?0:2,steps[i],lines[i],body,0,colors[i],true);
        top+=heights[i]+(i==0?12:4);
    }
    int count=asking?MAP_CHOICES:1;
    float first=top+18,bw=fminf(420,body.w);
    float extra=first+(count-1)*68-212;
    float y=(canvas_h-360-extra)/2;
    draw_menu_background();
    confirmation_frame(w,y,extra);
    for(int i=0;i<5;i++) {
        if(i==3 && asking)continue;
        body.y=y+offsets[i];body.h=heights[i]+1;
        text_paragraph(i?0:2,steps[i],lines[i],body,0,colors[i],true);
    }
    if(!asking && !failed)map_progress_bar((SDL_FRect){cx-bw/2,y+offsets[3]-36,bw,22},fraction,waiting);
    const char* labels[]={tr("Lancer la génération…", "Start generation…"),
        tr("Jouer maintenant", "Play now"),tr("Passer et ne plus demander", "Skip and don’t ask again")};
    if(!asking)labels[0]=manual?tr("Retour aux options", "Back to options"):labels[MAP_PLAY];
    for(int i=0;i<count;i++) {
        choices[i]=(SDL_FRect){cx-bw/2,y+first+i*68,bw,64};
        confirmation_button_face(choices[i],labels[i],i==selection,i==clicked && i==selection);
    }
}

static bool prepare_maps(const char* executable, bool manual)
{
    if (!enabled || (!manual && skip_map_generation)) return true;
    if (modern_maps_cached_ready() || modern_maps_ready()) {
        if (manual) SDL_strlcpy(modern_graphics.status, tr("Les cartes HD sont déjà prêtes.", "HD maps are already ready."), sizeof(modern_graphics.status));
        return true;
    }
    SDL_Scancode closing_key = SDL_SCANCODE_UNKNOWN;
    int selection = manual ? 0 : MAP_PLAY, clicked = -1;
    bool asking = !manual;
    SDL_Process* process = NULL;
    char launch_error[256] = "";
    ModernMapProgress progress = {0};
    bool failed = false, running = false, proceed = true, finished = false;
    int old_w, old_h, exit_code = 0;
    SDL_RendererLogicalPresentation old_mode;
    SDL_BlendMode old_blend;
    SDL_Texture* old_target = SDL_GetRenderTarget(renderer);
    SDL_SetRenderTarget(renderer, NULL);
    SDL_GetRenderLogicalPresentation(renderer, &old_w, &old_h, &old_mode);
    SDL_GetRenderDrawBlendMode(renderer, &old_blend);
    bool cursor_visible = SDL_CursorVisible();
    SDL_ShowCursor();
    modern_pad_barrier(&gamepad);
    while (!finished) {
        if (!asking && !process && !failed) {
            process = modern_maps_start(executable);
            if (!process) SDL_strlcpy(launch_error, SDL_GetError(), sizeof(launch_error));
            running = process != NULL;
            failed = !running;
        }
        if (running) {
            modern_maps_progress(&progress);
            if (SDL_WaitProcess(process, false, &exit_code)) {
                running = false;
                modern_maps_progress(&progress);
                failed = exit_code != 0 || progress.stage != 2;
                if (!failed) break;
            }
        }
        update_geometry();
        SDL_SetRenderLogicalPresentation(renderer, (int)canvas_w, (int)canvas_h, SDL_LOGICAL_PRESENTATION_LETTERBOX);
        SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
        float fraction = progress.total ? SDL_clamp((float)progress.done / progress.total, 0, 1) : 0;
        char status[160];
        if (failed && !process) SDL_snprintf(status, sizeof(status), "%s", launch_error);
        else if (failed) SDL_snprintf(status, sizeof(status), tr("Code d’erreur : %d (0x%08X)", "Error code: %d (0x%08X)"), exit_code, (unsigned)exit_code);
        else if (progress.total) SDL_snprintf(status, sizeof(status), "%d%%  —  %llu / %llu", (int)(fraction * 100), progress.done, progress.total);
        else SDL_strlcpy(status, tr("Vérification et préparation…", "Checking and preparing…"), sizeof(status));
        SDL_FRect choices[MAP_CHOICES];
        draw_map_dialog(asking, manual, failed, status, fraction, !progress.total, selection, clicked, choices);
        SDL_RenderPresent(renderer);
        int count = asking ? MAP_CHOICES : 1;
        SDL_Event event;
        int choice = -1;
        modern_pad_sample(&gamepad, SDL_GetKeyboardFocus() == window);
        while (SDL_PollEvent(&event)) {
            if (event.type == SDL_EVENT_QUIT || event.type == SDL_EVENT_WINDOW_CLOSE_REQUESTED) {
                proceed = false;
                finished = true;
                break;
            }
            if (event.type == SDL_EVENT_WINDOW_FOCUS_LOST) {
                clicked = -1;
                closing_key = SDL_SCANCODE_UNKNOWN;
            }
            if (modern_pad_event(&gamepad, &event)) {
                Uint32 pressed = gamepad.pressed;
                modern_pad_clear_edges(&gamepad);
                if (pressed & PAD_BUTTON(SDL_GAMEPAD_BUTTON_DPAD_UP)) selection = (selection + count - 1) % count;
                if (pressed & PAD_BUTTON(SDL_GAMEPAD_BUTTON_DPAD_DOWN)) selection = (selection + 1) % count;
                if (pressed & PAD_BUTTON(modern_pad_back(&gamepad))) choice = MAP_PLAY;
                else if (pressed & PAD_BUTTON(modern_pad_confirm(&gamepad))) choice = selection;
            }
            if (event.type == SDL_EVENT_KEY_DOWN && !event.key.repeat) {
                switch (event.key.scancode) {
                case SDL_SCANCODE_UP: selection = (selection + count - 1) % count; break;
                case SDL_SCANCODE_DOWN:
                case SDL_SCANCODE_TAB: selection = (selection + 1) % count; break;
                case SDL_SCANCODE_ESCAPE:
                case SDL_SCANCODE_RETURN: closing_key = event.key.scancode; break;
                default: break;
                }
            }
            if (event.type == SDL_EVENT_KEY_UP && closing_key != SDL_SCANCODE_UNKNOWN
                && event.key.scancode == closing_key) {
                choice = closing_key == SDL_SCANCODE_ESCAPE ? MAP_PLAY : selection;
                closing_key = SDL_SCANCODE_UNKNOWN;
            }
            if (event.type == SDL_EVENT_MOUSE_MOTION) {
                float x, y;
                SDL_RenderCoordinatesFromWindow(renderer, event.motion.x, event.motion.y, &x, &y);
                for (int i = 0; i < count; i++) if (inside(choices[i], x, y)) selection = i;
            }
            if ((event.type == SDL_EVENT_MOUSE_BUTTON_DOWN || event.type == SDL_EVENT_MOUSE_BUTTON_UP)
                && event.button.button == SDL_BUTTON_LEFT) {
                float x, y;
                SDL_RenderCoordinatesFromWindow(renderer, event.button.x, event.button.y, &x, &y);
                int hit = -1;
                for (int i = 0; i < count; i++) if (inside(choices[i], x, y)) hit = i;
                if (event.type == SDL_EVENT_MOUSE_BUTTON_DOWN) {
                    clicked = hit;
                    if (hit >= 0) selection = hit;
                } else {
                    if (clicked == hit) choice = hit;
                    clicked = -1;
                }
            }
            if (choice >= 0) break;
        }
        if (finished) break;
        if (choice >= 0) {
            if (!asking || choice != MAP_START) {
                if (asking && choice == MAP_SKIP) {skip_map_generation = true; save_settings();}
                break;
            }
            asking = false;
            selection = 0;
            modern_pad_barrier(&gamepad);
            continue;
        }
        SDL_Delay(33);
    }
    if (running) {SDL_KillProcess(process, true); SDL_WaitProcess(process, true, &exit_code);}
    if (process) {
        SDL_DestroyProcess(process);
        modern_maps_cleanup();
    }
    modern_pad_barrier(&gamepad);
    if (manual) {
        map_cache_clear();
        SDL_strlcpy(modern_graphics.status, !failed && !running
            ? tr("Les cartes HD sont prêtes.", "HD maps are ready.")
            : tr("Génération interrompue ; reprise possible ici.", "Generation stopped; you can resume here."), sizeof(modern_graphics.status));
    }
    if (!cursor_visible) SDL_HideCursor();
    SDL_SetRenderDrawBlendMode(renderer, old_blend);
    SDL_SetRenderLogicalPresentation(renderer, old_w, old_h, old_mode);
    SDL_SetRenderTarget(renderer, old_target);
    return proceed;
}

bool modern_ui_prepare_maps(const char* executable)
{
    modern_maps_cleanup();
    return prepare_maps(executable, false);
}
