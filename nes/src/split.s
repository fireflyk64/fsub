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
; here after every picture's steps from the other's game (SplitSync), as LinkApply places
; them from a packet.  So there are four in the race: the two players and a rival each
; (RIVALS NONE: the two players alone).  A picture is made for both views, so pictures come
; every three frames at most (20 a second), the game stepped once a frame as ever.

SPLIT_BAND1 = 8
SPLIT_G1    = 16
SPLIT_BAR   = 112
SPLIT_BAND2 = 120
SPLIT_G2    = 128
SPLIT_END   = 224
; the records: the first band (0), the first view's lines at 1 + the line (1, 3 .. 23, 25,
; 29 .. 61), the second's at 2 + the line, the bar, the second band, blank
SPLIT_RBAR  = 63
SPLIT_RB2   = 64
SPLIT_RBLANK = 65
CAR_ZP      = 8             ; the car in zero page: wS, wA, wTheta (drive.s), one after another

.segment "ZEROPAGE"
player:   .res 1            ; whose game is in: 0, 1
splitOn:  .res 1            ; bit 7: a split screen
hKeys2:   .res 1            ; the second controller (PADF_*)
hNewKeys2: .res 1

.segment "BSS"              ; (not in the work RAM: read across the two banks)
pkt:      .res 12           ; what SplitSync takes from one game to the other
pkt2:     .res 12
PK_N      = 11
PK_POS    = 0               ; the car: laps x 16384 + units along the lap (Position)
PK_X      = 2               ; across the road (wA's high byte)
PK_STATE  = 3
PK_PACE   = 4               ; 1/16 unit a frame
PK_RIV    = 5               ; 0: no rival; else 1, and its record's numbers:
PK_RAHEAD = 6               ; units ahead of its car (16 bits)
PK_RAIM   = 8
PK_RPACE  = 9
PK_HOP    = 10              ; the car's height (wZ's high byte), for its shadow lift
splitKeep: .res 2

.segment "WBSS"
zpSave:   .res CAR_ZP       ; this bank's player's car while the other's is in zero page

.segment "CODE"

; A = the player whose game is to be in (0, 1)
.proc SetPlayer
    cmp player
    beq @done
    sta player
    .repeat ::CAR_ZP, k                       ; this one's car out of zero page ...
        lda wS + k
        sta zpSave + k
    .endrepeat
    lda player
    beq :+
    lda #4
:   sta ramBank                             ; (the shadow first: the vertical blank puts it back)
    sta MMC5_RAMBANK
    .repeat ::CAR_ZP, k                       ; ... the other's in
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
    lda #0
    jsr SetPlayer
    jsr SplitSync
    jsr SplitBar
    lda #$80                                ; (both views in full in both buffers)
    sta splitFull
    lda #$FF
    sta fullWho
    sta pend
    lda #0
    sta fullCostL
    sta fullCostL + 1
    sta fullCostH
    sta fullCostH + 1
    sta splitM
    sta splitM + 1
    lda #0
    sta back
    jsr SplitDraw
    lda #1
    sta back
    jsr SplitDraw
    lda #0
    sta splitFull
    jsr SetFront
    lda #1
    sta back
    lda #0
    sta inMenu
    jsr ScreenOn
    jmp Main
.endproc

; The main loop's picture, two players: both games stepped, each placed in the other's,
; both views drawn
.proc SplitPicture
    lda steps
    bne :+
    lda #PIC_FRAMES
:   sta splitKeep + 1                       ; (the steps: both games take as many)
    jsr ReadKeys
    jsr MapGame
    lda hKeys                               ; Select and Start together, either player: the menu
    ora hKeys2
    and #PADF_SELECT | PADF_START
    cmp #PADF_SELECT | PADF_START
    bne :+
    jmp SplitMenu
:   lda hDriven
    sta splitKeep
    lda #0
    jsr SetPlayer
    jsr SplitSteps
    lda #1
    jsr SetPlayer
    lda splitKeep                           ; (the same steps' count: the wind's gusts go by it)
    sta hDriven
    lda hKeys2
    sta hKeys
    lda hNewKeys2
    sta hNewKeys
    jsr SplitSteps
    jsr SplitSync                           ; (from the second player's game, ends in it)
    lda idle
    sta tIdle
    lda idle + 1
    sta tIdle + 1
    jsr SplitDraw
    jsr MapGame
    jsr SceneStep                           ; (the ground's colours, the wind in the grass:
    jsr IceStep                             ; the first player's place)
    jsr GrassStep
    lda #$FF
    sta lastFull
    ldx fullWho                             ; (the time a view drawn in full took: to the
    bmi :+                                  ; picture's end)
    jsr Clock
    ldx fullWho
    sec
    lda clk
    sbc fullT0
    sta fullCostL, x
    lda clk + 1
    sbc fullT0 + 1
    sta fullCostH, x
    lda #$FF
    sta fullWho
:   inc hFrame
    inc tDone
    lda #1
    sta ready
    jmp Main
.endproc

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
    lsr a
    lsr a
    lsr a
    ora #(BAND_ROW & $38) << 2
    sta buf + 3 * RECS
    lda splitSky + 1
    sta buf + 2 * RECS + SPLIT_RB2
    lsr a
    lsr a
    lsr a
    ora #(BAND_ROW & $38) << 2
    sta buf + 3 * RECS + SPLIT_RB2
    lda #0
    sta buf + 2 * RECS + SPLIT_RBAR
    sta buf + 2 * RECS + SPLIT_RBLANK
    lda #(HUD_ROW & $38) << 2
    sta buf + 3 * RECS + SPLIT_RBAR
    lda #(BLANK_ROW & $38) << 2
    sta buf + 3 * RECS + SPLIT_RBLANK
    lda topBank
    sta buf + 4 * RECS
    sta buf + 4 * RECS + SPLIT_RB2
    sta buf + 4 * RECS + SPLIT_RBLANK
    lda #CHR_BAR
    sta buf + 4 * RECS + SPLIT_RBAR
.endmacro

; Both views into the back buffer: each player's road, cars and records; the sprites of both
.proc SplitDraw
    jsr MapGame
    jsr OamStart
    bit splitFull                           ; (a race's first pictures: both in full)
    bpl @half
    lda #0
    jsr SplitView
    lda #1
    jsr SplitView
    jmp @done
@half:
    lda splitTurn                           ; one player's view moved on from its last
    eor #1                                  ; (SplitOld) ...
    jsr SplitOld
    lda pend                                ; ... the other's: the second half of its drawing
    bmi @start                              ; in full (SplitRight), or moved on too and the
    jsr SplitRight                          ; first half begun (SplitLeft), if that is done in
    jmp @done                               ; the time left (as long as it took the last time,
@start:                                     ; the clock by the line interrupt) or it has been
    lda splitTurn                           ; moved on MAX_MOVED times
    jsr SplitOld
    ldx splitTurn
    lda splitM, x
    cmp #MAX_MOVED
    bcs @left
    jsr Clock
    ldx splitTurn
    clc
    lda clk
    adc fullCostL, x
    tay
    lda clk + 1
    adc fullCostH, x
    tax
    tya
    clc
    adc #FULL_MARGIN
    bcc :+
    inx
:   cmp #<(2 * 262 + 1)
    txa
    sbc #>(2 * 262 + 1)
    bcs @done
@left:
    jsr Clock
    lda clk
    sta fullT0
    lda clk + 1
    sta fullT0 + 1
    lda splitTurn
    sta fullWho
    jsr SplitLeft
@done:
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
    lda wA                                  ; (what their view is drawn for: SplitOld's slide)
    sta wARender
    lda wA + 1
    sta wARender + 1
    lda wTheta + 1
    sta wThetaRender
    lda wTheta + 2
    sta wThetaRender + 1
    lda #0                                  ; (its picture in full: no slide in it)
    sta lastAcc
    sta lastAcc + 1
    sta lastStep
    sta lastStep + 1
    ldx player
    sta splitM, x
    jsr RenderRoad
    jsr MapGame
    jsr PlaceRivals                         ; (its shapes to their view: PutShape)
    BANKC BANK_REND
    lda player
    jmp FinalizeSplit
.endproc

.segment "BSS"
splitSky: .res 2
splitN0:  .res 2            ; SplitOld: where its sprites begin; 1: no slide
midS2:    .res 2            ; SplitOld: the slide's two lines, four
midS4:    .res 2

.segment "BSS"
fullCostL: .res 2           ; each player's view: the scanlines its last drawing in full took
fullCostH: .res 2           ; (to the picture's end)
splitM:   .res 2            ; ... the pictures moved on since
fullWho:  .res 1            ; the player whose view this picture draws in full ($FF: none)
lastFull: .res 1            ; ... the last picture's (for tools/check_split.py)
fullT0:   .res 2            ; ... the clock when it began
clk:      .res 2            ; Clock's

.segment "WBSS"
lastAcc:  .res 2            ; the slide of the player's picture on the screen (none: drawn in full)
lastStep: .res 2
prevG:    .res 2            ; SplitOld: that slide, put back (line by line)
prevS2:   .res 2
prevS4:   .res 2
prevF:    .res 1

MAX_MOVED = 5               ; a view moved on at most this many pictures in a row
FULL_MARGIN = 8             ; scanlines kept in hand when a view is to be drawn in full

.segment "ZEROPAGE"
splitTurn: .res 1           ; whose view is drawn in full this picture
splitFull: .res 1           ; bit 7: both (a race's first pictures)

.segment "CODE"




; A = the player: their view as last drawn (the front buffer's records), moved on to where
; their car is now: copied to the back buffer, slid and turned by the car's move since (the
; frame-between's sums: SlideParams), the stripes for where it is now; the shapes placed
; afresh (on the road's edges as last worked out, slid the same)
; one record of this player's (X) view, line L, from the front buffer to the back: slid by
; midG's high byte (x less it, 9 bits: the nametable's half the ninth), its stripes for where
; the car is now (not a gap's line); midG on to the next record's line
.macro OLD_REC from, to, L, D, P, M, Q
    .local same, gap, done
    lda from + 2 * RECS + 1 + L, x
.if M                                       ; (from a moved-on picture: its slide put back
    clc                                     ; first, prevG's high byte)
    adc prevG + 1
    ror midT                                ; (bit 7: a carry)
    tay
    lda midT                                ; a carry, or that slide to the left: the other
    eor prevG + 1                           ; half (bit 7)
    sta prevF
    tya
.endif
    sec
    sbc midG + 1
    sta to + 2 * RECS + 1 + L, x
    ror midT                                ; (bit 7: no borrow)
    lsr a
    lsr a
    lsr a
    sta midT + 1
    lda from + 3 * RECS + 1 + L, x
    and #$E0
    ora midT + 1
    sta to + 3 * RECS + 1 + L, x
    lda midT                                ; a borrow, or the slide to the left, not both:
    eor midG + 1                            ; the other half
.if M
    eor prevF
.endif
    asl a
    lda from + 1 + L, x
    bcs same
    eor #4
same:
    sta to + 1 + L, x
    and #8
    sta midT
    lda from + RECS + 1 + L, x              ; the row
    sta to + RECS + 1 + L, x
    tay
    lda midT
    bne gap
    lda RowBase, y                          ; its band's page, + the line's pair of shades
    ldy #L
    clc
    adc (P), y
    sta to + 4 * RECS + 1 + L, x
    jmp done
gap:
    lda from + 4 * RECS + 1 + L, x
    sta to + 4 * RECS + 1 + L, x
done:
.if L < 60
    clc
    lda midG
    adc D
    sta midG
    lda midG + 1
    adc D + 1
    sta midG + 1
  .if M
    clc
    lda prevG
    adc Q
    sta prevG
    lda prevG + 1
    adc Q + 1
    sta prevG + 1
  .endif
.endif
.endmacro

.macro OLD_ALL from, to, M
    .assert FAR_N = 15 && SPLIT_SIX = 24, error, "OLD_ALL's lines"
    ldx player
    OLD_REC from, to, 0, midS2, finP, M, prevS2
    OLD_REC from, to, 2, midS2, finP, M, prevS2
    OLD_REC from, to, 4, midS2, finP, M, prevS2
    OLD_REC from, to, 6, midS2, finP, M, prevS2
    OLD_REC from, to, 8, midS2, finP, M, prevS2
    OLD_REC from, to, 10, midS2, finP, M, prevS2
    OLD_REC from, to, 12, midS2, finP, M, prevS2
    OLD_REC from, to, 14, midS2, finP, M, prevS2
    OLD_REC from, to, 16, midS2, finQ, M, prevS2
    OLD_REC from, to, 18, midS2, finQ, M, prevS2
    OLD_REC from, to, 20, midS2, finQ, M, prevS2
    OLD_REC from, to, 22, midS2, finQ, M, prevS2
    OLD_REC from, to, 24, midS4, finQ, M, prevS4
    OLD_REC from, to, 28, midS4, finQ, M, prevS4
    OLD_REC from, to, 32, midS4, finQ, M, prevS4
    OLD_REC from, to, 36, midS4, finQ, M, prevS4
    OLD_REC from, to, 40, midS4, finQ, M, prevS4
    OLD_REC from, to, 44, midS4, finQ, M, prevS4
    OLD_REC from, to, 48, midS4, finQ, M, prevS4
    OLD_REC from, to, 52, midS4, finQ, M, prevS4
    OLD_REC from, to, 56, midS4, finQ, M, prevS4
    OLD_REC from, to, 60, midS4, finQ, M, prevS4
.endmacro

; A = the player: their view as last drawn (the front buffer's records), moved on to where
; their car is now: slid and turned by the car's move since (the frame-between's sums:
; SlideParams), the stripes for where it is now, into the back buffer; the shapes placed
; afresh (on the road's edges as last worked out) and slid the same
.proc SplitOld
    pha
    jsr SetPlayer
    jsr MapGame
    jsr SkyStep
    pla
    tax
    lda hSkyX
    sta splitSky, x
    ldx player                              ; (one more picture moved on)
    inc splitM, x
    lda #8                                  ; (the limits: eight steps, sixteen units: a
    sta slideT                              ; picture drawn in full up to MAX_MOVED ago)
    asl a
    sta slideT2
    sta slideA
    asl a
    sta slideA2
    jsr SlideParams
    lda #0
    rol a
    sta splitN0 + 1                         ; (1: no slide)
    beq :+
    lda #0
    sta midAcc
    sta midAcc + 1
    sta midStep
    sta midStep + 1
:   lda midAcc                              ; the slide on the first line; two lines', four
    sta midG
    lda midAcc + 1
    sta midG + 1
    lda midStep
    asl a
    sta midS2
    lda midStep + 1
    rol a
    sta midS2 + 1
    lda midS2
    asl a
    sta midS4
    lda midS2 + 1
    rol a
    sta midS4 + 1
    lda lastAcc                             ; the slide the front's picture has (none: it was
    sta prevG                               ; drawn in full), to be put back; this one's
    lda lastAcc + 1                         ; for the next
    sta prevG + 1
    lda lastStep
    asl a
    sta prevS2
    lda lastStep + 1
    rol a
    sta prevS2 + 1
    lda prevS2
    asl a
    sta prevS4
    lda prevS2 + 1
    rol a
    sta prevS4 + 1
    lda lastAcc
    ora lastAcc + 1
    ora lastStep
    ora lastStep + 1
    sta prevF                               ; (nothing: from a picture drawn in full)
    lda midAcc
    sta lastAcc
    lda midAcc + 1
    sta lastAcc + 1
    lda midStep
    sta lastStep
    lda midStep + 1
    sta lastStep + 1
    lda prevF                               ; (from a moved-on picture: the slide less the
    beq :+                                  ; one it has, line by line: to a pixel)
    sec
    lda midG
    sbc prevG
    sta midG
    lda midG + 1
    sbc prevG + 1
    sta midG + 1
    sec
    lda midS2
    sbc prevS2
    sta midS2
    lda midS2 + 1
    sbc prevS2 + 1
    sta midS2 + 1
    sec
    lda midS4
    sbc prevS4
    sta midS4
    lda midS4 + 1
    sbc prevS4 + 1
    sta midS4 + 1
:   BANKC BANK_REND
    jsr StripesAt                           ; (the style's tables, the near stripes, finP, finQ)
    BANKC BANK_OLD
    lda back
    beq :+
    jsr OldB
    jmp @shapes
:   jsr OldA
@shapes:
    jsr MapGame
    lda oamN
    sta splitN0
    lda splitN0 + 1                         ; (the shapes slid as they go in: PutShape)
    lsr a
    lda #$80
    bcc :+
    lda #0
:   sta shSlide
    jsr PlaceRivals
    lda #0
    sta shSlide
    rts
.endproc

.segment "OLD"
.proc OldA
    OLD_ALL bufB, bufA, 0                   ; (from the front to the back)
    rts
.endproc
.proc OldB
    OLD_ALL bufA, bufB, 0
    rts
.endproc
.segment "OLD2"
.proc OldA2                                 ; (the front's a moved-on picture: prevG)
    OLD_ALL bufB, bufA, 1
    rts
.endproc
.proc OldB2
    OLD_ALL bufA, bufB, 1
    rts
.endproc
.segment "CODE"



; A = the player (whose view SplitOld has just moved on): the first half of its drawing in
; full, for where the car is now (RenderRoad's numbers and its left edge: ChainLeft); the
; road's numbers kept for SplitRight, the next picture
.proc SplitLeft
    sta pend
    jsr SetPlayer
    jsr MapGame
    lda wA                                  ; (what the view is drawn for: the slides after)
    sta wARender
    lda wA + 1
    sta wARender + 1
    lda wTheta + 1
    sta wThetaRender
    lda wTheta + 2
    sta wThetaRender + 1
    jsr RenderSetup
    jsr ChainLeft
    .repeat ::ROAD_ZP, k
        lda rEps + k
        sta chainZp + k
    .endrepeat
    lda prg8
    sta chainPrg8
    jmp MapGame
.endproc

; The second half: the right edge (ChainRight, from the numbers kept), the shapes placed on
; the road's edges and slid by the car's move since the first half (as SplitOld's), the edges
; slid the same, the records made from them (FinalizeSplit) into the back buffer
.proc SplitRight
    lda pend
    jsr SetPlayer
    jsr MapGame
    jsr SkyStep
    ldx player
    lda hSkyX
    sta splitSky, x
    lda #0
    sta splitM, x
    lda #8                                  ; (SplitOld's limits)
    sta slideT
    asl a
    sta slideT2
    sta slideA
    asl a
    sta slideA2
    jsr SlideParams
    lda #0
    rol a
    sta splitN0 + 1                         ; (1: no slide)
    beq :+
    lda #0
    sta midAcc
    sta midAcc + 1
    sta midStep
    sta midStep + 1
:   lda midAcc                              ; (the picture's slide, for the next SplitOld)
    sta lastAcc
    lda midAcc + 1
    sta lastAcc + 1
    lda midStep
    sta lastStep
    lda midStep + 1
    sta lastStep + 1
    .repeat ::ROAD_ZP, k
        lda chainZp + k
        sta rEps + k
    .endrepeat
    lda chainPrg8
    BANK8_A
    lda rBankA
    sta MMC5_PRGA
    lda rBankC
    sta MMC5_PRGC
    jsr ChainRight
    jsr MapGame
    lda splitN0 + 1                         ; the shapes, slid as they go in (PutShape)
    lsr a
    lda #$80
    bcc :+
    lda #0
:   sta shSlide
    jsr PlaceRivals
    lda #0
    sta shSlide
    lda splitN0 + 1
    bne :+
    BANKC BANK_OLD
    jsr SlideSpans
:   BANKC BANK_REND
    lda player
    jsr FinalizeSplit
    lda #$FF
    sta pend
    lda splitTurn
    eor #1
    sta splitTurn
    rts
.endproc

.segment "BSS"
pend:      .res 1           ; the player whose view is half drawn (SplitLeft), $FF: none
chainZp:   .res ROAD_ZP
chainPrg8: .res 1
.segment "CODE"

; one line L's edges (spans) slid by midG's high byte (no edge: left as it is); midG on by D
.macro SLIDE_SPAN L, D
    .local l, r
    ldx #0
    lda midG + 1
    bpl :+
    dex
:   sta midT
    stx midT + 1
    lda spanLH + L
    cmp #$FF
    beq l
    sec
    lda spanLL + L
    sbc midT
    sta spanLL + L
    lda spanLH + L
    sbc midT + 1
    sta spanLH + L
l:  lda spanRL + L
    ora spanRH + L
    beq r
    sec
    lda spanRL + L
    sbc midT
    sta spanRL + L
    lda spanRH + L
    sbc midT + 1
    sta spanRH + L
r:
.if L < 60
    clc
    lda midG
    adc D
    sta midG
    lda midG + 1
    adc D + 1
    sta midG + 1
.endif
.endmacro

.segment "OLD"
; the slide (midAcc at line 0, midStep a line) onto the edges of the lines with records
.proc SlideSpans
    .assert SPLIT_SIX = 24, error, "SlideSpans' lines"
    lda midAcc
    sta midG
    lda midAcc + 1
    sta midG + 1
    lda midStep
    asl a
    sta midS2
    lda midStep + 1
    rol a
    sta midS2 + 1
    lda midS2
    asl a
    sta midS4
    lda midS2 + 1
    rol a
    sta midS4 + 1
    .repeat 12, k
        SLIDE_SPAN 2 * k, midS2
    .endrepeat
    .repeat 10, k
        SLIDE_SPAN 24 + 4 * k, midS4
    .endrepeat
    rts
.endproc
.segment "CODE"

; X = a record, Y = its line -> the next record and line of the player's view; carry set
; past the last
.proc SplitNextRec
    cpy #SPLIT_SIX
    bcs :+
    iny
    iny
    inx
    inx
    clc
    rts
:   iny
    iny
    iny
    iny
    inx
    inx
    inx
    inx
    cpy #LINES
    rts
.endproc

.segment "CODE"


; The line interrupt's next line and record, by record, in a split screen (a view's line i
; starts 1.5 i scanlines into it)
IrqNextLineS:
    .byte 15, 18, 130, 21, 133, 24, 136, 27, 139, 30, 142, 33, 145, 36, 148, 39
    .byte 151, 42, 154, 45, 157, 48, 160, 51, 163, 57, 169, 0, 0, 63, 175, 0
    .byte 0, 69, 181, 0, 0, 75, 187, 0, 0, 81, 193, 0, 0, 87, 199, 0
    .byte 0, 93, 205, 0, 0, 99, 211, 0, 0, 105, 217, 0, 0, 111, 223, 119
    .byte 127, 0, 0, 0, 0, 0
IrqNextRecS:
    .byte 1, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17
    .byte 18, 19, 20, 21, 22, 23, 24, 25, 26, 29, 30, 0, 0, 33, 34, 0
    .byte 0, 37, 38, 0, 0, 41, 42, 0, 0, 45, 46, 0, 0, 49, 50, 0
    .byte 0, 53, 54, 0, 0, 57, 58, 0, 0, 61, 62, 0, 0, 63, 65, 64
    .byte 2, 66, 0, 0, 0, 0

.segment "GAME"

; Each game gets the other's cars: the other player (record 2) and their rival (record 1),
; where the other's game has them (the Game Boy's LinkApply, its packet taken straight from
; the other game: no glide, no lateness)
.proc SplitSync
    jsr @take                               ; the second player's (theirs is in) ...
    ldx #PK_N - 1
:   lda pkt, x
    sta pkt2, x
    dex
    bpl :-
    lda #0
    jsr SetPlayer
    jsr @take                               ; ... the first's
    ldx #PK_N - 1                           ; (the second's into the first's game)
:   lda pkt2, x
    ldy pkt, x
    sta pkt, x
    tya
    sta pkt2, x
    dex
    bpl :-
    jsr @give
    lda #1
    jsr SetPlayer
    ldx #PK_N - 1                           ; the first's into the second's
:   lda pkt2, x
    sta pkt, x
    dex
    bpl :-
    jmp @give

@take:                                      ; the packet of the player whose game is in
    jsr Position
    sta pkt + PK_POS + 1
    stx pkt + PK_POS
    lda wA + 1
    sta pkt + PK_X
    lda wState
    sta pkt + PK_STATE
    lda wSpeed + 1                          ; 8.8 units a frame -> 1/16 unit a frame
    cmp #16
    bcc :+
    lda #255
    bne :++
:   asl a
    asl a
    asl a
    asl a
    sta src
    lda wSpeed
    lsr a
    lsr a
    lsr a
    lsr a
    ora src
:   sta pkt + PK_PACE
    lda wRivals + R_FLAG                    ; their own rival (none at level 0)
    and #RF_PARKED
    eor #RF_PARKED
    sta pkt + PK_RIV
    lda wRivals + R_LAPS                    ; units ahead of their car: laps x 16384 + that
    asl a
    asl a
    asl a
    asl a
    asl a
    asl a
    clc
    adc wRivals + R_HI
    sta pkt + PK_RAHEAD + 1
    lda wRivals + R_LO
    sta pkt + PK_RAHEAD
    lda wRivals + R_AIM
    sta pkt + PK_RAIM
    lda wRivals + R_PACE
    cmp wRivCap
    bcc :+
    lda wRivCap
:   sta pkt + PK_RPACE
    rts

@give:                                      ; the packet into this game
    jsr Position                            ; how far their car is ahead of ours
    stx src
    sta src + 1
    sec
    lda pkt + PK_POS
    sbc src
    sta dst
    lda pkt + PK_POS + 1
    sbc src + 1
    sta dst + 1
    lda pkt + PK_X                          ; the other player, record 2
    sta wRivals + 2 * R_SIZE + R_A
    sta wRivals + 2 * R_SIZE + R_AIM
    lda pkt + PK_PACE
    sta wRivals + 2 * R_SIZE + R_PACE
    ldx #2 * R_SIZE
    lda pkt + PK_STATE
    cmp #STATE_OUT
    bne :+
    jsr Hide                                ; (out of the race: off the road)
    jmp @theirRival
:   jsr Put
@theirRival:
    ldx #R_SIZE                             ; their rival, record 1
    lda pkt + PK_RIV
    bne :+
    jmp Hide
:   clc                                     ; their car + how far ahead of it the rival is
    lda dst
    adc pkt + PK_RAHEAD
    sta dst
    lda dst + 1
    adc pkt + PK_RAHEAD + 1
    sta dst + 1
    lda pkt + PK_RAIM
    sta wRivals + R_SIZE + R_AIM
    lda pkt + PK_RPACE
    sta wRivals + R_SIZE + R_PACE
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
    bmi @down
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

.segment "GAME"

; The slide (SlideParams: midAcc at line D_TOP, midStep a line) onto this player's records in
; the back buffer (x less it, 9 bits) and onto the sprites just put for their view (splitN0 on)



; A = a line index -> A = the slide there, px (midAcc + line x midStep: its high byte)
.proc SlideAt
    sta midT + 1
    sta MMC5_MULA
    lda midStep
    sta MMC5_MULB
    clc
    lda MMC5_MULA
    adc midAcc
    lda MMC5_MULB
    adc midAcc + 1
    ldx midStep + 1                         ; (a line's share is small: its high byte 0 or -1,
    beq :+                                  ; then less the line x 256)
    sec
    sbc midT + 1
:   rts
.endproc

; a split view's scanline (0..95) -> the one-player line index there (1.5 scanlines a line)
SplitLineOf:
    .repeat 96, k
        .byte (k * 2) / 3
    .endrepeat


.segment "CODE"

; -> clk: scanlines since the vertical blank that began this picture's time (since x 262 + the
; screen's place: the line interrupt's next record, PhaseOf); X, Y kept
.proc Clock
    txa
    pha
:   ldx since
    lda splitI
    cpx since                               ; (a vertical blank between: again)
    bne :-
    cpx #8
    bcc :+
    ldx #7
:
    sta clk
    tya
    pha
    ldy clk
    lda PhaseOf, y
    clc
    adc SinceLo, x
    sta clk
    txa
    adc #0
    sta clk + 1
    pla
    tay
    pla
    tax
    rts
.endproc
SinceLo:
    .byte 0, 6, 12, 18, 24, 30, 36, 42
; splitI -> scanlines since the vertical blank (21 + the record's line; 0: the blank or above
; the first record, 66: below the last)
PhaseOf:
    .byte 15, 36, 148, 39, 151, 42, 154, 45, 157, 48, 160, 51, 163, 54, 166, 57
    .byte 169, 60, 172, 63, 175, 66, 178, 69, 181, 72, 184, 0, 0, 78, 190, 0
    .byte 0, 84, 196, 0, 0, 90, 202, 0, 0, 96, 208, 0, 0, 102, 214, 0
    .byte 0, 108, 220, 0, 0, 114, 226, 0, 0, 120, 232, 0, 0, 126, 238, 132
    .byte 140, 244, 253
