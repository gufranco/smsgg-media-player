        .module budget

        .globl _fmv_budget_lines

        V_COUNTER = 0x7E
        DISPLAY_LINES = 192

        .area _CODE

_fmv_budget_lines::
        in  a, (#V_COUNTER)
        ld  c, a
        ld  a, #DISPLAY_LINES
        sub a, c
        ret nc
        ld  a, #DISPLAY_LINES
        ret
