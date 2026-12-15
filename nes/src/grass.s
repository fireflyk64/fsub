; The wind in GOLD WIND's grass (fsub2/src/main.asm GrassStep, its original Game Boy's
; build; tools/gen_grass.py the script and what it is made for).  A few cells of the ground's
; two nametables are written each picture, so that their blades lean the other way or are
; lit by the gust.  The script goes round once for each of the car's gusts (src/drive.s:
; hDriven's bit 6, the Game Boy's hGameFrame in its DMG build), a step a picture and never
; two, waiting if it is ahead; at each round's start it is picked for the wind where the car
; is: the gust crosses the field the way it pushes the car.
;
; The cells go through a queue (gq*): GrassStep fills it once a picture, after the picture
; is drawn, and the vertical blank writes it to the screen before anything else (GRASS_VBLANK
; in Nmi), GRASS_NMI cells a frame at most: a step of GRASS_MOST is written over its picture's
; two frames.  GrassStep fills it only when it is empty (it waits for the blank if not), and
; sets gqN last: so no flag is wanted between the two.

.segment "ZEROPAGE"
gqN:        .res 1          ; cells in the queue (the vertical blank takes them from the top)

.segment "WBSS"
gqHi:       .res GRASS_MOST ; the queue: the cell's address in the nametables, its tile
gqLo:       .res GRASS_MOST
gqVal:      .res GRASS_MOST
wGrassAt:   .res 1          ; the script's next step,
wGrassPtr:  .res 2          ; ... where that is in it,
wGrassBank: .res 1          ; ... the bank it is in (BANK_GRASS: the wind to the right, + 1 left)
wGrassWind: .res 1          ; ... and the wind it was picked for
wGrassN:    .res 1
wGrassMoved: .res 1         ; the nametables are not as LoadTrack put them

; In the vertical blank, first: up to GRASS_NMI cells of the queue to the nametables.
; (29 cycles a cell, 33 with the page crossed; 9 with the queue empty: see tools/check_grass.py)
.macro GRASS_VBLANK
    ldx gqN
    beq @grassDone
    bit PPUSTATUS
    ldy #GRASS_NMI
@grassCell:
    lda gqHi - 1, x
    sta PPUADDR
    lda gqLo - 1, x
    sta PPUADDR
    lda gqVal - 1, x
    sta PPUDATA
    dex
    beq @grassLast
    dey
    bne @grassCell
@grassLast:
    stx gqN
@grassDone:
.endmacro

; The vertical blank's room, measured (tools/check_grass_nmi.py, a build with NMITEST): where
; the blank's writes to the screen end, a delay of 10 x tNmiPad cycles, then the MMC5's "in
; frame" flag into tNmiLate (bit 6: the PPU has begun the picture).
.ifdef NMITEST
.segment "WBSS"
tNmiPad:    .res 1
tNmiLate:   .res 1
.endif
.macro GRASS_NMI_TEST
.ifdef NMITEST
    ldx tNmiPad
    beq @nmiTest
@nmiPad:
    bit z:dummy
    nop
    dex
    bne @nmiPad
@nmiTest:
    lda MMC5_IRQSTAT
    sta tNmiLate
.endif
.endmacro

.segment "CODE"

; once a picture, after it is drawn (play only)
.proc GrassStep
.ifdef NOGRASS
    rts                                     ; (a build without the wind: its cost, tools/prof.py)
.endif
    lda wTrack
    cmp #GRASS_TRACK
    beq :+
    rts
:   lda gqN                                 ; (the last step's cells not all written yet:
    bne :-                                  ; the vertical blank does them)
    lda hDriven
    lsr a                                   ; (a picture is two of the game's steps)
    sec
    sbc wGrassAt
    and #GRASS_STEPS - 1
    cmp #GRASS_STEPS / 2
    bcc :+
    rts                                     ; ahead of the car's gusts: wait
:
    lda wGrassAt
    bne @go
    ldx wS + 2                              ; a new round: which way does it blow here?  (as
    lda wWind, x                            ; it did, where it does not)
    beq :+
    sta wGrassWind
:   lda wGrassWind
    asl a
    lda #BANK_GRASS | $80
    adc #0
    sta wGrassBank
    lda #$00
    sta wGrassPtr
    lda #$80
    sta wGrassPtr + 1
@go:
    lda wGrassBank
    BANK8_A
    lda wGrassPtr
    sta src
    lda wGrassPtr + 1
    sta src + 1
    ldy #0
    lda (src), y                            ; the step: n, then n x (address high, low, tile)
    beq @next
    sta wGrassN
    tax                                     ; (into the queue from the top down: the blank
@copy:                                      ; takes the script's first first; 41 cycles
    iny                                     ; a cell)
    lda (src), y
    sta gqHi - 1, x
    iny
    lda (src), y
    sta gqLo - 1, x
    iny
    lda (src), y
    sta gqVal - 1, x
    dex
    bne @copy
    lda wGrassN
    sta gqN                                 ; (last: the blank may take them now)
    sta wGrassMoved
@next:
    iny
    tya
    clc
    adc src
    sta wGrassPtr
    lda src + 1
    adc #0
    sta wGrassPtr + 1
    ldx wGrassAt                            ; (the step is made: after the queue, for
    inx                                     ; tools/check_grass.py)
    txa
    and #GRASS_STEPS - 1
    sta wGrassAt
    BANK8 BANK_GAME
    rts
.endproc

; tMode 1 (tools/check.py: the ground against its reference): the nametables as LoadTrack
; puts them, every cell calm.  If the wind has written to them (in the race the test began
; from), the track is loaded again.
.proc GrassUndo
    lda wGrassMoved
    beq :+
    lda #0
    sta wGrassMoved
    sta wGrassAt
    jmp NewTrack
:   rts
.endproc
