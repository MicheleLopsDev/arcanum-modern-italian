/* Startup dialogs share the confirmation artwork. Keep the crest and footer
 * at their original size and stretch only the rails between them. */
typedef struct StartupLine {
    const char* text;
    SDL_Color color;
    float gap;
    float top, height;
} StartupLine;

static void confirmation_frame(float w,float y,float extra);
static void confirmation_button(SDL_FRect rect,int action,const char* label,int key_choice);
static int startup_key_choice = -1;

static void draw_startup_panel(StartupLine* lines,int count,SDL_FRect* choices,int choice_count)
{
    float cx=canvas_w/2, w=fminf(736,canvas_w-16);
    float title_step=32*text_scale/100.0f, body_step=text_line_height();
    float scale=1, first, extra;
    SDL_FRect body;
    /* At large text sizes, rewrap a long description before it pushes the
     * last button off screen. The button font has its own user setting. */
    for(;;) {
        body=(SDL_FRect){(cx-w/2+92)/scale,0,(w-184)/scale,0};
        float top=138;
        for(int i=0;i<count;i++) {
            if(!lines[i].text)continue;
            float step=i?body_step:title_step;
            top+=lines[i].gap;
            lines[i].top=top;
            lines[i].height=step*text_paragraph(i?0:2,step,lines[i].text,body,0,lines[i].color,true);
            top+=lines[i].height*scale;
        }
        first=top+22;
        extra=first+(choice_count-1)*68-212;
        if(360+extra<=canvas_h-16 || scale<=0.5f)break;
        scale=fmaxf(0.5f,scale-0.05f);
    }

    float y=(canvas_h-360-extra)/2;
    draw_menu_background();
    confirmation_frame(w,y,extra);
    float old_x,old_y;
    SDL_GetRenderScale(renderer,&old_x,&old_y);
    if(scale<1)SDL_SetRenderScale(renderer,old_x*scale,old_y*scale);
    for(int i=0;i<count;i++) {
        if(!lines[i].text)continue;
        lines[i].top+=y;
        body.y=lines[i].top/scale;
        body.h=lines[i].height+1;
        text_paragraph(i?0:2,i?body_step:title_step,lines[i].text,body,0,lines[i].color,true);
    }
    if(scale<1)SDL_SetRenderScale(renderer,old_x,old_y);
    float bw=fminf(420,w-184);
    for(int i=0;i<choice_count;i++)
        choices[i]=(SDL_FRect){cx-bw/2,y+first+i*68,bw,64};
}

static bool startup_key_event(const SDL_Event* event,bool expert)
{
    if(event->type!=SDL_EVENT_KEY_DOWN && event->type!=SDL_EVENT_KEY_UP)return false;
    if(event->type==SDL_EVENT_KEY_UP || event->key.repeat)return true;
    int first=expert?688:680, last=expert?689:682;
    switch(event->key.scancode) {
    case SDL_SCANCODE_ESCAPE: pending_action=expert?683:681;break;
    case SDL_SCANCODE_LEFT: if(expert)startup_key_choice=first;break;
    case SDL_SCANCODE_RIGHT: if(expert)startup_key_choice=last;break;
    case SDL_SCANCODE_UP:
        startup_key_choice=startup_key_choice<=first?last:startup_key_choice-1;
        break;
    case SDL_SCANCODE_DOWN:
    case SDL_SCANCODE_TAB:
        startup_key_choice=startup_key_choice<first || startup_key_choice==last?first:startup_key_choice+1;
        break;
    case SDL_SCANCODE_RETURN:
    case SDL_SCANCODE_KP_ENTER:
        if(expert && startup_key_choice<0)startup_key_choice=first;
        else pending_action=startup_key_choice<0?first:startup_key_choice;
        break;
    default:break;
    }
    return true;
}
