; ---------------------------------------------------------------------------------------
; Things on the road (fsub2/src/objects.asm, the original Game Boy's build): patches lying on
; one side of it.  Dirt drags the car down to a crawl, a recharge patch gives energy back, a
; boost pad a burst, a jump pad throws the car into the air, a barrier hurts.  A chunk has at
; most one (wThings, by chunk); the next two ahead are kept in two slots and drawn as shapes
; under the cars, placed on the road exactly as the rivals are (ObjProject).
;
; The logic (UpdateObjects, RivalPounce, InGap, FindGap, PickGap, Damage) is the Game Boy's,
; number for number (tools/check_objects.py).  The drawing (PlaceObjects, GapLines) is in this
; screen's numbers (tools/gen_objects.py -> build/object_tabs.inc; tools/check_objdraw.py).
; Not here: GapScroll (the gap's lines in the scroll records: the renderer's; see GapLines).

OBJ_SLOTS   = 2
O_KIND      = 0                 ; 0 = nothing; 1 dirt, 2 recharge, 3 jump ...; bit 7 = right side
O_LO        = 1                 ; units ahead of the car
O_HI        = 2
O_A         = 3                 ; across the road
O_D         = 4                 ; where it was last placed: ground line (0 = out of sight;
                                ; this screen's line, D_TOP..D_END - 1)
O_X         = 5                 ; ... and x + 768, low byte
O_CHUNK     = 6
O_XH        = 7                 ; ... and high byte (the Game Boy's x + 48 is one byte, and
O_SIZE      = 8                 ; this byte of the record is spare there)
OBJ_OFS     = 64                ; a patch's middle, units into its chunk
OBJ_A       = 34                ; ... and across the road (wA's units)
OBJ_LEN     = 24                ; the car is on it within this far along ...
OBJ_W       = 18                ; ... and across
OBJ_AHEAD   = 4                 ; chunks ahead a thing is looked for
KIND_DIRT   = 1
KIND_HEAL   = 2
KIND_JUMP   = 3
KIND_PAD    = 4
KIND_BARRIER = 5                ; (its lane in bits 3 and 4)
KIND_GAP    = 6                 ; the jump pad before a gap in the road
POUNCE_BEHIND = 48              ; units behind the player a pouncing rival turns up
; The gap: a stretch with no road from GAP_FROM units into its pad's chunk (wGapChunk) for
; GAP_LEN units (fsub2/tools/gen_data.py).  The pad throws every car the same (GAP_VZ) and the
; fall is slow, so a flight is as long at any speed and as far as the speed takes it.
GAP_FROM    = 96
GAP_LEN     = 374
GAP_G       = 10                ; the fall off its pad (GRAVITY's three, 5/9 of them)
GAP_G_UP    = 8
GAP_G_DOWN  = 13
GAP_REACH   = OBJ_LEN + GAP_FROM - OBJ_OFS + GAP_LEN
GAP_NEED    = 27                ; quarters of a unit a frame: 6.75
GAP_VZ      = (GAP_REACH * GAP_G * 2) / GAP_NEED
BARRIER_W   = 12                ; the car hits one within this far across
BARRIER_COST = 8
BOOST_TIME  = 80                ; frames a boost lasts
DASH_TIME   = 45                ; ... and one from a boost pad
DIRT_TIME   = 30                ; frames a patch drags for once driven into
DIRT_DRAG   = $30               ; speed lost a frame, down to DIRT_SPEED
DIRT_SPEED  = 3
HEALTH_MAX  = 64
GRAVITY      = 18               ; the fall, in pixels of height (8.8) a frame
GRAVITY_UP   = 14               ; Down held: nose up, floating on
GRAVITY_DOWN = 23               ; Up held: nose down, diving
JUMP_VZ_MAX  = 500              ; (the take-off at a speed of about 9)
LAND_COST    = $00A0            ; speed lost landing flat or nose first
BOUNCE_MIN   = 24               ; a bounce slower than this is no bounce
PAL_PATCH   = 3                 ; PutShape's palette of the patches, barriers, ramps, the shadow
PAL_HEAL    = 1                 ; a recharge patch borrows a rival's (the Game Boy's: OBP1)

; --- owned by another module: move at the merge -----------------------------------------
; (Everything from here to the line like this one below.  Constants and variables are only
; made here if no file before this one has them; the procedures are stubs or stand-ins.)
.macro FOREIGN name, size
    .ifndef name
        name: .res size
    .endif
.endmacro
.macro FOREIGNC name, value
    .ifndef name
        name = value
    .endif
.endmacro
; rivals.asm
FOREIGNC NUM_RIVALS, 7
FOREIGNC R_FRAC, 0              ; a rival's record: distance ahead (fraction, units low, high)
FOREIGNC R_LO, 1
FOREIGNC R_HI, 2
FOREIGNC R_STUN, 4
FOREIGNC R_A, 5
FOREIGNC R_AIM, 6
FOREIGNC R_LAPS, 11
FOREIGNC R_SLOW, 12
FOREIGNC R_FLAG, 15
FOREIGNC R_SIZE, 16
FOREIGNC NSEG, 5                ; chunks ahead the road is summed over
FOREIGNC CAR_Z, 208             ; the player's car's depth
FOREIGNC RIV_NEAR_Z, 180        ; nearest depth anything on the road is drawn at
FOREIGNC SHOVE, $0300           ; a bump slides the player this much a frame, dying away
FOREIGNC LANE_GAP, 22
; main.asm, drive.asm, menu.asm
FOREIGNC RAIL_AT, 42            ; the rail, from the centre line (wA's units)
FOREIGNC MODE_PRACTICE, 1
; sound.asm
FOREIGNC SFX_HIT, 2
FOREIGNC SFX_BOOST, 4
FOREIGNC SFX_BOOM, 6
FOREIGNC SFX_ALARM, 8
FOREIGNC SFX_CRUNCH, 10

.segment "WBSS"
FOREIGN wSpeed, 2               ; drive.asm: units a frame, 8.8
FOREIGN wDs, 2                  ; ... how far the car went along the lap this frame, 8.8
FOREIGN wBoost, 1               ; ... frames of boost left
FOREIGN wArmour, 1              ; ... the car's build (LoadCar): a hit's cost in quarters
FOREIGN wRivals, R_SIZE * NUM_RIVALS    ; rivals.asm: the rivals' records
FOREIGN wOrder, NUM_RIVALS      ; ... their records' offsets in wRivals, nearest behind us first
FOREIGN wShove, 2               ; ... the slide a bump gives the player
FOREIGN hRlate, 1               ; ... PlaceRivals: the picture is late (things stay as they were)
; rivals.asm's Project, ProjectLine, MoreRoad and the start of PlaceRivals are here as
; ObjProject, ObjProjectLine, ObjMoreRoad, ObjRoadStart (below, in this screen's numbers, all
; of them but the lean), with their variables.  If the rivals' port has its own, PlaceObjects
; should call those after the rivals are placed, and these go: ObjRoadStart then must not be
; called again (it starts the road's sum over, which costs the multiplies again).
; (An array more than the Game Boy's NSEG: its MoreRoad writes wSegZ[5], wSegPhi[5], wSegC[5]
; when a rival is 1024 units or more ahead and past the end of its chunk.)
FOREIGN wSegZ, 2 * (NSEG + 1)   ; the road ahead by chunk: depth at its start,
FOREIGN wSegPhi, 2 * (NSEG + 1) ; heading against the view there (steps, 8.8),
FOREIGN wSegC, NSEG + 1         ; its curve
FOREIGN wSegCos, NSEG + 1       ; ... and its chord's cosine against the view
FOREIGN wSegIdx, 1
FOREIGN wSegSign, 1
FOREIGN wNSeg, 1
FOREIGN wSegGone, 1
FOREIGN hRo, 1                  ; the car's place in its chunk
FOREIGN hRk, 1
FOREIGN hRt, 1
FOREIGN hRa, 1                  ; Project: across the road
FOREIGN hRd, 1                  ; ... -> the ground line
FOREIGN hRlen, 1
FOREIGN hSk, 1
FOREIGN hSc, 1
FOREIGN hPhi, 2
FOREIGN hZ, 2

.segment "GAME"
; sound.asm: A = which effect (SFX_*).  A stub: nothing sounds.  (The Game Boy's keeps every
; register but a; nothing here counts on X or Y after it.)
.ifndef Sfx
.proc Sfx
    .ifdef OBJTEST
        ldx tSfxN                           ; (the test: which were asked for, in order)
        cpx #4
        bcs :+
        sta tSfxLog, x
    :   inc tSfxN
    .endif
    rts
.endproc
.endif
; --- end of what another module owns ----------------------------------------------------

.segment "WBSS"
objVars:                        ; (FindGap clears from here to objVarsEnd: a race's start)
wObjs:      .res O_SIZE * OBJ_SLOTS
wHealth:    .res 1
wDirt:      .res 1              ; frames of dirt drag left
wAir:       .res 1              ; off a jump pad, in the air (2: bounced)
wFloat:     .res 1              ; ... the gap's pad: the fall is slow
wGapChunk:  .res 1              ; the chunk the gap in the road is in ($FF: none): of the
wGaps:      .res 2              ; track's two (FindGap), the one near the car
wZ:         .res 2              ; ... how high (pixels, 8.8: the Game Boy's pixels)
wVZ:        .res 2              ; ... and rising how fast
wLanded:    .res 1              ; the car came down this frame (RailTest clears it)
wBarrierHit: .res 1             ; the chunk + 1 of the barrier last hit
hOk:        .res 1
; The gap in the road this picture (GapLines), for the renderer: hGapD the first ground line
; it is on (its far end; D_TOP..D_END - 1, this screen's lines), hGapN how many lines (0: it
; is not in sight).  Lines hGapD .. hGapD + hGapN - 1 show no road: the Game Boy's GapScroll,
; which is not ported, gives those lines' scroll records the ground with no road in it.
hGapD:      .res 1
hGapN:      .res 1
objVarsEnd:
hRi:        .res 1              ; PlaceObjects: the slot
hRpal:      .res 1              ; ... what it is
oAhead:     .res 2              ; ObjProject: units ahead of the car
oX:         .res 2              ; ... -> x + 768
oZ:         .res 2
oL:         .res 2
oW:         .res 2
oT:         .res 2
oTurn:      .res 2
oMid:       .res 2
oCos:       .res 1
oY0:        .res 1
oShape:     .res 1
oI:         .res 1
oEnd:       .res 1
.ifdef OBJTEST
; The test's build (tools/check_objects.py, check_objdraw.py; see TapeIn)
tObjInit:   .res 1              ; a race is to be set up first
tCnt:       .res 1
tSfxN:      .res 1              ; the sounds a routine asked for
tSfxLog:    .res 4
tPutN:      .res 1              ; the shapes a picture asked for: shape, x low, x high, y, palette
tPutLog:    .res 5 * 16
tTape:      .res 2048           ; what to put in before each routine
tTapeOut:   .res 2048           ; ... and what was there after each
.segment "ZEROPAGE"
tIn:        .res 2
tOut:       .res 2
tP:         .res 2
.endif

.segment "GAME"

.include "object_tabs.inc"

.ifdef OBJTEST
; The test's tape.  In the logic test mode (tMode = 2) of this build RaceRules and
; UpdateObjects each begin with TapeIn and end with TapeOut: the script puts on the tape what
; the Game Boy had in its RAM where it began the same routine (the bytes that differ from
; what is here: blocks of a count, 84 at most, and that many of address, value; a count of 0
; ends them),
; and reads what the routine left: this module's variables, hud.s's, the speed, the boost,
; the shove, the sounds asked for, and (A not 0) the rivals' records.
.proc TapeIn
    lda #0
    sta tSfxN
block:
    ldy #0
    lda (tIn), y
    beq end
    sta tCnt
    iny
    ldx #0
poke:
    lda (tIn), y
    sta tP
    iny
    lda (tIn), y
    sta tP + 1
    iny
    lda (tIn), y
    iny
    sta (tP, x)
    dec tCnt
    bne poke
    tya
    clc
    adc tIn
    sta tIn
    bcc block
    inc tIn + 1
    bne block
end:
    inc tIn
    bne :+
    inc tIn + 1
:   rts
.endproc

.proc TapeOut
    pha
    ldy #0
    ldx #0
:   lda objVars, x
    sta (tOut), y
    iny
    inx
    cpx #objVarsEnd - objVars
    bne :-
    ldx #0
:   lda hudVars, x
    sta (tOut), y
    iny
    inx
    cpx #hudVarsEnd - hudVars
    bne :-
    lda wSpeed
    sta (tOut), y
    iny
    lda wSpeed + 1
    sta (tOut), y
    iny
    lda wBoost
    sta (tOut), y
    iny
    lda wShove
    sta (tOut), y
    iny
    lda wShove + 1
    sta (tOut), y
    iny
    lda tSfxN
    sta (tOut), y
    iny
    ldx #0
:   lda tSfxLog, x
    sta (tOut), y
    iny
    inx
    cpx #4
    bne :-
    pla
    beq done
    ldx #0
:   lda wRivals, x
    sta (tOut), y
    iny
    inx
    cpx #R_SIZE * NUM_RIVALS
    bne :-
done:
    tya
    clc
    adc tOut
    sta tOut
    bcc :+
    inc tOut + 1
:   rts
.endproc

.proc UpdateObjects
    lda tMode
    cmp #2
    beq :+
    jmp UpdateObjects0
:   jsr TapeIn
    jsr UpdateObjects0
    lda #1
    jmp TapeOut
.endproc
.endif

; Every frame, after the driving: the car in the air, the dirt's drag, which things are
; coming, and what the one under the car does.
.ifdef OBJTEST
.proc UpdateObjects0
.else
.proc UpdateObjects
.endif
    jsr PickGap
    ; --- in the air
    lda wAir
    bne :+
    jmp onGround
:   ldx #0                                  ; the nose: Down lifts it, Up drops it
    lda wFloat                              ; (off the gap's pad: a slower fall)
    beq :+
    ldx #3
:   lda hKeys
    and #PADF_UP
    bne noseDown
    lda hKeys
    and #PADF_DOWN
    beq fall
    inx
    bne fall
noseDown:
    inx
    inx
fall:
    sec
    lda wVZ
    sbc Gravities, x
    sta wVZ
    lda wVZ + 1
    sbc #0
    sta wVZ + 1
    clc
    lda wZ
    adc wVZ
    sta wZ
    lda wZ + 1
    adc wVZ + 1
    sta wZ + 1
    bmi :+
    jmp onGround
:   lda #0                                  ; down
    sta wZ
    sta wZ + 1
    sta wFloat                              ; (a bounce falls as any other)
    jsr InGap                               ; in the gap: no bounce, it is gone (onGround)
    bcs landed
    ; nose up it lands clean.  Flat or nose first it bounces once, a quarter as fast as it
    ; came down, and loses speed (not when it is out over the rail: that landing is its last)
    lda hKeys
    and #PADF_DOWN
    bne landed
    lda wAir
    cmp #2
    beq landed
    lda wA + 1
    clc
    adc #RAIL_AT
    cmp #2 * RAIL_AT + 1
    bcs landed
    sec
    lda #0
    sbc wVZ
    sta oT
    lda #0
    sbc wVZ + 1
    lsr a
    ror oT
    lsr a
    ror oT
    sta oT + 1
    bne bounce
    lda oT
    cmp #BOUNCE_MIN
    bcc landed
bounce:
    lda oT
    sta wVZ
    lda oT + 1
    sta wVZ + 1
    lda #2
    sta wAir
    sec
    lda wSpeed
    sbc #<LAND_COST
    sta wSpeed
    lda wSpeed + 1
    sbc #>LAND_COST
    sta wSpeed + 1
    lda #SFX_HIT
    jsr Sfx
    jmp onGround
landed:
    lda #0
    sta wAir
    lda #1
    sta wLanded                             ; (RailTest: on the road, or gone?)
    lda #SFX_HIT
    jsr Sfx
onGround:
    ; --- on the ground where the road is not: gone (RaceRules sees to the rest)
    lda wAir
    bne roadUnder
    jsr InGap
    bcc roadUnder
    lda #0
    sta wHealth
roadUnder:
    ; --- the dirt's drag
    lda wDirt
    beq noDirt
    dec wDirt
    lda wSpeed + 1
    cmp #DIRT_SPEED
    bcc noDirt
    sec
    lda wSpeed
    sbc #DIRT_DRAG
    sta wSpeed
    bcs noDirt
    dec wSpeed + 1
noDirt:
    ; --- the next two things ahead
    ldx #0                                  ; X = the slot
    stx hOk
    ldy #0                                  ; Y = chunks ahead
look:
    sty oT
    tya
    clc
    adc wS + 2
    and #63
    sta oT + 1                              ; its chunk
    tay
    lda wThings, y
    beq lookNext
    sta wObjs + O_KIND, x
    tay                                     ; Y = what
    sec
    lda #OBJ_OFS
    sbc wS + 1
    sta wObjs + O_LO, x
    lda oT
    sbc #0
    sta wObjs + O_HI, x                     ; units ahead = chunks * 256 + OBJ_OFS - ours
    tya
    and #7
    cmp #KIND_BARRIER
    bne patch
    tya                                     ; a barrier: in a rival's lane
    lsr a
    lsr a
    lsr a
    and #3
    tay
    lda BarrierLane, y
    jmp side
patch:
    tya                                     ; (bit 6: in the middle of the road)
    asl a
    bmi middle
    lda #OBJ_A
    bcs side
    lda #<-OBJ_A
    bne side
middle:
    lda #0
side:
    sta wObjs + O_A, x
    lda oT + 1
    cmp wObjs + O_CHUNK, x
    beq sameThing
    sta wObjs + O_CHUNK, x                  ; a new thing in this slot: not placed yet
    lda #0
    sta wObjs + O_D, x
sameThing:
    txa
    clc
    adc #O_SIZE
    tax
    inc hOk
    cpx #O_SIZE * OBJ_SLOTS
    beq found
lookNext:
    ldy oT
    iny
    cpy #OBJ_AHEAD
    bne look
empty:                                      ; fewer than two: the rest of the slots are empty
    lda #0
    sta wObjs + O_KIND, x
    txa
    clc
    adc #O_SIZE
    tax
    cpx #O_SIZE * OBJ_SLOTS
    bne empty
found:
    ; --- is the car on one?  (the nearest: the first slot)
    lda wAir
    bne done
    lda wObjs + O_KIND
    beq done
    clc
    lda wObjs + O_LO
    adc #OBJ_LEN
    tay
    lda wObjs + O_HI
    adc #0
    bne done
    cpy #2 * OBJ_LEN + 1
    bcs done
    lda wObjs + O_KIND
    and #7
    cmp #KIND_BARRIER
    bne :+
    jmp barrier
:   tay                                     ; Y = the kind
    sec
    lda wA + 1
    sbc wObjs + O_A
    clc
    adc #OBJ_W
    cmp #2 * OBJ_W + 1
    bcs done
    dey
    beq dirt
    dey
    beq heal
    dey
    beq jump
    cpy #KIND_GAP - KIND_JUMP
    bne pad
    ; the gap's pad: the same throw whatever the speed or the car, and a slow fall
    lda #1
    sta wFloat
    lda #<GAP_VZ
    ldy #>GAP_VZ
    bne vzSet
done:
    rts
dirt:
    lda wDirt
    bne :+
    jsr RivalPounce                         ; (into it: somebody pounces)
:   lda #DIRT_TIME
    sta wDirt
    rts
pad:                                        ; a boost pad: a free burst
    lda wBoost
    bne done
    lda #DASH_TIME
    sta wBoost
    lda #SFX_BOOST
    jmp Sfx
heal:                                       ; energy back, two points a frame
    lda wHealth
    cmp #HEALTH_MAX
    bcs done
    inc wHealth
    lda wHealth
    cmp #HEALTH_MAX
    bcs done
    inc wHealth
    rts
jump:
    ; a jump pad: up at 7/32 of the speed (F-Zero: half its speed in its own height units,
    ; no faster than at its top speed); the faster in, the higher and the further
    lda wSpeed + 1
    cmp #2
    bcc done                                ; (too slow to leave the ground)
    lsr a
    sta oT + 1
    lda wSpeed
    ror a
    lsr oT + 1
    ror a
    sta oT                                  ; oT = speed / 4
    ldy oT + 1
    sty oTurn + 1
    lsr oTurn + 1
    ror a
    lsr oTurn + 1
    ror a
    lsr oTurn + 1
    ror a
    sta oTurn                               ; oTurn = speed / 32
    sec
    lda oT
    sbc oTurn
    tax
    lda oT + 1
    sbc oTurn + 1
    tay                                     ; Y:X = the take-off
    cpy #>JUMP_VZ_MAX
    bcc :+
    bne vzCap
    cpx #<JUMP_VZ_MAX
    bcs vzCap
:   txa
    jmp vzSet
vzCap:
    lda #<JUMP_VZ_MAX
    ldy #>JUMP_VZ_MAX
vzSet:
    sta wVZ
    sty wVZ + 1
    lda #0
    sta wZ
    sta wZ + 1
    lda #1
    sta wAir
    lda #SFX_BOOST
    jmp Sfx
barrier:                                    ; in its lane: it hurts and knocks the car aside, once
    sec
    lda wA + 1
    sbc wObjs + O_A
    sta oT
    clc
    adc #BARRIER_W
    cmp #2 * BARRIER_W + 1
    bcs done2
    ldx wObjs + O_CHUNK
    inx
    cpx wBarrierHit
    beq done2
    stx wBarrierHit
    lda #BARRIER_COST
    jsr Damage
    lda #SFX_CRUNCH
    jsr Sfx
    ldx #<SHOVE
    ldy #>SHOVE
    bit oT
    bpl :+
    ldx #<-SHOVE
    ldy #>-SHOVE
:   stx wShove
    sty wShove + 1
    jmp RivalPounce
done2:
    rts
.endproc

BarrierLane:                                ; lanes 0..3: -3, -1, 1, 3 times 11
    .byte <-33, <-11, 11, 33

; The player has made a mistake (dirt, a barrier): the last of the rivals, if it is behind,
; turns up right on the player's tail on the clear side of the road, ready to go by.
.proc RivalPounce
    ldx wOrder
    lda wRivals + R_FLAG, x
    bne done                                ; (nor one off the road, nor the other console's)
    lda wRivals + R_SLOW, x
    bne done                                ; (a backmarker does not pounce)
    lda wRivals + R_HI, x
    bpl done                                ; nobody behind
    lda #$FF
    sta wRivals + R_HI, x
    lda #<-POUNCE_BEHIND
    sta wRivals + R_LO, x
    lda #0
    sta wRivals + R_STUN, x                 ; not stunned
    lda #<-LANE_GAP                         ; we are on the right: it takes the left
    bit wA + 1
    bpl :+
    lda #LANE_GAP
:   sta wRivals + R_A, x
    sta wRivals + R_AIM, x
done:
    rts
.endproc

Gravities:
    .byte GRAVITY, GRAVITY_UP, GRAVITY_DOWN
    .byte GAP_G, GAP_G_UP, GAP_G_DOWN

; Carry if the car is over the gap in the road.  Keeps X, Y.
.proc InGap
    lda wGapChunk
    cmp #$FF
    beq road
    sec
    lda wS + 1
    sbc #GAP_FROM
    sta oT
    lda wS + 2
    sbc wGapChunk                           ; A, oT = units past the gap's start
    cmp #>GAP_LEN
    bcc in
    bne road
    lda oT
    cmp #<GAP_LEN
    bcs road
in:
    sec
    rts
road:
    clc
    rts
.endproc

; A race is set up: which chunks have a gap's pad (wGaps: two at most, $FF for none; eight
; chunks apart or more, tools/gen_data.py gap_chunks, so that one is in sight at a time).
; (The Game Boy clears all its RAM before a race; here each module clears its own: this one's
; here.  The energy is set after it: Reset in main.s, as the Game Boy's Start.  It ends in
; PickGap, which reads wS: the car's place is to be set before, as the Game Boy's is: 0.)
.proc FindGap
    ldx #objVarsEnd - objVars - 1
    lda #0
:   sta objVars, x
    dex
    bpl :-
    lda #$FF
    sta wGaps
    sta wGaps + 1
    sta wGapChunk
    ldx #0
    ldy #0
chunk:
    lda wThings, x
    and #7
    cmp #KIND_GAP
    bne :+
    txa
    sta wGaps, y
    ldy #1
:   inx
    cpx #64
    bne chunk
    ; fall through
.endproc

; Every frame: the gap the frame goes by (wGapChunk) is the second if the car is within a
; few chunks of it (as GapLines looks), else the first.
.proc PickGap
    ldx wGaps + 1
    cpx #$FF
    beq first
    lda wS + 2
    eor #$FF
    clc
    adc wGaps + 1
    clc
    adc #3
    and #63
    cmp #8
    bcc set
first:
    ldx wGaps
set:
    stx wGapChunk
    rts
.endproc

; A = energy lost (a bump, the rail).  Keeps X, Y.
.proc Damage
    sta MMC5_MULA
    lda wMode                               ; (none in PRACTICE)
    cmp #MODE_PRACTICE
    beq done
    lda wArmour                             ; the car's build: the cost in quarters, rounded up
    sta MMC5_MULB
    lda MMC5_MULA
    clc
    adc #3
    lsr a
    lsr a
    eor #$FF
    clc
    adc #1
    clc
    adc wHealth
    bcs :+
    lda #0
:   sta wHealth
done:
    rts
.endproc

; ---------------------------------------------------------------------------------------
; The drawing, in this screen's numbers.

; The things' shapes, after every car's (so under them, and the first to go when a scanline
; has more than its 8 sprites): the car's shadow, the nearer thing, the further one, the
; player's mark on the course map.  Wants the road's edges of this picture (after RenderRoad),
; the game's banks in, OamBegin done.  Then GapLines.
;
; A patch (dirt, recharge, boost pad) is a row of 8-pixel pieces (SH_DIRT, SH_HEAL, SH_PAD + the
; size), 4 at most, spread evenly over the width the Game Boy's patch has here (ObjRows,
; tools/gen_objects.py): from line OBJ_D1 3 side by side (24 px), from OBJ_D2 4 over 52 px,
; from OBJ_D3 4 over 64 px, centred on the top of its ground line.  A barrier and a jump pad's
; ramp are one shape (SH_BAR, SH_RAMP + 0..4, the largest from line BAR_D0), standing on the
; line.
.proc PlaceObjects
    jsr ObjRoadStart
    lda #0
    sta shLean
    lda wAir                                ; in the air: the car's shadow stays on the road
    beq noShadow
    lda #128
    sta shX
    lda #0
    sta shX + 1
    lda #CAR_BOTTOM
    sta shY
    lda #PAL_PATCH
    sta shPal
    lda #SH_SHADOW
    jsr ObjPut
noShadow:
    lda #0
each:
    sta hRi
    tax
    lda wObjs + O_KIND, x
    bne :+
    jmp next
:   sta hRpal                               ; (what it is)
    lda wObjs + O_LO, x
    sta oAhead
    lda wObjs + O_HI, x
    sta oAhead + 1
    cmp #3                                  ; (three chunks off or more it would be too small
    bcc near                                ; to draw: not worked out at all)
    lda #0
    sta wObjs + O_D, x
    jmp next
near:
    lda wObjs + O_A, x
    sta hRa
    lda wObjs + O_D, x                      ; where it was: as the rivals, its ground line is
    cmp #RIV_D16                            ; worked out every other picture unless it is close
    bcs fresh
    tay
    lda hRlate
    bne asWas
    lda hRi
    lsr a
    lsr a
    lsr a
    eor hFrame
    lsr a
    bcc fresh
    tya
    beq next0
    jsr ObjProjectLine
    bcc placed
    bcs gone
asWas:
    tya
    beq next0
    sta hRd
    lda wObjs + O_X, x
    sta oX
    lda wObjs + O_XH, x
    sta oX + 1
    jmp draw
fresh:
    jsr ObjProject
    bcs gone
placed:
    ldx hRi
    lda hRd
    sta wObjs + O_D, x
    lda oX
    sta wObjs + O_X, x
    lda oX + 1
    sta wObjs + O_XH, x
    jmp draw
gone:
    ldx hRi
    lda #0
    sta wObjs + O_D, x
next0:
    jmp next
draw:                                       ; hRd = its line, oX = x + 768, hRpal = what
    lda hRd
    asl a
    clc
    adc #OBJ_LINE_Y
    sta oY0                                 ; the line's first scanline
    lda hRpal
    and #7
    tay
    lda ObjStand, y                         ; a jump pad is a ramp, standing up as a barrier
    beq aPatch                              ; does and sized as one
    sta oShape
    ldx #0                                  ; (as wide as a lane, by its distance)
    lda hRd
    cmp #BAR_D0
    bcs sized
    inx
    cmp #BAR_D1
    bcs sized
    inx
    cmp #BAR_D2
    bcs sized
    inx
    cmp #BAR_D3
    bcs sized
    inx
sized:
    lda oX
    sta shX
    sec
    lda oX + 1
    sbc #3
    sta shX + 1
    clc
    lda oY0
    adc #OBJ_STAND_DY
    sta shY
    lda #PAL_PATCH
    sta shPal
    txa
    clc
    adc oShape
    jsr ObjPut
    jmp next
aPatch:
    lda ObjPatch, y
    sta oShape
    lda ObjPal, y
    sta shPal
    lda hRd
    ldx #2
    cmp #OBJ_D3
    bcs row
    dex
    cmp #OBJ_D2
    bcs row
    dex
    cmp #OBJ_D1
    bcc next
row:
    lda ObjRowAt + 1, x
    sta oEnd
    lda ObjRowAt, x
    tax
piece:
    stx oI
    ldy #0
    lda ObjRows, x                          ; the piece's middle from the patch's
    bpl :+
    dey
:   clc
    adc oX
    sta shX
    tya
    adc oX + 1
    sec
    sbc #3
    sta shX + 1
    clc
    lda ObjRows + 2, x
    adc oY0
    sta shY
    clc
    lda ObjRows + 1, x
    adc oShape
    jsr ObjPut
    bcs next                                ; (no sprites left)
    ldx oI
    inx
    inx
    inx
    cpx oEnd
    bne piece
next:
    lda hRi
    clc
    adc #O_SIZE
    cmp #O_SIZE * OBJ_SLOTS
    beq :+
    jmp each
:   ; the player's mark on the course map (wMapSprite: hud.s)
    lda wMapSprite
    beq :+
    sta shY
    lda wMapSprite + 1
    sta shX
    lda #0
    sta shX + 1
    sta shPal
    lda #SH_MARK
    jsr ObjPut
:   jmp GapLines
.endproc

; by kind: the standing shape (0: it is a patch), a patch's shape and palette
ObjStand:
    .byte 0, 0, 0, SH_RAMP, 0, SH_BAR, SH_RAMP, 0
ObjPatch:
    .byte SH_PAD, SH_DIRT, SH_HEAL, SH_PAD, SH_PAD, SH_PAD, SH_PAD, SH_PAD
ObjPal:
    .byte PAL_PATCH, PAL_PATCH, PAL_HEAL, PAL_PATCH, PAL_PATCH, PAL_PATCH, PAL_PATCH, PAL_PATCH

; PutShape (in the test's build: noted first)
.proc ObjPut
    .ifdef OBJTEST
        ldx tPutN
        cpx #5 * 16
        bcs :+
        sta tPutLog, x
        pha
        lda shX
        sta tPutLog + 1, x
        lda shX + 1
        sta tPutLog + 2, x
        lda shY
        sta tPutLog + 3, x
        lda shPal
        sta tPutLog + 4, x
        txa
        clc
        adc #5
        sta tPutN
        pla
    :
    .endif
    jmp PutShape
.endproc

; The road ahead starts at the car: depth and heading (against the view) there.  ObjMoreRoad
; adds the start of the next chunk when a thing is that far off.  (rivals.asm: PlaceRivals.)
.proc ObjRoadStart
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
    lda wS + 2
    and #63
    tax
    lda wCurve3, x
    sta wSegC
    lda #1
    sta wNSeg
    lda #0
    sta wSegGone
    rts
.endproc

; Where a point on the road shows (rivals.asm: Project, less the lean).  oAhead = units ahead
; of the car along the lap, hRa = across the road -> hRd = its ground line, oX = its x + 768;
; carry if it is out of sight.
.proc ObjProject
    lda oAhead + 1
    beq ahead
    cmp #NSEG - 1
    bcc ahead
    cmp #$FF
    bne hidden
    lda oAhead                              ; just behind the car: still on the screen?
    cmp #<-(CAR_Z - RIV_NEAR_Z)
    bcc hidden
    clc
    adc #CAR_Z - RIV_NEAR_Z
    tay
    jmp nearLine
hidden:
    sec
    rts
ahead:
    clc
    lda hRo
    adc oAhead
    sta hRt
    lda oAhead + 1
    adc #0
    sta hRk
    bne reach
    lda oAhead                              ; (in the car's own chunk: measured from the car)
    sta hRt
reach:                                      ; is the road summed to the end of its chunk yet?
    ldx wNSeg
    dex
    stx oT
    lda hRk
    cmp oT
    bcc reached
    lda wSegGone
    bne hidden
    jsr ObjMoreRoad
    jmp reach
reached:
    ldx hRk                                 ; along its chunk's chord, as far as it is into it
    lda wSegCos, x
    sta MMC5_MULA
    lda hRt
    sta MMC5_MULB
    txa
    asl a
    tay
    clc
    lda wSegZ, y
    adc MMC5_MULB
    sta oZ
    lda wSegZ + 1, y
    adc #0
    sta oZ + 1                              ; the centre line's depth there
    cpx #0
    bne zDone                               ; (further off than our own chunk: near enough)
    ldy wSegIdx                             ; a thing off the centre of a road that runs across
    lda ObjRSin, y                          ; the view is nearer or further by that much
    sta MMC5_MULA
    lda hRa
    bpl :+
    eor #$FF
    clc
    adc #1
:   sta MMC5_MULB
    lda MMC5_MULA
    asl a
    lda MMC5_MULB
    rol a
    sta oT
    lda wSegSign
    eor hRa
    bmi further
    sec
    lda oZ
    sbc oT
    sta oZ
    bcs zDone
    dec oZ + 1
    jmp zDone
further:
    clc
    lda oZ
    adc oT
    sta oZ
    bcc zDone
    inc oZ + 1
zDone:
    lda oZ + 1
    bne farZ
    sec
    lda oZ
    sbc #RIV_NEAR_Z
    bcc hidden2
    tay
nearLine:                                   ; Y = depth - RIV_NEAR_Z, under 256
    lda ObjDNear, y
    jmp haveLine
farZ:
    cmp #8
    bcs hidden2
    sec
    lda oZ
    sbc #RIV_NEAR_Z
    tay
    lda oZ + 1
    sbc #0
    beq nearLine
    lda oZ + 1
    sta oT
    lda oZ
    lsr oT
    ror a
    lsr oT
    ror a
    lsr oT
    ror a
    tay
    lda ObjDFar, y
haveLine:
    cmp #RIV_D_MIN
    bcc hidden2
    cmp #D_END - 1                          ; (nearer than the last line: it would hang over
    bcc ObjProjectLine                      ; the status bar)
hidden2:
    sec
    rts
.endproc

; ... and the same for a ground line already known (A): just the x.  The road's edges are
; known off the screen here (16 bits), so the x is always between the two on its line (the
; Game Boy's edges stop at the screen's, and it takes a straight road's width then).
.proc ObjProjectLine
    sta hRd
    tax
    lda spanLL - D_TOP, x
    sta oL
    lda spanLH - D_TOP, x
    sta oL + 1
    and oL
    cmp #$FF
    beq none                                ; (no road on the line)
    lda spanRL - D_TOP, x
    ora spanRH - D_TOP, x
    bne :+
none:
    sec
    rts
:
    sec
    lda spanRL - D_TOP, x
    sbc oL
    sta oW
    lda spanRH - D_TOP, x
    sbc oL + 1
    sta oW + 1
    bcc hidden
    cmp #4
    bcs hidden
    ora oW
    beq hidden
    clc
    lda hRa
    adc #64
    and #127
    tay
    lda ObjRFrac, y
    sta MMC5_MULA
    lda oW
    sta MMC5_MULB                           ; px from the left edge
    clc
    lda MMC5_MULB
    adc oL
    sta oX
    lda oL + 1
    adc #0
    sta oX + 1
    lda oW + 1
    beq :+
    sta MMC5_MULB
    clc
    lda MMC5_MULA
    adc oX
    sta oX
    lda MMC5_MULB
    adc oX + 1
    sta oX + 1
:   lda oX
    cmp #<OBJ_X_MIN
    lda oX + 1
    sbc #>OBJ_X_MIN
    bcc hidden
    lda oX
    cmp #<OBJ_X_END
    lda oX + 1
    sbc #>OBJ_X_END
    bcs hidden
    clc
    rts
hidden:
    sec
    rts
.endproc

; One more chunk of the road ahead: wSeg*[wNSeg] from the chunk before it.  Sets wSegGone
; when the road there has turned too far from the view for anything beyond to show.
; (rivals.asm: MoreRoad.)
.proc ObjMoreRoad
    ldx wNSeg
    dex
    stx hSk
    lda wSegC, x                            ; the curve of the chunk being crossed
    sta hSc
    cpx #0
    bne whole
    lda hRo
    beq whole
    eor #$FF
    clc
    adc #1
    sta hRlen                               ; what is left of the car's own chunk
    sta MMC5_MULA
    lda hSc
    bpl :+
    eor #$FF
    clc
    adc #1
:   sta MMC5_MULB
    lda MMC5_MULA
    sta oTurn
    lda MMC5_MULB
    sta oTurn + 1
    bit hSc
    bpl haveTurn
    sec
    lda #0
    sbc oTurn
    sta oTurn
    lda #0
    sbc oTurn + 1
    sta oTurn + 1
    jmp haveTurn
whole:
    lda #0
    sta hRlen                               ; (0 = 256)
    sta oTurn
    lda hSc
    sta oTurn + 1
haveTurn:
    lda oTurn + 1                           ; the heading half way along it
    cmp #$80
    ror a
    sta oMid + 1
    lda oTurn
    ror a
    clc
    adc hPhi
    sta oMid
    lda oMid + 1
    adc hPhi + 1
    sta oMid + 1
    clc                                     ; its index in the quarter-step tables; more
    adc #32                                 ; than 32 steps off the view: gone
    cmp #64
    bcc :+
    lda #1
    sta wSegGone
    rts
:   asl a
    asl a
    sta oT
    lda oMid
    asl a
    rol a
    rol a
    and #3
    ora oT
    tay
    lda ObjCos, y
    sta oCos
    ldx hSk
    bne :+
    sty wSegIdx                             ; (the car's own chunk: kept for things beside us)
    lda oMid + 1
    sta wSegSign
    lda oCos
:   sta wSegCos, x                          ; the chunk's chord against the view
    lda hRlen
    beq fullLen
    sta MMC5_MULA
    lda oCos
    sta MMC5_MULB
    lda MMC5_MULB
    jmp :+
fullLen:
    lda oCos
:   clc
    adc hZ
    sta hZ
    lda hZ + 1
    adc #0
    sta hZ + 1
    txa
    asl a
    tax
    lda hZ
    sta wSegZ + 2, x
    lda hZ + 1
    sta wSegZ + 3, x
    clc
    lda hPhi
    adc oTurn
    sta hPhi
    sta wSegPhi + 2, x
    lda hPhi + 1
    adc oTurn + 1
    sta hPhi + 1
    sta wSegPhi + 3, x
    ldx wNSeg
    txa
    clc
    adc wS + 2
    and #63
    tay
    lda wCurve3, y
    sta wSegC, x
    inc wNSeg
    rts
.endproc

; Which ground lines the gap is on this picture: hGapD the first (its far end), hGapN how many
; (0: it is not in sight), in this screen's lines.  The road is straight from three chunks
; before the pad's (tools/gen_data.py thing_table), and the gap is drawn from there on: so a
; point t units on from the car is CAR_Z + t cos(theta) deep.
; (For the renderer: see hGapD's note.  tools/gen_objects.py gap_lines is this, integer for
; integer.)
.proc GapLines
    lda #0
    sta hGapN
    ldx wGapChunk
    inx
    beq out
    txa
    clc                                     ; (first, cheaply: not within a few chunks of it)
    adc #2
    clc
    sbc wS + 2                              ; (chunk + 1 + 2 + not wS + 2)
    and #63
    cmp #8
    bcs out
    sec
    lda #GAP_FROM
    sbc wS + 1
    sta oT
    lda wGapChunk
    sbc wS + 2
    and #63
    cmp #32
    bcc :+
    ora #$C0
:   sta oT + 1                              ; oT = units from the car to the gap's start
    cmp #4                                  ; (signed: from three and a half chunks before it
    bcc near                                ; to its end going off the bottom of the screen)
    bit oT + 1
    bpl out
    clc
    lda oT
    adc #<(GAP_LEN + CAR_Z - RIV_NEAR_Z)
    lda oT + 1
    adc #>(GAP_LEN + CAR_Z - RIV_NEAR_Z)
    bmi out
    bpl inSight
near:
    cmp #3
    bcc inSight
    bit oT
    bpl inSight
out:
    rts
inSight:
    clc
    lda wTheta + 2
    adc #32
    cmp #64
    bcs out
    asl a
    asl a
    sta oCos
    lda wTheta + 1
    asl a
    rol a
    rol a
    and #3
    ora oCos
    tay
    lda ObjCos, y
    sta oCos
    ; oZ = CAR_Z + (t cos >> 8): the start's depth (t signed: its size, then its sign)
    lda oT
    sta oL
    lda oT + 1
    sta oL + 1
    bpl :+
    sec
    lda #0
    sbc oT
    sta oL
    lda #0
    sbc oT + 1
    sta oL + 1
:   lda oCos
    sta MMC5_MULA
    lda oL
    sta MMC5_MULB
    lda MMC5_MULA
    sta oW                                  ; (the low byte: a borrow when the sign is put back)
    lda MMC5_MULB
    sta oZ
    lda oL + 1
    sta MMC5_MULB
    clc
    lda MMC5_MULA
    adc oZ
    sta oZ
    lda MMC5_MULB
    adc #0
    sta oZ + 1                              ; oZ:oW = |t| cos
    bit oT + 1
    bpl :+
    sec
    lda #0
    sbc oW
    lda #0
    sbc oZ
    sta oZ
    lda #0
    sbc oZ + 1
    sta oZ + 1
:   clc
    lda oZ
    adc #<CAR_Z
    sta oZ
    lda oZ + 1
    adc #>CAR_Z
    sta oZ + 1
    lda oZ
    ldx oZ + 1
    jsr line                                ; the start's line
    sta oL
    lda oCos                                ; (its length x cos, in two halves: over 255)
    sta MMC5_MULA
    lda #GAP_LEN / 2
    sta MMC5_MULB
    lda MMC5_MULA
    asl a
    lda MMC5_MULB
    rol a
    sta oW
    lda #0
    rol a
    sta oW + 1
    clc
    lda oZ
    adc oW
    tay
    lda oZ + 1
    adc oW + 1
    tax
    tya
    jsr line                                ; ... and the end's: the lines from the end's to
    sta oL + 1                              ; the one before the start's
    sec
    lda oL
    sbc oL + 1
    bcc done
    beq done
    sta hGapN
    lda oL + 1
    sta hGapD
done:
    rts
line:                                       ; X:A = a depth -> A = its ground line, D_TOP..D_END
    stx oT
    cpx #$80
    bcs bottom
    sec
    sbc #RIV_NEAR_Z
    tay
    lda oT
    sbc #0
    bcc bottom
    bne far
    lda ObjDNear, y
    cmp #D_END
    bcc :+
bottom:
    lda #D_END
:   rts
far:
    lda oT
    cmp #8
    bcs top
    tya
    clc
    adc #RIV_NEAR_Z                         ; (the depth's low byte again)
    lsr oT
    ror a
    lsr oT
    ror a
    lsr oT
    ror a
    tay
    lda ObjDFar, y
    cmp #D_TOP
    bcs :+
top:
    lda #D_TOP
:   rts
.endproc
