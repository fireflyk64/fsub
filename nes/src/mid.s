; The frame between two pictures (fsub2/src/drive.asm MidNote and the original Game Boy's
; VBlankISR): a picture stays two frames, but by the second the car has made the first step
; of the next.  So the picture on the screen is slid and turned by that step, and steering is
; seen every frame and a frame sooner.  A turn of dT swings the ground about the car's line,
; a move of dA across slides it in proportion to depth; on the Game Boy, line d moves by
;     g (d - 80) - cA d  px,    g = dT 37/512,  cA = dA 7/512
; and this screen's line is 1.25 of the Game Boy's and its pixel 0.625 of one, so here line
; d moves by  2 (g - cA) d - 1.6 (80 g).  The main program works out the slide after the
; step (MidNote) and moves the road's sprites in the picture's copy of the sprite memory; the
; vertical blank (MidApply) slides the scroll of every ground line and the sky, and copies
; the sprites.

.segment "WBSS"
wARender:     .res 2        ; the car as the picture on the screen was drawn
wThetaRender: .res 2
hMid:     .res 1            ; for the next vertical blank: 1 the sky's scroll, 2 the slide too
midSky:   .res 1
midAcc:   .res 2            ; the slide at the first ground line (px 8.8), and a line's more
midStep:  .res 2
midG:     .res 2
midT:     .res 2
midHold:  .res 1
slideT:   .res 1           ; SlideParams' limits: the turn's, x 2 (8.8 steps' high byte)
slideT2:  .res 1
slideA:   .res 1           ; ... the move's
slideA2:  .res 1
midLines: .res 16           ; px the sprites move, by four lines
MID_HOLD  = 8
MID_SPARE = 1100            ; (not when the last picture had under this x 14 cycles to spare:
                            ; the slide costs some 7,000 in all)

.segment "GAME"

.proc MidNote
    lda #0
    sta hMid
    ; the sky's scroll one step on: as SkyStep has it
    sec
    lda wSky
    sbc skyWas
    sta src
    lda wSky + 1
    sbc skyWas + 1
    sta src + 1
    lda skyAcc
    sta dst
    lda skyAcc + 1
    sta dst + 1
    jsr @add
    jsr @half
    jsr @add
    jsr @half
    jsr @half
    jsr @add
    lda dst + 1
    sta midSky
    lda #1                                  ; (nothing but the sky's scroll when the last
.ifdef MIDSKY                               ; picture had too little time to spare: this one
    jmp @set                                ; must not be late for it)
.endif
.ifndef MIDALL
    ldx steps                               ; (nor for MID_HOLD pictures after a late one)
    cpx #PIC_FRAMES + 1
    bcc :+
    ldx #MID_HOLD
    stx midHold
:   ldx midHold
    beq :+
    dec midHold
    jmp :++
:
    lda tIdle
    cmp #<MID_SPARE
    lda tIdle + 1
    sbc #>MID_SPARE
    bcs :++
:   lda #1
    jmp @set
.endif
:   lda #2                                  ; (the limits: two steps, four units)
    sta slideT
    asl a
    sta slideT2
    sta slideA
    asl a
    sta slideA2
    jsr SlideParams
    bcc :+
    lda #1
    jmp @set
:   ; the sprites on the road, by four lines: their middle line's (two lines on), four
    lda midStep                             ; lines a step
    asl a
    sta src
    lda midStep + 1
    rol a
    sta src + 1                             ; 2 x a line's
    clc
    lda midAcc
    adc src
    sta dst
    lda midAcc + 1
    adc src + 1
    sta dst + 1
    asl src
    rol src + 1                             ; 4 x
    ldx #0
@line4:
    lda dst + 1
    sta midLines, x
    clc
    lda dst
    adc src
    sta dst
    lda dst + 1
    adc src + 1
    sta dst + 1
    inx
    cpx #16
    bne @line4
    jsr MidSprites
    lda #2
@set:
    sta hMid
    rts
@quarter:                                   ; dst / 4, signed
    .repeat 2
        lda dst + 1
        cmp #$80
        ror dst + 1
        ror dst
    .endrepeat
    rts
@half:
    lda src + 1
    cmp #$80
    ror src + 1
    ror src
    rts
@add:
    clc
    lda dst
    adc src
    sta dst
    lda dst + 1
    adc src + 1
    sta dst + 1
    rts
.endproc

; The sprites on the road, in the picture's copy of the sprite memory (the vertical blank
; copies it): x less the slide at their foot's line.  Not the player's car, its shadow, nor
; anything off the ground (MidKeep marks those).
.proc MidSprites
    lda back                                ; (the buffer on the screen: not the one drawn into)
    eor #1
    tax
    lda OamPages, x
    sta src + 1
    lda oamWas, x                         ; (as far as its sprites go)
    beq @out
    sta dst
    lda #0
    sta src
    tay
@each:
    lda (src), y                            ; y: the line of its foot, by four
    cmp #GROUND_Y - 16
    bcc @next
    cmp #HUD_Y - 16
    bcs @next
    sbc #GROUND_Y - 16 - 1                  ; (carry clear)
    lsr a
    lsr a
    lsr a
    tax
    iny
    iny
    lda (src), y                            ; (marked: keep it where it is)
    dey
    dey
    and #$10
    bne @next
    iny
    iny
    iny
    lda (src), y
    sec
    sbc midLines, x
    sta (src), y
    dey
    dey
    dey
@next:
    iny
    iny
    iny
    iny
    cpy dst
    bcc @each
@out:
    rts
.endproc

; the sprites just put (from oamN as it was in A) are kept where they are by the slide
.proc MidKeep
    bit splitOn                             ; (a split screen's slide keeps them itself: shSlide)
    bmi @done
    cmp oamN
    bcs @done
    tay
@each:
    iny
    iny
    lda (oamP), y
    ora #$10                                ; (a bit the console does not have)
    sta (oamP), y
    iny
    iny
    cpy oamN
    bcc @each
@done:
    rts
.endproc

.segment "CODE"

; the records from Y to (not) last, by steps: x less the slide (9 bits: the nametable's half
; is the ninth), the slide one line (midStep) on each
.macro MID_LINES last, by
    .local line, same
line:
    lda (pX), y
    sec
    sbc midG + 1
    sta (pX), y
    ror midT                                ; (bit 7: no borrow)
    lsr a
    lsr a
    lsr a
    sta midT + 1
    lda (pLo), y
    and #$E0
    ora midT + 1
    sta (pLo), y
    lda midT
    eor midG + 1                            ; a borrow, or the slide to the left, not both:
    bmi same                                ; the other half
    lda (pNT), y
    eor #4
    sta (pNT), y
same:
    clc
    lda midG
    adc midStep
    sta midG
    lda midG + 1
    adc midStep + 1
    sta midG + 1
    .repeat by
        iny
    .endrepeat
    cpy #last
    bcc line
.endmacro

; In the vertical blank of the frame between, with the line interrupt let in (the sky's
; record is read at scanline 55, the ground's from 87): the sky's scroll, and with hMid = 2
; the scroll of every ground line of the picture on the screen.  X = hMid.
.proc MidApply
    ldy #1                                  ; the sky and the far band
:   lda midSky
    sta (pX), y
    lsr a
    lsr a
    lsr a
    sta midT
    lda (pLo), y
    and #$E0
    ora midT
    sta (pLo), y
    iny
    cpy #3
    bne :-
    cpx #2
    beq :+
    rts
:
    lda midAcc
    sta midG
    lda midAcc + 1
    sta midG + 1
    ldy #REC0
    MID_LINES REC0 + QUAD_FROM, 1
    ldy #REC0 + QUAD_FROM
    lda midStep                             ; (from here two lines a record)
    asl a
    sta midStep
    rol midStep + 1
    MID_LINES REC0 + LINES, 2
    rts
.endproc

.segment "GAME"

; The slide and turn of the picture drawn for (wARender, wThetaRender) to the car as it is now:
; midAcc the slide at line D_TOP (px 8.8, + 1/2), midStep a line's more.  Carry set: none (a
; turn or move past the limits slideT, slideA: a knock, or the rail).
.proc SlideParams
   sec                                     ; dT = the turn since the picture (8.8 steps)
    lda wTheta + 1
    sbc wThetaRender
    sta midT
    lda wTheta + 2
    sbc wThetaRender + 1
    sta midT + 1
    clc                                     ; (two steps or more: a knock, not a turn;
    adc slideT                              ; a split screen's other view: four)
    cmp slideT2
    bcc :+
    rts
:   ; g = dT x 37 >> 9 (1/256 px a Game Boy line), signed
    lda midT
    sta MMC5_MULA
    lda #37
    sta MMC5_MULB
    lda MMC5_MULB                           ; (dT's low byte x 37) >> 8
    sta midG
    lda midT + 1                            ; + its high byte x 37
    sta MMC5_MULA
    clc
    lda MMC5_MULA
    adc midG
    cmp #$80                                ; >> 1, signed
    ror a
    sta midG                                ; g
    ; dA = the move across since the picture (8.8 units)
    sec
    lda wA
    sbc wARender
    sta dst
    lda wA + 1
    sbc wARender + 1
    sta dst + 1
    clc                                     ; (four units or more: put back by the rail;
    adc slideA                              ; a split screen: eight)
    cmp slideA2
    bcc :+
    rts
:   lda dst                                 ; cA = dA x 7 >> 9
    sta MMC5_MULA
    lda #7
    sta MMC5_MULB
    lda MMC5_MULB
    sta src
    lda dst + 1
    sta MMC5_MULA
    clc
    lda MMC5_MULA
    adc src
    cmp #$80
    ror a
    sta src                                 ; cA
    sec
    lda midG
    sbc src                                 ; g - cA: a Game Boy line's share (1/256 px)
    sta src
    ; this screen's line: twice that (16 bits, signed)
    asl a
    sta midStep
    lda #0
    bit src
    bpl :+
    lda #$FF
:   sta midStep + 1
    ; at line D_TOP: D_TOP x that, less 1.6 x 80 g = dT x 9.2 px (8.8)
    lda midStep
    sta midAcc
    lda midStep + 1
    sta midAcc + 1
    .repeat ::D_TOP - 1
        clc
        lda midAcc
        adc midStep
        sta midAcc
        lda midAcc + 1
        adc midStep + 1
        sta midAcc + 1
    .endrepeat
    ; dT x 9.2 as dT (8 + 1 + 1/4 - 1/16 + 1/64)
    lda midT
    sta src
    lda midT + 1
    sta src + 1
    asl src
    rol src + 1
    asl src
    rol src + 1
    asl src
    rol src + 1
    clc
    lda src
    adc midT
    sta src
    lda src + 1
    adc midT + 1
    sta src + 1                             ; x 9
    lda midT
    sta dst
    lda midT + 1
    sta dst + 1
    jsr @quarter
    clc
    lda src
    adc dst
    sta src
    lda src + 1
    adc dst + 1
    sta src + 1                             ; + 1/4
    jsr @quarter
    sec
    lda src
    sbc dst
    sta src
    lda src + 1
    sbc dst + 1
    sta src + 1                             ; - 1/16
    jsr @quarter
    clc
    lda src
    adc dst
    sta src
    lda src + 1
    adc dst + 1
    sta src + 1                             ; + 1/64
    sec
    lda midAcc
    sbc src
    sta midAcc
    lda midAcc + 1
    sbc src + 1
    sta midAcc + 1
    clc                                     ; (to the nearest pixel)
    lda midAcc
    adc #128
    sta midAcc
    bcc :+
    inc midAcc + 1
:   clc
    rts
@quarter:                                   ; dst / 4, signed
    .repeat 2
        lda dst + 1
        cmp #$80
        ror dst + 1
        ror dst
    .endrepeat
    rts
.endproc
