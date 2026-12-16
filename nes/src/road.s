; The road: from the car's state to its two edges on every line (RenderRoad), and from those
; to the screen's records (Finalize).  tools/nesroad.py and tools/nesfin.py are this code,
; integer for integer; tools/ref.py checks one against the other.

.segment "ZEROPAGE"
rEps:    .res 2             ; past the picture's position, 1/16 units
rSi:     .res 1             ; the picture's position along the lap
rL3:     .res 1             ; |3 x the chunk's bend|
rL3s:    .res 1             ; its sign (bit 7)
rMag:    .res 2
rHalf:   .res 2             ; signed
rT:      .res 2
rCell:   .res 1
rRem:    .res 1             ; t's high byte within the cell
rSub:    .res 1
rDelta:  .res 2             ; |delta|
rDeltaS: .res 1             ; delta's sign (bit 7)
rAng:    .res 2             ; |ang|
rAngS:   .res 1
rI:      .res 1
rR:      .res 1             ; |r|
rRs:     .res 1
rP:      .res 3
rFwd:     .res 1
rLat:    .res 3
rA2:     .res 3
rKa:     .res 2
rNeg:    .res 1             ; bit 7: the slide is to the right
rBase:   .res 2             ; a vertex's x when it is at the middle, less 128
rAbsA:   .res 2
rT0:     .res 1
rT1:     .res 1
rT2:     .res 1
rT3:     .res 1
fwdYL:   .res 2
fwdYH:   .res 2
fwdLn:   .res 2
fwdG:    .res 2
fwdQ:    .res 2
rotD:    .res 2
rotC:    .res 2
adjP:    .res 2
picP:    .res 2
cN:      .res 1             ; the chain: the next line to be given an x
cY:      .res 2             ; the last vertex: y in eighths of a line
cX:      .res 2             ; ... and x in half pixels
cMode:   .res 1             ; 0 none, 1 road, 2 hold, 3 holda
vB0:     .res 1
vB1:     .res 1
vY:      .res 2
vX:      .res 2
vLine:   .res 1
vQ:      .res 1
vM:      .res 1
vE:      .res 2
vC:      .res 1
vNb:     .res 1
wX0:     .res 1             ; the walk: x, 16.8
wX1:     .res 1
wX2:     .res 1
wSl:     .res 2             ; |slope|, 8.8
wNg:     .res 2             ; 65536 - |slope| (the one-player walk down)
wN1:     .res 1
wDd:     .res 2
wDx:     .res 2
wDir:    .res 1             ; bit 7: x falls
wK:      .res 1
wP:      .res 3
wFill:   .res 2
finP:    .res 2             ; Finalize: the far lines' stripes, the near lines'
finQ:    .res 2
finX:    .res 1
wS2:     .res 3             ; the slope two lines, and four (a split screen's walk)
wS4:     .res 3
wEnd:    .res 1             ; SPLIT_RUN's last line (one past)

.segment "WBSS"             ; (a page of their own: no page crossed in the hot loops; in a split
.align 256                  ; screen, the work RAM of the player whose view is being drawn)
spanLL:  .res LINES         ; the road's left edge on each line: x + 768, low and high byte
spanLH:  .res LINES
spanRL:  .res LINES         ; ... and one past its right edge
spanRH:  .res LINES

.segment "CODE"

; A = 0 - A (16 bits at addr)
.macro NEG16 addr
    sec
    lda #0
    sbc addr
    sta addr
    lda #0
    sbc addr + 1
    sta addr + 1
.endmacro

; ----------------------------------------------------------------------------------------
; FrameParams: wS, wA, wTheta, the chunk's bend -> which picture, and the numbers of the moves.
; Wants BANK_RTAB at $C000 and the track's bank at $A000.
; ----------------------------------------------------------------------------------------
.proc FrameParams
    ; eps = (S >> 4) & 1023;  si = S >> 14
    lda wS
    lsr a
    lsr a
    lsr a
    lsr a
    sta rEps
    lda wS + 1
    asl a
    asl a
    asl a
    asl a
    ora rEps
    sta rEps
    lda wS + 1
    lsr a
    lsr a
    lsr a
    lsr a
    and #3
    sta rEps + 1
    lda wS + 1
    rol a
    rol a
    rol a
    and #3
    sta rT0
    lda wS + 2
    asl a
    asl a
    ora rT0
    sta rSi

    ; the chunk's bend: its size and sign
    lda wS + 2
    and #63
    tax
    lda wCurve3, x
    sta rL3s
    bpl :+
    eor #$FF
    clc
    adc #1
:   sta rL3

    ; mag = (|L3| * eps) >> 4
    sta MMC5_MULA
    lda rEps
    sta MMC5_MULB
    lda MMC5_MULA
    sta rMag
    lda MMC5_MULB
    sta rMag + 1
    lda rEps + 1
    sta MMC5_MULB
    lda MMC5_MULA
    clc
    adc rMag + 1
    sta rMag + 1
    .repeat 4
        lsr rMag + 1
        ror rMag
    .endrepeat
    ; half = mag >> 1, signed as the bend
    lda rMag + 1
    lsr a
    sta rHalf + 1
    lda rMag
    ror a
    sta rHalf

    ; t = theta + bend + CELL_BIAS * 256, held to 0 .. T_MAX
    bit rL3s
    bmi @left
    clc
    lda wTheta + 1
    adc rMag
    sta rT
    lda wTheta + 2
    adc rMag + 1
    jmp @bias
@left:
    NEG16 rHalf
    sec
    lda wTheta + 1
    sbc rMag
    sta rT
    lda wTheta + 2
    sbc rMag + 1
@bias:
    clc
    adc #CELL_BIAS
    sta rT + 1
    bvs @clampFix                           ; (cannot overflow with a real heading)
    bmi @tLow
    cmp #>(T_MAX + 1)
    bcc @tOk
    lda #<T_MAX
    sta rT
    lda #>T_MAX
    sta rT + 1
    bne @tOk
@clampFix:
@tLow:
    lda #0
    sta rT
    sta rT + 1
@tOk:
    ; the cell, the sub-step, delta = rem - CELL_STEPS * 128
    ldx rT + 1
    lda DivCell, x
    sta rCell
    lda ModCell, x
    sta rRem
    asl a
    asl a
    asl a
    sta rSub
    lda rT
    lsr a
    lsr a
    lsr a
    lsr a
    lsr a
    ora rSub
    sta rSub
    sec
    lda rT
    sbc #<(CELL_STEPS * 128)
    sta rDelta
    lda rRem
    sbc #>(CELL_STEPS * 128)
    sta rDelta + 1
    sta rDeltaS
    bpl :+
    NEG16 rDelta
:
    ; ang = (cell * CELL_STEPS + CELL_STEPS / 2 - CELL_BIAS) * 256 - half
    sec
    lda rT + 1
    sbc rRem
    clc
    adc #<(CELL_STEPS / 2 - CELL_BIAS)
    sta rT1
    sec
    lda #0
    sbc rHalf
    sta rAng
    lda rT1
    sbc rHalf + 1
    sta rAng + 1
    sta rAngS
    bpl :+
    NEG16 rAng
:
    ; aa = |ang| + 32;  i = aa >> 6;  r = (aa & 63) - 32
    clc
    lda rAng
    adc #32
    sta rT0
    lda rAng + 1
    adc #0
    sta rT1
    lda rT0
    and #63
    sec
    sbc #32
    sta rRs
    bpl :+
    eor #$FF
    clc
    adc #1
:   sta rR
    lda rT0
    asl a
    rol rT1
    asl a
    rol rT1
    lda rT1
    sta rI

    ; p = eps * COS[i] + eps
    tax
    lda CosTab, x
    sta MMC5_MULA
    lda rEps
    sta MMC5_MULB
    lda MMC5_MULA
    sta rP
    lda MMC5_MULB
    sta rP + 1
    lda rEps + 1
    sta MMC5_MULB
    clc
    lda MMC5_MULA
    adc rP + 1
    sta rP + 1
    lda MMC5_MULB
    adc #0
    sta rP + 2
    clc
    lda rP
    adc rEps
    sta rP
    lda rP + 1
    adc rEps + 1
    sta rP + 1
    bcc :+
    inc rP + 2
:
    ; |A|
    lda wA
    sta rAbsA
    lda wA + 1
    sta rAbsA + 1
    bpl :+
    NEG16 rAbsA
:
    ; q = ((|A| >> 7) * (|delta| >> 2)) >> 11, signed as A * delta
    lda rAbsA
    asl a
    lda rAbsA + 1
    rol a
    sta MMC5_MULA
    lda rDelta + 1
    lsr a
    sta rT1
    lda rDelta
    ror a
    lsr rT1
    ror a
    sta MMC5_MULB
    lda MMC5_MULB
    lsr a
    lsr a
    lsr a
    sta rT0                                 ; |q|
    ; ti = (p >> 11) - q + 2 * FWD_BIAS, held to 0 .. FWD_LEVELS - 1
    lda rP + 2
    sta rT1
    lda rP + 1
    lsr rT1
    ror a
    lsr rT1
    ror a
    lsr rT1
    ror a
    sta rT2                                 ; (p >> 11 is under 256)
    lda #0
    sta rT1                                 ; rT1:rT2 = p >> 11, then -+ q + the bias
    lda wA + 1
    eor rDeltaS
    bmi @qNeg
    sec
    lda rT2
    sbc rT0
    sta rT2
    bcs @bias2
    dec rT1
    bcc @bias2
@qNeg:
    clc
    lda rT2
    adc rT0
    sta rT2
    bcc @bias2
    inc rT1
@bias2:
    clc
    lda rT2
    adc #FWD_BIAS2
    sta rT2
    bcc :+
    inc rT1
:   lda rT1
    bmi @tiLow
    bne @tiMax
    lda rT2
    cmp #FWD_LEVELS
    bcc @tiSet
@tiMax:
    lda #FWD_LEVELS - 1
    bne @tiSet
@tiLow:
    lda #0
@tiSet:
    sta rFwd

    ; lat = (eps * SINA[i]) >> 4
    ldx rI
    lda SinATab, x
    sta MMC5_MULA
    lda rEps
    sta MMC5_MULB
    lda MMC5_MULA
    sta rLat
    lda MMC5_MULB
    sta rLat + 1
    lda rEps + 1
    sta MMC5_MULB
    clc
    lda MMC5_MULA
    adc rLat + 1
    sta rLat + 1
    lda MMC5_MULB
    adc #0
    sta rLat + 2
    .repeat 4
        lsr rLat + 2
        ror rLat + 1
        ror rLat
    .endrepeat
    ; c = (((p >> 8) * |r|) * 5) >> 12
    lda rR
    sta MMC5_MULA
    lda rP + 1
    sta MMC5_MULB
    lda MMC5_MULA
    sta rT0
    lda MMC5_MULB
    sta rT1
    lda rP + 2
    sta MMC5_MULB
    clc
    lda MMC5_MULA
    adc rT1
    sta rT1                                 ; v = rT1:rT0 (16 bits)
    lda #0
    sta rT2
    ; v * 5 = v + 4 v, 24 bits in rT3:wP+1:wP ... use wP as scratch
    lda rT0
    sta wP
    lda rT1
    sta wP + 1
    lda #0
    sta wP + 2
    asl wP
    rol wP + 1
    rol wP + 2
    asl wP
    rol wP + 1
    rol wP + 2
    clc
    lda wP
    adc rT0
    lda wP + 1
    adc rT1
    sta wP + 1
    lda wP + 2
    adc #0
    sta wP + 2
    ; >> 12: (wP+2 : wP+1) >> 4
    lda wP + 1
    .repeat 4
        lsr wP + 2
        ror a
    .endrepeat
    sta rT0                                 ; c (under 256)
    bit rRs
    bmi @latLess
    clc
    lda rLat
    adc rT0
    sta rLat
    bcc @latSigned
    inc rLat + 1
    jmp @latSigned
@latLess:
    sec
    lda rLat
    sbc rT0
    sta rLat
    lda rLat + 1
    sbc #0
    sta rLat + 1
    lda #0
    sbc #0
    sta rLat + 2                            ; (lat may be a little under nothing: 24 bits)
    jmp @latSign2
@latSigned:
    lda #0
    sta rLat + 2
@latSign2:
    bit rAngS
    bpl :+
    sec
    lda #0
    sbc rLat
    sta rLat
    lda #0
    sbc rLat + 1
    sta rLat + 1
    lda #0
    sbc rLat + 2
    sta rLat + 2
:
    ; a2 = A - lat -+ (67 * |delta|) >> 4, 24 bits
    lda #67
    sta MMC5_MULA
    lda rDelta
    sta MMC5_MULB
    lda MMC5_MULA
    sta rT0
    lda MMC5_MULB
    sta rT1
    lda rDelta + 1
    sta MMC5_MULB
    clc
    lda MMC5_MULA
    adc rT1
    sta rT1
    .repeat 4
        lsr rT1
        ror rT0
    .endrepeat
    lda wA + 1                              ; A, sign extended
    asl a
    lda #0
    sbc #0
    eor #$FF
    sta rA2 + 2
    sec
    lda wA
    sbc rLat
    sta rA2
    lda wA + 1
    sbc rLat + 1
    sta rA2 + 1
    lda rA2 + 2
    sbc rLat + 2
    sta rA2 + 2
    bit rDeltaS
    bmi @cAdd
    sec
    lda rA2
    sbc rT0
    sta rA2
    lda rA2 + 1
    sbc rT1
    sta rA2 + 1
    lda rA2 + 2
    sbc #0
    sta rA2 + 2
    jmp @held
@cAdd:
    clc
    lda rA2
    adc rT0
    sta rA2
    lda rA2 + 1
    adc rT1
    sta rA2 + 1
    lda rA2 + 2
    adc #0
    sta rA2 + 2
@held:
    ; |a2| held to $7FFF, its sign
    lda rA2 + 2
    sta rNeg
    bpl :+
    sec
    lda #0
    sbc rA2
    sta rA2
    lda #0
    sbc rA2 + 1
    sta rA2 + 1
    lda #0
    sbc rA2 + 2
    sta rA2 + 2
:   lda rA2 + 2
    bne @a2Max
    lda rA2 + 1
    bpl @a2Ok
@a2Max:
    lda #$FF
    sta rA2
    lda #$7F
    sta rA2 + 1
@a2Ok:
    ; ka = |a2| >> 4
    lda rA2 + 1
    sta rKa + 1
    lda rA2
    .repeat 4
        lsr rKa + 1
        ror a
    .endrepeat
    sta rKa

    ; the half pixel left over from the turn
    lda #<XH_START
    sta rBase
    lda #>XH_START
    sta rBase + 1
    lda rT
    and #31
    cmp #8
    bcs :+
    inc rBase
    bne @baseDone
    inc rBase + 1
    bne @baseDone
:   cmp #24
    bcc @baseDone
    lda rBase
    bne :+
    dec rBase + 1
:   dec rBase
@baseDone:
    rts
.endproc

; (a 16-bit 0 - x for a 24-bit value is not needed elsewhere)

; ----------------------------------------------------------------------------------------
; RenderRoad: the spans of this frame's picture.
; ----------------------------------------------------------------------------------------
.proc RenderRoad
    BANKC BANK_RTAB
    lda trkBank
    ora #$80
    sta MMC5_PRGA
    jsr FrameParams

    ; the picture: its bank at $8000, its address
    ldx rSi
    lda TrkRoadBank, x
    ora #$80
    BANK8_A
    lda TrkRoadLo, x
    sta picP
    lda TrkRoadHi, x
    sta picP + 1
    lda rCell
    asl a
    tay
    lda (picP), y
    tax
    iny
    lda (picP), y
    sta picP + 1
    stx picP

    ; the forward move's row
    ldx rFwd
    clc
    lda FwdLo, x
    sta fwdYL
    adc #FWD_N
    sta fwdYH
    lda FwdHi, x
    sta fwdYL + 1
    adc #0
    sta fwdYH + 1
    clc
    lda fwdYH
    adc #FWD_N
    sta fwdLn
    lda fwdYH + 1
    adc #0
    sta fwdLn + 1
    clc
    lda fwdLn
    adc #FWD_N
    sta fwdG
    lda fwdLn + 1
    adc #0
    sta fwdG + 1
    clc
    lda fwdG
    adc #FWD_N
    sta fwdQ
    lda fwdG + 1
    adc #0
    sta fwdQ + 1
    lda FwdBank, x
    clc
    adc #BANK_FWD | $80
    pha

    ; the turn's tables (and ADJM with them), at $C000 once the tables there are done with
    ldx rSub
    lda RotDHi, x
    sta rotD + 1
    lda RotCHi, x
    sta rotC + 1
    lda #0
    sta rotD
    sta rotC
    lda RotBank, x
    clc
    adc #BANK_ROT | $80
    sta MMC5_PRGC
    pla
    sta MMC5_PRGA

.ifdef NOCHAIN
    rts
.else
    jsr ChainLeft
    jmp ChainRight
.endif
.endproc

; ----------------------------------------------------------------------------------------
; Vertex: Y = the stored line (d - D_STORE), vB0 bit 7 and vB1 the stored x
; -> vY (eighths of a line), vX (half pixels + 2 * 768), A = vNb = the first line at or below it
; ----------------------------------------------------------------------------------------
.proc Vertex
    lda (fwdYL), y
    sta vY
    lda (fwdYH), y
    sta vY + 1
    lda (fwdLn), y
    sta vLine
    lda (fwdQ), y
    sta vQ
    lda (fwdG), y
    sta MMC5_MULA
    ; m = |xs - 256|, 255 at most
    lda vB1
    bit vB0
    bmi @m
    eor #$FF
    clc
    adc #1
    bne @m
    lda #$FF
@m: sta vM
    sta MMC5_MULB
    ; e = (m * (256 + g)) >> 6
    lda MMC5_MULB
    clc
    adc vM
    sta vE
    lda #0
    rol a
    sta vE + 1
    lda MMC5_MULA
    asl a
    rol vE
    rol vE + 1
    asl a
    rol vE
    rol vE + 1
    bit vB0
    bmi @right
    sec
    lda rBase
    sbc vE
    sta vX
    lda rBase + 1
    sbc vE + 1
    sta vX + 1
    jmp @slide
@right:
    clc
    lda rBase
    adc vE
    sta vX
    lda rBase + 1
    adc vE + 1
    sta vX + 1
@slide:
    ; sh = (ka * min(y >> 2, 255)) >> 9   (the second from the forward table)
    lda vQ
    sta MMC5_MULA
    lda rKa
    sta MMC5_MULB
    lda MMC5_MULB                           ; (ka's low byte * yq) >> 8
    sta vE
    lda #0
    sta vE + 1
    lda rKa + 1
    beq @shDone
    sta MMC5_MULB
    clc
    lda MMC5_MULA
    adc vE
    sta vE
    lda MMC5_MULB
    adc #0
    sta vE + 1
@shDone:
    lsr vE + 1
    ror vE
    bit rNeg
    bmi @slideRight
    sec
    lda vX
    sbc vE
    sta vX
    lda vX + 1
    sbc vE + 1
    sta vX + 1
    jmp @turn
@slideRight:
    clc
    lda vX
    adc vE
    sta vX
    lda vX + 1
    adc vE + 1
    sta vX + 1
@turn:
    ; idx = (xh - 512) >> 3, held to 0 .. 255
    lda vX + 1
    sec
    sbc #2
    bcc @idx0
    cmp #8
    bcs @idxMax
    tax
    lda vX
    lsr a
    lsr a
    lsr a
    ora Shl5, x
    tay
    jmp @rot
@idx0:
    ldy #0
    beq @rot
@idxMax:
    ldy #$FF
@rot:
    lda (rotD), y
    clc
    adc vX
    sta vX
    bcc :+
    inc vX + 1
:   lda (rotC), y
    beq @nb
    sta vC
    and #$7F
    lsr a
    tax
    lda #0
    ror a
    sta adjP
    txa
    adc #>Adjm                              ; (carry clear)
    sta adjP + 1
    ldy vLine
    lda (adjP), y
    bit vC
    bmi @shrink
    clc
    adc vY
    sta vY
    bcc @nb
    inc vY + 1
    bne @nb
@shrink:
    sta vC
    sec
    lda vY
    sbc vC
    sta vY
    bcs @nb
    dec vY + 1
@nb:
    ; the first line at or below the vertex
    clc
    lda vY
    adc #7
    sta vNb
    lda vY + 1
    adc #0
    lsr a
    ror vNb
    lsr a
    ror vNb
    lsr a
    ror vNb
    lda vNb
    rts
.endproc

Shl5:
    .byte 0, 32, 64, 96, 128, 160, 192, 224

; ----------------------------------------------------------------------------------------
; One chain of the picture at picP into a pair of span arrays.
; A split screen's walk (CHAIN): from line Y, while under `upto` and the segment's end
; (wN1), x stored and moved on `by` lines (op: adc or sbc, with its carry `cc`)
.macro SPLIT_RUN spanLo, spanHi, op, cc, slope, by, upto, up
    .local out, fast, slow, fastOn
    lda wN1                                 ; (to the segment's end or upto, the first)
    cmp #upto
    bcc :+
    lda #upto
:   sta wEnd
    cpy wEnd
    bcs out
    ldx wX1                                 ; (x's middle byte in X)
    lda slope + 2
    bne slow
fast:                                       ; (a slope under 256 px the step: the top byte
    txa                                     ; carried only)
    sta spanLo - D_TOP, y
    lda wX2
    sta spanHi - D_TOP, y
    cc
    lda wX0
    op slope
    sta wX0
    txa
    op slope + 1
    tax
.if up
    bcc fastOn
    inc wX2
.else
    bcs fastOn
    dec wX2
.endif
fastOn:
    .repeat by
        iny
    .endrepeat
    cpy wEnd
    bcc fast
    stx wX1
    jmp out
slow:
    txa
    sta spanLo - D_TOP, y
    lda wX2
    sta spanHi - D_TOP, y
    cc
    lda wX0
    op slope
    sta wX0
    txa
    op slope + 1
    tax
    lda wX2
    op slope + 2
    sta wX2
    .repeat by
        iny
    .endrepeat
    cpy wEnd
    bcc slow
    stx wX1
out:
.endmacro

; ----------------------------------------------------------------------------------------
.macro CHAIN spanLo, spanHi, noneLo, noneHi
    .local next, vertex, marker, end, gap, hold, holda, modeHold, lines, noLines, fromNone
    .local fill, fillLoop, fillDone, setCur, walk, up, down, upLoop, downLoop, upNext, downNext
    .local walkDone, upGo, upCarry, downBorrow, flat, endFill, endNone, endLoop, endDone, clampN, ddOk, slopeOk, slopeMax
    .local pre, preDone, preUp, accDone, noHi, holdFill, holdLoop, holdDone, holdTop, setCurJ, splitW, splitDown
    lda #D_TOP
    sta cN
    lda #0
    sta cMode
next:
    ldy #0
    lda (picP), y
    sta vB0
    iny
    lda (picP), y
    sta vB1
    clc
    lda picP
    adc #2
    sta picP
    bcc :+
    inc picP + 1
:   lda vB0
    and #$7F
    cmp #$7C
    bcs marker
    ldx cMode                               ; every line has its x: the vertices left over
    cpx #2                                  ; change nothing (unless a hold steps back up)
    bcs :+
    ldx cN
    cpx #D_END
    bcs next
:   tay
    jsr Vertex                              ; A = vNb
    ldx cMode
    cpx #3
    beq holda
    cpx #2
    beq modeHold
    cmp cN
    beq setCurJ
    bcc setCurJ
    cpx #0
    beq fromNone
    jmp lines
setCurJ:
    jmp setCur
marker:
    cmp #$7F
    beq end
    cmp #$7E
    beq gap
    cmp #$7D
    beq hold
    lda #3
    sta cMode
    bne next
gap:
    lda #0
    sta cMode
    beq next
hold:
    lda #2
    sta cMode
    bne next
end:
    jmp endFill

holda:                                      ; the vertex before keeps its place and takes this x
    lda vX
    sta cX
    lda vX + 1
    sta cX + 1
    lda #1
    sta cMode
    jmp next

modeHold:                                   ; the last x down to this vertex's line, which may
    jsr HoldPx                              ; be above where the chain had got to
    ldy cN
    lda vNb
    cmp #D_END
    bcc :+
    lda #D_END
:   sta wN1
    cpy wN1
    bcs holdDone
holdLoop:
    lda wFill
    sta spanLo - D_TOP, y
    lda wFill + 1
    sta spanHi - D_TOP, y
    iny
    cpy wN1
    bne holdLoop
holdDone:
    lda vNb
    cmp #D_TOP
    bcs :+
    lda #D_TOP
:   sta cN
    jmp setCur

fromNone:                                   ; no road down to this vertex
    lda #noneLo
    sta wFill
    lda #noneHi
    sta wFill + 1
fill:
    ldy cN
    lda vNb
    cmp #D_END
    bcc :+
    lda #D_END
:   sta wN1
    cpy wN1
    bcs fillDone
fillLoop:
    lda wFill
    sta spanLo - D_TOP, y
    lda wFill + 1
    sta spanHi - D_TOP, y
    iny
    cpy wN1
    bne fillLoop
fillDone:
    lda vNb
    sta cN
    jmp setCur

lines:                                      ; the edge from the last vertex to this one
    lda cN
    cmp #D_END
    bcs fillDone
    ; dd = vY - cY: more than nothing, or the lines take the last x
    sec
    lda vY
    sbc cY
    sta wDd
    lda vY + 1
    sbc cY + 1
    sta wDd + 1
    bmi flat
    ora wDd
    bne walk
flat:
    jsr HoldPx
    jmp fill
walk:
    jsr Slope                               ; wSl, wDir, wX0..2 at line cN
    ldy cN
    lda vNb
    cmp #D_END
    bcc :+
    lda #D_END
:   sta wN1
    bit splitOn                             ; (a split screen: the lines with records only)
    bpl :+
    jmp splitW
:   ldx wX1                                 ; (x's middle byte in X; the carry clear at each
    bit wDir                                ; add: cpy leaves it so while there are lines)
    bpl upGo
    lda wSl                                 ; x falls: x + (65536 - slope), the top byte
    ora wSl + 1                             ; taken one when nothing carries (no slope: as up)
    beq upGo
    sec
    lda #0
    sbc wSl
    sta wNg
    lda #0
    sbc wSl + 1
    sta wNg + 1
    clc
downLoop:
    txa
    sta spanLo - D_TOP, y
    lda wX2
    sta spanHi - D_TOP, y
    lda wX0
    adc wNg
    sta wX0
    txa
    adc wNg + 1
    tax
    bcc downBorrow
downNext:
    iny
    cpy wN1
    bne downLoop
    jmp fillDone
downBorrow:
    dec wX2
    jmp downNext
upGo:
    clc
upLoop:
    txa
    sta spanLo - D_TOP, y
    lda wX2
    sta spanHi - D_TOP, y
    lda wX0
    adc wSl
    sta wX0
    txa
    adc wSl + 1
    tax
    bcs upCarry
upNext:
    iny
    cpy wN1
    bne upLoop
    jmp fillDone
upCarry:
    inc wX2
    clc
    bcc upNext
splitW:                                     ; (x as the line by line walk has it: the same sums)
    jsr SplitSlopes
:   cpy wN1                                 ; on to the first line with a record
    bcc :+
    jmp fillDone
:   lda SplitGapT - D_TOP, y
    beq :+
    jsr StepX
    iny
    jmp :--
:   bit wDir
    bpl :+
    jmp splitDown
:
    SPLIT_RUN spanLo, spanHi, adc, clc, wS2, 2, D_TOP + SPLIT_SIX, 1
    SPLIT_RUN spanLo, spanHi, adc, clc, wS4, 4, D_END, 1
    jmp fillDone
splitDown:
    SPLIT_RUN spanLo, spanHi, sbc, sec, wS2, 2, D_TOP + SPLIT_SIX, 0
    SPLIT_RUN spanLo, spanHi, sbc, sec, wS4, 4, D_END, 0
    jmp fillDone

setCur:
    lda vX
    sta cX
    lda vX + 1
    sta cX + 1
    lda vY
    sta cY
    lda vY + 1
    sta cY + 1
    lda #1
    sta cMode
    jmp next

endFill:                                    ; the rest of the lines: the last x, or no road
    lda cMode
    beq endNone
    jsr HoldPx
    jmp :+
endNone:
    lda #noneLo
    sta wFill
    lda #noneHi
    sta wFill + 1
:   ldy cN
    cpy #D_END
    bcs endDone
endLoop:
    lda wFill
    sta spanLo - D_TOP, y
    lda wFill + 1
    sta spanHi - D_TOP, y
    iny
    cpy #D_END
    bne endLoop
endDone:
.endmacro

.proc ChainLeft
    CHAIN spanLL, spanLH, $FF, $FF
    rts
.endproc

.proc ChainRight
    CHAIN spanRL, spanRH, 0, 0
    rts
.endproc

; wFill = (cX + 1) >> 1: the last vertex's x in pixels
.proc HoldPx
    clc
    lda cX
    adc #1
    sta wFill
    lda cX + 1
    adc #0
    lsr a
    sta wFill + 1
    ror wFill
    rts
.endproc

; The walk's numbers for the edge from (cY, cX) to (vY, vX), wDd = vY - cY > 0:
; wSl = |slope| in 1/256 px a line, wDir, and wX0..2 = x on line cN.
.proc Slope
    ; dd under 256, the slope's shift k
    lda #0
    sta wK
    lda wDd + 1
    beq @ddOk
:   lsr a
    ror wDd
    inc wK
    cmp #0
    bne :-
@ddOk:
    ; dx = vX - cX: its size and sign
    sec
    lda vX
    sbc cX
    sta wDx
    lda vX + 1
    sbc cX + 1
    sta wDx + 1
    sta wDir
    bpl :+
    NEG16 wDx
:
    ; P = |dx| * RECIP[dd];  slope = P >> (8 + k), $FFFF at most
    ldx wDd
    lda RecipLo, x
    sta MMC5_MULA
    lda wDx
    sta MMC5_MULB
    lda MMC5_MULB
    sta wP                                  ; bits 8..15
    lda RecipHi, x
    sta MMC5_MULA
    clc
    lda MMC5_MULA
    adc wP
    sta wP
    lda MMC5_MULB
    adc #0
    sta wP + 1                              ; bits 16..23
    lda #0
    sta wP + 2
    lda wDx + 1
    beq @noHi
    sta MMC5_MULB                           ; |dx| high * RECIP high
    clc
    lda MMC5_MULA
    adc wP + 1
    sta wP + 1
    lda MMC5_MULB
    adc #0
    sta wP + 2
    lda RecipLo, x
    sta MMC5_MULA                           ; |dx| high * RECIP low
    clc
    lda MMC5_MULA
    adc wP
    sta wP
    lda MMC5_MULB
    adc wP + 1
    sta wP + 1
    bcc @noHi
    inc wP + 2
@noHi:
    ldx wK
    beq @shifted
:   lsr wP + 2
    ror wP + 1
    ror wP
    dex
    bne :-
@shifted:
    lda wP + 2
    beq :+
    lda #$FF
    sta wP
    sta wP + 1
:   lda wP
    sta wSl
    lda wP + 1
    sta wSl + 1

    ; x = (cX << 7) + 128
    lda cX + 1
    lsr a
    sta wX2
    lda cX
    ror a
    sta wX1
    lda #$80
    bcc :+
    lda #0
    inc wX1
    bne :+
    inc wX2
:   sta wX0

    ; o = 8 * cN - cY: whole lines of it by steps, the rest by a multiply
    lda #0
    sta wP + 1
    lda cN
    asl a
    rol wP + 1
    asl a
    rol wP + 1
    asl a
    rol wP + 1
    sec
    sbc cY
    sta wP
    lda wP + 1
    sbc cY + 1
    sta wP + 1                              ; o = wP+1 : wP (not under nothing)
@pre:
    lda wP + 1
    bne @step
    lda wP
    cmp #8
    bcc @preDone
@step:
    jsr StepX
    sec
    lda wP
    sbc #8
    sta wP
    bcs @pre
    dec wP + 1
    jmp @pre
@preDone:
    ; acc = (|slope| * (o << 5)) >> 8
    asl a
    asl a
    asl a
    asl a
    asl a
    beq @done
    sta MMC5_MULA
    lda wSl
    sta MMC5_MULB
    lda MMC5_MULB
    sta wP
    lda wSl + 1
    sta MMC5_MULB
    clc
    lda MMC5_MULA
    adc wP
    sta wP
    lda MMC5_MULB
    adc #0
    sta wP + 1
    bit wDir
    bmi @accDown
    clc
    lda wX0
    adc wP
    sta wX0
    lda wX1
    adc wP + 1
    sta wX1
    bcc @done
    inc wX2
    rts
@accDown:
    sec
    lda wX0
    sbc wP
    sta wX0
    lda wX1
    sbc wP + 1
    sta wX1
    bcs @done
    dec wX2
@done:
    rts
.endproc

; A split screen's walk: the lines it has records for (tools/nesfin.py SPLIT_LINES)
SplitGapT:                                  ; by line: 0 if it has a record, else not
    .repeat LINES, k
        .if (k < SPLIT_SIX && (k & 1) = 0) || (k >= SPLIT_SIX && ((k - SPLIT_SIX) & 3) = 0)
            .byte 0
        .else
            .byte 1
        .endif
    .endrepeat


.proc SplitSlopes
    lda wSl
    asl a
    sta wS2
    lda wSl + 1
    rol a
    sta wS2 + 1
    lda #0
    rol a
    sta wS2 + 2
    lda wS2
    asl a
    sta wS4
    lda wS2 + 1
    rol a
    sta wS4 + 1
    lda wS2 + 2
    rol a
    sta wS4 + 2
    rts
.endproc

; x += slope, one line
.proc StepX
    bit wDir
    bmi @down
    clc
    lda wX0
    adc wSl
    sta wX0
    lda wX1
    adc wSl + 1
    sta wX1
    bcc :+
    inc wX2
:   rts
@down:
    sec
    lda wX0
    sbc wSl
    sta wX0
    lda wX1
    sbc wSl + 1
    sta wX1
    bcs :+
    dec wX2
:   rts
.endproc

; ----------------------------------------------------------------------------------------
; Finalize: the spans -> the back buffer's records 1..LINES.
; ----------------------------------------------------------------------------------------
; One line.  Y = the line (0..63); stripe: the zero page pointer its pair of shades is read by.
.macro FIN_LINE recNT, recRow, recX, recLo, recBank, stripe, RowW, RowXB, sfx
    .local slowL, slowR, noneR, noneL, full, right, store, done, leftX, rightX, lpage1, rpage1
    .local slowLJ, slowRJ, noneRJ, out
    lda spanLH, y
    cmp #3
    bne slowLJ
    lda spanRH, y
    cmp #3
    bne slowRJ
    lda spanRL, y                           ; (the carry set: both 3)
    sbc spanLL, y
    beq noneRJ
    bcc noneRJ
    tax
    lda RowXB, x                            ; (the carry set)
    sbc spanLL, y
    sta recX + REC0, y
    sta finX
    lda #$FF
    adc #0
    and #4
    sta recNT + REC0, y
    lda RowW, x
    sta recRow + REC0, y
    tax
    lda finX
    lsr a
    lsr a
    lsr a
    ora RowLo, x
    sta recLo + REC0, y
    lda RowBase, x
    clc
    adc (stripe), y
    sta recBank + REC0, y
    jmp out
slowLJ:
    jmp slowL
slowRJ:
    jmp slowR
noneRJ:
    jmp noneR

slowL:
    bcc :+                                  ; the left edge is off the right of the screen
    jmp noneR
:   lda spanRH, y                           ; ... or off the left of it
    cmp #3
    beq right
    bcs full
    lda .ident(.concat("NoneLNT", sfx)), y                          ; the road is off the left
    sta recNT + REC0, y
    lda .ident(.concat("NoneLRow", sfx)), y
    sta recRow + REC0, y
    lda .ident(.concat("NoneLX", sfx)), y
    sta recX + REC0, y
    lda .ident(.concat("NoneLLo", sfx)), y
    sta recLo + REC0, y
    lda .ident(.concat("NoneLBase", sfx)), y
    jmp done
full:
    lda FullRec
    sta recNT + REC0, y
    lda FullRec + 1
    sta recRow + REC0, y
    lda FullRec + 2
    sta recX + REC0, y
    lda FullRec + 3
    sta recLo + REC0, y
    lda FullRec + 4
    jmp done

right:                                      ; only the right edge: w = r - l, 511 at most
    sec
    lda spanRL, y
    sbc spanLL, y
    tax
    lda #3
    sbc spanLH, y
    beq rightX
    cmp #1
    beq rpage1
    ldx #$FF
rpage1:
    lda #0                                  ; x = -xb[w] - r, of 512
    sec
    sbc RowXB + 256, x
    sec
    sbc spanRL, y
    sta recX + REC0, y
    sta finX
    lda #0
    rol a
    asl a
    asl a
    sta recNT + REC0, y
    lda RowW + 256, x
    jmp store
rightX:
    lda #0
    sec
    sbc RowXB, x
    sec
    sbc spanRL, y
    sta recX + REC0, y
    sta finX
    lda #0
    rol a
    asl a
    asl a
    sta recNT + REC0, y
    lda RowW, x
    jmp store

slowR:
    bcc noneR                               ; (r is left of the screen: r <= l)
    sec                                     ; only the left edge: w = r - l, 511 at most
    lda spanRL, y
    sbc spanLL, y
    tax
    lda spanRH, y
    sbc #3
    beq leftX
    cmp #1
    beq lpage1
    ldx #$FF
lpage1:
    lda RowXB + 256, x
    sec
    sbc spanLL, y
    sta recX + REC0, y
    sta finX
    lda #$FF
    adc #0
    and #4
    sta recNT + REC0, y
    lda RowW + 256, x
    jmp store
leftX:
    lda RowXB, x
    sec
    sbc spanLL, y
    sta recX + REC0, y
    sta finX
    lda #$FF
    adc #0
    and #4
    sta recNT + REC0, y
    lda RowW, x
    jmp store

noneR:
    lda .ident(.concat("NoneRNT", sfx)), y
    sta recNT + REC0, y
    lda .ident(.concat("NoneRRow", sfx)), y
    sta recRow + REC0, y
    lda .ident(.concat("NoneRX", sfx)), y
    sta recX + REC0, y
    lda .ident(.concat("NoneRLo", sfx)), y
    sta recLo + REC0, y
    lda .ident(.concat("NoneRBase", sfx)), y
    jmp done
store:                                      ; A = the row
    sta recRow + REC0, y
    tax
    lda finX
    lsr a
    lsr a
    lsr a
    ora RowLo, x
    sta recLo + REC0, y
    lda RowBase, x
done:
    clc
    adc (stripe), y
    sta recBank + REC0, y
out:
.endmacro

.segment "REND"

; (from line QUAD_FROM on only every second line has a record: four scanlines to it)
.macro FINALIZE buf
    .local far, near, quad
    ldy #0
far:
    FIN_LINE buf, buf + RECS, buf + 2 * RECS, buf + 3 * RECS, buf + 4 * RECS, finP, ::RowW, ::RowXB, ""
    iny
    cpy #FAR_N
    beq :+
    jmp far
:
near:
    FIN_LINE buf, buf + RECS, buf + 2 * RECS, buf + 3 * RECS, buf + 4 * RECS, finQ, ::RowW, ::RowXB, ""
    iny
    cpy #QUAD_FROM
    beq :+
    jmp near
:
.if ::QUAD_FROM < ::LINES
quad:
    FIN_LINE buf, buf + RECS, buf + 2 * RECS, buf + 3 * RECS, buf + 4 * RECS, finQ, ::RowW4, ::RowXB4, ""
    iny
    iny
    cpy #LINES
    beq :+
    jmp quad
:
.endif
.endmacro
.assert QUAD_FROM > FAR_N && (QUAD_FROM & 1) = 0, error, "QUAD_FROM"

; A gap in the road (OLD PORT, RING ROAD): lines hGapD .. hGapD + hGapN - 1 (objects.s
; GapLines) show the ground over again with no road (the third nametable's rows from GAP_ROW),
; slid so that the middle of those rows is where the middle of the road would be.  The Game
; Boy's GapScroll; tools/nesfin.py gap_scroll is this.
.macro GAP_SCROLL buf, base, sfx, split
    .local each, next, done, lOn, both, rOn, set, far
    lda hGapN
    bne :+
    jmp done
:   clc
    adc hGapD
    sta finX                                ; (one past the last line)
    lda hGapD
    sec
    sbc #D_TOP
    tay                                     ; the line's index
each:
.if split
    cpy #SPLIT_SIX                          ; (a line with no record of its own: nothing)
    bcs :+
    tya
    lsr a
    bcc :++                                 ; (an even line: it has)
    jmp next
:   tya
    sec
    sbc #SPLIT_SIX
    and #3
    beq :+
    jmp next
:
.else
    cpy #QUAD_FROM                          ; (a line with no record of its own: nothing)
    bcc :+
    tya
    eor #QUAD_FROM
    lsr a
    bcs next
:
.endif
    lda spanLH, y                           ; the left edge at x 1 or more (or no road)
    cmp #3
    bcc rOn
    bne lOn
    lda spanLL, y
    beq rOn
lOn:
    lda spanRH, y
    cmp #4
    bcs :+
    clc                                     ; the right edge left of the screen's right too:
    lda spanLL, y                           ; half way between
    adc spanRL, y
    tax
    lda spanLH, y
    adc spanRH, y
    ror a
    txa
    ror a
    jmp set
:   clc                                     ; ... or not: half a straight road on from the left
    lda spanLL, y
    adc GapHalfT, y
    jmp set
rOn:
    lda spanRH, y
    cmp #3
    bne :+
    lda spanRL, y
    beq :+
    sec                                     ; half a straight road back from the right
    sbc GapHalfT, y
    jmp set
:   lda #128                                ; neither: the middle
set:
    eor #$FF                                ; x = 128 - mid
    sec
    adc #128
    sta buf + 2 * RECS + base, y
    lsr a
    lsr a
    lsr a
    ora .ident(.concat("GapLoT", sfx)), y
    sta buf + 3 * RECS + base, y
    lda #8
    sta buf + base, y
    lda .ident(.concat("GapRowT", sfx)), y
    sta buf + RECS + base, y
    cpy #FAR_N
    bcs far
    lda (finP), y
    jmp :+
far:
    lda (finQ), y
:   clc
    adc .ident(.concat("GapBaseT", sfx)), y
    sta buf + 4 * RECS + base, y
next:
    iny
    tya
    clc
    adc #D_TOP
    cmp finX
    bcs done
    jmp each
done:
.endmacro

.proc Finalize
    jsr StripesAt
    lda back
    beq :+
    jmp FinalizeB
:   FINALIZE bufA
    GAP_SCROLL bufA, REC0, "", 0
    rts
.endproc

; the style's tables at $A000, its near stripes at $8000; finP, finQ the picture's rows of
; pairs of shades (by line: far, near)
.proc StripesAt
    lda trkStyle
    asl a
    adc trkStyle                            ; three banks a style
    adc #BANK_STYLE0 | $80
    sta MMC5_PRGA
    adc #1
    bit wS + 1
    bpl :+
    adc #1                                  ; (carry clear)
:   BANK8_A
    ; far stripes: FarRows + 16 * (distance / 16 & 255)
    lda wS + 2
    sta rT0
    lda wS + 1
    lsr rT0
    ror a
    lsr rT0
    ror a
    lsr rT0
    ror a
    lsr rT0
    ror a                                   ; distance / 16, low byte
    sta rT0
    lda #0
    sta finP + 1
    lda rT0
    asl a
    rol finP + 1
    asl a
    rol finP + 1
    asl a
    rol finP + 1
    asl a
    rol finP + 1
    sta finP
    lda finP + 1
    adc #>FarRows                           ; (carry clear)
    sta finP + 1
    ; near stripes: $8000 + 64 * (distance & 127), less FAR_N for the index
    lda wS + 1
    and #$7F
    sta rT0
    lda #0
    sta finQ + 1
    lda rT0
    lsr a
    ror finQ + 1                            ; x 64 = x 256 / 4
    lsr a
    ror finQ + 1
    ora #$80
    sta rT0
    sec
    lda finQ + 1
    sbc #FAR_N
    sta finQ
    lda rT0
    sbc #0
    sta finQ + 1
    rts
.endproc

.proc FinalizeB
    FINALIZE bufB
    GAP_SCROLL bufB, REC0, "", 0
    rts
.endproc

.segment "CODE"

;----------------------------------------------------------------------------------------
; A split screen's view (src/split.s): a record for each of lines 0, 2 .. SPLIT_SIX - 2
; (three scanlines) and SPLIT_SIX, + 4 .. 60 (six), into the back buffer: the first player's at record
; 1 + the line, the second's at 2 + the line (the line interrupt's tables go through them in
; their order).  tools/nesfin.py finalize_split is this.
; ----------------------------------------------------------------------------------------
.segment "REND"

.macro FIN_SPLIT buf, base
    .local far, near, six
    ldy #0
far:
    FIN_LINE buf + base - REC0, buf + RECS + base - REC0, buf + 2 * RECS + base - REC0, buf + 3 * RECS + base - REC0, buf + 4 * RECS + base - REC0, finP, ::RowW, ::RowXB, ""
    iny
    iny
    cpy #FAR_N + 1
    beq :+
    jmp far
:
near:
    FIN_LINE buf + base - REC0, buf + RECS + base - REC0, buf + 2 * RECS + base - REC0, buf + 3 * RECS + base - REC0, buf + 4 * RECS + base - REC0, finQ, ::RowW, ::RowXB, ""
    iny
    iny
    cpy #SPLIT_SIX
    beq :+
    jmp near
:
six:
    FIN_LINE buf + base - REC0, buf + RECS + base - REC0, buf + 2 * RECS + base - REC0, buf + 3 * RECS + base - REC0, buf + 4 * RECS + base - REC0, finQ, ::RowW4, ::RowXB4, ""
    iny
    iny
    iny
    iny
    cpy #64
    beq :+
    jmp six
:   GAP_SCROLL buf, base, "", 1
    rts
.endmacro
.assert (FAR_N & 1) = 1 && FAR_N + 1 < SPLIT_SIX, error, "FIN_SPLIT's far lines"

; A = the player (0, 1).  (The style's split twin at $A000: three and six scanlines a line.)
.proc FinalizeSplit
    pha
    jsr StripesAt                           ; (as Finalize: finP, finQ)
    lda trkStyle
    clc
    adc #BANK_SPLIT0 | $80
    sta MMC5_PRGA
    pla
    asl a
    ora back
    tax
    lda SplitFinLo, x
    sta src
    lda SplitFinHi, x
    sta src + 1
    jmp (src)
.endproc

SplitFinLo: .byte <SplitFinA1, <SplitFinB1, <SplitFinA2, <SplitFinB2
SplitFinHi: .byte >SplitFinA1, >SplitFinB1, >SplitFinA2, >SplitFinB2

.proc SplitFinA1
    FIN_SPLIT bufA, 1
.endproc
.proc SplitFinB1
    FIN_SPLIT bufB, 1
.endproc
.proc SplitFinA2
    FIN_SPLIT bufA, 2
.endproc
.proc SplitFinB2
    FIN_SPLIT bufB, 2
.endproc

.segment "CODE"
