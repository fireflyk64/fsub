; The rivals (fsub2/src/rivals.asm, the original Game Boy's build: its IF DEF(DMG) sides).
; Each is a distance along the lap ahead of the player (signed, 16.8 units), a place across
; the road (wA's units, + = right) and a skill.  Its pace is the track's for the chunk it is
; in plus its skill, quicker when behind the player, halved while it reels from a bump.
;
;   InitRivals   the grid, at a race's start
;   MoveRivals   once a step of the game (GameSteps): the logic, bit for bit the Game Boy's
;   PlaceRivals  once a picture, after RenderRoad: every car's shape (PutShape)
;
; Split play keeps only records 0..2 in the active order. SplitSync refreshes
; the two remote records from the other player after each picture's steps.
;
; Where a rival shows is the Game Boy's method with the NES picture's numbers
; (tools/gen_rivals.py): its ground line from its depth, its x its fraction of the way
; between the road's two edges on that line.
;
; RIVTEST (ca65 -DRIVTEST: tools/check_place.py builds it into build/rivtest) is the build
; check_place.py runs: the same code, with the two tests of the screen's timing answered by
; the check, and every PutShape noted (the OBJTEST build, check_objdraw.py's, has the same).  (The logic is checked in the whole game:
; tools/check_game.py.)  RIV_NOMOVE, RIV_NOPLACE leave a routine out, to
; measure what it costs (check_place.py --prof).

.include "rival_tabs.inc"

.segment "ZEROPAGE"
hRiv:    .res 1             ; the rival in hand: its record's offset in wRivals
hRi:     .res 1             ; PlaceRivals: its place in wOrder
hRa:     .res 1             ; Project: across the road
hRd:     .res 1             ; ... -> its ground line
hRk:     .res 1             ; ... the stretch of road it is in (0: the car's own chunk)
hRt:     .res 1             ; ... and how far into it
hRw:     .res 1             ; ... the road's width on its line
hRturn:  .res 1             ; ... how it leans ($FF: not worked out)
hShown:  .res 1             ; rivals drawn so far
hRlate:  .res 1             ; the picture is running late
hRflag:  .res 1             ; the player's car is in
hRo:     .res 1             ; the car's place in its chunk
hSk:     .res 1             ; MoreRoad: the chunk being crossed
hSc:     .res 1             ; ... and a chunk's curve
hRlen:   .res 1
hPhi:    .res 2             ; the road's heading against the view where it is summed to
hZ:      .res 2             ; ... and its depth
rvX:     .res 2             ; Project -> x + 768 (as the road's edges are kept)
rvB:     .res 1             ; the Game Boy's b, c, d, e where a routine wants them
rvC:     .res 1
rvD:     .res 1
rvE:     .res 1
rvT:     .res 1
rvFlash: .res 1                 ; the player's car in its flash palette this picture (the rail)
rvH:     .res 1
rvI:     .res 1
rvShape: .res 1

.segment "WBSS"
.ifndef SOLO
wRivHull:  .res R_SIZE * (NUM_RIVALS - 1) + 1   ; by record (its offset): RIV_HULL x its hull
.endif
wRivals:   .res R_SIZE * NUM_RIVALS
wFieldN:   .res 1
wFieldEnd: .res 1
wPairs:    .res 1
wSegZ:     .res 2 * (NSEG + 1)  ; the road ahead by chunk: depth at its start,
wSegPhi:   .res 2 * (NSEG + 1)  ; heading against the view there (steps, 8.8),
wSegC:     .res NSEG + 1        ; its curve (one more of each than the Game Boy has: a car
wSegCos:   .res NSEG            ; in the fifth stretch makes it write a sixth there, over
wSegIdx:   .res 1               ; the arrays that follow), its chord's cosine
wSegSign:  .res 1
wNSeg:     .res 1
wSegGone:  .res 1
wOrder:    .res NUM_RIVALS      ; the rivals' records, nearest behind us first
wRivCap:   .res 1
wLinked:   .res 1               ; 0 alone; 1, 2: a split screen's first or second player (as
                                ; the Game Boy's LINK_MASTER, LINK_SLAVE: the first is on the left)
rvMove:    .res 1               ; (MoveRivals: the record's flag)
wShove:    .res 2               ; a bump still sliding us (8.8, wA's)
wDsAcc:    .res 2               ; how far we went in this picture's steps so far
wDsUse:    .res 2               ; ... in all of them
wLateCount: .res 2              ; pictures the rivals were left as they were (a meter)
hSortAt:   .res 1               ; (the Game Boy's high RAM; no need of zero page here)
hRofs:     .res 1
hRchunk:   .res 1

; --- owned by another module: move at the merge ------------------------------------------
; (wS, wA, wTheta are drive.s's already; wLevel, wCar, hFrame, hSteps, hStepsN main.s's)
wRailCool: .res 1               ; drive: counted down here, a step at a time
wDepart:   .res 1               ; hud: past the flag: 1 the car is off up the road, 2 gone
wGone:     .res 3               ; hud: ... how far ahead of the camera
wZ:        .res 2               ; objects: ... how high (the Game Boy's pixels, 8.8)
wGapChunk: .res 1               ; objects: the chunk the gap in the road is in ($FF: none)
wBoomPick: .res 2               ; objects: which noise each half of the wreck is, its flips
STATE_COUNT = 1                 ; hud
BOOM_THIN   = 18                ; objects (the original Game Boy's: counted in pictures)
BOOM_END    = 32
BOOM_STEP   = 2

.segment "GAME"

; --- end of what other modules own -------------------------------------------------------

; The screen's timing, read where the Game Boy reads rLY and hTicks.  Nothing is read from
; the machine: `since` is the vertical blanks since the picture on the screen went up (the
; Game Boy's hTicks), `splitI` the record the line interrupt hands out next: 0 and 1 above
; the ground, 2 from scanline GROUND_Y - 1, two fifths into a frame.
LATE_SPLIT = 2                  ; a picture's second frame this far on: it is late
LEAN_SPLIT = 2                  ; ... and the leans are left as they were
HERO_SHAKE = 2                  ; the car rattles on the rail: this far side to side
RAIL_FLASH = 10                 ; steps the player's car flashes after a knock from the rail
GRID_SHAKE = 2                  ; ... and up and down on the grid
WRECK_HALF = 6                  ; the wreck's two halves: their middles from the car's
SHADOW_Y   = HERO_Y + 1

.if !(.defined(SOLO) .or .defined(OBJTEST))
HullGrid:                       ; a rival's hull by the player's car (a row) and its record
    .byte 2, 1, 3, 2, 1, 3, 0
    .byte 2, 3, 0, 2, 1, 3, 0
    .byte 1, 3, 0, 2, 1, 3, 0
    .byte 2, 1, 0, 2, 1, 3, 0
.endif
RivPal:                         ; a livery (R_PAL's low bits: 1..6: the Color's red, blue,
    .byte 1, 1, 1, 3, 2, 2, 3, 1  ; yellow (white here), green, purple, orange) -> the palette
RivVar:                         ; ... and the shapes' copy: the body in its colour 1 or 2
    .byte RIV_A, RIV_A, RIV_B, RIV_B, RIV_A, RIV_B, RIV_A, RIV_A

.if .defined(RIVTEST) .or .defined(OBJTEST)
; ----------------------------------------------------------------------------------------
; The check's side (check_place.py): the timing's two answers, and PutShape's calls noted.
; ----------------------------------------------------------------------------------------
.segment "WBSS"
tRivLate: .res 1                ; PlaceRivals: this picture is late
tRivLean: .res 1                ; ... bit hRi: that rival's lean is worked out
tRivLogN: .res 1                ; PutShape's calls this picture: how many, and for each
tRivLog:  .res 6 * 20           ; the shape, shX (2), shY, shPal, shLean
.segment "GAME"

; PutShape, noted
.proc RivPut
    pha
    lda tRivLogN
    cmp #20
    bcs @full
    asl a
    adc tRivLogN
    asl a                       ; 6 a call
    tax
    pla
    pha
    sta tRivLog, x
    lda shX
    sta tRivLog + 1, x
    lda shX + 1
    sta tRivLog + 2, x
    lda shY
    sta tRivLog + 3, x
    lda shPal
    sta tRivLog + 4, x
    lda shLean
    sta tRivLog + 5, x
    inc tRivLogN
@full:
    pla
    jmp PutShape
.endproc
.define PUT jsr RivPut
.else
.define PUT jsr PutShape
.endif

; ----------------------------------------------------------------------------------------
; A race's start: the grid, the level's pace on every rival's skill (with NONE they sit out
; of the way), the order as they stand.  wLevel is the menu's.  (The Game Boy clears all its
; RAM before a race; what is the rivals' own is cleared here.)
; ----------------------------------------------------------------------------------------
.proc InitRivals
.ifndef SOLO
.ifndef OBJTEST                             ; (the objects' test build has no room for it, nor a use)
    ; Each rival's hull, by the player's car (HullGrid, as fsub2 rivals.asm's: the fastest
    ; rival an ARROW, the next a COMET, then a HORNET, then a BISON; the other three the
    ; hulls that are not the player's; two of every hull on the grid).  Kept as what is
    ; added to the shape (RIV_HULL x the hull), by record.
    lda wCar
    and #3
    sta rvT
    asl a
    asl a
    asl a
    sec
    sbc rvT                                 ; x 7
    tay
    ldx #0
@hull:
    lda HullGrid, y
    asl a
    asl a
    asl a
    sta wRivHull, x
    iny
    txa
    clc
    adc #R_SIZE
    tax
    cpx #R_SIZE * NUM_RIVALS
    bne @hull
.endif
    lda wLinked                             ; two players: the other player's rival and the
    beq :+                                  ; other player (records 1, 2) fly that player's
    lda wCar                                ; hull, and this player's rival this player's:
    and #3                                  ; here the one car the menu picked
    asl a
    asl a
    asl a
    sta wRivHull
    sta wRivHull + R_SIZE
    sta wRivHull + 2 * R_SIZE
:
.endif
    ldx #R_SIZE * NUM_RIVALS - 1
:   lda RivalStart, x
    sta wRivals, x
    dex
    bpl :-
    lda wLinked                             ; two players: our one rival leads the grid, in
    beq @ownDone                            ; the outside lane on our side
    ldx #R_SIZE - 1
:   lda LinkRival, x
    sta wRivals, x
    dex
    bpl :-
    lda #<-33
    ldx wLinked
    cpx #1
    beq :+
    lda #33
:   sta wRivals + R_A
    sta wRivals + R_AIM
@ownDone:
    ldy wLinked
    lda #NUM_RIVALS
    cpy #0
    beq :+
    lda #3
:   sta wFieldN
    sta wPairs
    dec wPairs
    asl a
    asl a
    asl a
    asl a
    sta wFieldEnd
    ldx #hRchunk - wSegZ                    ; (all after the records)
    lda #0
:   sta wSegZ, x
    dex
    bpl :-
    sty wLinked
    ldy wLevel
    lda LevelPace, y
    sta rvT
    ldx #0
    ldy #0
@level:
    lda wRivals + R_SLOW, x
    bne @noLevel                            ; (a backmarker is slow at every level)
    clc
    lda wRivals + R_SKILL, x
    adc rvT
    sta wRivals + R_SKILL, x
@noLevel:
    lda wLevel
    bne @races
    lda #PARK_HI                            ; (a lap and three quarters behind, for good)
    sta wRivals + R_HI, x
    lda #RF_PARKED
    sta wRivals + R_FLAG, x
@races:
    txa
    sta wOrder, y                           ; nearest behind first: on the grid, as they stand
    iny
    clc
    adc #R_SIZE
    tax
    cpx #R_SIZE * NUM_RIVALS
    bne @level
    jmp LinkGrid
.endproc

; Two players (a split screen, the Game Boy's link mode): the other player beside us (record
; 2) and its rival (record 1, off the road until SplitSync places it), ours (record 0) as
; InitRivals left it, the rest parked.
.proc LinkGrid
    lda wMode
    cmp #MODE_LINK
    beq :+
    rts
:   lda #1                                  ; the place on the grid: as many as race
    sta wPlace
    ldx #0
@park:
    lda #PARK_HI
    sta wRivals + R_HI, x
    lda #RF_PARKED
    sta wRivals + R_FLAG, x
    txa
    clc
    adc #R_SIZE
    tax
    cpx #R_SIZE * NUM_RIVALS
    bne @park
    lda wLinked
    bne :+
    rts
:   lda #2                                  ; two of us ...
    sta wPlace
    lda wLevel                              ; ours races (at any level but NONE)
    beq @noneOfOurs
    lda #4                                  ; ... and a rival each
    sta wPlace
    lda #0
    sta wRivals + R_HI
    sta wRivals + R_FLAG
@noneOfOurs:
    lda #RF_REMOTE | RF_PARKED
    sta wRivals + R_SIZE + R_FLAG
    lda wLinked                             ; the rivals green (the first player's) and purple
    clc                                     ; (the second's) in both views
    adc #3 | RIVAL_OBP
    sta wRivals + R_PAL
    eor #1
    sta wRivals + R_SIZE + R_PAL
    lda #1 | RIVAL_OBP                      ; the other player: the second is red (as their own
    ldx wLinked                             ; car in their view: Player), the first white
    cpx #1
    beq :+
    lda #3 | RIVAL_OBP
:   sta wRivals + 2 * R_SIZE + R_PAL
    lda #0                                  ; the other player, on the grid beside us
    sta wRivals + 2 * R_SIZE + R_FRAC
    sta wRivals + 2 * R_SIZE + R_LO
    sta wRivals + 2 * R_SIZE + R_HI
    sta wRivals + 2 * R_SIZE + R_SLOW
    lda #RF_REMOTE
    sta wRivals + 2 * R_SIZE + R_FLAG
    lda #11                                 ; the first on the left, the second on the right
    ldx #<-11
    ldy wLinked
    cpy #1
    beq :+
    lda #<-11
    ldx #11
:   sta wRivals + 2 * R_SIZE + R_A
    sta wRivals + 2 * R_SIZE + R_AIM
    stx wA + 1
    rts
.endproc

; At 128 units the two AI sprites sit above the players' 8x16 tiles.
; Starting at 40 put ten sprites on a scanline and hid the fourth car.
LinkRival:
    .byte 0, 128, 0, 8, 0, <-33, <-33, 3 | RIVAL_OBP, 0, 0, 0, 0, 0, 0, 0, 0
MODE_LINK = 2

; ----------------------------------------------------------------------------------------
; Move every rival a step, and bump the player off any it touches.  As the original Game
; Boy's build: the order, the field's pace, the bump's slide are a step's; the cars
; themselves are moved once a picture, at its last step, by as many steps' pace as it has
; against how far we went in all of them.
; ----------------------------------------------------------------------------------------
.proc MoveRivals
.ifdef OBJTEST                              ; (check_objects.py's logic mode: its tape stands
    lda tMode                               ; in for this module)
    cmp #2
    bne :+
    rts
:
.endif
.ifdef RIV_NOMOVE
    rts
.endif
    lda wLevel
    bne @someone
    lda wLinked
    bne @someone
    rts                                     ; (nobody to move, nor anybody to touch)
@someone:
    ; wOrder is kept nearest-behind to furthest-ahead by comparing one neighbouring pair a
    ; step: the order only changes when somebody overtakes
    ldx hSortAt
    inx
    cpx wPairs
    bcc :+
    ldx #0
:   stx hSortAt
    ldy wOrder, x
    sty rvD                                 ; the first of the pair
    lda wOrder + 1, x
    sta rvE                                 ; ... and the second
    tax
    sec
    lda wRivals + R_LO, y
    sbc wRivals + R_LO, x
    lda wRivals + R_HI, y
    sbc wRivals + R_HI, x                   ; first - second: negative as it should be
    bmi @sorted
    bne @swap
    ; On the split grid the two AI cars are level. Swapping tied cars
    ; every picture can permanently starve one of alternate projections.
    bit splitOn
    bpl @swap
    lda wRivals + R_LO, y
    cmp wRivals + R_LO, x
    beq @sorted
@swap:
    ldx hSortAt
    lda rvE
    sta wOrder, x
    lda rvD
    sta wOrder + 1, x
@sorted:
    lda wState                              ; (on the grid until the countdown is over)
    cmp #STATE_COUNT
    beq @capDone
    ldx wRivCap                             ; off the grid: the field's pace builds up
    inx
    beq @capDone
    stx wRivCap
@capDone:
    lda wRailCool
    beq :+
    dec wRailCool
:   lda wShove                              ; a bump still sliding us
    ora wShove + 1
    beq @noShove
    clc
    lda wA
    adc wShove
    sta wA
    lda wA + 1
    adc wShove + 1
    sta wA + 1
    lda wShove
    sta rvE
    lda wShove + 1                          ; a quarter of it dies away
    cmp #$80
    ror a
    ror rvE
    cmp #$80
    ror a
    ror rvE
    sta rvD
    sec
    lda wShove
    sbc rvE
    tax
    lda wShove + 1
    sbc rvD
    tay
    bne @shoveNeg
    cpx #$20
    bcs @shoveKeep
    bcc @shoveZero
@shoveNeg:
    cmp #$FF
    bne @shoveKeep
    cpx #$E0
    bcc @shoveKeep
@shoveZero:
    ldx #0
    ldy #0
@shoveKeep:
    stx wShove
    sty wShove + 1
@noShove:
    ; --- one rival's pace a picture, in turn (at its last step): the track's for its chunk,
    ;     plus its skill, more when it is behind us, halved while it reels
    lda hSteps
    cmp #1
    beq :+
@toPaceDone:
    jmp @paceDone
:   lda hFrame
    and #7
    cmp #NUM_RIVALS
    bcs @toPaceDone
    asl a
    asl a
    asl a
    asl a
    tax
    lda wRivals + R_FLAG, x
    bne @toPaceDone
    clc
    lda wS + 1
    adc wRivals + R_LO, x
    sta hRofs
    lda wS + 2
    adc wRivals + R_HI, x
    and #63
    sta hRchunk
    tay
    lda wPaceTab, y
    sta rvT
    lda wRivals + R_SKILL, x                ; + skill (signed)
    bmi @slowSkill
    clc
    adc rvT
    bcc @skilled
    lda #255
    bne @skilled
@slowSkill:
    clc
    adc rvT
    bcs @skilled
    lda #0
@skilled:
    ldy wRivals + R_SLOW, x
    bne @banded                             ; (a backmarker: never hurried along)
    ldy wRivals + R_HI, x
    bpl @banded
    cpy #<-2
    bcs @nearBehind
    clc
    adc #CATCH_UP_FAR - CATCH_UP
    bcs @paceMax
@nearBehind:
    clc
    adc #CATCH_UP
    bcc @banded
@paceMax:
    lda #255
@banded:
    ldy wRivals + R_STUN, x                 ; reeling?
    beq :+
    lsr a
:   sta wRivals + R_PACE, x
    ; a jump pad in its chunk, just behind it, and in its lane: it takes off (seen from when
    ; it is next drawn; this look is its only one in the pad's stretch)
    lda wGapChunk                           ; (the gap: below)
    cmp #$FF
    beq @noGap
    clc
    lda hRofs                               ; from GAP_UP into the chunk to just past the
    adc #<-GAP_UP                           ; gap's far end?
    sta rvE
    lda hRchunk
    adc #0
    sec
    sbc wGapChunk
    cmp #>GAP_OVER
    bcc @gap
    bne @noGap
    lda rvE
    cmp #<GAP_OVER
    bcc @gap
@noGap:
    sec
    lda hRofs
    sbc #64
    cmp #64
    bcs @paceDone
    ldy hRchunk
    lda wThings, y
    sta rvD
    and #7
    cmp #3
    bne @paceDone
    ldy #0                                  ; where the pad is across the road
    bit rvD
    bvs @padAt
    ldy #34
    bit rvD
    bmi @padAt
    ldy #<-34
@padAt:
    sty rvE
    sec
    lda wRivals + R_A, x
    sbc rvE
    clc
    adc #14
    cmp #29
    bcs @paceDone
    lda #HOP_TIME
    sta wRivals + R_HOP, x
    bne @paceDone
    ; the gap in the road: every rival flies it, whatever its lane.  It takes off at its
    ; first look from just before the pad, and while it is over the gap it does not come
    ; down past the top of its flight (a slow one, or one reeling, would land short)
@gap:
    lda wRivals + R_HOP, x
    bne @flying
    lda #HOP_TIME
    sta wRivals + R_HOP, x
    bne @paceDone
@flying:
    cmp #HOP_TIME / 2
    bcs @paceDone
    lda #HOP_TIME / 2
    sta wRivals + R_HOP, x
@paceDone:
    ; the cars themselves are moved once a picture, at its last step, by as many steps'
    ; pace as it has, against how far we went in all of them
    clc
    lda wDs
    adc wDsAcc
    sta wDsAcc
    lda wDs + 1
    adc wDsAcc + 1
    sta wDsAcc + 1
    lda hSteps
    cmp #1
    beq :+
    rts
:   lda wDsAcc
    sta wDsUse
    lda wDsAcc + 1
    sta wDsUse + 1
    lda #0
    sta wDsAcc
    sta wDsAcc + 1

    ; --- every rival (the Game Boy's RIVAL_LOOP 0)
    tax
@each:
    stx hRiv
    lda wRivals + R_FLAG, x                 ; (two players: RF_PARKED off the road, RF_REMOTE
    sta rvMove                              ; the other player's: not paced or steered here)
    and #RF_PARKED
    beq :+
    jmp @next
:   lda wRivals + R_STUN, x
    beq @steady
    sec
    sbc hStepsN
    bcs :+
    lda #0
:   sta wRivals + R_STUN, x
@steady:
    sec                                     ; across the road: ease toward where it is
    lda wRivals + R_A, x                    ; heading, a step of it a step
    sbc wRivals + R_AIM, x
    beq @inLane
    bmi @goRight
    cmp hStepsN                             ; how far it has to go: that, or a step a step
    bcc :+
    lda hStepsN
:   sta rvT
    sec
    lda wRivals + R_A, x
    sbc rvT
    sta wRivals + R_A, x
    jmp @inLane
@goRight:
    eor #$FF
    clc
    adc #1
    cmp hStepsN
    bcc :+
    lda hStepsN
:   clc
    adc wRivals + R_A, x
    sta wRivals + R_A, x
@inLane:
    lda wRivals + R_PACE, x                 ; its pace, no more than the field has built up to
    bit rvMove
    bmi :+                                  ; (the other player's: as it went)
    cmp wRivCap
    bcc :+
    lda wRivCap
:   FACTOR_A                           ; for each of the picture's steps
    lda hStepsN                             ; fold 1/16 -> 8.8 into the multiplier
    asl a
    asl a
    asl a
    asl a
    PRODUCT_B
    lda MMC5_MULA
    sec                                     ; its speed - ours
    sbc wDsUse
    sta rvE
    lda MMC5_MULB
    sbc wDsUse + 1
    sta rvD
    ldy #0
    asl a
    bcc :+
    dey
:   clc
    lda wRivals + R_FRAC, x
    adc rvE
    sta wRivals + R_FRAC, x
    lda wRivals + R_LO, x
    adc rvD
    sta wRivals + R_LO, x
    sta rvD                                 ; (the Game Boy's d from here: units ahead, low)
    tya
    adc wRivals + R_HI, x
    tay
    clc                                     ; kept within half a lap either way: beyond that
    adc #$20                                ; it is a lap up or down (R_LAPS), and shows where
    cmp #$40                                ; it is on the road again: lapping, or lapped
    bcc @inLap
    tya
    bmi @lapDown
    inc wRivals + R_LAPS, x
    sec
    sbc #$40
    jmp @lapSet
@lapDown:
    dec wRivals + R_LAPS, x
    clc
    adc #$40
@lapSet:
    tay
@inLap:
    tya
    sta wRivals + R_HI, x
    ; --- touching the player?
    lda wAir
    bne @apart
    tya
    beq @justAhead
    cmp #$FF
    bne @apart
    lda rvD
    cmp #<-HIT_LEN
    bcs @level
@apart:
    jmp @next
@justAhead:
    lda rvD
    cmp #HIT_LEN + 1
    bcs @apart
@level:
    sec
    lda wA + 1
    sbc wRivals + R_A, x                    ; ours - its
    sta rvD
    clc
    adc #HIT_W - 1
    cmp #2 * HIT_W - 1
    bcs @next
    lda #<SHOVE                             ; we slide off it ...
    ldy #>SHOVE
    bit rvD
    bpl :+
    lda #<-SHOVE
    ldy #>-SHOVE
:   sta wShove
    sty wShove + 1
    lda wRivals + R_STUN, x
    bne @next                               ; (already reeling from the last knock)
    lda #STUN_TIME                          ; ... it reels, and moves a lane away
    sta wRivals + R_STUN, x
    lda #SFX_CRUNCH
    jsr Sfx
    lda #KNOCK_COST
    jsr Damage
    ldx hRiv
    bit rvMove                              ; (the other player's: its own game moves it)
    bmi @costs
    lda wRivals + R_AIM, x
    bit rvD
    bpl @aimLeft
    clc
    adc #LANE_GAP
    bmi @aimSet
    cmp #LANE_MAX + 1
    bcc @aimSet
    lda #LANE_MAX
    bne @aimSet
@aimLeft:
    sec
    sbc #LANE_GAP
    bpl @aimSet
    cmp #<-LANE_MAX
    bcs @aimSet
    lda #<-LANE_MAX
@aimSet:
    sta wRivals + R_AIM, x
@costs:
    lda wSpeed + 1                          ; and it costs us an eighth of our speed
    sta rvT
    lda wSpeed
    lsr rvT
    ror a
    lsr rvT
    ror a
    lsr rvT
    ror a
    sta rvE
    sec
    lda wSpeed
    sbc rvE
    sta wSpeed
    lda wSpeed + 1
    sbc rvT
    sta wSpeed + 1
@next:
    clc
    lda hRiv
    adc #R_SIZE
    tax
    cpx wFieldEnd
    beq :+
    jmp @each
:   rts
.endproc

; ----------------------------------------------------------------------------------------
; Every car's shape, for the picture RenderRoad has just made: the rivals nearest first (the
; first shape put is drawn on top), the player's car before any rival beyond it, the car
; past the flag, the shadow.  OamBegin and OamEnd are called here: when the things on the
; road are drawn too (objects.asm's PlaceObjects, which the Game Boy calls where the shadow
; is put), they go between the two.
; ----------------------------------------------------------------------------------------
.proc PlaceRivals
    jsr OamBegin
.ifdef RIV_NOPLACE
    jmp OamEnd
.endif
    ; --- a picture that is running late (a heavy picture of the road, the whole field
    ;     close) leaves the cars that are not beside us where they were: nobody can see
    ;     that, and a late picture everybody can
    lda #0
    sta hRlate
.if .defined(RIVTEST) .or .defined(OBJTEST)
    sta tRivLogN
    lda tRivLate
    beq @onTime
.else
    lda hStepsN                             ; (the last picture was late, and this one has a
    cmp #PIC_FRAMES + 1                     ; step more of the game to make for it: it is
    bcs @isLate                             ; late from the start)
    lda since                               ; (a picture has two frames: late is this far
    beq @onTime                             ; into the second)
    cmp #1
    bne @isLate
    lda splitI
    cmp #LATE_SPLIT
    bcc @onTime
@isLate:
.endif
    inc hRlate
    inc wLateCount
    bne @onTime
    inc wLateCount + 1
@onTime:
    ; --- the road ahead starts at the car: depth and heading (against the view) there.
    ;     MoreRoad adds the start of the next chunk when a rival is that far off.
.ifndef SOLO
    bit splitOn
    bmi @noChords
    lda wS + 1
    sta hRo
    sec
    lda #0
    sbc wTheta + 1
    sta hPhi
    sta wSegPhi
    lda #0
    sbc wTheta + 2
    sta hPhi + 1
    sta wSegPhi + 1
    lda #<CAR_Z
    sta hZ
    sta wSegZ
    lda #>CAR_Z
    sta hZ + 1
    sta wSegZ + 1
    ldx wS + 2
    lda wCurve3, x
    sta wSegC
    lda #1
    sta wNSeg
    lda #0
    sta wSegGone
.endif
    ; --- each rival, nearest first: its ground line and its x, then its shape.  Only one
    ;     close enough to touch is placed afresh every picture.  Further off, its ground
    ;     line is worked out every other picture and its x on that line every picture; a
    ;     dot in the distance, both every other picture.
@noChords:
    lda #0
    sta hRflag
    sta hShown
    sta hRi
@each:
    ldx hRi
    lda wOrder, x
    sta hRiv
    tax
    lda wRivals + R_HI, x                   ; outside Project's depth range, including parked
    clc
    adc #1
    cmp #NSEG
    bcc :+
    jmp @hidden
:   lda hShown                              ; no more than MAX_SHOWN drawn at once: the
    cmp #MAX_SHOWN                          ; furthest off, were there more, are left out
    bcc :+
    jmp @hidden
:
    lda wRivals + R_D, x
    cmp #RIV_D24
    bcs @fresh                              ; (close enough to touch: always afresh)
    tay
    lda hRlate
    bne @late
    lda hFrame
    eor hRi
    lsr a
    bcc @fresh
    tya
    beq @toNext
    cmp #RIV_D12
    bcc @asWas
    lda wRivals + R_A, x                    ; its line as it was; across the road afresh,
    sta hRa                                 ; so it stays between the edges as they move
    tya
    jsr ProjectLine
    bcc @placed
    bcs @hidden
@late:                                      ; no time this picture: one in four afresh, the
    clc                                     ; rest where they were
    lda hFrame
    adc hRi
    and #3
    beq @fresh
    tya
    bne @asWas
@toNext:
    jmp @next
@asWas:
    sta hRd
    lda wRivals + R_X, x                    ; x + 768 = RIV_X_BASE + 2 * R_X
    asl a
    tay
    lda #0
    rol a
    sta rvX + 1
    tya
    clc
    adc #<RIV_X_BASE
    sta rvX
    lda rvX + 1
    adc #>RIV_X_BASE
    sta rvX + 1
    jmp @emit
@fresh:
    lda wRivals + R_LO, x
    sta rvC
    lda wRivals + R_HI, x
    sta rvB                                 ; units ahead
    lda wRivals + R_A, x
    sta hRa
    lda #$FF                                ; (unless Project says how it leans, as it was)
    sta hRturn
    jsr Project
    bcs @hidden
    lda hRturn
    cmp #$FF
    beq @placed
    ldx hRiv
    sta wRivals + R_TURN, x
@placed:
    ldx hRiv
    lda hRd
    sta wRivals + R_D, x
    sec                                     ; (x in a byte: every second pixel)
    lda rvX
    sbc #<RIV_X_BASE
    tay
    lda rvX + 1
    sbc #>RIV_X_BASE
    lsr a
    tya
    ror a
    sta wRivals + R_X, x
    jmp @emit
@hidden:
    ldx hRiv
    lda #0
    sta wRivals + R_D, x
    jmp @next
@emit:                                      ; hRd = its line, rvX = its x + 768
    inc hShown
    lda hRd
    cmp #CAR_D + 1                          ; the player's car goes in before any car beyond it
    bcs @rival
    lda hRflag
    bne @rival
    lda oamN
    pha
    jsr Player
    pla
    jsr MidKeep
@rival:
    jsr SizeFor
    ldx hRiv
    bcc :+
    lda wRivals + R_TURN, x                 ; (the two larger sizes lean: the half on the
    sta shLean                              ; inside of the turn lower)
:   lda wRivals + R_HOP, x                  ; off a jump pad: up the screen, by the flight's
    beq @put                                ; arc and how near it is
    dec wRivals + R_HOP, x
    tay
    lda HopArc, y
    FACTOR_A
    lda hRd
    PRODUCT_B                           ; scanlines: the arc x its line / 64
    lda MMC5_MULB
    asl a
    asl a
    sta rvT
    lda MMC5_MULA
    rol a
    rol a
    rol a
    and #3
    ora rvT
    sta rvT
    sec
    lda shY
    sbc rvT
    sta shY
@put:
    lda wRivals + R_PAL, x
    and #7
    tay
    lda RivPal, y
    sta shPal
    lda rvShape                             ; (the livery's copy of the shape, of its own
    clc                                     ; hull where the cartridge has every hull)
    adc RivVar, y
.ifndef SOLO
    adc wRivHull, x                         ; (the carry is clear)
.endif
    sta rvShape
    lda rvX
    sta shX
    sec
    lda rvX + 1
    sbc #3
    sta shX + 1
    lda rvShape
    PUT
@next:
    inc hRi
    lda hRi
    cmp wFieldN
    beq :+
    jmp @each
:   lda hRflag
    bne :+
    lda oamN
    pha
    jsr Player
    pla
    jsr MidKeep
:   lda oamN
    pha
    jsr FinishCar
    pla
    jsr MidKeep
    jsr PlaceObjects                        ; (objects.s: the shadow, what lies on the road, the map's mark)
    jsr MapDots
    jsr EnergyCells
    jsr PlaceResult
    jmp OamEnd
.endproc

; hRd = a car's ground line -> rvShape and shY for a rival there, shLean = 0; carry set for
; the two larger sizes
.proc SizeFor
    lda #0
    sta shLean
    lda hRd
    asl a
    tay                                     ; two scanlines a line
    lda hRd
    cmp #RIV_D24
    bcs @s24
    cmp #RIV_D18
    bcs @s18
    cmp #RIV_D12
    bcs @s12
    lda #SH_RIV6
    sta rvShape
    tya
    adc #RIV_Y6                             ; (carry clear)
    sta shY
    rts
@s12:
    lda #SH_RIV12
    sta rvShape
    tya
    adc #RIV_Y12 - 1                        ; (carry set)
    sta shY
    clc
    rts
@s18:
    lda #SH_RIV18
    sta rvShape
    tya
    adc #RIV_Y18 - 1
    sta shY
    sec
    rts
@s24:
    lda #SH_RIV24
    sta rvShape
    tya
    adc #RIV_Y24 - 1
    sta shY
    sec
    rts
.endproc

; -> A = how far up the screen the car is, in the air: scanlines, 1.6 to the Game Boy's pixel
.proc HeroLift
    lda wZ
    ora wZ + 1
    beq @done
    lda wZ
    FACTOR_A
    lda #205                                ; 1.6 * 128
    PRODUCT_B
    lda MMC5_MULB
    sta rvT
    lda wZ + 1
    FACTOR_A
    lda #205
    PRODUCT_B
    clc
    lda MMC5_MULA
    adc rvT
    tax
    lda MMC5_MULB
    adc #0
    cpx #$80                                ; / 128
    rol a
    bcc @done
    lda #255
@done:
    rts
.endproc

; The player's car (once a picture: hRflag)
.proc Player
    lda #1
    sta hRflag
    lda wDepart                             ; past the flag: off up the road (FinishCar)
    beq :+
    rts
:   lda wBoom
    beq :+
    jmp Wrecked
:   ldx #128
    lda wWall                               ; scraping the rail: the car rattles side to side
    beq @steady
    ldx #128 + HERO_SHAKE
    lda hFrame
    lsr a
    bcc @steady
    ldx #128 - HERO_SHAKE
@steady:
    stx shX
    lda #0
    sta shX + 1
    sta shLean
    ; ... and flashes, on the rail and for a moment after a knock that hurt ("some indication
    ; that you were hitting the edge, maybe a flash"): every other picture in another palette
    ; (rvFlash: in colour the red livery's, with COLOUR OFF the patches'; a split screen's
    ; second player, who is red, the white one)
    sta rvFlash
    lda wWall
    bne @onRail
    lda wWallTick
    cmp #WALL_HURT_EVERY - RAIL_FLASH + 1
    bcc @noFlash
@onRail:
    lda hFrame
    lsr a
    bcc @noFlash
    inc rvFlash
@noFlash:
    ldx #0
    lda rvFlash
    beq :+
    ldx #PAL_PATCH
    lda wColour
    beq :+
    ldx RivPal + 1
:   stx shPal
    jsr HeroLift                            ; (in the air: up the screen by its height)
    sta rvT
    sec
    lda #HERO_Y
    sbc rvT
    bcs :+
    rts                                     ; (off the top)
:   sta shY
    lda wState                              ; on the grid, the engine running: the car shakes
    cmp #STATE_COUNT                        ; up and down
    bne @running
    lda hFrame
    lsr a
    bcc @running
    lda shY
    sbc #GRID_SHAKE                         ; (carry set)
    sta shY
@running:
    clc                                     ; the wheel well over: the car leans into the
    lda wStage + 1                          ; turn, the half on that side lower
    adc #HERO_LEAN - 1
    cmp #2 * HERO_LEAN - 1
    bcc @level
    lda wAir
    bne @level
    ldx #2
    lda wStage + 1
    bpl :+
    dex
:   stx shLean
@level:
.ifndef SOLO
    lda player                              ; a split screen's second player: red, as the other
    beq @white                              ; view shows them (LinkGrid): the near rival's car
    lda RivPal + 1                          ; in the red livery, their own hull
    ldx rvFlash
    beq :+
    lda #0
:   sta shPal
    lda wCar
    and #3
    asl a
    asl a
    asl a
    clc
    adc #SH_RIV24 + RIV_A
    PUT
    rts
@white:
.ifndef OBJTEST
    jsr HeroLivery                          ; (the ARROW red, the COMET green)
    bcc :+
    PUT
    rts
:
.endif
.endif
    clc
    lda wCar
    and #3
    adc #SH_HERO
    PUT
    rts
.endproc

.ifndef SOLO
; The player's car in its hull's livery, as the rival that flies that hull has it ("ideally
; when the player plays this car it is also green on the color", "same when player chooses
; the arrow--it should be red like the red car on the color and NES"): the ARROW red, the
; COMET green, drawn as a rival's car is (the shapes' copy with the body in the livery's
; colour).  Not with COLOUR OFF, nor on a split screen, where white and red are the two
; players.  A red car's flash on the rail is the white car.
; -> carry set: shPal and A are the shape to put; clear: the white car, as shPal has it.
; (Not in the objects' test build, which has no room for it and does not look.)
.ifndef OBJTEST
HeroLiv:                                    ; by car: the livery (RivPal's index), 0 none
    .byte 1, 0, 0, 4
.proc HeroLivery
    lda wCar
    and #3
    tax
    ldy HeroLiv, x
    beq @no
    lda wColour
    beq @no
    bit splitOn
    bmi @no
    lda rvFlash
    beq @livery
    cpy #1
    bne @no
    lda #0
    sta shPal
@no:
    clc
    rts
@livery:
    lda RivPal, y
    sta shPal
    txa
    asl a
    asl a
    asl a
    clc
    adc #SH_RIV24 + RIV_A
    sec
    rts
.endproc
.endif
.endif

; wrecked: the car is noise where it stood, dense and then thinner, a new pick of the pieces
; and their flips every BOOM_STEP pictures, and then is not there.  (Two shapes, a half of
; the car each: SH_WRECK + 0..3 the dense pieces, + 4..7 the thin; the pick's two flip bits
; go in with the palette.)
.proc Wrecked
    cmp #BOOM_END
    bcc :+
    rts
:   inc wBoom
    sec
    sbc #1
    and #BOOM_STEP - 1
    bne @picked
    lda wBoomPick                           ; (the Game Boy's sums, carries thrown away)
    asl a
    asl a
    clc
    adc wBoomPick
    clc
    adc #61
    sta wBoomPick
    lda wBoomPick + 1
    asl a
    asl a
    clc
    adc wBoomPick + 1
    clc
    adc #199
    sta wBoomPick + 1
@picked:
    jsr HeroLift
    sta rvT
    sec
    lda #HERO_Y
    sbc rvT
    bcs :+
    rts
:   sta shY
    lda #0
    sta shX + 1
    sta shLean
    lda #128 - WRECK_HALF
    sta shX
    lda wBoomPick
    jsr @half
    lda #128 + WRECK_HALF
    sta shX
    lda wBoomPick + 1
@half:                                      ; A = the pick
    pha
    and #$60                                ; (the Game Boy's two flips; ours are a bit up)
    asl a
    sta shPal
    pla
    lsr a
    lsr a
    lsr a
    and #3
    ldx wBoom
    cpx #BOOM_THIN + 1
    bcc :+
    ora #4
:   clc
    adc #SH_WRECK
    PUT
    rts
.endproc

; Past the flag (the Game Boy's FinishSprites; the place's letters are the status bar's
; module's to draw): the player's car up the road, wGone ahead of the camera, drawn as a
; rival there would be, its lean not worked out.
.proc FinishCar
    lda wDepart
    cmp #1
    beq :+
    rts
:   lda wGone + 1
    sta rvC
    lda wGone + 2
    sta rvB
    lda wA + 1
    sta hRa
    lda hShown
    pha
    lda #$FF                                ; (no lean: that is a rival record's)
    sta hShown
    jsr Project
    pla
    sta hShown
    bcc :+
    rts
:   jsr SizeFor
    lda #0
    sta shPal
    lda rvX
    sta shX
    sec
    lda rvX + 1
    sbc #3
    sta shX + 1
    lda rvShape
    PUT
    rts
.endproc

; In the air: the car's shadow stays on the road (the Game Boy's PlaceObjects begins with
; this, after every car: under them)
.proc Shadow
    lda wAir
    bne :+
    rts
:   lda #128
    sta shX
    lda #0
    sta shX + 1
    sta shLean
    lda #SHADOW_Y
    sta shY
    lda #3                                  ; (the patches' palette)
    sta shPal
    lda #SH_SHADOW
    PUT
    rts
.endproc

; ----------------------------------------------------------------------------------------
; Where a point on the road shows.  rvC, rvB = units ahead of the car along the lap, hRa =
; across the road -> hRd = its ground line, rvX = its x + 768; carry if it is out of sight.
; ----------------------------------------------------------------------------------------
.proc Project
    lda rvB
    beq @ahead
    cmp #NSEG - 1
    bcc @ahead
    cmp #$FF
    bne @hid0
    lda rvC                                 ; just behind the car: still on the screen?
    cmp #<-(CAR_Z - RIV_NEAR_Z)
    bcc @hid0
    adc #CAR_Z - RIV_NEAR_Z - 1             ; (carry set)
    tax
    jmp @nearLine
@hid0:
    sec
    rts
@ahead:
    ; SplitRoad uses a camera aligned with the track. Use distance down
    ; that track for depth and place the sprite between its sampled edges.
.ifndef SOLO
    bit splitOn
    bpl :+
.endif
    clc
    lda rvC
    adc #<CAR_Z
    sta rvC
    lda rvB
    adc #>CAR_Z
    sta rvB
.ifndef SOLO
    jmp @zDone
:   clc
    lda hRo
    adc rvC
    tay
    lda rvB
    adc #0
    bne @gotT
    ldy rvC                                 ; (in the car's own chunk: measured from the car)
@gotT:                                      ; A = which stretch, Y = how far into it
    sta hRk
    sty hRt
@reach:                                     ; is the road summed to the end of its chunk yet?
    clc
    lda hRk
    adc #1
    cmp wNSeg
    bcc @reached
    lda wSegGone
    bne @hid0
    jsr MoreRoad
    jmp @reach
@reached:
    ; the nearest cars lean as they turn (the half on the inside of the turn lower): toward
    ; the lane one is moving over to; else by how it is turned against the view (its
    ; chunk's heading at the start, and the chunk's curve for as far as it is into it) and
    ; half its chunk's curve more, for the bend it is steering round.
.if .defined(RIVTEST) .or .defined(OBJTEST)
    ldx hRi
    lda tRivLean
    and LeanBit, x
    beq @noLean
.else
    lda since                               ; (not in a picture that is running heavy)
    beq :+
    cmp #1
    bne @noLean
    lda splitI
    cmp #LEAN_SPLIT
    bcs @noLean
:
.endif
    lda #0
    sta hRturn
    lda hShown
    cmp #LEAN_SHOWN
    bcs @noLean
    ldx hRk
    lda wSegC, x
    sta hSc
    beq @turnSet                            ; (a straight)
    bpl :+
    eor #$FF
    clc
    adc #1
:   FACTOR_A
    lda hRt
    PRODUCT_B
    lda MMC5_MULB
    bit hSc
    bpl @turnSet
    eor #$FF
    clc
    adc #1
@turnSet:
    sta rvT
    txa
    asl a
    tay
    clc
    lda wSegPhi + 1, y
    adc rvT                                 ; steps against the view, + = to the right
    sta rvT
    lda hSc
    cmp #$80
    ror a
    clc
    adc rvT
    sta rvT
    ldx hRiv                                ; changing lanes?
    sec
    lda wRivals + R_AIM, x
    sbc wRivals + R_A, x                    ; where it is heading - where it is
    tay
    clc
    adc #2
    cmp #5
    lda rvT
    bcc @steady
    tya
    asl a                                   ; (a lane is 22 across: doubled, well past LEAN_AT)
@steady:
    ldy #0
    clc
    adc #LEAN_AT - 1
    cmp #2 * LEAN_AT - 1
    bcc @leanSet
    ldy #2
    sbc #LEAN_AT - 1                        ; (carry set)
    bpl @leanSet
    dey
@leanSet:
    sty hRturn
@noLean:
    ldx hRk                                 ; along its chunk's chord, as far as it is into it
    lda wSegCos, x
    FACTOR_A
    lda hRt
    PRODUCT_B
    txa
    asl a
    tay
    clc
    lda wSegZ, y
    adc MMC5_MULB
    sta rvC
    lda wSegZ + 1, y
    adc #0
    sta rvB                                 ; the centre line's depth there
    cpx #0
    bne @zDone                              ; (further off than our own chunk: near enough)
    ldx wSegIdx                             ; a car off the centre of a road that runs across
    lda RSin, x                             ; the view is nearer or further by that much
    FACTOR_A
    lda hRa
    bpl :+
    eor #$FF
    clc
    adc #1
:   PRODUCT_B
    lda MMC5_MULA
    asl a
    lda MMC5_MULB
    rol a
    sta rvT
    lda wSegSign
    eor hRa
    bmi @further
    sec
    lda rvC
    sbc rvT
    sta rvC
    bcs @zDone
    dec rvB
    jmp @zDone
@further:
    clc
    lda rvC
    adc rvT
    sta rvC
    bcc @zDone
    inc rvB
.endif
@zDone:
    lda rvB
    bne @farZ
    sec
    lda rvC
    sbc #RIV_NEAR_Z
    bcc @hid
    tax
@nearLine:                                  ; X = depth - RIV_NEAR_Z, under 256
    lda DNear, x
    jmp @haveLine
@farZ:
    cmp #8
    bcs @hid
    sec
    lda rvC
    sbc #RIV_NEAR_Z
    tax
    lda rvB
    sbc #0
    beq @nearLine
    lda rvC
    lsr rvB
    ror a
    lsr rvB
    ror a
    lsr rvB
    ror a
    tax
    lda DFar, x
@haveLine:
    cmp #RIV_D_MIN
    bcc @hid
    cmp #RIV_D_MAX                          ; (nearer than the last line: it would hang over
    bcc ProjectLine                         ; the status bar)
@hid:
    sec
    rts

; ... and the same for a ground line already known (A): just the x.  The road's edges on
; that line are RenderRoad's (x + 768, 16 bits); the car is its fraction of the way from
; the left one to the right.  An edge far off the screen (RIV_EDGE_M) is not used: the
; width is then a straight road's, from the edge that is near.
ProjectLine:
.ifdef SOLO
    jsr SpriteAxis
.else
    sta hRd
    tay
    bit splitOn                             ; (a split screen: the line with a record at or
    bpl :+                                  ; above it: the road's edges are worked out there)
    lda SplitSnap, y
    tay
:
    clc
    lda hRa
    adc #64
    tax
    lda RFrac, x
    FACTOR_A
    lda spanLH - D_TOP, y
    cmp #3
    bne @slowL
    lda spanRH - D_TOP, y
    cmp #3
    beq :+
    jmp @slowR
:   sec                                     ; both edges on the screen
    lda spanRL - D_TOP, y
    sbc spanLL - D_TOP, y
    beq @hid
    bcc @hid
    PRODUCT_B
    clc
    lda spanLL - D_TOP, y
    adc MMC5_MULB                           ; + its part of the width
    sta rvX
    lda #3
    adc #0
    sta rvX + 1
.endif
@haveX:
    lda rvX
    cmp #<RIV_X_MIN
    lda rvX + 1
    sbc #>RIV_X_MIN
    bcc @hid
    lda rvX
    cmp #<RIV_X_END
    lda rvX + 1
    sbc #>RIV_X_END
    bcs @hid
    clc
    rts
@hid:
    sec
    rts

.ifndef SOLO
@slowL:
    bcs @hid                                ; the left edge is off the right, or no road
    cmp #2                                  ; off the left: by how much?
    bne @leftFar
    lda spanLL - D_TOP, y
    cmp #<(768 - RIV_EDGE_M)
    bcc @leftFar
    lda spanRH - D_TOP, y
    cmp #3
    beq @both
    bcc @hid
@rightOff:
    cmp #4                                  ; the right edge is off the right
    bne @rightFar
    lda spanRL - D_TOP, y
    cmp #RIV_EDGE_M + 1
    bcs @rightFar
@both:                                      ; both near enough: the width between them
    sec
    lda spanRL - D_TOP, y
    sbc spanLL - D_TOP, y
    sta hRw
    lda spanRH - D_TOP, y
    sbc spanLH - D_TOP, y
    bmi @hid
    bne @wide
    lda hRw
    beq @hid
    PRODUCT_B
    lda MMC5_MULB
    ldx #0
    beq @fromLeft
@wide:                                      ; (over 255)
    lda hRw
    PRODUCT_B
    clc
    lda MMC5_MULB
    adc RFrac, x
    ldx #0
    bcc @fromLeft
    inx
@fromLeft:                                  ; X, A = its part of the width
    clc
    adc spanLL - D_TOP, y
    sta rvX
    txa
    adc spanLH - D_TOP, y
    sta rvX + 1
    jmp @haveX
@slowR:
    bcs @rightOff
    bcc @hid2                               ; the right edge is off the left, or no road
@rightFar:                                  ; the width a straight has, from the left edge
    lda RWidth, y
    PRODUCT_B
    lda MMC5_MULB
    ldx #0
    beq @fromLeft
@leftFar:                                   ; ... from the right edge
    lda spanRH - D_TOP, y
    cmp #3
    beq :+
    cmp #4
    bne @hid2
    lda spanRL - D_TOP, y
    cmp #RIV_EDGE_M + 1
    bcs @hid2
:   lda RWidth, y
    PRODUCT_B
    sec
    sbc MMC5_MULB
    sta rvT
    sec
    lda spanRL - D_TOP, y
    sbc rvT
    sta rvX
    lda spanRH - D_TOP, y
    sbc #0
    sta rvX + 1
    jmp @haveX
@hid2:
    sec
    rts
.endif
.endproc
ProjectLine = Project::ProjectLine

.if .defined(RIVTEST) .or .defined(OBJTEST)
LeanBit: .byte 1, 2, 4, 8, 16, 32, 64, 128
.endif

; One more chunk of the road ahead: wSeg*[wNSeg] from the chunk before it.  Sets wSegGone
; when the road there has turned too far from the view for anything beyond to show.
.proc MoreRoad
    ldx wNSeg
    dex
    stx hSk
    lda wSegC, x                            ; the curve of the chunk being crossed
    sta hSc
    cpx #0
    bne @whole
    lda hRo
    beq @whole
    eor #$FF
    clc
    adc #1
    sta hRlen                               ; what is left of the car's own chunk
    FACTOR_B
    lda hSc
    bpl :+
    eor #$FF
    clc
    adc #1
:   PRODUCT_A
    lda MMC5_MULA
    sta rvE
    lda MMC5_MULB
    sta rvD
    bit hSc
    bpl @haveTurn
    sec
    lda #0
    sbc rvE
    sta rvE
    lda #0
    sbc rvD
    sta rvD
    jmp @haveTurn
@whole:
    lda #0
    sta hRlen                               ; (0 = 256)
    sta rvE
    lda hSc
    sta rvD
@haveTurn:                                  ; rvD, rvE = the road's turn over it (steps, 8.8)
    lda rvD
    cmp #$80
    ror a
    tay
    lda rvE
    ror a
    clc
    adc hPhi
    sta rvT
    tya
    adc hPhi + 1                            ; the heading half way along it
    sta rvH
    clc                                     ; its index in the quarter-step tables; more than
    adc #32                                 ; 32 steps off the view: gone
    cmp #64
    bcs @gone
    asl a
    asl a
    sta rvI
    lda rvT
    asl a
    rol a
    rol a
    and #3
    ora rvI
    tax
    ldy hSk
    bne @notFirst
    stx wSegIdx                             ; (the car's own chunk: kept for cars beside us)
    lda rvH
    sta wSegSign
@notFirst:
    lda RCos, x
    sta wSegCos, y                          ; the chunk's chord against the view
    ldx hRlen
    beq @fullLen
    FACTOR_A
    PRODUCT_X
    lda MMC5_MULB
@fullLen:
    clc
    adc hZ
    sta hZ
    bcc :+
    inc hZ + 1
:   tya
    asl a
    tay
    lda hZ
    sta wSegZ + 2, y
    lda hZ + 1
    sta wSegZ + 3, y
    clc
    lda hPhi
    adc rvE
    sta hPhi
    sta wSegPhi + 2, y
    lda hPhi + 1
    adc rvD
    sta hPhi + 1
    sta wSegPhi + 3, y
    clc
    lda wS + 2
    adc wNSeg
    and #63
    tax
    lda wCurve3, x
    ldy wNSeg
    sta wSegC, y
    inc wNSeg
    rts
@gone:
    lda #1
    sta wSegGone
    rts
.endproc

; a split screen: a line -> the line with a record at or above it (road.s SplitGapT)
SplitSnap:
    .repeat 128, k
        .if k < D_TOP || k >= D_END
            .byte k
        .elseif k - D_TOP < SPLIT_SIX
            .byte D_TOP + ((k - D_TOP) & $FE)
        .else
            .byte D_TOP + SPLIT_SIX + ((k - D_TOP - SPLIT_SIX) & $FC)
        .endif
    .endrepeat
