; Two views. Sample the projected course every 32 units. Each strip
; contains both edges at its start and their increments to the next
; sample. Reuse RenderRoad's scratch (neither chain is live here).
.segment "GAME"
stripStep = rT
moveX = rP
strip = picP
stripPos = rSi
; The four strips' directory entries for this place on the lap (bank, address low, high), read
; once a view (StripDir): RenderRoad's chain's zero page, not used in a split screen.
sDir0 = cN
sDir1 = cY
sDir2 = cY + 1
sDir3 = cX
sDir4 = cX + 1
sDir5 = cMode
sDir6 = vB0
sDir7 = vB1
sDir8 = vY
sDir9 = vY + 1
sDir10 = vX
sDir11 = vX + 1

; With the camera 208 units behind the car, a yaw of T steps and
; offset A translate line d by (T * 8.375 * (d - 64) - 2*A*d)/64.
; X is T in quarter steps. The increment below covers two depth lines.
.macro YAW_TABLE factor, shift
    .repeat 256, i
        .byte ((((i - 128) * 67 * factor) >> shift) & $FF)
    .endrepeat
.endmacro
YawL: YAW_TABLE -58, 3
YawH: YAW_TABLE -58, 11
YawTop: YAW_TABLE -58, 19
YawStepL: YAW_TABLE 2, 3
YawStepH: YAW_TABLE 2, 11

; The six remaining angle bits keep steering smooth at the horizon.
.segment "CODE"
ResidualLo:
    .repeat 64, i
        .byte <(128 - (58 * 67 * i + 256) / 512)
    .endrepeat
ResidualHi:
    .repeat 64, i
        .byte ((128 - (58 * 67 * i + 256) / 512) >> 8) & 255
    .endrepeat
ResidualStep:
    .repeat 64, i
        .byte (67 * i + 128) / 256
    .endrepeat

.segment "GAME"
.macro STRIP_EDGE lo, hi, line, off
    .local constant, translate
    ldy #off + 1
    lda (strip), y
    bpl constant
    and #$7F
    tax
    iny
    lda (strip), y
    sta MMC5_MULA
    lda MMC5_MULB
    sec
    sbc rT1
    bcs :+
    dex
:   ldy #off
    clc
    adc (strip), y
    bcc translate
    inx
    jmp translate
constant:
    tax
    dey
    lda (strip), y
translate:
    clc
    adc moveX + 1
    sta lo + line
    txa
    adc moveX + 2
    sta hi + line
.endmacro

.macro STRIP_LINE line, off
    STRIP_EDGE spanLL, spanLH, line, off
    STRIP_EDGE spanRL, spanRH, line, off + 3
    ADVANCE_CAMERA
.endmacro

.macro ADVANCE_CAMERA
    clc
    lda moveX
    adc stripStep
    sta moveX
    lda moveX + 1
    adc stripStep + 1
    sta moveX + 1
    lda moveX + 2
    adc rT2
    sta moveX + 2
.endmacro

; Y = the place on the lap in 32 units, low byte: the four directory entries from TrkStrips (four
; ranges of lines, each three tables of 512: bank, low, high), page 0 or 1 of each table
.macro STRIP_DIR page
    .repeat 12, j
        lda TrkStrips + (j / 3) * $600 + (j .mod 3) * $200 + page * $100, y
        sta .ident(.sprintf("sDir%d", j))
    .endrepeat
.endmacro
; strip k's bank in, its address in `strip`
.macro STRIP_BANK k
    lda .ident(.sprintf("sDir%d", 3 * k))
    BANK8_A
    lda .ident(.sprintf("sDir%d", 3 * k + 1))
    sta strip
    lda .ident(.sprintf("sDir%d", 3 * k + 2))
    sta strip + 1
.endmacro
.assert <TrkStrips = 0, error, "TrkStrips: page-aligned (no page crossed by STRIP_DIR)"

.proc SplitRoad
    lda trkBank
    ora #$80
    sta MMC5_PRGA
    lda wS + 2
    sta rT0
    lda wS + 1
    .repeat 5
        lsr rT0
        ror
    .endrepeat
    tay
    lda wS + 2
    and #$20
    bne @page1
    STRIP_DIR 0
    jmp @dirDone
@page1:
    STRIP_DIR 1
@dirDone:
    lda wS
    sta rT0
    lda wS + 1
    .repeat 3
        asl rT0
        rol
    .endrepeat
    and #$FE
    sta MMC5_MULB
    lsr
    sta rT1                                 ; cancel the delta bias

    lda wTheta + 1
    sta rT0
    lda wTheta + 2
    asl rT0
    rol
    asl rT0
    rol
    eor #128
    tax
    lda wTheta + 1
    and #63
    tay
    ; A in sixteenths of a unit, signed.
    lda wA
    sta rT0
    lda wA + 1
    .repeat 4
        cmp #128
        ror
        ror rT0
    .endrepeat
    sta rT3
    cmp #128
    lda #0
    sbc #0
    eor #$FF
    sta rI
    sec
    lda YawStepL, x
    sbc rT0
    sta stripStep
    lda YawStepH, x
    sbc rT3
    sta stripStep + 1
    sec
    lda YawL, x
    sbc rT0
    sta moveX
    lda YawH, x
    sbc rT3
    sta moveX + 1
    lda YawTop, x
    sbc rI
    sta moveX + 2
    .repeat 2
        sec
        lda moveX
        sbc rT0
        sta moveX
        lda moveX + 1
        sbc rT3
        sta moveX + 1
        lda moveX + 2
        sbc rI
        sta moveX + 2
    .endrepeat
    clc
    lda stripStep
    adc ResidualStep, y
    sta stripStep
    bcc :+
    inc stripStep + 1
:   lda ResidualHi, y
    cmp #128
    lda #0
    sbc #0
    eor #$FF
    sta rI
    clc
    lda moveX
    adc ResidualLo, y
    sta moveX
    lda moveX + 1
    adc ResidualHi, y
    sta moveX + 1
    lda moveX + 2
    adc rI
    sta moveX + 2
    jsr SignStep
    STRIP_BANK 0
    .repeat 3, k
        STRIP_LINE 2*k, 6*k
    .endrepeat
    STRIP_BANK 1
    .repeat 4, k
        STRIP_LINE 6+2*k, 6*k
    .endrepeat
    STRIP_BANK 2
    .repeat 5, k
        STRIP_LINE 14+2*k, 6*k
    .endrepeat
    STRIP_BANK 3
    ; Like the MMC3 road, a straight needs just the camera accumulator
    ; and fixed offsets. Use it only for exact matches tagged by strips.py.
    lda strip + 1
    and #$60
    sta rT3
    eor strip + 1
    sta strip + 1
    .repeat 20, k
        .if k = 0 || k = 6 || k = 12
            lda rT3
            cmp #($60 - (k / 6) * $20)
            bne :+
            jmp .ident(.sprintf("straight%d", k))
:
        .endif
        STRIP_LINE 24+2*k, 6*k
    .endrepeat
    rts
    .repeat 20, k
        .if k = 0 || k = 6 || k = 12
.ident(.sprintf("straight%d", k)):
        .endif
        clc
        lda moveX + 1
        adc #<.ident(.sprintf("StraightL%d", k+12))
        sta spanLL + 24 + 2*k
        lda moveX + 2
        adc #>.ident(.sprintf("StraightL%d", k+12))
        sta spanLH + 24 + 2*k
        clc
        lda moveX + 1
        adc #<.ident(.sprintf("StraightR%d", k+12))
        sta spanRL + 24 + 2*k
        lda moveX + 2
        adc #>.ident(.sprintf("StraightR%d", k+12))
        sta spanRH + 24 + 2*k
        .if k < 19
            ADVANCE_CAMERA
        .endif
    .endrepeat
    rts
.endproc

.proc SignStep
    lda stripStep + 1
    cmp #128
    lda #0
    sbc #0
    eor #$FF
    sta rT2
    rts
.endproc
.segment "CODE"
