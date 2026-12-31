#include "fmv/watch.h"

#include "SMSlib.h"
#include "fmv/menu.h"
#include "fmv/pause.h"
#include "fmv/transport.h"

static const fmv_movie *watched;
static fmv_transport transport;
static fmv_options choices;
static bool paused;
static bool diagnosed;
static bool with_menu;

static void redraw(void)
{
    if (with_menu) {
        fmv_menu_paused(paused);
        fmv_menu_load(watched);
    }
}

static void rewind(void)
{
    paused = false;
    fmv_open(watched, &choices);
    fmv_start();
    redraw();
}

static void hold(void)
{
    paused = !paused;
    if (paused) {
        fmv_pause();
    } else {
        fmv_resume();
    }
    if (with_menu) {
        fmv_menu_paused(paused);
    }
}

static void jump(s8 direction)
{
    if (fmv_seek(direction)) {
        paused = false;
        redraw();
    }
}

static void toggle_sound(void)
{
    choices.audio ^= 1u;
    fmv_set_audio(choices.audio);
    if (with_menu) {
        fmv_menu_sound();
    }
}

static void toggle_diagnostics(void)
{
    if (with_menu) {
        diagnosed = !diagnosed;
        fmv_menu_diagnose(diagnosed);
    }
}

static void travel(u16 actions)
{
    if ((actions & FMV_ACT_BACK) != 0u) {
        jump(FMV_SEEK_BACK);
    } else if ((actions & FMV_ACT_AHEAD) != 0u) {
        jump(FMV_SEEK_AHEAD);
    }
}

static void play_or_pause(u16 actions)
{
    if ((actions & FMV_ACT_PAUSE) != 0u) {
        hold();
    } else if ((actions & FMV_ACT_PLAY) == 0u) {
        return;
    } else if (paused) {
        hold();
    } else {
        rewind();
    }
}

static void place_menu(u16 actions)
{
    if (!with_menu) {
        return;
    }
    if ((actions & FMV_ACT_SHOW) != 0u) {
        fmv_menu_show(true);
    }
    if ((actions & FMV_ACT_HIDE) != 0u) {
        fmv_menu_show(false);
    }
}

static void obey(u16 actions)
{
    play_or_pause(actions);
    travel(actions);
    if ((actions & FMV_ACT_SOUND) != 0u) {
        toggle_sound();
    }
    if ((actions & FMV_ACT_DIAG) != 0u) {
        toggle_diagnostics();
    }
    place_menu(actions);
}

static void draw(void)
{
    if (fmv_menu_idle()) {
        return;
    }
    if (paused) {
        fmv_menu_finish();
    } else {
        fmv_menu_work();
    }
}

static void advance(void)
{
    if (paused) {
        SMS_waitForVBlank();
        return;
    }
    fmv_tick();
}

static void run_menu(void)
{
    if (!paused) {
        fmv_menu_tick();
    }
    draw();
}

static void begin(const fmv_movie *movie, const fmv_options *options)
{
    watched = movie;
    with_menu = movie->menu != 0u;
    choices = *options;
    fmv_pause_clear();
    fmv_transport_begin(&transport);
    rewind();
    if (with_menu) {
        fmv_menu_show(true);
    }
}

static u16 count_down(void)
{
    transport.travel_fields = 0u;
    if (transport.menu_fields == 0u) {
        return 0u;
    }
    transport.menu_fields--;
    return transport.menu_fields == 0u ? FMV_ACT_HIDE : 0u;
}

static u16 listen(void)
{
    if (SMS_getKeysStatus() == 0u && !fmv_pause_requested(0u)) {
        return count_down();
    }
    fmv_transport_read(&transport);
    return fmv_transport_step(&transport);
}

static fmv_result watch_once(void)
{
    while (!fmv_ended()) {
        u16 actions;

        advance();
        if (fmv_faulted()) {
            return FMV_CORRUPT;
        }
        actions = listen();
        if ((actions & FMV_ACT_STOP) != 0u) {
            return FMV_SKIPPED;
        }
        if (actions != 0u) {
            obey(actions);
        }
        if (with_menu) {
            run_menu();
        }
    }
    return FMV_FINISHED;
}

fmv_result fmv_watch(const fmv_movie *movie, fmv_options *options)
{
    fmv_result result;

    begin(movie, options);
    result = watch_once();
    while (result == FMV_FINISHED && choices.loop != 0u) {
        rewind();
        result = watch_once();
    }
    options->audio = choices.audio;
    fmv_close();
    return result;
}

void fmv_watch_wake(void)
{
    fmv_pause_clear();
    do {
        SMS_waitForVBlank();
        fmv_transport_read(&transport);
    } while (!fmv_transport_wakes(&transport));
}
