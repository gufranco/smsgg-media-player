        .module psg

        .globl _fmv_psg_silence
        .globl _fmv_psg_port

        PSG_PORT = 0x7F
        FIRST_TONE = 0x81
        NEXT_TONE = 0x20
        TONES = 3
        .include "target.inc"

        .macro PSG_PAD
        nop
        nop
        nop
        nop
        .endm

        .area _CODE

_fmv_psg_port::
        .db PSG_PORT

_fmv_psg_silence::
        ld  a, #0x9F
        out (#PSG_PORT), a
        PSG_PAD
        ld  a, #0xBF
        out (#PSG_PORT), a
        PSG_PAD
        ld  a, #0xDF
        out (#PSG_PORT), a
        PSG_PAD
        ld  a, #0xFF
        out (#PSG_PORT), a
        ld  de, #FIRST_TONE * 256
        ld  c, #PSG_PORT
        ld  b, #TONES
steady:
        out (c), d
        PSG_PAD
        nop
        nop
        out (c), e
        ld  a, d
        add a, #NEXT_TONE
        ld  d, a
        djnz steady
        PAN_RESET
        ret
