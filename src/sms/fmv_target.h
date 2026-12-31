#ifndef FMV_TARGET_H
#define FMV_TARGET_H

#include "SMSlib.h"
#include "fmv/types.h"
#include "fmv/vdpcopy.h"

typedef u8 fmv_colour;
#define FMV_CRAM_ENTRY_BYTES 1u
#define FMV_COLOUR_BLACK     0x00u
#define FMV_COLOUR_WHITE     0x3Fu
#define FMV_COLOUR_RED       0x03u
#define FMV_MENU_PANEL  0x00u
#define FMV_MENU_INK    0x3Fu
#define FMV_MENU_ACCENT 0x0Bu
#define FMV_MENU_DIM    0x15u
#define FMV_COLOUR_ASSERT    0x30u
#define FMV_KEYS_TEXT "1 plays or restarts, 2 stops, Pause pauses, Up sound, Down diagnostics, Left/Right seek"

#define FMV_VISIBLE_TOP 0u
#define FMV_VISIBLE_LEFT 0u
#define FMV_VISIBLE_ROWS 24u
#define FMV_VISIBLE_COLUMNS 32u
#define FMV_MENU_ICON_COLUMN 2u
#define FMV_MENU_MUTE_COLUMN 7u
#define FMV_MENU_ELAPSED_COLUMN 17u
#define FMV_MENU_SLASH_COLUMN 23u
#define FMV_MENU_TOTAL_COLUMN 25u
#define FMV_DIAG_LEFT 1u
#define FMV_DIAG_RIGHT 16u

#define FMV_SPRITE_PALETTE   16u

static inline void fmv_set_colour(u8 entry, fmv_colour colour)
{
    fmv_vdp_write((u16)((u16)entry * FMV_CRAM_ENTRY_BYTES), FMV_VDP_CRAM_WRITE,
                  (const u8 *)&colour, (u8)FMV_CRAM_ENTRY_BYTES);
}

static inline void fmv_set_bg_colour(u8 entry, fmv_colour colour)
{
    fmv_set_colour(entry, colour);
}

static inline void fmv_set_sprite_colour(u8 entry, fmv_colour colour)
{
    fmv_set_colour((u8)(entry + FMV_SPRITE_PALETTE), colour);
}

#endif
