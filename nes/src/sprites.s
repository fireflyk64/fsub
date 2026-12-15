; Sprites.  The game draws by shape: PutShape puts a shape's 8x16 pieces into the copy of
; the sprite memory that goes up with the picture being made.  The shapes' pictures and
; their lists of pieces come from fsub2's art (tools/gen_sprites.py -> build/shapes.inc).

.segment "ZEROPAGE"
oamP:    .res 2             ; the sprite memory being filled
oamN:    .res 1             ; ... and the next free place in it (4 a sprite)
shX:     .res 2             ; PutShape: the screen x of the shape's middle (signed)
shY:     .res 1             ; ... the scanline of its bottom row
shPal:   .res 1             ; ... its palette (0..3)
shLean:  .res 1             ; ... 1, 2: its left, right half a scanline pair lower
shP:     .res 2
shI:     .res 1
shN:     .res 1
shT:     .res 1
shSlide: .res 1             ; bit 7: each shape slid at its foot (SplitOld's view: SlideAt)

.segment "GAME"

.include "shapes.inc"

; before a picture's shapes
.proc OamBegin
    bit splitOn                             ; (a split screen's views: SplitDraw's own)
    bpl OamStart
    rts
.endproc
.proc OamStart
    lda #0
    sta oamP
    sta oamN
    sta shLean
    ldx back
    lda OamPages, x
    sta oamP + 1
    rts
.endproc

; after them: the places left over are off the screen (only as far as this buffer's last
; picture had sprites: beyond that they are off already)
.proc OamEnd
    bit splitOn
    bpl OamFinish
    rts
.endproc
.proc OamFinish
    ldx back
    lda oamWas, x
    sta shT                                 ; (where the last picture's ended)
    lda oamN
    sta oamWas, x
    tay
    cpy shT
    bcs @done
    lda #$F0
:   sta (oamP), y
    iny
    iny
    iny
    iny
    cpy shT
    bcc :-
@done:
    rts
.endproc

.segment "ZEROPAGE"
oamWas:  .res 2             ; for each buffer: the end of its last picture's sprites
.segment "GAME"

; (each piece: x, y, tile, attributes into the sprite memory at X; carry clear on the way out)
.macro FAST_PIECES oam, lean
    .local piece, level
piece:
    lda (shP), y                            ; x from the middle
    clc
    adc shX
    sta oam + 3, x
    iny
    lda shY                                 ; (the carry is clear: one less, as a sprite's y is)
    sbc (shP), y
    sta oam, x
    iny
    lda (shP), y
    sta oam + 1, x
    iny
    lda (shP), y
    ora shPal
    sta oam + 2, x
    iny
.if lean
    lda (shP), y                            ; the half on the inside of the turn: lower
    cmp shLean
    bne level
    inc oam, x
    inc oam, x
level:
.endif
    iny
    inx
    inx
    inx
    inx
    dec shN
    bne piece
    stx oamN
    clc
    rts
.endmacro

; A = the shape (SH_*); shX, shY, shPal, shLean.  Carry set: it did not all fit.
; A piece is five bytes: x from the middle, rows from its top down to the bottom row, the
; tile, the flips, which half it is in (1 left, 2 right).
.proc PutShape
    bit splitOn                             ; a split screen: to the player's view, 3/4 as
    bpl :+                                  ; tall (the shapes as they are)
    pha
    ldx shY
    lda SplitY, x
    bne @inView
    pla
    clc
    rts
@inView:
    bit shSlide
    bpl @noSlide
    jsr ShapeSlide
@noSlide:
    ldx player
    clc
    adc SplitTop, x
    sta shY
    pla
:   asl a
    tax
    lda ShapeTab, x
    sta shP
    lda ShapeTab + 1, x
    sta shP + 1
    ldy #0
    lda (shP), y
    sta shN
    iny
    ; the common case at a speed: all of it on the screen, no lean, none of it above the
    ; screen's top, room for every piece
    lda shX + 1
    bne @piece
    lda shX
    cmp #<(-SH_DXMIN)
    bcc @piece
    cmp #<(256 - SH_DXMAX - 8)
    bcs @piece
    lda shY
    cmp #SH_UPMAX + 1
    bcc @piece
    lda shN
    asl a
    asl a
    adc oamN                                ; (carry clear)
    bcs @piece
    cmp #253
    bcs @piece
    ldx oamN
    lda shLean
    bne @lean
    lda back
    bne :+
    jmp FastPiecesA
:   jmp FastPiecesB
@lean:
    lda back
    bne :+
    jmp FastLeanA
:   jmp FastLeanB
@piece:
    lda (shP), y                            ; x
    sta shT
    iny
    clc
    adc shX
    tax
    lda #0
    bit shT
    bpl :+
    lda #$FF
:   adc shX + 1
    bne @skip                               ; off the screen
    sty shI
    ldy oamN
    cpy #252
    bcs @full
    iny
    iny
    iny
    txa
    sta (oamP), y
    ldy shI
    sec
    lda shY                                 ; y: a sprite is drawn a scanline below its number
    sbc (shP), y
    sbc #0                                  ; (carry set: nothing more)
    sta shT
    dec shT
    iny
    lda (shP), y                            ; tile
    tax
    iny
    lda (shP), y                            ; flips, with the palette
    ora shPal
    pha
    iny
    lda (shP), y                            ; the half
    iny
    sty shI
    cmp shLean
    bne :+
    cmp #0
    beq :+
    inc shT
    inc shT
:   ldy oamN
    lda shT
    sta (oamP), y
    iny
    txa
    sta (oamP), y
    iny
    pla
    sta (oamP), y
    iny
    iny
    sty oamN
    ldy shI
    dec shN
    bne @piece
    clc
    rts
@skip:
    iny
    iny
    iny
    iny
    dec shN
    bne @piece
    clc
    rts
@full:
    sec
    rts
.endproc

.proc FastPiecesA
    FAST_PIECES oamA, 0
.endproc

.proc FastPiecesB
    FAST_PIECES oamB, 0
.endproc
.proc FastLeanA
    FAST_PIECES oamA, 1
.endproc
.proc FastLeanB
    FAST_PIECES oamB, 1
.endproc

; a split screen: a scanline of the one-player screen's ground -> 1 + its view's (0: not on it)
SplitY:
    .repeat 256, k
        .if k < GROUND_Y || k >= GROUND_Y + 128
            .byte 0
        .else
            .byte (((k - GROUND_Y) * 3) >> 2) + 1
        .endif
    .endrepeat
SplitTop:
    .byte SPLIT_G1 - 1, SPLIT_G2 - 1

.segment "GAME"

; A = a shape's foot, its row of a split view (1..95; kept): shX less the slide there
.proc ShapeSlide
    pha
    cmp #96
    bcs @out
    tax
    lda SplitLineOf, x
    jsr SlideAt
    sta shT
    ldx #0
    cmp #$80
    bcc :+
    dex
:   stx shI
    sec
    lda shX
    sbc shT
    sta shX
    lda shX + 1
    sbc shI
    sta shX + 1
@out:
    pla
    rts
.endproc
