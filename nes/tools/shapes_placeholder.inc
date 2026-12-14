; placeholder (tools/gen_sprites.py will write this)
SH_HERO = 0
SH_RIV24 = 4
SH_RIV18 = 5
SH_RIV12 = 6
SH_RIV6 = 7
SH_SHADOW = 8
SH_DIRT = 9
SH_HEAL = 12
SH_JUMP = 15
SH_PAD = 18
SH_BAR = 21
SH_RAMP = 26
SH_WRECK = 31
SH_MARK = 39
SH_COUNT = 40
ShapeTab:
    .repeat SH_COUNT
        .word ShapeOne
    .endrepeat
ShapeOne:
    .byte 1, <-4, 15, 0, 0, 0
