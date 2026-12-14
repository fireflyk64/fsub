; fsub for the NES (MMC5).  So far: the ground's raster kernel, playing a recorded drive of the
; Game Boy Color game (tools/gen_nes.py).  README.md has the design.
;
; The ground is the Game Boy's own picture, a road of every width, one row a depth, in one
; nametable.  For each of the 80 ground lines the kernel sets, in the horizontal blank before
; it: which row of that picture the line shows and where (the split X/Y scroll: $2006, $2005,
; $2005, $2006) and which recoloured copy of the tiles it is drawn from (one MMC5 write: the
; stripes, in place of the Color's palette write).  The background is shown only for the 160
; columns the Game Boy has ($2001, twice a line): what the picture holds beyond them was
; never meant to be seen.

.include "gen.inc"

PPUCTRL   = $2000
PPUMASK   = $2001
PPUSTATUS = $2002
OAMADDR   = $2003
PPUSCROLL = $2005
PPUADDR   = $2006
PPUDATA   = $2007
OAMDMA    = $4014
MMC5_PRGMODE = $5100
MMC5_CHRMODE = $5101
MMC5_RAMP1   = $5102
MMC5_RAMP2   = $5103
MMC5_EXRAM   = $5104
MMC5_NTMAP   = $5105
MMC5_PRG8    = $5114            ; the 8 KB at $8000 ($80 | bank: ROM)
MMC5_SPR0    = $5123            ; sprites' 4 KB at $0000
MMC5_SPR1    = $5127            ; ... and at $1000
MMC5_BG      = $512B            ; the background's 4 KB
MMC5_CHRHI   = $5130
MMC5_SPLIT   = $5200
MMC5_IRQLINE = $5203
MMC5_IRQ     = $5204

MASK_OFF  = %00010000           ; sprites only (rendering stays on: the PPU keeps counting)
MASK_ON   = %00011010           ; ... and the background, its left column too
CTRL      = %10100000           ; NMI on, sprites 8x16 (the MMC5 then keeps their tiles apart
                                ; from the background's), background tiles at $0000

GROUND_Y  = 104                 ; first ground scanline (the Game Boy's line 56, its 144 centred)
IRQ_LINE  = GROUND_Y - 4        ; the first interrupt; the second, a line on, starts the kernel
.ifndef K_DELAY
K_DELAY   = 37                  ; from the second interrupt to the kernel: 5 cycles a unit
.endif
.ifndef K_FINE
K_FINE    = 1                   ; ... and single cycles (0..4)
.endif
.ifndef K_ON
K_ON      = 0                   ; cycles the background's switching on is put back (0..2)
.endif

; a picture's buffer: two pages
B_ROW  = $00                    ; 81 rows (the last unused: the kernel's last pass reads it)
B_X    = $58
B_LO   = $B0
B_BANK = $100

.segment "ZEROPAGE"
pRow:   .res 2                  ; the picture on the screen
pX:     .res 2
pLo:    .res 2
pBank:  .res 2
irqVec: .res 2
frac:   .res 1                  ; the kernel's thirds of a cycle
frames: .res 1                  ; frames since reset
ready:  .res 1                  ; the back buffer holds a new picture
front:  .res 1                  ; high byte of the buffer on the screen
shown:  .res 2                  ; the demo picture on the screen
pic:    .res 2                  ; ... and the one being read
bank:   .res 1                  ; its bank
inBank: .res 1                  ; ... and how many of the bank's it is
src:    .res 2
dst:    .res 2
since:  .res 1                  ; frames the picture has been up
dummy:  .res 1

.segment "BSS"
oam:    .res 256                ; $0300
bufA:   .res 512                ; $0400
bufB:   .res 512                ; $0600

.macro DELAY n                  ; n cycles exactly (n >= 2), nothing changed but the flags
    .if (n) .mod 2 = 1
        bit dummy
        .repeat ((n) - 3) / 2
            nop
        .endrepeat
    .else
        .repeat (n) / 2
            nop
        .endrepeat
    .endif
.endmacro

.segment "CODE"
; ---------------------------------------------------------------------------------------
; The kernel.  Entered in the scanline before the first ground line with Y = 0; a pass is
; one scanline, 113 2/3 cycles: 114, 114, 113 by the carry of frac.
;   dot  ~45   background on            (the Game Boy's column 0 is at screen x 48)
;        ~210  background off
;        ~258  x                        ($2005: fine x at once)
;        ~270  t to v                   ($2006: the next line starts there)
;        ~312  tiles                    (after the last fetch of this line, before the next's)
.align 256
Kernel:
KLine:
    lda (pBank), y              ; 5   the line now set: its tiles
    sta MMC5_BG                 ; 4
    iny                         ; 2
    lda frac                    ; 3   a third of a cycle a line
    clc                         ; 2
    adc #171                    ; 2
    sta frac                    ; 3
    bcs @third                  ; 2 2/3
@third:
    DELAY 3 + K_ON
    lda #MASK_ON                ; 2
    sta PPUMASK                 ; 4
KSetup:
    lda #0                      ; 2   nametable 0
    sta PPUADDR                 ; 4   (t only)
    lda (pRow), y               ; 5
    sta PPUSCROLL               ; 4   the row (t only)
    lda (pX), y                 ; 5
    tax                         ; 2
    DELAY 28 - K_ON
    lda #MASK_OFF               ; 2
    sta PPUMASK                 ; 4
    lda (pLo), y                ; 5
    DELAY 7
    stx PPUSCROLL               ; 4
    sta PPUADDR                 ; 4
    cpy #GROUND_LINES           ; 2
    bne KLine                   ; 3
    rts
.assert >Kernel = >*, error, "the kernel crosses a page"

; ---------------------------------------------------------------------------------------
Irq:
    jmp (irqVec)

; The first interrupt comes when the instruction it found is over, 0 to 6 cycles late.  It
; asks for another a scanline on and waits for it in two-cycle instructions, so that one is
; late by a cycle at most.
Irq1:
    pha
    txa
    pha
    tya
    pha
    bit MMC5_IRQ                ; (acknowledged)
    lda #IRQ_LINE + 1
    sta MMC5_IRQLINE
    lda #<Irq2
    sta irqVec
    lda #>Irq2
    sta irqVec + 1
    cli
    .repeat 80
        nop
    .endrepeat
    jmp IrqOut                  ; (never: the second did not come)
Irq2:
    pla                         ; (its own return: the first's is what we leave by)
    pla
    pla
    bit MMC5_IRQ
    lda #<Irq1
    sta irqVec
    lda #>Irq1
    sta irqVec + 1
    lda #0
    sta frac
    ldx #K_DELAY
@wait:
    dex
    bne @wait
    DELAY 2 + K_FINE                ; (K_DELAY may not be 0)
    ldy #0
    jsr KSetup
IrqOut:
    pla
    tay
    pla
    tax
    pla
    rti

; ---------------------------------------------------------------------------------------
Nmi:
    pha
    txa
    pha
    tya
    pha
    lda #0
    sta OAMADDR
    lda #>oam
    sta OAMDMA
    inc frames
    inc since
    lda ready                   ; a new picture, and the old one up two frames: change over
    beq @same
    lda since
    cmp #2
    bcc @same
    lda front
    eor #>bufA ^ >bufB
    jsr Show
    lda pic
    sta shown
    lda pic + 1
    sta shown + 1
    lda #0
    sta ready
    sta since
@same:
    lda #MASK_OFF
    sta PPUMASK
    lda #CTRL
    sta PPUCTRL
    lda #IRQ_LINE
    sta MMC5_IRQLINE
    lda #$80
    sta MMC5_IRQ
    pla
    tay
    pla
    tax
    pla
    rti

Show:                           ; the buffer whose high byte is A is the one on the screen
    sta front
    sta pRow + 1
    sta pX + 1
    sta pLo + 1
    clc
    adc #1
    sta pBank + 1
    lda #B_ROW
    sta pRow
    lda #B_X
    sta pX
    lda #B_LO
    sta pLo
    lda #<B_BANK
    sta pBank
    rts

; ---------------------------------------------------------------------------------------
Reset:
    sei
    cld
    ldx #$FF
    txs
    inx
    stx PPUCTRL
    stx PPUMASK
    stx $4010
    lda #$40
    sta $4017
    lda #3
    sta MMC5_PRGMODE            ; four 8 KB banks
    lda #1
    sta MMC5_CHRMODE            ; 4 KB pages
    lda #2
    sta MMC5_RAMP1
    lda #1
    sta MMC5_RAMP2
    lda #0
    sta MMC5_EXRAM
    sta MMC5_NTMAP              ; one nametable everywhere: the picture wraps at 256, as the
    sta MMC5_SPLIT              ; Game Boy's does
    sta MMC5_CHRHI
    sta MMC5_IRQ
    sta MMC5_SPR0
    sta MMC5_SPR1
    sta MMC5_BG
    bit PPUSTATUS
@v1:
    bit PPUSTATUS
    bpl @v1
    txa                         ; (X = 0)
@clear:
    sta $00, x
    sta $100, x
    sta $200, x
    sta $400, x
    sta $500, x
    sta $600, x
    sta $700, x
    inx
    bne @clear
    lda #$F8
@hide:
    sta oam, x
    inx
    bne @hide
@v2:
    bit PPUSTATUS
    bpl @v2

    lda #$20                    ; the ground's nametable
    sta PPUADDR
    lda #$00
    sta PPUADDR
    lda #<GroundMap
    sta src
    lda #>GroundMap
    sta src + 1
    ldx #4
    ldy #0
@map:
    lda (src), y
    sta PPUDATA
    iny
    bne @map
    inc src + 1
    dex
    bne @map
    lda #$3F                    ; palettes: black, dark, light, white
    sta PPUADDR
    stx PPUADDR
@pal:
    lda Greys, x
    sta PPUDATA
    inx
    cpx #32
    bne @pal

    lda #<Irq1
    sta irqVec
    lda #>Irq1
    sta irqVec + 1
    lda #>bufA
    jsr Show
    lda #0
    sta src
    lda #$80
    sta src + 1
    sta bank
    sta MMC5_PRG8
    jsr Load                    ; the first picture, into the buffer not on the screen
    lda #CTRL
    sta PPUCTRL
    cli

; The demo: a picture every second frame.
Main:
    lda ready
    bne Main
    inc pic
    bne @n
    inc pic + 1
@n:
    lda pic
    cmp #<DEMO_PICS
    lda pic + 1
    sbc #>DEMO_PICS
    bcc @next
    lda #0                      ; round again
    sta pic
    sta pic + 1
    sta inBank
    sta src
    lda #$80
    sta src + 1
    sta bank
    sta MMC5_PRG8
    bne @load
@next:
    inc inBank
    lda inBank
    cmp #PICS_PER_BANK
    bcc @load
    lda #0
    sta inBank
    sta src
    lda #$80
    sta src + 1
    inc bank
    lda bank
    sta MMC5_PRG8
@load:
    jsr Load
    jmp Main

; Copy the picture at src (four planes of 80: rows, x, low bytes, banks) into the buffer not
; on the screen; src moves on to the next.
Load:
    lda front
    eor #>bufA ^ >bufB
    sta dst + 1
    lda #B_ROW
    jsr @plane
    lda #B_X
    jsr @plane
    lda #B_LO
    jsr @plane
    inc dst + 1
    lda #<B_BANK
    jsr @plane
    lda #1
    sta ready
    rts
@plane:
    sta dst
    ldy #GROUND_LINES - 1
@copy:
    lda (src), y
    sta (dst), y
    dey
    bpl @copy
    lda src
    clc
    adc #GROUND_LINES
    sta src
    bcc @done
    inc src + 1
@done:
    rts

.segment "RODATA"
Greys:
    .repeat 8
        .byte $0F, $00, $10, $30
    .endrepeat
GroundMap:
    .incbin "ground.nam"

.segment "VECTORS"
    .word Nmi, Reset, Irq
