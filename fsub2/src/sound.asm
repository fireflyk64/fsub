;  ---------------------------------------------------------------------------------------
; The car's sounds, as in fsub2: the engine note on channel 2 (taken from the music), short
; effects and the brakes' scrub on the noise channel (borrowed from the drums while one plays).

DEF ENGINE_IDLE EQU 25                      ; the engine's note standing, in units of 10.8 Hz: 271 Hz
DEF ENGINE_MAX  EQU 230                     ; ... the highest it goes: 2,490 Hz
DEF ENGINE_LOW  EQU 14                      ; ... and the kick's: 152 Hz
DEF ENGINE_KICK EQU 12                      ; frames the kick lasts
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
    ld a, $80 | HIGH(2048 - 1310720 / (108 * ENGINE_IDLE))
    ldh [rAUD2HIGH], a
    ret

; The engine's voices (channel 2's envelope: a volume, held): coasting, on the gas, the kick.
; (F-Zero's are 25, 27 and 87 of 127.)
EngVoices:
    db $30, $40, $B0
; The roughness: what is added to the note each frame, in thirty-seconds of it.  (The even
; places and the odd each add up to nothing: the original Game Boy's two steps a picture
; play every other one.)
EngRough:
    db 0, 2, -1, -3, 3, 1, -3, -2, 0, 3, -2, -1, 2, 1, 1, -1
; The frequency register of the note u (10.8 Hz each): 2048 - 131072 / (10.8 u)
EngTab:
FOR U, 256
    IF U < 7
        dw 0
    ELSE
        dw 2048 - 1310720 / (108 * U)
    ENDC
ENDR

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
    ; The engine's note, after SNES F-Zero's (README "The engine's note"): its pitch in units
    ; of 10.8 Hz, u.  Off the gas u = ENGINE_IDLE + 15 x speed (271 Hz standing, 1,490 at
    ; 7.5).  On it the rev is added: it climbs a unit a frame toward 3/8 of that (so it
    ; lags a car that is gathering speed and catches up as the speed settles: 2,040 Hz at
    ; 7.5), is dropped the moment the gas is let go, and is kept, falling slowly, for when
    ; it is pressed again.
    ld a, [wSpeed]
    swap a
    and $0F
    ld e, a
    ld a, [wSpeed + 1]
    ld d, a
    swap a
    and $F0
    or e                                    ; speed x 16 / 256 ...
    sub d                                   ; ... x 15 / 256, but for a unit
    add ENGINE_IDLE
    ld c, a                                 ; c = the note off the gas
    srl a
    srl a
    ld d, a
    srl a
    add d
    ld d, a                                 ; d = where the rev is going
    ld hl, wRev
    bit 1, b                                ; PADF_B
    jr z, .lift
    ld a, [wGasWas]                         ; the gas just pressed: the kick
    or a
    jr nz, .held
    ld a, ENGINE_KICK
    ld [wKick], a
.held
    ld a, [hl]
    inc a
    cp d
    jr c, .revUp
    ld a, d
.revUp
    ld [hl], a
    add c
    jr nc, .top
    ld a, ENGINE_MAX
    jr .top
.lift
    ldh a, [hGameFrame]
    and 3
    ld a, [hl]
    jr nz, .revKept
    or a
    jr z, .revKept
    dec a
.revKept
    cp d
    jr c, .revDown
    ld a, d
.revDown
    ld [hl], a
    ld a, c
.top
    cp ENGINE_MAX + 1
    jr c, .inRange
    ld a, ENGINE_MAX
.inRange
    ld c, a                                 ; c = the note
    ld a, b
    and 2
    ld [wGasWas], a
    ld e, 1                                 ; the voice: 1 coasting, 2 on the gas, 3 the kick
    jr z, .voiced
    inc e
.voiced
    ; the kick: as the gas goes on, ENGINE_KICK frames of a low loud note
    ld hl, wKick
    ld a, [hl]
    or a
    jr z, .noKick
    dec [hl]
    ld c, ENGINE_LOW
    ld e, 3
.noKick
    ; the roughness: F-Zero's engine is a sample of 31 uneven cycles, a buzz and not a
    ; tone.  Here the note is moved every frame, by EngRough's -3..3 thirty-seconds of itself
    push de
    ldh a, [hGameFrame]
    and 15
    add LOW(EngRough)
    ld l, a
    adc HIGH(EngRough)
    sub l
    ld h, a
    ld d, [hl]
    ld a, c
    REPT 5
        srl a
    ENDR
    ld e, a
    ld a, d
    or a
    jr z, .rough
    bit 7, a
    jr nz, .roughDown
.roughUp
    ld a, c
    add e
    ld c, a
    dec d
    jr nz, .roughUp
    jr .rough
.roughDown
    ld a, c
    sub e
    ld c, a
    inc d
    jr nz, .roughDown
.rough
    pop de
    ld a, [wEngine]
    or a
    jr nz, .noNote
    ld l, c                                 ; the note's frequency register
    ld h, 0
    add hl, hl
    ld a, l
    add LOW(EngTab)
    ld l, a
    ld a, h
    adc HIGH(EngTab)
    ld h, a
    ld a, [hl+]
    ldh [rAUD2LOW], a
    ld d, [hl]
    ld a, d
    ldh [rAUD2HIGH], a
    ldh a, [hEngineMode]
    cp e
    jr z, .noNote
    ld a, e
    ldh [hEngineMode], a
    add LOW(EngVoices - 1)
    ld l, a
    adc HIGH(EngVoices - 1)
    sub l
    ld h, a
    ld a, %01000000
    ldh [rAUD2LEN], a
    ld a, [hl]
    ldh [rAUD2ENV], a
    ld a, d
    or $80                                  ; (a new envelope takes effect on a restart)
    ldh [rAUD2HIGH], a
.noNote
    bit 7, b                                ; the brakes
    ret z
    ld a, [wSpeed + 1]
    ld h, a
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
