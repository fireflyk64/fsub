; fsub for the NES (MMC5): the frame, the interrupts, the cartridge's set-up.
; See ../README.md.

.include "gen.inc"
.include "defs.inc"

; work RAM at $6000: tables copied out of the ROM at the start (they are wanted while the
; banks they came in are switched away), then variables
Adjm     = $6000            ; ADJM[|c|][line], 128 bytes a row
RecipLo  = $7500
RecipHi  = $7600

.segment "ZEROPAGE"
dummy:   .res 1
frames:  .res 1             ; counts vertical blanks
since:   .res 1             ; ... since the picture on the screen went up
steps:   .res 1             ; frames the last picture stood: the game's steps for the next
ready:   .res 1             ; the back buffer is a whole picture: show it
back:    .res 1             ; which buffer is being drawn into (0: A, 1: B)
splitI:  .res 1             ; the next record the line interrupt hands to the screen
irqA:    .res 1
pNT:     .res 2             ; the front buffer's five arrays
pRow:    .res 2
pX:      .res 2
pLo:     .res 2
pBank:   .res 2
oamPage: .res 1             ; the sprites on the screen: the page of their copy
topBank: .res 1             ; the tiles of the top of the screen (the course map)
pad:     .res 1             ; the controller: A B Select Start Up Down Left Right
padNew:  .res 1
idle:    .res 2             ; turns of the wait for the vertical blank: the time to spare
trkBank: .res 1
trkStyle: .res 1
tMode:   .res 1             ; test: draw only what tReq asks for
tReq:    .res 1
tDone:   .res 1
tIdle:   .res 2
src:     .res 2
dst:     .res 2
wS:      .res 3             ; the car: along the lap, 16.8 (as the Game Boy's wS)
wA:      .res 2             ; ... across, 8.8
wTheta:  .res 3             ; ... its heading against the road, 8.16
wTrack:  .res 1

.segment "OAM"
oamA:    .res 256
oamB:    .res 256

.segment "BSS"
bufA:    .res 5 * RECS      ; the records: nt, row, x, lo, bank (RECS of each)
bufB:    .res 5 * RECS
wCurve3: .res 64            ; 3 x each chunk's bend

HUD_ROW = 88                ; the status bar's first row of pixels in the third nametable

.include "road.s"

.segment "CODE"

; ----------------------------------------------------------------------------------------
; The line interrupt: hand the next record to the screen.  It comes at the start of the
; scanline before the one the record is for; the last three writes fall in that line's
; horizontal blank (IRQ_DELAY moves them: tools/sweep.py).
; ----------------------------------------------------------------------------------------
.ifndef IRQ_DELAY
IRQ_DELAY = 0
.endif

.proc Irq
    pha
    txa
    pha
    tya
    pha
    bit MMC5_IRQSTAT
    ldy splitI
    lda (pNT), y
    sta PPUADDR
    lda (pRow), y
    sta PPUSCROLL
    lda IrqLine + 1, y                      ; (the next interrupt's line: this is time
    sta MMC5_IRQLINE                        ; that has to pass before the blank anyway)
    inc splitI
    lda (pLo), y
    sta irqA
    lda (pX), y
    tax
    lda (pBank), y
    ldy irqA
    .if ::IRQ_DELAY >= 2
        DELAY ::IRQ_DELAY
    .elseif ::IRQ_DELAY < 0
        .error "IRQ_DELAY"
    .endif
    sta MMC5_BG
    stx PPUSCROLL
    sty PPUADDR
    pla
    tay
    pla
    tax
    pla
    rti
.endproc

IrqLine:
    .byte SKY_Y - 1
    .repeat LINES, i
        .byte GROUND_Y - 1 + 2 * i
    .endrepeat
    .byte HUD_Y - 1, 0

; ----------------------------------------------------------------------------------------
; The vertical blank
; ----------------------------------------------------------------------------------------
.proc Nmi
    pha
    txa
    pha
    tya
    pha
    inc frames
    inc since
    lda ready
    beq @show
    lda since
    cmp #PIC_FRAMES
    bcc @show
    sta steps
    lda #0
    sta ready
    sta since
    lda back                                ; the buffer drawn into goes up
    jsr SetFront
    lda back
    eor #1
    sta back
@show:
    lda #0
    sta OAMADDR
    lda oamPage
    sta OAMDMA
    lda #%10100010                          ; interrupt on, 8x16 sprites, the third nametable
    sta PPUCTRL
    bit PPUSTATUS
    lda #0
    sta PPUSCROLL
    sta PPUSCROLL
    lda topBank
    sta MMC5_BG
    lda #0
    sta splitI
    lda IrqLine
    sta MMC5_IRQLINE
    lda #$80
    sta MMC5_IRQSTAT
    lda #%00011110                          ; background and sprites, no clipping
    sta PPUMASK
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
    lda FrontLo, x
    sta pNT
    lda FrontHi, x
    sta pNT + 1
    clc
    lda pNT
    adc #RECS
    sta pRow
    lda pNT + 1
    adc #0
    sta pRow + 1
    clc
    lda pRow
    adc #RECS
    sta pX
    lda pRow + 1
    adc #0
    sta pX + 1
    clc
    lda pX
    adc #RECS
    sta pLo
    lda pX + 1
    adc #0
    sta pLo + 1
    clc
    lda pLo
    adc #RECS
    sta pBank
    lda pLo + 1
    adc #0
    sta pBank + 1
    lda OamPages, x
    sta oamPage
    rts
.endproc

FrontLo: .byte <bufA, <bufB
FrontHi: .byte >bufA, >bufB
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

    ; the tables kept in work RAM
    BANKC BANK_RTAB
    lda #<AdjmRom
    sta src
    lda #>AdjmRom
    sta src + 1
    lda #<Adjm
    sta dst
    lda #>Adjm
    sta dst + 1
    ldx #>(ADJM_SIZE + 255)
    jsr CopyPages
    ldx #0
:   lda RecipLoRom, x
    sta RecipLo, x
    lda RecipHiRom, x
    sta RecipHi, x
    inx
    bne :-

    lda #CHR_BLANK
    sta MMC5_SPR0
    sta MMC5_SPR1
    sta topBank

    ; palettes: the ground's four greys (entry n is shade 3 - n)
    lda #$3F
    sta PPUADDR
    lda #$00
    sta PPUADDR
    ldx #0
:   lda Greys, x
    sta PPUDATA
    inx
    cpx #32
    bne :-

    lda wTrack
    jsr LoadTrack

    lda #0
    sta MMC5_EXMODE                         ; the extra RAM is a nametable now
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
    lda #%10100010
    sta PPUCTRL
    cli
    jmp Main
.endproc

Greys:
    .repeat 8
        .byte $0F, $00, $10, $30
    .endrepeat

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
    rts
.endproc

; ----------------------------------------------------------------------------------------
; One picture into the back buffer
; ----------------------------------------------------------------------------------------
.macro EDGE_RECS buf
    lda #8
    sta buf
    sta buf + RECS - 1
    lda #SKY_Y
    sta buf + RECS
    lda #HUD_ROW
    sta buf + 2 * RECS - 1
    lda #0
    sta buf + 2 * RECS
    sta buf + 3 * RECS - 1
    lda #(SKY_Y & $38) << 2
    sta buf + 3 * RECS
    lda #(HUD_ROW & $38) << 2
    sta buf + 4 * RECS - 1
    lda topBank
    sta buf + 4 * RECS
    sta buf + 5 * RECS - 1
.endmacro

.proc DrawPicture
.ifndef NOROAD
    jsr RenderRoad
.endif
.ifndef NOFIN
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
; The main loop: a picture, then wait for it to go up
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
    lda tReq                                ; test: the state is put in from outside
    beq @wait
    lda #0
    sta tReq
    lda wTrack
    clc
    adc #BANK_TRK0
    cmp trkBank
    beq @draw
    jsr NewTrack
    jmp @draw
@play:
    jsr ReadPad
    jsr FreeDrive
@draw:
    lda idle
    sta tIdle
    lda idle + 1
    sta tIdle + 1
    jsr DrawPicture
    inc tDone
    lda #1
    sta ready
    jmp Main
.endproc

; another track: the screen off while its ground is loaded
.proc NewTrack
    lda frames                              ; from the next vertical blank
:   cmp frames
    beq :-
    lda #0
    sta PPUCTRL
    sta PPUMASK
    sta MMC5_IRQSTAT
    lda wTrack
    jsr LoadTrack
    lda #%10100010
    sta PPUCTRL
    rts
.endproc

.proc ReadPad
    lda pad
    pha
    lda #1
    sta JOY1
    sta pad
    lsr a
    sta JOY1
:   lda JOY1
    lsr a
    rol pad
    bcc :-
    pla
    eor #$FF
    and pad
    sta padNew
    rts
.endproc

; Until the car's own handling is in: along the middle of the road at a steady speed;
; left and right move across, B and A turn the view, Select the next track.
.proc FreeDrive
    lda pad
    and #$08                                ; Up: go
    beq :+
    clc
    lda wS + 1
    adc #12
    sta wS + 1
    bcc :+
    inc wS + 2
    lda wS + 2
    and #63
    sta wS + 2
:   lda pad
    and #$02
    beq :+
    sec
    lda wA
    sbc #0
    sta wA
    lda wA + 1
    sbc #2
    sta wA + 1
:   lda pad
    and #$01
    beq :+
    clc
    lda wA + 1
    adc #2
    sta wA + 1
:   lda pad
    and #$40                                ; B: turn left
    beq :+
    sec
    lda wTheta + 1
    sbc #$40
    sta wTheta + 1
    bcs :+
    dec wTheta + 2
:   lda pad
    and #$80                                ; A: turn right
    beq :+
    clc
    lda wTheta + 1
    adc #$40
    sta wTheta + 1
    bcc :+
    inc wTheta + 2
:   lda padNew
    and #$20
    beq :+
    inc wTrack
    lda wTrack
    cmp #TRACKS
    bcc @new
    lda #0
    sta wTrack
@new:
    jsr NewTrack
:   rts
.endproc

.segment "VECTORS"
    .word Nmi, Reset, Irq
