#include <string.h>

#include "SMSlib.h"
#include "fmv/fmv.h"
#include "movie.h"

#define SCREEN_COLUMNS 32u
#define TITLE_ROW      7u
#define SUBTITLE_ROW   9u
#define PROMPT_ROW     13u
#define OUTCOME_ROW    15u

SMS_EMBED_SEGA_ROM_HEADER(0, 0);

static const char *outcome_text(fmv_result outcome)
{
    switch (outcome) {
    case FMV_FINISHED:
        return "CUTSCENE FINISHED";
    case FMV_SKIPPED:
        return "CUTSCENE SKIPPED";
    default:
        return "CUTSCENE DAMAGED";
    }
}

static void draw_centred(u8 row, const char *text)
{
    const u8 column = (u8)((SCREEN_COLUMNS - strlen(text)) / 2u);

    SMS_printatXY(column, row, text);
}

static void draw_title(const char *prompt, const char *outcome)
{
    SMS_displayOff();
    SMS_autoSetUpTextRenderer();
    draw_centred(TITLE_ROW, "SMSGG MEDIA PLAYER");
    draw_centred(SUBTITLE_ROW, "CUTSCENE EXAMPLE");
    draw_centred(PROMPT_ROW, prompt);
    draw_centred(OUTCOME_ROW, outcome);
    SMS_displayOn();
}

static void wait_for_button_1(void)
{
    do {
        SMS_waitForVBlank();
    } while ((SMS_getKeysPressed() & PORT_A_KEY_1) == 0u);
}

void main(void)
{
    fmv_options options = fmv_defaults();

    options.menu = CUTSCENE_MENU;
    draw_title("PRESS 1 TO PLAY", "");
    for (;;) {
        wait_for_button_1();
        draw_title("PRESS 1 TO REPLAY", outcome_text(fmv_play(&movie, &options)));
    }
}
