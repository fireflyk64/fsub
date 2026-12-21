;  ---------------------------------------------------------------------------------------
; The car's sounds, as in fsub2: the engine note on channel 2 (taken from the music), short
; effects and the brakes' scrub on the noise channel (borrowed from the drums while one plays).

DEF ENGINE_BASE EQU $02C0                   ; engine note at rest (a frequency register value, ~97 Hz)
DEF ENGINE_TOP  EQU $0750                   ; ... and the highest it goes (~745 Hz)
DEF REV_GAS     EQU 64                      ; how far the note rides above the speed on the gas
DEF REV_TOP     EQU 16                      ; ... on the gas at top speed
DEF REV_LIFT    EQU -40                     ; ... and below it off the gas
DEF RASP        EQU 6                       ; the engine's flutter, every other pair of frames
DEF SFX_SKID    EQU 0
DEF SFX_HIT     EQU 2
DEF SFX_BOOST   EQU 4
DEF SFX_BOOM    EQU 6
DEF SFX_ALARM   EQU 8
DEF SFX_CRUNCH  EQU 10                      ; a rival hit: a crunch falling in pitch
DEF SFX_ROCK    EQU 12                      ; the rail: a rattle, rocking between two pitches

; The engine takes channel 2 from the music.
; The engine note as the menu has it: on (it borrows the song's second channel) or off.
EngineApply:
    ld a, [wEngine]
    or a
    jr z, EngineOn
    ld b, 1
    ld c, 0
    jp hUGE_mute_channel
EngineOn:
    ld b, 1
    ld c, 1
    call hUGE_mute_channel
    xor a
    ldh [hEngineMode], a
    ld a, %01000000                         ; 25% duty
    ldh [rAUD2LEN], a
    ld a, $40
    ldh [rAUD2ENV], a
    ld a, $80 | HIGH(ENGINE_BASE)
    ldh [rAUD2HIGH], a
    ret

; a = which effect (SFX_*): it plays unless one that matters more is playing.  Keeps all but a.
Sfx:
    push hl
    push de
    push bc
    ld e, a
    ld d, 0
    ld hl, SfxPriority
    srl e
    add hl, de
    ld c, [hl]                  ; c = how much it matters
    ld a, [wSfxPtr + 1]
    or a
    jr z, .notPlaying
    ld a, [wSfxPri]
    cp c
    jr z, .notPlaying           ; (the same again: starts over)
    jr nc, .busy                ; (something that matters more is playing)
.notPlaying
    ld a, [wSfxNew]
    or a
    jr z, .ask
    ld a, [wSfxNewPri]
    cp c
    jr z, .ask
    jr nc, .busy                ; (something that matters more is asked for)
.ask
    ld a, c
    ld [wSfxNewPri], a
    ld a, e
    inc a
    ld [wSfxNew], a             ; (its number + 1)
.busy
    pop bc
    pop de
    pop hl
    ret

; Drive calls this at the top of every frame: a sound effect asked for starts (the noise
; channel taken from the music if it is not ours already), and the one playing plays on.
; Each step is (envelope, or 0 to change only the pitch of the sound already going; the
; noise register; frames to hold), an envelope of $FF ending it; the last hold lets the
; sound die away before the music has the channel back.  Keeps all.
SfxStep:
    ld a, [wSfxNew]
    or a
    jr z, .playing
    push hl
    push de
    push bc
    dec a
    add a
    ld e, a
    ld d, 0
    ld hl, SfxSeqs
    add hl, de
    ld a, [hl+]
    ld [wSfxPtr], a
    ld a, [hl]
    ld [wSfxPtr + 1], a
    ld a, [wSfxNewPri]
    ld [wSfxPri], a
    xor a
    ld [wSfxNew], a
    ld [wSfxWait], a
    ld a, [wSfxMuted]
    or a
    jr nz, .muted
    inc a
    ld [wSfxMuted], a
    ld b, 3                     ; the music leaves the noise channel alone until it is over
    ld c, a
    call hUGE_mute_channel
.muted
    pop bc
    pop de
    pop hl
.playing
    ld a, [wSfxPtr + 1]
    or a
    ret z
    ld a, [wSfxWait]
    or a
    jr z, .next
    dec a
    ld [wSfxWait], a
    ret
.next
    push hl
    push de
    push bc
    ld a, [wSfxPtr]
    ld l, a
    ld a, [wSfxPtr + 1]
    ld h, a
    ld a, [hl+]
    cp $FF
    jr z, .over
    or a
    jr z, .pitch
    ldh [rAUD4ENV], a           ; a new sound
    ld a, [hl+]
    ldh [rAUD4POLY], a
    xor a
    ldh [rAUD4LEN], a
    ld a, $80
    ldh [rAUD4GO], a
    jr .hold
.pitch
    ld a, [hl+]                 ; the same sound, at another pitch
    ldh [rAUD4POLY], a
.hold
    ld a, [hl+]
    ld [wSfxWait], a
    ld a, l
    ld [wSfxPtr], a
    ld a, h
    ld [wSfxPtr + 1], a
    jr .done
.over
    xor a
    ld [wSfxPtr + 1], a
    ld [wSfxPri], a
    ld [wSfxMuted], a
    ld b, 3                     ; the music's drums again
    ld c, a
    call hUGE_mute_channel
.done
    pop bc
    pop de
    pop hl
    ret

SfxPriority:                    ; (a more important one is not cut short by a lesser)
    db 1, 2, 2, 4, 1, 3, 3
SfxSeqs:
    dw .skid, .hit, .boost, .boom, .alarm, .crunch, .rock
.skid                           ; a short hiss
    db $51, $23, 6, $FF
.hit                            ; a thud
    db $F2, $65, 28, $FF
.boost                          ; a rush
    db $A5, $14, 48, $FF
.boom                           ; the wreck: a long low roar
    db $F7, $73, 100, $FF
.alarm                          ; low health: a sharp tick
    db $B1, $01, 10, $FF
.crunch                         ; loud, falling from a hiss to a metallic crack to a thud
    db $F2, $34, 2,  0, $45, 2,  0, $56, 2,  0, $6E, 3,  0, $77, 20, $FF
.rock                           ; rattling along the rail: four knocks, two pitches, dying
    db $D1, $66, 4,  $B1, $55, 4,  $91, $66, 4,  $71, $55, 8, $FF


; Every frame: the effect playing plays on; the engine note follows the speed, riding above
; it on the gas while there is speed to gain and dropping when you lift, with a rasp; the
; brakes scrub lower as the car slows.
DriveSound:
    call SfxStep
    ldh a, [hKeys]                          ; b: the keys (A brakes, as Down does)
    bit 0, a
    jr z, .keysSet
    set 7, a
.keysSet
    ld b, a
    ld a, [wSpeed]
    ld l, a
    ld a, [wSpeed + 1]
    ld h, a
    ld c, REV_LIFT
    bit 1, b                                ; PADF_B
    jr z, .revAim
    ld c, REV_GAS
    ld a, h
    cp HIGH(SPEED_MAX) - 1                  ; (the speed only creeps up to the top)
    jr c, .revAim
    ld c, REV_TOP
.revAim
    ld a, [wRev]                            ; (eased there, 3 a frame)
    cp c
    jr z, .revHeld
    ld e, a
    sub c
    bit 7, a
    ld a, e
    jr nz, .revUp
    sub 3
    jr .revSet
.revUp
    add 3
.revSet
    ld [wRev], a
.revHeld
    ; frequency: base + speed / 2 + the rev (+ the rasp).  (It was speed / 4: 150 Hz at 7.5
    ; and 170 at 9.  The owner, 2026-12-20: "the whine of the engines was more high pitched in
    ; the original f-zero giving the sense of increased speed": now 340 Hz at 7.5 and 680 at
    ; 9, and the register's own curve steepens it toward the top.)
    ld d, h
    ld e, l
    srl d
    rr e
    ld a, [wRev]
    add e
    ld e, a
    ld a, d
    adc 0
    ld d, a
    ld a, [wRev]
    bit 7, a
    jr z, .revPositive
    dec d
.revPositive
    ldh a, [hGameFrame]
    and 2
    jr z, .smooth
    ld a, e
    add RASP
    ld e, a
    jr nc, .smooth
    inc d
.smooth
    ld a, [wEngine]
    or a
    jr nz, .noNote
    ld a, e
    add LOW(ENGINE_BASE)
    ld e, a
    ld a, d
    adc HIGH(ENGINE_BASE)
    ld d, a
    cp HIGH(ENGINE_TOP)
    jr c, .inRange
    jr nz, .tooHigh
    ld a, e
    cp LOW(ENGINE_TOP)
    jr c, .inRange
.tooHigh
    ld de, ENGINE_TOP
.inRange
    ld a, e
    ldh [rAUD2LOW], a
    ld a, d
    ldh [rAUD2HIGH], a
    ld c, 1                                 ; the voice: 1 coasting, 2 on the gas
    bit 1, b
    jr z, .voiceSet
    inc c
.voiceSet
    ldh a, [hEngineMode]
    cp c
    jr z, .noNote
    ld a, c
    ldh [hEngineMode], a
    dec a
    ld e, $40                               ; coasting: thin and quiet
    jr z, .voice
    ld e, $60                               ; on the gas: louder
.voice
    ld a, %01000000
    ldh [rAUD2LEN], a
    ld a, e
    ldh [rAUD2ENV], a
    ld a, d
    or $80                                  ; (a new envelope takes effect on a restart)
    ldh [rAUD2HIGH], a
.noNote
    bit 7, b                                ; the brakes
    ret z
    ld a, h
    cp 2
    ret c
    ldh a, [hGameFrame]
    and 7
    ret nz
    ld a, [wSfxPtr + 1]                     ; (a sound effect has the noise channel)
    or a
    ret nz
    ld a, 9
    sub h
    and 7
    swap a
    or 5
    ld c, a
    ld a, $31
    ldh [rAUD4ENV], a
    ld a, c
    ldh [rAUD4POLY], a
    xor a
    ldh [rAUD4LEN], a
    ld a, $80
    ldh [rAUD4GO], a
    ret
