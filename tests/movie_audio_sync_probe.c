/* Compiles the unchanged engine playback entry point against deterministic
 * FFmpeg, SDL, and TIG boundary doubles. No game data or audio device. */
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef uint8_t Uint8;
typedef uint64_t Uint64;
typedef int SDL_PropertiesID;
typedef int SDL_RendererLogicalPresentation;
typedef int SDL_Scancode;
typedef int TigMovieFlags;
typedef struct {int n;} SDL_Renderer, SDL_Texture, SDL_AudioStream;
typedef struct {int format, channels, freq;} SDL_AudioSpec;
typedef struct {int held; bool focused; int device;} ModernPadState;
enum {TIG_OK=0,TIG_ERR_IO=-1,TIG_ERR_INVALID_PARAM=-2,TIG_MESSAGE_QUIT=1,TIG_MESSAGE_KEYBOARD=2,TIG_MOVIE_IGNORE_KEYBOARD=1,TIG_MOVIE_FADE_IN=2,TIG_MOVIE_FADE_OUT=4,TIG_MOVIE_NO_FINAL_FLIP=8};
typedef struct {int type; struct {struct {bool pressed; int scancode;} keyboard;} data;} TigMessage;
typedef struct {int num,den;} AVRational;
typedef struct {int codec_id,codec_type;} AVCodecParameters;
typedef struct {AVCodecParameters* codecpar; AVRational time_base,avg_frame_rate; int id;} AVStream;
typedef struct {const char* name;} AVInputFormat;
typedef struct {unsigned nb_streams; AVStream **streams; const AVInputFormat *iformat;} AVFormatContext;
typedef struct {int n;} AVCodec;
typedef struct {int type, index; bool pending;} AVCodecContext;
typedef struct {int stream_index,index;} AVPacket;
typedef struct {
  struct {int nb_channels;} ch_layout;
  int nb_samples, sample_rate,format,width,height,color_range,linesize[8];
  uint8_t* data[8]; uint8_t** extended_data;
  int64_t best_effort_timestamp,duration;
} AVFrame;
enum {AV_CODEC_ID_BINKVIDEO=1,AV_CODEC_ID_BINKAUDIO_RDFT,AV_CODEC_ID_BINKAUDIO_DCT,
AV_SAMPLE_FMT_FLT=4,AV_SAMPLE_FMT_FLTP,AV_PIX_FMT_YUV420P,AV_PIX_FMT_YUVA420P,
AVCOL_RANGE_JPEG,AVMEDIA_TYPE_VIDEO,AVMEDIA_TYPE_AUDIO};
#define AV_NOPTS_VALUE INT64_MIN
#define AVERROR(e) (-(e))
#define AVERROR_EOF (-12345)
enum {SDL_SCANCODE_UNKNOWN,SDL_AUDIO_F32,SDL_AUDIO_DEVICE_DEFAULT_PLAYBACK,SDL_PROP_TEXTURE_CREATE_FORMAT_NUMBER,SDL_PROP_TEXTURE_CREATE_ACCESS_NUMBER,SDL_PROP_TEXTURE_CREATE_WIDTH_NUMBER,SDL_PROP_TEXTURE_CREATE_HEIGHT_NUMBER,SDL_PROP_TEXTURE_CREATE_COLORSPACE_NUMBER,SDL_PIXELFORMAT_IYUV,SDL_TEXTUREACCESS_STREAMING,SDL_COLORSPACE_BT601_FULL,SDL_COLORSPACE_BT601_LIMITED,SDL_SCALEMODE_LINEAR,SDL_LOGICAL_PRESENTATION_LETTERBOX};
#define SDL_malloc malloc
#define SDL_free free
enum {FPS=30,MAX_BLOCK=1920};
static unsigned rate=44100,block=1470,channels=1;
static int frame_count=150;
#define NS UINT64_C(1000000000)
#define SDL_NS_PER_MS UINT64_C(1000000)
static uint64_t tick, last_drain, queued, played, remainder, admitted, discarded, stall_ns, resumed_at;
static unsigned cursor, pictures, after_count;
static int media_n, audio_from, stall_at, skip_at, gap_at, gap_count;
static bool audio_first=true, model_open, model_playing, model_destroyed, video_active, skipped;
static unsigned sync_events;
static double pre_max, late_max;
static uint64_t queue_at_stall, flush_at;
static unsigned flushes, quit_posts;
static bool paced;
static const char* mode="normal";
static const char* drain_reason="none";
static bool got_quit;
static SDL_Renderer renderer;
static SDL_Texture texture;
static SDL_AudioStream audiostream;
static AVCodecParameters cp_v={AV_CODEC_ID_BINKVIDEO,AVMEDIA_TYPE_VIDEO},cp_a={AV_CODEC_ID_BINKAUDIO_RDFT,AVMEDIA_TYPE_AUDIO};
static AVStream stream_v={&cp_v,{1,FPS},{FPS,1},10},stream_a={&cp_a,{1,44100},{0,1},42};
static AVStream* streams[]={&stream_v,&stream_a};
static AVInputFormat format={"bink"};
static AVFormatContext context={2,streams,&format};
static uint8_t pixel[4]; static float samples[MAX_BLOCK];
static uint8_t* stereo[]={(uint8_t*)samples,(uint8_t*)samples};
static void drain(void){
  if(model_playing && !(flushes && (!strcmp(mode,"stuck") || !strcmp(mode,"skip_drain") || !strcmp(mode,"quit_drain")))){
    uint64_t clocks=(tick-last_drain)*rate+remainder, want=clocks/NS;
    remainder=clocks%NS; uint64_t have=want<queued?want:queued; queued-=have; played+=have;
  }
  last_drain=tick;
}
static Uint64 SDL_GetTicksNS(void){ return tick; }
static void SDL_Delay(unsigned ms){ tick+=ms*UINT64_C(1000000); }
static SDL_AudioStream* SDL_OpenAudioDeviceStream(int device,const SDL_AudioSpec* spec,void* cb, void* data)
{ assert((unsigned)spec->freq==rate && (unsigned)spec->channels==channels && !model_open);model_open=true;last_drain=tick;return &audiostream; }
static bool SDL_PutAudioStreamData(SDL_AudioStream* s,const void *data,int bytes)
{ assert(s==&audiostream && model_open && !model_destroyed && (unsigned)bytes==block*channels*sizeof(float));
  drain(); admitted+=block; queued+=block; return true; }
static bool SDL_ResumeAudioStreamDevice(SDL_AudioStream* s)
{ assert(s==&audiostream && !model_playing); drain(); model_playing=true;return true; }
static int SDL_GetAudioStreamQueued(SDL_AudioStream* s)
{ assert(s==&audiostream && model_open && !model_destroyed);if(flushes && !strcmp(mode,"queue_error"))return -1;drain();return (int)(queued*channels*sizeof(float)); }
static unsigned SDL_GetAudioStreamDevice(SDL_AudioStream* s)
{ assert(s==&audiostream);return strcmp(mode,"unbound")?1:0; }
static bool SDL_AudioStreamDevicePaused(SDL_AudioStream* s)
{ assert(s==&audiostream);return !strcmp(mode,"paused"); }
static bool SDL_FlushAudioStream(SDL_AudioStream* s)
{ assert(s==&audiostream && !flushes);drain();flush_at=tick;flushes++;return strcmp(mode,"flush_error")!=0; }
static void SDL_DestroyAudioStream(SDL_AudioStream* s)
{ if(!s)return; assert(s==&audiostream && model_open && !model_destroyed);drain();
  discarded=queued;queued=0;model_playing=false;model_destroyed=true; }
static bool SDL_RenderPresent(SDL_Renderer* r)
{ if(!video_active)return true;video_active=false;drain();
  assert(media_n==(int)pictures);
  if(model_open && media_n>=audio_from){
    int gap=media_n-gap_at;
    if(gap<0)gap=0;
    if(gap>gap_count)gap=gap_count;
    double d=(media_n-audio_from-gap)/(double)FPS-played/(double)rate;
    if(d<0)d=-d;
    if(!resumed_at&&d>pre_max)pre_max=d;
    if(resumed_at&&tick>=resumed_at+NS){after_count++;if(d>late_max)late_max=d;}
  }
  pictures++;return true;
}
static void* SDL_GetKeyboardFocus(void){return &renderer;}
static void* SDL_GetRenderWindow(SDL_Renderer* r){return r;}
static void tig_ping(void){}
static bool modern_pad_movie_skip(ModernPadState* p,bool f){return false;}
static void modern_pad_log(const char* x,int a,int b){}
static int tig_message_dequeue(TigMessage* m){
  if(flushes && tick-flush_at>=10*SDL_NS_PER_MS && !strcmp(mode,"quit_drain") && !got_quit){
    got_quit=true;m->type=TIG_MESSAGE_QUIT;return TIG_OK;
  }
  if(!skipped && ((skip_at>0 && pictures==(unsigned)skip_at)
      || (flushes && tick-flush_at>=10*SDL_NS_PER_MS && !strcmp(mode,"skip_drain")))){
    skipped=true;m->type=TIG_MESSAGE_KEYBOARD;m->data.keyboard.pressed=true;m->data.keyboard.scancode=42;return TIG_OK;
  }
  return -1;
}
static void SDL_Log(const char* fmt,...){
  if(!strncmp(fmt,"Movie audio resync:",19))sync_events++;
  if(!strncmp(fmt,"Movie audio tail: ",18))drain_reason=fmt+18;
}
static const char* SDL_GetError(void){return "stub";}
static SDL_PropertiesID SDL_CreateProperties(void){return 1;}
static bool SDL_SetNumberProperty(SDL_PropertiesID p,const int key,int64_t v){return true;}
static SDL_Texture* SDL_CreateTextureWithProperties(SDL_Renderer* r,SDL_PropertiesID p){return &texture;}
static void SDL_DestroyProperties(SDL_PropertiesID p){}
static bool SDL_SetTextureScaleMode(SDL_Texture* p,int mode){return true;}
static bool SDL_UpdateYUVTexture(SDL_Texture* t,const void* r,const Uint8* y,int ys,const Uint8* u,int us,const Uint8* v,int vs)
{video_active=true;return true;}
static bool SDL_SetRenderLogicalPresentation(SDL_Renderer* r,int w,int h,int mode){return true;}
static bool SDL_SetRenderDrawColor(SDL_Renderer* r,Uint8 rr,Uint8 g,Uint8 b,Uint8 a){return true;}
static bool SDL_RenderClear(SDL_Renderer* r){return true;}
static bool SDL_RenderTexture(SDL_Renderer* r,SDL_Texture* t,const void* src,const void* dest){return true;}
static SDL_Texture* SDL_GetRenderTarget(SDL_Renderer* r){return NULL;}
static bool SDL_SetRenderTarget(SDL_Renderer* r,SDL_Texture* t){return true;}
static bool SDL_GetRenderLogicalPresentation(SDL_Renderer* r,int* w,int* h,int* m){*w=640;*h=480;*m=0;return true;}
static bool SDL_GetRenderDrawColor(SDL_Renderer* r,Uint8* rr,Uint8* g,Uint8* b,Uint8* a){*rr=*g=*b=0;*a=255;return true;}
static bool SDL_CursorVisible(void){return false;}
static bool SDL_HideCursor(void){return true;}
static bool SDL_ShowCursor(void){return true;}
static void SDL_DestroyTexture(SDL_Texture* t){}
static void modern_pad_init(ModernPadState* p){}
static void modern_pad_exit(ModernPadState* p){}
static void modern_ui_gamepad_barrier(void){}
static bool modern_tutorial_skip_movie(const char* p){return false;}
static void tig_video_fade(int a,int b,float f,int d){}
static bool tig_kb_is_key_pressed(int n){return false;}
static void tig_message_post_quit(int n){quit_posts++;}
static void tig_window_invalidate_rect(const void* r){}
static int tig_video_renderer_get(SDL_Renderer** r){*r=&renderer;return TIG_OK;}
static int (*entry)(const char*,TigMovieFlags,int);
static void tig_movie_set_player(int (*cb)(const char*,TigMovieFlags,int)){entry=cb;}
static double av_q2d(AVRational x){return (double)x.num/x.den;}
static AVRational av_inv_q(AVRational x){return (AVRational){x.den,x.num};}
static AVFrame* av_frame_alloc(void){return calloc(1,sizeof(AVFrame));}
static AVPacket* av_packet_alloc(void){return calloc(1,sizeof(AVPacket));}
static void av_frame_free(AVFrame** f){free(*f);*f=NULL;}
static void av_packet_free(AVPacket** p){free(*p);*p=NULL;}
static void av_frame_unref(AVFrame* p){memset(p,0,sizeof(*p));}
static void av_packet_unref(AVPacket* p){memset(p,0,sizeof(*p));}
static AVCodec cv;
static const AVCodec* avcodec_find_decoder(int id){return &cv;}
static const void* av_find_input_format(const char* name){return &cv;}
static AVCodecContext* avcodec_alloc_context3(const AVCodec* c){return calloc(1,sizeof(AVCodecContext));}
static void avcodec_free_context(AVCodecContext** c){free(*c);*c=NULL;}
static int avcodec_parameters_to_context(AVCodecContext* c,const AVCodecParameters* p){c->type=p->codec_type;return 0;}
static int avcodec_open2(AVCodecContext* c,const AVCodec* cd,void* args){return 0;}
static int avformat_open_input(AVFormatContext** c,const char* path,const void* f,void* opts){assert(!strcmp(path,"generated.bik"));*c=&context;return 0;}
static int avformat_find_stream_info(AVFormatContext* c,void* opts){return 0;}
static void avformat_close_input(AVFormatContext** c){*c=NULL;}
static int av_read_frame(AVFormatContext* c,AVPacket* p){
   if(stall_ns && !resumed_at && pictures==(unsigned)stall_at){
     drain();queue_at_stall=queued;tick+=stall_ns;resumed_at=tick;drain();
   }
   for(;;){
     unsigned t=cursor++;
     if(t>=2u*(unsigned)frame_count)return AVERROR_EOF;
     unsigned n=t/2;bool a=(t%2==0)==audio_first;
     if(a && ((paced && n%6==1) || (int)n<audio_from || ((int)n>=gap_at && (int)n<gap_at+gap_count)))continue;
     p->stream_index=a?1:0;p->index=n;return 0;
   }
}
static int avcodec_send_packet(AVCodecContext* c,const AVPacket* p){
   assert(!c->pending);if(!p)return !strcmp(mode,"decode_error")?AVERROR(EIO):0;
   c->pending=true;c->index=p->index;return 0;
}
static int avcodec_receive_frame(AVCodecContext* c,AVFrame* f){
  if(!c->pending)return AVERROR(EAGAIN);
  c->pending=false;
  if(c->type==AVMEDIA_TYPE_AUDIO){
    f->ch_layout.nb_channels=(int)channels;f->nb_samples=(int)block;f->sample_rate=(int)rate;
    f->format=paced?AV_SAMPLE_FMT_FLTP:AV_SAMPLE_FMT_FLT;
    f->data[0]=(uint8_t*)samples;f->extended_data=stereo;
  }
  else{media_n=c->index;f->format=AV_PIX_FMT_YUV420P;f->width=2;f->height=2;
    f->best_effort_timestamp=c->index;f->duration=1;
    f->data[0]=f->data[1]=f->data[2]=pixel;f->linesize[0]=f->linesize[1]=f->linesize[2]=2;}
  return 0;
}
#include MOVIE_PLAYER_SOURCE
int main(int argc,char** argv){
  assert(argc==7 || argc==9 || argc==10);
  audio_from=atoi(argv[1]);stall_ns=strtoull(argv[2],NULL,10)*UINT64_C(1000000);
  audio_first=atoi(argv[3])!=0;stall_at=atoi(argv[4]);skip_at=atoi(argv[5]);frame_count=atoi(argv[6]);
  if(argc>=9){gap_at=atoi(argv[7]);gap_count=atoi(argv[8]);}
  if(argc==10)mode=argv[9];
  paced=!strcmp(mode,"paced");
  if(paced){rate=48000;block=1920;channels=2;stream_a.time_base.den=(int)rate;}
  if(!audio_first)format.name="non-bink";
  if(audio_from>=frame_count)context.nb_streams=1;
  modern_movie_init();assert(entry); int result=entry("generated.bik",0,42);
  assert(pictures==(unsigned)(skip_at?skip_at:frame_count));
  assert(played+discarded==admitted);
  if (!skip_at) assert(admitted==(uint64_t)(frame_count-audio_from-gap_count)*block*(paced?5:6)/6);
  printf("{\"first_audio_frame\":%d,\"stall_ms\":%llu,\"audio_first\":%d,\"result\":%d,\"frames\":%u,\"before_ms\":%.3f,\"max_skew_one_sec_after_ms\":%.3f,\"samples_after\":%u,\"tail_loss_ms\":%.3f,\"queue_at_stall_ms\":%.3f,\"admitted\":%llu,\"played\":%llu,\"discarded\":%llu,\"resyncs\":%u,\"skip\":%d,\"elapsed_ms\":%.3f,\"flushes\":%u,\"drain_ms\":%.3f,\"drain_reason\":\"%s\",\"quit_posts\":%u}\n",
    audio_from,(unsigned long long)(stall_ns/1000000),audio_first,result,pictures,pre_max*1000,late_max*1000,after_count,discarded*1000.0/rate,queue_at_stall*1000.0/rate,
    (unsigned long long)admitted,(unsigned long long)played,(unsigned long long)discarded,sync_events,skipped,tick/1e6,flushes,flushes?(tick-flush_at)/1e6:0,drain_reason,quit_posts);
}
