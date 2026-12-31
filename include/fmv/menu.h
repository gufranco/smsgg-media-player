#ifndef FMV_MENU_H
#define FMV_MENU_H

#include "fmv/fmv.h"
#include "fmv/types.h"

#define FMV_MENU_LINES 40u

void fmv_menu_load(const fmv_movie *movie);
void fmv_menu_show(bool shown);
void fmv_menu_diagnose(bool shown);
void fmv_menu_paused(bool paused);
void fmv_menu_sound(void);
void fmv_menu_tick(void);
bool fmv_menu_idle(void);
void fmv_menu_work(void);
void fmv_menu_finish(void);

#endif
