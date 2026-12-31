#include "SMSlib.h"
#include "fmv/console.h"
#include "fmv/fmv.h"
#include "fmv/screen.h"
#include "fmv/watch.h"
#include "movie.h"

SMS_EMBED_SEGA_ROM_HEADER(0, 0);
SMS_EMBED_SDSC_HEADER(FMV_VERSION_MAJOR, FMV_VERSION_MINOR, 2026, 9, 4,
                      "gufranco",
                      FMV_PLAYER_NAME,
                      FMV_KEYS_TEXT);

static void stop_on_fault(void)
{
    fmv_screen_fault();
    for (;;) {
        SMS_waitForVBlank();
    }
}

void main(void)
{
    fmv_options options = fmv_defaults();

    options.loop = 1u;
    options.menu = 1u;
    for (;;) {
        if (fmv_watch(&movie, &options) == FMV_CORRUPT) {
            stop_on_fault();
        }
        fmv_watch_wake();
    }
}
