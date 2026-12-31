#ifndef FMV_TARGET_H
#define FMV_TARGET_H

#include "SMSlib.h"
#include "fmv/types.h"
#include "fmv/vdpcopy.h"

typedef u16 fmv_colour;
#define FMV_CRAM_ENTRY_BYTES 2u
#define FMV_COLOUR_BLACK     0x0000u
#define FMV_COLOUR_WHITE     0x0FFFu
#define FMV_COLOUR_RED       0x000Fu
#define FMV_MENU_PANEL  0x0100u
#define FMV_MENU_INK    0x0FFFu
#define FMV_MENU_ACCENT 0x019Fu
#define FMV_MENU_DIM    0x0766u
#define FMV_COLOUR_ASSERT    0x0F00u
#define FMV_KEYS_TEXT "1 plays or restarts, 2 stops, Start pauses, Up sound, Down diagnostics, Left/Right seek"

#define FMV_VISIBLE_TOP 3u
#define FMV_VISIBLE_LEFT 6u
#define FMV_VISIBLE_ROWS 18u
#define FMV_VISIBLE_COLUMNS 20u
#define FMV_MENU_ICON_COLUMN 1u
#define FMV_MENU_MUTE_COLUMN 3u
#define FMV_MENU_ELAPSED_COLUMN 8u
#define FMV_MENU_SLASH_COLUMN 13u
#define FMV_MENU_TOTAL_COLUMN 14u
#define FMV_DIAG_LEFT 0u
#define FMV_DIAG_RIGHT 11u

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
