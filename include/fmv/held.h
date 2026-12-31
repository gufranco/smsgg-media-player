#ifndef FMV_HELD_H
#define FMV_HELD_H

#include "fmv/types.h"

#define FMV_HELD_FILM ((u8 *)0xD000u)
#define FMV_HELD_MASK ((u8 *)0xD600u)
#define FMV_HELD_ROWS 64u

void fmv_held_clear(void);

#endif
