; The status bar, the course map, the place past the flag (fsub2/src/hud.asm's UpdateHud,
; UpdateMap, ResultTiles and the place's letters, for this screen).  The bar is the Game
; Boy's 20 cells in the middle of the third nametable's row HUD_AT: a part of it a picture,
; written by the vertical blank (XPut).  On the course map the cars are sprites: the
; player's mark (PlaceObjects draws it from wMapSprite) and a dot for each rival, one of
; them looked up afresh each picture.

.segment "WBSS"
wMapX:   .res 256           ; the course map: where each of the lap's 256 steps of 64 units is
wMapY:   .res 256           ; on the screen (copied from the track's at its loading)
mapDotX: .res NUM_RIVALS    ; the rivals' dots
mapDotY: .res NUM_RIVALS
mapTurn: .res 1

.segment "GAME"

.macro HUDCELL col
    lda #<(EXRAM + HUD_AT + col)
    sta dst
    lda #>(EXRAM + HUD_AT + col)
    sta dst + 1
.endmacro

; A = a tile for the cell at (dst), then on to the next cell
.proc HudPut
    jsr XPut
    inc dst
    bne :+
    inc dst + 1
:   rts
.endproc

; once a picture: one part of the bar
.proc UpdateHud
    lda hFrame
    and #3
    bne :+
    jmp @place
:   cmp #1
    bne :+
    jmp @lap
:   cmp #2
    bne :+
    jmp @speed
:   ; --- energy: 0..8 halves, four cells (sprites: EnergyCells), and their colour: green,
    lda wHealth                             ; amber under five halves, red under three (in grey
    clc                                     ; with COLOUR OFF)
    adc #7
    lsr a
    lsr a
    lsr a
    and #15
    sta hudC
    ldx #0
    lda wColour
    beq @grey
    ldx #2
    lda hudC
    cmp #5
    bcs @grey
    ldx #3
    cmp #3
    bcs @grey
    ldx #1
@grey:
    stx cellPal
    ldx #0
@cell:
    lda hudC
    cmp #2
    bcc :+
    lda #2
:   sta hudT
    lda #SPR_CELL + 4                       ; (full, half, empty: a tile pair each)
    sec
    sbc hudT
    sbc hudT
    sta cellTile, x
    sec
    lda hudC
    sbc hudT
    sta hudC
    inx
    cpx #4
    bne @cell
    rts
@place:
    HUDCELL 1
    lda wPlace
    clc
    adc #HUDT_1 - 1
    jsr XPut
    HUDCELL 7                               ; the countdown's digit, while it runs
    lda #0
    ldx wState
    cpx #STATE_COUNT
    bne @counted
    lda #HUDT_1 + 2
    ldx wCount
    cpx #120
    bcs @counted
    lda #HUDT_1 + 1
    cpx #60
    bcs @counted
    lda #HUDT_1
@counted:
    jsr XPut
    HUDCELL 15                              ; boosts in hand
    lda wBoosts
    beq :+
    clc
    adc #HUDT_1 - 1
:   jmp XPut
@lap:
    HUDCELL 3
    lda wState
    cmp #STATE_OUT
    beq @out
    lda #HUDT_L
    jsr HudPut
    lda wLap
    clc
    adc #HUDT_1 - 1
    jsr HudPut
    lda #HUDT_SLASH
    jsr HudPut
    lda wLaps
    clc
    adc #HUDT_1 - 1
    jmp XPut
@out:
    lda #HUDT_O
    jsr HudPut
    lda #HUDT_U
    jsr HudPut
    lda #HUDT_T
    jsr HudPut
    lda #0
    jmp XPut
@speed:                                     ; 0..16: four cells of four steps
    jsr SpeedQ
    lsr a
    cmp #17
    bcc :+
    lda #16
:   sta hudC
    HUDCELL 9
    lda #4
    sta hudN
@bar:
    lda hudC
    cmp #4
    bcc :+
    lda #4
:   sta hudT
    clc
    adc #HUDT_BAR0
    jsr HudPut
    sec
    lda hudC
    sbc hudT
    sta hudC
    dec hudN
    bne @bar
    rts
.endproc

; the energy cells into the sprites (every picture; UpdateHud works out what they show)
.proc EnergyCells
    ldx #0
    ldy oamN
@cell:
    cpy #252
    bcs @done
    lda #HUD_Y - 1
    sta (oamP), y
    iny
    lda cellTile, x
    bne :+
    lda #SPR_CELL                           ; (before the bar's first look: full)
:   sta (oamP), y
    iny
    lda cellPal
    sta (oamP), y
    iny
    txa
    asl a
    asl a
    asl a
    adc #(HUD_AT & 31) * 8 + 16 * 8
    sta (oamP), y
    iny
    inx
    cpx #4
    bne @cell
@done:
    sty oamN
    rts
.endproc

; once a picture: the player's mark on the course map, and one rival's dot afresh
.proc UpdateMap
    lda wS + 1                              ; the lap's step: 64 units
    rol a
    rol a
    rol a
    and #3
    sta hudT
    lda wS + 2
    asl a
    asl a
    ora hudT
    tax
    lda wMapY, x
    clc
    adc #1
    sta wMapSprite
    lda wMapX, x
    sta wMapSprite + 1
    ldx mapTurn                             ; a rival: the player's place and how far ahead it is
    inx
    cpx #NUM_RIVALS
    bcc :+
    ldx #0
:   stx mapTurn
    txa
    asl a
    asl a
    asl a
    asl a
    tay
    clc
    lda wS + 1
    adc wRivals + R_LO, y
    sta hudT
    lda wS + 2
    adc wRivals + R_HI, y
    asl hudT
    rol a
    asl hudT
    rol a
    tay
    lda wMapX, y
    sta mapDotX, x
    lda wMapY, y
    sta mapDotY, x
    rts
.endproc

; the rivals' dots into the sprites (after the picture's shapes)
.proc MapDots
    ldx #NUM_RIVALS - 1
    ldy oamN
@dot:
    cpy #252
    bcs @done
    lda mapDotY, x
    beq @next                               ; (not looked up yet)
    sec
    sbc #1
    sta (oamP), y
    iny
    lda #SPR_DOT
    sta (oamP), y
    iny
    lda #0
    sta (oamP), y
    iny
    lda mapDotX, x
    sta (oamP), y
    iny
@next:
    dex
    bpl @dot
@done:
    sty oamN
    rts
.endproc

; The place past the flag: once the car is off up the road its three letters come up (the
; Game Boy writes their tiles one a picture: the same wait here) and drop into the sky.
.proc PlaceResult
    lda wDepart
    beq @done
    lda wResTile
    cmp #RESULT_TILES
    bcs :+
    inc wResTile
@done:
    rts
:   lda wTextT
    cmp #48
    bcc :+
    lda #48
:   clc
    adc #SKY_Y + 8
    sta shY
    lda #128
    sta shX
    lda #0
    sta shX + 1
    sta shPal
    sta shLean
    lda wPlace
    clc
    adc #SH_PLACE - 1
    jmp PutShape
.endproc

.segment "WBSS"
hudC:    .res 1
hudN:    .res 1
hudT:    .res 2
cellTile: .res 4            ; the energy cells' tiles
cellPal: .res 1             ; ... and their palette
