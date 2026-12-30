        CLOSE_KIND = 0x07
        CLOSE_BYTES = 64
        PAN_PORT = 0x06
        PAN_CENTRE = 0xFF
        .macro PAN_RESET
        ld  a, #PAN_CENTRE
        out (#PAN_PORT), a
        .endm
