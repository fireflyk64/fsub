; fsub2 (cleanroom): a hover racer for the Game Boy Color with true corners at 60 Hz.
;
; The ground is one static tilemap: a road of every width drawn in perspective, one row per
; depth.  Per scanline, in HBlank, three things are rewritten: SCY (which row of that picture
; the line shows, i.e. how wide the road is there), SCX (where the road is) and the palette
; (the city flowing past).
;
; What is new here is where the per-line road comes from.  Nothing is projected at run time.
; For every 8 units along the lap and every 3.75 degrees of heading the ROM holds the road's
; two edges as short chains of (line, x) vertices (tools/road.py, tools/gen_road.py).  A frame
; picks the picture for where the car is, turns it by the last fraction of heading with
; lookup tables, slides it sideways in proportion to depth for the car's offset across the
; road (exact for any sideways move), and walks the chains into one span per line.
;
; The car's state is kept in the picture's own terms, which is why no geometry is needed:
;   wS      where the line through the car, square to its heading, crosses the centre line
;   wA      how far along that line the car is from the centre line (+ = right)
;   wTheta  the car's heading against the road's direction at wS
; Driving forward by u moves wS by u/cos(theta) and wA by u*tan(theta); a bend turns theta
; by its curvature times the change in wS.  That is exact on straights and arcs alike.

; Two builds from this source (the Makefile): the Game Boy Color's, at double speed, a picture
; every frame; and with -D DMG the original Game Boy's, a picture every second frame.  What
; differs is under IF DEF(DMG): no second bank of tiles or attribute maps (the ground's tiles
; merged to fit, tools/gen_data.py), the ground's palette of a line one byte for BGP, the
; frame's work spread over two frames (the car and the rivals stepped once for each), the
; song played from the vertical blank's interrupt.

INCLUDE "hardware.inc"
IF !DEF(GEN)
    DEF GEN EQUS "build"
ENDC
INCLUDE "{GEN}/data.inc"
INCLUDE "src/link.inc"
DEF TRACKS      EQU 5
FOR T, TRACKS
    INCLUDE "build/road{d:T}.inc"
ENDR

DEF BANK_TAB    EQU 1
DEF BANK_GFX    EQU 2
DEF BANK_SCENE  EQU 3                       ; the ground's palettes by scenery
DEF BANK_FWD    EQU 4
DEF BANK_PALN   EQU 5
DEF BANK_SONG   EQU 6                       ; five songs, a bank each
DEF BANK_PALF   EQU 11
DEF BANK_FIN    EQU 12                      ; Finalize's lines and tables
DEF BANK_PALF1  EQU 13                      ; the moon's palette flags (RING ROAD's ground)
DEF BANK_PALN1  EQU 14
DEF GRASS_POS   EQU $4000                   ; the script for a wind that pushes the car right
DEF GRASS_NEG   EQU GRASS_LEFT              ; ... and left
DEF BANK_PALF2  EQU 15                      ; the grass's (GOLD WIND's ground)
DEF BANK_PALN2  EQU 16
DEF BANK_GRASS  EQU 17                      ; ... and what the wind writes to its map (GrassStep)
DEF BANK_TRK    EQU 18                      ; a bank per track: road directory, tables, pictures
DEF BANK_ROAD   EQU 23                      ; the tracks' road pictures, one after another
DEF ROADBASE0   EQU BANK_ROAD
DEF ROADBASE1   EQU ROADBASE0 + ROAD0_BANKS
DEF ROADBASE2   EQU ROADBASE1 + ROAD1_BANKS
DEF ROADBASE3   EQU ROADBASE2 + ROAD2_BANKS
DEF ROADBASE4   EQU ROADBASE3 + ROAD3_BANKS
DEF TRK         EQU $5000                   ; a track's blob in its bank, after the directory

IF DEF(DMG)
; (the sky and the course map take their tiles from $8000, after the sprites': LCDC.4)
DEF LCDC_SKY    EQU LCDCF_ON | LCDCF_WIN9C00 | LCDCF_WINON | LCDCF_OBJ16 | LCDCF_OBJON | LCDCF_BGON | LCDCF_BG9C00 | LCDCF_BG8000
DEF SPR_TILES   EQU 82                      ; sprite tiles at $8000 (tools/gen_data.py)
DEF DMG_BGP     EQU $1B                     ; colour numbers 0..3: black, dark, light, white
DEF DMG_OBP0    EQU $E0                     ; the player's car, patches: white, dark, black
DEF DMG_OBP1    EQU $E4                     ; the rivals: light, dark, black
DEF PIC_FRAMES  EQU 2                       ; frames a picture is on the screen
DEF MID_Y0      EQU HORIZON_Y + D_TOP + 1   ; y of a sprite whose last line is the first ground line
; The ground's lines from D_SPLIT down are set two at a time: the second of a pair has the
; first's scroll, which shows it the next row of the ground's picture (the next wider road).
; That near the edges are all but straight, and the second line is under a pixel out.
; (D_SPLIT is in the generated data.inc: make DMG_SPLIT=n; the scroll tables go with it)
ASSERT (D_END - D_SPLIT) % 2 == 0 && (D_SPLIT - D_TOP) % 2 == 0
; Every line in a pair: only the even lines' edges are ever shown, so only they are worked out
; (DrawChain: a step of the walk is two lines; the same numbers as every second line of the
; one-line walk).  Whoever reads wSpanL or wSpanR reads an even line's.
IF D_SPLIT == D_TOP
    ASSERT D_TOP % 2 == 0
    DEF HALF EQU 1
ENDC
DEF LINES_1     EQU D_SPLIT - D_TOP + 1     ; records in a buffer's first page: the single
                                            ; lines, and the first pair
DEF LINES_2     EQU (D_END - D_SPLIT) / 2 - 1   ; ... and in its second: the other pairs
DEF BUF_1       EQU 256 - 3 * LINES_1       ; (each ends at its page's end: the interrupt
DEF BUF_2       EQU 256 - 3 * LINES_2       ; finds that out for nothing)
DEF PAIR_PAGE   EQU $D8 - $C0               ; a buffer's second page from its first (wPairA)
DEF TIMER_2     EQU 256 - 57                ; 57 ticks of 4 cycles: two lines
IF !DEF(TIMER_FIRST)
DEF TIMER_FIRST EQU 197                     ; the first, from the last sky line's interrupt: in
ENDC                                        ; the HBlank two lines on
ELSE
DEF LCDC_SKY    EQU LCDCF_ON | LCDCF_WIN9C00 | LCDCF_WINON | LCDCF_OBJ16 | LCDCF_OBJON | LCDCF_BGON | LCDCF_BG9C00
ENDC
DEF LCDC_GROUND EQU LCDCF_ON | LCDCF_WIN9C00 | LCDCF_WINON | LCDCF_OBJ16 | LCDCF_OBJON | LCDCF_BGON
DEF FIRST_LINE  EQU HORIZON_Y + D_TOP       ; first ground line on screen (56)
DEF HUD_LINE    EQU HORIZON_Y + D_END       ; status bar (136)
DEF REC_START   EQU $FE                     ; line buffer: wait for HBlank, switch to the ground
DEF REC_SKY     EQU $FD                     ; (not in a buffer: the interrupt under the course map)
DEF MAP_LINE    EQU 23                      ; the course map's last line (blank)
DEF REC_END     EQU $FF                     ; line buffer: no more lines this frame
ASSERT HIGH(XO_BASE) == 1
DEF BUF_FIRST   EQU 1                       ; offset of the first line's record
DEF BUF_END     EQU BUF_FIRST + 3 * (D_END - D_TOP)
DEF CAR_LINE    EQU 80                      ; ground line the car sits on
DEF RAIL_AT     EQU 42                      ; the rail, from the centre line (wA's units: 68 world)
DEF CAR_HALF    EQU 8                       ; px either side of screen x 80 the car needs
DEF SPEED_MAX   EQU $0800

; Things timed in frames of the game read hGameFrame: the count of pictures on the Game Boy
; Color, where each is a frame; on the original Game Boy the count of frames driven.
IF DEF(DMG)
    DEF hGameFrame EQUS "hDriven"
ELSE
    DEF hGameFrame EQUS "hFrame"
ENDC

MACRO PHASE                                 ; (make PROF=1: which part of the frame is running,
IF DEF(PROF)                                ; for tools/phases.cjs)
    ld a, \1
    ldh [hPhase], a
ENDC
ENDM

MACRO BANK_A                                ; switch ROM bank to a (banks below 256)
IF DEF(DMG)
    ldh [hBank], a                          ; (noted first: the song's interrupt puts it back)
ENDC
    ld [rROMB0], a
ENDM

; ---------------------------------------------------------------------------------------
SECTION "vblank vector", ROM0[$40]
    jp VBlankISR

; Line interrupt.  Reads the next record of the line buffer: flag, SCY, SCX.
;   flag 0        scroll only
;   flag 8..$F8   low byte of an 8-byte palette in PalData: load it, then scroll
;   REC_START     (LY=LYC at the last sky line) wait for HBlank, show the ground map
;   REC_END       back to waiting for LYC
SECTION "stat vector", ROM0[$48]
IF DEF(DMG)
; The original Game Boy's.  A record is SCY, SCX, BGP, and every interrupt loads the next
; one: the line interrupt (LYC, then each line's HBlank) and, for the lines set in pairs,
; the timer, which is set to come every second line.  Records end at the end of a page, and
; what happens next is found there (.special, by hLinePhase):
;   0  the sky's record, at the course map's last line: wait for the last sky line
;   1  ... at that line: to its HBlank, the ground's map and tiles, an interrupt every HBlank
;   2  the single lines and the first pair done: the timer from here, the buffer's second page
;   3  the pairs done: the status bar's record
;   4  that done: the timer off
StatISR:
    push af
    push hl
    ldh a, [hLinePtr]
    ld l, a
    jr LineRest
    ds $50 - @, 0
TimerISR:                                   ; (SECTION "stat vector" runs through $50)
    push af
    push hl
    ldh a, [hLinePtr]
    ld l, a
LineRest:
    ldh a, [hLinePtr + 1]
    ld h, a
LineBody:
    ld a, [hl+]
    ldh [rSCY], a
    ld a, [hl+]
    ldh [rSCX], a
    ld a, [hl]
    ldh [rBGP], a
    inc l
    jr z, .special
    ld a, l
    ldh [hLinePtr], a
    pop hl
    pop af
    reti
.special
    ldh a, [hLinePhase]
    inc a
    ldh [hLinePhase], a
    dec a
    jr z, .sky
    dec a
    jr z, .start
    dec a
    jr z, .pairs
    dec a
    jr z, .bar
    xor a                                   ; 4: the timer off
    ldh [rTAC], a
    ld a, IEF_VBLANK | IEF_STAT
    ldh [rIE], a
    jr .out
.sky
    ld a, FIRST_LINE - 1
    ldh [rLYC], a
    ld a, LOW(wSkyRec)
    ldh [hLinePtr], a
.out
    pop hl
    pop af
    reti
.start
    ld a, TIMER_FIRST                       ; the timer from here, where the line is known
    ldh [rTIMA], a                          ; (LYC comes at a line's top): it comes round in
    ld a, TACF_START | TACF_262KHZ          ; the HBlank of every second line from now on,
    ldh [rTAC], a                           ; and is let interrupt when the pairs begin
.hblank
    ldh a, [rSTAT]
    and STATF_LCD
    jr nz, .hblank
    ld a, LCDC_GROUND
    ldh [rLCDC], a
    ld a, STATF_MODE00
    ldh [rSTAT], a
    ldh a, [rIF]                            ; (writing STAT asks for an interrupt on this machine)
    res 1, a
    ldh [rIF], a
    ldh a, [hFrontHi]
    ldh [hLinePtr + 1], a
    ld h, a
    ld l, BUF_1
    jr LineBody
.pairs
    ld a, STATF_LYC                         ; no more HBlank interrupts (LYC is behind us)
    ldh [rSTAT], a
    ldh a, [hFrontHi]
    add PAIR_PAGE
    ldh [hLinePtr + 1], a
    ld a, BUF_2
    ldh [hLinePtr], a
    ldh a, [rIF]
    and ~(IEF_STAT | IEF_TIMER) & $1F
    ldh [rIF], a
    ld a, IEF_VBLANK | IEF_TIMER | IEF_STAT ; the timer's turn
    ldh [rIE], a
    jr .out
.bar
    ld a, HIGH(wBarRec)
    ldh [hLinePtr + 1], a
    ld a, LOW(wBarRec)
    ldh [hLinePtr], a
    jr .out
ELSE
StatISR:
    push af
    push hl
    ldh a, [hLinePtr]
    ld l, a
    ldh a, [hLinePtr + 1]
    ld h, a
    ld a, [hl+]
    or a
    jr nz, .special
.scroll
    ld a, [hl+]
    ldh [rSCY], a
    ld a, [hl+]
    ldh [rSCX], a
    ld a, l
    ldh [hLinePtr], a
.out
    pop hl
    pop af
    reti
.special
    cp REC_SKY
    jr nc, .control
.palette
    push de
    ld e, a                                 ; (the flag is the address of the palette's colours
                                            ; 2 and 3: 0 and 1 never change)
    ld d, HIGH(wPalData)
    ld a, BCPSF_AUTOINC | 4
    ldh [rBCPS], a
    REPT 3
        ld a, [de]
        ldh [rBCPD], a
        inc e
    ENDR
    ld a, [de]
    ldh [rBCPD], a
    pop de
    ld a, [hl+]                             ; (the scroll again here, not a jump back to it)
    ldh [rSCY], a
    ld a, [hl+]
    ldh [rSCX], a
    ld a, l
    ldh [hLinePtr], a
    pop hl
    pop af
    reti
.control
    cp REC_START
    jr z, .wait
    jr nc, .end
    ; REC_SKY (LY=LYC under the course map): the sky's scroll from here; next, the ground
    ldh a, [hSkyX]
    ldh [rSCX], a
    ld a, FIRST_LINE - 1
    ldh [rLYC], a
    ldh a, [hFrontHi]
    ldh [hLinePtr + 1], a
    xor a
    ldh [hLinePtr], a
    jr .out
.wait                                       ; REC_START: to the HBlank of the last sky line
    ldh a, [rSTAT]
    and STATF_LCD
    jr nz, .wait
    ld a, LCDC_GROUND
    ldh [rLCDC], a
    ld a, STATF_MODE00
    ldh [rSTAT], a
    ldh a, [rIF]
    res 1, a
    ldh [rIF], a
    ld a, [hl+]                             ; the first ground line always loads a palette
    jr .palette
.end
    ld a, STATF_LYC
    ldh [rSTAT], a
    jr .out
ENDC

SECTION "header", ROM0[$100]
    nop
    jp Boot
    ds $150 - @, 0

; ---------------------------------------------------------------------------------------
SECTION "main", ROM0

IF DEF(DMG)
; A picture stays PIC_FRAMES frames: a finished buffer goes up at the first vertical blank
; that many frames after the last one did (hTicks counts them; the main loop starts its next
; picture then, and steps the game once for each).  The song is played from here, except
; when the main loop is waiting: it wakes now and has video memory to write first.
VBlankISR:
    push af
    ldh a, [hTicks]
    inc a
    ldh [hTicks], a
    cp PIC_FRAMES
    jr c, .keep
    ldh a, [hReady]
    or a
    jr z, .keep
    ldh [hFrontHi], a
    xor a
    ldh [hReady], a
    ldh a, [hSkyNext]
    ldh [hSkyX], a
    ld a, [wOamUsed]                        ; (how many sprites: the frame between slides them)
    ldh [hOamShown], a
    call hDma
.keep
    ld a, LOW(wSkyRec)
    ldh [hLinePtr], a
    ld a, HIGH(wSkyRec)
    ldh [hLinePtr + 1], a
    ldh a, [hSkyX]
    ld [wSkyRec + 1], a
    xor a
    ldh [hLinePhase], a
    ldh [rTAC], a
    ldh [rSCX], a
    ld a, IEF_VBLANK | IEF_STAT
    ldh [rIE], a
    ld a, MAP_LINE
    ldh [rLYC], a
    ld a, LCDC_SKY
    ldh [rLCDC], a
    ld a, DMG_BGP
    ldh [rBGP], a
    ld a, 8
    ldh [rSCY], a
    ld a, STATF_LYC
    ldh [rSTAT], a
    ldh a, [rIF]                            ; (writing STAT asks for an interrupt on this machine)
    and ~(IEF_STAT | IEF_TIMER) & $1F
    ldh [rIF], a
    ld a, 1
    ldh [hVBlank], a
    ; --- the frame between two pictures: the one on the screen is slid and turned by what the
    ; car has done in its first step since (MidNote, src/drive.asm), so the steering is seen
    ; at every frame, and a frame sooner.  The sprites on the road first (OAM is open only
    ; in the blank), then the scroll of every ground line; the sky goes with them.
    ldh a, [hMid]
    or a
    jr z, .noMid
    push bc
    push de
    push hl
    ld b, a
    xor a
    ldh [hMid], a
    ldh a, [hSkyMid]
    ldh [hSkyX], a
    ld [wSkyRec + 1], a
    dec b
    jr z, .midDone
    ldh a, [hOamShown]
    or a
    jr z, .midLines
    ld c, a
    ld hl, _OAMRAM
    ld d, HIGH(wMidDx)
.midSprite
    ld a, [hl+]                             ; (the table has an entry for every four lines)
    sub MID_Y0
    cp D_END - D_TOP - 1                    ; (not the car's shadow, at the last line; nor
    jr nc, .midNext                         ; anything above the ground)
    rrca
    rrca
    and $3F
    ld e, a
    inc l
    ld a, [hl-]
    cp 4                                    ; (nor the player's car)
    jr c, .midNext
    ld a, [de]
    add [hl]
    ld [hl], a
.midNext
    inc l
    inc l
    inc l
    ld a, l
    cp c
    jr c, .midSprite
.midLines
    ldh a, [hFrontHi]
    ld d, a
    ld e, BUF_1 + 1
    ld hl, hMidAcc
    ld a, [hl+]
    ld c, a
    ld a, [hl+]
    ld b, a
    ld a, [hl+]
    ld h, [hl]
    ld l, a                                 ; hl = the slide at the first line, bc = a line's more
.midLine                                    ; the single lines and the first pair (the
    ld a, [de]                              ; records end where the page does)
    sub h
    ld [de], a
    inc e
    inc e
    jr z, .midPairs
    inc e
    add hl, bc
    jr .midLine
.midPairs
    add hl, bc                              ; the pairs: two lines each
    add hl, bc
    sla c
    rl b
    ld a, d
    add PAIR_PAGE
    ld d, a
    ld e, BUF_2 + 1
.midPair
    ld a, [de]
    sub h
    ld [de], a
    inc e
    inc e
    jr z, .midDone
    inc e
    add hl, bc
    jr .midPair
.midDone
    pop hl
    pop de
    pop bc
.noMid
    ldh a, [hIdle]
    or a
    jr nz, .out
    push bc
    push de
    push hl
    call PlaySong
    pop hl
    pop de
    pop bc
.out
    pop af
    reti

; A tick of the song, whatever bank is in, which is put back.
PlaySong:
IF DEF(PROF)
    ldh a, [hPhase]
    push af
    ld a, 12
    ldh [hPhase], a
ENDC
    xor a
    ld [rROMB1], a
    ldh a, [hSongBank]
    ld [rROMB0], a
    call hUGE_dosound
IF DEF(PROF)
    pop af
    ldh [hPhase], a
ENDC
    ldh a, [hBankHi]
    ld [rROMB1], a
    ldh a, [hBank]
    ld [rROMB0], a
    ret
ELSE
VBlankISR:
    push af
    ldh a, [hRoadNew]                       ; the road's colour is to change (IceStep)?
    or a
    jr z, .roadKept
    xor a
    ldh [hRoadNew], a
    ld a, BCPSF_AUTOINC | 2
    ldh [rBCPS], a
    ldh a, [hRoadCol]
    ldh [rBCPD], a
    ldh a, [hRoadCol + 1]
    ldh [rBCPD], a
.roadKept
    ldh a, [hReady]                         ; a finished buffer?  it becomes the picture
    or a
    jr z, .keep
    ldh [hFrontHi], a
    xor a
    ldh [hReady], a
    ldh a, [hSkyNext]
    ldh [hSkyX], a
    call hDma                               ; and its sprites with it
.keep
    ld a, LOW(SkyRec)                       ; the line interrupt comes first under the course
    ldh [hLinePtr], a                       ; map (which does not turn with the sky)
    ld a, HIGH(SkyRec)
    ldh [hLinePtr + 1], a
    ld a, MAP_LINE
    ldh [rLYC], a
    ld a, LCDC_SKY
    ldh [rLCDC], a
    ld a, 8
    ldh [rSCY], a
    xor a                                   ; (the course map stays put: the sky's scroll is
    ldh [rSCX], a                           ; set under it, by the line interrupt)
    ld a, STATF_LYC
    ldh [rSTAT], a
    ld a, 1
    ldh [hVBlank], a
    pop af
    reti
ENDC

Boot:
    xor a
    ld hl, wTrack
    ld b, wKeptEnd - wTrack                 ; (the menu's lines and the link: not cleared by Start)
.kept
    ld [hl+], a
    dec b
    jr nz, .kept
    ld a, 2                                 ; rivals: EASY
    ld [wLevel], a
IF DEF(DEMO)
    xor a                                   ; (the pad is the menu's until Start)
    ldh [hDemoOn], a
ENDC
IF !DEF(DMG)
    ld a, 1                                 ; colour: MORNING
    ld [wColour], a
ENDC
IF DEF(LINK_MENU)
    ld a, MODE_LINK                         ; (make link: the cartridge for two consoles and a
    ld [wMode], a                           ; cable, or two in one emulator: retro.py)
ENDC
    ld a, BANK_GFX
    BANK_A
    jp Menu
Start:                                      ; (again from here for another track: wTrack is kept)
    di
    ld sp, wStackTop
.waitVBlank
    ldh a, [rLY]
    cp 144
    jr c, .waitVBlank
    xor a
    ldh [rLCDC], a

IF !DEF(DMG)
    ; double speed
    ldh a, [rKEY1]
    bit 7, a
    jr nz, .fast
    ld a, 1
    ldh [rKEY1], a
    ld a, $30
    ldh [rP1], a
    stop
.fast
ENDC

    ; clear work RAM page 0 area and HRAM
    ld hl, $C000
    ld bc, $1FF0                            ; (all but the few bytes kept, at the top)
.clearRam
    xor a
    ld [hl+], a
    dec bc
    ld a, b
    or c
    jr nz, .clearRam
    ld hl, $FF80
    ld b, $7F
    xor a
.clearHram
    ld [hl+], a
    dec b
    jr nz, .clearHram
    ld a, $FF                               ; (a button still down from before is not a new press)
    ldh [hKeys], a
IF DEF(DEMO)
    ; the demo: the race its keys were planned for (the menu's COLOUR and ENGINE still count)
    ld a, DEMO_TRACK
    ld [wTrack], a
    ld a, DEMO_CAR
    ld [wCar], a
    ld a, DEMO_LEVEL
    ld [wLevel], a
    xor a
    ld [wMode], a
    ld a, LOW(DemoTab)
    ld [wDemoPtr], a
    ld a, HIGH(DemoTab)
    ld [wDemoPtr + 1], a
    ld a, 1
    ldh [hDemoOn], a
ENDC


    ; --- video memory
    ld a, BANK_GFX
    BANK_A
    ld de, RamCodeSrc
    ld hl, RamCode
    ld bc, RamCodeSrcEnd - RamCodeSrc
    call Copy
IF !DEF(DMG)
    xor a
    ldh [rVBK], a
ENDC
    ld de, CarTiles
    ld hl, $8000
    ld bc, CarTiles.end - CarTiles
    call Copy
    ld a, [wCar]                            ; the player's car: its shape over the first four tiles
    and NUM_CARS - 1
    ld [wCar], a
    swap a
    add a
    add a                                   ; 64 bytes each
    ld e, a
    ld d, 0
    ld hl, HeroTiles
    add hl, de
    ld d, h
    ld e, l
    ld hl, $8000
    ld bc, 64
    call Copy
IF !DEF(DMG)
    ld a, 1                                 ; every hull, for the rivals: in bank 1
    ldh [rVBK], a
    ld de, RivalTiles
    ld hl, $8000
    ld bc, RivalTiles.end - RivalTiles
    call Copy
    xor a
    ldh [rVBK], a
ENDC
IF DEF(DMG)
    ld a, DMG_OBP0
    ldh [rOBP0], a
    ld a, DMG_OBP1
    ldh [rOBP1], a
    ld a, DMG_BGP
    ldh [rBGP], a
ELSE
    ld a, BCPSF_AUTOINC
    ldh [rOCPS], a
    ld hl, ObjPal                           ; the liveries, or greys with COLOUR OFF
    ld a, [wColour]
    or a
    jr nz, .objColour
    ld hl, ObjPalGrey
.objColour
    ld b, 64
.objPal
    ld a, [hl+]
    ldh [rOCPD], a
    dec b
    jr nz, .objPal
    ld a, [wLinked]                         ; linked, the console that answered swaps its
    cp LINK_SLAVE                           ; own livery (0) and the other player's (1): the
    jr nz, .objOwn                          ; caller is white and the other red on both
    ld de, -64 + 8                          ; screens
    add hl, de
    ld a, BCPSF_AUTOINC | 0
    call .objPal8
    ld de, -16
    add hl, de
    ld a, BCPSF_AUTOINC | 8
    call .objPal8
    jr .objOwn
.objPal8                                    ; 8 bytes at hl to OBJ palette byte a
    ldh [rOCPS], a
    ld b, 8
.objPal8b
    ld a, [hl+]
    ldh [rOCPD], a
    dec b
    jr nz, .objPal8b
    ret
.objOwn
ENDC

    ; --- the track: its bank, where its road pictures start, its tables and pictures
    ld a, [wTrack]
    cp TRACKS
    jr c, .trackOk
    xor a
.trackOk
    ld [wTrack], a
    ld c, a
    add BANK_TRK
    ldh [hTrkBank], a
    ld a, c
    add a
    add a
    add c
    ld c, a
    ld b, 0
    ld hl, TrackTab
    add hl, bc
    ld a, [hl+]
    ldh [hRoadLo], a
    ld a, [hl+]
    ldh [hRoadHi], a
    ld a, [hl+]
    ldh [hSongBank], a
    ld a, [hl+]
    ld [wPalF], a
    ld a, [hl]
    ld [wPalN], a
    ldh a, [hTrkBank]
    BANK_A
    ld de, TRK + TRK_TABLES
    ld hl, wCurve3
    ld bc, 256
    call Copy
    ld de, TRK + TRK_MAP
    ld hl, wMapLo
    ld bc, 5 * 256
    call Copy
    ld de, TRK + TRK_SCENERY
    ld hl, wScenery
    ld bc, 64
    call Copy
    ld de, TRK + TRK_TILES0
    ld hl, $8800
    ld bc, $1000
    call Copy
    ld de, TRK + TRK_GROUND_MAP
    ld hl, $9800
    ld bc, 14 * 32
    call Copy
    call GapRows
    ld de, TRK + TRK_SKY_MAP
    ld hl, $9C00
    ld bc, 8 * 32
    call Copy
IF DEF(DMG)
    ld de, TRK + TRK_TILES1                 ; (here: the sky's tiles that go after the sprites')
    ld hl, $8000 + 16 * SPR_TILES
    ld bc, 16 * (128 - SPR_TILES)
    call Copy
    xor a
    ld [wColour], a
    ld a, BANK_SCENE
    ld [wSceneBank], a
ELSE
    ld a, 1
    ldh [rVBK], a
    ld de, TRK + TRK_TILES1
    ld hl, $8800
    ld bc, $1000
    call Copy
    ld de, TRK + TRK_GROUND_ATTR
    ld hl, $9800
    ld bc, 14 * 32
    call Copy
    call GapRows
    ld de, TRK + TRK_SKY_ATTR
    ld hl, $9C00
    ld bc, 8 * 32
    call Copy
    xor a
    ldh [rVBK], a
    ld a, BCPSF_AUTOINC                     ; the background's palettes: grey, or with COLOUR
    ldh [rBCPS], a                          ; set the hour's for this track (beside its song)
    ld hl, TRK + TRK_BGPAL
    ld a, BANK_SCENE
    ld [wSceneBank], a
    ld a, [wColour]
    or a
    jr z, .palGrey
    dec a
    rrca
    rrca                                    ; x 64
    add LOW(COLOUR_PALS)
    ld l, a
    ld h, HIGH(COLOUR_PALS)
    ldh a, [hSongBank]
    ld [wSceneBank], a
    BANK_A
.palGrey
    ld b, 64
.bgPal
    ld a, [hl+]
    ldh [rBCPD], a
    dec b
    jr nz, .bgPal
ENDC

    ; --- the ground as the scenery on the line has it
    ld a, [wScenery]
    and $7F
    ld [wSceneNow], a
    call ScenePage
    ld [wScenePage], a
    ld d, a
    ld e, 0
    ld a, [wSceneBank]
    BANK_A
    ld hl, wPalData
    ld bc, 256
    call Copy

    ; --- sprites: the car is two 8x16 objects
    ld hl, _OAMRAM
    ld b, 160
    xor a
.clearOam
    ld [hl+], a
    dec b
    jr nz, .clearOam
    ld hl, _OAMRAM
    ld a, HORIZON_Y + CAR_LINE - 8 + 16
    ld [hl+], a
    ld a, 72 + 8
    ld [hl+], a
    xor a
    ld [hl+], a
    ld [hl+], a
    ld a, HORIZON_Y + CAR_LINE - 8 + 16
    ld [hl+], a
    ld a, 80 + 8
    ld [hl+], a
    ld a, 2
    ld [hl+], a
    xor a
    ld [hl+], a

    ; --- both line buffers start as a plain picture
    ld h, HIGH(wLineA)
    call InitLines
    ld h, HIGH(wLineB)
    call InitLines
IF DEF(DMG)
    ld h, HIGH(wPairA)
    call InitLines
    ld h, HIGH(wPairB)
    call InitLines
    ld hl, wSkyRec                          ; the sky's record (its SCX set every frame) ...
    ld a, 8
    ld [hl+], a
    xor a
    ld [hl+], a
    ld [hl], DMG_BGP
    ld hl, wBarRec                          ; ... and the status bar's
    ld [hl+], a
    ld [hl+], a
    ld [hl], DMG_BGP
    ldh [rTAC], a
    ld a, TIMER_2
    ldh [rTMA], a
ENDC
    ld a, HIGH(wLineA)
    ldh [hFrontHi], a
    ld hl, wSpanL                           ; spans: road everywhere, so no wall yet
    ld b, 0
.spL
    ld [hl], 0
    inc l
    dec b
    jr nz, .spL
    ld hl, wSpanR
.spR
    ld [hl], 255
    inc l
    dec b
    jr nz, .spR

    ; --- sound: the track's song
    ld de, note_table_rom                   ; the driver plays from a RAM copy of its note table
    ld hl, wNoteTable
    ld bc, 144
    call Copy
    ld a, $80
    ldh [rAUDENA], a
    ld a, $FF
    ldh [rAUDTERM], a
    ld a, $77
    ldh [rAUDVOL], a
    ld a, [wTrack]
    add a
    ld c, a
    ld b, 0
    ld hl, SongTab
    add hl, bc
    ld a, [hl+]
    ld h, [hl]
    ld l, a
    ldh a, [hSongBank]
    BANK_A
    call hUGE_init

    ld a, BANK_TAB                          ; the bank the main loop expects between frames
    BANK_A
    ld de, DmaCode
    ld hl, hDma
    ld bc, DmaCode.end - DmaCode
    call Copy
    call LoadCar
    call InitRace
    call InitRivals
    call FindGap
    call EngineApply
    call LinkResume
    ld a, HEALTH_MAX
    ld [wHealth], a
IF DEF(DMG)
    ld a, LOW(wSkyRec)
    ldh [hLinePtr], a
    ld a, HIGH(wSkyRec)
    ldh [hLinePtr + 1], a
ELSE
    ld a, LOW(SkyRec)
    ldh [hLinePtr], a
    ld a, HIGH(SkyRec)
    ldh [hLinePtr + 1], a
ENDC
    ld a, MAP_LINE
    ldh [rLYC], a
    ld a, HUD_LINE
    ldh [rWY], a
    ld a, 7
    ldh [rWX], a
    ld a, STATF_LYC
    ldh [rSTAT], a
    xor a
    ldh [rIF], a
    ld a, IEF_VBLANK | IEF_STAT
    ldh [rIE], a
    ld a, LCDC_SKY
    ldh [rLCDC], a
    ei

MainLoop:
IF DEF(DMG)
    xor a                                   ; wait for the vertical blank PIC_FRAMES frames after
    ldh [hVBlank], a                        ; the last picture began (if this one took longer,
    inc a                                   ; the next), and play the song at the ones between
    ldh [hIdle], a
.wait
    halt
    nop
    LINK_PUMP
    ldh a, [hVBlank]
    or a
    jr z, .wait
    xor a
    ldh [hVBlank], a
    ldh a, [hTicks]
    cp PIC_FRAMES
    jr nc, .go
    call PlaySong
    jr .wait
.go
    ldh [hStepsN], a
    ldh [hSteps], a                         ; the game is stepped once for every frame gone by
    xor a
    ldh [hTicks], a
ELSE
    xor a
    ldh [hVBlank], a
.wait
    halt
    nop
    LINK_PUMP                               ; (woken by each line's interrupt: the cable too)
    ldh a, [hVBlank]
    or a
    jr z, .wait
ENDC

    ld a, BANK_GRASS                        ; (first: the screen is between pictures)
    BANK_A
    call GrassStep
    ld a, BANK_TAB
    BANK_A
    call ResultTiles                        ; past the
    ldh a, [hFrame]                         ; flag, a tile of the place; the
    rra                                     ; status bar and the course map, a frame each
    jr c, .mapFrame
    PHASE 1
    call UpdateHud
    jr .barDone
.mapFrame
    PHASE 1
    call UpdateMap
.barDone
IF DEF(DMG)
    call PlaySong                           ; (after what had to be written in the blank)
    xor a
    ldh [hIdle], a
ENDC
    ldh a, [hFrontHi]                       ; draw into the buffer that is not on screen
    xor HIGH(wLineA) ^ HIGH(wLineB)
    ldh [hBackHi], a

    PHASE 2
    call ReadKeys
    ldh a, [hKeys]                          ; Select and Start together: the menu
    and PADF_SELECT | PADF_START
    cp PADF_SELECT | PADF_START
    jr nz, .noMenu
    ld a, BANK_GFX
    BANK_A
    jp Menu
.noMenu
    ldh a, [hNewKeys]
    bit PADB_START, a                       ; Start, once the race is over: the same race again
    jr z, .noAgain
    ld a, [wState]
    cp STATE_DONE
    jr c, .noAgain
    ld hl, wGen                             ; (linked: a new race for the other console too)
    ld a, [hl]
    xor 1
    ld [hl], a
    ld a, [wColour]                         ; in colour, the next hour: morning, afternoon,
    or a                                    ; sunset, evening, morning ...
    jp z, Start
    and 3
    inc a
    ld [wColour], a
    jp Start
.noAgain
    ldh a, [hNewKeys]
    bit PADB_SELECT, a                      ; Select: the engine note on or off; once the race
    jr z, .engineSet                        ; is over, the menu
    ld a, [wState]
    cp STATE_DONE
    jr c, .engine
    ld a, BANK_GFX
    BANK_A
    jp Menu
.engine
    ld a, [wEngine]
    xor 1
    ld [wEngine], a
    call EngineApply
.engineSet
    call LinkIdle
.step
IF DEF(DEMO)
    call DemoStep
ENDC
    PHASE 3
    call Drive
    ld hl, hDriven                          ; (frames driven: the link's packets carry it)
    inc [hl]
IF DEF(DMG)
    ldh a, [hSteps]                         ; after the first step of a picture: what the frame
    ld b, a                                 ; between the two pictures shows of it
    ldh a, [hStepsN]
    cp b
    call z, MidNote
ENDC
    LINK_PUMP
    PHASE 4
    call RaceRules
    call LinkApply
    PHASE 5
    call MoveRivals
    LINK_PUMP
    PHASE 6
    call UpdateObjects
    LINK_PUMP
IF DEF(DMG)
    PHASE 11
    call DriveSound
    xor a                                   ; (a press counts once)
    ldh [hNewKeys], a
    ld hl, hSteps
    dec [hl]
    jp nz, .step
ENDC
    PHASE 7
    call RenderRoad
    LINK_PUMP
    PHASE 8
    call PlaceRivals
    LINK_PUMP
    PHASE 9
    call Finalize
    LINK_PUMP
    PHASE 10
    call BuildPal
    call GapScroll
    call SceneStep
    call IceStep
IF !DEF(DMG)
    PHASE 11
    call DriveSound

    ldh a, [hSongBank]
    BANK_A
    PHASE 12
    call hUGE_dosound
    LINK_PUMP
    PHASE 0
    ld a, BANK_TAB
    BANK_A
ELSE
    PHASE 0
ENDC

    ld a, [wSky + 1]
    ldh [hSkyNext], a
    ldh a, [hBackHi]
    ldh [hReady], a                         ; VBlank shows it

    ld hl, hFrame
    inc [hl]
    ldh a, [rLY]                            ; load meter: the line this frame's work ended on
    ldh [hLoad], a                          ; (work starts at 144, wraps 153 -> 0; 143 = full)
    add 256 - 144                           ; lines since VBlank began, mod 154
    jr c, .gotLines
    add 154
.gotLines
IF DEF(DMG)
    srl a                                   ; (half lines, and 77 for each frame gone by since
    ld b, a                                 ; the picture was begun: 154 = two frames full)
    ldh a, [hTicks]
    ld c, a
    ld a, b
    inc c
.frames
    dec c
    jr z, .meter
    add 77
    jr .frames
.meter
    ldh [hLoadPic], a
ENDC
    ld hl, hLoadMax
    cp [hl]
    jp c, MainLoop
    ld [hl], a
    jp MainLoop

; The ground's map, rows GAP_ROW0 on: its first GAP_ROWS rows over again with no road in them,
; for the lines of a gap in the road (GapScroll).  No new tiles: in each half of a row the
; city's tiles of that side (GapCity: how many of them are clear of the road and its kerb in
; that row) are moved in to the middle, and repeated outward from there, so the city's lines
; run in toward the horizon as they do beside the road.  Video memory's bank as it is set (the
; attributes the same way).  (In bank 0, as the track's bank is in; a section of its own, to go
; in one of bank 0's holes.)
PUSHS
SECTION "gap rows", ROM0
GapRows:
    ld de, GapCity
    ld hl, $9800
    ld b, GAP_ROWS
.row
    push bc
    ld a, [de]
    inc de
    push de
    ldh [hTmp], a
    dec a
    ld b, a                                 ; b = the city's tile, from the one by the kerb out
    ld c, 15                                ; c = where it goes, from the middle out
.tile
    push hl
    ld a, l
    add b
    ld e, a
    ld d, h
    ld a, [de]
    push af                                 ; the left side's tile
    ld a, l
    add 31
    sub b
    ld e, a
    ld a, [de]
    push af                                 ; ... and the right's
    ld de, GAP_ROW0 * 32
    add hl, de
    ld d, h
    ld a, l
    add 31
    sub c
    ld e, a
    pop af
    ld [de], a
    ld a, l
    add c
    ld e, a
    pop af
    ld [de], a
    pop hl
    ld a, b
    or a
    jr nz, .same
    ldh a, [hTmp]
    ld b, a
.same
    dec b
    ld a, c
    dec c
    or a
    jr nz, .tile
    ld de, 32
    add hl, de
    pop de
    pop bc
    dec b
    jr nz, .row
    ret
GapCity:
    INCBIN "{GEN}/gapcity.bin"
POPS

; h = buffer page
InitLines:
IF DEF(DMG)
    ld l, 256 - 3 * 28                      ; (a page's records are at its end)
.line
    ld a, LOW(104 - FIRST_LINE)
    ld [hl+], a
    ld a, 48
    ld [hl+], a
    ld a, $E7
    ld [hl+], a
    ld a, l
    or a
    jr nz, .line
    ret
ELSE
    ld l, 0
    ld a, REC_START
    ld [hl+], a
    ld b, D_END - D_TOP
    ld c, 8 | 4                             ; first line loads palette 1
.line
    ld a, c
    ld [hl+], a
    ld c, 0
    ld a, LOW(104 - FIRST_LINE)             ; some row of the picture
    ld [hl+], a
    ld a, 48
    ld [hl+], a
    dec b
    jr nz, .line
    ld [hl], REC_END
    ret
ENDC

; de = source, hl = destination, bc = length
Copy:
    ld a, [de]
    ld [hl+], a
    inc de
    dec bc
    ld a, b
    or c
    jr nz, Copy
    ret

ReadKeys:
IF DEF(DEMO)
    ldh a, [hDemoOn]                        ; the demo driving: the pad does nothing (DemoStep
    or a                                    ; sets the keys at each step; never Select or
    jr z, .pad                              ; Start, which were all down as the race began)
    ldh a, [hKeys]
    and ~(PADF_SELECT | PADF_START)
    ldh [hKeys], a
    xor a
    ldh [hNewKeys], a
    ret
.pad
ENDC
    ld a, P1F_GET_BTN
    call .nibble
    ld b, a
    ld a, P1F_GET_DPAD
    call .nibble
    swap a
    xor b
    ld b, a
    ld a, P1F_GET_NONE
    ldh [rP1], a
    ldh a, [hKeys]
    xor b
    and b
    ldh [hNewKeys], a
    ld a, b
    ldh [hKeys], a
    ret
.nibble
    ldh [rP1], a
    call .ret
    ldh a, [rP1]
    ldh a, [rP1]
    ldh a, [rP1]
    or $F0
.ret
    ret

; ---------------------------------------------------------------------------------------
; Arithmetic helpers

; de * c -> a:hl (24 bit), all unsigned.  Two table multiplies (MulU8, in BANK_TAB: every
; caller has that bank in).  Destroys bc, de.
MulU16U8:
    ld a, d
    push af
    ld a, e
    ld e, c
    call MulU8                              ; low byte * c
    pop af
    push hl
    call MulU8                              ; high byte * c
    pop bc
    ld a, l
    add b
    ld b, a
    ld a, h
    adc 0
    ld h, b
    ld l, c
    ret

; de (signed) * c (unsigned) -> a:hl (24 bit signed)
MulS16U8:
    bit 7, d
    jr z, MulU16U8
    xor a
    sub e
    ld e, a
    sbc a
    sub d
    ld d, a
    call MulU16U8
    ; negate a:hl
    ld b, a
    xor a
    sub l
    ld l, a
    ld a, 0
    sbc h
    ld h, a
    ld a, 0
    sbc b
    ret

; hl = -hl
NegHL:
    xor a
    sub l
    ld l, a
    sbc a
    sub h
    ld h, a
    ret

; ---------------------------------------------------------------------------------------
; Driving.  See the top of the file for what the three state variables mean.
Drive:
    call Handle                             ; the wheel and the speed (src/drive.asm)
    call Slip                               ; hl = the speed along where the car points
    ld a, l
    ld [wFwd], a
    ld a, h
    ld [wFwd + 1], a

    ; --- u = speed + turn * a: turning the car swings its across-axis along the road
    ld a, [wTurn]                           ; (one 8 x 8 multiply: |turn| / 4 is under 256)
    ld l, a
    ld a, [wTurn + 1]
    ld h, a
    ld b, a
    bit 7, h
    call nz, NegHL
    srl h
    rr l
    srl h
    rr l
    ld a, [wA + 1]
    ld c, a
    bit 7, a
    jr z, .aPos
    cpl
    inc a
.aPos
    ld e, a
    ld a, c
    xor b
    ld b, a                                 ; bit 7: the product's sign
    ld a, l
    push bc
    call MulU8
    pop bc
    add hl, hl
    add hl, hl
    ld l, h
    ld h, 0                                 ; turn * |a| >> 8
    bit 7, b
    call nz, NegHL
    ; * 13.5  (pi/96 steps -> radians, 104/64 units, 8.8)
    ld d, h
    ld e, l
    sra d
    rr e                                    ; x/2
    ld b, h
    ld c, l                                 ; x
    add hl, hl
    add hl, hl                              ; 4x
    push hl
    add hl, hl                              ; 8x
    add hl, bc
    add hl, de
    pop bc
    add hl, bc                              ; 13.5x
    ld a, [wFwd]
    add l
    ld l, a
    ld a, [wFwd + 1]
    adc h
    ld h, a
    ld a, l
    ld [wU], a
    ld a, h
    ld [wU + 1], a

    ; --- heading index in quarter steps
    ld a, [wTheta + 1]
    ld l, a
    ld a, [wTheta + 2]
    add 27
    ld h, a
    add hl, hl
    add hl, hl
    ld a, h
    ld [wThetaIdx], a

    ; --- ds = u / cos(theta)  (u to a sixteenth of a unit: one 8 x 8 multiply each for
    ;     this, the sideways step and the bend's turn)
    ld e, a
    ld d, 0
    ld hl, SecTab
    add hl, de
    ld e, [hl]
    ld a, [wU + 1]
    cp 16
    ld b, 0
    jr nc, .u8                              ; (going backwards a hair, at a standstill: none)
    swap a
    ld b, a
    ld a, [wU]
    swap a
    and $0F
    or b
    ld b, a
.u8
    ld a, b
    ldh [hU8], a
    call MulU8
    REPT 4
        srl h
        rr l
    ENDR
    ld a, [wU]
    add l
    ld l, a
    ld a, [wU + 1]
    adc h
    ld h, a
    ld a, l
    ld [wDs], a
    ld a, h
    ld [wDs + 1], a
    ; wS += ds (24 bit, wraps at the lap)
    ld e, l
    ld d, h
    ld a, d
    rla
    sbc a
    ld b, a                                 ; sign extension of ds
    ld hl, wS
    ld a, [hl]
    add e
    ld [hl+], a
    ld a, [hl]
    adc d
    ld [hl+], a
    ld a, [hl]
    adc b
    and $3F
    ld [hl], a

    ; --- da = u * tan(theta)
    ld a, [wThetaIdx]
    ld e, a
    ld d, 0
    ld hl, TanTab
    add hl, de
    ld e, [hl]
    ldh a, [hU8]
    call MulU8
    REPT 4
        srl h
        rr l
    ENDR
    ld a, [wTheta + 2]
    bit 7, a
    call nz, NegHL
    ld a, [wA]
    add l
    ld [wA], a
    ld a, [wA + 1]
    adc h
    ld [wA + 1], a

    ; --- the bend turns the road under the car: theta -= 3 * level * ds / 256
    ld a, [wTheta + 1]
    ld [wThetaOld], a
    ld a, [wTheta + 2]
    ld [wThetaOld + 1], a
    ld a, [wS + 1]
    ld l, a
    ld a, [wS + 2]
    ld h, a
    ld a, h                                 ; chunk = s >> 8
    ld e, a
    ld d, 0
    ld hl, wCurve3
    add hl, de
    ld a, [hl]
    ld [wCurve], a
    bit 7, a
    jr z, .curvePos
    cpl
    inc a
.curvePos
    ld e, a
    ld a, [wDs + 1]
    cp 16
    ld b, 0
    jr nc, .ds8
    swap a
    ld b, a
    ld a, [wDs]
    swap a
    and $0F
    or b
    ld b, a
.ds8
    ld a, b
    call MulU8                              ; ds * 16 * |3 level|: times 16 is 8.16 steps
    ld a, h
    swap a
    and $0F
    ld b, a
    ld a, h
    swap a
    and $F0
    ld h, a
    ld a, l
    swap a
    ld l, a
    and $0F
    or h
    ld h, a
    ld a, l
    and $F0
    ld l, a                                 ; b:hl
    ld a, [wCurve]
    bit 7, a
    jr nz, .curveAdd
    ; right bend: negate the product, then add
    xor a
    sub l
    ld l, a
    ld a, 0
    sbc h
    ld h, a
    ld a, 0
    sbc b
    ld b, a
.curveAdd                                   ; b:hl = change of theta from the bend
    ld a, h
    ld [wBend], a
    ld a, b
    ld [wBend + 1], a
    ld a, [wTheta]
    add l
    ld [wTheta], a
    ld a, [wTheta + 1]
    adc h
    ld l, a
    ld a, [wTheta + 2]
    adc b
    ld h, a
    ; + steering
    ld a, [wTurn]
    add l
    ld l, a
    ld a, [wTurn + 1]
    adc h
    ld h, a
    ; the cone
    bit 7, h
    jr nz, .thetaNeg
    ld a, h
    cp THETA_MAX
    jr c, .thetaOk
    ld hl, THETA_MAX << 8
    jr .thetaOk
.thetaNeg
    ld a, h
    cp LOW(-THETA_MAX)
    jr nc, .thetaOk
    ld hl, -(THETA_MAX << 8)
.thetaOk
    ld a, l
    ld [wTheta + 1], a
    ld a, h
    ld [wTheta + 2], a
    push hl
    call Grip                               ; where the car goes follows where it points
    pop hl

    ; --- the sky follows the car's true heading: (theta change) - (the bend's part)
    ld a, [wThetaOld]
    ld e, a
    ld a, [wThetaOld + 1]
    ld d, a
    ld a, l
    sub e
    ld l, a
    ld a, h
    sbc d
    ld h, a
    ld a, [wBend]
    ld e, a
    ld a, [wBend + 1]
    ld d, a
    ld a, l
    sub e
    ld l, a
    ld a, h
    sbc d
    ld h, a                                 ; hl = heading change, steps 8.8
    ; * 5.64 px a step
    ld d, h
    ld e, l
    ld b, h
    ld c, l
    add hl, hl
    add hl, hl
    add hl, bc                              ; 5x
    sra d
    rr e
    add hl, de                              ; + x/2
    sra d
    rr e
    sra d
    rr e
    add hl, de                              ; + x/8
    sra d
    rr e
    sra d
    rr e
    sra d
    rr e
    add hl, de                              ; + x/64
    ld a, [wSky]
    add l
    ld [wSky], a
    ld a, [wSky + 1]
    adc h
    ld [wSky + 1], a

    jp RailTest                             ; --- the rail (src/drive.asm)


; ---------------------------------------------------------------------------------------
; The road: picture -> spans.
RenderRoad:
    ; --- heading cell, sub-rotation and what is left over
    ; --- how far the car is past the picture's position (1/16 units), and what the bend
    ;     does over that distance: the heading against the road *at the picture*
    ld a, [wS]
    swap a
    and $0F
    ld b, a
    ld a, [wS + 1]
    swap a
    and $F0
    or b
    ldh [hEps], a
    ld e, a
    ld d, 0
    ld a, [wS + 2]
    ld c, a
    ld b, 0
    ld hl, wCurve3
    add hl, bc
    ld a, [hl]
    ldh [hTmp], a
    bit 7, a
    jr z, .levelPos
    cpl
    inc a
.levelPos
    ld c, a
    call MulU16U8
    REPT 4
        srl h
        rr l
    ENDR                                    ; hl = the road's turn since the picture, steps 8.8
    ld d, h
    ld e, l
    srl d
    rr e                                    ; de = half of it
    ldh a, [hTmp]
    bit 7, a
    jr z, .bendPos
    call NegHL
    xor a
    sub e
    ld e, a
    sbc a
    sub d
    ld d, a
.bendPos
    ld a, [wTheta + 1]
    ld c, a
    ld a, [wTheta + 2]
    ld b, a
    add hl, bc
    push hl                                 ; heading at the picture
    ld h, d
    ld l, e
    add hl, bc                              ; heading half way there: the way the car came
    ld a, h
    ldh [hTmp], a
    add 32
    ld h, a
    add hl, hl
    add hl, hl
    ld c, h
    ld b, 0                                 ; bc = that heading in quarter steps, for tables
    ld hl, CosTab
    add hl, bc
    ld a, [hl]
    push bc
    ld c, a
    ldh a, [hEps]
    ld e, a
    ld d, 0
    call MulU16U8                           ; h = distance along the view, 1/16 units
    ld a, h
    add 4
    jr c, .tiMax
    srl a
    srl a
    srl a
    jr .tiOk
.tiMax
    ld a, FWD_LEVELS - 1
.tiOk
    ldh [hTi], a
    pop bc
    ld hl, SinATab
    add hl, bc
    ld c, [hl]
    ldh a, [hEps]
    ld e, a
    ld d, 0
    call MulU16U8
    REPT 4
        srl h
        rr l
    ENDR                                    ; hl = distance across the view (8.8, wA's units)
    ldh a, [hTmp]
    bit 7, a
    call nz, NegHL
    ld a, l
    ldh [hLat], a
    ld a, h
    ldh [hLat + 1], a
    pop hl
    ld a, h
    add CELLS
    ld h, a                                 ; hl = heading at the picture + CELLS steps
    ld a, h
    srl a
    ldh [hCell], a
    ld a, l
    rlca
    rlca
    rlca
    and 7
    bit 0, h
    jr z, .evenStep
    or 8
.evenStep
    ldh [hSub], a
    ld a, h
    and 1
    dec a
    ld h, a                                 ; hl = heading inside the cell, -256..255 (8.8)
    ; the car turns about itself, not the camera: slide by 128 * sin(delta) = delta * 67/16
    ld d, h
    ld e, l
    REPT 6
        add hl, hl
    ENDR
    add hl, de
    add hl, de
    add hl, de                              ; * 67
    REPT 4
        sra h
        rr l
    ENDR
IF DEF(DMG)
    ld a, [wTheta + 1]
    ld [wThetaRender], a
    ld a, [wTheta + 2]
    ld [wThetaRender + 1], a
ENDC
    ld a, [wA]
    ld [wARender], a
    sub l
    ld l, a
    ld a, [wA + 1]
    ld [wARender + 1], a
    sbc h
    ld h, a
    ldh a, [hLat]
    ld e, a
    ldh a, [hLat + 1]
    ld d, a
    ld a, l
    sub e
    ld l, a
    ld a, h
    sbc d
    ld h, a                                 ; hl = a'
    ; K = a' >> 6: px of slide per line, 8.8
    ld a, h
    add hl, hl
    add hl, hl
    ld l, h
    rlca
    rlca
    and 3
    bit 1, a
    jr z, .kPos
    or $FC
.kPos
    ld h, a                                 ; hl = K
    ldh [hKeep + 1], a
    ld a, l
    ldh [hKeep], a                          ; (kept for the test harness)
    bit 7, h
    jr z, .slideLeft
    call NegHL
    ld a, $86                               ; add a, [hl]
    ld [DrawChain.shearLo], a
    ld a, $0C                               ; inc c
    ld [DrawChain.shearFix], a
    jr .haveMag
.slideLeft
    ld a, $96                               ; sub [hl]
    ld [DrawChain.shearLo], a
    ld a, $0D                               ; dec c
    ld [DrawChain.shearFix], a
.haveMag
    ld a, h
    cp HIGH(SHEAR_MAX)
    jr c, .magOk
    jr nz, .magClamp
    ld a, l
    cp LOW(SHEAR_MAX)
    jr c, .magOk
.magClamp
    ld hl, SHEAR_MAX
.magOk
    ld d, h
    ld e, l
    ld hl, 128
    ld bc, wShear
    REPT SHEAR_LINES
        ld a, h
        ld [bc], a
        inc c
        add hl, de
    ENDR

    ; --- find the picture: directory entry for s / 8, then the cell's pointer in its block
    ldh a, [hTrkBank]
    BANK_A
    ld a, [wS + 1]
    ld l, a
    ld a, [wS + 2]
    ld h, a
    srl h
    rr l
    srl h
    rr l
    ld a, l
    and $FC
    ld l, a
    set 6, h                                ; $4000 + (s / 16) * 4
    ld a, [hl+]
    ld b, a
    inc hl                                  ; (a track has under 256 banks of them)
    ld a, [hl+]
    ld h, [hl]
    ld l, a
IF DEF(DMG)
    ldh a, [hRoadHi]                        ; (noted before they are switched: PlaySong)
    ld c, a
    ldh a, [hRoadLo]
    add b
    ldh [hBank], a
    ld b, a
    ld a, c
    adc 0
    ldh [hBankHi], a
    ld [rROMB1], a
    ld a, b
    ld [rROMB0], a
ELSE
    ldh a, [hRoadLo]
    add b
    ld [rROMB0], a
    ldh a, [hRoadHi]                        ; the ROM has more than 256 banks: the ninth bit
    adc 0
    ld [rROMB1], a
ENDC
    ldh a, [hCell]
    add a
    add l
    ld l, a
    jr nc, .noCarry
    inc h
.noCarry
    ld a, [hl+]
    ld h, [hl]
    ld l, a
    ld a, [hl+]                             ; length (even: items are two bytes)
    srl a
    ld b, a
    ld de, wPic
.copy
    ld a, [hl+]
    ld [de], a
    inc e
    ld a, [hl+]
    ld [de], a
    inc e
    dec b
    jr nz, .copy
    xor a                                   ; every other bank is below 256
IF DEF(DMG)
    ldh [hBankHi], a
ENDC
    ld [rROMB1], a

    ; --- walk both chains, with the tables for this frame's forward move and turn
    ld a, BANK_FWD
    BANK_A
    ldh a, [hTi]
    add HIGH(FwdTables)
    ld [DrawChain.fwdPage + 1], a
    ldh a, [hSub]
    add ROT_PAGE
    ld [DrawChain.rotPage + 1], a
    ldh a, [hSub]
    srl a
    add ROT_PAGE + SUBS
    ld [DrawChain.rotCPage + 1], a
    ld de, wPic
    ld a, HIGH(wSpanL)
    ldh [hDest], a
    ld a, 255
    ldh [hNone], a
    call DrawChain
    ld a, HIGH(wSpanR)
    ldh [hDest], a
    xor a
    ldh [hNone], a
    call DrawChain
    ld a, BANK_TAB
    BANK_A
    ret

; ---------------------------------------------------------------------------------------
; Spans -> SCY and SCX of every ground line, into the back buffer.
Finalize:
    ld a, BANK_FIN                          ; (BuildPal, next, leaves BANK_TAB in again)
    BANK_A
    ldh a, [hBackHi]
    ld b, a
IF DEF(DMG)
    ld c, BUF_1
ELSE
    ld c, BUF_FIRST + 1
ENDC
    ld hl, wSpanL + D_TOP
    jp FinalizeLines

; Which palette each ground line loads.  A line's depth plus the distance driven picks the
; city's stripes; all of that is worked out in advance (tools/gen_data.py flag_tables), so
; this only copies one row of flags per band into the back buffer.
IF DEF(DMG)
; The original Game Boy's: a line's flag is where its palette's BGP is (wPalData); the lines
; set in pairs have their first line's.
MACRO PAL_LINE
    ld a, [hl+]
    ld c, a
    ld a, [bc]
    ld [de], a
    inc e
    inc e
    inc e
ENDM
; \1..\2 - 1: the ground lines whose flags hl is at (a row of a table)
MACRO PAL_LINES
    FOR LN, \1, \2
        IF LN <= D_SPLIT || (LN - D_SPLIT) % 2 == 0
            PAL_LINE
        ELSE
            inc hl
        ENDC
        IF LN == D_SPLIT                    ; (the other pairs in the buffer's second page)
            ld a, d
            add PAIR_PAGE
            ld d, a
            ld e, BUF_2 + 2
        ENDC
    ENDR
ENDM
BuildPal:
    ld a, [wPalF]                           ; (the track's ground: city or moon)
    BANK_A
    ldh a, [hBackHi]
    ld d, a
    ld e, BUF_1 + 2
    ld a, [wS + 1]
    ld l, a
    ld a, [wS + 2]
    ld h, a
    REPT 4
        srl h
        rr l
    ENDR
    ld h, 0                                 ; distance / 16, low byte
    REPT 5
        add hl, hl
    ENDR
    ld bc, PalFlagsFar
    add hl, bc
    ld b, HIGH(wPalData)
    PAL_LINES D_TOP, D_TOP + FAR_LINES
    ld a, [wPalN]
    BANK_A
    ld a, [wS + 1]
    ld l, a
    ld h, 0
    REPT 6
        add hl, hl
    ENDR
    set 6, h
    PAL_LINES D_TOP + FAR_LINES, D_END
    ld a, BANK_TAB
    BANK_A
    ret
ELSE
BuildPal:
    ld a, [wPalF]                           ; (the track's ground: city or moon)
    BANK_A
    ldh a, [hBackHi]
    ld d, a
    ld e, BUF_FIRST
    ld a, [wS + 1]
    ld l, a
    ld a, [wS + 2]
    ld h, a
    REPT 4
        srl h
        rr l
    ENDR
    ld h, 0                                 ; distance / 16, low byte
    REPT 5
        add hl, hl
    ENDR
    ld bc, PalFlagsFar
    add hl, bc
    REPT FAR_LINES
        ld a, [hl+]
        ld [de], a
        inc e
        inc e
        inc e
    ENDR
    ld a, [wPalN]
    BANK_A
    ld a, [wS + 1]
    ld l, a
    ld h, 0
    REPT 6
        add hl, hl
    ENDR
    set 6, h
    REPT NEAR_LINES
        ld a, [hl+]
        ld [de], a
        inc e
        inc e
        inc e
    ENDR
    ld a, BANK_TAB
    BANK_A
    ret
ENDC

; ---------------------------------------------------------------------------------------
; Code that runs from RAM because it patches its own operands.
SECTION "ram code", ROMX, BANK[BANK_GFX]
RamCodeSrc:
LOAD "ram code live", WRAM0[$C700]
RamCode:

; Walk one chain of the picture (wPic) into a span page.
; in: de = chain, hDest = page of the span bytes, hNone = byte for "no road"
; out: de = just past the chain
; hNcur = next line to draw; (hYcur, hXcur) = the vertex we are at, y in quarter lines.
; Each stored vertex (line, x) is first moved to where this frame sees it:
;   y = FwdY[forward][line] +- Adj[turn class of x][line]
;   x = x + Corr[forward class of line][x] + RotD[turn][x] - slide[y / 4]
DrawChain:
    ld [.spSave + 1], sp
    ld h, d
    ld l, e
    ld sp, hl                               ; the chain is read with pop: two bytes an item.
                                            ; (an interrupt only writes below sp: bytes already read)
    ld a, D_TOP
    ldh [hNcur], a
    xor a
    ldh [hRMode], a
.next
    pop bc                                  ; c = line - 8 and x bit 8, b = x low; or a marker twice
    ld a, c
    and $7F
    cp CH_HOLDA
    jp nc, .marker
    ld l, a
.fwdPage
    ld h, 0                                 ; (patched) forward tables for this frame
    ld d, [hl]                              ; y low
    set 7, l
    ld a, [hl]                              ; bit 7 = y bit 8, the rest = page of x corrections
    ld h, a
    rlca
    and 1
    ld e, a                                 ; y high
    res 7, h
    ld a, c
    rla
    ld a, b
    rra
    ld l, a                                 ; x9 / 2
    ld a, [hl]
.rotPage
    ld h, 0                                 ; (patched) x shift of this sub-rotation
    add [hl]
    ldh [hTmp], a                           ; px to add to x (+ 64)
.rotCPage
    ld h, 0                                 ; (patched) its y stretch classes
    ld a, [hl]                              ; page of that class's quarter lines, bit 7 = up
    ld h, a
    ld l, c
    res 7, l
    res 7, h
    rla
    ld a, [hl]
    jr c, .adjUp
    add d
    ld d, a
    jr nc, .yDone
    inc e
    jr .yDone
.adjUp
    ld l, a
    ld a, d
    sub l
    ld d, a
    jr nc, .yDone
    dec e
.yDone                                      ; e:d = y in quarter lines
    ld a, e
    rra
    ld a, d
    rra
    srl a
    ld l, a                                 ; the line the vertex is in
    ld a, d
    and 3
    ld a, l
    jr z, .whole
    inc a
.whole
IF DEF(HALF)
    inc a
    and $FE                                 ; ... the first even line
ENDC
    ldh [hD1], a                            ; first line at or below the vertex
    ld a, c
    rlca
    and 1
    inc a
    ld c, a                                 ; x high: bit 8 + HIGH(XO_BASE)
    ldh a, [hTmp]
    add b
    jr nc, .xNoCarry1
    inc c
.xNoCarry1
    add LOW(XO_BASE)
    jr nc, .xNoCarry2
    inc c
.xNoCarry2
    ld h, HIGH(wShear)
.shearLo
    sub [hl]                                ; (patched: add)
    jr nc, .xNoCarry3
.shearFix
    dec c                                   ; (patched: inc c)
.xNoCarry3
    ld l, a
    ld h, c                                 ; hl = the vertex's x as drawn
    ldh a, [hRMode]
    cp 2
    jr c, .plain
    jr nz, .setXOnly                        ; a jump on the line before: only its x counts
    push hl                                 ; a jump on this vertex's line: the old x down to it
    call .satXcur
    jr .doFill
.plain
    ldh a, [hNcur]
    ld c, a
    ldh a, [hD1]
    cp c
    jr z, .setX
    jr c, .setX                             ; not below the line we are on: only its place counts
    ldh a, [hRMode]
    or a
    jr nz, .segment
    push hl
    ldh a, [hNone]
.doFill
    ld b, a
    ldh a, [hD1]
    ld c, a
    ld a, b
    call .fill
    pop hl
.segDone
    ldh a, [hD1]
    ldh [hNcur], a
.setX
    ld a, d
    ldh [hYcur], a
    ld a, e
    ldh [hYcur + 1], a
.setXOnly
    ld a, l
    ldh [hXcur], a
    ld a, h
    ldh [hXcur + 1], a
    ld a, 1
    ldh [hRMode], a
    jp .next

.marker
    sub CH_HOLDA
    jr z, .holdA
    dec a
    jr z, .hold
    dec a
    jr nz, .end
    ldh [hRMode], a                          ; gap: no road until the next vertex
    jp .next
.holdA
    ld a, 3
    ldh [hRMode], a
    jp .next
.hold
    ld a, 2
    ldh [hRMode], a
    jp .next
.end
    ld c, D_END
    ldh a, [hRMode]
    or a
    jr z, .endNone
    call .satXcur
    jr .endFill
.endNone
    ldh a, [hNone]
.endFill
    call .fill
    ld hl, 0
    add hl, sp
    ld d, h
    ld e, l                                 ; de = the next chain
.spSave
    ld sp, 0                                ; (patched)
    ret

; a = byte, c = line to stop before: fill from hNcur
.fill
    ld b, a
    ld a, c
    cp D_END
    jr c, .fillStop
    ld c, D_END
.fillStop
    ldh a, [hDest]
    ld h, a
    ldh a, [hNcur]
    ld l, a
.fillLoop
    ld a, l
    cp c
    ret nc
    ld [hl], b
    inc l
IF DEF(HALF)
    inc l
ENDC
    jr .fillLoop

.satXcur
    ldh a, [hXcur + 1]
    cp 2
    jr nz, .satOff
    ldh a, [hXcur]
    ret
.satOff
    ccf
    sbc a
    ret

; A straight edge from (hYcur, hXcur) to (e:d, hl): one x per line, hNcur .. hD1-1.
; in: c = hNcur.  The vertex we are at becomes the new one on the way.
.segment
    ld a, c
    cp D_END
    jr nc, .segDone
    ld b, a
    ldh a, [hD1]
    cp D_END
    jr c, .segStop
    ld a, D_END
.segStop
    sub b
IF DEF(HALF)
    rrca
ENDC
    ldh [hN], a                             ; lines to draw
    ldh a, [hYcur]
    ld c, a
    ld a, b
    add a
    add a
    sub c
    ldh [hO], a                             ; quarter lines from the old vertex to the first line
    ld a, d
    ldh [hYcur], a
    sub c
    ld c, a
    ldh a, [hYcur + 1]
    ld b, a
    ld a, e
    ldh [hYcur + 1], a
    sbc b
    jr z, .ddOk
    ld c, 255
.ddOk                                       ; c = dd, quarter lines between the vertices
    ldh a, [hXcur]
    ld e, a
    ld a, l
    ldh [hXcur], a
    sub e
    ld l, a
    ldh a, [hXcur + 1]
    ld d, a
    ld a, h
    ldh [hXcur + 1], a
    sbc d
    ld h, a                                 ; hl = dx, de = x at the old vertex
    bit 7, h
    jp nz, .neg

    call .slope
    add hl, de
    ld d, h
    ld e, l                                 ; de = x on the first line
    ld l, a
    ld a, b
    or a
    jr nz, .posAny
    ld a, l                                 ; under 1 px a line: the loop that mostly stays put
    ld [.pzR + 1], a
    ld a, c
    ld [.pzD1 + 1], a
    ld [.pzD2 + 1], a
    ldh a, [hErr]
    ld c, a
    ldh a, [hN]
    ld b, a
    ldh a, [hDest]
    ld h, a
    ldh a, [hNcur]
    ld l, a
.pzOuter
    ld a, d
    cp 2
    jr nz, .pzOff
.pzLoop
    ld [hl], e
    inc l
IF DEF(HALF)
    inc l
ENDC
    ld a, c
.pzR
    add 0
    jr c, .pzStep
.pzD1
    cp 0
    jr nc, .pzStep
    ld c, a
    dec b
    jr nz, .pzLoop
    jp .segEnd
.pzStep
.pzD2
    sub 0
    ld c, a
    inc de
    dec b
    jr nz, .pzOuter
    jp .segEnd
.pzOff                                      ; off the screen: carry on in the general loop
    xor a
    ld [.posQ + 1], a
    ld a, [.pzR + 1]
    ld [.posR + 1], a
    ld a, [.pzD1 + 1]
    ld [.posD1 + 1], a
    ld [.posD2 + 1], a
    jr .posLoop
.posAny
    ld [.posQ + 1], a
    ld a, l
    ld [.posR + 1], a
    ld a, c
    ld [.posD1 + 1], a
    ld [.posD2 + 1], a
    ldh a, [hErr]
    ld c, a
    ldh a, [hN]
    ld b, a
    ldh a, [hDest]
    ld h, a
    ldh a, [hNcur]
    ld l, a
.posLoop
    ld a, d
    cp 2
    jr nz, .posSat
    ld [hl], e
.posPut
    inc l
IF DEF(HALF)
    inc l
ENDC
    ld a, e
.posQ
    add 0
    ld e, a
    jr nc, .posNoCarry
    inc d
.posNoCarry
    ld a, c
.posR
    add 0
    jr c, .posStep
.posD1
    cp 0
    jr c, .posNoStep
.posStep
.posD2
    sub 0
    inc de
.posNoStep
    ld c, a
    dec b
    jr nz, .posLoop
.segEnd
    ldh a, [hD1]
    ldh [hNcur], a
    jp .next
.posSat
    ccf
    sbc a
    ld [hl], a
    jr .posPut

.neg
    xor a
    sub l
    ld l, a
    sbc a
    sub h
    ld h, a
    call .slope
    push af
    ld a, e
    sub l
    ld e, a
    ld a, d
    sbc h
    ld d, a                                 ; de = x on the first line
    pop af
    ld l, a
    ld a, b
    or a
    jr nz, .negAny
    ld a, l
    ld [.nzR + 1], a
    ld a, c
    ld [.nzD1 + 1], a
    ld [.nzD2 + 1], a
    ldh a, [hErr]
    ld c, a
    ldh a, [hN]
    ld b, a
    ldh a, [hDest]
    ld h, a
    ldh a, [hNcur]
    ld l, a
.nzOuter
    ld a, d
    cp 2
    jr nz, .nzOff
.nzLoop
    ld [hl], e
    inc l
IF DEF(HALF)
    inc l
ENDC
    ld a, c
.nzR
    add 0
    jr c, .nzStep
.nzD1
    cp 0
    jr nc, .nzStep
    ld c, a
    dec b
    jr nz, .nzLoop
    jp .segEnd
.nzStep
.nzD2
    sub 0
    ld c, a
    dec de
    dec b
    jr nz, .nzOuter
    jp .segEnd
.nzOff
    xor a
    ld [.negQ + 1], a
    ld a, [.nzR + 1]
    ld [.negR + 1], a
    ld a, [.nzD1 + 1]
    ld [.negD1 + 1], a
    ld [.negD2 + 1], a
    jr .negLoop
.negAny
    ld [.negQ + 1], a
    ld a, l
    ld [.negR + 1], a
    ld a, c
    ld [.negD1 + 1], a
    ld [.negD2 + 1], a
    ldh a, [hErr]
    ld c, a
    ldh a, [hN]
    ld b, a
    ldh a, [hDest]
    ld h, a
    ldh a, [hNcur]
    ld l, a
.negLoop
    ld a, d
    cp 2
    jr nz, .negSat
    ld [hl], e
.negPut
    inc l
IF DEF(HALF)
    inc l
ENDC
    ld a, e
.negQ
    sub 0
    ld e, a
    jr nc, .negNoBorrow
    dec d
.negNoBorrow
    ld a, c
.negR
    add 0
    jr c, .negStep
.negD1
    cp 0
    jr c, .negNoStep
.negStep
.negD2
    sub 0
    dec de
.negNoStep
    ld c, a
    dec b
    jr nz, .negLoop
    jp .segEnd
.negSat
    ccf
    sbc a
    ld [hl], a
    jr .negPut

; The walk's numbers for an edge.  in: hl = |dx|, c = dd, hO.  de and c are kept.
; out: hl = px along at the first line, hErr = the error term there,
;      b = px per line (Q), a = error per line (R)
; With q1, r1 = |dx| / dd: the first line is hO * |dx| / dd along; a line adds 4 * |dx| / dd.
.slope
    ld a, h
    or a
    jr nz, .slopeAny
    ld a, l
    cp c
    jr nc, .slopeAny
    ; under 4 px a line (nearly every edge): no division.  One "micro step" adds |dx| to
    ; an error term and carries into x when it passes dd; hO of them reach the first
    ; line, 4 of them make a line's step.
    ld b, l
    ldh a, [hO]
    ld h, a
    ld l, 0
    ld a, c
    srl a
    inc h
    dec h
    jr z, .fastStart
.fastO
    add b
    jr c, .fastOStep
    cp c
    jr c, .fastONone
.fastOStep
    sub c
    inc l
.fastONone
    dec h
    jr nz, .fastO
.fastStart
    ldh [hErr], a
    xor a
    ld h, a
    REPT 4
        add b
        jr c, .step\@
        cp c
        jr c, .none\@
.step\@
        sub c
        inc h
.none\@
    ENDR
IF DEF(HALF)                                ; a step is two lines: twice that
    sla h
    add a
    jr c, .step2
    cp c
    jr c, .none2
.step2
    sub c
    inc h
.none2
ENDC
    ld b, h
    ld h, 0
    ret
.slopeAny
    push de
    ld a, h
    or a
    jr nz, .divLong
    ld h, l
    ld l, 0
    ld b, 8
    jr .divGo
.divLong
    REPT 5
        add hl, hl
    ENDR
    ld b, 11
.divGo
    xor a
.divLoop
    add hl, hl
    rla
    jr c, .divSub
    cp c
    jr c, .divSkip
.divSub
    sub c
    inc l
.divSkip
    dec b
    jr nz, .divLoop
    ldh [hR1], a
    ld a, l
    ldh [hQ1], a
    ld a, h
    ldh [hQ1 + 1], a
    ; where the first line is: de = px along, l = error term
    ld a, c
    srl a
    ld l, a
    ld h, 0
    ld de, 0
    ldh a, [hO]
    or a
    jr z, .startDone
    ld b, a
.oLoop
    ldh a, [hR1]
    add l
    ld l, a
    jr nc, .oNoCarry
    inc h
.oNoCarry
    ldh a, [hQ1]
    add e
    ld e, a
    ldh a, [hQ1 + 1]
    adc d
    ld d, a
    dec b
    jr nz, .oLoop
.oNorm
    ld a, h
    or a
    jr nz, .oSub
    ld a, l
    cp c
    jr c, .startDone
.oSub
    ld a, l
    sub c
    ld l, a
    jr nc, .oNoBorrow
    dec h
.oNoBorrow
    inc de
    jr .oNorm
.startDone
    ld a, l
    ldh [hErr], a
    ; per line: Q = 4 * q1 + (4 * r1) / dd, R = (4 * r1) mod dd
    ldh a, [hR1]
    ld l, a
    ld h, 0
    add hl, hl
    add hl, hl
IF DEF(HALF)
    add hl, hl
ENDC
    ld b, 0
.rNorm
    ld a, h
    or a
    jr nz, .rSub
    ld a, l
    cp c
    jr c, .rDone
.rSub
    ld a, l
    sub c
    ld l, a
    jr nc, .rNoBorrow
    dec h
.rNoBorrow
    inc b
    jr .rNorm
.rDone
    ldh a, [hQ1 + 1]
    or a
    jr nz, .qMax
    ldh a, [hQ1]
IF DEF(HALF)
    cp 32
    jr nc, .qMax
    add a
ELSE
    cp 64
    jr nc, .qMax
ENDC
    add a
    add a
    add b
    jr nc, .qOk
.qMax
    ld a, 255
.qOk
    ld b, a
    ld a, l
    ld h, d
    ld l, e
    pop de
    ret

RamCodeEnd:
ENDL
RamCodeSrcEnd:

; ---------------------------------------------------------------------------------------
; Page-aligned tables in bank 0 (the interrupt and Finalize index them by low byte).
; The ground changes scenery where the track does (wScenery, by chunk): not at once, but one
; colour of its palettes every fourth frame, in a scattered order, so that it comes over the
; whole picture in about four seconds.  (In bank 0: it reads another bank's palettes.)
SECTION "scenery", ROM0
ScenePage:                                  ; a = scenery -> a = the page of its palettes
    ld c, a                                 ; (in wSceneBank): the track's in grey, or the
    ld a, [wColour]                         ; hour's (COLOUR) beside the track's song
    or a
    ld b, HIGH(SceneryGrey)
    ld a, [wTrack]
    jr z, .three
    ld b, HIGH(COLOUR_PAGES)
    ld a, [wColour]
    dec a
.three
    ld e, a
    add a
    add e
    add c
    add b
    ret
SceneStep:
    ld a, [wFadeLeft]
    or a
    jr nz, .fading
    ld a, [wS + 2]
    ld l, a
    ld h, HIGH(wScenery)
    ld a, [hl]
    and $7F                                 ; (bit 7: ice, IceStep)
    ld hl, wSceneNow
    cp [hl]
    ret z
    ld [hl], a
    call ScenePage
    ld [wScenePage], a
IF DEF(DMG)
    ld a, 62 * 2
ELSE
    ld a, 62 * 4
ENDC
    ld [wFadeLeft], a
    ret
.fading
    dec a
    ld [wFadeLeft], a
    ld e, a
IF DEF(DMG)
    rra                                     ; (a picture is two frames: every second one)
    ret c
ELSE
    and 3
    ret nz
    ld a, e
    rrca
    rrca
ENDC
    and 63
    ld e, a
    ld d, 0
    ld hl, FadeOrder
    add hl, de
    ld l, [hl]
    ld h, HIGH(wPalData)
    ld e, l
    ld a, [wScenePage]
    ld d, a
    ld a, [wSceneBank]
    BANK_A
IF DEF(DMG)
    ld b, $30                               ; the palette's BGP is at its flag: colour 2's two
    bit 1, l                                ; bits of it, or colour 3's
    jr z, .bits
    ld b, $C0
.bits
    ld a, l
    and $F8
    or 4
    ld l, a
    ld e, a
    ld a, [de]
    xor [hl]
    and b
    xor [hl]
    ld [hl], a
ELSE
    ld a, [de]
    ld b, a
    inc e
    ld a, [de]
    di                                      ; (both bytes of the colour between two lines)
    ld [hl], b
    inc l
    ld [hl], a
    ei
ENDC
    ld a, BANK_TAB
    BANK_A
    ret
FadeOrder:
    INCBIN "{GEN}/fade_order.bin"

; Ice (BLUE DEEP): in the chunks whose scenery has bit 7 set the road is ice from edge to edge
; (tools/minimap/gen_tracks.py ice=).  wIce says the car is on it (src/drive.asm: the car
; goes on the way it was going, and comes round slowly unless it is slow).  The road is drawn
; as ice, white, from a chunk before, turning over a quarter of a second and back after.
; The road is one colour of the ground's palette, which no line changes: it is faded there
; (the vertical blank writes it, hRoadCol).  The original Game Boy's lines each bring their own
; BGP: colour 1's two bits of every one are turned white, one palette a frame, and back from
; PalData.  (BANK_TAB's: the main loop has it in.)
DEF ICE_STEPS  EQU 16
PUSHS
SECTION "ice", ROMX, BANK[BANK_TAB]
IceStep:
    ld a, [wS + 2]
    and 63
    ld l, a
    ld h, HIGH(wScenery)
    ld a, [hl]
    rlca
    and 1
    ld [wIce], a
    ld b, a
    inc l
    res 6, l
    ld a, [hl]
    rlca
    and 1
    or b
    ld b, a                                 ; b = drawn as ice: here or in the next chunk
    ld hl, wIceLeft
    ld a, [hl]
    or a
    jr nz, .turning
    ld a, [wIceShown]
    cp b
    ret z
    ld a, b
    ld [wIceShown], a
IF DEF(DMG)
    ld [hl], 32
ELSE
    ld [hl], ICE_STEPS
ENDC
    ret
.turning
    dec [hl]
IF DEF(DMG)
    ld a, [hl]
    add a
    add a
    add a
    or 4                                    ; (the palette's BGP: colour 1's two bits of it)
    ld l, a
    ld e, a
    ld h, HIGH(wPalData)
    ld a, [wIceShown]
    or a
    jr z, .back
    ld a, [hl]
    or a
    ret z                                   ; (a palette no line has)
    and $F3                                 ; white
    ld [hl], a
    ret
.back
    ld d, HIGH(PalData)                     ; (the road's shade is the same in every scenery)
    ld a, [de]
    xor [hl]
    and $0C
    xor [hl]
    ld [hl], a
    ret
ELSE
    ld c, [hl]                              ; steps left: how far along, 0 road .. ICE_STEPS ice
    ld a, [wIceShown]
    or a
    ld a, c
    jr z, .along
    cpl
    add ICE_STEPS + 1
.along
    add a
    ld c, a
    ld b, 0
    ld hl, IceFade
    ld a, [wColour]
    or a
    jr z, .grey
    ld hl, IceFade.colour
.grey
    add hl, bc
    di
    ld a, [hl+]
    ldh [hRoadCol], a
    ld a, [hl]
    ldh [hRoadCol + 1], a
    ld a, 1
    ldh [hRoadNew], a
    ei
    ret
; the road's grey (21) to the ice's, in ICE_STEPS steps: near white with COLOUR OFF, a pale blue
IceFade:
FOR K, ICE_STEPS + 1
    dw (21 + (30 - 21) * K / ICE_STEPS) * (1 | (1 << 5) | (1 << 10))
ENDR
.colour
FOR K, ICE_STEPS + 1
    dw (21 + (23 - 21) * K / ICE_STEPS) | ((21 + (29 - 21) * K / ICE_STEPS) << 5) | ((21 + (31 - 21) * K / ICE_STEPS) << 10)
ENDR
ENDC
POPS

SECTION "scenery palettes", ROMX[$4000], BANK[BANK_SCENE]
SceneryGrey:                                ; three pages a track (its sceneries), in grey
    INCBIN "{GEN}/scenery.bin"

; COLOUR's hours, a track's in its song's bank (tools/gen_data.py SCHEMES): three scenery
; pages an hour, then each hour's 8 background palettes
DEF COLOUR_PAGES EQU $6000
DEF COLOUR_PALS  EQU COLOUR_PAGES + 4 * 3 * 256
IF !DEF(DMG)
FOR T, TRACKS
SECTION "colours {d:T}", ROMX[COLOUR_PAGES], BANK[BANK_SONG + T]
    INCBIN "{GEN}/colours{d:T}.bin"
ENDR
ENDC
ASSERT BANK(race_song) == BANK_SONG && BANK(ocean_song) == BANK_SONG + 1, "COLOUR: a track's hours go in its song's bank"
ASSERT BANK(wind_song) == BANK_SONG + 2 && BANK(port_song) == BANK_SONG + 3, "COLOUR: a track's hours go in its song's bank"
ASSERT BANK(road3e_song) == BANK_SONG + 4, "COLOUR: a track's hours go in its song's bank"

SECTION "sky record", ROM0
SkyRec:
    db REC_SKY

SECTION "PalData", ROM0, ALIGN[8]
PalData:
    INCBIN "{GEN}/paldata.bin"

SECTION "turn tables", ROM0[ROT_PAGE << 8]
RotD:
    INCBIN "{GEN}/rot.bin"

; Page-aligned tables for Finalize (in its bank).
MACRO PAGE
SECTION "\1", ROMX, BANK[BANK_FIN], ALIGN[8]
\1:
    INCBIN \2
ENDM
    PAGE RowN,       "{GEN}/row_n.bin"
    PAGE RowC,       "{GEN}/row_c.bin"
    PAGE LeftAlign,  "{GEN}/la.bin"
    PAGE RightAlign, "{GEN}/ra.bin"
    PAGE NoneScy,    "{GEN}/none_scy.bin"
    PAGE NoneLeft,   "{GEN}/none_l.bin"
    PAGE NoneRight,  "{GEN}/none_r.bin"
    PAGE FullScy,    "{GEN}/full_scy.bin"


; One copy of this per ground line (the loop's bookkeeping was a sixth of its time).
; hl -> the line's left span byte, bc -> its SCY in the back buffer.
MACRO FIN_LINE
    ld a, [hl]
    cp 49
    jr c, .leftOff\@
    inc h
    ld d, [hl]
    dec h
    ld a, d
    cp 208
    jr nc, .rightOff\@
    sub [hl]                                ; width
    jr c, .noneR\@
    jr z, .noneR\@
    ; both edges on screen: the row of this width, centred on the span
    ld e, a
    ld d, HIGH(RowN)
    ld a, [de]
    sub l
    ld [bc], a
    inc c
    ld a, e
    srl a
    add [hl]
    cpl
    add 177
    jr .store\@
.leftOff\@
    inc h
    ld a, [hl]
    dec h
    cp 208
    jr nc, .full\@
    cp 49
    jr c, .noneL\@
    ; right edge showing: a row at least this wide, its right edge on the span's
    sub [hl]
    ld e, a
    ld d, HIGH(RowC)
    ld a, [de]
    sub l
    ld [bc], a
    inc c
    ld d, HIGH(RightAlign)
    ld a, [de]
    inc h
    sub [hl]
    dec h
    jr .store\@
.rightOff\@
    ld a, [hl]
    cp 208
    jr nc, .noneR\@
    ld a, d
    sub [hl]
    ld e, a
    ld d, HIGH(RowC)
    ld a, [de]
    sub l
    ld [bc], a
    inc c
    ld d, HIGH(LeftAlign)
    ld a, [de]
    sub [hl]
    jr .store\@
.noneL\@                                    ; nothing to show, the road being off to the left
    ld e, l
    ld d, HIGH(NoneScy)
    ld a, [de]
    ld [bc], a
    inc c
    ld d, HIGH(NoneLeft)
    ld a, [de]
    jr .store\@
.noneR\@                                    ; ... off to the right, or there being none at all
    ld e, l
    ld d, HIGH(NoneScy)
    ld a, [de]
    ld [bc], a
    inc c
    ld d, HIGH(NoneRight)
    ld a, [de]
    jr .store\@
.full\@
    ld e, l
    ld d, HIGH(FullScy)
    ld a, [de]
    ld [bc], a
    inc c
IF DEF(DMG)
    ld a, 48                                ; (the widest row of the road, centred)
ELSE
    xor a
ENDC
.store\@
    ld [bc], a
    inc c
    inc c
    inc l
ENDM

SECTION "finalize lines", ROMX, BANK[BANK_FIN]
FinalizeLines:
IF DEF(DMG)
    REPT D_SPLIT - D_TOP                    ; the single lines
        FIN_LINE
    ENDR
    FIN_LINE                                ; the first pair, by its first line
    inc l
    ld a, b                                 ; the others in the buffer's second page
    add PAIR_PAGE
    ld b, a
    ld c, BUF_2
    REPT LINES_2
        FIN_LINE
        inc l
    ENDR
ELSE
    REPT D_END - D_TOP
        FIN_LINE
    ENDR
ENDC
    ret

SECTION "rival code", ROMX, BANK[BANK_TAB]
INCLUDE "src/rivals.asm"
INCLUDE "src/sound.asm"
INCLUDE "src/objects.asm"
INCLUDE "src/drive.asm"
INCLUDE "src/hud.asm"
INCLUDE "src/menu.asm"
INCLUDE "src/link.asm"

SECTION "squares", ROMX, BANK[BANK_TAB], ALIGN[8]
SqrTab:   INCBIN "{GEN}/sqr.bin"            ; n * n / 4 for n = 0..511: low bytes, then high

SECTION "rival near", ROMX, BANK[BANK_TAB], ALIGN[8]
DNear:    INCBIN "{GEN}/dnear.bin"
SECTION "rival far", ROMX, BANK[BANK_TAB], ALIGN[8]
DFar:     INCBIN "{GEN}/dfar.bin"
SECTION "rival frac", ROMX, BANK[BANK_TAB], ALIGN[8]
RFrac:    INCBIN "{GEN}/rfrac.bin"
SECTION "rival width", ROMX, BANK[BANK_TAB], ALIGN[8]
RWidth:   INCBIN "{GEN}/rwidth.bin"
SECTION "rival sin", ROMX, BANK[BANK_TAB], ALIGN[8]
RSinTab:  INCBIN "{GEN}/rsin.bin"

SECTION "small tables", ROMX, BANK[BANK_TAB]
SecTab:   INCBIN "{GEN}/sec.bin"
TanTab:   INCBIN "{GEN}/tan.bin"
AccelTab: INCBIN "{GEN}/accel.bin"
BrakeTab: INCBIN "{GEN}/brake.bin"
TurnFTab: INCBIN "{GEN}/turnf.bin"
CosTab:   INCBIN "{GEN}/cos.bin"
SinATab:  INCBIN "{GEN}/sina.bin"

SECTION "palette flags far", ROMX[$4000], BANK[BANK_PALF]
PalFlagsFar:
    INCBIN "{GEN}/palflags_far.bin"

SECTION "palette flags near", ROMX[$4000], BANK[BANK_PALN]
    INCBIN "{GEN}/palflags_near.bin"

SECTION "palette flags far, moon", ROMX[$4000], BANK[BANK_PALF1]
    INCBIN "{GEN}/palflags_far_moon.bin"

SECTION "palette flags near, moon", ROMX[$4000], BANK[BANK_PALN1]
    INCBIN "{GEN}/palflags_near_moon.bin"

SECTION "palette flags far, grass", ROMX[$4000], BANK[BANK_PALF2]
    INCBIN "{GEN}/palflags_far_grass.bin"

SECTION "palette flags near, grass", ROMX[$4000], BANK[BANK_PALN2]
    INCBIN "{GEN}/palflags_near_grass.bin"

SECTION "grass in the wind", ROMX[$4000], BANK[BANK_GRASS]
    INCBIN "{GEN}/grass.bin"

; The wind in the grass (GOLD WIND; tools/gen_data.py grass_script): a few cells of the
; ground's map are written each frame, so that their blades lean the other way (the Color:
; the cell's attribute, mirrored or not, lit or not; the original Game Boy: its tile or that
; tile mirrored).  The script goes round once for each of the car's gusts (src/drive.asm: the
; game's frame count), a step a frame and never two, waiting if it is ahead; at each round's
; start it is picked for the wind where the car is: the gust crosses the field the way it
; pushes the car.  Called while the screen is between pictures, with this bank in.
GrassStep:
    ld a, [wTrack]
    cp GRASS_TRACK
    ret nz
    ld hl, wGrassAt
    ldh a, [hGameFrame]
IF DEF(DMG)
    srl a                                   ; (a picture is two frames there)
ENDC
    sub [hl]
    and GRASS_STEPS - 1
    cp GRASS_STEPS / 2
    ret nc
    ld a, [hl]
    ld b, a
    inc a
    and GRASS_STEPS - 1
    ld [hl+], a
    ld a, b
    or a
    jr nz, .go
    ld a, [wS + 2]                          ; a new round: which way does it blow here?  (as it
    add LOW(wWind)                          ; did, where it does not)
    ld e, a
    ld d, HIGH(wWind)
    ld a, [de]
    or a
    jr z, .same
    ld [wGrassWind], a
.same
    ld a, [wGrassWind]
    add a
    ld de, GRASS_POS
    jr nc, .picked
    ld de, GRASS_NEG
.picked
    ld a, e
    ld [hl+], a
    ld [hl], d
    dec hl
.go
    ld a, [hl+]
    ld e, a
    ld d, [hl]
IF !DEF(DMG)
    ld a, 1
    ldh [rVBK], a
ENDC
    ld a, [de]
    inc de
    or a
    jr z, .done
    ld b, a
.put
    ld a, [de]
    inc de
    ld l, a
    ld a, [de]
    inc de
    ld h, a
    ld a, [de]
    inc de
    ld [hl], a
    dec b
    jr nz, .put
.done
IF !DEF(DMG)
    xor a
    ldh [rVBK], a
ENDC
    ld hl, wGrassPtr
    ld a, e
    ld [hl+], a
    ld [hl], d
    ret

SECTION "forward tables", ROMX[$4000], BANK[BANK_FWD]
FwdTables:
    INCBIN "{GEN}/fwd.bin"

SECTION "graphics", ROMX, BANK[BANK_GFX]
HeroTiles:  INCBIN "{GEN}/cars.bin"
IF !DEF(DMG)
RivalTiles: INCBIN "{GEN}/rivals.bin"       ; (VRAM bank 1: every hull at 16, 12, 8 and 4 px)
.end
ENDC
CarTiles:   INCBIN "{GEN}/car.bin"
.end
ObjPal:     INCBIN "{GEN}/objpal.bin"
ObjPalGrey: INCBIN "{GEN}/objpal_grey.bin"

FOR T, TRACKS
SECTION "track {d:T}", ROMX[$4000], BANK[BANK_TRK + T]
    INCBIN "build/road{d:T}_dir.bin"
    INCBIN "{GEN}/track{d:T}.bin"
FOR N, ROAD{d:T}_BANKS
SECTION "road {d:T} {d:N}", ROMX[$4000], BANK[ROADBASE{d:T} + N]
    INCBIN "build/road{d:T}.bin", N * $4000, $4000
ENDR
ENDR

IF DEF(DEMO)
; The demo (make demo): before each step of the game, the keys a planned race had there
; (makingfsub/video/race.cjs keys), from (keys, steps) pairs; a 0 count ends them, and the pad
; is back.  (BANK_TAB's, as the step is.)
SECTION "demo", ROMX, BANK[BANK_TAB]
DemoStep:
    ldh a, [hDemoOn]
    or a
    ret z
    ld a, [wDemoLeft]
    or a
    jr nz, .same
    ld hl, wDemoPtr
    ld a, [hl+]
    ld h, [hl]
    ld l, a
    ld a, [hl+]
    ld b, a
    ld a, [hl+]
    or a
    jr z, .over
    ld [wDemoLeft], a
    ld a, b
    ld [wDemoKeys], a
    ld a, l
    ld [wDemoPtr], a
    ld a, h
    ld [wDemoPtr + 1], a
.same
    ld hl, wDemoLeft
    dec [hl]
    ld a, [wDemoKeys]
    ld b, a
    ldh a, [hKeys]
    xor b
    and b
    ldh [hNewKeys], a
    ld a, b
    ldh [hKeys], a
    ret
.over
    xor a
    ldh [hDemoOn], a
    ldh [hNewKeys], a
    ret
DemoTab:   INCBIN "{DEMO_KEYS}"
ENDC


SECTION "track table", ROM0
TrackTab:                                   ; first bank of its road pictures, its song's bank,
FOR T, TRACKS                               ; the banks of its ground's palette flags
    dw ROADBASE{d:T}
    db BANK_SONG + T
    IF GROUND{d:T} == 2
        db BANK_PALF2, BANK_PALN2
    ELIF GROUND{d:T} == 1
        db BANK_PALF1, BANK_PALN1
    ELSE
        db BANK_PALF, BANK_PALN
    ENDC
ENDR
SongTab:
    dw race_song, ocean_song, wind_song, port_song, road3e_song

; ---------------------------------------------------------------------------------------
SECTION "line buffers", WRAM0[$C000]
wLineA: ds 256                              ; REC_START, 80 x (flag, SCY, SCX), REC_END
wLineB: ds 256
wSpanL: ds 256                              ; per ground line (index = d): left edge, x + 48
wSpanR: ds 256                              ; ... one past the right edge
wShear: ds 256                              ; per line: px the picture slides for wA
wPic:   ds 256                              ; the picture's two chains, copied out of its bank

SECTION "rivals", WRAM0[$C600]
wRivals:   ds R_SIZE * NUM_RIVALS
IF !DEF(DMG)
wRivHull:  ds 8                             ; each rival's hull: its 16 px tile in bank 1 (InitRivals)
wTheirHull: ds 1                            ; linked: the other player's (LinkApply)
ENDC
wSegZ:     ds 2 * NSEG                      ; the road ahead by chunk: depth at its start,
wSegPhi:   ds 2 * NSEG                      ; heading against the view there (steps, 8.8),
wSegC:     ds NSEG                          ; its curve
wSegCos:   ds NSEG                          ; ... and its chord's cosine against the view
wSegIdx:   ds 1
wSegSign:  ds 1
wNSeg:     ds 1
wSegGone:  ds 1
wOrder:    ds NUM_RIVALS                    ; the rivals' records, nearest behind us first
wRivCap:   ds 1
wShove:    ds 2
wRev:      ds 1                             ; the engine note's rev on the gas, above the speed's note
wKick:     ds 1                             ; ... frames of its kick left
wGasWas:   ds 1                             ; ... the gas was held last step
wSfxPtr:   ds 2
wSfxWait:  ds 1
wSfxPri:   ds 1
wSfxNew:   ds 1
wSfxNewPri: ds 1
wSfxMuted: ds 1
wRailCool: ds 1
wHealth:   ds 1
wDirt:     ds 1                             ; frames of dirt drag left
wIce:      ds 1                             ; the road is ice under the car (IceStep)
wIceShown: ds 1                             ; the road is drawn as ice (or is turning to it, or back)
wIceLeft:  ds 1                             ; ... palettes still to turn
wAir:      ds 1                             ; off a jump pad, in the air
wFloat:    ds 1                             ; ... the gap's pad: the fall is slow
wGapChunk: ds 1                             ; the chunk the gap in the road is in ($FF: none):
wPalF:     ds 1                             ; banks of the ground's palette flags (BuildPal)
wPalN:     ds 1
wGrassAt:  ds 1                             ; the wind in the grass (GrassStep): its next step,
wGrassPtr: ds 2                             ; ... where that is in the script,
wGrassWind: ds 1                            ; ... and the wind the script was picked for
wGaps:     ds 2                             ; ... of the track's two (FindGap), the one near the car
wZ:        ds 2                             ; ... how high (pixels, 8.8)
wVZ:       ds 2                             ; ... and rising how fast
wLateCount: ds 2                            ; frames the rivals were left as they were (a meter)
wOamUsed:  ds 1

SECTION "track tables", WRAM0, ALIGN[8]
wCurve3:   ds 64                            ; the track's tables, copied from its bank:
wPaceTab:  ds 64                            ; three times the bend level, the field's pace,
wThings:   ds 64                            ; what lies on the road, all by chunk
wWind:     ds 64                            ; the crosswind (1/16 px a frame, signed)

SECTION "palettes live", WRAMX, ALIGN[8]
wPalData:  ds 256                           ; the ground's palettes, as the interrupt loads them
wMapLo:    ds 256                           ; the course map, by step of the lap (64 units):
wMapHi:    ds 256                           ; its pixel's address in video memory,
wMapBit:   ds 256                           ; its bit there,
wMapX:     ds 256                           ; and where on the screen it is
wMapY:     ds 256
wScenery:  ds 64                            ; the scenery of each chunk (0..2: the track's three)

SECTION "car tables", WRAMX, ALIGN[8]
wTurnTab:  ds 64                            ; the car's turning by speed in quarters
wAccelTab: ds 64                            ; ... and its throttle
wStage:    ds 2                             ; the wheel's lock (8.8)
wStageAcc: ds 2
wMom:      ds 2                             ; where the car goes, against the road (steps, 8.8)
wFwd:      ds 2
wDKeys:    ds 1                             ; the keys as driven (none for a moment off the rail)
wNoControl: ds 1
wWall:     ds 1
wWallTick: ds 1
wRailEase: ds 1
wCharge:   ds 1
wBoost:    ds 1
wSlipIdx:  ds 1
wSlipU:    ds 1
wTop:      ds 1
wGrip:     ds 2
wArmour:   ds 1
wState:    ds 1                             ; STATE_*
wCount:    ds 1                             ; frames of countdown left
wLap:      ds 1
wPlace:    ds 1
wLastChunk: ds 1
wLapDebt:  ds 1
wSceneNow: ds 1                             ; the scenery the ground is, or is turning into
wScenePage: ds 1
wSceneBank: ds 1                            ; the bank of the scenery pages (Start)
wFadeLeft: ds 1                             ; frames of that turning left
wLanded:   ds 1                             ; the car came down this frame
wBoom:     ds 1                             ; frames since the car blew up (0: it has not)
wBoomPick: ds 2                             ; which noise each half of the wreck is, and its flips
wMapTurn:  ds 1                             ; whose turn on the course map, and which half of it
wMapBefore: ds 1
wMapAt:    ds 8                             ; the step each car's dot is at
wMapSprite: ds 2                            ; the player's mark: OAM y, x
wLaps:     ds 1
wBoosts:   ds 1                             ; boosts in hand
wBarrierHit: ds 1                           ; the chunk + 1 of the barrier last hit

SECTION "finish", WRAM0
wDepart:   ds 1                             ; past the flag: 1 the car is off up the road, 2 gone
wGone:     ds 3                             ; ... how far ahead of the camera: fraction, units
wGoneV:    ds 2                             ; ... and how fast (units a frame, 8.8)
wResTile:  ds 1                             ; the place's tiles copied to video memory so far
wTextT:    ds 1                             ; frames the place has been up (to 255)
IF DEF(DEMO)
wDemoPtr:  ds 2                             ; its next (keys, frames) pair
wDemoLeft: ds 1                             ; frames left of the pair being driven
wDemoKeys: ds 1
ENDC

SECTION "objects", WRAM0, ALIGN[8]
wObjs:     ds O_SIZE * OBJ_SLOTS

SECTION "oam shadow", WRAM0, ALIGN[8]
wOam:      ds 160

SECTION "variables", WRAM0[$CB00]
wS:        ds 3                             ; along the lap: fraction, units low, units high
wA:        ds 2                             ; across (8.8, units of 104/64)
wTheta:    ds 3                             ; heading against the road: steps, 8.16
wSpeed:    ds 2                             ; units a frame, 8.8
wTurn:     ds 2                             ; steps a frame, 8.8, signed
wSky:      ds 2                             ; skyline scroll, px 8.8
wU:        ds 2
wDs:       ds 2
wThetaIdx: ds 1
wThetaOld: ds 2
wBend:     ds 2
wCurve:    ds 1
wARender:  ds 2                             ; wA of the picture last drawn
IF DEF(DMG)
wDsAcc:    ds 2                             ; how far we went in this picture's frames so far
wDsUse:    ds 2                             ; ... in all of them (MoveRivals)
ENDC
wLinkTx:   ds LINK_N                        ; the packet going out (src/link.asm)
wLinkRx:   ds LINK_N                        ; ... and the one coming in
wRemote:   ds LINK_N - 1                    ; the newest good one in
wLinkGap:  ds 1                             ; frames between the last two good packets
wTheirLast: ds 2                            ; where the other player was at the last one
wRivLast:  ds 2                             ; ... and its rival
wTheirStamp: ds 1                           ; their count of frames driven, at the last one
wInMenu:   ds 1                             ; 1 in the menu (the web page reads it)
wMenuDirty: ds 1                            ; the web page set MODE: the menu shows it
wNoteTable:: ds 144
wStack:    ds 128
wStackTop:

SECTION "hram", HRAM
IF DEF(DEMO)
hDemoOn:   ds 1                             ; the demo's keys are driving (not in work RAM: the
ENDC                                        ; menu draws there)
hLinePtr:  ds 2                             ; the interrupt's place in the front buffer
hFrontHi:  ds 1                             ; page of the buffer on screen
hBackHi:   ds 1                             ; page of the one being drawn
hReady:    ds 1                             ; page of a finished buffer, 0 if none
hVBlank:   ds 1
hSkyX:     ds 1
hSkyNext:  ds 1
hKeys:     ds 1
hTrkBank:  ds 1
hMenuI:    ds 1
hMenuWas:  ds 1
hMenuDirty: ds 1
hRand:     ds 1
hShake:    ds 1
hRofs:     ds 1
hRchunk:   ds 1
hRstart:   ds 1
hShown:    ds 1
hU8:       ds 1
hPhase:    ds 1
hHeroTile: ds 1
hRailA:    ds 1
hRailD:    ds 1
hRailC:    ds 1
hRailAC:   ds 2
hRoadLo:   ds 1
hRoadHi:   ds 1
hSongBank: ds 1
hNewKeys:  ds 1
hFrame:    ds 1
hLoad:     ds 1
hLoadMax:  ds 1
hCell:     ds 1
hSub:      ds 1
hKeep:     ds 2
hNcur:     ds 1
hXcur:     ds 2
hYcur:     ds 2
hO:        ds 1
hQ1:       ds 2
hR1:       ds 1
hErr:      ds 1
hOut:      ds 1
hRMode:     ds 1
hTmp:      ds 1
hD1:       ds 1
hN:        ds 1
hDest:     ds 1
hNone:     ds 1
hPosFar:   ds 1
hEps:      ds 1
hTi:       ds 1
hLat:      ds 2
hDma:      ds 10
hRiv:      ds 1
hRo:       ds 1
hRk:       ds 1
hRc:       ds 1
hHeroPal:  ds 1                             ; the player's car's palette this picture (the rail's flash)
hRlen:     ds 1
hRt:       ds 1
hRa:       ds 1
hRpal:     ds 1
hRsign:    ds 1
hRidx:     ds 1
hRd:       ds 1
hRw:       ds 1
hRturn:    ds 1
hRflag:    ds 1
hRi:       ds 1
hOamLo:    ds 1
hSortAt:   ds 1
hEngineMode: ds 1
hRlate:    ds 1
hOk:       ds 1
hGapD:     ds 1                             ; the gap in the road: its first ground line (GapLines)
hRoadCol:  ds 2                             ; the road's colour, for the vertical blank to set
hRoadNew:  ds 1                             ; ... when this is set (IceStep)
hGapN:     ds 1                             ; ... and how many lines it is on (0: out of sight)
hSk:       ds 1
hSc:       ds 1
hPhi:      ds 2
hZ:        ds 2
IF DEF(DMG)
hLinePhase: ds 1                            ; which of the screen's interrupts comes next (StatISR)
hTicks:    ds 1                             ; vertical blanks since this picture was begun
hMid:      ds 1                             ; the frame between has: 0 nothing, 1 the sky's scroll, 2 the slide too
hSkyMid:   ds 1
hLoadPic:  ds 1                             ; the last picture's work, half lines (154: its two frames)
hMidG:     ds 1
hMidAcc:   ds 4                             ; the slide's step a line and its start (px 8.8); the interrupt's counts
hOamShown: ds 1
hSteps:    ds 1                             ; steps of the game still to make for it
hStepsN:   ds 1                             ; ... and how many it has in all
hIdle:     ds 1                             ; the main loop waits: the blank's song is its to play
hLinkDiv:  ds 1                             ; (master) DIV when the last byte finished
hBank:     ds 1                             ; the ROM bank in (BANK_A)
hBankHi:   ds 1
ENDC
hDriven:   ds 1                             ; frames driven, counted round (src/link.asm)
hRmove:    ds 1                             ; MoveRivals: the rival's RF_* flags
hLinkTry:  ds 1                             ; we called and wait for the answer
hLinkIdx:  ds 1                             ; the byte of the packet being exchanged
hLinkBusy: ds 1                             ; (master) a byte is on the wire
hLinkFresh: ds 1                            ; a good packet came in since LinkApply
hLinkStale: ds 1                            ; frames since one did

IF DEF(DMG)
SECTION "sky record ram", WRAMX[$D7FD]          ; (records end at a page's end)
wSkyRec:   ds 3
SECTION "pair buffers", WRAMX[$D800]
wPairA:    ds 256                           ; the second page of wLineA: the lines set in pairs
wPairB:    ds 256
SECTION "bar record", WRAMX[$DAFD]
wBarRec:   ds 3
wThetaRender: ds 2                          ; wTheta (8.8) of the picture last drawn
IF DEF(PROF)
wMidState: ds 7
ENDC
SECTION "mid slide", WRAMX, ALIGN[8]
wMidDx:    ds 32                            ; px the ground slides at the frame between, by four lines
ASSERT HIGH(wPairB) - HIGH(wLineB) == PAIR_PAGE && HIGH(wPairA) - HIGH(wLineA) == PAIR_PAGE
ENDC
SECTION "kept", WRAMX[$DFF0]
wTrack:    ds 1                             ; not cleared when a race is set up: the menu's
wCar:      ds 1                             ; five lines, in its order
wLevel:    ds 1                             ; rivals: NONE, ROOKIE, EASY, NORMAL, HARD, EXPERT
wMode:     ds 1                             ; MODE_*
wEngine:   ds 1                             ; 1 = no engine note
wColour:   ds 1                             ; 1 = colour (0: all grey)
wMenuRow:  ds 1
wLinked:   ds 1                             ; 0 no partner, LINK_MASTER, LINK_SLAVE (kept through
wGen:      ds 1                             ; the next race); our race, flipped on Start again;
wTheirGen: ds 1                             ; theirs as last heard ($FF: not yet)
wKeptEnd:
