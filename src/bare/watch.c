#include "fmv/watch.h"

fmv_result fmv_watch(const fmv_movie *movie, fmv_options *options)
{
    return fmv_play_bare(movie, options);
}
