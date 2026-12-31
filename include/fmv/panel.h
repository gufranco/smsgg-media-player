#ifndef FMV_PANEL_H
#define FMV_PANEL_H

#include "fmv_target.h"
#include "fmv/types.h"

#define FMV_PANEL_MENU_ROWS  5u
#define FMV_PANEL_DIAG_ROWS  9u
#define FMV_PANEL_ROWS       (FMV_PANEL_MENU_ROWS + FMV_PANEL_DIAG_ROWS)
#define FMV_PANEL_FIRST_DIAG FMV_PANEL_MENU_ROWS
#define FMV_PANEL_LINES      32u

void fmv_panel_load(void);
void fmv_panel_show(u8 row, bool shown);
void fmv_panel_fill(u8 row, u8 glyph);
void fmv_panel_put(u8 row, u8 column, u8 glyph);
u8 fmv_panel_text(u8 row, u8 column, const char *text);
void fmv_panel_number(u8 row, u8 column, u16 value, u8 digits);
bool fmv_panel_idle(void);
void fmv_panel_work(void);
void fmv_panel_finish(void);

#endif
