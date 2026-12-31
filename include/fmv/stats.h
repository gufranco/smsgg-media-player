#ifndef FMV_STATS_H
#define FMV_STATS_H

#include "fmv/types.h"

u8 fmv_audio(void);
u8 fmv_bank(void);
u8 fmv_point(void);
u16 fmv_frame(void);
u16 fmv_defers(void);
u16 fmv_last_fields(void);
u16 fmv_peak_fields(void);

#endif
