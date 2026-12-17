; Two players, a controller each, the screen split across (MODE SPLIT in the menu, where the
; Game Boy has LINK: its two consoles on a cable are two games here, on one machine).
;
;   scanlines   8..15    the first player's far city band
;              16..111   ... their ground: 32 records of three scanlines (a record for every
;                        second line of the one-player screen's 64: rows m, m + 1, m + 2)
;             112..119   the status bar: the first player's half on the left, the second's right
;             120..127   the second player's far city band
;             128..223   ... their ground
;
; Each player's game is the one-player game, unchanged: everything it keeps is in the work
; RAM ($6000-$7FFF), and each player has a bank of it (0 and 4: the MMC5's two 8 KB chips),
; so switching players is one write (SetPlayer), and the few bytes of their car in zero page
; are swapped.  As on the Game Boy's cable, each player's game sees the other player as a
; rival record (record 2, RF_REMOTE) and the other's own rival as another (record 1): placed
; here after every picture's steps from the other's game (SplitSync), using the other bank at $8000.
; So there are four in the race: the two players and a rival each
; (RIVALS NONE: the two players alone).  Both views are drawn every picture and each
; game is stepped once per elapsed frame.

SPLIT_BAND1 = 8
SPLIT_G1    = 16
SPLIT_BAR   = 112
SPLIT_BAND2 = 120
SPLIT_G2    = 128
SPLIT_END   = 224
; the records: the first band (0), the first view's lines at 1 + the line (1, 3 .. 63),
; the second's at 2 + the line, the bar, the second band, blank
SPLIT_RBAR  = 65
SPLIT_RB2   = 66
SPLIT_RBLANK = 67
CAR_ZP      = 8             ; the car in zero page: wS, wA, wTheta (drive.s), one after another

.segment "ZEROPAGE"
hKeys2:   .res 1            ; the second controller (PADF_*)
hNewKeys2: .res 1

.segment "BSS"              ; (not in the work RAM: read across the two banks)
splitKeep: .res 2

.segment "WBSS"
zpSave:   .res CAR_ZP       ; this bank's player's car while the other's is in zero page

.segment "CODE"

; A = the player whose game is to be in (0, 1)
.proc SetPlayer
    cmp player
    beq @done
    sta player
    .repeat ::CAR_ZP, k                     ; this one's car out of zero page ...
        lda wS + k
        sta zpSave + k
    .endrepeat
    lda player
    beq :+
    lda #4
:   sta ramBank                             ; (the shadow first: the vertical blank puts it back)
    sta MMC5_RAMBANK
    .repeat ::CAR_ZP, k                     ; ... the other's in
        lda zpSave + k
        sta wS + k
    .endrepeat
@done:
    rts
.endproc

; StartRace, in a split screen: the second bank gets the first's (the track's tables, the
; menu's lines), then each player's race starts in their own bank
.proc SplitStart
    lda #$80
    sta splitOn
    lda #4                                  ; bank 4 at $8000, as RAM (bit 7 clear): bank 0
    sta MMC5_PRG8                           ; copied there
    lda #<$6000
    sta src
    sta dst
    lda #>$6000
    sta src + 1
    lda #>$8000
    sta dst + 1
    ldx #32
    jsr CopyPages
    jsr MapGame
    lda #0
    sta player
    sta ramBank
    sta MMC5_RAMBANK
    lda #1
    sta wLinked
    jsr RaceInit
    lda #1
    jsr SetPlayer
    lda #2
    sta wLinked
    jsr RaceInit
    jsr SplitSync
    jsr SplitBar
    lda #0
    sta back
    jsr SplitDraw
    lda #1
    sta back
    jsr SplitDraw
    lda #0
    jsr SetFront
    lda #1
    sta back
    lda #0
    sta inMenu
    sta preDone
    jsr ScreenOn
    jmp Main
.endproc

; The main loop's picture, two players: both games stepped, each placed in the other's,
; both views drawn
.proc SplitPicture
    bit preDone                             ; (the steps made while the last picture waited)
    bmi @draw
    lda steps
    bne :+
    lda #SPLIT_FRAMES
:   jsr BothSteps
    bcc @draw
    jmp SplitMenu
@draw:
    lda #0
    sta preDone
    lda idle
    sta tIdle
    lda idle + 1
    sta tIdle + 1
    jsr SplitDraw
    jsr MapGame
    jsr SceneStep                           ; (the ground's colours, the wind in the grass:
    jsr IceStep                             ; the first player's place)
    jsr GrassStep
    inc hFrame
    inc tDone
    lda #1
    sta ready
    ; The next picture's steps, while this one waits to go up: as many as the frames it will
    ; have stood (the vertical blank's count, + 1, PIC_FRAMES at least), or the count the
    ; blank has already set (it has gone up)
    lda preOff                              ; (tools/check_split.py: the cars as drawn)
    bne @main
    lda since
    ldx ready
    beq @up
    clc
    adc #1
    cmp #SPLIT_FRAMES
    bcs @pre
    lda #SPLIT_FRAMES
    bne @pre
@up:
    lda steps
@pre:
    jsr BothSteps
    bcs @main                               ; (the menu: left to the picture's turn)
    lda #$80
    sta preDone
    ; SplitSync leaves the first player selected. Compute their spans
    ; while the previous back buffer is still waiting for vblank.
    lda ready
    beq @main
    jsr SplitRoad
    lda #$80
    sta roadDone
@main:
    jmp Main
.endproc

; A = the steps: both players' games stepped as many times, each placed in the other's
; (SplitSync).  Carry set: Select and Start held together (the menu), nothing stepped.
.proc BothSteps
    sta splitKeep + 1                       ; (the steps: both games take as many)
    jsr ReadKeys
    jsr MapGame
    lda hKeys                               ; Select and Start together, either player: the menu
    and #PADF_SELECT | PADF_START
    cmp #PADF_SELECT | PADF_START
    beq @menu
    lda hKeys2
    and #PADF_SELECT | PADF_START
    cmp #PADF_SELECT | PADF_START
    bne :+
@menu:
    sec
    rts
:   lda hDriven
    sta splitKeep
    lda #0
    jsr SetPlayer
    jsr SplitSteps
    lda #1
    jsr SetPlayer
    lda splitKeep                           ; (the same steps' count: the wind's gusts go by it)
    sta hDriven
    lda hKeys
    pha
    lda hKeys2
    sta hKeys
    lda hNewKeys2
    sta hNewKeys
    jsr SplitSteps
    pla
    sta hKeys                               ; ReadKeys compares each pad to its own history
    jsr SplitSync                           ; (from the second player's game, ends in the first)
    clc
    rts
.endproc

.segment "BSS"
roadDone: .res 1            ; bit 7: first view already has its projected edges
preDone:  .res 1            ; bit 7: the next picture's steps are made
preOff:   .res 1            ; not 0: no steps ahead (tools/check_split.py)
.segment "CODE"

.proc SplitMenu
    lda #0
    jsr SetPlayer
    lda #0
    sta splitOn
    jmp Menu
.endproc

; both players' steps (for tools/profsplit.py: SplitPicture's middle)
.proc SplitTwoSteps
    lda #0
    jsr SetPlayer
    jsr SplitSteps
    lda #1
    jsr SetPlayer
    jmp SplitSteps
.endproc

; one player's steps for the picture (their bank in)
.proc SplitSteps
    jsr RaceKeys
    lda splitKeep + 1
    sta hSteps
    sta hStepsN
    jsr UpdateHud
    jmp GameSteps
.endproc

.macro SPLIT_EDGES buf
    lda #8                                  ; (all in the third nametable)
    sta buf
    sta buf + SPLIT_RBAR
    sta buf + SPLIT_RB2
    sta buf + SPLIT_RBLANK
    lda #BAND_ROW
    sta buf + RECS
    sta buf + RECS + SPLIT_RB2
    lda #HUD_ROW
    sta buf + RECS + SPLIT_RBAR
    lda #BLANK_ROW
    sta buf + RECS + SPLIT_RBLANK
    lda splitSky
    sta buf + 2 * RECS
    lda splitSky + 1
    sta buf + 2 * RECS + SPLIT_RB2
    lda #0
    sta buf + 2 * RECS + SPLIT_RBAR
    sta buf + 2 * RECS + SPLIT_RBLANK
    lda topBank
    sta buf + BANK_OFF
    sta buf + BANK_OFF + SPLIT_RB2
    sta buf + BANK_OFF + SPLIT_RBLANK
    lda #CHR_BAR
    sta buf + BANK_OFF + SPLIT_RBAR
.endmacro

; Both views into the back buffer: each player's road, cars and records; the sprites of both
.proc SplitDraw
    jsr MapGame
    jsr OamStart
    lda player                              ; (whoever's game is in first: no switch)
    jsr SplitView
    lda player
    eor #1
    jsr SplitView
    lda #0
    jsr SetPlayer
    jsr MapGame
    jsr OamFinish
    ; the bands, the bar, blank below
    lda back
    beq :+
    jmp SplitEdgesB
:   SPLIT_EDGES bufA
    rts
.endproc

.proc SplitEdgesB
    SPLIT_EDGES bufB
    rts
.endproc

.include "strips.s"

; A = the player: their view
.proc SplitView
    pha
    jsr SetPlayer
    jsr MapGame
    jsr SkyStep                             ; (their sky's scroll: hSkyX)
    pla
    tax
    lda hSkyX
    sta splitSky, x
    bit roadDone
    bmi :+
    jsr SplitRoad
:   lda #0
    sta roadDone
    jsr MapGame
    jsr PlaceRivals                         ; (its shapes to their view: PutShape)
    BANKC BANK_REND
    lda player
    jmp FinalizeSplit
.endproc

.segment "BSS"
splitSky: .res 2

.segment "CODE"


; The line interrupt's next line and record, by record, in a split screen (a view's line i
; starts 1.5 i scanlines into it)
IrqNextLineS:
    .byte 15
    .repeat 32, i
        .byte 18 + 3*i, 130 + 3*i
    .endrepeat
    .byte 119, 127, 0, 0
IrqNextRecS:
    .byte 1
    .repeat 31, i
        .byte 3 + 2*i, 4 + 2*i
    .endrepeat
    .byte 65, 67, 66, 2, 0, 0

.segment "GAME"

; Read the other driver's saved car directly through the second RAM window.
; Only one bank owns each AI. Rebuild its relative distance in the other
; view after both players have stepped. Leave player one selected for Draw.
.proc SplitSync
    ; Both callers finish in player two's bank. The shared palette follows
    ; player one in IceStep, but this driver's grip follows their own car.
    ldx wS + 2
    lda wScenery, x
    asl a
    lda #0
    rol a
    sta wIce
    lda #0
    jsr @give
    lda #0
    jsr SetPlayer
    lda #4
    jsr @give
    BANK8 BANK_GAME
    rts

@give:
    .assert * >= $A000, lderror, "SplitSync must run outside the RAM window"
    BANK8_A
    jsr Position
    stx src
    sta src + 1
    lda wLap + $2000
    clc
    sbc wLapDebt + $2000
    ror a                                   ; low two bits of lap count to bits 6..7
    ror a
    ror a
    and #$C0
    ora zpSave + $2000 + 2                  ; S wraps at 16384
    tay
    sec
    lda zpSave + $2000 + 1
    sbc src
    sta dst
    tya
    sbc src + 1
    sta dst + 1

    ldx #2 * R_SIZE
    lda wState + $2000
    cmp #STATE_OUT
    bne :+
    jsr Hide
    jmp @bots
:   lda zpSave + $2000 + 4
    sta wRivals + R_A, x
    sta wRivals + R_AIM, x
    lda wSpeed + $2000 + 1
    cmp #16
    bcc :+
    lda #255
    bne :++
:   asl a
    asl a
    asl a
    asl a
    sta src
    lda wSpeed + $2000
    lsr a
    lsr a
    lsr a
    lsr a
    ora src
:   sta wRivals + R_PACE, x
    jsr Put
@bots:
    lda wLevel
    bne :+
    rts
:   lda wRivals + $2000 + R_A
    sta wRivals + R_SIZE + R_A
    lda wRivals + $2000 + R_AIM
    sta wRivals + R_SIZE + R_AIM
    lda wRivals + $2000 + R_HOP
    sta wRivals + R_SIZE + R_HOP
    lda wRivals + $2000 + R_PACE
    cmp wRivCap + $2000
    bcc :+
    lda wRivCap + $2000
:   sta wRivals + R_SIZE + R_PACE
    lda wRivals + $2000 + R_LAPS
    ror a
    ror a
    ror a
    and #$C0
    clc
    adc wRivals + $2000 + R_HI
    tax
    clc
    lda wRivals + $2000 + R_LO
    adc dst
    sta dst
    txa
    adc dst + 1
    sta dst + 1
    ldx #R_SIZE
    jmp Put
.endproc

; -> X, A = where the car is: laps done (less any rolled back over) x 16384 + units along
; the lap (the Game Boy's Position, link.asm)
.proc Position
    lda wLap
    clc
    sbc wLapDebt                            ; wLap - debt - 1, its two low bits on top
    asl a
    asl a
    asl a
    asl a
    asl a
    asl a
    sta src
    lda wS + 2
    and #63
    ora src
    ldx wS + 1
    rts
.endproc

; dst = units ahead of us (signed) -> record X: in sight, that far ahead, in laps and part of
; one (the Game Boy's LinkApply .put)
.proc Put
    lda wRivals + R_FLAG, x
    and #<~RF_PARKED
    sta wRivals + R_FLAG, x
    ldy #0
    lda dst + 1
@up:
    cmp #$80
    bcs @down
    cmp #$20
    bcc @set
    sec
    sbc #$40
    iny
    jmp @up
@down:
    cmp #<-$20
    bcs @set
    clc
    adc #$40
    dey
    jmp @up
@set:
    sta wRivals + R_HI, x
    lda dst
    sta wRivals + R_LO, x
    lda #0
    sta wRivals + R_FRAC, x
    tya
    sta wRivals + R_LAPS, x
    rts
.endproc

; record X: off the road (as a rival is with no rivals racing)
.proc Hide
    lda wRivals + R_FLAG, x
    ora #RF_PARKED
    sta wRivals + R_FLAG, x
    lda #PARK_HI
    sta wRivals + R_HI, x
    lda #0
    sta wRivals + R_LAPS, x
    sta wRivals + R_D, x
    rts
.endproc

; the status bar for two: each player's half (UpdateHud fills them in: HudAt)
.proc SplitBar
    lda #2
    sta MMC5_EXMODE
    ldx #31
    lda #HUDT_BLANK
:   sta EXRAM + HUD_ROW * 4, x
    dex
    bpl :-
    lda #HUDT_P
    sta EXRAM + HUD_ROW * 4 + 1
    sta EXRAM + HUD_ROW * 4 + 17
    lda #HUDT_L
    sta EXRAM + HUD_ROW * 4 + 4
    sta EXRAM + HUD_ROW * 4 + 20
    lda #0
    sta MMC5_EXMODE
    rts
.endproc
