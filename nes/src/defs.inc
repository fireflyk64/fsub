; fsub for the NES: the machine's registers, the memory's layout, macros

PPUCTRL   = $2000
PPUMASK   = $2001
PPUSTATUS = $2002
OAMADDR   = $2003
PPUSCROLL = $2005
PPUADDR   = $2006
PPUDATA   = $2007
OAMDMA    = $4014
APUSTATUS = $4015
JOY1      = $4016
JOY2      = $4017

; MMC5
MMC5_PRGMODE = $5100
MMC5_CHRMODE = $5101
MMC5_RAMPROT1 = $5102
MMC5_RAMPROT2 = $5103
MMC5_EXMODE  = $5104
MMC5_NTMAP   = $5105
MMC5_RAMBANK = $5113
MMC5_PRG8    = $5114        ; the bank at $8000 (bit 7: ROM)
MMC5_PRGA    = $5115        ; ... at $A000
MMC5_PRGC    = $5116        ; ... at $C000
MMC5_PRGE    = $5117
MMC5_SPR0    = $5123        ; sprites' tiles, $0000 (4 KB pages)
MMC5_SPR1    = $5127        ; ... $1000
MMC5_BG      = $512B        ; the background's tiles (8x16 sprites: its own set)
MMC5_CHRHI   = $5130
MMC5_IRQLINE = $5203
MMC5_IRQSTAT = $5204
.ifdef SOLO
MMC5_MULA = product
MMC5_MULB = product + 1
EXRAM = $7000                   ; menu staging buffer
.else
MMC5_MULA    = $5205        ; write: the two numbers; read: the product's low, high byte
MMC5_MULB    = $5206
EXRAM        = $5C00
.endif

; Keep the original register protocol on MMC5. On MMC3 only the final
; operand invokes the software multiply, preserving flags and registers.
.macro FACTOR_A
.ifdef SOLO
    sta factorA
.else
    sta MMC5_MULA
.endif
.endmacro
.macro FACTOR_B
.ifdef SOLO
    sta factorB
.else
    sta MMC5_MULB
.endif
.endmacro
.macro PRODUCT_A
    FACTOR_A
.ifdef SOLO
    jsr Multiply
.endif
.endmacro
.macro PRODUCT_B
    FACTOR_B
.ifdef SOLO
    jsr Multiply
.endif
.endmacro
.macro PRODUCT_X
.ifdef SOLO
    stx factorB
    jsr Multiply
.else
    stx MMC5_MULB
.endif
.endmacro

; the screen, top to bottom
MAP_Y    = 0                ; the band the course map is in: 56 scanlines (the first 8 seldom seen)
SKY_Y    = 56               ; the sky: 24 scanlines, then
BAND_Y   = 80               ; ... the far city band: 8
GROUND_Y = 88               ; the ground: 64 pairs
HUD_Y    = 216              ; the status bar
SKY_ROW  = 48               ; where those are in the third nametable (rows of pixels)
BAND_ROW = 80
HUD_ROW  = 40
BLANK_ROW = 0               ; (two blank rows)

; the controller as the game reads it (hKeys, hNewKeys): the Game Boy's bits
PADF_DOWN   = $80
PADF_UP     = $40
PADF_LEFT   = $20
PADF_RIGHT  = $10
PADF_START  = $08
PADF_SELECT = $04
PADF_B      = $02
PADF_A      = $01

BANK_GAME = DATA_BANKS      ; the game's code: three banks, at $8000-$DFFF while it runs
BANK_REND = BANK_GAME + 3   ; a split screen's spans-to-records pass, at $C000 while it runs

RECS     = LINES + 5        ; a buffer's records: below the course map (blank), the sky, the
REC0     = 3                ; far band, the ground's lines (from REC0), the bar, below it (blank)
PIC_FRAMES = 2              ; a picture is shown for two frames at least
.ifndef SPLIT_FRAMES
SPLIT_FRAMES = 2            ; ... in a split screen (make AFLAGS=-DSPLIT_FRAMES=3: a steady 20)
.endif

; (the bank at $8000 is also noted in prg8: the vertical blank puts the music's bank there
; and the noted one back)
.macro BANK8 n
    lda #(n) | $80
    sta prg8
.ifdef SOLO
    jsr Select8
.else
    sta MMC5_PRG8
.endif
.endmacro
.macro BANK8_A
    sta prg8
.ifdef SOLO
    jsr Select8
.else
    sta MMC5_PRG8
.endif
.endmacro
.macro BANKA n
    lda #(n) | $80
    sta MMC5_PRGA
.endmacro
.macro BANKC n
    lda #(n) | $80
    sta MMC5_PRGC
.endmacro

; exactly n cycles
.macro DELAY n
    .if (n) = 1
        .error "DELAY 1"
    .elseif (n) & 1
        bit z:dummy
        .repeat ((n) - 3) / 2
            nop
        .endrepeat
    .else
        .repeat (n) / 2
            nop
        .endrepeat
    .endif
.endmacro
