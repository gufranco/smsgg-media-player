#include "fmv/fmv.h"

#include "fmv/assert.h"
#include "fmv/held.h"
#include "fmv/psg.h"
#include "fmv/screen.h"
#include "fmv/stats.h"

#define BANK_WINDOW   0x8000u
#define BANK_SELECT   0xFFFFu
#define BANK_END      0xC000u
#define VOICE_NOWHERE 0xC0u
#define CHUNK_MORE    0x00u
#define CHUNK_FRAME   0x01u
#define CHUNK_BAD     0x80u

volatile u16 movie_cursor;
volatile u8 movie_bank;
volatile u8 movie_kind;
volatile u8 movie_last_bank;
volatile u8 movie_voice_port;
volatile u16 movie_defers;

static const fmv_movie *playing;
static u32 position;
static u16 frames;
static u16 frame_fields;
static u16 held_fields;
static u16 last_fields;
static u16 peak_fields;
static u8 point;
static u8 audio;

void movie_replay(void);
void movie_rest(void);
void movie_settle(void);

static void stand_at(const fmv_key *key)
{
    FMV_ASSERT(key->bank != 0u);
    FMV_ASSERT(key->bank <= movie_last_bank);

    movie_bank = key->bank;
    *(volatile u8 *)BANK_SELECT = key->bank;
    movie_cursor = (u16)(BANK_WINDOW + key->offset);
    movie_kind = CHUNK_MORE;
    frames = key->frame;
    position = key->field;
    frame_fields = 0u;
    held_fields = 0u;
    movie_settle();
}

void fmv_open(const fmv_movie *movie, const fmv_options *options)
{
    FMV_ASSERT(movie->first_bank != 0u && movie->banks != 0u);
    FMV_ASSERT(movie->key_count != 0u);

    playing = movie;
    movie_last_bank = (u8)(movie->first_bank + movie->banks - 1u);
    movie_defers = 0u;
    last_fields = 0u;
    peak_fields = 0u;
    if (movie->menu != 0u) {
        fmv_held_clear();
    }
    fmv_screen_rest();
    fmv_set_audio(options->audio);
}

void fmv_start(void)
{
    point = 0u;
    stand_at(&playing->keys[0]);
}

void fmv_tick(void)
{
    FMV_ASSERT(movie_cursor >= BANK_WINDOW && movie_cursor < BANK_END);
    FMV_ASSERT(movie_bank != 0u);

    movie_rest();
    if (frames >= playing->frames) {
        held_fields++;
        return;
    }
    movie_replay();
    position++;
    frame_fields++;
    if (movie_kind != CHUNK_FRAME) {
        return;
    }
    frames++;
    last_fields = frame_fields;
    if (last_fields > peak_fields) {
        peak_fields = last_fields;
    }
    frame_fields = 0u;
}

void fmv_pause(void)
{
    fmv_psg_silence();
}

void fmv_resume(void)
{
    movie_settle();
}

bool fmv_seek(s8 direction)
{
    const fmv_seek_query query = {playing->keys, playing->key_count, position, direction};
    const u8 target = fmv_seek_target(&query);

    if (target == FMV_SEEK_NONE) {
        return false;
    }
    FMV_ASSERT(target < playing->key_count);
    FMV_ASSERT(direction != 0);
    fmv_screen_rest();
    point = target;
    stand_at(&playing->keys[target]);
    return true;
}

void fmv_set_audio(u8 on)
{
    audio = on;
    movie_voice_port = on != 0u ? fmv_psg_port : VOICE_NOWHERE;
    if (on == 0u) {
        fmv_psg_silence();
    }
}

void fmv_close(void)
{
    fmv_screen_rest();
}

bool fmv_ended(void)
{
    return held_fields != 0u && held_fields >= playing->hold_fields;
}

bool fmv_faulted(void)
{
    return movie_kind == CHUNK_BAD;
}

u8 fmv_audio(void)
{
    return audio;
}

u8 fmv_bank(void)
{
    return movie_bank;
}

u8 fmv_point(void)
{
    return point;
}

u16 fmv_frame(void)
{
    return frames;
}

u16 fmv_defers(void)
{
    return movie_defers;
}

u16 fmv_last_fields(void)
{
    return last_fields;
}

u16 fmv_peak_fields(void)
{
    return peak_fields;
}

u32 fmv_position(void)
{
    return position;
}
