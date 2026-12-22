"""Shared SDL UTF-8 test doubles for the source-extraction UI fixtures."""
import re

SDL_UTF8_STUBS = r'''
typedef uint32_t Uint32;
/* Stand-in for SDL's UTF-8 API in this SDL-free fixture. */
static Uint32 SDL_StepUTF8(const char** source,size_t* remaining)
{
    size_t available=remaining ? *remaining : strlen(*source);
    if(!available || !**source)return 0;
    const unsigned char* p=(const unsigned char*)*source;
    unsigned width=p[0]<0x80?1:p[0]>=0xC2 && p[0]<=0xDF?2:
        p[0]>=0xE0 && p[0]<=0xEF?3:p[0]>=0xF0 && p[0]<=0xF4?4:0;
    Uint32 value=0xFFFD;
    if(width && width<=available) {
        Uint32 scalar=width==1?p[0]:p[0]&((1u<<(7-width))-1);
        unsigned i=1;
        for(;i<width && (p[i]&0xC0)==0x80;i++) scalar=(scalar<<6)|(p[i]&0x3F);
        static const Uint32 minimum[]={0,0,0x80,0x800,0x10000};
        if(i==width && scalar>=minimum[width] && scalar<=0x10FFFF
            && (scalar<0xD800 || scalar>0xDFFF))value=scalar;
        else width=1;
    } else width=1;
    *source+=width;
    if(remaining)*remaining-=width;
    return value;
}
static char* SDL_UCS4ToUTF8(Uint32 value,char* out)
{
    if(value<0x80) {*out++=(char)value;return out;}
    unsigned extra=value<0x800?1:value<0x10000?2:3;
    *out++=(char)((0xFFu<<(7-extra))|(value>>(6*extra)));
    while(extra) *out++=(char)(0x80|((value>>(6*--extra))&0x3F));
    return out;
}
'''


def append_utf8_source(ui):
    """Use the production bounded UTF-8 appender, not a local replacement."""
    encoding = (ui / 'modern_encoding.h').read_text(encoding='utf-8')
    match = re.search(r'^static bool append_utf8\([^;\n]+\n\{', encoding, re.M)
    return encoding[match.start():encoding.index('\n}', match.start()) + 2] + '\n'
