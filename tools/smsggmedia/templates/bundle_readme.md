# A film for your {console} game

This folder plays one baked film inside your own devkitSMS project. It was written against the film it carries: {seconds} seconds, {frames} frames over {fields} fields, {banks} banks of 16 KB, a picture of {columns} by {rows} cells, {keys} seek points, sound {sound}. Library version {version}.

## What is here

| Path | What it holds |
|---|---|
| `src/` | The replay and the player library, as source |
| `include/fmv/` | The library's headers |
| `movie/movie.h` | The film's figures: banks, frames, fields, seek points |
| `movie/assets/movie.bin` | The baked film, split into banks by `assets2banks` |
| `fmv.mk` | A make fragment that builds the library and the film's banks |
| `target.mk` | The console the film was baked for, which picks the replay's settings and `{library}` |

## Build it

Copy this folder into your project, for example as `fmv/`, and include the fragment from your Makefile inside the devkitSMS toolchain image:

```make
FMV_FIRST_BANK := 2
include fmv/fmv.mk

game.ihx: main.rel $(FMV_OBJECTS) $(FMV_ASSET_HDR)
	sdcc -mz80 --sdcccall 1 --no-std-crt0 --data-loc 0xC000 $(FMV_BANK_FLAGS) -o $@ \
	    $(CRT0)/crt0_sms.rel main.rel $(FMV_OBJECTS) $(FMV_BANK_RELS) $(SMSLIB)/$(FMV_SMSLIB_LIB)
```

`FMV_FIRST_BANK` is the first 16 KB bank the film may take. Put it after your own code and data; this bundle was baked to start at bank {base_bank}.

The library's objects go to `build/fmv`, or to the folder in `FMV_BUILD`. Two switches go before the include:

| Switch | What it does |
|---|---|
| `FMV_AUDIO` | `yes` by default. `no` leaves the sound writes out, so the film never touches the PSG and your own music can go on |
| `FMV_MENU` | `no` by default. `yes` builds the menu and its controls in, for a film baked with `--menu`. This film was baked {menu} it |

## Play it

```c
#include "fmv/fmv.h"
#include "movie.h"

static void play_intro(void)
{{
    const fmv_options options = fmv_defaults();

    (void)fmv_play(&movie, &options);
    redraw_my_game();
}}
```

`fmv_play` plays the film and gives the console back with the screen black and the sound off, whichever way it ended:

| Result | Meaning |
|---|---|
| `FMV_FINISHED` | The film reached its last frame |
| `FMV_SKIPPED` | The viewer cut it short |
| `FMV_CORRUPT` | The film's data is damaged, and nothing more was drawn |

`fmv_defaults` fills the options in. Change what you need:

| Option | Default | What it does |
|---|---|---|
| `skip_pad` | 1, 2 and Pause | The buttons that end the film, joined from `FMV_PAD_1`, `FMV_PAD_LEFT` and the rest. 0 lets nobody skip it. A button already held when the film starts does not count |
| `audio` | 1 | 0 plays the film without its sound |
| `loop` | 0 | 1 starts the film again at its end |
| `menu` | 0 | 1 hands the viewer the menu and its controls, in a build with `FMV_MENU := yes`. `skip_pad` is not read then, and button 2 ends the film |

With the menu on:

| What it does | Button |
|---|---|
| Pause and play | Pause on the Master System, Start on the Game Gear |
| Play at normal speed. Pressed while the film already does, play from the beginning | 1 |
| Jump to the seek point before or after | Left, Right |
| Travel fast, back and forward | Hold Left, Right |
| Sound on and off | Up |
| The diagnostics overlay | Down |
| Leave the film | 2 |

## Drive it yourself

`fmv_play` is a loop over these calls, and your own loop can make them instead:

| Call | What it does |
|---|---|
| `fmv_open(movie, options)` | Clears the screen, silences the PSG and gets the film ready |
| `fmv_start()` | Goes to the first frame |
| `fmv_tick()` | Plays one field: the sound left in it, the wait for the vertical blank, then the next piece of picture. It takes the place of `SMS_waitForVBlank` |
| `fmv_pause()` | Silences the film. Stop calling `fmv_tick`, and the picture stays |
| `fmv_resume()` | Call it before the first `fmv_tick` after a pause |
| `fmv_seek(direction)` | Jumps to the seek point before, `FMV_SEEK_BACK`, or after, `FMV_SEEK_AHEAD`. False when there is none |
| `fmv_set_audio(on)` | Turns the sound on or off, at once |
| `fmv_close()` | Clears the screen and silences the PSG |
| `fmv_ended()` | True once the last frame has had its time on screen |
| `fmv_faulted()` | True once the film's data proved damaged |
| `fmv_position()` | The field the film is at, out of `movie.fields` |

Keep the work between two `fmv_tick` calls short. The film leaves about 850 CPU cycles there, its own calls included. Longer work skips samples of sound and never slows the picture.

## What the film takes over

- All of VRAM: patterns from `0x0000` to `0x2FFF`, name tables at `0x3000` and `0x3800`, the sprite table at `0x3F00`. Reload your own graphics when the film ends.
- The mapper's slot 2 window at `0x8000` while it plays, and its banks from `FMV_FIRST_BANK` onwards.
- The PSG's three tone channels, held steady and used as one speaker level. A tone your game wrote stays off until you write its period again. A build with `FMV_AUDIO := no` leaves them alone.
- Work RAM from `0xD000` to `0xDDFF`, only for a film baked with `--menu`. Keep your own data below it.
- Every cycle of each field: run no other VDP writes and no line interrupts while it plays.

## Version

The film and the library in this folder were written together, by version {version}. Building one against another version of the other stops with an error that says so. When it does, bake the film again or copy the whole folder again.

Nothing in this folder has run on hardware unless the player's own repository says so.
