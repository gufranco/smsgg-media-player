#include "SMSlib.h"
#include "fmv/fmv.h"
#include "movie.h"

#define TITLE_COLUMN 7
#define TITLE_ROW    7
#define NAME_ROW     9
#define PROMPT_ROW   13
#define OUTCOME_ROW  15

SMS_EMBED_SEGA_ROM_HEADER(0, 0);

static const char *outcome_text(fmv_result outcome)
{
    switch (outcome) {
    case FMV_FINISHED:
        return "CUTSCENE FINISHED";
    case FMV_SKIPPED:
        return "CUTSCENE SKIPPED";
    default:
        return "FILM DAMAGED";
    }
}

static void draw_title(fmv_result outcome)
{
    SMS_displayOff();
    SMS_autoSetUpTextRenderer();
    SMS_printatXY(TITLE_COLUMN, TITLE_ROW, "SMS MEDIA PLAYER");
    SMS_printatXY(TITLE_COLUMN, NAME_ROW, "CUTSCENE EXAMPLE");
    SMS_printatXY(TITLE_COLUMN, PROMPT_ROW, "PRESS 1 TO REPLAY");
    SMS_printatXY(TITLE_COLUMN, OUTCOME_ROW, outcome_text(outcome));
    SMS_displayOn();
}

static void wait_for_replay(void)
{
    do {
        SMS_waitForVBlank();
    } while ((SMS_getKeysPressed() & PORT_A_KEY_1) == 0u);
}

void main(void)
{
    fmv_options options = fmv_defaults();

    options.menu = CUTSCENE_MENU;
    for (;;) {
        draw_title(fmv_play(&movie, &options));
        wait_for_replay();
    }
}
