#include "SMSlib.h"
#include "fmv/fmv.h"
#include "fmv/pause.h"
#include "fmv/watch.h"

#define PLAY_PAD_KEYS (FMV_PAD_ANY & ~FMV_PAD_PAUSE)

fmv_options fmv_defaults(void)
{
    const fmv_options options = {FMV_PAD_1 | FMV_PAD_2 | FMV_PAD_PAUSE, 1u, 0u, 0u};

    return options;
}

static bool skipped(u8 skip_pad)
{
    const u16 pressed = (u16)SMS_getKeysPressed();

    if ((skip_pad & FMV_PAD_PAUSE) != 0u && fmv_pause_requested(pressed)) {
        fmv_pause_clear();
        return true;
    }
    return ((u8)pressed & skip_pad & PLAY_PAD_KEYS) != 0u;
}

static fmv_result play_once(const fmv_options *options)
{
    fmv_start();
    while (!fmv_ended()) {
        fmv_tick();
        if (fmv_faulted()) {
            return FMV_CORRUPT;
        }
        if (skipped(options->skip_pad)) {
            return FMV_SKIPPED;
        }
    }
    return FMV_FINISHED;
}

fmv_result fmv_play_bare(const fmv_movie *movie, const fmv_options *options)
{
    fmv_result result;

    fmv_pause_clear();
    fmv_open(movie, options);
    do {
        result = play_once(options);
    } while (result == FMV_FINISHED && options->loop != 0u);
    fmv_close();
    return result;
}

fmv_result fmv_play(const fmv_movie *movie, const fmv_options *options)
{
    if (options->menu != 0u) {
        fmv_options chosen = *options;

        return fmv_watch(movie, &chosen);
    }
    return fmv_play_bare(movie, options);
}
