# Cutscene example

A minimal game that plays a film and carries on. It exists to prove one
claim: a developer can take the folder the baker emits, include it from a
project they already have, and get the console back afterwards.

It is built the way a developer would build it. [`Makefile`](Makefile)
includes the bundle's own `fmv.mk` fragment and links the player library
next to its own [`main.c`](main.c). Nothing in this directory edits a file
the baker emitted. The bundle's own guide shows the same few lines.

## What it does

1. Draws its title screen.
2. Waits for button 1, then plays the cutscene with `fmv_play`, skippable on
   1, 2 or Pause. On the Game Gear, Start takes the place of Pause.
3. Draws its title screen again, which says whether the cutscene finished, was
   skipped or was damaged.
4. Waits for button 1 to play it again.

Step 3 is the part that matters. The film took all of video memory, and the
game loads its own letters again and carries on in its own loop.

## Building it

```bash
uv --project tools run python -m smsggmedia.cartridge my-film.mp4 \
    --bundle build/bundle

make example
```

`make example` builds inside the pinned toolchain image. It reads the bundle
from `build/bundle`, and `EXAMPLE_FMV_DIR` points it at another folder. The
game lands in `examples/cutscene/build/cutscene.sms`.

`make example FMV_AUDIO=no` builds it without the film's sound. `make example
FMV_MENU=yes` builds the menu in and gives the viewer its controls, for a film
baked with `--menu`.

## Checking it

[`test_example_on_z80.py`](../../tools/tests/test_example_on_z80.py) plays the
built game on a simulated console: the title waits, button 1 plays the film, a
button skips it, the title says so, and button 1 plays it again. CI builds and plays it on every pull
request and every push to main.

## What it does not cover

A simulated console is not a Master System. What the check proves is that the
library gives the screen back, not that the video chip accepts every write.
