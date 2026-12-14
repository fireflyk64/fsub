; The car and its handling (fsub2/src/drive.asm, and Drive in fsub2/src/main.asm), as the
; original Game Boy's build has them (the IF DEF(DMG) sides), number for number:
; tools/check_drive.py runs every step of a Game Boy race through this and compares.
;   wStage   the wheel's lock (8.8, signed): eases to its limit while a direction is held,
;            ever faster; fades when let go
;   wTurn    what the lock turns the car a step: lock x F-Zero's factor at this speed x the car's
;   wTheta   where the car points, against the road
;   wMom     where it is going, against the road: follows where it points at the car's grip
;   wSpeed   F-Zero's throttle curve times the car's; the brakes; a boost
; The rail glances the car off (a quarter of the angle it came in at, the other way), costs
; speed by that angle, and takes the wheel for a moment.  Braking on the straight before a
; bend charges a boost that goes off when the throttle comes back.
;
; Not here: MidNote (the Game Boy's frame between two pictures: its screen's business), the
; link cable, the DEMO build.
;
; Drive, InitCar and LoadCar are called with the game's banks in (MapGame), from the main
; program only (they use the MMC5's multiplier), and never disable interrupts.

TURN_LIMIT       = 3584
TURN_LIMIT_SKID  = 4096
TURN_ACC0        = 768      ; (the original Game Boy's: a press is seen a frame or two later
TURN_ACC_STEP    = 96       ; there, so the wheel goes over in four steps, not six)
TURN_ACC_MAX     = $2000
TURN_FADE        = 1024
FACING_MAX       = 48
CHARGE_FROM      = 4
CHARGE_MIN       = 8
CHARGE_MAX       = 30
GRIP_LOOSE       = 160
GRIP_AIR         = 8        ; (hands off the wheel; on it, AirPath)
AIR_LEAD         = 1        ; steps the wheel turns the nose past the path in the air
GRIP_DIRT        = 32
GRIP_ICE         = 56       ; on ice the car goes on the way it was going and comes round
GRIP_ICE_SLOW    = 120      ; slowly; less so under this speed: brake for an icy bend
ICE_SLOW_BELOW   = 6
GRIP_SLOW        = 640
GRIP_TOLERANCE   = 30
GRIP_SLOW_BELOW  = 1279
COAST            = 4
OVER_SPEED       = 16
WALL_DRAG        = 15
WALL_SLOW_ABOVE  = 930
WALL_NO_CONTROL  = 5
WALL_HARD        = 4
WALL_HURT_EVERY  = 30
AIR_TOP          = 2092
BOOST_MAX        = $0B
BRAKE_FLOOR      = 2
RAIL_EASE        = $0200    ; steps a frame the car comes round off the rail
NUM_CARS         = 4
LAND_OUT         = 10       ; landing this far past the rail (wA's units) is off the road
RAIL_AT          = 42       ; the rail, from the centre line (wA's units: 68 world)
THETA_MAX        = 26       ; steps: the cone the car's heading is kept in, 48.75 degrees
RAIL_X2          = RAIL_AT * RAIL_AT * 256 / 9629      ; X^2 / 2R = |curve3| x this / 256

.segment "ZEROPAGE"                         ; (19 bytes)
wS:      .res 3             ; the car: along the lap, 16.8 (units; a lap is 16384)
wA:      .res 2             ; ... across the road, 8.8 signed (104/64 of a unit)
wTheta:  .res 3             ; ... its heading against the road, 8.16 signed (192 steps a turn)
dL:      .res 1             ; Drive's own registers (the Game Boy's hl, de, bc)
dH:      .res 1
dE:      .res 1
dD:      .res 1
dC:      .res 1
dB:      .res 1
dKeys:   .res 1             ; the keys as driven (wDKeys)
dSign:   .res 1             ; a sign, a side (bit 7: left)
dT0:     .res 1
dT1:     .res 1
dT2:     .res 1

.segment "WBSS"
wSpeed:    .res 2           ; units a frame, 8.8
wTurn:     .res 2           ; steps a frame, 8.8, signed
wSky:      .res 2           ; skyline scroll, the Game Boy's pixels 8.8 (5.64 a step of heading)
wU:        .res 2
wDs:       .res 2
wThetaIdx: .res 1
wThetaOld: .res 2
wBend:     .res 2
wCurve:    .res 1
wTurnTab:  .res 64          ; the car's turning by speed in quarters
wAccelTab: .res 64          ; ... and its throttle
wStage:    .res 2           ; the wheel's lock (8.8)
wStageAcc: .res 2
wMom:      .res 2           ; where the car goes, against the road (steps, 8.8)
wFwd:      .res 2
wDKeys:    .res 1           ; the keys as driven (none for a moment off the rail)
wNoControl: .res 1
wWall:     .res 1
wWallTick: .res 1
wRailEase: .res 1
wCharge:   .res 1
wBoost:    .res 1
wSlipIdx:  .res 1
wSlipU:    .res 1
wTop:      .res 1
wGrip:     .res 2
wArmour:   .res 1
hU8:       .res 1
hRailA:    .res 1
hRailD:    .res 1
hRailC:    .res 1
hRailAC:   .res 2

; --- owned by another module: move at the merge ---------------------------------------------
; (declared here so that this file assembles on its own.  Drive reads them all; the ones it
; writes too are marked.)
wState:    .res 1           ; hud: STATE_* (0 racing, 1 the countdown, 2 past the flag, 3 out)
wBoosts:   .res 1           ; hud: boosts in hand (written: Up spends one)
wHealth:   .res 1           ; objects: the energy (written: 0 on landing off the road; Damage)
wDirt:     .res 1           ; objects: frames of dirt drag left
wIce:      .res 1           ; main (IceStep): the road is ice under the car
wAir:      .res 1           ; objects: off a jump pad, in the air
wLanded:   .res 1           ; objects: the car came down this frame (written: cleared)
wBoom:     .res 1           ; hud: frames since the car blew up (0: it has not)
tSfxN:     .res 1           ; (the stubs below note what they were asked: tools/check_drive.py)
tSfxLog:   .res 4
tDamage:   .res 1
; (in main.s already: hKeys, hNewKeys, hDriven, wCar, wMode, wCurve3, wWind)

STATE_DONE  = 2             ; hud
BOOST_TIME  = 80            ; objects: frames a boost lasts
RAIL_COST   = 3             ; rivals: energy the rail costs
SFX_SKID    = 0             ; sound
SFX_BOOST   = 4
SFX_ROCK    = 12

.segment "GAME"

; A = which effect (SFX_*): the sound module's Sfx.  It may use A, X, Y, not Drive's zero page.
.proc Sfx
    ldx tSfxN
    cpx #4
    bcs :+
    sta tSfxLog, x
:   inc tSfxN
    rts
.endproc

; A = energy lost (the rail): the objects module's Damage (none in PRACTICE; the car's
; wArmour; wHealth).  It may use A, X, Y and the multiplier, not Drive's zero page.
.proc Damage
    clc
    adc tDamage
    sta tDamage
    rts
.endproc
; --- end of the other modules' -------------------------------------------------------------

.include "drive_tabs.inc"

.macro DNEG16 lo, hi
    sec
    lda #0
    sbc lo
    sta lo
    lda #0
    sbc hi
    sta hi
.endmacro

; the multiplier's product / 16 -> lo, hi
.macro PROD16TH lo, hi
    lda MMC5_MULB
    sta hi
    lda MMC5_MULA
    .repeat 4
        lsr hi
        ror a
    .endrepeat
    sta lo
.endmacro

; A = v: a speed's high byte under 16 and its low byte -> A = the speed to a sixteenth
.macro NIBBLES hi, lo
    lda hi
    asl a
    asl a
    asl a
    asl a
    sta dT0
    lda lo
    lsr a
    lsr a
    lsr a
    lsr a
    ora dT0
.endmacro

; ---------------------------------------------------------------------------------------
; A race's start: the car at rest on the line, its numbers loaded.  (The Game Boy clears all
; its memory there and calls LoadCar.)
; ---------------------------------------------------------------------------------------
.proc InitCar
    lda #0
    ldx #wArmour + 1 - wSpeed - 1           ; (the tables too: LoadCar fills them)
:   sta wSpeed, x
    dex
    cpx #$FF
    bne :-
    ldx #hRailAC + 2 - hU8 - 1
:   sta hU8, x
    dex
    bpl :-
    ldx #7
:   sta wS, x                               ; wS, wA, wTheta
    dex
    bpl :-
    ; (falls through)
.endproc

; The car chosen (wCar): its numbers, and F-Zero's tables by speed times its own.
.proc LoadCar
    lda wCar
    asl a
    adc wCar
    asl a
    tax
    lda CarStats, x
    sta wTop
    lda CarStats + 1, x
    sta dT1                                 ; acceleration
    lda CarStats + 2, x
    sta dT2                                 ; turning
    lda CarStats + 3, x
    sta wGrip
    lda CarStats + 4, x
    sta wGrip + 1
    lda CarStats + 5, x
    sta wArmour
    ldy #63                                 ; the two tables: F-Zero's x the car's / 4
@entry:
    lda AccelTab, y
    sta MMC5_MULA
    lda dT1
    sta MMC5_MULB
    lda MMC5_MULB
    lsr a
    sta dT0
    lda MMC5_MULA
    ror a
    lsr dT0
    ror a
    sta wAccelTab, y
    lda TurnFTab, y
    sta MMC5_MULA
    lda dT2
    sta MMC5_MULB
    lda MMC5_MULB
    lsr a
    sta dT0
    lda MMC5_MULA
    ror a
    lsr dT0
    ror a
    sta wTurnTab, y
    dey
    bpl @entry
    ; (the throttle never rounds away to nothing short of the car's top less a half: so the
    ; ARROW tops out at 7.5 as F-Zero's table has it, and the COMET, a unit faster, at 8.5)
    lda wTop
    asl a
    asl a
    sec
    sbc #2
    tay
    ldx #0
@trickle:
    lda wAccelTab, x
    bne :+
    inc wAccelTab, x
:   inx
    dey
    bne @trickle
    rts
.endproc

;   top speed, acceleration (quarters of the Blue Falcon's), turning (eighths), grip (8.8 steps
;   a frame), how hard a hit is taken (quarters)
CarStats:
    .byte 8, 4, 8                           ; ARROW (the Blue Falcon: the game is tuned with it)
    .word $0180
    .byte 4
    .byte 8, 6, 10                          ; HORNET: quick off the mark, nimble, grippy, fragile
    .word $01C0
    .byte 5
    .byte 8, 4, 7                           ; BISON: heavy to turn, but tough
    .word $0160
    .byte 2
    .byte 9, 3, 8                           ; COMET: the fastest, slow to get there, and it slides
    .word $0100
    .byte 4

; ---------------------------------------------------------------------------------------
; dL/dH toward dE/dD by at most dC/dB (> 0).  Keeps dE/dD, dC/dB; uses dT0, dT1.
; ---------------------------------------------------------------------------------------
.proc Approach
    sec
    lda dE
    sbc dL
    sta dT0
    lda dD
    sbc dH
    sta dT1                                 ; how far to go
    bmi @down
    lda dC
    cmp dT0
    lda dB
    sbc dT1
    bcs @there
    clc
    lda dL
    adc dC
    sta dL
    lda dH
    adc dB
    sta dH
    rts
@down:
    clc
    lda dT0
    adc dC
    lda dT1
    adc dB
    bcs @there
    sec
    lda dL
    sbc dC
    sta dL
    lda dH
    sbc dB
    sta dH
    rts
@there:
    lda dE
    sta dL
    lda dD
    sta dH
    rts
.endproc

; -> A, X = the speed in quarters, 0..63.  Uses dT0.
.proc SpeedQ
    lda wSpeed + 1
    cmp #16
    bcs @most
    asl a
    asl a
    sta dT0
    lda wSpeed
    rol a
    rol a
    rol a
    and #3
    ora dT0
    tax
    rts
@most:
    lda #63
    tax
    rts
.endproc

; In the air the wheel brings the car's path round itself, a little, to the side it is held to
; ("steer ever slightly in air to correct an overcorrection"), wherever the nose is.
; dSign = the lock in whole steps, signed -> A = what it turns the path a frame (1/256 steps):
; 3/2 of the lock, so 21/256 of a step with the wheel right over.  Uses dT0.
.proc AirPath
    lda dSign
    bpl :+
    eor #$FF
    clc
    adc #1
:   sta dT0
    lsr a
    clc
    adc dT0
    rts
.endproc

; dL/dH into the cone: THETA_MAX steps either way.
.proc Cone
    lda dH
    bmi @neg
    cmp #THETA_MAX
    bcc @ok
    lda #THETA_MAX
    bne @set                                 ; (always)
@neg:
    cmp #<-THETA_MAX
    bcs @ok
    lda #<-THETA_MAX
@set:
    sta dH
    lda #0
    sta dL
@ok:
    rts
.endproc

; ---------------------------------------------------------------------------------------
; The wheel and the speed: sets wTurn and wSpeed for this step.
; ---------------------------------------------------------------------------------------
.proc Handle
    lda wWallTick                           ; (the rail's hurt runs down whatever happens)
    beq :+
    dec wWallTick
:   lda hKeys
    lsr a                                   ; A brakes, as Down does
    lda hKeys
    bcc :+
    ora #PADF_DOWN
:   ldx wAir                                ; in the air there are no brakes, and Down is the
    beq :+                                  ; nose (UpdateObjects)
    and #<~PADF_DOWN
:   ldx wNoControl                          ; nobody drives for a moment after the rail
    beq :+
    dec wNoControl
    lda #0
:   ldx wState                              ; and nobody on the grid, past the flag, or out
    beq :+
    lda #0
:   sta wDKeys
    sta dKeys

    ; --- the wheel's lock
    ldx wStage
    stx dL
    ldx wStage + 1
    stx dH
    and #PADF_LEFT | PADF_RIGHT
    beq @letGo
    .assert <TURN_LIMIT = 0 && <TURN_LIMIT_SKID = 0, error
    ldx #>TURN_LIMIT
    bit dKeys                               ; braking too, at speed: a skid turn
    bpl @limit
    lda wSpeed + 1
    cmp #3
    bcc @limit
    ldx #>TURN_LIMIT_SKID
@limit:
    lda #0
    sta dE
    lda dKeys
    and #PADF_LEFT
    beq :+
    txa
    eor #$FF
    tax
    inx
:   stx dD
    txa                                     ; (turned the other way: straight at once, then this way)
    eor dH
    bpl @sameWay
    lda #0
    sta dL
    sta dH
@sameWay:
    lda wStageAcc
    sta dC
    lda wStageAcc + 1
    sta dB
    jsr Approach
    lda dB
    cmp #>TURN_ACC_MAX
    bcs @staged
    clc
    lda dC
    adc #<TURN_ACC_STEP
    sta wStageAcc
    lda dB
    adc #>TURN_ACC_STEP
    sta wStageAcc + 1
    jmp @staged
@letGo:
    lda dL
    ora dH
    beq @rest
    lda #0
    sta dE
    sta dD
    lda #<TURN_FADE
    sta dC
    lda #>TURN_FADE
    sta dB
    jsr Approach
@rest:
    lda #<TURN_ACC0
    sta wStageAcc
    lda #>TURN_ACC0
    sta wStageAcc + 1
@staged:
    lda dL
    sta wStage
    lda dH
    sta wStage + 1

    ; --- what it turns the car: |lock| x the car's turning at this speed / 4 (1/256 steps)
    sta dSign
    bpl :+
    DNEG16 dL, dH
:   lda dH
    bne @turning
    sta dL
    jmp @turned
@turning:
    sta MMC5_MULA
    jsr SpeedQ
    lda wTurnTab, x
    sta MMC5_MULB
    lda MMC5_MULB
    lsr a
    sta dH
    lda MMC5_MULA
    ror a
    lsr dH
    ror a
    sta dL
    lda wDirt                               ; on dirt: half
    beq :+
    lsr dH
    ror dL
:   lda wAir                                ; in the air: half (a tap carried the car off
    beq @grounded                           ; the road before it came down)
    lsr dH
    ror dL
    ; ... and once the nose is AIR_LEAD past the way the car is going, only as fast as the
    ; wheel brings that round (AirPath): the car does not swing broadside up there
    sec
    lda wTheta + 1
    sbc wMom
    sta dT0
    lda wTheta + 2
    sbc wMom + 1
    sta dT1
    bit dSign
    bpl :+
    DNEG16 dT0, dT1                          ; how far past, to the side the wheel is over
:   lda dT1
    bmi @grounded
    cmp #AIR_LEAD
    bcc @grounded
    jsr AirPath
    sta dL
    lda #0
    sta dH
@grounded:
    bit dSign
    bpl @turned
    DNEG16 dL, dH
@turned:
    ; off the rail the car comes round to the way it is now going, quickly but not at once
    lda wRailEase
    beq @turnSet
    lda wTheta + 1
    sta dL
    lda wTheta + 2
    sta dH
    lda wMom
    sta dE
    lda wMom + 1
    sta dD
    lda #<RAIL_EASE
    sta dC
    lda #>RAIL_EASE
    sta dB
    jsr Approach
    sec
    lda dL
    sbc wTheta + 1
    sta dL
    lda dH
    sbc wTheta + 2
    sta dH                                  ; this step's turn toward it
    ora dL
    bne @turnSet
    sta wRailEase                           ; (there)
@turnSet:
    lda dL
    sta wTurn
    lda dH
    sta wTurn + 1

    ; --- the speed
    lda wSpeed
    sta dL
    lda wSpeed + 1
    sta dH
    ; a bend braked for: back on the throttle, its charge goes off as a boost
    ldx wCharge
    beq @uncharged
    bit dKeys
    bmi @uncharged                          ; (still braking: still charging)
    lda dKeys
    and #PADF_B
    beq @uncharged                          ; (coasting: held)
    cpx #CHARGE_MIN
    bcc @spent
    txa                                     ; (a frame of boost for every 2 charged)
    lsr a
    cmp wBoost
    bcc @spent
    beq @spent
    sta wBoost
    lda #SFX_BOOST
    jsr Sfx
@spent:
    lda #0
    sta wCharge
@uncharged:
    lda hNewKeys                            ; Up fires a boost, if there is one in hand
    and #PADF_UP
    beq @noFire
    lda wState
    ora wAir
    bne @noFire
    lda wBoosts
    beq @noFire
    dec wBoosts
    lda #BOOST_TIME
    sta wBoost
    lda #SFX_BOOST
    jsr Sfx
@noFire:
    lda wBoost
    beq @noBoost
    bit dKeys                               ; braking cuts a boost short
    bmi @cutBoost
    dec wBoost
    clc
    lda dL
    adc #$40
    sta dL
    bcc :+
    inc dH
:   lda dH
    cmp #BOOST_MAX
    bcc :+
    lda #0
    sta dL
    lda #BOOST_MAX
    sta dH
:   jmp @speedSet
@cutBoost:
    lda #0
    sta wBoost
@noBoost:
    ldx wTop                                ; the top: the car's (a little less in the air)
    ldy #0
    lda wAir
    beq @topSet
    cpx #>AIR_TOP
    bcc @topSet
    ldx #>AIR_TOP
    ldy #<AIR_TOP
@topSet:
    stx dD
    sty dE
    lda dH                                  ; over it (after a boost): bleed back down
    cmp dD
    bcc @underLimit
    bne @overLimit
    lda dE
    cmp dL
    bcs @underLimit
@overLimit:
    sec
    lda dL
    sbc #OVER_SPEED
    sta dL
    bcs :+
    dec dH
:   bit dKeys
    bpl :+
    jmp @braking
:
    jmp @speedSet
@underLimit:
    lda wWall                               ; at the rail, or just off it: no acceleration,
    bne @walled                             ; and it slows the car
    lda wNoControl
    beq @offWall
@walled:
    lda dH
    cmp #>WALL_SLOW_ABOVE
    bcc :+
    sec
    lda dL
    sbc #WALL_DRAG
    sta dL
    bcs :+
    dec dH
:   jmp @speedSet
@offWall:
    lda dKeys
    and #PADF_B
    beq @coast
    jsr SpeedQ
    clc
    lda dL
    adc wAccelTab, x
    sta dL
    bcc :+
    inc dH
:   lda dH                                  ; not past the top
    cmp dD
    bcc @throttled
    bne @atTop
    lda dE
    cmp dL
    bcs @throttled
@atTop:
    lda dD
    sta dH
    lda dE
    sta dL
@throttled:
    bit dKeys                               ; throttle and brake together: the brake wins
    bmi @braking
    jmp @speedSet
@coast:
    lda wAir                                ; in the air: no drag, no brakes
    bne @toSet
    bit dKeys
    bmi @braking
    ldx #COAST
    lda wState                              ; (past the flag, or out: the car rolls to a stop)
    cmp #STATE_DONE
    bcc :+
    ldx #$20
:   stx dT0
    sec
    lda dL
    sbc dT0
    sta dL
    lda dH
    sbc #0
    sta dH
    bcs @toSet
    lda #0
    sta dL
    sta dH
@toSet:
    jmp @speedSet
@braking:
    ; on the straight with a bend within a chunk and a half: the brakes charge a boost (a
    ; hairpin twice as fast)
    lda wCurve
    ora wAir
    bne @uncharging
    lda dH
    cmp #CHARGE_FROM
    bcc @uncharging
    ldx wS + 2
    inx
    txa
    and #63
    tax
    lda wCurve3, x
    bne @aheadBend
    lda wS + 1                              ; (the one after: from half way along this one)
    bpl @uncharging
    inx
    txa
    and #63
    tax
    lda wCurve3, x
    beq @uncharging
@aheadBend:
    bpl :+
    eor #$FF
    clc
    adc #1
:   cmp #48                                 ; (three times a level of 16: a hairpin)
    lda wCharge
    adc #1                                  ; (and the carry: 2)
    cmp #CHARGE_MAX + 1
    bcc :+
    lda #CHARGE_MAX
:   sta wCharge
@uncharging:
    lda dH
    cmp #BRAKE_FLOOR
    bcc @speedSet
    jsr SpeedQ
    lda BrakeTab, x
    tay
    lda dKeys                               ; steering too: a skid turn brakes half as hard
    and #PADF_LEFT | PADF_RIGHT
    beq :+
    tya
    lsr a
    tay
:   sty dT0
    sec
    lda dL
    sbc dT0
    sta dL
    bcs :+
    dec dH
:   lda dH
    cmp #BRAKE_FLOOR
    bcs @speedSet
    lda #0
    sta dL
    lda #BRAKE_FLOOR
    sta dH
@speedSet:
    lda dL
    sta wSpeed
    lda dH
    sta wSpeed + 1
    ; --- the crosswind of this chunk blows the car across (once it is moving), gusting: half
    ; as much again for a second, every other second, and you can hear it
    beq @done
    ldx wS + 2
    lda wWind, x
    beq @done
    sta dL
    ldx #0
    cmp #$80
    bcc :+
    dex
:   stx dH
    asl dL
    rol dH
    lda dL
    sta dE
    lda dH
    sta dD
    asl dL
    rol dH
    asl dL
    rol dH
    clc
    lda dL
    adc dE
    sta dL
    lda dH
    adc dD
    sta dH                                  ; x 10: 1/16 px a frame in wA's 8.8
    lda hDriven
    and #$40
    beq @steady
    lda dH
    cmp #$80
    ror a
    sta dD
    lda dL
    ror a
    clc
    adc dL
    sta dL
    lda dD
    adc dH
    sta dH
    lda hDriven
    and #15
    bne @steady
    lda #SFX_SKID
    jsr Sfx
@steady:
    clc
    lda wA
    adc dL
    sta wA
    lda wA + 1
    adc dH
    sta wA + 1
@done:
    rts
.endproc

; ---------------------------------------------------------------------------------------
; Where the car goes against where it points.  -> dL/dH = its speed along where it points
; (8.8); what is left slides it across (wA) directly.
; ---------------------------------------------------------------------------------------
.proc Slip
    sec
    lda wMom
    sbc wTheta + 1
    sta dL
    lda wMom + 1
    sbc wTheta + 2
    sta dH
    ora dL
    bne @slipping
    lda wSpeed
    sta dL
    lda wSpeed + 1
    sta dH
    rts
@slipping:
    lda dH                                  ; (the tables go 31 steps either way)
    clc
    adc #31
    cmp #62
    bcc @inRange
    lda #0
    sta dL
    lda #30
    bit dH
    bpl :+
    lda #<-30
:   sta dH
@inRange:
    lda dH
    clc
    adc #32
    asl a
    asl a
    sta dT0
    lda dL
    rol a
    rol a
    rol a
    and #3
    ora dT0                                 ; quarter steps + 128
    sta wSlipIdx
    tax
    lda wSpeed + 1                          ; (the speed to a sixteenth: 8 x 8 multiplies)
    lsr a
    lsr a
    lsr a
    lsr a
    sta dT1
    NIBBLES wSpeed + 1, wSpeed
    ora dT1
    sta wSlipU
    sta MMC5_MULA
    lda DrvSinA, x
    sta MMC5_MULB
    PROD16TH dE, dD                         ; across
    lda DrvCos, x
    sta MMC5_MULB
    PROD16TH dL, dH                         ; along
    txa
    bmi @right
    sec
    lda wA
    sbc dE
    sta wA
    lda wA + 1
    sbc dD
    sta wA + 1
    rts
@right:
    clc
    lda wA
    adc dE
    sta wA
    lda wA + 1
    adc dD
    sta wA + 1
    rts
.endproc

; ---------------------------------------------------------------------------------------
; After the heading's change: the road turned under where the car goes as well (wBend), and
; where it goes follows where it points, at the car's grip.
; ---------------------------------------------------------------------------------------
.proc Grip
    clc
    lda wMom
    adc wBend
    sta dL
    lda wMom + 1
    adc wBend + 1
    sta dH
    jsr Cone
    lda wRailEase                           ; (off the rail: the car is coming round to it)
    beq :+
    jmp @store
:
    lda wAir                                ; in the air with the wheel over: that way, a little
    beq @follow
    lda wStage + 1
    beq @follow
    sta dSign
    jsr AirPath
    bit dSign
    bmi @airLeft
    clc
    adc dL
    sta dL
    bcc @airSet
    inc dH
@airSet:
    jmp @store
@airLeft:
    sta dT0
    sec
    lda dL
    sbc dT0
    sta dL
    bcs @airSet
    dec dH
    jmp @store
@follow:
    lda wTheta + 1
    sta dE
    lda wTheta + 2
    sta dD
    cmp dH
    bne @slipping
    lda dE
    cmp dL
    beq @store
@slipping:
    lda wAir                                ; in the air, hands off, the car goes on much as it
    beq @onGround                           ; left the ground: its path comes round to its nose
    lda #GRIP_AIR                           ; only slowly
    ldx #0
    beq @grip                                 ; (always)
@onGround:
    lda wIce
    beq @noIce
    lda wWall                               ; (on the rail the ice is nothing: the rail has the car)
    bne @noIce
    ldx #0
    lda wSpeed + 1
    cmp #ICE_SLOW_BELOW
    lda #GRIP_ICE
    bcs @grip
    lda #GRIP_ICE_SLOW
    bne @grip                                 ; (always)
@noIce:
    sec
    lda dH
    sbc dD
    bpl :+
    eor #$FF
    clc
    adc #1
:   cmp #GRIP_TOLERANCE
    bcs @sliding
    lda wGrip
    ldx wGrip + 1
    jmp @grip
@sliding:
    ldx #0
    lda wDirt
    beq :+
    lda #GRIP_DIRT
    bne @grip                                 ; (always)
:   lda wSpeed + 1
    cmp #>GRIP_SLOW_BELOW
    lda #GRIP_LOOSE
    bcs @grip
    lda #<GRIP_SLOW
    ldx #>GRIP_SLOW
@grip:
    sta dC
    stx dB
    jsr Approach
@store:
    lda dL
    sta wMom
    lda dH
    sta wMom + 1
    rts
.endproc

; ---------------------------------------------------------------------------------------
; One step of the car.
; ---------------------------------------------------------------------------------------
.proc Drive
.ifdef NODRIVE                              ; (to measure what a step costs: check_drive.py)
    rts
.endif
    jsr Handle                              ; the wheel and the speed
    jsr Slip                                ; the speed along where the car points
    lda dL
    sta wFwd
    lda dH
    sta wFwd + 1

    ; --- u = speed + turn * a: turning the car swings its across-axis along the road
    lda wTurn                               ; (one 8 x 8 multiply: |turn| / 4 is under 256)
    sta dL
    lda wTurn + 1
    sta dH
    bpl :+
    DNEG16 dL, dH
:   lsr dH
    ror dL
    lsr dH
    ror dL
    lda wA + 1
    bpl :+
    eor #$FF
    clc
    adc #1
:   sta MMC5_MULA
    lda dL
    sta MMC5_MULB
    lda MMC5_MULB                           ; turn * |a| >> 8 (a byte)
    asl a
    asl a
    sta dT0
    lda MMC5_MULA
    rol a
    rol a
    rol a
    and #3
    ora dT0
    ; * 13.5  (pi/96 steps -> radians, 104/64 units, 8.8): 13 times, and the half rounded
    ; down (to the left, the whole of it negative)
    tay
    sta MMC5_MULA
    lda #13
    sta MMC5_MULB
    lda wA + 1
    eor wTurn + 1
    bmi @uNeg
    tya
    lsr a
    clc
    adc MMC5_MULA
    sta dL
    lda MMC5_MULB
    adc #0
    sta dH
    clc
    lda wFwd
    adc dL
    sta wU
    lda wFwd + 1
    adc dH
    sta wU + 1
    jmp @uSet
@uNeg:
    tya
    lsr a
    adc #0
    clc
    adc MMC5_MULA
    sta dL
    lda MMC5_MULB
    adc #0
    sta dH
    sec
    lda wFwd
    sbc dL
    sta wU
    lda wFwd + 1
    sbc dH
    sta wU + 1
@uSet:

    ; --- heading index in quarter steps
    lda wTheta + 2
    clc
    adc #27
    asl a
    asl a
    sta dT0
    lda wTheta + 1
    rol a
    rol a
    rol a
    and #3
    ora dT0
    sta wThetaIdx
    tax

    ; --- ds = u / cos(theta)  (u to a sixteenth of a unit: one 8 x 8 multiply each for
    ;     this, the sideways step and the bend's turn)
    lda wU + 1
    cmp #16
    bcc :+                                  ; (going backwards a hair, at a standstill: none)
    lda #0
    beq @u8                                 ; (always)
:   NIBBLES wU + 1, wU
@u8:
    sta hU8
    sta MMC5_MULA
    lda SecTab, x
    sta MMC5_MULB
    PROD16TH dL, dH
    clc
    lda wU
    adc dL
    sta wDs
    sta dL
    lda wU + 1
    adc dH
    sta wDs + 1
    ; wS += ds (24 bit, wraps at the lap)
    tay
    clc
    lda wS
    adc dL
    sta wS
    tya
    adc wS + 1
    sta wS + 1
    tya
    bmi :+
    lda #0
    beq :++                                 ; (always)
:   lda #$FF
:   adc wS + 2
    and #$3F
    sta wS + 2

    ; --- da = u * tan(theta)
    lda TanTab, x
    sta MMC5_MULB
    PROD16TH dL, dH
    lda wTheta + 2
    bmi @daLeft
    clc
    lda wA
    adc dL
    sta wA
    lda wA + 1
    adc dH
    sta wA + 1
    jmp @daDone
@daLeft:
    sec
    lda wA
    sbc dL
    sta wA
    lda wA + 1
    sbc dH
    sta wA + 1
@daDone:

    ; --- the bend turns the road under the car: theta -= 3 * level * ds / 256
    lda wTheta + 1
    sta wThetaOld
    lda wTheta + 2
    sta wThetaOld + 1
    ldx wS + 2                              ; chunk = s >> 8
    lda wCurve3, x
    sta wCurve
    bne @bend
    sta wBend                               ; (straight: none)
    sta wBend + 1
    sta dB
    lda wTheta + 1
    sta dL
    lda wTheta + 2
    sta dH
    jmp @steer
@bend:
    bpl :+
    eor #$FF
    clc
    adc #1
:   sta MMC5_MULB
    lda wDs + 1
    cmp #16
    bcc :+
    lda #0
    beq @ds8                                 ; (always)
:   NIBBLES wDs + 1, wDs
@ds8:
    sta MMC5_MULA                           ; ds * 16 * |3 level|: times 16 is 8.16 steps
    lda MMC5_MULB
    tay
    lsr a
    lsr a
    lsr a
    lsr a
    sta dB
    tya
    asl a
    asl a
    asl a
    asl a
    sta dH
    lda MMC5_MULA
    tay
    lsr a
    lsr a
    lsr a
    lsr a
    ora dH
    sta dH
    tya
    asl a
    asl a
    asl a
    asl a
    sta dL                                  ; dB:dH:dL
    lda wCurve
    bmi @curveAdd
    sec                                     ; right bend: negate the product, then add
    lda #0
    sbc dL
    sta dL
    lda #0
    sbc dH
    sta dH
    lda #0
    sbc dB
    sta dB
@curveAdd:                                  ; the change of theta from the bend
    lda dH
    sta wBend
    lda dB
    sta wBend + 1
    clc
    lda wTheta
    adc dL
    sta wTheta
    lda wTheta + 1
    adc dH
    sta dL
    lda wTheta + 2
    adc dB
    sta dH
@steer:
    clc                                     ; + steering
    lda dL
    adc wTurn
    sta dL
    lda dH
    adc wTurn + 1
    sta dH
    jsr Cone
    lda dL
    sta wTheta + 1
    lda dH
    sta wTheta + 2
    jsr Grip                                ; where the car goes follows where it points

    ; --- the sky follows the car's true heading: (theta change) - (the bend's part)
    sec
    lda wTheta + 1
    sbc wThetaOld
    tax
    lda wTheta + 2
    sbc wThetaOld + 1
    tay
    sec
    txa
    sbc wBend
    sta dE
    tya
    sbc wBend + 1
    sta dD                                  ; the heading's change, steps 8.8
    ora dE
    beq @skyDone
    ; * 5.64 px a step (the Game Boy's pixels)
    lda dE
    asl a
    sta dL
    lda dD
    rol a
    sta dH
    asl dL
    rol dH
    clc
    lda dL
    adc dE
    sta dL
    lda dH
    adc dD
    sta dH                                  ; 5x
    ldx #1                                  ; + x/2
    jsr @part
    ldx #2                                  ; + x/8
    jsr @part
    ldx #3                                  ; + x/64
    jsr @part
    clc
    lda wSky
    adc dL
    sta wSky
    lda wSky + 1
    adc dH
    sta wSky + 1
@skyDone:
    jmp RailTest                            ; --- the rail

@part:                                      ; dE/dD halved X times (signed), added to dL/dH
    lda dD
:   cmp #$80
    ror a
    ror dE
    dex
    bne :-
    sta dD
    clc
    lda dL
    adc dE
    sta dL
    lda dH
    adc dD
    sta dH
    rts
.endproc

; ---------------------------------------------------------------------------------------
; The rail.  The car's state is (s, a, theta): a is measured along the car's own across-axis
; from where that axis crosses the centre line.  Its true offset u from the centre line, square
; to the road, on a bend of radius R (signed: + bends right) satisfies exactly
;     u - u^2 / 2R  =  a cos(theta) - a^2 / 2R
; so the car is at the right rail (u = X) when  a cos(theta) - (a^2 - X^2) / 2R >= X,  and at
; the left one when that is <= -X.  In wA's units R = 4815 / curve3, X = RAIL_AT.
; ---------------------------------------------------------------------------------------
.proc RailTest
    lda wBoom                               ; a wreck stays where it blew up: out past the rail,
    beq :+                                  ; if that is where it came down
    rts
:   ; in the air there is no rail: the car may fly out over it, and if it comes down off the
    ; road it is gone (@hit, on the step after it lands)
    lda wAir
    beq @ground
    lda wA + 1                              ; (only kept from wrapping round)
    clc
    adc #100
    cmp #200
    bcc @flying
    lda #99
    bit wA + 1
    bpl :+
    lda #<-99
:   sta wA + 1
@flying:
    lda #0
    sta wWall
    rts
@ground:
    lda wThetaIdx
    clc
    adc #20                                 ; (DrvCos's index: quarter steps from -32 steps)
    tax
    ldy #0
    lda wA + 1
    bpl :+
    eor #$FF
    clc
    adc #1
    dey
:   sty dSign
    cmp #30                                 ; (this near the middle it cannot be at a rail at
    bcc @offRail                            ; any angle or in any bend: nothing to work out)
    sta hRailA
    cmp #104                                ; (this far along its axis it is out whatever the
    bcc @inRange                            ; angle: and never let it near 128, where the
    lda #RAIL_AT + 16                       ; byte would wrap to the other side of the road)
    sta dL
    bne @hit                                 ; (always)
@inRange:
    sta MMC5_MULA
    lda DrvCos, x
    sta MMC5_MULB
    lda MMC5_MULB                           ; a cos(theta), signed
    ldy #0
    bit dSign
    bpl :+
    eor #$FF
    clc
    adc #1
    beq :+
    dey
:   sta hRailAC
    sty hRailAC + 1
    ; which bend: the one where the car is, that is, at the foot of its own perpendicular to
    ; the road, a sin(theta) back along the lap from where its across-axis crosses the centre
    ; line (at a wide angle that is a good part of a chunk, and may be the other side of
    ; where a bend begins or ends).  Where the two differ the car is at the rail if either
    ; bend says so: between them the true answer is, and out is the one that must not happen.
    lda RSinTab, x
    sta MMC5_MULB
    lda MMC5_MULA
    asl a
    lda MMC5_MULB
    rol a
    sta dT0                                 ; |a sin(theta)| in units
    lda wTheta + 2                          ; (across to the right and pointing right, or both
    eor dSign                               ; left: the foot is behind)
    bmi @footAhead
    sec
    lda wS + 1
    sbc dT0
    lda wS + 2
    sbc #0
    jmp @footChunk
@footAhead:
    clc
    lda wS + 1
    adc dT0
    lda wS + 2
    adc #0
@footChunk:
    and #63
    tax
    lda wCurve3, x
    sta hRailC
    jsr Where
    bcs @hit
    lda wCurve
    cmp hRailC
    beq @offRail
    jsr Where
    bcs @hit
@offRail:
    lda #0
    sta wWall
    sta wLanded
    rts
@hit:                                       ; dL = how far out (from RAIL_AT), dSign = the side
    lda wLanded                             ; just landed, and this far out: off the road
    beq @onRoad
    lda #0
    sta wLanded
    lda dL
    cmp #RAIL_AT + LAND_OUT
    bcc @onRoad
    lda #0
    sta wHealth                             ; (RaceRules sees to the rest)
    rts
@onRoad:
    ; how far back along its axis the car is put: twice what it is over by (along a slanted
    ; axis it takes more than the distance itself), three times in a bend (on the inside of a
    ; tight one, more again), and one, and no more than 40
    sec
    lda dL
    sbc #RAIL_AT
    sta dT0
    asl a
    ldx hRailD
    beq :+
    clc
    adc dT0
:   clc
    adc #1
    cmp #40
    bcc :+
    lda #40
:   sta dT0
    lda #0
    sta wA
    bit dSign
    bmi @leftHit
    sta dSign
    sec
    lda wA + 1
    sbc dT0
    sta wA + 1
    jmp RailHit
@leftHit:
    clc
    lda wA + 1
    adc dT0
    sta wA + 1
    lda #$FF
    sta dSign
    jmp RailHit
.endproc

; A = a bend (curve3) -> carry if the car is at a rail by it: then dSign = $FF the left one, 0
; the right, dL = how far from the centre line it comes to (RAIL_AT or more).
.proc Where
    sta hRailD
    tax
    beq @straight
    bpl :+
    eor #$FF
    clc
    adc #1
:   sta dT2
    lda hRailA                              ; a^2 / 2R = a^2 x |curve3| / 9629
    sta MMC5_MULA
    sta MMC5_MULB
    lda MMC5_MULB
    cmp #32
    bcc :+
    lda #255
    bne @squared                                 ; (always)
:   asl a
    asl a
    asl a
    sta dT0
    lda MMC5_MULA
    lsr a
    lsr a
    lsr a
    lsr a
    lsr a
    ora dT0                                 ; a^2 / 32
@squared:
    sta MMC5_MULA
    lda dT2
    sta MMC5_MULB                           ; / 256, x 0.85
    lda MMC5_MULB
    sta dT0
    lsr a
    lsr a
    lsr a
    eor #$FF
    sec
    adc dT0
    sta dT1                                 ; a^2 / 2R
    lda dT2
    sta MMC5_MULA
    lda #RAIL_X2                            ; X^2 / 2R = |curve3| / 5
    sta MMC5_MULB
    sec
    lda dT1
    sbc MMC5_MULB                           ; (a^2 - X^2) / 2R
    bit hRailD
    bmi @straight
    eor #$FF
    clc
    adc #1
@straight:                                  ; a cos(theta) - (a^2 - X^2) / 2R
    ldx #0
    cmp #$80
    bcc :+
    dex
:   clc
    adc hRailAC
    sta dL
    txa
    adc hRailAC + 1
    sta dH
    ldx #0
    asl a
    bcc :+
    DNEG16 dL, dH
    ldx #$FF
:   stx dSign
    lda dH
    bne @out
    lda dL
    cmp #RAIL_AT
    rts
@out:
    lda #RAIL_AT + 16
    sta dL
    sec
    rts
.endproc

; The car is at a rail (and has been put back inside it).  dSign = $FF the left rail, 0 the right.
.proc RailHit
    ldy #0                                  ; (Y: a hard knock, not a brush)
    lda wMom + 1
    eor dSign
    bpl :+                                  ; (going away from it already)
    jmp @away
:
    lda wMom + 1
    bpl :+
    eor #$FF
    clc
    adc #1
:   cmp #WALL_HARD
    bcc @brush
    iny
    ; the harder into it, the more speed it takes: speed x angle x 4 / 256 (square on, 3/4)
    cmp #FACING_MAX
    bcc :+
    lda #FACING_MAX
:   asl a
    asl a
    sta MMC5_MULA
    lda wSpeed + 1
    sta MMC5_MULB
    sec
    lda wSpeed
    sbc MMC5_MULA
    sta wSpeed
    lda wSpeed + 1
    sbc MMC5_MULB
    sta wSpeed + 1
    bcs @brush
    lda #0
    sta wSpeed
    sta wSpeed + 1
@brush:
    sec                                     ; off it again, gently: a quarter of the angle
    lda #0
    sbc wMom
    sta dE
    lda #0
    sbc wMom + 1
    cmp #$80
    ror a
    ror dE
    cmp #$80
    ror a
    ror dE
    sta wMom + 1
    lda dE
    sta wMom
    lda wTheta + 2                          ; pointed into it: it comes round to run that way
    eor dSign
    bmi :+
    lda #1
    sta wRailEase
:   lda wStage + 1                          ; the wheel turned into it: straight
    eor dSign
    bmi @away
    lda #0
    sta wStage
    sta wStage + 1
    lda #<TURN_ACC0
    sta wStageAcc
    lda #>TURN_ACC0
    sta wStageAcc + 1
@away:
    lda wWall
    bne @scraping
    dey                                     ; a new knock, a hard one: a moment without control
    bne @scraping
    lda wNoControl
    bne @scraping
    lda #WALL_NO_CONTROL
    sta wNoControl
@scraping:
    lda wWallTick                           ; and it hurts, unless it did a moment ago
    bne @done
    lda #WALL_HURT_EVERY
    sta wWallTick
    lda #RAIL_COST
    jsr Damage
    lda #SFX_ROCK
    jsr Sfx
@done:
    lda #1
    sta wWall
    rts
.endproc
