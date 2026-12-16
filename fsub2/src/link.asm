; ---------------------------------------------------------------------------------------
; Link cable: two players, each Game Boy with its own car and one rival, four on the road.
;
; This is fsub's two-player code (fsub1/fzero.asm, "Link cable") and its packet, byte for
; byte, so that fsub's web page plays it between two browsers unchanged (web/link.js).
; Both pick LINK on the menu's MODE line; one presses Start in the race and calls ($AA); the
; other, waiting with $55 loaded, answers; both start again from the grid, side by side.
; From then on the caller clocks 9-byte packets, a byte at a time, each swapped for the other
; console's byte.  Each console runs its own race and shows the other's two cars where the
; newest packet put them.  The console that called chooses the track and the rivals.
; The port is polled (LinkPump, between the frame's parts and while waiting for VBlank),
; never interrupt driven, so the line interrupt is never held up.
;
; A packet, the same layout both ways:
;   0  %1ttt_ttgw  sync (the only byte with bit 7 set): t = track (bits 2-4), g = which race
;                  (it flips when that player starts the race again), w = the car's bit 0
;   1  position bits 0-6        2  bits 7-13      3  bits 14-15, then x bit 7, f2, state (2
;                                                    bits), the car's bit 1
;   4  x bits 0-6
;   5  rival distance bits 0-6  6  bits 7-13      7  its lane, the level (3 bits; 0: no rival), f0-1
;   8  sum of 1..7, 7 bits
; "position" is laps done * 16384 + wS (units, 16 bits), x is wA's whole part (signed), the
; rival's distance is ahead of the sender's car (14 bits signed) and its lane is the one it
; makes for: 0..3 for -33, -11, 11, 33.  f is the sender's count of frames driven (3 bits),
; so that the other side knows how far the cars went in how many frames, network or not.
; The car (wCar) is sent by the Color only, which draws the other player and their rival in
; its hull; the original Game Boy sends 0 there (the ARROW) and reads nothing of it.
; (fsub's packet has 0 in those bits; the rest is fsub's own.)

SECTION "link frame", ROMX, BANK[BANK_TAB]  ; (called with that bank in: the main loop's between
                                            ; RaceRules and MoveRivals, and Start's)

; Once a frame, in a race.  In link mode with no partner yet: listen, or call when Start is
; pressed.  Linked: start again from the grid as a two-player race.
LinkIdle:
    ld a, [wMode]
    cp MODE_LINK
    ret nz
    ld a, [wLinked]
    or a
    ret nz
    ldh a, [rSC]
    rla
    jr c, .armed
    ldh a, [rSB]                            ; a byte went by (or nothing has been set up yet)
    ld b, a
    ldh a, [hLinkTry]
    or a
    jr z, .wasListening
    xor a
    ldh [hLinkTry], a
    ld a, b                                 ; we called: did a waiting console answer?
    cp LINK_ANSWER
    jr nz, .listen
    ld a, LINK_MASTER
    jr .linked
.wasListening
    ld a, b                                 ; we were listening: was that a call?
    cp LINK_CALL
    jr nz, .listen
    ld a, LINK_SLAVE
.linked
    ld [wLinked], a
    xor a
    ld [wGen], a
IF !DEF(DMG)
    ld [wTheirHull], a                      ; (the ARROW until their first packet says)
ENDC
    dec a
    ld [wTheirGen], a                       ; (not heard yet)
    jp Start
.listen
    ld a, LINK_ANSWER
    ldh [rSB], a
    ld a, $80
    ldh [rSC], a
    ret
.armed
    ldh a, [hLinkTry]
    or a
    ret nz
    ldh a, [hKeys]
    and PADF_SELECT
    ret nz
    ldh a, [hNewKeys]
    and PADF_START
    ret z
    ld a, LINK_CALL                         ; Start: call the other console, on our clock
    ldh [rSB], a
    ld a, $81
    ldh [rSC], a
    ld a, 1
    ldh [hLinkTry], a
    ret

; Start, linked (a new race, or the first): the exchange from the top of a packet.
LinkResume:
    ld a, [wLinked]
    or a
    ret z
    xor a
    ldh [hLinkIdx], a
    ldh [hLinkBusy], a
    ldh [hLinkFresh], a
    ldh [hLinkStale], a
    call BuildPacket
    ld a, [wLinkTx]
    ldh [rSB], a
IF DEF(DMG)
    ldh a, [rDIV]                           ; (the timer is the screen's here: the gap between
    ldh [hLinkDiv], a                       ; bytes is measured by DIV, 16384 Hz)
ELSE
    xor a                                   ; timer: 8192 Hz (double speed), reloading from 0,
    ldh [rTMA], a                           ; its interrupt not enabled
    ld a, LINK_TIMA
    ldh [rTIMA], a
    ld a, TACF_START | TACF_4KHZ
    ldh [rTAC], a
ENDC
    ld a, [wLinked]
    cp LINK_SLAVE
    ret nz
    ld a, $80                               ; the slave waits for the master's clock
    ldh [rSC], a
    ret

SECTION "link pump", ROM0                   ; (from anywhere, any bank in)

; Look at the serial port and move the packet exchange along a byte if it is time.
; Keeps bc, de, hl.
LinkPump:
    ld a, [wLinked]
    or a
    ret z
    dec a
    jr nz, .slave
    ldh a, [hLinkBusy]                      ; master
    or a
    jr nz, .onWire
IF DEF(DMG)
    push hl                                 ; the gap: 16 ticks of DIV (1 ms) since the last
    ld hl, hLinkDiv                         ; byte finished
    ldh a, [rDIV]
    sub [hl]
    pop hl
    cp LINK_DIV_GAP
    ret c
ELSE
    ldh a, [rTIMA]                          ; the timer (no interrupt, just read) measures the
    cp LINK_TIMA                            ; gap: set to LINK_TIMA when a byte finishes, it
    ret nc                                  ; has wrapped round to a small number once it is over
ENDC
    ld a, $81
    ldh [rSC], a                            ; clock the next byte out
    ld a, 1
    ldh [hLinkBusy], a
    ret
.onWire
    ldh a, [rSC]
    rla
    ret c                                   ; still going
    xor a
    ldh [hLinkBusy], a
    push hl
    push de
    push bc
    call LinkReceive
    pop bc
    pop de
    pop hl
IF DEF(DMG)
    ldh a, [rDIV]
    ldh [hLinkDiv], a
ELSE
    ld a, LINK_TIMA
    ldh [rTIMA], a
ENDC
    ret
.slave
    ldh a, [rSC]
    rla
    ret c                                   ; nothing has come yet
    push hl
    push de
    push bc
    call LinkReceive
    ld a, $80
    ldh [rSC], a                            ; ready for the next
    pop bc
    pop de
    pop hl
    ret

; A byte has arrived: file it, and load the next one to send.
LinkReceive:
    ldh a, [rSB]
    ld b, a
    ldh a, [hLinkIdx]
    ld e, a
    bit 7, b
    jr z, .file
    ld a, [wLinked]                         ; a sync byte: the slave lines its packet up on
    cp LINK_SLAVE                           ; the master's
    jr nz, .file
    ld e, 0
.file
    ld d, 0
    ld hl, wLinkRx
    add hl, de
    ld [hl], b
    inc e
    ld a, e
    cp LINK_N
    jr c, .next
    call PacketDone
    ld e, 0
.next
    ld a, e
    ldh [hLinkIdx], a
    ld d, 0
    ld hl, wLinkTx
    add hl, de
    ld a, [hl]
    ldh [rSB], a
    ret

; A whole packet is in: if it adds up, keep it for LinkApply.  Then make our next one.
PacketDone:
    ld hl, wLinkRx
    bit 7, [hl]
    jr z, BuildPacket
    inc hl
    ld b, 7
    xor a
.sum
    add [hl]
    inc hl
    dec b
    jr nz, .sum
    and $7F
    cp [hl]
    jr nz, BuildPacket
    ld hl, wLinkRx
    ld de, wRemote
    ld b, LINK_N - 1
.keep
    ld a, [hl+]
    ld [de], a
    inc de
    dec b
    jr nz, .keep
    ld a, 1
    ldh [hLinkFresh], a
    ; fall through

; Our side of the next packet, from where things are right now.
BuildPacket:
    ld hl, wLinkTx
    ld a, [wTrack]
    add a
    add a
    ld c, a
    ld a, [wGen]
    and 1
    add a
    or c
    or $80
IF !DEF(DMG)
    ld c, a                                 ; (the car's bit 0)
    ld a, [wCar]
    and 1
    or c
ENDC
    ld [hl+], a
    call Position                           ; de = where we are
    ld a, d
    rlca
    rlca
    and 3
    ld b, a                                 ; bits 14-15
    call .put14
    ld a, [wA + 1]
    ld e, a
    rlca
    rlca
    rlca
    and %00000100
    or b
    ld b, a
    ld a, [wState]
    swap a
    and %00110000
    or b
    ld b, a
    ldh a, [hDriven]                        ; (the frame count's bit 2: bit 3)
    and 4
    add a
    or b
IF !DEF(DMG)
    ld b, a                                 ; (the car's bit 1: bit 6)
    ld a, [wCar]
    and 2
    swap a
    add a
    or b
ENDC
    ld [hl+], a
    ld a, e
    and $7F
    ld [hl+], a
    ld a, [wRivals + R_LO]                  ; our rival (record 0): within half a lap of us,
    ld e, a                                 ; so 14 bits; a lap up or down is left out (it
    ld a, [wRivals + R_HI]                  ; shows where it is on the road)
    ld d, a
    call .put14
    ld a, [wRivals + R_AIM]                 ; the lane it makes for
    add 33
    ld b, 0
    cp 11
    jr c, .lane
    inc b
    cp 33
    jr c, .lane
    inc b
    cp 55
    jr c, .lane
    inc b
.lane
    ld a, [wRivals + R_FLAG]                ; and our level (0: no rival)
    and RF_PARKED
    ld a, 0
    jr nz, .level
    ld a, [wLevel]
.level
    add a
    add a
    or b
    ld b, a
    ldh a, [hDriven]                        ; (the frame count's bits 0-1: bits 5-6)
    and 3
    swap a
    add a
    or b
    ld [hl+], a
    ld de, wLinkTx + 1
    ld b, 7
    xor a
.sum
    ld c, a
    ld a, [de]
    add c
    inc de
    dec b
    jr nz, .sum
    and $7F
    ld [hl], a
    ret
.put14                                      ; de -> two 7-bit bytes at hl.  Leaves d shifted
    ld a, e                                 ; left by one
    and $7F
    ld [hl+], a
    sla e
    rl d
    ld a, d
    and $7F
    ld [hl+], a
    ret

; de = where our car is: laps done * 16384 + wS.  Keeps bc, hl.
Position:
    ld a, [wLapDebt]                        ; (laps done: wLap - 1, less any line rolled back over)
    cpl
    ld e, a
    ld a, [wLap]
    add e                                   ; wLap - debt - 1
    rrca
    rrca
    and %11000000
    ld d, a
    ld a, [wS + 2]
    and 63
    or d
    ld d, a
    ld a, [wS + 1]
    ld e, a
    ret

SECTION "link apply", ROMX, BANK[BANK_TAB]

; Once a frame: use the newest packet to place the other console's cars.  The other player
; is record 2, its rival record 1 (src/rivals.asm, LinkGrid).  Each is placed where its
; packet says and moves on at the pace it went at since the packet before, until the next
; (MoveRivals), so it glides rather than standing still between packets and jumping.
LinkApply:
    ld a, [wLinked]
    or a
    ret z
    ldh a, [hLinkFresh]
    or a
    jr nz, .fresh
    ldh a, [hLinkStale]                     ; nothing new: has the cable gone?
    inc a
    ldh [hLinkStale], a
    cp LINK_TIMEOUT
    ret c
    xor a                                   ; alone again, from the grid
    ld [wLinked], a
    ldh [rSC], a
    jp Start
.fresh
    xor a
    ldh [hLinkFresh], a
    ldh [hLinkStale], a
    ld a, [wRemote]                         ; they started their race again?  so do we.  (On
    rra                                     ; their race changing, not on its differing from
    and 1                                   ; ours: packets from before they knew of our new
    ld b, a                                 ; race would send us back to the old one)
    ld hl, wTheirGen
    ld a, [hl]
    ld [hl], b
    cp b
    jr z, .sameRace
    inc a                                   ; ($FF: the first we hear of them)
    jp nz, Start
.sameRace
    ld a, [wLinked]                         ; the console that called chose the track and the
    cp LINK_SLAVE                           ; rivals: the other follows
    jr nz, .place
    ld a, [wRemote]
    rrca
    rrca
    and 7
    ld b, a
    ld a, [wTrack]
    cp b
    jr z, .sameTrack
    ld a, b
    ld [wTrack], a
    jp Start
.sameTrack
    ld a, [wRemote + 7]
    rrca
    rrca
    and 7
    cp LEVELS
    jr nc, .place
    ld b, a
    ld a, [wLevel]
    cp b
    jr z, .place
    ld a, b
    ld [wLevel], a
    jp Start
.place
IF !DEF(DMG)
    ld a, [wRemote + 3]                     ; their car: its hull for them and their rival
    rrca                                    ; (the 16 px tile, 4 x the car)
    rrca
    rrca
    and 8
    ld b, a
    ld a, [wRemote]
    rlca
    rlca
    and 4
    or b
    ld [wTheirHull], a
    ld [wRivHull + 1], a
    ld [wRivHull + 2], a
ENDC
    ld a, [wRemote + 7]                     ; frames they drove since the packet before
    rlca
    rlca
    rlca
    and 3
    ld b, a
    ld a, [wRemote + 3]
    and %00001000
    rrca
    or b
    ld hl, wTheirStamp
    ld b, [hl]
    ld [hl], a
    sub b
    and 7
    jr nz, .gap
    ld a, 8
.gap
    ld [wLinkGap], a
    ld hl, wRemote + 1                      ; where they are
    call .get14
    ld a, [hl]                              ; (bits 14-15)
    rrca
    rrca
    and %11000000
    or d
    ld d, a
    push de                                 ; (their car)
    ld hl, wTheirLast                       ; how fast, since the last packet
    call .pace
    ld [wRivals + 2 * R_SIZE + R_PACE], a
    pop de
    push de
    call Position                           ; how far it is ahead of us
    pop bc
    ld a, c
    sub e
    ld e, a
    ld a, b
    sbc d
    ld d, a
    push bc                                 ; (their car, for their rival's pace)
    push de                                 ; (how far ahead it is, for their rival's place)
    ld hl, wRemote + 3                      ; the other player, record 2: across the road
    ld a, [hl+]
    ld b, a
    ld a, [hl]
    bit 2, b
    jr z, .xPositive
    or $80
.xPositive
    ld [wRivals + 2 * R_SIZE + R_A], a
    ld [wRivals + 2 * R_SIZE + R_AIM], a
    ld a, b
    and %00110000
    cp STATE_OUT << 4
    ld c, 2 * R_SIZE
    jr nz, .theyRace
    call .hide                              ; (out of the race: off the road)
    jr .theirRival
.theyRace
    call .glide
.theirRival
    ld a, [wRemote + 7]                     ; their rival, record 1 (none at level 0)
    and %00011100
    jr nz, .rival
    pop de
    pop de
    ld c, R_SIZE
    jp .hide
.rival
    ld hl, wRemote + 5
    call .get14
    bit 5, d                                ; 14 bits signed: ahead of their car
    jr z, .rivalAhead
    ld a, d
    or %11000000
    ld d, a
.rivalAhead
    pop hl                                  ; + how far their car is ahead of us
    push de
    add hl, de
    ld d, h
    ld e, l
    ld c, R_SIZE
    call .glide
    pop de                                  ; where it is: their car + how far ahead of it
    pop hl
    add hl, de
    ld d, h
    ld e, l
    ld hl, wRivLast
    call .pace
    ld [wRivals + R_SIZE + R_PACE], a
    ld a, [wRemote + 7]                     ; the lane it makes for: 22 * n - 33
    and 3
    ld b, a
    add a
    add a
    add b
    add a
    add b
    add a
    sub 33
    ld [wRivals + R_SIZE + R_AIM], a
    ret

; de = where a car is now, hl -> where it was at the packet before (kept: de) -> a = its pace
; since, 1/16 unit a frame, 0..255 (MoveRivals' units).  Destroys bc, de, hl.
.pace
    ld a, e
    sub [hl]
    ld c, a
    ld [hl], e
    inc hl
    ld a, d
    sbc [hl]
    ld [hl], d
    jr nz, .paceOff                         ; (back, or further than a pace could be)
    ld e, c
    ld a, [wLinkGap]
    dec a
    jr nz, .paceDivide
    ld a, e                                 ; a frame: units x 16
    cp 16
    jr nc, .paceMax
    swap a
    ret
.paceDivide
    cp 7                                    ; 2..8 frames: x 256 / frames, / 16
    jr c, .paceFrames
    ld a, 7
.paceFrames
    add LOW(.recip - 1)
    ld l, a
    adc HIGH(.recip - 1)
    sub l
    ld h, a
    ld a, [hl]
    call MulU8
    ld a, h
    cp 16
    jr nc, .paceMax
    swap a
    ld h, a
    ld a, l
    swap a
    and 15
    or h
    ret
.paceOff
    rla
    ld a, 0
    ret c
.paceMax
    ld a, 255
    ret
.recip
    db 128, 85, 64, 51, 43, 37, 32          ; 256 / 2 .. 256 / 8

.get14                                      ; two 7-bit bytes at hl -> de; hl moves past them
    ld a, [hl+]
    ld e, a
    ld a, [hl+]
    srl a
    ld d, a
    ret nc
    set 7, e
    ret

; de = units ahead of us (signed), as the packet has it -> record c: a quarter of the way
; there from where it is shown (it went on at its pace since the last), so that a packet a
; little later or earlier than the one before is no jolt; all the way if it is far out or
; was off the road.
.glide
    ld h, HIGH(wRivals)
    ld a, c
    add R_FLAG
    ld l, a
    bit 6, [hl]
    jr nz, .put
    push de
    ld a, c
    add R_LAPS
    ld l, a
    ld a, [hl]
    REPT 6
        add a
    ENDR
    ld b, a                                 ; laps x 64
    ld l, c
    inc l
    ld e, [hl]
    inc l
    ld a, [hl]
    add b
    ld d, a                                 ; de = where it is shown
    pop hl
    push de
    ld a, l
    sub e
    ld l, a
    ld a, h
    sbc d
    ld h, a                                 ; hl = how far out that is
    inc a
    cp 2
    jr nc, .farOut                          ; (all the way)
    sra h
    rr l
    sra h
    rr l
.farOut
    pop de
    add hl, de
    ld d, h
    ld e, l
    ; fall through

; de = units ahead of us (signed) -> record c: in sight, that far ahead, in laps and part of one
.put
    ld h, HIGH(wRivals)
    ld a, c
    add R_FLAG
    ld l, a
    res 6, [hl]                             ; (RF_PARKED: on the road)
    ld b, 0
.up
    ld a, d
    bit 7, a
    jr nz, .down
    cp $20
    jr c, .set
    sub $40
    ld d, a
    inc b
    jr .up
.down
    cp -$20
    jr nc, .set
    add $40
    ld d, a
    dec b
    jr .up                                  ; (.up, for the sign: from more than half a lap
                                            ; behind, d comes up through 0 and "jr .down"
                                            ; went round for ever: the Game Boy hung)
.set
    ld l, c
    xor a
    ld [hl+], a
    ld a, e
    ld [hl+], a
    ld [hl], d
    ld a, c
    add R_LAPS
    ld l, a
    ld [hl], b
    ret

; record c: off the road (as a rival is with no rivals racing)
.hide
    ld h, HIGH(wRivals)
    ld a, c
    add R_FLAG
    ld l, a
    set 6, [hl]
    ld a, c
    add R_HI
    ld l, a
    ld [hl], PARK_HI
    ld a, c
    add R_LAPS
    ld l, a
    ld [hl], 0
    ld a, c
    add R_D
    ld l, a
    ld [hl], 0
    ret
