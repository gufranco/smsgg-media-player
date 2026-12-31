#ifndef FMV_WATCH_H
#define FMV_WATCH_H

#include "fmv/fmv.h"
#include "fmv/types.h"

fmv_result fmv_play_bare(const fmv_movie *movie, const fmv_options *options);
fmv_result fmv_watch(const fmv_movie *movie, fmv_options *options);
void fmv_watch_wake(void);

#endif
