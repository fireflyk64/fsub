; Optional experiment. No interrupt entry or exit on the intermediate
; lines. Starting at the last $2006 write, the next write is 113
; cycles later (including the bit/branch/jump). The path back into
; IrqTemplate takes 8 + 30 + 76 = 114. Two pairs span 454 cycles,
; within one cycle of 4 * 341/3, then an ordinary IRQ resynchronizes.
; HalfMove rejects jumps at cuts. Carry XOR sign toggles nametable X.
; The MMC5 has been set to line zero. Run two more pairs in
; lockstep, then the last anchor arms the next normal IRQ.
.proc Timed
    lda splitI
    and #127
    tay
    stx irqA
    lda (pX), y
    sec
    sbc irqA
    tax
    lda HalfMove, x
    sta burstDx
    clc
    adc irqA
    tax
    lda #0
    ror
    eor burstDx
    asl
    lda #0
    rol
    asl
    asl
    dey
    eor (pNT), y
    sta PPUADDR
    lda (burstRow), y
    clc
    adc #1
    sta PPUSCROLL
    asl
    asl
    and #$E0
    sta burstDx
    txa
    lsr
    lsr
    lsr
    ora burstDx
    stx PPUSCROLL
    sta PPUADDR
    iny
    sty splitI
    DELAY 30
    jmp Irq + (IrqTemplate::resume - IrqTemplate)
.endproc
