        .module psg

        .globl _fmv_psg_silence
        .globl _fmv_psg_port

        NOWHERE = 0xC0

        .area _CODE

_fmv_psg_port::
        .db NOWHERE

_fmv_psg_silence::
        ret
