#!/usr/bin/env python3
"""Check replacement-media preferences, movie fallback and exported labels without game data."""
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "source/src"

SDL_HEADER = r'''
#pragma once
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <strings.h>
typedef struct { int type; size_t size; } SDL_PathInfo;
enum { SDL_PATHTYPE_FILE=1 };
bool SDL_GetPathInfo(const char*, SDL_PathInfo*);
bool SDL_RenamePath(const char*, const char*);
#define SDL_strlen strlen
#define SDL_strchr strchr
#define SDL_strcasecmp strcasecmp
#define SDL_strncasecmp strncasecmp
#define SDL_snprintf snprintf
'''

MOVIE_HEADER = r'''
#pragma once
#include <SDL3/SDL.h>
typedef unsigned GameMovieFlags;
enum { GAME_MOVIE_FADE_IN=1, GAME_MOVIE_FADE_OUT=2, GAME_MOVIE_IGNORE_KEYBOARD=4, GAME_MOVIE_NO_FINAL_FLIP=8 };
enum { TIG_MOVIE_FADE_IN=16, TIG_MOVIE_FADE_OUT=32, TIG_MOVIE_IGNORE_KEYBOARD=64, TIG_MOVIE_NO_FINAL_FLIP=128 };
enum { TIG_OK=0, TIG_MAX_PATH=260 };
void gmovie_play_path(const char*, GameMovieFlags, int);
bool tig_file_extract(const char*, char*);
int tig_movie_play(const char*, unsigned, int);
'''

PROBE = r'''
#include <assert.h>
#include <sys/stat.h>
#include "game/gmovie.h"
#include "game/mes.h"
#include "ui/modern_media.h"
bool mes_load(const char* name, int* handle){(void)name;(void)handle;return false;}
bool mes_search(int handle, MesFileEntry* entry){(void)handle;(void)entry;return false;}
void mes_unload(int handle){(void)handle;}
static int locks, extracted, originals, replacements;
static bool refuse_rename, refuse_movie;
bool SDL_GetPathInfo(const char* name, SDL_PathInfo* info){
    struct stat s;
    if(stat(name,&s)!=0)return false;
    *info=(SDL_PathInfo){S_ISREG(s.st_mode)?SDL_PATHTYPE_FILE:0,(size_t)s.st_size};
    return true;
}
bool SDL_RenamePath(const char* a,const char* b){return !refuse_rename && rename(a,b)==0;}
void gsound_lock(void){assert(locks++==0);}
void gsound_unlock(void){assert(--locks==0);}
bool tig_file_extract(const char* name,char* path){
    assert(strcmp(name,"movies\\test.bik")==0);
    strcpy(path,"original.bik");
    ++extracted;
    return true;
}
int tig_movie_play(const char* path,unsigned flags,int track){
    assert(locks==1 && flags==(TIG_MOVIE_FADE_IN|TIG_MOVIE_NO_FINAL_FLIP) && track==3);
    if(strcmp(path,"modern-ui/hd-movies/test.bik")==0){++replacements;return refuse_movie?-1:TIG_OK;}
    assert(strcmp(path,"original.bik")==0);
    ++originals;
    return TIG_OK;
}
static void play(void){gmovie_play_path("movies\\test.bik",GAME_MOVIE_FADE_IN|GAME_MOVIE_NO_FINAL_FLIP,3);assert(!locks);}
int main(int argc,char** argv){
    assert(argc==2);
    if(strcmp(argv[1],"off")==0){
        assert(!modern_media_enabled());
        play();assert(!replacements && originals==1 && extracted==1);
        assert(modern_media_set(true));
        play();assert(replacements==1 && originals==1 && extracted==1);
        return 0;
    }
    assert(modern_media_enabled());
    play();assert(replacements==1 && !originals && !extracted);
    refuse_movie=true;
    play();assert(replacements==2 && originals==1 && extracted==1);
    refuse_movie=false;
    refuse_rename=true;
    assert(!modern_media_set(false));
    assert(modern_media_enabled());
    struct stat s;
    assert(stat("modern-ui/media.ini.tmp",&s)!=0);
    refuse_rename=false;
    assert(modern_media_set(false));
    play();assert(replacements==2 && originals==2 && extracted==2);
    return 0;
}
'''

with tempfile.TemporaryDirectory(prefix="arcanum-media-") as directory:
    tmp = Path(directory)
    (tmp / "SDL3").mkdir()
    (tmp / "game").mkdir()
    (tmp / "SDL3/SDL.h").write_text(SDL_HEADER)
    (tmp / "game/gmovie.h").write_text(MOVIE_HEADER)
    (tmp / "game/mes.h").write_text(
        "typedef int mes_file_handle_t;\n#define MES_FILE_HANDLE_INVALID (-1)\n"
        "typedef struct {int num; const char* str;} MesFileEntry;\n"
        "bool mes_load(const char*, int*);\nbool mes_search(int, MesFileEntry*);\nvoid mes_unload(int);\n"
    )
    (tmp / "game/gsound.h").write_text("void gsound_lock(void);\nvoid gsound_unlock(void);\n")
    (tmp / "probe.c").write_text(PROBE)
    (tmp / "modern-ui/hd-movies").mkdir(parents=True)
    (tmp / "modern-ui/hd-movies/test.bik").touch()
    binary = tmp / "probe"
    subprocess.run(
        shlex.split(os.environ.get("CC", "cc")) + [
            "-std=c11", "-Wall", "-Wextra", "-Werror", "-I", str(tmp), "-I", str(SRC),
            str(SRC / "ui/modern_media.c"), str(SRC / "game/gmovie.c"),
            str(tmp / "probe.c"), "-o", str(binary),
        ],
        check=True,
    )
    for mode, preference in [
        ("on", None), ("off", b"ReplacementMedia=off\n"),
        ("on", b"ReplacementMedia=off\0garbage\n"),
        ("off", b"ReplacementMedia=off\r\n"), ("on", b"ReplacementMedia=on\n"),
    ]:
        path = tmp / "modern-ui/media.ini"
        if preference is None:
            path.unlink(missing_ok=True)
        else:
            path.write_bytes(preference)
        subprocess.run([str(binary), mode], cwd=tmp, check=True)
        assert path.read_bytes() == (b"ReplacementMedia=on\n" if mode == "off" else b"ReplacementMedia=off\n")

    catalogue = tmp / "english.tsv"
    subprocess.run(
        [sys.executable, str(ROOT / "tools/language-packs/pack.py"), "--export", str(catalogue)],
        cwd=ROOT, check=True,
    )
    keys = [line.split("\t")[0] for line in catalogue.read_text(encoding="utf-8").splitlines()]
    for key in ("Replacement media", "When available", "Originals only"):
        assert keys.count(key) == 1, key

print("PASS: default, restart, failed write, movie fallback and translation keys")
