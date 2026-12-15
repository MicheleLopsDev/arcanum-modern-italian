#include "modern_encoding.h"

static void menu_name_input(const char* utf8,bool backspace)
{
    bool saving=mainmenu_ui_window_type_get()==MM_WINDOW_SAVE_GAME;
    ModernCharacter c;
    if(!saving && (!modern_mainmenu_character(&c,description_tab) || !c.editable))return;
    char name[24],encoded[24];
    SDL_strlcpy(name,saving?modern_mainmenu_save_description():c.name,sizeof(name));
    if(name_replace)name[0]=0;
    size_t n=strlen(name);
    if(backspace) {
        if (n && game_encoding == GAME_TEXT_UTF8) {
            const char* end = name + n;
            SDL_StepBackUTF8(name, &end);
            name[end - name] = 0;
        } else if (n) {
            name[n - 1] = 0;
        }
    } else {
        to_game(utf8,encoded,sizeof(name)-n);
        if(!*encoded)return;
        SDL_strlcat(name,encoded,sizeof(name));
    }
    name_replace=false;
    if(saving)modern_mainmenu_save_description_set(name);else modern_mainmenu_name(name);
}
