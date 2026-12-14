; ---------------------------------------------------------------------------------------
; The race's rules (fsub2/src/hud.asm, the original Game Boy's build): a 3-second countdown
; on the grid, three laps (five against HARD and EXPERT), a place needed by the end of each
; lap but the last (7th, then 5th: F-Zero's rank-out), out of the race with no energy left,
; and past the flag the car speeds off as the camera rolls to a stop.
;
; InitRace, RaceRules and FinishStep are the Game Boy's, number for number
; (tools/check_objects.py).  Not here, and still to be made for this screen: the status bar
; (UpdateHud), the course map (UpdateMap) and the place's big digits (ResultTiles).  What
; they read is kept as the Game Boy has it: wPlace, wLap, wLaps, wState, wCount, wBoosts,
; wHealth, wDepart (and wSpeed, wS, the rivals' records, which are other modules').  What
; they write and this file or objects.s reads: wResTile (ResultTiles: how many of the place's
; RESULT_TILES tiles are up; FinishStep starts the drop's clock, wTextT, when all are) and
; wMapSprite (UpdateMap: the player's mark, drawn by PlaceObjects).
STATE_RACE   = 0
STATE_COUNT  = 1
STATE_DONE   = 2
STATE_OUT    = 3
COUNT_FRAMES = 180
BOOSTS_MAX   = 3
LOW_HEALTH   = 16
GONE_MIN     = $0600            ; the car's pace off the line at least (units a frame)
GONE_TOP     = $0C00            ; ... and at most
GONE_ACCEL   = $0010            ; ... a frame
GONE_FAR     = 6                ; chunks ahead: out of sight
RESULT_TILES = 12               ; the place: three glyphs of four tiles

.segment "WBSS"
hudVars:                        ; (InitRace clears from here to hudVarsEnd: a race's start)
wState:     .res 1              ; STATE_*
wCount:     .res 1              ; frames of countdown left
wLap:       .res 1
wPlace:     .res 1
wLastChunk: .res 1
wLapDebt:   .res 1
wLaps:      .res 1
wBoosts:    .res 1              ; boosts in hand
wBoom:      .res 1              ; frames since the car blew up (0: it has not; the wreck's
                                ; drawing counts it on)
wDepart:    .res 1              ; past the flag: 1 the car is off up the road, 2 gone
wGone:      .res 3              ; ... how far ahead of the camera: fraction, units
wGoneV:     .res 2              ; ... and how fast (units a frame, 8.8)
wResTile:   .res 1              ; the place's tiles up so far (ResultTiles' to count)
wTextT:     .res 1              ; frames the place has been up (to 255)
; The player's mark on the course map (UpdateMap's to set; PlaceObjects draws SH_MARK): the
; scanline of its bottom row (0: no mark), the screen x of its middle.  (The Game Boy's two
; bytes are its sprite's y and x.)
wMapSprite: .res 2
hudVarsEnd:

.segment "GAME"

; A race is set up: its state.  (The Game Boy's also draws the status bar's row, and its RAM
; is all cleared before: here this file's variables.)
.proc InitRace
    ldx #hudVarsEnd - hudVars - 1
    lda #0
:   sta hudVars, x
    dex
    bpl :-
    lda #STATE_COUNT
    sta wState
    lda #COUNT_FRAMES
    sta wCount
    lda wLevel                              ; three laps; five against HARD and EXPERT
    cmp #4
    lda #3
    bcc :+
    lda #5
:   sta wLaps
    lda #1
    sta wLap
    sta wBoosts
    lda #NUM_RIVALS + 1
    sta wPlace
    rts
.endproc

; Past the flag (fsub's finish): the car speeds off up the road, quicker and quicker, as the
; camera it leaves behind rolls to a stop and the field cruises past; once the camera has
; stopped, the place drops into the sky, big.
.proc FinishStep
    lda wDepart
    beq done
    lda wResTile                            ; the place, its tiles all there and the camera
    cmp #RESULT_TILES                       ; stopped: the drop's clock
    bcc noText
    lda wSpeed
    ora wSpeed + 1
    bne noText
    inc wTextT
    bne noText
    dec wTextT
noText:
    lda wDepart
    cmp #1
    bne done
    ldx wGoneV
    ldy wGoneV + 1                          ; Y:X = its pace
    cpy #>GONE_TOP
    bcs top
    clc
    txa
    adc #<GONE_ACCEL
    tax
    tya
    adc #>GONE_ACCEL
    tay
    stx wGoneV
    sty wGoneV + 1
top:
    sec                                     ; on from the camera: its pace less the camera's
    txa
    sbc wDs
    tax
    tya
    sbc wDs + 1
    tay
    bcs away
    ldx #0
    ldy #0
away:
    clc
    txa
    adc wGone
    sta wGone
    tya
    adc wGone + 1
    sta wGone + 1
    lda wGone + 2
    adc #0
    sta wGone + 2
    cmp #GONE_FAR
    bcc done
    lda #2
    sta wDepart
done:
    rts
.endproc

; Once a frame, after the driving.
.ifdef OBJTEST
.proc RaceRules                             ; (the test's build: see TapeIn in objects.s)
    lda tMode
    cmp #2
    beq :+
    jmp RaceRules0
:   lda tObjInit                            ; a race's start first, as Reset in main.s
    beq :+
    jsr InitRace
    jsr FindGap
    lda #HEALTH_MAX
    sta wHealth
    lda #0
    sta tObjInit
    sta tSfxN
    jsr TapeOut
:   jsr TapeIn
    jsr RaceRules0
    lda #0
    jmp TapeOut
.endproc
.proc RaceRules0
.else
.proc RaceRules
.endif
    jsr FinishStep
    lda wState
    cmp #STATE_COUNT
    bne started
    dec wCount
    beq go
    lda wCount
    cmp #120                                ; a pip a second
    beq pip
    cmp #60
    bne out
pip:
    lda #SFX_HIT
    jmp Sfx
go:
    lda #0
    sta wState
    lda #SFX_BOOST
    jmp Sfx
out:
    rts
started:
    ; --- the place: one more than the rivals ahead (until the race is over)
    cmp #0
    bne placed
    lda hDriven
    and #3
    bne placed
    ldx #0
    ldy #1                                  ; Y = the place
rival:
    lda wRivals + R_LAPS, x
    beq sameLap
    bmi notAhead                            ; a lap or more up on us, or down
    iny
    bne notAhead
sameLap:
    lda wRivals + R_LO, x
    ora wRivals + R_HI, x
    beq notAhead
    lda wRivals + R_HI, x
    bmi notAhead
    iny
notAhead:
    txa
    clc
    adc #R_SIZE
    tax
    cpx #R_SIZE * NUM_RIVALS
    bne rival
    sty wPlace
placed:
    ; --- no energy left: out
    lda wState
    bne line
    lda wHealth
    bne line
    lda #SFX_BOOM
    jsr Sfx
    lda #1                                  ; the car goes up
    sta wBoom
    lda #0
    sta wSpeed
    sta wSpeed + 1
    jmp outNow
line:
    ; --- low on energy: an alarm ticks, twice a second
    lda wState
    bne noAlarm
    lda wHealth
    cmp #LOW_HEALTH
    bcs noAlarm
    lda hDriven
    and #31
    bne noAlarm
    lda #SFX_ALARM
    jsr Sfx
noAlarm:
    ; --- the line: the lap's chunk going from the last quarter of the lap to the first
    ldx wLastChunk
    lda wS + 2
    sta wLastChunk
    cpx #48
    bcc notOver
    cmp #16
    bcs out2
    lda wLapDebt                            ; (over it again after rolling back across it)
    beq lapDone
    dec wLapDebt
    rts
notOver:
    cpx #16
    bcs out2
    cmp #48
    bcc out2
    inc wLapDebt                            ; back across it
out2:
    rts
lapDone:
    lda wState
    bne out2
    lda wLap
    cmp wLaps
    beq finished
    inc wLap
    lda wBoosts                             ; a boost for every lap done
    cmp #BOOSTS_MAX
    bcs :+
    inc wBoosts
:   lda wMode                               ; the lap just done: the place it needed (in a
    bne out2                                ; race against rivals: not PRACTICE, LINK or LEARN)
    lda wLevel
    beq out2
    ldx wLap                                ; (the lap just done + 1)
    ldy wPlace
    dey
    tya
    ldy wLaps
    cpy #5
    bcs five
    cmp RankNeeded - 2, x
    bcc out2
    bcs outNow
five:
    cmp RankNeeded5 - 2, x
    bcc out2
outNow:
    lda #STATE_OUT
    sta wState
    rts
finished:
    lda #STATE_DONE
    sta wState
    lda #1                                  ; the car speeds off up the road (FinishStep)
    sta wDepart
    lda wSpeed
    sta wGoneV
    lda wSpeed + 1
    cmp #>GONE_MIN
    bcs :+
    lda #>GONE_MIN
:   sta wGoneV + 1
    lda #SFX_BOOST
    jmp Sfx
.endproc

RankNeeded:
    .byte 7, 5
RankNeeded5:
    .byte 7, 6, 5, 4
