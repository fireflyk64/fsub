; ---------------------------------------------------------------------------------------
; Things on the road: patches lying on one side of it.  Dirt drags the car down to a crawl,
; a recharge patch gives energy back, a jump pad throws the car into the air.  A chunk has at
; most one (Things, by chunk); the next two ahead are kept in two slots and drawn as sprites
; under the cars, placed on the road exactly as the rivals are (Project).

DEF OBJ_SLOTS   EQU 2
DEF O_KIND      EQU 0                       ; 0 = nothing; 1 dirt, 2 recharge, 3 jump; bit 7 = right side
DEF O_LO        EQU 1                       ; units ahead of the car
DEF O_HI        EQU 2
DEF O_A         EQU 3                       ; across the road
DEF O_D         EQU 4                       ; where it was last placed: ground line (0 = out of sight)
DEF O_X         EQU 5                       ; ... and x + 48
DEF O_CHUNK     EQU 6
DEF O_SIZE      EQU 8
DEF OBJ_OFS     EQU 64                      ; a patch's middle, units into its chunk
DEF OBJ_A       EQU 34                      ; ... and across the road (wA's units)
DEF OBJ_LEN     EQU 24                      ; the car is on it within this far along ...
DEF OBJ_W       EQU 18                      ; ... and across
DEF OBJ_AHEAD   EQU 4                       ; chunks ahead a thing is looked for
DEF OBJ_D3      EQU 64                      ; from this ground line down: the 40 px patch
DEF OBJ_D2      EQU 36                      ; ... 32 px
DEF OBJ_D1      EQU 16                      ; ... 16 px; further off, nothing
DEF KIND_DIRT   EQU 1
DEF KIND_HEAL   EQU 2
DEF KIND_JUMP   EQU 3
DEF KIND_PAD    EQU 4
DEF POUNCE_BEHIND EQU 48                    ; units behind the player a pouncing rival turns up
DEF KIND_BARRIER EQU 5                      ; (its lane in bits 3 and 4)
DEF KIND_GAP    EQU 6                       ; the jump pad before a gap in the road
DEF GAP_WIDE    EQU 8                       ; ... its bit 3: ramps right across the road (OLD PORT's:
                                            ; the owner, 2026-12-20: "only in the old town ... you
                                            ; could jump anywhere in the wide gap, not just in the
                                            ; middle area"), drawn as three
; The gap (OLD PORT): a stretch with no road, the city under it, from GAP_FROM units into its
; pad's chunk (wGapChunk; the pad is in the middle of the road, OBJ_OFS in) for GAP_LEN units
; (tools/gen_data.py; most of the next chunk), on a straight.  The pad throws every car
; the same (GAP_VZ) and the fall is slow, so a flight is as long at any speed and as far as
; the speed takes it: across at GAP_NEED or more, nine tenths of the slower cars' top speed
; (the owner: "the slowest car has to get up to maybe 90% of its usual speed and the faster
; ones can still sail a bit lower by").  On the ground in the gap, or coming down in it, the
; car is gone.  Rivals all fly it (MoveRivals).
DEF GAP_G       EQU 17                      ; the fall off its pad (GRAVITY's three, 5/9 of them)
DEF GAP_G_UP    EQU 14
DEF GAP_G_DOWN  EQU 22
; From the pad's near end to the gap's far one is GAP_REACH units.  A flight of T frames wants
; a take-off of T * GAP_G / 2, and T = GAP_REACH / the speed that just clears it.
DEF GAP_REACH   EQU OBJ_LEN + GAP_FROM - OBJ_OFS + GAP_LEN
DEF GAP_NEED    EQU 27                      ; quarters of a unit a frame: 6.75
DEF GAP_VZ      EQU (GAP_REACH * GAP_G * 2) / GAP_NEED
DEF BARRIER_TILE EQU 36                     ; 14 tiles: 32, 24, 16, 8, 4 px wide
DEF RAMP_TILE   EQU 68                      ; the jump pad's ramp: 14 tiles, as the barrier's
DEF BOOM_TILE   EQU 50                      ; the wreck: four 8 x 16 pieces of noise, and four thinner
IF DEF(DMG)                                 ; (counted in pictures: two frames each there)
DEF BOOM_THIN   EQU 18                      ; pictures of the dense noise
DEF BOOM_END    EQU 32                      ; ... and then it is gone
DEF BOOM_STEP   EQU 2                       ; a new pick of the pieces this often
ELSE
DEF BOOM_THIN   EQU 35
DEF BOOM_END    EQU 63
DEF BOOM_STEP   EQU 4
ENDC
DEF BARRIER_W   EQU 12                      ; the car hits one within this far across
DEF BARRIER_COST EQU 8
DEF BOOST_TIME  EQU 80                      ; frames a boost lasts
DEF DASH_TIME   EQU 45                      ; ... and one from a boost pad
DEF PATCH_TILE  EQU 10                      ; per kind six tiles: the 8, 12 and 16 line pieces
DEF SHADOW_TILE EQU 34
DEF PATCH_PAL   EQU 7                       ; dirt and jump pads: brown, light, black
IF DEF(DMG)
DEF HEAL_PAL    EQU 4 | OAMF_PAL1           ; a recharge patch borrows the rivals' palette
ELSE
DEF HEAL_PAL    EQU 4                       ; a recharge patch borrows a rival's green
ENDC
DEF DIRT_TIME   EQU 30                      ; frames a patch drags for once driven into
DEF DIRT_DRAG   EQU $30                     ; speed lost a frame, down to DIRT_SPEED
DEF DIRT_SPEED  EQU 3
DEF HEALTH_MAX  EQU 64
; The jump, after SNES F-Zero's (measured on Mute City I's plate; see README "The jump"): up at a
; fixed share of the speed, a plain fall, and the nose in the player's hands.  Its gravities
; are 25 : 33 : 41 nose up : level : nose down, and a flight at full speed is about two road
; widths; the same proportions here.
; (The owner, 2026-12-20: "I think the jump was a bit higher in the original measurement of
; f-zero and had a bounce on land": the same flights, as long and as far, drawn 12/7 as high,
; 31 px for 18, which is F-Zero's 65 lines of 224 on this screen but for a quarter; and the
; bounce at 3/8 of the speed down, not a quarter, so that it shows: 4 px.)
DEF GRAVITY      EQU 31                     ; the fall, in pixels of height (8.8) a frame
DEF GRAVITY_UP   EQU 24                     ; Down held: nose up, floating on
DEF GRAVITY_DOWN EQU 39                     ; Up held: nose down, diving
DEF JUMP_VZ_MAX  EQU 857                    ; (the take-off at a speed of about 9)
DEF LIFT_TIME    EQU 16                     ; a jump pad's surge: steps it lasts (LIFT_STEP each)
DEF LAND_COST    EQU $00A0                  ; speed lost landing flat or nose first
DEF BOUNCE_MIN   EQU 49                     ; a bounce slower than this is no bounce

; Every frame, after the driving: the car in the air, the dirt's drag, which things are
; coming, and what the one under the car does.
UpdateObjects:
    call PickGap
    ; --- in the air
    ld a, [wAir]
    or a
    jp z, .onGround
    ld hl, Gravities                        ; the nose: Down lifts it, Up drops it
    ld a, [wFloat]                          ; (off the gap's pad: a slower fall)
    or a
    jr z, .nose
    ld hl, Gravities + 3
.nose
    ldh a, [hKeys]
    bit PADB_UP, a
    jr nz, .noseDown
    bit PADB_DOWN, a
    jr z, .fall
    inc hl
    jr .fall
.noseDown
    inc hl
    inc hl
.fall
    ld c, [hl]
    ld hl, wVZ
    ld a, [hl]
    sub c
    ld [hl+], a
    ld e, a
    ld a, [hl]
    sbc 0
    ld [hl], a
    ld d, a
    ld hl, wZ
    ld a, [hl]
    add e
    ld [hl+], a
    ld a, [hl]
    adc d
    ld [hl], a
    bit 7, a
    jp z, .onGround
    xor a                                   ; down
    ld [hl-], a
    ld [hl], a
    ld [wFloat], a                          ; (a bounce falls as any other)
    call InGap                              ; in the gap: no bounce, it is gone (.onGround)
    jr c, .landed
    ; nose up it lands clean.  Flat or nose first it bounces once, 3/8 as fast as it
    ; came down, and loses speed (not when it is out over the rail: that landing is its last)
    ldh a, [hKeys]
    bit PADB_DOWN, a
    jr nz, .landed
    ld a, [wAir]
    cp 2
    jr z, .landed
    ld a, [wA + 1]
    add RAIL_AT
    cp 2 * RAIL_AT + 1
    jr nc, .landed
    ld hl, wVZ
    ld a, [hl+]
    cpl
    ld e, a
    ld a, [hl]
    cpl
    ld d, a
    inc de
    srl d
    rr e
    srl d
    rr e
    ld b, d                                 ; (a quarter, and half of that)
    ld c, e
    srl b
    rr c
    ld a, e
    add c
    ld e, a
    ld a, d
    adc b
    ld d, a
    or a
    jr nz, .bounce
    ld a, e
    cp BOUNCE_MIN
    jr c, .landed
.bounce
    ld a, d
    ld [hl-], a
    ld [hl], e
    ld a, 2
    ld [wAir], a
    ld hl, wSpeed
    ld a, [hl]
    sub LOW(LAND_COST)
    ld [hl+], a
    ld a, [hl]
    sbc HIGH(LAND_COST)
    ld [hl], a
    ld a, SFX_HIT
    call Sfx
    jp .onGround
.landed
    xor a
    ld [wAir], a
    inc a
    ld [wLanded], a                         ; (RailTest: on the road, or gone?)
    ld a, SFX_HIT
    call Sfx
.onGround
    ; --- on the ground where the road is not: gone (RaceRules sees to the rest)
    ld a, [wAir]
    or a
    jr nz, .roadUnder
    call InGap
    jr nc, .roadUnder
    xor a
    ld [wHealth], a
.roadUnder
    ; --- the dirt's drag
    ld hl, wDirt
    ld a, [hl]
    or a
    jr z, .noDirt
    dec [hl]
    ld a, [wSpeed + 1]
    cp DIRT_SPEED
    jr c, .noDirt
    ld a, [wSpeed]
    sub DIRT_DRAG
    ld [wSpeed], a
    jr nc, .noDirt
    ld hl, wSpeed + 1
    dec [hl]
.noDirt
    ; --- the next two things ahead
    ld hl, wObjs
    xor a
    ldh [hOk], a
.look
    ld b, a                                 ; b = chunks ahead
    ld a, [wS + 2]
    add b
    and 63
    ld c, a
    add LOW(wThings)
    ld e, a
    adc HIGH(wThings)
    sub e
    ld d, a
    ld a, [de]
    or a
    jr z, .lookNext
    ld d, a                                 ; d = what, c = its chunk
    ld [hl+], a
    ld a, [wS + 1]
    ld e, a
    ld a, OBJ_OFS
    sub e
    ld [hl+], a
    ld a, b
    sbc 0
    ld [hl+], a                             ; units ahead = chunks * 256 + OBJ_OFS - ours
    ld a, d
    and 7
    cp KIND_BARRIER
    jr nz, .patch
    ld a, d                                 ; a barrier: in a rival's lane
    rra
    rra
    rra
    and 3
    add a
    dec a
    dec a
    dec a                                   ; -3, -1, 1, 3
    ld e, a
    add a
    add a
    add e
    add a
    add e                                   ; x 11
    jr .side
.patch
    xor a                                   ; (bit 6: in the middle of the road)
    bit 6, d
    jr nz, .side
    ld a, OBJ_A
    bit 7, d
    jr nz, .side
    ld a, -OBJ_A
.side
    ld [hl+], a
    inc l
    inc l
    ld a, [hl]
    cp c
    jr z, .sameThing
    ld [hl], c                              ; a new thing in this slot: not placed yet
    dec l
    dec l
    ld [hl], 0
    inc l
    inc l
.sameThing
    inc l
    inc l
    ldh a, [hOk]
    inc a
    ldh [hOk], a
    cp OBJ_SLOTS
    jr z, .found
.lookNext
    ld a, b
    inc a
    cp OBJ_AHEAD
    jr nz, .look
    ldh a, [hOk]                            ; fewer than two: the rest of the slots are empty
.empty
    cp OBJ_SLOTS
    jr z, .found
    ld [hl], 0
    inc a
    ld de, O_SIZE
    add hl, de
    jr .empty
.found
    ; --- is the car on one?  (the nearest: the first slot)
    ld a, [wAir]
    or a
    ret nz
    ld hl, wObjs
    ld a, [hl+]
    or a
    ret z
    ld d, a
    ld a, [hl+]
    add OBJ_LEN
    ld c, a
    ld a, [hl+]
    adc 0
    ret nz
    ld a, c
    cp 2 * OBJ_LEN + 1
    ret nc
    ld a, d
    and 7
    cp KIND_BARRIER
    jp z, .barrier
    ld a, d                                 ; (OLD PORT's gap: its pad is the road's whole width)
    and 15
    cp KIND_GAP | GAP_WIDE
    jr z, .onIt
    ld a, [wA + 1]
    sub [hl]
    add OBJ_W
    cp 2 * OBJ_W + 1
    ret nc
.onIt
    ld a, d
    and 7
    dec a
    jr z, .dirt
    dec a
    jp z, .heal
    dec a
    jr z, .jump
    cp KIND_GAP - KIND_JUMP
    jp nz, .pad
    ; the gap's pad: the same throw whatever the speed or the car, and a slow fall
    ld de, GAP_VZ
    xor a
    ld [wLift], a
    inc a
    ld [wFloat], a
    jr .vzSet
.jump
    ; a jump pad: up at 3/8 of the speed (F-Zero: half its speed in its own height units,
    ; no faster than at its top speed); the faster in, the higher and the further
    ld a, [wSpeed]
    ld l, a
    ld a, [wSpeed + 1]
    ld h, a
    cp 2
    ret c                                   ; (too slow to leave the ground)
    ld a, LIFT_TIME                         ; (the surge: Handle)
    ld [wLift], a
    REPT 2
        srl h
        rr l
    ENDR
    ld d, h
    ld e, l
    srl h
    rr l
    add hl, de
    ld d, h
    ld e, l
    ld a, d
    cp HIGH(JUMP_VZ_MAX)
    jr c, .vzSet
    jr nz, .vzCap
    ld a, e
    cp LOW(JUMP_VZ_MAX)
    jr c, .vzSet
.vzCap
    ld de, JUMP_VZ_MAX
.vzSet
    ld hl, wVZ
    ld a, e
    ld [hl+], a
    ld [hl], d
    xor a
    ld [wZ], a
    ld [wZ + 1], a
    inc a
    ld [wAir], a
.jumped
    ld a, SFX_BOOST
    jp Sfx
.dirt
    ld a, [wDirt]
    or a
    call z, RivalPounce                     ; (into it: somebody pounces)
    ld a, DIRT_TIME
    ld [wDirt], a
    ret
.pad                                        ; a boost pad: a free burst
    ld a, [wBoost]
    or a
    ret nz
    ld a, DASH_TIME
    ld [wBoost], a
    ld a, SFX_BOOST
    jp Sfx
.heal                                       ; energy back, two points a frame
    ld hl, wHealth
    ld a, [hl]
    cp HEALTH_MAX
    ret nc
    inc [hl]
    ld a, [hl]
    cp HEALTH_MAX
    ret nc
    inc [hl]
    ret
.barrier                                    ; in its lane: it hurts and knocks the car aside, once
    ld a, [wA + 1]
    sub [hl]
    ld e, a
    add BARRIER_W
    cp 2 * BARRIER_W + 1
    ret nc
    ld a, [wObjs + O_CHUNK]
    inc a
    ld hl, wBarrierHit
    cp [hl]
    ret z
    ld [hl], a
    ld a, BARRIER_COST
    call Damage
    ld a, SFX_CRUNCH
    call Sfx
    ld hl, SHOVE
    bit 7, e
    jr z, .knocked
    ld hl, -SHOVE
.knocked
    ld a, l
    ld [wShove], a
    ld a, h
    ld [wShove + 1], a
    ; (fall through)

; The player has made a mistake (dirt, a barrier): the last of the rivals, if it is behind,
; turns up right on the player's tail on the clear side of the road, ready to go by.
RivalPounce:
    ld a, [wOrder]
    add R_FLAG
    ld l, a
    ld h, HIGH(wRivals)
    ld a, [hl]
    or a
    ret nz                                  ; (nor one off the road, nor the other console's)
    ld a, [wOrder]
    add R_SLOW
    ld l, a
    ld a, [hl]
    or a
    ret nz                                  ; (a backmarker does not pounce)
    ld a, [wOrder]
    add R_HI
    ld l, a
    bit 7, [hl]
    ret z                                   ; nobody behind
    ld a, $FF
    ld [hl-], a
    ld [hl], LOW(-POUNCE_BEHIND)
    inc l
    inc l
    inc l
    xor a
    ld [hl+], a                             ; not stunned
    ld a, [wA + 1]
    rla
    ld a, -LANE_GAP                         ; we are on the right: it takes the left
    jr nc, .lane
    ld a, LANE_GAP
.lane
    ld [hl+], a
    ld [hl], a
    ret

Gravities:
    db GRAVITY, GRAVITY_UP, GRAVITY_DOWN
    db GAP_G, GAP_G_UP, GAP_G_DOWN

; Carry if the car is over the gap in the road.  Keeps bc, de.
InGap:
    ld a, [wGapChunk]
    cp $FF
    jr z, .road
    ld h, a
    ld a, [wS + 1]
    sub GAP_FROM
    ld l, a
    ld a, [wS + 2]
    sbc h                                   ; a, l = units past the gap's start
    cp HIGH(GAP_LEN)
    ret c
    jr nz, .road
    ld a, l
    cp LOW(GAP_LEN)
    ret
.road
    or a
    ret

; A race is set up: which chunks have a gap's pad (wGaps: two at most, $FF for none; eight
; chunks apart or more, tools/gen_data.py gap_chunks, so that one is in sight at a time).
FindGap:
    xor a
    ld [wFloat], a
    ld a, $FF
    ld [wGaps], a
    ld [wGaps + 1], a
    ld [wGapChunk], a
    ld de, wGaps
    ld hl, wThings
    ld b, 64
.chunk
    ld a, [hl+]
    and 7
    cp KIND_GAP
    jr nz, .notOne
    ld a, 64
    sub b
    ld [de], a
    ld de, wGaps + 1
.notOne
    dec b
    jr nz, .chunk
    ; fall through

; Every frame: the gap the frame goes by (wGapChunk) is the second if the car is within a
; few chunks of it (as GapLines looks), else the first.
PickGap:
    ld a, [wGaps + 1]
    ld b, a
    inc a
    jr z, .first
    ld a, [wS + 2]
    cpl
    add b
    add 3
    and 63
    cp 8
    jr c, .set
.first
    ld a, [wGaps]
    ld b, a
.set
    ld a, b
    ld [wGapChunk], a
    ret

; Which ground lines the gap is on this picture: hGapD the first (its far end), hGapN how many
; (0: it is not in sight).  The road is straight from three chunks before the pad's
; (tools/gen_data.py thing_table), and the gap is drawn from there on: so a point t units on
; from the car is CAR_Z + t cos(theta) deep.
GapLines:
    xor a
    ldh [hGapN], a
    ld a, [wGapChunk]
    inc a
    ret z
    ld b, a
    ld a, [wS + 2]                          ; (first, cheaply: not within a few chunks of it)
    cpl
    add b
    add 2
    and 63
    cp 8
    ret nc
    dec b
    ld a, [wS + 1]
    ld l, a
    ld a, GAP_FROM
    sub l
    ld e, a
    ld a, [wS + 2]
    ld l, a
    ld a, b
    sbc l
    and 63
    bit 5, a
    jr z, .ahead
    or $C0
.ahead
    ld d, a                                 ; de = units from the car to the gap's start
    cp 4                                    ; (signed: from three and a half chunks before it
    jr c, .near                             ; to its end going off the bottom of the screen)
    bit 7, d
    ret z
    ld hl, GAP_LEN + CAR_Z - RIV_NEAR_Z
    add hl, de
    bit 7, h
    ret nz
    jr .inSight
.near
    cp 3
    jr c, .inSight
    bit 7, e
    ret nz
.inSight
    ld a, [wTheta + 1]
    ld l, a
    ld a, [wTheta + 2]
    ld h, a
    call TrigIdx
    ret c
    add LOW(CosTab)
    ld l, a
    adc HIGH(CosTab)
    sub l
    ld h, a
    ld c, [hl]
    push bc
    call MulS16U8                           ; a:hl = t cos x 256
    ld l, h
    ld h, a
    ld de, CAR_Z
    add hl, de                              ; hl = the start's depth
    pop bc
    push hl
    ld e, c
    ld a, GAP_LEN / 2                       ; (its length x cos, in two halves: over 255)
    call MulU8
    ld a, l
    rla
    ld a, h
    rla
    ld e, a
    ld a, 0
    rla
    ld d, a
    pop hl
    push hl
    add hl, de                              ; ... and the end's
    call .line
    pop hl
    push af
    call .line
    pop bc                                  ; a = the start's line, b = the end's: the lines
    sub b                                   ; from the end's to the one before the start's
    ret c
    ret z
    ldh [hGapN], a
    ld a, b
    ldh [hGapD], a
    ret
.line                                       ; hl = a depth -> a = its ground line, D_TOP..D_END
    bit 7, h
    jr nz, .bottom
    ld a, l
    sub RIV_NEAR_Z
    ld e, a
    ld a, h
    sbc 0
    jr c, .bottom
    jr nz, .far
    ld d, HIGH(DNear)
    ld a, [de]
    cp D_END
    ret c
.bottom
    ld a, D_END
    ret
.far
    ld a, h
    cp 8
    jr nc, .top
    ld a, l
    REPT 3
        srl h
        rra
    ENDR
    ld e, a
    ld d, HIGH(DFar)
    ld a, [de]
    cp D_TOP
    ret nc
.top
    ld a, D_TOP
    ret

; After Finalize: the gap's lines show the city with no road.  The ground's map has every
; row again with no road in it (GapRows: the city of each side moved in to meet in the
; middle), laid out as the picture is, so one SCY is right for every line; SCX puts the
; middle of those rows where the middle of the road would be, by the road's edges on the line
; (an edge off the screen: by the other and the width a straight has there).
MACRO GAP_REC                               ; de -> the line's SCY, l = the line; keeps b, l
    ld h, HIGH(wSpanL)
    ld a, GAP_SCY
    ld [de], a
    inc e
    ld a, [hl]
    cp 49
    jr c, .leftOff\@
    ld c, a
    inc h
    ld a, [hl]
    cp 208
    jr nc, .rightOff\@
    add c                                   ; both edges: 176 - (l + r) / 2
    rra
    jr .centre\@
.rightOff\@
    ld h, HIGH(RWidth)
    ld a, [hl]
    srl a
    add c
    jr .centre\@
.leftOff\@
    inc h
    ld a, [hl]
    cp 208
    jr nc, .unknown\@
    cp 49
    jr c, .unknown\@
    ld c, a
    ld h, HIGH(RWidth)
    ld a, [hl]
    srl a
    cpl
    inc a
    add c
.centre\@
    cpl
    add 177
    jr .store\@
.unknown\@
    ld a, NONE_SCX
.store\@
    ld [de], a
ENDM
GapScroll:
    ldh a, [hGapN]
    or a
    ret z
    ld b, a
    ldh a, [hGapD]
    ld l, a
IF DEF(DMG)
.line                                       ; (records: single lines, then pairs by their first)
    ld a, l
    cp D_SPLIT + 1
    jr nc, .pairs
    sub D_TOP
    ld e, a
    add a
    add e
    add BUF_1
    ld e, a
    ldh a, [hBackHi]
    ld d, a
    jr .rec
.pairs
    sub D_SPLIT
    rra
    jr c, .skip
    dec a
    ld e, a
    add a
    add e
    add BUF_2
    ld e, a
    ldh a, [hBackHi]
    add PAIR_PAGE
    ld d, a
.rec
    GAP_REC
.skip
    inc l
    dec b
    jr nz, .line
    ret
ELSE
    sub D_TOP
    ld e, a
    add a
    add e
    add BUF_FIRST + 1
    ld e, a
    ldh a, [hBackHi]
    ld d, a
.line
    GAP_REC
    inc e
    inc e
    inc l
    dec b
    jr nz, .line
    ret
ENDC

; a = energy lost (a bump, the rail).  Keeps bc, de, hl.
Damage:
    push hl
    ld l, a
    ld a, [wMode]                           ; (none in PRACTICE)
    dec a
    ld a, l
    jr nz, .hurts
    pop hl
    ret
.hurts
    push bc
    push de
    ld e, a                                 ; the car's build: the cost in quarters, rounded up
    ld a, [wArmour]
    call MulU8
    ld a, l
    add 3
    srl a
    srl a
    pop de
    pop bc
    ld hl, wHealth
    cpl
    inc a
    add [hl]
    jr c, .left
    xor a
.left
    ld [hl], a
    pop hl
    ret

; The things' sprites, after every car's (so under them).  de -> the next free sprite.
PlaceObjects:
    ld a, [wAir]                            ; in the air: the car's shadow stays on the road
    or a
    jr z, .noShadow
    ld a, HORIZON_Y + CAR_LINE + 8
    ld [de], a
    inc e
    ld a, 72 + 8
    ld [de], a
    inc e
    ld a, SHADOW_TILE
    ld [de], a
    inc e
    ld a, PATCH_PAL
    ld [de], a
    inc e
    ld a, HORIZON_Y + CAR_LINE + 8
    ld [de], a
    inc e
    ld a, 80 + 8
    ld [de], a
    inc e
    ld a, SHADOW_TILE
    ld [de], a
    inc e
    ld a, PATCH_PAL | OAMF_XFLIP
    ld [de], a
    inc e
.noShadow
    ld a, e
    ldh [hOamLo], a
    xor a
.each
    ldh [hRi], a
    ld l, a
    ld h, HIGH(wObjs)
    ld a, [hl+]
    or a
    jp z, .next
    ldh [hRpal], a                          ; (what it is)
    ld a, [hl+]
    ld c, a
    ld a, [hl+]
    ld b, a
    cp 3                                    ; (three chunks off or more it would be too small
    jr c, .near                             ; to draw: not worked out at all)
    inc l
    ld [hl], 0
    jp .next
.near
    ld a, [hl+]
    ldh [hRa], a
    ld a, [hl]                              ; where it was: as the rivals, its ground line is
    cp RIV_D16                              ; worked out every other frame unless it is close
    jr nc, .fresh
    ld d, a
    ldh a, [hRlate]
    or a
    jr nz, .asWas
    ldh a, [hRi]
    rra
    rra
    rra
    ld e, a
    ldh a, [hFrame]
    xor e
    rra
    jr nc, .fresh
    ld a, d
    or a
    jp z, .next
    call ProjectLine
    jr nc, .placed
    jr .gone
.asWas
    ld a, d
    or a
    jp z, .next
    ldh [hRd], a
    inc l
    ld b, [hl]
    jr .draw
.fresh
    call Project
    jr c, .gone
.placed
    ldh a, [hRi]
    add O_D
    ld l, a
    ld h, HIGH(wObjs)
    ldh a, [hRd]
    ld [hl+], a
    ld [hl], b
    jr .draw
.gone
    ldh a, [hRi]
    add O_D
    ld l, a
    ld h, HIGH(wObjs)
    ld [hl], 0
    jp .next
.draw                                       ; hRd = its line, b = x + 48, hRpal = what
    ldh a, [hOamLo]
    ld e, a
    ld d, HIGH(wOam)
    ld a, b
    sub 48
    ld b, a                                 ; b = sprite x of its middle's left half
    ldh a, [hRpal]
    and 7
    ld c, RAMP_TILE                         ; a jump pad is a ramp, standing up as a barrier
    cp KIND_JUMP                            ; does and sized as one
    jr z, .standing
    cp KIND_GAP
    jr z, .standing
    cp KIND_BARRIER
    jr nz, .aPatch
    ld c, BARRIER_TILE
.standing
    ld a, PATCH_PAL
    ldh [hRc], a
    ldh a, [hRd]
    ld hl, BarrierSize32                    ; (as wide as a lane, by its distance)
    cp 62
    jr nc, .sized
    ld hl, BarrierSize24
    cp 46
    jr nc, .sized
    ld hl, BarrierSize16
    cp 31
    jr nc, .sized
    ld hl, BarrierSize8
    cp 16
    jr nc, .sized
    ld hl, BarrierSize4
    jr .sized
.aPatch
    dec a
    ld c, a
    add a
    add c
    add a
    add PATCH_TILE
    ld c, a                                 ; c = its first tile
    ldh a, [hRpal]
    and 7
    cp KIND_HEAL
    ld a, PATCH_PAL
    jr nz, .palSet
    ld a, HEAL_PAL
.palSet
    ldh [hRc], a
    ldh a, [hRd]
    ld hl, PatchSize3
    cp OBJ_D3
    jr nc, .sized
    ld hl, PatchSize2
    cp OBJ_D2
    jr nc, .sized
    ld hl, PatchSize1
    cp OBJ_D1
    jr c, .next
.sized
    add HORIZON_Y
    add [hl]
    inc hl
    ldh [hRw], a                            ; y
    ld a, [hl+]
    ldh [hRt], a                            ; how many pieces
.piece
    ldh a, [hRw]
    ld [de], a
    inc e
    ld a, [hl+]
    add b
    ld [de], a
    inc e
    ld a, [hl+]
    add c
    ld [de], a
    inc e
    ldh a, [hRc]
    or [hl]
    inc hl
    ld [de], a
    inc e
    ldh a, [hRt]
    dec a
    ldh [hRt], a
    jr nz, .piece
    ld a, e
    ldh [hOamLo], a
    ; the pad of a gap that is the road's whole width: a smaller ramp either side of the
    ; middle one, 5/8 of the way to the road's edge on that line (from the left edge, or the
    ; right one if that is off the screen); eight sprites at the most for the three
    ldh a, [hRpal]
    and 15
    cp KIND_GAP | GAP_WIDE
    jr nz, .next
    ldh a, [hRd]
    ld l, a
IF DEF(HALF)
    res 0, l                                ; (the even lines have the edges)
ENDC
    ld h, HIGH(wSpanL)
    ld a, [hl]
    or a
    jr z, .byRight
    sub 48
    ld c, a
    ld a, b
    sub c
    jr .halfWidth
.byRight
    inc h
    ld a, [hl]
    inc a
    jr z, .next                             ; (neither edge in sight)
    sub 49
    sub b
.halfWidth
    srl a
    ld c, a
    srl a
    srl a
    add c
    cp 5
    jr c, .next                             ; (too far off to tell three from one)
    ld c, a
    ldh a, [hRd]
    ld hl, BarrierSize16
    cp 46
    jr nc, .sideSized
    ld hl, BarrierSize8
    cp 31
    jr nc, .sideSized
    ld hl, BarrierSize4
.sideSized
    ld a, b
    sub c
    jr c, .rightSide
    push bc
    push hl
    ld b, a
    call .sidePieces
    pop hl
    pop bc
.rightSide
    ld a, b
    add c
    jr c, .sidesDone
    ld b, a
    call .sidePieces
.sidesDone
    ld a, e
    ldh [hOamLo], a
.next
    ldh a, [hRi]
    add O_SIZE
    cp O_SIZE * OBJ_SLOTS
    jp nz, .each
    ldh a, [hOamLo]
    ld e, a
    ld d, HIGH(wOam)
    ld hl, wMapSprite                       ; the player's mark on the course map
    ld a, [hl+]
    ld [de], a
    inc e
    ld a, [hl]
    ld [de], a
    inc e
    ld a, MAP_MARK_TILE
    ld [de], a
    inc e
    xor a
    ld [de], a
    inc e
    push de
    call GapLines
    pop de
    ret

; hl = a ramp's size (BarrierSize16 ...), b = its x, hRd its line: its pieces at de
.sidePieces
    ldh a, [hRd]
    add HORIZON_Y
    add [hl]
    inc hl
    ld c, a
    ld a, [hl+]
    ldh [hRt], a
.sidePiece
    ld a, c
    ld [de], a
    inc e
    ld a, [hl+]
    add b
    ld [de], a
    inc e
    ld a, [hl+]
    add RAMP_TILE
    ld [de], a
    inc e
    ld a, [hl+]
    or PATCH_PAL
    ld [de], a
    inc e
    ldh a, [hRt]
    dec a
    ldh [hRt], a
    jr nz, .sidePiece
    ret

; y to add to the ground line, pieces, then per piece: x, tile within the kind, flags
DEF PP  EQU 0
DEF PPX EQU OAMF_XFLIP
BarrierSize32:                              ; a roadblock standing on its line
    db 1, 4
    db -8, 0, PP
    db 0, 2, PP
    db 8, 2, PPX
    db 16, 0, PPX
BarrierSize24:
    db 1, 4
    db -8, 4, PP
    db 0, 6, PP
    db 8, 6, PPX
    db 16, 4, PPX
BarrierSize16:
    db 1, 2
    db 0, 8, PP
    db 8, 8, PPX
BarrierSize8:
    db 1, 1
    db 4, 10, PP
BarrierSize4:
    db 1, 1
    db 6, 12, PP
PatchSize1:
    db 4, 2
    db 0, 0, PP
    db 8, 0, PPX
PatchSize2:
    db 6, 4
    db -8, 2, PP
    db 0, 2, PPX
    db 8, 2, PP
    db 16, 2, PPX
PatchSize3:                                 ; (the ends one size smaller, so the patch tapers)
    db 8, 5
    db -12, 2, PP
    db -4, 4, PPX
    db 4, 4, PP
    db 12, 4, PPX
    db 20, 2, PP
