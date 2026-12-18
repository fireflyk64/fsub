; fsub for the NES (MMC5): the frame, the interrupts, the cartridge's set-up.
; See ../README.md.

.include "gen.inc"
.include "defs.inc"

; work RAM at $6000: a table copied out of the ROM at the start (it is wanted while the
; bank it came in is switched away), then variables
RecipLo  = $6000            ; 2^18 / n
RecipHi  = $6100

.segment "ZEROPAGE"
dummy:   .res 1
player:  .res 1             ; a split screen (src/split.s): whose game is in: 0, 1
splitOn: .res 1             ; bit 7: a split screen
ramBank: .res 1             ; the work RAM's bank at $6000 (0, or 4: the second player's)
prg8:    .res 1             ; the bank at $8000 (with bit 7), as the main program set it
frames:  .res 1             ; counts vertical blanks
since:   .res 1             ; ... since the picture on the screen went up
steps:   .res 1             ; frames the last picture stood: the game's steps for the next
ready:   .res 1             ; the back buffer is a whole picture: show it
back:    .res 1             ; which buffer is being drawn into (0: A, 1: B)
splitI:  .res 1             ; the next record the line interrupt hands to the screen
nmiOn:   .res 1             ; the vertical blank's interrupt is on
inMenu:  .res 1             ; no race on the screen: no line interrupts, no sprites
xqN:     .res 1             ; cells waiting in xq*
xqBusy:  .res 1             ; ... being added to: the vertical blank leaves them
xqP:     .res 2
palDirty: .res 1            ; palBG has changed: the vertical blank writes it
irqA:    .res 1
irqSA:   .res 1             ; the line interrupt's registers
irqLineP: .res 2            ; its tables: the next line, the next record (one player, two)
irqRecP: .res 2
irqFirst: .res 1
irqSX:   .res 1
irqSY:   .res 1
pNT:     .res 2             ; the front buffer's NT and X for MidApply
pX:      .res 2
oamPage: .res 1             ; the sprites on the screen: the page of their copy
topBank: .res 1             ; the tiles of the top of the screen (the course map)
pad2:    .res 1
pad:     .res 1             ; the controller as read: A B Select Start Up Down Left Right
hKeys:   .res 1             ; ... and as the game has it: the Game Boy's bits (PADF_*)
hNewKeys: .res 1            ; ... the ones that went down this picture
hSteps:  .res 1             ; the game's steps still to make for this picture
hStepsN: .res 1             ; ... and how many it was (the frames the last picture stood)
hFrame:  .res 1             ; counts pictures
hDriven: .res 1             ; counts the game's steps
hSkyX:   .res 1             ; the sky's scroll for the picture being made
idle:    .res 2             ; turns of the wait for the vertical blank: the time to spare
trkBank: .res 1
trkStyle: .res 1
tMode:   .res 1             ; test: 1 draw only what tReq asks for (tools/check.py);
tReq:    .res 1             ;   2 make tSteps of the game's steps with tKeys held, tNew new
tDone:   .res 1             ;   down, and draw nothing (the logic against the Game Boy's);
                            ;   tSteps 0: InitCar, the car as a race starts;
                            ;   3 a picture of play as tReq asks, with tKeys, tNew and tSteps
                            ;   for the pad and the frames gone by (tools/check_game.py);
                            ;   tSteps 0: the picture alone, with its sprites
tIdle:   .res 2
tKeys:   .res 1
tNew:    .res 1
tSteps:  .res 1
src:     .res 2
dst:     .res 2
zpGame:                     ; (a race's start clears the zero page from here)

.segment "LOWBSS"           ; (not in the work RAM: its bank is a player's in a split screen)
xqLo:    .res 48            ; cells of the third nametable for the vertical blank to write:
xqHi:    .res 48            ; the address in the extra RAM, the tile
xqVal:   .res 48

.segment "OAM"
oamA:    .res 256
oamB:    .res 256

.segment "BSS"
; Each front/back pair has identical low address bytes. This keeps
; every indexed IRQ read on-page, and only high bytes change at vblank.
BANK_OFF = $200
bufA: .res 256
bufB: .res 256
.ifndef SOLO
bankA: .res 256
bankB: .res RECS
.endif

.segment "WBSS"
wTrack:  .res 1             ; the menu's lines, in its order (kept from race to race)
wCar:    .res 1
wLevel:  .res 1
wMode:   .res 1
wEngine: .res 1
wColour: .res 1
wMenuRow: .res 1
hRand:   .res 1
wKeptEnd:                   ; (a race's start clears work RAM from here)
palBG:   .res 32            ; the palettes: the background's 16 colours, the sprites' 16
wCurve3: .res 64            ; the track's tables, copied from its bank, all by chunk: 3 x the
wPaceTab: .res 64           ; bend, the field's pace, what lies on the road, the crosswind,
wThings: .res 64            ; the scenery (bit 7: ice)
wWind:   .res 64
wScenery: .res 64

.ifdef SOLO
.include "solo.inc"
.else
.include "road.s"
.endif
.include "sprites.s"
.include "drive.s"
.include "rivals.s"
.include "objects.s"
.include "hud.s"
.include "sound.s"
.include "music.s"
.include "menu.s"
.include "scene.s"
.include "bar.s"
.ifdef SOLO
.include "solo.s"
.else
.include "mid.s"
.include "split.s"
.include "grass.s"

.segment "CODE"

; ----------------------------------------------------------------------------------------
; The line interrupt: hand the next record to the screen.  It comes at the start of the
; scanline before the one the record is for; the last three writes fall in that line's
; horizontal blank (IRQ_DELAY moves them: tools/sweep.py).
; ----------------------------------------------------------------------------------------
.ifndef IRQ_DELAY
IRQ_DELAY = 1
.endif

; Copy the fixed-cycle part to internal RAM at reset. Patch its absolute
; operands only with rendering off or at vblank, to avoid indirect loads.
; The IRQ computes the PPU address while waiting for hblank, freeing
; the main loop from calculating and buffering coarse X on every line.
.proc IrqTemplate
    sta irqSA
    stx irqSX
    sty irqSY
    bit MMC5_IRQSTAT
resume:
    ldy splitI
nt: lda bufA, y
    sta PPUADDR
row:lda bufA + RECS, y
    sta PPUSCROLL
    tax
line:
    lda IrqNextLine, y
    sta MMC5_IRQLINE
rec:lda IrqNextRec, y
    sta splitI
sx: lda bufA + 2 * RECS, y
    lsr
    lsr
    lsr
    ora CoarseY, x
    sta irqA
sx2:ldx bufA + 2 * RECS, y
bank:
    lda bufA + BANK_OFF, y
    ldy irqA
    .if ::IRQ_DELAY >= 2
        DELAY ::IRQ_DELAY
    .endif
    sta MMC5_BG
    stx PPUSCROLL
    sty PPUADDR
.ifdef BURST
    bit splitI
    bpl :+
    jmp Timed
:
.endif
    lda irqSA
    ldx irqSX
    ldy irqSY
    rti
.endproc
.segment "BSS"
Irq: .res .sizeof(IrqTemplate)
.segment "CODE"
.macro PATCH_IRQ field, ptr
    lda ptr
    sta Irq + IrqTemplate::field - IrqTemplate + 1
    lda ptr + 1
    sta Irq + IrqTemplate::field - IrqTemplate + 2
.endmacro

.ifdef BURST
.segment "ZEROPAGE"
burstRow: .res 2
burstDx: .res 1
.segment "CODE"
.align 256
HalfMove:
    .repeat 256, k
        .if k < 16
            .byte (k + 1) / 2
        .elseif k > 240
            .byte (-(256 - k) / 2) & 255
        .else
            .byte 0
        .endif
    .endrepeat
.endif
.align 256
CoarseY:
    .repeat 256, i
        .byte (i & $38) << 2
    .endrepeat
; By record: the scanline the interrupt after its own comes on, and that one's record.  The
; sky's, the far band's, the ground's lines (from QUAD_FROM on only every second one), the bar's.
IRQ_FIRST = MAP_END - 1
MAP_END   = 40              ; (the course map's three rows end here: blank down to the sky)
IrqNextLine:
    .byte SKY_Y - 1, BAND_Y - 1, GROUND_Y - 1
    .repeat LINES, i
        .if .defined(BURST) && i >= 40 && i < 49 && ((i-40) .mod 3) < 2
            .byte 0
        .elseif i = LINES - 1 || (i >= QUAD_FROM && i = LINES - 2)
            .byte HUD_Y - 1
        .elseif i >= QUAD_FROM
            .byte GROUND_Y - 1 + 2 * (i + 2)
        .else
            .byte GROUND_Y - 1 + 2 * (i + 1)
        .endif
    .endrepeat
    .byte HUD_Y + 8 - 1, 0
IrqNextRec:
    .byte 1, 2, 3
    .repeat LINES, i
        .if .defined(BURST) && i >= 40 && i < 49 && ((i-40) .mod 3) < 2
            .byte $80 | (REC0 + i + 1)
        .elseif i = LINES - 1 || (i >= QUAD_FROM && i = LINES - 2)
            .byte RECS - 2
        .elseif i >= QUAD_FROM
            .byte REC0 + i + 2
        .else
            .byte REC0 + i + 1
        .endif
    .endrepeat
    .byte RECS - 1, 0
.ifdef BURST
    .assert QUAD_FROM >= 49, error, "burst needs consecutive anchors"
    .assert IRQ_DELAY < 2, error, "burst assumes standard IRQ timing"
.endif
.assert <bufA = 0 && <bufB = 0, lderror, "IRQ reads must stay on page"
.assert >IrqNextLine = >(IrqNextLine + RECS - 1), lderror, "IRQ timing"
.assert >IrqNextRec = >(IrqNextRec + RECS - 1), lderror, "IRQ timing"

; ----------------------------------------------------------------------------------------
; The vertical blank
; ----------------------------------------------------------------------------------------
.proc Nmi
    pha
    txa
    pha
    tya
    pha
    lda #0                                  ; (the shared work RAM: the music's, the palettes)
    sta MMC5_RAMBANK
    GRASS_VBLANK                            ; (grass.s: first, to be done inside the blank)
    inc frames
    inc since
    lda ready
    beq @mid
    lda since
    cmp #PIC_FRAMES
    bcc @mid
.if ::SPLIT_FRAMES > ::PIC_FRAMES
    bit splitOn                             ; (a split screen: SPLIT_FRAMES at least)
    bpl :+
    cmp #SPLIT_FRAMES
    bcc @mid
:
.endif
    sta steps
    lda #0
    sta ready
    sta since
    lda #0                                  ; (a slide noted for the last picture: not now)
    sta hMid
    lda back                                ; the buffer drawn into goes up
    jsr SetFront
    lda back
    eor #1
    sta back
    lda #0                                  ; its sprites (the sprite memory keeps them
    sta OAMADDR                             ; while the picture is drawn: only a new
    lda oamPage                             ; picture's are copied)
    sta OAMDMA
    jmp @show
@mid:
    lda hMid                                ; the frame between: the slid picture's sprites
    cmp #2
    bne @show
    lda #0
    sta OAMADDR
    lda oamPage
    sta OAMDMA
@show:
    lda xqBusy                              ; cells of the third nametable to write
    bne @noCells
    ldx xqN
    beq @noCells
    lda #2
    sta MMC5_EXMODE
    ldy #0
:   lda xqLo - 1, x
    sta xqP
    lda xqHi - 1, x
    sta xqP + 1
    lda xqVal - 1, x
    sta (xqP), y
    dex
    bne :-
    stx xqN
    stx MMC5_EXMODE
@noCells:
    lda palDirty
    beq @noPal
    lda #0
    sta palDirty
    bit PPUSTATUS
    lda #$3F
    sta PPUADDR
    lda #$00
    sta PPUADDR
    ldx #0
:   lda palBG, x
    sta PPUDATA
    inx
    cpx #32
    bne :-
@noPal:
    lda #%10100010                          ; interrupt on, 8x16 sprites, the third nametable
    sta PPUCTRL
    bit PPUSTATUS
    lda #0
    sta PPUSCROLL
    sta PPUSCROLL
    lda topBank
    sta MMC5_BG
    lda inMenu
    bne @menu
    lda #0
    sta splitI
    lda irqFirst
    sta MMC5_IRQLINE
    lda #$80
    sta MMC5_IRQSTAT
    lda #%00011110                          ; background and sprites, no clipping
    sta PPUMASK
    bne @shown
@menu:
    lda #%00001010                          ; the background alone
    sta PPUMASK
@shown:
    ldx hMid                                ; the frame between (mid.s), the line interrupt let in
    beq :+
    lda #0
    sta hMid
    cli
    jsr MidApply
:   GRASS_NMI_TEST                          ; (nothing but in the build tools/check_grass_nmi.py makes)
    lda musBank                             ; the music and the sound's registers (music.s):
    beq :+                                  ; its bank in, and the main program's back
    sta MMC5_PRG8
    jsr MusFrame
    lda prg8
    sta MMC5_PRG8
:   lda ramBank                             ; (the main program's bank again)
    sta MMC5_RAMBANK
    pla
    tay
    pla
    tax
    pla
    rti
.endproc

; A = the buffer (0, 1) the interrupts are to read
.proc SetFront
    tax
    lda #0
    sta pNT
    lda #2 * RECS
    sta pX
    txa
    clc
    adc #>bufA
    sta pNT + 1
.ifdef BURST
    sta burstRow + 1
    ldy #RECS
    sty burstRow
.endif
    sta pX + 1
    sta Irq + IrqTemplate::nt - IrqTemplate + 2
    sta Irq + IrqTemplate::row - IrqTemplate + 2
    sta Irq + IrqTemplate::sx - IrqTemplate + 2
    sta Irq + IrqTemplate::sx2 - IrqTemplate + 2
    adc #>BANK_OFF
    sta Irq + IrqTemplate::bank - IrqTemplate + 2
    PATCH_IRQ line, irqLineP
    PATCH_IRQ rec, irqRecP
    lda OamPages, x
    sta oamPage
    rts
.endproc

OamPages: .byte >oamA, >oamB

; ----------------------------------------------------------------------------------------
; Reset
; ----------------------------------------------------------------------------------------
.proc Reset
    sei
    cld
    ldx #$FF
    txs
    lda #0
    sta PPUCTRL
    sta PPUMASK
    sta APUSTATUS
    lda #$40
    sta JOY2                                ; no interrupt from the sound's frame counter
    lda #3
    sta MMC5_PRGMODE                        ; four 8 KB banks
    lda #1
    sta MMC5_CHRMODE                        ; 4 KB pages
    lda #2
    sta MMC5_RAMPROT1
    lda #1
    sta MMC5_RAMPROT2                       ; work RAM may be written
    lda #0
    sta MMC5_RAMBANK
    sta MMC5_CHRHI
    sta MMC5_IRQSTAT
    sta $5200                               ; no split screen of the MMC5's own
    lda #2
    sta MMC5_EXMODE                         ; its extra RAM: plain RAM while it is filled
    lda #%10100100                          ; nametables: the two of the console side by
    sta MMC5_NTMAP                          ; side (the ground), the extra RAM under both
    lda #$FF
    sta MMC5_PRGE
    bit PPUSTATUS
:   bit PPUSTATUS
    bpl :-
:   bit PPUSTATUS
    bpl :-

    ; RAM
    lda #0
    tax
:   sta $00, x
    sta $0200, x
    sta $0300, x
    sta $0400, x
    sta $0500, x
    sta $0600, x
    sta $0700, x
    inx
    bne :-
    .assert .sizeof(IrqTemplate) <= 128, error, "IRQ copy loop"
    ldx #.sizeof(IrqTemplate) - 1
:   lda IrqTemplate, x
    sta Irq, x
    dex
    bpl :-
    inx
    lda #$F0                                ; sprites off the screen
:   sta oamA, x
    sta oamB, x
    inx
    bne :-
    lda #0                                  ; the extra RAM: tile 0, palette 0
    tax
:   sta EXRAM, x
    sta EXRAM + $100, x
    sta EXRAM + $200, x
    sta EXRAM + $300, x
    inx
    bne :-

    ; the table kept in work RAM
    BANKC BANK_RTAB
    ldx #0
:   lda RecipLoRom, x
    sta RecipLo, x
    lda RecipHiRom, x
    sta RecipHi, x
    inx
    bne :-

    lda #CHR_SPRITES
    sta MMC5_SPR0
    lda #CHR_HULLS                          ; (the rivals' hulls: the tiles with an odd number)
    sta MMC5_SPR1

    lda #>oamA
    sta oamPage
    lda #1                                  ; RIVALS: ROOKIE to begin with, COLOUR: the
    sta wLevel                              ; afternoon (the Game Boy's starts at OFF)
    lda #2
    sta wColour
    jsr MapGame
    cli
    jmp Menu
.endproc

.endif

; copy X pages from (src) to (dst)
.proc CopyPages
    ldy #0
:   lda (src), y
    sta (dst), y
    iny
    bne :-
    inc src + 1
    inc dst + 1
    dex
    bne :-
    rts
.endproc

; ----------------------------------------------------------------------------------------
; A = the track: its bank, its bends, its ground's picture (the screen must be off)
; ----------------------------------------------------------------------------------------
.ifndef SOLO
.proc LoadTrack
    cmp #TRACKS
    bcc :+
    lda #0
:   sta wTrack
    clc
    adc #BANK_TRK0
    sta trkBank
    ora #$80
    sta MMC5_PRGA
    ldx #63
:   lda TrkCurve3, x
    sta wCurve3, x
    lda TrkPace, x
    sta wPaceTab, x
    lda TrkThings, x
    sta wThings, x
    lda TrkWind, x
    sta wWind, x
    lda TrkScenery, x
    sta wScenery, x
    dex
    bpl :-
    lda TrkStyle
    sta trkStyle
    ; the ground's two nametables
    BANK8 BANK_MAPS
    lda trkStyle
    asl a
    asl a
    asl a                                   ; 2 KB a style
    clc
    adc #>GroundMap0
    sta src + 1
    lda #0
    sta src
    bit PPUSTATUS
    lda #$20
    sta PPUADDR
    lda #$00
    sta PPUADDR
    ldx #8
    ldy #0
:   lda (src), y
    sta PPUDATA
    iny
    bne :-
    inc src + 1
    dex
    bne :-
    ; the third nametable (the course map, the sky, the status bar) and the palettes
    BANK8 BANK_SCREEN
    lda wTrack
    asl a
    asl a                                   ; 1 KB a track
    clc
    adc #>ScreenImg
    sta src + 1
    lda #<EXRAM
    sta src
    sta dst
    lda #>EXRAM
    sta dst + 1
    lda #2
    sta MMC5_EXMODE                         ; (plain RAM while it is filled)
    ldx #4
    jsr CopyPages
    lda #0
    sta MMC5_EXMODE
    lda wTrack                              ; the course map's places by step: 512 bytes
    asl a                                   ; a track, x then y (the bank is still in)
    clc
    adc #>MapXY
    sta src + 1
    lda #<MapXY
    sta src
    lda #<wMapX
    sta dst
    lda #>wMapX
    sta dst + 1
    ldx #2
    jsr CopyPages
    lda wTrack
    clc
    adc #CHR_TOP0
    sta topBank
    lda wTrack                              ; the track's song
    jmp MusicStart
.endproc

.endif

; palSet = the 32 colours of the track's scenery A (0..2) at the menu's COLOUR
; (PalSets is 32 bytes for each track, COLOUR, scenery; the game's bank is put back at $8000)
.proc LoadPalSet
    sta dst
    lda wTrack
    asl a
    asl a
    adc wTrack                              ; x 5
    adc wColour
    sta dst + 1
    asl a
    adc dst + 1                             ; x 3
    adc dst
    sta dst                                 ; under 75
    lda #0
    sta dst + 1
    lda dst
    .repeat 5
        asl a
        rol dst + 1
    .endrepeat
    sta dst
    lda dst + 1
    adc #>PalSets                           ; (PalSets is at the start of a page)
    sta dst + 1
    BANK8 BANK_PALS
    ldy #31
:   lda (dst), y
    sta palSet, y
    dey
    bpl :-
    BANK8 BANK_GAME
    rts
.endproc

; ----------------------------------------------------------------------------------------
; One picture into the back buffer
; ----------------------------------------------------------------------------------------
.ifndef SOLO
.macro EDGE_RECS buf
    ; below the course map and below the bar: the blank rows; the sky, the far band, the bar
    lda #8                                  ; (all in the third nametable)
    sta buf
    sta buf + 1
    sta buf + 2
    sta buf + RECS - 2
    sta buf + RECS - 1
    lda #BLANK_ROW
    sta buf + RECS
    sta buf + 2 * RECS - 1
    lda #SKY_ROW
    sta buf + RECS + 1
    lda #BAND_ROW
    sta buf + RECS + 2
    lda #HUD_ROW
    sta buf + 2 * RECS - 2
    lda #0
    sta buf + 2 * RECS
    sta buf + 3 * RECS - 2
    sta buf + 3 * RECS - 1
    lda hSkyX                               ; the sky's own scroll
    sta buf + 2 * RECS + 1
    sta buf + 2 * RECS + 2
    lda topBank
    sta buf + BANK_OFF
    sta buf + BANK_OFF + 1
    sta buf + BANK_OFF + 2
    sta buf + BANK_OFF + RECS - 1
    lda #CHR_BAR
    sta buf + BANK_OFF + RECS - 2
.endmacro

.proc DrawPicture
    lda wA                                  ; (what the picture is drawn for: mid.s)
    sta wARender
    lda wA + 1
    sta wARender + 1
    lda wTheta + 1
    sta wThetaRender
    lda wTheta + 2
    sta wThetaRender + 1
.ifndef NOROAD
    bit roadDone
    bmi :+
    jsr RenderRoad
:   lda #0
    sta roadDone
.endif
    jsr MapGame                             ; the cars' shapes (the game's banks; Finalize
    lda tMode                               ; maps its own)
    beq :+
    cmp #3
    beq :+
    jsr OamBegin                            ; (the road's check wants the ground alone)
    jsr OamEnd
    jmp :++
:   jsr PlaceRivals
:
.ifndef NOFIN
    BANKC BANK_REND
    jsr Finalize
.endif
    ; the sky's record and the status bar's (both in the third nametable)
    lda back
    bne :+
    EDGE_RECS bufA
    rts
:   EDGE_RECS bufB
    rts
.endproc


; ----------------------------------------------------------------------------------------
; The main loop: a picture, then wait for it to go up.  As the original Game Boy's build of
; fsub2 (its MainLoop under IF DEF(DMG)): a picture stands two frames (three if the next is
; late), and the game is stepped once for every frame the last one stood.
; ----------------------------------------------------------------------------------------
.proc Main
    lda #0
    sta idle
    sta idle + 1
@wait:                                      ; (14 cycles a turn)
    inc idle
    bne :+
    inc idle + 1
:   lda ready
    bne @wait
    lda tMode
    beq @play
    lda tReq                                ; a test: what to do is put in from outside
    beq @wait
    lda #0
    sta tReq
    sta roadDone                            ; tests inject new camera coordinates
    sta preDone
    lda tMode
    cmp #3
    beq @test3
    cmp #2
    beq @logic
    jsr GrassUndo                           ; (grass.s: the ground as LoadTrack puts it)
    lda wTrack
    clc
    adc #BANK_TRK0
    cmp trkBank
    beq :+
    jsr NewTrack
:   jmp @draw
@logic:
    lda tKeys
    sta hKeys
    lda tNew
    sta hNewKeys
    lda tSteps
    sta hSteps
    sta hStepsN
    jsr MapGame
    lda tSteps                              ; (no steps: the car as a race starts, for wCar)
    bne :+
    jsr InitCar
    jmp :++
:   jsr GameSteps
:   inc tDone
    jmp Main
@test3:                                     ; (test 3: play, the pad and the frames gone by
    lda tSteps                              ; put in from outside)
    beq @alone
    sta hSteps
    sta hStepsN
    lda tKeys
    sta hKeys
    lda tNew
    sta hNewKeys
    jsr MapGame
    jmp @game
@alone:                                     ; (tSteps 0: the picture alone, its sprites too,
    lda wTrack                              ; for the drawing's checks: check_place.py,
    clc                                     ; check_objdraw.py; another track loaded first)
    adc #BANK_TRK0
    cmp trkBank
    beq :+
    jsr NewTrack
:   jsr MapGame
    jmp @draw
@play:
    bit splitOn
    bpl :+
    jmp SplitPicture
:   bit preDone                             ; (the steps made while the last picture waited:
    bpl :+                                  ; it is up now, the frame between's slide for it)
    jsr MapGame
    jsr MidPost
    jmp @draw
:   lda steps
    bne :+
    lda #PIC_FRAMES
:   sta hSteps
    sta hStepsN
    jsr ReadKeys
    jsr MapGame
    lda hKeys                               ; Select and Start together: the menu
    and #PADF_SELECT | PADF_START
    cmp #PADF_SELECT | PADF_START
    bne @game
    jmp Menu
@game:
    jsr UpdateHud
    jsr UpdateMap
    jsr RaceKeys                            ; (Start, Select: the Game Boy's MainLoop)
@steps:
    jsr GameSteps
@draw:
    lda #0
    sta preDone
    lda idle
    sta tIdle
    lda idle + 1
    sta tIdle + 1
    lda tMode                               ; (the road's check wants the palette it began with)
    beq :+                                  ; (and the game's own check, mode 3, does too)
    cmp #3
    bne :++
:   jsr MapGame
    jsr SkyStep                             ; (the sky for this picture's state)
:   jsr DrawPicture
    jsr MapGame
    lda tMode
    beq :+
    cmp #3
    bne :++
:   jsr SceneStep
    jsr IceStep
    jsr GrassStep
:
    inc hFrame
    inc tDone
    lda #1
    sta ready
    ; The next picture's steps, while this one waits to go up (as SplitPicture): as many as
    ; the frames it will have stood (the vertical blank's count + 1, PIC_FRAMES at least), or
    ; the count the blank has already set (it has gone up)
    lda tMode
    ora preOff                              ; (tools/check_grass.py: the game as drawn)
    bne @main
:   lda hMid                                ; (the last frame between applied first: its
    bne :-                                  ; numbers are made again)
    lda since
    ldx ready
    beq @up
    clc
    adc #1
    cmp #PIC_FRAMES
    bcs @pre
    lda #PIC_FRAMES
    bne @pre
@up:
    lda steps
@pre:
    sta hSteps
    sta hStepsN
    jsr ReadKeys
    jsr MapGame
    lda hKeys                               ; (Select and Start: the menu, left to the
    and #PADF_SELECT | PADF_START           ; picture's turn)
    cmp #PADF_SELECT | PADF_START
    beq @main
    jsr UpdateHud
    jsr UpdateMap
    jsr RaceKeys
    lda #$80
    sta preNow
    jsr GameSteps
    lda #0
    sta preNow
.ifndef NOROAD
    ; Spans are independent of both display buffers. Get a head start
    ; while the last picture waits to flip, unless MidPost needs the CPU.
    lda ready
    beq :+
    lda midNew
    cmp #2
    beq :+
    jsr RenderRoad
    lda #$80
    sta roadDone
:
.endif
    lda #$80
    sta preDone                             ; (up already or not: @play's MidPost)
@main:
    jmp Main
.endproc

.endif

; The game's steps for one picture: hSteps of them.
.proc GameSteps
@step:
    jsr Drive
    inc hDriven
.ifndef SOLO
    lda hSteps                              ; after the first step: the frame between
    cmp hStepsN
    bne :+
    lda tMode
    ora splitOn
    bne :+
    jsr MidNote
    bit preNow                              ; (made ahead: MidPost once the picture is up)
    bmi :+
    jsr MidPost
:
.endif
    jsr RaceRules
    jsr MoveRivals
    jsr UpdateObjects
    lda player                              ; (the second player's game: no engine note)
    bne :+
    jsr DriveSound
:
    lda #0                                  ; (a press counts once)
    sta hNewKeys
    dec hSteps
    bne @step
    rts
.endproc

; A = a tile for the cell of the third nametable at (dst): the next vertical blank writes it
.proc XPut
    pha
    lda #1
    sta xqBusy
    ldx xqN
    cpx #48
    bcs @full                               ; (more than a blank can take: wait for it)
    pla
    sta xqVal, x
    lda dst
    sta xqLo, x
    lda dst + 1
    sta xqHi, x
    inc xqN
    lda #0
    sta xqBusy
    rts
@full:
    lda #0
    sta xqBusy
    jsr WaitFrame
    pla
    jmp XPut
.endproc

; wait for the next vertical blank to have been
.proc WaitFrame
    lda frames
:   cmp frames
    beq :-
    rts
.endproc

; the screen off (from the next vertical blank), no interrupts from it
.proc ScreenOff
    lda nmiOn
    beq :+
    jsr WaitFrame
:   lda #0
    sta nmiOn
    sta PPUCTRL
    sta PPUMASK
.ifdef SOLO
    sta $E000
.else
    sta MMC5_IRQSTAT
.endif
    sta ready
    sta xqN
    sta gqN
    rts
.endproc

.proc ScreenOn
    lda #1
    sta nmiOn
.ifdef SOLO
    lda #%10100000
.else
    lda #%10100010
.endif
    sta PPUCTRL
    rts
.endproc

; A race from its start: the track, the car, the field (the menu's lines say which).
.proc StartRace
    ldx #$FF
    txs
    jsr ScreenOff
    lda #0                                  ; the game's RAM, but for the menu's lines
    ldx #<zpGame
:   sta $00, x
    inx
    bne :-
    ldx #$9F
:   sta $0100, x
    dex
    cpx #$FF
    bne :-
.ifdef SOLO
    sta dst                                 ; page-aligned, stop before MMC3 registers
    lda #>wKeptEnd
    sta dst + 1
    ldy #<wKeptEnd
.else
    lda #<wKeptEnd
    sta dst
    lda #>wKeptEnd
    sta dst + 1
    ldy #0
.endif
    lda #0
:   sta (dst), y
    iny
    bne :-
    inc dst + 1
    ldx dst + 1
    cpx #$80
    bne :-
    sta hFrame                              ; (the Game Boy's Start clears all its HRAM: the
    sta hDriven                             ; rivals and the race's rules count by these)
    lda #$FF
    sta hKeys
    lda wTrack
    jsr LoadTrack
    jsr MapGame
.ifndef SOLO
    lda wCar                                ; the player's car: its page of the sprites' tiles
    and #3
    clc
    adc #CHR_SPRITES
    sta MMC5_SPR0
    lda #0
    sta splitOn
    sta preDone
    sta roadDone
    sta player
    lda wMode
    cmp #MODE_LINK
    bne @one
    lda #<IrqNextLineS
    sta irqLineP
    lda #>IrqNextLineS
    sta irqLineP + 1
    lda #<IrqNextRecS
    sta irqRecP
    lda #>IrqNextRecS
    sta irqRecP + 1
    lda #SPLIT_BAND1 - 1
    sta irqFirst
    jmp SplitStart
@one:
    lda #<IrqNextLine
    sta irqLineP
    lda #>IrqNextLine
    sta irqLineP + 1
    lda #<IrqNextRec
    sta irqRecP
    lda #>IrqNextRec
    sta irqRecP + 1
    lda #IRQ_FIRST
    sta irqFirst
.else
    lda #0
    sta player
    sta splitOn
.endif
    jsr RaceInit
    lda #0
    sta back
    jsr DrawPicture
    lda #1
    sta back
    jsr DrawPicture
    lda #0
    jsr SetFront
    lda #1
    sta back
    lda #0
    sta inMenu
    jsr ScreenOn
    jmp Main
.endproc

; Between races (the Game Boy's MainLoop): Start once the race is over, the same race again
; (in colour the next hour: morning, afternoon, sunset, evening ...); Select the engine note
; on or off, or once the race is over the menu.  hNewKeys and wState: the player's whose game
; is in.  (Returns only if neither.)
.proc RaceKeys
    lda hNewKeys
    and #PADF_START
    beq @noAgain
    lda wState
    cmp #STATE_DONE
    bcc @noAgain
    lda #0
    jsr SetPlayer
    lda wColour
    beq :+
    and #3
    clc
    adc #1
    sta wColour
:   jmp StartRace
@noAgain:
    lda hNewKeys
    and #PADF_SELECT
    beq @done
    lda wState
    cmp #STATE_DONE
    bcc @engine
    jmp SplitMenu
@engine:
    lda player                              ; (a split screen: the first player's note)
    bne @done
    lda wEngine
    eor #1
    sta wEngine
    jmp EngineApply
@done:
    rts
.endproc

; the game's three banks at $8000-$DFFF
.proc MapGame
.ifdef SOLO
    BANK8 BANK_GAME
.else
    BANK8 BANK_GAME
    BANKA BANK_GAME + 1
    BANKC BANK_GAME + 2
.endif
    rts
.endproc

; another track: the screen off while its ground is loaded
.proc NewTrack
    jsr ScreenOff
    lda wTrack
    jsr LoadTrack
    jmp ScreenOn
.endproc

; The controller -> hKeys, hNewKeys (the Game Boy's bits: PADF_*)
.proc ReadKeys
    lda #1
    sta JOY1
    sta pad
    sta pad2
    lsr a
    sta JOY1
:   lda JOY1
    lsr a
    rol pad
    bcc :-
:   lda JOY2                                ; (the second controller: a split screen's player)
    lsr a
    rol pad2
    bcc :-
    lda pad2
    lsr a
    lsr a
    lsr a
    lsr a
    tax
    lda pad2
    and #$0F
    tay
    lda KeysHi, x
    ora KeysLo, y
    tax
    eor hKeys2
    stx hKeys2
    and hKeys2
    sta hNewKeys2
    lda pad                                 ; A B Select Start Up Down Left Right
    lsr a
    lsr a
    lsr a
    lsr a
    tax
    lda pad
    and #$0F
    tay
    lda KeysHi, x
    ora KeysLo, y
    tax
    eor hKeys
    stx hKeys
    and hKeys
    sta hNewKeys
    rts
.endproc

KeysHi:                                     ; A B Select Start -> $01 $02 $04 $08
    .repeat 16, i
        .byte ((i >> 3) & 1) | (((i >> 2) & 1) << 1) | (((i >> 1) & 1) << 2) | ((i & 1) << 3)
    .endrepeat
KeysLo:                                     ; Up Down Left Right -> $40 $80 $20 $10
    .repeat 16, i
        .byte (((i >> 3) & 1) << 6) | (((i >> 2) & 1) << 7) | (((i >> 1) & 1) << 5) | ((i & 1) << 4)
    .endrepeat

.ifdef BURST
.include "smooth.s"
.endif

.segment "VECTORS"
    .word Nmi, Reset, Irq
