/* Menu confirmations share a single 2x plate and two button faces.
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

static void confirmation_button(SDL_FRect rect,int action,const char* label)
{
    if(!confirmation_texture){menu_button(rect,action,label,true);return;}
    bool focus=gamepad.active && gamepad.enabled && gamepad.device && !pad_cursor_mode;
    int selected=pad_draw_context==pad_screen() && pad_focus_index>=0
        ?pad_focus_nodes[pad_focus_index].action:450;
    bool hot=focus?selected==action:inside(rect,mouse_x,mouse_y);
    if(!focus && tutorial_choosing && tutorial_key_choice>=0)hot=tutorial_key_choice==action;
    bool pressed=hot && pressed_action==action;
    SDL_FRect src={hot?512.0f:0.0f,728,512,128};
    if(pressed)SDL_SetTextureColorMod(confirmation_texture,186,168,155);
    SDL_RenderTexture(renderer,confirmation_texture,&src,&rect);
    if(pressed)SDL_SetTextureColorMod(confirmation_texture,255,255,255);
    SDL_FRect ink={rect.x+42,rect.y+11+(pressed?2:0),rect.w-84,rect.h-22};
    button_label(MENU_BUTTON_FONT,label,ink,true,(SDL_Color){13,6,2,255});
    ink.y-=1.5f;
    button_label(MENU_BUTTON_FONT,label,ink,true,hot?(SDL_Color){255,241,198,255}:(SDL_Color){238,209,154,255});
    if(button_count<MAX_BUTTONS)buttons[button_count++]=(Button){rect,action,true};
}

static void draw_choice(const char* question,const char* left,const char* right)
{
    float w=fminf(736,canvas_w-16),cx=canvas_w/2;
    SDL_Color ivory={245,224,184,255};
    float step=32*text_scale/100.0f;
    SDL_FRect body={cx-w/2+86,0,w-172,0};
    int lines=text_paragraph(2,step,question,body,0,ivory,true);
    float extra=fmaxf(0,lines*step-48),y=(canvas_h-360-extra)/2;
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
    if(fonts[4].texture)main_menu_label((SDL_FRect){cx-105,y+66,210,66},"Arcanum",(SDL_Color){230,192,120,255},false,true);
    else button_label(3,"Arcanum",(SDL_FRect){cx-105,y+66,210,66},true,GOLD);
    body.h=lines*step+1;
    body.y=y+164+(extra-body.h)/2;
    text_paragraph(2,step,question,body,0,ivory,true);
    float bw=fminf(256,(w-188)/2);
    confirmation_button((SDL_FRect){cx-bw-12,y+212+extra,bw,64},450,left);
    confirmation_button((SDL_FRect){cx+12,y+212+extra,bw,64},451,right);
}
