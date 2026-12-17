; MMC3 solo edition. The game occupies R6 and R7 except for short data
; reads and music in NMI. Only fixed code switches the program banks.
.segment "CODE"
OamPages: .byte >oamA, >oamB
MidKeep:
SetPlayer:
    rts
SplitMenu:
    jmp Menu

; R6 is the idle register selection. Both interrupts restore it. If
; interrupted between saving prg8 and writing the mapper, NMI restores
; the new bank before the interrupted store executes.
.proc Select8
    sta $8001
    rts
.endproc

; a*b = floor((a+b)^2/4) - floor((a-b)^2/4).
; Two pairs of aligned 512-byte tables, indexed by B with base set by A.
.align 256
Squares:
.repeat 2, plane
    .repeat 512, i
        .byte ((i*i/4) >> (plane*8)) & 255
    .endrepeat
.endrepeat
Differences:
.repeat 2, plane
    .repeat 512, i
        .byte ((((255-i)*(255-i))/4) >> (plane*8)) & 255
    .endrepeat
.endrepeat

.proc Multiply
    php
    pha
    tya
    pha
    lda factorA
    sta sqL
    sta sqH
    eor #255
    sta diffL
    sta diffH
    ldy factorB
    sec
    lda (sqL), y
    sbc (diffL), y
    sta product
    lda (sqH), y
    sbc (diffH), y
    sta product+1
    pla
    tay
    pla
    plp
    rts
.endproc

.segment "BOOT"
.proc Reset
    sei
    cld
    ldx #$FF
    txs
    lda #0
    sta PPUCTRL
    sta PPUMASK
    sta APUSTATUS
    sta $E000
    sta $A000                         ; vertical mirroring
    lda #$80
    sta $A001                         ; RAM enabled, writable
    lda #$40
    sta JOY2
    bit PPUSTATUS
:   bit PPUSTATUS
    bpl :-
    lda #0
    tax
:   .repeat 8, page
        sta $100*page, x
    .endrepeat
    inx
    bne :-
    lda #$F0
:   sta oamA, x
    sta oamB, x
    inx
    bne :-
    lda #$60
    sta dst+1
    lda #0
    ldy #0
    ldx #32
:   sta (dst), y
    iny
    bne :-
    inc dst+1
    dex
    bne :-
    ; Multiply's tables, before anything can call it (zero page is clear).
    lda #>Squares
    sta sqL+1
    lda #>(Squares+512)
    sta sqH+1
    lda #>Differences
    sta diffL+1
    lda #>(Differences+512)
    sta diffH+1
:   bit PPUSTATUS
    bpl :-
    lda #1
    sta wLevel
    sta $8000
    lda #16
    sta $8001                         ; R1 menu and HUD
    lda #2
    sta wColour
    lda #7
    sta $8000
    lda #BANK_GAME+1
    sta $8001
    lda #6
    sta $8000
    jsr MapGame
    cli
    jmp Menu
.endproc

.segment "CODE"
.proc UploadMenu
    lda #>EXRAM
    sta src+1
    ldx #4
    jmp Upload
.endproc

.proc Upload
    bit PPUSTATUS
    lda #$20
    sta PPUADDR
    lda #0
    sta PPUADDR
    sta src
    tay
:   lda (src), y
    sta PPUDATA
    iny
    bne :-
    inc src+1
    dex
    bne :-
    rts
.endproc

.proc LoadTrack
    sta wTrack
    lda #0
    sta since
    sta steps
    sta xqN
    lda #6
    sta $8000
    lda #16
    sta stepHi
    lda #32
    sta stepTop
    lda #128
    sta gapMask
    lda wTrack
    asl
    asl
    sta trkBank
    clc
    adc #$80
    sta src+1
    lda #0
    sta src
    BANK8 20
    ldy #0
:   lda (src), y
    sta wCurve3, y                   ; four contiguous 64-byte tables
    iny
    bne :-
    inc src+1
:   lda (src), y
    sta wScenery, y
    iny
    cpy #64
    bne :-
    inc src+1
    lda #<wMapX
    sta dst
    lda #>wMapX
    sta dst+1
    ldx #2
    jsr CopyPages
    lda wTrack
    and #3
    asl
    asl
    asl
    ora #$80
    sta src+1
    lda wTrack
    lsr
    lsr
    ora #$80+22
    BANK8_A
    ldx #8
    jsr Upload
    lda wTrack
    asl
    clc
    adc #18
    sta topBank
    lda wCar
    asl
    asl
    ldx #2
:   stx $8000
    sta $8001
    clc
    adc #1
    inx
    cpx #6
    bne :-
    stx $8000
    lda wTrack
    jmp MusicStart
.endproc

.proc SetFront
    tax
    lda OamPages, x
    sta oamPage
    txa
    clc
    adc #>bufA
    sta stepLo+1
    sta stepHi+1
    sta stepTop+1
    sta gapMask+1
    rts
.endproc

.proc Nmi
    pha
    txa
    pha
    tya
    pha
    sta $E000
    inc frames
    inc since
    lda inMenu
    bne @cells
    lda ready
    beq @cells
    lda since
    cmp #PIC_FRAMES
    bcc @cells
    sta steps
    lda #0
    sta since
    sta ready
    lda back
    jsr SetFront
    lda back
    eor #1
    sta back
    lda #0
    sta OAMADDR
    lda oamPage
    sta OAMDMA
@cells:
    bit PPUSTATUS
    lda xqBusy
    bne @palette
    ldx xqN
    beq @palette
:   lda xqHi-1, x
    sec
    sbc #>EXRAM-$20
    sta PPUADDR
    lda xqLo-1, x
    sta PPUADDR
    lda xqVal-1, x
    sta PPUDATA
    dex
    bne :-
    stx xqN
@palette:
    lda palDirty
    bne :+
    jmp @show
:   lda #0
    sta palDirty
    lda #$3F
    sta PPUADDR
    lda #0
    sta PPUADDR
    .repeat 32, i
        lda palBG+i
        sta PPUDATA
    .endrepeat
@show:
    lda #0
    sta $8000
    lda topBank
    sta $8001
    lda #6
    sta $8000
    lda #$A0
    sta PPUCTRL
    lda #0
    sta PPUSCROLL
    sta PPUSCROLL
    lda inMenu
    beq @race
    lda #$0A
    sta PPUMASK
    bne @music
@race:
    lda #$1E
    sta PPUMASK
    lda #87
    sta $C000
    sta $C001
    sta $E001
    ldy #48
    lda (stepLo), y
    sta sumX+1
    iny
    lda (stepLo), y
    sta sumX+2
    iny
    lda (stepLo), y
    sta motion
    lda #128
    sta sumX
    lda #0
    sta splitI
@music:
    lda musBank
    beq :+
    sta $8001
    jsr MusFrame
    lda prg8
    sta $8001
:   pla
    tay
    pla
    tax
    pla
    rti
.endproc

; The MMC3 counts A12 rises from 8x16 sprites in the right pattern
; table. One interrupt just before the road starts the timed section.
; Every three NTSC scanlines span exactly 341 CPU cycles. No DMC DMA.
.align 256
Depth:
.repeat 128, i
    .byte (((26624 / (12+i)) - 208) >> 1) & $FF
.endrepeat
.align 256
PhaseBank:
.repeat 256, i
    .byte 32 + ((i >> 2) & 6)
.endrepeat

.macro ROAD_WRITE
    lda Depth, x                       ; 32 cycles to choose the pattern bank
    clc
    adc motion
    tay
    lda PhaseBank, y
    sta irqTmp
    txa
    tay
    lda (gapMask), y
    ora irqTmp
    tay
    lda sumX+2                         ; 18 to the first scroll write
    and #1
    ora #$A0
    sta PPUCTRL
    lda sumX+1
    sta PPUSCROLL
    sta PPUSCROLL                      ; 8 through the CHR bank write
    sty $8001
.endmacro

.macro ADVANCE
    txa                                ; 47 cycles. One slope per eight rows.
    lsr
    lsr
    lsr
    tay
    clc
    lda sumX
    adc (stepLo), y
    sta sumX
    lda sumX+1
    adc (stepHi), y
    sta sumX+1
    lda sumX+2
    adc (stepTop), y
    sta sumX+2
    inx
.endmacro

.proc Irq
    sta irqSA
    stx irqSX
    sty irqSY
    sta $E000
    lda #0
    sta $8000
    tax
    DELAY 27                          ; leave room for IRQ entry jitter
    ; Each write + advance costs 105 cycles. Padding and branches
    ; add 9, 9 and 8, for 114 + 114 + 113 cycles.
@loop:
    ROAD_WRITE
    ADVANCE
    cpx #127
    bne :+
    jmp @last
:   DELAY 4
    ROAD_WRITE
    ADVANCE
    DELAY 9
    ROAD_WRITE
    ADVANCE
    DELAY 5
    jmp @loop
@last:
    DELAY 2
    ROAD_WRITE
    DELAY 93
    lda #$A0
    sta PPUCTRL
    lda #0
    sta PPUSCROLL
    sta PPUSCROLL
    lda topBank
    sta $8001
    lda #6
    sta $8000
    sta splitI
    lda irqSA
    ldx irqSX
    ldy irqSY
    rti
.endproc

; Camera translation matches the two-view strip projection. Angles are
; indexed in quarter steps, displacements in sixteenths of a unit.
.macro CAMERA_TABLE scale, shift
    .repeat 256, i
        .byte (((i-128)*67*scale >> shift) & $FF)
    .endrepeat
.endmacro
CameraLo: CAMERA_TABLE -58, 3
CameraHi: CAMERA_TABLE -58, 11
CameraSign: CAMERA_TABLE -58, 19
CameraSlopeL: CAMERA_TABLE 4, 3
CameraSlopeH: CAMERA_TABLE 4, 11
HalfWidth:
.repeat 64, i
    .byte ((6+i)*13+4)/8
.endrepeat

.proc Camera
    lda wTheta+1
    sta angle
    lda wTheta+2
    .repeat 2
        asl angle
        rol
    .endrepeat
    eor #128
    tax
    lda wA
    sta across
    lda wA+1
    .repeat 4
        cmp #128
        ror
        ror across
    .endrepeat
    sta across+1
    asl
    lda #0
    sbc #0
    eor #255
    sta signA
    clc
    lda CameraLo, x
    adc #128
    sta cam
    lda CameraHi, x
    adc #0
    sta cam+1
    lda CameraSign, x
    adc #0
    sta cam+2
    .repeat 3
        sec
        lda cam
        sbc across
        sta cam
        lda cam+1
        sbc across+1
        sta cam+1
        lda cam+2
        sbc signA
        sta cam+2
    .endrepeat
    asl across
    rol across+1
    sec
    lda CameraSlopeL, x
    sbc across
    sta camStep
    lda CameraSlopeH, x
    sbc across+1
    sta camStep+1
    asl
    lda #0
    sbc #0
    eor #255
    sta camStep+2
    rts
.endproc

; The next centre on the screen, biased by 768 as in ProjectLine.
.proc Anchor
    ldy offset
    lda (courseP), y
    sta nextX
    iny
    lda (courseP), y
    sta nextX+1
    iny
    lda (courseP), y
    iny
    sty offset
    PRODUCT_A
    sec
    lda product+1
    sbc halfT
    bcs :+
    dec nextX+1
:   clc
    adc nextX
    sta nextX
    bcc :+
    inc nextX+1
:   clc
    lda nextX
    adc cam+1
    sta nextX
    lda nextX+1
    adc cam+2
    clc
    adc #3
    ; The nametables repeat after 512 pixels. Keep the duplicate road
    ; outside the view, even with a hard turn and a sideways skid.
    cmp #3
    beq @store
    bcs @right
    cmp #2
    bcc @left
    bit nextX
    bmi @store
@left:
    lda #128
    sta nextX
    lda #2
    bne @store
@right:
    cmp #4
    bne @limit
    bit nextX
    bpl @store
@limit:
    lda #128
    sta nextX
    lda #4
@store:
    sta nextX+1
    clc
    lda cam
    adc camStep
    sta cam
    lda cam+1
    adc camStep+1
    sta cam+1
    lda cam+2
    adc camStep+2
    sta cam+2
    rts
.endproc

.proc RenderRoad
    jsr Camera
    lda wS+2
    lsr
    lsr
    lsr
    lsr
    clc
    adc trkBank
    ora #$80
    BANK8_A
    lda wS+1
    sta phase
    lda wS+2
    asl phase
    rol
    and #31
    ora #$80
    sta courseP+1
    lda phase
    and #$C0
    sta courseP
    lda wS
    sta phase
    lda wS+1
    .repeat 3
        asl phase
        rol
    .endrepeat
    and #$FE
    sta factorB
    lsr
    sta halfT
    lda #0
    sta offset
    sta renderP
    lda back
    clc
    adc #>bufA
    sta renderP+1
    jsr Anchor
    sec
    lda #0
    sbc nextX
    ldy #48
    sta (renderP), y
    lda #4                            ; screen centre 256 - (centre - 768)
    sbc nextX+1
    iny
    sta (renderP), y
    lda wS+1
    lsr
    iny
    sta (renderP), y
    ldx #0
@group:
    lda nextX
    sta axisLo, x
    lda nextX+1
    sta axisHi, x
    jsr Anchor
    ; Scroll moves opposite the road. Divide the signed difference
    ; by eight in 8.8 fixed point for the interrupt.
    sec
    lda axisLo, x
    sbc nextX
    sta delta
    lda axisHi, x
    sbc nextX+1
    sta delta+1
    txa
    tay
    lda delta
    .repeat 5
        asl
    .endrepeat
    sta (renderP), y
    tya
    ora #16
    tay
    lda delta+1
    sta phase
    lda delta
    .repeat 3
        lsr phase
        ror
    .endrepeat
    sta (renderP), y
    tya
    clc
    adc #16
    tay
    lda delta+1
    asl
    lda #0
    sbc #0
    eor #255
    sta (renderP), y

    inx
    cpx #16
    beq :+
    jmp @group
:   lda nextX
    sta axisLo+16
    lda nextX+1
    sta axisHi+16
    jmp MapGame
.endproc

; Project only the depth rows occupied by sprites. Average the neighbouring
; centres once for the halfway point and again for a quarter point.
.proc SpriteAxis
    sta hRd
    sec
    sbc #D_TOP
    sta phase
    lsr
    lsr
    tax
    lda axisLo, x
    sta center
    lda axisHi, x
    sta center+1
    lda phase
    and #3
    beq @place
    inx
    jsr @average
    lda phase
    lsr
    bcc @place
    lsr
    bcs :+
    dex
:   jsr @average
@place:
    ldx phase
    lda HalfWidth, x
    asl
    FACTOR_A
    lda hRa
    clc
    adc #64
    tay
    lda RFrac, y
    PRODUCT_B
    sec
    lda center
    sbc HalfWidth, x
    bcs :+
    dec center+1
:   clc
    adc product+1
    sta rvX
    lda center+1
    adc #0
    sta rvX+1
    rts
@average:
    clc
    lda axisLo, x
    adc center
    sta center
    lda axisHi, x
    adc center+1
    lsr
    sta center+1
    ror center
    rts
.endproc

.proc DrawPicture
    jsr RenderRoad
    jsr PlaceRivals
    ; The last half page is a per-line mask for the gap bank. Clear
    ; just the extent touched on this buffer's last use.
    ldy #51
    lda (renderP), y
    beq @new
    tax
    iny
    lda (renderP), y
    tay
    lda #0
:   sta (renderP), y
    iny
    dex
    bne :-
@new:
    ldy #51
    lda hGapN
    asl
    sta (renderP), y
    beq @done
    tax
    lda hGapD
    sec
    sbc #D_TOP
    asl
    ora #128
    iny
    sta (renderP), y
    tay
    lda #8
:   sta (renderP), y
    iny
    dex
    bne :-
@done:
    rts
.endproc

.proc Main
@picture:
    lda steps
    bne :+
    lda #PIC_FRAMES
:   sta hSteps
    sta hStepsN
    jsr ReadKeys
    lda hKeys
    and #PADF_SELECT | PADF_START
    cmp #PADF_SELECT | PADF_START
    bne :+
    jmp Menu
:   jsr UpdateHud
    jsr UpdateMap
    jsr RaceKeys
    jsr GameSteps
    jsr DrawPicture
    jsr SceneStep
    jsr IceStep
    inc hFrame
    lda #1
    sta ready
:   lda ready
    bne :-
    jmp @picture
.endproc
