; The ground's colours: the scenery by chunk (city, underpass, water ...: fsub2's SceneStep),
; the road turning to ice (IceStep), the hour (COLOUR).  On the Game Boy Color the scenery
; comes over the picture one palette colour every fourth frame, about four seconds for all 62;
; here the ground has two colours that a scenery changes, the walls' and the roofs', and they
; change one after the other over the same four seconds.

.segment "WBSS"
wSceneNow: .res 1           ; the scenery the ground is in, or is turning to
wFadeLeft: .res 1           ; ... pictures until it is all there
wIce:      .res 1           ; the road is ice under the car
wIceShown: .res 1           ; the road is drawn as ice (or is turning to it, or back)
wIceLeft:  .res 1           ; ... pictures of the turning left
palSet:    .res 32          ; the palettes the ground is turning to

FADE_PICTURES = 120
ICE_PICTURES  = 8

.segment "GAME"

; at a race's start: the palettes of the scenery on the line, at once
.proc SceneInit
    lda wScenery
    and #$7F
    sta wSceneNow
    jsr LoadPalSet
    ldx #31
:   lda palSet, x
    sta palBG, x
    dex
    bpl :-
    lda #1
    sta palDirty
    rts
.endproc

; once a picture
.proc SceneStep
    lda wFadeLeft
    bne @fading
    lda wS + 2
    and #63
    tax
    lda wScenery, x
    and #$7F
    cmp wSceneNow
    beq @done
    sta wSceneNow
    jsr LoadPalSet
    lda #FADE_PICTURES
    sta wFadeLeft
@done:
    rts
@fading:
    dec wFadeLeft
    lda wFadeLeft
    cmp #FADE_PICTURES * 2 / 3
    bne :+
    lda palSet + 1                          ; the walls
    sta palBG + 1
    bne @new
:   cmp #FADE_PICTURES / 3
    bne @done
    lda palSet + 3                          ; the lit roofs
    sta palBG + 3
@new:
    lda #1
    sta palDirty
    rts
.endproc

; once a picture: the car on ice or not, and the road's colour
.proc IceStep
    lda wS + 2
    and #63
    tax
    lda wScenery, x
    asl a
    lda #0
    rol a
    sta wIce
    inx
    txa
    and #63
    tax
    lda wScenery, x
    asl a
    lda #0
    rol a
    ora wIce                                ; drawn as ice: here or in the next chunk
    ldx wIceLeft
    bne @turning
    cmp wIceShown
    beq @done
    sta wIceShown
    lda #ICE_PICTURES
    sta wIceLeft
@done:
    rts
@turning:
    dec wIceLeft
    lda wIceLeft                            ; how far along: 0 road .. 3 ice
    lsr a
    ldx wIceShown
    beq :+
    eor #3
:   and #3
    ldx wColour
    beq :+
    ora #4
:   tax
    lda IceTab, x
    sta palBG + 2
    lda #1
    sta palDirty
    rts
.endproc

IceTab:                                     ; (tools/gen_screen.py ICE_STEPS)
    .byte $10, $3D, $30, $30, $10, $3D, $3C, $31

; The sky's scroll.  The car keeps wSky in the Game Boy's pixels; this screen's are 1.6 to
; one of those, so what wSky moved by since the last picture is added 1 5/8 times over
; (no jump where wSky wraps round).
.segment "WBSS"
skyWas:  .res 2
skyAcc:  .res 2

.segment "GAME"
.proc SkyStep
    sec
    lda wSky
    sbc skyWas
    sta src
    lda wSky + 1
    sbc skyWas + 1
    sta src + 1
    lda wSky
    sta skyWas
    lda wSky + 1
    sta skyWas + 1
    jsr @add                                ; x 1
    jsr @half
    jsr @add                                ; + 1/2
    jsr @half
    jsr @half
    jsr @add                                ; + 1/8
    lda skyAcc + 1
    sta hSkyX
    rts
@half:
    lda src + 1
    cmp #$80
    ror src + 1
    ror src
    rts
@add:
    clc
    lda skyAcc
    adc src
    sta skyAcc
    lda skyAcc + 1
    adc src + 1
    sta skyAcc + 1
    rts
.endproc
