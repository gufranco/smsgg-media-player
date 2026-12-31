#ifndef FMV_TRANSPORT_H
#define FMV_TRANSPORT_H

#include "fmv/types.h"

#define FMV_TRANSPORT_MENU_FIELDS   180u
#define FMV_TRANSPORT_TRAVEL_FIELDS 30u

#define FMV_ACT_PAUSE 0x0001u
#define FMV_ACT_PLAY  0x0002u
#define FMV_ACT_STOP  0x0004u
#define FMV_ACT_BACK  0x0008u
#define FMV_ACT_AHEAD 0x0010u
#define FMV_ACT_SOUND 0x0020u
#define FMV_ACT_DIAG  0x0040u
#define FMV_ACT_SHOW  0x0080u
#define FMV_ACT_HIDE  0x0100u

typedef struct {
    u16 pressed;
    u16 held;
    u8 pause;
    u8 menu_fields;
    u8 travel_fields;
} fmv_transport;

void fmv_transport_begin(fmv_transport *transport);
void fmv_transport_read(fmv_transport *transport);
u16 fmv_transport_step(fmv_transport *transport);
bool fmv_transport_wakes(const fmv_transport *transport);

#endif
