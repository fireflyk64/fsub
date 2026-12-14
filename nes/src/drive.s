; The car and its handling (fsub2/src/drive.asm).  To be ported: until then the car goes
; along the middle of the road; Left and Right move it across, B goes.

.segment "ZEROPAGE"
wS:      .res 3             ; the car: along the lap, 16.8 (units; a lap is 16384)
wA:      .res 2             ; ... across the road, 8.8 signed (104/64 of a unit)
wTheta:  .res 3             ; ... its heading against the road, 8.16 signed (192 steps a turn)

.segment "GAME"

.proc Drive
    lda hKeys
    and #PADF_B
    beq :+
    clc
    lda wS + 1
    adc #6
    sta wS + 1
    bcc :+
    inc wS + 2
    lda wS + 2
    and #63
    sta wS + 2
:   lda hKeys
    and #PADF_LEFT
    beq :+
    dec wA + 1
:   lda hKeys
    and #PADF_RIGHT
    beq :+
    inc wA + 1
:   rts
.endproc
