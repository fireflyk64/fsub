; ---------------------------------------------------------------------------------------
; Rivals.  Each is a distance along the lap ahead of the player (signed, 16.8 units), a place
; across the road (wA's units, + = right) and a skill.  Its pace is the track's for the chunk
; it is in plus its skill, quicker when behind the player (the field stays in touch), halved
; while it reels from a bump.
;
; Where one shows needs no geometry of its own.  Along: the centre line's depth is summed a
; chunk at a time from the car (MoreRoad, only as far as some rival is), a rival adds its
; part of its own chunk along the chunk's chord, and the depth picks the ground line.  Across: the picture already has
; the road's two edges on that line, and the rival sits its fraction of the way between them
; (exact on a straight seen at any angle), so a rival can never float off the road.

DEF NUM_RIVALS   EQU 7
DEF R_FRAC       EQU 0                      ; distance ahead: fraction, units low, units high
DEF R_LO         EQU 1
DEF R_HI         EQU 2
DEF R_SKILL      EQU 3
DEF R_STUN       EQU 4                      ; frames left at half pace
DEF R_A          EQU 5                      ; across the road
DEF R_AIM        EQU 6                      ; ... and where it is heading across
DEF R_PAL        EQU 7                      ; sprite palette
IF DEF(DMG)
DEF RIVAL_OBP    EQU OAMF_PAL1              ; (on the original Game Boy all the rivals have OBP1)
ELSE
DEF RIVAL_OBP    EQU 0
ENDC
DEF R_PACE       EQU 8                      ; its pace now, 1/16 unit a frame (worked out for one
                                            ; rival a frame, in turn: it changes by the chunk)
DEF R_D          EQU 9                      ; where it was last placed: ground line (0 = out of
DEF R_X          EQU 10                     ; sight) and x + 48
DEF R_LAPS       EQU 11                     ; laps ahead of the player (signed)
DEF R_SLOW       EQU 12                     ; a backmarker
DEF R_HOP        EQU 13                     ; frames left of its flight off a jump pad
DEF R_TURN       EQU 14                     ; seen turned: 0 no, 1 to the left, 2 to the right
DEF R_FLAG       EQU 15                     ; RF_*: 0 for a rival of our own racing
DEF RF_REMOTE    EQU $80                    ; placed by the other console (src/link.asm), not moved here
DEF RF_PARKED    EQU $40                    ; off the road: not moved, drawn, mapped or counted
DEF PARK_HI      EQU $90                    ; where one is parked: a lap and three quarters behind
DEF LEVELS       EQU 6                      ; the menu's RIVALS: NONE .. EXPERT
DEF LEAN_AT      EQU 4                      ; steps off the view's heading at which a car leans
DEF LEAN_LY      EQU 76                     ; PlaceRivals starting this late leaves the leans as they were
DEF LEAN_SHOWN   EQU 2                      ; only the nearest cars' turning is worked out
DEF PAL_RED      EQU 1                      ; the red livery's sprite palette, and the green's
DEF PAL_GREEN    EQU 4
DEF RAIL_FLASH   EQU 10                     ; frames the player's car flashes after a knock from the rail
DEF HERO_LEAN    EQU 7                      ; the wheel's lock at which the player's car leans
DEF HOP_TIME     EQU 44
; A rival is in the air from GAP_UP units into the gap's chunk (before it, on the original
; Game Boy) to GAP_OVER past that.  Its look comes round every eighth step (60 units at the
; most; 120 on the original Game Boy, a picture being two), and the gap is 96 in.
IF DEF(DMG)
DEF GAP_UP       EQU -40
ELSE
DEF GAP_UP       EQU 16
ENDC
DEF GAP_OVER     EQU GAP_FROM + GAP_LEN + 8 - GAP_UP
DEF R_SIZE       EQU 16
DEF MAX_SHOWN    EQU 5                      ; rivals drawn at once
DEF NSEG         EQU 5                      ; chunks ahead the road is summed over
DEF CAR_Z        EQU 208                    ; the player's car's depth
DEF RIV_D_MIN    EQU 10                     ; furthest ground line a rival is drawn on
DEF RIV_D16      EQU 68                     ; from this line down: 16 px
DEF RIV_D12      EQU 48
DEF RIV_D8       EQU 28
DEF CATCH_UP     EQU 6                      ; extra pace just behind the player (1/16 unit)
DEF CATCH_UP_FAR EQU 18                     ; ... and over two chunks behind
DEF STUN_TIME    EQU 90
DEF HIT_LEN      EQU 18                     ; units along within which cars touch
DEF HIT_W        EQU 9                      ; ... and across (wA's units)
DEF SHOVE        EQU $0300                  ; a bump slides the player this much a frame, dying away
DEF LANE_GAP     EQU 22
DEF LANE_MAX     EQU 33
DEF KNOCK_COST   EQU 3                      ; energy a bump costs
DEF RAIL_COST    EQU 3                      ; ... and the rail
DEF LATE_LY      EQU 85                     ; PlaceRivals starting on this line or later is late
DEF DMG_LATE_LY  EQU 50                     ; (the original Game Boy: of a picture's second frame)
DEF DMG_LEAN_LY  EQU 40

; a * e -> hl, unsigned (quarter squares).  Destroys a, bc, d.
MulU8:
    ld d, a
    add e
    ld l, a
    ld h, HIGH(SqrTab)
    jr nc, .sumLow
    inc h
.sumLow
    ld c, [hl]
    inc h
    inc h
    ld b, [hl]
    ld a, d
    sub e
    jr nc, .diffPos
    cpl
    inc a
.diffPos
    ld l, a
    ld h, HIGH(SqrTab)
    ld a, c
    sub [hl]
    ld c, a
    inc h
    inc h
    ld a, b
    sbc [hl]
    ld h, a
    ld l, c
    ret

IF !DEF(DMG)
; a = the player's car's sprite palette: on the Color its hull's livery, as the rival that
; flies that hull has it (the owner, 2026-12-20: "ideally when the player plays this car it
; is also green on the color", "same when player chooses the arrow--it should be red like
; the red car"): the ARROW red, the COMET green, the other two white.  Not with COLOUR OFF,
; nor linked, where white and red are the two players.  Keeps all but a.
HeroLivery:
    ld a, [wMode]
    cp MODE_LINK
    jr z, .white
    ld a, [wColour]
    or a
    ret z
    push hl
    ld a, [wCar]
    and 3
    add LOW(.liveries)
    ld l, a
    adc HIGH(.liveries)
    sub l
    ld h, a
    ld a, [hl]
    pop hl
    ret
.white
    xor a
    ret
.liveries
    db PAL_RED, 0, 0, PAL_GREEN
ENDC

InitRivals:
IF !DEF(DMG)
    ; each rival's hull, by the player's car (HullGrid): its 16 px tile (bank 1)
    ld a, [wCar]
    and 3
    ld c, a
    add a
    add a
    add a
    sub c                                   ; x 7
    add LOW(HullGrid)
    ld e, a
    adc HIGH(HullGrid)
    sub e
    ld d, a
    ld hl, wRivHull
    ld b, NUM_RIVALS
.hull
    ld a, [de]
    inc de
    add a
    add a
    ld [hl+], a
    dec b
    jr nz, .hull
ENDC
    ld de, RivalStart
    ld hl, wRivals
    ld bc, R_SIZE * NUM_RIVALS
    call Copy
    ld a, [wLinked]                         ; two players: our one rival leads the grid, in
    or a                                    ; the outside lane on our side
    jr z, .ownDone
    ld de, LinkRival
    ld hl, wRivals
    ld bc, R_SIZE
    call Copy
    ld a, [wLinked]
    dec a
    ld a, -33
    jr z, .ownSide
    ld a, 33
.ownSide
    ld [wRivals + R_A], a
    ld [wRivals + R_AIM], a
.ownDone
IF !DEF(DMG)
    ; a red rival is white when the player's car is the red one (the owner, 2026-12-20: "it's weird to have
    ; 2 red cars.... maybe the rival one should be white if the player chose red"): the
    ; white the player's car was.  Red only: with the COMET the green rival stays ("green
    ; can stay green for COMET... I like the green")
    call HeroLivery
    cp PAL_RED
    jr nz, .liveried
    ld c, a
    ld hl, wRivals + R_PAL
    ld de, R_SIZE
    ld b, NUM_RIVALS
.livery
    ld a, [hl]
    cp c
    jr nz, .liveryNext
    ld [hl], 0
.liveryNext
    add hl, de
    dec b
    jr nz, .livery
.liveried
ENDC
    ; the level: its pace on every rival's skill; with NONE they sit out of the way
    ld a, [wLevel]
    add LOW(LevelPace)
    ld l, a
    adc HIGH(LevelPace)
    sub l
    ld h, a
    ld c, [hl]
    ld hl, wRivals + R_SKILL
    ld de, R_SIZE
    ld b, NUM_RIVALS
.level
    push hl
    ld a, l
    add R_SLOW - R_SKILL
    ld l, a
    ld a, [hl]
    pop hl
    or a
    jr nz, .noLevel                         ; (a backmarker is slow at every level)
    ld a, [hl]
    add c
    ld [hl], a
.noLevel
    ld a, [wLevel]
    or a
    jr nz, .races
    dec l
    ld [hl], PARK_HI                        ; (a lap and three quarters behind, for good)
    ld a, l
    add R_FLAG - R_HI
    ld l, a
    ld [hl], RF_PARKED
    sub R_FLAG - R_SKILL
    ld l, a
.races
    add hl, de
    dec b
    jr nz, .level
    call LinkGrid
    xor a
    ld [wRivCap], a
    ld hl, wOrder                           ; nearest behind first: on the grid, as they stand
.order
    ld [hl+], a
    add R_SIZE
    cp R_SIZE * NUM_RIVALS
    jr nz, .order
    ret

; Link mode: nobody on the road while we wait for the other console; linked, the other
; player beside us (record 2) and its rival (record 1, off the road until a packet places it),
; ours (record 0) as InitRivals left it, and the rest parked.
LinkGrid:
    ld a, [wMode]
    cp MODE_LINK
    ret nz
    ld a, 1                                 ; the place on the grid: as many as race (InitRace
    ld [wPlace], a                          ; counted the whole field)
    ld hl, wRivals + R_HI
    ld de, R_SIZE
    ld b, NUM_RIVALS
.park
    ld [hl], PARK_HI
    ld a, l
    add R_FLAG - R_HI
    ld l, a
    ld [hl], RF_PARKED
    sub R_FLAG - R_HI
    ld l, a
    add hl, de
    dec b
    jr nz, .park
    ld a, [wLinked]
    or a
    ret z
    ld a, 2                                 ; two of us ...
    ld [wPlace], a
    ld a, [wLevel]                          ; ours races (at any level but NONE)
    or a
    jr z, .noneOfOurs
    ld a, 4                                 ; ... and a rival each
    ld [wPlace], a
    xor a
    ld [wRivals + R_HI], a
    ld [wRivals + R_FLAG], a
.noneOfOurs
    ld a, RF_REMOTE | RF_PARKED
    ld [wRivals + R_SIZE + R_FLAG], a
    ld a, 3 | RIVAL_OBP                     ; (the same livery as on its own screen)
    ld [wRivals + R_SIZE + R_PAL], a
IF DEF(DMG)
    ld a, 6 | RIVAL_OBP                     ; the other player's livery
ELSE
    ld a, 1                                 ; the other player's livery: red (no rival of
ENDC                                        ; that colour races linked)
    ld [wRivals + 2 * R_SIZE + R_PAL], a
IF !DEF(DMG)
    ld a, [wTheirHull]                      ; the other player and their rival in their hull
    ld [wRivHull + 1], a                    ; (LinkApply keeps it up to date)
    ld [wRivHull + 2], a
    ld a, [wCar]                            ; ... and our own rival in ours
    and 3
    add a
    add a
    ld [wRivHull], a
ENDC
    ld hl, wRivals + 2 * R_SIZE             ; the other player, on the grid beside us
    xor a
    ld [hl+], a
    ld [hl+], a
    ld [hl], a
    ld a, RF_REMOTE
    ld [wRivals + 2 * R_SIZE + R_FLAG], a
    xor a
    ld [wRivals + 2 * R_SIZE + R_SLOW], a
    ld a, [wLinked]                         ; the caller on the left, the other on the right
    dec a
    ld a, 11
    ld b, -11
    jr z, .sides
    ld a, -11
    ld b, 11
.sides
    ld [wRivals + 2 * R_SIZE + R_A], a
    ld [wRivals + 2 * R_SIZE + R_AIM], a
    ld a, b
    ld [wA + 1], a
    ret

IF !DEF(DMG)
; Which hull each rival flies, by the player's car (a row each: ARROW, HORNET, BISON, COMET)
; and the rival's record, slowest first.  It is set, not drawn by lot: a rival's speed is its
; record's skill (RivalStart) and the level's pace.  The owner, 2026-12-21: "I'd prefer the
; other Arrow and Comets to be the faster cars and have the other car shapes be 3 and 4
; respectively": the fastest rival an ARROW, the next a COMET, then a HORNET, then a BISON;
; the fifth racer and the two backmarkers the three hulls that are not the player's, in that
; order.  Two of every hull on the grid, the player's included, as before.
DEF H_ARROW  EQU 0
DEF H_HORNET EQU 1
DEF H_BISON  EQU 2
DEF H_COMET  EQU 3
HullGrid:
    db H_BISON, H_HORNET, H_COMET, H_BISON, H_HORNET, H_COMET, H_ARROW
    db H_BISON, H_COMET, H_ARROW, H_BISON, H_HORNET, H_COMET, H_ARROW
    db H_HORNET, H_COMET, H_ARROW, H_BISON, H_HORNET, H_COMET, H_ARROW
    db H_BISON, H_HORNET, H_ARROW, H_BISON, H_HORNET, H_COMET, H_ARROW
ENDC
HopArc:                                     ; a flight's height by frames left, for a car at the
    db 0, 5, 9, 14, 17, 21, 26, 29, 31, 34, 38, 39, 43, 45, 46, 48, 50, 50, 51, 51, 53, 53, 53, 53, 53, 51, 51, 50, 50, 48, 46, 45, 43, 39, 38, 34, 31, 29, 26, 21, 17, 14, 9, 5, 0         ; bottom of the screen (x 128 / line)
LevelPace:                                  ; added to every rival's pace (1/16 unit a frame)
    db 0, -16, -3, 0, 4, 8

MACRO RIVAL                                 ; units ahead, skill, across, palette, backmarker
    db 0
    dw \1
    db \2, 0, \3, \3, \4 | RIVAL_OBP
    db 0, 0, 0, 0, \5, 0, 0, 0
ENDM
; The grid: everyone ahead of the player, best in front.  The two nearest are backmarkers:
; slower than the player whatever the level and never hurried along, so they are soon behind
; (the five who race are then the only ones in sight) and can be lapped: the slower of them
; late in a three-lap race.
RivalStart:
    RIVAL 40, -44, -11, 1, 1
    RIVAL 80, -30, 11, 2, 1
    RIVAL 120, 8, -33, 3, 0
    RIVAL 160, 12, 33, 6, 0
    RIVAL 200, 17, -11, 5, 0
    RIVAL 240, 22, 11, 4, 0                 ; (the second fastest, a COMET on the Color: the green)
    RIVAL 280, 26, -33, 1, 0
LinkRival:                                  ; (two players: as the grid's third, a racer)
    RIVAL 40, 8, -33, 3, 0

; Every rival a frame (MoveRivals): \1 = 1 in link mode, where some are the other console's
; (RF_REMOTE) or off the road (RF_PARKED); 0 otherwise, where none is, and nothing is checked.
MACRO RIVAL_LOOP
    xor a
.each\@
    ldh [hRiv], a
IF \1
    add R_FLAG
    ld l, a
    ld h, HIGH(wRivals)
    ld a, [hl]
    ldh [hRmove], a
    bit 6, a                                ; (RF_PARKED: off the road)
    jp nz, .next\@
    ld a, l
    sub R_FLAG - R_STUN
    ld l, a
ELSE
    add R_STUN
    ld l, a
    ld h, HIGH(wRivals)
ENDC
IF DEF(DMG)
    ; (a picture's frames at once: hStepsN of them)
    ld a, [hl]
    or a
    jr z, .steady\@
    ld b, a
    ldh a, [hStepsN]
    ld c, a
    ld a, b
    sub c
    jr nc, .stunSet\@
    xor a
.stunSet\@
    ld [hl], a
.steady\@
    inc l
    ld a, [hl+]                             ; across the road: ease toward where it is heading
    sub [hl]
    jr z, .inLane\@
    dec l
    bit 7, a
    jr z, .goLeft\@
    cpl
    inc a
    ld b, a                                 ; how far it has to go: that, or a step a frame
    ldh a, [hStepsN]
    cp b
    jr c, .rightBy\@
    ld a, b
.rightBy\@
    add [hl]
    ld [hl+], a
    jr .inLane\@
.goLeft\@
    ld b, a
    ldh a, [hStepsN]
    cp b
    jr c, .leftBy\@
    ld a, b
.leftBy\@
    ld b, a
    ld a, [hl]
    sub b
    ld [hl+], a
.inLane\@
ELSE
    ld a, [hl]
    or a
    jr z, .steady\@
    dec [hl]
.steady\@
    inc l
    ld a, [hl+]                             ; across the road: ease toward where it is heading
    sub [hl]
    jr z, .inLane\@
    dec l
    bit 7, a
    jr z, .goLeft\@
    inc [hl]
    inc l
    jr .inLane\@
.goLeft\@
    dec [hl]
    inc l
.inLane\@
ENDC
    inc l
    inc l
IF \1
    ldh a, [hRmove]                         ; (RF_REMOTE: the other console's, at the pace its
    or a                                    ; packets show, from where the last one put it)
    ld a, [hl]                              ; its pace, no more than the field has built up to
    jr nz, .capped\@
ELSE
    ld a, [hl]                              ; its pace, no more than the field has built up to
ENDC
    ld hl, wRivCap
    cp [hl]
    jr c, .capped\@
    ld a, [hl]
.capped\@
    ld l, a
    ld h, 0
    add hl, hl
    add hl, hl
    add hl, hl
    add hl, hl                              ; 1/16 unit -> 8.8 units a frame
IF DEF(DMG)
    ldh a, [hStepsN]                        ; (for each of the picture's frames, against how
    dec a                                   ; far we went in them)
    jr z, .oneStep\@
    ld d, h
    ld e, l
.perStep\@
    add hl, de
    dec a
    jr nz, .perStep\@
.oneStep\@
    ld a, [wDsUse]
    ld e, a
    ld a, [wDsUse + 1]
    ld d, a
ELSE
    ld a, [wDs]
    ld e, a
    ld a, [wDs + 1]
    ld d, a
ENDC
    ld a, l
    sub e
    ld e, a
    ld a, h
    sbc d
    ld d, a                                 ; de = its speed - ours
    add a
    sbc a
    ld b, a
    ldh a, [hRiv]
    ld l, a
    ld h, HIGH(wRivals)
    ld a, [hl]
    add e
    ld e, a
    inc l
    ld a, [hl]
    adc d
    ld d, a
    inc l
    ld a, [hl]
    adc b
    ld b, a
    add $20                                 ; kept within half a lap either way: beyond that
    cp $40                                  ; it is a lap up or down (R_LAPS), and shows where
    jr c, .inLap\@                            ; it is on the road again: lapping, or lapped
    push hl
    ld a, l
    add R_LAPS - R_HI
    ld l, a
    bit 7, b
    jr z, .lapUp\@
    dec [hl]
    ld a, b
    add $40
    jr .lapSet\@
.lapUp\@
    inc [hl]
    ld a, b
    sub $40
.lapSet\@
    ld b, a
    pop hl
.inLap\@
    ld [hl], b
    dec l
    ld [hl], d
    dec l
    ld [hl], e
    ; --- touching the player?
    ld a, [wAir]
    or a
    jp nz, .next\@
    ld a, b
    or a
    jr z, .justAhead\@
    inc a
    jp nz, .next\@
    ld a, d
    cp -HIT_LEN
    jp c, .next\@
    jr .level\@
.justAhead\@
    ld a, d
    cp HIT_LEN + 1
    jr nc, .next\@
.level\@
    ld a, l
    add R_A
    ld l, a
    ld a, [wA + 1]
    sub [hl]                                ; ours - its
    ld d, a
    add HIT_W - 1
    cp 2 * HIT_W - 1
    jr nc, .next\@
    ld bc, SHOVE                            ; we slide off it ...
    bit 7, d
    jr z, .shoveSet\@
    ld bc, -SHOVE
.shoveSet\@
    ld a, c
    ld [wShove], a
    ld a, b
    ld [wShove + 1], a
    dec l
    ld a, [hl]
    or a
    jr nz, .next\@                            ; (already reeling from the last knock)
    ld [hl], STUN_TIME                      ; ... it reels, and moves a lane away
    ld a, SFX_CRUNCH
    call Sfx
    ld a, KNOCK_COST
    call Damage
IF \1
    ldh a, [hRmove]                         ; (the other console's: it moves it)
    or a
    jr nz, .costs\@
ENDC
    inc l
    inc l
    ld a, [hl]
    bit 7, d
    jr z, .aimLeft\@
    add LANE_GAP
    bit 7, a
    jr nz, .aimSet\@
    cp LANE_MAX + 1
    jr c, .aimSet\@
    ld a, LANE_MAX
    jr .aimSet\@
.aimLeft\@
    sub LANE_GAP
    bit 7, a
    jr z, .aimSet\@
    cp -LANE_MAX
    jr nc, .aimSet\@
    ld a, -LANE_MAX
.aimSet\@
    ld [hl], a
.costs\@
    ld a, [wSpeed]                          ; and it costs us an eighth of our speed
    ld l, a
    ld a, [wSpeed + 1]
    ld h, a
    ld d, h
    ld e, l
    REPT 3
        srl d
        rr e
    ENDR
    ld a, l
    sub e
    ld [wSpeed], a
    ld a, h
    sbc d
    ld [wSpeed + 1], a
.next\@
    ldh a, [hRiv]
    add R_SIZE
    cp R_SIZE * NUM_RIVALS
    jp nz, .each\@
    ret
ENDM

; Move every rival a frame, and bump the player off any it touches.
MoveRivals:
    ld a, [wLevel]
    or a
    jr nz, .someone
    ld a, [wLinked]                         ; (nobody to move, nor anybody to touch)
    or a
    ret z
.someone
    ; wOrder is kept nearest-behind to furthest-ahead by comparing one neighbouring pair a
    ; frame: the order only changes when somebody overtakes
    ldh a, [hSortAt]
    inc a
    cp NUM_RIVALS - 1
    jr c, .sortAt
    xor a
.sortAt
    ldh [hSortAt], a
    add LOW(wOrder)
    ld l, a
    ld h, HIGH(wOrder)
    ld a, [hl+]
    inc a
    ld e, a
    ld a, [hl]
    inc a
    ld c, a
    ld d, h
    ld b, h                                 ; de, bc -> the two distances (units)
    ld a, [bc]
    ld l, a
    ld a, [de]
    sub l
    inc e
    inc c
    ld a, [bc]
    ld l, a
    ld a, [de]
    sbc l                                   ; first - second: negative as it should be
    bit 7, a
    jr nz, .sorted
    ldh a, [hSortAt]
    add LOW(wOrder)
    ld l, a
    ld a, [hl+]
    ld c, [hl]
    ld [hl-], a
    ld [hl], c
.sorted
    ld a, [wState]                          ; (on the grid until the countdown is over)
    dec a
    jr z, .capDone
    ld hl, wRivCap                          ; off the grid: the field's pace builds up
    ld a, [hl]
    inc a
    jr z, .capDone
    ld [hl], a
.capDone
    ld hl, wRailCool
    ld a, [hl]
    or a
    jr z, .cool
    dec [hl]
.cool
    ld hl, wShove                           ; a bump still sliding us
    ld a, [hl+]
    ld h, [hl]
    ld l, a
    or h
    jr z, .noShove
    ld a, [wA]
    add l
    ld [wA], a
    ld a, [wA + 1]
    adc h
    ld [wA + 1], a
    ld d, h
    ld e, l
    sra d
    rr e
    sra d
    rr e
    ld a, l
    sub e
    ld l, a
    ld a, h
    sbc d
    ld h, a
    or a
    jr nz, .shoveNeg
    ld a, l
    cp $20
    jr nc, .shoveKeep
    jr .shoveZero
.shoveNeg
    inc a
    jr nz, .shoveKeep
    ld a, l
    cp $E0
    jr c, .shoveKeep
.shoveZero
    ld hl, 0
.shoveKeep
    ld a, l
    ld [wShove], a
    ld a, h
    ld [wShove + 1], a
.noShove
    ; --- one rival's pace a frame, in turn: the track's for its chunk, plus its skill,
    ;     more when it is behind us, halved while it reels
IF DEF(DMG)
    ldh a, [hSteps]                         ; (one a picture: at its last frame's step)
    dec a
    jp nz, .paceDone
ENDC
    ldh a, [hFrame]
    and 7
    cp NUM_RIVALS
    jp nc, .paceDone
    swap a
    ld l, a
    ld h, HIGH(wRivals)
    inc l
    ld a, [hl+]
    ld c, a
    ld a, [hl+]
    ld b, a                                 ; bc = units ahead
    ld a, [wS + 1]
    add c
    ldh [hRofs], a
    ld a, [wS + 2]
    adc b
    and 63
    ldh [hRchunk], a
    add LOW(wPaceTab)
    ld e, a
    adc HIGH(wPaceTab)
    sub e
    ld d, a
    ld a, [de]
    ld e, a
    ld a, [hl]                              ; + skill (signed)
    bit 7, a
    jr nz, .slowSkill
    add e
    jr nc, .skilled
    ld a, 255
    jr .skilled
.slowSkill
    add e
    jr c, .skilled
    xor a
.skilled
    inc l
    ld e, a
    ld a, l
    add R_SLOW - R_STUN
    ld l, a
    ld d, [hl]
    ld a, l
    sub R_SLOW - R_STUN
    ld l, a
    ld a, e
    inc d
    dec d
    jr nz, .banded                          ; (a backmarker: never hurried along)
    bit 7, b
    jr z, .banded
    ld e, a
    ld a, b
    cp -2
    ld a, e
    jr nc, .nearBehind
    add CATCH_UP_FAR - CATCH_UP
    jr c, .paceMax
.nearBehind
    add CATCH_UP
    jr nc, .banded
.paceMax
    ld a, 255
.banded
    ld c, a
    ld a, [hl]                              ; reeling?
    or a
    ld a, c
    jr z, .awake
    srl a
.awake
    ld c, a
    ld a, l
    add R_FLAG - R_STUN
    ld l, a
    bit 7, [hl]                             ; (RF_REMOTE: its pace comes in its packets)
    ld a, l
    jr nz, .paceKept
    sub R_FLAG - R_PACE
    ld l, a
    ld [hl], c
    jr .paceSet
.paceKept
    sub R_FLAG - R_PACE
    ld l, a
.paceSet
    ; a jump pad in its chunk, just behind it, and in its lane: it takes off (seen from when
    ; it is next drawn; this look is its only one in the pad's stretch)
    ld a, [wGapChunk]                       ; (the gap: below)
    cp $FF
    jr z, .noGap
    ld d, a
IF GAP_UP < 0
    ldh a, [hRofs]                          ; from GAP_UP into the chunk to just past the gap's
    add -GAP_UP                             ; far end?
    ld e, a
    ldh a, [hRchunk]
    adc 0
    sub d
ELSE
    ldh a, [hRofs]
    sub GAP_UP
    ld e, a
    ldh a, [hRchunk]
    sbc d
ENDC
    cp HIGH(GAP_OVER)
    jr c, .gap
    jr nz, .noGap
    ld a, e
    cp LOW(GAP_OVER)
    jr c, .gap
.noGap
    ldh a, [hRofs]
    sub 64
    cp 64
    jr nc, .paceDone
    ldh a, [hRchunk]
    add LOW(wThings)
    ld e, a
    ld d, HIGH(wThings)
    ld a, [de]
    ld d, a
    and 7
    cp 3
    jr nz, .paceDone
    ld e, 0                                 ; where the pad is across the road
    bit 6, d
    jr nz, .padAt
    ld e, 34
    bit 7, d
    jr nz, .padAt
    ld e, -34
.padAt
    ld a, l
    sub R_PACE - R_A
    ld l, a
    ld a, [hl]
    sub e
    add 14
    cp 29
    jr nc, .paceDone
    ld a, l
    add R_HOP - R_A
    ld l, a
    ld [hl], HOP_TIME
    jr .paceDone
    ; the gap in the road: every rival flies it, whatever its lane.  It takes off at its first
    ; look from just before the pad, and while it is over the gap it does not come down past
    ; the top of its flight (a slow one, or one reeling, would land short)
.gap
    ld a, l
    add R_HOP - R_PACE
    ld l, a
    ld a, [hl]
    or a
    jr nz, .flying
    ld [hl], HOP_TIME
    jr .paceDone
.flying
    cp HOP_TIME / 2
    jr nc, .paceDone
    ld [hl], HOP_TIME / 2
.paceDone
IF DEF(DMG)
    ; the cars themselves are moved once a picture, at its last frame's step, by as many
    ; frames' pace as it has, against how far we went in all of them
    ld hl, wDsAcc
    ld a, [wDs]
    add [hl]
    ld [hl+], a
    ld e, a
    ld a, [wDs + 1]
    adc [hl]
    ld [hl], a
    ld d, a
    ldh a, [hSteps]
    dec a
    ret nz
    ld [hl-], a
    ld [hl], a
    ld hl, wDsUse
    ld a, e
    ld [hl+], a
    ld [hl], d
ENDC
    ld a, [wMode]
    cp MODE_LINK
    jp z, .linkLoop
    RIVAL_LOOP 0
.linkLoop
    RIVAL_LOOP 1

; hl = an angle in steps, 8.8 -> a = its index in the quarter-step tables; carry if it is
; more than 32 steps off the view
TrigIdx:
    ld a, h
    add 32
    cp 64
    ccf
    ret c
    add a
    add a
    ld h, a
    ld a, l
    rlca
    rlca
    and 3
    or h
    ret

; Every rival's sprites (and the player's), for the picture RenderRoad has just made.
PlaceRivals:
    ; --- a frame that is running late (a heavy picture of the road, the whole field close)
    ;     leaves the cars that are not beside us where they were: nobody can see that, and a
    ;     late picture everybody can
    xor a
    ldh [hRlate], a
IF DEF(DMG)
    ldh a, [hStepsN]                        ; (the last picture was late, and this one has a
    cp PIC_FRAMES + 1                       ; frame more of the game to step for it: it is
    jr nc, .isLate                          ; late from the start)
    ldh a, [hTicks]                         ; (a picture has two frames: late is this far
    or a                                    ; into the second)
    jr z, .onTime
    dec a
    jr nz, .isLate
    ldh a, [rLY]
    cp DMG_LATE_LY
    jr c, .onTime
    cp 144
    jr nc, .onTime
.isLate
ELSE
    ldh a, [rLY]
    cp LATE_LY
    jr c, .onTime
    cp 144
    jr nc, .onTime
ENDC
    ld a, 1
    ldh [hRlate], a
    ld hl, wLateCount
    inc [hl]
    jr nz, .onTime
    inc hl
    inc [hl]
.onTime
    ; --- the road ahead starts at the car: depth and heading (against the view) there.
    ;     .moreRoad adds the start of the next chunk when a rival is that far off.
    ld a, [wS + 1]
    ldh [hRo], a
    ld hl, wTheta + 1
    xor a
    sub [hl]
    ldh [hPhi], a
    ld [wSegPhi], a
    inc hl
    ld a, 0
    sbc [hl]
    ldh [hPhi + 1], a
    ld [wSegPhi + 1], a
    ld a, LOW(CAR_Z)
    ldh [hZ], a
    ld [wSegZ], a
    ld a, HIGH(CAR_Z)
    ldh [hZ + 1], a
    ld [wSegZ + 1], a
    ld a, [wS + 2]
    add LOW(wCurve3)
    ld l, a
    adc HIGH(wCurve3)
    sub l
    ld h, a
    ld a, [hl]
    ld [wSegC], a
    ld a, 1
    ld [wNSeg], a
    xor a
    ld [wSegGone], a
    ; --- each rival, nearest first (the first sprite in the table is drawn on top): its
    ;     ground line and its x, then its sprites.  Only one close enough to touch is placed
    ;     afresh every frame.  Further off, its ground line is worked out every other frame
    ;     and its x on that line every frame; a dot in the distance, both every other frame.
.rivals
    ld a, LOW(wOam)
    ldh [hOamLo], a
    xor a
    ldh [hRflag], a
    ldh [hShown], a
.each
    ldh [hRi], a
    add LOW(wOrder)
    ld l, a
    ld h, HIGH(wOrder)
    ld a, [hl]
    ldh [hRiv], a
    ldh a, [hShown]                         ; no more than MAX_SHOWN drawn at once: the
    cp MAX_SHOWN                            ; furthest off, were there more, are left out
    jp nc, .hidden
    ldh a, [hRiv]
    add R_D
    ld l, a
    ld a, [hl]
    cp RIV_D16
    jr nc, .fresh                           ; (close enough to touch: always afresh)
    ld b, a
    ldh a, [hRlate]
    or a
    jr nz, .late
    ldh a, [hRi]
    ld c, a
    ldh a, [hFrame]
    xor c
    rra
    jr nc, .fresh
    ld a, b
    or a
    jp z, .nextRival
    cp RIV_D8
    jr c, .asWas
    ld a, l                                 ; its line as it was; across the road afresh,
    add R_A - R_D                           ; so it stays between the edges as they move
    ld l, a
    ld a, [hl+]
    ldh [hRa], a
    inc l
    ld a, [hl]
    ldh [hRpal], a
    ld a, b
    call ProjectLine
    jr nc, .placed
    jr .hidden
.late                                       ; no time this frame: one in four afresh, the
    ldh a, [hRi]                            ; rest where they were
    ld c, a
    ldh a, [hFrame]
    add c
    and 3
    jr z, .fresh
    ld a, b
    or a
    jp z, .nextRival
.asWas
    ldh [hRd], a
    inc l
    ld b, [hl]
    ldh a, [hRiv]
    add R_PAL
    ld l, a
    ld a, [hl]
    ldh [hRpal], a
    jp .emit
.fresh
    ldh a, [hRiv]
    inc a
    ld l, a
    ld h, HIGH(wRivals)
    ld a, [hl+]
    ld c, a
    ld a, [hl+]
    ld b, a                                 ; bc = units ahead
    inc l
    inc l
    ld a, [hl+]
    ldh [hRa], a
    inc l
    ld a, [hl]
    ldh [hRpal], a
    ld a, $FF                               ; (unless Project says how it leans, as it was)
    ldh [hRturn], a
    call Project
    jr c, .hidden
    ldh a, [hRturn]
    ld c, a
    inc a
    jr z, .placed
    ldh a, [hRiv]
    add R_TURN
    ld l, a
    ld h, HIGH(wRivals)
    ld [hl], c
.placed
    ldh a, [hRiv]
    add R_D
    ld l, a
    ld h, HIGH(wRivals)
    ldh a, [hRd]
    ld [hl+], a
    ld [hl], b
    jr .emit
.hidden
    ldh a, [hRiv]
    add R_D
    ld l, a
    ld h, HIGH(wRivals)
    ld [hl], 0
    jp .nextRival
.emit                                       ; hRd = its line, b = x + 48, hRpal
    ldh a, [hShown]
    inc a
    ldh [hShown], a
    ldh a, [hOamLo]
    ld e, a
    ld d, HIGH(wOam)
    ldh a, [hRd]
    ld c, a
    cp CAR_LINE + 1                         ; the player's car goes in before any car beyond it
    jr nc, .rival
    ldh a, [hRflag]
    or a
    jr nz, .rival
    push bc                                 ; (.player leaves its lean in c: b, c are this car's)
    call .player
    pop bc
.rival
    ld a, e
    ldh [hRstart], a
    ld a, c
    cp RIV_D16
    jr nc, .size16
    cp RIV_D12
    jr nc, .size12
    cp RIV_D8
    jr nc, .size8
    add HORIZON_Y + 16 - 13
IF DEF(DMG)
    ld c, 8
ELSE
    call .hull                              ; (the Color: its own hull, 4 px: tile 32 + 2 x it)
    srl a
    add 32
    ld c, a
    ld a, h
ENDC
    jr .single
.size8
    add HORIZON_Y + 16 - 12
IF DEF(DMG)
    ld c, 6
ELSE
    call .hull                              ; (8 px: tile 24 + 2 x the hull)
    srl a
    add 24
    ld c, a
    ld a, h
ENDC
.single
    ld [de], a
    inc e
    ld a, b
    sub 44
    ld [de], a
    inc e
    ld a, c
    ld [de], a
    inc e
    ldh a, [hRpal]
    ld [de], a
    inc e
    jr .emitted
IF DEF(DMG)
.size12
    add HORIZON_Y + 16 - 10
    ld h, a
    ld c, 4
    ld l, 4
    ldh a, [hRpal]
    or OAMF_XFLIP
    jr .pair
.size16
    add HORIZON_Y + 16 - 8
    ld h, a
    ld c, 0
    ld l, 2
    ldh a, [hRpal]
ELSE                                        ; the Color: the rival's own hull, from bank 1
.size12
    add HORIZON_Y + 16 - 10
    call .hull
    srl a                                   ; its 12 px half: tile 16 + 2 x the hull
    add 16
    ld c, a
    ld l, a
    ldh a, [hRpal]
    or OAMF_XFLIP
    jr .pair
.size16
    add HORIZON_Y + 16 - 8
    call .hull
    ld c, a
    add 2
    ld l, a
    ldh a, [hRpal]
    jr .pair
.hull                                       ; a = y -> h = y, a = the hull's 16 px tile, and
    ld c, a                                 ; both halves' flags to bank 1
    ldh a, [hRpal]
    or OAMF_BANK1
    ldh [hRpal], a
    ldh a, [hRiv]
    swap a
    add LOW(wRivHull)
    ld l, a
    ld h, HIGH(wRivHull)
    ld a, c
    ld c, [hl]
    ld h, a
    ld a, c
    ret
ENDC
.pair                                       ; h = y, c / l = tiles, a = the right half's flags
    ldh [hRw], a
    push hl
    ldh a, [hRiv]
    add R_TURN
    ld l, a
    ld h, HIGH(wRivals)
    ld a, [hl]
    pop hl
    ldh [hRturn], a
    dec a                                   ; turned left: the left half a pixel lower
    ld a, h
    jr nz, .leftY
    inc a
.leftY
    ld [de], a
    inc e
    ld a, b
    sub 48
    ld [de], a
    inc e
    ld a, c
    ld [de], a
    inc e
    ldh a, [hRpal]
    ld [de], a
    inc e
    ldh a, [hRturn]
    cp 2                                    ; turned right: the right half
    ld a, h
    jr nz, .rightY
    inc a
.rightY
    ld [de], a
    inc e
    ld a, b
    sub 40
    ld [de], a
    inc e
    ld a, l
    ld [de], a
    inc e
    ldh a, [hRw]
    ld [de], a
    inc e
.emitted
    ld a, e
    ldh [hOamLo], a
    ldh a, [hRiv]                           ; off a jump pad: its sprites up the screen, by
    add R_HOP                               ; the flight's arc and how near it is
    ld l, a
    ld h, HIGH(wRivals)
    ld a, [hl]
    or a
    jr z, .nextRival
    dec [hl]
    add LOW(HopArc)
    ld l, a
    adc HIGH(HopArc)
    sub l
    ld h, a
    ld e, [hl]
    ldh a, [hRd]
    call MulU8
    add hl, hl
    ld c, h                                 ; px: the arc x its line / 128
    ldh a, [hOamLo]
    ld b, a
    ldh a, [hRstart]
    ld l, a
    ld h, HIGH(wOam)
.lift
    ld a, [hl]
    sub c
    ld [hl], a
    ld a, l
    add 4
    ld l, a
    cp b
    jr nz, .lift
.nextRival
    ldh a, [hRi]
    inc a
    cp NUM_RIVALS
    jp nz, .each
    ldh a, [hOamLo]
    ld e, a
    ld d, HIGH(wOam)
    ldh a, [hRflag]
    or a
    call z, .player
    call FinishSprites
    call PlaceObjects
    ld a, [wOamUsed]                        ; park what the last picture used and this does not
    ld b, a
    ld a, e
    ld [wOamUsed], a
    ld h, d
.park
    cp b
    ret nc
    ld l, a
    ld [hl], 0
    add 4
    jr .park

.player
    ld a, 1
    ldh [hRflag], a
    ld a, [wDepart]                         ; past the flag: off up the road (FinishSprites)
    or a
    ret nz
    ld a, [wBoom]
    or a
    jp nz, .wrecked
    ldh [hHeroTile], a
    ld a, [wWall]                           ; scraping the rail: the car rattles, a pixel
    or a                                    ; side to side
    jr z, .steady
    ldh a, [hFrame]
    rra
IF !DEF(DMG)                                ; (a picture there is two frames)
    rra
ENDC
    sbc a
    or 1                                    ; -1 or 1, two frames each
.steady
    ldh [hShake], a
    ; ... and flashes, on the rail and for a moment after a knock that hurt (the owner,
    ; 2026-12-20: "some indication that you were hitting the edge, maybe a flash"): every
    ; other pair of frames in another palette (in colour the red livery's (a red car: the white one), with COLOUR OFF
    ; the patches' dark body and light shade; on the original Game Boy the rivals' grey)
    ld a, [wWall]
    or a
    jr nz, .onRail
    ld a, [wWallTick]
    cp WALL_HURT_EVERY - RAIL_FLASH + 1
    jr c, .noFlash
.onRail
    ldh a, [hFrame]
IF !DEF(DMG)
    rra
ENDC
    rra
    jr nc, .noFlash
IF DEF(DMG)
    ld a, OAMF_PAL1
ELSE
    ld a, [wColour]                         ; (a red car's flash is the white one)
    or a
    ld a, 7
    jr z, .flash
    call HeroLivery
    dec a
    jr z, .flash
    ld a, PAL_RED
ENDC
    jr .flash
.noFlash
IF DEF(DMG)
    xor a
ELSE
    call HeroLivery
ENDC
.flash
    ldh [hHeroPal], a
    ld a, [wZ + 1]                          ; (in the air: up the screen by its height)
    cpl
    add HORIZON_Y + CAR_LINE - 8 + 16 + 1
    ldh [hRw], a
    ld a, [wState]                          ; on the grid, the engine running: the car shakes,
    cp STATE_COUNT                          ; a pixel up and down (fsub's)
    jr nz, .running
    ldh a, [hFrame]
IF !DEF(DMG)                                ; (two frames each)
    rra
ENDC
    and 1
    ld b, a
    ldh a, [hRw]
    sub b
    ldh [hRw], a
.running
    ld a, [wStage + 1]                      ; the wheel well over: the car leans into the turn,
    ld c, a                                 ; the half on that side a pixel lower (as fsub's)
    add HERO_LEAN - 1
    cp 2 * HERO_LEAN - 1
    jr c, .level
    ld a, [wAir]
    or a
    jr nz, .level
    ld a, c
    and $80
    or 1
    jr .leant
.level
    xor a
.leant
    ld c, a                                 ; 0 level, 1 right, $81 left
    cp $81
    ldh a, [hRw]
    jr nz, .heroLeftY
    inc a
.heroLeftY
    ld [de], a
    inc e
    ldh a, [hShake]
    add 72 + 8
    ld [de], a
    inc e
    ldh a, [hHeroTile]
    ld [de], a
    inc e
    ldh a, [hHeroPal]
    ld [de], a
    inc e
    ld a, c
    dec a
    ldh a, [hRw]
    jr nz, .heroRightY
    inc a
.heroRightY
    ld [de], a
    inc e
    ldh a, [hShake]
    add 80 + 8
    ld [de], a
    inc e
    ldh a, [hHeroTile]
    add 2
    ld [de], a
    inc e
    ldh a, [hHeroPal]
    ld [de], a
    inc e
    ret

; wrecked: the car is noise where it stood (fsub's wreck), dense and then thinner, a new pick
; of the pieces and their flips every BOOM_STEP pictures, and then is not there
.wrecked
    ld hl, wBoom
    ld b, 0                                 ; (gone: both sprites off the screen)
    cp BOOM_END
    jr nc, .wreckY
    inc [hl]
    dec a
    ld c, a
    and BOOM_STEP - 1
    jr nz, .picked
    inc hl
    ld a, [hl]
    ld b, a
    add a
    add a
    add b
    add 61
    ld [hl+], a
    ld a, [hl]
    ld b, a
    add a
    add a
    add b
    add 199
    ld [hl], a
.picked
    ld a, [wZ + 1]
    cpl
    add HORIZON_Y + CAR_LINE - 8 + 16 + 1
    ld b, a
.wreckY
    ld a, [wBoom]
    cp BOOM_THIN + 1
    ld c, BOOM_TILE
    jr c, .dense
    ld c, BOOM_TILE + 8
.dense
    ld hl, wBoomPick
    ld a, 72 + 8
    call .half
    ld a, 80 + 8
.half                                       ; a = x, b = y, c = the tiles, hl = the pick
    push af
    ld a, b
    ld [de], a
    inc e
    pop af
    ld [de], a
    inc e
    ld a, [hl]
    rrca
    rrca
    and 6
    add c
    ld [de], a
    inc e
    ld a, [hl+]
    and OAMF_XFLIP | OAMF_YFLIP
    ld [de], a
    inc e
    ret

; Where a point on the road shows.  bc = units ahead of the car along the lap, hRa = across
; the road -> hRd = its ground line, b = its x + 48; carry if it is out of sight.
Project:
    ld a, b
    or a
    jr z, .ahead
    cp NSEG - 1
    jr c, .ahead
    inc a
    jp nz, ProjectLine.hidden
    ld a, c                                 ; just behind the car: still on the screen?
    cp -(CAR_Z - RIV_NEAR_Z)
    jp c, ProjectLine.hidden
    add CAR_Z - RIV_NEAR_Z
    jp .nearLine
.ahead
    ldh a, [hRo]
    add c
    ld e, a
    ld a, b
    adc 0
    jr nz, .gotT
    ld e, c                                 ; (in the car's own chunk: measured from the car)
.gotT                                       ; a = which stretch, e = how far into it
    ldh [hRk], a
    ld a, e
    ldh [hRt], a
.reach                                      ; is the road summed to the end of its chunk yet?
    ld a, [wNSeg]
    dec a
    ld l, a
    ldh a, [hRk]
    cp l
    jr c, .reached
    ld a, [wSegGone]
    or a
    jp nz, ProjectLine.hidden
    call MoreRoad
    jr .reach
.reached
    ; the nearest cars lean as they turn (fsub's lean: the half on the inside of the turn a
    ; pixel lower): toward the lane one is moving over to; else by how it is turned against
    ; the view (its chunk's heading at the start, and the chunk's curve for as far as it is
    ; into it) and half its chunk's curve more, for the bend it is steering round.
IF DEF(DMG)
    ldh a, [hTicks]                         ; (not in a picture that is running heavy)
    or a
    jr z, .leanTime
    dec a
    jr nz, .noLean
    ldh a, [rLY]
    cp DMG_LEAN_LY
    jr nc, .noLean
.leanTime
ELSE
    ldh a, [rLY]                            ; (not in a frame that is running heavy)
    cp LEAN_LY
    jr nc, .noLean
ENDC
    xor a
    ldh [hRturn], a
    ldh a, [hShown]
    cp LEAN_SHOWN
    jr nc, .noLean
    ldh a, [hRk]
    add LOW(wSegC)
    ld l, a
    ld h, HIGH(wSegC)
    ld a, [hl]
    ldh [hSc], a
    or a
    jr z, .turnSet                          ; (a straight: a = 0)
    bit 7, a
    jr z, .curveAbs
    cpl
    inc a
.curveAbs
    ld e, a
    ldh a, [hRt]
    call MulU8
    ldh a, [hSc]
    bit 7, a
    ld a, h
    jr z, .turnSet
    cpl
    inc a
.turnSet
    ld c, a
    ldh a, [hRk]
    add a
    add LOW(wSegPhi) + 1
    ld l, a
    ld h, HIGH(wSegPhi)
    ld a, [hl]
    add c                                   ; steps against the view, + = to the right
    ld c, a
    ldh a, [hSc]
    sra a
    add c
    ld c, a
    ldh a, [hRiv]                           ; changing lanes?
    add R_A
    ld l, a
    ld h, HIGH(wRivals)
    ld a, [hl+]
    cpl
    inc a
    add [hl]                                ; where it is heading - where it is
    ld b, a
    add 2
    cp 5
    ld a, c
    jr c, .steady
    ld a, b
    add a                                   ; (a lane is 22 across: doubled, well past LEAN_AT)
.steady
    ld c, 0
    add LEAN_AT - 1
    cp 2 * LEAN_AT - 1
    jr c, .leanSet
    ld c, 2
    sub LEAN_AT - 1
    bit 7, a
    jr z, .leanSet
    dec c
.leanSet
    ld a, c
    ldh [hRturn], a
.noLean
    ldh a, [hRk]                            ; along its chunk's chord, as far as it is into it
    add LOW(wSegCos)
    ld l, a
    ld h, HIGH(wSegCos)
    ld e, [hl]
    ldh a, [hRt]
    call MulU8
    ld c, h
    ldh a, [hRk]
    add a
    add LOW(wSegZ)
    ld l, a
    ld h, HIGH(wSegZ)
    ld a, [hl+]
    add c
    ld c, a
    ld a, [hl]
    adc 0
    ld b, a                                 ; bc = the centre line's depth there
    ldh a, [hRk]
    or a
    jr nz, .zDone                           ; (further off than our own chunk: near enough)
    push bc
    ld a, [wSegIdx]                         ; a car off the centre of a road that runs across
    ld l, a                                 ; the view is nearer or further by that much
    ld h, HIGH(RSinTab)
    ld e, [hl]
    ldh a, [hRa]
    bit 7, a
    jr z, .aPos
    cpl
    inc a
.aPos
    call MulU8
    add hl, hl
    ld e, h
    pop bc
    ld a, [wSegSign]
    ld l, a
    ldh a, [hRa]
    xor l
    bit 7, a
    jr nz, .further
    ld a, c
    sub e
    ld c, a
    jr nc, .zDone
    dec b
    jr .zDone
.further
    ld a, c
    add e
    ld c, a
    jr nc, .zDone
    inc b
.zDone
    ld a, b
    or a
    jr nz, .farZ
    ld a, c
    sub RIV_NEAR_Z
    jp c, ProjectLine.hidden
.nearLine                                   ; a = depth - RIV_NEAR_Z, under 256
    ld l, a
    ld h, HIGH(DNear)
    ld a, [hl]
    jr .haveLine
.farZ
    cp 8
    jp nc, ProjectLine.hidden
    ld a, c
    sub RIV_NEAR_Z
    ld l, a
    ld a, b
    sbc 0
    ld a, l
    jr z, .nearLine
    ld a, c
    REPT 3
        srl b
        rra
    ENDR
    ld l, a
    ld h, HIGH(DFar)
    ld a, [hl]
.haveLine
    cp RIV_D_MIN
    jp c, ProjectLine.hidden
    cp D_END - 1                            ; (nearer than the last line: it would hang over
    jp nc, ProjectLine.hidden                          ; the status bar)
; ... and the same for a ground line already known (a): just the x.
ProjectLine:
    ldh [hRd], a
    ld l, a
IF DEF(HALF)
    res 0, l                                ; (the even lines have the edges)
ENDC
    ld h, HIGH(wSpanL)
    ld b, [hl]
    inc h
    ld c, [hl]                              ; b, c = the road's edges on that line (x + 48)
    ld a, b
    inc a
    jp z, .hidden
    ld a, c
    or a
    jp z, .hidden
    ld a, b
    or a
    jr z, .tableWidth
    ld a, c
    inc a
    jr z, .tableWidth
    ld a, c
    sub b
    jp c, .hidden
    jp z, .hidden
    jr .haveWidth
.tableWidth                                 ; an edge off the screen: the width a straight has
    ld h, HIGH(RWidth)
    ld a, [hl]
.haveWidth
    ldh [hRw], a
    ld e, a
    push bc
    ldh a, [hRa]
    add 64
    ld l, a
    ld h, HIGH(RFrac)
    ld a, [hl]
    call MulU8                              ; h = px from the left edge
    pop bc
    ld a, b
    or a
    jr z, .fromRight
    add h
    jp c, .hidden
    jr .haveX
.fromRight
    ld a, c
    inc a
    jp z, .hidden
    ldh a, [hRw]
    sub h
    ld l, a
    ld a, c
    sub l
    jp c, .hidden
.haveX
    cp 41
    jp c, .hidden
    cp 216
    jp nc, .hidden
    ld b, a
    or a
    ret
.hidden
    scf
    ret

; One more chunk of the road ahead: wSeg*[wNSeg] from the chunk before it.  Sets wSegGone
; when the road there has turned too far from the view for anything beyond to show.
MoreRoad:
    ld a, [wNSeg]
    dec a
    ldh [hSk], a
    add LOW(wSegC)
    ld l, a
    ld h, HIGH(wSegC)
    ld b, [hl]                              ; the curve of the chunk being crossed
    ldh a, [hSk]
    or a
    jr nz, .whole
    ldh a, [hRo]
    or a
    jr z, .whole
    cpl
    inc a
    ldh [hRlen], a                          ; what is left of the car's own chunk
    ld e, a
    ld a, b
    ldh [hSc], a
    bit 7, a
    jr z, .curvePos
    cpl
    inc a
.curvePos
    call MulU8
    ldh a, [hSc]
    bit 7, a
    call nz, NegHL
    jr .haveTurn
.whole
    xor a
    ldh [hRlen], a                          ; (0 = 256)
    ld h, b
    ld l, a
.haveTurn
    push hl
    sra h
    rr l
    ldh a, [hPhi]
    add l
    ld l, a
    ldh a, [hPhi + 1]
    adc h
    ld h, a                                 ; the heading half way along it
    ld b, h
    call TrigIdx
    jr c, .gone
    ld c, a
    add LOW(CosTab)
    ld l, a
    adc HIGH(CosTab)
    sub l
    ld h, a
    ld e, [hl]
    ldh a, [hSk]
    or a
    jr nz, .notFirst
    ld a, c                                 ; (the car's own chunk: kept for cars beside us)
    ld [wSegIdx], a
    ld a, b
    ld [wSegSign], a
    xor a
.notFirst
    add LOW(wSegCos)
    ld l, a
    ld h, HIGH(wSegCos)
    ld [hl], e                              ; the chunk's chord against the view
    ldh a, [hRlen]
    or a
    jr z, .fullLen
    call MulU8
    ld e, h
.fullLen
    ldh a, [hSk]
    inc a
    add a
    add LOW(wSegZ)
    ld l, a
    ld h, HIGH(wSegZ)
    ldh a, [hZ]
    add e
    ldh [hZ], a
    ld [hl+], a
    ldh a, [hZ + 1]
    adc 0
    ldh [hZ + 1], a
    ld [hl], a
    ld a, l
    add LOW(wSegPhi) - LOW(wSegZ) - 1
    ld l, a
    pop de
    ldh a, [hPhi]
    add e
    ldh [hPhi], a
    ld [hl+], a
    ldh a, [hPhi + 1]
    adc d
    ldh [hPhi + 1], a
    ld [hl], a
    ld hl, wNSeg
    ld a, [wS + 2]
    add [hl]
    and 63
    add LOW(wCurve3)
    ld e, a
    adc HIGH(wCurve3)
    sub e
    ld d, a
    ld a, [de]
    ld b, a
    ld a, [hl]
    inc [hl]
    add LOW(wSegC)
    ld l, a
    ld h, HIGH(wSegC)
    ld [hl], b
    ret
.gone
    pop hl
    ld a, 1
    ld [wSegGone], a
    ret

DmaCode:                                    ; runs from HRAM: nothing else is readable during DMA
    ld a, HIGH(wOam)
    ldh [rDMA], a
    ld a, 40
.wait
    dec a
    jr nz, .wait
    ret
.end

; Past the flag (FinishStep): the player's car up the road, wGone ahead of the camera, drawn as a
; rival there would be (Project, its lean not worked out); then the place, dropping into the sky.
; de = the next OAM entry, moved on.
DEF TEXT_Y      EQU 30                      ; the place's top line
DEF TEXT_DROP   EQU 16                      ; frames it falls for, two pixels a frame
FinishSprites:
    ld a, [wDepart]
    dec a
IF DEF(DMG)
    jr nz, .text
ELSE
    jp nz, .text
ENDC
    ld a, [wGone + 1]
    ld c, a
    ld a, [wGone + 2]
    ld b, a
    ld a, [wA + 1]
    ldh [hRa], a
IF DEF(DMG)
    xor a
ELSE
    call HeroLivery
ENDC
    ldh [hRpal], a
    ld a, $FF
    ldh [hRturn], a
    ldh a, [hShown]
    push af
    ld a, $FF                               ; (no lean: that is a rival record's)
    ldh [hShown], a
    push de
    call Project
    pop de
    pop hl                                  ; (h: hShown; the flags kept)
    ld a, h
    ldh [hShown], a
    jr c, .text
    ldh a, [hRd]
    cp RIV_D16
    jr nc, .d16
    cp RIV_D12
    jr nc, .d12
IF DEF(DMG)
    ld h, 8
    cp RIV_D8
    jr c, .one
    ld h, 6
ELSE
    ld c, a                                 ; the Color: the player's own hull, 4 px (tile
    ld a, [wCar]                            ; 32 + 2 x it) or 8 px (24 + 2 x it), bank 1
    add a
    add 32
    ld h, a
    ld a, c
    cp RIV_D8
    jr c, .one
    ld a, h
    sub 8
    ld h, a
    ld a, c
ENDC
    add 1
.one
    add HORIZON_Y + 16 - 13
    ld [de], a
    inc e
    ld a, b
    sub 44
    ld [de], a
    inc e
    ld a, h
    ld [de], a
    inc e
IF DEF(DMG)
    xor a
ELSE
    call HeroLivery
    or OAMF_BANK1
ENDC
    ld [de], a
    inc e
    jr .text
.d12
    add HORIZON_Y + 16 - 10
IF DEF(DMG)
    ld hl, (4 << 8) | 4
    ld c, OAMF_XFLIP
ELSE
    ld h, a                                 ; the Color: the player's own hull's 12 px half
    ld a, [wCar]
    add a
    add 16
    ld l, a
    ld a, h
    ld h, l
    ld c, OAMF_XFLIP | OAMF_BANK1
ENDC
    jr .two
.d16
    add HORIZON_Y + 16 - 8
    ld hl, (0 << 8) | 2
    ld c, 0
.two                                        ; a = y, h / l the halves' tiles, c the right's flags
    ld [de], a
    inc e
    push af
    ld a, b
    sub 48
    ld [de], a
    inc e
    ld a, h
    ld [de], a
    inc e
IF DEF(DMG)
    xor a
ELSE
    ld a, c                                 ; (the left half from the right's bank)
    and OAMF_BANK1
ENDC
    ld [de], a
    inc e
    pop af
    ld [de], a
    inc e
    ld a, b
    sub 40
    ld [de], a
    inc e
    ld a, l
    ld [de], a
    inc e
    ld a, c
    ld [de], a
    inc e
.text
    ld a, [wTextT]
    or a
    ret z
    ld b, 0
    cp TEXT_DROP
    jr nc, .landed
    cpl
    add TEXT_DROP + 1
    add a
    ld b, a                                 ; px still to fall
.landed
    ld a, TEXT_Y + 16
    sub b
    ld c, a
    ld hl, (BOOM_TILE << 8) | (80 - 24 + 8)
    ld b, 6
.glyph                                      ; three glyphs, two 8 x 16 sprites each
    ld a, c
    ld [de], a
    inc e
    ld a, l
    ld [de], a
    inc e
    add 8
    ld l, a
    ld a, h
    ld [de], a
    inc e
    add 2
    ld h, a
    xor a
    ld [de], a
    inc e
    dec b
    jr nz, .glyph
    ret
