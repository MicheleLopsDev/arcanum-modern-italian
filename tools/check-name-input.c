#undef NDEBUG
#include <assert.h>
#include <SDL3/SDL.h>
#include <stdio.h>
#include <string.h>

enum { MM_WINDOW_NEW_CHAR, MM_WINDOW_SAVE_GAME };
typedef struct { bool editable; const char* name; } ModernCharacter;
static int menu_type, description_tab;
static bool name_replace, editable=true;
static char character_name[24]="Adraenor", save_name[24]="Save";
static int mainmenu_ui_window_type_get(void){return menu_type;}
static bool modern_mainmenu_character(ModernCharacter* c,int tab)
{(void)tab;*c=(ModernCharacter){editable,character_name};return true;}
static const char* modern_mainmenu_save_description(void){return save_name;}
static void modern_mainmenu_name(const char* name){SDL_strlcpy(character_name,name,sizeof(character_name));}
static void modern_mainmenu_save_description_set(const char* name){SDL_strlcpy(save_name,name,sizeof(save_name));}

/* Text entry must work without an optional system encoding converter. */
#define SDL_iconv_string(...) NULL
#include "../source/src/ui/modern_name_input.inc"
#undef SDL_iconv_string

int main(void)
{
    assert(game_encoding == GAME_TEXT_CP1252);
    assert(parse_game_encoding("unknown") == GAME_TEXT_CP1252);
    name_replace=true;
    menu_name_input("Alice",false);
    assert(strcmp(character_name,"Alice")==0);
    menu_name_input("a",false);
    assert(strcmp(character_name,"Alicea")==0);
    menu_name_input("",true);
    assert(strcmp(character_name,"Alice")==0);
    name_replace=true;
    menu_name_input("Éléonore",false);
    assert(strcmp(character_name,"\xc9l\xe9onore")==0);
    editable=false;
    menu_name_input("x",false);
    assert(strcmp(character_name,"\xc9l\xe9onore")==0);
    editable=true;
    menu_type=MM_WINDOW_SAVE_GAME;name_replace=true;
    menu_name_input("Château d’Œdipe",false);
    assert(strcmp(save_name,"Ch\xe2teau d\x92\x8c""dipe")==0);
    assert(strcmp(character_name,"\xc9l\xe9onore")==0);
    name_replace=true;
    menu_name_input("1234567890123456789012éà",false);
    assert(strlen(save_name)==23 && (unsigned char)save_name[22]==0xe9);
    menu_name_input("",true);assert(strlen(save_name)==22);
    name_replace=true;menu_name_input("",true);assert(!*save_name);
    menu_name_input("Keep",false);name_replace=true;
    menu_name_input("\xf0\x9f\x98\x80\t\n\x7f",false);
    assert(strcmp(save_name,"Keep")==0 && name_replace);
    menu_name_input("Zoë",false);assert(strcmp(save_name,"Zo\xeb")==0);
    menu_name_input("😀a",false);assert(strcmp(save_name,"Zo\xeb""a")==0);
    char encoded[8];
    to_game("œ€Ÿ",encoded,sizeof(encoded));assert(strcmp(encoded,"\x9c\x80\x9f")==0);
    to_game("\xff\xe2\x82",encoded,sizeof(encoded));assert(!*encoded);
    char decoded[64];
    from_game("Cl\xe9 \x9c", decoded, sizeof(decoded));
    assert(strcmp(decoded, "Clé œ") == 0);

    game_encoding = parse_game_encoding("cp1250");
    from_game("\xE8\xF8\xEC\x9A\x9E\xF9\x9D\xEF\xF2", decoded, sizeof(decoded));
    assert(strcmp(decoded, "čřěšžůťďň") == 0);
    name_replace=true;
    menu_name_input("Łódź",false);
    assert(strcmp(save_name,"\xA3\xF3""d\x9F")==0);
    menu_name_input("",true);
    assert(strcmp(save_name,"\xA3\xF3""d")==0);

    game_encoding = parse_game_encoding("Windows-1251");
    from_game("\xC0\xF0\xEA\xE0\xED\xF3\xEC", decoded, sizeof(decoded));
    assert(!strcmp(decoded, "Арканум"));
    name_replace = true;
    menu_name_input("Ёжик", false);
    assert(!strcmp(save_name, "\xA8\xE6\xE8\xEA"));
    menu_name_input("", true);
    assert(!strcmp(save_name, "\xA8\xE6\xE8"));
    for (int byte = 128; byte <= 255; byte++) {
        char raw[] = {(char)byte, 0};
        from_game(raw, decoded, sizeof(decoded));
        to_game(decoded, encoded, sizeof(encoded));
        if (byte == 0x98) assert(!*encoded);
        else assert(!strcmp(raw, encoded));
    }

    game_encoding = parse_game_encoding("UTF-8");
    from_game("\xEF\xBB\xBF""Český jazyk", decoded, sizeof(decoded));
    assert(strcmp(decoded, "Český jazyk") == 0);
    name_replace=true;
    menu_name_input("1234567890123456789012č",false);
    assert(strcmp(save_name,"1234567890123456789012")==0);
    menu_name_input("",true);
    menu_name_input("řč",false);
    assert(strcmp(save_name,"123456789012345678901ř")==0);
    menu_name_input("",true);
    assert(strcmp(save_name,"123456789012345678901")==0);
    from_game("čř",decoded,4);
    assert(strcmp(decoded,"č")==0);
    puts("PASS: character/save names, CP1252, CP1250, CP1251 and UTF-8 round trips, replacement, deletion and byte limits without iconv");
    return 0;
}
