#include "fmv/menu.h"

#include "fmv/assert.h"
#include "fmv/budget.h"
#include "fmv/console.h"
#include "fmv/diag.h"
#include "fmv/menuart.h"
#include "fmv/panel.h"
#include "fmv/stats.h"

#define MENU_EDGE_ROW    0u
#define MENU_BAR_ROW     1u
#define MENU_TEXT_ROW    3u
#define MENU_BAR_CELLS   ((u8)(FMV_VISIBLE_COLUMNS - FMV_MENU_ICON_COLUMN * 2u))
#define MENU_BAR_SPAN    ((u8)(MENU_BAR_CELLS - 1u))
#define MENU_MILLI       1000u
#define MENU_SECONDS     60u
#define MENU_TENS        10u
#define MENU_MAX_SECONDS (99u * MENU_SECONDS + MENU_SECONDS - 1u)
#define MENU_MAX_FIELDS  (0xFFFFFFFFul / MENU_MILLI)

typedef enum {
    MENU_STEP_STATE = 0,
    MENU_STEP_CLOCK = 1,
    MENU_STEP_BAR = 2,
    MENU_STEP_DIAG = 3,
    MENU_STEP_DONE = MENU_STEP_DIAG + FMV_DIAG_LIVE
} menu_step;

static const fmv_movie *menu_film;
static u16 menu_seconds;
static u16 menu_milli;
static u16 menu_room;
static u8 menu_filled;
static u8 menu_next = MENU_STEP_DONE;
static bool menu_shown;
static bool menu_diagnosed;
static bool menu_held;

static void menu_request(u8 step)
{
    if (step < menu_next && (menu_shown || menu_diagnosed)) {
        menu_next = step;
    }
}

static void menu_two(u8 column, u8 value)
{
    FMV_ASSERT(value < MENU_TENS * MENU_TENS);
    fmv_panel_put(MENU_TEXT_ROW, column, (u8)(value / MENU_TENS));
    fmv_panel_put(MENU_TEXT_ROW, (u8)(column + 1u), (u8)(value % MENU_TENS));
}

static void menu_clock(u8 column, u16 seconds)
{
    const u16 shown = seconds > MENU_MAX_SECONDS ? MENU_MAX_SECONDS : seconds;

    menu_two(column, (u8)(shown / MENU_SECONDS));
    fmv_panel_put(MENU_TEXT_ROW, (u8)(column + 2u), FMV_GLYPH_COLON);
    menu_two((u8)(column + 3u), (u8)(shown % MENU_SECONDS));
}

static u8 menu_bar_glyph(u8 cell)
{
    FMV_ASSERT(cell < MENU_BAR_CELLS);
    if (cell == menu_filled) {
        return FMV_GLYPH_BAR_KNOB;
    }
    if (cell < menu_filled) {
        return FMV_GLYPH_BAR_FILLED;
    }
    if (cell == 0u) {
        return FMV_GLYPH_BAR_CAP_LEFT;
    }
    return cell == MENU_BAR_SPAN ? FMV_GLYPH_BAR_CAP_RIGHT : FMV_GLYPH_BAR_EMPTY;
}

static void menu_bar_cells(u8 first, u8 last)
{
    u8 cell;

    FMV_ASSERT(first <= last);
    FMV_ASSERT(last < MENU_BAR_CELLS);
    for (cell = first; cell <= last; cell++) {
        fmv_panel_put(MENU_BAR_ROW, (u8)(FMV_MENU_ICON_COLUMN + cell), menu_bar_glyph(cell));
    }
}

static u8 menu_fill(void)
{
    const u32 last = menu_film->fields - 1u;
    const u32 at = fmv_position();

    static_assert(FMV_VISIBLE_COLUMNS > FMV_MENU_ICON_COLUMN * 2u + 1u, "the knob has room to move");
    if (at >= last) {
        return last == 0u ? 0u : MENU_BAR_SPAN;
    }
    return (u8)(at * MENU_BAR_SPAN / last);
}

static void menu_bar(void)
{
    const u8 before = menu_filled;
    const u8 after = menu_fill();

    if (after == before) {
        return;
    }
    menu_filled = after;
    menu_bar_cells(before < after ? before : after, before < after ? after : before);
}

static void menu_state(void)
{
    static const char muted[] = "MUTE";
    static const char heard[] = "    ";

    fmv_panel_put(MENU_TEXT_ROW, FMV_MENU_ICON_COLUMN, menu_held ? FMV_GLYPH_PAUSE : FMV_GLYPH_PLAY);
    (void)fmv_panel_text(MENU_TEXT_ROW, FMV_MENU_MUTE_COLUMN, fmv_audio() != 0u ? heard : muted);
}

static void menu_compose(const fmv_movie *movie)
{
    u8 row;

    fmv_panel_fill(MENU_EDGE_ROW, FMV_GLYPH_PANEL_TOP);
    for (row = MENU_EDGE_ROW + 1u; row < FMV_PANEL_MENU_ROWS; row++) {
        fmv_panel_fill(row, FMV_GLYPH_PANEL);
    }
    menu_filled = 0u;
    menu_bar_cells(0u, MENU_BAR_SPAN);
    fmv_panel_put(MENU_TEXT_ROW, FMV_MENU_SLASH_COLUMN, FMV_GLYPH_SLASH);
    menu_clock(FMV_MENU_TOTAL_COLUMN, movie->seconds);
    fmv_diag_compose(movie);
}

static void menu_sync(void)
{
    const u32 milli = fmv_position() * MENU_MILLI;

    FMV_ASSERT(menu_film->field_milli > MENU_MILLI);
    FMV_ASSERT(fmv_position() <= MENU_MAX_FIELDS);
    menu_room = (u16)(menu_film->field_milli - MENU_MILLI);
    menu_seconds = (u16)(milli / menu_film->field_milli);
    menu_milli = (u16)(milli % menu_film->field_milli);
}

static void menu_run(u8 step)
{
    FMV_ASSERT(step < MENU_STEP_DONE);
    switch (step) {
    case MENU_STEP_STATE:
        menu_state();
        break;
    case MENU_STEP_CLOCK:
        menu_clock(FMV_MENU_ELAPSED_COLUMN, menu_seconds);
        break;
    case MENU_STEP_BAR:
        menu_bar();
        break;
    default:
        fmv_diag_refresh((u8)(step - MENU_STEP_DIAG));
        break;
    }
}

static u8 menu_last(void)
{
    return menu_diagnosed ? MENU_STEP_DONE : MENU_STEP_DIAG;
}

void fmv_menu_load(const fmv_movie *movie)
{
    if (menu_film != movie) {
        menu_film = movie;
        menu_compose(movie);
    }
    menu_sync();
    fmv_panel_load();
    menu_request(MENU_STEP_STATE);
}

void fmv_menu_show(bool shown)
{
    u8 row;

    if (shown == menu_shown) {
        return;
    }
    menu_shown = shown;
    for (row = 0u; row < FMV_PANEL_MENU_ROWS; row++) {
        fmv_panel_show(row, shown);
    }
    menu_request(MENU_STEP_STATE);
}

void fmv_menu_diagnose(bool shown)
{
    menu_diagnosed = shown;
    fmv_diag_show(shown);
    menu_request(MENU_STEP_DIAG);
}

void fmv_menu_paused(bool paused)
{
    menu_held = paused;
    menu_request(MENU_STEP_STATE);
}

void fmv_menu_sound(void)
{
    menu_request(MENU_STEP_STATE);
}

void fmv_menu_tick(void)
{
    if (menu_diagnosed) {
        fmv_diag_spare(fmv_budget_lines());
    }
    if (menu_milli < menu_room) {
        menu_milli = (u16)(menu_milli + MENU_MILLI);
        return;
    }
    FMV_ASSERT(menu_room != 0u);
    menu_milli = (u16)(menu_milli - menu_room);
    menu_seconds++;
    menu_request(MENU_STEP_CLOCK);
}

bool fmv_menu_idle(void)
{
    return menu_next == MENU_STEP_DONE && fmv_panel_idle();
}

void fmv_menu_work(void)
{
    u8 count;

    for (count = 0u; count < MENU_STEP_DONE && menu_next < menu_last(); count++) {
        if (fmv_budget_lines() < FMV_MENU_LINES) {
            return;
        }
        menu_run(menu_next);
        menu_next++;
    }
    menu_next = menu_next < menu_last() ? menu_next : MENU_STEP_DONE;
    fmv_panel_work();
}

void fmv_menu_finish(void)
{
    u8 count;

    for (count = 0u; count < MENU_STEP_DONE && menu_next < menu_last(); count++) {
        menu_run(menu_next);
        menu_next++;
    }
    menu_next = MENU_STEP_DONE;
    fmv_panel_finish();
}
