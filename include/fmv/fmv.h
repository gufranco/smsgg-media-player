#ifndef FMV_FMV_H
#define FMV_FMV_H

#include "fmv/seek.h"
#include "fmv/types.h"
#include "fmv/version.h"

#define FMV_PAD_UP    0x01u
#define FMV_PAD_DOWN  0x02u
#define FMV_PAD_LEFT  0x04u
#define FMV_PAD_RIGHT 0x08u
#define FMV_PAD_1     0x10u
#define FMV_PAD_2     0x20u
#define FMV_PAD_PAUSE 0x80u
#define FMV_PAD_ANY   0xBFu

typedef enum {
    FMV_FINISHED = 0,
    FMV_SKIPPED = 1,
    FMV_CORRUPT = 2
} fmv_result;

typedef struct {
    u16 width;
    u16 height;
    u16 fps;
    u16 slot;
    u16 reuse;
    u16 noise;
    u16 rom;
    u16 audio_hz;
    u16 tiles;
} fmv_facts;

typedef struct {
    const fmv_key *keys;
    u32 fields;
    u16 frames;
    u16 hold_fields;
    u16 seconds;
    u16 field_milli;
    u8 key_count;
    u8 first_bank;
    u8 banks;
    u8 menu;
    fmv_facts facts;
} fmv_movie;

typedef struct {
    u8 skip_pad;
    u8 audio;
    u8 loop;
    u8 menu;
} fmv_options;

fmv_options fmv_defaults(void);
fmv_result fmv_play(const fmv_movie *movie, const fmv_options *options);

void fmv_open(const fmv_movie *movie, const fmv_options *options);
void fmv_start(void);
void fmv_tick(void);
void fmv_pause(void);
void fmv_resume(void);
bool fmv_seek(s8 direction);
void fmv_set_audio(u8 on);
void fmv_close(void);

bool fmv_ended(void);
bool fmv_faulted(void);
u32 fmv_position(void);

#endif
