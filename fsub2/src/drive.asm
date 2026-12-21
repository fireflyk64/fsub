; ---------------------------------------------------------------------------------------
; The owner's handling, as in fsub2 (fzero.asm Steer and Drive), in this build's terms.
;   wStage   the wheel's lock (8.8, signed): eases to its limit while a direction is held,
;            ever faster; fades when let go
;   wTurn    what the lock turns the car a frame: lock x F-Zero's factor at this speed x the car's
;   wTheta   where the car points, against the road
;   wMom     where it is going, against the road: follows where it points at the car's grip
;   wSpeed   F-Zero's throttle curve times the car's; the brakes; a boost
; The rail glances the car off (a quarter of the angle it came in at, the other way), costs
; speed by that angle, and takes the wheel for a moment.  Braking on the straight before a
; bend charges a boost that goes off when the throttle comes back.
DEF TURN_LIMIT       EQU 3584
DEF TURN_LIMIT_SKID  EQU 4096
IF DEF(DMG)                                 ; (a press is seen a frame or two later there: the
DEF TURN_ACC0        EQU 768                    ; wheel goes over in four steps, not six)
DEF TURN_ACC_STEP    EQU 96
ELSE
DEF TURN_ACC0        EQU 512
DEF TURN_ACC_STEP    EQU 64
ENDC
DEF TURN_ACC_MAX     EQU $2000
DEF TURN_FADE        EQU 1024
DEF FACING_MAX       EQU 48
DEF CHARGE_FROM      EQU 4
DEF CHARGE_MIN       EQU 8
DEF CHARGE_MAX       EQU 30
DEF GRIP_LOOSE       EQU 160
DEF GRIP_AIR         EQU 8                      ; (hands off the wheel; on it, AirPath)
DEF AIR_LEAD         EQU 1                      ; steps the wheel turns the nose past the path in the air
DEF GRIP_DIRT        EQU 32
DEF GRIP_ICE         EQU 56                     ; on ice (BLUE DEEP; src/main.asm IceStep): the car goes
DEF GRIP_ICE_SLOW    EQU 120                    ; on the way it was going and comes round slowly; less
DEF ICE_SLOW_BELOW   EQU 6                      ; so under this speed: brake for an icy bend
DEF GRIP_SLOW        EQU 640
DEF GRIP_TOLERANCE   EQU 30
DEF GRIP_SLOW_BELOW  EQU 1279
DEF COAST            EQU 4
DEF OVER_SPEED       EQU 16
DEF WALL_DRAG        EQU 15
DEF WALL_SLOW_ABOVE  EQU 930
DEF WALL_NO_CONTROL  EQU 5
DEF WALL_HARD        EQU 4
DEF WALL_HURT_EVERY  EQU 30
DEF AIR_TOP          EQU 2092                   ; (off a gap's pad)
DEF LIFT_STEP        EQU 16                     ; a jump pad's surge: 1/16 a step ...
DEF BOOST_MAX        EQU $0B
DEF BRAKE_FLOOR      EQU 2
DEF RAIL_EASE        EQU $0200                  ; steps a frame the car comes round off the rail
DEF NUM_CARS         EQU 4
DEF LAND_OUT         EQU 10                     ; landing this far past the rail (wA's units) is off the road

; hl toward de by at most bc (bc > 0).  Keeps bc, de.
Approach:
    push de
    ld a, e
    sub l
    ld e, a
    ld a, d
    sbc h
    ld d, a                                 ; de = how far to go
    bit 7, d
    jr nz, .down
    ld a, c
    sub e
    ld a, b
    sbc d
    jr nc, .there
    add hl, bc
    pop de
    ret
.down
    ld a, e
    add c
    ld a, d
    adc b
    jr c, .there
    ld a, l
    sub c
    ld l, a
    ld a, h
    sbc b
    ld h, a
    pop de
    ret
.there
    pop de
    ld h, d
    ld l, e
    ret

; a = the speed in quarters, 0..63.  Destroys d.
SpeedQ:
    ld a, [wSpeed + 1]
    cp 16
    ld a, 63
    ret nc
    ld a, [wSpeed]
    rlca
    rlca
    and 3
    ld d, a
    ld a, [wSpeed + 1]
    add a
    add a
    or d
    ret

; In the air the wheel brings the car's path round itself, a little, to the side it is held to
; (the owner: "steer ever slightly in air to correct an overcorrection"), wherever the nose is.
; c = the lock in whole steps, signed -> hl = what it turns the path a frame (8.8 steps): three
; times the lock, so 42/256 of a step with the wheel right over (the owner, 2026-12-20: "we
; need to be able to steer a bit better mid-jump"; it was half that).  Keeps bc, de.
AirPath:
    ld a, c
    bit 7, a
    jr z, .right
    cpl
    inc a
.right
    ld l, a
    add a
    add l
    ld l, a
    ld h, 0
    ret

; The wheel and the speed: sets wTurn and wSpeed for this frame.
Handle:
    ld hl, wWallTick                        ; (the rail's hurt runs down whatever happens)
    ld a, [hl]
    or a
    jr z, .cooled
    dec [hl]
.cooled
    ldh a, [hKeys]
    bit PADB_A, a                           ; A brakes, as Down does
    jr z, .noA
    set PADB_DOWN, a
.noA
    ld b, a
    ld a, [wAir]                            ; in the air there are no brakes, and Down is the
    or a                                    ; nose (UpdateObjects)
    jr z, .keysSet
    res PADB_DOWN, b
.keysSet
    ld a, [wNoControl]                      ; nobody drives for a moment after the rail
    or a
    jr z, .driven
    dec a
    ld [wNoControl], a
    ld b, 0
.driven
    ld a, [wState]                          ; and nobody on the grid, past the flag, or out
    or a
    jr z, .racing
    ld b, 0
.racing
    ld a, b
    ld [wDKeys], a

    ; --- the wheel's lock
    ld a, [wStage]
    ld l, a
    ld a, [wStage + 1]
    ld h, a
    ld a, b
    and PADF_LEFT | PADF_RIGHT
    jr z, .letGo
    ld de, TURN_LIMIT
    bit PADB_DOWN, b                        ; braking too, at speed: a skid turn
    jr z, .limit
    ld a, [wSpeed + 1]
    cp 3
    jr c, .limit
    ld de, TURN_LIMIT_SKID
.limit
    bit PADB_LEFT, b
    jr z, .toLimit
    xor a
    sub e
    ld e, a
    sbc a
    sub d
    ld d, a
.toLimit
    ld a, h                                 ; (turned the other way: straight at once, then this way)
    xor d
    bit 7, a
    jr z, .sameWay
    ld hl, 0
.sameWay
    ld a, [wStageAcc]
    ld c, a
    ld a, [wStageAcc + 1]
    ld b, a
    call Approach
    ld a, b
    cp HIGH(TURN_ACC_MAX)
    jr nc, .staged
    push hl
    ld hl, TURN_ACC_STEP
    add hl, bc
    ld a, l
    ld [wStageAcc], a
    ld a, h
    ld [wStageAcc + 1], a
    pop hl
    jr .staged
.letGo
    ld a, h
    or l
    jr z, .rest
    ld de, 0
    ld bc, TURN_FADE
    call Approach
.rest
    ld a, LOW(TURN_ACC0)
    ld [wStageAcc], a
    ld a, HIGH(TURN_ACC0)
    ld [wStageAcc + 1], a
.staged
    ld a, l
    ld [wStage], a
    ld a, h
    ld [wStage + 1], a

    ; --- what it turns the car: |lock| x the car's turning at this speed / 4 (1/256 steps)
    ld c, h
    bit 7, h
    call nz, NegHL
    ld a, h
    ld hl, 0
    or a
    jr z, .turned
    ld e, a
    call SpeedQ
    add LOW(wTurnTab)
    ld l, a
    ld h, HIGH(wTurnTab)
    ld a, [hl]
    push bc
    call MulU8
    pop bc
    srl h
    rr l
    srl h
    rr l
    ld a, [wDirt]                           ; on dirt: half
    or a
    jr z, .clean
    srl h
    rr l
.clean
    ld a, [wAir]                            ; in the air: half (the owner: a tap carried the
    or a                                    ; car off the road before it came down)
    jr z, .grounded
    srl h
    rr l
    ; ... and once the nose is AIR_LEAD past the way the car is going, only as fast as the
    ; wheel brings that round (AirPath): the car does not swing broadside up there
    push hl
    ld a, [wMom]
    ld e, a
    ld a, [wMom + 1]
    ld d, a
    ld a, [wTheta + 1]
    sub e
    ld l, a
    ld a, [wTheta + 2]
    sbc d
    ld h, a
    bit 7, c
    call nz, NegHL                          ; hl = how far past, to the side the wheel is over
    ld a, h
    pop hl
    bit 7, a
    jr nz, .grounded
    cp AIR_LEAD
    call nc, AirPath
.grounded
    bit 7, c
    call nz, NegHL
.turned
    ; off the rail the car comes round to the way it is now going, quickly but not at once
    ld a, [wRailEase]
    or a
    jr z, .turnSet
    ld a, [wTheta + 1]
    ld e, a
    ld a, [wTheta + 2]
    ld d, a
    ld a, [wMom]
    ld l, a
    ld a, [wMom + 1]
    ld h, a
    ld bc, RAIL_EASE
    push hl
    ld h, d
    ld l, e
    pop de                                  ; hl = where it points, de = where it goes
    push hl
    call Approach
    pop de
    ld a, l
    sub e
    ld l, a
    ld a, h
    sbc d
    ld h, a                                 ; hl = this frame's turn toward it
    or l
    jr nz, .turnSet
    ld [wRailEase], a                       ; (there)
.turnSet
    ld a, l
    ld [wTurn], a
    ld a, h
    ld [wTurn + 1], a

    ; --- the speed
    ld a, [wSpeed]
    ld l, a
    ld a, [wSpeed + 1]
    ld h, a
    ld a, [wDKeys]
    ld b, a
    ; a bend braked for: back on the throttle, its charge goes off as a boost
    ld a, [wCharge]
    or a
    jr z, .uncharged
    bit PADB_DOWN, b
    jr nz, .uncharged                       ; (still braking: still charging)
    bit PADB_B, b
    jr z, .uncharged                        ; (coasting: held)
    cp CHARGE_MIN
    jr c, .spent
    srl a                                   ; (a frame of boost for every 2 charged)
    ld c, a
    ld a, [wBoost]
    cp c
    jr nc, .spent
    ld a, c
    ld [wBoost], a
    ld a, SFX_BOOST
    call Sfx
.spent
    xor a
    ld [wCharge], a
.uncharged
    ldh a, [hNewKeys]                       ; Up fires a boost, if there is one in hand
    bit PADB_UP, a
    jr z, .noFire
    ld a, [wState]
    ld c, a
    ld a, [wAir]
    or c
    jr nz, .noFire
    ld a, [wBoosts]
    or a
    jr z, .noFire
    dec a
    ld [wBoosts], a
    ld a, BOOST_TIME
    ld [wBoost], a
    ld a, SFX_BOOST
    call Sfx
.noFire
    ld a, [wBoost]
    or a
    jr z, .noBoost
    bit PADB_DOWN, b                        ; braking cuts a boost short
    jr nz, .cutBoost
    dec a
    ld [wBoost], a
    ld de, $0040
    add hl, de
    ld a, h
    cp BOOST_MAX
    jp c, .speedSet
    ld hl, BOOST_MAX << 8
    jp .speedSet
.cutBoost
    xor a
    ld [wBoost], a
.noBoost
    ld a, [wTop]                            ; the top: the car's (a little less in the air)
    ld d, a
    ld e, 0
    ld a, [wAir]
    or a
    jr z, .topSet
    ld a, [wFloat]
    or a
    jr nz, .gapTop
    ; off a jump pad: the top is 1 more all the flight, and with the gas held the car surges to
    ; it over LIFT_TIME steps (SNES F-Zero's plate; README "The jump's surge")
    inc d
    ld a, [wLift]
    or a
    jr z, .topSet
    dec a
    ld [wLift], a
    bit PADB_B, b
    jr z, .topSet
    ld a, l
    add LIFT_STEP
    ld l, a
    jr nc, .topSet
    inc h
    jr .topSet
.gapTop
    ld a, d
    cp HIGH(AIR_TOP)
    jr c, .topSet
    ld de, AIR_TOP
.topSet
    ld a, h                                 ; over it (after a boost): bleed back down
    cp d
    jr c, .underLimit
    jr nz, .overLimit
    ld a, e
    cp l
    jr nc, .underLimit
.overLimit
    ld a, l
    sub OVER_SPEED
    ld l, a
    jr nc, .overDone
    dec h
.overDone
    bit PADB_DOWN, b
    jr nz, .braking
    jp .speedSet
.underLimit
    ld a, [wWall]                           ; at the rail, or just off it: no acceleration,
    or a                                    ; and it slows the car
    jr nz, .walled
    ld a, [wNoControl]
    or a
    jr z, .offWall
.walled
    ld a, h
    cp HIGH(WALL_SLOW_ABOVE)
    jp c, .speedSet
    ld de, -WALL_DRAG
    add hl, de
    jp .speedSet
.offWall
    bit PADB_B, b
    jp z, .coast
    push de
    call SpeedQ
    add LOW(wAccelTab)
    ld e, a
    ld d, HIGH(wAccelTab)
    ld a, [de]
    ld e, a
    ld d, 0
    add hl, de
    pop de
    ld a, h                                 ; not past the top
    cp d
    jr c, .throttled
    jr nz, .atTop
    ld a, e
    cp l
    jr nc, .throttled
.atTop
    ld h, d
    ld l, e
.throttled
    bit PADB_DOWN, b                        ; throttle and brake together: the brake wins
    jp z, .speedSet
.braking
    ; on the straight with a bend within a chunk and a half: the brakes charge a boost (a
    ; hairpin twice as fast)
    ld a, [wCurve]
    or a
    jr nz, .uncharging
    ld a, [wAir]
    or a
    jr nz, .uncharging
    ld a, h
    cp CHARGE_FROM
    jr c, .uncharging
    push hl
    ld a, [wS + 2]
    inc a
    and 63
    ld l, a
    ld h, HIGH(wCurve3)
    ld a, [hl]
    or a
    jr nz, .aheadBend
    ld a, [wS + 1]                          ; (the one after: from half way along this one)
    cp 128
    jr c, .noneAhead
    inc l
    res 6, l
    ld a, [hl]
    or a
    jr z, .noneAhead
.aheadBend
    pop hl
    bit 7, a
    jr z, .aheadAbs
    cpl
    inc a
.aheadAbs
    cp 48                                   ; (three times a level of 16: a hairpin)
    ld c, 1
    jr c, .chargeRate
    inc c
.chargeRate
    ld a, [wCharge]
    add c
    cp CHARGE_MAX + 1
    jr c, .charged
    ld a, CHARGE_MAX
.charged
    ld [wCharge], a
    jr .uncharging
.noneAhead
    pop hl
.uncharging
    ld a, h
    cp BRAKE_FLOOR
    jr c, .speedSet
    call SpeedQ
    add LOW(BrakeTab)
    ld e, a
    ld a, 0
    adc HIGH(BrakeTab)
    ld d, a
    ld a, [de]
    ld e, a
    ld a, b                                 ; steering too: a skid turn brakes half as hard
    and PADF_LEFT | PADF_RIGHT
    jr z, .fullBrake
    srl e
.fullBrake
    ld a, l
    sub e
    ld l, a
    jr nc, .braked
    dec h
.braked
    ld a, h
    cp BRAKE_FLOOR
    jr nc, .speedSet
    ld hl, BRAKE_FLOOR << 8
    jr .speedSet
.coast
    ld a, [wAir]                            ; in the air: no drag, no brakes
    or a
    jr nz, .speedSet
    bit PADB_DOWN, b
    jr nz, .braking
    ld de, -COAST
    ld a, [wState]                          ; (past the flag, or out: the car rolls to a stop)
    cp STATE_DONE
    jr c, .slow
    ld de, -$0020
.slow
    add hl, de
    jr c, .speedSet
    ld hl, 0
.speedSet
    ld a, l
    ld [wSpeed], a
    ld a, h
    ld [wSpeed + 1], a
    ; --- the crosswind of this chunk blows the car across (once it is moving), gusting: half
    ; as much again for a second, every other second, and you can hear it
    or a
    ret z
    ld a, [wS + 2]
    add LOW(wWind)
    ld l, a
    ld h, HIGH(wWind)
    ld a, [hl]
    or a
    ret z
    ld l, a
    add a
    sbc a
    ld h, a
    add hl, hl
    ld d, h
    ld e, l
    add hl, hl
    add hl, hl
    add hl, de                              ; x 10: 1/16 px a frame in wA's 8.8
    ldh a, [hGameFrame]
    bit 6, a
    jr z, .steady
    ld d, h
    ld e, l
    sra d
    rr e
    add hl, de
    and 15
    jr nz, .steady
    ld a, SFX_SKID
    call Sfx
.steady
    ld a, [wA]
    add l
    ld [wA], a
    ld a, [wA + 1]
    adc h
    ld [wA + 1], a
    ret

; Where the car goes against where it points.  -> hl = its speed along where it points (8.8);
; what is left slides it across (wA) directly.
Slip:
    ld a, [wTheta + 1]
    ld e, a
    ld a, [wTheta + 2]
    ld d, a
    ld a, [wMom]
    sub e
    ld l, a
    ld a, [wMom + 1]
    sbc d
    ld h, a
    or l
    jr nz, .slipping
    ld a, [wSpeed]
    ld l, a
    ld a, [wSpeed + 1]
    ld h, a
    ret
.slipping
    ld a, h                                 ; (the tables go 31 steps either way)
    add 31
    cp 62
    jr c, .inRange
    bit 7, h
    ld hl, 30 << 8
    jr z, .inRange
    ld hl, -(30 << 8)
.inRange
    ld bc, 32 << 8
    add hl, bc
    add hl, hl
    add hl, hl                              ; h = quarter steps + 128
    ld a, h
    ld [wSlipIdx], a
    ld e, a
    ld d, 0
    ld hl, CosTab
    add hl, de
    ld e, [hl]
    ld a, [wSpeed + 1]                      ; (the speed to a sixteenth: 8 x 8 multiplies)
    swap a
    ld b, a
    ld a, [wSpeed]
    swap a
    and $0F
    or b
    ld [wSlipU], a
    call MulU8
    REPT 4
        srl h
        rr l
    ENDR
    push hl                                 ; along
    ld a, [wSlipIdx]
    ld e, a
    ld d, 0
    ld hl, SinATab
    add hl, de
    ld e, [hl]
    ld a, [wSlipU]
    call MulU8
    REPT 4
        srl h
        rr l
    ENDR
    ld a, [wSlipIdx]
    bit 7, a
    call z, NegHL
    ld a, [wA]
    add l
    ld [wA], a
    ld a, [wA + 1]
    adc h
    ld [wA + 1], a
    pop hl
    ret

; After the heading's change: the road turned under where the car goes as well (wBend), and
; where it goes follows where it points, at the car's grip.
Grip:
    ld a, [wBend]
    ld e, a
    ld a, [wBend + 1]
    ld d, a
    ld a, [wMom]
    ld l, a
    ld a, [wMom + 1]
    ld h, a
    add hl, de
    bit 7, h
    jr nz, .neg
    ld a, h
    cp THETA_MAX
    jr c, .inCone
    ld hl, THETA_MAX << 8
    jr .inCone
.neg
    ld a, h
    cp LOW(-THETA_MAX)
    jr nc, .inCone
    ld hl, -(THETA_MAX << 8)
.inCone
    ld a, [wRailEase]                       ; (off the rail: the car is coming round to it)
    or a
    jp nz, .store
    ld a, [wAir]                            ; in the air with the wheel over: that way, a little
    or a
    jr z, .follow
    ld a, [wStage + 1]
    or a
    jr z, .follow
    ld c, a
    ld d, h
    ld e, l
    call AirPath
    bit 7, c
    call nz, NegHL
    add hl, de
    jr .store
.follow
    ld a, [wTheta + 1]
    ld e, a
    ld a, [wTheta + 2]
    ld d, a
    cp h
    jr nz, .slipping
    ld a, e
    cp l
    jr z, .store
.slipping
    ld a, [wAir]                            ; in the air, hands off, the car goes on much as it
    or a                                    ; left the ground: its path comes round to its nose
    jr z, .onGround                         ; only slowly
    ld bc, GRIP_AIR
    jr .grip
.onGround
    ld a, [wIce]
    or a
    jr z, .noIce
    ld a, [wWall]                           ; (on the rail the ice is nothing: the rail has the car)
    or a
    jr nz, .noIce
    ld bc, GRIP_ICE
    ld a, [wSpeed + 1]
    cp ICE_SLOW_BELOW
    jr nc, .grip
    ld bc, GRIP_ICE_SLOW
    jr .grip
.noIce
    ld a, h
    sub d
    bit 7, a
    jr z, .slideAbs
    cpl
    inc a
.slideAbs
    cp GRIP_TOLERANCE
    jr nc, .sliding
    ld a, [wGrip]
    ld c, a
    ld a, [wGrip + 1]
    ld b, a
    jr .grip
.sliding
    ld a, [wDirt]
    or a
    jr z, .notDirt
    ld bc, GRIP_DIRT
    jr .grip
.notDirt
    ld a, [wSpeed + 1]
    cp HIGH(GRIP_SLOW_BELOW)
    jr nc, .loose
    ld bc, GRIP_SLOW
    jr .grip
.loose
    ld bc, GRIP_LOOSE
.grip
    call Approach
.store
    ld a, l
    ld [wMom], a
    ld a, h
    ld [wMom + 1], a
    ret

; The rail.  The car's state is (s, a, theta): a is measured along the car's own across-axis
; from where that axis crosses the centre line.  Its true offset u from the centre line, square
; to the road, on a bend of radius R (signed: + bends right) satisfies exactly
;     u - u^2 / 2R  =  a cos(theta) - a^2 / 2R
; so the car is at the right rail (u = X) when  a cos(theta) - (a^2 - X^2) / 2R >= X,  and at
; the left one when that is <= -X.  (Without the bend's term, at a wide angle on the outside
; of a tight bend the car was a whole road's width out before it counted as there.)
; In wA's units R = 4815 / curve3, X = RAIL_AT.
RailTest:
    ld a, [wBoom]                           ; a wreck stays where it blew up: out past the rail,
    or a                                    ; if that is where it came down
    ret nz
    ; in the air there is no rail: the car may fly out over it, and if it comes down off the
    ; road it is gone (.hit, on the frame after it lands)
    ld a, [wAir]
    or a
    jr z, .ground
    ld a, [wA + 1]                          ; (only kept from wrapping round)
    add 100
    cp 200
    jr c, .flying
    ld a, [wA + 1]
    bit 7, a
    ld a, 99
    jr z, .held
    ld a, -99
.held
    ld [wA + 1], a
.flying
    xor a
    ld [wWall], a
    ret
.ground
    ld a, [wThetaIdx]
    add 20                                  ; (CosTab's index: quarter steps from -32 steps)
    ld l, a
    ld h, 0
    ld de, CosTab
    add hl, de
    ld e, [hl]
    ld c, 0
    ld a, [wA + 1]
    bit 7, a
    jr z, .side
    cpl
    inc a
    ld c, $FF
.side
    cp 30                                   ; (this near the middle it cannot be at a rail at
    jp c, .offRail                          ; any angle or in any bend: nothing to work out)
    ldh [hRailA], a
    cp 104                                  ; (this far along its axis it is out whatever the
    jr c, .inRange                          ; angle: and never let it near 128, where the
    ld l, RAIL_AT + 16                      ; byte would wrap to the other side of the road)
    jp .hit
.inRange
    push bc
    call MulU8
    pop bc
    ld l, h
    ld h, 0
    bit 7, c
    call nz, NegHL                          ; hl = a cos(theta), signed
    ld a, l
    ldh [hRailAC], a
    ld a, h
    ldh [hRailAC + 1], a
    ; which bend: the one where the car is, that is, at the foot of its own perpendicular to
    ; the road, a sin(theta) back along the lap from where its across-axis crosses the centre
    ; line (at a wide angle that is a good part of a chunk, and may be the other side of
    ; where a bend begins or ends).  Where the two differ the car is at the rail if either
    ; bend says so: between them the true answer is, and out is the one that must not happen.
    push bc
    ld a, [wThetaIdx]
    add 20
    ld l, a
    ld h, HIGH(RSinTab)
    ld e, [hl]
    ldh a, [hRailA]
    call MulU8
    add hl, hl                              ; h = |a sin(theta)| in units
    pop bc
    ld a, [wTheta + 2]
    xor c                                   ; (across to the right and pointing right, or both
    rla                                     ; left: the foot is behind)
    ld a, [wS + 1]
    ld l, a
    ld a, [wS + 2]
    jr c, .footAhead
    ld e, a
    ld a, l
    sub h
    ld a, e
    sbc 0
    jr .footChunk
.footAhead
    ld e, a
    ld a, l
    add h
    ld a, e
    adc 0
.footChunk
    and 63
    ld l, a
    ld h, HIGH(wCurve3)
    ld a, [hl]
    ldh [hRailC], a
    call .where
    jr c, .hit
    ldh a, [hRailC]
    ld b, a
    ld a, [wCurve]
    cp b
    jr z, .offRail
    call .where
    jr c, .hit
.offRail
    xor a
    ld [wWall], a
    ld [wLanded], a
    ret
.hit                                        ; l = how far out (from RAIL_AT), c = the side
    ld a, [wLanded]                         ; just landed, and this far out: off the road
    or a
    jr z, .onRoad
    xor a
    ld [wLanded], a
    ld a, l
    cp RAIL_AT + LAND_OUT
    jr c, .onRoad
    xor a
    ld [wHealth], a                         ; (RaceRules sees to the rest)
    ret
.onRoad
    bit 7, c
    jr nz, .leftHit
.rightHit
    call .backBy
    ld a, [wA + 1]
    sub e
    ld [wA + 1], a
    xor a
    ld [wA], a
    ld c, 0
    jp RailHit
.leftHit
    call .backBy
    ld a, [wA + 1]
    add e
    ld [wA + 1], a
    xor a
    ld [wA], a
    ld c, $FF
    jp RailHit

; e = how far back along its axis the car is put: twice what it is over by (along a slanted
; axis it takes more than the distance itself), three times in a bend (on the inside of a
; tight one, more again), and one, and no more than 40.
.backBy
    ld a, l
    sub RAIL_AT
    ld e, a
    add a
    ld d, a
    ldh a, [hRailD]
    or a
    ld a, d
    jr z, .twice
    add e
.twice
    inc a
    cp 40
    jr c, .backSet
    ld a, 40
.backSet
    ld e, a
    ret

; a = a bend (curve3) -> carry if the car is at a rail by it: then c = $FF the left one, 0 the
; right, l = how far from the centre line it comes to (RAIL_AT or more).
.where
    ldh [hRailD], a
    or a
    jr z, .straight
    bit 7, a
    jr z, .curveAbs
    cpl
    inc a
.curveAbs
    push af
    ldh a, [hRailA]                         ; a^2 / 2R = a^2 x |curve3| / 9629
    ld e, a
    call MulU8
    ld a, h
    cp 32
    ld e, 255
    jr nc, .squared
    add hl, hl
    add hl, hl
    add hl, hl
    ld e, h                                 ; a^2 / 32
.squared
    pop af
    push af
    call MulU8                              ; / 256, x 0.85
    ld a, h
    srl a
    srl a
    srl a
    cpl
    inc a
    add h
    ld l, a                                 ; l = a^2 / 2R
    pop af
    push hl
    ld e, RAIL_AT * RAIL_AT * 256 / 9629                              ; X^2 / 2R = |curve3| / 5
    call MulU8
    ld a, h
    pop hl
    cpl
    inc a
    add l                                   ; (a^2 - X^2) / 2R
    ld l, a
    ldh a, [hRailD]
    bit 7, a
    ld a, l
    jr z, .bendRight
    cpl
    inc a
.bendRight
.straight
    cpl                                     ; hl = a cos(theta) - (a^2 - X^2) / 2R
    inc a
    ld e, a
    add a
    sbc a
    ld d, a
    ldh a, [hRailAC]
    ld l, a
    ldh a, [hRailAC + 1]
    ld h, a
    add hl, de
    ld c, 0
    bit 7, h
    jr z, .rightSide
    call NegHL
    ld c, $FF
.rightSide
    ld a, h
    or a
    jr nz, .out
    ld a, l
    cp RAIL_AT
    ccf
    ret
.out
    ld l, RAIL_AT + 16
    scf
    ret

; The car is at a rail (and has been put back inside it).  c = $FF the left rail, 0 the right.
RailHit:
    ld b, 0                                 ; (b: a hard knock, not a brush)
    ld a, [wMom + 1]
    xor c
    bit 7, a
    jr nz, .away                            ; (going away from it already)
    ld a, [wMom + 1]
    bit 7, a
    jr z, .intoAbs
    cpl
    inc a
.intoAbs
    cp WALL_HARD
    jr c, .brush
    inc b
    ; the harder into it, the more speed it takes: speed x angle x 4 / 256 (square on, 3/4)
    cp FACING_MAX
    jr c, .angle
    ld a, FACING_MAX
.angle
    add a
    add a
    ld e, a
    ld a, [wSpeed + 1]
    push bc
    call MulU8
    pop bc
    ld a, [wSpeed]
    sub l
    ld [wSpeed], a
    ld a, [wSpeed + 1]
    sbc h
    ld [wSpeed + 1], a
    jr nc, .brush
    xor a
    ld [wSpeed], a
    ld [wSpeed + 1], a
.brush
    ld a, [wMom]                            ; off it again, gently: a quarter of the angle
    cpl
    ld e, a
    ld a, [wMom + 1]
    cpl
    ld d, a
    inc de
    sra d
    rr e
    sra d
    rr e
    ld a, e
    ld [wMom], a
    ld a, d
    ld [wMom + 1], a
    ld a, [wTheta + 2]                      ; pointed into it: it comes round to run that way
    xor c
    bit 7, a
    jr nz, .faced
    ld a, 1
    ld [wRailEase], a
.faced
    ld a, [wStage + 1]                      ; the wheel turned into it: straight
    xor c
    bit 7, a
    jr nz, .away
    xor a
    ld [wStage], a
    ld [wStage + 1], a
    ld a, LOW(TURN_ACC0)
    ld [wStageAcc], a
    ld a, HIGH(TURN_ACC0)
    ld [wStageAcc + 1], a
.away
    ld a, [wWall]
    or a
    jr nz, .scraping
    dec b                                   ; a new knock, a hard one: a moment without control
    jr nz, .scraping
    ld a, [wNoControl]
    or a
    jr nz, .scraping
    ld a, WALL_NO_CONTROL
    ld [wNoControl], a
.scraping
    ld a, [wWallTick]                       ; and it hurts, unless it did a moment ago
    or a
    jr nz, .done
    ld a, WALL_HURT_EVERY
    ld [wWallTick], a
    ld a, RAIL_COST
    call Damage
    ld a, SFX_ROCK
    call Sfx
.done
    ld a, 1
    ld [wWall], a
    ret

; The car chosen (wCar): its numbers, and F-Zero's tables by speed times its own.
;   top speed, acceleration (quarters of the Blue Falcon's), turning (eighths), grip (8.8 steps
;   a frame), how hard a hit is taken (quarters)
CarStats:
    db 8, 4, 8                              ; ARROW (the Blue Falcon: the game is tuned with it)
    dw $0180
    db 4
    db 8, 6, 10                             ; HORNET: quick off the mark, nimble, grippy, fragile
    dw $01C0
    db 5
    db 8, 4, 7                              ; BISON: heavy to turn, but tough
    dw $0160
    db 2
    db 9, 3, 8                              ; COMET: the fastest, slow to get there, and it slides
    dw $0100
    db 4

LoadCar:
    ld a, [wCar]
    ld l, a
    add a
    add l
    add a
    ld e, a
    ld d, 0
    ld hl, CarStats
    add hl, de
    ld a, [hl+]
    ld [wTop], a
    ld a, [hl+]
    ld b, a                                 ; acceleration
    ld a, [hl+]
    ld c, a                                 ; turning
    ld a, [hl+]
    ld [wGrip], a
    ld a, [hl+]
    ld [wGrip + 1], a
    ld a, [hl]
    ld [wArmour], a
    push bc
    ld a, b
    ld hl, AccelTab
    ld de, wAccelTab
    call .scale
    ; (the throttle never rounds away to nothing short of the car's top less a half: so the
    ; ARROW tops out at 7.5 as F-Zero's table has it, and the COMET, a unit faster, at 8.5)
    ld a, [wTop]
    add a
    add a
    sub 2
    ld b, a
    ld hl, wAccelTab
.trickle
    ld a, [hl]
    or a
    jr nz, .pulls
    inc [hl]
.pulls
    inc hl
    dec b
    jr nz, .trickle
    pop bc
    ld a, c
    ld hl, TurnFTab
    ld de, wTurnTab
.scale                                      ; 64 bytes at de = those at hl x a / 4
    ld c, a
    ld b, 64
.entry
    push bc
    push hl
    push de
    ld e, [hl]
    ld a, c
    call MulU8
    srl h
    rr l
    srl h
    rr l
    ld a, l
    pop de
    ld [de], a
    inc de
    pop hl
    inc hl
    pop bc
    dec b
    jr nz, .entry
    ret

IF DEF(DMG)
; The frame between two pictures.  The picture on the screen was drawn for (wARender,
; wThetaRender); one step on, the car is dA across and dT round from that.  A turn of dT
; swings the ground about the car's line, 5.76 px a step at the horizon, and dA slides it
; in proportion to depth, 7/512 px a line a unit (both fitted to the renderer: tools/ref.py):
;     line d moves by  g (d - 80) - cA d,  g = 0.072 dT, cA = dA 7/512  (px, + = right)
; Made into a table for the vertical blank's interrupt (VBlankISR), which adds it to the
; scroll of every line of the picture on the screen and to the sprites on the road.
DEF MID_LOAD_LINK EQU 124                   ; ... with the link cable in
IF !DEF(MID_LOAD)
DEF MID_LOAD EQU 132                        ; of 154 half lines
ENDC
MidNote:
    xor a
    ldh [hMid], a
IF DEF(PROF)                                ; (for the test harness: the state it is made for)
    ld hl, wS
    ld de, wMidState
    ld b, 3
.note
    ld a, [hl+]
    ld [de], a
    inc de
    dec b
    jr nz, .note
    ld a, [wA]
    ld [de], a
    inc de
    ld a, [wA + 1]
    ld [de], a
    inc de
    ld a, [wTheta + 1]
    ld [de], a
    inc de
    ld a, [wTheta + 2]
    ld [de], a
ENDC
    ld a, [wThetaRender]
    ld e, a
    ld a, [wThetaRender + 1]
    ld d, a
    ld a, [wTheta + 1]
    sub e
    ld e, a
    ld a, [wTheta + 2]
    sbc d
    ld d, a                                 ; de = dT, 8.8 steps
    add 2                                   ; (two steps or more: a knock, not a turn)
    cp 4
    ret nc
    ld h, d
    ld l, e
    add hl, hl
    add hl, hl
    ld b, h
    ld c, l
    add hl, hl
    add hl, hl
    add hl, hl
    add hl, bc
    add hl, de                              ; x 37
    ld a, h
    sra a
    ldh [hMidG], a                          ; g = dT 37/512, 1/256 px a line
    ld h, d
    ld l, e
    add hl, hl
    add hl, de
    add hl, hl
    add hl, hl
    add hl, hl
    ld a, l
    sub e
    ld l, a
    ld a, h
    sbc d
    ld h, a                                 ; x 23
    sra h
    rr l
    sra h
    rr l
    push hl                                 ; 80 g = dT 5.75, px 8.8
    ld a, [wARender]
    ld e, a
    ld a, [wARender + 1]
    ld d, a
    ld a, [wA]
    sub e
    ld e, a
    ld a, [wA + 1]
    sbc d
    ld d, a                                 ; de = dA, 8.8 units
    add 4                                   ; (four units or more: put back by the rail)
    cp 8
    jp nc, .none
    ld h, d
    ld l, e
    add hl, hl
    add hl, hl
    add hl, hl
    ld a, l
    sub e
    ld a, h
    sbc d                                   ; x 7, its high byte
    sra a
    ld b, a                                 ; cA = dA 7/512
    ldh a, [hMidG]
    sub b
    ld c, a
    add a
    sbc a
    ld b, a                                 ; bc = a line's share, 1/256 px
    ld h, b
    ld l, c
    add hl, hl
    add hl, hl
    add hl, hl                              ; at the first ground line, D_TOP = 8 ...
    ASSERT D_TOP == 8
    pop de
    ld a, l
    sub e
    ld l, a
    ld a, h
    sbc d
    ld h, a                                 ; ... less the turn's swing there
    ld de, 128                              ; (to the nearest pixel)
    add hl, de
    ld a, [wSky + 1]
    ldh [hSkyMid], a
    ld a, b
    or c
    or h
    ld a, 1
    jp z, .set                              ; (nothing but the sky's scroll)
    ld e, MID_LOAD                          ; (nor when the last picture had no time to spare:
    ld a, [wLinked]                         ; this one must not be late for it; the cable's
    or a                                    ; work wants more room)
    jr z, .room
    ld e, MID_LOAD_LINK
.room
    ldh a, [hLoadPic]
    cp e
    ld a, 1
    jp nc, .set
    ld a, c
    ldh [hMidAcc], a
    ld a, b
    ldh [hMidAcc + 1], a
    ld a, l
    ldh [hMidAcc + 2], a
    ld a, h
    ldh [hMidAcc + 3], a
    add hl, bc                              ; for the sprites, a table by four lines (each
    add hl, bc                              ; entry its middle line's)
    sla c
    rl b
    sla c
    rl b
    ld de, wMidDx
    REPT (D_END - D_TOP) / 4
        ld a, h
        ld [de], a
        inc e
        add hl, bc
    ENDR
    ld a, 2
.set
    ldh [hMid], a
    ret
.none
    pop hl
    ret
ENDC
