; ---------------------------------------------------------------------------------------
; The race's rules and the status bar (the window's one row, map $9C00 row 0):
;   P n   L n/3   speedometer   energy (four cells, two halves each)
; A 3-second countdown on the grid, three laps, a place needed by the end of each lap but the
; last (7th, then 5th: F-Zero's rank-out), out of the race with no energy left, and past the
; flag the car coasts to a stop.
DEF STATE_RACE   EQU 0
DEF STATE_COUNT  EQU 1
DEF STATE_DONE   EQU 2
DEF STATE_OUT    EQU 3
DEF COUNT_FRAMES EQU 180
DEF BOOSTS_MAX   EQU 3
DEF LOW_HEALTH   EQU 16
DEF HUD          EQU $9C00
DEF HUD_PLACE    EQU HUD + 1
DEF HUD_LAP      EQU HUD + 3                ; "L n / 3", or "OUT"
DEF HUD_COUNT    EQU HUD + 7
DEF HUD_SPEED    EQU HUD + 9
DEF HUD_ENERGY   EQU HUD + 16

MACRO RGB
    dw (\1) | ((\2) << 5) | ((\3) << 10)
ENDM
SECTION "gauge colours", ROMX, BANK[BANK_TAB], ALIGN[4]
GaugeColours:                               ; the cells' dim and bright colour
    RGB 3, 14, 4
    RGB 6, 28, 8
    RGB 15, 11, 2
    RGB 31, 22, 4
    RGB 15, 3, 2
    RGB 31, 6, 4
SECTION "hud code", ROMX, BANK[BANK_TAB]
HudRow:
    db HUDT_P, HUDT_8, 0, HUDT_L, HUDT_1, HUDT_SLASH, HUDT_3, 0
    db HUDT_BARL, HUDT_BAR0, HUDT_BAR0, HUDT_BAR0, HUDT_BAR0, HUDT_BARR, 0, 0
    db HUDT_FULL, HUDT_FULL, HUDT_FULL, HUDT_FULL
.end

; The screen is off: the row as a race starts, and the race's state.
InitRace:
    ld de, HudRow
    ld hl, HUD
    ld bc, HudRow.end - HudRow
    call Copy
IF !DEF(DMG)
    ld a, 1                                 ; the energy cells have a palette of their own
    ldh [rVBK], a
    ld hl, HUD_ENERGY
    ld a, 6
    ld [hl+], a
    ld [hl+], a
    ld [hl+], a
    ld [hl], a
    xor a
    ldh [rVBK], a
ENDC
    ld a, STATE_COUNT
    ld [wState], a
    ld a, COUNT_FRAMES
    ld [wCount], a
    ld a, [wLevel]                          ; three laps; five against HARD and EXPERT
    cp 4
    ld a, 3
    jr c, .laps
    ld a, 5
.laps
    ld [wLaps], a
    ld a, 1
    ld [wLap], a
    ld [wBoosts], a
    ld a, NUM_RIVALS + 1
    ld [wPlace], a
    ret

; At the top of a frame, while the screen is between pictures: one part of the row a frame.
UpdateHud:
    ldh a, [hFrame]
    rra
    and 3
    jr z, .place
    dec a
    jp z, .lap
    dec a
    jp z, .speed
    ; --- energy: 0..8 halves
    ld a, [wHealth]
    add 7
    rrca
    rrca
    rrca
    and 15
    ld c, a
IF DEF(DMG)
    jr .cells
ENDC
    ld a, [wColour]                         ; (COLOUR OFF: the cells stay grey)
    or a
    ld a, c
    jr z, .cells
    ld hl, GaugeColours                     ; green, amber under five halves, red under three
    cp 5
    jr nc, .colour
    ld l, LOW(GaugeColours + 4)
    cp 3
    jr nc, .colour
    ld l, LOW(GaugeColours + 8)
.colour
    ld a, BCPSF_AUTOINC | (6 * 8 + 4)
    ldh [rBCPS], a
    REPT 4
        ld a, [hl+]
        ldh [rBCPD], a
    ENDR
.cells
    ld hl, HUD_ENERGY
    ld b, 4
.cell
    ld a, c
    cp 2
    jr c, .part
    ld a, 2
.part
    ld e, a
    ld a, HUDT_EMPTY
    sub e
    ld [hl+], a
    ld a, c
    sub e
    ld c, a
    dec b
    jr nz, .cell
    ret
.place
    ld a, [wMode]                           ; link mode, nobody linked yet: "2P", waiting
    cp MODE_LINK
    jr nz, .placeNumber
    ld a, [wLinked]
    or a
    jr nz, .placeNumber
    ld a, HUDT_1 + 1
    ld [HUD], a
    ld a, HUDT_P
    ld [HUD_PLACE], a
    jr .countdown
.placeNumber
    ld a, [wPlace]
    add HUDT_1 - 1
    ld [HUD_PLACE], a
.countdown
    ld a, [wState]                          ; the countdown's digit, while it runs
    dec a
    ld a, 0
    jr nz, .counted
    ld a, [wCount]
    ld b, HUDT_1 + 2
    cp 120
    jr nc, .digit
    dec b
    cp 60
    jr nc, .digit
    dec b
.digit
    ld a, b
.counted
    ld [HUD_COUNT], a
    ld a, [wBoosts]                         ; boosts in hand
    or a
    jr z, .noBoosts
    add HUDT_1 - 1
.noBoosts
    ld [HUD + 15], a
    ret
.lap
    ld hl, HUD_LAP
    ld a, [wState]
    cp STATE_OUT
    jr z, .out
    ld a, HUDT_L
    ld [hl+], a
    ld a, [wLap]
    add HUDT_1 - 1
    ld [hl+], a
    ld a, HUDT_SLASH
    ld [hl+], a
    ld a, [wLaps]
    add HUDT_1 - 1
    ld [hl], a
    ret
.out
    ld a, HUDT_O
    ld [hl+], a
    ld a, HUDT_U
    ld [hl+], a
    ld a, HUDT_T
    ld [hl+], a
    ld [hl], 0
    ret
.speed                                      ; 0..16: four tiles of four steps
    call SpeedQ
    srl a
    cp 17
    jr c, .level
    ld a, 16
.level
    ld c, a
    ld hl, HUD_SPEED
    ld b, 4
.bar
    ld a, c
    cp 4
    jr c, .fill
    ld a, 4
.fill
    ld e, a
    add HUDT_BAR0
    ld [hl+], a
    ld a, c
    sub e
    ld c, a
    dec b
    jr nz, .bar
    ret

; The course map: one car a frame, the player then the rivals in turn, so each car's dot is
; new every 16 frames.  On a car's first frame its dot is drawn where it is now; on its second
; the dot it had before goes back to being course.  The player's is a sprite (PlaceObjects);
; a rival's is one pixel of the map's tiles, written here, while the screen is between pictures.
DEF MAP_MARK_TILE EQU 66
UpdateMap:
    ld hl, wMapTurn
    ld a, [hl]
    inc a
    and 15
    ld [hl], a
    rra
    ld c, a                                 ; c = the car (0 the player)
    jp c, .putBack
    or a
    jr nz, .rival
    ld a, [wS + 1]                          ; the player: step = s / 64
    ld l, a
    ld a, [wS + 2]
    ld h, a
    add hl, hl
    add hl, hl
    ld l, h
    ld h, HIGH(wMapY)
    ld a, [hl]
    add 16 - 1
    ld [wMapSprite], a
    ld h, HIGH(wMapX)
    ld a, [hl]
    add 8 - 1
    ld [wMapSprite + 1], a
    ret
.rival
    ld a, c                                 ; its record
    dec a
    swap a
    ld b, a
    add R_FLAG
    ld l, a
    ld h, HIGH(wRivals)
    bit 6, [hl]
    jr z, .onMap
    ld b, 0                                 ; off the road (RF_PARKED): its dot goes, if it
    ld hl, wMapAt                           ; had one, and nothing comes back next frame
    add hl, bc
    ld a, [hl]
    ld [wMapBefore], a
    ld [hl], $FF
    ret
.onMap
    ld a, b                                 ; where it is on the lap
    add R_LO
    ld l, a
    ld a, [wS + 1]
    add [hl]
    ld e, a
    inc l
    ld a, [wS + 2]
    adc [hl]
    ld d, a
    ld h, d
    ld l, e
    add hl, hl
    add hl, hl
    ld e, h                                 ; e = its step
    ld hl, wMapAt
    ld b, 0
    add hl, bc
    ld a, [hl]
    ld [wMapBefore], a
    ld [hl], e
    ld l, e
    ld h, HIGH(wMapBit)
    ld b, [hl]
    ld h, HIGH(wMapHi)
    ld d, [hl]
    ld h, HIGH(wMapLo)
    ld e, [hl]
    ld a, b                                 ; colour 2: the low plane's bit off, the high one's on
    cpl
    ld h, d
    ld l, e
    and [hl]
    ld [hl+], a
    ld a, b
    or [hl]
    ld [hl], a
    ret
.putBack
    or a
    ret z
    ld hl, wMapAt
    ld b, 0
    add hl, bc
    ld a, [wMapBefore]
    cp [hl]
    ret z                                   ; (it has not moved a pixel)
    ld l, a
    ld h, HIGH(wMapBit)
    ld b, [hl]
    ld h, HIGH(wMapHi)
    ld d, [hl]
    ld h, HIGH(wMapLo)
    ld e, [hl]
    ld h, d
    ld l, e
    ld a, b                                 ; course again: colour 1
    or [hl]
    ld [hl+], a
    ld a, b
    cpl
    and [hl]
    ld [hl], a
    ret

; Past the flag (fsub's finish): the car speeds off up the road, quicker and quicker, as the
; camera it leaves behind rolls to a stop and the field cruises past (FinishSprites draws it as
; a rival is drawn); once the camera has stopped, the place drops into the sky, big.
DEF GONE_MIN   EQU $0600                    ; the car's pace off the line at least (units a frame)
DEF GONE_TOP   EQU $0C00                    ; ... and at most
DEF GONE_ACCEL EQU $0010                    ; ... a frame
DEF GONE_FAR   EQU 6                        ; chunks ahead: out of sight
DEF RESULT_TILES EQU 12                     ; the place: three glyphs of four tiles
FinishStep:
    ld a, [wDepart]
    or a
    ret z
    ld a, [wResTile]                        ; the place, its tiles all there and the camera
    cp RESULT_TILES                         ; stopped: the drop's clock
    jr c, .noText
    ld hl, wSpeed
    ld a, [hl+]
    or [hl]
    jr nz, .noText
    ld hl, wTextT
    inc [hl]
    jr nz, .noText
    dec [hl]
.noText
    ld a, [wDepart]
    dec a
    ret nz
    ld hl, wGoneV
    ld a, [hl+]
    ld h, [hl]
    ld l, a
    ld a, h
    cp HIGH(GONE_TOP)
    jr nc, .top
    ld de, GONE_ACCEL
    add hl, de
    ld a, l
    ld [wGoneV], a
    ld a, h
    ld [wGoneV + 1], a
.top
    ld a, [wDs]                             ; on from the camera: its pace less the camera's
    ld e, a
    ld a, [wDs + 1]
    ld d, a
    ld a, l
    sub e
    ld l, a
    ld a, h
    sbc d
    ld h, a
    jr nc, .away
    ld hl, 0
.away
    ld a, [wGone]
    add l
    ld [wGone], a
    ld a, [wGone + 1]
    adc h
    ld [wGone + 1], a
    ld a, [wGone + 2]
    adc 0
    ld [wGone + 2], a
    cp GONE_FAR
    ret c
    ld a, 2
    ld [wDepart], a
    ret

; At the top of a frame, while the screen is between pictures: past the flag, one tile of the
; place a frame into the wreck's sprite tiles (a wreck is never past the flag).
ResultTiles:
    ld a, [wDepart]
    or a
    ret z
    ld a, [wResTile]
    cp RESULT_TILES
    ret nc
    ld c, a
    inc a
    ld [wResTile], a
    ld a, [wPlace]                          ; its glyphs: ResultGlyphs + (place - 1) x 192
    dec a
    ld l, a
    ld h, 0
    add hl, hl
    ld d, h
    ld e, l
    add hl, hl
    add hl, de
    REPT 5
        add hl, hl
    ENDR
    ld a, c
    swap a
    ld e, a
    ld d, 0
    add hl, de
    ld de, ResultGlyphs
    add hl, de
    ld a, c
    swap a
    add LOW($8000 + BOOM_TILE * 16)
    ld e, a
    ld d, HIGH($8000 + BOOM_TILE * 16)
IF !DEF(DMG)
    ldh a, [rVBK]                           ; (sprites' tiles are bank 0's)
    push af
    xor a
    ldh [rVBK], a
ENDC
    ld b, 16
.copy
    ld a, [hl+]
    ld [de], a
    inc e
    dec b
    jr nz, .copy
IF !DEF(DMG)
    pop af
    ldh [rVBK], a
ENDC
    ret
ResultGlyphs:
    INCBIN "{GEN}/result.bin"

; Once a frame, after the driving.
RaceRules:
    call FinishStep
    ld a, [wState]
    cp STATE_COUNT
    jr nz, .started
    ld hl, wCount
    dec [hl]
    ld a, [hl]
    jr z, .go
    cp 120                                  ; a pip a second
    jr z, .pip
    cp 60
    ret nz
.pip
    ld a, SFX_HIT
    jp Sfx
.go
    xor a
    ld [wState], a
    ld a, SFX_BOOST
    jp Sfx
.started
    ; --- the place: one more than the rivals ahead (until the race is over)
    or a
    jr nz, .placed
    ldh a, [hGameFrame]
    and 3
    jr nz, .placed
    ld hl, wRivals + R_LO
    ld de, R_SIZE - 1
    ld bc, (NUM_RIVALS << 8) | 1
.rival
    push hl
    ld a, l
    add R_LAPS - R_LO
    ld l, a
    ld a, [hl]
    pop hl
    or a
    jr z, .sameLap
    inc hl
    bit 7, a                                ; a lap or more up on us, or down
    jr nz, .notAhead
    inc c
    jr .notAhead
.sameLap
    ld a, [hl+]
    or [hl]
    jr z, .notAhead
    bit 7, [hl]
    jr nz, .notAhead
    inc c
.notAhead
    add hl, de
    dec b
    jr nz, .rival
    ld a, c
    ld [wPlace], a
.placed
    ; --- no energy left: out
    ld a, [wState]
    or a
    jr nz, .line
    ld a, [wHealth]
    or a
    jr nz, .line
    ld a, SFX_BOOM
    call Sfx
    ld a, 1                                 ; the car goes up
    ld [wBoom], a
    xor a
    ld [wSpeed], a
    ld [wSpeed + 1], a
    jr .outNow
.line
    ; --- low on energy: an alarm ticks, twice a second
    ld a, [wState]
    or a
    jr nz, .noAlarm
    ld a, [wHealth]
    cp LOW_HEALTH
    jr nc, .noAlarm
    ldh a, [hGameFrame]
    and 31
    jr nz, .noAlarm
    ld a, SFX_ALARM
    call Sfx
.noAlarm
    ; --- the line: the lap's chunk going from the last quarter of the lap to the first
    ld a, [wS + 2]
    ld b, a
    ld hl, wLastChunk
    ld c, [hl]
    ld [hl], b
    ld a, c
    cp 48
    jr c, .notOver
    ld a, b
    cp 16
    ret nc
    ld hl, wLapDebt                         ; (over it again after rolling back across it)
    ld a, [hl]
    or a
    jr z, .lapDone
    dec [hl]
    ret
.notOver
    cp 16
    ret nc
    ld a, b
    cp 48
    ret c
    ld hl, wLapDebt                         ; back across it
    inc [hl]
    ret
.lapDone
    ld a, [wState]
    or a
    ret nz
    ld a, [wLaps]
    ld c, a
    ld hl, wLap
    ld a, [hl]
    cp c
    jr z, .finished
    inc [hl]
    ld hl, wBoosts                          ; a boost for every lap done
    ld a, [hl]
    cp BOOSTS_MAX
    jr nc, .boosted
    inc [hl]
.boosted
    ld a, [wLap]
    dec a
    ld c, a                                 ; the lap just done: the place it needed (in a
    ld a, [wMode]                           ; race against rivals: not PRACTICE, LINK or LEARN)
    or a
    ret nz
    ld a, [wLevel]
    or a
    ret z
    ld b, 0
    ld hl, RankNeeded - 1
    ld a, [wLaps]
    cp 5
    jr c, .table
    ld hl, RankNeeded5 - 1
.table
    add hl, bc
    ld a, [wPlace]
    dec a
    cp [hl]
    ret c
.outNow
    ld a, STATE_OUT
    ld [wState], a
    ret
.finished
    ld a, STATE_DONE
    ld [wState], a
    ld a, 1                                 ; the car speeds off up the road (FinishStep)
    ld [wDepart], a
    ld a, [wSpeed]
    ld [wGoneV], a
    ld a, [wSpeed + 1]
    cp HIGH(GONE_MIN)
    jr nc, .fast
    ld a, HIGH(GONE_MIN)
.fast
    ld [wGoneV + 1], a
    ld a, SFX_BOOST
    jp Sfx
RankNeeded:
    db 7, 5
RankNeeded5:
    db 7, 6, 5, 4
