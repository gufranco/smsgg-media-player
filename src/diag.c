#include "fmv/diag.h"

#include "fmv/assert.h"
#include "fmv/console.h"
#include "fmv/menuart.h"
#include "fmv/panel.h"
#include "fmv/stats.h"

#define DIAG_SIDES      2u
#define DIAG_FIELDS     (FMV_PANEL_DIAG_ROWS * DIAG_SIDES)
#define DIAG_FIXED      (DIAG_FIELDS - FMV_DIAG_LIVE)
#define DIAG_FOUR_NINES 9999u
#define DIAG_TWO_NINES  99u
#define DIAG_NO_LINES   0xFFu

typedef struct {
    const char *label;
    u8 digits;
} diag_field;

static const diag_field diag_fields[DIAG_FIELDS] = {
    {"WIDTH", 3u},  {"HIGH", 3u},  {"FPS", 2u},    {"HOLD", 2u}, {"REUSE", 3u}, {"NOISE", 2u},
    {"KEYS", 3u},   {"ROM", 3u},   {"HZ", 5u},     {"TILES", 3u}, {"FRAME", 4u}, {"OF", 4u},
    {"KEY", 3u},    {"BANK", 2u},  {"UPDATE", 2u}, {"PEAK", 2u}, {"OVER", 4u},  {"SPARE", 3u},
};

static u16 diag_values[DIAG_FIELDS];
static u8 diag_at[DIAG_FIELDS];
static u8 diag_lines = DIAG_NO_LINES;

static u8 diag_row(u8 field)
{
    FMV_ASSERT(field < DIAG_FIELDS);
    return (u8)(FMV_PANEL_FIRST_DIAG + field / DIAG_SIDES);
}

static u16 diag_capped(u16 value, u16 most)
{
    return value > most ? most : value;
}

static void diag_number(u8 field)
{
    const diag_field *const shown = &diag_fields[field];

    FMV_ASSERT(field < DIAG_FIELDS);
    fmv_panel_number(diag_row(field), diag_at[field], diag_values[field], shown->digits);
}

static void diag_label(u8 field)
{
    const u8 column = (field % DIAG_SIDES) == 0u ? FMV_DIAG_LEFT : FMV_DIAG_RIGHT;
    const diag_field *const shown = &diag_fields[field];

    FMV_ASSERT(field < DIAG_FIELDS);
    diag_at[field] = (u8)(fmv_panel_text(diag_row(field), column, shown->label) + 1u);
}

static void diag_facts(const fmv_movie *movie)
{
    const fmv_facts *const facts = &movie->facts;

    diag_values[0] = facts->width;
    diag_values[1] = facts->height;
    diag_values[2] = facts->fps;
    diag_values[3] = facts->slot;
    diag_values[4] = facts->reuse;
    diag_values[5] = facts->noise;
    diag_values[6] = movie->key_count;
    diag_values[7] = facts->rom;
    diag_values[8] = facts->audio_hz;
    diag_values[9] = facts->tiles;
    diag_values[11] = diag_capped(movie->frames, DIAG_FOUR_NINES);
}

static u16 diag_live(u8 field)
{
    switch (field) {
    case 10u:
        return diag_capped(fmv_frame(), DIAG_FOUR_NINES);
    case 12u:
        return (u16)(fmv_point() + 1u);
    case 13u:
        return fmv_bank();
    case 14u:
        return diag_capped(fmv_last_fields(), DIAG_TWO_NINES);
    case 15u:
        return diag_capped(fmv_peak_fields(), DIAG_TWO_NINES);
    case 16u:
        return diag_capped(fmv_defers(), DIAG_FOUR_NINES);
    case 17u:
        return diag_lines == DIAG_NO_LINES ? diag_values[field] : diag_lines;
    default:
        return diag_values[field];
    }
}

void fmv_diag_compose(const fmv_movie *movie)
{
    u8 index;

    static_assert(DIAG_FIXED < DIAG_FIELDS, "some fields move while the film plays");
    for (index = 0u; index < FMV_PANEL_DIAG_ROWS; index++) {
        fmv_panel_fill((u8)(FMV_PANEL_FIRST_DIAG + index), FMV_GLYPH_PANEL);
    }
    diag_facts(movie);
    for (index = 0u; index < DIAG_FIELDS; index++) {
        diag_label(index);
        diag_number(index);
    }
}

void fmv_diag_show(bool shown)
{
    u8 row;

    for (row = 0u; row < FMV_PANEL_DIAG_ROWS; row++) {
        fmv_panel_show((u8)(FMV_PANEL_FIRST_DIAG + row), shown);
    }
}

void fmv_diag_spare(u8 lines)
{
    if (lines < diag_lines) {
        diag_lines = lines;
    }
}

void fmv_diag_refresh(u8 field)
{
    const u8 at = (u8)(DIAG_FIXED + field);

    FMV_ASSERT(field < FMV_DIAG_LIVE);
    diag_values[at] = diag_live(at);
    diag_number(at);
    if (at == DIAG_FIELDS - 1u) {
        diag_lines = DIAG_NO_LINES;
    }
}
