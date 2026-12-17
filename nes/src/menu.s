; The menu (fsub2/src/menu.asm): track, car, rivals, mode, engine note, colour.  Up and Down
; pick a line, Left and Right change it, Start (or the gas) races.  It is drawn in the third
; nametable, the whole screen that one nametable, no line interrupts.
; MODE has no LINK here (there is no cable): RACE, PRACTICE, LEARN, by the Game Boy's numbers.

MENU_ROWS = 6
MENU_AT   = 6 * 32 + 6      ; the Game Boy's 20 x 18 cells, in the middle of the screen

.segment "WBSS"
hMenuI:   .res 1
hMenuWas: .res 1

.segment "GAME"

; a string -> the font's tiles (' ABCDEFGHIKLMNOPRSTUVWXY>-')
.macro MTEXT str
    .repeat .strlen(str), i
        .if .strat(str, i) = ' '
            .byte FONT0
        .elseif .strat(str, i) = '>'
            .byte FONT0 + 24
        .elseif .strat(str, i) = '-'
            .byte FONT0 + 25
        .elseif .strat(str, i) <= 'I'
            .byte FONT0 + 1 + .strat(str, i) - 'A'
        .elseif .strat(str, i) <= 'P'
            .byte FONT0 + .strat(str, i) - 'A'          ; (no J)
        .elseif .strat(str, i) <= 'Y'
            .byte FONT0 - 1 + .strat(str, i) - 'A'      ; (no Q)
        .else
            .error "no such letter"
        .endif
    .endrepeat
.endmacro

MenuLabels:
    MTEXT "TRACK   "
    MTEXT "CAR     "
    MTEXT "RIVALS  "
    MTEXT "MODE    "
    MTEXT "ENGINE  "
    MTEXT "COLOUR  "
MenuCounts:
.ifdef SOLO
    .byte TRACKS, 4, 6, 2, 2, 5
.else
    .byte TRACKS, 4, 6, 4, 2, 5
.endif
MenuValLo:
    .byte <MenuTracks, <MenuCars, <MenuLevels, <MenuModes, <MenuEngine, <MenuColour
MenuValHi:
    .byte >MenuTracks, >MenuCars, >MenuLevels, >MenuModes, >MenuEngine, >MenuColour
MenuTracks:
    MTEXT "NEO CITY "
    MTEXT "BLUE DEEP"
    MTEXT "GOLD WIND"
    MTEXT "OLD PORT "
    MTEXT "RING ROAD"
MenuCars:
    MTEXT "ARROW    "
    MTEXT "HORNET   "
    MTEXT "BISON    "
    MTEXT "COMET    "
MenuLevels:
    MTEXT "NONE     "
    MTEXT "ROOKIE   "
    MTEXT "EASY     "
    MTEXT "NORMAL   "
    MTEXT "HARD     "
    MTEXT "EXPERT   "
MenuModes:
    MTEXT "RACE     "
    MTEXT "PRACTICE "
    MTEXT "SPLIT    "
    MTEXT "LEARN    "
MenuEngine:
    MTEXT "ON       "
    MTEXT "OFF      "
MenuColour:
    MTEXT "OFF      "
    MTEXT "MORNING  "
    MTEXT "AFTERNOON"
    MTEXT "SUNSET   "
    MTEXT "EVENING  "
MenuTitle:
    MTEXT "FSUB II"
    .byte 0
MenuStart:
    MTEXT "PRESS START"
    .byte 0
MenuBuild:
    MTEXT "NES"
    .byte 0

.macro MPRINT text, at
    lda #<(text)
    sta src
    lda #>(text)
    sta src + 1
    lda #<(at)
    sta dst
    lda #>(at)
    sta dst + 1
    jsr MenuPrint
.endmacro

.proc Menu
    ldx #$FF
    txs
    jsr ScreenOff
    lda #1
    sta inMenu
    jsr MusicStop
    .ifndef SOLO
    lda #2
    sta MMC5_EXMODE
    .endif
    lda #FONT0                              ; blank, palette 0
    ldx #0
:   sta EXRAM, x
    sta EXRAM + $100, x
    sta EXRAM + $200, x
    sta EXRAM + $2C0, x
    inx
    bne :-
    lda #0
    ldx #63
:   sta EXRAM + $3C0, x
    dex
    bpl :-
    MPRINT MenuTitle, EXRAM + MENU_AT + 2 * 32 + 6
    MPRINT MenuBuild, EXRAM + MENU_AT + 1 * 32 + 15
    MPRINT MenuStart, EXRAM + MENU_AT + 17 * 32 + 4
    lda #0
    sta wMenuRow
    sta hMenuI
:   jsr MenuRow
    inc hMenuI
    lda hMenuI
    cmp #MENU_ROWS
    bne :-
    .ifdef SOLO
    jsr UploadMenu
    .else
    lda #0
    sta MMC5_EXMODE
    .endif
    jsr MenuPalette
    lda #CHR_BAR
    sta topBank
    lda #$FF                                ; (a button still down is not a new press)
    sta hKeys
    jsr ScreenOn
@loop:
    jsr WaitFrame
    jsr ReadKeys
    inc hRand                               ; (how long the menu was up: something to shuffle by)
    lda hNewKeys
    and #PADF_START | PADF_B
    beq :+
    lda #0
    sta inMenu
    jmp StartRace
:   lda wMenuRow
    sta hMenuWas
    lda hNewKeys
    and #PADF_DOWN
    beq @notDown
    ldx wMenuRow
    inx
    cpx #MENU_ROWS
    bcc @rowSet
    ldx #0
    beq @rowSet
@notDown:
    lda hNewKeys
    and #PADF_UP
    beq @notUp
    ldx wMenuRow
    dex
    bpl @rowSet
    ldx #MENU_ROWS - 1
@rowSet:
    stx wMenuRow
    jmp @redraw
@notUp:
    lda hNewKeys
    and #PADF_LEFT | PADF_RIGHT
    beq @loop
    ldx wMenuRow                            ; the line's value, round and round
@again:
    lda hNewKeys
    and #PADF_RIGHT
    beq @left
    inc wTrack, x
    lda wTrack, x
    cmp MenuCounts, x
    bcc @valueSet
    lda #0
    sta wTrack, x
    beq @valueSet
@left:
    dec wTrack, x
    bpl @valueSet
    lda MenuCounts, x
    sec
    sbc #1
    sta wTrack, x
@valueSet:
@redraw:                                    ; the line that changed, and the one left
    lda wMenuRow
    sta hMenuI
    jsr MenuRowQ
    lda hMenuWas
    cmp wMenuRow
    beq :+
    sta hMenuI
    jsr MenuRowQ
:   jmp @loop
.endproc

; text at (src), ending in 0 -> (dst)   (the screen off)
.proc MenuPrint
    ldy #0
:   lda (src), y
    beq :+
    sta (dst), y
    iny
    bne :-
:   rts
.endproc

; (dst) -> line hMenuI's first cell in the extra RAM
.proc MenuRowAt
    lda hMenuI
    lsr a
    lsr a                                   ; x 64: two rows a line
    sta dst + 1
    lda hMenuI
    ror a
    ror a
    ror a
    and #$C0
    clc
    adc #<(EXRAM + MENU_AT + 4 * 32 + 1)
    sta dst
    lda dst + 1
    adc #>(EXRAM + MENU_AT + 4 * 32 + 1)
    sta dst + 1
    rts
.endproc

; line hMenuI's 19 cells -> menuLine: its mark, a space, its label, its value
.proc MenuLine
    lda #FONT0
    sta menuLine + 1
    ldx hMenuI
    cpx wMenuRow
    bne :+
    lda #FONT0 + 24
:   sta menuLine
    txa
    asl a
    asl a
    asl a
    tay
    ldx #0
:   lda MenuLabels, y
    sta menuLine + 2, x
    iny
    inx
    cpx #8
    bne :-
    ldx hMenuI
    lda MenuValLo, x
    sta src
    lda MenuValHi, x
    sta src + 1
    lda wTrack, x
    sta menuLine + 19
    asl a
    asl a
    asl a
    adc menuLine + 19                       ; x 9
    tay
    ldx #0
:   lda (src), y
    sta menuLine + 10, x
    iny
    inx
    cpx #9
    bne :-
    rts
.endproc

; a line drawn while the screen is off
.proc MenuRow
    jsr MenuLine
    jsr MenuRowAt
    ldy #18
:   lda menuLine, y
    sta (dst), y
    dey
    bpl :-
    rts
.endproc

; ... and while it is on: by the vertical blank's list
.proc MenuRowQ
    jsr MenuLine
    jsr MenuRowAt
    ldy #0
:   lda menuLine, y
    jsr XPut
    inc dst
    bne :+
    inc dst + 1
:   iny
    cpy #19
    bne :--
    rts
.endproc

; the menu's four greys in every palette of the background
.proc MenuPalette
    bit PPUSTATUS
    lda #$3F
    sta PPUADDR
    lda #$00
    sta PPUADDR
    ldx #4
:   lda #$0F
    sta PPUDATA
    lda #$2D
    sta PPUDATA
    lda #$10
    sta PPUDATA
    lda #$30
    sta PPUDATA
    dex
    bne :-
    rts
.endproc

.segment "WBSS"
menuLine: .res 20
