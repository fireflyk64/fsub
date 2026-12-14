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
MMC5_MULA    = $5205        ; write: the two numbers; read: the product's low, high byte
MMC5_MULB    = $5206
EXRAM        = $5C00

; the screen, top to bottom
MAP_Y    = 0                ; the course map: 40 scanlines (the first 8 seldom seen)
SKY_Y    = 40               ; the sky: 48
GROUND_Y = 88               ; the ground: 64 pairs
HUD_Y    = 216              ; the status bar

RECS     = LINES + 2        ; a buffer's records: the sky's, the ground's lines, the bar's
PIC_FRAMES = 2              ; a picture is shown for two frames at least

.macro BANK8 n
    lda #(n) | $80
    sta MMC5_PRG8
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
