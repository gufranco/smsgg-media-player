#include "fmv/transport.h"

#include "SMSlib.h"
#include "fmv/assert.h"
#include "fmv/pause.h"

#define TRANSPORT_PLAY_KEYS   PORT_A_KEY_1
#define TRANSPORT_STOP_KEYS   PORT_A_KEY_2
#define TRANSPORT_BACK_KEYS   PORT_A_KEY_LEFT
#define TRANSPORT_AHEAD_KEYS  PORT_A_KEY_RIGHT
#define TRANSPORT_SOUND_KEYS  PORT_A_KEY_UP
#define TRANSPORT_DIAG_KEYS   PORT_A_KEY_DOWN
#define TRANSPORT_TRAVEL_KEYS (TRANSPORT_BACK_KEYS | TRANSPORT_AHEAD_KEYS)
#define TRANSPORT_WAKE_KEYS   (TRANSPORT_PLAY_KEYS | TRANSPORT_STOP_KEYS)
#define TRANSPORT_BINDINGS    6u

typedef struct {
    u16 keys;
    u16 action;
} transport_binding;

static const transport_binding transport_bindings[TRANSPORT_BINDINGS] = {
    {TRANSPORT_PLAY_KEYS, FMV_ACT_PLAY},   {TRANSPORT_STOP_KEYS, FMV_ACT_STOP},
    {TRANSPORT_BACK_KEYS, FMV_ACT_BACK},   {TRANSPORT_AHEAD_KEYS, FMV_ACT_AHEAD},
    {TRANSPORT_SOUND_KEYS, FMV_ACT_SOUND}, {TRANSPORT_DIAG_KEYS, FMV_ACT_DIAG},
};

static u16 transport_actions(u16 keys)
{
    u16 actions = 0u;
    u8 index;

    static_assert(sizeof transport_bindings / sizeof transport_bindings[0] == TRANSPORT_BINDINGS,
                  "every binding is written out");
    for (index = 0u; index < TRANSPORT_BINDINGS; index++) {
        if ((keys & transport_bindings[index].keys) != 0u) {
            actions |= transport_bindings[index].action;
        }
    }
    return actions;
}

static u16 transport_travel(fmv_transport *transport)
{
    const u16 keys = (u16)(transport->held & TRANSPORT_TRAVEL_KEYS);

    if (keys == 0u || (transport->pressed & TRANSPORT_TRAVEL_KEYS) != 0u) {
        transport->travel_fields = 0u;
        return 0u;
    }
    transport->travel_fields++;
    if (transport->travel_fields < FMV_TRANSPORT_TRAVEL_FIELDS) {
        return 0u;
    }
    transport->travel_fields = 0u;
    return transport_actions(keys);
}

static u16 transport_menu(fmv_transport *transport, bool touched)
{
    if (touched) {
        transport->menu_fields = FMV_TRANSPORT_MENU_FIELDS;
        return FMV_ACT_SHOW;
    }
    if (transport->menu_fields == 0u) {
        return 0u;
    }
    transport->menu_fields--;
    return transport->menu_fields == 0u ? FMV_ACT_HIDE : 0u;
}

void fmv_transport_begin(fmv_transport *transport)
{
    transport->menu_fields = FMV_TRANSPORT_MENU_FIELDS;
    transport->travel_fields = 0u;
}

void fmv_transport_read(fmv_transport *transport)
{
    transport->pressed = (u16)SMS_getKeysPressed();
    transport->held = (u16)SMS_getKeysStatus();
    transport->pause = (u8)fmv_pause_requested(transport->pressed);
    if (transport->pause != 0u) {
        fmv_pause_clear();
    }
}

u16 fmv_transport_step(fmv_transport *transport)
{
    u16 actions;

    FMV_ASSERT(transport->menu_fields <= FMV_TRANSPORT_MENU_FIELDS);
    FMV_ASSERT(transport->travel_fields < FMV_TRANSPORT_TRAVEL_FIELDS);

    actions = transport_actions(transport->pressed);
    if (transport->pause != 0u) {
        actions |= FMV_ACT_PAUSE;
    }
    actions |= transport_travel(transport);
    return (u16)(actions | transport_menu(transport, actions != 0u));
}

bool fmv_transport_wakes(const fmv_transport *transport)
{
    return transport->pause != 0u || (transport->pressed & TRANSPORT_WAKE_KEYS) != 0u;
}
