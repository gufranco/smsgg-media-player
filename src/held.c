#include "fmv/held.h"

void fmv_held_clear(void)
{
    u8 row;

    static_assert(FMV_HELD_ROWS <= 0xFFu, "the mask is indexed by one byte");
    for (row = 0u; row < FMV_HELD_ROWS; row++) {
        FMV_HELD_MASK[row] = 0u;
    }
}
