<div align="center">

# SMS/GG Media Player

<strong>Full-screen video on a stock Sega Master System or Game Gear,<br>
each in its own mode, its tiles paged through VRAM while the film plays.</strong>

English | [日本語](README.ja.md) | [简体中文](README.zh-Hans.md) | [繁體中文 (香港)](README.zh-HK.md)

[![ci](https://img.shields.io/github/actions/workflow/status/gufranco/smsgg-media-player/ci.yml?branch=main&style=flat-square&label=ci)](https://github.com/gufranco/smsgg-media-player/actions/workflows/ci.yml)
[![release](https://img.shields.io/github/v/release/gufranco/smsgg-media-player?style=flat-square&label=release)](https://github.com/gufranco/smsgg-media-player/releases/latest)
[![coverage](https://img.shields.io/badge/coverage-100%25-brightgreen?style=flat-square)](https://github.com/gufranco/smsgg-media-player/actions/workflows/ci.yml)
[![license](https://img.shields.io/github/license/gufranco/smsgg-media-player?style=flat-square&label=license)](LICENSE)

</div>

<p align="center">
  <a href="#quick-start"><strong>Quick start</strong></a> |
  <a href="#how-it-works"><strong>How it works</strong></a> |
  <a href="#quality"><strong>Quality</strong></a> |
  <a href="#verification"><strong>Verification</strong></a> |
  <a href="#the-family"><strong>The family</strong></a>
</p>

<div align="center">

<img src="readme/demo.gif" alt="Six seconds of the Sintel trailer playing from the built Master System cartridge, drawn from the cartridge's stream" width="640">

<sub>Six seconds of the Sintel trailer from the built Master System cartridge at the console's own 256x192. The same film opens the Neo Geo player's README. Sintel is by the Blender Foundation, CC BY 3.0.</sub>

<img src="readme/demo-gg.gif" alt="Six seconds of the Sintel trailer playing from the built Game Gear cartridge, drawn from the cartridge's stream" width="400">

<sub>The same six seconds from the Game Gear cartridge, <code>--target gg</code>, at the panel's 160x144 and the same scale, with palettes from 4096 colours. Both demos come from <code>tools/scripts/make_demos.py</code>: the same window baked with the same settings, one GIF frame per slot of the film, 71 at 12 fps in each, so frame <i>n</i> shows the same moment on both. The sound takes its share of every field, so the Game Gear holds a picture for a second slot twice in the six seconds. Each is drawn by the replay oracle from its cartridge's stream, and a headless mednafen capture of the cartridge matches it pixel for pixel: the menu is off by default, so the player draws nothing over the film.</sub>

</div>

```bash
uv --project tools run python -m smsggmedia.cartridge ~/Movies/my-film.mkv --duration 5
# build/my-film.sms
uv --project tools run python -m smsggmedia.cartridge ~/Movies/my-film.mkv --duration 5 --target gg
# build/my-film.gg
```

---

## What it is

A baker that turns any video file into a Master System or a Game Gear
cartridge, and a Z80 player that shows it full screen on a stock console. Each
console gets its own cartridge, built for its own screen, colours and sound. The baker runs on the
host; the player and every ROM build run in a pinned Docker image.

### The problem

The Master System and the Game Gear share one VDP, with no video hardware
beyond its tile display. It draws 8x8 patterns from 16 KB of VRAM, which holds
512 of them, and a film needs thousands. The Z80 runs at 3.58 MHz, and the VDP takes a byte no faster than
one every 29 T-states while the picture is being drawn. There is no time to
decode anything on the console, and barely time to move the data.

### The solution

Nothing decodes on the console. The baker turns the film into a stream of
pattern uploads and name table writes, ordered so each field's share fits the
time the VDP allows. The player copies one chunk a field and switches the
picture whole at the vertical blank, so a frame never shows half drawn.

### Where it stands

The whole path runs: preprocessing, the encoder, bank packing, the Z80 player
and the controls.

| Piece | State |
|---|---|
| Encoder and working-set policy | Working, with a replay oracle that agrees with it to five decimals |
| Picture | 256x192, the whole raster. A source of another shape is cropped to fill it |
| Z80 replay loop | Working. Pattern and name runs at 30 cycles a byte against Sega's documented floor of 29; the palette and name table flip at 16 inside a V counter guard in the vertical blank. Held by a build gate and by running the built replay on a Z80 |
| Sound | The film's own sound as 7.8 kHz samples through the volumes of the PSG's three tone channels. `--silent` leaves it out. Not yet run on a console |
| Subtitles | A SubRip `.srt` named with `--subtitles`, or one beside the source under the same name, burned into the bottom of the picture in the family's 8x8 font, white letters with a black edge, at most two lines of 32 columns, 20 on a Game Gear. A longer one is shown in parts, never cut |
| Controls | The transport in [Running it](#running-it): play, pause, jump, travel, mute, stop and start over, with or without the menu. `--menu`, off by default because it keeps 4 of the film's 32 colours, adds the menu, which shows for three seconds after any press, and the diagnostics. A corrupt stream stops on a red screen |
| Field rate | 59.92 fields a second by default, which every Game Gear also runs at. `--region pal` bakes for a 50 Hz Master System, 49.70 fields a second of 313 lines, so the film keeps its speed there. A cartridge baked for the other rate plays at the wrong speed. PAL has run only in this repository's simulated console |
| Game Gear | `--target gg` builds a native Game Gear cartridge: the 160x144 panel as 20 by 18 cells, palettes fitted from 4096 colours, and Start to pause. It plays in mednafen's Game Gear mode, and its capture matches the replay oracle pixel for pixel. It has not run on a Game Gear in its own mode yet |
| Regression set | Six clips of different kinds baked on every test run, once for the Master System and once for the Game Gear |
| Hardware run | Done on 2026-10-17 on a Master System and a Game Gear, with no defect seen. The sampled sound, the menu, the controls and PAL came later and have not run on a console |

## What every player does

Both players are built to the same feature list, set in [FAMILY.md](FAMILY.md),
and this table is the same in both READMEs. "Planned" is work not done yet. A
feature a console cannot carry says "Not possible" with the hardware reason.

| Feature | Neo Geo | Master System | Game Gear |
|---|---|---|---|
| One command from a video file to a cartridge | Yes | Yes | Yes, `--target gg` |
| The picture fills the screen, scaled to cover and cropped | Yes | Yes | Yes, the 160 by 144 panel |
| Black bars baked into a source are found and cropped | Yes | Yes | Yes |
| Picture and sound step down from the best until the film fits | Yes. `--quality search` bakes down a 35-rung ladder, and sound takes the highest rate that still fits | Yes. A bake that overruns the cartridge halves the sound's sample rate, then steps the frame rate down through the same search, and leaves sound out last | Yes, the same search as the Master System |
| The largest standard cartridge, no added hardware | Yes, 128 MiB of character ROM | Yes, 1 MB, the most any Sega mapper revision decodes | Yes, 1 MB, the same mapper |
| Dithering | Yes, `--dither`, on by default | Yes, `--dither`, on by default | Yes, `--dither`, on by default |
| Palettes refit as the film changes | Yes, per scene | Yes, per frame, kept while they still fit | Yes, per frame, from 4096 colours |
| Sound with no added hardware | Yes, ADPCM-B on the YM2610 | Yes, 7.8 kHz samples through the PSG's three tone volumes | Yes, 7.8 kHz samples through the PSG's three tone volumes, in mono |
| A silent build that gives sound's room to the picture | Yes, `--silent`. Sound has its own ROM, so leaving it out frees no picture room | Yes, `--silent` | Yes, `--silent` |
| Subtitles from a SubRip file | Yes, white letters with a black edge. A subtitle too long for two lines is shown in parts, never cut | Yes, the same letters burned into the picture, so they cannot be switched off. A subtitle too long for two lines is shown in parts, never cut | Yes, the same letters burned into the picture, so they cannot be switched off. A subtitle too long for two lines is shown in parts, never cut |
| Play and pause | Yes, A. Every other button works while paused, and a jump plays on | Yes, Pause on the console. Every other button works while paused, and a jump plays on | Yes, Start. Every other button works while paused, and a jump plays on |
| Fast forward and rewind | Yes, forward at 2x, 5x and 10x | Hold Left or Right to travel from seek point to seek point. Showing every frame faster is not possible: moving one frame already takes up to 54,000 of a field's 59,736 T-states, so the replay cannot move two | Hold Left or Right to travel from seek point to seek point. Showing every frame faster is not possible, for the Master System's reason |
| Seek | Yes, C and D jump between points 10 seconds apart, `--seek-every` to change | Yes, Left and Right jump between points 10 seconds apart, `--seek-every` to change | Yes, Left and Right jump between points 10 seconds apart, `--seek-every` to change |
| A position bar with elapsed and total time | Yes, for three seconds after any press, paused or not | Yes, with `--menu`, for three seconds after any press, paused or not. Off by default: it keeps 4 of the film's 32 colours | Yes, with `--menu`, for three seconds after any press, paused or not. Off by default: it keeps 4 of the film's 32 colours |
| Restart and stop | Yes. B while the film plays starts it again, and Start stops it | Yes. 1 while the film plays starts it again, and 2 stops it | Yes. 1 while the film plays starts it again, and 2 stops it |
| Sound on and off | Yes | Yes, Up | Yes, Up |
| The film loops at the end | Yes | Yes | Yes |
| A diagnostics overlay | Yes, Select | Yes, Down, with `--menu` | Yes, Down, with `--menu` |
| A fault screen for a corrupt stream | Yes | Yes | Yes |
| A film inside your own game | Yes, `--bundle` emits a drop-in library with the film's subtitles and, as an option, the menu. `examples/cutscene` builds a game from it | Yes, `--bundle` emits a drop-in library with the film's subtitles and, as an option, the menu. `examples/cutscene` builds a game from it | Yes, `--bundle` with `--target gg` emits a Game Gear library with the same parts |
| A preview of what the console will draw | Yes, a video with the sound as the console plays it, or four frames beside their source | Yes, a video with the sound as the console plays it, or four frames beside their source | Yes, a video with the sound as the console plays it, or four frames beside their source |
| An estimate before baking, and a search for the window that fits best | Yes, `neogeomedia.plan` and `neogeomedia.scout` | Yes, `smsggmedia.plan` and `smsggmedia.scout` | Yes, `smsggmedia.plan` and `smsggmedia.scout` |
| A write-timing gate on every build | Yes | Yes | Yes |
| A regression set of films baked on every test run | Yes, six films | Yes, six films | Yes, the same six films baked into the Game Gear window |
| Run on the original hardware | Yes, AES and MVS | Yes, a Master System and a Game Gear | Planned: the Master System cartridge has run on a Game Gear, the native one has not yet |

## How it works

### The constraint that shapes everything

This player and the Neo Geo's [`neogeo-media-player`](https://github.com/gufranco/neogeo-media-player) are members of one
family, and the two machines differ in the one dimension the design leans on.

The Neo Geo holds **1,048,576 tiles resident in character ROM**, so its player
writes tile numbers into sprite control blocks and does nothing else at runtime.
A tile number is the decoded form, so there is no decompression step.

The Master System and the Game Gear address **512 patterns in 16 KB of VRAM**, and 512 patterns
at 32 bytes each is exactly all of VRAM before the name table is placed. The
dictionary cannot be resident. It has to be paged in from ROM while the film
plays.

Three consequences follow, and they are the whole design.

| | Neo Geo | Master System and Game Gear |
|---|---|---|
| Binding constraint | Character ROM | Cartridge bytes |
| Per-frame work | Write tile numbers | Upload patterns, then write name table entries |
| New component | none | A working-set policy deciding what to evict |

The picture switches whole. There are two name tables: a frame's patterns go
into slots the table on screen does not use, its entries go into the other
table, and its last run writes the palettes and flips register 2 to that
table at the top of one vertical blank. Nothing on screen changes while a
frame arrives, and a cut shows no mixture of the old and new picture. The
second table costs 64 of the pattern slots, leaving 383 for the film. A cell
never keeps a tile from an earlier frame: when a frame needs more tiles than
the displayed one leaves free, cells that look alike share a tile drawn for
all of them, so a busy frame loses detail rather than showing stale patches.

### The picture is the whole screen

All 256 by 192 pixels, with nothing framing it. A source of another shape is
scaled until it covers the raster and then cropped to it. The crop follows the
shape a television shows, where a Master System pixel is 8/7 as wide as it is
tall, and it honours a source whose own pixels are not square, so a 16:9 film loses about a seventh of its width and every pixel the
console draws carries film. The Game Gear's pixels are taken as square.

Bars are not free here. They would be encoded, take pattern slots, and be
transferred every field, so letterboxing a 16:9 source spends a seventh of the
working set and a seventh of the per-field budget delivering black.

`--rows` and `--columns` still build a smaller picture, which is what the
library half needs. The picture is centred, and the rows and columns it leaves
over are held black by the player.

### Sound

Sound is the film's own recording, played as samples on the PSG. The chip has
no sample channel, so each of its three tone channels is set to a period of
one, which holds its output steady, and its volume register becomes the
output level. Three voices together reach far more levels than one: in a
model of the chip they came out about 7 dB cleaner. The baker limits the
soundtrack to 3.5 kHz and searches for the sequence
of volume writes whose sum follows it most closely.

The replay writes one sample about every two raster lines, 7.8 kHz, between
blocks of picture, and keeps playing on the same beat after the picture is
done. The baker knows the T-state each write lands on and aims the samples at
those moments. Every write to the VDP still keeps its floor. The player never
enables the line interrupt. A sample costs a byte, so sound takes about 7.7
KB of ROM a second and some of each field.

A film that overruns the cartridge first halves the sample rate, before the
picture loses a frame; `--silent` leaves sound out and gives its room and time
back to the picture. The bake report names the rate. The menu costs about 2%
of the samples while it is up, on both consoles of the simulated player. A Game
Gear plays the same samples in mono on both sides of the headphones.

`--condition`, on by default, evens out the film's loudness first, because a
quiet film would use only a few of the chip's 16 volume steps and lose its
detail between them.

This sound has not run on a console yet. To hear a bake before it does,
`uv --project tools run python tools/scripts/render_psg.py build/film/sms/assets/movie.bin --out film.wav`
plays the stream's samples through a model of the SN76489, at the moments the
replay writes them. It is a model, so the console's own speaker stays the
verdict.

At boot, and whenever a film pauses, stops or ends, the player writes full
attenuation to all four channels. A console powers up with its tone channels
audible, so leaving the chip alone would hum.

### Prior art

Four video efforts exist for this console. Three encode a 1-bit silhouette
animation, where large flat regions and a two-colour palette make tile
deduplication far more effective than colour film will ever allow, so their
numbers are not a target.

The one colour player, [gligli's Bad Apple
3D](https://www.smspower.org/Homebrew/BadApple3DFullLength-SMS), is the honest
benchmark: 256x192 at 12.5 fps, 2,724 frames, three minutes and thirty-eight
seconds filling a 4 MB ROM, with 10.3 kHz sampled audio underneath. It draws
28 distinct colours, which is inside the 32 the hardware shows at once, so it
sets no precedent for exceeding them.

Its encoder source has not been located. GliGli's [tiler](https://github.com/gligli/tiler)
repository is a later and different project, a general video codec named
TileMotion whose palettes are RGBA8888 and whose reference decoder is HTML5
Canvas, with no Z80 or Master System target in it.

One technique from that work carries into this design. Writing VRAM during
active display as well as blanking roughly doubles the budget, with the encoder
computing the switch point offline so the player never branches on the raster.

## Hardware ceilings

Every figure here carries its source in [AGENTS.md](AGENTS.md).

| Resource | Ceiling | Consequence |
|---|---|---|
| VRAM | 16 KB, 512 patterns of 32 bytes | The dictionary cannot be resident. Patterns are paged in while the film plays, and the second name table leaves 383 slots for the film |
| VDP data port, active display | 29 T-states between writes | Pattern and name runs go out at 30 T-states a byte |
| VDP data port, blanking | 16 T-states between writes | Only the guarded closing run, palettes and the name table flip, uses it |
| Colours | 64, in two palettes of 16 | A cell of 8x8 pixels draws from one palette, so a cell has 16 colours. With `--menu` the second palette keeps its last 4, and the film has 28 |
| Colours, Game Gear | 4096, in two palettes of 16, two bytes an entry | The closing run carries 64 palette bytes instead of 32, inside the same guarded vertical-blank copy |
| Screen, Game Gear | 160x144, the centre of the 256x192 raster | The film is 20 by 18 cells, so a field moves fewer cells |
| PSG samples | One volume write about every two lines, at least 34 T-states from the last | Kinds `0x09` to `0x0D` carry them between blocks of picture and after it |
| Field rate, NTSC | 59.9227 Hz, 228 T-states a line, 262 lines | One chunk of the stream a field |
| Field rate, PAL | 49.7014 Hz, 228 T-states a line, 313 lines | `--region pal` gives each field a fifth more room, and fewer fields a second |
| Cartridge | 64 banks of 16 KB through the Sega mapper, two of them code | The baker's ceiling today is 62 banks of film |
| Work RAM | 8 KB at `$C000`, mirrored at `$E000` | The mapper registers live in the mirror. A `--menu` film uses `$D000` to `$DDFF` for the picture behind the menu |

## Quick start

### Prerequisites

| Tool | Version | Install |
|:-----|:--------|:--------|
| Docker | any recent | [docs.docker.com](https://docs.docker.com/get-docker/) |
| uv | latest | [docs.astral.sh/uv](https://docs.astral.sh/uv/) |
| Python | 3.14, fetched by uv from [`.python-version`](.python-version) | |
| ffmpeg and ffprobe | any recent | [ffmpeg.org](https://ffmpeg.org) |
| mednafen | any recent | Only to run the cartridge on this machine |

### Get the code

The baker shares its decode, colour, film and capture code with the Neo Geo
player through the [fmv-core-python](https://github.com/gufranco/fmv-core-python)
submodule, so clone with submodules. A source archive from the download button
cannot carry a submodule and does not run.

```bash
git clone --recurse-submodules https://github.com/gufranco/smsgg-media-player.git
git submodule update --init   # in a clone made without the flag
```

### Make a cartridge

```bash
uv --project tools run python -m smsggmedia.cartridge ~/Movies/my-film.mkv --start 300 --duration 15
```

That measures the source, settles the frame rate, the denoise and the reuse, bakes the film, builds the ROM, and leaves a `.sms` in `build/`. `--target gg` leaves a `.gg` for the Game Gear instead. Add subtitles with `--subtitles ~/Movies/my-film.srt`, or leave the flag off and a `.srt` sitting beside the source under the same name is picked up on its own.

#### What you get

| Path | What it is |
|:-----|:-----------|
| `build/my-film.sms` or `build/my-film.gg` | The cartridge, named after the film. This is the file a flash cartridge or an emulator loads |
| `build/film/sms/` or `build/film/gg/` | The baked film, one folder for each console, kept so the ROM can be rebuilt without re-baking |

#### Common flags

| Flag | Use |
|:-----|:----|
| `--target gg` | Build for the Game Gear. Default: `sms`, the Master System |
| `--region pal` | Build for a 50 Hz Master System. Default: `ntsc` |
| `--start 90 --duration 15` | Take fifteen seconds starting at 1:30 rather than the whole file. A start past the film's end is refused, and a duration past it bakes to the end and says so |
| `--subtitles PATH` | A SubRip `.srt`. Default: one beside the source under the same name |
| `--seek-every 10` | Seconds between the points Left and Right jump to |
| `--menu` | Draw the menu and the diagnostics. They keep 4 of the film's 32 colours. Default: off |
| `--fps 12` | Pictures a second. Default: `auto`, the fastest rate the film's typical frame can keep |
| `--rows 18 --columns 24` | A smaller picture, in 8-pixel cells, centred on black. Default: the whole screen |
| `--dither 0.5` | Dot strength from 0 to 1. Default: 1, full strength; 0 draws every pixel in its nearest colour |
| `--denoise 1`, `--reuse 0.004` | A denoise strength, and how far a tile may differ from one already in video memory and still reuse it. Default for both: `auto`, measured on the film |
| `--silent` | Leave sound out and give its room and time to the picture |
| `--condition off` | Keep the film's own loudness. Default: `on` |
| `--max-banks 32` | 16 KB banks the film may take. Default: 62, all of them |
| `--output PATH` | The cartridge to write. Default: the film's name, in the build folder |
| `--build-dir DIR` | Put everything somewhere other than `build/` |
| `--bake-only` | Stop before the ROM build |
| `--bundle DIR` | A folder to write a drop-in copy of the player library and this film into. `--base-bank` sets its first bank in your game |
| `--preview out.mp4` | Also render what the console will show, with its sound, enlarged with every pixel kept sharp, in a form every phone and computer plays. A `.mkv` is lossless at the console's size, and a `.png` holds four frames beside their source instead |
| `--report PATH` | Write the bake's figures as JSON |
| `--cache PATH` | A file that remembers the settings measured for each film and window, so baking it again skips the search |

The command ends with a short summary: the window baked, the picture, the settings, the sound, the error, the room used and the files written. It also says when it cropped black bars, deinterlaced, picked up a subtitle file on its own, or split a subtitle too long for two lines into consecutive ones.

It exits 0 when done, 2 for a request it cannot carry out, 3 for a film that does not fit, 4 for a console limit broken, and 5 for a tool that failed.

In the report, `cells_merged` counts the cells that showed a merged tile instead of their own, and `most_merged_frames` names the frames that lost the most, so a poor result can be traced to the frames that caused it. `frames_unshown_at_end` counts the decoded frames at the end of the film that the clock passed before a slot was free for them.

`python -m smsggmedia.plan ~/Movies/my-film.mkv` estimates how much of a film fits at each frame rate and bakes nothing. To pick the part of a long film that suits a cartridge best, `python -m smsggmedia.scout ~/Movies/my-film.mkv --duration 15` samples it and lists the windows that look best and fit. `python tools/scripts/make_demos.py` makes this README's demos from a film.

### Running it

On hardware, copy `build/my-film.sms`, or `build/my-film.gg` for a Game Gear, to a flash cartridge and load it like any other title.

The film starts playing on its own, and plays again when it ends:

| What it does | Master System | Game Gear |
|:-------------|:--------------|:----------|
| Pause and play | Pause on the console | Start |
| Play at normal speed. Pressed while the film already does, play from the beginning | 1 | 1 |
| Jump to the seek point before or after | Left, Right | Left, Right |
| Travel fast, back and forward | Hold Left, Right | Hold Left, Right |
| Sound on and off | Up | Up |
| Subtitles on and off | Burned into the picture | Burned into the picture |
| The diagnostics overlay | Down | Down |
| Stop on a black screen | 2 | 2 |
| Play again after a stop, from the beginning | Pause, 1, 2 | Start, 1, 2 |

Every button works while the film is paused, and a jump or 1 plays on from there. A held direction moves one seek point every half second. Seek points are 10 seconds apart by default, and a jump shows about a quarter of a second of black while the point's picture loads.

With `--menu` the menu shows on any press and steps out of the picture three seconds later, paused or not: a panel across the bottom of the screen with a seek bar, the play or pause sign, MUTE when the sound is off, and the elapsed and total time. Down shows and hides the diagnostics at the top. Without `--menu` the buttons do the same, except Down, and nothing is drawn.

A corrupt stream stops the film on a red screen rather than drawing garbage. Any other plain colour means the player broke one of its own checks.

Under an emulator, run it windowed, never full screen:

```bash
mednafen -video.fs 0 -sound 0 build/my-film.sms
```

### Toolchain

Every ROM build goes through Docker, and there is no host toolchain path. The
[`Dockerfile`](Dockerfile) pins SDCC by package version, devkitSMS by commit
and archive SHA-256, and the base image by digest. The build runs as the
calling user.

```bash
make rom        # build/smsggmedia.sms, from the film in build/film/sms; TARGET=gg for the Game Gear
make analyse    # cppcheck at exhaustive level, must exit 0
make shell      # a shell inside the toolchain image
make clean
```

### A film inside your own game

The player is a library, and the baker emits it as a folder you drop into a devkitSMS project. Everything ships as source.

```bash
uv --project tools run python -m smsggmedia.cartridge my-film.mp4 --duration 5 --bake-only --bundle game/fmv
```

That writes `game/fmv/` holding the library source, the baked film, a `.mk` fragment and a guide written against the film you just baked. Include the fragment from your `Makefile` and call it:

```c
#include "fmv/fmv.h"
#include "movie.h"

const fmv_options options = fmv_defaults();

switch (fmv_play(&movie, &options)) {
case FMV_FINISHED: break;
case FMV_SKIPPED:  break;
case FMV_CORRUPT:  break;
}
redraw_my_game();
```

`fmv_play` blocks until the film ends or the player skips it with 1, 2 or Pause, and gives the console back with the screen black and the sound off. `options.skip_pad` picks the buttons, `options.audio` and `options.loop` turn the sound off and the film into a loop. A button already held when the film starts does not skip it. Underneath are `fmv_open`, `fmv_start`, `fmv_tick`, `fmv_pause`, `fmv_resume`, `fmv_seek`, `fmv_set_audio` and `fmv_close` for a caller that wants to drive its own loop.

**The menu is an option.** Bake with `--menu`, build with `FMV_MENU=yes`, set `options.menu` to 1, and `fmv_play` gives the viewer the cartridge's whole transport and menu, with 2 leaving the film. **So is the sound.** `FMV_AUDIO=no` builds a library that never touches the PSG, so your own music can go on.

#### What it takes, and what it leaves you

| Resource | The film takes | Yours |
|---|---|---|
| Video memory | All of it while the film plays | All of it again when the film ends; reload your graphics |
| Cartridge banks | As many as the film needs, from `--base-bank`, through the mapper's window at `$8000` | The other banks, and the first 32 KB |
| Work RAM | `$D000` to `$DDFF`, only for a film baked with `--menu` | The rest |
| PSG | The three tone channels, unless built with `FMV_AUDIO=no` | The noise channel, muted when the film starts |
| Time | Every field. About 850 T-states are left between two ticks | Longer work skips samples of sound and never slows the picture |

[`examples/cutscene/`](examples/cutscene) is a game that plays a film and carries on, built from an emitted folder: a title that waits for button 1, the film, a skip, the result and a replay. `make example` builds it from `build/bundle` in the toolchain image, `FMV_AUDIO=no` leaves the sound out, and `FMV_MENU=yes` adds the menu. A test plays the built game on the simulated console, with and without the menu, on both consoles.

## Quality

**The per-field transfer is the binding constraint, not ROM.** Five seconds
at the full field budget fills about a third of the 62 banks, so cartridge
space is not what limits a short bake. What limits it is how many bytes
reach the VDP each field, and a frame that needs more fields than its slot
arrives late. A change is worth having when it raises perceived quality inside
that transfer.

Three bounds locate where the remaining loss lives, measured on ten seconds of
cartoon source:

| Bound | Error | What it allows |
|---|---|---|
| Colour floor | 0.00238 | Every pixel its nearest of the 64 console colours |
| Palette floor | 0.00442 | The two fitted 16-entry palettes, every cell its own pattern |
| Achieved | 0.00565 | The working set, as shipped |

The gap between the first two is +86%, and it is worth naming precisely,
because the obvious reading is wrong. It is not the cost of having only two
palettes per frame. It is the cost of a cell having only 16 colours for its
64 pixels.

That distinction decides what is worth trying. Four separate measurements now
agree on it: giving each band of tile rows its own two palettes buys 0.07%,
forcing a grey-against-saturated split buys nothing, seeding the fitter from
eight partitions buys nothing, and 96% of cells already choose one palette
because 16 colours cover this material. Nothing that reallocates palettes can
help, because no palette arrangement gives a single cell a 17th colour.

### How the picture is judged

#### The metric lies about dark colours

Oklab compresses lightness near black, so for a very dark pixel the distance
is dominated by the two chroma axes. A faintly tinted dark entry then scores
nearer to a near-black pixel than a neutral one does, and a change that chases
that score turns a black region into saturated navy and dark red bands.

Three separate changes have been rejected for exactly this, each after a
metric declared a large win: a perceptual quantiser at 36%, direct palette
quantisation at 58%, and error diffusion at 110x on a blurred metric. Any
change that picks colours by minimising a distance is scoring itself with its
own objective, so render it and look at the dark areas before believing the
number.

Routing through the 64-colour lattice guards the first two and does not guard
the third, because diffused error pushes a dark neutral off-neutral before it
ever reaches the lattice.

#### Banding is cheap to the metric and expensive to look at

Every pixel in a band sits close to the colour it was assigned, so banding
costs almost nothing in squared error while being the most visible defect on
screen. That asymmetry explains the results above: error diffusion removes
banding and looks worse per pixel, and a palette dedicated to the gradient
scores identically to one that is not.

It also bounds what is available. The palette is not starved, so reallocating
entries cannot help. Measured on a rotating planet, which is the worst case
this footage offers, the split is unambiguous: the 64-colour gamut accounts
for the whole of that region's error, the 16-entries-per-cell selection costs
zero, and the working set adds zero. More colours are what would fix it, and
the hardware does not have them.

So the quantiser dithers. A value between two levels of the 64-colour grid
becomes a fixed mix of both against a 4x4 Bayer threshold, at full strength
by default, through `--dither`, and the mix follows the value's share of
light, because the eye mixes the pixels as light. The side divides the
8-pixel tile, so flat regions still reuse tiles. A per-pixel metric scores
any dither as loss, so it is judged by error measured after the same blur on
both sides, the blur on linear light, and by eye on a rendered sheet. The
figures below were measured before 2026-10-18, with the blur on Oklab values
and the mix by code value:

| `--dither` | 0 | 0.5 | 0.75 | 1.0 |
|---|---|---|---|---|
| Cartoon, blurred error | 0.0647 | 0.0439 | 0.0325 | 0.0261 |
| Game footage, blurred error | 0.0695 | 0.0537 | 0.0460 | 0.0437 |

Undithered, a pale sky rounds to flat blocks of grey and pink; dithered, the
city behind it comes back. It costs bytes: 36 banks against 29 for the same
twelve seconds of cartoon.

#### Dots are chosen by the look of the tile

The Bayer mix is a first draft. Every tile about to be sent is then searched
pixel by pixel for the arrangement that looks closest to the film after the
blur, over every cell the tile serves. Six seconds of each film at 12 fps,
against the encoder without it:

| Film | Master System, blurred | per pixel | Game Gear, blurred | per pixel |
|---|---|---|---|---|
| Synthetic | -23.7% | -0.6% | -29.4% | -5.3% |
| Sintel | -23.2% | -6.7% | -13.6% | -17.4% |
| Popeye | -1.5% | -1.3% | -10.3% | -3.5% |
| Dance | -9.8% | -6.5% | -14.5% | -3.2% |
| Hong Kong | -2.3% | -8.2% | -11.6% | -8.6% |
| Bird | -5.0% | +0.8% | -14.6% | -7.4% |

The figures include sharing tiles by their look, described below, and the exact
colour conversion. Cells badly wrong fell from 447 to 52 across the Master
System's Sintel, Popeye, dance and Hong Kong windows. The stream's size stayed
within 7% either way and the frame rate did not move.

#### The reuse threshold is measured, not set

It decides how close a resident pattern must be before a cell draws it instead
of minting a new one, and it trades error against cartridge bytes and therefore
against running time. It was a constant fitted to one clip until the regression
set showed it helps three clips and hurts two, so it is now chosen per bake the
way denoise already was.

Two things make that search work. It is scored on the error the threshold
actually owns, which is what the console shows against what it would show with
a pattern per cell, because total displayed error is dominated by palette
quantisation and barely moves while the picture is destroyed. And a candidate
that leaves more than 0.5% of cells showing the previous frame is dropped from
the pool, because that smear is invisible to the error number and obvious on
motion.

Two rules keep the searches honest. Denoise is scored on the replayed picture
against one reference decoded with no denoise, blurred alike on both sides;
scored against its own filtered input, the strongest filter always won. And
scores within 5% of the best are a tie that the cheapest candidate wins,
because a percent or two is noise while the dearer setting mints more tiles
than a frame has free slots.

The search never goes looser than 0.008, the default, to make a film fit. A
looser threshold lets a cell draw a resident tile that only resembles it, and
on screen that is an 8 by 8 block of the wrong colour: olive, teal or blue
squares in the grey snow of the Sintel trailer. Counted as cells whose blurred
error to the source rises more than 0.05 over their own tile's, at 12 fps on
three seconds of each film:

| Film | Damaged cells a frame at 0.016 | At 0.008 |
|---|---|---|
| Sintel | 78 | 1.4 |
| Hong Kong | 215 | 36 |
| Popeye | 299 | 23 |
| Dance | 224 | 74 |

No measure of the match itself separates a damaging reuse from a harmless
one, so the threshold is the guard. A film that needs more bytes a frame than
0.008 leaves overruns the cartridge instead, and the step-down ladder lowers
the frame rate, because the picture outranks the frame rate. Before each
slower rate, a bake that overruns is tried again at the next coarser reuse,
up to 0.008, because a slower rate's search spends its larger room on a finer
threshold: without that retry the whole Sintel trailer fell to 3 fps and left
15 of 62 banks empty, where 6 fps fits in 57.

`--reuse <value>` still forces one. The historical curve, measured on a single
twenty-second window at 32x18:

| reuse | Error | Bytes per frame | Seconds in 62 banks |
|---|---|---|---|
| 0.016 | 0.00863 | 1,254 | 67.5 |
| 0.012 | 0.00789 | 1,660 | 51.0 |
| 0.008 | 0.00706 | 2,279 | 37.2 |
| 0.006 | 0.00653 | 2,664 | 31.8 |
| 0.004 | 0.00614 | 3,041 | 27.8 |
| 0.001 | 0.00564 | 4,005 | 21.1 |

Measured on one twenty-second window. The shape of the curve holds, and the
absolute figures do not: a busier passage of the same film costs nearly twice
as much per frame, so read the last column as a ratio between rows rather than
as a running time to plan around.

Nothing here shortens a film to make it fit. The baker reports the running time
that would fit and stops.

### Measured and rejected

Each of these was implemented and measured before being turned off. Code with
no remaining caller has since been deleted; the measurement is the record.

- **Palette bands via line interrupt**: 0.07%. Re-measured by refitting both palettes inside every band of tile rows: going from one band to eighteen, which is 32 colour slots to 576, moved error from 0.00688 to 0.00687. Extra palettes give a cell no extra colours, and the cell is where the limit lives
- **Perceptual nearest-colour quantiser**: Metric 36% better, picture clearly worse. Judging an Oklab choice with an Oklab metric is circular
- **Tile mirroring**: 0.3% worse. Only 0.5% of cells are exact mirrors
- **Ordered dithering between palette entries**: Moves 0.09% of pixels and neither metric budges. It selects between a pixel's two nearest entries, and inside a colour band every pixel sits almost exactly on one entry, so it can only fire at band edges and cannot break a band up. Perturbing before quantising instead is what ships, under `--dither`. On the Game Gear, whose 4096 colours leave most pixels between the 32 entries, the same mix runs after that dither and is what carries it to the screen, so both consoles take one path
- **Attenuating the dither by lightness**: Shipped once and wrong. The argument was that one level is 85 of 255 and so shouts against black, and a crosshatch did appear over the starfield. That crosshatch was the background nebula: the source has 62.3% of its dark region non-black at mean 2.70, the attenuated build rendered 0.5% at mean 0.15, and removing the attenuation restored it to 6.2% at 1.75. The premise was false, since an ordered threshold cannot lift a true zero, so nothing it draws in a dark region is invented. Cost of the mistake: 9.6% error, six bytes a frame and a bank, all in the wrong direction
- **Perceptual nearest-colour above a lightness gate**: Metric says 5.1% better overall and 28% on lit pixels; rendered, it speckles the planet magenta. The gate was meant to keep the dark-hue failure that sank the ungated version, and it does, but the same chroma noise reappears at middling lightness. An Oklab metric judging an Oklab choice stays circular wherever the gate is put
- **Quantising straight to the palette, skipping the 64-colour lattice**: Metric 58% better, picture clearly worse. Oklab compresses lightness near black, so for dark pixels the distance is dominated by the chroma axes and a faintly blue entry scores nearer to a near-black pixel than a neutral one. The whole dark surround turned to navy and dark red bands. The lattice hop that looks redundant is what keeps near-blacks neutral
- **Floyd-Steinberg error diffusion**: Breaks the banding, and cannot be afforded. Distinct tiles per frame go from 204 to 434, which is 13,888 bytes of pattern data against a 7,160-byte transfer budget, so it overruns bandwidth by 1.9x before ROM is considered, and it exceeds the 220 merge cap so the encoder would cluster the dither away again. It also speckles the dark surround with red and blue, the near-black problem a third time, which routing through the lattice does not prevent because the diffused error pushes dark neutrals off-neutral before quantisation
- **Per-frame palette reallocation**: No gain. 96% of cells choose palette 0 and 14 of 16 entries duplicate the other palette, which looks like waste and is not: this footage needs about 16 distinct colours, so one palette covers it and the second is genuinely spare. Forcing a grey-against-saturated split, so one palette spends all 16 entries on the gradient, left error unchanged at 0.00383 and raised tiles per frame from 130 to 185
- **Dropping to 8 fps to buy per-frame bytes**: Backwards. 4,301 bytes per frame against 2,205 at 12 fps, because fewer frames means more change between them and less to reuse. 78 banks against 50
- **A picture wider than 448 cells**: Better on the metric, worse on screen, and the metric is the one at fault. VRAM holds 448 patterns, so a 32x18 picture asks 576 cells to share them and shapes borrow tiles from elsewhere in the frame. A 28x16 picture matches cells to slots exactly and measures 0.00478 against 0.00547, with 713 bytes a frame against 826. It also has 22% fewer pixels. Error is charged per pixel against each geometry's own downscale, so a smaller picture is rewarded for having less to get wrong, and composited onto a real 256x192 screen at the same scale the larger one plainly shows more of the planet's surface. Kept at 576 cells, and since superseded: the picture now fills the raster at 768 cells, which settles the same argument from the other direction
- **A finer reuse threshold as a cure for blockiness**: Buys error and nothing visible. Detail retention is 84.5% at reuse 0.012 and 84.5% at 0.001, while the cartridge goes from 13 banks to 51. The coarseness is set by the cell grid, which is 8x8 pixels holding 16 colours, and no threshold reaches it
- **A sharper scaler, or less denoise, ahead of the quantiser**: Measured at 32x18 before dithering, and since overtaken by the per-bake denoise search. No effect at the time. Scored against one fixed lanczos reference rather than each variant's own downscale, area, lanczos, bicubic, spline and bilinear span 0.00502 to 0.00507, and denoise from 0 to 4 spans 0.00501 to 0.00503. The quantiser dominates so completely that the input filter is irrelevant
- **Merge cap above 220**: Bit-identical output at 576 cells, where the cap never binds. It binds hard at 768: 200 leaves 675 cells showing the previous frame across the regression set and 224 leaves 2,401, so the cap became 160, and 130 once the second name table took 64 slots. Those stale cells came from dropping tiles that found no free slot; once a frame merged to the free slots instead, the cap stopped causing stale cells and went to 200, where the free slots bind first. A finding that holds at one picture size is not a finding about the encoder
- **Unsharp mask**: Dominated. Sharpen at 0.8 costs 2,692 bytes for 0.00678, while reuse 0.006 costs 2,664 for 0.00653
- **Palette entries from the whole 64-colour lattice**: Identical entries on all 180 fits. The frame is already quantised onto that lattice, so the medoid and the projected centroid converge
- **Chroma weight from 1.0 to 0.25**: Exactly flat
- **An 8x8 Bayer matrix, or an 8x8 blue-noise mask**: Level on the cartoon and worse on game footage, 0.0424 and 0.0431 against 0.0412
- **An exact palette fit, packing each cell's colours into the two palettes**: Applied on 42 of 143 cartoon frames and 1 of 99 game frames, and worse on the cartoon, 0.0265 against 0.0258 with 43 banks against 37
- **Guarding the kept palettes so no cell gets worse than under a fresh fit**: Kept fewer frames and lost most of the gain: game footage 0.0376 against 0.0365 unguarded, with more badly-off cells, 129 against 122
- **Reusing residents on a blurred view**: 9 to 12% better on game footage at equal banks, but on the cartoon the reuse search traded it for nine fewer banks and worse error. Mixed, kept off
- **pngquant choosing the two palettes**: Worse than the fitted palettes on all 59 frames of both openings, blurred error 0.0287 against 0.0154 on the cartoon and 0.0266 against 0.0201 on game footage. It optimises one free palette per image, then has to be snapped to the 64 colours
- **ImageMagick Floyd-Steinberg onto the 64 colours**: Wins on a still frame of game footage, 0.0151 against 0.0169, and loses in a bake: 0.0337 against 0.0262 on the cartoon, 0.0353 against 0.0258 on game footage, and 19 banks against 12. The pattern moves every frame, so tiles stop repeating and merging rises
- **Seeding and choosing merged tiles by how many cells use them**: Mixed. Fewer merged cells on game footage, but worse on the cartoon, 16 badly-off cells against 8, and no better at the fade the change was aimed at
- **Choosing a cell's palette by the summed error of the pixels it draws**: Mean 0.7% worse, Hong Kong 4.7%. A per-pixel sum counts every dithered pixel as loss; the blurred choice under Kept is what works
- **Matching a fresh palette's entries to the previous palette's across a refit**: Sintel 17% better on both consoles, Hong Kong 8 to 12% worse with the reuse dial searched on both. It works only through resident reuse, which helps a fade and costs a busy scene
- **Knoll's pattern dither between palette entries**: Four or sixteen picks, the error added up in Oklab or in linear light: every form lost or split against the two-entry mix on both consoles, Hong Kong 6 to 15% worse, at two to four times the bake time
- **More weight on colour when tiles are shared**: 1.5 and 2 times the chroma lowered colour error, and cost structure and the worst cells
- **A tile refused as resident getting a second slot of its own**: Level on five of six bakes and 1.9% worse on Hong Kong, whose frames have no slot to spare
- **Entry migration on the Master System**: 0% to 5% worse. Its 64 colours rarely give a palette more colours than slots, so there is nothing to move

### Kept

- **Dithering in linear light**: On the Master System since 2026-10-18. An earlier attempt was kept off when its sheet turned the cartoon's trees orange-red, and each blurred metric then favoured the dither done in its own space. The blur on Oklab values turned out to be the wrong judge: it scored grey blocks of a stale scene above a correct fade to black. Placing a value between its two nearest levels by its share of light, judged with the blur on light, cut block-mean light error 22% to 72% on the six regression clips, and the sheets keep the cartoon's trees olive and its suits dark. The Game Gear keeps the code value: within noise there, and one sheet lost a colour
- **Whole-frame writing, measured at the old 26-cycle loop**: 9.10 to 20.35 fps, the largest single win
- **Resident reuse**: 4.07 to 15.77 fps at lower error
- **Cartoon rather than live-action source**: 44% lower error
- **Measured denoise per bake**: Up to 8%, and no constant beats it
- **Keeping the previous frame's palettes**: A fresh fit replaces them only when the kept palettes' error exceeds the fresh fit's by more than 30%. Game footage: blurred error 0.0397 to 0.0347, badly-off cells 418 to 100, 40 banks to 24. Cartoon: 0.0258 to 0.0249, 37 banks to 26. A refit re-coloured every resident tile, so still regions shifted and fewer residents were worth reusing
- **Sharing tiles only within each palette**: A cell draws a shared tile through its own palette, and the merge used to hand it a tile taken from a cell of the other palette, whose indices then drew in the wrong colours: these were the stray tiles at busy moments. Badly wrong cells fell from 707 to 1 on the crowd footage, 340 to 5 on game footage and 8 to 0 on the cartoon
- **Sharing tiles by their blurred look, each drawn from the mean light of its cells**: Replaced a merge that lent one cell's own tile to the others and four guards that repaired it. With the dot search, badly wrong cells fell from 175 to 27 on Sintel, 122 to 1 on the crowd and 147 to 24 on the city
- **A stand-in chosen among every tile on hand**: Tiles the screen still uses cannot be overwritten this frame, so they cost nothing to point at. A cell without its own tile takes whichever looks closest after the blur, with a tenth of the per-pixel distance added
- **Refusing a resident redrawn for another cell**: A tile is drawn for the cells it served first. Where it looks worse than the plain tile it was matched by, the cell mints its own
- **Picking reuse on the 90th percentile of per-frame error**: The mean let a threshold win that smeared the one frame at a cut; the cartoon's worst frame went from 0.0412 back to 0.0297
- **Scoring denoise on the replayed picture against an undenoised reference, and breaking near-ties toward the cheaper setting**: Palette carry-over had let both searches drift to settings that won by 1 to 2% and merged twice as many cells. On the cartoon the worst frame went from 0.0420 back to 0.0303 and badly-off cells from 142 to 8; on game footage the corrupted HUD at the end of the fade is gone
- **Choosing a cell's palette by its blurred picture, on the Master System**: Each cell takes the palette whose drawn pixels, blurred on linear light, sit closest to the blurred source. Sintel 17% and Hong Kong 13% lower, and the white dither dots across dark walls are gone. The Game Gear tied and keeps nearest-entry error
- **The second palette ordered to match the first**: A tile drawn through the other palette keeps near colours, so residents stand in across palettes. Sintel 13% lower on the Master System, the worst clip on either console 0.12% higher
- **Entry migration on the Game Gear**: The palette entry that costs least to lose moves to the group with the most error, the utility migration of enhanced LBG. 0.2% to 5.0% lower on all six clips, and fewer grey blocks in the dance crowd
- **The three together, against the code before them**: Master System Sintel 37% and Hong Kong 8% lower, popeye 1.3% higher; Game Gear 0.8% to 3.4% lower on every clip. Bakes take 20% longer on the Master System and 72% longer on the Game Gear

Denoise is measured rather than fixed because the right strength is a property
of the footage. Three fifteen-second windows of one film preferred three
different strengths, with an 8% spread between the best and worst pick.

### What a cartridge costs

Measured across the regression set at 12 fps, 256 by 192, dither at full
strength, two-second windows, so a bank either way moves the figure by half:

| Clip | Kind | Banks per second | 62 banks hold |
|---|---|---|---|
| Synthetic block field | synthetic | 5.0 | 12s |
| Sintel trailer | 3D animation | 3.0 | 20s |
| Popeye for President | hand-drawn cartoon | 4.0 | 15s |
| Vespero en Hong Kong | live action | 5.5 | 11s |
| Cute Colorful Bird | animals | 4.5 | 13s |
| Bhagoria dance | people | 5.0 | 12s |

Cost varies with the footage far more than with any setting, so compare two
cartridges only when they came from the same source window. Nothing here
shortens a film to make it fit: with `--fps auto` the baker steps the frame
rate down until the film fits, and with a fixed rate it reports the running
time that would fit and stops.

### The reference cartridge

Thirty seconds of the Sintel trailer from 0:10, baked with the defaults:

| Quantity | Value |
|---|---|
| Frame rate | 6 fps with sound at half rate, stepped down from 12 so the film fits 62 banks |
| Frames | 179 |
| Stream | 933,888 bytes across 57 banks |
| Cartridge | 966,656 bytes |
| Patterns uploaded | 14,157, with no cell left stale and no slot collision |
| Lag behind the source | 0.003 s median, 0.022 s worst |
| Sound | 118,846 samples, 4.0 kHz |
| Displayed error | 0.02032 |

It plays in mednafen.

## Verification

The player ran on a Master System and a Game Gear on 2026-10-17 with no
defect seen. Every figure here still comes from an emulator, a listing or the
replay oracle: a console run shows the picture holds, and measures nothing.

| Check | What it settles |
|---|---|
| Replay oracle | The baker's model of the stream replays to the picture the encoder meant, to five decimals |
| mednafen capture | A frame captured from mednafen matches the replay oracle pixel for pixel, so the oracle stands for the screen |
| `make timing`, `make timing TARGET=gg` | Every VDP write pair in each console's compiled player clears 29 T-states, or 16 inside the guarded vertical-blank copy, walking every listing as one program |
| `test_watch_on_z80.py`, `test_transport_on_z80.py` | Both built cartridges are played with their buttons on a simulated console: pause, start over, jump, travel, stop, play again, the end of the film and a corrupt one |
| `test_menu_on_z80.py`, `test_diag_on_z80.py` | The menu and the diagnostics are read back from the simulated screen, cell by cell, while the film plays under them |
| `test_television_on_z80.py` | A film keeps real time, misses no field, writes palettes only in the vertical blank and keeps its sample rate on an NTSC Master System, a PAL one and a Game Gear |
| `test_example_on_z80.py` | The example game plays its film, skips it and carries on, on both consoles, with and without the menu |
| `test_seek_on_z80.py` | The built player picks the right seek point for Left and Right, and a jump puts the replay at that point's bank and offset |
| `test_replay_on_z80.py`, `test_gg_build.py` | The built replay of each console runs on a Z80 with the V counter held at chosen lines, and no palette byte or flip reaches the VDP outside the window, 32 bytes on the Master System and 64 on the Game Gear |
| `test_screen_on_z80.py` | Putting either built console at rest, at boot and whenever a film ends, stops or faults, attenuates every PSG channel and clears the screen |
| `test_sound_on_z80.py`, `test_samples_on_z80.py`, `test_rest_on_z80.py` | Each built cartridge plays a film's samples on a Z80 with no gap over eight lines, and Up, pause, button 2, a jump and a corrupt stream leave it silent |
| `check_rom.py` | Both cartridges carry `TMR SEGA`, their console's region and a checksum that matches the body |
| Regression set | Six films of different kinds bake on every test run for both consoles, each held to a measured error and bank budget |

### On real hardware

On 2026-10-17 the owner ran the player on a Master System and on a Game Gear
with an Everdrive, and saw no defect. The two consoles settle different things:

| Claim | Master System | Game Gear |
|---|---|---|
| VDP write spacing in the transfer loop | Yes | Yes: the same VDP core at the same clock |
| The menu and diagnostics | Not yet: the run had an older menu, drawn with sprites | Not yet, for the same reason |
| Playback on a 50 Hz console | Not yet | A Game Gear has no 50 Hz mode |
| Sound from the PSG | Not yet: the run came before sampled sound | Not yet: the run came before sampled sound |
| Colour | Yes | No: the Game Gear remaps the palette onto its own |
| The screen edges | Yes | No: in Master System mode it shows only the centre 160x144 |

Both runs used the Master System cartridge. The native Game Gear cartridge
has not run on a console yet.

No emulator enforces the VDP write spacing, so the next change to the transfer
loop is unverified until it runs on hardware again, however good the local
numbers look.

## Repository layout

| Path | Contents |
|---|---|
| [`src/`](src) and [`include/fmv/`](include/fmv) | The Z80 player in C and assembly, one module per file |
| [`examples/cutscene/`](examples/cutscene) | A game that plays a film and carries on, built from an emitted bundle |
| [`tools/smsggmedia/`](tools/smsggmedia) | The baker, one module per stage |
| [`tools/scripts/`](tools/scripts) | Fetch the regression films, check write timing, check a cartridge header, run the ROM gate, compare a capture |
| [`tools/tests/`](tools/tests) | The encoder suite, including the multi-clip gate and the Z80 replay |
| [`fmv-core-python/`](https://github.com/gufranco/fmv-core-python) | Submodule: the family's shared baker and measurement code |
| [`readme/`](readme) | The demo GIFs |
| `media/clips/` | Fetched films, ignored, never committed |
| `build/` | Generated, never committed |

## Development

Install the pre-commit hook once. On every commit it runs the formatter,
linter, type checker and the test suite with its coverage floor, and when a
staged path can change the player it also builds the ROM and runs the static
analysis, the timing gate and the Z80 replay:

```bash
make hooks
```

```bash
# Format
uv --project tools run ruff format tools/

# Lint gate
uv --project tools run ruff check tools/

# Type gate
uv --project tools run mypy --config-file tools/pyproject.toml tools/smsggmedia tools/scripts

# Tests, with the 100% coverage floor
uv --project tools run python -m pytest tools/tests --cov=smsggmedia --cov=tools/scripts --cov-config=tools/pyproject.toml --cov-fail-under=100

# Fetch and verify the regression films
uv --project tools run python tools/scripts/fetch_clips.py

# The player gates, in the pinned image
make rom
make rom TARGET=gg
make analyse
make timing
make timing TARGET=gg
```

The regression set bakes six clips of deliberately different kinds. They are
not in the repository and are not ours to redistribute, so the manifest holds
their identity and the script above fetches and verifies them. Without them
only the committed synthetic clip runs, and the gate is much weaker. Every
credit and licence is in [`tools/clips.manifest.json`](tools/clips.manifest.json).

### Documentation

| File | Contents |
|---|---|
| [`AGENTS.md`](AGENTS.md) | The engineering contract: hard rules, the Power of 10 mapping, layout, and what will bite you |
| [`FAMILY.md`](FAMILY.md) | The standard shared with neogeo-media-player and fmv-core-python, identical in each |
| [`tools/DESIGN.md`](tools/DESIGN.md) | Why each baker module, script and test is shaped as it is, with the measurements behind it |
| [`CHANGELOG.md`](CHANGELOG.md) | What was tried, measured and rejected, and what each failure cost |
| [`RELEASES.md`](RELEASES.md) | Version history, generated from commit subjects |
| [`CONTRIBUTING.md`](CONTRIBUTING.md) | How to report a problem, set up, and send a change |
| [`SECURITY.md`](SECURITY.md) | Where to report a security problem in private |
| [`Dockerfile`](Dockerfile) | The toolchain image, with devkitSMS pinned by commit and archive SHA-256 |
| [`tools/clips.manifest.json`](tools/clips.manifest.json) | The regression films: identity, credit and licence, never the films |

### Conventions

| Convention | Source |
|------------|--------|
| Commit format | [Conventional Commits](https://www.conventionalcommits.org/), enforced on every pull request |
| Versioning | [python-semantic-release](https://python-semantic-release.readthedocs.io/), driven by commit subjects |
| Lint and format | [ruff](https://docs.astral.sh/ruff/), configured in [`tools/pyproject.toml`](tools/pyproject.toml) |
| Types | [mypy](https://mypy-lang.org/) in strict mode |
| Dependency updates | [Dependabot](.github/dependabot.yml), weekly, and [Renovate](renovate.json) for the Python version and the CI runner image |

### Stability

From 2.0 these are a promise. Anything that would break them is a major version.

| Surface | Promise |
|:--------|:--------|
| `python -m smsggmedia.cartridge <source>` | The one command. Its flags keep their names and meanings |
| `python -m smsggmedia.plan <source>` | Prints what fits as an estimate and bakes nothing |
| `python -m smsggmedia.cartridge <source> --bundle DIR` | Emits a drop-in folder. Its shape keeps its names: `DIR/src/`, `DIR/include/fmv/`, `DIR/movie/`, `DIR/fmv.mk`, `DIR/target.mk`, `DIR/README.md` |
| `build/<film>.sms` and `build/<film>.gg` | Where the cartridge lands, and what it is called |
| Exit codes | 0 done, 2 a request it cannot carry out, 3 a film that does not fit, 4 a console limit broken, 5 a tool that failed |

The C library surface is [`fmv.h`](include/fmv/fmv.h):

| Promised | Not promised |
|:---------|:-------------|
| `fmv_defaults`, `fmv_play` | The layout of `fmv_movie`. It is declared so the baker's header can fill it in, not so a caller can read it |
| `fmv_open`, `fmv_start`, `fmv_tick`, `fmv_pause`, `fmv_resume`, `fmv_seek`, `fmv_set_audio`, `fmv_close` | Every other header in [`include/fmv/`](include/fmv), and everything under [`src/`](src) |
| `fmv_ended`, `fmv_faulted`, `fmv_position` | The defines in the generated `movie.h`, which describe one bake rather than an interface |
| The fields of `fmv_options`, and their defaults | |
| The `fmv.mk` variables a project sets or reads: `FMV_FIRST_BANK`, `FMV_BUILD`, `FMV_AUDIO`, `FMV_MENU`, `FMV_OBJECTS`, `FMV_ASSET_HDR`, `FMV_BANK_FLAGS`, `FMV_BANK_RELS`, `FMV_SMSLIB_LIB` | |

An emitted folder carries the library source it was baked against, and a film baked by one major or minor version refuses to compile with the library of another, naming both. The numbers a bake reports in its `--report` file are measurements rather than an interface.

### Versioning

This project follows [Semantic Versioning](https://semver.org/). Every release is tagged and the version is derived from commit subjects. See [releases](https://github.com/gufranco/smsgg-media-player/releases) and [`RELEASES.md`](RELEASES.md).

## FAQ

<details>
<summary><strong>Why are the tiles paged instead of stored in ROM?</strong></summary>
<br>

The Master System and the Game Gear draw only from VRAM, and VRAM holds 512
patterns. A film
needs thousands, so they live in the cartridge and the player copies each
frame's new ones into slots the screen is not showing.

</details>

<details>
<summary><strong>Does it run on a Game Gear?</strong></summary>
<br>

Yes, two ways. `--target gg` builds a native Game Gear cartridge that uses
the whole 160x144 panel, and a 4096-colour palette;
it has run only in mednafen so far. A Game Gear with an Everdrive also runs
the Master System cartridge, which is how write timing was checked; in that
mode it shows only the centre 160x144 of the picture and remaps the palette.

</details>

<details>
<summary><strong>Does it play on a PAL console?</strong></summary>
<br>

Yes, when it is baked for one. `--region pal` paces the film for 49.70 fields a
second and fits it to the shape a PAL television shows, so it keeps its speed
and its proportions. A cartridge baked without the flag plays about a sixth too
slow there. PAL has run only on this repository's simulated console so far.

</details>

<details>
<summary><strong>What does the sound sound like?</strong></summary>
<br>

Like the film's own sound over a small, slightly noisy speaker. The PSG has no
sample channel, so the player moves the volume of its three tone channels
about 7,800 times a second. Speech is understandable and music is itself,
without the highest notes: nothing above 3.5 kHz is kept. A film too long for
that rate plays at half of it, which sounds duller.

</details>

## The family

This player is one of a family that plays full-motion video on consoles that
were never meant to show it. The members share one standard,
[FAMILY.md](FAMILY.md), and every piece of baker code the hardware does not
force lives once in the core.

| Member | What it is |
|:--|:--|
| [neogeo-media-player](https://github.com/gufranco/neogeo-media-player) | A full-screen film with sound on a Neo Geo AES or MVS, and a library that plays one inside another game |
| [smsgg-media-player](https://github.com/gufranco/smsgg-media-player) | This repository |
| [fmv-core-python](https://github.com/gufranco/fmv-core-python) | The baker and measurement code the players share |

## Licence and credits

[MIT](LICENSE).

Built with [SDCC](https://sdcc.sourceforge.net/) and
[devkitSMS](https://github.com/sverx/devkitSMS). The demo film is the
[Sintel](https://durian.blender.org/) trailer by the Blender Foundation, CC BY
3.0. The regression films and their licences are listed in
[`tools/clips.manifest.json`](tools/clips.manifest.json).
