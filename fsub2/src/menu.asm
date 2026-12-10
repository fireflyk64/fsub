; ---------------------------------------------------------------------------------------
; The menu: track, car, rivals, mode, engine note.  Up and Down pick a line, Left and Right
; change it, Start races.  Drawn on the sky's map ($9C00) with the screen's interrupts off.
IF DEF(DMG)
DEF MENU_ROWS   EQU 5                       ; (no COLOUR line)
ELSE
DEF MENU_ROWS   EQU 6
ENDC
DEF MENU_FONT   EQU 128                     ; the letters' first tile

NEWCHARMAP menu
DEF MENU_CHARS EQUS " ABCDEFGHIKLMNOPRSTUVWXY>-"
FOR I, 26
    CHARMAP STRSLICE("{MENU_CHARS}", I, I + 1), MENU_FONT + I
ENDR

SECTION "menu", ROMX, BANK[BANK_GFX]
MenuFont:
    INCBIN "{GEN}/menu_font.bin"
.end
MenuLabels:
    db "TRACK   ", "CAR     ", "RIVALS  ", "MODE    ", "ENGINE  ", "COLOUR  "
MenuCounts:
    db TRACKS, 4, LEVELS, 4, 2, 5
MenuValues:
    dw .tracks, .cars, .levels, .modes, .engine, .colour
.tracks
    db "NEO CITY ", "BLUE DEEP", "GOLD WIND", "OLD PORT ", "RING ROAD"
.cars
    db "ARROW    ", "HORNET   ", "BISON    ", "COMET    "
.levels
    db "NONE     ", "ROOKIE   ", "EASY     ", "NORMAL   ", "HARD     ", "EXPERT   "
.modes
    db "RACE     ", "PRACTICE ", "LINK     ", "LEARN    "
.engine
    db "ON       ", "OFF      "
.colour
    db "OFF      ", "MORNING  ", "AFTERNOON", "SUNSET   ", "EVENING  "
MenuTitle:
    db "FSUB II", 0
MenuStart:
    db "PRESS START", 0
MenuBuild:                                  ; which build this is: the next letter with every ROM
IF DEF(DEMO)
    db "DEMO  V", 0                         ; handed over (so a stale copy can be told)
ELSE
    db "BUILD V", 0                         ; handed over (so a stale copy can be told)
ENDC

Menu:
    di
    ld sp, wStackTop
    xor a                                   ; coming back here drops any link
    ldh [rSC], a
    ld [wLinked], a
    ld [wMenuDirty], a
    inc a
    ld [wInMenu], a                         ; (for the web page: src/link.asm)
    ldh a, [rLCDC]
    add a
    jr nc, .off
.waitV
    ldh a, [rLY]
    cp 145
    jr nz, .waitV
.off
    xor a
    ldh [rLCDC], a
    ldh [rIE], a
    ldh [rIF], a
    ldh [rAUDENA], a
    ld a, BANK_GFX
    BANK_A
IF DEF(DMG)
    ld a, DMG_BGP
    ldh [rBGP], a
ELSE
    xor a
    ldh [rVBK], a
ENDC
    ld de, MenuFont
    ld hl, $8800
    ld bc, MenuFont.end - MenuFont
    call Copy
    ld hl, $9C00                            ; blank map, the status bar's palette
    ld bc, 32 * 19
.clear
    ld a, " "
    ld [hl+], a
    dec bc
    ld a, b
    or c
    jr nz, .clear
IF !DEF(DMG)
    ld a, 1
    ldh [rVBK], a
    ld hl, $9C00
    ld bc, 32 * 19
.attr
    ld a, 7
    ld [hl+], a
    dec bc
    ld a, b
    or c
    jr nz, .attr
    xor a
    ldh [rVBK], a
    ld a, BCPSF_AUTOINC | 56
    ldh [rBCPS], a
    ld hl, .greys
    ld b, 8
.pal
    ld a, [hl+]
    ldh [rBCPD], a
    dec b
    jr nz, .pal
ENDC
    ld hl, $9C00 + 2 * 32 + 6
    ld de, MenuTitle
    call .print
    ld hl, $9C00 + 1 * 32 + 13
    ld de, MenuBuild
    call .print
    ld hl, $9C00 + 17 * 32 + 4
    ld de, MenuStart
    call .print
    xor a
    ld [wMenuRow], a
.drawAll
    ldh [hMenuI], a
    call .drawRow
    ldh a, [hMenuI]
    inc a
    cp MENU_ROWS
    jr nz, .drawAll
    xor a
    ldh [rSCX], a
    ld a, 8
    ldh [rSCY], a
    ld a, $FF
    ldh [hKeys], a
    ld a, LCDCF_ON | LCDCF_BGON | LCDCF_BG9C00
    ldh [rLCDC], a
.loop
    ldh a, [rLY]
    cp 144
    jr nz, .loop
    ld hl, wMenuDirty                       ; the web page set MODE (to LINK, pairing two
    ld a, [hl]                              ; players): show it
    or a
    jr z, .pageDone
    ld [hl], 0
    ld a, 3
    ldh [hMenuWas], a
    ld a, 1
    ldh [hMenuDirty], a
.pageDone
    ldh a, [hMenuDirty]                     ; (in VBlank: the line that changed, and the one left)
    or a
    jr z, .clean
    ld a, [wMenuRow]
    ldh [hMenuI], a
    call .drawRow
    ldh a, [hMenuWas]
    ldh [hMenuI], a
    call .drawRow
    xor a
    ldh [hMenuDirty], a
.clean
    ldh a, [rLY]
    cp 145
    jr nz, .clean
    call ReadKeys
    ld hl, hRand                            ; (how long the menu was up: something to shuffle by)
    inc [hl]
    ldh a, [hNewKeys]
    ld b, a
    and PADF_START | PADF_B                 ; Start or the gas: race (fsub's menu takes either,
    jp nz, Start                            ; and its web page says GAS)
    ld a, [wMenuRow]
    ldh [hMenuWas], a
    ld c, a
    bit PADB_DOWN, b
    jr z, .notDown
    inc a
    cp MENU_ROWS
    jr c, .rowSet
    xor a
    jr .rowSet
.notDown
    bit PADB_UP, b
    jr z, .notUp
    dec a
    bit 7, a
    jr z, .rowSet
    ld a, MENU_ROWS - 1
.rowSet
    ld [wMenuRow], a
    ld a, 1
    ldh [hMenuDirty], a
    jp .loop
.notUp
    ld a, b
    and PADF_LEFT | PADF_RIGHT
    jp z, .loop
    ld hl, MenuCounts                       ; the line's value, round and round
    ld a, c
    add l
    ld l, a
    jr nc, .noCarry
    inc h
.noCarry
    ld d, [hl]
    ld hl, wTrack
    ld a, c
    add l
    ld l, a
    ld a, [hl]
    bit PADB_RIGHT, b
    jr z, .left
    inc a
    cp d
    jr c, .valueSet
    xor a
    jr .valueSet
.left
    dec a
    bit 7, a
    jr z, .valueSet
    ld a, d
    dec a
.valueSet
    ld [hl], a
    ld a, 1
    ldh [hMenuDirty], a
    jp .loop
.greys
    dw 0, 10 | (10 << 5) | (10 << 10), 21 | (21 << 5) | (21 << 10), $7FFF

; de -> text ending in 0, hl -> where
.print
    ld a, [de]
    or a
    ret z
    ld [hl+], a
    inc de
    jr .print

; line hMenuI: its mark, label and value
.drawRow
    ldh a, [hMenuI]
    ld c, a
    ld l, a
    ld h, 0
    REPT 6
        add hl, hl
    ENDR                                    ; two map rows a line
    ld de, $9C00 + 4 * 32 + 1
    add hl, de
    ld a, [wMenuRow]
    cp c
    ld a, ">"
    jr z, .mark
    ld a, " "
.mark
    ld [hl+], a
    inc l
    ld a, c
    add a
    add a
    add a
    ld e, a
    ld d, 0
    push hl
    ld hl, MenuLabels
    add hl, de
    ld d, h
    ld e, l
    pop hl
    ld b, 8
    call .chars
    push hl
    ld hl, MenuValues
    ld a, c
    add a
    add l
    ld l, a
    jr nc, .noCarry2
    inc h
.noCarry2
    ld a, [hl+]
    ld d, [hl]
    ld e, a                                 ; de -> the line's names
    ld hl, wTrack
    ld a, c
    add l
    ld l, a
    ld a, [hl]
    ld l, a
    add a
    add a
    add a
    add l                                   ; x 9
    add e
    ld e, a
    jr nc, .noCarry3
    inc d
.noCarry3
    pop hl
    ld b, 9
.chars
    ld a, [de]
    ld [hl+], a
    inc de
    dec b
    jr nz, .chars
    ret
SETCHARMAP main
