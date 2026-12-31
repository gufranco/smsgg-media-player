        .module replay

        .globl _movie_replay
        .globl _movie_cursor
        .globl _movie_bank
        .globl _movie_kind
        .globl _movie_last_bank
        .globl _movie_voice_port
        .globl _movie_defers
        .globl _movie_rest
        .globl _movie_settle
        .globl _VDPBlank

        CHUNK_BAD = 0x80
        SAMPLE_KIND = 0x09
        VOICED_KIND = 0x0A
        VOICED_SLOW_KIND = 0x0B
        REST_KIND = 0x0C
        REST_SLOW_KIND = 0x0D
        SEGMENT_BYTES = 16
        SLOW_SEGMENT_BYTES = 32
        REST_POLLS = 10
        REST_SLOW_POLLS = 22
        SLOW_BIT = 2
        NAME_KIND = 0x0E
        HELD_PAGE = 0xD6
        HELD_OFFSET = 0xA0
        .include "target.inc"

        .macro VRAM_ADDRESS
        inc hl
        di
        ld  a, (hl)
        inc hl
        out (#0xBF), a
        ld  a, (hl)
        inc hl
        or  a, #0x40
        out (#0xBF), a
        ei
        .endm

        .macro VOICED_RUN block, paced, sound, bytes
        VRAM_ADDRESS
        ld  a, (hl)
        inc hl
block:
        ld  b, #bytes + 1
        ld  c, e
sound:
        outi
        ld  c, d
paced:
        outi
        nop
        jp  nz, paced
        dec a
        jp  nz, block
        jp  mvloop
        .endm

        .macro REST_PAD
        ld  a, #0x00
        .rept 8
        nop
        .endm
        .endm

        .area _CODE

_movie_replay::
        ld  hl, (_movie_cursor)
        ld  a, (_movie_voice_port)
        ld  e, a
        ld  d, #0xBE

mvloop:
        ld  a, (hl)
        cp  a, #0x02
        jr  z, mvvram
        cp  a, #SAMPLE_KIND
        jr  z, mvsample
        cp  a, #VOICED_KIND
        jp  z, mvvoiced
        cp  a, #VOICED_SLOW_KIND
        jp  z, mvslow
        cp  a, #CLOSE_KIND
        jp  z, mvclose
        cp  a, #NAME_KIND
        jp  z, mvname
        cp  a, #0xFF
        jp  z, mvbank
        cp  a, #REST_KIND
        jr  z, mvskip
        cp  a, #REST_SLOW_KIND
        jr  z, mvskip
        cp  a, #0x02
        jr  nc, mvbad

        inc hl
        ld  (_movie_cursor), hl
        ld  (_movie_kind), a
        ret

mvbad:
        ld  (_movie_cursor), hl
        ld  a, #CHUNK_BAD
        ld  (_movie_kind), a
        ret

mvvram:
        VRAM_ADDRESS
        ld  b, (hl)
        inc hl
        ld  c, #0xBE
mvpaced:
        outi
        nop
        jp  nz, mvpaced
        jp  mvloop

mvsample:
        inc hl
        ld  c, e
fmvsoundsingle:
        outi
        jp  mvloop

mvskip:
        inc hl
        ld  c, (hl)
        ld  b, #0x00
        inc hl
        inc hl
        add hl, bc
        jp  mvloop

mvname:
        inc hl
        ld  c, (hl)
        ld  b, #HELD_PAGE
        ld  a, (bc)
        or  a, a
        jr  nz, mvheld
        VRAM_ADDRESS
        ld  b, (hl)
        inc hl
        ld  c, #0xBE
mvnamed:
        outi
        nop
        jp  nz, mvnamed
        jp  mvloop

mvheld:
        push de
        inc hl
        ld  e, (hl)
        inc hl
        ld  a, (hl)
        inc hl
        add a, #HELD_OFFSET
        ld  d, a
        ld  b, #0x00
        ld  c, (hl)
        inc hl
mvheldcopy:
        ldi
        nop
        jp  pe, mvheldcopy
        pop de
        jp  mvloop

mvvoiced:
        VOICED_RUN mvblock, mvblockpaced, fmvsoundblock, SEGMENT_BYTES

mvslow:
        VOICED_RUN mvslowblock, mvslowpaced, fmvsoundslow, SLOW_SEGMENT_BYTES

mvdefer:
        ld  (_movie_cursor), hl
        ld  hl, (_movie_defers)
        inc hl
        ld  (_movie_defers), hl
        xor a, a
        ld  (_movie_kind), a
        ret

mvclose:
        in  a, (#0x7E)
        cp  a, #0xC0
        jr  c, mvdefer
        cp  a, #0xE0
        jr  nc, mvdefer
        inc hl
        di
        ld  a, (hl)
        inc hl
        out (#0xBF), a
        ld  a, #0x82
        nop
        nop
        nop
        out (#0xBF), a
        ld  a, #0x00
        nop
        nop
        nop
        out (#0xBF), a
        ld  a, #0xC0
        nop
        nop
        nop
        out (#0xBF), a
        ei
        ld  c, #0xBE
fmvcopy:
        .rept CLOSE_BYTES
        outi
        .endm
fmvdone:
        jp  mvloop

mvbank:
        ld  a, (_movie_last_bank)
        ld  b, a
        ld  a, (_movie_bank)
        cp  a, b
        jp  nc, mvbad
        inc a
        ld  (_movie_bank), a
        ld  (0xFFFF), a
        ld  hl, #0x8000
        jp  mvloop

_movie_rest::
        ld  hl, (_movie_cursor)
        ld  a, (hl)
        ld  d, #REST_POLLS
        cp  a, #REST_KIND
        jr  z, mvrest
        ld  d, #REST_SLOW_POLLS
        cp  a, #REST_SLOW_KIND
        jr  nz, mvidle

mvrest:
        inc hl
        ld  c, (hl)
        inc hl
        push hl
        ld  b, #0x00
        add hl, bc
        inc hl
        ld  (_movie_cursor), hl
        pop hl
        ld  b, c
mvline:
        ld  a, (_VDPBlank)
        or  a, a
        jr  nz, mvblank
        in  a, (#0x7E)
        sub a, (hl)
        jp  m, mvline
        inc hl
        srl a
        bit #SLOW_BIT, d
        jr  z, mvlate
        srl a
mvlate:
        or  a, a
        jr  z, mvspeak
        ld  c, a
        ld  a, b
        sub a, c
        jr  z, mvidle
        jr  c, mvidle
        ld  b, #0x00
        add hl, bc
        ld  b, a
mvspeak:
        ld  a, (_movie_voice_port)
        ld  c, a
fmvsoundrest:
        outi
        jr  z, mvidle
        ld  e, d
mvpoll:
        ld  a, (_VDPBlank)
        or  a, a
        jr  nz, mvblank
        dec e
        jp  nz, mvpoll
        REST_PAD
        jp  fmvsoundrest

mvidle:
        ld  a, (_VDPBlank)
        or  a, a
        jr  z, mvidle
mvblank:
_movie_settle::
        xor a, a
        ld  (_VDPBlank), a
        ret
