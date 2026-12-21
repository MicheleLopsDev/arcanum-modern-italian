/* Menu confirmations share a single 2x plate with a fallback button face.
 * The crest and footer keep their proportions when a translation wraps. */
static void confirmation_load(void)
{
    SDL_Surface* surface=modern_ui_image("modern-ui/confirmation.png",1472,864,
        modern_confirmation_png,modern_confirmation_png_size);
    if(!surface)return;
    if(surface->w==1472 && surface->h==864)
        confirmation_texture=SDL_CreateTextureFromSurface(renderer,surface);
    SDL_DestroySurface(surface);
    if(confirmation_texture)SDL_SetTextureScaleMode(confirmation_texture,SDL_SCALEMODE_LINEAR);
}

static void confirmation_button_face(SDL_FRect rect,const char* label,bool hot,bool pressed)
{
    if(!confirmation_texture && !main_menu_texture) {
        fill(rect,(SDL_Color){54,38,21,255});
        outline(rect,hot?GOLD:MUTED);
    } else if(main_menu_texture)menu_button_surface(rect,true,pressed,hot);
    else {
        SDL_FRect src={0,728,512,128};
        Uint8 shade=pressed?112:156;
        SDL_SetTextureColorMod(confirmation_texture,shade,shade,shade);
        SDL_RenderTexture(renderer,confirmation_texture,&src,&rect);
    }
    SDL_FRect ink={rect.x+24,rect.y+8+(pressed?1:0),rect.w-48,rect.h-16};
    button_label(MENU_BUTTON_FONT,label,ink,true,(SDL_Color){13,6,2,255});
    ink.y-=1.5f;
    button_label(MENU_BUTTON_FONT,label,ink,true,hot?UI_RED:MENU_IVORY);
}

static void confirmation_button(SDL_FRect rect,int action,const char* label,int key_choice)
{
    if(!confirmation_texture){menu_button(rect,action,label,true);return;}
    bool focus=gamepad.active && gamepad.enabled && gamepad.device && !pad_cursor_mode;
    int selected=pad_draw_context==pad_screen() && pad_focus_index>=0
        ?pad_focus_nodes[pad_focus_index].action:450;
    bool hot=focus?selected==action:inside(rect,mouse_x,mouse_y);
    if(!focus && key_choice>=0)hot=key_choice==action;
    bool pressed=hot && pressed_action==action;
    confirmation_button_face(rect,label,hot,pressed);
    if(button_count<MAX_BUTTONS)buttons[button_count++]=(Button){rect,action,true};
}

static void confirmation_frame(float w,float y,float extra)
{
    float cx=canvas_w/2;
    fill((SDL_FRect){0,0,canvas_w,canvas_h},(SDL_Color){0,0,0,36});
    if(confirmation_texture)SDL_SetTextureColorMod(confirmation_texture,180,158,142);
    if(confirmation_texture && extra==0) {
        SDL_FRect src={0,0,1472,720},dst={cx-w/2,y,w,360};
        SDL_RenderTexture(renderer,confirmation_texture,&src,&dst);
    } else if(confirmation_texture) {
        /* Only the straight section of the side rails may stretch. */
        const float stops[]={0,138,168,192,222,360};
        const float offsets[]={0,0,extra/2,extra/2,extra,extra};
        for(int i=0;i<5;i++){
            float h=stops[i+1]-stops[i];
            SDL_FRect src={0,2*stops[i],1472,2*h};
            SDL_FRect dst={cx-w/2,y+stops[i]+offsets[i],w,h+offsets[i+1]-offsets[i]};
            /* Adjacent software blits round independently at fractional scale. */
            if(i<4)dst.h+=1/density;
            SDL_RenderTexture(renderer,confirmation_texture,&src,&dst);
        }
    } else frame((SDL_FRect){cx-w/2+28,y+32,w-56,296+extra});
    if(fonts[4].texture)main_menu_label((SDL_FRect){cx-105,y+66,210,66},"Arcanum",GOLD,false,true);
    else button_label(3,"Arcanum",(SDL_FRect){cx-105,y+66,210,66},true,GOLD);
}

static void draw_choice(const char* question,const char* left,const char* right)
{
    float w=fminf(736,canvas_w-16),cx=canvas_w/2;
    float step=32*text_scale/100.0f;
    SDL_FRect body={cx-w/2+86,0,w-172,0};
    int lines=text_paragraph(2,step,question,body,0,MENU_IVORY,true);
    float extra=fmaxf(0,lines*step-48),y=(canvas_h-360-extra)/2;
    confirmation_frame(w,y,extra);
    body.h=lines*step+1;
    body.y=y+164+(extra-body.h)/2;
    text_paragraph(2,step,question,body,0,MENU_IVORY,true);
    float bw=fminf(256,(w-188)/2);
    int key_choice=tutorial_choosing?tutorial_key_choice:-1;
    confirmation_button((SDL_FRect){cx-bw-12,y+212+extra,bw,64},450,left,key_choice);
    confirmation_button((SDL_FRect){cx+12,y+212+extra,bw,64},451,right,key_choice);
}
