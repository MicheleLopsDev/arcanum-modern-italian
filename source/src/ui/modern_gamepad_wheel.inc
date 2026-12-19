/* The dial, two sector widths, divider and reliefs share a 2x atlas.
 * The controller and the artwork both count clockwise from twelve o'clock. */
static SDL_Texture* pad_wheel_texture;

static void pad_wheel_load(void)
{
    SDL_Surface* surface=modern_ui_image("modern-ui/gamepad-wheel.png",1536,2048,
        modern_gamepad_wheel_png,modern_gamepad_wheel_png_size);
    if(!surface)return;
    if(surface->w==1536 && surface->h==2048)
        pad_wheel_texture=SDL_CreateTextureFromSurface(renderer,surface);
    SDL_DestroySurface(surface);
    if(pad_wheel_texture)SDL_SetTextureScaleMode(pad_wheel_texture,SDL_SCALEMODE_LINEAR);
}

static void pad_wheel_plate(float cx,float cy,int count,int selected)
{
    fill((SDL_FRect){0,0,canvas_w,canvas_h},(SDL_Color){5,3,2,135});
    if(!pad_wheel_texture){
        ellipse(cx,cy,360,360,GOLD);
        ellipse(cx,cy,356,356,(SDL_Color){30,19,12,255});
        return;
    }
    SDL_FRect face={0,0,1536,1536},dial={cx-384,cy-384,768,768};
    SDL_RenderTexture(renderer,pad_wheel_texture,&face,&dial);
    double step=360.0/count;
    SDL_FRect rib={1024,1536,64,512},spoke={cx-16,cy-384,32,256};
    SDL_FPoint pivot={16,384};
    for(int i=0;i<count;i++)
        SDL_RenderTextureRotated(renderer,pad_wheel_texture,&rib,&spoke,step*(i+.5),&pivot,SDL_FLIP_NONE);
    if(selected>=0){
        SDL_FRect leaf={count==9?0.0f:512.0f,1536,512,512},sector={cx-128,cy-384,256,256};
        pivot.x=128;
        SDL_RenderTextureRotated(renderer,pad_wheel_texture,&leaf,&sector,step*selected,&pivot,SDL_FLIP_NONE);
    }
}

/* The hub repeats the full selection so a long translated label can use a
 * second line without competing for space with its neighbours. */
static void pad_wheel_text(int font,const char* text,float x,float y,float width,float height,SDL_Color color)
{
    ButtonTextLayout layout=button_text_layout(font,text,width,height);
    float gap=4;
    y-=(layout.height+(layout.count-1)*(gap-2))/2;
    for(int i=0;i<layout.count;i++){
        SDL_FRect ink=layout.ink[i];
        float left=x-ink.w/2-ink.x;
        text_draw(font,layout.lines[i],left+1,y-ink.y+2,(SDL_Color){0,0,0,230});
        text_draw(font,layout.lines[i],left,y-ink.y,color);
        y+=ink.h+gap;
    }
}

static void pad_wheel_prompt(SDL_GamepadButton button,const char* label,float cx,float y,SDL_Color color)
{
    float width=fminf(148,button_text_bounds(BUTTON_FONT,label).w);
    float x=cx-(width+40)/2;
    SDL_FRect disk={x,y-16,32,32},src={1400,1980,64,64};
    if(pad_wheel_texture)SDL_RenderTexture(renderer,pad_wheel_texture,&src,&disk);
    else outline(disk,GOLD);
    pad_glyph_symbol(disk,button);
    pad_wheel_text(BUTTON_FONT,label,cx+20,y,width+1,28,color);
}

static void pad_draw_wheel(void)
{
    bool menus=pad_radial && pad_menu_radial;
    int count=menus?(int)SDL_arraysize(pad_menu_actions):10;
    int selected=pad_binding.type?pad_binding_slot:pad_radial_slot;
    int offset=pad_binding.type?(gamepad.left_trigger?10:0):pad_radial_offset;
    float cx=canvas_w/2,cy=canvas_h/2;
    SDL_Color ivory={255,237,182,255},cream={239,207,149,255};
    pad_wheel_plate(cx,cy,count,selected);
    for(int i=0;i<count;i++){
        float angle=i*6.2831853f/count;
        float x=cx+244*sinf(angle),y=cy-244*cosf(angle);
        bool active=i==selected;
        if(!pad_wheel_texture && active)ellipse(x,y,78,56,(SDL_Color){124,38,14,255});
        if(menus){
            const char* label=game_text(modern_intgame_text(pad_menu_labels[i]));
            if(pad_wheel_texture){
                float size=active?66.0f:58.0f;
                if(i==0 && button_scale>125)size=54;
                SDL_FRect src={1096.0f+144.0f*(i%3),1544.0f+144.0f*(i/3),144,144};
                SDL_FRect dst={x-size/2,y-22-size/2,size,size};
                /* Follow the native alerts and local/world map switch. */
                const int slots[]={0,2,3,1};
                int art=i<4?modern_intgame_icon(slots[i]):0;
                if(art==194 || art==195)src=(SDL_FRect){1096,1980,66,66};
                bool alert=(art>=558 && art<=561) || art==195;
                if(alert)SDL_SetTextureColorMod(pad_wheel_texture,255,active?124:86,66);
                SDL_RenderTexture(renderer,pad_wheel_texture,&src,&dst);
                if(alert)SDL_SetTextureColorMod(pad_wheel_texture,255,255,255);
            }
            float width=i==4 || i==5?152.0f:130.0f;
            if(i==3 || i==6)x+=i==3?-8:8;
            pad_wheel_text(BUTTON_FONT,label,x,y+(pad_wheel_texture?30:0),width,48,active?ivory:cream);
        }else{
            Hotkey* hotkey=modern_hotkey_get(offset+i);
            bool occupied=hotkey && hotkey->type!=HOTKEY_NONE;
            if(occupied)draw_quickslot_item(hotkey,(SDL_FRect){x-30,y-47,60,60});
            char number[16];snprintf(number,sizeof(number),"%s%d",offset?"Alt + ":"",(i+1)%10);
            pad_wheel_text(occupied?BUTTON_FONT:3,number,x,y+(occupied?33:0),116,48,active?ivory:cream);
        }
    }

    char hint[1024]="";
    if(!menus && !pad_binding.type && selected>=0)quickslot_hint(offset+selected,hint,sizeof(hint),false);
    const char* title=menus?(selected<0?tr("Menus","Menus"):game_text(modern_intgame_text(pad_menu_labels[selected])))
        :*hint?hint:tr("Raccourcis","Quick slots");
    const char* confirm=menus?tr("Relâcher RB / R1","Release RB / R1"):tr("Relâcher LB / L1","Release LB / L1");
    pad_wheel_text(2,title,cx,cy-(menus?41:49),202,64,ivory);
    if(pad_binding.type)pad_wheel_prompt(modern_pad_confirm(&gamepad),tr("Affecter","Assign"),cx,cy-3,GOLD);
    else pad_wheel_text(BUTTON_FONT,confirm,cx,cy+(menus?13:0),210,32,GOLD);
    if(!menus)pad_wheel_text(BUTTON_FONT,offset?tr("Barre Alt","Alt bar"):tr("LT : barre Alt","LT: Alt bar"),
        cx,cy+29,209,32,cream);
    pad_wheel_prompt(modern_pad_back(&gamepad),tr("Annuler","Cancel"),cx,cy+(menus?52:63),cream);
}
