#include "fmv/panel.h"

#include "fmv/assert.h"
#include "fmv/budget.h"
#include "fmv/held.h"
#include "fmv/menuart.h"
#include "fmv/vdpcopy.h"

#include "SMSlib.h"

#define PANEL_TABLES       2u
#define PANEL_TABLE_BASE   0x3000u
#define PANEL_TABLE_BYTES  0x0800u
#define PANEL_ROW_BYTES    64u
#define PANEL_CELL_BYTES   2u
#define PANEL_BYTES        ((u8)(FMV_VISIBLE_COLUMNS * PANEL_CELL_BYTES))
#define PANEL_TABLE_ROWS   32u
#define PANEL_BOTH_STALE   3u
#define PANEL_TILE_MASK    0x01FFu
#define PANEL_TILE_BYTES   32u
#define PANEL_MENU_ENTRY   28u
#define PANEL_COLOURS      4u
#define PANEL_DIGITS       5u
#define PANEL_TEN          10u
#define PANEL_PASS         (FMV_PANEL_ROWS * PANEL_TABLES * 2u + 1u)

static u16 panel_cells[FMV_PANEL_ROWS][FMV_VISIBLE_COLUMNS];
static bool panel_shown[FMV_PANEL_ROWS];
static u8 panel_stale[FMV_PANEL_ROWS];
static bool panel_todo[FMV_PANEL_ROWS];
static bool panel_busy;

static void panel_touch(u8 row)
{
    FMV_ASSERT(row < FMV_PANEL_ROWS);
    panel_todo[row] = true;
    panel_busy = true;
}

static u8 panel_screen_row(u8 row)
{
    FMV_ASSERT(row < FMV_PANEL_ROWS);
    if (row < FMV_PANEL_FIRST_DIAG) {
        return (u8)(FMV_VISIBLE_TOP + FMV_VISIBLE_ROWS - FMV_PANEL_MENU_ROWS + row);
    }
    return (u8)(FMV_VISIBLE_TOP + row - FMV_PANEL_FIRST_DIAG);
}

static u16 panel_offset(u8 row, u8 table)
{
    FMV_ASSERT(table < PANEL_TABLES);
    return (u16)((table != 0u ? PANEL_TABLE_BYTES : 0u)
                 + (u16)panel_screen_row(row) * PANEL_ROW_BYTES
                 + FMV_VISIBLE_LEFT * PANEL_CELL_BYTES);
}

static void panel_write(u16 offset, const u8 *source)
{
    fmv_vdp_write((u16)(PANEL_TABLE_BASE + offset), FMV_VDP_VRAM_WRITE, source, PANEL_BYTES);
}

static bool panel_step(u8 row, u8 table)
{
    const u16 offset = panel_offset(row, table);
    const u8 bit = (u8)(1u << table);
    u8 *const held = &FMV_HELD_MASK[(u8)(panel_screen_row(row) + (table != 0u ? PANEL_TABLE_ROWS : 0u))];

    if (!panel_shown[row]) {
        if (*held == 0u) {
            return false;
        }
        panel_write(offset, &FMV_HELD_FILM[offset]);
        *held = 0u;
        return true;
    }
    if (*held == 0u) {
        fmv_vdp_read((u16)(PANEL_TABLE_BASE + offset), &FMV_HELD_FILM[offset], PANEL_BYTES);
        *held = 1u;
        panel_stale[row] |= bit;
        return true;
    }
    if ((panel_stale[row] & bit) == 0u) {
        return false;
    }
    panel_write(offset, (const u8 *)panel_cells[row]);
    panel_stale[row] &= (u8)~bit;
    return true;
}

static u8 panel_first(void)
{
    u8 row;

    for (row = 0u; row < FMV_PANEL_ROWS; row++) {
        if (panel_todo[row]) {
            return row;
        }
    }
    panel_busy = false;
    return FMV_PANEL_ROWS;
}

static bool panel_next(void)
{
    const u8 row = panel_first();

    if (row == FMV_PANEL_ROWS) {
        return false;
    }
    if (!panel_step(row, 0u) && !panel_step(row, 1u)) {
        panel_todo[row] = false;
    }
    return true;
}

static void panel_inks(void)
{
    static const fmv_colour inks[PANEL_COLOURS] = {
        FMV_MENU_PANEL, FMV_MENU_INK, FMV_MENU_ACCENT, FMV_MENU_DIM,
    };

    SMS_waitForVBlank();
    fmv_vdp_write(PANEL_MENU_ENTRY * FMV_CRAM_ENTRY_BYTES, FMV_VDP_CRAM_WRITE, (const u8 *)inks,
                  (u8)sizeof inks);
}

void fmv_panel_load(void)
{
    u8 index;

    fmv_held_clear();
    panel_inks();
    for (index = 0u; index < FMV_GLYPHS; index++) {
        fmv_vdp_write((u16)((fmv_glyph_cell[index] & PANEL_TILE_MASK) * PANEL_TILE_BYTES),
                      FMV_VDP_VRAM_WRITE, fmv_glyph_art[index], FMV_GLYPH_BYTES);
    }
    for (index = 0u; index < FMV_PANEL_ROWS; index++) {
        panel_touch(index);
    }
}

void fmv_panel_show(u8 row, bool shown)
{
    FMV_ASSERT(row < FMV_PANEL_ROWS);
    panel_shown[row] = shown;
    panel_touch(row);
}

void fmv_panel_put(u8 row, u8 column, u8 glyph)
{
    u16 *cell;

    FMV_ASSERT(row < FMV_PANEL_ROWS && column < FMV_VISIBLE_COLUMNS);
    FMV_ASSERT(glyph < FMV_GLYPHS);
    cell = &panel_cells[row][column];
    if (*cell == fmv_glyph_cell[glyph]) {
        return;
    }
    *cell = fmv_glyph_cell[glyph];
    panel_stale[row] = PANEL_BOTH_STALE;
    panel_touch(row);
}

void fmv_panel_fill(u8 row, u8 glyph)
{
    u8 column;

    for (column = 0u; column < FMV_VISIBLE_COLUMNS; column++) {
        fmv_panel_put(row, column, glyph);
    }
}

static u8 panel_glyph(char code)
{
    if (code >= 'A' && code <= 'Z') {
        return fmv_glyph_letter[(u8)(code - 'A')];
    }
    return code == '/' ? FMV_GLYPH_SLASH : FMV_GLYPH_PANEL;
}

u8 fmv_panel_text(u8 row, u8 column, const char *text)
{
    FMV_ASSERT(row < FMV_PANEL_ROWS);
    for (; *text != '\0' && column < FMV_VISIBLE_COLUMNS; text++) {
        fmv_panel_put(row, column++, panel_glyph(*text));
    }
    return column;
}

void fmv_panel_number(u8 row, u8 column, u16 value, u8 digits)
{
    static const u16 units[PANEL_DIGITS] = {10000u, 1000u, 100u, 10u, 1u};
    u8 place;

    FMV_ASSERT(digits <= PANEL_DIGITS);
    FMV_ASSERT(column + digits <= FMV_VISIBLE_COLUMNS);
    for (place = 0u; place < PANEL_DIGITS; place++) {
        const u16 unit = units[place];
        u8 digit = 0u;

        while (value >= unit && digit < PANEL_TEN - 1u) {
            value = (u16)(value - unit);
            digit++;
        }
        if (place >= PANEL_DIGITS - digits) {
            fmv_panel_put(row, column++, digit);
        }
    }
}

bool fmv_panel_idle(void)
{
    return !panel_busy;
}

void fmv_panel_work(void)
{
    u8 pass;

    static_assert(PANEL_PASS < 0xFFu, "a whole pass fits one byte");
    for (pass = 0u; pass < PANEL_PASS && panel_busy; pass++) {
        if (fmv_budget_lines() < FMV_PANEL_LINES || !panel_next()) {
            return;
        }
    }
}

void fmv_panel_finish(void)
{
    u8 pass;

    for (pass = 0u; pass < FMV_PANEL_ROWS * (PANEL_TABLES * 2u + 1u) && panel_busy; pass++) {
        if (!panel_next()) {
            return;
        }
    }
}
