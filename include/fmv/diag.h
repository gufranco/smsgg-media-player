#ifndef FMV_DIAG_H
#define FMV_DIAG_H

#include "fmv/fmv.h"
#include "fmv/types.h"

#define FMV_DIAG_LIVE 8u

void fmv_diag_compose(const fmv_movie *movie);
void fmv_diag_show(bool shown);
void fmv_diag_spare(u8 lines);
void fmv_diag_refresh(u8 field);

#endif
