# Design notes

Why each part of the baker, its scripts and its tests is shaped as it is, with the measurements behind each choice. Source files here carry no comments or docstrings, so the reasoning that used to sit above the code lives in this file, one section per module. [AGENTS.md](../AGENTS.md) is the engineering contract and the [README](../README.md) says what the project is and how to use it; this file is the record of why.

## The baker

### [`smsggmedia/__init__.py`](smsggmedia/__init__.py)

Offline baker that turns a video file into a Sega Master System movie ROM.

### [`smsggmedia/bake.py`](smsggmedia/bake.py)

Turn decoded frames into the command stream the on-cart player replays.

The pass per frame is: fit both palettes, cut the picture into cells, reduce
the frame's distinct tiles to something the working set can hold, place those
tiles in VRAM without disturbing any slot the displayed picture still points
at, then write the name table entries that changed.

A frame is written into the name table that is not on screen. Its patterns go
to slots the table on screen does not use, its entries go to the other table,
and its last run writes the palettes and flips register 2 to the new table in
one vertical blank. Until that run nothing on screen changes at all, and from
it the whole new frame shows at once.

That replaced an ordering trick. With one table, the palettes, which every
cell shares, could not change without changing cells that were not ready.
Written first they drew the previous picture in the new frame's colours for
the whole transfer, measured on 87% of fields; moved after the patterns they
were still wrong at every cut for the fields the entries took.

A cell the encoder could not place takes the entry it shows now, so after the
flip it still shows the previous frame's tile rather than whatever the other
table last held.

Two sets of slots have to survive a frame, not one. The slots the previous
frame committed are the obvious set. The slots this frame's cells have just
decided to reuse are the other, and leaving them out let allocation evict a
resident a cell was already pointing at, so that cell drew the wrong tile for
exactly one frame and corrected itself on the next. That is a visible flash
rather than a slow drift, and it happened on a third of frames.

#### `Geometry`

Where the picture sits inside the visible raster.

Bounded by the rows the console draws, not by the rows the name table
holds. Four of its 28 rows are never scanned, and a picture placed into
them is encoded, transferred and then not shown, which no caller wants
and which the old bound permitted.

#### `Encoder`

Encode one frame at a time, carrying the console state between them.

A schedule that picks each frame by the clock needs to know what the last
frame cost before it can choose the next, so the encoder cannot see the
whole film up front. `encode_frames` is a loop over this.

#### `encode_frames`

Encode every frame into per-field chunks.

`upload_ceiling` bounds how many fresh patterns one frame may send. The
player draws one chunk a field and holds the previous picture while a
frame transfers, so a frame that needs many chunks is a visible stall: on
a cut, where the whole working set turns over at once, the worst frame
measured 26 fields against a target of 5. Bounding the uploads turns that
stall into a convergence, since the cells left over keep the previous
frame's pattern for a field and are served on the next. They are drawn
with the new frame's palettes, because CRAM is rewritten every frame, and
the displayed error charges them for it.

### [`smsggmedia/capture.py`](smsggmedia/capture.py)

Compare what the screen showed, field by field, with the film it came from.

The replay oracle renders the picture after every field, and it matches a
mednafen recording pixel for pixel once the boot fields are skipped, so the
oracle stands for the screen and the recording proves it does. The source is
decoded at the field rate, so every field has a moment to be judged against.

Three numbers come out of that, and they answer different questions. Error
against the source at the same instant is what a viewer sees. Error of each
finished frame against the moment it was taken from is the picture alone.
The share of pixels matching neither neighbouring frame during a transfer is
the glitch at a cut. A fourth, the lag, is measured by matching rather than
taken from the encoder, so it checks the schedule instead of trusting it.

Alignment, the mixed-field share and the lag are measured by
[`fmvcore/capture.py`](../fmv-core-python/fmvcore/capture.py); this module
replays the stream into the fields they are measured on, and holds the floor
of the console's colours: 64 on the Master System, 4096 on the Game Gear,
through `Lattice.floor`.

#### `replay_fields`

Render the screen after each field, up to the last frame shown.

A frame is shown on the field that flips the name table to it, which is
one field after the end marker that closes its transfer. Streams from
before the second table have no flip, and there the end marker is the
moment the frame shows.

### [`smsggmedia/cartridge.py`](smsggmedia/cartridge.py)

One command: point it at a video file and get the ROM. It bakes the film,
then builds through `make rom`, the same Docker path a manual build takes,
and names the ROM after the film, `build/my-film.sms` or `.gg`, or after
`--output`. `make rom` on its own still writes `build/smsggmedia.sms`, since
it knows no film's name. `--bake-only` stops after the bake. A source with no
audio track is announced, so a silent cartridge never comes as a surprise.

Every refusal is one sentence on the error stream and one of the family's exit
codes, `fmvcore.exits.Exit`. Progress is logged to the error stream and the
summary, `fmvcore.request`, goes to the output, so a script can read one
without the other.

The picture is 32 by 24 cells, which is 256 by 192: the whole raster, edge to
edge, with nothing framing it. A source of another shape is scaled until it
covers that and then cropped to it, in the shape a television shows: an NTSC
pixel is 8/7 as wide as it is tall, so a 16:9 film loses about a seventh of
its width rather than gaining bars.

A `--budget` below what a field of the chosen console needs is refused before
anything is decoded: twice its closing run, 68 bytes on the Master System and
132 on the Game Gear. The flag
alone cannot check it, because the floor depends on `--target`.

A `--duration` that runs past the end of the source is cut to the source, so
the dial searches never spread the cartridge's room over frames that do not
exist.

A smaller picture is still buildable through `--rows`, and it is what the
library half wants: a cutscene inside somebody else's game rarely owns the
whole screen. The rows it leaves over are held black by the player rather
than left to whatever the film last wrote.

The frame rate is measured per film unless `--fps` names one, and each frame
is paced to the slot that rate gives it. A frame that needs more field-sized
chunks than its slot arrives late rather than early, and the bake reports how
late.

#### `shortfall`

Say exactly how much has to come out, and never take it out here.

Shortening a film is the owner's decision. The baker reports the figure
that would fit and stops, which is the same contract the Neo Geo project
holds: no path shortens a movie to make it fit.

### [`smsggmedia/clips.py`](smsggmedia/clips.py)

The films the gate bakes, and how to know a copy is the right one.

Every encoder parameter in this project was fitted to a single ten second
window of one film. Two defects reached the owner because of it, and neither
was visible on the clip everything was tuned against. The fix is a gate that
bakes several films of genuinely different kinds, which means the project has
to name films it cannot carry.

So it carries their identity instead. The manifest holds a SHA-256 that
decides accept or reject, a byte count that rejects the wrong file for one
stat call, and a CRC-32 and SHA-1 that let a copy be cross-checked against a
public index. Nothing here downloads on its own, nothing points a reader at a
mirror, and the files themselves never enter the repository.

One clip is the exception and is committed, because a gate that needs a
download is a gate that does not run on a clean clone. It is generated from
arithmetic by the core's `fmvcore.fixture` and committed there as
`fixtures/synthetic.mp4`, so it is the family's own work rather than somebody
else's film.

The check itself, size first and then SHA-256, is
[`fmvcore/clips.py`](../fmv-core-python/fmvcore/clips.py); this module holds
the manifest schema, where the films live, and the budgets each film is held
to on each console. An entry missing a field, or carrying one the schema does
not know, is refused by name rather than reaching a bare `TypeError`.

The Game Gear ceilings, `gg_max_error` and `gg_max_banks_per_second`, were
measured on 2026-10-17 by baking each clip at its recorded dials into the
20 by 18 window, with the reuse threshold scaled to the Game Gear's lattice
and the contrast guard on, and set at 1.3 times the measurement, the headroom
the Master System ceilings carry. The Game Gear's displayed error is between
a third and a thirteenth of the Master System's on the same film, 2.8 times
lower on the synthetic clip and 13.1 on the cartoon, because its 4096 colours
sit far closer to the source. The film's sound adds about half a bank a second
on either console and leaves the displayed error unchanged, which is why the
cartoon's Master System ceiling is 4.5 banks a second.

A ceiling is measured with the ffmpeg that CI installs. Two releases of
ffmpeg round the same film differently, and the baker follows the pixels: the
two-second cartoon takes 7.8 banks with ffmpeg 9.1 and 8.5 with 8.0.1, while
x86 and Arm give the same bytes from the same release.

### [`smsggmedia/bakereport.py`](smsggmedia/bakereport.py)

What a finished bake holds, `Baked`, and the report written from it: timing,
picture and the dials it settled on. The cartridge command fills it and prints
from it.

### [`smsggmedia/bundle.py`](smsggmedia/bundle.py)

Write a drop-in folder that plays the baked film inside another devkitSMS
project: the replay and the player library as source, their headers, the
film and its header, the `fmv.mk` fragment from `smsggmedia/templates/`, and a
guide rendered against the film's own figures. The copying and rendering are
`fmvcore.bundle`, which the Neo Geo player shares. The fragment links the
film's bank objects in ascending numeric order, because `ihx2sms` drops banks
linked alphabetically, and it restores the including Makefile's default goal.
A bundle is baked for one console, because a Game Gear film closes each field
with a 64-byte palette run a Master System replay refuses. It carries that
console's `target.inc` and `fmv_target.h` and a one-line `target.mk` naming
it, from which the fragment adds `-DTARGET_GG`, which SMSlib's own header
reads, and picks `SMSlib_GG.lib` for a Game Gear film. The fragment compiles
with `--Werror`, as the player does, and rebuilds when a target file
changes.
`examples/cutscene` is a game built from a fresh bundle, and CI builds it from
a Master System bundle and from a Game Gear one.

### [`smsggmedia/film.py`](smsggmedia/film.py)

Bake one film at settled dials: decode the window, burn the subtitles, encode
the pictures on the source's clock, move the closing runs into the blank and
weave the places for sound samples. `cartridge` calls it once for every rung
it tries and fills the samples only for the bake it keeps.

### [`smsggmedia/captions.py`](smsggmedia/captions.py)

Burn subtitles into the decoded picture before it is encoded.

The picture fills the screen and the player streams every byte it can
in a field, so drawing text at runtime would take its tiles from the film.
Burning the text in costs only the tiles it changes, and the baker already
spends its budget where the picture changes. The cues come from
`fmvcore.subtitles` and the glyphs from `fmvcore.font`, the same SubRip
parser and 8x8 art the Neo Geo player uses. The text is white with a
one-pixel black edge so it stays readable over any picture, at most two
lines of one column per 8 pixels, centred, 8 pixels above the bottom.
A cue too long for two lines is split into consecutive ones by
`subtitles.paged`, each with its share of the time, never cut. In a film baked
with `--menu`, `margin_for` lifts the text above the rows the menu covers.
The price is that burned subtitles cannot be switched off.

### [`smsggmedia/console.py`](smsggmedia/console.py)

The console's memory map, and the state the player leaves it in.

Every address here used to be spelled out again in each module that needed
it, which is how the picture ended up framed by garbage. The encoder writes
name table entries for the picture rows and nothing else, so the rows above
and below it keep whatever the player put there at boot. Nobody owned that
value, so nobody noticed when it stopped being safe.

It is safe under exactly two conditions, and both live here because they are
one decision rather than two. The idle cell names pattern zero under the
second palette, whose entry zero is already held at black so the border does
not flash, so an idle cell draws the same black the border does. And pattern
zero is withheld from the working set, so nothing the film uploads can land
in it.

Drop either half and the bands fill with one picture tile stretched across
the width of the screen, three rows deep, top and bottom. That is what
shipped, and a capture of it is what finally named the cause.

There are two name tables. The one on screen is never written while a frame
arrives: patterns and entries go to the other, and the frame's last run
writes the palettes and moves register 2 to point the VDP at it, in one
vertical blank. A cut therefore switches whole on one field instead of
showing the old picture in the new colours while the new one assembles.
Register 2 holds the table address in bits 3 to 1 with bit 0 set, which the
original console needs; SMSlib writes 0xFF for 0x3800, so 0x3000 is 0xFD.
Source: Charles MacDonald's VDP documentation.

The second table costs the pattern slots it sits on, so patterns now end at
0x3000: 384 slots instead of 448.

### [`smsggmedia/delivery.py`](smsggmedia/delivery.py)

Everything a finished bake writes: the film's folder, the bundle, the preview
and the report. Each console has its own folder, `<build>/film/sms` and
`<build>/film/gg`: with one folder for both, a Master System ROM built after a
Game Gear bake packed the Game Gear's film and its 64-byte palette runs.
A preview video gets the film's samples as its sound through `psgplay`, so it
is heard as the console model plays it.

### [`smsggmedia/dials.py`](smsggmedia/dials.py)

The three settings measured per bake, settled in the order they depend on.

Frame rate decides how far apart consecutive frames are, and both denoise and
the reuse threshold act on what changes between them, so the rate is settled
first and the other two are measured at it.

#### `resolve_rate`

Take the rate as given, or measure the fastest one the film can hold.

A frame is transferred one chunk a field and the previous picture stays up
until it finishes, so a rate the content cannot sustain does not play fast
and rough: it plays slow and uneven, and the unevenness is what a viewer
notices at a cut. Measured across the regression set at 12 fps, four clips
of six had a median frame costing 15 to 20 fields against a slot of 5, and
not one frame landed on time.

#### `settle_dials`

Settle the rate first, then tune denoise and reuse at that rate.

Denoise and reuse are properties of the frames actually baked, and the
difference between consecutive frames depends on the rate, so tuning them
at a probe rate and baking at another tunes for a film that is not made.
The rate search runs with the given values, or with fixed stand-ins where
those are still to be measured.

### [`smsggmedia/fidelity.py`](smsggmedia/fidelity.py)

How far what the console shows is from the frame it was asked to show.

#### `displayed_error`

Mean Oklab error against the source, and against the fitted palettes.

The second number is what the working set costs on its own. The first is
dominated by palette quantisation, which no reuse threshold or merge cap
can touch, so searching on it reads mostly noise from the dial being
turned: on one frame the working set replaced a face with a flat wash and
the total moved by 0.006. Charged against the palette fit instead, the
same substitution moves 0.0060 to 0.0033, which is a signal worth
searching.

Charged against every cell of every frame, and a cell the encoder chose
not to redraw is charged against the pattern still on screen rather than
against the source. Excusing those cells makes the number improve
whenever the encoder skips more work, which measures effort rather than
fidelity, and it briefly scored below the palette quantisation floor
here, which is the impossibility that exposed it.

Both numbers read the tile a slot draws, `WorkingSet.drawn`, not the plain
one it was made from. The second compares the two pictures after the blur on
linear light and charges only the cells the working set left further from the
source than their own tile would be. Measured pixel by pixel instead, every
tile redrawn to look closer to the film counted as damage.

#### `cell_colours`

Each cell's pixels as Oklab under its own palette, the view the reuse search
matches residents against. A palette index is a name, not a quantity, so two
cells are compared by the colours they resolve to.

### [`smsggmedia/fitting.py`](smsggmedia/fitting.py)

Bake until the film fits: the measured dials first, then each coarser reuse,
then each rung of `stepdown`. When a rung with half the samples wins,
`with_full_sound` tries the same picture with all of them once more, because a
rung is chosen on size and the last one often leaves the room. Sound is filled
in only for the bake that is kept.

### [`smsggmedia/flags.py`](smsggmedia/flags.py)

The command line of [`smsggmedia/cartridge.py`](smsggmedia/cartridge.py). Every
numeric flag is range-checked by `fmvcore.arguments` at parse time, so a
value outside its range stops the run before anything is decoded. The scout
and `plan` reuse the picture flags from here, so every command reads a picture
the same way. The names and defaults are the family's, held by
`tests/test_contract.py`. `--region pal` is refused for the Game Gear, which
runs at one field rate everywhere.

### [`smsggmedia/frames.py`](smsggmedia/frames.py)

Build the filter chain that turns a film into frames at the console's raster
and rate, and hand it to the decode path in
[`fmvcore/ffmpeg.py`](../fmv-core-python/fmvcore/ffmpeg.py), which streams the
frames and refuses a failed or torn decode. This module keeps only what the
Master System decides: the raster in whole tiles, the frame ceiling at the
field rate, and the scale and crop below. The scaler runs
at decode time so nothing downstream ever sees a pixel that is not on the
console's grid.

A source of any shape is cropped to the shape the raster shows and then
scaled to it, so the picture fills the screen and never carries bars of its own. It
is the deliberate trade: a 16:9 source loses about a seventh of its width, and in
exchange every one of the 49,152 pixels the console can draw is film. Bars
baked into the frames would be worse than they look, because the encoder
would spend pattern slots and transfer budget on them all the way to the
screen.

What the source brings with it, `fmvcore.traits`, is read once and every decode
of a bake takes the same value: the bake, the dial searches, the scout and the
capture comparison. The crop then keeps the shape the film shows rather than the
shape of its pixel grid, and an interlaced film is joined back into whole frames
before anything is scaled.

The scaling and colour stages come from the core and ask swscale for its exact
arithmetic. A denoised film passes `settled_black` as well: the denoiser and
the scaler ring around bright titles, and a black that rings to 3 or 4 of 255
costs tiles for detail nobody can see.

### [`smsggmedia/limits.py`](smsggmedia/limits.py)

The measured limits every bake is held to.

The per-field budget is measured rather than chosen or derived. A chunk is
one field's work by construction: the player waits for vblank, replays one
chunk, and waits again, so a chunk the field cannot finish makes it miss the
next vblank and costs two fields. A capture compared field by field against
the replay oracle shows that directly: one missed vertical blank and every
later field is offset, so the capture stops repeating the stream.

The player never enables the line interrupt. A sound sample costs 45 T-states
between blocks of picture, and `stream.run_cost` charges it to the budget, so
a field with sound carries less picture and still ends on time. Swept on popeye-for-president from 60 s
for 12 s, with 48 sampled fields compared each time:

    budget                    600    800   1000   1200   1400   1600   1900
    fields per frame at 12   6.90   5.81   5.33   5.11   5.01   5.01   5.01
    capture matches oracle    yes    yes    yes    yes    yes    yes    yes

At 12 fps a frame rarely needs more than its five-field slot, so the same
window was baked again at 30 fps, where every field runs full:

    budget                   1200   1600   1900
    fields per frame         2.76   2.38   2.24
    capture matches oracle    yes    yes    yes

No budget up to 1900 missed a field. The arithmetic ceiling is the whole
field at the paced 30 T-states a byte, 1,991 bytes, and the per-run header,
the dispatch and the main loop all come out of it, so 1900 is close to the
real limit rather than a cliff found below it. The default keeps 5% under
the highest budget the capture held. Overrunning a field is a pacing
fault, not a corruption: every paced write is legal anywhere in the field
and the closing run is guarded by the V counter, so a missed field shows a
frame one field late and draws nothing wrong.

The tile cap no longer decides whether a cell goes stale. A frame merges its
fresh tiles to the slots the displayed frame leaves free, so every cell gets
the nearest tile and none keeps one from an earlier frame. The cap now only
bounds how many fresh tiles a frame may ask for, which is a detail trade.
Swept with the dither at full strength and budget 1800, as blurred Oklab
error against one fixed reference, with stale cells 0 at every value:

    cap                   100     130     160     200     260
    popeye 60 s, 12 s   0.0266  0.0261  0.0259  0.0260  0.0260
    pilotwings 10 s     0.0481  0.0437  0.0415  0.0412  0.0414

Past about 200 the free slots bind before the cap does, so the error stops
falling. 200 is the best figure on the game footage and level on the cartoon.

The dither is full strength: blurred error fell from 0.0647 to 0.0261 on the
cartoon and from 0.0695 to 0.0437 on the game footage between none and 1.0,
and the owner picked 1.0 from the rendered sheets. Above 1.0 the threshold
passes half a step and moves a value already on a level.

### [`smsggmedia/menu.py`](smsggmedia/menu.py)

The menu's colours on this console, and which palette entries hold them.

The menu is drawn only in a cartridge baked with `--menu`, and the bake warns
that it costs the film 4 of its 32 colours; the owner made it opt-in on
2026-10-17 because the picture comes first. The flag reaches the dial search
through `tune.EncodeSettings.menu`, so the dials are measured on the palette
the film will really get, and the header's `MOVIE_MENU` tells the player.

The family's menu is one menu, owner's instruction of 2026-10-17, so its
colours are the Neo Geo player's, `fmvcore.font.MENU_COLOURS`, converted to
each lattice by rounding each 5-bit channel to the nearest level. Panel, ink,
accent and dim take the last four entries of the second palette, 28 to 31;
the edge colour of the Neo Geo panel's top line draws in dim, because a fifth
entry would take another colour from the film. `INDEX_OF` maps the art's
codes to those entries for the menu art generator.

### [`smsggmedia/output.py`](smsggmedia/output.py)

What a bake leaves on disk, and how it avoids leaving the wrong thing.

The build packs whatever film sits in the assets directory. A bake that fails
after an earlier one succeeded would otherwise leave that earlier film in
place, and `make rom` would ship it without a word, so a failure removes it
and a success replaces each file in one rename. `publish` clears the earlier
film before it checks the header, so a refusal there, such as more than 254
seek points or more frames than the player counts in 16 bits, also leaves
none.

### [`smsggmedia/palettes.py`](smsggmedia/palettes.py)

Fit the two hardware palettes to one frame, and assign a palette per cell.

CRAM holds two palettes of 16 entries drawn from a 64-colour space, so 32
colours reach the screen at once and a cell picks one palette for all 64 of
its pixels. The second palette is also the sprites', and with `--menu` its
last four entries are the menu's, written by `_fit_tables` from
`menu.colours` into every fitted table: the film fits 28 colours, and a cell on the second
palette may still use a menu colour when one is close, since those entries
never change. Measured on the six regression films, keeping them moved the
Master System's displayed error by at most 3% either way and raised the
Game Gear's by 5 to 7%. Uploading the whole of CRAM costs 32 bytes, 64 on the Game Gear,
which against a per-field budget in the hundreds is cheap enough to refit
every frame, but a
refit re-colours every tile already on the console, so `fit_or_keep` keeps the
previous palettes until a fresh fit is clearly better. Cheap uploads are the
one place this hardware is kinder than the Neo Geo, where a full
palette upload costs more than a blanking interval affords and the player
needs an epoch scheduler to spread it out.

The fit runs in three steps: split the frame's cells into two groups by mean
colour, choose 16 entries for each group from the colours its pixels
actually contain, then let every cell pick whichever of the two palettes
quantises it with less error. Choosing entries from colours that occur
rather than from arbitrary grid points is the same choice the Neo Geo baker
makes, and for the same reason: a palette slot spent on a colour the content
does not contain is a slot wasted.

#### `_fit_tables`

Fit each palette to the cells currently assigned to it.

Entry zero of the second palette is held at black rather than fitted. VDP
register 7 selects the border colour from that palette, and it defaults to
entry zero, so refitting it every frame made the border flash whichever
film colour landed there. The same entry also shows through any cell whose
pattern is entirely index zero under that palette, which put stray
rectangles of the border colour inside the picture.

It costs nothing measurable. Black is almost always in a frame's palette
already, and this palette carries a small minority of the cells, so
reserving the entry moved the error by 0.00% across the frames it was
measured on.

#### `_Mapping`

Draw every pixel of a cell through its palette, dithered between two
entries.

A pixel takes its nearest entry, or the runner-up for a share of the
cell's pixels set by how far along the segment between the two its colour
projects, through the same `fmvcore.dither` every player of the family
uses: an 8x8 Bayer field over the tile, so a tile still quantises alike
wherever it lands. A pair that does not bracket the colour never mixes.
The colour it starts from is the lattice colour after the 4x4 dither,
which keeps one path for both consoles. A pixel's answer depends only on
its lattice colour, so the nearest entry, the runner-up and the share are
worked out once per colour and looked up per pixel.

On the Master System that colour is nearly always an entry already, so
the picture stays the one the 4x4 dither gives. On the Game Gear the
lattice step is a sixteenth of a channel, too fine for its dither to
survive the snap to 32 entries, and this mix is what carries the dither
to the screen. Blurred error, four seconds a film, before and after:

| Film | Master System | Game Gear |
|---|---|---|
| Synthetic | 0.02545 to 0.02517 | 0.03605 to 0.03503 |
| Dance | 0.04245 to 0.04236 | 0.02983 to 0.02826 |
| Bird | 0.02097 to 0.02090 | 0.01691 to 0.01491 |
| Hong Kong | 0.03615 to 0.03613 | 0.02122 to 0.02118 |
| Sintel, regression window | level at 0.02416 | 0.00948 to 0.00944 |
| Popeye | 0.04216 to 0.04221 | 0.01923 to 0.01840 |

On the rendered sheet the flat 8x8 plateaus over faces, sky and
Popeye's red background break into dither. The golden frames, a noisy
synthetic gradient, moved from 0.04230 to 0.04276 and from 51,303 to
52,041 bytes, and were blessed again after that measurement.

Three other mixes were measured and dropped. Mixing from the source
colour scored 0.0175 on the Game Gear but scattered bright sparkles, and
on the Master System doubled the working-set error, 0.0056 to 0.0120,
because mixed tiles make worse stand-ins. Pairing the nearest entry with
the one whose segment passes closest scored no better and looked
noisier. The earlier share, the nearer radius over the sum of both,
mixed in runners-up of another hue and lost 3 to 5% on the synthetic
and Hong Kong films.

#### `_assign`

Send every cell to whichever palette quantises it with less error.

Splitting cells by mean colour once and fitting each half is a first
guess, not an answer: a cell's mean says little about how well sixteen
particular entries cover its pixels. Alternating assignment and refitting
is Lloyd's algorithm over the two palettes, and it is where most of the
per-cell error can actually be recovered.

#### Choosing a cell's palette on the Master System

`Lattice.palette_by_blur` makes `_Mapping` hand each cell the palette whose
drawn pixels, blurred on linear light with `fmvcore.colour.blurred_oklab`,
sit closest to the blurred source cell. Nearest-entry error ignores what
the dither draws, and summing the error of the pixels actually drawn is
worse still, mean 0.7% and Hong Kong 4.7%, because it counts every
dithered pixel as loss. Blurred, it cut the Master System's Sintel window
by 17% and Hong Kong by 13%, and the sheet lost a lattice of white dither
dots across dark walls. The Game Gear tied, -0.8% to +2.4%, with sheets
that could not be told apart, so it keeps nearest-entry error. The keep
decision in `fit_or_keep` still compares nearest-entry error, the number
`PALETTE_KEEP_MARGIN` was swept on.

#### `_paired`

Order the second palette's free entries to match the first's, by least
total distance, through `matching`, a pairwise swap search run a fixed four
passes. A resident tile is stored as indices and drawn through whichever
palette its new cell takes, so with matched order a tile uploaded for one
palette stands in for a cell of the other with near colours. The backdrop
entry and the menu's four never move. Worst clip +0.12%, Master System
Sintel -13% and Hong Kong -2.1%, the Game Gear -0.6% to +0.1%.

Matching each fresh table to the previous one across a refit was measured
too, and rejected: Sintel improved 17% on both consoles and Hong Kong lost
8 to 12%, with the reuse dial searched on both trees. It acts only through
resident reuse, which helps a fade and costs a busy static scene.

#### `migrated`

`Lattice.migrate_entries` lets `choose_entries` move its weakest medoid,
the one whose cluster loses least if it goes, into the cluster with the
largest error, up to ten rounds, keeping a round only when the total
falls. It is the utility migration of enhanced LBG. On the Game Gear,
whose groups hold far more colours than 16 slots, it lowered error on all
six clips, 0.2% to 5.0%, and the dance sheet lost its grey blocks in the
crowd; on the Master System, whose 64 colours rarely overflow a palette,
it measured 0% to +5%, so only the Game Gear uses it.

Across the regression set the three together move the Master System from
0.0199 to 0.0587 blurred error to 0.0202 to 0.0377, Sintel -37% and
Hong Kong -8%, with popeye +1.3% the worst clip, and the Game Gear 0.8% to
3.4% lower on every clip. Timed back to back on the same machine, the
six clips bake in 20% more time on the Master System and 72% more on the
Game Gear, where the migration refines medoids again each round; the
picture outranks bake time, so that is the trade taken.

### [`smsggmedia/pattern.py`](smsggmedia/pattern.py)

Pack 8x8 four-bit tiles into the VDP's pattern format, and build name
table entries.

A Mode 4 pattern is 32 bytes: eight rows of four bytes, one byte per
bitplane, so a pixel is four bits spread across the row's four bytes. Bit 7
of each byte is the leftmost pixel. 512 patterns are addressable through the
9-bit index in a name table entry, and 512 times 32 is exactly the 16 KB of
VRAM, which is the constraint the whole project is built around.

A name table entry is `---pcvhnnnnnnnnn`: nine bits of pattern index, then
horizontal flip, vertical flip, palette select and priority. Both flips are
free here, unlike on the Neo Geo where the equivalent lever measured as
worthless, so flip canonicalisation is worth measuring here rather than
taking that verdict as given.

The bit order within a plane byte is the one place a wrong reading would not
raise. It shows instead as every 8-pixel cell being mirrored left to right,
which is unmistakable on a rendered frame and is checked there.

### [`smsggmedia/placement.py`](smsggmedia/placement.py)

Decide which VRAM slot every cell of a frame draws from.

A cell either reuses a pattern the console already holds or gets a fresh one.
Fresh patterns may only go to slots no displayed cell still points at, so when
there are more of them than free slots, cells share tiles, `sharing`. A cell
never keeps a tile from an earlier frame it did not match.

`place` runs in this order. Residents are matched, and one whose drawn tile
looks worse here than its plain tile did is refused, `_still_good`. The rest
share the free slots. A tile they need can carry the name of a resident whose
dots were redrawn for an older palette. When that resident looks worse than
the name promises over the cells it would serve, on average,
`_relabel_spoiled` files it under the pixels it really draws and the tile is
sent again. Without that, one frame of a fade in the Sintel trailer showed a
reddish checkerboard on the Game Gear. The tiles about to be sent are then
drawn again, `refined`, and last every cell that did not get its own tile takes
the closest one available, `closest_standins`.

#### `refined`

Every tile about to be sent goes through the core's dot search, `fmvcore.dots`,
which moves single pixels between palette entries until the tile looks closest
to the film after the blur, over all the cells it serves. An ordered dither
decides each pixel alone and errs the same way everywhere; this one balances
its own errors.

`Lattice.dot_weight` is how much a pixel's own error counts beside the blur.
Swept on five films over six seconds: 0.01 on the Master System, where 0.1 cost
Popeye 10% and Hong Kong 7% of blurred error, and 0.1 on the Game Gear, whose
palettes hold closer colours and where less weight only adds noise. A weaker
`--dither` raises the weight by the same factor, and `--dither 0` skips the
search.

The working set keeps both tiles of a slot: the plain one it is matched by,
and the drawn one the console holds.

#### `closest_standins`

A cell without its own tile may point at any tile of this frame or at one still
on screen, through its own palette. It takes the one that looks closest after
the blur, with a tenth of the per-pixel distance added so that a flat cell
prefers a flat tile over a dither of the same light. A weight of 0.4 raised
blurred error 3 to 5%. The rule replaced four guards, one against each way the
older merge could go wrong: slots split between palettes by demand, a rescue
for cells badly wrong, slots moved from one palette to the other, and a switch
allowed only when two measures agreed. Choosing by the look of the result
needs none of them, and leaves fewer cells badly wrong than they did.

#### `within_ceiling`

Drop the patterns fewest cells asked for, when a frame wants too many.

Demand is the count of cells a representative serves, so the patterns
that survive are the ones covering most of the screen. A cell whose
pattern was dropped is reported unplaced and keeps what it already
shows, which is the same degradation the working set uses when slots run
out, applied here to bandwidth instead.

#### `reuse_residents`

Point every cell the console can already draw at the slot holding it.

A resident pattern is palette indices, so what it looks like this frame
depends on this frame's palettes. Its appearance is therefore recomputed
against the current CRAM rather than remembered, and a cell is matched
only against residents rendered under the palette that cell chose.

### [`smsggmedia/rate.py`](smsggmedia/rate.py)

Choose the frame rate a film can actually hold, by measuring it.

A frame is transferred one chunk a field and the previous picture stays up
until it finishes, so a rate the content cannot sustain does not play fast and
rough. It plays slow and uneven, and the unevenness is what a viewer notices
at a cut. The search lives beside the fidelity searches in `tune` and shares
their sampling and scoring, but decides on time rather than on error.

#### `pick_rate`

Take the fastest rate most of the film can actually hold.

Not the rate that scores best, but the fastest one whose typical frame
finishes inside its slot. The median decides rather than a share, because
a long tail is normal on any footage with cuts and a share threshold then
drives every clip to the slowest candidate: at 75% every clip in the
regression set chose 3 fps, including two that pace evenly at 8.

A frame that overruns holds the previous picture, so a nominal rate the
content cannot sustain does not play fast and rough. It plays slow and
uneven, which is worse to watch than a lower steady rate.

It samples less than the fidelity searches do. Pacing is a property of the
typical frame rather than of fine detail, and the search re-decodes once
per candidate, so the sampling is what the bake time is spent on.

Candidates are tried fastest first and the search stops at the first that
holds, because a slower one cannot be preferred once a faster one keeps
time. When nothing holds, the slowest wins: the unevenness only grows with
the rate.

### [`smsggmedia/replay.py`](smsggmedia/replay.py)

Replay a baked stream into a model of the console, and render what it shows.

This is the measuring instrument the project was missing. Capturing from an
emulator looked like the obvious way to see what a ROM draws, and it is not:
the recording drops frames and its rate does not lock to the emulated field
rate, so aligning a capture against the source drifts by tens of frames and a
best-match search over a wide window then invents matches rather than finding
them. That mistake is documented in the Neo Geo project's own drift tool, and
it reproduced here exactly.

Replaying the cartridge's own bytes has none of that. There is no timing, no
capture, and no alignment to get wrong: chunk N is frame N by construction.
What it cannot check is whether the hardware agrees with this model, which is
what an emulator and a real board are for.

The machine starts in the state the player's screen reset leaves it, not in
a state of all zeros. The difference is the whole of the band defect: the
rows outside the picture are never written by the stream, so what they draw
is decided entirely at boot, and a model that boots differently from the
player is blind to anything that happens there.

#### `framing`

Every visible pixel the picture does not cover, as one flat list.

The stream never addresses these cells, so nothing about them changes as
the film plays and any light here is light the player put there. That
makes the measurement a constant rather than a budget: the answer is
zero, and any other answer is the defect.

#### `frames_of`

Cut a packed film back into the chunk each field reads. The end of the last
bank is padded with zeros, and a zero is also an empty chunk, so everything
after the last chunk that holds something is dropped: a film that ends on idle
fields loses only those.

### [`smsggmedia/schedule.py`](smsggmedia/schedule.py)

Choose which frame to show next by the clock, so the picture keeps time.

A frame occupies at least its slot of fields and more when its transfer needs
more. Encoding the decoded frames one after another therefore let every
overrun accumulate: on a twenty second cartoon the last frame landed eight and
a half seconds after its moment in the source, and the on-screen picture
was further from the source than its own frames were.

So the next frame is not the next one decoded. It is the decoded frame whose
moment is nearest the field it will appear on if it fits its slot. A frame that overran is
followed by a later one, the frames in between are never sent, and the film
never runs behind the source by more than the transfer in progress.

The first frame is the exception. Nothing is on screen yet, so it may need
many fields to arrive, and counting those against the film made it start
late, 0.42 s on the cartoon in the regression set. The clock starts when the
first frame is up instead: the fields it took beyond its slot are a lead-in,
reported as `lead`.

#### `due_at`

The decoded frame whose moment is the field a slot starting here ends on.

A frame is padded before its chunks, so it appears on the last field of
its slot. Picking the frame for the slot's first field showed every frame
a slot late, half a second at 3 fps.


Seek points. With `keyframe_every` set, the first frame and then one frame
per interval of film time is a keyframe, and its index goes in `keys`. A
keyframe must draw correctly after the player has cleared VRAM and both name
tables, and also when it is reached by ordinary playback, without disturbing
the frame on screen. The encoder therefore keeps its working set and the
protection of slots on screen, re-uploads every resident pattern the keyframe
uses, which rewrites identical bytes during ordinary playback, drops every
pattern the keyframe does not use, and writes every name table cell for the
keyframe and the frame after it. A keyframe keeps the per-frame upload cap: lifting it asked for more
patterns than the slots beside the frame on screen could hold, and left
cells unplaced on every film in the regression set. The
oracle test replays from each point after a reset and requires the same
picture as continuous play from the field the keyframe closes on.
### [`smsggmedia/scout.py`](smsggmedia/scout.py)

Find the passage of a film that encodes best, which is the largest lever.

Every encoder setting measured on this project moves the result by single
digit percentages. The choice of passage moves it far more: the same forty
seconds of one film needs 50 banks from a quiet stretch and 89 from a busy
one, because cost is driven by how much changes between frames rather than by
any parameter. Picking the window was the one decision with no tooling behind
it, so it was being made by hand.

The scan is a profile followed by a slide. Short probes are encoded at a fixed
stride across the film, which costs one decode of a small fraction of it, and
the windows are then ranked by averaging the probes that fall inside each one.
That separation is what keeps it affordable: probing is linear in film length
and the ranking is free, so asking for a different running time re-ranks
without re-probing.

The numbers it reports are estimates from samples, not a bake. A window it
likes still has to be baked, and the baker remains the thing that decides
whether a film fits.

### [`smsggmedia/sharing.py`](smsggmedia/sharing.py)

Draw the fresh cells of a frame with as many tiles as there are free slots.

With room for every distinct tile, each cell keeps its own. Otherwise the cells
are grouped by how they look after the blur, never across palettes, because a
tile draws through the palette of the cell that shows it. The group with the
widest spread is split in two until the slots run out, along the direction in
which its cells differ most, and the groups then settle by moving each cell to
the nearest centre. Splitting the widest group gives a palette the slots its
cells need without sharing them out beforehand.

A group's tile is drawn from the mean light of its cells through the palette
and its dither, so it is a picture of the whole group and not one member lent
to the others. An older version lent a member, chosen as medoid; the film's
detail then depended on which cell happened to be picked, and cells of a face
took pieces of a wall. Cells move once more to the tile that looks closest
once drawn, three rounds at most.

Chroma weights of 1.5 and 2 in the comparison lowered colour error and cost
structure and the worst cells, so colour and lightness weigh the same.

### [`smsggmedia/sight.py`](smsggmedia/sight.py)

A frame as the encoder judges it: its linear light, its cells, and each cell
after the family's blur, in Oklab. The blur runs inside the cell, mirrored at
its edge, so a cell can be compared with a tile without knowing its
neighbours. Two phases of one dither look alike here and differ in most pixels.

`distance` is the root mean square Oklab gap over a cell, the one scale every
comparison of placement and the error report share.

### [`smsggmedia/target.py`](smsggmedia/target.py)

What differs between the consoles a cartridge is baked for, as one profile.

A target names its picture size in cells, its levels per colour channel, how
many bytes a CRAM entry takes, the run kind that closes a field, the header
region and the file extension. The Master System profile is 32 by 24 cells,
four levels, one byte an entry and close kind `0x05`. The Game Gear profile is
20 by 18 cells, the 160 by 144 the panel shows, sixteen levels, two bytes an
entry and close kind `0x07`, so the replay and the oracle both read the run's
size from its kind rather than from a flag. Every module that differs between
the two reads the profile, and nothing branches on a console name.

### [`smsggmedia/lattice.py`](smsggmedia/lattice.py)

The grid of colours a target can show, the CRAM bytes for an entry, and the
quantiser onto it. It is the one colour codec for both consoles: the Master
System and the Game Gear differ only in the number of levels a channel holds.

A lattice is a number of levels per channel. The Master System has 4, 64
colours, a CRAM entry of `--BBGGRR` in one byte. The Game Gear has 16, 4096
colours, an entry of `----BBBB GGGGRRRR` in two bytes written low byte first.
A colour index packs red in the low bits, then green, then blue, so on both
consoles the index is already the CRAM value; `cram_bytes` chooses the width
and `from_cram` reads it back. A level maps to 8-bit intensity by scaling
across the full range, which puts the Master System's four levels at 0, 85,
170 and 255 and the Game Gear's sixteen a seventeenth apart. Read from
Charles MacDonald's VDP documentation and SMS Power's palette page; the
citations are in the design notes.

Palette fitting, tile scoring and placement all take their Oklab table from
the lattice the frame was fitted on, so "close" means the same thing on both
consoles. The table is built once per lattice and chroma weight and cached
read-only: 4096 entries cost nothing to keep and a lot to rebuild every frame.

A sixteen-level fit costs the same as a four-level one, 0.12 s for a noisy
160 by 144 gradient on an M-series Mac, because the fit works on the colours
present in the frame, never on the whole lattice. On that gradient the mean
absolute error fell from 22.3 to 14.2.

Distance is measured in Oklab rather than in RGB, for the same reason the
Neo Geo baker does it: a metric that agrees with the eye is what lets
palette fitting, tile assignment and the fidelity number all mean the same
thing by "close".

#### `quantise_levels`

Round 8-bit RGB onto a grid of levels per channel, through `top`.

With no dither every pixel takes the level nearest its own value. Four
levels a channel leaves wide steps, and a pale gradient rounds to flat
plateaus that can change hue at the step: a grey-blue sky became blocks of
grey and pink on the cartoon in the regression set.

A dither compares a value's position between its two nearest levels with a
4x4 Bayer threshold, scaled by `dither`, so a value between two levels
becomes a fixed mix of both in proportion. With `by_light`, which the Master
System's lattice sets, the position is the value's share of the light
between the two levels rather than of the code values: the eye mixes the
pixels as light, and four levels a channel leave steps wide enough for the
difference to show. A grey of 42 sits halfway between 0 and 85 in code and a
quarter of the way in light, so by code it lit twice the pixels it should
and every dark and middle tone came out washed out. The Game Gear's sixteen
levels sit close; there the change measured within noise and one sheet lost
a colour, so it keeps the code value.
The side divides the 8-pixel tile, which keeps the pattern identical
wherever a tile lands and leaves tile reuse intact for flat regions. A
value already on a level is never moved, since the threshold stays inside
half a step. The strength is checked by `fmvcore.dither.check_strength`, the
family's one rule for it. It is judged on blurred error and on a rendered
sheet, never on per-pixel error, which scores any dither as loss by
construction.

#### `nearest`

Find each pixel's nearest lattice colour, measured in Oklab.

Rounding each channel separately finds the nearest colour in RGB, and that is
not the nearest colour in Oklab. The two disagree on more than half of all
pixels on real footage, and picking the Oklab-nearest cuts Oklab error by
about a third.

The baker rounds per channel anyway, because that measurement is circular:
the metric is Oklab distance and the alternative quantiser minimises Oklab
distance, so it wins on its own definition. Rendered side by side, the
perceptual pick turns a black burrow into saturated navy and dark red, which
is a large visible regression for a large metric improvement. At low
lightness the two chroma axes are ill-conditioned, so dark colours get hues
chosen out of numerical noise.

`nearest` is kept because the effect is worth being able to reproduce, and
it is not the default. The chroma weight reaches the decision here, which is
the only place it can change anything. It searches in chunks of pixels, so
the Game Gear's 4096 colours fit in memory.

#### `reuse_scale` and `reuse_contrast`

How the reuse dial reads on this lattice. A threshold is given in Master
System terms and multiplied by the square of the ratio between the two
consoles' colour steps, 1/25 on the Game Gear, whose step is a fifth as
wide, so the same dial means the same share of a step on both. The contrast
guard is 0.5 on the Game Gear's 4096-colour lattice and off on the Master
System's.

#### `floor`

The mean Oklab distance from each pixel to its nearest lattice colour: the
error no encoder can beat on this console. The capture comparison reports it
beside the measured error.

### [`smsggmedia/smscolor.py`](smsggmedia/smscolor.py)

The shape of the console's palette memory: two palettes of 16 entries, 32
bytes of CRAM on the Master System, and the RGB axis every frame carries. The
colour codec itself is `lattice`, so nothing about a colour lives here twice.

### [`smsggmedia/pacing.py`](smsggmedia/pacing.py)

The two sample rates and what every part of the replay costs in T-states.

`FULL` plays a sample about every two raster lines, 7,850 Hz, with 16 bytes
of picture between two of them; `HALF` plays one every four lines, 3,925 Hz,
with 32. Each names its run kinds, its low-pass cutoff and its costs. The
cycle constants are counted from the instructions in `src/replay.s`, and
`tests/test_samples_on_z80.py` holds them there: the built replay runs on a
Z80 and every sample must land within 12 T-states of the schedule.

A pace also carries the television it is for, `on`, and the time the player
needs after the picture, `player`: 850 T-states, or 1,240 once `with_menu`
says the film has one, because the player then also looks at the menu.

### [`smsggmedia/plan.py`](smsggmedia/plan.py)

Estimate, without baking, how much of a film fits at each candidate frame
rate, from the same probes the rate search scores. The error it prints is the
search's own, on sampled windows, so it ranks rates of one film and is not
compared with a bake's.

### [`smsggmedia/region.py`](smsggmedia/region.py)

The two televisions a Master System was sold for, as data: clock, lines in a
field, where the V counter repeats, and the rate at which a pixel is square.
Every other module takes a `Timing` and derives the field rate, the bytes a
field holds and the shape the crop follows, so PAL is one row here and never a
second path. The sources are in the binding numbers of
[AGENTS.md](../AGENTS.md); PAL's pixel shape is derived.

### [`smsggmedia/weave.py`](smsggmedia/weave.py)

Put the places for samples into a field's stream, and know when each plays.

A field is rewritten in four parts: a sample, the closing run, the picture
runs with a sample ahead of every segment, and the rest of the field, where
the player plays the samples left over once the picture is done. The run kinds
are `0x09`, one sample; `0x0A` and `0x0B`, picture with a sample every 16 or
32 bytes; and `0x0C` and `0x0D`, the samples of the rest, which follow the
end marker and name the raster line the first one waits for.

Every slot carries the T-state it plays at, counted from the interrupt. A film
is woven before its samples are chosen, because only then are those moments
known. A field that opens a bank starts 197 T-states later, so the weaving
follows the same packing the bank writer will use.

The pace's `player` is the time the player needs between the end of the picture
and the first sample of the rest. Swept on the whole ROM run on a model of the
console, 850 T-states measured best on both consoles, 21.9 dB on the Master
System and 21.8 on the Game Gear against 20.3 and 20.6 at 1,150, and at 550
the player arrived late and lost samples. The NTSC V counter counts lines 213
to 218 twice, as SMS Power's counter table lists it, so a rest that would
start on lines 217 to 224 plays a few samples in a row first: a wait on a
repeated line starts at the wrong one, which left a gap of 4,255 T-states.

### [`smsggmedia/samples.py`](smsggmedia/samples.py)

Turn a soundtrack into the level the chip should hold at each sample.

The soundtrack comes from the core's
[`fmvcore/sound.py`](../fmv-core-python/fmvcore/sound.py), which keeps a sound
track that starts after the picture on time, and through the core's
conditioning, which evens out the loudness. It is cut at 3.5 kHz, or 1.75 kHz
at the half rate, below half of the sample rate.

Samples are not evenly spaced and each level holds until the next, so taking
the soundtrack's value at each moment colours the sound. `solved` instead
finds the levels whose staircase, low-passed, comes back to the soundtrack.
The chip's output is never below silence, so the wave rides on a level that
follows its own envelope: quiet passages sit low, where the volume steps are
finest.

### [`smsggmedia/voices.py`](smsggmedia/voices.py)

Choose the volume write each sample makes.

A tone register of 0 or 1 holds a channel's output at one level, as SMS
Power's SN76489 page states, and sample playback on this chip rests on that.
Each channel then has 16 volumes 2 dB apart, and one write a sample moves one
channel, so the output is the sum of three. A beam search 48 states wide
follows the wanted level, each write costing the squared distance held for as
long as the sample lasts. In the console model three channels came out about
7 dB cleaner than one, and the owner preferred them by ear on both consoles.
Ties are taken in index order, never by `np.argpartition`, so every machine
bakes the same bytes.

### [`smsggmedia/soundtrack.py`](smsggmedia/soundtrack.py)

Play a film's soundtrack into the slots its picture leaves.

The sound is delayed by the fields the schedule holds before the first frame
completes, so it starts with the picture. The first three samples of every
seek point set channels 0, 1 and 2, because a jump silences the chip and the
search would otherwise count on volumes nobody set.

### [`smsggmedia/psgplay.py`](smsggmedia/psgplay.py)

Play a baked stream's samples back as sound, so a bake can be heard without a
console.

It reads the stream as the player does, puts each sample at the T-state the
replay writes it, and holds the sum of the three channels until the next one.
A slow average is taken away, as the console's coupling capacitor does. It is
a model, so it hears what the stream asks for, never the analog stage of a
real console, and the console stays the verdict.

### [`smsggmedia/stepdown.py`](smsggmedia/stepdown.py)

Step a bake down until it fits the cartridge.

The dials already size each frame to the bank ceiling, so most films fit at
the rate they settle on. When one does not, `cartridge.bake_to_fit` walks the
rungs below that: half the sample rate at the settled frame rate, because a
duller sound is a smaller loss than a slower picture and frees about 60 bytes
a field; then every slower candidate rate at the half sample rate; then the
slowest without sound. When a half-rate rung fits, the same dials are baked
once more at the full rate, which is kept if it fits too: a slower picture may
have left the room. With `--fps` given, only the half sample rate is tried. Each rung re-settles denoise and reuse
at its own rate and bakes in full. `fmvcore.ladder.first_fit`, the search the
Neo Geo player uses for its tiers, finds the best rung that fits while baking
as few as it can, and each rung is baked at most once. A frame rate given with
`--fps` never drops frames: past the half sample rate the bake refuses with
the shortfall instead.

`coarsened` runs before any slower rate is tried. A bake with a measured reuse
that overruns the cartridge is baked again at each coarser candidate in turn,
up to 0.008, at the same rate. A slower rung has more room per frame, so the
reuse search there spends it on a finer threshold, and the sampled windows
underestimate the film: without the retry the Sintel trailer fell from 12 fps
to 3 fps in 47 of 62 banks, where 6 fps at 0.008 fits in 57. A reuse given
with `--reuse` is never retried.

### [`smsggmedia/stream.py`](smsggmedia/stream.py)

The command stream the on-cart player replays.

A frame is a list of writes, each one a destination and a run of bytes. The
player sets the VDP address once per run and then streams the payload
straight out of ROM, so a run costs one address setup regardless of length.
Consecutive patterns land in consecutive VRAM addresses, so a batch of new
tiles merges into a handful of long runs rather than one run apiece.

The stream is cut into chunks, one per field, and no chunk exceeds the
measured per-field budget. Pattern and name table runs are copied at 30
T-states a byte, which the VDP accepts during the active display too, and they
only touch slots and a name table the screen is not showing, so a chunk may
run on into the picture without anyone seeing it. The closing run is the
exception: it writes the palettes and flips the name table, so it must land in
the vertical blank. `defer_closes` moves it to the start of the next field's
chunk, the player reads the V counter before it and copies its 32 bytes, 64 on
the Game Gear, at
the 16 T-states blanking allows, and the first chunk of each frame keeps
room for it.

Runs are dispatched from a one-byte kind through a short chain of
comparisons. There is no general-purpose compressor here on purpose: a
per-frame payload is far too small for a block matcher to amortise a window,
which the prior art on this platform measured directly.

#### `encode_chunks`

Pack a frame's writes into per-field chunks inside the budget.

`reserve` bytes are left free in the first chunk only. That is the chunk
`defer_closes` hands the previous frame's closing run to, and no other
chunk ever receives one.

#### `defer_closes`

Move every frame's closing run to the start of the next field's chunk.

The closing run writes the palettes and flips the name table, and it is
the one run that must land in the vertical blank: the copy into the
palettes runs at 16 T-states a byte and the flip must not split a field.
The player starts each field's chunk at the top of the blank, so a
closing run placed first is always inside it, while one left at the end
of a long chunk would arrive during the picture. The last frame gets a
chunk of its own to carry its closing run.

#### `pace`

Stretch a frame to occupy a fixed number of fields.

The player draws one chunk per field, so without this a cheap frame
appears sooner than an expensive one and the film runs at whatever rate
its content happens to cost. Padding with empty chunks costs one byte
each and makes playback match the rate the film was decoded at.

A frame that already needs more fields than the target is left alone.
Dropping its work to hit a deadline would be the encoder deciding to
show a worse picture than the one it was asked for.

### [`smsggmedia/tablewrites.py`](smsggmedia/tablewrites.py)

Turn uploads and name table changes into the fewest, longest runs.

Every run costs a header in the stream and an address setup in the player, so
writes to consecutive addresses are folded into one run, and a single unchanged
entry between two changes is rewritten when that joins them.

#### `fill_gaps`

The changed cells, plus single unchanged ones that join two runs.

A run spends four bytes on its header and an entry two, so rewriting one
unchanged entry between two changes makes the frame smaller and spares
the player an address setup. Only cells whose entries sit at consecutive
addresses are joined.

### [`smsggmedia/tune.py`](smsggmedia/tune.py)

Choose encoder settings by measuring them, rather than by guessing.

Two dials are decided per bake, because where each one belongs is a property
of the footage rather than of the console, and a constant tuned on any one
clip is wrong for the next. Both defects that reached the owner arrived this
way.

Denoising trades detail for pattern slots. Too little and film grain mints a
fresh tile for a region that did not really change; too much and the picture
loses the detail those tiles were being spent on. Three fifteen-second windows
of the same film each preferred a different strength, with an 8% spread
between the best and the worst pick.

The reuse threshold decides how close a resident pattern must be before a cell
draws it instead of minting a new one. Measured across six clips of different
kinds it helps three and hurts two, so it is the same kind of decision. It
became urgent once the picture filled the raster: 768 cells share the same 383
pattern slots that 576 used to, and a threshold loose enough at 576 lets cells
latch onto residents that merely resemble them, which floods the picture.

Selection is on error subject to a byte ceiling, never on error alone. The
cartridge is the binding constraint and the per-field budget is not, so a
setting that scores marginally better while spending far more bytes buys a
fraction of a percent of fidelity and costs the film half its running time. A
candidate over the ceiling cannot win, and when nothing fits the cheapest one
does, which leaves the caller to report an honest shortfall.

Which error, though, is the whole difficulty for reuse. Total displayed error
is dominated by palette quantisation, which no threshold can affect, so it
barely moves while the picture is destroyed: on one frame the working set
replaced a face with a flat wash and the total shifted by 0.006. Charged
against the fitted palettes instead, the same substitution moves 0.0060 to
0.0033. Reuse is picked on the working-set number, because that is the part it
owns, and on its 90th percentile across frames rather than its mean: a cut
changes everything at once, and a threshold that wins on the average can
smear that one frame badly enough to be the thing a viewer remembers.

The reuse candidates stop at the default, `bake.DEFAULT_REUSE`, 0.008. A
candidate looser than that only ever won on bytes: when the cartridge's room
per frame was too small for the rest, it was the one that fitted, and a bake
that fits never reaches the step-down ladder, so the picture paid for the
frame rate. On the Sintel trailer that bake put olive, teal and blue 8 by 8
cells in the snow, and every one of them was a resident reused at 0.016:
merging, stand-ins and held cells added none. Damaged cells a frame fell from
78 to 1.4 on Sintel, 215 to 36 on Hong Kong, 299 to 23 on Popeye and 224 to 74
on the dance at 0.008. Raw, blurred and to-source distances of the match all
overlap between damaging and harmless reuse, so no guard on the match
replaces the bound. Now such a film overruns the cartridge and the ladder
lowers the rate.

Both searches treat scores within `SCORE_TIE` of the best as a tie that the
cheapest candidate wins. Two settings a percent or two apart are measuring
noise, while the dearer one mints more tiles than a frame has free slots and
merges them into the wrong ones, which is a visible defect the mean hides.

Denoise is picked on the replayed picture against one reference decoded with
no denoise at all, blurred alike on both sides. Scored against its own
filtered input, a stronger filter always looked easier to encode and won by
construction.

Sampling is by contiguous windows rather than by scattered frames. The
encoder's economy is reuse of what is already resident, so unrelated frames
would show almost none of that reuse and would rank the candidates on a
machine that does not exist.

#### `decide`

Take the best that fits, or the cheapest when nothing does.

Staleness is a tolerance rather than a veto. A cell the encoder could not
place keeps the previous frame, which is the designed graceful
degradation, and a handful of those across a window is invisible. Treating
any at all as disqualifying picked the loosest threshold in the set on one
clip, because it was the only one that reached zero, and its working-set
error was three and a half times the winner's.

#### `pick_reuse`

Score every threshold on one decode and take the best that fits.

Runs after denoise is settled, on frames decoded once at that strength,
because the threshold does not change what comes out of the decoder and
re-decoding per candidate would cost the search five times over.

Staleness is bounded rather than forbidden. A cell the encoder could not
place keeps the previous frame, which is the designed degradation, and a
fraction of a percent of them is invisible while several percent is a
smear on motion. The error number barely registers either, so the share is
carried separately and gates the pool the search chooses from.

### [`smsggmedia/vdptiming.py`](smsggmedia/vdptiming.py)

Measure the spacing between VDP port writes in the code that shipped.

The rule it enforces is the one hardware constraint no emulator here can see.
Sega's documentation requires 29 T-states between data-port accesses during
the active display and 16 during blanking. Below that the real VDP drops the
write and the picture shreds, while every check in this project reports it as
perfect.

The player copies pattern and name table runs at 30 T-states a byte. Only the
closing run, the palettes and the name table flip, copies with back-to-back
`outi` between the labels `fmvcopy` and `fmvdone`, 16 T-states apart, which
is legal because the code falling into that block reads the V counter and
compares it against both ends of the blanking window first. Inside that block
the floor is 16; everywhere else it stays 29, and an address setup on a path
into the block must follow the guard, with no label in between.

It has cost one shipped defect already. Unrolling a transfer loop that wrote
during the active display took its writes from 26 cycles to 16, measured 1.3%
faster, passed the replay oracle and a cadence measurement, and was destroyed
on a console. The unrolled copy here is the same instructions made legal by
where they run, and `test_replay_on_z80.py` runs the built replay with the V
counter held at chosen lines to prove no byte escapes the window.

The listing is read and walked by
[`fmvcore/sdccz80.py`](../fmv-core-python/fmvcore/sdccz80.py) and
[`fmvcore/writetiming.py`](../fmv-core-python/fmvcore/writetiming.py), which
take the cycle counts from the assembler and follow every branch, call and
return. An `outi` at a label starting with `fmvsound` writes a
sample to the PSG and is no VDP write, though its port sits in a register the
walk cannot read. This module holds what is the Master System's: the VDP ports, the 29
and 16 T-state floors, the guarded blank copy, and which listings the build
produced.

Control-port pairs are held to the active-display floor everywhere, guarded
block or not. Sega's documentation gives 29 T-states for VRAM, CRAM and
registers alike, and the project binds the documented figure over any looser
one, so the two bytes of an address setup are spaced like data writes.

#### `check_program`

Measure every interval between VDP writes across the whole program.

A write followed by a return is followed, at runtime, by whatever the
caller does next, and a call reaches the callee's first write. Walking
the listings one at a time stopped at both, so a control write four
T-states before a `ret` was never measured against the caller's next.

#### `unguarded_setups`

Control writes on a path into the blank copy without the V counter guard.

The copy writes a byte every 16 T-states, which is legal only in the
vertical blank, so the block of code that leads into it must read the V
counter and compare it against both ends of the window before it sets
the VDP address. A block leads into the copy when it falls through to
the copy's label or branches to it; a label starts a new block, because
another path could jump there past the guard.

#### `built_listings`

Every listing the last build of one console produced for a source that still
exists: `build/` for the Master System and `build/gg/` for the Game Gear,
whose own sources in `src/sms/` and `src/gg/` count beside the shared ones.
Each console is checked on its own run, so a stale Game Gear listing is never
read while timing the Master System.

The build directory is not cleaned between builds, so it accumulates
listings for files that have since been deleted. Checking those means
gating on code nobody ships, which is how this check first reported
thirty-one violations in a module that is not in the repository.

#### `stale_listings`

Listings older than the source they were assembled from.

A failed or partial build leaves the previous listing in place, and
measuring it would pass code that is not the code being shipped.

### [`smsggmedia/verdict.py`](smsggmedia/verdict.py)

The figure the summary ends with: the finished stream replayed, at most 60
frames spread over the film, each against the same source frame decoded with no
denoise, by the core's blurred error. It reads the stream that ships, so it
cannot flatter a setting the way an encoder's own score can.

### [`smsggmedia/workingset.py`](smsggmedia/workingset.py)

What lives in VRAM right now, and what it costs to change that.

This module has no counterpart in the Neo Geo baker, and it exists because
of the one difference between the two machines that shapes this player. That machine holds every
tile the film needs resident in character ROM, so its player writes tile
numbers and never moves a tile. Here, 512 patterns of 32 bytes is exactly
the 16 KB of VRAM, so the dictionary cannot be resident and has to be paged
in while the film plays.

Two rules keep the picture whole while that happens.

A pattern is never written into a slot the displayed name table still points
at. A frame takes several fields to transfer, so a partly-transferred frame
is on screen the whole time, and overwriting a slot under a cell that still
references it corrupts that cell until its entry catches up. Allocation
therefore takes the set of slots the previous frame committed and treats
them as untouchable.

When no slot is free, the pattern is reported unplaced rather than forced
in. The caller leaves those cells showing what they already show, which
degrades a busy frame slightly instead of tearing it. That is the same
choice the Neo Geo baker makes when its dictionary fills.

The low slots are withheld from allocation. Nothing writes name table
entries for the rows above and below the picture, so those cells keep the
pattern the player left there at boot, and the film must not be able to
reach it. One slot out of 384 buys a band that stays black; without it the
first frame that has no uniformly-background cell hands its lexicographically
smallest tile to slot zero and paints it across both bands.

#### `match_residents`

Point each cell at a resident close enough to reuse, or `UNPLACED`.

This is what makes the working set worth having. Without it every frame
re-derives its own representatives, so a region that did not change still
mints a new pattern and pays 32 bytes to upload something the console
already holds. Matching against what is resident turns a still background
into no traffic at all.

Distance is the mean squared difference per Oklab value, a third of the
per-pixel figure, so the threshold means the same thing whatever the cell
size.

On the Game Gear a resident may not stand in for a cell when it keeps less
than half of that cell's spread of lightness, `contrast`. Without it the
Game Gear demo was a patchwork of flat 8 by 8 blocks in every dark area: a
flat tile sits within a small Oklab distance of a dimly textured cell, the
working-set error the reuse search scores moved by less than its 5% tie, so
the search took the cheapest threshold and the texture went. With the guard
the blocks are gone; the demo window grows from 22 to 28 banks and its error
falls. The Master System does not take the guard: its four-level dither
already gives nearly every tile texture, the rendered sheets looked the
same with and without it, and it would have cost that bake 5 more banks.
The threshold itself is scaled per console too, see `Lattice.reuse_scale`.

#### `redraw`, `drawn` and `plain`

A slot has two tiles. The plain one is what the palette dither gave, and it is
the key a later cell is matched by, because the same film cell gives the same
plain tile again. The drawn one is what the console was sent. Matching on the
drawn tile would make every still background mint a new tile each frame, since
a cell never comes out of the palette dither looking like a refined one.

## The scripts

### [`scripts/check_vdp_timing.py`](scripts/check_vdp_timing.py)

Check VDP write spacing in the code the last build actually emitted.

Run after `make rom`, from the repository root:

    uv --project tools run python tools/scripts/check_vdp_timing.py --target sms
    uv --project tools run python tools/scripts/check_vdp_timing.py --target gg

Exits non-zero on any pair of VDP writes closer together than the active
display allows. A pair of control-port writes is held to the same floor.
`make timing` and `make timing TARGET=gg` run the same thing.

### [`scripts/check_rom.py`](scripts/check_rom.py)

Hold a built cartridge's header to what the console checks: a whole number of
16 KB banks, `TMR SEGA` at `0x7FF0`, the console's region nibble, and a
checksum that matches the body. The extension names the console. A header that
declares more than 32 KB is refused rather than checked, because the wider
checksum range has not been confirmed against a built ROM.

### [`scripts/rom_gate.sh`](scripts/rom_gate.sh)

The ROM gate, as one script CI and the release both run, so the release can
never check less than CI does. It bakes a generated clip for both consoles,
builds the example game from each bundle, with and without the menu, analyses
the C for both, times both builds, runs the player on a Z80 against both ROMs,
and checks both headers.

### [`scripts/compare_capture.py`](scripts/compare_capture.py)

Compare an emulator capture with the film it was baked from, field by field.

Record the ROM first, windowed and without sound, then run from the repository
root:

    mednafen -video.fs 0 -sound 0 \
        -qtrecord.w_double_threshold 0 -qtrecord.h_double_threshold 0 \
        -qtrecord /tmp/run.mov build/smsggmedia.sms
    uv --project tools run python tools/scripts/compare_capture.py \
        --capture /tmp/run.mov --source film.mp4 --start 60 --json /tmp/report.json

A Game Gear capture takes `--target gg`. mednafen records the Game Gear's
160 by 144 panel, so the oracle's fields are cut to the raster's columns 48
to 207 and lines 24 to 167 before they are compared, the source is decoded
at the panel's size, and the floor is the Game Gear's 4096 colours.

It replays the baked stream to know what each field should show, proves the
capture shows exactly that, and then judges the oracle against the source at
the field rate. Exits 1 when the capture does not match the stream, because
every other number would then describe a different ROM.

Pass `--lead` the `lead_fields` from the bake report. Those fields carry the
first frame while it is still arriving, with silence under them, and the film
starts after them.

#### `write_sheet`

Three fields and the source beside the middle one.

The fields are the worst mixed one between its neighbours, or, when no
field is mixed at all, the finished frame furthest from the source
between its neighbours. A sheet of the first frames of a film with
nothing mixed would show only the black the player boots into.

### [`scripts/make_demos.py`](scripts/make_demos.py)

Make the README's demo GIFs, one per console, from one window of a film.

    uv --project tools run python tools/scripts/make_demos.py \
        sintel-demo.mp4 --duration 6 --out readme

Both consoles are baked from the same window with the same flags, and any
flag the script does not know is passed to both bakes. Each GIF frame is what
the replay oracle shows at the end of one film slot of that cartridge's
stream, the picture alone, at the frame rate the bakes settled on. A slot that
brought no new picture shows the one before it again, as the console does, and
both GIFs are cut to the shorter film, so frame n shows the same moment in
each. A bake that
settles on a different rate per console is refused. The GIF palette is built
from the exact colours the frames show, because `palettegen` moved some of
them by a level even with 136 colours in use; a demo of more than 256
colours is refused rather than rounded.

A headless mednafen capture of each demo cartridge matched its stream pixel
for pixel on every field from the first picture to the last, 352 on the Master
System and 351 on the Game Gear.

### [`scripts/menu_art.py`](scripts/menu_art.py)

Write `include/fmv/menuart.h`, the menu's seven fixed tiles, from the core's
glyph art: the top edge, the panel, both bar caps, the filled and empty bar
and the knob, each a 4-bitplane tile in the menu's palette entries.
The player compiles the header in; the script runs on the host, because the
toolchain image has no Python packages. `tests/test_menu_art.py` fails when
the committed header differs from what the art generates, so a change to the
shared art reaches this player through one command.

### [`scripts/render_psg.py`](scripts/render_psg.py)

Write a baked film's sound as a mono WAV through `smsggmedia.psgplay`. A
missing film is refused by name. It reads the stream the baker writes, such as
`build/film/sms/assets/movie.bin`, so what plays is what the cartridge carries.

### [`scripts/trace_vdp.py`](scripts/trace_vdp.py)

Run a built ROM headless under MAME and check every VDP port access it makes,
from power-on, against the documented floors.

The static walk in `make timing` charges a call into SMSlib its call cycles
only, so a library's own writes were never measured. This runs the cartridge
instead: [`scripts/vdp_trace.lua`](scripts/vdp_trace.lua) taps ports `$BE`,
`$BF` and `$7E` and writes each access with its frame, the V counter, the
program counter and MAME's time, and the checks run in Python. Two accesses
in one frame must sit 29 T-states apart while the display is on and the
line is drawn, 16 otherwise; a palette byte or a name table flip must land
outside the drawn lines; nothing may write the data port between the two
control bytes; and nothing may write `$7E`, which reaches the PSG. The
display state follows register 1, so a reset with the display off is held to
the blanking floor. MAME's Mark III driver, `sg1000m3`, and its Game Gear
driver run a cartridge with no BIOS.

The trace is exact to the cycle. Over 300 frames of the Master System ROM,
273,348 accesses, every gap in the drawn lines is 30 T-states or more and
the guarded palette copy measures 16. Before the devkitSMS crt0 was padded,
it found SMSlib's address setup at power-on, 12 T-states between the two
control bytes, at program counter `$000F`. MAME is the instrument here, not
the witness of a picture: it settles when a write happens, which no
emulator's picture shows.

### [`scripts/fetch_clips.py`](scripts/fetch_clips.py)

Fetch the films the multi-clip gate bakes, and verify every one.

Run from the repository root:

    uv --project tools run python tools/scripts/fetch_clips.py

The files land in the directory the manifest names, which is ignored by git
and stays ignored. Nothing here is redistributed: the manifest holds a URL
the publisher operates, and the digests exist so a copy can be recognised
rather than trusted.

The download, its retries and its verification are
[`fmvcore/fetch.py`](../fmv-core-python/fmvcore/fetch.py); this script names
the films and the user agent. A download that does not match its digest is
deleted rather than kept. A
half-right file left on disk is worse than an absent one, because the next
run reports it as present and the gate then measures a film nobody chose.

## The tests

Helpers more than one test file needs live beside them as plain modules, never
as test files, so pytest collects nothing from them:
[`tests/z80vdp.py`](tests/z80vdp.py) and [`tests/replayz80.py`](tests/replayz80.py)
run the built ROM on a Z80, [`tests/lavfi.py`](tests/lavfi.py) makes a
generated clip and the arguments of a small bake,
[`tests/filmcases.py`](tests/filmcases.py) and
[`tests/filmz80.py`](tests/filmz80.py) bake a short film into the built ROM and
play it with buttons pressed, [`tests/screenz80.py`](tests/screenz80.py) reads
that console's screen back,
[`tests/tunecases.py`](tests/tunecases.py),
[`tests/bakeframes.py`](tests/bakeframes.py) and
[`tests/streamwrites.py`](tests/streamwrites.py) hold the frames, scores and
writes their suites share. A helper whose name starts with `test` would be
collected as a test, which is why the clip maker is `lavfi_clip`.

### [`tests/test_capture.py`](tests/test_capture.py)

Comparing what the screen showed with the film it was made from.

### [`tests/test_check_vdp_timing.py`](tests/test_check_vdp_timing.py)

The build gate that reads write spacing out of the compiled player.

The analysis is tested beside `vdptiming`. What matters here is that the gate
exits non-zero when it finds a violation, because a check that reports a fault
and returns success is worse than no check: it is a check everything passes.

### [`tests/test_clips.py`](tests/test_clips.py)

The clip manifest, and what happens when a file is not what it claims.

Films cannot live in this repository, so the repository carries their
identity instead and the bytes stay on whichever machine fetched them. That
only works if the identity is checked in code rather than printed in a README
nothing reads, and if a mismatch says what the file actually is rather than
just refusing it.

### [`tests/test_compare_capture.py`](tests/test_compare_capture.py)

One command compares an emulator capture with the film it was baked from.

### [`tests/test_console.py`](tests/test_console.py)

The memory map, and the boot state the bands depend on.

These read as trivia until you know what they are guarding. The encoder
never writes the name table rows above and below the picture, so those rows
draw whatever the player left there. The value it leaves has to name a
pattern the film cannot overwrite, under a palette whose entry zero is held
at black. Both halves are asserted here because losing either one refills
the bands with picture.

### [`tests/test_contract.py`](tests/test_contract.py)

The encoder and the player must agree on the numbers they share.

Nothing executes the C player in this suite, so a constant in a C header and
a constant in the encoder can drift apart in silence, each side
self-consistent and both compiling.

The screen reset is where that matters. The encoder never writes the name
table rows framing the picture, so what they draw is decided once, by the
player, at boot. The replay oracle models that boot state, and
if the two disagree the oracle is measuring a console nobody ships.

These read the sources as text and compare them against the encoder. It is a
narrow check and it is the only one that spans the two languages.

`fmvcore.contract` holds the other agreement, the one with the family: flags,
defaults, exit codes, library calls, build switches, menu parts, controls and
README headings are read from this player and compared with
`fmvcore/contract.json`. Each difference is named, so a failure says what to
change and where.

### [`tests/test_dials.py`](tests/test_dials.py)

The rate is settled first, and denoise and reuse are measured at it.

### [`tests/test_fetch_clips.py`](tests/test_fetch_clips.py)

Fetching a film is reproducible, and a bad copy is refused loudly.

The script exists so the manifest is not decoration. What matters is that it
verifies what it downloaded rather than trusting the server, and that it says
what a mismatched copy actually is instead of only that it is wrong.

### [`tests/test_framing.py`](tests/test_framing.py)

Nothing may appear above or below the picture, ever, on any frame.

This is the check the project did not have. The bands framing the picture
were measured once at 0.00%, the function that set them up was then changed,
and nobody measured again, so a defect that paints a picture tile across the
full width of the screen three rows deep, top and bottom, shipped and was
found by eye.

The measurement is a constant rather than a budget. The stream never
addresses those cells, so any light there is light the player put there, and
the only correct answer is none.

A check that has only ever seen good input cannot show it would reject bad
input. Every case here is therefore run twice, once against the shipping
configuration and once against the configuration that shipped broken, and
the test fails if the broken one is judged acceptable.

### [`tests/test_multiclip.py`](tests/test_multiclip.py)

Bake every clip in the manifest and hold the same guarantees on each.

Every encoder parameter in this project was fitted to a single ten second
window of one film, and two defects reached the owner because of it. Neither
was visible on the clip everything was tuned against, and there was no check
that baked a second one.

This is that check. It runs on whatever the machine holds: the committed
synthetic clip always, and each fetched film when it is present and matches
its digest. It found a real defect on its first run, which is the argument
for it: the tile cap fitted at 576 cells left 1,947 cells showing the
previous frame on the dance clip once the picture filled the raster, and
2,112 at the cap one step higher.

The guarantees are per clip and every one is a constant rather than a budget,
except the displayed error and the bandwidth, which are content dependent and
carry per-clip ceilings in the manifest.

Every clip is baked twice, once into the Master System's full raster and once
into the Game Gear's 20 by 18 window with `--target gg`, and both bakes are
held to every guarantee, each against its own console's ceilings. The slow
search test stays on the Master System, because the recorded dials were
measured there.

### [`tests/test_output.py`](tests/test_output.py)

A bake leaves either the new film or none, never the previous one.

### [`tests/test_paced_loop_calibration.py`](tests/test_paced_loop_calibration.py)

Calibrate the write-spacing threshold on hand-assembled loops run on a Z80.

These loops are written here, not taken from the ROM, so they prove the
threshold and the measurement rather than the player. The shipped player is
held by `make timing`, which walks its listings, and by
`test_replay_on_z80.py`, which runs its compiled replay.

Consecutive writes to the VDP data port need 29 T states between them, per
Sega's documentation, when they can land during the active display, and this
player's uploads overrun the vertical blank by design, so that condition
always holds. Below
the threshold the real VDP does not accept the write: bytes land in the wrong
place or nowhere, and the picture shreds into scattered tiles.

Nothing else here can catch it. Unrolling the loop to remove the branch took
the interval from 26 cycles to 16, measured 1.3% faster, passed the replay
oracle at 97.8% identical frames, passed a cadence measurement taken from a
recording, and destroyed the picture on a console. Every one of those checks
runs against an emulator, and emulators accept writes at any rate. It took a
video of a television to find it.

Running the instructions on a T-state accurate Z80 and reading the clock
between port writes turns that into something a test can assert.

The unrolled form is kept here on purpose. A check that only ever sees good
input cannot show that it would reject bad input, so the same measurement is
run against the pattern that actually shipped and broken, and the test fails
if that pattern is judged acceptable.

### [`tests/test_replay_on_z80.py`](tests/test_replay_on_z80.py)

Run the player's compiled replay on a Z80 and watch every port it touches.

Pattern and name table runs are copied at 30 T-states a byte, legal at any
time. The closing run copies the palettes with back-to-back `outi`, 16
T-states a byte, which the VDP accepts only in the vertical blank, and flips
the name table, which must not split a field. The listing check shows its
setup follows a V counter read; this runs the ROM's own bytes with the V
counter held at chosen lines and checks what reaches the ports, so a guard
that compares the wrong way round, or jumps to the wrong place, fails here
even though the listing looks right.

[`tests/test_gg_build.py`](tests/test_gg_build.py) runs the same window
checks on the Game Gear ROM, whose closing run is 64 bytes: outside the window
no palette byte and no flip reaches the VDP, with the guard patched out all
64 do, and every byte keeps its floor.
[`tests/test_player_on_z80.py`](tests/test_player_on_z80.py) holds the rest
of the replay: silencing the chip, the assertion halt and the SDSC header.

### [`tests/test_samples_on_z80.py`](tests/test_samples_on_z80.py)

Run both built replays over fields the baker wove, at both sample rates, and
hold every sample to the moment the baker expects, eight lines at most from
the last, with the picture whole and every port at its floor. Muted, nothing
reaches the PSG and the picture keeps its timing to the T-state.

### [`tests/test_sound_on_z80.py`](tests/test_sound_on_z80.py)

Play each built cartridge from power-on, with a film of nothing but samples,
and press the buttons a viewer presses. Up, pause and button 2 leave every
channel attenuated and no write behind them, a jump is silent until its point
plays, and a stream the player cannot read ends in silence.
[`tests/consolez80.py`](tests/consolez80.py) is the console around the Z80:
the mapper, the frame interrupt, the V counter, the pad and the pause input.
The same tests hold the menu to its cost: under a tenth of the sound while it
is up, nothing while it is hidden. It measures 1.8% on both consoles.

### [`tests/test_watch_on_z80.py`](tests/test_watch_on_z80.py)

Play each built cartridge and press what a viewer presses, then read where the
film is and what is on screen: pause, 1 while playing and while paused, jumps
and travel, stop and every way of playing again, the end of the film, and a
corrupt one.

### [`tests/test_television_on_z80.py`](tests/test_television_on_z80.py)

Play a film with its menu and diagnostics up on an NTSC Master System, a PAL
one and a Game Gear, with the raster moving with the Z80's clock. The clock
must agree with the time that passed, no field may be missed, every palette
write must land in the vertical blank and the samples must keep their rate.
The panel's margin in raster lines was found too small here: a step crossed
into the next blank and the film lost a field when the diagnostics opened.

### [`tests/test_example_on_z80.py`](tests/test_example_on_z80.py)

Play the example game, built from an emitted bundle: skip its film, let it end,
play it again, and check the game draws its own screen after each. The build
with the menu and without sound must never write the PSG.

### [`tests/test_rest_on_z80.py`](tests/test_rest_on_z80.py)

Run the routine that plays the samples left after the picture, with a raster
that moves with the Z80's clock: it waits for the line the baker named, keeps
the period, skips samples whose moment has passed, and returns on the vertical
blank.

### [`tests/test_screen_on_z80.py`](tests/test_screen_on_z80.py)

Put each built console at rest and read what reached the ports: every PSG
channel attenuated fully, the name table on the idle cell and every sprite
parked. The player rests at boot and whenever a film ends, stops or faults,
so this is what a viewer hears and sees while it waits.

### [`tests/test_check_rom.py`](tests/test_check_rom.py)

The header gate, against hand-built cartridges whose checksum is worked out
by hand, so a wrong region, a changed body and a missing signature each name
themselves.

### [`tests/test_make_demos.py`](tests/test_make_demos.py)

Bake a generated clip for both consoles through the demo script and read the
GIFs back: each at its console's size, both with the same frame count, a slot
without a new picture showing the last one again, and a
GIF of random colours decoded back to the same pixels.

### [`tests/test_schedule.py`](tests/test_schedule.py)

The next frame is the one the clock asks for, so the picture keeps pace with the source.

### [`tests/test_vdptiming.py`](tests/test_vdptiming.py)

Reading write spacing out of the assembler's own cycle counts.

The Z80 test beside this one runs a synthetic loop on a real processor, which
proves the threshold is what it claims to be. It does not read the player, so
the player can drift away from it without anything noticing, and this project
has already shipped a transfer loop that was ten cycles too fast.

SDCC's listing prints a T-state count in brackets against every instruction it
emits. That is the assembler's own figure rather than a table this project
would have to maintain, and it makes the spacing between two port writes
arithmetic over the code that actually shipped.
